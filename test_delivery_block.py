import os, tempfile
os.environ["PVS_JOBS_DIR"] = tempfile.mkdtemp()
import api_server as a
F = 0
def chk(n, c, info=""):
    global F
    print(("PASS " if c else "FAIL ") + n + ("" if c else f"  -> {info}"))
    F += (not c)
src = open("api_server.py").read()
low, hi = {"luma_resolution": "360p", "source": "relinx"}, {"luma_resolution": "1080p", "source": "relinx"}
a.luma_resolution = lambda: "1080p"
chk("D1 360p blocked on a 1080p instance", a._delivery_block_reason("zz", low) is not None)
chk("D2 1080p goes", a._delivery_block_reason("zz", hi) is None)
a.luma_resolution = lambda: "360p"
chk("D3 the 360p test instance is never blocked", a._delivery_block_reason("zz", low) is None)
chk("D4 manual release takes force, the auto tick skips a blocked job (the rule lives in release_rule.py since it was moved there)", "force: bool = False" in src and 'not j.get("delivery_blocked")' in open("release_rule.py").read())
chk("D5 one release path: the tick still calls release_job", "await release_job(jid)" in src)
# ── D6-D9 (block 155): instance at 720p, clips upscaled to 1080p: EVERY clip of the current scenes must be 1080p ──
import subprocess, json
from pathlib import Path
def clip(path, w, h):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=gray:s={w}x{h}:d=1", "-pix_fmt", "yuv420p", str(path)], check=True)
jd = a.JOBS_DIR / "up1"; (jd / "clips").mkdir(parents=True, exist_ok=True)
for sid in ("s1", "s2", "s3"): clip(jd / "clips" / f"{sid}.mp4", 1920, 1080)
job = {"scenes_config": [{"scene_id": "s1"}, {"scene_id": "s2"}, {"scene_id": "s3"}], "luma_resolution": "720p", "source": "relinx"}
a.luma_resolution = lambda: "720p"
chk("D6 720p instance, every clip upscaled to 1920x1080: released", a._delivery_block_reason("up1", job) is None)
clip(jd / "clips" / "s2.mp4", 1280, 720)
r = a._delivery_block_reason("up1", job)
chk("D7 one clip still 720p (upscale failed), and NOT the first file: blocked, scene 2 named", r is not None and "2 (720p)" in r and "1 (" not in r)
clip(jd / "clips" / "old.mp4", 1280, 720); clip(jd / "clips" / "s2.mp4", 1920, 1080)
chk("D8 an old 720p file of a scene no longer in the list does not block", a._delivery_block_reason("up1", job) is None)
a.luma_resolution = lambda: "1080p"
chk("D9 (block 156) the 1080p instance measures every CURRENT clip too: the old 720p file of a removed scene no longer blocks (before: only the first file was read)", a._delivery_block_reason("up1", job) is None)
clip(jd / "clips" / "s3.mp4", 640, 360)
r = a._delivery_block_reason("up1", job)
chk("D10 a job made at 360p on a production instance is not delivered to the partner (scene 3 named)", r is not None and "3 (360p)" in r, r)
chk("D11 a manual / link job (no partner) is never blocked: its resolution is the operator's choice", a._delivery_block_reason("up1", dict(job, source="web")) is None)
(jd / "clips" / "s3.mp4").write_bytes(b"not a video")
r = a._delivery_block_reason("up1", job)
chk("D12 a clip that cannot be measured is never taken as 1080p (scene 3 'non misurabile')", r is not None and "3 (non misurabile)" in r, r)
import release_rule as RR
_j = {"status": "done", "source": "relinx", "released": False, "delivery_blocked": "Clip non a 1080p nelle scene 3 (720p)"}
chk("D13 (Opus PR 27 note 1) a blocked job is not released automatically; the block is cleared when the video is assembled again (rework), so it is checked anew",
    not RR.releasable(_j) and 'if job.pop("delivery_blocked", None):' in src and src.index('if job.pop("delivery_blocked", None):') > src.index("async def run_reassemble_only")
    and RR.releasable({k: v for k, v in _j.items() if k != "delivery_blocked"}) == RR.releasable(dict(_j, delivery_blocked=None)))
print("FAILS", F)
import sys; sys.exit(1 if F else 0)
