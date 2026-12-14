"""2026-12-14 (block 253): presentation options of a video (voice, background music, on-screen texts). No network, zero cost:
the api_server helpers and the audio step are run from api_server's own source on a tiny synthetic video and tone."""
import os, sys, types, logging, tempfile, subprocess, json
from pathlib import Path
sys.path.insert(0, os.getcwd())
ok_all = True
def chk(name, cond, info=""):
    global ok_all
    print(("PASS " if cond else "FAIL ") + name + (f"  [{info}]" if (info and not cond) else ""))
    if not cond: ok_all = False

src = open("api_server.py", encoding="utf-8").read()
seg = src[src.index("# 2026-12-14 (block 253, Michele): presentation options"):src.index("from video_generation import DEFAULT_INTENSITY")]
tmp = Path(tempfile.mkdtemp(prefix="pres_"))
(tmp / "music").mkdir()
cm = types.SimpleNamespace(DATA_DIR=tmp)
sys.modules["cost_model"] = cm
ns = {"os": os, "log": logging.getLogger("t")}
exec(compile(seg, "api_server_segment", "exec"), ns)

# --- choice logic
chk("P1 no job setting = today's video: voice, no music, no texts", ns["_job_presentation"]({}) == {"voice": True, "music": None, "captions": False})
chk("P2 the old show_captions flag still turns the texts on", ns["_job_presentation"]({"show_captions": True})["captions"] is True)
chk("P3 voice off + a track + texts", ns["_job_presentation"]({"presentation": {"voice": False, "music": "piano", "captions": True}}) == {"voice": False, "music": "piano", "captions": True})
chk("P4 'none' / '' / False music = no music", all(ns["_job_presentation"]({"presentation": {"music": m}})["music"] is None for m in ("none", "", False, None)))
chk("P5 no tracks in the folder -> no music path, no error", ns["_music_tracks"]() == [] and ns["_music_path"]("auto") is None)
def tone(path, secs, freq):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency={freq}:duration={secs}", "-q:a", "5", str(path)], check=True)
tone(tmp / "music" / "b_track.mp3", 3, 440); tone(tmp / "music" / "a_track.mp3", 3, 330)
chk("P6 tracks listed sorted, 'auto' / True = the first, unknown id = None", ns["_music_tracks"]() == ["a_track", "b_track"]
    and ns["_music_path"]("auto").endswith("a_track.mp3") and ns["_music_path"](True).endswith("a_track.mp3")
    and ns["_music_path"]("b_track").endswith("b_track.mp3") and ns["_music_path"]("nope") is None and ns["_music_path"](None) is None)

# --- the one audio step on a real (tiny) video
vid = tmp / "v.mp4"
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=320x180:d=6:r=24", "-pix_fmt", "yuv420p", str(vid)], check=True)
voice = tmp / "voice.mp3"; tone(voice, 4, 880)
def probe(p):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type:format=duration", "-of", "json", str(p)], capture_output=True, text=True).stdout
    d = json.loads(out); return float(d["format"]["duration"]), [s["codec_type"] for s in d["streams"]]
def vol(p, start, dur):
    r = subprocess.run(["ffmpeg", "-v", "info", "-ss", str(start), "-t", str(dur), "-i", str(p), "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True).stderr
    for line in r.splitlines():
        if "mean_volume" in line:
            return float(line.split("mean_volume:")[1].split("dB")[0])
    return None
import shutil
v1 = tmp / "v1.mp4"; shutil.copy(vid, v1)
ns["_overlay_narration_audio"](str(v1), None, "fade", ns["_music_path"]("a_track"))
d1, st1 = probe(v1)
chk("P7 music only (no voice): the video gets an audio track for its whole length (music looped)", "audio" in st1 and d1 > 6.0 and vol(v1, d1 - 3.5, 1.0) is not None and vol(v1, d1 - 3.5, 1.0) > -40, (d1, st1, vol(v1, d1 - 3.5, 1.0)))
v2 = tmp / "v2.mp4"; shutil.copy(vid, v2)
ns["_overlay_narration_audio"](str(v2), str(voice), "fade", ns["_music_path"]("a_track"))
v3 = tmp / "v3.mp4"; shutil.copy(vid, v3)
ns["_overlay_narration_audio"](str(v3), None, "fade", ns["_music_path"]("a_track"))
v4 = tmp / "v4.mp4"; shutil.copy(vid, v4)
ns["_overlay_narration_audio"](str(v4), str(voice), "fade", None)
d2, st2 = probe(v2); d4, st4 = probe(v4)
chk("P8 voice + music: same length as voice alone (the music never lengthens the video)", abs(d2 - d4) < 0.15, (d2, d4))
# after the voice ends (from about lead + 4 s) only the bed is heard: under the voice it is quieter than the music of a music-only video
bed_under, bed_alone = vol(v2, 5.6, 0.8), vol(v3, 5.6, 0.8)
chk("P9 the bed under a voice is about 18 dB quieter than music alone", bed_under is not None and bed_alone is not None and 14 < bed_alone - bed_under < 22, (bed_under, bed_alone))
chk("P10 voice only = as before (no music)", "audio" in st4)
# levels: every track reaches its target whatever its own level (a quiet and a loud tone give the same mean in the video)
loud = tmp / "music" / "c_loud.mp3"
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=330:duration=3,volume=4", "-q:a", "5", str(loud)], check=True)
va1 = tmp / "va1.mp4"; shutil.copy(vid, va1); ns["_overlay_narration_audio"](str(va1), None, "fade", str(loud))
la, lb = vol(va1, 1.5, 1.0), vol(v3, 1.5, 1.0)   # after the fade in, before the fade out
chk("P10b two tracks 12 dB apart end at the same level alone (target MUSIC_LEVEL_DB_ALONE)", la is not None and lb is not None and abs(la - lb) < 2.0
    and abs(la - ns["MUSIC_LEVEL_DB_ALONE"]) < 4.0, (la, lb))   # a mono test tone lands about 3 dB under (stereo split); real tracks within 3 dB

# --- texts
import video_assembly as va
from PIL import Image
ov = va._caption_overlay(1920, 1080, "Cucina abitabile · 2 balconi")
chk("P11 a caption layer is drawn with the OFL font of the repo", ov is not None and ov.size == (1920, 1080) and os.path.exists(va.CAPTION_FONT) and os.path.exists("assets/fonts/Montserrat-OFL.txt"))
box = ov.getbbox()
chk("P12 text above the 'Generated with AI' label (bottom left, 40+24 px) and inside the frame", box is not None and ov.crop((0, 1080 - 70, 1920, 1080)).getchannel("A").getextrema()[1] <= 150 and box[0] >= 0, box)
chk("P13 empty text -> nothing drawn", va._caption_overlay(1920, 1080, "  ") is None)
long_ov = va._caption_overlay(1080, 1920, "Soggiorno doppio con camino, vista panoramica sul mare e accesso al giardino")
a = long_ov.getchannel("A").point(lambda x: 255 if x > 200 else 0).getbbox()
chk("P14 a long text in portrait shrinks to fit (never cut)", a is not None and a[2] <= 1080 - int(1080 * 0.05) + 2, a)

# --- wiring
rr = src[src.index("async def run_reassemble_only"):src.index("job[\"output_path\"] = output_path", src.index("async def run_reassemble_only"))]
chk("P15 the one assembly reads the presentation: texts, voice off drops the narration, music passed to the one audio step",
    'show_captions=_job_presentation(job)["captions"]' in rr and 'if _pres["voice"] else None' in rr and "_overlay_narration_audio, output_path, narration_path" in rr and "_music)" in rr)
ep = src[src.index('@app.post("/jobs/{job_id}/presentation")'):src.index('@app.post("/jobs/{job_id}/narration/reassemble")')]
chk("P16 the endpoint refuses an unknown track and a video with neither voice nor music", "Brano sconosciuto" in ep and "senza voce deve avere la musica" in ep)
shutil.rmtree(tmp, ignore_errors=True)
print("ALL PASS" if ok_all else "SOME FAIL"); sys.exit(0 if ok_all else 1)
