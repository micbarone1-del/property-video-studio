"""fake_stop_resume.py - "stop" during the FIRST generation, on the FAKE instance (port 8001, zero cost). 2026-12-01 (LETTURA A, docs/registro.md).

Start the fake instance first, then (same environment):   python3 -u fake_stop_resume.py        (several minutes; restarts the instance twice)

  S1  stop before the first clip               -> status "stopped" in job_meta.json, no clip paid
  S2  restart of the instance                  -> still "stopped" (not "interrupted"), no recovery mail (no other job may be running)
  S3  POST resume-interrupted                  -> done with a final video, cancel_requested gone, one clip call per scene
  S4  stop while a clip is being generated     -> "stopped" on disk, finished clips kept (also after a restart); resume pays ONLY the missing clips
  S5  a job that is never stopped              -> done, one clip call per scene
Refuses to run unless /health says fake_providers true. Deletes nothing.
"""
import io, os, sys, json, time, random, hashlib, subprocess
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake_failure_paths as ff
from fake_failure_paths import JOBS, BASE, OPH, check, info, outbox

N = 3   # scenes per job


def meta(jid):
    return json.loads((JOBS / jid / "job_meta.json").read_text())


def clip_calls(since):
    return sum(1 for e in outbox()[since:] if e.get("kind") == "luma_create")


def clips(jid):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((JOBS / jid / "clips").glob("scene_*.mp4")) if p.stat().st_size > 0}


def main():
    import requests
    from PIL import Image, ImageDraw
    if requests.get(BASE + "/health", timeout=5).json().get("fake_providers") is not True:
        print("ABORT: port 8001 is not a fake instance")
        return 2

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
        return r.json()["job_id"]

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
        info("restarting the fake instance")
        p = subprocess.run(["./start_fake.sh"], cwd=os.path.dirname(os.path.abspath(__file__)), env=dict(os.environ), capture_output=True, text=True, timeout=120)
        if p.returncode != 0:
            print("ABORT: the fake instance did not restart:", p.stdout[-300:])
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

    # S2
    o = len(outbox())
    restart()
    time.sleep(5)
    check("S2a after a restart the job is still stopped", live(a).get("status") == "stopped" and meta(a).get("status") == "stopped", (live(a).get("status"), meta(a).get("status")))
    time.sleep(20)   # the recovery mail leaves some seconds after the start, and its body is encoded: look for its subject, not for the job id
    alerts = [e for e in outbox()[o:] if e.get("kind") == "email" and "Riavvio:" in str(e.get("subject"))]
    check("S2b no recovery mail after the restart (no other job was running)", not alerts, f"{len(alerts)} mail")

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
    wait(b, lambda x: "video clip 1 of" in str(x.get("message")) or end(x), 600)
    sc = stop(b)
    m = wait(b, lambda x: x.get("status") == "stopped" or end(x), 600)
    time.sleep(1)
    kept, paid = clips(b), clip_calls(o)
    check("S4a stopped on disk with some clips ready, not all", sc == 200 and meta(b).get("status") == "stopped" and 0 < len(kept) < N, (sc, meta(b).get("status"), len(kept)))
    check("S4b one clip call for each clip kept", paid == len(kept), (paid, len(kept)))
    restart()
    time.sleep(5)
    check("S4c after a restart: still stopped, same clips", meta(b).get("status") == "stopped" and clips(b) == kept, (meta(b).get("status"), len(clips(b))))
    o = len(outbox())
    r = resume(b)
    m = wait(b, end, 900)
    check("S4d resume reaches done", r.status_code == 200 and meta(b).get("status") == "done", (r.status_code, meta(b).get("status")))
    check("S4e resume pays only the missing clips", clip_calls(o) == N - len(kept), (clip_calls(o), N - len(kept)))
    now_clips = clips(b)
    check("S4f the clips made before the stop are unchanged", kept and all(now_clips.get(k) == v for k, v in kept.items()), sorted(kept))

    # S5
    o = len(outbox())
    c = new_job("Prova senza stop S5")
    wait(c, end, 900)
    check("S5 a job never stopped: done, one clip call per scene", meta(c).get("status") == "done" and clip_calls(o) == N, (meta(c).get("status"), clip_calls(o)))

    bad = [n for n, ok in ff.RES if not ok]
    print(f"\n{len(ff.RES) - len(bad)} PASS / {len(bad)} FAIL   jobs: {a} {b} {c}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
