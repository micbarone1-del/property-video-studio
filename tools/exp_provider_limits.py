#!/usr/bin/env python3
"""T-V2 provider limits (Michele 2026-12-18, register 289): how many calls in parallel Luma, Topaz, the voice (Google TTS) and Claude accept
before they slow down or refuse (429), measured with real calls at the lowest cost. TEST tool, not imported by the app.

  plan                      free: prints what would be called and the cost
  run PHOTO.jpg OUT_DIR     the paid run (estimate ~2.5 USD, hard cap 5 USD, every STARTED call counted before it is sent)

Run as root (the keys are only in the production .env, never printed):
    cd /var/www/property-video-studio && set -a && . ./.env && set +a
    venv/bin/python /home/pvsdev/property-video-studio/tools/exp_provider_limits.py run PHOTO.jpg OUT_DIR

Luma: 360p, 5 s, ray-3.2 (same URL, model and body as video_generation._generate_luma_direct; called directly to see the state timings).
Topaz: the production _upscale_video on clips made by the Luma rounds. Voice: the production generate_speech. Claude: the clip QC model.
Before each round it waits while a production job is running or queued (a job held for pronunciation does not count).
"""
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

PROD_JOBS = Path("/var/www/property-video-studio/jobs")
CAP_USD = 5.0
COST = {"luma": 0.06, "topaz": 0.10, "tts": 0.001, "claude": 0.01}   # per started call, conservative
LUMA_ROUNDS = [2, 2, 4, 4, 8, 8]
TOPAZ_ROUNDS = [2, 4]
TTS_ROUNDS = [4, 8]
CLAUDE_ROUNDS = [4, 8]
POLL = 3
PROMPT = "Slow steady camera push forward through the room. Level horizon, no people."
_lock = threading.Lock()


def estimate():
    n = {"luma": sum(LUMA_ROUNDS), "topaz": sum(TOPAZ_ROUNDS), "tts": sum(TTS_ROUNDS), "claude": sum(CLAUDE_ROUNDS)}
    return n, round(sum(COST[k] * v for k, v in n.items()), 2)


class Spend:
    def __init__(self, path):
        self.path = path
        self.total = json.loads(path.read_text()).get("total", 0.0) if path.exists() else 0.0

    def take(self, kind, note):
        """Counts a call BEFORE it is sent; False when it would pass the cap (the call is then not made)."""
        with _lock:
            c = COST[kind]
            if self.total + c > CAP_USD + 1e-9:
                return False
            self.total = round(self.total + c, 4)
            rows = json.loads(self.path.read_text()).get("rows", []) if self.path.exists() else []
            rows.append({"t": time.time(), "kind": kind, "usd": c, "note": note})
            self.path.write_text(json.dumps({"total": self.total, "cap": CAP_USD, "rows": rows}, indent=1))
            return True


def production_busy():
    busy = []
    for f in PROD_JOBS.glob("*/job_meta.json"):
        try:
            if f.stat().st_mtime < time.time() - 3 * 86400:
                continue
            d = json.loads(f.read_text())
        except Exception:
            continue
        if d.get("status") in ("running", "queued") and not d.get("pronunciation_hold"):
            busy.append(f.parent.name)
    return busy


def wait_free(say):
    n = 0
    while True:
        b = production_busy()
        if not b:
            return
        if n % 10 == 0:
            say(f"production busy {b}: waiting")
        n += 1
        time.sleep(30)


def luma_one(image_url, spend, tag):
    import requests
    from video_generation import LUMA_DIRECT_API_URL
    key = os.environ["LUMA_API_KEY"]
    row = {"tag": tag, "t0": time.time()}
    if not spend.take("luma", tag):
        row["why"] = "cap"; return row
    try:
        r = requests.post(LUMA_DIRECT_API_URL, headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"}, timeout=60,
                          json={"model": "ray-3.2", "type": "video", "prompt": PROMPT, "aspect_ratio": "16:9",
                                "video": {"resolution": "360p", "duration": "5s", "start_frame": {"url": image_url}}})
    except Exception as e:
        row.update(create_error=str(e)[:200], t_create=time.time() - row["t0"]); return row
    row.update(create_code=r.status_code, t_create=round(time.time() - row["t0"], 2))
    if r.status_code not in (200, 201):
        row["create_body"] = r.text[:400]; return row
    gid = r.json().get("id"); row["id"] = gid
    states, last = [], None
    while time.time() - row["t0"] < 900:
        time.sleep(POLL)
        try:
            p = requests.get(f"{LUMA_DIRECT_API_URL}/{gid}", headers={"Authorization": f"Bearer {key}"}, timeout=30)
        except Exception as e:
            states.append([round(time.time() - row["t0"], 1), "poll_error", str(e)[:80]]); continue
        if p.status_code != 200:
            states.append([round(time.time() - row["t0"], 1), f"poll_http_{p.status_code}"]); continue
        d = p.json(); st = d.get("state")
        if st != last:
            states.append([round(time.time() - row["t0"], 1), st]); last = st
        if st in ("completed", "failed"):
            row["final"] = st
            if st == "completed":
                out = d.get("output") or []
                row["url"] = out[0].get("url") if out else None
            else:
                row["failure"] = d.get("failure_reason")
            break
    row["states"] = states
    row["t_total"] = round(time.time() - row["t0"], 1)
    return row


def topaz_one(clip_path, spend, tag, out_dir):
    import video_generation as vg
    row = {"tag": tag, "t0": time.time()}
    if not spend.take("topaz", tag):
        row["why"] = "cap"; return row
    ok = vg._upscale_video(str(clip_path), str(out_dir / f"{tag}_1080.mp4"))
    row.update(ok=bool(ok), t_total=round(time.time() - row["t0"], 1))
    return row


def tts_one(spend, tag, out_dir):
    from voice_generation import generate_speech
    row = {"tag": tag, "t0": time.time()}
    if not spend.take("tts", tag):
        row["why"] = "cap"; return row
    ok = generate_speech("Il soggiorno e' luminoso e affacciato sul giardino.", str(out_dir / f"{tag}.mp3"), voice_id="it-IT-Chirp3-HD-Aoede")
    row.update(ok=bool(ok), t_total=round(time.time() - row["t0"], 2))
    return row


def claude_one(spend, tag):
    import anthropic
    from vision_analysis import CLIP_QC_DEFAULT_MODEL
    row = {"tag": tag, "t0": time.time()}
    if not spend.take("claude", tag):
        row["why"] = "cap"; return row
    try:
        c = anthropic.Anthropic(max_retries=0)   # no silent retries: a 429 / 529 must be seen
        r = c.messages.create(model=CLIP_QC_DEFAULT_MODEL, max_tokens=8, messages=[{"role": "user", "content": "Reply with the word ok."}])
        row.update(ok=True, usage=[r.usage.input_tokens, r.usage.output_tokens])
    except Exception as e:
        row.update(ok=False, error=f"{type(e).__name__}: {str(e)[:200]}", status=getattr(e, "status_code", None))
    row["t_total"] = round(time.time() - row["t0"], 2)
    return row


def run_round(fn, k, say, label):
    t = time.time()
    with ThreadPoolExecutor(k) as ex:
        rows = list(ex.map(lambda i: fn(f"{label}_k{k}_{i}"), range(k)))
    say(f"{label} k={k}: done in {time.time() - t:.0f} s")
    return rows


def main(argv):
    n, usd = estimate()
    if not argv or argv[0] == "plan":
        print(f"Calls: {n}; estimate {usd} USD (Luma 360p 0.06, Topaz 0.10, voice 0.001, Claude 0.01 per call, conservative); cap {CAP_USD} USD.")
        print(f"Luma rounds (together): {LUMA_ROUNDS}; Topaz {TOPAZ_ROUNDS}; voice {TTS_ROUNDS}; Claude {CLAUDE_ROUNDS}.")
        return 0
    if argv[0] != "run" or len(argv) < 3:
        print(__doc__); return 2
    photo, out = Path(argv[1]), Path(argv[2])
    out.mkdir(parents=True, exist_ok=True)
    spend = Spend(out / "spend.json")
    log_f = open(out / "run.log", "a")

    def say(m):
        line = time.strftime("[%H:%M:%S] ") + m
        print(line, flush=True); log_f.write(line + "\n"); log_f.flush()

    say(f"T-V2 start: estimate {usd} USD, cap {CAP_USD}, already counted {spend.total}")
    import video_generation as vg
    image_url = vg._upload_bytes(photo.read_bytes(), "tv2.jpg")
    res = {"luma": [], "topaz": [], "tts": [], "claude": []}

    def save():
        (out / "results.json").write_text(json.dumps({"spend": spend.total, "results": res}, indent=1, default=str))

    for k in CLAUDE_ROUNDS:
        wait_free(say); res["claude"].append({"k": k, "rows": run_round(lambda tag: claude_one(spend, tag), k, say, "claude")}); save()
    for k in TTS_ROUNDS:
        wait_free(say); res["tts"].append({"k": k, "rows": run_round(lambda tag: tts_one(spend, tag, out), k, say, "tts")}); save()
    for r, k in enumerate(LUMA_ROUNDS):
        wait_free(say); res["luma"].append({"k": k, "rows": run_round(lambda tag: luma_one(image_url, spend, tag), k, say, f"luma{r}")}); save()
    # Topaz on clips made above
    import requests
    clips = []
    for rnd in res["luma"]:
        for row in rnd["rows"]:
            if row.get("url") and len(clips) < max(TOPAZ_ROUNDS):
                p = out / f"{row['tag']}.mp4"
                try:
                    p.write_bytes(requests.get(row["url"], timeout=120).content); clips.append(p)
                except Exception as e:
                    say(f"download failed {row['tag']}: {e}")
    for k in TOPAZ_ROUNDS:
        if len(clips) < k:
            say(f"topaz k={k}: only {len(clips)} clips, skipped"); continue
        wait_free(say)
        res["topaz"].append({"k": k, "rows": run_round(lambda tag, _c=clips: topaz_one(_c[int(tag.rsplit('_', 1)[1])], spend, tag, out), k, say, "topaz")})
        save()
    save()
    say(f"T-V2 end: counted {spend.total} USD. Results: {out / 'results.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
