"""2026-11-24: KPI dashboard data (status_log.py + kpi_stats.py). Pure: no server, no network."""
import os, sys
from datetime import datetime, timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import status_log as sl, kpi_stats as ks
FAILS = 0
def check(name, cond):
    global FAILS
    print(("PASS " if cond else "FAIL ") + name); FAILS += 0 if cond else 1
now = datetime(2026, 11, 24, 12, 0, 0)
iso = lambda dt: dt.isoformat()
# K1-K5 status_log
j = {"status": "draft", "created_at": iso(now - timedelta(seconds=10))}
check("K1 a new job (created seconds ago): its first status is logged with a time", sl.note_status(j, now) and j["status_log"][0]["s"] == "draft")
check("K2 same status again: nothing changes", sl.note_status(j, now) is False and len(j["status_log"]) == 1)
j["status"] = "queued"; sl.note_status(j, now + timedelta(minutes=1)); j["status"] = "running"; sl.note_status(j, now + timedelta(minutes=2)); j["status"] = "done"; sl.note_status(j, now + timedelta(minutes=9))
check("K3 the changes are logged in order with their times", [e["s"] for e in j["status_log"]] == ["draft", "queued", "running", "done"] and sl.last_time(j, "done") == iso(now + timedelta(minutes=9)))
old = {"status": "done", "created_at": iso(now - timedelta(days=3))}
sl.note_status(old, now)
check("K4 an OLD job gets no made-up time: status known, log empty", old.get("status_last") == "done" and old.get("status_log") == [])
check("K5 garbage never raises", sl.note_status({}, now) is False and sl.note_status({"status": "x", "created_at": "zzz"}, now) in (True, False))
# build a small world
def job(jid, status, mins_ago, gen=None, cost=None, rework=False, created_days_ago=None, logged=True):
    done_at = now - timedelta(minutes=mins_ago)
    d = {"status": status, "property_name": "P" + jid, "created_at": iso(done_at - timedelta(minutes=30) if created_days_ago is None else now - timedelta(days=created_days_ago))}
    if logged:
        d["status_log"] = [{"s": "queued", "t": iso(done_at - timedelta(minutes=gen or 5))}, {"s": status, "t": iso(done_at)}]
    if cost is not None:
        d["cost_actual"] = {"grand_total_eur": cost}
    if rework:
        d["auto_reworked"] = [1]
    return d
jobs = {"a": job("a", "done", 30, gen=7, cost=10.0), "b": job("b", "done", 90, gen=12, cost=14.0, rework=True), "c": job("c", "failed", 45),
        "d": job("d", "done", 60 * 30, gen=5, cost=8.0), "old": job("old", "done", 0, created_days_ago=3, logged=False, cost=11.0), "x": job("x", "draft", 5)}
r = ks.build(jobs, [], now, "24h"); T = r["tiles"]
check("K6 24h: 24 hourly points per tile", all(len(t["points"]) == 24 for t in T.values()))
check("K7 completed in 24h = a and b (d is 30 h old, the old job without a log falls on its creation day, outside 24h)", T["completed"]["total"] == 2)
check("K8 failed = 1 and the success rate is told", T["failed"]["total"] == 1 and "67%" in T["failed"]["detail"])
check("K9 generation time = average of 7 and 12 = 9.5 min, max 12", T["gen_time"]["total"] == 9.5 and "max 12" in T["gen_time"]["detail"])
check("K10 average cost = 12.0 EUR", T["cost_avg"]["total"] == 12.0)
check("K11 rework = 50% (1 of 2)", T["rework_pct"]["total"] == 50.0)
r7 = ks.build(jobs, [], now, "7d"); check("K12 7d: 28 points; counts a, b, d and the old job (no log, created 3 days ago) = 4", len(r7["tiles"]["completed"]["points"]) == 28 and r7["tiles"]["completed"]["total"] == 4)
r30 = ks.build(jobs, [], now, "30d"); check("K13 30d: 30 points; the old job (no log) is counted by its creation day and flagged approx", len(r30["tiles"]["completed"]["points"]) == 30 and r30["tiles"]["completed"]["total"] == 4 and r30["approx"] is True)
check("K14 an unknown window falls back to 24h", ks.build(jobs, [], now, "zz")["window"] == "24h")
smp = [{"t": (now - timedelta(hours=h)).timestamp(), "u": 1, "p": 40.0 + h, "m": 20.0, "s": (1 if h == 0 else 0)} for h in (5, 3, 1, 0)]
rs = ks.build(jobs, smp, now, "24h")["tiles"]
check("K15 stuck jobs: current = last sample, series from samples", rs["stuck"]["total"] == 1 and sum(1 for p in rs["stuck"]["points"] if p["v"] is not None) >= 3)
check("K16 health: disk and memory series, current values", rs["health"]["total"] == 40.0 and rs["health"]["total2"] == 20.0 and len(rs["health"]["points2"]) == 24)
check("K17 no samples: tiles say so, no crash", ks.build(jobs, [], now, "24h")["tiles"]["health"]["total"] is None)
L = ks.list_items(jobs, "completed", now, 2)
check("K18 completed list: newest first, limited to n", [x["job_id"] for x in L] == ["a", "b"])
check("K19 cost list: only jobs with a known cost", {x["job_id"] for x in ks.list_items(jobs, "cost", now, 20)} == {"a", "b", "d", "old"})
check("K20 rework list: only jobs with rework", [x["job_id"] for x in ks.list_items(jobs, "rework", now)] == ["b"])
check("K21 generation-time list: slowest first", [x["job_id"] for x in ks.list_items(jobs, "gen_time", now)][:2] == ["b", "a"])
check("K22 failed list carries the reason", ks.list_items(jobs, "failed", now)[0]["job_id"] == "c")
api = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "api_server.py"), encoding="utf-8").read()
save = api[api.index("def _save_job("):api.index("def _load_jobs_from_disk")]
check("K23 the ONE place that saves a job logs the status change, before writing the file", "status_log.note_status(job)" in save and save.index("note_status") < save.index("_atomic_write_json"))
check("K24 the two KPI endpoints exist", '@app.get("/operator/kpi")' in api and '@app.get("/operator/kpi/list")' in api)
# K25-K36 (2026-12-02) step_times: time per step, automatic vs manual (status_log + released_at)
t0 = datetime(2026, 12, 2, 9, 0, 0)
m = lambda mins: iso(t0 + timedelta(minutes=mins))
J = {"created_at": m(0), "status": "done", "released": True, "released_at": m(200),
     "status_log": [{"s": "queued", "t": m(0)}, {"s": "draft", "t": m(3)}, {"s": "queued", "t": m(63)}, {"s": "running", "t": m(65)},
                    {"s": "awaiting_approval", "t": m(80)}, {"s": "running", "t": m(110)}, {"s": "done", "t": m(125)}]}
r = ks.step_times(J)
st = r["steps"]
check("K25 preparation = queued before the first draft (3 min)", st["preparazione"] == 180)
check("K26 waiting to start = time in draft, by the operator (60 min)", st["attesa_avvio"] == 3600 and r["avvio_auto"] is False)
check("K27 generation = queued/running after the draft (2 + 15 + 15 = 32 min)", st["generazione"] == 32 * 60)
check("K28 operator review = time in awaiting_approval (30 min)", st["revisione"] == 1800)
check("K29 waiting for release = last done -> released_at (75 min), by the operator", st["attesa_rilascio"] == 75 * 60 and r["rilascio_auto"] is False)
check("K30 automatic total = preparation + generation; manual total = start + review + release", r["auto_s"] == 180 + 32 * 60 and r["manual_s"] == 3600 + 1800 + 75 * 60)
check("K31 a job logged from its creation and released is complete", r["complete"] is True)
A = dict(J, auto_start={"state": "started"}, released_by="auto")
ra = ks.step_times(A)
check("K32 automatic start and release count as automatic time", ra["avvio_auto"] and ra["rilascio_auto"] and ra["manual_s"] == 1800 and ra["auto_s"] == 180 + 32 * 60 + 3600 + 75 * 60)
N = dict(J); N.pop("released_at")
check("K33 done but no release time (released before the change): incomplete, no made-up release wait", ks.step_times(N)["complete"] is False and ks.step_times(N)["steps"]["attesa_rilascio"] == 0)
O = {"created_at": m(0), "status": "done", "released": True, "released_at": m(10), "status_last": "done", "status_log": []}
check("K34 an old job without a log: incomplete, all zero", ks.step_times(O)["complete"] is False and ks.step_times(O)["auto_s"] == 0)
F = {"created_at": m(0), "status": "failed", "status_log": [{"s": "queued", "t": m(0)}, {"s": "running", "t": m(1)}, {"s": "failed", "t": m(9)}]}
rf = ks.step_times(F)
check("K35 a manual job without a draft: everything before the end is generation; a failed job is complete", rf["steps"]["generazione"] == 540 and rf["steps"]["preparazione"] == 0 and rf["complete"])
D = dict(J, status_log=J["status_log"] + [{"s": "running", "t": m(140)}, {"s": "done", "t": m(150)}], released_at=m(170))
rd = ks.step_times(D)
check("K36 done then a rework: the time in done before the rework is review, the release wait starts at the LAST done", rd["steps"]["revisione"] == 1800 + 15 * 60 and rd["steps"]["attesa_rilascio"] == 20 * 60 and rd["steps"]["generazione"] == 42 * 60)
rel = api[api.index("async def release_job("):api.index("return {\"job_id\": job_id, \"released\": True")]
check("K37 the ONE release path writes released_at before saving", 'job["released_at"]' in rel and rel.index('job["released_at"]') < rel.rindex("_save_job(job_id)"))
art = api[api.index("async def _auto_release_tick("):api.index("_RELEASE_NOTIFIED: set")]
check("K38 the automatic release marks released_by auto, after a successful release", 'j["released_by"] = "auto"' in art and art.index("await release_job(jid)") < art.index('j["released_by"] = "auto"'))
R = dict(J, status_log=[{"s": "queued", "t": m(0)}, {"s": "running", "t": m(1)}, {"s": "failed", "t": m(9)}, {"s": "queued", "t": m(129)}, {"s": "running", "t": m(130)}, {"s": "done", "t": m(140)}], released_at=m(150))
rr = ks.step_times(R)
check("K40 failed then a retry by the operator: the time in failed is operator time", rr["steps"]["revisione"] == 120 * 60 and rr["complete"] and rr["released"])
T = dict(J, status_log=[{"s": ("running", "awaiting_approval")[i % 2], "t": m(i)} for i in range(39)] + [{"s": "done", "t": m(39)}], released_at=m(40))
check("K41 a truncated log (40 entries kept) is incomplete", ks.step_times(T)["complete"] is False)
check("K42 a failed job is complete but not released (kept out of delivery medians)", rf["complete"] and rf["released"] is False)
P = dict(J, status_log=J["status_log"] + [{"s": "running", "t": m(220)}, {"s": "done", "t": m(230)}])
check("K43 a rework after the release: incomplete, no release wait", ks.step_times(P)["complete"] is False and ks.step_times(P)["steps"]["attesa_rilascio"] == 0)
part = api[api.index("def _partner_status_payload("):api.index("PARTNER_AGENCY_LIMIT_24H_DEFAULT = 2")]
check("K39 the partner answer does not carry the new fields", "released_at" not in part and "released_by" not in part and "step_times" not in part)
# K44-K56 (2026-12-11, T-V1 phase timing, block 239): status_log.note_phase + kpi_stats.phase_times
t0 = datetime(2026, 12, 11, 10, 0, 0)
mm = lambda k: t0 + timedelta(minutes=k)
check("K44 phase_of: the existing messages map to their phase", [sl.phase_of("running", x) for x in (
    "Starting pipeline…", "Rimozione watermark scena 1…", "Enhancing image 1 of 6 (scena 1)…", "Generating audio 2 of 6 (scena 2)…",
    "Generating video clip 3 of 6 (scena 3, 5s)…", "QC check on clip 3 of 6 (scena 3)…", "Riassemblaggio video finale…", "Applying narration audio…",
    "Riscrivo la narrazione per il nuovo ordine delle scene…", "QC dei clip rigenerati…")] == ["avvio", "watermark", "foto", "voce", "clip", "qc", "montaggio", "montaggio", "montaggio", "qc"])
check("K45 phase_of: the rework messages (scene_rework) map too", [sl.phase_of("running", "Rifai: " + x) for x in (
    "rigenero voiceover (1/2)…", "tolgo il watermark (1/2)…", "miglioro immagine (1/2)…", "rigenero clip 1/2 (5s)…")] == ["voce", "watermark", "foto", "clip"])
check("K46 phase_of: a status other than running is the phase; an unknown message is 'altro'", sl.phase_of("done", "x") == "done" and sl.phase_of("running", "boh") == "altro" and sl.phase_of(None, None) == "altro")
jp = {}
sl.note_phase(jp, "running", "Generating video clip 1 of 2", mm(0)); r2 = sl.note_phase(jp, "running", "Generating video clip 2 of 2", mm(3))
check("K47 the same phase again is not logged twice", r2 is False and len(jp["phase_log"]) == 1)
check("K48 note_phase never raises (garbage job)", sl.note_phase(None, "running", "x") is False and sl.note_phase({"phase_log": "zz"}, "running", "x") is False)
big = {}
for i in range(300):
    sl.note_phase(big, "running", ("Generating video clip", "QC check on clip")[i % 2], mm(i))
check("K49 the phase log is capped", len(big["phase_log"]) == sl.PHASE_MAX_ENTRIES)
JP = {"status_log": [{"s": "queued", "t": mm(0).isoformat()}, {"s": "running", "t": mm(30).isoformat()}, {"s": "done", "t": mm(30).isoformat()}],
      "phase_log": [{"p": p, "t": mm(k).isoformat()} for p, k in (("avvio", 2), ("foto", 3), ("voce", 5), ("clip", 6), ("qc", 10), ("clip", 11), ("qc", 16), ("montaggio", 17), ("done", 20))]}
r = ks.phase_times(JP)
check("K50 minutes per phase: queue, photos, voice, clips (2 scenes summed), QC, assembly", r["logged"] and {k: v // 60 for k, v in r["phases"].items() if v} == {"coda": 2, "avvio": 1, "foto": 2, "voce": 1, "clip": 9, "qc": 2, "montaggio": 3})
check("K51 generation time = all phases except the queue; done is not counted", r["gen_s"] == 18 * 60)
F2 = {"status_log": [{"s": "queued", "t": mm(0).isoformat()}, {"s": "failed", "t": mm(12).isoformat()}],
      "phase_log": [{"p": "avvio", "t": mm(1).isoformat()}, {"p": "clip", "t": mm(2).isoformat()}]}
check("K52 a failure saved without a progress update ends the clip phase (status_log)", ks.phase_times(F2)["phases"]["clip"] == 10 * 60)
A2 = {"status_log": [{"s": "awaiting_approval", "t": mm(10).isoformat()}, {"s": "running", "t": mm(200).isoformat()}, {"s": "done", "t": mm(215).isoformat()}],
      "phase_log": [{"p": "clip", "t": mm(0).isoformat()}, {"p": "awaiting_approval", "t": mm(10).isoformat()}, {"p": "clip", "t": mm(200).isoformat()}, {"p": "montaggio", "t": mm(210).isoformat()}, {"p": "done", "t": mm(215).isoformat()}]}
ra = ks.phase_times(A2)
check("K53 the operator wait (awaiting_approval) is NOT generation time; the rework after it is", ra["phases"]["clip"] == 20 * 60 and ra["gen_s"] == 25 * 60)
check("K54 a job without phase_log: not logged, all zero", ks.phase_times({"status_log": JP["status_log"]})["logged"] is False and ks.phase_times({})["gen_s"] == 0)
check("K55 the partner answer does not carry the phase log", "phase_log" not in part)
check("K56 the three progress callbacks of api_server call note_phase", api.count("status_log.note_phase(JOBS[job_id], status, message)") == 2 and api.count("status_log.note_phase(JOBS[job_id], \"running\", message)") == 1)
# K57-K61 review of block 239
check("K57 the two rework QC lines note the qc phase", api.count("status_log.note_phase(JOBS[job_id], \"running\", \"QC dei clip rigenerati") == 1 and api.count("status_log.note_phase(job, \"running\", \"QC dei clip gia") == 1)
R2 = {"phase_log": [{"p": "clip", "t": mm(0).isoformat()}], "status_log": [{"s": "awaiting_approval", "t": mm(10).isoformat()}]}
check("K58 a rework with the same phase after a parked status is logged again", sl.note_phase(R2, "running", "Rifai: rigenero clip 1/1 (5s)", mm(100)) and len(R2["phase_log"]) == 2)
R2["status_log"].append({"s": "done", "t": mm(120).isoformat()})
check("K59 ... and its time counts (10 + 20 min of clips)", ks.phase_times(R2)["phases"]["clip"] == 30 * 60)
check("K60 complete only when logged from avvio and no longer running", ks.phase_times(dict(JP, status="done"))["complete"] and not ks.phase_times(dict(JP, status="running"))["complete"] and not ks.phase_times(dict(R2, status="done"))["complete"])
check("K61 a non-string time never crashes the report", ks.phase_times({"phase_log": [{"p": "clip", "t": 5}, {"p": "qc", "t": None}]})["logged"] is False)
print("test_kpi_stats FAILS", FAILS); sys.exit(1 if FAILS else 0)
