"""REBUILD-DRAFT (2026-12-10, register block 199): "Ricostruisci bozza" builds a Relinx draft again from the request Relinx already sent.
The real endpoint and the real request models are cut out of api_server.py and run with stand-ins (no server, no network, no cost).
Run with the venv (pydantic): venv/bin/python test_rebuild_draft.py"""
import os, sys, ast, asyncio, tempfile, types, json, copy, shutil
from pathlib import Path
from datetime import datetime
from pydantic import BaseModel

fails = []; total = 0
def check(name, cond, extra=""):
    global total
    total += 1
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))
    if not cond: fails.append(name)

SRC = open("api_server.py").read()
TREE = ast.parse(SRC)
def cut(*names):
    out = [ast.get_source_segment(SRC, n) for n in TREE.body
           if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.name in names]
    assert len(out) == len(names), (names, len(out))
    return "\n\n".join(out)

class HTTPException(Exception):
    def __init__(self, status_code, detail): self.status_code, self.detail = status_code, detail
class Log:
    def __getattr__(self, k): return lambda *a, **kw: None
class BG:
    def __init__(self): self.tasks = []
    def add_task(self, f, *a, **kw): self.tasks.append((f, a, kw))
async def _build_relinx_job_in_background(job_id, payload, agency): pass

tmp = Path(tempfile.mkdtemp())
JOBS, CHECKED, LOCKS, SAVED = {}, {}, set(), []
def acquire(jid, op):
    if jid in LOCKS: return False
    LOCKS.add(jid); return True
AGENCIES = {"ag1": {"agency_id": "ag1", "name": "Agenzia Uno"}}
ns = dict(BaseModel=BaseModel, shutil=shutil, HTTPException=HTTPException, log=Log(), JOBS=JOBS, JOBS_DIR=tmp, datetime=datetime,
          _AUTO_START_CHECKED=CHECKED, _acquire_job_lock=acquire, _release_job_lock=lambda j: LOCKS.discard(j),
          _job_lock_status=lambda j: {"operation": "test"}, _save_job=lambda j: SAVED.append(j),
          _build_relinx_job_in_background=_build_relinx_job_in_background, BackgroundTasks=BG,
          cost_model=types.SimpleNamespace(get_agency=lambda a: AGENCIES.get(a)))
exec(cut("RelinxPhoto", "RelinxVideoRequest", "rebuild_partner_draft"), ns)
rebuild = ns["rebuild_partner_draft"]

PAYLOAD = {"external_ref": "crm-1", "agency_name": "Agenzia Uno", "description": "Bel trilocale", "callback_url": "https://example.invalid/cb",
           "photos": [{"url": "https://example.invalid/1.jpg", "category": "kitchen"}], "voice_id": "", "intelligence": {"x": 1}, "poi": []}
def make(jid, **kw):
    j = {"status": "draft", "source": "relinx", "external_ref": "crm-1", "agency_id": "ag1", "partner_payload": copy.deepcopy(PAYLOAD),
         "scenes_config": [{"category": c} for c in ("exterior", "living", "bathrooms", "exterior")], "narration_duration_secs": 30.2,
         "auto_start": {"state": "refused", "reason": "C3"}, "failure_code": "old", "message": "old",
         "narration_text": "vecchia", "narration_path": "x/narration.mp3", "timeline": [1], "scene_facts": [1], "selection_report": {"a": 1},
         "claude_usage": {"cost_eur": 0.12}, "cost_estimate": {"total": 5}}
    j.update(kw); JOBS[jid] = j
    d = tmp / jid; (d / "images").mkdir(parents=True)
    (d / "job_meta.json").write_text(json.dumps({"old": True}))
    for i in range(4): (d / "images" / f"scene_{i:03d}.jpg").write_bytes(b"img%d" % i)
    (d / "narration.mp3").write_bytes(b"mp3")
    return j
def call(jid):
    bg = BG()
    try:
        return asyncio.run(rebuild(jid, bg)), bg, None
    except HTTPException as e:
        return None, bg, e
def files(jid):
    return sorted(str(p.relative_to(tmp / jid)) + ":" + p.read_bytes().decode() for p in (tmp / jid).rglob("*") if p.is_file())

_, bg, e = call("nope")
check("R1 unknown job: 404, nothing started", e and e.status_code == 404 and not bg.tasks)
make("done1", status="done")
_, bg, e = call("done1")
check("R2 a job that is not a draft is refused (400)", e and e.status_code == 400 and not bg.tasks and JOBS["done1"]["status"] == "done")
make("man1", source=None)
_, bg, e = call("man1")
check("R3 a manual (non-Relinx) draft is refused", e and e.status_code == 400 and not bg.tasks)
make("tr1", partner_payload={"_truncated": True, "_chars": 99, "text": "{"})
_, bg, e = call("tr1")
check("R4 a truncated stored request is refused", e and e.status_code == 400 and "send it again" in e.detail and not bg.tasks)
make("np1", partner_payload=None)
_, bg, e = call("np1")
check("R5 a draft without the stored request is refused", e and e.status_code == 400 and not bg.tasks)
bad = copy.deepcopy(PAYLOAD); bad.pop("description")
make("bad1", partner_payload=bad)
_, bg, e = call("bad1")
check("R6 a stored request the model cannot read is refused", e and e.status_code == 400 and not bg.tasks and JOBS["bad1"]["status"] == "draft")
other = copy.deepcopy(PAYLOAD); other["external_ref"] = "crm-2"
make("ref1", partner_payload=other)
_, bg, e = call("ref1")
check("R7 a stored request with another external_ref is refused", e and e.status_code == 400 and not bg.tasks)
make("ag0", agency_id="missing")
_, bg, e = call("ag0")
check("R8 a missing agency is refused", e and e.status_code == 400 and not bg.tasks)
make("busy1"); LOCKS.add("busy1")
before = files("busy1")
_, bg, e = call("busy1")
check("R9 a busy job is refused (409) and its files are untouched", e and e.status_code == 409 and not bg.tasks and files("busy1") == before
      and JOBS["busy1"]["status"] == "draft")
LOCKS.discard("busy1")

j = make("ok1"); CHECKED["ok1"] = [("PASS", "x", "old")]
before = files("ok1")
r, bg, e = call("ok1")
check("R10 a Relinx draft is accepted: queued, same job", e is None and r["status"] == "queued" and j["status"] == "queued" and j["progress"] == 0)
check("R11 the SAME builder is started once, with the stored request and the job's agency",
      len(bg.tasks) == 1 and bg.tasks[0][0] is _build_relinx_job_in_background and bg.tasks[0][1][0] == "ok1"
      and bg.tasks[0][1][1].external_ref == "crm-1" and bg.tasks[0][1][1].photos[0].url == PAYLOAD["photos"][0]["url"]
      and bg.tasks[0][1][2]["agency_id"] == "ag1")
check("R12 the old refusal and failure fields are gone, the cached auto-start check too",
      "auto_start" not in j and "failure_code" not in j and "ok1" not in CHECKED)
check("R13 the old draft scenes are cleared (the page does not show them while it rebuilds)", j["scenes_config"] == [] and j["total_scenes"] == 0)
after = files("ok1")
kd = [p for p in (tmp / "ok1").iterdir() if p.name.startswith("before_rebuild_")]
check("R14 NOTHING is deleted: the old images, narration and job_meta.json are all in before_rebuild_<time>, same content",
      len(kd) == 1 and not (tmp / "ok1" / "images").exists() and not (tmp / "ok1" / "narration.mp3").exists()
      and sorted(x.split(":", 1)[1] for x in before) == sorted(x.split(":", 1)[1] for x in after if x.startswith("before_rebuild_"))
      and (kd[0] / "job_meta.json").exists() and len(list((kd[0] / "images").iterdir())) == 4, after)
h = j.get("draft_rebuilds") or []
check("R15 the history keeps a summary of the old draft, its costs and where it was kept", len(h) == 1 and h[0]["scenes"] == 4 and h[0]["narration_secs"] == 30.2
      and h[0]["auto_start"]["state"] == "refused" and h[0]["kept_in"] == kd[0].name and h[0]["claude_usage"] == {"cost_eur": 0.12}
      and sorted(h[0]["kept_files"]) == ["images", "job_meta.json", "narration.mp3"] and r["kept_files"] == h[0]["kept_files"])
check("R15b the old narration is no longer shown as current (a failed rebuild would show nothing stale)",
      not any(k in j for k in ("narration_text", "narration_path", "narration_duration_secs", "timeline", "scene_facts", "selection_report")))
check("R16 the lock is released and the job saved", "ok1" not in LOCKS and "ok1" in SAVED)
check("R17 the stored request itself is unchanged", j["partner_payload"] == PAYLOAD)
_, bg2, e2 = call("ok1")
check("R18 while it rebuilds (queued) a second press is refused", e2 and e2.status_code == 400 and not bg2.tasks)

j2 = make("nofiles"); shutil.rmtree(tmp / "nofiles")   # scratch folder of this test only
r, bg, e = call("nofiles")
check("R19 a draft without files on disk is still rebuilt (nothing to set aside)", e is None and r["kept_files"] == [] and len(bg.tasks) == 1)

# a move that fails half way: what was moved goes back, the draft stays as it was, nothing is started
j3 = make("half"); before = files("half")
real_rename = Path.rename
def bad_rename(self, target):
    if self.name == "narration.mp3" and "before_rebuild_" in str(target): raise OSError("disk says no")
    return real_rename(self, target)
Path.rename = bad_rename
r, bg, e = call("half")
Path.rename = real_rename
check("R24 a failed move puts back what was moved: the draft is unchanged, nothing started, lock released",
      e and e.status_code == 500 and not bg.tasks and j3["status"] == "draft" and (tmp / "half" / "images").exists()
      and (tmp / "half" / "narration.mp3").exists() and j3.get("auto_start") and "half" not in LOCKS
      and sorted(x.split(":", 1)[1] for x in files("half") if not x.startswith("before_rebuild_")) == sorted(x.split(":", 1)[1] for x in before))

# the builder: on a photo gap / portrait photos it removes only the photos it just downloaded, never the job folder
b = cut("_build_relinx_job_in_background")
check("R20 the builder never removes the whole job folder any more", "rmtree(str(job_dir)" not in b and b.count("rmtree(str(img_dir)") == 2)
check("R20b the builder drops the cached auto-start check when the new draft is saved",
      b.index("_AUTO_START_CHECKED.pop(job_id, None)") > b.index('"status": "draft"') and b.index("_AUTO_START_CHECKED.pop(job_id, None)") < b.index("_send_new_partner_job_alert"))
check("R21 one builder: rebuild and new partner job call the same function",
      SRC.count("async def _build_relinx_job_in_background") == 1 and SRC.count("add_task(_build_relinx_job_in_background") == 2)
st = cut("operator_status")
check("R22 operator page: the button is offered only for a Relinx draft with the full stored request",
      '"can_rebuild": j.get("source") == "relinx" and j.get("status") == "draft"' in st and '_truncated' in st)
page = open("operator_page.html").read()
check("R23 operator page: button calls the endpoint after a confirmation", "rebuildDraft(" in page and "/rebuild-draft" in page
      and "confirm('Ricostruire" in page)

print(f"\nRESULT: {'ALL PASS' if not fails else 'FAILURES'} ({total - len(fails)}/{total})")
for n in fails: print("FAIL", n)
raise SystemExit(1 if fails else 0)
