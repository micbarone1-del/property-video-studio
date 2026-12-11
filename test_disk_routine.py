"""test_disk_routine.py - 2026-12-11 (register block 231, Michele): disk threshold routine in maintenance_scheduler.
70% warning with what takes space; from 80% test files then whole idle jobs (retention_policy via the server) until 65%;
90% pause of new generations, lifted only if the routine set it. Zero cost: disk usage, HTTP calls and the cleanup are stubbed;
nothing is deleted. Run: venv/bin/python test_disk_routine.py"""
import os, re, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import maintenance_scheduler as ms
import retention_policy as rp
res = []
def check(n, ok, info=""):
    ok = bool(ok); res.append(ok); print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"  -> {info}"))

CALLS = []
BACKUPS = []
def setup(pcts, paused=False, msg="", cleanup_jobs=0, fail=None):
    CALLS.clear()
    seq = list(pcts)
    state = {"paused": paused, "message": msg}
    def pct():
        return seq.pop(0) if len(seq) > 1 else seq[0]
    def scratch(include_open=False):   # block 236: open runs only at >= 90%
        CALLS.append("scratch_open" if include_open else "scratch"); return {"items_removed": 2, "reclaimed_mb": 300.0}
    def server():
        CALLS.append("server")
        if fail == "server": raise RuntimeError("down")
        return {"jobs": cleanup_jobs, "items": 0, "mb": 0.0}
    def pstate():
        CALLS.append("pstate")
        if fail == "pause": raise RuntimeError("down")
        return dict(state)
    def setp(p, m=""):
        CALLS.append(("set", p, m)); state.update(paused=p, message=m); return True
    ms.clean_test_scratch, ms._server_cleanup, ms._pause_state, ms._set_pause = scratch, server, pstate, setp
    ms.backups_beyond_minimum = lambda *a, **k: list(BACKUPS)
    ms._remove_backup = lambda p: (CALLS.append(("rm", p)), 1000.0)[1]
    return pct, state

pct, _ = setup([60.0])
r = ms.disk_pressure(pct)
check("D1 under 80%: nothing removed, no pause change, no message (only the pause state is read)", CALLS == ["pstate"] and r["steps"] == [] and ms.disk_pressure_message(r) is None, (CALLS, r))

pct, _ = setup([82.0, 64.0])
r = ms.disk_pressure(pct)
check("D2 at 82%: test files first; back at 64% (<= 65%) -> jobs NOT touched", CALLS == ["scratch", "pstate"] and [s["tier"] for s in r["steps"]] == [1] and r["end_pct"] == 64.0, (CALLS, r))

pct, _ = setup([82.0, 79.0, 70.0], cleanup_jobs=3)
r = ms.disk_pressure(pct)
check("D3 still above 65% after the test files (no backup beyond the minimum) -> tier 3+4 through the server (retention_policy), 3 jobs",
      CALLS == ["scratch", "server", "pstate"] and [x["tier"] for x in r["steps"]] == [1, 2, 3, 4] and r["steps"][3]["jobs"] == 3, (CALLS, r))
m = ms.disk_pressure_message(r)
check("D4 one message with before/after and what was removed", m and "da 82.0% a 70.0%" in m and "3 job rimossi" in m and "2 elementi, 300.0 MB" in m, m)

pct, st = setup([92.0, 91.0, 91.0])
r = ms.disk_pressure(pct)
check("D5 at 91% after the cleanup: new generations paused with the routine's mark", r["paused"] and st["paused"] and st["message"].startswith(ms.DISK_PAUSE_MARK), (r, st))
check("D6 the pause message says why", "IN PAUSA" in (ms.disk_pressure_message(r) or ""))
check("D23 (block 236) at >= 90% tier 1 also takes the media of OPEN test runs; at 82% only closed runs / old loose media",
      CALLS[0] == "scratch_open" and "anche prove aperte" in r["steps"][0]["what"], (CALLS, r["steps"][:1]))

pct, st = setup([92.0], paused=True, msg="Manutenzione in corso")
r = ms.disk_pressure(pct)
check("D7 already paused by hand at 92%: no second pause call", not r["paused"] and not [c for c in CALLS if isinstance(c, tuple)], CALLS)

pct, st = setup([75.0], paused=True, msg=ms.DISK_PAUSE_MARK + " disco al 91%")
r = ms.disk_pressure(pct)
check("D8 back under 80% and the pause is the routine's own -> lifted", r["resumed"] and not st["paused"], (r, st))

pct, st = setup([75.0], paused=True, msg="Manutenzione in corso")
r = ms.disk_pressure(pct)
check("D9 under 80% but the pause was set by hand -> NEVER lifted", not r["resumed"] and st["paused"], (r, st))

pct, st = setup([85.0], paused=True, msg=ms.DISK_PAUSE_MARK + " x")
r = ms.disk_pressure(pct)
check("D10 hysteresis: between 80% and 90% the routine's pause stays", not r["resumed"] and st["paused"], (r, st))

pct, _ = setup([82.0, 79.0, 79.0], fail="server")
r = ms.disk_pressure(pct)
check("D11 server unreachable at 82%: no exception, error recorded and notified", r["errors"] and "tier 3-4" in r["errors"][0] and ms.disk_pressure_message(r), r)

pct, _ = setup([75.0], fail="pause")
r = ms.disk_pressure(pct)
check("D12 error under 80% (server down while lifting the pause): recorded, but NO message every 30 min", r["errors"] and ms.disk_pressure_message(r) is None, r)

def boom(): raise OSError("no disk")
r = ms.disk_pressure(boom)
check("D13 disk usage unreadable: no exception, nothing done", r["errors"] and r["steps"] == [] and not r["paused"], r)

BACKUPS[:] = [Path("w1"), Path("w2"), Path("s1")]
pct, _ = setup([85.0, 85.0, 75.0, 64.0])
r = ms.disk_pressure(pct)
check("D22 tier 2 removes backups one at a time and stops at 65%: w1, w2 removed, s1 kept, server NOT called",
      [c for c in CALLS if isinstance(c, tuple) and c[0] == "rm"] == [("rm", Path("w1")), ("rm", Path("w2"))] and "server" not in CALLS and r["steps"][1]["items"] == 2, (CALLS, r))
BACKUPS[:] = []

src = (HERE / "maintenance_scheduler.py").read_text()
check("D14 warn level 70 (< cleanup 80 < red 90), cleanup bounds come from retention_policy (no second copy)",
      ms.DISK_WARN_PCT == 70 < rp.HIGH_PCT == 80 < ms.DISK_RED_PCT == 90 and "rp.HIGH_PCT" in src and "rp.LOW_PCT" in src)
check("D15 run_due_checks runs the routine with the disk check, inside a try, and keeps no pause flag on disk",
      'if "disk_usage" in ran_this_tick:' in src and "disk_routine = disk_pressure()" in src and "_disk_paused" not in src)
check("D16 the routine deletes no job by itself: jobs only through the server's /diagnostics (retention_policy)",
      "rmtree" not in src[src.index("def disk_pressure("):src.index("def _high_pct")])

import tempfile
t = Path(tempfile.mkdtemp())
(t / "jobs" / "a").mkdir(parents=True); (t / "jobs" / "a" / "c.mp4").write_bytes(b"x" * 2048)
(t / "jobs" / "_test_scratch").mkdir(); (t / "jobs" / "_test_scratch" / "z").write_bytes(b"x" * 1024)
ms.JOBS_DIR, ms.TEST_SCRATCH_DIR = t / "jobs", t / "jobs" / "_test_scratch"
ms.health_kpi.backup_info = lambda *a, **k: {"tar_bytes": 3 * 1024 ** 3}
b = ms.disk_breakdown()
check("D17 breakdown: backups 3.0 GB, jobs without test files >= 0, test files", b["backup_tar_gb"] == 3.0 and b["jobs_gb"] >= 0 and b["test_gb"] >= 0 and set(b) == {"backup_tar_gb", "jobs_gb", "test_gb"}, b)
real_rglob = Path.rglob
def vanishing(self, pat):
    for f in real_rglob(self, pat):
        yield f
    class Gone:
        def is_file(self): raise FileNotFoundError("gone")
    yield Gone()
Path.rglob = vanishing
check("D18 a file vanishing during the walk does not zero the tree", ms._tree_bytes(t / "jobs") >= 3072)
Path.rglob = real_rglob
# D19-D21: run_due_checks itself, with temporary state files, only the disk check, all HTTP/notifications stubbed
ms.STATUS_FILE, ms.LAST_RUN_FILE = t / "status.json", t / "last.json"
ms.CHECK_FUNCTIONS = {"disk_usage": lambda: {"name": "disk_usage", "title": "Storage Space", "status": "ok", "summary": "", "detail": ""}}
ms.clean_test_scratch = lambda include_open=False: {"items_removed": 0, "reclaimed_mb": 0}
SENT = []
ms.send_notification = lambda subj, body, **kw: (SENT.append(kw.get("push_message")), {"email": True, "push": True})[1]
def down(*a, **k): raise RuntimeError("server down")
ms._server_cleanup, ms._pause_state, ms._set_pause = down, down, down
ms._disk_pct = lambda: 85.0
def tick():
    lr = ms._load_last_run(); lr.pop("disk_usage", None); ms._save_last_run(lr); return ms.run_due_checks()
tick(); tick(); tick()
check("D19 server down at 85% over 3 passes: ONE error notification, not one per pass", len(SENT) == 1 and "tier 3-4" in SENT[0], SENT)
SENT.clear(); ms._disk_pct = lambda: 60.0; tick()
check("D20 under 80% with the server down: no notification", SENT == [], SENT)
ms.disk_pressure = lambda *a, **k: 1 / 0
rep = tick()
check("D21 a crash of the routine does not stop the tick (status still written, crash recorded)", "routine crashed" in str(rep.get("disk_routine")) and ms.STATUS_FILE.exists())
import shutil as _sh; _sh.rmtree(t, ignore_errors=True)
print(f"\nRESULT: {sum(res)} PASS / {len(res) - sum(res)} FAIL")
sys.exit(0 if all(res) else 1)
