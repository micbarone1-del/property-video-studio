"""test_luma_original.py - 2026-12-11 (register block 227, Michele): the provider's 720p file of every generation is kept in
<job>/luma_original/ and the clip's provenance points to it. Zero cost: fake providers (fake_providers.py), no network.
Run: venv/bin/python test_luma_original.py"""
import os, sys, json, types, tempfile, time, glob
REPO = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, REPO)
st = tempfile.mkdtemp(prefix="pvsfake_"); os.environ["PVS_FAKE_DIR"] = st
os.environ["PVS_FAKE_PROVIDERS"] = "1"; os.environ["LUMA_DIRECT"] = "true"; os.environ["FAL_FALLBACK_ENABLED"] = "false"
fc = types.ModuleType("fal_client"); fc.subscribe = fc.upload_file = lambda *a, **k: "REAL"
an = types.ModuleType("anthropic"); an.Anthropic = lambda *a, **k: "REAL"
sys.modules["fal_client"] = fc; sys.modules["anthropic"] = an
import fake_providers as fp
import video_generation as vg
import clip_provenance as cp
fp.install_if_enabled()
res = []
def check(n, ok, info=""):
    res.append(ok); print(("PASS " if ok else "FAIL ") + n + ("" if ok else f" -- {info}"))
from PIL import Image
job = os.path.join(st, "job1"); clips = os.path.join(job, "clips"); os.makedirs(clips)
img = os.path.join(st, "r.jpg"); Image.new("RGB", (1600, 1200), (120, 160, 200)).save(img)
out = os.path.join(clips, "sc_abc.mp4")
kept = lambda: sorted(glob.glob(os.path.join(job, vg.ORIGINALS_DIRNAME, "*.mp4")))

# O1-O4: a 720p Luma clip, upscale ok
ok = vg.generate_video_single(img, 5, out, model_tier="luma", resolution="720p")
k = kept(); prov = cp.read(out) or {}
check("O1 720p Luma clip made, upscaled clip in clips/", ok and os.path.isfile(out), (ok, os.listdir(clips)))
check("O2 the provider file is kept once in <job>/luma_original/ as <clip stem>_<UTC time>_720p.mp4",
      len(k) == 1 and os.path.basename(k[0]).startswith("sc_abc_") and k[0].endswith("_720p.mp4") and os.path.getsize(k[0]) > 0, k)
check("O3 provenance points to it (path relative to the job)", prov.get("original") == os.path.relpath(k[0], job) if k else False, prov)
check("O4 nothing of the 720p file left in clips/ or _upscale_tmp/",
      not glob.glob(os.path.join(clips, "*_720p*")) and not os.listdir(os.path.join(job, "_upscale_tmp")), os.listdir(clips))

# O5: a redo of the same clip keeps the first original too
time.sleep(1.1)
ok2 = vg.generate_video_single(img, 5, out, model_tier="luma", resolution="720p")
k2 = kept(); prov2 = cp.read(out) or {}
check("O5 a redo of the same clip adds a second original, the first is not overwritten; provenance points to the new one",
      ok2 and len(k2) == 2 and k[0] in k2 and prov2.get("original") == os.path.relpath([x for x in k2 if x != k[0]][0], job), (k2, prov2))

# O6: Topaz fails -> the clip is the 720p file AND a copy is kept
real_up = vg._upscale_video
vg._upscale_video = lambda a, b: False
out3 = os.path.join(clips, "sc_def.mp4")
ok3 = vg.generate_video_single(img, 5, out3, model_tier="luma", resolution="720p")
k3 = [x for x in kept() if os.path.basename(x).startswith("sc_def_")]
check("O6 Topaz failed: clip = the 720p file, and a copy of it is kept with provenance",
      ok3 and os.path.isfile(out3) and len(k3) == 1 and open(k3[0], "rb").read() == open(out3, "rb").read()
      and (cp.read(out3) or {}).get("original") == os.path.relpath(k3[0], job), k3)
vg._upscale_video = real_up

# O7: keeping fails -> the clip is still made, old behaviour (temp file removed), provenance original None
real_keep = vg._keep_original
vg._keep_original = lambda *a, **kw: None
out4 = os.path.join(clips, "sc_ghi.mp4")
ok4 = vg.generate_video_single(img, 5, out4, model_tier="luma", resolution="720p")
check("O7 a failure to keep never fails the clip; temp file removed; original None",
      ok4 and os.path.isfile(out4) and (cp.read(out4) or {}).get("original", "x") is None and not os.listdir(os.path.join(job, "_upscale_tmp")))
vg._keep_original = real_keep

# O8: _keep_original itself never raises
check("O8 _keep_original on a missing file returns None, no exception", vg._keep_original(os.path.join(st, "nope.mp4"), out) is None)

# O9: 1080p clip (no upscale) -> nothing kept (the clip itself is the provider file), provenance original None
out5 = os.path.join(clips, "sc_jkl.mp4")
ok5 = vg.generate_video_single(img, 5, out5, model_tier="luma", resolution="1080p")
check("O9 1080p clip: no upscale, nothing in luma_original (the clip is the original), original None",
      ok5 and not [x for x in kept() if os.path.basename(x).startswith("sc_jkl_")] and (cp.read(out5) or {}).get("original", "x") is None)

# O10 (review): a clip written outside a clips/ folder (e.g. jobs/_test_scratch/x.mp4) keeps nothing: no luma_original at the jobs/ root
scratch = os.path.join(st, "jobs", "_test_scratch"); os.makedirs(scratch)
out6 = os.path.join(scratch, "camera_x.mp4")
ok6 = vg.generate_video_single(img, 5, out6, model_tier="luma", resolution="720p")
check("O10 clip outside clips/: no luma_original created anywhere above it, clip made, temp removed",
      ok6 and os.path.isfile(out6) and not os.path.exists(os.path.join(st, "jobs", vg.ORIGINALS_DIRNAME))
      and not os.path.exists(os.path.join(scratch, vg.ORIGINALS_DIRNAME)) and (cp.read(out6) or {}).get("original", "x") is None)

# O11 (review): the REAL _keep_original fails (luma_original exists as a FILE) -> clip made, temp file removed, original None
job2 = os.path.join(st, "job2"); os.makedirs(os.path.join(job2, "clips")); open(os.path.join(job2, vg.ORIGINALS_DIRNAME), "w").write("x")
out7 = os.path.join(job2, "clips", "sc_x.mp4")
ok7 = vg.generate_video_single(img, 5, out7, model_tier="luma", resolution="720p")
check("O11 real keep failure: clip made, no 720p left in _upscale_tmp, original None",
      ok7 and os.path.isfile(out7) and not os.listdir(os.path.join(job2, "_upscale_tmp")) and (cp.read(out7) or {}).get("original", "x") is None)

# O12 (review): the empty _upscale_tmp is not removed any more (race with a parallel scene)
check("O12 no os.rmdir of _upscale_tmp left in video_generation", "os.rmdir(_tmp_dir)" not in open(os.path.join(REPO, "video_generation.py")).read())

import shutil; shutil.rmtree(st, ignore_errors=True)
print(f"\nRESULT: {sum(res)} PASS / {len(res) - sum(res)} FAIL")
sys.exit(0 if all(res) else 1)
