"""test_manual_retention.py - 2026-12-22 (register 317): videos of manual jobs removed after 30 idle days; not-approved ones warned first.
The REAL retention_policy.select_expired_manual and api_server._manual_video_retention on a temporary jobs folder; ages are set with the
file mtime; the notification is a fake. No network, no cost. Run: venv/bin/python test_manual_retention.py

MR1 done manual job idle 31 days: every *.mp4 and preview_cache/ removed; images/, enhanced/, audio, job_meta.json stay; marked, message
MR2 done manual job idle 29 days: untouched
MR3 partner (relinx) job idle 60 days: untouched by this rule
MR4 "tieni" job and a running job idle 60 days: untouched
MR5 draft with no video idle 60 days: nothing selected, not marked
MR6 awaiting_approval idle 24 days: ONE warning naming it, marked warned, nothing removed
MR7 next run the same day: no second warning, nothing removed
MR8 warned 8 days ago, untouched since: videos removed, "not approved" notice
MR9 warned 8 days ago but touched after the warning: not removed, warned again
MR10 awaiting_approval idle 40 days never warned (the 3 old test jobs): warned, NOT removed at once
MR11 a job whose videos were removed: every operation refused (_acquire_job_lock)
MR12 a job locked by a running operation: skipped this run
MR13 already-removed job: not selected again (the partner rule never touches it: photos stay)
MR14 (review) a removal cut short (a video left after the mark): finished on the next run, no new notice
MR15 (review) an operation takes the lock between the check and the mark: mark undone, nothing removed
MR16 (review) approve on a removed job: 410 with the message, before the rework gate
MR17 (review) the warning on the operator page closes when the job is approved or its videos removed
MR18 (review) "tieni" pressed after the selection: not removed
MR19 (Opus PR 120) the removal mark cannot be saved: mark undone, nothing removed (a restart would reopen the job)
MR20 (Opus PR 120) the video of a removed job answers 410 with the message (was 500)
"""
import json, os, sys, tempfile, time, types
from datetime import datetime, timedelta
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import fastapi  # noqa
except Exception:
    print("SKIPPED (fastapi not installed here: run it with the venv)"); sys.exit(0)
for name in ("fal_client",):
    if name not in sys.modules:
        try: __import__(name)
        except Exception: sys.modules[name] = types.ModuleType(name)
TMP = Path(tempfile.mkdtemp(prefix="manualret_"))
(TMP / "data").mkdir(parents=True)
os.environ["PVS_DATA_DIR"] = str(TMP / "data")
os.environ["PVS_JOBS_DIR"] = str(TMP / "jobs")
import api_server as A
import retention_policy as R
import maintenance_scheduler as M
A.JOBS_DIR = TMP / "jobs"; A.JOBS_DIR.mkdir(exist_ok=True)

res = []
def check(name, ok, info=""):
    res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  -> " + str(info)[:500]))

MAILS = []
def fake_send(subject, body, **k):
    MAILS.append({"subject": subject, "body": body, **k}); return {"email": True, "push": True}
M.send_notification = fake_send

def age(jid, days):
    t = time.time() - days * 86400
    os.utime(A.JOBS_DIR / jid / "job_meta.json", (t, t))

def make(jid, days, status="done", **extra):
    d = A.JOBS_DIR / jid
    for sub in ("clips", "images", "enhanced", "audio", "preview_cache"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    if status != "draft":
        (d / "clips" / "scene_000.mp4").write_bytes(b"v" * 100)
        (d / "clips" / "sc_1.mp4").write_bytes(b"v" * 100)
        (d / "Casa_final.mp4").write_bytes(b"f" * 100)
        (d / "preview_cache" / "p.mp4").write_bytes(b"p")
    (d / "images" / "scene_000.jpg").write_bytes(b"i")
    (d / "enhanced" / "scene_000.jpg").write_bytes(b"e")
    (d / "audio" / "a.mp3").write_bytes(b"a")
    A.JOBS[jid] = {"status": status, "property_name": "Casa " + jid, **extra}
    A._save_job(jid); age(jid, days)

def run():
    return A._manual_video_retention(R)

def mp4s(jid): return sorted(p.name for p in (A.JOBS_DIR / jid).rglob("*.mp4"))
def kept(jid):
    d = A.JOBS_DIR / jid
    return all((d / p).exists() for p in ("images/scene_000.jpg", "enhanced/scene_000.jpg", "audio/a.mp3", "job_meta.json"))

make("done31", 31)
make("done29", 29)
make("relinx60", 60, source="relinx", released=True)
make("keep60", 60, keep=True)
make("run60", 60, status="running")
make("draft60", 60, status="draft")
make("await24", 24, status="awaiting_approval")
make("await40", 40, status="awaiting_approval")
MAILS.clear()
removed, warned = run()

# MR1
check("MR1 done idle 31 days: videos removed, photos/audio/meta kept, marked",
      "done31" in removed and mp4s("done31") == [] and not (A.JOBS_DIR / "done31" / "preview_cache").exists() and kept("done31")
      and A.JOBS["done31"].get("video_removed_at") and "30 giorni" in A.JOBS["done31"]["message"]
      and json.loads((A.JOBS_DIR / "done31" / "job_meta.json").read_text()).get("video_removed_at"), (removed, mp4s("done31")))
# MR2-MR5
check("MR2 done idle 29 days untouched", "done29" not in removed and len(mp4s("done29")) == 4, mp4s("done29"))
check("MR3 partner job untouched", "relinx60" not in removed and len(mp4s("relinx60")) == 4)
check("MR4 tieni and running untouched", not ({"keep60", "run60"} & set(removed)) and len(mp4s("keep60")) == 4 and len(mp4s("run60")) == 4)
check("MR5 draft without video: not selected, not marked", "draft60" not in removed and not A.JOBS["draft60"].get("video_removed_at"))
# MR6 + MR10
warn_mails = [m for m in MAILS if m.get("kind") == "video_removal_warning"]
check("MR6 awaiting idle 24 days: one warning naming it, marked, nothing removed",
      "await24" in warned and len(warn_mails) == 1 and "Casa await24" in warn_mails[0]["body"] and "Tieni" in warn_mails[0]["body"]
      and A.JOBS["await24"].get("video_removal_warned_at") and len(mp4s("await24")) == 4, (warned, MAILS))
check("MR10 awaiting idle 40 days never warned: warned (same mail), NOT removed",
      "await40" in warned and "await40" not in removed and "Casa await40" in warn_mails[0]["body"] and len(mp4s("await40")) == 4, (warned, removed))
check("MR6b no 'removed' notice for done jobs", not [m for m in MAILS if m.get("kind") == "video_removed"], MAILS)
# MR7
MAILS.clear(); removed, warned = run()
check("MR7 same day again: no second warning, nothing removed", MAILS == [] and removed == [] and warned == [], (MAILS, removed, warned))

# MR8: await40 warned 8 days ago, untouched (warning time and mtime moved back together)
w = (datetime.utcnow() - timedelta(days=8)).isoformat()
A.JOBS["await40"]["video_removal_warned_at"] = w; A._save_job("await40"); age("await40", 8)
# MR9: await24 warned 8 days ago but touched 3 days ago
A.JOBS["await24"]["video_removal_warned_at"] = w; A._save_job("await24"); age("await24", 3)
MAILS.clear(); removed, warned = run()
gone = [m for m in MAILS if m.get("kind") == "video_removed"]
check("MR8 warned 8 days ago, untouched: removed, 'not approved' notice",
      "await40" in removed and mp4s("await40") == [] and kept("await40") and len(gone) == 1 and "Casa await40" in gone[0]["body"]
      and "non era stato approvato" in A.JOBS["await40"]["message"], (removed, MAILS))
check("MR9 touched after the warning: not removed, not warned again yet (idle 3 days)",
      "await24" not in removed and "await24" not in warned and len(mp4s("await24")) == 4, (removed, warned))
A.JOBS["await24"]["video_removal_warned_at"] = (datetime.utcnow() - timedelta(days=35)).isoformat(); A._save_job("await24"); age("await24", 24)
MAILS.clear(); removed, warned = run()   # warned 35 days ago, touched 24 days ago (after the warning)
check("MR9b idle again 24 days after the touch: warned again", "await24" in warned and "await24" not in removed, (removed, warned))

# MR11
check("MR11 removed job: operations refused", A._acquire_job_lock("done31", "redo_scene") is False)
# MR12
make("locked31", 31); A._JOB_LOCKS["locked31"] = {"locked": True, "since": "x", "operation": "rework"}
removed, warned = run()
check("MR12 locked job skipped", "locked31" not in removed and len(mp4s("locked31")) == 4 and not A.JOBS["locked31"].get("video_removed_at"))
A._JOB_LOCKS.pop("locked31")
# MR13
age("done31", 60)
sel = R.select_expired_manual(A.JOBS_DIR, A.JOBS)
check("MR13 removed job not selected again; partner rule ignores it",
      "done31" not in sel["remove"] and "done31" not in R.select_expired_partner(A.JOBS_DIR, A.JOBS) and kept("done31"), sel)

# MR14
(A.JOBS_DIR / "done31" / "clips" / "left.mp4").write_bytes(b"x")
MAILS.clear(); removed, warned = run()
check("MR14 cut-short removal finished, no new notice", mp4s("done31") == [] and MAILS == [] and kept("done31"), (mp4s("done31"), MAILS))
# MR15
make("race31", 31)
real_save = A._save_job
def save_and_lock(jid):
    real_save(jid)
    if jid == "race31" and A.JOBS["race31"].get("video_removed_at"):
        A._JOB_LOCKS["race31"] = {"locked": True, "since": "x", "operation": "redo"}
A._save_job = save_and_lock
removed, warned = run()
A._save_job = real_save; A._JOB_LOCKS.pop("race31", None)
check("MR15 lock taken after the check: mark undone, nothing removed",
      "race31" not in removed and len(mp4s("race31")) == 4 and not A.JOBS["race31"].get("video_removed_at")
      and not json.loads((A.JOBS_DIR / "race31" / "job_meta.json").read_text()).get("video_removed_at"), removed)
# MR16
import asyncio
from fastapi import HTTPException
try:
    asyncio.run(A.approve_job("await40", None, approval='{"approved_scenes": [0], "redo_scenes": []}')); code = None
except HTTPException as e:
    code, det = e.status_code, e.detail
check("MR16 approve on a removed job -> 410 with the message", code == 410 and "30 giorni" in det, code)
# MR17
import operator_inbox as OI
e = {"job_id": "x", "kind": "video_removal_warning"}
check("MR17 warning resolves on approval or removal, open while waiting",
      OI.is_resolved(e, {"status": "done"}) and OI.is_resolved(e, {"status": "awaiting_approval", "video_removed_at": "t"})
      and not OI.is_resolved(e, {"status": "awaiting_approval"}))
# MR18
make("keepl31", 31)
sel_real = R.select_expired_manual
def sel_then_keep(*a, **k):
    out = sel_real(*a, **k); A.JOBS["keepl31"]["keep"] = True; return out
R.select_expired_manual = sel_then_keep
removed, warned = run()
R.select_expired_manual = sel_real
check("MR18 tieni pressed after the selection: not removed", "keepl31" not in removed and len(mp4s("keepl31")) == 4, removed)

# MR19
make("savefail31", 31)
real_write = A._atomic_write_json
def write(path, obj):
    if Path(path).parent.name == "savefail31" and obj.get("video_removed_at"):
        raise OSError(28, "No space left on device")
    return real_write(path, obj)
A._atomic_write_json = write
removed, warned = run()
A._atomic_write_json = real_write
check("MR19 mark not saved: undone, nothing removed", "savefail31" not in removed and len(mp4s("savefail31")) == 4
      and not A.JOBS["savefail31"].get("video_removed_at") and "savefail31" in A._SAVE_FAILED, removed)
A._SAVE_FAILED.pop("savefail31", None)
# MR20
try:
    A._done_output_path("done31"); code = None
except HTTPException as e:
    code, det = e.status_code, e.detail
try:
    A._serve_job_video("done31", None, "output_path", "_video.mp4"); code2 = None
except HTTPException as e:
    code2 = e.status_code
check("MR20 removed job video (Guarda and Scarica) -> 410 with the message", code == 410 and "30 giorni" in det and code2 == 410, (code, code2))

print("RESULT: %d PASS / %d FAIL" % (sum(res), len(res) - sum(res)))
sys.exit(0 if all(res) else 1)
