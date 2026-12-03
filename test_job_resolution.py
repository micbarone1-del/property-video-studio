"""test_job_resolution.py - 2026-12-03 (register block 156, Michele: "Lascia le 3 opzioni selezionabili a livello di job, con default 720p+upscale").
The resolution is chosen per job (360p / 720p upscaled to 1080p / 1080p), sent by the page at creation and at the start of a draft, kept for every
rework, priced by it. No network, no cost. Run: venv/bin/python test_job_resolution.py"""
import asyncio, os, sys, tempfile, types
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import fastapi  # noqa
except Exception:
    print("SKIPPED (fastapi not installed here)"); sys.exit(0)
for n in ("fal_client",):
    if n not in sys.modules:
        try: __import__(n)
        except Exception: sys.modules[n] = types.ModuleType(n)
os.environ["PVS_JOBS_DIR"] = tempfile.mkdtemp()
import api_server as A
from fastapi import HTTPException, BackgroundTasks
F = 0
def chk(n, c, info=""):
    global F
    print(("PASS " if c else "FAIL ") + n + ("" if c else f"  -> {info}")); F += (not c)

chk("R1 the three choices", A.JOB_RESOLUTIONS == ("360p", "720p", "1080p"))
chk("R2 empty = server default (None); a valid value passes", A._chosen_resolution("") is None and A._chosen_resolution(None) is None and A._chosen_resolution("720p") == "720p")
try:
    A._chosen_resolution("4k"); r3 = None
except HTTPException as e:
    r3 = e
chk("R3 any other value: 400", r3 is not None and r3.status_code == 400, r3)
A._raise_if_generation_paused = lambda: None
A.JOBS["d1"] = {"status": "draft", "scenes_config": []}
A.run_pipeline_for_draft = None
calls = []
async def _noop(*a, **k): calls.append(1)
try:
    asyncio.run(A.start_generation_for_draft("d1", BackgroundTasks(), luma_resolution="1080p"))
except Exception as e:
    pass
chk("R4 start of a draft with a choice: the job keeps it", A.JOBS["d1"].get("luma_resolution") == "1080p", A.JOBS["d1"])
A.JOBS["d2"] = {"status": "done"}
try:
    asyncio.run(A.start_generation_for_draft("d2", BackgroundTasks(), luma_resolution="360p")); r5 = None
except HTTPException as e:
    r5 = e
chk("R5 a generated job cannot change resolution (a video never mixes resolutions)", r5 is not None and "luma_resolution" not in A.JOBS["d2"], r5)
src = open("api_server.py").read()
chk("R6 the pipeline stamps the job's own choice and passes it to every clip; the actual cost is priced at it",
    'JOBS[job_id]["luma_resolution"] = job_resolution(JOBS[job_id])' in src and 'resolution=JOBS[job_id]["luma_resolution"],' in src
    and 'resolution=job_resolution(JOBS[job_id]),' in src)
sr = open("scene_rework.py").read()
chk("R7 a rework generates and prices at the job's resolution", sr.count("resolution=_job_resolution(job)") == 2)
ui = open("ui.html").read()
chk("R8 page: the select with the 3 choices, sent at creation (draft and direct) and at the start of a draft, read-only once generated",
    'id="luma-resolution"' in ui and ui.count("fd.append('luma_resolution'") + ui.count('fd.append(\'luma_resolution\',   ') >= 2
    and "_sfd.append('luma_resolution', chosenResolution())" in ui and "_rs.disabled = (job.status || 'draft') !== 'draft'" in ui)
r = A.infra_cost_per_job_endpoint()
chk("R9 /cost/infra gives the rate of each resolution (720p < 1080p, upscale included) and the server default",
    set(r["luma_eur_per_sec_by_res"]) == {"360p", "720p", "1080p"} and r["luma_eur_per_sec_by_res"]["720p"] < r["luma_eur_per_sec_by_res"]["1080p"] and r["default_resolution"] in A.JOB_RESOLUTIONS, r)
print("FAILS", F); sys.exit(1 if F else 0)
