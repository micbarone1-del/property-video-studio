"""fake_scene_add_remove.py - remove, add and reorder scenes on a FINISHED job, on the FAKE instance (port 8001, zero cost). 2026-12-02 (register block 138).

Why: the clip<->scene binding by id (clip_provenance.freeze_ids, 2026-11-30) was never proven end to end. Job 575efc11 lost a room and showed
the wrong clips after a removal (clips mapped by position). The fake video provider loops the source photo, so every photo here has its own
solid colour and the order of the colours in the FINAL video shows which clip is in which scene.

Start the fake instance first, then (same environment):   python3 -u fake_scene_add_remove.py        (a few minutes)

  A0  a manual job with 4 scenes (red, green, blue, yellow)          -> done; final video colours R G B Y
  A1  remove scene 2 (green) the way the page does it (redo-batch with the shorter list, no scene to redo)
                                                                      -> done; colours R B Y; NO clip generated
  A2  add a scene (purple) with "Aggiungi scena" (POST /jobs/{id}/scenes)
                                                                      -> done; colours R B Y P; exactly ONE clip generated
  A3  move the last scene first (redo-batch with the list reordered, no scene to redo)
                                                                      -> done; colours P R B Y; NO clip generated
  A4  after all of it, every scene_id in scenes_config has its own clip file
A "clip call" is any paid video generation: direct Luma or a fal image-to-video fallback (counted in the outbox).
Refuses to run unless port 8001 is a fake instance that uses PVS_JOBS_DIR, with UVICORN_HOST=127.0.0.1 and UI_ACCESS_KEY set. Deletes nothing.
"""
import io, os, sys, json, time, subprocess
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fake_failure_paths import JOBS, BASE, OPH, check, info, outbox, set_faults, RES

COLOURS = {"R": (220, 40, 40), "G": (40, 180, 40), "B": (40, 40, 220), "Y": (230, 210, 40), "P": (160, 40, 200)}


def meta(jid):
    return json.loads((JOBS / jid / "job_meta.json").read_text())


def clip_calls(since):
    def video(e):
        ep = str(e.get("endpoint"))
        return e.get("kind") == "luma_create" or (e.get("kind") == "fal_subscribe" and ("image-to-video" in ep or "lyra" in ep))
    return sum(1 for e in outbox()[since:] if video(e))


def photo(code):
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (1920, 1080), COLOURS[code]).save(b, "JPEG", quality=95)
    return b.getvalue()


def colour_order(video):
    """The sequence of palette colours in the video (2 frames a second, repeats and blended frames dropped)."""
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(video), "-vf", "fps=2,scale=8:8", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True).stdout
    # by HUE: the assembly tones the colours down (a red photo comes out about (110, 79, 80)), so exact values do not match
    import colorsys
    hue = {k: colorsys.rgb_to_hsv(*[x / 255 for x in v])[0] for k, v in COLOURS.items()}
    seq = []
    for i in range(0, len(raw) - 191, 192):
        px = raw[i:i + 192]
        h, sat, _v = colorsys.rgb_to_hsv(*[sum(px[c::3]) / 64 / 255 for c in range(3)])
        if sat < 0.15:
            continue                     # grey: a fade or a blended frame
        best = min(hue, key=lambda k: min(abs(h - hue[k]), 1 - abs(h - hue[k])))
        if min(abs(h - hue[best]), 1 - abs(h - hue[best])) < 0.06 and (not seq or seq[-1] != best):
            seq.append(best)
    return "".join(seq)


def main():
    import requests
    if os.getenv("UVICORN_HOST") != "127.0.0.1" or not os.getenv("UI_ACCESS_KEY") or not os.getenv("PVS_JOBS_DIR") or not os.getenv("PVS_FAKE_DIR"):
        print("ABORT: set UVICORN_HOST=127.0.0.1, UI_ACCESS_KEY, PVS_JOBS_DIR and PVS_FAKE_DIR (same environment as the instance)")
        return 2
    if requests.get(BASE + "/health", timeout=5).json().get("fake_providers") is not True:
        print("ABORT: port 8001 is not a fake instance")
        return 2

    def live(jid):
        return requests.get(f"{BASE}/jobs/{jid}", headers=OPH, timeout=10).json()

    def finish(jid, secs=600):
        t0, m = time.time(), {}
        time.sleep(2)
        while time.time() - t0 < secs:
            m = live(jid)
            if m.get("status") == "awaiting_approval":   # the fake QC flagged something: approve all, as the operator would
                n = len(meta(jid).get("scenes_config") or [])
                requests.post(f"{BASE}/jobs/{jid}/approve", headers=OPH, timeout=30,
                              data={"approval": json.dumps({"approved_scenes": list(range(n)), "redo_scenes": []})})
                time.sleep(3)
                continue
            if m.get("status") in ("done", "failed"):
                time.sleep(2)
                return meta(jid)
            time.sleep(1)
        return meta(jid)

    def final_colours(jid):
        p = meta(jid).get("output_path")
        return colour_order(p) if p and Path(p).is_file() else None

    def batch(jid, conf, redo):
        return requests.post(f"{BASE}/jobs/{jid}/scenes/redo-batch", headers=OPH, timeout=30,
                             data={"scenes_config": json.dumps(conf), "redo_scene_ids": json.dumps(redo)})

    set_faults({})
    # A0
    files = [("images", (f"{i}.jpg", photo(c), "image/jpeg")) for i, c in enumerate("RGBY")]
    conf = [{"room_type": "living", "duration": 5} for _ in range(4)]
    r = requests.post(BASE + "/jobs/", headers=OPH, files=files, timeout=120,
                      data={"config": json.dumps(conf), "property_name": "Prova aggiungi togli", "model_tier": "luma"})
    r.raise_for_status()
    jid = r.json()["job_id"]
    if not (JOBS / jid / "job_meta.json").is_file():
        print("ABORT: the instance does not use PVS_JOBS_DIR")
        return 2
    m = finish(jid)
    c0 = final_colours(jid)
    check("A0 a finished job with the colours R G B Y in its final video", m.get("status") == "done" and c0 == "RGBY", (m.get("status"), c0))
    if m.get("status") != "done":
        return 1
    ids = [s["scene_id"] for s in m["scenes_config"]]

    # A1 remove green
    o = len(outbox())
    conf = [s for s in meta(jid)["scenes_config"] if s["scene_id"] != ids[1]]
    rr = batch(jid, conf, [])
    m = finish(jid)
    c1 = final_colours(jid)
    check("A1 remove scene 2: accepted, done, colours R B Y, no clip generated",
          rr.status_code == 200 and m.get("status") == "done" and c1 == "RBY" and clip_calls(o) == 0, (rr.status_code, rr.text[:150], m.get("status"), c1, clip_calls(o)))

    # A2 add purple
    o = len(outbox())
    ra = requests.post(f"{BASE}/jobs/{jid}/scenes", headers=OPH, timeout=60,
                       files={"image": ("p.jpg", photo("P"), "image/jpeg")},
                       data={"scene_config": json.dumps({"caption": "", "voiceover": "", "space_type": "large", "pov_movement": "walk_in_explore", "duration": 5})})
    m = finish(jid)
    c2 = final_colours(jid)
    check("A2 add a scene: accepted, done, colours R B Y P, exactly one clip generated",
          ra.status_code == 200 and m.get("status") == "done" and c2 == "RBYP" and clip_calls(o) == 1, (ra.status_code, ra.text[:150], m.get("status"), c2, clip_calls(o)))

    # A3 move the last scene first
    o = len(outbox())
    conf = meta(jid)["scenes_config"]
    conf = conf[-1:] + conf[:-1]
    rm = batch(jid, conf, [])
    m = finish(jid)
    c3 = final_colours(jid)
    check("A3 move the last scene first: accepted, done, colours P R B Y, no clip generated",
          rm.status_code == 200 and m.get("status") == "done" and c3 == "PRBY" and clip_calls(o) == 0, (rm.status_code, rm.text[:150], m.get("status"), c3, clip_calls(o)))

    # A4
    clips = JOBS / jid / "clips"
    missing = [s["scene_id"] for s in meta(jid)["scenes_config"] if not (clips / (s["scene_id"] + ".mp4")).is_file()]
    check("A4 every scene_id has its own clip file", not missing, (missing, sorted(p.name for p in clips.glob("*.mp4"))[:12]))

    bad = [n for n, ok in RES if not ok]
    print(f"\nRESULT: {len(RES) - len(bad)} PASS / {len(bad)} FAIL  (job {jid})")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
