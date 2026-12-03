"""test_upscale_720.py - 2026-12-03 (register block 155, Michele: the 720p clip upscaled to 1080p "va bene"). Luma at 720p -> Topaz to 1080p with the CURRENT
fal parameters (upscale_factor from the short side, Proteus, H264), the eco path unchanged, the 1080p instance untouched. No network: fal and the download are stubbed.
Run: venv/bin/python test_upscale_720.py"""
import os, sys, types, ast
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
for n in ("fal_client",):
    if n not in sys.modules:
        try: __import__(n)
        except Exception: sys.modules[n] = types.ModuleType(n)
import video_generation as vg
F = 0
def chk(n, c, info=""):
    global F
    print(("PASS " if c else "FAIL ") + n + ("" if c else f"  -> {info}")); F += (not c)

CALLS = []
vg.fal_client = types.SimpleNamespace(upload_file=lambda p: "https://x/up.mp4")
vg._subscribe_with_timeout = lambda ep, args, *a, **k: (CALLS.append((ep, dict(args))), {"video": {"url": "https://x/out.mp4"}})[1]
class R:
    def raise_for_status(self): pass
    def iter_content(self, n): yield b"UPSCALED"
vg.requests = types.SimpleNamespace(get=lambda *a, **k: R())
import tempfile
d = tempfile.mkdtemp(); src = os.path.join(d, "a.mp4"); dst = os.path.join(d, "b.mp4"); open(src, "wb").write(b"x")
vg._clip_short_side = lambda p: 720
ok = vg._upscale_video(src, dst)
ep, args = CALLS[-1]
chk("U1 720p clip: Topaz asked for x1.5 (-> 1080, billed 0.02 USD/s), model Proteus, H264; no old 'scale' / 'Standard V2'",
    ok and ep == vg.TOPAZ_ENDPOINT and args.get("upscale_factor") == 1.5 and args.get("model") == "Proteus" and args.get("H264_output") is True
    and "scale" not in args and open(dst, "rb").read() == b"UPSCALED", args)
vg._clip_short_side = lambda p: 540
vg._upscale_video(src, dst)
chk("U2 540p clip: x2 (short side to 1080)", CALLS[-1][1]["upscale_factor"] == 2.0, CALLS[-1][1])
vg._clip_short_side = lambda p: None
vg._upscale_video(src, dst)
chk("U3 unreadable clip: treated as 720p (x1.5), never a 1440p bill", CALLS[-1][1]["upscale_factor"] == 1.5, CALLS[-1][1])
os.environ["PVS_LUMA_RESOLUTION"] = "720p"; chk("U4 the rule: 720p instance -> upscaled", vg.luma_upscaled_to_1080() is True)
os.environ["PVS_LUMA_RESOLUTION"] = "1080p"; chk("U5 1080p instance -> no upscale (nothing changes in production today)", vg.luma_upscaled_to_1080() is False)
os.environ["PVS_LUMA_RESOLUTION"] = "360p"; chk("U6 360p test instance -> no upscale (cheap tests stay cheap)", vg.luma_upscaled_to_1080() is False)
os.environ.pop("PVS_LUMA_RESOLUTION", None)
src_txt = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "video_generation.py"), encoding="utf-8").read()
chk("U7 the download step upscales Luma DIRECT at the job's 720p (the choice itself, whatever the old eco checkbox says) and eco with do_video_upscale; the fal Luma fallback (1080p) is not",
    '_luma_up = model_tier == "luma" and used_model == "luma-ray-3.2-direct" and luma_upscaled_to_1080(resolution)' in src_txt
    and 'if _luma_up or (model_tier == "eco" and do_video_upscale):' in src_txt and '"_upscale_tmp"' in src_txt)
chk("U9 (block 156) job_resolution: the job's own choice wins, an unknown value falls back to the instance default",
    vg.job_resolution({"luma_resolution": "360p"}) == "360p" and vg.job_resolution({"luma_resolution": "999p"}) == vg.luma_resolution() and vg.job_resolution({}) == vg.luma_resolution())
chk("U10 the upscale rule follows the JOB's resolution, not the instance", vg.luma_upscaled_to_1080("720p") and not vg.luma_upscaled_to_1080("1080p"))
import cost_tracker as ct
chk("U11 cost by the JOB's resolution: 720p clip 0.40 USD (0.30 + Topaz 0.10), 1080p 1.20, whatever the switch says; the eco Topaz is EUR-converted from the one USD price",
    abs(ct.clip_price_usd("luma-ray-3.2-direct", 5, "720p") - 0.40) < 1e-9 and ct.clip_price_usd("luma-ray-3.2-direct", 5, "1080p") == 1.2
    and abs(ct.video_cost_for_clip("luma", 5, "luma-ray-3.2-direct", "720p") - 0.40 * ct.USD_TO_EUR) < 1e-9 and not hasattr(ct, "TOPAZ_1080_USD_PER_SEC"))
chk("U8 a failed upscale keeps the 720p clip (the release check then blocks the video)", 'log.warning("[VideoGen] Topaz failed — using 720p clip")' in src_txt)
print("FAILS", F); sys.exit(1 if F else 0)
