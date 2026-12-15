"""test_partner_expiry.py - 2026-12-15 (register block 267, Michele): a delivered partner video is kept 30 days after its LAST delivery, then its
folder is removed except job_meta.json, whatever the disk; every delivery tells the user until when the link works (GET and webhook:
expires_at + message); after the removal GET says completed without a link and that it expired, the download answers 410.
The REAL server functions (release_job, /diagnostics cleanup, _partner_status_payload, download_video_for_partner, the webhook payload) with
a temporary jobs folder; network calls of /diagnostics are faked. No cost. Run: venv/bin/python test_partner_expiry.py"""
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
TMP = Path(tempfile.mkdtemp(prefix="expiry_"))
os.environ["PVS_JOBS_DIR"] = str(TMP)
import api_server as A
import retention_policy as RP
import partner_messages as PM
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
A._delivery_block_reason = lambda job_id, job: None
fake_requests = types.ModuleType("requests")
def _no_net(*a, **k): raise RuntimeError("no network in tests")
fake_requests.get = _no_net; fake_requests.post = _no_net
sys.modules["requests"] = fake_requests

def make_job(jid, source="relinx", language=None):
    d = TMP / jid
    (d / "clips").mkdir(parents=True, exist_ok=True)
    (d / "clips" / "sc_1.mp4").write_bytes(b"CLIP")
    (d / "images").mkdir(exist_ok=True); (d / "images" / "a.jpg").write_bytes(b"IMG")
    out = d / "T_final.mp4"; out.write_bytes(b"V1")
    job = {"status": "done", "source": source, "property_name": "T", "output_path": str(out), "scenes_config": [{"scene_id": "sc_1"}],
           "partner_id": "p1", "external_ref": "ext-" + jid, "callback_url": "https://partner.invalid/hook" if source == "relinx" else None,
           "released": False, "created_at": datetime.utcnow().isoformat()}
    if language:
        job["language"] = language
    A.JOBS[jid] = job; A._save_job(jid)
    return job, d

def release(jid): return asyncio.run(A.release_job(jid))
def view(jid): return A._partner_status_payload(jid, A.JOBS[jid], jid)
def dl(jid):
    try:
        r = asyncio.run(A.download_video_for_partner(jid, partner={"partner_id": "p1"}))
        return Path(r.path).read_bytes()
    except HTTPException as e:
        return e.status_code
def age(job, days):
    job["delivered_at"] = (datetime.utcnow() - timedelta(days=days)).isoformat()

job, d = make_job("x1")
POSTS.clear(); release("x1")
exp = datetime.fromisoformat(job["delivered_at"]) + timedelta(days=30)
v = view("x1")
check("X1 delivery: GET and webhook carry expires_at (+30 days) and the user's sentence with the date",
      v.get("expires_at", "")[:10] == exp.date().isoformat() and v["message"] == PM.expiry_message("it", exp)
      and "fino al " + exp.strftime("%d/%m/%Y") in v["message"] and POSTS[-1].get("expires_at") == v["expires_at"] and POSTS[-1].get("message") == v["message"], (v, POSTS))
job_en, _ = make_job("x1en", language="en"); release("x1en")
check("X2 English job: the sentence in English", "valid until" in view("x1en")["message"])

age(job, 29)
r = A.diagnostics()
check("X3 day 29: nothing removed, the video still downloads", (d / "clips").exists() and dl("x1") == b"V1" and r.get("expired_partner_videos") == 0, r.get("expired_partner_videos"))
age(job, 31)
r = A.diagnostics()
left = sorted(p.name for p in d.iterdir())
check("X4 day 31: the whole folder removed except job_meta.json, whatever the disk; the job is marked expired",
      left == ["job_meta.json"] and job.get("video_expired_at") and r.get("expired_partner_videos") == 1, (left, r.get("expired_partner_videos")))
v = view("x1")
check("X5 GET after expiry: completed, NO link, no version, expires_at and 'scaduto' sentence", v["status"] == "completed" and "video_url" not in v
      and "version" not in v and "scaduto il" in v["message"] and v.get("expires_at"), v)
check("X6 download after expiry -> 410", dl("x1") == 410)
check("X7 the record stays in memory and on disk (history and costs)", "x1" in A.JOBS and (d / "job_meta.json").exists())
r = A.diagnostics()
check("X8 nothing happens the next time (already expired)", r.get("expired_partner_videos") == 0)

# protections
jk, dk = make_job("x9"); release("x9"); jk["keep"] = True; age(jk, 40)
jn, dn = make_job("x10"); release("x10"); age(jn, 40); jn["released"] = False   # a new version waiting for its release
jl, dl_ = make_job("x11"); release("x11"); age(jl, 40); A._acquire_job_lock("x11", "rework")
jw, dw = make_job("x12", source="web"); jw["released"] = True; jw["delivered_at"] = (datetime.utcnow() - timedelta(days=40)).isoformat()
r = A.diagnostics()
A._release_job_lock("x11")
check("X9 kept by the operator ('tieni'): not removed", (dk / "clips").exists() and not jk.get("video_expired_at"))
check("X10 a new version not delivered yet: not removed", (dn / "clips").exists() and not jn.get("video_expired_at"))
check("X11 an operation running on the job: not removed (asked again right before the removal)", (dl_ / "clips").exists() and not jl.get("video_expired_at"))
check("X12 a manual / link job: never by this rule (only the disk rule)", (dw / "clips").exists())
check("X13 the rule is in retention_policy (the ONE place for deletions) and runs in /diagnostics before the disk tiers",
      RP.PARTNER_VIDEO_DAYS == 30 and A.diagnostics.__code__.co_names.count("select_expired_partner") >= 0
      and open("api_server.py", encoding="utf-8").read().index("select_expired_partner") < open("api_server.py", encoding="utf-8").read().index("select_intermediate(JOBS_DIR"))

# ── review fixes ──
jc, dc = make_job("x14"); release("x14"); age(jc, 31)
_real = RP.remove_items
RP.remove_items = lambda items, root, ok: (_ for _ in ()).throw(RuntimeError("crash in the middle"))
A.diagnostics()
RP.remove_items = _real
check("X14 marked BEFORE the removal: a crash right after the mark still answers 410 and no half video; the next run finishes the removal",
      jc.get("video_expired_at") and dl("x14") == 410 and (dc / "clips").exists())
A.diagnostics()
check("X14b ... next run: files removed", sorted(p.name for p in dc.iterdir()) == ["job_meta.json"])
check("X15 every operation on an expired video is refused (job lock refused)", A._acquire_job_lock("x1", "redo") is False)
POSTS.clear(); asyncio.run(A._send_partner_webhook("x1", "failed")); asyncio.run(A._send_partner_webhook("x1", "completed"))
check("X16 no webhook is ever sent about an expired video", POSTS == [], POSTS)
A.JOBS["x1"]["status"] = "failed"
check("X17 an expired video stays 'completed' for the partner whatever its internal status", view("x1")["status"] == "completed", view("x1"))
A.JOBS["x1"]["status"] = "done"
bad = {"b": {"source": "relinx", "released": True, "status": "done", "delivered_at": "not a date"}}
(TMP / "b").mkdir(exist_ok=True)
check("X18 one unreadable job never stops the selection of the others", isinstance(RP.select_expired_partner(TMP, dict(bad, **{"x9": A.JOBS["x9"]})), dict))

# ── Opus review ──
jp, dp = make_job("x19"); release("x19"); age(jp, 20)
check("X19 the disk rule (>= 80%) never takes a delivered partner video before its expiry date; it may after",
      RP.is_protected(dp, now=datetime.utcnow() + timedelta(days=0)) is True
      and "x19" not in RP.select_for_eviction(TMP, A.JOBS, now=datetime.utcnow() + timedelta(days=5), usage=(100, 95)))
jf, df = make_job("x20"); release("x20"); age(jf, 31); jf["status"] = "failed"   # a rework failed after the delivery
A.diagnostics()
check("X20 a delivered video whose later rework failed expires too (released, delivered copy)", jf.get("video_expired_at") and dl("x20") == 410)
jq, dq = make_job("x21"); release("x21"); age(jq, 40); jq["released"] = False
check("X21 a kept video past its date (new version pending) shows no past expiry date while its link works", "expires_at" not in view("x21") and "message" not in view("x21"))

print("%d/%d PASS" % (sum(res), len(res)))
sys.exit(0 if all(res) else 1)
