import os, inspect
from datetime import datetime, timedelta
import auto_start as au
F = 0
def chk(n, c):
    global F
    print(("PASS " if c else "FAIL ") + n); F += (not c)
now = datetime(2026, 11, 6, 12, 0, 0)
iso = lambda h: (now - timedelta(hours=h)).isoformat()
ok = lambda jid: [("INFO", "C14", "x")]
bad = lambda jid: [("FAIL", "C3", "voice too short")]
def drafts(*ids):
    return {i: {"source": "relinx", "status": "draft", "created_at": iso(n)} for n, i in enumerate(ids)}
os.environ.pop("PVS_AUTO_START", None)
chk("S1 off by default", au.enabled() is False)
os.environ["PVS_AUTO_START"] = "1"; chk("S2 on with 1", au.enabled() is True)
chk("S3 defaults: cap 30, max 2", au.cap_eur() == 30.0 and au.max_active() == 2)
a = au.decide(drafts("a"), now, ok, cap=30, max_act=2)
chk("S4 clean draft -> start", [x["action"] for x in a] == ["start"])
a = au.decide(drafts("a"), now, bad, cap=30, max_act=2)
chk("S5 draft with a FAIL -> refuse with the reason", a[0]["action"] == "refuse" and "C3" in a[0]["reason"])
a = au.decide(drafts("a", "b", "c"), now, ok, cap=100, max_act=2)
chk("S6 concurrency: 2 start, the 3rd waits", [x["action"] for x in a] == ["start", "start", "wait"] or sorted(x["action"] for x in a) == ["start", "start", "wait"])
jobs = drafts("a")
jobs["r1"] = {"source": "relinx", "status": "running", "created_at": iso(1)}
jobs["r2"] = {"source": "relinx", "status": "running", "created_at": iso(1)}
chk("S7 two already running -> wait", au.decide(jobs, now, ok, cap=100, max_act=2)[0]["action"] == "wait")
jobs = drafts("a")
jobs["d1"] = {"source": "relinx", "status": "done", "created_at": iso(3), "cost_actual": {"grand_total_eur": 25.0}}
a = au.decide(jobs, now, ok, cap=30, max_act=2)
chk("S8 daily cap: 25 spent + 8.7 > 30 -> wait", a[0]["action"] == "wait" and "cap" in a[0]["reason"])
jobs["d1"]["created_at"] = iso(30)
chk("S9 spend older than 24 h does not count -> start", au.decide(jobs, now, ok, cap=30, max_act=2)[0]["action"] == "start")
j2 = {"x": {"source": "relinx", "status": "draft", "created_at": iso(1), "auto_start": {"state": "refused"}}}
chk("S10 an already refused draft is not evaluated again", au.decide(j2, now, ok) == [])
j3 = {"x": {"source": None, "status": "draft", "created_at": iso(1)}}
chk("S11 manual drafts are never auto-started", au.decide(j3, now, ok) == [])
j4 = {"q": {"source": "relinx", "status": "queued", "created_at": iso(1)}}
chk("S12 a partner job still being prepared (queued, not started by us) is not 'generating'", au.active_count(j4) == 0)
j5 = {"q": {"source": "relinx", "status": "queued", "created_at": iso(1), "auto_start": {"state": "started"}}}
chk("S13 an auto-started queued job IS generating", au.active_count(j5) == 1)
j6 = {"o": {"source": "relinx", "status": "draft", "created_at": iso(2)}, "n": {"source": "relinx", "status": "draft", "created_at": iso(1)}}
chk("S14 oldest draft first", [x["job_id"] for x in au.decide(j6, now, ok, cap=100, max_act=5)] == ["o", "n"])
os.environ["PVS_AUTO_START_NOT_BEFORE"] = (now - timedelta(minutes=90)).isoformat()
j7 = {"old": {"source": "relinx", "status": "draft", "created_at": iso(3)}, "new": {"source": "relinx", "status": "draft", "created_at": iso(1)}}
chk("S14b drafts older than PVS_AUTO_START_NOT_BEFORE are ignored", [x["job_id"] for x in au.decide(j7, now, ok, cap=100, max_act=5)] == ["new"])
os.environ.pop("PVS_AUTO_START_NOT_BEFORE")
src = open("api_server.py").read()
chk("S15 wiring: tick reuses the button's path and the draft_check + duplicate rules",
    "await start_generation_for_draft(jid, bt, luma_resolution=None)" in src and "draft_check.check_job(jid" in src and "gial_start.same_listing_done(jid" in src)
chk("S16 wiring: startup only when the switch is on; page exempt from the key (data needs the key)",
    "if auto_start.enabled():" in src and '"/operator-page"' in src and '@app.get("/operator/status")' in src)
html = open("operator_page.html", encoding="utf-8").read()
chk("S17 page sends the access key and asks only on 403", "X-Access-Key" in html and "r.status === 403" in html)
chk("S19 status carries the detail of the stops (not the number of dict keys)", '"stops": len(det)' in src and '"stops_detail": det' in src)
chk("S20 page: approve posts the app's own approval JSON with the key; redo asks for confirmation", "approved_scenes: approved, redo_scenes: redo" in html and "/approve'" in html and "confirm(" in html)
chk("S21 page: clip previews and download links use the existing endpoints", "/clip/' + s.scene + '/preview" in html and "/preview\"" in html and "/download\"" in html)
chk("S22 release mode: default manual, switch endpoint, auto release uses the operator's own release path",
    'RELEASE_MODE_FILE = JOBS_DIR / "_release_mode.json"' in src and '"/operator/release-mode"' in src and "await release_job(jid)" in src
    and 'return m if m in ("manual", "auto") else "manual"' in src)
import release_rule as _rr   # 2026-11-13: the rule moved to ONE module (release_rule.py), shared with the 'ready to release' notice
_okj = {"source": "relinx", "status": "done", "awaiting_scenes": {"rejected": [], "flagged": [], "failed": []}}
chk("S23 auto release never touches a job that needs the operator or has stops (an empty stops dict is NOT a stop)",
    "release_rule.releasable(j)" in src and _rr.releasable(_okj) and not _rr.releasable(dict(_okj, needs_operator={"x": 1}))
    and not _rr.releasable(dict(_okj, awaiting_scenes={"rejected": [2], "flagged": [], "failed": []})))
chk("S24 page: release switch and per-job release button with confirmation", "setRelease(" in html and "releaseJob(" in html and "Consegna all" in html)
# 2026-12-03 (block 159): the cap counts each job's OWN estimate (its resolution) WITHOUT the server share, 8.7 only when missing
_e = lambda v, i=0.0: {"cost_estimate": {"grand_total_eur": v, "infra_eur": i}}
jobs = drafts("a"); jobs["a"].update(_e(4.6, 1.0))
jobs["r1"] = dict({"source": "relinx", "status": "running", "created_at": iso(1)}, **_e(4.6, 1.0))
jobs["d1"] = {"source": "relinx", "status": "done", "created_at": iso(3), "cost_actual": {"grand_total_eur": 21.0, "infra_eur": 1.0}}
chk("S25 cap with own estimates minus server share: 20 + 3.6 running + 3.6 candidate <= 30 -> start (with 8.7 fixed it would wait)",
    au.decide(jobs, now, ok, cap=30, max_act=5)[0]["action"] == "start" and abs(au.spent_24h(jobs, now) - 23.6) < 1e-9)
jobs["a"].update(_e(9.0))
a = au.decide(jobs, now, ok, cap=30, max_act=5)
chk("S26 the candidate's own estimate is in the reason", a[0]["action"] == "wait" and "+ 9.0 >" in a[0]["reason"])
chk("S27 no estimate / zero / text -> the fixed average 8.7", au.job_estimate_eur({}) == 8.7 and au.job_estimate_eur(_e(0)) == 8.7 and au.job_estimate_eur({"cost_estimate": {"grand_total_eur": "x"}}) == 8.7)
lone = {"a": dict(drafts("a")["a"], **_e(37.2, 34.79))}
chk("S29 review: one video in 30 days (server share 34.79) does NOT block the cap", au.decide(lone, now, ok, cap=30, max_act=2)[0]["action"] == "start")
chk("S30 old real cost without infra_eur counts whole", au.spent_cost_eur({"cost_actual": {"grand_total_eur": 8.99}}) == 8.99)
chk("S28 page: redo price from the server, 1.1 only as fallback", "redoRate(j)" in html and "redo_scene_eur" in html and "redo.length * 1.1" not in html
    and '"redo_scene_eur": _redo_scene_eur(j)' in src)
# S19-S23 (2026-12-10, Michele: a possible duplicate waits for the operator)
jobs = drafts("a", "b")
jobs["a"]["possible_duplicate_of"] = [{"job_id": "14d49346xx", "external_ref": "R1", "status": "done", "reason": "stesso titolo e stessa descrizione"}]
asked = []
a = au.decide(jobs, now, lambda jid: asked.append(jid) or ok(jid), cap=100, max_act=2)
act = {x["job_id"]: x for x in a}
chk("S19 a possible duplicate is held (never started), the reason names the earlier job; the other draft starts",
    act["a"]["action"] == "hold" and "14d49346" in act["a"]["reason"] and act["b"]["action"] == "start")
chk("S20 a held draft is not draft-checked and takes no slot nor money", asked == ["b"])
jobs["a"]["auto_start"] = {"state": "held"}
chk("S21 once held it is not re-evaluated at every tick", [x["job_id"] for x in au.decide(jobs, now, ok, cap=100, max_act=2)] == ["b"])
jobs = drafts("a"); jobs["a"]["possible_duplicate_of"] = []
chk("S22 an empty duplicate list does not hold", au.decide(jobs, now, ok, cap=100, max_act=2)[0]["action"] == "start")
tick = src[src.index("async def _auto_start_tick"):src.index("async def _auto_start_loop")]
chk("S23 the tick saves the held state once, sends no second message, never calls start for a hold",
    'a["action"] == "hold"' in tick and '"state": "held"' in tick
    and tick.index('a["action"] == "hold"') < tick.index('elif a["action"] == "refuse"') < tick.index('elif a["action"] == "start"')
    and "_notify_operator" not in tick[tick.index('a["action"] == "hold"'):tick.index('elif a["action"] == "refuse"')])
cr = src[src.index("async def create_video_from_partner"):src.index("async def _build_relinx_job_in_background")]
exc = cr[cr.index("duplicate check failed (non-fatal)"):cr.index("background_tasks.add_task(_build_relinx_job_in_background")]
chk("S24 a failed duplicate check holds the job (possible_duplicate_of set) and tells the operator (Opus review of block 225)",
    'possible_duplicate_of"] = [' in exc and "_notify_operator" in exc and exc.index('possible_duplicate_of"] = [') < exc.index("_notify_operator"))
# 2026-12-13 (block 248): stalled partner drafts (0db60b92 waited about 30 h with auto start off, nobody told)
def sd(**kw):
    j = {"source": "relinx", "status": "draft", "created_at": iso(3), "status_log": [{"s": "queued", "t": iso(3)}, {"s": "draft", "t": iso(2)}]}
    j.update(kw); return {"x": j}
os.environ.pop("PVS_AUTO_START_NOT_BEFORE", None)
r = au.stalled_drafts(sd(), now, on=False)
chk("S25 draft for 120 min with auto start off -> reported with the reason", len(r) == 1 and r[0][0] == "x" and "OFF" in r[0][1] and "120 min" in r[0][1])
r = au.stalled_drafts(sd(status_log=[{"s": "draft", "t": iso(0.5)}]), now, on=False)
chk("S26 draft for 30 min -> not yet", r == [])
chk("S27 already alerted -> not again", au.stalled_drafts(sd(draft_stall_alerted=iso(1)), now, on=False) == [])
for st in ("refused", "held", "started"):
    chk(f"S28 state {st} -> not reported (own path)", au.stalled_drafts(sd(auto_start={"state": st}), now, on=True) == [])
chk("S29 daily-cap wait already alerted -> not reported", au.stalled_drafts(sd(auto_start={"state": "waiting", "cap_alerted": True}), now, on=True) == [])
r = au.stalled_drafts(sd(auto_start={"state": "waiting", "reason": "2 jobs already generating (limit 2)"}), now, on=True)
chk("S30 waiting for a slot over 1 h -> reported with that reason", len(r) == 1 and "2 jobs already generating" in r[0][1])
chk("S31 not a partner job / not a draft -> no", au.stalled_drafts(sd(source="url"), now, on=False) == [] and au.stalled_drafts(sd(status="queued"), now, on=False) == [])
os.environ["PVS_AUTO_START_NOT_BEFORE"] = iso(1)
chk("S32 created before NOT_BEFORE -> no (old test drafts)", au.stalled_drafts(sd(), now, on=False) == [])
os.environ.pop("PVS_AUTO_START_NOT_BEFORE", None)
r = au.stalled_drafts(sd(status_log=[], created_at=iso(2)), now, on=False)
chk("S33 no status_log -> created_at is used", len(r) == 1)
loop = src[src.index("async def _auto_start_loop"):src.index("@app.on_event(\"startup\")\nasync def _auto_start_boot")]
stk = src[src.index("async def _stalled_draft_tick"):src.index("async def _auto_start_loop")]
chk("S34 the loop runs the stalled check AFTER the tick, on or off; the tick flags then alerts once",
    loop.index("_auto_start_tick()") < loop.index("_stalled_draft_tick(") and "enabled()" not in loop
    and stk.index('job["draft_stall_alerted"]') < stk.index("_save_job(jid)") < stk.index("_notify_operator"))
chk("S35 possible duplicate with auto start off (no held state) -> not reported (review of block 248)", au.stalled_drafts(sd(possible_duplicate_of=[{"job_id": "y"}]), now, on=False) == [])
chk("S36 one unreadable record does not stop the others", len(au.stalled_drafts({**sd(status_log=[{"s": "draft", "t": 5}], created_at=7), **{"z": sd()["x"]}}, now, on=False)) == 1)
rb = src[src.index("async def rebuild_partner_draft"):][:6000] if "async def rebuild_partner_draft" in src else src[src.index("def rebuild_partner_draft"):][:6000]
chk("S37 a rebuilt draft can be alerted again (flag cleared)", '"draft_stall_alerted")' in rb)
import py_compile; py_compile.compile("api_server.py", doraise=True)
chk("S18 api_server compiles", True)
print("FAILS", F)
import sys; sys.exit(1 if F else 0)   # Opus PR 27 note 2: a FAIL must fail the run
