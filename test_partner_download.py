"""test_partner_download.py - 2026-12-01 (Michele): a partner can download a video only after the release (docs/registro.md, LETTURA H, point 1).
No server: the real route and its helpers are cut out of api_server.py and run on a small FastAPI app with made-up jobs and a dummy file."""
import ast, sys, tempfile
from pathlib import Path
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.testclient import TestClient
import partner_messages

fails = []
def check(n, ok, info=""):
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"  -- {info}"))
    if not ok: fails.append(n)

src = Path("api_server.py").read_text()
WANT = {"_partner_hold_fields", "_map_internal_status_to_partner_status", "_partner_failure_fields", "_partner_status_payload", "_has_delivered_copy", "_partner_view_status", "_resolve_real_relinx_job",
        "get_video_status_for_partner", "download_video_for_partner"}
parts = [n for n in ast.parse(src).body if getattr(n, "name", None) in WANT]
if {n.name for n in parts} != WANT:
    print("FAIL PD0 the pieces exist in api_server.py", WANT - {n.name for n in parts}); sys.exit(1)

tmp = tempfile.TemporaryDirectory()
video = Path(tmp.name) / "v.mp4"
video.write_bytes(b"dummy video")
JOBS = {}

async def get_current_partner(x_partner: str = Header(...)):    # stand-in for the key check, which this change does not touch
    return {"partner_id": x_partner}

app = FastAPI()
ns = {"app": app, "JOBS": JOBS, "Depends": Depends, "HTTPException": HTTPException, "FileResponse": FileResponse, "Path": Path,
      "get_current_partner": get_current_partner, "partner_messages": partner_messages}
lines = src.splitlines()
for n in parts:
    exec("\n".join(lines[min([n.lineno] + [d.lineno for d in n.decorator_list]) - 1:n.end_lineno]), ns)
c = TestClient(app)

def job(status, released=None, **k):
    j = {"partner_id": "A", "external_ref": "R", "source": "relinx", "status": status, "property_name": "Casa Bella", "output_path": str(video), **k}
    if released is not None: j["released"] = released
    return j
def get(jid, partner="A"):
    return c.get(f"/v1/videos/{jid}/download", headers={"X-Partner": partner})
NOT_READY = (400, {"detail": "Video not ready"})

JOBS["ok"] = job("done", True)
r = get("ok")
check("PD1 a released video downloads: same file, type and name", (r.status_code, r.content, r.headers.get("content-type")) == (200, b"dummy video", "video/mp4")
      and "Casa_Bella_video.mp4" in r.headers.get("content-disposition", ""), (r.status_code, dict(r.headers)))

for name, rel in (("missing", None), ("false", False)):
    JOBS["no"] = job("done", rel)
    r = get("no")
    check(f"PD2 finished, released {name}: refused", (r.status_code, r.headers["content-type"] == "application/json" and r.json()) == NOT_READY, (r.status_code, r.content[:80]))

STATES = ["draft", "preparing", "queued", "running", "awaiting_approval", "stopped", "interrupted", "failed", "something_new"]
bad = {}
for s in STATES:
    for rel in (None, False, True):
        JOBS["s"] = job(s, rel)
        r = get("s")
        if (r.status_code, r.json() if r.status_code != 200 else None) != NOT_READY: bad[s, rel] = (r.status_code, r.content[:80])
check("PD3 every other state is refused, released or not, and the answer never shows the internal state", not bad, bad)

diff = {}
for s in STATES + ["done"]:
    for rel in (None, False, True):
        JOBS["s"] = job(s, rel)
        link = "video_url" in c.get("/v1/videos/s", headers={"X-Partner": "A"}).json()
        if link != (get("s").status_code == 200): diff[s, rel] = link
check("PD4 the download works exactly when the status answer gives the link", not diff, diff)

JOBS.clear()
JOBS["real"] = job("done", False)
JOBS["dup"] = job("draft", source="relinx_duplicate_retry_x")
a = get("dup").status_code
JOBS["dup"]["released"] = True
b = get("dup").status_code
JOBS["dup"]["released"] = False
JOBS["real"]["released"] = True
check("PD5 a duplicate id follows the release of the real job, not its own", (a, b, get("dup").status_code) == (400, 400, 200), (a, b))

JOBS["x"] = job("done", False)
codes = [get("ok2").status_code, get("x", "B").status_code]
JOBS["x"]["released"] = True
codes.append(get("x", "B").status_code)
check("PD6 unknown job 404; another partner 403, before and after the release", codes == [404, 403, 403], codes)

JOBS["gone"] = job("done", True, output_path=str(video) + ".missing")
JOBS["gone2"] = job("done", False, output_path=str(video) + ".missing")
check("PD7 file missing: 500 only when released, otherwise the same refusal", [get("gone").status_code, get("gone2").status_code] == [500, 400])

JOBS.clear()
JOBS["other_partner"] = job("done", True, partner_id="B")
JOBS["other_ref"] = job("done", True, external_ref="R2")
JOBS["real"] = job("done", False)
JOBS["dup"] = job("draft", source="relinx_duplicate_retry_x")
a = get("dup").status_code
JOBS["real"]["released"] = True
check("PD9 a duplicate never resolves to another partner's job or to another external_ref", (a, get("dup").status_code) == (400, 200), (a, get("dup").status_code))

odd = {}
for s in ("relinx", "web", "", "relinx_duplicate_retry_x"):
    JOBS.clear()
    JOBS["s"] = job("done", False, source=s)
    for q in ("", "?force=true", "?force=1", "?released=true"):
        if c.get("/v1/videos/s/download" + q, headers={"X-Partner": "A"}).status_code != 400: odd[s, q] = 1
check("PD10 no source and no query opens an unreleased video", not odd, odd)

tree = ast.parse(src)
routes = sorted((d.func.attr, d.args[0].value) for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) for d in n.decorator_list
                if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.args and str(getattr(d.args[0], "value", "")).startswith("/v1"))
# 2026-12-15 (block 266): the agency setup routes (profile, pronunciation sample, music previews) were checked against this rule: none of them
# serves a video or a job file (the profile is the agency's own data, the sample is generated audio, the music is a library track)
check("PD11 the partner routes are these eight: a new one must be checked against this rule", routes == [
      ("get", "/v1/agencies/{agency_external_id}/profile"), ("get", "/v1/music/{track}"), ("get", "/v1/videos"), ("get", "/v1/videos/{job_id}"),
      ("get", "/v1/videos/{job_id}/download"), ("post", "/v1/agencies/{agency_external_id}/pronunciation/sample"), ("post", "/v1/videos"),
      ("put", "/v1/agencies/{agency_external_id}/profile")], routes)
sends = [(getattr(f, "name", "?"), [getattr(x, "value", "not fixed") for x in n.args[1:]] + [getattr(k.value, "value", "not fixed") for k in n.keywords])
         for f in tree.body for n in ast.walk(f) if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "_send_partner_webhook"]
check("PD12 only release_job sends completed; every other send is failed", [f for f, e in sends if e == ["completed"]] == ["release_job"]
      and all(e in (["completed"], ["failed"]) for _, e in sends), sends)

dl = next(n for n in tree.body if getattr(n, "name", None) == "download_video_for_partner")
check("PD13 the route uses the shared rule and does not read the release by itself",
      any(isinstance(n, ast.Call) and getattr(n.func, "id", None) == "_partner_status_payload" for n in ast.walk(dl))
      and not any(isinstance(n, ast.Constant) and n.value in ("released", "status") for n in ast.walk(dl)))

# the real release_job, run with and without force: what was saved when the partner was told
import asyncio
rel = next(n for n in tree.body if getattr(n, "name", None) == "release_job")
for force in (False, True):
    disk, told = {}, []
    async def send(jid, event):
        told.append((jid, event, disk.get(jid)))
    R = {"app": FastAPI(), "JOBS": {"r": job("done")}, "HTTPException": HTTPException, "_delivery_block_reason": lambda *a: None, "_send_partner_webhook": send, "datetime": __import__("datetime").datetime,
         "_acquire_job_lock": lambda *a: True, "_release_job_lock": lambda *a: None, "_job_lock_status": lambda *a: {}, "asyncio": asyncio,
         "_deliver_copy": lambda jid, j: True, "log": __import__("logging").getLogger("t")}   # 2026-12-03: the delivered copy (test_versioned_delivery covers it)
    R["_save_job"] = lambda jid: disk.update({jid: R["JOBS"][jid].get("released")})
    exec(ast.get_source_segment(src, rel), R)
    asyncio.run(R["release_job"]("r", force=force))
    check(f"PD8 force={force}: the save of the release is called before the partner is told, once", told == [("r", "completed", True)], told)
tmp.cleanup()
print("\nFAILS", len(fails)); sys.exit(1 if fails else 0)
