"""SCENE-PHOTO-IDS (2026-12-10, register block 219): after a scene reorder every scene keeps its OWN original photo.
Found on 14d49346: after swapping scenes 3 and 4, both cards showed the photo of scene 3 (photos were saved by position only).
Zero cost: scratch folders; the real job is only READ. Run: python3 test_scene_photo_ids.py"""
import os, sys, json, hashlib, tempfile
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clip_provenance as cp
res = []
def check(n, ok, info=""):
    res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"  -- {info}"))

def job(n=4, history=True):
    d = Path(tempfile.mkdtemp(prefix="pvsimg_")); (d / "images").mkdir(); (d / "clips").mkdir()
    cfg = [{"scene_id": f"sc_{i}"} for i in range(n)]
    for i in range(n):
        (d / "images" / f"scene_{i:03d}.jpg").write_bytes(f"photo{i}".encode())
        (d / "clips" / f"scene_{i:03d}.mp4").write_bytes(f"clip{i}".encode())
    hist = [{"scene_id": f"sc_{i}", "clip": f"scene_{i:03d}.mp4"} for i in range(n)] if history else []
    return d, cfg, hist
img = lambda p: p.read_bytes().decode() if p else None

# I1-I3: a job whose order never changed: unchanged behaviour
d, cfg, h = job()
check("I1 order never changed: scene N -> photo N (by position, as before)", [img(cp.image_file_for_scene(d, i, s["scene_id"], h)) for i, s in enumerate(cfg)] == ["photo0", "photo1", "photo2", "photo3"])
check("I2 a scene_id photo (rework / Sostituisci foto) wins over the position", (d / "images" / "sc_1.png").write_bytes(b"new1") or img(cp.image_file_for_scene(d, 1, "sc_1", h)) == "new1")
check("I3 nothing on disk -> None", cp.image_file_for_scene(d, 9, "sc_9", h) is None)

# I4-I6: NEW behaviour: the first freeze binds each photo to its scene, so a swap keeps the right photos
d, cfg, h = job()
done = cp.freeze_ids(d, cfg)
check("I4 the first freeze copies every photo to <scene_id>.jpg (never moves: scene_NNN stays)",
      all((d / "images" / f"sc_{i}.jpg").read_bytes() == f"photo{i}".encode() for i in range(4)) and all((d / "images" / f"scene_{i:03d}.jpg").exists() for i in range(4)), done)
sw = [cfg[0], cfg[1], cfg[3], cfg[2]]
check("I5 after swapping scenes 3 and 4 each scene shows its own photo (the 14d49346 case), even without history",
      [img(cp.image_file_for_scene(d, i, s["scene_id"], [])) for i, s in enumerate(sw)] == ["photo0", "photo1", "photo3", "photo2"])
cp.freeze_ids(d, sw)
check("I6 a second freeze (positions no longer true) copies no photo and changes none",
      [(d / "images" / f"sc_{i}.jpg").read_bytes() for i in range(4)] == [f"photo{i}".encode() for i in range(4)])

# I7-I9: a job frozen BEFORE this fix (photos not bound): history gives the true position, else no photo rather than a wrong one
d, cfg, h = job()
(d / "clips" / cp.FROZEN_MARKER).write_text("frozen\n")
sw = [cfg[0], cfg[1], cfg[3], cfg[2]]
check("I7 frozen job, photos never bound, swapped: history finds each scene's own photo",
      [img(cp.image_file_for_scene(d, i, s["scene_id"], h)) for i, s in enumerate(sw)] == ["photo0", "photo1", "photo3", "photo2"])
check("I8 same job without history: None, never another scene's photo", cp.image_file_for_scene(d, 2, "sc_3", []) is None)
cp.freeze_ids(d, sw)
check("I9 freezing that job again does NOT copy the wrong by-position photo", not (d / "images" / "sc_3.jpg").exists())
check("I10 history entries made later under the scene_id name are ignored (only scene_NNN.mp4 says the position)",
      cp.image_file_for_scene(d, 2, "sc_3", [{"scene_id": "sc_3", "clip": "sc_3.mp4"}]) is None)

# I13-I15: the rework (Rifai scena / automatic rework / QC of a redone scene) uses the same resolver
import scene_rework as sr
d, cfg, h = job()
(d / "clips" / cp.FROZEN_MARKER).write_text("frozen\n")
p = sr.find_source_image(d, "sc_3", 2, None, h)
check("I13 frozen job, swapped, rework of scene 3 (sc_3): its OWN photo (photo3), not the one at its new position", img(p) == "photo3", p)
check("I14 ...and the by-position photo is NOT copied to sc_3.jpg on a frozen job (no wrong photo saved for good)", not (d / "images" / "sc_3.jpg").exists())
check("I15 no history on a frozen job -> None (the rework reports a missing photo, no clip paid on another scene's photo)",
      sr.find_source_image(d, "sc_3", 2, None, []) is None)
d, cfg, h = job()
p = sr.find_source_image(d, "sc_2", 2)
check("I16 order never changed: as before, the photo is found by position and copied to the scene_id name", p.name == "sc_2.jpg" and img(p) == "photo2")

check("I19 a broken history entry is skipped, no exception", img(cp.image_file_for_scene(d.parent / "nope", 0, "x", ["bad", None])) is None)

# I11: both API users go through the resolver, no by-position photo lookup left before it
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "api_server.py")).read()
pk = src[src.index("def _pipeline_kwargs"):src.index("return dict(", src.index("def _pipeline_kwargs"))]
gi = src[src.index("def get_scene_image"):src.index("def _resolve_clip_path")]
check("I11 _pipeline_kwargs and get_scene_image both use image_file_for_scene",
      "image_file_for_scene" in pk and "image_file_for_scene" in gi and 'f"scene_{scene_index:03d}{ext}"' not in gi and 'scene_{idx:03d}' not in pk)
rw = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "scene_rework.py")).read()
check("I17 both rework callers pass the job history, find_source_image uses the shared resolver",
      rw.count('job.get("director_history"))') == 2 and "image_file_for_scene" in rw)
st = src[src.index("async def start_generation_for_draft"):]
st = st[:st.index("background_tasks.add_task(run_pipeline")]
check("I18 start refuses (400) when a scene has no photo of its own, instead of starting with a shifted photo list",
      'len(_kw["image_paths"]) != len(_kw["scenes_config"])' in st)
rs = src[src.index("kwargs = _pipeline_kwargs(job_id)"):src.index("background_tasks.add_task(run_pipeline, resume=True")]
check("I20 resume is refused once the scene order changed (it reuses enhanced photos and clips by position)", "legacy_allowed" in rs)

# I12: the real job 14d49346 (READ ONLY): every scene card resolves to a different photo, scene 4 to its own
real = Path(os.environ.get("PVS_JOBS_DIR", "/var/www/property-video-studio/jobs")) / "14d49346"
if (real / "job_meta.json").exists():
    m = json.load(open(real / "job_meta.json"))
    got = [cp.image_file_for_scene(real, i, s.get("scene_id"), m.get("director_history")) for i, s in enumerate(m["scenes_config"])]
    hashes = [hashlib.md5(p.read_bytes()).hexdigest()[:8] if p else None for p in got]
    # 2026-12-10: independent of the current order (Michele swapped the bedrooms back): each scene = the photo its FIRST clip (scene_NNN.mp4) was made from
    def first_clip_photo(sid):
        for h in m.get("director_history") or []:
            c = isinstance(h, dict) and h.get("scene_id") == sid and str(h.get("clip") or "")
            if c and c.startswith("scene_"):
                return hashlib.md5((real / "images" / (c[:-4] + ".jpg")).read_bytes()).hexdigest()[:8]
    want = [first_clip_photo(s.get("scene_id")) for s in m["scenes_config"]]
    check("I12 real 14d49346 (read only): 6 different photos, each scene = the photo its first clip was made from",
          None not in hashes and len(set(hashes)) == 6 and hashes == want, ([p and p.name for p in got], hashes, want))
else:
    print("SKIP I12 (real job not readable here)")

print(f"\nRESULT: {sum(res)} PASS / {len(res) - sum(res)} FAIL")
sys.exit(0 if all(res) else 1)
