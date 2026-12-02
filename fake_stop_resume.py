"""fake_stop_resume.py - "stop" during the FIRST generation, on the FAKE instance (port 8001, zero cost). 2026-12-01 (LETTURA A, docs/registro.md).

Start the fake instance first, then (same environment):   python3 -u fake_stop_resume.py        (several minutes; restarts the instance three times)

  S1  stop before the first clip               -> status "stopped" in job_meta.json, no clip paid, no stop alert (manual job)
  S2  restart of the instance                  -> still "stopped" (not "interrupted"), no recovery mail (no other job may be running)
  S3  POST resume-interrupted                  -> done with a final video, cancel_requested gone, as many clip calls as scenes
  S4  stop while a clip is being generated     -> "stopped" on disk, finished clips kept (also after a restart); resume pays ONLY the missing clips
  S5  a job that is never stopped              -> done, as many clip calls as scenes
  S6  restart while a job is RUNNING           -> "interrupted" and ONE recovery mail (positive control: proves that S2b can see the mail)
A "clip call" is any paid video generation: direct Luma or a fal image-to-video fallback. The totals are checked, not which scene each call was for.
Refuses to run (and to restart) unless port 8001 is a fake instance that uses PVS_JOBS_DIR, with UVICORN_HOST=127.0.0.1 and UI_ACCESS_KEY set. Deletes nothing.
"""
import io, os, re, sys, json, time, random, hashlib, subprocess
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake_failure_paths as ff
from fake_failure_paths import JOBS, BASE, OPH, check, info, outbox

N = 3   # scenes per job


def meta(jid):
    return json.loads((JOBS / jid / "job_meta.json").read_text())


def clip_calls(since):
    def video(e):
        ep = str(e.get("endpoint"))
        return e.get("kind") == "luma_create" or (e.get("kind") == "fal_subscribe" and ("image-to-video" in ep or "lyra" in ep))
    return sum(1 for e in outbox()[since:] if video(e))


def recovery_mails(since):
    return sum(1 for e in outbox()[since:] if e.get("kind") == "email" and "Riavvio:" in str(e.get("subject")))


def listener():
    """pid(s) of the process listening on port 8001."""
    out = subprocess.run(["ss", "-ltnpH", "sport = :8001"], capture_output=True, text=True).stdout
    return sorted(set(re.findall(r"pid=(\d+)", out)))


def clips(jid):
    return {p.name: (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns) for p in sorted((JOBS / jid / "clips").glob("scene_*.mp4")) if p.stat().st_size > 0}


def main():
    import requests
    from PIL import Image, ImageDraw
    if os.getenv("UVICORN_HOST") != "127.0.0.1" or not os.getenv("UI_ACCESS_KEY") or not os.getenv("PVS_JOBS_DIR") or not os.getenv("PVS_FAKE_DIR"):
        print("ABORT: set UVICORN_HOST=127.0.0.1, UI_ACCESS_KEY, PVS_JOBS_DIR and PVS_FAKE_DIR (same environment as the instance)")
        return 2

    def must_be_fake():
        if requests.get(BASE + "/health", timeout=5).json().get("fake_providers") is not True:
            print("ABORT: port 8001 is not a fake instance")
            sys.exit(2)

    must_be_fake()

    def new_job(name):
        files, conf = [], []
        for i in range(N):
            r = random.Random(time.time() + i)
            im = Image.new("RGB", (1920, 1080), tuple(r.randint(90, 220) for _ in range(3)))
            d = ImageDraw.Draw(im)
            for _ in range(40):
                x, y = r.randint(0, 1700), r.randint(0, 900)
                d.rectangle([x, y, x + 200, y + 150], fill=tuple(r.randint(0, 255) for _ in range(3)))
            b = io.BytesIO()
            im.save(b, "JPEG", quality=92)
            files.append(("images", (f"{i}.jpg", b.getvalue(), "image/jpeg")))
            conf.append({"room_type": "living", "duration": 5})
        r = requests.post(BASE + "/jobs/", headers=OPH, files=files, timeout=120,
                          data={"config": json.dumps(conf), "property_name": name, "model_tier": "luma"})
        r.raise_for_status()
        jid = r.json()["job_id"]
        if not (JOBS / jid / "job_meta.json").is_file():
            print("ABORT: the instance does not use PVS_JOBS_DIR")
            sys.exit(2)
        return jid

    def live(jid):
        return requests.get(f"{BASE}/jobs/{jid}", headers=OPH, timeout=10).json()

    def wait(jid, pred, secs):
        t0, m = time.time(), {}
        while time.time() - t0 < secs:
            m = live(jid)
            if pred(m):
                return m
            time.sleep(0.5)
        return m

    def stop(jid):
        return requests.post(f"{BASE}/jobs/{jid}/stop", headers=OPH, timeout=10).status_code

    def resume(jid):
        return requests.post(f"{BASE}/jobs/{jid}/resume-interrupted", headers=OPH, timeout=10)

    def restart():
        must_be_fake()
        old = listener()
        info("restarting the fake instance")
        p = subprocess.run(["./start_fake.sh"], cwd=os.path.dirname(os.path.abspath(__file__)), env=dict(os.environ), capture_output=True, text=True, timeout=120)
        if p.returncode != 0:
            print("ABORT: the fake instance did not restart:", p.stdout[-300:])
            sys.exit(2)
        new = listener()
        if not old or not new or set(old) & set(new):
            print("ABORT: the process on port 8001 did not change:", old, new)
            sys.exit(2)

    end = lambda m: m.get("status") in ("done", "failed", "awaiting_approval")

    # S1
    o = len(outbox())
    a = new_job("Prova stop S1")
    sc = stop(a)
    m = wait(a, lambda x: x.get("status") == "stopped" or end(x), 300)
    time.sleep(1)
    check("S1a stop accepted and the job stops (memory)", sc == 200 and m.get("status") == "stopped", (sc, m.get("status")))
    check("S1b job_meta.json says stopped", meta(a).get("status") == "stopped", meta(a).get("status"))
    check("S1c no clip was paid", clip_calls(o) == 0, clip_calls(o))
    time.sleep(5)
    told = [e for e in outbox()[o:] if e.get("kind") == "email" and "Job partner fermato" in str(e.get("subject"))]
    check("S1d no stop alert for a manual job (2026-12-01; T4 of fake_failure_paths.py is the positive control)", not told, told)

    # S2
    o = len(outbox())
    restart()
    time.sleep(5)
    check("S2a after a restart the job is still stopped", live(a).get("status") == "stopped" and meta(a).get("status") == "stopped", (live(a).get("status"), meta(a).get("status")))
    time.sleep(20)   # the recovery mail leaves some seconds after the start, and its body is encoded: look for its subject, not for the job id
    check("S2b no recovery mail after the restart (no other job was running)", recovery_mails(o) == 0, recovery_mails(o))

    # S3
    o = len(outbox())
    r = resume(a)
    m = wait(a, end, 900)
    d = meta(a)
    out = Path(d.get("output_path") or "/nonexistent")
    check("S3a resume accepted, the job reaches done with a video", r.status_code == 200 and d.get("status") == "done" and out.is_file() and out.stat().st_size > 0, (r.status_code, d.get("status")))
    check("S3b cancel_requested is gone", "cancel_requested" not in d, d.get("cancel_requested"))
    check(f"S3c {N} clip calls", clip_calls(o) == N, clip_calls(o))

    # S4
    o = len(outbox())
    b = new_job("Prova stop S4")
    wait(b, lambda x: "video clip 2 of" in str(x.get("message")) or end(x), 600)
    sc = stop(b)
    m = wait(b, lambda x: x.get("status") == "stopped" or end(x), 600)
    time.sleep(1)
    kept, paid = clips(b), clip_calls(o)
    check("S4a stopped on disk with some clips ready, not all", sc == 200 and meta(b).get("status") == "stopped" and 0 < len(kept) < N, (sc, meta(b).get("status"), len(kept)))
    check("S4b one clip call for each clip kept", paid == len(kept), (paid, len(kept)))
    restart()
    time.sleep(5)
    check("S4c after a restart: still stopped, same clips", meta(b).get("status") == "stopped" and live(b).get("status") == "stopped" and clips(b) == kept, (meta(b).get("status"), live(b).get("status"), len(clips(b))))
    o = len(outbox())
    r = resume(b)
    m = wait(b, end, 900)
    check("S4d resume reaches done", r.status_code == 200 and meta(b).get("status") == "done", (r.status_code, meta(b).get("status")))
    check("S4e resume pays only the missing clips", clip_calls(o) == N - len(kept), (clip_calls(o), N - len(kept)))
    now_clips = clips(b)
    check("S4f the clips made before the stop are not rewritten (same bytes, same time)", kept and all(now_clips.get(k) == v for k, v in kept.items()), sorted(kept))

    # S5
    o = len(outbox())
    c = new_job("Prova senza stop S5")
    wait(c, end, 900)
    check("S5 a job never stopped: done, as many clip calls as scenes", meta(c).get("status") == "done" and clip_calls(o) == N, (meta(c).get("status"), clip_calls(o)))

    # S6 (positive control for S2b)
    e = new_job("Prova riavvio S6")
    wait(e, lambda x: "video clip 2 of" in str(x.get("message")) or end(x), 600)
    running = live(e).get("status") == "running"
    o = len(outbox())
    restart()
    time.sleep(25)
    check("S6 restart while a job is running: interrupted and ONE recovery mail", running and meta(e).get("status") == "interrupted" and recovery_mails(o) == 1,
          (running, meta(e).get("status"), recovery_mails(o)))

    bad = [n for n, ok in ff.RES if not ok]
    print(f"\n{len(ff.RES) - len(bad)} PASS / {len(bad)} FAIL   jobs: {a} {b} {c} {e}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
