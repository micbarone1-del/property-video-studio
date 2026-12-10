"""Quality of the delivered video (register block 177). Zero cost: synthetic clips, local ffmpeg.
Run: venv/bin/python test_final_quality.py
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
results = []


def check(name, ok, info=""):
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({info})" if info else ""))


def probe(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries",
                                   "stream=width,height,bit_rate,color_primaries,color_transfer,color_space",
                                   "-of", "json", str(path)])
    return json.loads(out)["streams"][0]


import video_assembly as va

# Q1-Q3: the one function, both values
os.environ.pop("PVS_FINAL_QUALITY", None)
check("Q1 default (unset) = 4000k, nothing else (same as before)", va.final_video_encode_args() == {"bitrate": "4000k"})
os.environ["PVS_FINAL_QUALITY"] = "standard"
check("Q2 standard = 4000k", va.final_video_encode_args() == {"bitrate": "4000k"})
os.environ["PVS_FINAL_QUALITY"] = " HIGH "
a = va.final_video_encode_args()
check("Q3 high = 8000k (about 30 MB per 30 s, register 213), peak 12M, BT.709 tags", a.get("bitrate") == "8000k" and "-maxrate" in a["ffmpeg_params"]
      and a["ffmpeg_params"][a["ffmpeg_params"].index("-maxrate") + 1] == "12M" and "bt709" in a["ffmpeg_params"])
os.environ["PVS_FINAL_QUALITY"] = "nonsense"
check("Q4 unknown value falls back to standard", va.final_video_encode_args() == {"bitrate": "4000k"})

# Q5-Q6: both encodes of the delivered video use it, no literal bitrate left
src_va = (HERE / "video_assembly.py").read_text()
src_api = (HERE / "api_server.py").read_text()
overlay = src_api[src_api.index("def _overlay_narration_audio"):]
overlay = overlay[:overlay.index("os.replace(tmp_output, video_path)")]
check("Q5 assembly encode uses final_video_encode_args, no bitrate=\"4000k\" left",
      "**final_video_encode_args()" in src_va and 'bitrate="4000k"' not in src_va)
check("Q6 narration overlay encode uses the same function, no literal bitrate",
      "**final_video_encode_args()" in overlay and 'bitrate="4000k"' not in overlay)

# Q7-Q9: real assembly with the real function on detailed synthetic clips
tmp = Path(tempfile.mkdtemp(prefix="fq_"))
clips = []
for i in range(2):
    c = tmp / f"c{i}.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    f"testsrc2=size=1920x1080:rate=24:duration=3,noise=alls=40:allf=t+u,hue=H={i}",
                    "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", str(c)], check=True)
    clips.append(str(c))
scenes = [{"caption": ""}, {"caption": ""}]
outs = {}
for q in ("standard", "high"):
    os.environ["PVS_FINAL_QUALITY"] = q
    o = tmp / f"out_{q}.mp4"
    ok = va.assemble_property_video(scenes_config=scenes, video_clip_paths=clips, audio_paths=[], image_paths=clips,
                                    output_path=str(o), property_name="t", transition_style="fade")
    outs[q] = (ok, o)
s_ok, s_out = outs["standard"]
h_ok, h_out = outs["high"]
ps, ph = probe(s_out), probe(h_out)
bs, bh = int(ps.get("bit_rate", 0)), int(ph.get("bit_rate", 0))
check("Q7 standard assembly stays near 4 Mbps", s_ok and bs < 6_000_000, f"{bs/1e6:.1f} Mbps")
check("Q8 high assembly above 4 Mbps and at most ~12 Mbps (about 30 MB per 30 s)", h_ok and 5_000_000 < bh <= 12_500_000, f"{bh/1e6:.1f} Mbps")
check("Q9 high carries BT.709 tags, standard unchanged (no tags)",
      ph.get("color_primaries") == "bt709" and ph.get("color_space") == "bt709" and ps.get("color_primaries") in (None, "unknown"))
check("Q10 resolution 1920x1080 in both", (ps["width"], ps["height"]) == (ph["width"], ph["height"]) == (1920, 1080))

# Q11: the encode that makes the delivered file (_overlay_narration_audio), with "high"
os.environ["PVS_JOBS_DIR"] = str(tmp / "jobs")
import api_server as A
nar = tmp / "nar.mp3"
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=300:duration=4", str(nar)], check=True)
import shutil
ov = tmp / "overlay_high.mp4"
shutil.copy(h_out, ov)
os.environ["PVS_FINAL_QUALITY"] = "high"
A._overlay_narration_audio(str(ov), str(nar), "fade")
po = probe(ov)
bo = int(po.get("bit_rate", 0))
check("Q11 narration overlay (delivered file) with high: 5-12.5 Mbps, BT.709, 1920x1080",
      5_000_000 < bo <= 12_500_000 and po.get("color_primaries") == "bt709" and (po["width"], po["height"]) == (1920, 1080),
      f"{bo/1e6:.1f} Mbps")

os.environ.pop("PVS_FINAL_QUALITY", None)
shutil.rmtree(tmp, ignore_errors=True)
print(f"\nRESULT: {sum(results)} PASS / {len(results) - sum(results)} FAIL")
sys.exit(0 if all(results) else 1)
