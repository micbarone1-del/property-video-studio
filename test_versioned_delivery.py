"""test_versioned_delivery.py - 2026-12-03 (register block 149, Michele): a partner video already delivered stays what the partner sees and
downloads until a NEW version is approved and released; then the "completed" webhook goes again with updated_at. The REAL server functions
(release_job, run_reassemble_only, _partner_status_payload, download_video_for_partner, reject_job, _send_partner_webhook) with fakes only
for the assembly and the webhook POST. No network, no cost. Run: venv/bin/python test_versioned_delivery.py"""
import asyncio, os, sys, tempfile, types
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
TMP = Path(tempfile.mkdtemp())
os.environ["PVS_JOBS_DIR"] = str(TMP)
import api_server as A
import video_assembly as VA
import release_rule as RR
from fastapi import HTTPException
A.JOBS_DIR = TMP

res = []
def check(name, ok, info=""):
    res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  -> " + str(info)[:400]))

POSTS = []
def fake_post(job_id, job, event):
    POSTS.append(A._partner_webhook_payload(job_id, job, event)); return True, 200, None
A._post_partner_webhook_once = fake_post
async def noop(*a, **k): return None
A._notify_operator = noop
A._warm_previews = lambda *a, **k: None
A._delivery_block_reason = lambda job_id, job: None
A._overlay_narration_audio = lambda *a, **k: None
NEXT = {"video": b"V2"}
def fake_assemble(**kw):
    Path(kw["output_path"]).write_bytes(NEXT["video"]); return True
VA.assemble_property_video = fake_assemble

def make_job(jid, source="relinx", released=False, video=b"V1"):
    d = TMP / jid
    (d / "clips").mkdir(parents=True, exist_ok=True)
    (d / "clips" / "sc_1.mp4").write_bytes(b"CLIP")
    out = d / "T_final.mp4"; out.write_bytes(video)
    job = {"status": "done", "source": source, "property_name": "T", "output_path": str(out), "scenes_config": [{"scene_id": "sc_1"}],
           "partner_id": "p1", "external_ref": "ext-" + jid, "callback_url": "https://partner.invalid/hook" if source == "relinx" else None,
           "released": released, "released_at": "2026-12-01T10:00:00" if released else None}
    A.JOBS[jid] = job
    return job, d

def release(jid):
    return asyncio.run(A.release_job(jid))
def reassemble(jid):
    A._acquire_job_lock(jid, "t"); asyncio.run(A.run_reassemble_only(jid))
def view(jid):
    return A._partner_status_payload(jid, A.JOBS[jid], jid)
def download(jid):
    r = asyncio.run(A.download_video_for_partner(jid, partner={"partner_id": "p1"}))
    return Path(r.path).read_bytes()

job, d = make_job("v1")
POSTS.clear(); release("v1"); A._RELEASE_NOTIFIED.add("v1")
check("V1 first release: a delivered copy equal to the video, count 1, 'completed' webhook WITHOUT updated_at (as today)",
      (d / "delivered.mp4").read_bytes() == b"V1" and job["delivered_count"] == 1 and POSTS and POSTS[-1]["status"] == "completed"
      and "updated_at" not in POSTS[-1] and download("v1") == b"V1", (job, POSTS))
first_release = job["released_at"]
job["status"] = "running"
check("V2 the delivered video is being reworked (running): the partner still sees 'completed' with its link, and downloads the delivered video",
      view("v1")["status"] == "completed" and "video_url" in view("v1") and download("v1") == b"V1", view("v1"))
job["status"] = "done"; POSTS.clear()
reassemble("v1")
check("V3 the new version is assembled: NOT delivered (released back to false), the partner still downloads the OLD one, no webhook",
      job["released"] is False and Path(job["output_path"]).read_bytes() == b"V2" and download("v1") == b"V1" and view("v1")["status"] == "completed"
      and POSTS == [], (job.get("released"), POSTS))
check("V4b manual release mode: the 'ready to release' notice is sent again for the new version", "v1" not in A._RELEASE_NOTIFIED and "v1" in RR.new_notices(A.JOBS, set(A._RELEASE_NOTIFIED), False))
check("V4 the new version waits for a release like any finished partner job (automatic release mode releases it, manual mode tells the operator)",
      RR.releasable(job))
asyncio.run(A._send_partner_webhook("v1", "failed"))
check("V5 a failure during the update never sends 'failed' to the partner (it has its video)", POSTS == [], POSTS)
try:
    asyncio.run(A.reject_job("v1", note="x")); rj = None
except HTTPException as e:
    rj = e
check("V6 'Rifiuta' is refused on an update of a delivered video (the delivered one stays valid)", rj is not None and rj.status_code == 400 and job["status"] == "done", rj)
A._release_job_lock("v1")
release("v1")
check("V7 second release: the partner now downloads the NEW version, count 2, webhook 'completed' WITH updated_at; the first release time is kept",
      download("v1") == b"V2" and job["delivered_count"] == 2 and POSTS and POSTS[-1]["status"] == "completed" and POSTS[-1].get("updated_at") == job["delivered_at"]
      and job["released_at"] == first_release, (POSTS, job.get("released_at")))
check("V8 the stop rule: a delivered video under rework may be stopped (the partner sees nothing of it)", not A._released_partner_job(job))

job, d = make_job("v9", released=True, video=b"OLD")
NEXT["video"] = b"NEW"; POSTS.clear()
reassemble("v9")
check("V9 a video released BEFORE this change: the reassembly first keeps the delivered video, then the partner keeps downloading it",
      (d / "delivered.mp4").read_bytes() == b"OLD" and download("v9") == b"OLD" and job["delivered_at"] == "2026-12-01T10:00:00"
      and job["released"] is False and POSTS == [], (job.get("delivered_at"), job.get("released")))

job, d = make_job("v10", source="web")
release("v10")
check("V10 a manual / link job: released as before, no copy", job["released"] is True and "delivered_path" not in job and not (d / "delivered.mp4").exists())

job, d = make_job("v11"); job["status"] = "running"
check("V11 a partner job never released: the states as before (running -> processing, no link)", view("v11")["status"] == "processing" and "video_url" not in view("v11"))

job, d = make_job("v12")
Path(job["output_path"]).unlink(); POSTS.clear()
try:
    release("v12"); r12 = None
except HTTPException as e:
    r12 = e
check("V12 the copy cannot be made (final video missing): 500, nothing released, no webhook", r12 is not None and r12.status_code == 500 and not job.get("released") and POSTS == [], r12)

job, d = make_job("v13"); release("v13"); job["status"] = "failed"
check("V13 a delivered job that later fails internally: the partner still sees 'completed', its link and no failure fields",
      view("v13") == {"id": "v13", "external_ref": "ext-v13", "status": "completed", "video_url": "https://api.propertyvideostudioai.com/v1/videos/v13/download"}, view("v13"))

# ── V14-V19 (review of block 149) ──
import time
job, d = make_job("v14", released=True, video=b"OLD14")
check("V14 a video released before this change gets its copy at the server start (the sync rule), delivered at its release time",
      A._sync_delivery_state("v14", job) and (d / "delivered.mp4").read_bytes() == b"OLD14" and job["delivered_at"] == "2026-12-01T10:00:00" and job["released"] is True)
check("V14b nothing changes the second time (same file)", A._sync_delivery_state("v14", job) is False and job["released"] is True)
time.sleep(0.02); Path(job["output_path"]).write_bytes(b"CUT-BY-RESTART"); os.utime(job["output_path"], None)
A._RELEASE_NOTIFIED.add("v14")
check("V15 the final video was rewritten but the job still says released (restart or error after writing): new version to release, operator told again",
      A._sync_delivery_state("v14", job) and job["released"] is False and "v14" not in A._RELEASE_NOTIFIED and download("v14") == b"OLD14")
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "api_server.py"), encoding="utf-8").read()
import ast
tree = ast.parse(src)
def body(name):
    f = next(n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name)
    return ast.get_source_segment(src, f)
check("V16 the server start runs the sync rule on every job, after the orphan recovery",
      "_sync_delivery_state(_jid, _j)" in body("_notify_recovered_orphans") and body("_notify_recovered_orphans").index("_recover_orphans") < body("_notify_recovered_orphans").index("_sync_delivery_state"))
check("V17 a delivered job that later failed is still THE answer to a repeated request with its external_ref (no new paid job)",
      '(j.get("status") != "failed" or _has_delivered_copy(j))' in body("create_video_from_partner"))
job, d = make_job("v18"); A._acquire_job_lock("v18", "reassembly")
try:
    release("v18"); r18 = None
except HTTPException as e:
    r18 = e
A._release_job_lock("v18")
check("V18 a release while the job is busy (lock held): refused 409, nothing copied", r18 is not None and r18.status_code == 409 and not (d / "delivered.mp4").exists(), r18)
op = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "operator_page.html"), encoding="utf-8").read()
check("V19 operator page: a new version shows 'nuova versione da consegnare' with its release button and no 'Rifiuta'; partner videos waiting for a release are not hidden after 72 h",
      "nuova versione da consegnare" in op and 'not (j.get("source") == "relinx" and not j.get("released"))' in body("operator_status") and '"delivered_count"' in body("operator_status"))
print("%d/%d PASS" % (sum(res), len(res)))
sys.exit(0 if all(res) else 1)
