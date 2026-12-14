"""test_narration_resync.py - 2026-12-03 (register block 146, Michele: "when the sequence of a generated video is reorganised, the narration must
change too and stay in sync"). The REAL server functions (redo_scenes_batch, _run_redo, run_reassemble_only, run_revoice_anchored) are driven
with fakes only at the edges: the narration generator, the assembly and the audio overlay. No Claude, no voice, no Luma, no network, no cost.
Run: venv/bin/python test_narration_resync.py"""
import asyncio, json, os, sys, tempfile, types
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
os.environ["PVS_SCENE_FACTS"] = "1"
import api_server as A
import listing_scraper as LS
import video_assembly as VA
from fastapi import BackgroundTasks, HTTPException
A.JOBS_DIR = TMP

res = []
def check(name, ok, info=""):
    res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  -> " + str(info)[:400]))

CATS = ["exterior", "living", "kitchen", "bedrooms", "bathrooms", "outdoor"]
IDS = ["sc_ext", "sc_liv", "sc_kit", "sc_bed", "sc_bath", "sc_out"]
FACTS = ["", "soggiorno con camino", "cucina con zona pranzo", "camera da letto", "", ""]
OLD_TL = {"mode": "anchored", "targets": [5.0, 5.1, 5.2, 5.3, 5.4, 5.5]}
NEW_TL = {"mode": "anchored", "targets": [4.9, 5.6, 4.8, 5.7, 4.7, 5.8]}

def make_job(jid, anchored=True, clips=IDS, rounds=0):
    d = TMP / jid
    for sub in ("images", "clips", "audio"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    for sid in clips:
        (d / "clips" / f"{sid}.mp4").write_bytes(b"CLIP")
    (d / "narration.mp3").write_bytes(b"OLDVOICE")
    out = d / "T_final.mp4"
    out.write_bytes(b"OLDVIDEO")
    job = {"status": "done", "model_tier": "luma", "property_name": "T", "output_path": str(out), "voice_id": "v1",
           "scenes_config": [{"scene_id": s, "category": c, "caption": c, "anchor": "a_" + c} for s, c in zip(IDS, CATS)],
           "narration_mode": "anchored" if anchored else None, "timeline": dict(OLD_TL) if anchored else None,
           "narration_text": "Testo vecchio." if anchored else "", "narration_path": str(d / "narration.mp3") if anchored else None,
           "scene_facts": list(FACTS) if anchored else None, "source_description": "Villa con giardino." if anchored else None,
           "source_address": "Via X", "source_price": "100000", "rework_rounds": rounds, "rework_counts": {}, "reworks": [],
           "cost_actual_raw": {"type": "actual", "total_eur": 9.0, "model_tier": "luma"}}
    A.JOBS[jid] = job
    return job, d

LOG = {}
def reset_log():
    LOG.clear(); LOG.update({"gen": [], "assemble": [], "overlay": [], "revoice": 0, "gen_result": "ok", "claude": 0.0})

def fake_gen(description, address=None, price=None, voice_id=None, premium=False, agency_name=None, scene_category_order=None,
             scene_sequence=None, scene_photos=None, scene_facts=None, any_block_count=False):
    LOG["gen"].append({"address": address, "price": price, "order": scene_category_order, "description": description, "seq": list(scene_sequence or []), "facts": scene_facts, "premium": premium, "photos": scene_photos,
                       "any_count": any_block_count})
    LOG["claude"] += 0.05
    p = TMP / "gen_voice.mp3"; p.write_bytes(b"NEWVOICE")
    if LOG["gen_result"] == "fail":
        return {"ok": False, "error": "model refused", "timeline": None}
    if LOG["gen_result"] == "per_scene":
        return {"ok": True, "narration_text": "Fallback.", "audio_path": str(p), "speech_duration_secs": 28.0, "narration_mode": "per_scene",
                "timeline": None, "timeline_fallback_reason": "anchored not possible", "tts_calls_used": 1}
    return {"ok": True, "narration_text": "Testo nuovo per il nuovo ordine.", "audio_path": str(p), "speech_duration_secs": 29.0,
            "narration_mode": "anchored", "timeline": dict(NEW_TL) if len(scene_sequence or []) == 6 else {"mode": "anchored", "targets": [5.0] * len(scene_sequence or [])},
            "sync": None, "tts_calls_used": 2}

def fake_assemble(**kw):
    LOG["assemble"].append({"targets": kw.get("scene_target_secs"), "clips": [Path(c).stem for c in kw["video_clip_paths"]]})
    Path(kw["output_path"]).write_bytes(b"NEWVIDEO")
    return True

async def noop(*a, **k): return None
LS.generate_narration_and_derive_scenes = fake_gen
LS.get_claude_cost = lambda: {"cost_eur": LOG.get("claude", 0.0)}
LS.revoice_blocks = lambda *a, **k: (LOG.__setitem__("revoice", LOG["revoice"] + 1), {"ok": False, "reason": "not expected"})[1]
VA.assemble_property_video = fake_assemble
A._overlay_narration_audio = lambda out, narr, style, music=None: LOG["overlay"].append(Path(narr).read_bytes())   # block 253: + music
A._notify_operator = noop
A._warm_previews = lambda *a, **k: None
A._send_partner_webhook = noop

def batch(jid, cfg, redo="[]"):
    bt = BackgroundTasks()
    out = asyncio.run(A.redo_scenes_batch(jid, bt, scenes_config=json.dumps(cfg), redo_scene_ids=redo, new_images=[], new_image_indices=[],
                                          transition_style=None, force_rework=None))
    return out, bt

def page_list(job, order):
    by = {s["scene_id"]: s for s in job["scenes_config"]}
    return [{"scene_id": sid, "caption": by[sid]["caption"]} for sid in order]   # the page does not send the category

# ── N1-N3 pure helpers ──
job, _ = make_job("n1")
same = page_list(job, IDS)
swap = page_list(job, ["sc_ext", "sc_kit", "sc_liv"] + IDS[3:])
check("N1 anchored job: same list -> none; order changed -> rewrite; new photo -> rewrite; one scene less (5) -> rewrite (2026-12-04, blocks 164-167); 4 -> count",
      A._anchored_list_change(job, same, []) == "none" and A._anchored_list_change(job, swap, []) == "rewrite"
      and A._anchored_list_change(job, same, ["sc_kit"]) == "rewrite" and A._anchored_list_change(job, same[:5], []) == "rewrite"
      and A._anchored_list_change(job, same[:4], []) == "count")
job2, _ = make_job("n1b", anchored=False)
check("N1b job without anchored narration (manual jobs): never rewrite, never refused, whatever changes",
      A._anchored_list_change(job2, swap, []) == "none" and A._anchored_list_change(job2, same[:4], []) == "none")
f = A._facts_by_ids(job, swap[:2] + [{"scene_id": "sc_new"}] + swap[3:])
check("N2 the photo facts follow their scene by id; a new photo gets an empty fact", f == ["", "cucina con zona pranzo", "", "camera da letto", "", ""], f)
job3 = dict(job, scene_facts=["x"])
check("N2b facts that do not line up with the old list are not used (None)", A._facts_by_ids(job3, swap) is None)
merged = A._keep_scene_fields(job["scenes_config"], [{"scene_id": "sc_new", "caption": "nuova", "replaces": "sc_kit"}, {"scene_id": "sc_x", "replaces": "nope"}])
check("N3 a replaced photo inherits ONLY the room category of the scene it replaces; the 'replaces' key is not stored",
      merged[0] == {"scene_id": "sc_new", "caption": "nuova", "category": "kitchen"} and merged[1] == {"scene_id": "sc_x"}, merged)

# ── N4-N6 redo-batch (the real route function) ──
job, d = make_job("n4", rounds=3)
out, bt = batch("n4", swap)
check("N4 reorder with nothing to redo: accepted even with the 3 rework rounds used (no budget check), rounds unchanged, nothing to redo",
      out["scenes_to_redo"] == [] and job["rework_rounds"] == 3 and not job.get("needs_operator"), (out, job.get("rework_rounds"), job.get("needs_operator")))
check("N5 the narration is marked to be written again and the facts follow the new order; category/anchor kept by id",
      job.get("narration_stale") is True and job["scene_facts"] == ["", "cucina con zona pranzo", "soggiorno con camino", "camera da letto", "", ""]
      and [s["category"] for s in job["scenes_config"]] == ["exterior", "kitchen", "living", "bedrooms", "bathrooms", "outdoor"]
      and job["scenes_config"][1]["anchor"] == "a_kitchen", (job.get("narration_stale"), job.get("scene_facts")))
A._release_job_lock("n4")
job, d = make_job("n5")
try:
    batch("n5", page_list(job, IDS[:4])); refused = None
except HTTPException as e:
    refused = e
check("N6 anchored job, two scenes removed (4 left, below 5): refused (409) with an Italian reason, the job and its list unchanged, the lock released",
      refused is not None and refused.status_code == 409 and "Sostituisci foto" in refused.detail and len(job["scenes_config"]) == 6
      and job["status"] == "done" and A._acquire_job_lock("n5", "t"), refused)
A._release_job_lock("n5")
job, d = make_job("n6", anchored=False)
out, _ = batch("n6", page_list(job, ["sc_bed", "sc_ext"]))
check("N6b manual job (no narration): removing and reordering is accepted, nothing marked",
      [s["scene_id"] for s in job["scenes_config"]] == ["sc_bed", "sc_ext"] and not job.get("narration_stale"), job["scenes_config"])
A._release_job_lock("n6")
job, d = make_job("n6c")
out, _ = batch("n6c", page_list(job, IDS))
check("N6c same list sent again (only captions): no rewrite", not job.get("narration_stale"))
A._release_job_lock("n6c")

# ── N7 _run_redo with nothing to redo ──
job, d = make_job("n7", rounds=1)
async def empty_redo(*a, **k): return {"redone": [], "failed": [], "skipped": []}
_orig_redo, _orig_reasm = A._sr.redo_scenes, A.run_reassemble_only
A._sr.redo_scenes = empty_redo
reasm = []
async def fake_reasm(jid): reasm.append(jid)
A.run_reassemble_only = fake_reasm
A._acquire_job_lock("n7", "t")
asyncio.run(A._run_redo("n7", [], video=True, strict=False, policy=True, label="Rework"))
check("N7 a reassembly with no scene to redo does not use a rework round and still reassembles", job["rework_rounds"] == 1 and reasm == ["n7"]
      and "rework_in_progress" not in job, (job.get("rework_rounds"), reasm))
A._sr.redo_scenes, A.run_reassemble_only = _orig_redo, _orig_reasm
A._release_job_lock("n7")

# ── N8-N13 the reassembly writes the narration again ──
def reassemble(jid):
    A._acquire_job_lock(jid, "t")
    asyncio.run(A.run_reassemble_only(jid))

reset_log()
job, d = make_job("n8"); batch("n8", swap); A._release_job_lock("n8")
reassemble("n8")
g = LOG["gen"][0] if LOG["gen"] else {}
check("N8 the narration is written again with the NEW order of rooms, the listing text, the reordered facts and no photo download",
      len(LOG["gen"]) == 1 and g["seq"] == ["exterior", "kitchen", "living", "bedrooms", "bathrooms", "outdoor"] and g["description"] == "Villa con giardino."
      and g["facts"] == ["", "cucina con zona pranzo", "soggiorno con camino", "camera da letto", "", ""] and g["photos"] is None and g["premium"] is False, LOG["gen"])
a = LOG["assemble"][0] if LOG["assemble"] else {}
check("N9 the assembly uses the NEW clip speeds (targets of the new voice) and the clips in the new order; the NEW voice is laid on it",
      a.get("targets") == NEW_TL["targets"] and a.get("clips") == ["sc_ext", "sc_kit", "sc_liv", "sc_bed", "sc_bath", "sc_out"] and LOG["overlay"] == [b"NEWVOICE"], (a, LOG["overlay"]))
check("N10 the job holds the new text, voice and timeline, the mark is gone, the video is new, status done",
      job["narration_text"] == "Testo nuovo per il nuovo ordine." and (d / "narration.mp3").read_bytes() == b"NEWVOICE" and job["timeline"] == NEW_TL
      and "narration_stale" not in job and job["status"] == "done" and Path(job["output_path"]).read_bytes() == b"NEWVIDEO", (job["status"], job.get("message")))
rw = job["reworks"][-1] if job["reworks"] else {}
check("N11 the cost is recorded as an audio rework: no clip, voice of 2 measures, the measured Claude cost",
      rw.get("video_eur") == 0 and rw.get("tts_eur", 0) > 0 and abs(rw.get("claude_eur", 0) - 0.05) < 1e-9 and job["cost_actual"]["grand_total_eur"] > 9.0, rw)

for kind, jid in (("fail", "n12"), ("per_scene", "n12b")):
    reset_log(); LOG["gen_result"] = kind
    job, d = make_job(jid); batch(jid, swap); A._release_job_lock(jid)
    reassemble(jid)
    check(f"N12 generator result '{kind}': nothing assembled, the PREVIOUS video, voice and timeline stay, the job is done with the reason, the mark stays for a retry",
          LOG["assemble"] == [] and Path(job["output_path"]).read_bytes() == b"OLDVIDEO" and (d / "narration.mp3").read_bytes() == b"OLDVOICE"
          and job["timeline"] == OLD_TL and job["status"] == "done" and "Narrazione non riscritta" in job["message"] and job.get("narration_stale") is True
          and job.get("needs_operator"), (job["status"], job.get("message"), LOG["assemble"]))

reset_log()
job, d = make_job("n13", clips=IDS[:5]); batch("n13", swap); A._release_job_lock("n13")
reassemble("n13")
check("N13 a clip is missing: the narration is NOT written (nothing spent), the job waits for the operator as before",
      LOG["gen"] == [] and job["status"] == "awaiting_approval" and job.get("narration_stale") is True, (LOG["gen"], job["status"]))

reset_log()
job, d = make_job("n14")
reassemble("n14")
check("N14 a reassembly without any scene change: no rewrite, the old timeline and voice as today", LOG["gen"] == [] and LOG["assemble"][0]["targets"] == OLD_TL["targets"]
      and LOG["overlay"] == [b"OLDVOICE"])

reset_log(); LOG["gen_result"] = "fail"
job, d = make_job("n15"); batch("n15", swap); A._release_job_lock("n15")
reassemble("n15")
reset_log()
A._acquire_job_lock("n15", "revoice anchored")
asyncio.run(A.run_revoice_anchored("n15"))
check("N15 'Rigenera solo audio' after a failed rewrite writes the text again for the new order (not the old text revoiced) and assembles",
      len(LOG["gen"]) == 1 and LOG["revoice"] == 0 and job["timeline"] == NEW_TL and "narration_stale" not in job and job["status"] == "done", (LOG, job.get("message")))

# ── N16-N19 (review of 2026-12-03) ──
job, d = make_job("n16"); job["status"] = "awaiting_approval"
try:
    batch("n16", swap); r16 = None
except HTTPException as e:
    r16 = e
check("N16 during the QC review a list change alone is refused (409): unapproved scenes are never assembled by a reorder",
      r16 is not None and r16.status_code == 409 and [s["scene_id"] for s in job["scenes_config"]] == IDS and not job.get("narration_stale"), r16)
A._release_job_lock("n16")
hooks = []
async def hook(jid, ev): hooks.append(ev)
A._send_partner_webhook = hook
reset_log(); LOG["gen_result"] = "fail"
job, d = make_job("n17"); batch("n17", swap); A._release_job_lock("n17")
Path(job["output_path"]).unlink(); job["source"] = "relinx"
reassemble("n17")
check("N17 a failed rewrite with NO previous video: back to the operator (awaiting_approval), never 'failed', no partner webhook",
      job["status"] == "awaiting_approval" and hooks == [] and job.get("needs_operator") and job.get("narration_stale") is True, (job["status"], hooks))
reset_log()
job, d = make_job("n18"); job["narration_inputs"] = {"address": "Villa Rossa", "price": None, "category_order": ["living", "kitchen"]}
batch("n18", swap); A._release_job_lock("n18"); reassemble("n18")
g = LOG["gen"][0] if LOG["gen"] else {}
check("N18 the rewrite uses the SAME inputs as the first narration (saved address, price, category order)",
      g.get("address") == "Villa Rossa" and g.get("price") is None and g.get("order") == ["living", "kitchen"], g)
reset_log()
job, d = make_job("n19"); job["source"] = "relinx"; job["property_name"] = "Casa Blu"
batch("n19", swap); A._release_job_lock("n19"); reassemble("n19")
g = LOG["gen"][0] if LOG["gen"] else {}
check("N19 Relinx job made before the inputs were saved: the intake's rule (property name as address, no price)",
      g.get("address") == "Casa Blu" and g.get("price") is None, g)
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "api_server.py"), encoding="utf-8").read()
check("N20 both intakes save the narration inputs", src.count('"narration_inputs": {') == 2)

# ── N21-N25 (block 152): the room of a replaced photo is the one READ by the photo analysis; a photo of the other shape is refused ──
import io
from PIL import Image
def jpg(w, h):
    im = Image.new("RGB", (w, h), (120, 130, 140))
    for x in range(0, w, 7): im.putpixel((x, x % h), (20, 20, 20))
    b = io.BytesIO(); im.save(b, "JPEG"); return b.getvalue()
class Up:
    def __init__(self, data): self.data, self.filename, self.content_type = data, "scene_2.jpg", "image/jpeg"
    async def read(self): return self.data
def batch_photo(jid, cfg, idx, data):
    bt = BackgroundTasks()
    return asyncio.run(A.redo_scenes_batch(jid, bt, scenes_config=json.dumps(cfg), redo_scene_ids="[]", new_images=[Up(data)], new_image_indices=[str(idx)],
                                           transition_style=None, force_rework=None))
merged = A._keep_scene_fields(make_job("n21")[0]["scenes_config"], [{"scene_id": None, "replaces": "sc_kit", "category": "bathrooms"}])
check("N21 the page sends the room read on the new photo: it wins over the room of the replaced scene", merged[0].get("category") == "bathrooms", merged)
reset_log(); job, d = make_job("n22")
cfg = page_list(job, IDS); cfg[2] = {"scene_id": None, "caption": "", "replaces": "sc_kit", "category": "bedrooms"}
batch_photo("n22", cfg, 2, jpg(1600, 900)); A._release_job_lock("n22")
cats = [s.get("category") for s in job["scenes_config"]]
check("N22 a landscape photo replacing scene 3 of a landscape video: accepted, the new scene has the room read (bedrooms), the narration is to be rewritten",
      cats[2] == "bedrooms" and job["scenes_config"][2]["scene_id"] not in IDS and job.get("narration_stale") is True
      and (d / "images" / (job["scenes_config"][2]["scene_id"] + ".jpg")).exists(), (cats, job.get("narration_stale")))
reset_log(); job, d = make_job("n23")
cfg = page_list(job, IDS); cfg[2] = {"scene_id": None, "caption": "", "replaces": "sc_kit"}
before = sorted(p.name for p in (d / "images").iterdir())
try:
    batch_photo("n23", cfg, 2, jpg(900, 1600)); r23 = None
except HTTPException as e:
    r23 = e
check("N23 a PORTRAIT photo on a landscape video: refused 409 (scene 3 named), nothing saved, list and narration untouched, job not locked",
      r23 is not None and r23.status_code == 409 and "scena 3" in str(r23.detail) and "verticale" in str(r23.detail)
      and sorted(p.name for p in (d / "images").iterdir()) == before and [s["scene_id"] for s in job["scenes_config"]] == IDS
      and not job.get("narration_stale") and A._acquire_job_lock("n23", "t"), r23)
A._release_job_lock("n23")
reset_log(); job, d = make_job("n24"); job["output_format"] = "portrait"
cfg = page_list(job, IDS); cfg[0] = {"scene_id": None, "caption": "", "replaces": "sc_ext"}
batch_photo("n24", cfg, 0, jpg(900, 1600)); A._release_job_lock("n24")
check("N24 a portrait photo on a PORTRAIT video: accepted; no room read -> the old room is kept (as before)",
      job["scenes_config"][0].get("category") == "exterior" and job["scenes_config"][0]["scene_id"] not in IDS, job["scenes_config"][0])
ui = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui.html"), encoding="utf-8").read()
check("N25 page: the replaced card sends the room read by the analysis; rework checks new photos (same feedback as a new job)",
      "category: replacedRoom(+card.dataset.index)" in ui and "if (newlyAddedSceneIndices.size && !confirmPhotoFeedback(newlyAddedSceneIndices)) return;" in ui
      and "currentJobFormat = jd.output_format" in ui and "index = files.indexOf(file);" in ui)
merged = A._keep_scene_fields(make_job("n26")[0]["scenes_config"], [{"scene_id": None, "replaces": "sc_kit", "category": "dining"}])
check("N26 a room outside the 6 sent for a replaced photo (direct call) is not taken: the old room is kept", merged[0].get("category") == "kitchen", merged)
reset_log(); job, d = make_job("n27")
cfg = page_list(job, IDS); cfg[1] = {"scene_id": None, "caption": "", "replaces": "sc_liv"}; cfg[4] = {"scene_id": None, "caption": "", "replaces": "sc_bath"}
before = sorted(p.name for p in (d / "images").iterdir())
try:
    asyncio.run(A.redo_scenes_batch("n27", BackgroundTasks(), scenes_config=json.dumps(cfg), redo_scene_ids="[]", new_images=[Up(jpg(1600, 900)), Up(jpg(900, 1600))],
                                    new_image_indices=["1", "4"], transition_style=None, force_rework=None)); r27 = None
except HTTPException as e:
    r27 = e
check("N27 two new photos, the SECOND portrait: refused (scene 5 named) and the first, landscape one is NOT saved either",
      r27 is not None and r27.status_code == 409 and "scena 5" in str(r27.detail) and sorted(p.name for p in (d / "images").iterdir()) == before, r27)
A._release_job_lock("n27")

# ── N28-N32 (2026-12-04, register blocks 164-167): 5-7 scenes on a generated anchored video ──
reset_log()
job, d = make_job("n28")
out, _ = batch("n28", page_list(job, ["sc_ext", "sc_liv", "sc_kit", "sc_bath", "sc_out"]))
check("N28 one scene removed (5 left): accepted, nothing to redo, narration marked to be written again, facts follow by id",
      out["scenes_to_redo"] == [] and job.get("narration_stale") is True and len(job["scenes_config"]) == 5
      and job["scene_facts"] == ["", "soggiorno con camino", "cucina con zona pranzo", "", ""], (out, job.get("scene_facts")))
A._release_job_lock("n28")
reassemble("n28")
g = LOG["gen"][0] if LOG["gen"] else {}
a = LOG["assemble"][0] if LOG["assemble"] else {}
check("N29 the rewrite asks the narration for 5 scenes WITH the 5-7 permission, the assembly uses 5 clips and 5 targets, job done, mark gone",
      g.get("seq") == ["exterior", "living", "kitchen", "bathrooms", "outdoor"] and g.get("any_count") is True and a.get("clips") == ["sc_ext", "sc_liv", "sc_kit", "sc_bath", "sc_out"]
      and len(a.get("targets") or []) == 5 and job["status"] == "done" and "narration_stale" not in job, (g, a, job.get("message")))
job, d = make_job("n30")
try:
    batch("n30", page_list(job, IDS) + [{"scene_id": None, "caption": "nuova"}]); r30 = None
except HTTPException as e:
    r30 = e
check("N30 a scene ADDED without a recognised room: refused (409, scene 7 named) before anything changes, lock released",
      r30 is not None and r30.status_code == 409 and "scena nuova 7" in str(r30.detail) and len(job["scenes_config"]) == 6 and not job.get("narration_stale")
      and A._acquire_job_lock("n30", "t"), r30)
A._release_job_lock("n30")
job, d = make_job("n31")
try:
    batch("n31", page_list(job, IDS) + [{"scene_id": None, "category": "kitchen"}, {"scene_id": None, "category": "living"}]); r31 = None
except HTTPException as e:
    r31 = e
check("N31 two scenes added (8): refused (409) like before, list unchanged", r31 is not None and r31.status_code == 409 and len(job["scenes_config"]) == 6, r31)
A._release_job_lock("n31")
reset_log()
job, d = make_job("n32"); batch("n32", swap); A._release_job_lock("n32")
reassemble("n32")
check("N32 a 6-scene reorder still rewrites with 6 scenes (same call as before plus the permission flag)", len(LOG["gen"]) == 1 and len(LOG["gen"][0]["seq"]) == 6, LOG["gen"])
print("%d/%d PASS" % (sum(res), len(res)))
sys.exit(0 if all(res) else 1)
