"""test_rework_stop.py - "stop" during a REWORK (2026-12-02, Michele, register blocks 118 and 122). No network, no keys, no cost.
The real functions are extracted from api_server.py and scene_rework.py and run with stand-ins for the outside world.
Run: venv/bin/python test_rework_stop.py"""
import ast, asyncio, sys, types
from pathlib import Path
import rework_policy as rwp
import scene_rework as real_sr

fails = []
def check(n, ok, info=""):
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"  -- {info}"))
    if not ok:
        fails.append(n)

SRC = Path("api_server.py").read_text()
TREE = ast.parse(SRC)
def seg(name):
    n = next((x for x in TREE.body if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef)) and x.name == name), None)
    return ast.get_source_segment(SRC, n) if n else None
def body_of(name):
    return seg(name) or ""

class Log:
    def __init__(self): self.lines = []
    def info(self, m, *a, **k): self.lines.append(("info", m))
    def warning(self, m, *a, **k): self.lines.append(("warning", m))
    def error(self, m, *a, **k): self.lines.append(("error", m))

# ---------------------------------------------------------------- scene_rework.redo_scenes (the ONE per-scene loop)
def fake_deps(stop_after=None, fail=(), with_should_stop=True, flag=None):
    calls = {"video": [], "tts": []}
    state = {"stop": False if stop_after is None else (stop_after == 0)}
    def gen_video(img, seconds, out, **kw):
        calls["video"].append(out)
        if stop_after is not None and len(calls["video"]) >= stop_after:
            state["stop"] = True
            if flag is not None:
                flag()
        if Path(out).stem in fail:
            return False
        Path(out).write_bytes(b"clip")
        return True
    def tts(text, out, voice_id=None):
        calls["tts"].append(out); Path(out).write_bytes(b"a"); return True
    async def to_thread(fn, *a, **k): return fn(*a, **k)
    d = types.SimpleNamespace(generate_speech=tts, audio_seconds=lambda p: 4.0, enhance=lambda s, d_, a, b: Path(d_).write_bytes(b"e"),
                              remove_watermark=lambda s, d_: {"ok": False}, generate_video=gen_video, to_thread=to_thread,
                              save=lambda: None, progress=lambda p, m: None, log=Log())
    if with_should_stop:
        d.should_stop = lambda: state["stop"]
    return d, calls

import tempfile
def job_dir_with(ids):
    t = Path(tempfile.mkdtemp())
    (t / "images").mkdir()
    for i, _ in enumerate(ids):
        (t / "images" / f"scene_{i:03d}.jpg").write_bytes(b"jpg")
    return t

IDS = ["s1", "s2", "s3"]
def job3(**extra):
    j = {"scenes_config": [{"scene_id": s, "voiceover": "testo", "duration": 5} for s in IDS], "scenes": [], "model_tier": "luma"}
    j.update(extra)
    return j

d, c = fake_deps(stop_after=1)
out = asyncio.run(real_sr.redo_scenes(job3(), job_dir_with(IDS), IDS, d, video=True))
check("RW1 a stop during the 1st clip: that clip finishes and is kept, scenes 2-3 do not start",
      [r["scene_id"] for r in out["redone"]] == ["s1"] and out.get("stopped") == ["s2", "s3"] and len(c["video"]) == 1, (out, c))
check("RW2 the scenes not started get no voice either (no cost)", len(c["tts"]) == 1, c["tts"])
d, c = fake_deps(stop_after=0)
out = asyncio.run(real_sr.redo_scenes(job3(), job_dir_with(IDS), IDS, d, video=True))
check("RW3 a stop already asked: nothing starts", out["redone"] == [] and out.get("stopped") == IDS and c["video"] == [] and c["tts"] == [], (out, c))
d, c = fake_deps(stop_after=1, with_should_stop=False)
out = asyncio.run(real_sr.redo_scenes(job3(), job_dir_with(IDS), IDS, d, video=True))
check("RW4 deps without should_stop (older callers, test fakes): every scene is redone as before", len(out["redone"]) == 3 and "stopped" not in out, out)
d, c = fake_deps(stop_after=None)
out = asyncio.run(real_sr.redo_scenes(job3(), job_dir_with(IDS), IDS, d, video=False))
check("RW5 voice-only rework without a stop: unchanged", len(out["redone"]) == 3 and "stopped" not in out and c["video"] == [], out)

# ---------------------------------------------------------------- stop_job and the rule
class HTTPException(Exception):
    def __init__(self, status_code, detail=""): self.status_code, self.detail = status_code, detail
saved = []
from pathlib import Path as _P
ns = {"HTTPException": HTTPException, "_save_job": lambda i: saved.append(i), "Path": _P}
for name in ("_has_delivered_copy", "_awaiting_payload", "_released_partner_job", "_rework_should_stop", "_clear_old_stop", "_review_list_by_ids", "stop_job"):
    code = seg(name)
    check(f"RW0 {name} exists in api_server.py", code is not None)
    if code:
        exec(code, ns)
JOBS = {}
ns["JOBS"] = JOBS
def stop(jid):
    try:
        return 200, asyncio.run(ns["stop_job"](jid))
    except HTTPException as e:
        return e.status_code, e.detail
cases = {"run": {"status": "running"}, "q": {"status": "queued"}, "done": {"status": "done"}, "draft": {"status": "draft"},
         "aw": {"status": "awaiting_approval"}, "stp": {"status": "stopped"},
         "prel": {"status": "running", "source": "relinx", "released": True}, "punrel": {"status": "running", "source": "relinx", "released": False}}
JOBS.update({k: dict(v) for k, v in cases.items()})
res = {k: stop(k) for k in cases}
check("RW6 stop accepted while the job runs or is queued (also an unreleased partner job)",
      all(res[k][0] == 200 and JOBS[k].get("cancel_requested") for k in ("run", "q", "punrel")), res)
check("RW7 stop refused (409) when nothing runs, and no flag is saved",
      all(res[k][0] == 409 and "cancel_requested" not in JOBS[k] for k in ("done", "draft", "aw", "stp")), res)
check("RW8 stop refused on a partner video already released (its rework goes on), no flag saved",
      res["prel"][0] == 409 and "cancel_requested" not in JOBS["prel"] and "partner" in res["prel"][1], res["prel"])
msg = res["run"][1]["message"]
check("RW9 the answer says what really happens (the clip already sent finishes and is paid; assembly and voice are not interrupted)",
      "si paga" in msg and "non partono" in msg and "non si interrompono" in msg and "perso" not in msg, msg)
JOBS["old"] = {"status": "running", "source": "relinx", "released": True, "cancel_requested": True}
check("RW10 an old saved stop never stops a released partner video", ns["_rework_should_stop"]("old") is False)
JOBS["m"] = {"status": "running", "cancel_requested": True}
check("RW11 a stop on any other job is seen by the rework", ns["_rework_should_stop"]("m") is True and ns["_rework_should_stop"]("nope") is False)
ns["_clear_old_stop"]("m")
check("RW12 _clear_old_stop removes an old request", "cancel_requested" not in JOBS["m"])

# ---------------------------------------------------------------- _run_redo + _park_after_rework_stop, end to end with stand-ins
def run_redo_world(job, *, stop_on_clip=None, fail=(), gate_stops=False, gate_result=False, released_partner=False, qc=None,
                   scene_ids=None, strict=False, policy=True, video=True, old_clips=("s1", "s2", "s3")):
    """Runs the REAL _run_redo on one job. stop_on_clip=n: the operator presses stop while the n-th clip call of the whole run (retries
    included) is being made, as /stop would: flag on the job. old_clips: the scenes that already have a clip file (a finished job)."""
    JOBS = {"j": job}
    w = {"reassembled": 0, "gate": 0, "qc_calls": [], "alerts": [], "after": [], "lock_released": 0, "cost": [], "warm": 0,
         "clip_calls": 0, "tts": 0, "lost_asked": [], "rip_saved": []}
    root = Path(tempfile.mkdtemp())   # JOBS_DIR of this run: the runner works in root / "j"
    jd = root / "j"
    (jd / "images").mkdir(parents=True)
    (jd / "clips").mkdir()
    for i, _ in enumerate(IDS):
        (jd / "images" / f"scene_{i:03d}.jpg").write_bytes(b"jpg")
    for sid in old_clips:
        (jd / "clips" / f"{sid}.mp4").write_bytes(b"old")
    def gen_video(img, seconds, out, **kw):
        w["clip_calls"] += 1
        if stop_on_clip is not None and w["clip_calls"] >= stop_on_clip:
            JOBS["j"]["cancel_requested"] = True
        if Path(out).stem in fail:
            return False
        Path(out).write_bytes(b"clip")
        return True
    def tts(text, out, voice_id=None):
        w["tts"] += 1; Path(out).write_bytes(b"a"); return True
    async def to_thread(fn, *a, **k): return fn(*a, **k)
    def _redo_deps(job_id):
        return types.SimpleNamespace(generate_speech=tts, audio_seconds=lambda p: 4.0, enhance=lambda s_, d_, a, b: Path(d_).write_bytes(b"e"),
                                     remove_watermark=lambda s_, d_: {"ok": False}, generate_video=gen_video, to_thread=to_thread,
                                     save=lambda: None, progress=lambda p, m: None, log=Log(),
                                     should_stop=lambda: n["_rework_should_stop"](job_id))   # the REAL rule, as _redo_deps wires it
    def save(i):
        rip = JOBS["j"].get("rework_in_progress")
        w["rip_saved"].append(list(rip["scene_ids"]) if isinstance(rip, dict) else None)
    async def run_reassemble_only(job_id):
        w["reassembled"] += 1; JOBS[job_id]["status"] = "done"
    async def _rework_qc_gate(job_id, job_dir, result):
        w["gate"] += 1
        if gate_stops:
            JOBS[job_id]["cancel_requested"] = True
        return gate_result
    async def _rework_after(job_id, failed): w["after"].append(list(failed))
    async def _notify_operator(job_id, event, subject="", body_html="", push_message="", tags=None, **k): w["alerts"].append(event); w.setdefault("subjects", []).append(subject)
    def qc_redone(job_, job_dir, redone, deps):
        w["qc_calls"].append([r["scene_id"] for r in redone]); return qc or {"checked": [], "rejected": [], "flagged": [], "unchecked": []}
    sr = types.SimpleNamespace(redo_scenes=real_sr.redo_scenes, record_rework_cost=lambda j, r, t, v, job_dir=None: w["cost"].append(len(r)),
                               lost_generations=lambda jd_, f: w["lost_asked"].append(list(f)) or [], qc_redone=qc_redone)
    va = types.ModuleType("vision_analysis"); va.analyse_output = lambda *a, **k: None
    apr = types.ModuleType("alt_photo_rework"); apr.record_outcome = lambda *a, **k: None; apr.enabled = lambda: False
    sys.modules["vision_analysis"] = va; sys.modules["alt_photo_rework"] = apr
    from datetime import datetime
    n = {"JOBS": JOBS, "JOBS_DIR": root, "_rwp": rwp, "_sr": sr, "Path": Path, "asyncio": asyncio, "log": Log(), "datetime": datetime,
         "_save_job": save, "_redo_deps": _redo_deps, "run_reassemble_only": run_reassemble_only, "_rework_qc_gate": _rework_qc_gate,
         "_rework_after": _rework_after, "_notify_operator": _notify_operator, "_rework_qc_enabled": lambda j: True, "_env_int": lambda k, d: d,
         "_release_job_lock": lambda i: w.__setitem__("lock_released", w["lock_released"] + 1), "_warm_previews": lambda *a, **k: w.__setitem__("warm", w["warm"] + 1),
         "HTTPException": HTTPException, "status_log": __import__("status_log")}   # 2026-12-11 (T-V1): the rework QC notes its phase
    import clip_provenance
    n["clip_provenance"] = clip_provenance
    for name in ("_has_delivered_copy", "_released_partner_job", "_rework_should_stop", "_awaiting_payload", "_missing_clip_scenes", "_stop_review_payload", "_clear_old_stop",
                 "_log_rework_event", "_park_after_rework_crash", "_park_after_rework_stop", "_run_redo"):
        exec(seg(name), n)
    asyncio.run(n["_run_redo"]("j", list(scene_ids or IDS), video=video, strict=strict, policy=policy, label="Rework"))
    return w

def jobx(**extra):
    j = job3(status="running", rework_counts={}, rework_rounds=0, property_name="P")
    j.update(extra); return j

j = jobx()
w = run_redo_world(j, stop_on_clip=1)
check("RW13 stop during clip 1 of 3: 1 clip paid, no reassembly, the gate and retries never run",
      w["clip_calls"] == 1 and w["reassembled"] == 0 and w["gate"] == 0, w)
check("RW14 the job waits for the operator (awaiting_approval) with a message that says it was stopped",
      j["status"] == "awaiting_approval" and "fermato" in j["message"] and "1 scene rifatte" in j["message"] and "2 non partite" in j["message"], j.get("message"))
check("RW15 the clip already made is judged by the clip QC (only that one)", w["qc_calls"] == [["s1"]], w["qc_calls"])
check("RW16 budget: the scene redone counts, the 2 not started are given back, the round stays",
      j["rework_counts"] == {"s1": 1, "s2": 0, "s3": 0} and j["rework_rounds"] == 1, (j["rework_counts"], j["rework_rounds"]))
check("RW17 cost recorded for the 1 clip made", w["cost"] and w["cost"][0] == 1, w["cost"])
check("RW18 the lock is released and the in-progress marker cleared", w["lock_released"] == 1 and "rework_in_progress" not in j, (w["lock_released"], j.get("rework_in_progress")))
check("RW19 a manual job gets no stop alert", w["alerts"] == [], w["alerts"])
check("RW20 the review list keeps the 2 scenes not started (flagged: they still have their old clip), the redone one passed",
      j.get("awaiting_scenes") == {"rejected": [], "flagged": [1, 2], "failed": []}, j.get("awaiting_scenes"))

j = jobx()
w = run_redo_world(j, stop_on_clip=1, qc={"checked": ["s1"], "rejected": [0], "flagged": [], "unchecked": []})
check("RW21 a clip rejected by the QC after a stop is listed for the operator", j["awaiting_scenes"]["rejected"] == [0] and "1 rifiutate" in j["message"], (j.get("awaiting_scenes"), j.get("message")))

j = jobx()
w = run_redo_world(j, stop_on_clip=1, fail=("s1",))
check("RW22 stop + the clip in progress failed: no retry (1 clip call), nothing reassembled", w["clip_calls"] == 1 and w["reassembled"] == 0, w)
check("RW23 nothing redone: every count and the round given back ONCE", j["rework_counts"] == {"s1": 0, "s2": 0, "s3": 0} and j["rework_rounds"] == 0,
      (j["rework_counts"], j["rework_rounds"]))

j = jobx()
w = run_redo_world(j, stop_on_clip=None, fail=("s2",))
check("RW24 control: without a stop a clip that failed is retried (2 retries) and the job is reassembled", w["clip_calls"] == 5 and w["reassembled"] == 1, w)

j = jobx()
w = run_redo_world(j, stop_on_clip=None)
check("RW25 control: without a stop all 3 clips, the QC gate, then reassembly", w["clip_calls"] == 3 and w["gate"] == 1 and w["reassembled"] == 1 and j["status"] == "done", (w, j["status"]))

j = jobx()
w = run_redo_world(j, gate_stops=True, gate_result=False)
check("RW26 stop asked during the QC of the redone clips: no reassembly, the QC is not run again, the job waits",
      w["reassembled"] == 0 and w["gate"] == 1 and w["qc_calls"] == [] and j["status"] == "awaiting_approval", (w, j["status"]))

j = jobx(source="relinx", released=False)
w = run_redo_world(j, stop_on_clip=1)
check("RW27 an unreleased partner job stops the same way and the operator gets ONE stop alert, named as a rework stop",
      j["status"] == "awaiting_approval" and w["alerts"] == ["Partner job stopped"] and w["subjects"] == ["Rifacimento partner fermato: P"], (j["status"], w["alerts"], w.get("subjects")))

j = jobx(source="relinx", released=True, cancel_requested=True)
w = run_redo_world(j, stop_on_clip=1)
check("RW28 a released partner video ignores an old stop: all clips, gate and reassembly as before",
      w["clip_calls"] == 3 and w["gate"] == 1 and w["reassembled"] == 1 and w["alerts"] == [], w)

j = jobx(awaiting_scenes={"rejected": [0, 1, 2], "flagged": [], "failed": []})
w = run_redo_world(j, stop_on_clip=1)
check("RW36 automatic rework / QC approval: the scenes the stop kept from starting stay REJECTED as before; the redone one gets its new verdict",
      j["awaiting_scenes"] == {"rejected": [1, 2], "flagged": [], "failed": []}, j.get("awaiting_scenes"))

j = jobx(cancel_requested=True)
w = run_redo_world(j, scene_ids=["s3"], strict=True, policy=False, old_clips=("s1", "s2"))
check("RW37 added scene (strict) stopped before it starts: no clip call, listed as FAILED (no clip), never 'all passed'",
      w["clip_calls"] == 0 and j["status"] == "awaiting_approval" and j["awaiting_scenes"]["failed"] == [2], (w["clip_calls"], j.get("status"), j.get("awaiting_scenes")))

j = jobx(cancel_requested=True)
w = run_redo_world(j, video=False)
check("RW38 voice-only rework stopped: no voice made, no reassembly, the job waits",
      w["tts"] == 0 and w["reassembled"] == 0 and j["status"] == "awaiting_approval" and j["awaiting_scenes"]["flagged"] == [0, 1, 2], (w, j.get("awaiting_scenes")))

j = jobx()
w = run_redo_world(j, stop_on_clip=4, fail=("s1", "s2"))
check("RW39 stop during a retry: the scene tried before and not retried stays 'failed', so its possible billed generation is still checked",
      w["clip_calls"] == 4 and ["s1", "s2"] in w["lost_asked"] and w["reassembled"] == 0, (w["clip_calls"], w["lost_asked"]))
check("RW40 ... and both get their attempt back, the redone scene keeps it, the round stays",
      j["rework_counts"] == {"s1": 0, "s2": 0, "s3": 1} and j["rework_rounds"] == 1, (j["rework_counts"], j["rework_rounds"]))

j = jobx()
w = run_redo_world(j, stop_on_clip=1)
check("RW41 after the give-back the in-progress marker keeps only the scene really redone (a restart cannot give the others back twice)",
      ["s1"] in w["rip_saved"], w["rip_saved"])

j = jobx(awaiting_scenes={"rejected": [0, 1, 2], "flagged": [], "failed": []},
         scenes=[{"index": 2, "qc_verdict": "approved"}])
w = run_redo_world(j, stop_on_clip=1, scene_ids=["s1", "s2"])
check("RW43 a scene the operator already approved does not come back as rejected after a stop (s3 approved, s2 not started)",
      j["awaiting_scenes"] == {"rejected": [1], "flagged": [], "failed": []}, j.get("awaiting_scenes"))

cfg = lambda *ids: [{"scene_id": x} for x in ids]
rb = ns["_review_list_by_ids"]
check("RW44 batch redo that removes a scene: the review list follows the scene ids (s3 rejected, s1 removed -> position 1)",
      rb({"rejected": [2], "flagged": [0], "failed": []}, cfg("s1", "s2", "s3"), cfg("s2", "s3")) == {"rejected": [1], "flagged": [], "failed": []})
check("RW45 batch redo that reorders: s3 rejected moves to position 0, s1 flagged to 1",
      rb({"rejected": [2], "flagged": [0], "failed": []}, cfg("s1", "s2", "s3"), cfg("s3", "s1", "s2")) == {"rejected": [0], "flagged": [1], "failed": []})
check("RW46 garbage positions are dropped, never moved onto another scene", rb({"rejected": [7, -1, "x"]}, cfg("s1"), cfg("s1")) == {"rejected": [], "flagged": [], "failed": []})
JOBS["dn"] = {"status": "done", "awaiting_scenes": {"rejected": [1], "flagged": [], "failed": []}, "cancel_requested": True}
JOBS["aw2"] = {"status": "awaiting_approval", "awaiting_scenes": {"rejected": [1], "flagged": [], "failed": []}}
ns["_clear_old_stop"]("dn"); ns["_clear_old_stop"]("aw2")
check("RW47 a new operation on a finished job drops an old review list; on a job waiting for the operator it is kept",
      JOBS["dn"]["awaiting_scenes"] == {"rejected": [], "flagged": [], "failed": []} and "cancel_requested" not in JOBS["dn"]
      and JOBS["aw2"]["awaiting_scenes"]["rejected"] == [1], (JOBS["dn"], JOBS["aw2"]))
b = body_of("redo_scenes_batch")
check("RW48 batch redo moves the review list BEFORE it replaces the scene list, and clears an old stop before the status changes",
      0 <= b.find("_review_list_by_ids(") < b.find('job["scenes_config"] = new_scenes_config') < b.find("_clear_old_stop(job_id)") < b.find('job["status"]  = "running"'))
order_ok = all(body_of(f).find("_clear_old_stop(job_id)") < body_of(f).rfind('"running"') for f in ("approve_job", "add_scene", "redo_audio_only")) \
    and body_of("start_generation_for_draft").find("_clear_old_stop(job_id)") < body_of("start_generation_for_draft").find('job["status"]  = "queued"')
check("RW49 every endpoint clears before it changes the status (so the review-list rule sees the old status)", order_ok)

check("RW50 legacy scene list without ids, same length: positions kept", rb({"rejected": [1, 5]}, [{}, {}], [{}, {}]) == {"rejected": [1], "flagged": [], "failed": []})
j = jobx(awaiting_scenes={"rejected": [0, 1, 2], "flagged": [], "failed": []},
         scenes=[{"scene_id": "s3", "index": 2, "qc_verdict": "pass"}])
w = run_redo_world(j, stop_on_clip=1, scene_ids=["s1", "s2"])
check("RW51 a scene that already passed the QC earlier in this rework (alternative-photo pass) is not listed again; the stopped one is",
      j["awaiting_scenes"] == {"rejected": [1], "flagged": [], "failed": []}, j.get("awaiting_scenes"))

mp = {}
exec(seg("_map_internal_status_to_partner_status"), mp)
check("RW42 what Relinx sees after a stop: in_review (as a QC park), released or not; while running: processing",
      mp["_map_internal_status_to_partner_status"]("awaiting_approval", False) == "in_review"
      and mp["_map_internal_status_to_partner_status"]("awaiting_approval", True) == "in_review"
      and mp["_map_internal_status_to_partner_status"]("running", False) == "processing")

# ---------------------------------------------------------------- wiring in the real files
for fn in ("start_generation_for_draft", "resume_interrupted_job", "approve_job", "add_scene", "redo_audio_only", "redo_scenes_batch"):
    check(f"RW29 {fn} clears an old stop before starting", "_clear_old_stop(job_id)" in body_of(fn))
for fn in ("run_pipeline", "_run_redo", "_rework_qc_gate", "_park_after_rework_stop"):
    check(f"RW30 {fn} never clears a stop (it continues the same operation)", "_clear_old_stop" not in body_of(fn) and 'pop("cancel_requested"' not in body_of(fn))
check("RW31 the real deps carry the shared rule", "should_stop=lambda: _rework_should_stop(job_id)" in body_of("_redo_deps"))
check("RW32 no alternative photo after a stop", "and not _rework_should_stop(job_id)" in body_of("_rework_qc_gate"))
ui = Path("ui.html").read_text()
s = ui[ui.index("async function stopCurrentJob()"):]
s = s[:s.index("\n}\n")]
check("RW33 page: a refused stop is shown as refused", "if (!res.ok)" in s and "data.detail" in s, s[:300])
check("RW34 page: it keeps following the job after the click and no longer says the clip in progress is lost",
      "clearInterval(pollTimer)" not in s and "verranno persi" not in s and "si paga" in s, s[:300])
check("RW35 page: the polling ends on a stopped first generation", "job.status === 'stopped'" in ui)

print(f"FAILURES: {len(fails)}")
sys.exit(1 if fails else 0)
