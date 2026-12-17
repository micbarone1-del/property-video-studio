"""2026-12-17 (block 272): option "also vertical 9:16" = the SAME assembly on a 9:16 canvas, each landscape clip centre cropped. No network, zero cost."""
import os, sys, types, logging, tempfile, subprocess, json, re
from pathlib import Path
sys.path.insert(0, os.getcwd())
ok_all = True
def chk(name, cond, info=""):
    global ok_all
    print(("PASS " if cond else "FAIL ") + name + (f"  [{info}]" if (info and not cond) else ""))
    if not cond: ok_all = False

src = open("api_server.py", encoding="utf-8").read()
ui = open("ui.html", encoding="utf-8").read()
tmp = Path(tempfile.mkdtemp(prefix="vert_"))

# V1-V2: presentation key, job level only
seg = src[src.index("# 2026-12-14 (block 253, Michele): presentation options"):src.index("from video_generation import DEFAULT_INTENSITY")]
sys.modules["cost_model"] = types.SimpleNamespace(DATA_DIR=tmp)
ns = {"os": os, "log": logging.getLogger("t")}
exec(compile(seg, "api_server_segment", "exec"), ns)
chk("V1 vertical off by default, on when the job's presentation says so",
    ns["_job_presentation"]({})["vertical"] is False and ns["_job_presentation"]({"presentation": {"vertical": True}})["vertical"] is True)
chk("V2 a partner / agency presentation cannot ask for it (Relinx-visible, rule 4)", "vertical" not in ns["_normalise_presentation"]({"vertical": True}))

# V3-V4: the one assembly crops (never stretches) a landscape clip on a 9:16 canvas; a clip in the canvas shape is unchanged
def clip(path, w, h):   # left third red, middle green, right third blue
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=green:s={w}x{h}:d=2:r=24",
                    "-vf", f"drawbox=x=0:y=0:w={w//3}:h={h}:color=red:t=fill,drawbox=x={2*w//3}:y=0:w={w-2*w//3}:h={h}:color=blue:t=fill",
                    "-pix_fmt", "yuv420p", str(path)], check=True)
c1, c2 = tmp / "c1.mp4", tmp / "c2.mp4"
clip(c1, 640, 360); clip(c2, 640, 360)
from video_assembly import assemble_property_video
out = tmp / "v_9x16.mp4"
ok = assemble_property_video([{}, {}], [str(c1), str(c2)], [None, None], [str(c1), str(c2)], str(out), "T", transition_style="fade", output_format="portrait")
def size(p):
    d = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height", "-of", "json", str(p)], capture_output=True, text=True).stdout)
    return d["streams"][0]["width"], d["streams"][0]["height"]
def px(p, x, y, t=0.5):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(p), "-frames:v", "1", "-vf", f"crop=2:2:{x}:{y}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    return tuple(raw[:3])
chk("V3 portrait canvas from landscape clips: 1080x1920", ok and size(out) == (1080, 1920), size(out) if ok else "assembly failed")
edge_l, edge_r = px(out, 60, 960), px(out, 1020, 960)   # 60 px from the edges, away from the AI label
greenish = lambda c: c[1] > 100 and c[0] < 90 and c[2] < 90
chk("V4 centre crop, not a stretch: the side bands (red/blue) are gone, both edges show the middle (green)", greenish(edge_l) and greenish(edge_r), (edge_l, edge_r))
out2 = tmp / "v_16x9.mp4"
ok2 = assemble_property_video([{}], [str(c1)], [None], [str(c1)], str(out2), "T", transition_style="fade", output_format="landscape")
chk("V5 landscape clip on landscape canvas: unchanged (red left, blue right)", ok2 and px(out2, 100, 540)[0] > 150 and px(out2, 1820, 540)[2] > 150, (px(out2, 100, 540), px(out2, 1820, 540)))

# V6-V10: the wiring (source checks)
re_seg = src[src.index("# 2026-12-17 (block 272, Michele): option \"also vertical\""):src.index('        job["output_path"] = output_path\n        if _has_delivered_copy')]
chk("V6 reassembly: the SAME assemble_property_video with output_format portrait, same clips / targets / texts / logo, then the same audio step",
    "assemble_property_video," in re_seg and 'output_format="portrait"' in re_seg and "scene_target_secs=_targets" in re_seg
    and "logo_path=_logo_path" in re_seg and "_overlay_narration_audio, vertical_path" in re_seg)
chk("V7 only for landscape NON-partner jobs with the option on (review: no delay for the partner); a failure is caught (landscape untouched) and the operator told; the field cleared each time",
    '_pres["vertical"] and job.get("output_format", "landscape") == "landscape" and not job.get("partner_id")' in re_seg and "except Exception as e:" in re_seg
    and "_notify_operator" in re_seg and re_seg.index('job["output_path_vertical"] = None') < re_seg.index("if _pres[\"vertical\"]"))
mp = re.search(r'_MEDIA_PATH = re.compile\(r"(.+?)"\)', src).group(1)
chk("V8 temporary links open /download-vertical too", re.fullmatch(mp, "/jobs/ab12/download-vertical") and re.fullmatch(mp, "/jobs/ab12/download"))
chk("V9 one download code for both files; job info hides the path and says has_vertical",
    '_serve_job_video(job_id, request, "output_path_vertical"' in src and '_serve_job_video(job_id, request, "output_path"' in src
    and 'job.pop("output_path_vertical", None)' in src and 'job["has_vertical"]' in src)
chk("V10 partner delivery not touched (delivered copy = output_path)", "output_path_vertical" not in src[src.index("async def download_video_for_partner"):src.index("async def download_video_for_partner") + 3000])
chk("V11 UI: checkbox saved and shown; 9:16 download link only when the job has it",
    'id="pres-vertical"' in ui and "fd.append('vertical'" in ui and "pres-vertical').checked = !!p.vertical" in ui
    and 'id="download-vertical-link"' in ui and "j.has_vertical" in ui and "currentJobId !== jobId" in ui)
print("ALL PASS" if ok_all else "SOME FAILED")
sys.exit(0 if ok_all else 1)
