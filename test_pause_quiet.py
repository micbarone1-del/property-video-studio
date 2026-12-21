"""test_pause_quiet.py - 2026-12-20 (F5, register 297, Michele: "durante la pausa non vale la pena mandare tutte queste email").
During a generation pause the automatic start does not try to start partner drafts (before: start_generation_for_draft refused each one with
423 every minute, a warning each time), the drafts show "generazione in pausa" once, and the "Bozza partner ferma" alert is not sent during
the pause nor for DRAFT_STALL_MINUTES after the resume. The REAL server functions with a temporary data and jobs folder and a temporary
pause file; the start, the mail and the release ticks are fakes. No network, no cost. Run: venv/bin/python test_pause_quiet.py

PQ1 paused, auto start on: no start call, the partner draft shows "generazione in pausa" (waiting), a second tick does not rewrite it
PQ2 paused: no "Bozza partner ferma" alert for a draft 3 h old
PQ3 resumed 10 min ago: still no alert (the drafts get the usual time to start)
PQ4 resumed 2 h ago: the alert is sent as before (one)
PQ5 not paused: the tick starts the draft through the same path as before
PQ6 pause / resume endpoints: resume writes resumed_at, pause clears it
PQ7 a refused or held draft keeps its state during the pause; a daily-cap draft keeps cap_alerted
PQ8 a second resume does not move resumed_at
PQ9 a draft older than PVS_AUTO_START_NOT_BEFORE is not marked
PQ10-PQ11 one reminder mail a day while paused (register 299)
PQ12-PQ13 the pause for the pages (red full page) and the wiring
"""
import asyncio, os, sys, tempfile, types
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
TMP = Path(tempfile.mkdtemp(prefix="pausequiet_"))
(TMP / "data").mkdir(parents=True)
os.environ["PVS_DATA_DIR"] = str(TMP / "data")
os.environ["PVS_JOBS_DIR"] = str(TMP / "jobs")
os.environ["PVS_AUTO_START"] = "1"
os.environ.pop("PVS_AUTO_START_NOT_BEFORE", None)
import api_server as A
import auto_start as AU
A.JOBS_DIR = TMP / "jobs"; A.JOBS_DIR.mkdir(exist_ok=True)
A.GENERATION_PAUSE_FILE = TMP / "generation_pause.json"     # never the real file

res = []
def check(name, ok, info=""):
    res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  -> " + str(info)[:400]))

STARTS, ALERTS = [], []
async def fake_start(jid, bt, luma_resolution=None):
    STARTS.append(jid); A.JOBS[jid]["status"] = "queued"
A.start_generation_for_draft = fake_start
async def fake_notify(job_id, event, *a, **k):
    ALERTS.append((job_id, event)); return True
A._notify_operator = fake_notify
async def noop(*a, **k): return None
A._auto_release_tick = noop; A._release_ready_tick = noop; A._expire_pronunciation_holds = noop
AU.decide = lambda jobs, now, chk, **k: [{"job_id": j, "action": "start", "reason": "test"} for j, x in jobs.items()
                                          if x.get("source") == "relinx" and x.get("status") == "draft"
                                          and (x.get("auto_start") or {}).get("state") not in ("refused", "held", "started")]
run = asyncio.run

def draft(jid, hours_old=3, **extra):
    t = (datetime.utcnow() - timedelta(hours=hours_old)).isoformat()
    A.JOBS[jid] = {"source": "relinx", "status": "draft", "created_at": t, "draft_at": t, "property_name": jid, **extra}
    (A.JOBS_DIR / jid).mkdir(exist_ok=True)

def set_pause(state):
    import json
    A.GENERATION_PAUSE_FILE.write_text(json.dumps(state))

# PQ1
draft("d1")
run(A.pause_generation("test"))
run(A._auto_start_tick())
st1 = dict(A.JOBS["d1"].get("auto_start") or {})
run(A._auto_start_tick())
check("PQ1 paused: no start, draft shows 'generazione in pausa' once",
      STARTS == [] and st1.get("state") == "waiting" and st1.get("reason") == "generazione in pausa" and A.JOBS["d1"]["auto_start"] == st1, (STARTS, st1))

# PQ2
run(A._stalled_draft_tick(AU))
check("PQ2 paused: no stalled-draft alert", ALERTS == [], ALERTS)

# PQ3
set_pause({"paused": False, "message": "", "paused_at": None, "resumed_at": (datetime.utcnow() - timedelta(minutes=10)).isoformat()})
run(A._stalled_draft_tick(AU))
check("PQ3 resumed 10 min ago: still no alert", ALERTS == [], ALERTS)

# PQ4
set_pause({"paused": False, "message": "", "paused_at": None, "resumed_at": (datetime.utcnow() - timedelta(hours=2)).isoformat()})
run(A._stalled_draft_tick(AU))
check("PQ4 resumed 2 h ago: the alert is sent as before (one)", ALERTS == [("d1", "Draft stalled")], ALERTS)

# PQ5
run(A._auto_start_tick())
check("PQ5 not paused: the draft is started through the same path", STARTS == ["d1"] and A.JOBS["d1"]["auto_start"]["state"] == "started", (STARTS, A.JOBS["d1"].get("auto_start")))

# PQ6
s_res = run(A.resume_generation())
s_pau = run(A.pause_generation("x"))
check("PQ6 resume writes resumed_at, pause clears it", bool(s_res.get("resumed_at")) and s_pau.get("resumed_at") is None and s_pau["paused"] is True, (s_res, s_pau))

# PQ8 a second resume does not move resumed_at
r1 = run(A.resume_generation()); r2 = run(A.resume_generation())
check("PQ8 a second resume keeps the first resumed_at", r1.get("resumed_at") and r2.get("resumed_at") == r1.get("resumed_at"), (r1, r2))
run(A.pause_generation("x"))

# PQ9 a draft older than PVS_AUTO_START_NOT_BEFORE is not marked (decide never starts it)
os.environ["PVS_AUTO_START_NOT_BEFORE"] = (datetime.utcnow() - timedelta(hours=1)).isoformat()
draft("old1", hours_old=5)
run(A._auto_start_tick())
check("PQ9 a draft before PVS_AUTO_START_NOT_BEFORE is left as it was", "auto_start" not in A.JOBS["old1"], A.JOBS["old1"].get("auto_start"))
os.environ.pop("PVS_AUTO_START_NOT_BEFORE")

# PQ7 (still paused)
draft("r1", auto_start={"state": "refused", "reason": "C3"})
draft("h1", auto_start={"state": "held", "reason": "dup"})
draft("c1", auto_start={"state": "waiting", "reason": "daily cap 100", "cap_alerted": True})
run(A._auto_start_tick())
check("PQ7 refused / held keep their state; a daily-cap draft keeps cap_alerted",
      A.JOBS["r1"]["auto_start"]["state"] == "refused" and A.JOBS["h1"]["auto_start"]["state"] == "held"
      and A.JOBS["c1"]["auto_start"].get("cap_alerted") is True and A.JOBS["c1"]["auto_start"]["reason"] == "generazione in pausa"
      and STARTS == ["d1"], (A.JOBS["r1"].get("auto_start"), A.JOBS["h1"].get("auto_start"), A.JOBS["c1"].get("auto_start"), STARTS))

# PQ10-PQ12 (register 299): one reminder a day while paused; the pause for the pages
import maintenance_scheduler as MS
MAILS = []
MS.send_notification = lambda subject, body, **k: (MAILS.append((subject, body, k.get("kind"))), {"email": True, "push": False})[1]
set_pause({"paused": True, "message": "Luma <down>", "paused_at": (datetime.utcnow() - timedelta(hours=2)).isoformat()})
run(A._pause_reminder_tick())
ok_quiet = MAILS == []
set_pause({"paused": True, "message": "Luma <down>", "paused_at": (datetime.utcnow() - timedelta(hours=25)).isoformat()})
run(A._pause_reminder_tick()); run(A._pause_reminder_tick())
check("PQ10 paused 2 h: no reminder; paused 25 h: ONE reminder, not a second one in the next tick",
      ok_quiet and len(MAILS) == 1 and MAILS[0][2] == "pause_reminder" and "25" in MAILS[0][0] and "&lt;down&gt;" in MAILS[0][1], MAILS)
st = A._get_generation_pause_state()
st["reminded_at"] = (datetime.utcnow() - timedelta(hours=25)).isoformat(); set_pause(st)
run(A._pause_reminder_tick())
run(A.resume_generation()); run(A._pause_reminder_tick())
check("PQ11 a day after the last reminder: one more; after the resume: none", len(MAILS) == 2, MAILS)
run(A.pause_generation("test pagina"))
pp = A._generation_pause_payload()
check("PQ12 the pause for the pages: paused, message, hours, partner drafts waiting; not paused -> paused False",
      pp.get("paused") is True and pp.get("message") == "test pagina" and pp.get("hours") is not None and isinstance(pp.get("partner_drafts"), int)
      and (run(A.resume_generation()) or True) and A._generation_pause_payload() == {"paused": False}, pp)
src = open("api_server.py", encoding="utf-8").read(); op = open("operator_page.html", encoding="utf-8").read(); ui = open("ui.html", encoding="utf-8").read()
check("PQ13 wiring: status carries the pause, the loop calls the reminder, both pages turn red and poll",
      '"pause": _generation_pause_payload()' in src and "await _pause_reminder_tick()" in src and op.count("paintPause(d.pause)") == 2
      and "body.all-stopped" in op and "all-stopped" in ui and "setInterval(checkGenerationPauseStatus" in ui)

print("RESULT: %d PASS / %d FAIL" % (sum(res), len(res) - sum(res)))
sys.exit(0 if all(res) else 1)
