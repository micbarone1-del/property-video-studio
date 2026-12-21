"""test_save_failed.py - 2026-12-21 (F8, register 304): a failed job save is retried every minute and told to the operator ONCE.
The REAL _save_job and _save_failed_tick with a temporary jobs folder; the disk write is made to fail on purpose; the notification is a fake.
No network, no cost. Run: venv/bin/python test_save_failed.py

SF1 a failed save is recorded (in-memory job unchanged), no mail yet
SF2 the tick retries; still failing -> ONE mail naming the job, with "Non riavviare"
SF3 next tick, still failing -> no second mail
SF4 the disk works again -> the tick saves it, the record is gone, job_meta.json holds the new state
SF5 a failure that heals at the first retry -> no mail at all
SF6 two jobs failing together -> ONE mail listing both
SF7 the mail could not be sent -> not sent again every minute (the operator page already has it); name escaped
SF8 a job removed from memory while failing -> dropped, no mail
"""
import asyncio, json, os, sys, tempfile, types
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
TMP = Path(tempfile.mkdtemp(prefix="savefailed_"))
(TMP / "data").mkdir(parents=True)
os.environ["PVS_DATA_DIR"] = str(TMP / "data")
os.environ["PVS_JOBS_DIR"] = str(TMP / "jobs")
import api_server as A
A.JOBS_DIR = TMP / "jobs"; A.JOBS_DIR.mkdir(exist_ok=True)

res = []
def check(name, ok, info=""):
    res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  -> " + str(info)[:400]))

MAILS = []
MAIL_OK = [True]
async def fake_notify(job_id, event, subject, body_html, push_message, **k):
    MAILS.append({"job_id": job_id, "subject": subject, "body": body_html, "push": push_message, "kind": k.get("kind")}); return MAIL_OK[0]
A._notify_operator = fake_notify

real_write = A._atomic_write_json
BROKEN = set()
def write(path, obj):
    if Path(path).parent.name in BROKEN:
        raise OSError(28, "No space left on device")
    return real_write(path, obj)
A._atomic_write_json = write
run = asyncio.run
def meta(jid): return json.loads((A.JOBS_DIR / jid / "job_meta.json").read_text())

# SF1
A.JOBS["j1"] = {"status": "awaiting_approval", "property_name": "Villa Test"}
A._save_job("j1")
BROKEN.add("j1"); A.JOBS["j1"]["status"] = "done"; A._save_job("j1")
check("SF1 failure recorded, in-memory job unchanged, no mail yet",
      "j1" in A._SAVE_FAILED and A.JOBS["j1"]["status"] == "done" and meta("j1")["status"] == "awaiting_approval" and MAILS == [], (A._SAVE_FAILED, MAILS))

# SF2
run(A._save_failed_tick())
check("SF2 still failing at the tick -> one mail naming the job",
      len(MAILS) == 1 and "Villa Test" in MAILS[0]["body"] and "Non riavviare" in MAILS[0]["body"] and MAILS[0]["kind"] == "save_failed" and MAILS[0]["job_id"] == "j1", MAILS)

# SF3
A._save_job("j1"); run(A._save_failed_tick())
check("SF3 still failing -> no second mail", len(MAILS) == 1, MAILS)

# SF4
BROKEN.discard("j1"); run(A._save_failed_tick())
check("SF4 disk back -> saved by the tick, record gone", "j1" not in A._SAVE_FAILED and meta("j1")["status"] == "done" and len(MAILS) == 1, (A._SAVE_FAILED, len(MAILS)))

# SF5
A.JOBS["j2"] = {"status": "draft", "property_name": "Casa Due"}
BROKEN.add("j2"); A._save_job("j2"); BROKEN.discard("j2")
run(A._save_failed_tick())
check("SF5 heals at the first retry -> no mail", "j2" not in A._SAVE_FAILED and len(MAILS) == 1 and meta("j2")["status"] == "draft", (A._SAVE_FAILED, MAILS))

# SF6
MAILS.clear()
for j in ("j3", "j4"):
    A.JOBS[j] = {"status": "done", "property_name": "Prop " + j}; BROKEN.add(j); A._save_job(j)
run(A._save_failed_tick())
check("SF6 two jobs -> ONE mail listing both", len(MAILS) == 1 and "Prop j3" in MAILS[0]["body"] and "Prop j4" in MAILS[0]["body"] and MAILS[0]["job_id"] is None, MAILS)
for j in ("j3", "j4"): BROKEN.discard(j)
run(A._save_failed_tick())

# SF7
MAILS.clear(); MAIL_OK[0] = False
A.JOBS["j5"] = {"status": "done", "property_name": "Casa <b>Cinque</b>"}; BROKEN.add("j5"); A._save_job("j5")
run(A._save_failed_tick()); run(A._save_failed_tick()); MAIL_OK[0] = True
check("SF7 mail not sent -> not retried every minute (operator page has it); name escaped",
      len(MAILS) == 1 and "&lt;b&gt;Cinque" in MAILS[0]["body"] and A._SAVE_FAILED["j5"]["reported"] is True, MAILS)
BROKEN.discard("j5"); run(A._save_failed_tick())

# SF8
MAILS.clear()
A.JOBS["j6"] = {"status": "done"}; BROKEN.add("j6"); A._save_job("j6"); del A.JOBS["j6"]
run(A._save_failed_tick())
check("SF8 job removed from memory -> dropped, no mail", "j6" not in A._SAVE_FAILED and MAILS == [], (A._SAVE_FAILED, MAILS))

print("RESULT: %d PASS / %d FAIL" % (sum(res), len(res) - sum(res)))
sys.exit(0 if all(res) else 1)
