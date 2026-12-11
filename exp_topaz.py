"""exp_topaz.py - 2026-12-03 (Michele: "Vai"). ONE paid call: Topaz (fal.ai) upscales the 720p Luma test clip of 2026-12-02 to 1080p.
Price (fal page, 2026-12-03): 0.02 USD per second for an output of 720p-1080p; 5.04 s -> about 0.10 USD. upscale_factor 1.5 (1280x720 -> 1920x1080):
factor 2 would give 1440p, billed 0.08 USD/s. Writes only NEW files in jobs/_test_scratch (nothing is deleted). Run as root from the production folder:
  cd /var/www/property-video-studio && venv/bin/python <this file>
"""
import os, shutil, sys, time, subprocess
from pathlib import Path
from dotenv import load_dotenv
load_dotenv("/var/www/property-video-studio/.env")
if os.path.exists("/root/pvs_overrides.env"):
    load_dotenv("/root/pvs_overrides.env", override=True)
import fal_client, requests

S = Path("/var/www/property-video-studio/jobs/_test_scratch")
SRC = S / "exp_0ad424d8_1_base_1796229956.mp4"            # 720p Luma clip, scene 2 (living) of 0ad424d8
REF = Path("/var/www/property-video-studio/jobs/0ad424d8/clips/sc_2df642f6.mp4")   # the 1080p clip of the same scene (another generation)
# block 236: outputs into a run folder with a card; RETIRED in practice: its source clip was removed by the old 3-day rule
if not SRC.exists():
    sys.exit(f"{SRC.name} no longer exists (one-off experiment of 2026-12-03, retired): nothing sent")
import test_runs
if test_runs.find_file("exp_0ad424d8_1_topaz1080.mp4", scratch=S):
    sys.exit("exp_0ad424d8_1_topaz1080.mp4 exists already: nothing sent (no second payment)")
_RUN = test_runs.start("topaz", scratch=S)
OUT = _RUN / "exp_0ad424d8_1_topaz1080.mp4"
REF_COPY = _RUN / "exp_0ad424d8_1_ref1080.mp4"

if not os.environ.get("FAL_KEY"):
    sys.exit("FAL_KEY not found: nothing sent")
if OUT.exists():
    sys.exit(f"{OUT.name} exists already: nothing sent (no second payment)")
t0 = time.time()
url = fal_client.upload_file(str(SRC))
res = fal_client.subscribe("fal-ai/topaz/upscale/video", arguments={
    "video_url": url, "model": "Proteus", "upscale_factor": 1.5, "H264_output": True})
vurl = (res.get("video") or {}).get("url")
if not vurl:
    sys.exit(f"no video in the answer: {res}")
r = requests.get(vurl, timeout=300); r.raise_for_status()
OUT.write_bytes(r.content)
if not REF_COPY.exists():
    shutil.copy2(REF, REF_COPY)
probe = lambda p: subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-show_entries", "format=duration",
                                  "-of", "csv=p=0", str(p)], capture_output=True, text=True).stdout.split()
print("OK in %.0f s" % (time.time() - t0))
print("720p   :", SRC.name, probe(SRC))
print("topaz  :", OUT.name, probe(OUT), "%.1f MB" % (OUT.stat().st_size / 1e6))
print("1080p  :", REF_COPY.name, probe(REF_COPY))
print("expected cost about 0.10 USD (5 s x 0.02): check the fal.ai billing page")
