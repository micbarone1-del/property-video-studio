"""fake_rework_stop.py - "stop" during a REWORK, on the FAKE instance (port 8001, zero cost). 2026-12-02 (register blocks 118 and 122).

Start the fake instance first, then (same environment):   python3 -u fake_rework_stop.py        (a few minutes; no restart)

  R0  a finished job (3 scenes)                       -> done with a final video
  R1  POST /stop on a job that is not running         -> 409, nothing saved
  R2  "Rifai" on 3 scenes, stop while clip 1 is made  -> awaiting_approval, 1 clip call only, final video NOT rebuilt, 2 attempts given back
  R3  the page/API answer of the stop                 -> says that the clip already sent finishes and is paid
  R4  a new "Rifai" on 1 scene after that stop        -> the old request does not stop it: 1 clip call, done, video rebuilt
  R5  a manual job: no partner stop alert             (the partner case is covered by test_rework_stop.py RW27)
A "clip call" is any paid video generation: direct Luma or a fal image-to-video fallback.
Refuses to run unless port 8001 is a fake instance that uses PVS_JOBS_DIR, with UVICORN_HOST=127.0.0.1 and UI_ACCESS_KEY set. Deletes nothing.
"""
import io, os, sys, json, time, random, hashlib
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fake_failure_paths import JOBS, BASE, OPH, check, info, outbox, set_faults, RES

N = 3


def meta(jid):
    return json.loads((JOBS / jid / "job_meta.json").read_text())


def clip_calls(since):
    def video(e):
        ep = str(e.get("endpoint"))
        return e.get("kind") == "luma_create" or (e.get("kind") == "fal_subscribe" and ("image-to-video" in ep or "lyra" in ep))
    return sum(1 for e in outbox()[since:] if video(e))


def main():
    import requests
    from PIL import Image, ImageDraw
    if os.getenv("UVICORN_HOST") != "127.0.0.1" or not os.getenv("UI_ACCESS_KEY") or not os.getenv("PVS_JOBS_DIR") or not os.getenv("PVS_FAKE_DIR"):
        print("ABORT: set UVICORN_HOST=127.0.0.1, UI_ACCESS_KEY, PVS_JOBS_DIR and PVS_FAKE_DIR (same environment as the instance)")
        return 2
    if requests.get(BASE + "/health", timeout=5).json().get("fake_providers") is not True:
        print("ABORT: port 8001 is not a fake instance")
        return 2

    def live(jid):
        return requests.get(f"{BASE}/jobs/{jid}", headers=OPH, timeout=10).json()

    def wait(jid, pred, secs):
        t0, m = time.time(), {}
        while time.time() - t0 < secs:
            m = live(jid)
            if pred(m):
                return m
            time.sleep(0.3)
        return m

    def final_sig(jid):
        p = meta(jid).get("output_path")
        if not p or not Path(p).is_file():
            return None
        return (hashlib.sha256(Path(p).read_bytes()).hexdigest(), Path(p).stat().st_mtime_ns)

    def redo(jid, scene_ids):
        conf = meta(jid)["scenes_config"]
        return requests.post(f"{BASE}/jobs/{jid}/scenes/redo-batch", headers=OPH, timeout=30,
                             data={"scenes_config": json.dumps(conf), "redo_scene_ids": json.dumps(scene_ids)})

    set_faults({})
    # R0
    files, conf = [], []
    for i in range(N):
        r = random.Random(time.time() + i)
        im = Image.new("RGB", (1920, 1080), tuple(r.randint(90, 220) for _ in range(3)))
        d = ImageDraw.Draw(im)
        for _ in range(40):
            x, y = r.randint(0, 1700), r.randint(0, 900)
            d.rectangle([x, y, x + 200, y + 150], fill=tuple(r.randint(0, 255) for _ in range(3)))
        b = io.BytesIO(); im.save(b, "JPEG", quality=92)
        files.append(("images", (f"{i}.jpg", b.getvalue(), "image/jpeg")))
        conf.append({"room_type": "living", "duration": 5})
    r = requests.post(BASE + "/jobs/", headers=OPH, files=files, timeout=120,
                      data={"config": json.dumps(conf), "property_name": "Prova stop rework", "model_tier": "luma"})
    r.raise_for_status()
    jid = r.json()["job_id"]
    if not (JOBS / jid / "job_meta.json").is_file():
        print("ABORT: the instance does not use PVS_JOBS_DIR")
        return 2
    m = wait(jid, lambda x: x.get("status") in ("done", "failed", "awaiting_approval"), 600)
    if m.get("status") == "awaiting_approval":   # the fake QC flagged something: approve everything, the video is assembled
        requests.post(f"{BASE}/jobs/{jid}/approve", headers=OPH, timeout=30,
                      data={"approval": json.dumps({"approved_scenes": list(range(N)), "redo_scenes": []})})
        m = wait(jid, lambda x: x.get("status") in ("done", "failed"), 300)
    sig0 = final_sig(jid)
    check("R0 a finished job with a final video", m.get("status") == "done" and sig0 is not None, (m.get("status"), sig0))
    if m.get("status") != "done":
        return 1
    ids = [s["scene_id"] for s in meta(jid)["scenes_config"]]

    # R1
    r1 = requests.post(f"{BASE}/jobs/{jid}/stop", headers=OPH, timeout=10)
    check("R1 stop refused on a job that is not running (409), nothing saved", r1.status_code == 409 and "cancel_requested" not in meta(jid),
          (r1.status_code, r1.text[:200]))

    # R2
    o = len(outbox())
    set_faults({"luma_direct": ["slow:12"]})   # the first clip call takes 12 s: time to press stop while it is being made
    rr = redo(jid, ids)
    check("R2a the rework of 3 scenes starts", rr.status_code == 200, (rr.status_code, rr.text[:200]))
    m = wait(jid, lambda x: "clip 1/" in str(x.get("message")), 120)
    rs = requests.post(f"{BASE}/jobs/{jid}/stop", headers=OPH, timeout=10)
    ans = rs.json() if rs.headers.get("content-type", "").startswith("application/json") else {}
    check("R2b stop accepted while clip 1 is being made", rs.status_code == 200 and "clip 1/" in str(m.get("message")), (rs.status_code, m.get("message")))
    check("R3 the answer says the clip already sent finishes and is paid", "si paga" in str(ans.get("message")), ans)
    m = wait(jid, lambda x: x.get("status") in ("done", "failed", "awaiting_approval"), 300)
    time.sleep(3)
    md = meta(jid)
    check("R2c the job waits for the operator (awaiting_approval), on disk too, with a 'fermato' message",
          m.get("status") == "awaiting_approval" and md.get("status") == "awaiting_approval" and "fermato" in str(md.get("message")),
          (m.get("status"), md.get("status"), md.get("message")))
    check("R2d only ONE clip was paid (the one in progress), no retry", clip_calls(o) == 1, clip_calls(o))
    check("R2e the final video was NOT rebuilt", final_sig(jid) == sig0, (final_sig(jid), sig0))
    rc = md.get("rework_counts") or {}
    check("R2f budget: the clip made counts, the 2 scenes not started are given back", rc.get(ids[0]) == 1 and rc.get(ids[1], 0) == 0 and rc.get(ids[2], 0) == 0, rc)
    check("R2g the stop request is still recorded until a new operation (expected)", md.get("cancel_requested") is True, md.get("cancel_requested"))

    # R4
    set_faults({})
    o = len(outbox())
    rr = redo(jid, [ids[1]])
    check("R4a a new rework of 1 scene starts", rr.status_code == 200, (rr.status_code, rr.text[:200]))
    m = wait(jid, lambda x: x.get("status") in ("done", "failed", "awaiting_approval"), 300)
    time.sleep(3)
    md = meta(jid)
    check("R4b the old stop request does not stop it: 1 clip call", clip_calls(o) == 1, clip_calls(o))
    check("R4c the old request is gone", "cancel_requested" not in md, md.get("cancel_requested"))
    check("R4d the job ends as a normal rework (done, video rebuilt) or parks for the QC, never stopped",
          (md.get("status") == "done" and final_sig(jid) != sig0) or (md.get("status") == "awaiting_approval" and "fermato" not in str(md.get("message"))),
          (md.get("status"), md.get("message")))

    # R5
    told = [e for e in outbox() if e.get("kind") == "email" and "partner fermato" in str(e.get("subject")) and jid in json.dumps(e)]
    check("R5 no partner stop alert for a manual job", not told, told)

    bad = [n for n, ok in RES if not ok]
    print(f"\nRESULT: {len(RES) - len(bad)} PASS / {len(bad)} FAIL  (job {jid})")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
