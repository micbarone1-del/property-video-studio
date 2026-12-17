"""2026-12-17 (PREV-4, register 278): the reason of every rework is kept (job["rework_log"]) with the QC verdict as it was BEFORE the rework.
No network, zero cost."""
import os, sys, re, json
from datetime import datetime
sys.path.insert(0, os.getcwd())
import rework_policy as rp
ok_all = True
def chk(name, cond, info=""):
    global ok_all
    print(("PASS " if cond else "FAIL ") + name + (f"  [{info}]" if (info and not cond) else ""))
    if not cond: ok_all = False

def job():
    return {"scenes_config": [{"scene_id": "sc_a"}, {"scene_id": "sc_b"}, {"scene_id": "sc_c"}],
            "qc_results": [{"scene": 1, "type": "video", "verdict": "flag", "severity": "minor", "issues": ["old"]},
                           {"scene": 1, "type": "video", "verdict": "reject", "severity": "major", "structural_hallucinations": True,
                            "people_detected": False, "space_matches": True, "issues": ["door invented left", "x", "y", "z"]}]}
j = job()
out = rp.log_reasons(j, ["sc_b"], "manual", {"sc_b": "struttura_inventata"}, now=datetime(2026, 12, 17))
e = out[0] if out else {}
chk("R1 manual rework: one line with scene number (from 1), trigger, the operator's code", e.get("scene") == 2 and e.get("trigger") == "manual"
    and e.get("reason") == "struttura_inventata" and j["rework_log"] == out, e)
chk("R2 the QC verdict at that moment is kept (latest entry for the scene, max 3 issues)", e.get("qc", {}).get("verdict") == "reject"
    and e["qc"]["severity"] == "major" and e["qc"]["structural_hallucinations"] is True and len(e["qc"]["issues"]) == 3, e.get("qc"))
j = job()
out = rp.log_reasons(j, ["sc_b", "sc_c"], "auto_qc")
chk("R3 a QC trigger without an operator code = 'qc'; a scene without QC has qc None", [x["reason"] for x in out] == ["qc", "qc"] and out[1]["qc"] is None, out)
j = job()
out = rp.log_reasons(j, ["sc_a"], "manual", None)
chk("R4 manual without a reason = 'non_indicato' (never blocks the rework)", out[0]["reason"] == "non_indicato")
out = rp.log_reasons(job(), ["sc_a"], "manual", {"sc_a": {"code": "boh", "note": "nota"}})
chk("R5 unknown code -> 'altro' with the code in the note", out[0]["reason"] == "altro" and "boh" in out[0]["note"], out)
out = rp.log_reasons(job(), ["sc_a"], "manual", {"sc_a": {"code": "altro", "note": "luce strana"}})
chk("R6 'altro' keeps the operator's note", out[0]["reason"] == "altro" and out[0]["note"] == "luce strana")
out = rp.log_reasons(job(), ["sc_a"], "weird")
chk("R7 an unknown trigger is recorded as manual", out[0]["trigger"] == "manual")
chk("R8 never raises on bad input", rp.log_reasons(None, ["x"], "manual") == [] and rp.log_reasons({"scenes_config": None}, ["x"], "manual")[0]["scene"] is None)
j = job()
for k in range(rp.REWORK_LOG_MAX + 20):
    rp.log_reasons(j, ["sc_a"], "manual", {"sc_a": "qualita"})
chk("R9 the log keeps the last REWORK_LOG_MAX lines", len(j["rework_log"]) == rp.REWORK_LOG_MAX)
j = job(); j["scenes_config"] = [{"scene_id": "sc_b"}, {"scene_id": "sc_a"}, {"scene_id": "sc_c"}]   # sc_b moved first in the same submit
out = rp.log_reasons(j, ["sc_b"], "manual", {"sc_b": "qualita"}, qc_scene_ids=["sc_a", "sc_b", "sc_c"])
chk("R9b (review) reordered in the same submit: scene number from the NEW order, QC snapshot from the OLD position", out[0]["scene"] == 1
    and out[0]["qc"]["verdict"] == "reject", out)
chk("R10 the reason list covers the 2026-12-04 causes (A-G) plus specks and quality", set(rp.REWORK_REASONS) >= {"struttura_inventata", "dettagli_cambiati",
    "inquadratura_sbagliata", "posto_diverso", "persona", "deformazione", "scritte", "neve_puntini", "qualita", "altro"})

src = open("api_server.py", encoding="utf-8").read()
ui = open("ui.html", encoding="utf-8").read()
run = src[src.index("async def _run_redo("):src.index("async def run_redo_scene(")]
chk("R11 the ONE runner logs before the redo, only for a real rework (policy), audio = 'audio'",
    run.index("_rwp.log_reasons(job, scene_ids") < run.index("result = await _sr.redo_scenes(") and 'trigger or ("manual" if video else "audio")' in run
    and run.index("if policy and scene_ids:") < run.index("_rwp.log_reasons"))
chk("R12 entry points pass their trigger: auto_qc, alt_photo, qc_review (approve), manual (redo-batch)",
    'label="Rework automatico",\n                                trigger="auto_qc"' in src and 'trigger="alt_photo"' in src
    and 'trigger="qc_review", reasons=_reasons or None' in src and 'trigger="manual",\n                              reasons=' in src)
chk("R13 redo-batch takes rework_reasons (optional; malformed never blocks)", "rework_reasons: str = Form(None)" in src and "_reasons = None   # a malformed reason never blocks" in src)
chk("R14 GET /rework-reasons serves the one list", '@app.get("/rework-reasons")' in src and "_rwp.REWORK_REASONS" in src)
chk("R15 UI: the Rifai panel asks the reason, Genera refuses without it (new/replaced photos excepted), reasons sent",
    "reworkReasonSelect(i, saved.rework_reason)" in ui and "Scegli il motivo del rifacimento per la scena" in ui
    and "newlyAddedSceneIndices.has(idx) ||" in ui and "fd.append('rework_reasons'" in ui
    and "if (!_sel) return;" in ui and "ensureReasonSelect(i);" in ui and 'rework_reason = ""' in ui and "qc_scene_ids=_qc_ids_before" in src and "rework_reason: (document.getElementById(`rw-reason-${i}`)" in ui)
print("ALL PASS" if ok_all else "SOME FAILED")
sys.exit(0 if ok_all else 1)
