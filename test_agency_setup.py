"""test_agency_setup.py - 2026-12-15 (register block 266, Michele): agency setup through the partner API.
Profile (GET/PUT), pronunciation samples (max 5), a narrated video held "queued" until the pronunciation is confirmed (7 days, then failed with
pronunciation_not_confirmed), confirmation by the partner or the operator starts it, voiceless videos start at once, music "auto" by property
type, the hold survives a restart. The REAL server functions with a temporary data and jobs folder; the voice, the builder and the webhook POST
are fakes. No network, no cost. Run: venv/bin/python test_agency_setup.py"""
import asyncio, json, os, sys, tempfile, types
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
TMP = Path(tempfile.mkdtemp(prefix="agsetup_"))
(TMP / "data" / "music").mkdir(parents=True)
for t in ("abstract_beauty", "acoustic_guitar", "cinematic", "elegant_piano", "luxury_real_estate"):
    (TMP / "data" / "music" / f"{t}.mp3").write_bytes(b"ID3")
os.environ["PVS_DATA_DIR"] = str(TMP / "data")
os.environ["PVS_JOBS_DIR"] = str(TMP / "jobs")
os.environ["PVS_PARTNER_AGENCY_LIMIT_24H"] = "50"   # several requests per agency in this test
import api_server as A
import cost_model as CM
import agency_pronunciation as AP
import job_recovery as JR
from fastapi import HTTPException
A.JOBS_DIR = TMP / "jobs"; A.JOBS_DIR.mkdir(exist_ok=True)

res = []
def check(name, ok, info=""):
    res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  -> " + str(info)[:400]))

POSTS, BUILT, TTS = [], [], []
def fake_post(job_id, job, event):
    POSTS.append(A._partner_webhook_payload(job_id, job, event)); return True, 200, None
A._post_partner_webhook_once = fake_post
async def fake_build(job_id, payload, agency):
    BUILT.append(job_id); A.JOBS[job_id]["status"] = "draft"
A._build_relinx_job_in_background = fake_build
async def fake_sample(pron):
    TTS.append(pron); return b"MP3"
A._pronunciation_sample_mp3 = fake_sample
async def noop(*a, **k): return None
A._notify_operator = noop

P = {"partner_id": "pt_test"}
def run(coro): return asyncio.run(coro)
def err(coro):
    try:
        run(coro); return None
    except HTTPException as e:
        return e.status_code

class BG:   # FastAPI BackgroundTasks stand-in: the builder is run at once (our fake only marks the job)
    def __init__(self): self.tasks = []
    def add_task(self, fn, *a, **k): self.tasks.append((fn, a, k))
class Req:
    def __init__(self, body): self._b = body
    async def json(self): return self._b

def request(ext_ref, agency_ext="ag-1", presentation=None, desc="Appartamento luminoso in centro", name="Via Roma 1"):
    body = {"external_ref": ext_ref, "agency_name": "THRINAKIE GROUP", "agency_external_id": agency_ext, "property_name": name,
            "description": desc, "photos": [{"url": "https://x.invalid/%d.jpg" % i} for i in range(6)], "callback_url": "https://partner.invalid/hook"}
    if presentation is not None:
        body["presentation"] = presentation
    payload = A.RelinxVideoRequest(**body)
    bg = BG()
    out = run(A.create_video_from_partner(payload=payload, background_tasks=bg, request=Req(body), partner=P))
    for fn, a, k in bg.tasks:
        if fn is fake_build or getattr(fn, "__name__", "") == "fake_build":
            run(fn(*a, **k))
    return out, bg

# ── profile ──
check("AS1 GET profile of an unknown agency -> 404", err(A.get_agency_profile("ag-1", partner=P)) == 404)
check("AS2 PUT of a NEW agency without agency_name -> 422, nothing created",
      err(A.put_agency_profile("ag-1", A.AgencyProfileUpdate(pronunciation="Trinachie"), partner=P)) == 422 and not CM.find_agency_by_partner_ref("pt_test", "ag-1"))
check("AS3 PUT with a wrong default (unknown track / font) -> 422, nothing created",
      err(A.put_agency_profile("ag-1", A.AgencyProfileUpdate(agency_name="THRINAKIE GROUP", defaults={"music": "rock"}), partner=P)) == 422
      and err(A.put_agency_profile("ag-1", A.AgencyProfileUpdate(agency_name="THRINAKIE GROUP", defaults={"font": "comic"}), partner=P)) == 422
      and not CM.find_agency_by_partner_ref("pt_test", "ag-1"))
pr = run(A.put_agency_profile("ag-1", A.AgencyProfileUpdate(agency_name="THRINAKIE GROUP", defaults={"voice": True, "music": "auto", "captions": True, "font": "classico"}), partner=P))
check("AS4 PUT creates the agency: proposed pronunciation (no capitals), NOT confirmed, 5 samples, defaults stored, options listed",
      pr["agency_name"] == "THRINAKIE GROUP" and pr["pronunciation"] == "Thrinakie Group" and pr["pronunciation_confirmed"] is False
      and pr["pronunciation_samples_left"] == 5 and pr["defaults"] == {"voice": True, "music": "auto", "captions": True, "font": "classico"}
      and pr["music_options"][:2] == [False, "auto"] and "elegant_piano" in pr["music_options"] and pr["font_options"] == ["anni20", "classico", "elegante", "moderno"]
      and pr["music_previews"]["cinematic"].endswith("/v1/music/cinematic"), pr)
check("AS5 GET profile returns the same", run(A.get_agency_profile("ag-1", partner=P)) == pr)
check("AS6 another partner does not see this agency (404)", err(A.get_agency_profile("ag-1", partner={"partner_id": "pt_other"})) == 404)

# ── samples ──
outs = [run(A.agency_pronunciation_sample("ag-1", A.PronunciationSampleRequest(pronunciation="Trinachie %d" % i), partner=P)) for i in range(5)]
check("AS7 five samples: mp3 each, counted", all(o.media_type == "audio/mpeg" and o.body == b"MP3" for o in outs) and len(TTS) == 5
      and run(A.get_agency_profile("ag-1", partner=P))["pronunciation_samples_left"] == 0)
check("AS8 the sixth sample -> 429, no voice call", err(A.agency_pronunciation_sample("ag-1", A.PronunciationSampleRequest(pronunciation="x"), partner=P)) == 429 and len(TTS) == 5)
check("AS9 an empty pronunciation -> 422", err(A.agency_pronunciation_sample("ag-1", A.PronunciationSampleRequest(pronunciation="  <> "), partner=P)) == 422)

# ── hold ──
out, bg = request("r1")
jid = out["id"]; job = A.JOBS[jid]
check("AS10 a NARRATED video of an unconfirmed agency: answered 'queued' with reason, deadline (+7 days) and the user's sentence; NOT built",
      out["status"] == "queued" and out["reason"] == "waiting_agency_pronunciation" and out["expires_at"] == job["pronunciation_hold"]["expires_at"][:19]
      and "Senza conferma entro il" in out["message"] and jid not in BUILT and job["status"] == "queued", out)
again, _ = request("r1")
check("AS11b the same request sent again: the same id, still queued with its reason and message", again["id"] == jid and again["status"] == "queued"
      and again.get("reason") == "waiting_agency_pronunciation" and again.get("message"), again)
st = A._partner_status_payload(jid, job, jid)
check("AS11 GET of the held video: queued + reason + expires_at + message", st["status"] == "queued" and st["reason"] == "waiting_agency_pronunciation" and "message" in st, st)
out2, _ = request("r2", presentation={"voice": False, "music": True, "captions": True})
check("AS12 a video WITHOUT voice of the same agency starts at once (not held)", A.JOBS[out2["id"]].get("pronunciation_hold") is None and out2["id"] in BUILT, out2)
out_en, _ = request("r1en")
A.JOBS[out_en["id"]]["language"] = "en"
check("AS13 English job: the sentence in English with the date", "Without confirmation by" in A._partner_status_payload(out_en["id"], A.JOBS[out_en["id"]], out_en["id"])["message"])

# restart: the held job is not an orphan
before = dict(job)
rec = JR.recover_orphans({jid: job}, A.JOBS_DIR, lambda j: None)
check("AS14 a server restart leaves the held video held (not failed / interrupted)", rec == [] and job["status"] == "queued" and job.get("pronunciation_hold"), rec)

# confirmation by the partner starts it
async def confirm_and_wait():
    r = await A.put_agency_profile("ag-1", A.AgencyProfileUpdate(pronunciation="Trinachie Group", pronunciation_confirmed=True), partner=P)
    for _ in range(50):
        if jid in BUILT: break
        await asyncio.sleep(0.01)
    return r
pr2 = run(confirm_and_wait())
check("AS15 the partner confirms: profile confirmed with the new pronunciation; the held video starts with the same builder, hold removed",
      pr2["pronunciation_confirmed"] is True and pr2["pronunciation"] == "Trinachie Group" and jid in BUILT and not job.get("pronunciation_hold"), (pr2, BUILT))
out3, _ = request("r3")
check("AS16 after the confirmation a narrated video starts at once", out3["id"] in BUILT and not A.JOBS[out3["id"]].get("pronunciation_hold"))

# ── operator confirmation and expiry, on a second agency ──
out4, _ = request("r4", agency_ext="ag-2")
j4 = A.JOBS[out4["id"]]
check("AS17 an agency created by its first video (no profile call) is held too", out4["status"] == "queued" and j4.get("pronunciation_hold"), out4)
ag2 = CM.find_agency_by_partner_ref("pt_test", "ag-2")
async def op_confirm():
    r = await A.set_agency_pronunciation_endpoint(ag2["agency_id"], pronunciation="Thrinakie Group", confirm="1")
    for _ in range(50):
        if out4["id"] in BUILT: break
        await asyncio.sleep(0.01)
    return r
r = run(op_confirm())
check("AS18 the operator's 'Conferma pronuncia' starts the held video too", r["validated"] is True and out4["id"] in BUILT and r["started_jobs"] == [out4["id"]], r)

out5, _ = request("r5", agency_ext="ag-3")
j5 = A.JOBS[out5["id"]]
j5["pronunciation_hold"]["expires_at"] = (datetime.utcnow() - timedelta(minutes=1)).isoformat()
POSTS.clear()
run(A._expire_pronunciation_holds())
pub = A._partner_status_payload(out5["id"], j5, out5["id"])
check("AS19 after 7 days without confirmation: failed, code pronunciation_not_confirmed with its message, 'failed' webhook sent",
      j5["status"] == "failed" and pub["status"] == "failed" and pub["failure_code"] == "pronunciation_not_confirmed" and "7 giorni" in pub["failure_message"]
      and POSTS and POSTS[-1]["status"] == "failed" and POSTS[-1]["failure_code"] == "pronunciation_not_confirmed", (pub, POSTS))
check("AS20 the same external_ref sent again after the failure is a NEW attempt (held again)", request("r5", agency_ext="ag-3")[0]["id"] != out5["id"])
check("AS21 the expiry check runs in the 60 s tick, before (and independently of) auto start", "await _expire_pronunciation_holds()" in
      open("api_server.py", encoding="utf-8").read().split("async def _auto_start_tick")[1].split("actions = await")[0])

# ── music auto by property type ──
AM = A._auto_music_track
check("AS22 music auto: villa / attico / piscina -> luxury group; loft / design -> abstract_beauty; an apartment -> piano or guitar",
      AM("Villa con piscina", "a") in ("luxury_real_estate", "cinematic") and AM("Attico in centro", "b") in ("luxury_real_estate", "cinematic")
      and AM("Loft di design", "c") == "abstract_beauty" and AM("Bilocale luminoso", "d") in ("elegant_piano", "acoustic_guitar"))
check("AS23 alternating inside a group by job id", {AM("Bilocale", s) for s in ("a", "b", "c", "d")} == {"elegant_piano", "acoustic_guitar"})
check("AS24 a draft's 'auto' becomes a real track; a chosen track is untouched",
      A._resolve_auto_music({"music": "auto"}, "Villa", "x")["music"] in ("luxury_real_estate", "cinematic")
      and A._resolve_auto_music({"music": "elegant_piano"}, "Villa", "x")["music"] == "elegant_piano")

# ── music previews ──
mp = run(A.partner_music_preview("cinematic", partner=P))
check("AS25 a music preview is the track's mp3; an unknown track -> 404", mp.media_type == "audio/mpeg" and mp.path.endswith("cinematic.mp3")
      and err(A.partner_music_preview("../agencies", partner=P)) == 404)

import auto_start as AS
held = {"h": {"status": "queued", "pronunciation_hold": {"since": "x"}, "created_at": datetime.utcnow().isoformat(), "cost_estimate": 9.0}}
check("AS26 a held video commits nothing to the daily spending cap and is not an active job", AS.spent_24h(held, datetime.utcnow()) == 0.0
      and AS.active_count(held) == 0)

# ── review fixes ──
o6, bg6 = request("r6", agency_ext="ag-6")
j6 = A.JOBS[o6["id"]]
check("AS27 the hold keeps the CHECKED request (a request stored cut is held too) and the operator is told (new agency notice queued)",
      isinstance(j6.get("held_request"), dict) and j6["held_request"]["external_ref"] == "r6"
      and any(getattr(fn, "__name__", "") == "_notify_new_agency_setup" for fn, a, k in bg6.tasks), [getattr(f, "__name__", "?") for f, a, k in bg6.tasks])
j6["partner_payload"] = {"_truncated": True, "text": "..."}
ag6 = CM.find_agency_by_partner_ref("pt_test", "ag-6")
async def conf6():
    r = await A.set_agency_pronunciation_endpoint(ag6["agency_id"], pronunciation="Ag Sei", confirm="1")
    for _ in range(50):
        if o6["id"] in BUILT: break
        await asyncio.sleep(0.01)
    return r
r6 = run(conf6())
check("AS28 confirmation starts it from the checked request even when the stored one is cut; the start time is stamped for the spending cap",
      o6["id"] in BUILT and "held_request" not in j6 and j6.get("hold_released_at"), r6)
old = {"o": {"status": "running", "created_at": (datetime.utcnow() - timedelta(days=5)).isoformat(), "hold_released_at": datetime.utcnow().isoformat(), "cost_estimate": 9.0}}
check("AS29 a job held for days and started now counts in today's spending cap", AS.spent_24h(old, datetime.utcnow()) > 0)
o7, _ = request("r7", agency_ext="ag-7")
check("AS30 'Stop' on a held video is refused with an explanation (it is not running)", err(A.stop_job(o7["id"])) == 409)

print("%d/%d PASS" % (sum(res), len(res)))
sys.exit(0 if all(res) else 1)
