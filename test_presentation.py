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
chk("P1 no job setting = today's video: voice, no music, no texts", ns["_job_presentation"]({}) == {"voice": True, "music": None, "captions": False, "font": "moderno", "vertical": False})
chk("P2 the old show_captions flag still turns the texts on", ns["_job_presentation"]({"show_captions": True})["captions"] is True)
chk("P3 voice off + a track + texts", ns["_job_presentation"]({"presentation": {"voice": False, "music": "piano", "captions": True}}) == {"voice": False, "music": "piano", "captions": True, "font": "moderno", "vertical": False})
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
chk("P11 a caption layer is drawn with the OFL font of the repo", ov is not None and ov.size == (1920, 1080) and all(os.path.exists(os.path.join(va._FONTS_DIR, f[0])) for f in va.CAPTION_FONTS.values()) and os.path.exists("assets/fonts/Montserrat-OFL.txt"))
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
chk("P16 the endpoint refuses an unknown track; a silent video is allowed (block 257)", "Brano sconosciuto" in ep and "senza voce deve avere la musica" not in ep)

# --- block 254: drafts without voice, partner field, agency default
N, PE, DP, PP = ns["_normalise_presentation"], ns["_partner_presentation_error"], ns["_draft_presentation"], ns["_presentation_problem"]
chk("P17 nothing asked = today's video", N(None) == {"voice": True, "music": None, "captions": False, "font": "moderno"} and N({}) == N(None))
chk("P18 voice off without a track = a silent video (block 257); music true / 'auto' = 'auto' (block 266: chosen by property type in the draft)",
    N({"voice": False})["music"] is None and N({"music": True})["music"] == "auto" and N({"music": "auto"})["music"] == "auto" and N({"music": "none"})["music"] is None)
chk("P19 the request wins over the agency default; the agency default over today's video",
    DP({"captions": True}, {"presentation": {"voice": False, "music": "b_track"}}) == {"voice": True, "music": None, "captions": True, "font": "moderno"}
    and DP(None, {"presentation": {"voice": False, "music": "b_track"}}) == {"voice": False, "music": "b_track", "captions": False, "font": "moderno"}
    and DP(None, {"name": "x"}) == N(None) and DP(None, None) == N(None))
chk("P20 partner field: valid values pass", PE({}) is None and PE({"voice": False, "music": True, "captions": True}) is None and PE({"music": "b_track"}) is None)
chk("P21 partner field: unknown key, non-bool voice, unknown track -> a message (422)",
    "unknown field" in (PE({"voices": False}) or "") and "true or false" in (PE({"voice": "no"}) or "")
    and "unknown track" in (PE({"music": "jazz"}) or "") and "must be" in (PE({"music": 3}) or ""))
chk("P22 the one check: unknown track only; neither voice nor music is fine (silent video)", PP({"voice": True, "music": "jazz"}) == "unknown_track"
    and PP({"voice": False, "music": None}) is None and PP({"voice": True, "music": None}) is None)
for f in list((tmp / "music").iterdir()): f.unlink()
chk("P23 no track installed: a voiceless request is accepted (silent video); a named track is refused", PE({"voice": False}) is None and "unknown track" in (PE({"music": "a_track"}) or ""))
nv = ns["_no_voice_narration"](6)
chk("P24 a draft without voice: no text, no audio, classic 5 s clips (timeline None), mode 'none'",
    nv["ok"] and nv["scene_count"] == 6 and nv["audio_path"] is None and nv["timeline"] is None and nv["narration_mode"] == "none" and nv["narration_text"] == "")

# builders: the narration call is skipped without voice, the texts are asked in the job's language and only when wanted
for name, start in (("URL", "async def _prepare_url_draft_work"), ("partner", "async def _build_relinx_job_in_background")):
    b = src[src.index(start):src.index("\n\n\n", src.index('"presentation": presentation', src.index(start)))]
    chk(f"P25 {name} builder: presentation resolved, narration only with voice, no file copy without audio, texts forced by the presentation, stored",
        "_draft_presentation(" in b and 'if presentation["voice"]:' in b and "_no_voice_narration(" in b and 'if narration["audio_path"]:' in b
        and 'presentation["captions"]' in b and '"presentation": presentation' in b)
rr2 = src[src.index("async def run_reassemble_only"):src.index("job[\"output_path\"] = output_path", src.index("async def run_reassemble_only"))]
chk("P26 voice off: no narration rewrite at the assembly (nothing paid)", 'if job.get("narration_stale") and not _pres0["voice"]' in rr2)
chk("P27 the operator cannot turn the voice on for a draft made without one; texts asked for a job without them are written once",
    "creata senza voce" in ep and "_write_scene_texts(job)" in ep)
cp = src[src.index("async def create_video_from_partner"):src.index("async def _build_relinx_job_in_background")]
chk("P28 partner: an invalid presentation is refused (422) before anything is created", cp.index("_partner_presentation_error") < cp.index("create_agency"))

# captions generator: no call when not wanted; forced = in the job's language; a failure gives no texts
import listing_scraper as ls
calls = []
class _Msg:
    def __init__(self, t): self.content = [types.SimpleNamespace(type="text", text=t)]
class _Cl:
    def __init__(self, **k): self.messages = self
    def create(self, **k):
        calls.append(k["messages"][0]["content"])
        if "FAILME" in k["messages"][0]["content"]: raise RuntimeError("down")
        return _Msg('{"kitchen": "Eat-in kitchen", "bedroom": ""}')
_real_anthropic, _real_track = ls.anthropic, ls._track_claude
ls.anthropic = types.SimpleNamespace(Anthropic=_Cl); ls._track_claude = lambda r: r
try:
    r0 = ls.generate_captions_for_categories("desc", ["kitchen"])
    chk("P29 switch off and not forced: no call, no texts (today's drafts unchanged)", r0 == {} and calls == [] and ls.SCENE_CAPTIONS_ENABLED is False)
    r1 = ls.generate_captions_for_categories("desc", ["kitchen", "bedrooms", "outdoor_late", "weird"], "en", True)
    chk("P30 (block 264) forced: the English room names, NO Claude call; outdoor_late = Outdoor; an unknown category gets no text",
        r1 == {"kitchen": "Kitchen", "bedrooms": "Bedroom", "outdoor_late": "Outdoor"} and calls == [], (r1, calls))
    r2 = ls.generate_captions_for_categories("", ["exterior", "living", "kitchen", "bedrooms", "bathrooms", "outdoor"], "it", True)
    chk("P31 (block 264) Italian: the names approved by Michele, even without a listing text",
        r2 == {"exterior": "Esterno", "living": "Soggiorno", "kitchen": "Cucina", "bedrooms": "Camera da letto", "bathrooms": "Bagno", "outdoor": "Spazi esterni"}, r2)
    chk("P32 (block 264) an unknown language falls back to Italian; still no call", ls.generate_captions_for_categories("x", ["kitchen"], "fr", True) == {"kitchen": "Cucina"} and calls == [])
    chk("P33 scene text: given texts used with the switch off; none = empty", ls._scene_caption({"kitchen": "Cucina"}, "kitchen") == "Cucina"
        and ls._scene_caption({}, "kitchen") == "" and ls._scene_caption({"kitchen": "Cucina"}, "bedroom") == "")
finally:
    ls.anthropic, ls._track_claude = _real_anthropic, _real_track

# draft_check: the voice checks do not apply to a draft made without voice
import draft_check as dc
cfg6 = [{"category": c, "duration": 5} for c in ("exterior", "living_room", "kitchen", "bedroom", "bathroom", "outdoor")]
nov = {"status": "draft", "scenes_config": cfg6, "narration_mode": "none", "presentation": {"voice": False, "music": "x"}, "narration_text": ""}
ids = [i for lvl, i, _ in dc.evaluate(nov, [5.0]) if lvl == "FAIL"]
chk("P34 draft_check: no-voice draft has no FAIL (C2/C3/C9/C10 skipped)", ids == [], ids)
ids5 = [i for lvl, i, _ in dc.evaluate(dict(nov, scenes_config=cfg6[:5])) if lvl == "FAIL"]
chk("P35 draft_check: 5 scenes without voice accepted", ids5 == [], ids5)
voiced = {"status": "draft", "scenes_config": cfg6, "narration_mode": "none", "narration_text": ""}
ids_v = {i for lvl, i, _ in dc.evaluate(voiced) if lvl == "FAIL"}
chk("P36 draft_check: a voiced draft without a narration still fails C2/C3/C10 (mode 'none' alone is not a pass)", {"C2", "C3", "C10"} <= ids_v, ids_v)


# --- block 255: fixes after the review
JP = ns["_job_presentation"]
chk("P37 the old show_captions flag counts only while the job has no presentation (unticking works)",
    JP({"show_captions": True})["captions"] is True and JP({"show_captions": True, "presentation": {"captions": False}})["captions"] is False)
chk("P38 partner: voice false with music false / null = a silent video, accepted",
    PE({"voice": False, "music": False}) is None and PE({"voice": False, "music": None}) is None and PE({"voice": False, "captions": True}) is None)
rr3 = src[src.index("async def run_reassemble_only"):src.index("job[\"output_path\"] = output_path", src.index("async def run_reassemble_only"))]
chk("P39 a chosen track missing on the server: the video is made without music and the operator is told; voice off always goes through the audio step",
    '"Music track missing"' in rr3 and 'if narration_path or _music or not _pres["voice"]:' in rr3)
chk("P40 voice off = no timeline (classic 5 s clips; an old timeline may be stale)", '_tl = job.get("timeline") if _job_presentation(job)["voice"] else None' in rr3)
na = src[src.index('@app.post("/jobs/{job_id}/narration/reassemble")'):src.index('if not _acquire_job_lock(job_id, "reassemble with narration")')]
chk("P41 a video without voice (music or silent) can be reassembled", 'not job.get("narration_path") and _job_presentation(job)["voice"]' in na)
ep2 = src[src.index('@app.post("/jobs/{job_id}/presentation")'):src.index('@app.post("/jobs/{job_id}/narration/reassemble")')]
chk("P42 texts failure or a working job: voice and music still saved, texts off, a warning returned (no 400)",
    'warning = "Scritte non create' in ep2 and "captions = False" in ep2 and '"warning": warning' in ep2 and '.get("locked")' in ep2)
ui = open("ui.html", encoding="utf-8").read()
ej = ui[ui.index("async function editJob("):ui.index("sceneListChanged = false;", ui.index("async function editJob("))]
chk("P43 UI: opening a job (editJob) shows its own presentation; the agency music list is read from the server",
    "showPresentation(job)" in ej and "async function fillAgencyMusic" in ui and "jobData.presentation.voice === false" in ui)


# --- block 257: a chosen silent video still gets the pads and a silent audio track
tone(tmp / "music" / "a_track.mp3", 3, 330)
v5 = tmp / "v5.mp4"; shutil.copy(vid, v5)
ns["_overlay_narration_audio"](str(v5), None, "fade", None)
d5, st5 = probe(v5)
chk("P49 silent video: same length as music only (pads), an audio track of silence", "audio" in st5 and abs(d5 - d1) < 0.15 and (vol(v5, 2, 1) is None or vol(v5, 2, 1) < -80), (d5, d1, st5, vol(v5, 2, 1)))

# block 258 (review): music true with no track installed is kept as "auto" (accepted; the assembly e-mails the operator), never a silent video without a word
for f in list((tmp / "music").iterdir()): f.unlink()
chk("P50 music true / 'auto' with an empty folder -> 'auto' kept and accepted; the assembly reports a chosen track that is missing",
    N({"voice": False, "music": True})["music"] == "auto" and PE({"voice": False, "music": True}) is None and PP({"voice": True, "music": "auto"}) is None
    and ns["_music_path"]("auto") is None and 'if _pres["music"] and not _music:' in rr3)
tone(tmp / "music" / "a_track.mp3", 3, 330)

# --- block 256: Opus review
sg = src[src.index('@app.post("/jobs/{job_id}/start-generation")'):src.index('_chosen_res = _chosen_resolution(luma_resolution)', src.index('@app.post("/jobs/{job_id}/start-generation")'))]
at = src[src.index("async def _auto_start_tick"):src.index("actions = await asyncio.to_thread(auto_start.decide", src.index("async def _auto_start_tick"))]
chk("P44-45 (block 257) no start is refused for a missing track: a silent video is allowed", "MUSIC" not in at and "_presentation_audio_missing" not in src)
nb = src[src.index("def _narration_regen_block"):src.index("def _audio_only_route")]
rv = src[src.index("async def revoice_anchored"):src.index("_acquire_job_lock(job_id, \"revoice anchored\")")]
chk("P46 voice off: no paid narration (POST /narration) and no paid re-recording (revoice)", 'not _job_presentation(job or {})["voice"]' in nb and 'not _job_presentation(job)["voice"]' in rv)
ep3 = src[src.index('@app.post("/jobs/{job_id}/presentation")'):src.index('@app.post("/jobs/{job_id}/narration/reassemble")')]
chk("P47 saving while the draft is still being built is refused (the builder would overwrite it)", "Bozza in preparazione" in ep3)
ui2 = open("ui.html", encoding="utf-8").read()
sp = ui2[ui2.index("function showPresentation("):ui2.index("async function savePresentation(")]
chk("P48 UI: the job's track stays selectable when the list lacks it (never saved away silently)", "p.music && !Array.from(sel.options)" in sp)

# ── P51-P57 (block 264): texts = room names; font of the texts ──
ovs = {k: va._caption_overlay(1920, 1080, "Soggiorno", k) for k in va.CAPTION_FONTS}
chk("P51 each of the 5 fonts draws the text, with its own shape (moderno / elegante / anni20 / classico / sottile, block 286)",
    set(va.CAPTION_FONTS) == {"moderno", "elegante", "anni20", "classico", "sottile"} and all(o is not None for o in ovs.values())
    and len({o.tobytes() for o in ovs.values()}) == 5 and va.DEFAULT_CAPTION_FONT == "moderno"
    and all(os.path.exists("assets/fonts/" + f[0].replace(".ttf", "-OFL.txt")) for f in va.CAPTION_FONTS.values()))
chk("P52 an unknown font draws with moderno (never fails)", va._caption_overlay(1920, 1080, "Soggiorno", "comic").tobytes() == ovs["moderno"].tobytes())
FK = ns["_caption_font_key"]
chk("P53 the presentation keeps a known font, anything else = moderno; normalise and job presentation carry it",
    FK("Classico") == "classico" and FK("x") == "moderno" and FK(None) == "moderno"
    and ns["_normalise_presentation"]({"font": "anni20"})["font"] == "anni20" and JP({"presentation": {"font": "elegante"}})["font"] == "elegante" and JP({})["font"] == "moderno")
chk("P54 (block 266) partner API: a known `font` is accepted, an unknown one is refused (422)", PE({"font": "classico"}) is None and PE({"font": "comic"}) is not None)
chk("P55 the assembly gets the job's font; the job and agency saves store it",
    'caption_font=_job_presentation(job)["font"]' in src and '"font": _caption_font_key(font)' in ep3
    and "'font': _caption_font_key(font)" in src[src.index("async def set_agency_presentation_ep"):src.index("@app.get('/sales')")])
chk("P56 texts on = the room names are (re)written every time (a job with old texts gets the names); the answer carries them for the scene cards",
    "if captions:" in ep3 and "_write_scene_texts(job)" in ep3 and '"captions": [str((c or {}).get("caption")' in ep3
    and "if not cats:" in src[src.index("async def _write_scene_texts"):src.index('@app.post("/jobs/{job_id}/presentation")')]
    and "CAPTIONS_PROMPT" not in open("listing_scraper.py", encoding="utf-8").read())
chk("P57 UI: font select on the job panel and the agency row, saved and shown; scene cards updated after a save",
    'id="pres-font"' in ui2 and 'id="agpres-font"' in ui2 and "fd.append('font', document.getElementById('pres-font').value)" in ui2
    and "fd.append('font', document.getElementById('agpres-font').value)" in ui2 and "document.getElementById('pres-font').value = p.font" in ui2
    and ".sc-caption`); if (inp) inp.value = t" in ui2)

DPf = ns["_draft_presentation"]
chk("P58 (review) a partner request with a presentation but no font takes the agency's font; a request without presentation takes the whole default",
    DPf({"captions": True}, {"presentation": {"font": "classico"}})["font"] == "classico" and DPf({"captions": True}, None)["font"] == "moderno"
    and DPf(None, {"presentation": {"captions": True, "font": "anni20"}})["font"] == "anni20")
chk("P59 (review) texts kept: a scene without a room keeps the operator's text; a save while the job works keeps texts already there (no warning)",
    "_has_text = lambda" in ep3 and "if not _has_text():" in ep3 and ep3.count("captions = False") == 1)

shutil.rmtree(tmp, ignore_errors=True)
print("ALL PASS" if ok_all else "SOME FAIL"); sys.exit(0 if ok_all else 1)
