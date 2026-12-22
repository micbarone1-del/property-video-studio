"""
api_server.py v3
─────────────────
New in v3:
  - POST /analyse-image endpoint for vision AI space detection
  - Vision QC after each video clip (Florence-2 via fal.ai)
  - TTS QC after each audio generation
  - Job pauses at "awaiting_approval" if QC flags any scene
  - POST /jobs/{id}/approve to approve flagged scenes and proceed to assembly
  - Cost estimation returned with job creation
  - Actual cost tracked after completion
  - GET /diagnostics endpoint with disk, API health, job stats, auto-cleanup
  - GET/POST /maintenance/* endpoints — scheduled health-check report + editable alert recipient list
  - Security: 20MB file size limit, max 20 images, rate limit 5 jobs/hour/IP
  - File type validation by magic bytes
  - Job persistence to disk (survives server restart) — preserved from v2
"""


import os
import re
import hmac
import hashlib
import secrets
import uuid
import json
import shutil
import asyncio
import camera_plan
import logging
import time
from pathlib import Path
from datetime import datetime, timedelta
from collections import defaultdict


from fastapi import FastAPI, File, UploadFile, Form, HTTPException, BackgroundTasks, Request, Header, Depends
from pydantic import BaseModel
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv


load_dotenv()
logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

# 2026-10-09 (backlog 58a): fake-providers switch. OFF unless PVS_FAKE_PROVIDERS=1
# at process start; then every paid/external provider is replaced at transport
# level (see fake_providers.py). Only for a separate test instance (start_fake.sh).
import fake_providers
fake_providers.install_if_enabled()


# ── Access key auth ────────────────────────────────────────────────────────────
UI_ACCESS_KEY = os.getenv("UI_ACCESS_KEY", "").strip()


def _check_access(request: Request) -> bool:
    """Returns True if request is authorised. Always True if no key configured."""
    if not UI_ACCESS_KEY:
        return True  # no key set — open access (backward compat)
    key = request.headers.get("X-Access-Key", "").strip()
    return key == UI_ACCESS_KEY


# ── Temporary links for videos, clips and photos (2026-12-01, Michele) ────────
# <video>, <img> and <a> cannot send the access key, so these five files used to open without it. Now they need the key or a link made by
# POST /media-links (key needed), which opens ONE file for one hour. The secret is random at each start and only in memory: after a restart
# the pages ask for new links (media_links.js), nothing is stored and no setting is needed.
MEDIA_LINK_SECS = 3600
_MEDIA_LINK_SECRET = secrets.token_bytes(32)
_MEDIA_PATH = re.compile(r"/jobs/[A-Za-z0-9_-]{1,64}/(?:download(?:-vertical)?|preview|image/[0-9]{1,4}|clip/[0-9]{1,4}(?:/preview)?)")


def _media_signature(path: str, exp: str) -> str:
    return hmac.new(_MEDIA_LINK_SECRET, f"{exp}:{path}".encode(), hashlib.sha256).hexdigest()


def _media_link_ok(request: Request) -> bool:
    """True when the request only reads one of the five media files and carries a valid, unexpired link for exactly that file."""
    path = request.scope["path"]   # the path the router uses (see auth_middleware)
    if request.method not in ("GET", "HEAD") or not _MEDIA_PATH.fullmatch(path):
        return False
    exp, sig = request.query_params.get("exp", ""), request.query_params.get("sig", "")
    if not hmac.compare_digest(_media_signature(path, exp).encode(), sig.encode("utf-8", "replace")):
        return False
    return time.time() < int(exp)   # signed by us, so it is a number


# ── Partner API auth (backlog item 48, 2026-09-29) ──────────────────────────
# Distinct from UI_ACCESS_KEY above: that's a single shared admin key for
# the web UI; this supports multiple partners (e.g. Relinx), each with
# their own revocable key, hashed at rest -- see partner_api.py.
import partner_api
import status_log   # 2026-11-24 (KPI dashboard): moment of every status change, written inside the job record
import partner_webhook
import partner_duplicates
import partner_messages


_AUTH_ALERTS = partner_api.AuthRefusalAlerts()


def _alert_auth_refusal(ip: str, path: str, reason: str, key_len: int, known: str, strong: bool) -> None:
    """2026-11-20: ONE mail + push to the operator when a refused partner request looks like a real partner mistake (see partner_api.AuthRefusalAlerts).
    Never raises, never blocks the request (the notification runs in its own thread), never changes the 401 answer, never carries the key."""
    try:
        if not _AUTH_ALERTS.note(f"{reason}|{known}|{key_len}", strong):
            return
        import threading
        import maintenance_scheduler
        why = ("una chiave che abbiamo emesso ma che e' stata disattivata" if str(known).endswith("(inactive)")
               else "una chiave che ha la forma delle nostre ma non corrisponde a nessun partner" if strong
               else "richieste ripetute con una chiave sconosciuta o senza chiave")
        subject = "Property Video Studio: richiesta API partner rifiutata (401)"
        body = (f"<p>Una richiesta all'API partner e' stata rifiutata con 401: {why}.</p>"
                f"<p>Percorso: {path}<br>Indirizzo visto dal server: {ip}<br>Motivo: {reason}<br>Lunghezza chiave: {key_len}<br>Chiave riconosciuta: {known}</p>"
                "<p>Il partner non riceve nessun video finche' non usa una chiave valida. La chiave non e' recuperabile: se serve, se ne emette una nuova. "
                "Dettagli nel log: grep PartnerAuth /tmp/property-video.log</p>")
        threading.Thread(target=maintenance_scheduler.send_notification, args=(subject, body),
                         kwargs={"push_message": f"401 API partner: {why} (lunghezza {key_len}, {known})", "priority": "high", "tags": ["warning"]},
                         daemon=True).start()
    except Exception as e:
        log.warning(f"[PartnerAuth] alert not sent: {e}")


async def get_current_partner(request: Request, authorization: str = Header(None)) -> dict:
    """FastAPI dependency: validates the Authorization: Bearer <key> header
    against partner_api's stored partner keys. Raises 401 if missing,
    malformed, or invalid. 2026-11-20: every 401 leaves ONE log line (path, caller address, why, and which stored partner the key belongs to when
    it is a known but inactive key): a Relinx request refused with 401 on 19/11 left no trace at all."""
    ip = request.client.host if request.client else "?"
    if not authorization or not authorization.startswith("Bearer "):
        log.warning(f"[PartnerAuth] 401 no Bearer header: path={request.url.path} ip={ip} header_present={bool(authorization)}")
        _alert_auth_refusal(ip, request.url.path, "no_bearer_header", 0, "unknown", False)
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")
    raw_key = authorization[len("Bearer "):].strip()
    partner = partner_api.verify_partner_key(raw_key)
    if not partner:
        _known = partner_api.identify_partner_key(raw_key)
        log.warning(f"[PartnerAuth] 401 key refused: path={request.url.path} ip={ip} key_len={len(raw_key)} known_key={_known}")
        _alert_auth_refusal(ip, request.url.path, "key_refused", len(raw_key), _known, partner_api.auth_refusal_is_strong(raw_key, _known))
        raise HTTPException(status_code=401, detail="Invalid or inactive API key")
    return partner


BASE_DIR = Path(__file__).parent
# PVS_JOBS_DIR lets a test instance use its own jobs folder. Unset = unchanged
# production behaviour. A fake-providers instance MUST NOT share the real jobs/.
JOBS_DIR = Path(os.getenv("PVS_JOBS_DIR") or (BASE_DIR / "jobs"))


def default_upscale_images() -> bool:
    """2026-10-29: whether jobs created from a URL or by a partner get the fal aura-sr 4x photo upscale. ONE place for the default
    (job creation AND the cost estimate read it; generation and rework then read the job's own upscale_images flag).
    Luma renders every clip at 1920x1080 whatever the input, so the upscale may add nothing: PVS_UPSCALE_DEFAULT=0 turns it off for a
    test instance without touching the code. Unset = on, exactly as before."""
    return os.getenv("PVS_UPSCALE_DEFAULT", "1").strip().lower() not in ("0", "false", "no", "off")
if fake_providers.ENABLED and JOBS_DIR.resolve() == (BASE_DIR / "jobs").resolve():
    raise RuntimeError("PVS_FAKE_PROVIDERS=1 requires PVS_JOBS_DIR pointing to a separate folder "
                       "(refusing to run fake providers on the real jobs/ folder)")
JOBS_DIR.mkdir(parents=True, exist_ok=True)
import cost_model as _cost_model_guard
if fake_providers.ENABLED and _cost_model_guard.DATA_DIR.resolve() == BASE_DIR.resolve():
    raise RuntimeError("PVS_FAKE_PROVIDERS=1 requires PVS_DATA_DIR pointing to a separate folder "
                       "(refusing to run fake providers on the real agencies, sales and partner files)")


JOBS: dict = {}


# ── Job locks — prevent concurrent modification of the same job ───────────────
# Solves the "parallel processing corrupted things" issue: any operation that
# modifies a job (redo scene, add scene, initial generation) must hold this
# lock. A second request for the same job while locked gets a clear 409 error
# instead of racing against the first and corrupting shared files.
_JOB_LOCKS: dict = {}   # job_id -> {"locked": bool, "since": iso timestamp, "operation": str}


def _acquire_job_lock(job_id: str, operation: str) -> bool:
    """Returns True if lock acquired, False if job is already locked."""
    if (JOBS.get(job_id) or {}).get("video_expired_at"):   # 2026-12-15 (block 267): an expired partner video has no files: nothing can run on it
        log.info(f"[Job {job_id}] '{operation}' refused: the delivered video expired and its files were removed")
        return False
    if (JOBS.get(job_id) or {}).get("video_removed_at"):   # 2026-12-22 (register 317): its clips were removed after 30 idle days
        log.info(f"[Job {job_id}] '{operation}' refused: its videos were removed after 30 idle days")
        return False
    existing = _JOB_LOCKS.get(job_id)
    if existing and existing.get("locked"):
        return False
    _JOB_LOCKS[job_id] = {
        "locked": True,
        "since": datetime.utcnow().isoformat(),
        "operation": operation,
    }
    return True


def _release_job_lock(job_id: str):
    if job_id in _JOB_LOCKS:
        _JOB_LOCKS[job_id]["locked"] = False


def _job_lock_status(job_id: str) -> dict:
    return _JOB_LOCKS.get(job_id, {"locked": False})




# ── Stable scene IDs ────────────────────────────────────────────────────────────
# Scenes are identified by a permanent short ID, never by array position.
# This means "redo this scene" always means the same scene regardless of how
# many times the property has been edited, reordered, or had scenes added.
def _new_scene_id() -> str:
    return "sc_" + uuid.uuid4().hex[:8]


def _ensure_scene_ids(scenes_config: list) -> list:
    """Assigns a stable scene_id to any scene that doesn't have one yet.
    Called on job creation and whenever scenes_config is saved, so old
    jobs migrate forward automatically the next time they're touched."""
    for scene in scenes_config:
        if "scene_id" not in scene or not scene["scene_id"]:
            scene["scene_id"] = _new_scene_id()
    return scenes_config




def _get_rolling_monthly_job_count(exclude_job: str = None) -> int:
    """
    2026-12-03 (block 162): the OTHER finished videos (exclude_job = the job being priced); cost_tracker.get_infra_cost_per_job adds the job itself.
    Counts the completed jobs (status=done) created in the last 30 days, from JOBS (in memory; loaded from the job folders at start).
    Used for the REAL server share per video, rather than a static guess — adapts as production volume changes.
    """
    from datetime import datetime, timedelta
    cutoff = datetime.utcnow() - timedelta(days=30)
    count = 0
    for jid, job in JOBS.items():
        if job.get("status") != "done" or jid == exclude_job:
            continue
        created_str = job.get("created_at", "")
        try:
            created = datetime.fromisoformat(created_str)
            if created >= cutoff:
                count += 1
        except (ValueError, TypeError):
            continue
    return count




# 2026-12-14 (block 253, Michele): presentation options of a video: voice, background music, on-screen texts.
# Music: free tracks (Pixabay Content License) in DATA_DIR/music, OUTSIDE the repo (the licence forbids redistributing the raw tracks).
# The tracks differ by up to 7 dB (measured 2026-12-14: -11.1 to -18.4 dB mean): each is brought to a TARGET mean level, not by a fixed factor.
# A narration in a final video measures about -21 dB while speaking (-24.7 dB mean with pauses, 0db60b92).
MUSIC_LEVEL_DB_UNDER_VOICE = -38.0   # the bed under the narration, about 16 dB below the voice
MUSIC_LEVEL_DB_ALONE = -20.0         # the music of a video without voice, about the level of a voice
MUSIC_FADE_IN_SECS, MUSIC_FADE_OUT_SECS = 1.0, 2.5


def _music_dir():
    import cost_model as _cm
    return _cm.DATA_DIR / "music"


def _music_tracks() -> list:
    """The ids (file names without .mp3) of the available tracks, sorted; [] when the folder is missing."""
    d = _music_dir()
    return sorted(p.stem for p in d.glob("*.mp3")) if d.is_dir() else []


def _music_path(choice):
    """The file of a music choice: None / "" / False = no music; True / "auto" = the first track; a track id = that track (None if missing)."""
    if not choice:
        return None
    tracks = _music_tracks()
    if not tracks:
        return None
    tid = tracks[0] if choice is True or str(choice).lower() == "auto" else str(choice)
    p = _music_dir() / f"{tid}.mp3"
    return str(p) if tid in tracks and p.exists() else None


# 2026-12-15 (block 266; groups agreed by Michele 2026-12-14): music "auto" = one track chosen from the listing's property type. The first group
# whose words appear in the property name or description wins; alternating inside a group by job id. A group whose tracks are missing is skipped.
_AUTO_MUSIC_GROUPS = (
    (("villa", "lusso", "prestigio", "attico", "piscina", "luxury", "penthouse", "pool"), ("luxury_real_estate", "cinematic")),
    (("moderno", "moderna", "design", "loft", "modern"), ("abstract_beauty",)),
    ((), ("elegant_piano", "acoustic_guitar")),   # every other listing (apartments)
)


def _auto_music_track(text: str, seed: str = ""):
    """The track for music "auto": by property type (see _AUTO_MUSIC_GROUPS); None when no track is installed."""
    import re as _re
    tracks = set(_music_tracks())
    words = set(_re.findall(r"[a-zàèéìòù]+", str(text or "").lower()))
    for keys, group in _AUTO_MUSIC_GROUPS:
        if keys and not words.intersection(keys):
            continue
        avail = [t for t in group if t in tracks]
        if avail:
            return avail[sum(map(ord, str(seed))) % len(avail)]
    return sorted(tracks)[0] if tracks else None


def _resolve_auto_music(presentation: dict, text: str, seed: str) -> dict:
    """A draft's presentation with music "auto" turned into the track for its listing (kept "auto" when no track is installed)."""
    if presentation.get("music") == "auto":
        t = _auto_music_track(text, seed)
        if t:
            return dict(presentation, music=t)
    return presentation


_MUSIC_LEVELS = {}


def _mean_volume_db(path: str) -> float:
    """Mean level of an audio file in dB (ffmpeg volumedetect), cached per file and change time; -14 dB when it cannot be measured."""
    import subprocess
    key = (path, os.path.getmtime(path))
    if key not in _MUSIC_LEVELS:
        val = -14.0
        try:
            err = subprocess.run(["ffmpeg", "-v", "info", "-i", path, "-af", "volumedetect", "-f", "null", "-"],
                                 capture_output=True, text=True, timeout=120).stderr
            for line in err.splitlines():
                if "mean_volume:" in line:
                    val = float(line.split("mean_volume:")[1].split("dB")[0])
        except Exception as e:
            log.warning(f"[Music] level of {path} not measured ({type(e).__name__}): -14 dB assumed")
        _MUSIC_LEVELS[key] = val
    return _MUSIC_LEVELS[key]


def _music_gain(path: str, under_voice: bool) -> float:
    """The factor that brings this track to its target level (under a voice, or alone)."""
    target = MUSIC_LEVEL_DB_UNDER_VOICE if under_voice else MUSIC_LEVEL_DB_ALONE
    return 10 ** ((target - _mean_volume_db(path)) / 20.0)


def _job_presentation(job: dict) -> dict:
    """THE presentation of a job: {"voice": bool, "music": track id | None, "captions": bool}. Missing = today's video (voice, no music,
    no texts). The old job flag show_captions counts only while the job has no presentation (block 255: unticking must work)."""
    pr = job.get("presentation") if isinstance(job.get("presentation"), dict) else {}
    music = pr.get("music")
    return {"voice": pr.get("voice", True) is not False,
            "music": (str(music) if music not in (None, False, "", "none") else None),
            "captions": bool(pr.get("captions")) if isinstance(job.get("presentation"), dict) else bool(job.get("show_captions")),
            "font": _caption_font_key(pr.get("font")),   # 2026-12-15 (block 264)
            "vertical": bool(pr.get("vertical"))}   # 2026-12-17 (block 272): also a 9:16 copy (crop of the landscape clips); job level only


# 2026-12-18 (block 286): the fonts a PARTNER can choose (profile font_options and the presentation check) stay the 4 agreed with Relinx;
# a font added for the operator ("sottile") reaches the partner list only after Relinx agrees (Relinx-visible change).
PARTNER_CAPTION_FONTS = ("anni20", "classico", "elegante", "moderno")


def _caption_font_key(value) -> str:
    """The font of the texts: one of video_assembly.CAPTION_FONTS (moderno / elegante / anni20 / classico); anything else = moderno."""
    import video_assembly
    v = str(value or "").strip().lower()
    return v if v in video_assembly.CAPTION_FONTS else video_assembly.DEFAULT_CAPTION_FONT


def _normalise_presentation(raw) -> dict:
    """2026-12-14 (block 254): any requested presentation (a partner's JSON, an agency default) as {"voice", "music", "captions"}, no checks.
    Missing keys = today's video (voice on, no music, no texts). music: true / "auto" = the first track; false / null / "" / "none" = none;
    a name = that track. 2026-12-14 (block 257, Michele): voice, music and texts are each optional; no voice and no music = a silent video."""
    raw = raw if isinstance(raw, dict) else {}
    voice = raw.get("voice", True) is not False
    m = raw.get("music")
    if m is True or (isinstance(m, str) and m.strip().lower() == "auto"):
        m = "auto"   # block 266: chosen from the listing's property type when the draft is built (_resolve_auto_music); "auto" left = first track
    elif m in (None, False) or (isinstance(m, str) and m.strip().lower() in ("", "none")):
        m = None
    else:
        m = str(m).strip()
    return {"voice": voice, "music": m, "captions": bool(raw.get("captions")), "font": _caption_font_key(raw.get("font"))}


def _presentation_problem(pres: dict):
    """THE check of a presentation: None when fine, else "unknown_track". A silent video (no voice, no music) is allowed (block 257)."""
    if pres.get("music") and pres["music"] != "auto" and pres["music"] not in _music_tracks():
        return "unknown_track"
    return None


def _partner_presentation_error(raw):
    """The partner's `presentation` field: None when valid, else a message for the 422 answer (English, the API language)."""
    extra = sorted(set(raw) - {"voice", "music", "captions", "font"})   # block 266: font with the agency profile
    if extra:
        return f"presentation: unknown field(s) {extra}"
    for k in ("voice", "captions"):
        if k in raw and not isinstance(raw[k], bool):
            return f"presentation.{k} must be true or false"
    if "music" in raw and not (raw["music"] is None or isinstance(raw["music"], (bool, str))):
        return "presentation.music must be true, false, null or a track name"
    if "font" in raw and str(raw["font"] or "").strip().lower() not in PARTNER_CAPTION_FONTS:
        return f"presentation.font must be one of {sorted(PARTNER_CAPTION_FONTS)}"
    why = _presentation_problem(_normalise_presentation(raw))
    if why == "unknown_track":
        return f"presentation.music: unknown track; available: {_music_tracks()}"
    return None


def _draft_presentation(requested, agency) -> dict:
    """THE presentation of a new draft (URL and partner builders): the request's own choice, else the agency default, else today's video."""
    if isinstance(requested, dict):
        pres = _normalise_presentation(requested)
        if "font" not in requested and agency and isinstance(agency.get("presentation"), dict):
            pres["font"] = _caption_font_key(agency["presentation"].get("font"))   # block 264 (review): a request without font keeps the agency's
        return pres
    if agency and isinstance(agency.get("presentation"), dict):
        return _normalise_presentation(agency["presentation"])
    return _normalise_presentation(None)


def _text_language_of(voice_id) -> str:
    """The language of the texts of a job: the language of its voice (voice_generation.text_language, the ONE rule)."""
    import voice_generation
    return voice_generation.text_language(voice_id or None)


def _no_voice_narration(scene_count: int) -> dict:
    """2026-12-14 (block 254): what a draft without voice has instead of the narration result: no text, no audio, classic 5 s clips
    (timeline None), the scene count of the selection. Nothing is paid."""
    return {"ok": True, "scene_count": scene_count, "narration_text": "", "audio_path": None, "speech_duration_secs": None,
            "sync": None, "narration_mode": "none", "timeline": None}


def _overlay_narration_audio(video_path: str, narration_path, transition_style: str = "fade", music_path=None):
    """
    Overlays the continuous narration track onto the assembled video, with
    blank (black/white) padding at the start and end, and fades between the
    padding and the real footage.

    The padding absorbs any narration OVERFLOW: if the TTS runs longer than
    the video, the extra time is covered by blank padding rather than
    truncating the audio (which silently cut off the final sentences) or
    freezing on a dead final frame. When there is no overflow, the padding
    collapses to a minimal, nearly invisible amount.

    Narration starts just after the opening fade and ends shortly before the
    closing fade, so it sits snugly rather than floating in dead air.

    Padding colour follows the job's transition_style (white if the style
    mentions white, otherwise black).
    """
    from moviepy import VideoFileClip, AudioFileClip, ColorClip, CompositeAudioClip, concatenate_videoclips
    from moviepy.video.fx import FadeIn, FadeOut
    from video_assembly import final_video_encode_args
    from narration import LEAD_SECS, TRAIL_SECS  # 2026-07-17: single source of
    # truth shared with calculate_scene_durations()'s target_total math --
    # was two independent hardcoded values (1.5s here vs 2.5s there) that
    # could silently drift apart. See narration.py for detail.

    FADE_SECS  = 0.5    # fade into / out of the blank padding

    pad_colour = (255, 255, 255) if "white" in (transition_style or "").lower() else (0, 0, 0)

    video = VideoFileClip(video_path)
    # 2026-12-14 (block 253): the narration is optional (a video with music only); the music bed is optional (under the voice or alone)
    narration = AudioFileClip(narration_path) if narration_path else None
    fps = video.fps or 24

    # 2026-10-15: the lead/trail blank frames are concatenated AROUND the video,
    # so only speech that runs past the END OF THE VIDEO needs extra trailing
    # padding (it used to compare lead + speech + trail against the video
    # length, counting the buffers a second time and adding ~2 s of dead air).
    overflow = max(0.0, narration.duration - video.duration) if narration else 0.0

    lead_pad  = LEAD_SECS
    trail_pad = TRAIL_SECS + overflow   # trailing padding absorbs the overflow

    lead_clip  = ColorClip(size=video.size, color=pad_colour, duration=lead_pad).with_fps(fps)
    trail_clip = ColorClip(size=video.size, color=pad_colour, duration=trail_pad).with_fps(fps)

    faded = video.with_effects([FadeIn(FADE_SECS), FadeOut(FADE_SECS)])
    padded = concatenate_videoclips([lead_clip, faded, trail_clip])

    tracks = []
    if narration:
        narration = narration.with_start(lead_pad)
        tracks.append(narration)
    music = None
    if music_path:
        from moviepy.audio.fx import AudioLoop, AudioFadeIn, AudioFadeOut, MultiplyVolume
        music = AudioFileClip(music_path)
        total = padded.duration
        bed = music.with_effects([AudioLoop(duration=total)]) if music.duration < total else music.subclipped(0, total)
        bed = bed.with_effects([MultiplyVolume(_music_gain(music_path, bool(narration))),
                                AudioFadeIn(MUSIC_FADE_IN_SECS), AudioFadeOut(MUSIC_FADE_OUT_SECS)]).with_start(0)
        tracks.insert(0, bed)

    log.info(
        f"[Narration] video={video.duration:.1f}s narration={(narration.duration if narration else 0):.1f}s music={'yes' if music else 'no'} "
        f"lead={lead_pad:.2f}s trail={trail_pad:.2f}s overflow_absorbed={overflow:.2f}s "
        f"pad={'white' if pad_colour == (255,255,255) else 'black'} "
        f"final={padded.duration:.1f}s"
    )

    # 2026-07-23: .with_audio() ignores an audio clip's own .start offset
    # unless that clip is wrapped in a CompositeAudioClip -- confirmed via
    # an isolated moviepy test (a shifted clip attached directly played
    # from t=0, completely ignoring with_start()). This was a REAL bug:
    # the lead/trail buffer above was computed correctly and logged
    # correctly, but never actually took effect in the rendered file.
    if not tracks:
        # 2026-12-14 (block 257): a chosen silent video still carries an audio track (silence): some players and platforms expect one
        import numpy as _np
        from moviepy.audio.AudioClip import AudioArrayClip
        tracks.append(AudioArrayClip(_np.zeros((int(padded.duration * 44100) + 1, 2)), fps=44100).with_duration(padded.duration))
    final = padded.with_audio(CompositeAudioClip(tracks)) if tracks else padded
    tmp_output = video_path + ".narration_tmp.mp4"
    final.write_videofile(
        tmp_output,
        temp_audiofile_path=os.path.dirname(os.path.abspath(tmp_output)),   # 2026-12-18 (block 284): MoviePy's temp audio in the JOB folder, not the server cwd
        codec="libx264",
        audio_codec="aac",
        audio_bitrate="128k",
        preset="medium",
        fps=video.fps or 24,
        logger=None,
        **final_video_encode_args(),   # 2026-12-08 (block 177): same settings as the assembly; was a fixed 4000k
    )
    video.close()
    if narration:
        narration.close()
    if music:
        music.close()
    final.close()
    os.replace(tmp_output, video_path)




from video_generation import DEFAULT_INTENSITY, luma_resolution, job_resolution, JOB_RESOLUTIONS

app = FastAPI(title="Real Estate Video Generator", version="3.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# ── Generation pause / kill-switch ────────────────────────────────────────────
# Persisted to disk so an accidental restart can't silently unpause and let
# jobs sneak through before deliberately resumed. Visible in the UI as a
# banner + toggle, not a hidden admin-only mechanism - the point is that
# anyone using the app can SEE generation is paused, not be confused by
# what would otherwise look like a broken submit button.
GENERATION_PAUSE_FILE = BASE_DIR / "generation_pause.json"

def _get_generation_pause_state() -> dict:
    if GENERATION_PAUSE_FILE.exists():
        try:
            return json.loads(GENERATION_PAUSE_FILE.read_text())
        except Exception:
            pass
    return {"paused": False, "message": "", "paused_at": None}

def _set_generation_pause_state(paused: bool, message: str = "") -> dict:
    state = {
        "paused": paused,
        "message": message,
        "paused_at": datetime.utcnow().isoformat() if paused else None,
        "resumed_at": None if paused else datetime.utcnow().isoformat(),   # 2026-12-20 (F5, register 297): the stalled-draft alert waits after a resume
    }
    GENERATION_PAUSE_FILE.write_text(json.dumps(state, indent=2))
    return state

PAUSE_REMINDER_HOURS = 24   # 2026-12-20 (F5, register 299, Michele: "ok promemoria"): one reminder mail a day while the pause stays on


def _generation_pause_payload() -> dict:
    """The pause for the pages: paused, message, since (UTC iso), hours, partner drafts waiting. Never raises."""
    try:
        st = _get_generation_pause_state()
        if not st.get("paused"):
            return {"paused": False}
        hours = None
        try:
            hours = round((datetime.utcnow() - datetime.fromisoformat(st["paused_at"])).total_seconds() / 3600, 1)
        except Exception:
            pass
        waiting = sum(1 for j in JOBS.values() if j.get("source") == "relinx" and j.get("status") == "draft"   # the ones that start by themselves
                      and (j.get("auto_start") or {}).get("state") not in ("refused", "held"))
        return {"paused": True, "message": st.get("message") or "", "since": st.get("paused_at"), "hours": hours, "partner_drafts": waiting}
    except Exception:
        return {"paused": False}


async def _pause_reminder_tick():
    """One mail every PAUSE_REMINDER_HOURS while the pause stays on (the first one PAUSE_REMINDER_HOURS after the pause). The time of the
    last reminder is kept in the pause file (reminded_at): a restart does not send it again; a new pause starts over."""
    st = _get_generation_pause_state()
    if not st.get("paused") or not st.get("paused_at"):
        return
    try:
        last = datetime.fromisoformat(st.get("reminded_at") or st["paused_at"])
    except Exception:
        return
    if datetime.utcnow() - last < timedelta(hours=PAUSE_REMINDER_HOURS):
        return
    import html as _html
    p = _generation_pause_payload()
    st["reminded_at"] = datetime.utcnow().isoformat()
    GENERATION_PAUSE_FILE.write_text(json.dumps(st, indent=2))   # first: one mail per day even if the send fails
    import maintenance_scheduler
    await asyncio.to_thread(
        maintenance_scheduler.send_notification,
        f"Generazione ancora in pausa da {p.get('hours')} ore",
        f"<p>La generazione video e' in pausa da <b>{p.get('hours')} ore</b> (motivo: {_html.escape(st.get('message') or 'non indicato')}).</p>"
        f"<p>Bozze partner in attesa: <b>{p.get('partner_drafts')}</b>. Partono da sole quando riprendi la generazione (dashboard: Riprendi).</p>",
        push_message=f"Generazione in pausa da {p.get('hours')} h, {p.get('partner_drafts')} bozze partner in attesa",
        priority="high", tags=["warning"], level="action", kind="pause_reminder")
    log.warning(f"[Pause] reminder sent: paused for {p.get('hours')} h, {p.get('partner_drafts')} partner drafts waiting")


def _raise_if_generation_paused():
    state = _get_generation_pause_state()
    if state.get("paused"):
        raise HTTPException(
            status_code=423,
            detail=f"Generazione video in pausa: {state.get('message') or 'manutenzione in corso'}. Riprova più tardi.",
        )

@app.get("/admin/generation-status")
async def get_generation_status():
    state = _get_generation_pause_state()
    active_count = sum(1 for j in JOBS.values() if j.get("status") in ("running", "queued") and not j.get("pronunciation_hold"))   # block 266
    return {**state, "active_jobs": active_count}

@app.post("/admin/pause-generation")
async def pause_generation(message: str = Form("Manutenzione in corso")):
    state = _set_generation_pause_state(True, message)
    log.info(f"[Admin] Generation PAUSED: {message}")
    return state

@app.post("/admin/resume-generation")
async def resume_generation():
    if not _get_generation_pause_state().get("paused"):   # 2026-12-20 (register 297): a second resume does not move resumed_at
        return _get_generation_pause_state()
    state = _set_generation_pause_state(False)
    log.info("[Admin] Generation RESUMED")
    return state


# ── Rate limiting ──────────────────────────────────────────────────────────────
# ── Cost reporting endpoints ──────────────────────────────────────────────────
import cost_model

def _jobs_with_ids():
    out = []
    for jid, j in JOBS.items():
        d = dict(j); d['job_id'] = jid; out.append(d)
    return out

@app.get('/agencies')
async def list_agencies_ep():
    return {'agencies': cost_model.list_agencies()}

@app.post('/agencies')
async def create_agency_ep(name: str = Form(...), notes: str = Form('')):
    return cost_model.create_agency(name, notes)

@app.post('/agencies/{agency_id}')
async def update_agency_ep(agency_id: str, name: str = Form(None), notes: str = Form(None)):
    if not cost_model.get_agency(agency_id):
        raise HTTPException(status_code=404, detail='Agency not found')
    return cost_model.update_agency(agency_id, name=name, notes=notes)

@app.post('/agencies/{agency_id}/presentation')
async def set_agency_presentation_ep(agency_id: str, voice: bool = Form(True), music: str = Form(''), captions: bool = Form(False),
                                     reset: bool = Form(False), font: str = Form('')):
    """2026-12-14 (block 254): the agency's default for its NEW drafts (URL and partner); reset = back to today's video. A partner request
    that sends its own `presentation` wins over this default. Drafts already made keep theirs."""
    if not cost_model.get_agency(agency_id):
        raise HTTPException(status_code=404, detail='Agency not found')
    if reset:
        return cost_model.set_agency_presentation(agency_id, None)
    m = (music or '').strip()
    pres = {'voice': bool(voice), 'music': (None if not m or m.lower() == 'none' else m), 'captions': bool(captions),
            'font': _caption_font_key(font)}   # 2026-12-15 (block 264)
    if cost_model.get_agency(agency_id).get('partner_id') and pres['font'] not in PARTNER_CAPTION_FONTS:
        # 2026-12-18 (block 286, review): a partner agency keeps the fonts agreed with Relinx (its profile shows defaults.font)
        raise HTTPException(status_code=400, detail="Carattere non disponibile per le agenzie Relinx: scegli Moderno, Elegante, Anni '20 o Classico")
    why = _presentation_problem(pres)
    if why == 'unknown_track':
        raise HTTPException(status_code=400, detail=f'Brano sconosciuto: {m}')
    return cost_model.set_agency_presentation(agency_id, pres)

@app.get('/sales')
async def list_sales_ep():
    return {'sales': cost_model.list_sales(), 'agencies': cost_model.list_agencies()}

@app.post('/sales')
async def create_sale_ep(agency_id: str = Form(...), videos_sold: int = Form(...), price_eur: float = Form(...), description: str = Form('')):
    return cost_model.create_sale(agency_id, videos_sold, price_eur, description)

@app.delete('/sales/{sale_id}')
async def delete_sale_ep(sale_id: str):
    cost_model.delete_sale(sale_id)
    return {'deleted': sale_id}

@app.post('/sales/{sale_id}')
async def update_sale_ep(sale_id: str, videos_sold: int = Form(None), price_eur: float = Form(None), description: str = Form(None)):
    updated = cost_model.update_sale(sale_id, videos_sold=videos_sold, price_eur=price_eur, description=description)
    if updated is None:
        raise HTTPException(status_code=404, detail='Sale not found')
    return updated

@app.get('/reports/enterprise')
async def report_enterprise_ep():
    return cost_model.enterprise_report(_jobs_with_ids())


@app.get('/investment')
async def get_investment_ep():
    return cost_model.get_investment()


@app.post('/investment')
async def add_investment_entry_ep(note: str = Form(...), amount_eur: float = Form(...)):
    return cost_model.add_investment_entry(note, amount_eur)


@app.delete('/investment/{index}')
async def delete_investment_entry_ep(index: int):
    return cost_model.delete_investment_entry(index)

@app.get('/reports/agencies')
async def report_agencies_ep():
    return {'agencies': cost_model.agency_report(_jobs_with_ids())}

@app.get('/reports/jobs')
async def report_jobs_ep():
    jobs = _jobs_with_ids()
    fins = [cost_model.job_financials(j) for j in jobs]
    by_id = {j['job_id']: j for j in jobs}
    for f in fins:
        j = by_id.get(f['job_id'], {})
        f['property_name'] = j.get('property_name','')
        f['status'] = j.get('status','')
        f['created_at'] = j.get('created_at','')
    fins.sort(key=lambda f: f.get('created_at',''), reverse=True)
    return {'jobs': fins}

@app.post('/jobs/{job_id}/commercial')
async def set_job_commercial_ep(job_id: str, classification: str = Form(...), agency_id: str = Form(None), property_name: str = Form(None)):
    """2026-07-22 (backlog item 39): also accepts an optional property_name
    to assign/reassign this job's Property link post-creation -- "assign at
    creation, still editable after" per explicit product decision.
    Idempotent create-or-match, same as at job creation."""
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail='Job not found')
    if classification not in cost_model.JOB_CLASSIFICATIONS:
        raise HTTPException(status_code=400, detail='bad classification')
    JOBS[job_id]['classification'] = classification
    JOBS[job_id]['agency_id'] = agency_id or None
    if property_name:
        prop = cost_model.create_property(property_name, agency_id=agency_id or None)
        JOBS[job_id]['property_id'] = prop['property_id']
    _save_job(job_id)
    return {'job_id': job_id, 'classification': classification, 'agency_id': agency_id, 'property_id': JOBS[job_id].get('property_id')}


@app.get('/properties')
async def list_properties_ep():
    return {'properties': cost_model.list_properties()}


@app.post('/properties')
async def create_property_ep(name: str = Form(...), agency_id: str = Form(None)):
    return cost_model.create_property(name, agency_id)


@app.get('/reports/properties')
async def report_properties_ep():
    return {'properties': cost_model.property_report(_jobs_with_ids())}


@app.post('/agencies/{agency_id}/logo')
async def upload_agency_logo_ep(agency_id: str, logo: UploadFile = File(...)):
    """2026-07-22 (backlog item 7): uploads a logo for client-video
    overlay. Requires an alpha channel (transparent background) --
    rejected with a clear error otherwise, since this composites as a
    subtle bottom-right brand mark, not an opaque box over the video."""
    agency = cost_model.get_agency(agency_id)
    if not agency:
        raise HTTPException(status_code=404, detail='Agency not found')
    content = await logo.read()
    if not _validate_image_bytes(content):
        raise HTTPException(status_code=400, detail='Invalid image file')
    from PIL import Image
    import io
    img = Image.open(io.BytesIO(content))
    if img.mode not in ('RGBA', 'LA') and 'transparency' not in img.info:
        raise HTTPException(status_code=400, detail='Logo must have an alpha channel (transparent background) -- upload a PNG with transparency')
    import agency_logo   # 2026-11-17: the file writing is shared with the partner intake (agency_logo.py)
    logo_path = agency_logo.store_logo_png(agency_id, img, BASE_DIR)
    return {'agency_id': agency_id, 'logo_path': logo_path}


_RATE_LIMIT_WINDOW = 3600   # 1 hour in seconds
_RATE_LIMIT_MAX    = 5      # max job submissions per IP per hour
_rate_tracker: dict = defaultdict(list)


def _check_rate_limit(ip: str) -> bool:
    """Returns True if the IP is within the rate limit."""
    now = time.time()
    _rate_tracker[ip] = [t for t in _rate_tracker[ip] if now - t < _RATE_LIMIT_WINDOW]
    if len(_rate_tracker[ip]) >= _RATE_LIMIT_MAX:
        return False
    _rate_tracker[ip].append(now)
    return True


# ── File type validation (magic bytes) ────────────────────────────────────────
_IMAGE_SIGNATURES = {
    b'\xff\xd8\xff': 'image/jpeg',
    b'\x89PNG':      'image/png',
    b'RIFF':         'image/webp',
    b'GIF8':         'image/gif',
}


def _get_image_dimensions(content: bytes):
    from PIL import Image
    import io
    img = Image.open(io.BytesIO(content))
    return img.size


def _trimmed_dimensions(content: bytes):
    from photo_format import trimmed_size
    return trimmed_size(content)


def _decide_job_format_from_bytes(contents: list) -> str:
    """
    Majority vote across a job's photos: 'landscape' or 'portrait'
    (2026-07-17, per explicit product decision). Exactly two canonical
    output formats -- not one-per-photo-ratio -- so a mixed-orientation
    property still gets one consistent video canvas. Ties, or any photo
    that fails to read, default to landscape.
    """
    landscape_count = 0
    portrait_count = 0
    for c in contents:
        try:
            w, h = _trimmed_dimensions(c)   # 2026-11-17: the vote looks at the photo WITHOUT its white padding border (photo_format)
            if w >= h:
                landscape_count += 1
            else:
                portrait_count += 1
        except Exception:
            landscape_count += 1
    return "portrait" if portrait_count > landscape_count else "landscape"


# 2026-11-12: the function lives in photo_format.py (shared with the photo selection in listing_scraper); this name stays for the callers below.
from photo_format import normalize_photo_to_format as _normalize_photo_to_format


def _validate_image_bytes(data: bytes) -> bool:
    for sig in _IMAGE_SIGNATURES:
        if data[:len(sig)] == sig:
            return True
    return False


# ── Job persistence ────────────────────────────────────────────────────────────
# 2026-12-21 (F8, register 304): jobs whose last save failed. The in-memory job is right, the disk copy is old: a restart would reload the old state.
_SAVE_FAILED: dict = {}


def _save_job(job_id: str):
    try:
        job = JOBS.get(job_id)
        if not job:
            return
        status_log.note_status(job)   # 2026-11-24: only writes two extra keys, never raises, never read to decide anything
        meta_path = JOBS_DIR / job_id / "job_meta.json"
        meta_path.parent.mkdir(parents=True, exist_ok=True)
        _atomic_write_json(meta_path, job)
        _SAVE_FAILED.pop(job_id, None)   # 2026-12-21 (F8, register 304): saved again = no longer failing
    except Exception as e:
        log.warning(f"[Jobs] Could not save job meta for {job_id}: {e}")
        # 2026-12-21 (F8, register 304): remembered so the 60 s loop retries it and tells the operator once (_save_failed_tick)
        _SAVE_FAILED.setdefault(job_id, {"first_at": datetime.utcnow().isoformat(timespec="seconds"), "reported": False})["error"] = str(e)[:300]


def _load_jobs_from_disk():
    loaded = 0
    for job_dir in JOBS_DIR.iterdir():
        if not job_dir.is_dir():
            continue
        meta_path = job_dir / "job_meta.json"
        if not meta_path.exists():
            continue
        try:
            with open(meta_path) as f:
                meta = json.load(f)
            job_id = job_dir.name
            if job_id not in JOBS:
                JOBS[job_id] = meta
                loaded += 1
        except Exception as e:
            log.warning(f"[Jobs] Could not reload {job_dir.name}: {e}")
    if loaded:
        log.info(f"[Jobs] Restored {loaded} jobs from disk.")


_load_jobs_from_disk()
from job_recovery import recover_orphans as _recover_orphans, atomic_write_json as _atomic_write_json
import job_recovery as _jr   # 2026-10-23 (Patch L): PrepError / run_preparation for the background draft preparation
import rework_policy as _rwp
import scene_rework as _sr  # 2026-10-22: the ONE rework engine (backlog 75)
from job_recovery import clip_is_valid as _reusable_clip, audio_is_valid as _reusable_audio, image_is_valid as _reusable_image

# 2026-10-08 (task 4): a job left running/queued by a restart has no thread
# that will ever finish it. Classified once at startup (job_recovery.py);
# the operator is notified from the startup hook below.
_RECOVERED_ORPHANS = []   # filled by the startup hook below, NOT at import time


@app.on_event("startup")
async def _notify_recovered_orphans():
    _RECOVERED_ORPHANS[:] = _recover_orphans(JOBS, JOBS_DIR, _save_job)
    for _jid, _j in list(JOBS.items()):   # 2026-12-03 (block 149): delivered copies for videos released before, and versions cut by a restart
        try:
            if _sync_delivery_state(_jid, _j):
                _save_job(_jid)
                log.info(f"[Jobs] delivery state of {_jid}: " + ("copy of the delivered video kept" if _j.get("released") else "final video differs from the delivered copy: new version to release"))
        except Exception as e:
            log.warning(f"[Jobs] delivery state of {_jid} not checked (non-fatal): {e}")
    if not _RECOVERED_ORPHANS:
        return
    log.warning(f"[Jobs] Recovered {len(_RECOVERED_ORPHANS)} orphaned job(s) after restart: "
                + ", ".join(f"{r['job_id']}:{r['old']}->{r['new']}" for r in _RECOVERED_ORPHANS))
    try:
        for r in _RECOVERED_ORPHANS:
            if r["new"] == "failed" and r["has_callback"]:
                await _send_partner_webhook(r["job_id"], "failed")
        items = "".join(
            f"<li>{r['property_name'] or r['job_id']}: {r['old']} -> {r['new']} ({r['job_id']})</li>"
            for r in _RECOVERED_ORPHANS)
        await _notify_operator(
            _RECOVERED_ORPHANS[0]["job_id"], "Restart recovery",
            subject=f"Riavvio: {len(_RECOVERED_ORPHANS)} job interrotti",
            body_html=f"<p>Il server e' stato riavviato con job in corso.</p><ul>{items}</ul>",
            push_message=f"Riavvio: {len(_RECOVERED_ORPHANS)} job interrotti, controlla la library",
            tags=["warning"],
        )
    except Exception as e:
        log.warning(f"[Jobs] Startup recovery notification failed (non-fatal): {e}")



def _pipeline_kwargs(job_id: str) -> dict:
    """Single place that rebuilds run_pipeline()'s arguments from a saved job.
    2026-10-08: was inlined in start_generation_for_draft(); the resume path
    needs exactly the same arguments, so both now call this."""
    job = JOBS[job_id]
    job_dir = JOBS_DIR / job_id
    scenes_config = job.get("scenes_config", [])
    image_paths = []
    import clip_provenance as _cp
    for idx, scene in enumerate(scenes_config):
        # 2026-12-10 (block 219): the shared resolver; after a reorder the position no longer says whose photo it is
        p = _cp.image_file_for_scene(job_dir, idx, scene.get("scene_id"), job.get("director_history"))
        if p is None:   # never another scene's photo: the list comes out shorter and both callers refuse to start (400)
            log.warning(f"[Job {job_id}] scene {idx + 1}: photo of this scene not found")
            continue
        image_paths.append(str(p))
    return dict(
        job_id=job_id,
        job_dir=job_dir,
        image_paths=image_paths,
        scenes_config=scenes_config,
        property_name=job.get("property_name", "Property"),
        voice_id=job.get("voice_id", ""),
        do_lighting=job.get("enhance_images", True),
        do_upscale=job.get("upscale_images", True),
        transition_style=job.get("transition_style", "fade"),
        enable_vision_qc=job.get("enable_vision_qc", True),
        do_video_upscale=job.get("do_video_upscale", True),
        model_tier=job.get("model_tier", "premium"),
        lighting=job.get("lighting", "bright_natural"),
        intensity=job.get("intensity", "natural_pace"),
        output_format=job.get("output_format", "landscape"),
    )


@app.post("/jobs/{job_id}/resume-interrupted")
async def resume_interrupted_job(job_id: str, background_tasks: BackgroundTasks):
    """2026-10-08 (task 4, phase 2): restarts the pipeline of a job left
    "interrupted" (server restart) or "stopped" (user stop), REUSING the
    enhanced images, audio and clips already valid on disk, so only the
    missing scenes are paid for again. Never automatic: spending money
    again is always an explicit click."""
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    _raise_if_generation_paused()
    job = JOBS[job_id]
    if job.get("status") not in ("interrupted", "stopped"):
        raise HTTPException(status_code=400,
                            detail=f"Job is not interrupted or stopped (status: {job.get('status')})")
    if not _acquire_job_lock(job_id, "resume generation"):
        lock = _job_lock_status(job_id)
        raise HTTPException(status_code=409, detail=f"Job is busy ({lock.get('operation')})")
    try:
        kwargs = _pipeline_kwargs(job_id)
        if not kwargs["scenes_config"] or len(kwargs["image_paths"]) != len(kwargs["scenes_config"]):
            raise HTTPException(status_code=400, detail="Foto mancanti: impossibile riprendere questo job")
        import clip_provenance as _cp
        if not _cp.legacy_allowed(JOBS_DIR / job_id):   # 2026-12-10 (block 219 review): resume reuses files BY POSITION, wrong after a reorder
            raise HTTPException(status_code=400, detail="Le scene sono state spostate: la ripresa riuserebbe file di altre scene. Usa Rifai scena.")
        _clear_old_stop(job_id)   # /stop persisted it; it would stop the resumed run at scene 0
        job["status"] = "queued"
        job["message"] = "Ripresa generazione: riuso delle scene gia' pronte"
        job["resumed_at"] = datetime.utcnow().isoformat()
        _save_job(job_id)
    finally:
        _release_job_lock(job_id)
    background_tasks.add_task(run_pipeline, resume=True, **kwargs)
    return {"job_id": job_id, "status": "queued", "resume": True}


# ── App ────────────────────────────────────────────────────────────────────────

@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    """Protect all non-static endpoints with access key when UI_ACCESS_KEY is set."""
    path = request.scope["path"]   # 2026-12-01: the path the router uses; request.url is rebuilt with the Host header, which the caller chooses
    # Always allow: pages, health check, static assets, test files
    # 2026-12-01: videos, clips and photos are no longer exempt: key or temporary link (_media_link_ok), because <video>/<img>/<a> can't send headers
    # 2026-09-30 (backlog item 48/Relinx): /v1/* has its own separate
    # authentication (Bearer partner API key, see get_current_partner) --
    # bypassing UI_ACCESS_KEY here does not disable auth for these routes,
    # it just avoids a second, irrelevant check layered on top of the
    # partner-key check that already protects them.
    if (path in ("/", "", "/health", "/operator-page", "/clip-review")
            or path.startswith("/static")
            or path.startswith("/test-scratch/")
            or path.startswith("/v1/")):
        return await call_next(request)
    if not _check_access(request) and not _media_link_ok(request):
        return Response(
            content='{"detail":"Unauthorized — invalid access key"}',
            status_code=403,
            media_type="application/json"
        )
    return await call_next(request)


if (BASE_DIR / "ui.html").exists():
    @app.get("/", response_class=FileResponse)
    def serve_ui():
        return FileResponse(BASE_DIR / "ui.html", headers={"Cache-Control": "no-cache"})




@app.get("/static/media_links.js", response_class=FileResponse)
def media_links_js():
    """The shared page script that asks for the temporary links (no secrets in it)."""
    return FileResponse(BASE_DIR / "media_links.js", media_type="text/javascript", headers={"Cache-Control": "no-cache"})


class MediaLinksRequest(BaseModel):
    paths: list[str]


@app.post("/media-links")
def create_media_links(body: MediaLinksRequest):
    """Temporary links for videos, clips and photos (key needed, see auth_middleware). One link = one file, for MEDIA_LINK_SECS.
    Any other path gets no link, without blocking the rest of the page."""
    if not 1 <= len(body.paths) <= 200:
        raise HTTPException(status_code=400, detail="From 1 to 200 paths")
    exp = str(int(time.time()) + MEDIA_LINK_SECS)
    return {"expires_in": MEDIA_LINK_SECS, "links": {p: f"{p}?exp={exp}&sig={_media_signature(p, exp)}" for p in body.paths if _MEDIA_PATH.fullmatch(p)}}


# ── Utility endpoints ──────────────────────────────────────────────────────────


@app.get("/tts/voices")
def list_tts_voices():
    """Voice/language catalog for the UI menus. Source of truth: voice_generation.TTS_LANGUAGES."""
    import voice_generation as _vg
    from cost_tracker import tts_cost_per_char
    return {
        "provider": _vg.TTS_PROVIDER,
        "cost_per_char_eur": tts_cost_per_char(),
        "default_language": _vg.DEFAULT_LANGUAGE,
        "default_voice": _vg.DEFAULT_VOICE_ID,
        # review of block 245: the operator menus (manual and URL jobs, Italian texts) keep the Italian voices only; English is for partner requests
        "languages": ({k: v for k, v in _vg.TTS_LANGUAGES.items() if k == "it-IT"} if _vg.TTS_PROVIDER == "google" else {}),
    }


@app.get("/cost/infra")
def infra_cost_per_job_endpoint():
    """Infrastructure share of ONE new video = monthly VPS cost / (done jobs of the last 30 days + this one, block 162). Same count and same function as the draft estimates; the page reads it from here."""
    from cost_tracker import get_infra_cost_per_job
    n = _get_rolling_monthly_job_count()
    from cost_tracker import luma_eur_per_sec, luma_price_is_measured
    return {"infra_cost_per_job_eur": get_infra_cost_per_job(n), "monthly_jobs": n,
            "luma_eur_per_sec": luma_eur_per_sec(), "luma_price_measured": luma_price_is_measured(),
            # 2026-12-03 (block 156): the per-job choice: the rate of each resolution (720p includes the upscale to 1080p) and the instance default
            "luma_eur_per_sec_by_res": {r: luma_eur_per_sec(r) for r in JOB_RESOLUTIONS}, "default_resolution": luma_resolution()}   # 2026-11-12: the page reads the Luma rate for the CURRENT resolution here


@app.get("/standard-video")
def standard_video_endpoint():
    """2026-11-30 (Michele): READ-ONLY view of the EXISTING standard range (listing_scraper.MIN_SCENES..MAX_SCENES x SCENE_CLIP_SECS,
    i.e. 5-7 scenes = 25-35 s). Nothing is defined here; the page warns (never blocks) when a video would fall below the minimum."""
    import listing_scraper as scraper
    return {"min_scenes": scraper.MIN_SCENES, "max_scenes": scraper.MAX_SCENES, "scene_secs": scraper.SCENE_CLIP_SECS,
            "min_secs": scraper.MIN_SCENES * scraper.SCENE_CLIP_SECS, "max_secs": scraper.MAX_SCENES * scraper.SCENE_CLIP_SECS}


@app.get("/test-scratch/{run}/{filename}")
def serve_test_scratch_run(run: str, filename: str):
    """2026-12-11 (register block 236, test_runs): a file inside ONE run folder of jobs/_test_scratch (one level only, safe names, no symlink)."""
    import test_runs as _tr
    if not (_tr._SAFE.match(run or "") and _tr._SAFE.match(filename or "")) or ".." in run or ".." in filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    base = (JOBS_DIR / "_test_scratch").resolve()
    p = JOBS_DIR / "_test_scratch" / run / filename
    # only RUN folders (with a card): legacy subfolders such as facade/ hold data (listing urls, judge answers) that were never public
    if (p.is_symlink() or (JOBS_DIR / "_test_scratch" / run).is_symlink() or not p.is_file() or p.resolve().parent.parent != base
            or _tr.read_card(p.parent) is None or filename.startswith(_tr.CARD)
            or not (_tr.is_media(p) or filename == "pace_review.json")):   # review 236: media only (+ the pace review page's index)
        raise HTTPException(status_code=404, detail="Test file not found")
    return _scratch_file_response(p)


@app.get("/test-scratch/{filename}")
def serve_test_scratch(filename: str):
    """Serves files ONLY from jobs/_test_scratch/ — a dedicated directory
    for depth-rendering (or any other) test output that is NEVER touched
    by production job assembly code. This exists specifically so testing
    can never again contaminate a real client job's clips folder, which
    happened once already and corrupted a delivered video.
    """
    # Reject any path traversal attempt
    if "/" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    test_path = JOBS_DIR / "_test_scratch" / filename
    if not test_path.exists():
        raise HTTPException(status_code=404, detail="Test file not found")
    return _scratch_file_response(test_path)


def _scratch_file_response(test_path: Path):

    # Detect real content type by extension — this endpoint originally only
    # served test video clips (hardcoded video/mp4), which silently broke
    # when used for test images (the browser gets real JPEG bytes but a
    # video/mp4 header, so it renders a blank video player instead).
    ext = Path(test_path).suffix.lower()
    media_types = {
        ".mp4": "video/mp4", ".mov": "video/quicktime",
        ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
        ".png": "image/png", ".webp": "image/webp",
        ".mp3": "audio/mpeg", ".wav": "audio/wav", ".json": "application/json",
    }
    media_type = media_types.get(ext, "application/octet-stream")
    return FileResponse(str(test_path), media_type=media_type)




@app.get("/health")
def health():
    return {"status": "ok", "time": datetime.utcnow().isoformat(), "fake_providers": fake_providers.ENABLED}




@app.get("/credits")
def get_credits():
    from credit_monitor import get_all_credits
    return get_all_credits()


def _manual_video_retention(_rp) -> tuple:
    """2026-12-22 (register 317, Michele): videos of manual jobs idle for retention_policy.MANUAL_VIDEO_DAYS days are removed (photos, audio,
    job_meta.json stay). A job waiting for approval is warned first (one notification), removed WARN_DAYS later if nobody touched it.
    Called by /diagnostics (once a day by the maintenance cron). Returns (jobs whose videos were removed, jobs warned). Never raises."""
    import html as _html
    removed, warned, removed_unapproved = [], [], []
    try:
        sel = _rp.select_expired_manual(JOBS_DIR, JOBS)
    except Exception as e:
        log.warning(f"[Cleanup] manual video selection failed (non-fatal): {e}")
        return [], []
    for name in sel["warn"]:
        try:
            j = JOBS.get(name)
            if not j or j.get("status") != "awaiting_approval" or _job_lock_status(name).get("locked"):
                continue
            j["video_removal_warned_at"] = datetime.utcnow().isoformat()
            _save_job(name)
            warned.append(name)
        except Exception as e:
            log.warning(f"[Cleanup] manual video warning of {name} failed (non-fatal): {e}")
    _ok = lambda n: (bool((JOBS.get(n) or {}).get("video_removed_at")) and not (JOBS.get(n) or {}).get("keep")
                     and not _job_lock_status(n).get("locked"))
    for name, items in sel.get("retry", {}).items():   # review: a removal cut short earlier is finished now (no new notice)
        try:
            if _ok(name):
                _n, _freed, _refused, _failed = _rp.remove_items(items, JOBS_DIR, _ok)
                log.info(f"[Cleanup] manual job {name} (finishing): {_n} video item(s) removed, {_refused} refused, {_failed} failed")
        except Exception as e:
            log.warning(f"[Cleanup] manual video removal of {name} failed (non-fatal): {e}")
    for name, items in sel["remove"].items():
        try:
            j = JOBS.get(name)
            # review: everything re-checked right before the mark (the selection may be a few seconds old)
            if (not j or _job_lock_status(name).get("locked") or j.get("keep") or j.get("source") == "relinx"
                    or j.get("status") in _rp.BUSY_STATUSES or j.get("video_removed_at") or name in _SAVE_FAILED):
                continue   # an operation running, "tieni" pressed...: next run
            unapproved = j.get("status") == "awaiting_approval"
            # marked and saved BEFORE anything is removed: from now on every operation is refused (_acquire_job_lock)
            j["video_removed_at"] = datetime.utcnow().isoformat()
            _old_msg = j.get("message")
            j["message"] = (f"Video cancellato dopo {_rp.MANUAL_VIDEO_DAYS} giorni senza attività"
                            + (" (non era stato approvato)" if unapproved else "") + ": foto e dati restano.")
            _save_job(name)
            if name in _SAVE_FAILED:   # Opus PR 120 note 1: the mark is not on disk; a restart would reopen a job with no videos
                j.pop("video_removed_at", None)
                j["message"] = _old_msg   # still in _SAVE_FAILED: the 60 s tick saves this restored state (and tells the operator if it keeps failing)
                log.warning(f"[Cleanup] manual job {name}: removal mark could not be saved, nothing removed (next run)")
                continue
            if _job_lock_status(name).get("locked"):   # review: an operation took the lock between the check and the mark: undo the mark
                j.pop("video_removed_at", None)
                j["message"] = _old_msg
                _save_job(name)
                continue
            _n, _freed, _refused, _failed = _rp.remove_items(items, JOBS_DIR, _ok)
            log.info(f"[Cleanup] manual job {name}: {_n} video item(s) removed ({_freed / (1024**2):.1f} MB), {_refused} refused, {_failed} failed")
            removed.append(name)
            if unapproved:
                removed_unapproved.append(name)
        except Exception as e:
            log.warning(f"[Cleanup] manual video removal of {name} failed (non-fatal): {e}")
    def _rows(names):
        return "".join(f"<li>{_html.escape(str((JOBS.get(n) or {}).get('property_name') or n))} ({_html.escape(n)})</li>" for n in names)
    try:
        import maintenance_scheduler
        if warned:
            body = (f"<p>Questi video non sono stati approvati e sono fermi da almeno {_rp.MANUAL_VIDEO_DAYS - _rp.WARN_DAYS} giorni. "
                    f"Tra {_rp.WARN_DAYS} giorni i loro video verranno cancellati (foto e dati restano).</p><ul>{_rows(warned)}</ul>"
                    "<p>Per tenerli: approvali oppure premi Tieni.</p>")
            maintenance_scheduler.send_notification(f"Video non approvati: cancellazione tra {_rp.WARN_DAYS} giorni ({len(warned)})", body,
                                                    push_message=f"{len(warned)} video non approvati verranno cancellati tra {_rp.WARN_DAYS} giorni",
                                                    job_id=warned[0] if len(warned) == 1 else None, kind="video_removal_warning")
        if removed_unapproved:
            body = (f"<p>I video di questi lavori non approvati sono stati cancellati dopo {_rp.MANUAL_VIDEO_DAYS} giorni senza attività "
                    f"(avviso inviato {_rp.WARN_DAYS} giorni fa). Foto e dati restano.</p><ul>{_rows(removed_unapproved)}</ul>")
            maintenance_scheduler.send_notification(f"Video non approvati cancellati ({len(removed_unapproved)})", body,
                                                    push_message=f"{len(removed_unapproved)} video non approvati cancellati",
                                                    job_id=removed_unapproved[0] if len(removed_unapproved) == 1 else None,
                                                    level="info", kind="video_removed")
    except Exception as e:
        log.warning(f"[Cleanup] manual video notification failed (non-fatal): {e}")
    return removed, warned


@app.get("/diagnostics")
def diagnostics():
    """System health check, disk space, API reachability, auto-cleanup of old jobs."""
    import shutil as _shutil
    import requests as _requests


    # Disk space
    disk   = _shutil.disk_usage(str(BASE_DIR))
    disk_free_gb = round(disk.free / (1024**3), 1)


    # Job stats
    total_jobs     = len(JOBS)
    done_jobs      = sum(1 for j in JOBS.values() if j.get("status") == "done")
    failed_jobs    = sum(1 for j in JOBS.values() if j.get("status") == "failed")
    running_jobs   = sum(1 for j in JOBS.values() if j.get("status") == "running")


    # Auto-cleanup under disk pressure only (see retention_policy.py; was: ALL job folders idle for 7 days).
    # Cutoff is based on job_meta.json's own filesystem last-modified time,
    # not the created_at field inside it — job_meta.json is rewritten by
    # _save_job() on every meaningful state change (progress updates,
    # narration steps, rework, etc.), so its mtime is an accurate "last
    # touched" timestamp. This is safer than created_at for not deleting
    # something that's old but was actually worked on recently.
    # 2026-11-02: the 7-day cutoff is gone. retention_policy decides (ONE rule, shared with maintenance_scheduler): nothing is deleted
    # while the disk is below its high-water mark; above it only the longest-idle, unprotected (no "keep", not busy, > MIN_AGE_DAYS) go.
    import retention_policy as _rp
    # 2026-12-11 (block 232, Michele): tier 3 FIRST - intermediate files of finished jobs that a redo does not need (identical scene_NNN
    # copies, preview cache, old copies, then Luma originals of idle jobs); whole jobs (below) only if the disk is still above the mark.
    # 2026-12-15 (block 267, Michele): delivered partner videos 30 days after their last delivery, whatever the disk: the whole folder except
    # job_meta.json; the job is marked expired (the partner gets 410). Checked again right before each removal (a new version may have started).
    expired_jobs = 0
    try:
        _due = _rp.select_expired_partner(JOBS_DIR, JOBS)
    except Exception as _e:
        _due = {}
        log.warning(f"[Cleanup] partner video expiry selection failed (non-fatal): {_e}")
    for _name, _items in _due.items():
        try:
            _j = JOBS.get(_name)
            if not _j or _job_lock_status(_name).get("locked"):
                continue   # an operation running: next run
            if not _j.get("video_expired_at"):
                # review: marked and saved BEFORE anything is removed, so a crash in between still answers 410 (never a half video);
                # from now on every operation on the job is refused (_acquire_job_lock) and no webhook is sent
                _j["video_expired_at"] = datetime.utcnow().isoformat()
                _j["message"] = f"Video scaduto: cartella cancellata {_rp.PARTNER_VIDEO_DAYS} giorni dopo l'ultima consegna (resta solo la scheda)."
                _save_job(_name)
                expired_jobs += 1
            _ok = lambda n: bool((JOBS.get(n) or {}).get("video_expired_at")) and not _job_lock_status(n).get("locked")
            _n, _freed, _refused, _failed = _rp.remove_items(_items, JOBS_DIR, _ok)
            log.info(f"[Cleanup] partner video {_name} expired: {_n} item(s) removed ({_freed / (1024**2):.1f} MB), {_refused} refused, {_failed} failed")
        except Exception as _e:
            log.warning(f"[Cleanup] partner video expiry of {_name} failed (non-fatal): {_e}")
    manual_removed, manual_warned = _manual_video_retention(_rp)
    inter_removed, inter_freed_mb = 0, 0.0
    def _still_eligible(name):   # asked again right before EACH removal (review of block 232): finished, not "tieni", no operation running
        j = JOBS.get(name) or {}
        return j.get("status") == "done" and not j.get("keep") and not _job_lock_status(name).get("locked")
    try:
        _n, _freed, _refused, _failed = _rp.remove_items(_rp.select_intermediate(JOBS_DIR, JOBS), JOBS_DIR, _still_eligible)
        inter_removed, inter_freed_mb = _n, _freed / (1024**2)
        if _n or _refused or _failed:
            log.info(f"[Cleanup] tier 3: {_n} item(s) removed ({inter_freed_mb:.1f} MB), {_refused} refused, {_failed} failed")
    except Exception as _e:
        log.warning(f"[Cleanup] tier 3 failed (non-fatal): {_e}")
    try:
        _evict = set(_rp.select_for_eviction(JOBS_DIR, JOBS))
    except Exception as _e:
        _evict = set()
        log.warning(f"[Cleanup] retention policy failed, nothing deleted this run: {_e}")
    cleaned    = 0
    freed_mb   = 0
    for job_dir in JOBS_DIR.iterdir():
        if not job_dir.is_dir() or job_dir.name == "_test_scratch":
            continue
        meta = job_dir / "job_meta.json"
        # Prefer job_meta.json's own mtime (rewritten by _save_job() on
        # every real state change). If no job_meta.json exists at all —
        # an orphaned directory from a job creation that crashed before
        # its first save — fall back to the directory's own mtime. Either
        # way, no metadata + old age means it can never load into JOBS or
        # appear in the UI regardless, so there's no reason to keep it.
        try:
            if meta.exists():
                last_activity = datetime.utcfromtimestamp(meta.stat().st_mtime)
            else:
                last_activity = datetime.utcfromtimestamp(job_dir.stat().st_mtime)
            if job_dir.name in _evict:
                size_mb = sum(
                    f.stat().st_size for f in job_dir.rglob("*") if f.is_file()
                ) / (1024**2)
                shutil.rmtree(str(job_dir), ignore_errors=True)
                job_id = job_dir.name
                JOBS.pop(job_id, None)
                cleaned  += 1
                freed_mb += size_mb
            elif meta.exists():
                # 2026-07-21 diagnostic (backlog item 32): a real incident
                # (July 16 2026) found two jobs whose mtime-based
                # last_activity looked suspiciously recent relative to
                # their real age, delaying (not permanently blocking)
                # cleanup. Root cause was never confirmed -- the original
                # hypothesis (that _load_jobs_from_disk() resaves every
                # job on startup) was checked directly and is FALSE, that
                # function is read-only. Flags any job whose own
                # created_at is meaningfully older than its file's mtime,
                # so a recurrence leaves real evidence instead of having
                # to be reconstructed after the fact.
                try:
                    with open(meta) as f:
                        job_data = json.load(f)
                    created_str = job_data.get("created_at", "")
                    if created_str:
                        created_at = datetime.fromisoformat(created_str)
                        gap_days = (last_activity - created_at).total_seconds() / 86400
                        age_days = (datetime.utcnow() - last_activity).total_seconds() / 86400
                        if gap_days > 3 and age_days < 7:
                            log.warning(
                                f"[Cleanup] Job {job_dir.name}: created_at is {gap_days:.1f} days "
                                f"before its file mtime, and mtime is only {age_days:.1f} days old -- "
                                f"possible stale-mtime pattern (backlog item 32), watching for recurrence."
                            )
                except Exception:
                    pass
        except Exception:
            pass


    # API reachability
    def _ping(url, headers=None, timeout=5):
        try:
            r = _requests.get(url, headers=headers, timeout=timeout)
            return r.status_code < 500
        except Exception:
            return False


    fal_key = os.getenv("FAL_KEY", "")
    el_key  = os.getenv("ELEVENLABS_API_KEY", "")


    fal_ok = _ping(
        "https://api.fal.ai/billing/credits",
        headers={"Authorization": f"Key {fal_key}"} if fal_key else None
    )
    el_ok = _ping(
        "https://api.elevenlabs.io/v1/user/subscription",
        headers={"xi-api-key": el_key} if el_key else None
    )


    return {
        "server_time":      datetime.utcnow().isoformat(),
        "disk_free_gb":     disk_free_gb,
        "jobs_total":       total_jobs,
        "jobs_done":        done_jobs,
        "jobs_failed":      failed_jobs,
        "jobs_running":     running_jobs,
        "fal_reachable":    fal_ok,
        "elevenlabs_reachable": el_ok,
        "cleaned_jobs":     cleaned,
        "cleaned_intermediate": inter_removed,                    # 2026-12-11 (block 232): tier 3 items removed
        "manual_videos_removed": manual_removed,                  # 2026-12-22 (register 317): manual job videos after 30 idle days
        "manual_videos_warned": manual_warned,
        "expired_partner_videos": expired_jobs,                 # 2026-12-15 (block 267): partner videos removed 30 days after delivery
        "freed_intermediate_mb": round(inter_freed_mb, 1),
        "freed_mb":         round(freed_mb, 1),
    }




# ── Maintenance scheduler endpoints ────────────────────────────────────────────
# The actual checks run on a daily cron via maintenance_scheduler.py (standalone
# script, not part of the request path). These endpoints just expose the latest
# report and let the alert-recipient list be edited from the UI.


@app.get("/maintenance/status")
def get_maintenance_status():
    """Returns the latest maintenance report for the UI panel."""
    import maintenance_scheduler
    if not maintenance_scheduler.STATUS_FILE.exists():
        return {"timestamp": None, "checks": [], "cleanup": {}, "any_red": False,
                "note": "No maintenance run has completed yet."}
    return json.loads(maintenance_scheduler.STATUS_FILE.read_text())


@app.get("/maintenance/alert-emails")
def get_alert_emails():
    import maintenance_scheduler
    return {"emails": maintenance_scheduler.load_alert_emails()}


@app.post("/maintenance/alert-emails")
def set_alert_emails(payload: dict):
    """Body: {"emails": ["a@x.com", "b@y.com"]}. Replaces the full list."""
    import maintenance_scheduler
    emails = payload.get("emails", [])
    if not isinstance(emails, list) or not all(isinstance(e, str) for e in emails):
        raise HTTPException(status_code=400, detail="emails must be a list of strings")
    maintenance_scheduler.save_alert_emails(emails)
    return {"emails": emails}


@app.get("/maintenance/notification-topics")
def get_notification_topics():
    import maintenance_scheduler
    return {"topics": maintenance_scheduler.load_ntfy_topics()}


@app.post("/maintenance/notification-topics")
def set_notification_topics(payload: dict):
    import maintenance_scheduler
    topics = payload.get("topics", [])
    if not isinstance(topics, list) or not all(isinstance(t, str) for t in topics):
        raise HTTPException(status_code=400, detail="topics must be a list of strings")
    maintenance_scheduler.save_ntfy_topics(topics)
    return {"topics": topics}




# ── Vision analysis endpoint ───────────────────────────────────────────────────


@app.post("/analyse-image")
async def analyse_image(image: UploadFile = File(...)):
    """
    Analyses an uploaded image using Florence-2 via fal.ai.
    Returns space type, depth, and recommended camera movement.
    Called from the UI immediately after each photo is uploaded.
    """
    # Validate file size
    MAX_SIZE = 20 * 1024 * 1024  # 20MB
    content  = await image.read()
    if len(content) > MAX_SIZE:
        raise HTTPException(status_code=400, detail="Image too large (max 20MB)")


    # Validate file type
    if not _validate_image_bytes(content):
        raise HTTPException(status_code=400, detail="Invalid image file")


    # Save to temp file
    tmp_path = str(JOBS_DIR / f"tmp_analyse_{uuid.uuid4().hex[:8]}.jpg")
    try:
        # 2026-11-30: the room analysis looks at the photo AS THE VIDEO WILL GET IT (EXIF applied, photo_format.open_upright); before, a photo with a rotation
        # tag was analysed sideways while the video received it upright. A file that cannot be opened keeps the old behaviour (raw bytes).
        upright = content
        try:
            import io as _io
            from photo_format import open_upright
            _img, _changed = open_upright(content)
            _buf = _io.BytesIO(); _img.save(_buf, format="JPEG", quality=92)
            upright = _buf.getvalue()
        except Exception:
            pass
        with open(tmp_path, "wb") as f:
            f.write(upright)


        from vision_analysis import analyse_input
        from listing_scraper import selection_feedback      # 2026-11-30: manual-workflow selection feedback (same questions as the URL selection)

        async def _feedback():
            try:
                return await asyncio.to_thread(selection_feedback, content, image.filename or "upload")
            except Exception as e:
                log.warning(f"[analyse-image] selection feedback failed: {e}")
                return {"issues": [], "block": False, "category": None, "shape": None}
        result, feedback = await asyncio.gather(asyncio.to_thread(analyse_input, tmp_path), _feedback())
        result["feedback"] = feedback
        return result


    finally:
        try:
            os.remove(tmp_path)
        except Exception:
            pass




# ── Job submission ─────────────────────────────────────────────────────────────


@app.post("/jobs/")
async def create_job(
    request: Request,
    background_tasks: BackgroundTasks,
    images: list[UploadFile] = File(...),
    config: str = Form(...),
    property_name: str = Form("Property"),
    voice_id: str = Form(""),
    enhance_images: bool = Form(True),
    upscale_images: bool = Form(True),
    do_video_upscale: bool = Form(True),
    transition_style: str = Form("fade"),
    enable_vision_qc: bool = Form(True),
    model_tier: str = Form("standard"),       # eco / standard / premium
    lighting: str = Form("bright_natural"),   # property-level lighting
    intensity: str = Form(DEFAULT_INTENSITY),    # property-level motion intensity
    start_generation: bool = Form(True),      # False = draft mode, no video cost yet
    output_format: str = Form(None),          # 2026-07-17: "landscape"/"portrait" override, or None to auto-detect
    agency_id: str = Form(None),              # 2026-07-22: client this job belongs to (backlog item 39), optional
    luma_resolution: str = Form(None),        # 2026-12-03 (block 156): "360p" / "720p" (upscaled to 1080p) / "1080p"; empty = instance default
):
    _chosen_res = _chosen_resolution(luma_resolution)
    # Rate limit check
    client_ip = request.client.host if request.client else "unknown"
    if not _check_rate_limit(client_ip):
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Maximum 5 jobs per hour. Please wait before submitting again."
        )

    _raise_if_generation_paused()

    # Max images check
    if len(images) > 20:
        raise HTTPException(status_code=400, detail="Maximum 20 images per job")


    try:
        scenes_config = json.loads(config)
        if not isinstance(scenes_config, list):
            raise ValueError("config must be a JSON array")
        scenes_config = _ensure_scene_ids(scenes_config)  # assign permanent IDs
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid config JSON: {e}")


    if len(images) != len(scenes_config):
        raise HTTPException(
            status_code=400,
            detail=f"Images ({len(images)}) must match scene configs ({len(scenes_config)})"
        )


    job_id  = str(uuid.uuid4())[:8]
    job_dir = JOBS_DIR / job_id
    img_dir = job_dir / "images"
    img_dir.mkdir(parents=True)


    # ── Pass 1: validate + read every photo, before deciding anything ────
    validated = []
    for i, upload in enumerate(images):
        content = await upload.read()

        if len(content) > 20 * 1024 * 1024:
            shutil.rmtree(str(job_dir), ignore_errors=True)
            raise HTTPException(status_code=400, detail=f"Image {i+1} exceeds 20MB limit")

        if not _validate_image_bytes(content):
            shutil.rmtree(str(job_dir), ignore_errors=True)
            raise HTTPException(status_code=400, detail=f"Image {i+1} is not a valid image file")

        ext = Path(upload.filename).suffix.lower() or ".jpg"
        if upload.content_type == "image/jpeg": ext = ".jpg"
        elif upload.content_type == "image/png":  ext = ".png"
        elif upload.content_type == "image/webp": ext = ".webp"

        validated.append((content, ext))

    # ── Decide the job's canonical output format (2026-07-17): exactly
    # two formats, landscape or portrait -- majority vote across the real
    # photos, unless the caller explicitly overrode it. ──
    if output_format in ("landscape", "portrait"):
        job_format = output_format
    else:
        job_format = _decide_job_format_from_bytes([c for c, _ in validated])

    # ── Pass 2: normalize every photo to match job_format, then save ─────
    saved_images = []
    for i, (content, ext) in enumerate(validated):
        content = _normalize_photo_to_format(content, job_format)
        dest = img_dir / f"scene_{i:03d}{ext}"
        with open(dest, "wb") as f:
            f.write(content)
        saved_images.append(str(dest))


    # Cost estimate — uses ACTUAL rolling 30-day job count for infra cost,
    # not a static guess, so it adapts automatically as volume changes
    from cost_tracker import estimate_job_cost, format_cost_display
    rolling_jobs = _get_rolling_monthly_job_count()
    cost_estimate = estimate_job_cost(
        scenes_config,
        do_upscale=upscale_images,
        do_video_upscale=do_video_upscale,
        do_vision_qc=enable_vision_qc,
        model_tier=model_tier,
        actual_monthly_jobs=rolling_jobs,
        resolution=_chosen_res,   # 2026-12-03 (block 156)
    )


    # 2026-07-22 (backlog item 39): link this job to a Property record --
    # shared entity with cost reporting, single data model per the
    # architecture-discipline principle (no separate "library-only"
    # property concept). Reuses the SAME property_name value already
    # captured above for display purposes, rather than adding a second,
    # redundant form field. create_property() is idempotent per
    # (name, agency_id), so repeated jobs for the same property+client
    # correctly link to one shared record instead of duplicating it.
    _prop = cost_model.create_property(property_name, agency_id=agency_id)

    JOBS[job_id] = {
        "status":           "draft" if not start_generation else "queued",
        "progress":         0,
        "message":          "Scene salvate — pronto per narrazione" if not start_generation else "Job queued",
        "scenes":           [],
        "scenes_config":    scenes_config,  # needed by narration endpoints even in draft mode
        "output_path":      None,
        "output_format":    job_format,
        "created_at":       datetime.utcnow().isoformat(),
        "property_name":    property_name,
        "agency_id":        agency_id,
        "property_id":      _prop["property_id"],
        "total_scenes":     len(images),
        "transition_style": transition_style,
        "enable_vision_qc": enable_vision_qc,
        "do_video_upscale": do_video_upscale,
        **({"luma_resolution": _chosen_res} if _chosen_res else {}),   # 2026-12-03 (block 156)
        "model_tier":       model_tier,
        "lighting":         lighting,
        "intensity":        intensity,
        "voice_id":         voice_id,
        "enhance_images":   enhance_images,
        "upscale_images":   upscale_images,
        "cost_estimate":    format_cost_display(cost_estimate),
        "cost_actual":      None,
        "reworks":          [],
        "qc_results":       [],
        "awaiting_scenes":  [],
    }
    _save_job(job_id)


    if start_generation:
        background_tasks.add_task(
            run_pipeline,
            job_id=job_id,
            job_dir=job_dir,
            image_paths=saved_images,
            scenes_config=scenes_config,
            property_name=property_name,
            voice_id=voice_id,
            do_lighting=enhance_images,
            do_upscale=upscale_images,
            transition_style=transition_style,
            enable_vision_qc=enable_vision_qc,
            do_video_upscale=do_video_upscale,
            model_tier=model_tier,
            lighting=lighting,
            intensity=intensity,
            output_format=job_format,  # 2026-07-27 URGENT FIX: run_pipeline() now needs this explicitly
        )


    return {
        "job_id":       job_id,
        "status":       JOBS[job_id]["status"],
        "cost_estimate": format_cost_display(cost_estimate),
    }




def _chosen_resolution(value):
    """2026-12-03 (block 156): a resolution chosen on the page: one of JOB_RESOLUTIONS, None when not given; anything else -> 400."""
    if not isinstance(value, str):   # review of block 156: a direct Python call (auto-start) passes the Form(None) default object, not None
        return None
    v = value.strip()
    if not v:
        return None
    if v not in JOB_RESOLUTIONS:
        raise HTTPException(status_code=400, detail=f"Risoluzione non valida: {v} (ammesse: {', '.join(JOB_RESOLUTIONS)})")
    return v


@app.post("/jobs/{job_id}/start-generation")
async def start_generation_for_draft(job_id: str, background_tasks: BackgroundTasks, luma_resolution: str = Form(None)):
    """
    Triggers actual video generation for a job that was created in draft
    mode (start_generation=False) — the second half of the narration-first
    workflow: photos + scenes were saved with no cost, narration was
    generated and durations confirmed, and NOW generation actually starts
    with the correct, already-verified durations. No rework ever needed
    purely for timing reasons.
    """
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    _raise_if_generation_paused()
    job = JOBS[job_id]
    if job.get("status") != "draft":
        raise HTTPException(status_code=400, detail=f"Job is not in draft state (status: {job.get('status')})")
    _chosen_res = _chosen_resolution(luma_resolution)   # 2026-12-03 (block 156): the page's choice, before anything is generated


    if not _acquire_job_lock(job_id, "start generation"):
        lock = _job_lock_status(job_id)
        raise HTTPException(status_code=409, detail=f"Job is busy ({lock.get('operation')})")


    _clear_old_stop(job_id)
    if _chosen_res and _chosen_res != job_resolution(job):
        job["luma_resolution"] = _chosen_res
        try:   # review of block 156: the estimate made at draft time was for another resolution
            from cost_tracker import estimate_job_cost, format_cost_display
            job["cost_estimate"] = format_cost_display(estimate_job_cost(
                job.get("scenes_config") or [], do_upscale=job.get("upscale_images", True), do_video_upscale=job.get("do_video_upscale", True),
                do_vision_qc=job.get("enable_vision_qc", True), model_tier=job.get("model_tier", "standard"),
                actual_monthly_jobs=_get_rolling_monthly_job_count(), claude_cost_eur=(job.get("claude_usage") or {}).get("cost_eur", 0.0),
                narration_chars=len(job.get("narration_text") or ""), resolution=_chosen_res))
        except Exception as e:
            log.warning(f"[Job {job_id}] estimate not recomputed for {_chosen_res}: {e}")
    elif _chosen_res:
        job["luma_resolution"] = _chosen_res
    try:   # 2026-12-10 (block 219): a scene without its own photo stops the start, as resume does
        _kw = _pipeline_kwargs(job_id)
    except Exception:
        _release_job_lock(job_id)
        raise
    if len(_kw["image_paths"]) != len(_kw["scenes_config"]):
        _release_job_lock(job_id)
        raise HTTPException(status_code=400, detail="Foto mancanti: una scena non ha la sua foto, impossibile avviare")
    job["status"]  = "queued"
    job["message"] = "Generazione avviata"
    _save_job(job_id)
    _release_job_lock(job_id)  # run_pipeline manages its own lock internally via its update() calls

    # 2026-10-08: arguments come from the single shared helper (also used by resume-interrupted)
    background_tasks.add_task(run_pipeline, **_kw)


    return {"job_id": job_id, "status": "queued"}




# ══════════════════════════════════════════════════════════════════════════════
# NARRATION SYSTEM — single continuous voiceover, decoupled from video timing
# ══════════════════════════════════════════════════════════════════════════════
# Step A ("Genera voiceover") — cheap, TTS-only. Measures actual duration,
# calculates required scene durations BEFORE any video generation.
# Step B ("Genera video") — only runs once duration is confirmed correct.
# This prevents ever paying for a wrongly-timed video clip.


@app.post("/jobs/{job_id}/draft/resync")
async def resync_draft(
    job_id: str,
    images: list[UploadFile] = File(...),
    config: str = Form(...),
):
    """
    Re-syncs an existing DRAFT job's scenes_config and images to match
    whatever is currently in the browser -- needed because generateNarration()
    only creates the draft job on the FIRST click; if the user adds/removes
    scenes afterward and clicks "Genera voiceover" again, without this the
    server-side scenes_config stays frozen at the original count while the
    UI's live cost panel reflects the new count (2026-07-13 fix: this was the
    exact cause of the cost panel showing 10 scenes while the narration
    duration distribution still showed 5).

    Only allowed while status == "draft" -- a job that has moved past draft
    (generation started or completed) must never have its scenes_config
    silently overwritten, since scenes/clips would then no longer line up
    with scenes_config.
    """
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    job = JOBS[job_id]
    if job.get("status") != "draft":
        raise HTTPException(status_code=400, detail="Job is no longer in draft status -- cannot resync scenes")

    if len(images) > 20:
        raise HTTPException(status_code=400, detail="Maximum 20 images per job")

    try:
        scenes_config = json.loads(config)
        if not isinstance(scenes_config, list):
            raise ValueError("config must be a JSON array")
        scenes_config = _ensure_scene_ids(scenes_config)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid config JSON: {e}")

    if len(images) != len(scenes_config):
        raise HTTPException(
            status_code=400,
            detail=f"Images ({len(images)}) must match scene configs ({len(scenes_config)})"
        )

    job_dir = JOBS_DIR / job_id
    img_dir = job_dir / "images"
    # 2026-10-12 DATA-LOSS FIX: this used to wipe images/ BEFORE validating the
    # new photos, so a single invalid photo ("Image 11 is not a valid image
    # file") left the job with no photos at all. Now: validate everything
    # first (Pass 1), write into a scratch dir (Pass 2), then swap; the
    # previous photos are kept as images.prev.

    # ── Pass 1: validate + read every photo ──────────────────────────────
    validated = []
    for i, upload in enumerate(images):
        content = await upload.read()

        if len(content) > 20 * 1024 * 1024:
            raise HTTPException(status_code=400, detail=f"Image {i+1} exceeds 20MB limit")

        if not _validate_image_bytes(content):
            raise HTTPException(status_code=400, detail=f"Image {i+1} is not a valid image file")

        ext = Path(upload.filename).suffix.lower() or ".jpg"
        if upload.content_type == "image/jpeg": ext = ".jpg"
        elif upload.content_type == "image/png":  ext = ".png"
        elif upload.content_type == "image/webp": ext = ".webp"

        validated.append((content, ext))

    # 2026-07-17: re-decide the job's format from the current full photo
    # set -- this is still pre-generation, so re-voting is correct here
    # (unlike add_scene/redo_scenes_batch, which inherit an already-locked
    # format from a job that's already generated).
    job_format = _decide_job_format_from_bytes([c for c, _ in validated])
    job["output_format"] = job_format

    # ── Pass 2: normalize + save into a scratch dir, then swap ───────────
    from safe_fs import replace_dir_atomic
    new_img_dir = job_dir / "images.new"
    try:
        if new_img_dir.exists():
            shutil.rmtree(str(new_img_dir))  # leftover scratch of a failed earlier attempt, never the real photos
        new_img_dir.mkdir(parents=True)
        for i, (content, ext) in enumerate(validated):
            content = _normalize_photo_to_format(content, job_format)
            with open(new_img_dir / f"scene_{i:03d}{ext}", "wb") as f:
                f.write(content)
        replace_dir_atomic(new_img_dir, img_dir)
    except Exception:
        shutil.rmtree(str(new_img_dir), ignore_errors=True)
        raise

    from cost_tracker import estimate_job_cost, format_cost_display
    rolling_jobs = _get_rolling_monthly_job_count()
    cost_estimate = estimate_job_cost(
        scenes_config,
        do_upscale=job.get("upscale_images", True),
        do_video_upscale=job.get("do_video_upscale", True),
        do_vision_qc=job.get("enable_vision_qc", True),
        model_tier=job.get("model_tier", "standard"),
        actual_monthly_jobs=rolling_jobs,
        resolution=job_resolution(job),   # 2026-12-03 (block 156)
    )

    scenes_config = _keep_scene_fields(job.get("scenes_config"), scenes_config)   # 2026-12-02: what the page does not send is not erased
    job["scenes_config"] = scenes_config
    job["total_scenes"]  = len(images)
    job["cost_estimate"] = format_cost_display(cost_estimate)
    job["message"] = "Scene aggiornate — pronto per narrazione"
    _save_job(job_id)

    return {"job_id": job_id, "scenes_config": scenes_config, "total_scenes": len(images)}




_JOB_DONE_STATES = ("done", "failed", "awaiting_approval")


def _narration_regen_block(job) -> str | None:
    """2026-11-19: POST /narration overwrites narration.mp3 and sets the timeline to None. On a FINISHED job with an anchored narration
    (one audio aligned to the clips) that silently destroys the alignment (what happened to the Marino job on 2026-11-17). Returns the
    refusal text, or None when the call is fine (drafts and non-anchored jobs behave as before)."""
    if not _job_presentation(job or {})["voice"]:   # 2026-12-14 (block 256): a voice that would not be used is not paid
        return "La voce è spenta per questo video (pannello Voce / Musica / Scritte): la narrazione non verrebbe usata."
    if (job or {}).get("narration_mode") == "anchored" and (job or {}).get("status") in _JOB_DONE_STATES:
        return ("Questo video ha la narrazione allineata ai clip: rigenerarla qui cancellerebbe l'allineamento. "
                "Per ri-registrare la voce usa «Rigenera solo audio» (rigenera la voce intera, costo solo voce).")
    return None


def _audio_only_route(job, scene_ids) -> str:
    """'revoice' (anchored job: no per-scene voiceover exists, re-record the whole aligned narration), 'scenes' (old per-scene path), or
    'none' (non-anchored job and no scene selected)."""
    if (job or {}).get("narration_mode") == "anchored":
        return "revoice"
    return "scenes" if scene_ids else "none"


@app.post("/jobs/{job_id}/narration")
async def generate_narration(
    job_id: str,
    narration_text: str = Form(...),
    voice_id: str = Form(""),
    extra_secs_needed: float = Form(0),
):
    """
    Step A: generates the narration audio ONLY (cheap — ElevenLabs cost
    only, no Veo/Luma cost). Measures the actual duration and returns
    the calculated scene duration distribution for the UI to display
    BEFORE any video generation happens.
    """
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    job = JOBS[job_id]
    _blocked = _narration_regen_block(job)
    if _blocked:
        raise HTTPException(status_code=409, detail=_blocked)


    if not _acquire_job_lock(job_id, "generate narration"):
        lock = _job_lock_status(job_id)
        raise HTTPException(status_code=409, detail=f"Job is busy ({lock.get('operation')})")


    try:
        job_dir = JOBS_DIR / job_id
        narration_path = str(job_dir / "narration.mp3")


        from narration import (generate_narration_audio, calculate_scene_durations, suggest_pause_padding,
                               SENTENCE_PAUSE_MS, FIXED_SCENE_SECS_BY_TIER, evaluate_fixed_durations)

        # Pause-padding persistence (2026-07-16 fix): "Aggiungi pause" used to
        # just regenerate identical audio with the default pause, so the
        # "too short" warning could never clear -- nothing connected the
        # frontend's computed gap to the actual TTS call. Now a boosted
        # pause value sticks on the job until the narration TEXT changes.
        if job.get("narration_text") != narration_text:
            job.pop("sentence_pause_ms", None)

        base_pause_ms = job.get("sentence_pause_ms", SENTENCE_PAUSE_MS)
        if extra_secs_needed and extra_secs_needed > 0:
            sentence_pause_ms = suggest_pause_padding(
                narration_text, extra_secs_needed, sentence_pause_ms=base_pause_ms
            )
        else:
            sentence_pause_ms = base_pause_ms

        # 2026-10-15 (Michele): tiers with ONE fixed scene length (Luma: 5 s, never 9 s)
        # keep their durations and get the sentence/scene synchronisation instead of
        # a duration redistribution. Other tiers keep the existing behaviour.
        _tier = job.get("model_tier", "standard")
        _fixed_secs = FIXED_SCENE_SECS_BY_TIER.get(_tier)
        _scene_secs = [_fixed_secs] * len(job.get("scenes_config", [])) if _fixed_secs else None

        result = await asyncio.to_thread(
            generate_narration_audio, narration_text, narration_path,
            voice_id or None, sentence_pause_ms, _scene_secs
        )


        if not result.get("ok"):
            raise HTTPException(status_code=500, detail=result.get("error", "Narration generation failed"))


        scenes_config = job.get("scenes_config", [])
        n_scenes = len(scenes_config)
        current_durations = [int(s.get("duration", 6)) for s in scenes_config] or [6] * n_scenes

        # BUG FIXED: calculate_scene_durations() previously defaulted to a
        # tier-blind union [4,5,6,8,9] of Veo+Luma valid values, so it could
        # (and did) propose "4s" for a Luma job - invalid, Luma only accepts
        # 5s/9s. Now mirrors the same tier logic already used for the UI
        # sliders (getDurationRangeForTier in ui.html).
        if _tier == "luma":
            _valid_durations = [5]   # 2026-10-15: 9 s is not used (hallucination risk); not reached for Luma any more, see _fixed_secs above
        elif _tier == "eco":
            _valid_durations = [6, 8, 10, 12, 14, 16, 18, 20]
        else:  # premium / premium_veo / standard (all Veo-backed)
            _valid_durations = [4, 6, 8]

        if _fixed_secs:
            distribution = evaluate_fixed_durations(
                result["duration_secs"], [_fixed_secs] * n_scenes, result["sync"]
            )
        else:
            distribution = calculate_scene_durations(
                narration_duration_secs=result["duration_secs"],
                scene_count=n_scenes,
                current_durations=current_durations,
                valid_durations=_valid_durations,
            )


        job["narration_text"] = narration_text
        job["narration_path"] = narration_path
        job["narration_duration_secs"] = result["duration_secs"]
        job["narration_sentence_timings"] = result.get("sentence_timings", [])
        job["narration_sync"] = result.get("sync")   # 2026-10-15: per-sentence scene alignment (fixed-length tiers only)
        job["timeline"] = None   # 2026-10-23 (Patch J): new audio -> any anchor-driven timeline calculated for the old audio is void
        job["sentence_pause_ms"] = sentence_pause_ms

        # 2026-07-24: real cost-tracking gap -- this endpoint makes a real,
        # billable ElevenLabs TTS call every time it runs, but never
        # recorded that cost anywhere. A rework that regenerated narration
        # (a real, ongoing cost every time the user tweaks the text) showed
        # no TTS cost at all in the job's cost_actual. Reuses the SAME
        # rework-cost pattern (calculate_rework_cost + format_cost_display)
        # already used for scene reworks and the audio-only-rework feature,
        # rather than a separate, parallel cost calculation.
        # 2026-10-22: the fold-into-cost_actual step now lives in scene_rework
        # (one copy for scene reworks, audio-only reworks and this endpoint).
        _sr.record_rework_cost(
            job,
            [{"duration": 0, "had_voiceover": True, "voiceover_chars": len(narration_text)}],
            job.get("model_tier", "premium"),
            redo_video=False,
        )

        _save_job(job_id)


        return {
            "job_id": job_id,
            "narration_duration_secs": result["duration_secs"],
            "sentence_count": result.get("sentence_count", 0),
            **distribution,
        }
    finally:
        _release_job_lock(job_id)




@app.post("/jobs/{job_id}/narration/apply-durations")
async def apply_narration_durations(job_id: str, new_durations: str = Form(...)):
    """
    Applies the calculated (or user-adjusted) scene durations to the job's
    scenes_config BEFORE video generation — the final confirmation step
    of the "calculate first, generate once" flow.
    """
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    job = JOBS[job_id]


    try:
        durations = json.loads(new_durations)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid durations: {e}")


    scenes_config = job.get("scenes_config", [])
    for i, d in enumerate(durations):
        if i < len(scenes_config):
            scenes_config[i]["duration"] = d
    job["scenes_config"] = scenes_config
    _save_job(job_id)


    return {"job_id": job_id, "scenes_config": scenes_config}




@app.get("/music/tracks")
async def list_music_tracks():
    """2026-12-14 (block 253): the background music tracks the operator (and later a partner) can choose."""
    return {"tracks": _music_tracks()}


async def _write_scene_texts(job: dict) -> int:
    """Writes the on-screen texts of a job's scenes (the ONE caption generator, in the job's language) into scenes_config[i]["caption"];
    returns how many scenes got one. 2026-12-15 (block 264): the texts are the room names (no listing text, no Claude call)."""
    import listing_scraper as scraper
    desc = job.get("source_description") or ""
    cfg = job.get("scenes_config") or []
    cats = sorted({("outdoor" if c.get("category") in ("outdoor_early", "outdoor_late") else c.get("category")) for c in cfg if c.get("category")})
    if not cats:
        return 0
    lang = "en" if str(job.get("language") or "").lower() == "en" else _text_language_of(job.get("voice_id"))
    texts = await asyncio.to_thread(scraper.generate_captions_for_categories, desc, cats, lang, True)
    n = 0
    for c in cfg:
        t = texts.get("outdoor" if c.get("category") in ("outdoor_early", "outdoor_late") else c.get("category"))
        if t:
            c["caption"] = t
            n += 1
    return n


@app.get("/rework-reasons")
async def rework_reasons():
    """2026-12-17 (PREV-4, register 278): the short list of rework reasons the operator picks from (rework_policy.REWORK_REASONS)."""
    return {"reasons": _rwp.REWORK_REASONS}


@app.post("/jobs/{job_id}/presentation")
async def set_job_presentation(job_id: str, voice: bool = Form(True), music: str = Form(""), captions: bool = Form(False),
                               font: str = Form(""), vertical: bool = Form(False)):
    """2026-12-14 (block 253): saves the presentation of a job (voice, music track or none, on-screen texts). It takes effect at the next
    assembly ("Genera video" on a finished video = reassembly, no new clips); saving while the job works is harmless (only the assembly reads it)."""
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    job = JOBS[job_id]
    if job.get("status") == "queued" and not job.get("scenes_config"):   # 2026-12-14 (block 256): the builder would overwrite it
        raise HTTPException(status_code=409, detail="Bozza in preparazione: riprova quando è pronta.")
    m = (music or "").strip()
    if m and m.lower() not in ("none", "auto") and m not in _music_tracks():
        raise HTTPException(status_code=400, detail=f"Brano sconosciuto: {m}")
    if job.get("partner_id") and _caption_font_key(font) not in PARTNER_CAPTION_FONTS:
        # 2026-12-18 (block 287, Opus review): a Relinx video keeps the fonts agreed with Relinx
        raise HTTPException(status_code=400, detail="Carattere non disponibile per i video Relinx: scegli Moderno, Elegante, Anni '20 o Classico")
    if voice and not job.get("narration_path") and job.get("narration_mode") == "none":
        raise HTTPException(status_code=400, detail="Questa bozza è stata creata senza voce: non c'è una narrazione da usare.")
    warning = None
    if captions:
        # 2026-12-15 (block 264, Michele): texts on = the room names are (re)written on every scene with a room (zero cost), so a job with the
        # old texts written from the listing gets the names; a scene without a room (manual upload) keeps the text the operator typed.
        # Block 255 (review): never rewritten while the job works (its scene list may be replaced); texts already there stay on.
        _has_text = lambda: any(str((c or {}).get("caption") or "").strip() for c in (job.get("scenes_config") or []))
        if job.get("status") in ("queued", "running") or _job_lock_status(job_id).get("locked"):
            if not _has_text():
                warning = "Scritte non create: il video è in lavorazione. Riprova quando ha finito."
        else:
            await _write_scene_texts(job)
            if not _has_text():
                warning = "Scritte non create (nessuna scena con una stanza riconosciuta)."
        if warning:
            captions = False
    job["presentation"] = {"voice": bool(voice), "music": (None if not m or m.lower() == "none" else m), "captions": bool(captions),
                           "font": _caption_font_key(font), "vertical": bool(vertical)}   # block 272: vertical = also a 9:16 copy
    _save_job(job_id)
    log.info(f"[Job {job_id}] presentation set: {job['presentation']}")
    return {"job_id": job_id, "presentation": _job_presentation(job), "warning": warning,
            "captions": [str((c or {}).get("caption") or "") for c in (job.get("scenes_config") or [])]}   # block 264: the UI updates its scene cards


@app.post("/jobs/{job_id}/narration/reassemble")
async def reassemble_with_narration(job_id: str, background_tasks: BackgroundTasks):
    """
    Cheap path for when narration text changed but scene durations did
    NOT — no video regeneration needed, just re-run assembly with the
    latest narration audio overlaid. Zero Veo/Luma cost, just re-encoding
    the already-generated clips with new audio.
    """
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    job = JOBS[job_id]


    if not job.get("narration_path") and _job_presentation(job)["voice"]:   # 2026-12-14 (blocks 255, 257): a video without voice is reassembled (music or silent)
        raise HTTPException(status_code=400, detail="No narration generated yet for this job")


    if not _acquire_job_lock(job_id, "reassemble with narration"):
        lock = _job_lock_status(job_id)
        raise HTTPException(status_code=409, detail=f"Job is busy ({lock.get('operation')})")


    job["status"] = "running"
    job["message"] = "Riassemblaggio con nuova narrazione…"
    _save_job(job_id)


    background_tasks.add_task(run_reassemble_only, job_id)
    return {"job_id": job_id, "status": "running"}




async def _rewrite_anchored_narration(job_id: str) -> str | None:
    """2026-12-03 (block 146, Michele): a generated ANCHORED job whose scenes were reordered or whose photo was replaced gets its narration written
    again for the new order of rooms, by THE narration entry (generate_narration_and_derive_scenes: same rules, same 3-block planner, real voice
    timing, new clip speeds). Only an anchored result with one target per scene is accepted (5-7 scenes since 2026-12-04, blocks 164-166). On success narration.mp3, text and timeline are swapped and the cost
    (voice + Claude) is recorded as an audio rework. Returns None on success, else the reason (nothing of the job is changed)."""
    job = JOBS[job_id]
    job_dir = JOBS_DIR / job_id
    import listing_scraper as scraper
    cfg = job.get("scenes_config") or []
    cats = [(sc or {}).get("category") for sc in cfg]
    import scene_timing as _st
    if not _st.block_layouts(len(cats)) or not all(cats):
        return f"categoria delle stanze mancante o numero di scene fuori da {min(_st.BLOCK_LAYOUTS)}-{max(_st.BLOCK_LAYOUTS)} ({cats})"
    if not (job.get("source_description") or "").strip():
        return "testo dell'annuncio non salvato nel job"
    agency_name = None
    if job.get("agency_id"):
        _ag = cost_model.get_agency(job["agency_id"])
        agency_name = (_ag or {}).get("name")
    facts = job.get("scene_facts")
    # 2026-12-03 (review): the SAME inputs as the first narration. Jobs made before narration_inputs was saved: the intake's own rule
    # (Relinx: the property name as address, no price; link: the listing address and price); the category order is then unknown (None).
    ni = job.get("narration_inputs")
    if not isinstance(ni, dict):
        if job.get("source") == "relinx":
            _pn = (job.get("property_name") or "").strip()
            ni = {"address": None if _pn in ("", "Property") else _pn, "price": None, "category_order": None}
        else:
            ni = {"address": job.get("source_address"), "price": job.get("source_price"), "category_order": None}
    before = scraper.get_claude_cost().get("cost_eur", 0.0)
    res = await asyncio.to_thread(
        scraper.generate_narration_and_derive_scenes,
        job.get("source_description"), ni.get("address"), ni.get("price"), job.get("voice_id") or None,
        False, agency_name, ni.get("category_order"), cats, None, facts if isinstance(facts, list) else None,
        any_block_count=True,   # 2026-12-04 (blocks 164-167): a generated video may have 5-7 scenes after a removal / addition
    )
    claude_eur = max(0.0, float(scraper.get_claude_cost().get("cost_eur", 0.0)) - float(before or 0.0))
    tl = (res or {}).get("timeline") or {}
    if not (res or {}).get("ok") or res.get("narration_mode") != "anchored" or tl.get("mode") != "anchored" or len(tl.get("targets") or []) != len(cfg):
        why = (res or {}).get("error") or (res or {}).get("timeline_fallback_reason") or f"risultato non allineato alle {len(cfg)} scene"
        if claude_eur > 0:   # the text attempts were paid even if the result is not used
            _sr.record_rework_cost(job, [{"duration": 0, "had_voiceover": False, "voiceover_chars": 0}], job.get("model_tier", "premium"),
                                   redo_video=False, claude_eur=claude_eur)
            _save_job(job_id)
        return f"narrazione non riscritta: {why}"
    narration_path = str(job_dir / "narration.mp3")
    shutil.copy2(res["audio_path"], narration_path)
    text = res.get("narration_text") or ""
    job.update({"narration_text": text, "narration_path": narration_path, "narration_duration_secs": res.get("speech_duration_secs"),
                "narration_sync": res.get("sync"), "narration_mode": "anchored", "timeline": tl,
                "narration_rejections": res.get("narration_rejections"), "narration_rewritten_at": datetime.utcnow().isoformat()})
    job.pop("narration_stale", None)
    _sr.record_rework_cost(job, [{"duration": 0, "had_voiceover": True, "voiceover_chars": len(text) * max(1, int(res.get("tts_calls_used") or 1))}],
                           job.get("model_tier", "premium"), redo_video=False, claude_eur=claude_eur)
    _save_job(job_id)
    log.info(f"[Job {job_id}] narration rewritten for the new scene order {cats}: targets {tl.get('targets')}, Claude {claude_eur:.4f} EUR")
    return None


async def run_revoice_anchored(job_id: str):
    """2026-11-17 (Michele, job fd52a881): records the narration of an ANCHORED job again from its stored text, aligned to the clips
    (listing_scraper.revoice_blocks = the first generation's planner, no model), swaps narration.mp3 + timeline, then the ONE reassembly.
    Voice cost only. A failure leaves the previous narration and video untouched."""
    job = JOBS[job_id]
    job_dir = JOBS_DIR / job_id
    try:
        if job.get("narration_stale"):
            # 2026-12-03 (block 146): the scenes changed since the text was written: the text is written again (run_reassemble_only does it)
            await run_reassemble_only(job_id)
            return
        import listing_scraper as scraper
        text = job.get("narration_text") or ""
        n = len(job.get("scenes_config", []))
        _sz = (job.get("timeline") or {}).get("block_sizes")   # 2026-12-04: the split the text was written with (5-7 scenes); none = the rule
        _sz = _sz if isinstance(_sz, list) and sum(int(x) for x in _sz) == n else None
        res = await asyncio.to_thread(scraper.revoice_blocks, text, job.get("voice_id") or None, n, _sz)
        if not res.get("ok"):
            raise RuntimeError(res.get("reason") or "revoice failed")
        narration_path = str(job_dir / "narration.mp3")
        shutil.copy2(res["audio_path"], narration_path)
        job["narration_path"] = narration_path
        job["narration_duration_secs"] = res["speech_secs"]
        job["narration_mode"] = "anchored"
        job["timeline"] = res["timeline"]
        _sr.record_rework_cost(job, [{"duration": 0, "had_voiceover": True, "voiceover_chars": len(text)}],
                               job.get("model_tier", "premium"), redo_video=False)
        _save_job(job_id)
        await run_reassemble_only(job_id)
    except Exception as e:
        log.error(f"[Job {job_id}] revoice anchored failed: {e}", exc_info=True)
        job["status"] = "done" if job.get("output_path") else "failed"
        job["message"] = f"Voce non rigenerata ({str(e)[:150]}): resta la versione precedente"
        _save_job(job_id)
    finally:
        _release_job_lock(job_id)


@app.post("/jobs/{job_id}/narration/revoice-anchored")
async def revoice_anchored(job_id: str, background_tasks: BackgroundTasks):
    """Re-records an anchored job's narration aligned to its clips (pronunciation fixes, a voice that ends in the fade-out). See run_revoice_anchored."""
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    job = JOBS[job_id]
    if job.get("status") not in ("done", "failed", "awaiting_approval"):
        raise HTTPException(status_code=400, detail=f"Job must be completed first (current status: {job.get('status')})")
    if job.get("narration_mode") != "anchored":
        raise HTTPException(status_code=400, detail="Only for jobs with an anchored (3-block) narration")
    if not _job_presentation(job)["voice"]:   # 2026-12-14 (block 256): a voice that would not be used is not paid
        raise HTTPException(status_code=400, detail="La voce è spenta per questo video: la nuova registrazione non verrebbe usata.")
    if not (job.get("narration_text") or "").strip():
        raise HTTPException(status_code=400, detail="The job has no narration text")
    if not _acquire_job_lock(job_id, "revoice anchored"):
        lock = _job_lock_status(job_id)
        raise HTTPException(status_code=409, detail=f"Job is busy ({lock.get('operation')})")
    job["status"] = "running"
    job["message"] = "Rigenero la voce allineata ai clip…"
    _save_job(job_id)
    background_tasks.add_task(run_revoice_anchored, job_id)
    return {"job_id": job_id, "status": "running"}


# ── Automated URL-to-video workflow (Phase 1: human-in-the-loop) ──────────────
# Runs the full scrape -> narration -> scene-count -> photo-selection chain
# (listing_scraper.py) and creates a job in "draft" status with everything
# pre-populated — narration text, scenes_config, downloaded+dewatermarked
# images already in place in the job's own directory. Deliberately does NOT
# trigger real video generation automatically — the agent reviews in the UI
# and presses "Generate Video" manually via the EXISTING /start-generation
# endpoint, same as any other draft job. Phase 2 (fully automatic, no
# manual review step) is a later addition, not built yet.

async def _apply_vision_analysis_to_scenes(scenes_config: list, scene_image_paths: list, log_prefix: str = "URL workflow") -> None:
    """
    Runs real per-photo vision analysis (analyse_input) to set each scene's
    space_type/pov_movement from the actual photo, overriding the
    category-based static defaults already on scenes_config. Mutates
    scenes_config in place.

    Extracted 2026-09-30 (backlog item 48/Relinx) from create_job_from_url(),
    where this logic previously lived inline -- the Relinx adapter needs the
    exact same analysis, and duplicating it would reintroduce the kind of
    drift this project's architecture-discipline rule exists to prevent.
    Behavior is unchanged from the original inline version; only the log
    message's prefix is now a parameter instead of a hardcoded string.
    """
    from vision_analysis import analyse_input
    _SPACE_TYPE_NORMALIZE = {
        "large_interior": "large", "medium_interior": "medium", "small_interior": "small",
        "ground_exterior": "outdoor",
    }
    for i, scene in enumerate(scenes_config):
        dest_path = scene_image_paths[i]
        if not dest_path or not dest_path.exists():
            continue
        try:
            analysis = await asyncio.to_thread(analyse_input, str(dest_path))
            raw_space = analysis.get("v7_space_type") or analysis.get("space_type")
            if raw_space:
                scene["space_type"] = _SPACE_TYPE_NORMALIZE.get(raw_space, raw_space)
            raw_movement = analysis.get("suggested_movement") or analysis.get("pov_movement")
            if raw_movement:
                scene["pov_movement"] = raw_movement
            if camera_plan.anchor_enabled() or os.environ.get("PVS_DIRECTOR", "0").strip().lower() in ("1", "true", "yes", "on"):
                # 2026-10-27: camera direction (camera_plan). Same analysis call, stored with the scene so a re-generation or a redo
                # uses the SAME anchor. Nothing is written when the switch is off: job_meta stays exactly as before.
                scene["anchor"] = analysis.get("anchor") or ""
                scene["anchor_side"] = analysis.get("anchor_side") or ""
                scene["depth"] = analysis.get("depth") or ""
        except Exception as e:
            log.warning(f"[{log_prefix}] Vision analysis failed for scene {i}, "
                        f"keeping category-based default: {e}")
    # 2026-11-25 (learning loop phase 4, OFF unless PVS_LEARN_APPLY=1 + PVS_LEARN_APPLY_UNTIL): soft movement constraint from rules that held on unseen jobs
    try:
        import learning_apply
        for _sc in scenes_config:
            learning_apply.on_plan(_sc)
    except Exception:
        pass
    # 2026-10-28 (P3): the facade approach is for the first facade only (one shared rule, both URL and partner paths come through here)
    _demoted = camera_plan.keep_first_facade_approach(scenes_config)
    if _demoted:
        log.info(f"[{log_prefix}] facade approach kept for the first facade only: scenes {_demoted} changed to a minimal move")


# 2026-10-23 (Patch M): draft preparations in progress or failed. NOT jobs: nothing is written under jobs/ and nothing shows
# in the library until the draft is complete (a listing that is unreadable, not accepted or fails leaves no job and no
# folder). GET /jobs/{id} answers from here while the id is not a job yet. Lost at a restart (the page then says so).
INTAKES: dict = {}


async def _prepare_url_draft_work(job_id, url, property_name, agency_id, voice_id, model_tier, premium):
    """Everything that follows the quick checks of POST /jobs/from-url: reading the listing, photo classification, the
    acceptance rule, narration, voice, word timing, photo download, captions, vision analysis. 2026-10-23 (Patch L/M):
    runs in the background (the browser used to wait minutes and give up); run_preparation() turns any failure into
    status prep_failed on the INTAKES ticket. The job is created only at the very end."""
    import listing_scraper as scraper
    scraper.reset_claude_usage()   # reset token counter for THIS job

    # every one of these does real, slow, blocking I/O (web fetches, Claude API calls with images, TTS, fal.ai):
    # wrapped in asyncio.to_thread so the event loop (health check, other pages) stays free.
    extraction = await asyncio.to_thread(scraper.extract_listing, url)
    if not extraction["ok"]:
        raise _jr.PrepError(f"Could not read listing: {extraction['error']}")
    # 2026-10-12 (A+): interiors keep the page labels; unlabeled photos get vision; facade/balcony candidates are verified
    # by vision (same shared function as the Relinx path).
    orientation_summary = await asyncio.to_thread(scraper.check_photo_orientation, extraction["photos"])   # 2026-12-02: portrait out, turned photos turned back, FIRST
    await asyncio.to_thread(scraper.resolve_uncategorized_photos, extraction["photos"])
    classification_summary = await asyncio.to_thread(scraper.finish_photo_classification, extraction["photos"])   # 2026-11-06: facade/balcony check + duplicate pictures, shared by both workflows
    classification_summary["orientation"] = orientation_summary

    # 2026-10-12 (3B): standard-video acceptance rule BEFORE narration/TTS is paid for. Premium is unchanged.
    acceptance = None
    if not premium:
        acceptance = scraper.check_listing_scope(extraction["photos"])
        if not acceptance["ok"]:
            INTAKES[job_id]["code"] = acceptance.get("code")
            INTAKES[job_id]["reason"] = acceptance
            INTAKES[job_id]["refusal_report"] = scraper.refusal_report(extraction["photos"])
            raise _jr.PrepError(acceptance["message"])

    agency_name, _agency = None, None
    if agency_id:
        _agency = cost_model.get_agency(agency_id)
        if _agency:
            agency_name = _agency.get("name")
    # 2026-12-14 (block 254): the agency's presentation (voice / music / texts); the premium video is voice only
    presentation = _draft_presentation(None, _agency)
    if premium and not presentation["voice"]:
        presentation = dict(presentation, voice=True)
    presentation = _resolve_auto_music(presentation, f"{property_name} {extraction.get('description') or ''}", job_id)   # block 266
    scene_category_order = scraper.derive_available_category_order(extraction["photos"])
    property_name_final = property_name.strip() or extraction.get("address") or "Property"
    INTAKES[job_id]["property_name"] = property_name_final

    # 2026-10-22 (Patch B): the standard video is always 6 scenes, so its photos are selected FIRST and the narration
    # is written per scene knowing which room each scene shows. The selection is reused below (no second selection).
    pre_selection, scene_sequence = None, None
    if not premium:
        pre_selection = await asyncio.to_thread(
            scraper.select_photos_for_scene_count, extraction["photos"], scraper.STANDARD_SCENES
        )
        scene_sequence = scraper.standard_scene_sequence(pre_selection)
        # 2026-11-06 (single criterion): the selection above has now thrown away duplicates and poor-quality photos. The acceptance rule is checked
        # again on the photos that are REALLY usable, and the voice is written from the rooms that survived (same function, same definition).
        acceptance_final = scraper.check_listing_acceptance(extraction["photos"])
        if not acceptance_final["ok"]:
            INTAKES[job_id]["code"] = acceptance_final.get("code")
            INTAKES[job_id]["reason"] = acceptance_final
            INTAKES[job_id]["refusal_report"] = scraper.refusal_report(extraction["photos"])
            raise _jr.PrepError(acceptance_final["message"])
        scene_category_order = scraper.derive_available_category_order(extraction["photos"])

    if presentation["voice"]:
        narration = await asyncio.to_thread(
            scraper.generate_narration_and_derive_scenes,
            extraction["description"], extraction["address"], extraction["price"], voice_id or None,
            premium, agency_name, scene_category_order, scene_sequence,
            scraper.standard_scene_photos(pre_selection) if pre_selection is not None else None,
        )
    else:   # 2026-12-14 (block 254): no voice = no narration call (nothing paid), the scenes of the selection
        narration = _no_voice_narration(len(scene_sequence))
    if not narration["ok"]:
        raise _jr.PrepError(f"Narration generation failed: {narration['error']}")

    # 2026-07-24 (backlog item 35): premium uses a dedicated selection
    # function (wider scene-count target, expanded taxonomy including
    # laundry/office/garage, outdoor split across an early + closing
    # slot) -- kept separate rather than branching deeply inside the
    # existing one, since the sequencing logic is genuinely different,
    # not just a wider number range.
    if premium:
        selection = await asyncio.to_thread(
            scraper.select_photos_for_scene_count_premium, extraction["photos"], narration["scene_count"]
        )
    elif pre_selection is not None and narration["scene_count"] == len(scene_sequence or []):   # 6, or 5 with only 5 usable photos (block 170)
        selection = scraper.selection_for_narration(pre_selection, narration["scene_count"])
    else:
        selection = await asyncio.to_thread(
            scraper.select_photos_for_scene_count, extraction["photos"], narration["scene_count"]
        )

    job_dir = JOBS_DIR / job_id          # 2026-10-23 (Patch M): the folder is created here, only once the listing is accepted
    img_dir = job_dir / "images"
    img_dir.mkdir(parents=True, exist_ok=True)

    selection = await asyncio.to_thread(scraper.download_selected_photos, selection, img_dir)
    selection_report = scraper.build_selection_report(extraction["photos"], selection, narration["scene_count"], premium=premium)
    if acceptance is not None:
        selection_report["acceptance"] = acceptance
    selection_report["classification"] = classification_summary
    # BUG FIXED: this check previously only looked at selection["gaps"],
    # computed BEFORE the download attempt. Confirmed real case: a
    # listing's entire photo CDN batch returned 404 during download -
    # the pre-download gaps check passed silently and the job was
    # created reporting "success" with 0 actual scenes.
    total_downloaded = sum(len(photos) for photos in selection["selected"].values())
    if selection["gaps"] or total_downloaded == 0:
        # 2026-10-23 (Patch L/M): the folder is NOT removed any more (nothing under jobs/ is deleted by code); the
        # preparation ticket is marked prep_failed with the same message as before and no job is registered.
        if selection["gaps"]:
            gap_desc = "; ".join(selection["gaps"])
        else:
            n_failed = len(selection.get("download_failures", []))
            gap_desc = f"All {n_failed} selected photo(s) failed to download - source images may be temporarily unavailable"
        # 2026-07-24: explicit product decision -- if premium's full
        # 3-tier fallback still can't fill the sequence, suggest the
        # concrete alternatives (standard format, or manual upload)
        # rather than a bare failure message.
        suggestion = (" This listing may not have enough photos for the premium template -- "
                      "try the standard ~30s format, or upload manually."
                      if premium else " Try again in a moment, or upload manually.")
        raise _jr.PrepError(f"Not enough usable photos for this listing: {gap_desc}.{suggestion}")

    # 2026-07-24: premium's selected dict has outdoor_early/outdoor_late
    # pseudo-category keys (see select_photos_for_scene_count_premium),
    # not real categories -- map back to "outdoor" before requesting
    # captions, which are keyed by real category name.
    if premium:
        selected_categories = list({
            ("outdoor" if cat in ("outdoor_early", "outdoor_late") else cat)
            for cat, photos in selection["selected"].items() if photos
        })
    else:
        selected_categories = [cat for cat, photos in selection["selected"].items() if photos]
    captions = await asyncio.to_thread(
        scraper.generate_captions_for_categories, extraction["description"], selected_categories,
        _text_language_of(voice_id), presentation["captions"]
    )

    # 2026-07-21 unification fix (architecture assessment item 6): this
    # used to bake lead/trail silence directly into the audio via
    # scraper.build_final_audio_track(), and assembly's
    # _overlay_narration_audio() then added its OWN separate lead/trail
    # blank-video padding on top -- confirmed real double-padding on
    # every scraped job. Now stores the bare narration audio, exactly
    # like manual jobs, so the one shared assembly-time function applies
    # padding once, uniformly, for both workflows.
    job_narration_path = None
    if narration["audio_path"]:   # 2026-12-14 (block 254): a draft without voice has no narration file
        job_narration_path = str(job_dir / "narration.mp3")
        shutil.copy2(narration["audio_path"], job_narration_path)

    if premium:
        scenes_config = scraper.build_premium_video_scenes_config(selection, captions,
                                                                    clip_duration_secs=scraper.SCENE_CLIP_SECS)
    else:
        scenes_config = scraper.build_standard_video_scenes_config(selection, captions,
                                                                     clip_duration_secs=scraper.SCENE_CLIP_SECS)
    scenes_config = _ensure_scene_ids(scenes_config)

    # Rename downloaded images to the scene_NNN.ext convention — this is
    # what /jobs/{id}/image/{i} (used by the UI's editJob() to populate the
    # editable form) actually expects, and what /start-generation's fallback
    # lookup also supports. NOT scene_id-based naming, which editJob's
    # image-loading loop has no way to resolve (it fetches by index, not ID).
    scene_image_paths = []
    for i, scene in enumerate(scenes_config):
        src = scene.pop("local_image_path", None)
        dest_path = None
        if src and os.path.exists(src):
            src_path = Path(src)
            dest_path = img_dir / f"scene_{i:03d}{src_path.suffix}"
            shutil.move(src, str(dest_path))
        scene_image_paths.append(dest_path)

    # 2026-07-21 fix: apply the same landscape/portrait format detection
    # and normalization that manually-uploaded jobs get via create_job() --
    # this was a known architecture gap (assessment item 3): scraped jobs
    # never went through _normalize_photo_to_format() at all, meaning a
    # portrait source photo here would still hit the exact distortion
    # issue manual uploads had before that fix was built.
    valid_img_paths = [p for p in scene_image_paths if p and p.exists()]
    if valid_img_paths:
        job_format = _decide_job_format_from_bytes([p.read_bytes() for p in valid_img_paths])
        for p in valid_img_paths:
            p.write_bytes(_normalize_photo_to_format(p.read_bytes(), job_format))
    else:
        job_format = "landscape"

    # 2026-09-30: extracted into _apply_vision_analysis_to_scenes() (backlog
    # item 48/Relinx) -- shared with the new partner adapter instead of
    # duplicating this logic a second time. Behavior unchanged.
    await _apply_vision_analysis_to_scenes(scenes_config, scene_image_paths, log_prefix="URL workflow")

    claude_usage = scraper.get_claude_cost()
    log.info(f"[URL workflow] Claude API: {claude_usage['calls']} calls, "
             f"{claude_usage['input_tokens']} in / {claude_usage['output_tokens']} out tokens, "
             f"EUR {claude_usage['cost_eur']}")

    # 2026-07-22 (backlog item 39): same Property-linking treatment as
    # create_job() -- single shared data model, reusing property_name_final
    # (already computed above) rather than a separate field.
    _prop = cost_model.create_property(property_name_final, agency_id=agency_id)

    # Cost estimate — was missing entirely before this fix, which is why
    # the UI's cost box disappeared for jobs created this way. Matches the
    # same computation every manually-created job already gets.
    from cost_tracker import estimate_job_cost, format_cost_display
    rolling_jobs = _get_rolling_monthly_job_count()
    cost_estimate = estimate_job_cost(
        scenes_config, do_upscale=default_upscale_images(), do_video_upscale=True, do_vision_qc=True,
        model_tier=model_tier, actual_monthly_jobs=rolling_jobs,
        claude_cost_eur=claude_usage.get("cost_eur", 0.0),
        narration_chars=len(narration["narration_text"]),
    )

    JOBS[job_id] = {
        "status": "draft",
        "progress": 0,
        "output_format": job_format,
        "message": "Creato automaticamente da URL — rivedi e premi Genera Video",
        "scenes": [],
        "scenes_config": scenes_config,
        "output_path": None,
        "created_at": datetime.utcnow().isoformat(),
        "property_name": property_name_final,
        "agency_id": agency_id,
        "is_premium": premium,   # 2026-07-24 (backlog item 35): premium ~1-min template flag, for classification/reporting
        "property_id": _prop["property_id"],
        "total_scenes": len(scenes_config),
        "transition_style": "fade",
        "enable_vision_qc": True,
        "do_video_upscale": True,
        "model_tier": model_tier,
        "lighting": "bright_natural",
        "intensity": DEFAULT_INTENSITY,
        "voice_id": voice_id,
        "enhance_images": True,
        "upscale_images": default_upscale_images(),
        "cost_estimate": format_cost_display(cost_estimate),
        "cost_actual": None,
        "claude_usage": claude_usage,
        "reworks": [],
        "qc_results": [],
        "awaiting_scenes": [],
        "narration_text": narration["narration_text"],
        "narration_path": job_narration_path,
        "presentation": presentation,   # 2026-12-14 (block 254): voice / music / texts of this video
        "narration_duration_secs": narration["speech_duration_secs"],   # 2026-10-15: was the VIDEO length, mislabelled
        "narration_sync": narration.get("sync"),
        "narration_mode": narration.get("narration_mode"),   # 2026-10-22 (Patch B): per_scene | single_text
        "narration_inputs": {"address": extraction["address"], "price": extraction["price"], "category_order": scene_category_order},   # 2026-12-03 (block 147): a rewrite after a reorder uses the SAME inputs
        "narration_script_fallback": narration.get("script_fallback_reason"), "narration_rejections": narration.get("narration_rejections"),   # 2026-11-25 (learning loop phase 2)
        "scene_facts": narration.get("scene_facts"),   # 2026-10-28: what the photos plainly showed, for review
        "scene_facts_error": narration.get("scene_facts_error"),
        "timeline": narration.get("timeline"),   # 2026-10-23 (Patch J): anchor-driven timeline (None = classic 5 s clips)
        "timeline_fallback": narration.get("timeline_fallback_reason"),
        "source_url": url,
        "source_price": extraction.get("price"),
        "source_address": extraction.get("address"),
        "source_description": extraction.get("description"),   # 2026-10-12: original listing text, kept for audits
        "selection_report": selection_report,
    }
    _save_job(job_id)
    INTAKES[job_id]["status"] = "draft"      # the ticket is done; GET /jobs/{id} now answers from JOBS


@app.post("/jobs/from-url")
async def create_job_from_url(
    request: Request,
    background_tasks: BackgroundTasks,
    property_name: str = Form(""),
    voice_id: str = Form(""),
    model_tier: str = Form("luma"),
    url: str = Form(...),
    agency_id: str = Form(None),   # 2026-07-22: client this job belongs to (backlog item 39), optional
    premium: bool = Form(False),   # 2026-07-24: premium ~1-min template (backlog item 35), URL-scrape only, manual per-job toggle
):
    client_ip = request.client.host if request.client else "unknown"
    if not _check_rate_limit(client_ip):
        raise HTTPException(status_code=429,
                             detail="Too many requests. Maximum 5 jobs per hour. Please wait before submitting again.")

    _raise_if_generation_paused()

    # 2026-10-23 (Patch M): the request only registers a preparation ticket and answers at once; reading the listing (about
    # 3 minutes on a real listing: the browser gave up) and everything after it run in the background. No job, no folder
    # and no library entry exist until the draft is complete; a rejected or failed listing leaves nothing behind.
    job_id = str(uuid.uuid4())[:8]
    INTAKES[job_id] = {
        "status": "preparing",
        "message": "Preparazione della bozza in corso (lettura annuncio, narrazione, voce, foto)...",
        "property_name": property_name.strip(),
        "source_url": url,
        "created_at": datetime.utcnow().isoformat(),
        "is_intake": True,
    }
    background_tasks.add_task(_prepare_url_draft, job_id, url, property_name, agency_id, voice_id, model_tier, premium)
    return {"job_id": job_id, "status": "preparing"}


async def _prepare_url_draft(job_id, url, property_name, agency_id, voice_id, model_tier, premium):
    await _jr.run_preparation(
        job_id, INTAKES, lambda _jid: None,     # tickets live in memory only: nothing to save
        lambda: _prepare_url_draft_work(job_id, url, property_name, agency_id, voice_id, model_tier, premium),
        log=log)


# ── Job status & download ──────────────────────────────────────────────────────


# -- Partner API: CRM integration (backlog item 48, Relinx) -----------------
# Thin adapter over the SAME job-creation building blocks create_job_from_url()
# already uses -- narration, photo selection, captions, scene building, vision
# analysis -- rather than a new parallel pipeline (architecture-discipline
# rule, item 38). Only the photo SOURCE differs: structured partner data
# instead of scraping a listing page.
#
# External status vocabulary agreed with Relinx (2026-09-30): queued,
# processing, in_review, completed, failed -- distinct from our internal
# job statuses. Mapping used here and to be reused by the future
# GET /v1/videos/{id} and webhook: internal "draft" and "awaiting_approval"
# both map to external "in_review" (human review is happening either way,
# Relinx doesn't need to know which phase); "queued"/"running" -> "processing";
# "done" -> "completed"; "failed" -> "failed".

class RelinxPhoto(BaseModel):
    url: str
    category: str = "uncategorized"
    order: int = 0
    label: str = None        # 2026-11-16: the caption the agency picked in Relinx; field name not confirmed by Relinx yet, so the usual names are all read
    caption: str = None
    didascalia: str = None
    name: str = None

class RelinxVideoRequest(BaseModel):
    external_ref: str
    agency_name: str
    agency_external_id: str = None
    property_name: str = "Property"
    description: str
    features: list = []
    photos: list[RelinxPhoto]
    voice_id: str = ""
    output_format: str = None
    callback_url: str
    listing_url: str | None = None     # 2026-11-06 (optional): the original listing page, shown on the operator page to compare input and output
    language: str | None = None        # 2026-11-16 (optional): language of the messages to the agency; unknown or missing = "it" (partner_messages)
    agency_logo_url: str | None = None  # 2026-11-17 (optional): the agency logo; downloaded and stored as the agency logo (agency_logo.py)
    presentation: dict | None = None    # 2026-12-14 (block 254, optional): {voice, music, captions}; missing = the agency default, else today's video


def _map_internal_status_to_partner_status(internal_status: str, released: bool = False) -> str:
    """
    Backlog item 48: maps our internal job status vocabulary onto the
    5-state external vocabulary agreed with Relinx (queued/processing/
    in_review/completed/failed). Both "draft" (pre-generation human
    review) and "awaiting_approval" (post-generation QC review) surface
    as "in_review" -- the partner doesn't need to know which phase.
    """
    mapping = {
        "draft": "in_review",
        "awaiting_approval": "in_review",
        "queued": "processing",
        "running": "processing",
        "done": "completed",
        "failed": "failed",
    }
    if internal_status == "done":
        return "completed" if released else "in_review"
    return mapping.get(internal_status, "processing")


# 2026-10-29: the partner used to get only "failed". failure_code is machine-readable, failure_message is a sentence safe to show
# the agency (never an exception text). Set where the job fails (failure_code + failure_public_message on the job); a job that
# failed anywhere else (assembly, orphan recovery after a restart) gets the generic pair. ONE place builds the response fields,
# used by GET /v1/videos/{id}, GET /v1/videos?external_ref= and the "failed" webhook.
PARTNER_FAILURE_GENERIC = ("generation_failed", partner_messages.MESSAGES["it"]["generation_failed"])   # kept for old references


def _partner_failure_fields(job: dict) -> dict:
    """2026-11-16: three public codes only (partner_messages.public_failure); the detailed internal code stays on the job."""
    if job.get("status") != "failed":
        return {}
    return partner_messages.public_failure(job)


def _has_delivered_copy(job: dict) -> bool:
    """2026-12-03 (register block 149, Michele): a partner video already delivered keeps a copy (delivered.mp4) that the partner sees and
    downloads until a NEW version is released, whatever the job does meanwhile (rework, reassembly, a failure)."""
    p = (job or {}).get("delivered_path")
    return bool(p) and Path(p).is_file()


def _deliver_copy(job_id: str, job: dict) -> bool:
    """Copies the current final video to the job's delivered copy (atomic). Partner jobs only. True when the copy is in place.
    2026-12-15 (block 261, Relinx agreed): each delivered version is KEPT in its own file delivered_v{N}.mp4 (N = delivered_count after the
    copy = the `version` the partner sees), listed in job["delivered_files"] {"N": path}, so ?v=N serves exactly version N. A copy made before
    this change (delivered.mp4) is recorded under its own version the first time a new one is made."""
    if job.get("source") != "relinx":
        return False
    out = job.get("output_path")
    if not out or not Path(out).is_file():
        return False
    files = dict(job.get("delivered_files") or {})
    prev = int(job.get("delivered_count") or 0)
    if prev and _has_delivered_copy(job) and str(prev) not in files:
        files[str(prev)] = job["delivered_path"]
    version = prev + 1
    dest = JOBS_DIR / job_id / f"delivered_v{version}.mp4"
    tmp = JOBS_DIR / job_id / "delivered.tmp.mp4"
    try:
        shutil.copy2(out, tmp)   # copy2 keeps the modification time: _sync_delivery_state compares it with the final video's
        os.replace(tmp, dest)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    files[str(version)] = str(dest)
    job["delivered_files"] = files
    job["delivered_path"] = str(dest)
    job["delivered_at"] = datetime.utcnow().isoformat()
    job["delivered_count"] = version
    return True


def _partner_download_url(download_id: str, job: dict) -> str:
    """The partner link. 2026-12-15 (block 261): with a delivered copy it carries the version (?v=N), so each version has its own link."""
    url = f"https://api.propertyvideostudioai.com/v1/videos/{download_id}/download"
    if _has_delivered_copy(job):
        url += f"?v={max(1, int(job.get('delivered_count') or 0))}"
    return url


def _sync_delivery_state(job_id: str, job: dict) -> bool:
    """2026-12-03 (review of block 149): the ONE rule that keeps a released partner job consistent with its delivered copy. Released before
    copies existed -> the copy is made now (delivered_at = its release time). Released, but the final video differs from the delivered copy
    (a reassembly, or one ended by a crash or an error after writing the file) -> not released any more: the new version waits for a release.
    Returns True when the job changed (the caller saves)."""
    if job.get("source") != "relinx" or not job.get("released"):
        return False
    if not _has_delivered_copy(job):
        if _deliver_copy(job_id, job):
            job["delivered_at"] = job.get("released_at") or job["delivered_at"]
            return True
        return False
    try:
        differs = Path(job["output_path"]).stat().st_mtime != Path(job["delivered_path"]).stat().st_mtime
    except Exception:
        differs = False
    if differs:
        job["released"] = False
        _RELEASE_NOTIFIED.discard(job_id)   # manual release mode: the operator is told again that this NEW version is ready
        return True
    return False


def _partner_view_status(job: dict) -> str:
    """The ONE partner-facing status: a delivered copy means "completed" (the partner keeps its video while a new version is being made)."""
    if _has_delivered_copy(job) or job.get("video_expired_at"):   # block 267: an expired video stays "completed"
        return "completed"
    if job.get("status") == "queued" and job.get("pronunciation_hold"):
        return "queued"   # 2026-12-15 (block 266): waiting for the agency's pronunciation (agreed state "queued", Michele)
    return _map_internal_status_to_partner_status(job.get("status"), job.get("released", False))


def _partner_status_payload(public_id: str, job: dict, download_id: str) -> dict:
    """Body of the partner status responses (by id and by external_ref)."""
    released = job.get("released", False)
    result = {
        "id": public_id,
        "external_ref": job.get("external_ref"),
        "status": _partner_view_status(job),
    }
    if job.get("video_expired_at"):   # 2026-12-15 (block 267): removed 30 days after the last delivery: completed, no link, the expiry said
        result.update(_partner_expiry_fields(job))
        return result
    if _has_delivered_copy(job):
        result["video_url"] = _partner_download_url(download_id, job)
        result["version"] = max(1, int(job.get("delivered_count") or 0))   # 2026-12-15 (block 261)
        result.update(_partner_expiry_fields(job))   # 2026-12-15 (block 267): until when the link works
        return result   # 2026-12-03: what was delivered stays valid; no failure fields from a later rework
    if job.get("status") == "done" and released:
        result["video_url"] = f"https://api.propertyvideostudioai.com/v1/videos/{download_id}/download"
    result.update(_partner_hold_fields(job))
    result.update(_partner_failure_fields(job))
    return result


def _partner_hold_fields(job: dict) -> dict:
    """2026-12-15 (block 266, Michele): a video waiting for the agency's pronunciation: why, until when, and a sentence for the user."""
    hold = job.get("pronunciation_hold") if job.get("status") == "queued" else None
    if not hold:
        return {}
    import agency_pronunciation as _ap
    exp = hold.get("expires_at")
    try:   # 2026-12-22 (register 311, Michele "1c"): whole seconds, like the video-link expires_at (the stored value is unchanged)
        exp = datetime.fromisoformat(exp).isoformat(timespec="seconds")
    except Exception:
        pass
    return {"reason": "waiting_agency_pronunciation", "expires_at": exp,
            "message": _ap.hold_message(partner_messages.normalize_language(job.get("language")), hold.get("expires_at"))}


def _partner_expiry_fields(job: dict) -> dict:
    """2026-12-15 (block 267, Michele): until when the delivered video can be downloaded, and a sentence for the user (or that it expired)."""
    import retention_policy as _rp
    exp = _rp.partner_video_expires_at(job)
    if not exp:
        return {}
    expired = bool(job.get("video_expired_at"))
    return {"expires_at": exp.isoformat(timespec="seconds"), "message": partner_messages.expiry_message(job.get("language"), exp, expired)}


# 2026-10-30: the partner limit "videos per agency per rolling 24h" was the number 2 written in the endpoint. It is now ONE setting
# (PVS_PARTNER_AGENCY_LIMIT_24H in .env, default 2 = the value agreed with Relinx). Raised for the GIAL pilot, to be put back at launch;
# it is to become a dashboard parameter (backlog: autonomous queue + dashboard). A missing, non-numeric or < 1 value gives the default.
PARTNER_AGENCY_LIMIT_24H_DEFAULT = 2


def partner_agency_limit_24h() -> int:
    try:
        v = int(os.getenv("PVS_PARTNER_AGENCY_LIMIT_24H", "").strip())
    except ValueError:
        return PARTNER_AGENCY_LIMIT_24H_DEFAULT
    return v if v >= 1 else PARTNER_AGENCY_LIMIT_24H_DEFAULT


@app.post("/v1/videos")
async def create_video_from_partner(
    payload: RelinxVideoRequest,
    background_tasks: BackgroundTasks,
    request: Request,
    partner: dict = Depends(get_current_partner),
):
    """
    Receives a video request from a CRM partner (Relinx), builds a job
    exactly like create_job_from_url() does for a scraped listing, and
    stops in "draft" status for human review -- generation is NOT started
    here. Same workflow as every other job: reviewed and started manually
    via /jobs/{id}/start-generation. Never auto-releases.

    2026-10-02 (backlog item 48, URGENT): the actual job-building work
    (narration generation, photo resolution/download, caption writing,
    vision analysis) used to run synchronously inside this request and
    could take well over Relinx's client timeout for a real listing --
    confirmed live during their first integration test: nginx logged
    their requests closing with 499 (client gave up) while our own
    pipeline kept running in the background and actually succeeded a few
    seconds later (job cc2aead8 completed fine, alert email sent, nothing
    lost). This endpoint now does only the fast, synchronous checks
    (agency resolution, rate limit) and returns immediately with
    status="queued"; the rest of the work happens in
    _build_relinx_job_in_background(), exactly like every other job's
    generation pipeline already runs as a background task elsewhere in
    this file.
    """
    # 2026-10-02 (URGENT, found live): Relinx's client retried this
    # request multiple times while our old synchronous endpoint was
    # still timing out (see the async-background fix above) -- each
    # retry created its own separate job for the identical external_ref,
    # since nothing checked for an existing one first. Idempotency check:
    # if a non-failed job already exists for this partner+external_ref,
    # return it instead of creating a duplicate. A previously FAILED
    # attempt is allowed to retry fresh (e.g. after a real photo-download
    # failure gets fixed on Relinx's side).
    existing_id, existing = next(
        ((jid, j) for jid, j in JOBS.items()
         if j.get("partner_id") == partner["partner_id"]
         and j.get("external_ref") == payload.external_ref
         and (j.get("status") != "failed" or _has_delivered_copy(j))),   # 2026-12-03: a delivered video stays THE answer for its external_ref
        (None, None),
    )
    if existing:
        return {"id": existing_id, "status": _partner_view_status(existing), **_partner_hold_fields(existing),
                **({} if _has_delivered_copy(existing) else _partner_failure_fields(existing))}

    # 2026-12-14 (block 254): the optional presentation is checked before anything is created (a wrong value = 422, nothing stored)
    if payload.presentation is not None:
        _bad = _partner_presentation_error(payload.presentation)
        if _bad:
            raise HTTPException(status_code=422, detail=_bad)

    # 2026-10-01 (backlog item 48): prefer the partner's own external
    # agency id when given -- name-only matching risks merging two real,
    # different agencies that happen to share a name. Falls back to
    # name-only matching (today's behavior) if Relinx doesn't send one.
    if payload.agency_external_id:
        agency = cost_model.create_agency_for_partner(
            payload.agency_name, partner["partner_id"], payload.agency_external_id
        )
    else:
        agency = cost_model.create_agency(payload.agency_name, partner_flow=True)   # 2026-11-19: same new-agency workflow as the external-id branch

    # 2026-10-01 (backlog item 48): rate limit -- max 2 videos per agency
    # per rolling 24h, agreed with Relinx. Counts only jobs with
    # source=="relinx" for this agency -- manual/scraper jobs an operator
    # might separately create for the same agency don't count against it.
    now = datetime.utcnow()
    cutoff = now - timedelta(hours=24)
    recent_relinx_jobs = sorted(
        (j for j in JOBS.values()
         if j.get("agency_id") == agency["agency_id"]
         and j.get("source") == "relinx"
         and j.get("created_at")
         and datetime.fromisoformat(j["created_at"]) > cutoff),
        key=lambda j: j["created_at"],
    )
    _limit = partner_agency_limit_24h()
    if len(recent_relinx_jobs) >= _limit:
        oldest = datetime.fromisoformat(recent_relinx_jobs[0]["created_at"])
        retry_after_secs = max(1, int((oldest + timedelta(hours=24) - now).total_seconds()))
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded: max {_limit} videos per agency per 24h (agency: {payload.agency_name})",
            headers={"Retry-After": str(retry_after_secs)},
        )

    try:   # 2026-11-12: keep the request as received (also fields the model does not know); a failure here must never stop the job
        _raw_payload = partner_api.received_payload_for_job(await request.json())
    except Exception as _e:
        _raw_payload = None
        log.warning(f"partner_payload not stored: {_e}")   # 2026-12-15: was logger (undefined), found by test_agency_setup

    job_id = str(uuid.uuid4())[:8]
    JOBS[job_id] = {
        "status": "queued",
        "progress": 0,
        "message": f"Ricevuto da Relinx (external_ref={payload.external_ref}) -- elaborazione in corso",
        "scenes": [],
        "scenes_config": [],
        "output_path": None,
        "created_at": datetime.utcnow().isoformat(),
        "property_name": payload.property_name,
        "agency_id": agency["agency_id"],
        "cost_actual": None,
        "reworks": [],
        "qc_results": [],
        "awaiting_scenes": [],
        "source": "relinx",
        "partner_id": partner["partner_id"],
        "external_ref": payload.external_ref,
        "language": partner_messages.normalize_language(payload.language),
        "callback_url": payload.callback_url,
        "listing_url": payload.listing_url,
        "partner_payload": _raw_payload,
    }
    _save_job(job_id)

    # 2026-11-20 (decided with Michele): the same listing sent again with a DIFFERENT external_ref is created as usual and the operator is told.
    # 2026-12-10 (Michele): it is no longer STARTED by itself: auto_start.decide holds a draft with possible_duplicate_of until the operator starts it.
    # The same external_ref is answered by the idempotency check above. Never blocks the request, never raises, never changes the job's status.
    try:
        _dups = partner_duplicates.find_possible_duplicates(job_id, JOBS)
        if _dups:
            JOBS[job_id]["possible_duplicate_of"] = _dups
            _save_job(job_id)
            background_tasks.add_task(_notify_operator, job_id, "Possible duplicate", subject=f"Possibile doppione da Relinx: {payload.property_name}",
                                      body_html=partner_duplicates.alert_html(job_id, JOBS[job_id], _dups),
                                      push_message=f"Possibile doppione ({_dups[0]['reason']}): job {job_id[:8]} e {_dups[0]['job_id'][:8]}", priority="high", tags=["warning"])
    except Exception as e:
        log.warning(f"[Job {job_id}] duplicate check failed (non-fatal): {e}")
        # 2026-12-10 (Opus review of block 225): a check that fails must not let a possible duplicate spend: held like a duplicate, operator told
        try:
            JOBS[job_id]["possible_duplicate_of"] = [{"job_id": "?", "external_ref": None, "status": None, "reason": "controllo doppioni non riuscito"}]
            _save_job(job_id)
            background_tasks.add_task(_notify_operator, job_id, "Possible duplicate", subject=f"Controllo doppioni non riuscito: {payload.property_name}",
                                      body_html=f"<p>Il controllo doppioni non e' riuscito per il job {job_id} ({payload.property_name}). Per prudenza il video NON parte da solo: "
                                                "controlla e avvialo dalla dashboard (Genera Video).</p>",
                                      push_message=f"Controllo doppioni non riuscito: job {job_id[:8]} in attesa", priority="high", tags=["warning"])
        except Exception as e2:
            log.warning(f"[Job {job_id}] could not hold the job after the failed duplicate check: {e2}")

    # 2026-12-15 (block 266, Michele): a NARRATED video of an agency whose pronunciation is not confirmed waits (nothing built, nothing spent)
    # until the agency confirms it (partner PUT profile or the operator), at most HOLD_DAYS days. A request stored cut cannot be rebuilt: built now.
    import agency_pronunciation as _ap
    if _ap.needs_validation(agency) and _draft_presentation(payload.presentation, agency)["voice"]:
        JOBS[job_id]["pronunciation_hold"] = _ap.new_hold(datetime.utcnow())
        JOBS[job_id]["held_request"] = payload.model_dump(mode="json", exclude_unset=True)   # review: the CHECKED request, so a request stored cut is held (and restarted) too
        JOBS[job_id]["message"] = "In attesa della conferma della pronuncia dell'agenzia (non parte prima)."
        _save_job(job_id)
        background_tasks.add_task(_notify_new_agency_setup, agency["agency_id"], job_id)   # review: the operator is told (once per new agency)
        log.info(f"[Job {job_id}] held: agency {agency['agency_id']} pronunciation not confirmed (until {JOBS[job_id]['pronunciation_hold']['expires_at']})")
        return {"id": job_id, "status": "queued", **_partner_hold_fields(JOBS[job_id])}

    background_tasks.add_task(_build_relinx_job_in_background, job_id, payload, agency)

    return {"id": job_id, "status": _map_internal_status_to_partner_status("queued")}


_HOLD_TASKS = set()   # strong references to the builders started by a confirmation (a task nobody holds can be collected)


def _start_pronunciation_holds(agency_id: str) -> list:
    """2026-12-15 (block 266): the agency confirmed its pronunciation: its held videos start now, with the SAME builder as a new request,
    from the request stored on the job. Returns the job ids started."""
    agency = cost_model.get_agency(agency_id)
    started = []
    for jid, j in list(JOBS.items()):
        if j.get("agency_id") != agency_id or j.get("status") != "queued" or not j.get("pronunciation_hold"):
            continue
        try:
            payload = RelinxVideoRequest(**(j.get("held_request") or j["partner_payload"]))
        except Exception as e:
            log.error(f"[Job {jid}] held request cannot be read ({type(e).__name__}): left held")
            continue
        j.pop("pronunciation_hold", None)
        j.pop("held_request", None)
        j["hold_released_at"] = datetime.utcnow().isoformat()   # review: the spending cap counts it from now (auto_start.spent_24h)
        j["message"] = "Pronuncia confermata: elaborazione in corso"
        _save_job(jid)
        task = asyncio.create_task(_build_relinx_job_in_background(jid, payload, agency))
        _HOLD_TASKS.add(task)
        task.add_done_callback(_HOLD_TASKS.discard)
        started.append(jid)
    if started:
        log.info(f"[Agency {agency_id}] pronunciation confirmed: held jobs started {started}")
    return started


async def _expire_pronunciation_holds():
    """2026-12-15 (block 266): a held video whose deadline passed fails (public code pronunciation_not_confirmed) and the partner is told."""
    import agency_pronunciation as _ap
    now = datetime.utcnow()
    for jid, j in list(JOBS.items()):
        if j.get("status") == "queued" and _ap.hold_expired(j.get("pronunciation_hold"), now):
            j.pop("pronunciation_hold", None)
            j["status"] = "failed"
            j["failure_code"] = "pronunciation_not_confirmed"
            j["message"] = f"Annullato: pronuncia dell'agenzia non confermata entro {_ap.HOLD_DAYS} giorni."
            _save_job(jid)
            log.info(f"[Job {jid}] hold expired: failed (pronunciation_not_confirmed)")
            await _send_partner_webhook(jid, "failed")


async def _build_relinx_job_in_background(job_id: str, payload: RelinxVideoRequest, agency: dict):
    """
    Background counterpart of create_video_from_partner() (2026-10-02,
    backlog item 48) -- does all the slow work (narration generation,
    photo resolution/download, captions, vision QC) that used to block
    the HTTP response. On any failure, marks the job 'failed' with a
    clear message instead of raising, since there's no HTTP response
    left to raise into.
    """
    import listing_scraper as scraper
    try:
        scraper.reset_claude_usage()
        _lang = partner_messages.normalize_language(payload.language)   # 2026-12-11 (block 245): "en" = English narration and voice; anything else Italian as before
        import voice_generation as _vg_l
        _voice = payload.voice_id or None
        if _lang == "en" and _vg_l.text_language(_voice) != "en":   # review of block 245: an English request never gets an Italian (or other) voice
            _voice = _vg_l.voice_for_language("en")
        presentation = _draft_presentation(payload.presentation, agency)   # 2026-12-14 (block 254): the request's choice, else the agency default
        presentation = _resolve_auto_music(presentation, f"{payload.property_name} {payload.description}", job_id)   # block 266: by property type
        description_full, agency_text_removed = scraper.strip_agency_text(payload.description, _lang)   # 2026-11-16: the agency's own presentation is never narrated
        if agency_text_removed:
            log.info(f"[Job {job_id}] agency presentation dropped from the description ({len(agency_text_removed)} sentences)")
        if payload.features:
            description_full += ("\n\nFeatures: " if _lang == "en" else "\n\nCaratteristiche: ") + ", ".join(payload.features)

        photos_for_selection = []
        for p in payload.photos:
            cat, label_text, kind = scraper.partner_photo_category(p.category, p.label, p.caption, p.didascalia, p.name)   # 2026-11-16: one table for every spelling
            item = {"url": p.url, "category": "uncategorized" if cat == "floorplan" else cat, "reject_overlay": True}     # 2026-11-17: watermark / logo photos are out in a partner job
            if label_text:
                item["label_it"] = label_text          # the agency's own wording, shown in the photo audit; also the "caption" the checks respect
            if cat == "floorplan":
                item["category_source"] = "partner_floorplan"
            photos_for_selection.append(item)
        orientation_summary = await asyncio.to_thread(scraper.check_photo_orientation, photos_for_selection)   # 2026-12-02: portrait out, turned photos turned back, FIRST
        photos_for_selection = await asyncio.to_thread(scraper.resolve_uncategorized_photos, photos_for_selection)
        classification_summary = await asyncio.to_thread(scraper.finish_photo_classification, photos_for_selection)   # 2026-11-06: shared with the URL workflow
        classification_summary["orientation"] = orientation_summary

        # 2026-10-12 (3B): standard-video acceptance rule BEFORE narration/TTS is paid for.
        acceptance = scraper.check_listing_scope(photos_for_selection)
        if not acceptance["ok"]:
            JOBS[job_id].update({"status": "failed", "message": acceptance["message"],
                                 "failure_code": acceptance["code"], "failure_reason": acceptance,
                                 "failure_public_message": acceptance["message"],
                                 'selection_report': scraper.refusal_report(photos_for_selection)})
            _save_job(job_id)
            await _send_partner_webhook(job_id, "failed")
            await _notify_operator(job_id, "Relinx job failed",
                subject=f"Job Relinx rifiutato: {payload.property_name}",
                body_html=f"<p><b>{payload.property_name}</b> - {acceptance['message']}</p>"
                          f"<p>Job ID: {job_id}, external_ref: {payload.external_ref}</p>",
                push_message=f"{payload.property_name} - rifiutato ({scraper.acceptance_short_reason(acceptance)})", tags=["x"])
            return

        scene_category_order = scraper.derive_available_category_order(photos_for_selection)

        # 2026-10-22 (Patch B): same as the URL workflow -- standard photos are selected first (6 scenes), the
        # narration is written per scene for the rooms those scenes show, and the selection is reused below.
        pre_selection = await asyncio.to_thread(
            scraper.select_photos_for_scene_count, photos_for_selection, scraper.STANDARD_SCENES
        )
        scene_sequence = scraper.standard_scene_sequence(pre_selection)

        # 2026-11-06 (single criterion): acceptance checked again on the photos that survived duplicates and the quality filter; voice from the survivors.
        acceptance_final = scraper.check_listing_acceptance(photos_for_selection)
        if not acceptance_final["ok"]:
            JOBS[job_id].update({"status": "failed", "message": acceptance_final["message"],
                                 "failure_code": acceptance_final["code"], "failure_reason": acceptance_final,
                                 "failure_public_message": acceptance_final["message"],
                                 'selection_report': scraper.refusal_report(photos_for_selection)})
            _save_job(job_id)
            await _send_partner_webhook(job_id, "failed")
            await _notify_operator(job_id, "Relinx job failed",
                subject=f"Job Relinx rifiutato: {payload.property_name}",
                body_html=f"<p><b>{payload.property_name}</b> - {acceptance_final['message']}</p>"
                          f"<p>Job ID: {job_id}, external_ref: {payload.external_ref}</p>",
                push_message=f"{payload.property_name} - rifiutato ({scraper.acceptance_short_reason(acceptance_final)})", tags=["x"])
            return
        scene_category_order = scraper.derive_available_category_order(photos_for_selection)

        if presentation["voice"]:
            narration = await asyncio.to_thread(
                scraper.generate_narration_and_derive_scenes,
                description_full, (None if (payload.property_name or "").strip() in ("", "Property") else payload.property_name.strip()), None, _voice, False,
                agency.get("name"), scene_category_order, scene_sequence,
                scraper.standard_scene_photos(pre_selection),
            )
        else:   # 2026-12-14 (block 254): no voice = no narration call (nothing paid), the scenes of the selection
            narration = _no_voice_narration(len(scene_sequence or []))
        if not narration["ok"]:
            JOBS[job_id].update({"status": "failed", "message": f"Narration generation failed: {narration['error']}",
                                 "failure_code": "narration_failed",
                                 "failure_public_message": "The narration for this listing could not be generated."})
            _save_job(job_id)
            await _send_partner_webhook(job_id, "failed")
            await _notify_operator(job_id, "Relinx job failed",
                subject=f"Job Relinx fallito: {payload.property_name}",
                body_html=f"<p><b>{payload.property_name}</b> - narrazione fallita: {narration['error']}</p>"
                          f"<p>Job ID: {job_id}, external_ref: {payload.external_ref}</p>",
                push_message=f"{payload.property_name} - fallito (narrazione)", tags=["x"])
            return

        if narration["scene_count"] == len(scene_sequence or []):   # 6, or 5 with only 5 usable photos (block 170)
            selection = scraper.selection_for_narration(pre_selection, narration["scene_count"])
        else:
            selection = scraper.select_photos_for_scene_count(photos_for_selection, narration["scene_count"])

        job_dir = JOBS_DIR / job_id
        img_dir = job_dir / "images"
        img_dir.mkdir(parents=True, exist_ok=True)

        selection = await asyncio.to_thread(scraper.download_selected_photos, selection, img_dir)
        selection_report = scraper.build_selection_report(photos_for_selection, selection, narration["scene_count"])
        selection_report["acceptance"] = acceptance
        selection_report["classification"] = classification_summary
        total_downloaded = sum(len(ps) for ps in selection["selected"].values())
        if selection["gaps"] or total_downloaded == 0:
            shutil.rmtree(str(img_dir), ignore_errors=True)   # 2026-12-10 (block 199): only the photos just downloaded; a rebuilt draft keeps its old files
            if selection["gaps"]:
                gap_desc = "; ".join(selection["gaps"])
            else:
                n_failed = len(selection.get("download_failures", []))
                gap_desc = f"All {n_failed} selected photo(s) failed to download"
            JOBS[job_id].update({"status": "failed", "message": f"Not enough usable photos for this listing: {gap_desc}",
                                 "failure_code": ("insufficient_photo_quality" if scraper.QUALITY_GAP_MARKER in gap_desc
                                                  else "insufficient_photos"),
                                 "failure_public_message": f"Not enough usable photos for this listing: {gap_desc}"})
            _save_job(job_id)
            await _send_partner_webhook(job_id, "failed")
            await _notify_operator(job_id, "Relinx job failed",
                subject=f"Job Relinx fallito: {payload.property_name}",
                body_html=f"<p><b>{payload.property_name}</b> - foto insufficienti: {gap_desc}</p>"
                          f"<p>Job ID: {job_id}, external_ref: {payload.external_ref}</p>",
                push_message=f"{payload.property_name} - fallito (foto insufficienti)", tags=["x"])
            return

        selected_categories = [cat for cat, photos in selection["selected"].items() if photos]
        captions = await asyncio.to_thread(
            scraper.generate_captions_for_categories, description_full, selected_categories,
            ("en" if _lang == "en" else _text_language_of(_voice)), presentation["captions"]
        )

        job_narration_path = None
        if narration["audio_path"]:   # 2026-12-14 (block 254): a draft without voice has no narration file
            job_narration_path = str(job_dir / "narration.mp3")
            shutil.copy2(narration["audio_path"], job_narration_path)

        # 2026-10-29: a partner (API) job never asks for watermark removal: the photos are the agency's originals
        scenes_config = scraper.build_standard_video_scenes_config(
            selection, captions, clip_duration_secs=scraper.SCENE_CLIP_SECS, remove_watermark=False
        )
        scenes_config = _ensure_scene_ids(scenes_config)

        scene_image_paths = []
        for i, scene in enumerate(scenes_config):
            src = scene.pop("local_image_path", None)
            dest_path = None
            if src and os.path.exists(src):
                src_path = Path(src)
                dest_path = img_dir / f"scene_{i:03d}{src_path.suffix}"
                shutil.move(src, str(dest_path))
            scene_image_paths.append(dest_path)

        valid_img_paths = [p for p in scene_image_paths if p and p.exists()]
        if payload.output_format in ("landscape", "portrait"):
            job_format = payload.output_format
        elif valid_img_paths:
            job_format = _decide_job_format_from_bytes([p.read_bytes() for p in valid_img_paths])
            if job_format == "portrait":   # 2026-11-17 (Michele): portrait is not supported for partner jobs: a clear refusal, not a video that hallucinates
                shutil.rmtree(str(img_dir), ignore_errors=True)   # 2026-12-10 (block 199): only the photos just downloaded
                _msg = scraper.PORTRAIT_REFUSAL_MESSAGE   # 2026-12-02: one text, shared with the acceptance rule (check_listing_acceptance)
                JOBS[job_id].update({"status": "failed", "message": _msg, "failure_code": "unsupported_format", "failure_public_message": _msg})
                _save_job(job_id)
                await _send_partner_webhook(job_id, "failed")
                await _notify_operator(job_id, "Relinx job failed",
                    subject=f"Job Relinx rifiutato: {payload.property_name}",
                    body_html=f"<p><b>{payload.property_name}</b> - foto prevalentemente verticali (formato non supportato)</p>"
                              f"<p>Job ID: {job_id}, external_ref: {payload.external_ref}</p>",
                    push_message=f"{payload.property_name} - rifiutato (foto verticali)", tags=["x"])
                return
            for p in valid_img_paths:
                p.write_bytes(_normalize_photo_to_format(p.read_bytes(), job_format))
        else:
            job_format = "landscape"

        await _apply_vision_analysis_to_scenes(scenes_config, scene_image_paths, log_prefix="Relinx")

        claude_usage = scraper.get_claude_cost()
        _prop = cost_model.create_property(payload.property_name, agency_id=agency["agency_id"])
        if payload.agency_logo_url:   # 2026-11-17: a failed download never fails the job; the agency keeps its current logo
            import agency_logo
            _logo = await asyncio.to_thread(agency_logo.update_from_partner_url, agency["agency_id"], payload.agency_logo_url, BASE_DIR)
            JOBS[job_id]["agency_logo_result"] = _logo
            log.info(f"[Relinx] agency logo for job {job_id}: {_logo}")
        await _notify_new_agency_setup(agency["agency_id"], job_id)   # 2026-11-19: once per new agency (pronunciation to validate, logo status)

        from cost_tracker import estimate_job_cost, format_cost_display
        rolling_jobs = _get_rolling_monthly_job_count()
        cost_estimate = estimate_job_cost(
            scenes_config, do_upscale=default_upscale_images(), do_video_upscale=True, do_vision_qc=True,
            model_tier="luma", actual_monthly_jobs=rolling_jobs,
            claude_cost_eur=claude_usage.get("cost_eur", 0.0),
            narration_chars=len(narration["narration_text"]),
        )

        JOBS[job_id].update({
            "status": "draft",
            "output_format": job_format,
            "message": f"Ricevuto da Relinx (external_ref={payload.external_ref}) -- rivedi e premi Genera Video",
            "scenes_config": scenes_config,
            "property_id": _prop["property_id"],
            "total_scenes": len(scenes_config),
            "transition_style": "fade",
            "enable_vision_qc": True,
            "do_video_upscale": True,
            "model_tier": "luma",
            "lighting": "bright_natural",
            "intensity": DEFAULT_INTENSITY,
            "voice_id": _voice if _lang == "en" else payload.voice_id,   # 2026-12-11 (block 245): an English job keeps its English voice for the clips' audio and any rework
            "enhance_images": True,
            "upscale_images": default_upscale_images(),
            "cost_estimate": format_cost_display(cost_estimate),
            "claude_usage": claude_usage,
            "narration_text": narration["narration_text"],
            "narration_path": job_narration_path,
        "presentation": presentation,   # 2026-12-14 (block 254): voice / music / texts of this video
            "narration_duration_secs": narration["speech_duration_secs"],   # 2026-10-15: was the VIDEO length, mislabelled
            "narration_sync": narration.get("sync"),
            "narration_mode": narration.get("narration_mode"),   # 2026-10-22 (Patch B): per_scene | single_text
            "narration_inputs": {"address": (None if (payload.property_name or "").strip() in ("", "Property") else payload.property_name.strip()),
                                 "price": None, "category_order": scene_category_order},   # 2026-12-03 (block 147): a rewrite after a reorder uses the SAME inputs
            "narration_script_fallback": narration.get("script_fallback_reason"), "narration_rejections": narration.get("narration_rejections"),   # 2026-11-25 (learning loop phase 2)
            "scene_facts": narration.get("scene_facts"),   # 2026-10-28: what the photos plainly showed, for review
            "scene_facts_error": narration.get("scene_facts_error"),
            "timeline": narration.get("timeline"),   # 2026-10-23 (Patch J)
            "timeline_fallback": narration.get("timeline_fallback_reason"),
            "source_description": description_full,
            "agency_text_removed": agency_text_removed,
            "selection_report": selection_report,
        })
        _save_job(job_id)
        _AUTO_START_CHECKED.pop(job_id, None)   # 2026-12-10 (block 199 review): a check cached while the draft was rebuilt is stale
        await _send_new_partner_job_alert(job_id)
    except Exception as e:
        log.exception(f"[Relinx] Background job build failed for {job_id}")
        if job_id in JOBS:
            JOBS[job_id].update({"status": "failed", "message": f"Internal error building job: {e}",
                                 "failure_code": "internal_error",
                                 "failure_public_message": "An internal error occurred while preparing the video. Our team has been notified."})
            _save_job(job_id)
            await _send_partner_webhook(job_id, "failed")
            await _notify_operator(job_id, "Relinx job failed",
                subject=f"Job Relinx fallito: {payload.property_name}",
                body_html=f"<p><b>{payload.property_name}</b> - errore interno: {e}</p>"
                          f"<p>Job ID: {job_id}, external_ref: {payload.external_ref}</p>",
                push_message=f"{payload.property_name} - fallito (errore interno)", tags=["x"])


@app.post("/jobs/{job_id}/rebuild-draft")
async def rebuild_partner_draft(job_id: str, background_tasks: BackgroundTasks):
    """2026-12-10 (block 199, Michele): build a Relinx DRAFT again from scratch with the current code, from the request Relinx already sent
    (partner_payload), without Relinx resending it. Same job id and external_ref: Relinx sees in_review -> processing -> then the usual path
    (auto-start, completed or failed), the states of every partner draft. The SAME builder as a new partner job (_build_relinx_job_in_background).
    Nothing is deleted: the old images folder and narration are renamed, a short summary of the old draft goes to draft_rebuilds."""
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.get("source") != "relinx" or job.get("status") != "draft":
        raise HTTPException(status_code=400, detail=f"Only a Relinx draft can be rebuilt (source: {job.get('source')}, status: {job.get('status')})")
    raw = job.get("partner_payload")
    if not isinstance(raw, dict) or raw.get("_truncated"):
        raise HTTPException(status_code=400, detail="The request Relinx sent is not stored in full: ask Relinx to send it again")
    try:
        payload = RelinxVideoRequest(**raw)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"The stored request cannot be read: {str(e)[:200]}")
    if payload.external_ref != job.get("external_ref"):
        raise HTTPException(status_code=400, detail="The stored request belongs to another external_ref")
    agency = cost_model.get_agency(job.get("agency_id"))
    if not agency:
        raise HTTPException(status_code=400, detail="The job's agency is not found")
    if not _acquire_job_lock(job_id, "rebuild draft"):
        lock = _job_lock_status(job_id)
        raise HTTPException(status_code=409, detail=f"Job is busy ({lock.get('operation')})")
    try:
        now_iso = datetime.utcnow().isoformat()
        stamp = now_iso.replace(":", "").replace("-", "").split(".")[0]
        job_dir = JOBS_DIR / job_id
        keep_dir = job_dir / f"before_rebuild_{stamp}"   # the whole old draft, moved here: nothing is deleted
        kept, moved = [], []
        try:
            if job_dir.exists():
                keep_dir.mkdir()
                meta = job_dir / "job_meta.json"
                if meta.exists():
                    shutil.copy2(str(meta), str(keep_dir / "job_meta.json"))   # the old record: scenes, photos, narration, costs
                    kept.append("job_meta.json")
                for name in ("images", "narration.mp3"):
                    if (job_dir / name).exists():
                        (job_dir / name).rename(keep_dir / name)
                        moved.append(name); kept.append(name)
        except Exception as e:   # put back what was moved: the draft stays as it was
            for name in moved:
                try:
                    (keep_dir / name).rename(job_dir / name)
                except Exception:
                    log.exception(f"[Job {job_id}] could not put back {name} after a failed rebuild start")
            raise HTTPException(status_code=500, detail=f"The old draft could not be set aside, nothing changed: {str(e)[:200]}")
        job.setdefault("draft_rebuilds", []).append({
            "at": now_iso, "kept_in": keep_dir.name if kept else None, "kept_files": kept, "scenes": len(job.get("scenes_config") or []),
            "narration_secs": job.get("narration_duration_secs"), "auto_start": job.get("auto_start"),
            "claude_usage": job.get("claude_usage"), "cost_estimate": job.get("cost_estimate")})
        for k in ("narration_text", "narration_path", "narration_duration_secs", "timeline", "scene_facts", "selection_report"):
            job.pop(k, None)   # kept in the copied job_meta.json; a failed rebuild must not show the old narration as current
        for k in ("auto_start", "failure_code", "failure_reason", "failure_public_message", "draft_stall_alerted"):
            job.pop(k, None)
        job.update({"status": "queued", "progress": 0, "scenes_config": [], "total_scenes": 0,
                    "message": f"Bozza ricostruita dalla richiesta di Relinx (external_ref={payload.external_ref}) -- elaborazione in corso"})
        _AUTO_START_CHECKED.pop(job_id, None)   # the cached check was for the old draft
        _save_job(job_id)
    finally:
        _release_job_lock(job_id)
    log.info(f"[Job {job_id}] partner draft rebuild started (old files kept: {kept})")
    background_tasks.add_task(_build_relinx_job_in_background, job_id, payload, agency)
    return {"job_id": job_id, "status": "queued", "kept_files": kept}


def _resolve_real_relinx_job(job_id: str, job: dict):
    """
    2026-10-03 (confirmed live, real partner impact): if `job` is a
    labeled duplicate from a retry-storm incident (source starts with
    'relinx_duplicate_retry'), find and return the REAL job sharing the
    same partner_id + external_ref instead. A partner whose client ended
    up storing one of the duplicate ids (as Relinx's did -- they stored
    8ccdd462, created during the 2026-10-02 timeout/retry storm, while
    the real completed job is cc2aead8) would otherwise see a permanently
    stuck "draft" job instead of the real, completed one. Returns
    (resolved_job_id, resolved_job_dict); falls back to the original
    (job_id, job) if no real counterpart is found.
    """
    source = job.get("source", "")
    if not source.startswith("relinx_duplicate_retry"):
        return job_id, job
    partner_id = job.get("partner_id")
    external_ref = job.get("external_ref")
    for other_id, other_job in JOBS.items():
        if (other_job.get("partner_id") == partner_id
                and other_job.get("external_ref") == external_ref
                and other_job.get("source") == "relinx"):
            return other_id, other_job
    return job_id, job


@app.get("/v1/videos/{job_id}")
async def get_video_status_for_partner(job_id: str, partner: dict = Depends(get_current_partner)):
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    job = JOBS[job_id]
    if job.get("partner_id") != partner["partner_id"]:
        raise HTTPException(status_code=403, detail="This job does not belong to your account")
    real_id, job = _resolve_real_relinx_job(job_id, job)
    return _partner_status_payload(job_id, job, real_id)


@app.get("/v1/videos")
async def find_video_by_external_ref(external_ref: str, partner: dict = Depends(get_current_partner)):
    matches = [(jid, job) for jid, job in JOBS.items()
               if job.get("partner_id") == partner["partner_id"] and job.get("external_ref") == external_ref]
    if not matches:
        raise HTTPException(status_code=404, detail="No video found with that external_ref")
    # 2026-10-03 (confirmed live, real partner impact): with multiple jobs
    # sharing one external_ref (a retry-storm duplicate situation), always
    # prefer the REAL job (source == "relinx") over any labeled
    # duplicate-retry job -- dict iteration order is not guaranteed to
    # put the real one first, confirmed live: Relinx's own external_ref
    # lookup was returning a stuck "draft" duplicate instead of the real,
    # completed job.
    real = next((m for m in matches if m[1].get("source") == "relinx"), None)
    jid, job = real if real else matches[0]
    return _partner_status_payload(jid, job, jid)


@app.get("/v1/videos/{job_id}/download")
async def download_video_for_partner(job_id: str, v: int | None = None, partner: dict = Depends(get_current_partner)):
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    job = JOBS[job_id]
    if job.get("partner_id") != partner["partner_id"]:
        raise HTTPException(status_code=403, detail="This job does not belong to your account")
    _, job = _resolve_real_relinx_job(job_id, job)
    if job.get("video_expired_at"):   # 2026-12-15 (block 267): removed 30 days after the last delivery
        raise HTTPException(status_code=410, detail="Video expired: it was available until " + str(_partner_expiry_fields(job).get("expires_at", ""))[:10])
    # 2026-12-01 (Michele): only after the release, with the same rule that gives the link (done AND released); no internal state in the answer
    if "video_url" not in _partner_status_payload(job_id, job, job_id):
        raise HTTPException(status_code=400, detail="Video not ready")
    # 2026-12-03 (block 149): the partner downloads the DELIVERED version, never a newer one that was not released yet
    output_path = job.get("delivered_path") if _has_delivered_copy(job) else job.get("output_path")
    # 2026-12-15 (block 261, Relinx): ?v=N gives exactly version N; without v the latest delivered one (as before)
    if v is not None:
        current = max(1, int(job.get("delivered_count") or 0)) if _has_delivered_copy(job) else 0
        if v < 1 or v > current:
            raise HTTPException(status_code=404, detail="Version not found")
        if v != current:
            output_path = (job.get("delivered_files") or {}).get(str(v))
            if not output_path or not Path(output_path).is_file():
                raise HTTPException(status_code=410, detail="Version no longer available")
    if not output_path or not Path(output_path).exists():
        raise HTTPException(status_code=500, detail="Output file missing")
    filename = f"{job.get('property_name','property').replace(' ','_')}_video.mp4"
    return FileResponse(output_path, media_type="video/mp4", filename=filename)


@app.get("/jobs/")
def list_jobs():
    """Returns all jobs sorted by creation date, newest first."""
    jobs = []
    for job_id, job in JOBS.items():
        # Skip rework child jobs — show only parent jobs and completed reworks
        is_rework = "_rw" in job_id
        jobs.append({
            "job_id":       job_id,
            "is_rework":    is_rework,
            "parent_job_id": job.get("parent_job_id"),
            "property_name": job.get("property_name", "Property"),
            "agency_id":    job.get("agency_id"),
            "property_id":  job.get("property_id"),
            "status":       job.get("status", "unknown"),
            "progress":     job.get("progress", 0),
            "total_scenes": job.get("total_scenes", 0),
            "model_tier":   job.get("model_tier", "premium"),
            "created_at":   job.get("created_at", ""),
            "cost_estimate": job.get("cost_estimate"),
            "needs_operator": job.get("needs_operator"),   # 2026-10-09 stage 4b
            "review_pending": bool(job.get("review_pending")),   # 2026-11-05: scenes approved by the system, not yet seen by a person
            "auto_approved":  len(job.get("auto_approved") or []),
            "keep":         bool(job.get("keep")),          # 2026-11-02: protected from the automatic cleanup
            "has_video":    bool(job.get("output_path") and Path(job["output_path"]).exists()),
        })
    jobs.sort(key=lambda j: j["created_at"], reverse=True)
    return {"jobs": jobs, "total": len(jobs)}




@app.get("/jobs/{job_id}")
def get_job(job_id: str):
    if job_id not in JOBS and job_id in INTAKES:       # 2026-10-23 (Patch M): draft still being prepared (or failed)
        return dict(INTAKES[job_id])
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    job = JOBS[job_id].copy()
    job.pop("output_path", None)
    _v = job.pop("output_path_vertical", None)   # 2026-12-17 (block 272): the page only needs to know the 9:16 copy exists
    job["has_vertical"] = bool(_v and Path(_v).exists())
    # 2026-10-15 (Patch A): which clips came from fal.ai instead of the direct Luma API,
    # read from the per-clip sidecars; read-only, no job state is changed.
    try:
        import clip_provenance
        job["fal_usage"] = clip_provenance.summarize(JOBS_DIR / job_id, job.get("scenes_config") or [], resolution=job_resolution(job))
    except Exception as e:
        log.warning(f"[Job {job_id}] fal_usage summary failed (non-fatal): {e}")
        job["fal_usage"] = None
    return job




@app.get("/jobs/{job_id}/image/{scene_index}")
def get_scene_image(job_id: str, scene_index: int):
    """Serves the source image for a scene — used to rebuild scene cards
    when loading a past job from the library. Must return the ORIGINAL
    uploaded image, not the enhanced/upscaled version — the enhanced
    version is 30-50MB after aura-sr upscaling and would exceed the
    20MB upload limit when re-submitted as a fresh generation.
    """
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    job_dir = JOBS_DIR / job_id


    # Original upload FIRST — enhanced version only as last-resort fallback
    candidates = []
    # 2026-10-09: current jobs store originals as images/<scene_id>.<ext>, not scene_NNN.<ext>
    # 2026-12-10 (block 219): one shared resolver; once the scene order changed, a by-position file may be ANOTHER scene's photo
    import clip_provenance as _cp
    scenes_cfg = JOBS[job_id].get("scenes_config", [])
    sid = scenes_cfg[scene_index].get("scene_id") if 0 <= scene_index < len(scenes_cfg) else None
    own = _cp.image_file_for_scene(job_dir, scene_index, sid, JOBS[job_id].get("director_history"))
    if own is not None:
        candidates.append(own)
    if _cp.legacy_allowed(job_dir):
        candidates.append(job_dir / "enhanced" / f"scene_{scene_index:03d}_enhanced.jpg")
        candidates.append(job_dir / "enhanced" / f"scene_{scene_index:03d}_enhanced_lit.jpg")


    for path in candidates:
        if path.exists():
            return FileResponse(
                str(path),
                media_type="image/jpeg",
                headers={"Cache-Control": "no-store, no-cache, must-revalidate"}
            )


    raise HTTPException(status_code=404, detail="Image not found")




def _resolve_clip_path(job_id: str, scene_index: int) -> Path:
    """The ONE resolver of a scene's clip file (used by the clip and the clip-preview endpoints)."""
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    # 2026-10-15 (Patch A): after a rework the scene's clip lives under its NEW scene_id
    # (sc_xxxx.mp4), not scene_NNN.mp4, so the preview kept showing the OLD clip. One shared
    # resolver (same order as the reassemble step): scene_id file first, then legacy scene_NNN.
    import clip_provenance
    _cfg = JOBS[job_id].get("scenes_config") or []
    _sid = (_cfg[scene_index].get("scene_id") if 0 <= scene_index < len(_cfg) else None)
    clip_path = clip_provenance.clip_file_for_scene(JOBS_DIR / job_id, scene_index, _sid) \
        or (JOBS_DIR / job_id / "clips" / (f"scene_{scene_index:03d}.mp4" if clip_provenance.legacy_allowed(JOBS_DIR / job_id) else "_no_clip_for_this_scene.mp4"))
    if not clip_path.exists() and clip_provenance.legacy_allowed(JOBS_DIR / job_id):
        for job_dir in JOBS_DIR.glob(f"{job_id}*"):
            candidate = job_dir / "clips" / f"scene_{scene_index:03d}.mp4"
            if candidate.exists():
                clip_path = candidate
                break
    if not clip_path.exists():
        raise HTTPException(status_code=404, detail="Clip not found")
    return clip_path


def _warm_previews(job_id: str, include_final: bool = False) -> None:
    """2026-10-27: starts building the light preview copies of this job's clips (and of the finished video) in the background, right
    when they become available, so the preview/QC screens open at once. Fail-open: any problem is ignored."""
    try:
        import preview_proxy
        job = JOBS.get(job_id) or {}
        paths = []
        for i in range(len(job.get("scenes_config") or [])):
            try:
                paths.append(_resolve_clip_path(job_id, i))
            except Exception:
                pass
        if include_final and job.get("output_path"):
            paths.append(Path(job["output_path"]))
        preview_proxy.warm(paths, JOBS_DIR / job_id / "preview_cache")
    except Exception as e:
        log.warning(f"[Job {job_id}] preview warm-up not started: {e}")


def _serve_mp4_file(file_path, request: Request, cache_control: str = "private, max-age=3600"):
    """Serves an mp4 with HTTP Range support (browser can start playing at once). Used by the clip and the preview endpoints."""
    import re
    from fastapi.responses import StreamingResponse
    file_path = str(file_path)
    file_size = os.path.getsize(file_path)
    range_header = request.headers.get("range")
    if range_header:
        match = re.match(r"bytes=(\d+)-(\d*)", range_header)
        if match:
            start = int(match.group(1))
            end   = int(match.group(2)) if match.group(2) else file_size - 1
            end   = min(end, file_size - 1)
            chunk_size = end - start + 1

            def iter_file(path, start, chunk):
                with open(path, "rb") as f:
                    f.seek(start)
                    remaining = chunk
                    while remaining > 0:
                        data = f.read(min(65536, remaining))
                        if not data:
                            break
                        remaining -= len(data)
                        yield data

            return StreamingResponse(
                iter_file(file_path, start, chunk_size), status_code=206, media_type="video/mp4",
                headers={"Content-Range": f"bytes {start}-{end}/{file_size}", "Accept-Ranges": "bytes",
                         "Content-Length": str(chunk_size), "Cache-Control": cache_control})
    return FileResponse(file_path, media_type="video/mp4",
                        headers={"Cache-Control": cache_control, "Accept-Ranges": "bytes", "Content-Length": str(file_size)})


@app.get("/jobs/{job_id}/clip/{scene_index}")
async def get_clip(job_id: str, scene_index: int, request: Request):
    """Serves a generated clip with range request support for fast browser preview (the original file)."""
    return _serve_mp4_file(_resolve_clip_path(job_id, scene_index), request)


@app.get("/jobs/{job_id}/clip/{scene_index}/preview")
async def get_clip_preview(job_id: str, scene_index: int, request: Request):
    """LIGHT viewing copy of a clip (built once, cached). Never used for download or assembly. Falls back to the original."""
    import preview_proxy
    clip_path = _resolve_clip_path(job_id, scene_index)
    light = await asyncio.to_thread(preview_proxy.light_copy, clip_path, JOBS_DIR / job_id / "preview_cache")
    return _serve_mp4_file(light, request)


def _done_output_path(job_id: str) -> str:
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    job = JOBS[job_id]
    if job["status"] not in ["done"]:
        raise HTTPException(status_code=400, detail=f"Job not ready (status: {job['status']})")
    if job.get("video_removed_at"):   # 2026-12-22 (Opus PR 120): removed after 30 idle days, said as such (was 500 "Output file missing")
        raise HTTPException(status_code=410, detail=job.get("message") or "Video cancellato dopo 30 giorni senza attività.")
    output_path = job.get("output_path")
    if not output_path or not Path(output_path).exists():
        raise HTTPException(status_code=500, detail="Output file missing")
    return output_path


@app.get("/jobs/{job_id}/preview")
async def preview_job(job_id: str, request: Request):
    """LIGHT viewing copy of the finished video. The full-quality file is ONLY /jobs/{id}/download (unchanged)."""
    import preview_proxy
    output_path = _done_output_path(job_id)
    light = await asyncio.to_thread(preview_proxy.light_copy, output_path, JOBS_DIR / job_id / "preview_cache")
    return _serve_mp4_file(light, request)


@app.get("/jobs/{job_id}/video-info")
async def video_info(job_id: str):
    """What the person downloads: resolution and size of the ORIGINAL finished video, and of the light preview if it exists."""
    import preview_proxy
    output_path = _done_output_path(job_id)
    out = {"original": await asyncio.to_thread(preview_proxy.info, output_path)}
    cp = preview_proxy.cache_path(Path(output_path), JOBS_DIR / job_id / "preview_cache")
    if cp.exists():
        out["preview"] = await asyncio.to_thread(preview_proxy.info, cp)
    return out


@app.post("/jobs/{job_id}/stop")
async def stop_job(job_id: str):
    """Marks a job as cancelled. The first generation (run_pipeline) and every rework (_run_redo / scene_rework.redo_scenes) check this flag
    before each scene and stop before starting the next one: already-generated clips are kept, a clip already sent to the provider finishes
    and is paid for. 2026-12-02 (Michele, register block 122): refused when nothing is running, and refused on a partner video already
    released (its rework goes on as before, until v1/v2 is agreed with Relinx)."""
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    job = JOBS[job_id]
    if job.get("status") not in ("queued", "running"):
        raise HTTPException(status_code=409, detail=f"Niente da fermare: il job non e' in corso (stato: {job.get('status')}).")
    if job.get("pronunciation_hold"):   # 2026-12-15 (block 266, review): nothing runs; a stop flag would be ignored and the job start later anyway
        raise HTTPException(status_code=409, detail="Il video aspetta la conferma della pronuncia dell'agenzia: non e' in corso. "
                                                    "Parte solo dopo la conferma; senza conferma si annulla da solo dopo 7 giorni.")
    if _released_partner_job(job):
        raise HTTPException(status_code=409, detail="Video gia' consegnato al partner: questo rifacimento non si puo' fermare e continua fino alla fine.")
    job["cancel_requested"] = True
    _save_job(job_id)
    return {
        "job_id": job_id,
        "message": "Fermata richiesta. Se si stanno facendo clip: quella gia' inviata finisce e si paga, le scene successive non partono, "
                   "e un rifacimento fermato non viene rimontato e aspetta una tua decisione. Montaggio e voce gia' avviati non si interrompono."
    }


def _released_partner_job(job: dict) -> bool:
    """2026-12-02: a partner video already released. Its rework is never stopped (Relinx would see in_review instead of completed): v1/v2 first."""
    return job.get("source") == "relinx" and bool(job.get("released")) and not _has_delivered_copy(job)   # 2026-12-03: with a delivered copy the partner sees nothing of the rework


def _rework_should_stop(job_id: str) -> bool:
    """2026-12-02 (register block 122): the ONE rule a rework follows to stop before its next step: a stop was asked and the job is not a
    released partner video. An old request is cleared when a new operation is asked (_clear_old_stop), never here."""
    job = JOBS.get(job_id) or {}
    return bool(job.get("cancel_requested")) and not _released_partner_job(job)


def _clear_old_stop(job_id: str):
    """2026-12-02: a stop saved earlier must not stop the operation being asked now. Called where the operator (or the automatic start) asks a
    NEW spending operation, never inside the automatic rework or the alternative photo (they continue the same operation). Called BEFORE the
    endpoint changes the status: a job that is not waiting for the operator has no review list still to decide, so an old one (left by a
    crash park or a restart on a job that went back to done) is cleared too, and a stopped rework can never bring it back."""
    job = JOBS[job_id]
    job.pop("cancel_requested", None)
    if job.get("status") != "awaiting_approval" and job.get("awaiting_scenes"):
        job["awaiting_scenes"] = _awaiting_payload([], [], [])


def _keep_scene_fields(old_cfg, new_cfg):
    """2026-12-02 (register blocks 141-142): the main page sends only the fields it shows (caption, voiceover, duration, space_type, pov_movement,
    remove_watermark, scene_id). For every received scene whose scene_id is already saved, the saved fields the page did not send come back (category,
    anchor, anchor_side, depth, overlay_detected...); the fields the page sent win. A new scene inherits nothing. Order and length are the page's.
    Before, a rework from the main page erased them (real jobs 748be538, 575efc11)."""
    by_id = {s.get("scene_id"): s for s in (old_cfg or []) if isinstance(s, dict) and s.get("scene_id")}
    out = []
    for s in new_cfg or []:
        if isinstance(s, dict) and "replaces" in s:
            # 2026-12-03 (block 146): "Sostituisci foto" = a NEW scene of the SAME room: it inherits only the room category of the scene it replaces
            # (the narration needs the room; the existing room classifier works on listing URLs only). Nothing else is inherited.
            s = dict(s)
            _rep = by_id.get(s.pop("replaces"))
            from listing_scraper import CATEGORIES as _CATS
            if s.get("category") not in _CATS:   # 2026-12-03 (review of block 152): only one of the 6 rooms is taken from the page (a direct call too)
                s.pop("category", None)
            if _rep and _rep.get("category") and not s.get("category") and s.get("scene_id") not in by_id:
                s["category"] = _rep["category"]
        old = by_id.get(s.get("scene_id")) if isinstance(s, dict) else None
        if not old:
            if isinstance(s, dict) and "category" in s:   # 2026-12-04: a new (added) scene takes from the page only one of the 6 rooms, like a replaced one
                from listing_scraper import CATEGORIES as _CATS
                if s.get("category") not in _CATS:
                    s = {k: v for k, v in s.items() if k != "category"}
            out.append(s)
            continue
        merged = {**old, **s}
        if "pov_movement" in s and s.get("pov_movement") != old.get("pov_movement"):
            # Opus review of PR 22: the operator chose another movement -> the learning loop's marks no longer describe this scene (its measure would be wrong)
            merged.pop("learn_applied", None)
            merged.pop("learn_prev_move", None)
        out.append(merged)
    return out


def _anchored_list_change(job, new_cfg, new_photo_ids) -> str:
    """2026-12-03 (block 146, Michele: "the narration must change and stay in sync"). What a new scene list means for the ANCHORED narration of a
    generated job: "none" (job not anchored, or same ids in the same order and no new photo), "rewrite" (order changed, a photo replaced, or since
    2026-12-04 a scene removed/added staying within 5-7 scenes: the text must be written again for the new list of rooms), "count" (the new number of
    scenes has no block split: scene_timing.block_layouts)."""
    if (job or {}).get("narration_mode") != "anchored":
        return "none"
    old_ids = [(sc or {}).get("scene_id") for sc in (job.get("scenes_config") or [])]
    new_ids = [(sc or {}).get("scene_id") for sc in (new_cfg or [])]
    if len(new_ids) != len(old_ids):
        import scene_timing as _st
        return "rewrite" if _st.block_layouts(len(new_ids)) else "count"
    if new_ids != old_ids or any(i in set(new_ids) for i in (new_photo_ids or [])):
        return "rewrite"
    return "none"


def _facts_by_ids(job, new_cfg) -> list | None:
    """The job's scene_facts (one per position of the OLD list) carried to the new list through scene_id; a new scene gets "". None when the facts
    do not line up with the old list (then the rewrite runs without facts, as a listing with PVS_SCENE_FACTS off)."""
    facts, old_cfg = job.get("scene_facts"), job.get("scenes_config") or []
    if not isinstance(facts, list) or len(facts) != len(old_cfg):
        return None
    by_id = {(sc or {}).get("scene_id"): f for sc, f in zip(old_cfg, facts)}
    return [by_id.get((sc or {}).get("scene_id"), "") or "" for sc in (new_cfg or [])]


def _review_list_by_ids(awaiting, old_cfg: list, new_cfg: list) -> dict:
    """2026-12-02: the review list holds scene POSITIONS. When a batch redo replaces the scene list (removed or moved scenes), every position is
    carried to the new list through the scene's stable scene_id; a removed scene leaves the list. Same shape (_awaiting_payload)."""
    aw = awaiting if isinstance(awaiting, dict) else {}
    old_ids = [(sc or {}).get("scene_id") for sc in (old_cfg or [])]
    if not all(old_ids) and len(old_cfg or []) == len(new_cfg or []):   # legacy list without ids, same length: positions kept as before
        return _awaiting_payload(*[[i for i in (aw.get(k) or []) if isinstance(i, int) and 0 <= i < len(new_cfg)] for k in ("rejected", "flagged", "failed")])
    new_pos = {(sc or {}).get("scene_id"): i for i, sc in enumerate(new_cfg or []) if (sc or {}).get("scene_id")}
    def move(key):
        return sorted({new_pos[old_ids[i]] for i in (aw.get(key) or [])
                       if isinstance(i, int) and 0 <= i < len(old_ids) and old_ids[i] in new_pos})
    return _awaiting_payload(move("rejected"), move("flagged"), move("failed"))




@app.get("/jobs/{job_id}/download")
async def download_job(job_id: str, request: Request):
    return _serve_job_video(job_id, request, "output_path", "_video.mp4")


@app.get("/jobs/{job_id}/download-vertical")
async def download_job_vertical(job_id: str, request: Request):
    """2026-12-17 (block 272): the 9:16 copy of the video (presentation option "vertical"), same rules as /download."""
    return _serve_job_video(job_id, request, "output_path_vertical", "_video_9x16.mp4")


def _serve_job_video(job_id: str, request: Request, field: str, suffix: str):
    """The one download of a job's video file (job[field]), with range support. Block 272: shared by /download and /download-vertical."""
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    job = JOBS[job_id]
    if job["status"] not in ["done"]:
        raise HTTPException(status_code=400, detail=f"Job not ready (status: {job['status']})")
    if job.get("video_removed_at"):   # 2026-12-22 (review of the Opus PR 120 fix): "Scarica" says it like "Guarda" (was 500)
        raise HTTPException(status_code=410, detail=job.get("message") or "Video cancellato dopo 30 giorni senza attività.")
    output_path = job.get(field)
    if field != "output_path" and not output_path:
        raise HTTPException(status_code=404, detail="Nessuna versione verticale per questo video")
    if not output_path or not Path(output_path).exists():
        raise HTTPException(status_code=500, detail="Output file missing")
    filename = f"{job.get('property_name','property').replace(' ','_')}{suffix}"


    file_size = Path(output_path).stat().st_size
    range_header = request.headers.get("range")


    if range_header:
        import re as _re
        from fastapi.responses import StreamingResponse
        match = _re.match(r"bytes=(\d+)-(\d*)", range_header)
        if match:
            start = int(match.group(1))
            end   = int(match.group(2)) if match.group(2) else file_size - 1
            end   = min(end, file_size - 1)
            chunk_size = end - start + 1


            def _iter(path, s, c):
                with open(path, "rb") as f:
                    f.seek(s)
                    remaining = c
                    while remaining > 0:
                        data = f.read(min(65536, remaining))
                        if not data:
                            break
                        remaining -= len(data)
                        yield data


            return StreamingResponse(
                _iter(output_path, start, chunk_size),
                status_code=206,
                media_type="video/mp4",
                headers={
                    "Content-Range":  f"bytes {start}-{end}/{file_size}",
                    "Accept-Ranges":  "bytes",
                    "Content-Length": str(chunk_size),
                    "Content-Disposition": f'attachment; filename="{filename}"',
                }
            )


    return FileResponse(
        output_path,
        media_type="video/mp4",
        filename=filename,
        headers={"Accept-Ranges": "bytes", "Content-Length": str(file_size)}
    )




# ── QC approval gate ───────────────────────────────────────────────────────────


@app.post("/jobs/{job_id}/approve")
async def approve_job(
    job_id: str,
    background_tasks: BackgroundTasks,
    approval: str = Form(...),
):
    """
    Called when user approves flagged scenes in the QC review panel.
    approval is a JSON object:
    {
      "approved_scenes": [0, 2],    <- scene indices user approved
      "redo_scenes":     [1],       <- scene indices user wants to redo
    }
    Only called when job status is "awaiting_approval".
    """
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    job = JOBS[job_id]
    if job.get("video_removed_at"):   # 2026-12-22 (register 318, review): clips removed after 30 idle days, before the rework gate
        raise HTTPException(status_code=410, detail=job.get("message") or "Video cancellato dopo 30 giorni senza attività: non si può più approvare.")
    if job["status"] != "awaiting_approval":
        log.warning(f"[approve] {job_id} refused: status is {job['status']}, not awaiting_approval")
        raise HTTPException(status_code=400, detail="Job is not awaiting approval")


    try:
        data = json.loads(approval)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid approval JSON: {e}")


    redo_scenes     = data.get("redo_scenes", [])
    approved_scenes = data.get("approved_scenes", [])
    log.info(f"[approve] {job_id} received approved={approved_scenes} redo={redo_scenes}")

    # 2026-10-28 (P1): a scene without a clip cannot be approved, only redone.
    _still_missing = [i for i in _missing_clip_scenes(job_id) if i not in redo_scenes]
    if _still_missing:
        log.warning(f"[approve] {job_id} refused: scenes without clip {_still_missing}")
        raise HTTPException(status_code=400,
                            detail=f"Scene senza clip: {_still_missing}. Vanno rifatte, non approvate.")


    # Update qc_verdict for manually approved scenes so the library
    # preview reflects the accurate final status, not the stale AI verdict
    if approved_scenes:
        scenes = JOBS[job_id].get("scenes", [])
        for s in scenes:
            if s.get("index") in approved_scenes:
                s["qc_verdict"] = "approved"  # was reject/flag, now human-approved
        JOBS[job_id]["scenes"] = scenes


    if redo_scenes:
        # 2026-07-21 migration: this was the ONE remaining live call into
        # the legacy run_rework() (sibling-directory model) -- and it's hit
        # by ordinary, common usage (any first-time generation where QC
        # flags a scene), meaning every such job was silently missing this
        # session's cost tracking, locking, and single-directory-model
        # guarantees, without anyone realizing it. Now uses the same batch
        # redo mechanism as the manual "Rifai questa scena" button.
        scenes_config_now = job.get("scenes_config", [])
        redo_scene_ids = []
        for idx in redo_scenes:
            if 0 <= idx < len(scenes_config_now):
                sid = scenes_config_now[idx].get("scene_id")
                if sid:
                    redo_scene_ids.append(sid)

        await _rework_gate(job_id, redo_scene_ids)
        if not _acquire_job_lock(job_id, f"QC redo {len(redo_scene_ids)} scene(s)"):
            lock = _job_lock_status(job_id)
            raise HTTPException(
                status_code=409,
                detail=f"Job is currently being modified ({lock.get('operation')}) — please wait and try again."
            )

        _clear_old_stop(job_id)
        JOBS[job_id]["status"]  = "running"
        JOBS[job_id]["message"] = f"Rework: rigenerazione di {len(redo_scene_ids)} scena/e in corso…"
        # 2026-12-17 (PREV-4): a redo chosen in the QC review: the reason is the QC verdict (snapshot), or the operator's code by scene index
        _by_idx = data.get("reasons") if isinstance(data.get("reasons"), dict) else {}
        _reasons = {}
        for _k, _v in _by_idx.items():
            try:
                _i = int(_k)
            except Exception:
                continue
            if 0 <= _i < len(scenes_config_now) and scenes_config_now[_i].get("scene_id"):
                _reasons[scenes_config_now[_i]["scene_id"]] = _v
        background_tasks.add_task(run_redo_scenes_batch, job_id=job_id, scene_ids=redo_scene_ids, trigger="qc_review", reasons=_reasons or None)
    else:
        # All approved — proceed to assembly
        # 2026-07-21 consolidation: was run_assembly(), now the single
        # unified assembly implementation (see run_pipeline for detail).
        JOBS[job_id]["status"]  = "running"
        JOBS[job_id]["message"] = "Assembling final video…"
        background_tasks.add_task(run_reassemble_only, job_id=job_id)


    _save_job(job_id)
    return {"job_id": job_id, "status": JOBS[job_id]["status"]}




# ── Rework endpoint ────────────────────────────────────────────────────────────


# ══════════════════════════════════════════════════════════════════════════════
# NEW SOLID JOB MODEL — single directory per property, stable scene IDs, locking
# ══════════════════════════════════════════════════════════════════════════════
# This replaces the old sibling-directory rework model (kept below for any
# in-flight old jobs). All NEW edits should use these endpoints.
#
# Key guarantees:
#   - One job = one directory, forever. No more "_rw1234" siblings.
#   - Scenes identified by permanent scene_id, never by array index.
#   - Job lock prevents two operations touching the same job at once.
#   - Every operation either fully succeeds (job_meta.json updated) or fully
#     fails (job_meta.json untouched) — no partial/corrupted states.


@app.get("/jobs/{job_id}/lock-status")
def get_lock_status(job_id: str):
    return _job_lock_status(job_id)




# 2026-07-21: the dedicated /jobs/{id}/scenes/{scene_id}/redo endpoint was
# removed here -- confirmed via direct grep zero remaining callers in
# ui.html. Its underlying function run_redo_scene() stays (add_scene()
# below still genuinely depends on it internally).
@app.post("/jobs/{job_id}/scenes")
async def add_scene(
    job_id: str,
    background_tasks: BackgroundTasks,
    image: UploadFile = File(...),
    scene_config: str = Form(...),   # JSON: {caption, voiceover, space_type, pov_movement, duration}
):
    """Adds one new scene to an existing job, in place. Saves the image
    directly into this job's own images/ folder — no ambiguity about
    where the source photo lives, ever.
    """
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    job = JOBS[job_id]


    if not _acquire_job_lock(job_id, "add scene"):
        lock = _job_lock_status(job_id)
        raise HTTPException(
            status_code=409,
            detail=f"Job is currently being modified ({lock.get('operation')}) — please wait and try again."
        )


    try:
        cfg = json.loads(scene_config)
    except Exception as e:
        _release_job_lock(job_id)
        raise HTTPException(status_code=400, detail=f"Invalid scene_config: {e}")


    content = await image.read()
    if len(content) > 20 * 1024 * 1024:
        _release_job_lock(job_id)
        raise HTTPException(status_code=400, detail="Image exceeds 20MB limit")
    if not _validate_image_bytes(content):
        _release_job_lock(job_id)
        raise HTTPException(status_code=400, detail="Invalid image file")

    # 2026-07-17: normalize to the job's already-established output_format
    # -- inherit, don't re-vote, since this job's canvas is already locked in
    content = _normalize_photo_to_format(content, job.get("output_format", "landscape"))

    scene_id = _new_scene_id()
    new_scene = {
        "scene_id":     scene_id,
        "caption":      cfg.get("caption", ""),
        "voiceover":    cfg.get("voiceover", ""),
        "space_type":   cfg.get("space_type", "large"),
        "pov_movement": cfg.get("pov_movement", "walk_in_explore"),
        "duration":     cfg.get("duration", 8),
    }


    job_dir = JOBS_DIR / job_id
    img_dir = job_dir / "images"
    img_dir.mkdir(parents=True, exist_ok=True)


    ext = ".jpg"
    if image.content_type == "image/png":  ext = ".png"
    elif image.content_type == "image/webp": ext = ".webp"
    dest = img_dir / f"{scene_id}{ext}"
    with open(dest, "wb") as f:
        f.write(content)
    log.info(f"[AddScene] Saved new scene image: {dest}")


    import clip_provenance as _cp
    _cp.freeze_ids(job_dir, job.get("scenes_config", []))   # 2026-11-30: bind existing clips to their ids BEFORE the scene list changes
    scenes_config = job.get("scenes_config", [])
    scenes_config.append(new_scene)
    job["scenes_config"]  = scenes_config
    job["total_scenes"]   = len(scenes_config)
    _clear_old_stop(job_id)
    job["status"] = "running"
    job["message"] = "Generazione nuova scena in corso…"
    _save_job(job_id)


    background_tasks.add_task(run_redo_scene, job_id=job_id, scene_id=scene_id)
    return {"job_id": job_id, "scene_id": scene_id, "status": "running"}




@app.delete("/jobs/{job_id}/scenes/{scene_id}")
async def delete_scene(job_id: str, background_tasks: BackgroundTasks):
    """Removes a scene from the job and re-assembles, in place."""
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    job = JOBS[job_id]


    if not _acquire_job_lock(job_id, "delete scene"):
        lock = _job_lock_status(job_id)
        raise HTTPException(status_code=409, detail=f"Job is currently being modified ({lock.get('operation')})")


    import clip_provenance as _cp
    _cp.freeze_ids(JOBS_DIR / job_id, job.get("scenes_config", []))   # 2026-11-30: bind clips to ids BEFORE positions shift
    scenes_config = job.get("scenes_config", [])
    scenes_config = [s for s in scenes_config if s.get("scene_id") != scene_id]
    job["scenes_config"] = scenes_config
    job["total_scenes"]  = len(scenes_config)
    job["status"] = "running"
    job["message"] = "Riassemblaggio dopo rimozione scena…"
    _save_job(job_id)


    background_tasks.add_task(run_reassemble_only, job_id=job_id)
    return {"job_id": job_id, "status": "running"}




# ── 2026-11-06: automatic start of partner drafts (auto_start.py) + operator status page ─────────────────
_AUTO_START_CHECKED = {}   # job_id -> draft_check results (a draft does not change while it waits)


# ── 2026-11-06: release mode (Michele): "manual" = the partner sees "completed" only after the operator releases the job (the default,
# and what POST /jobs/{id}/release always did); "auto" = the system releases a finished partner job by itself. Switched from the operator page.
RELEASE_MODE_FILE = JOBS_DIR / "_release_mode.json"


def _release_mode() -> str:
    try:
        m = json.loads(RELEASE_MODE_FILE.read_text()).get("mode")
        return m if m in ("manual", "auto") else "manual"
    except Exception:
        return "manual"


@app.post("/operator/release-mode")
async def set_release_mode(mode: str = Form(...)):
    if mode not in ("manual", "auto"):
        raise HTTPException(status_code=400, detail="mode must be manual or auto")
    RELEASE_MODE_FILE.write_text(json.dumps({"mode": mode, "changed_at": datetime.utcnow().isoformat()}))
    log.info(f"[Release] mode set to {mode}")
    return {"mode": mode}


_HELD_AGENCY_NOTIFIED: set = set()


async def _auto_release_tick():
    if _release_mode() != "auto":
        return
    import release_rule, agency_pronunciation
    for jid, j in list(JOBS.items()):
        if release_rule.releasable(j):
            if agency_pronunciation.needs_validation(cost_model.get_agency(j.get("agency_id"))):
                # 2026-11-19: the agency name pronunciation is not validated yet: no automatic release (a manual release is always possible)
                if jid not in _HELD_AGENCY_NOTIFIED:
                    _HELD_AGENCY_NOTIFIED.add(jid)
                    _n = j.get("property_name") or jid
                    await _notify_operator(
                        jid, "Held: agency not validated", subject=f"Video pronto ma fermo: agenzia da validare ({_n})",
                        body_html=f"<p>Il video di <b>{_n}</b> e' pronto, ma la pronuncia del nome dell'agenzia non e' ancora validata: il rilascio automatico e' fermo.</p>"
                                  f"<p>Valida la pronuncia dalla dashboard (Stato operativo), oppure rilascia tu il video.</p><p>Job ID: {jid}</p>",
                        push_message=f"{_n} - pronto, fermo: agenzia da validare", tags=["hourglass"])
                continue
            try:
                await release_job(jid)           # the SAME path as the operator's release button
                j["released_by"] = "auto"        # 2026-12-02 (block 132): automatic, not operator, time in kpi_stats.step_times
                _save_job(jid)
                log.info(f"[Job {jid}] released automatically (release mode auto)")
            except Exception as e:
                log.warning(f"[Job {jid}] automatic release failed (non-fatal): {e}")


_RELEASE_NOTIFIED: set = set()
_RELEASE_BASELINE = [True]


async def _release_ready_tick():
    """2026-11-13: release mode manual = the agency gets nothing until the operator releases, so the operator is told ONCE per finished Relinx job
    (same rule as the automatic release: release_rule). The first look after a server start only remembers the jobs already finished (no flood)."""
    if _release_mode() != "manual":
        return
    import release_rule
    ids = release_rule.new_notices(JOBS, _RELEASE_NOTIFIED, _RELEASE_BASELINE[0])
    _RELEASE_BASELINE[0] = False
    for jid in ids:
        name = JOBS[jid].get("property_name") or jid
        _mr = _missing_rooms_italian(JOBS[jid])
        await _notify_operator(
            jid, "Ready to release", subject=f"Video pronto da rilasciare: {name}",
            body_html=f"<p>Il video di <b>{name}</b> e' pronto e non ha scene da rivedere.</p>"
                      + (f"<p><b>Attenzione:</b> tra le scene non ci sono: {', '.join(_mr)}. Guardalo prima di rilasciarlo.</p>" if _mr else "")
                      + f"<p>Rilascialo all'agenzia dalla dashboard (Stato operativo).</p><p>Job ID: {jid}</p>",
            push_message=f"{name} - video pronto da rilasciare" + (f" (mancano: {', '.join(_mr)})" if _mr else ""), tags=["white_check_mark"])


async def _auto_start_tick():
    import auto_start
    import draft_check
    from pathlib import Path as _P

    def _check(jid):
        if jid not in _AUTO_START_CHECKED:
            _AUTO_START_CHECKED[jid] = draft_check.check_job(jid, _P(JOBS_DIR))["results"]
        res = list(_AUTO_START_CHECKED[jid])
        try:   # the SAME duplicate rule as gial_start.py (about 17 EUR were lost to regenerated listings on 2026-11-05)
            import gial_start
            dup = gial_start.same_listing_done(jid, None, job_resolution(JOBS[jid]))   # 2026-12-03 (block 156): the job's resolution
            if dup:
                res.append(("FAIL", "DUP", f"the same listing already has a finished video ({', '.join(dup)})"))
        except Exception as e:
            log.warning(f"[AutoStart] duplicate check failed (non-fatal): {e}")
        return res

    try:
        await _expire_pronunciation_holds()   # 2026-12-15 (block 266): held videos past their 7 days fail (also with auto start off)
    except Exception as e:
        log.warning(f"[Hold] expiry check failed (non-fatal): {e}")
    # 2026-12-20 (F5, register 297, Michele): during a generation pause nothing is started (start_generation_for_draft refused it anyway, with a
    # warning per draft every minute); partner drafts show "generazione in pausa" once and start by themselves at the resume
    paused = bool(_get_generation_pause_state().get("paused"))
    if paused and auto_start.enabled():
        _nb = auto_start.not_before()   # the same candidates as decide: drafts before PVS_AUTO_START_NOT_BEFORE are never auto-started
        for jid, j in list(JOBS.items()):
            st = j.get("auto_start") or {}
            if j.get("source") == "relinx" and j.get("status") == "draft" and st.get("state") not in ("refused", "held", "started") \
                    and st.get("reason") != "generazione in pausa" and not (_nb and str(j.get("created_at") or "") < _nb):
                j["auto_start"] = {"state": "waiting", "reason": "generazione in pausa", "at": datetime.utcnow().isoformat(),
                                   **({"cap_alerted": True} if st.get("cap_alerted") else {})}
                _save_job(jid)
    actions = await asyncio.to_thread(auto_start.decide, dict(JOBS), datetime.utcnow(), _check) if auto_start.enabled() and not paused else []
    await _auto_release_tick()
    await _release_ready_tick()
    for a in actions:
        jid, job = a["job_id"], JOBS.get(a["job_id"])
        if not job or job.get("status") != "draft":
            continue
        now_iso = datetime.utcnow().isoformat()
        prev = (job.get("auto_start") or {})
        if a["action"] == "wait":
            if prev.get("state") != "waiting" or prev.get("reason") != a["reason"]:
                # 2026-11-20: a video held back by the DAILY CAP is told to the operator ONCE per job (the reason text changes with the money
                # committed, so the flag cap_alerted - not the text - decides). Waiting for a free slot is normal and silent.
                first_cap = a["reason"].startswith("daily cap") and not prev.get("cap_alerted")
                job["auto_start"] = {"state": "waiting", "reason": a["reason"], "at": now_iso}
                if first_cap or prev.get("cap_alerted"):
                    job["auto_start"]["cap_alerted"] = True
                _save_job(jid)
                if first_cap:
                    await _notify_operator(
                        jid, "Daily cap", subject=f"Video in attesa: tetto di spesa raggiunto - {job.get('property_name') or jid}",
                        body_html=f"<p>Il video {job.get('property_name') or jid} non parte perche' il tetto di spesa delle ultime 24 ore e' raggiunto.</p><p>{a['reason']}</p><p>Parte da solo appena rientra nel tetto. Se vuoi farlo partire subito, avvialo a mano o alza PVS_AUTO_START_CAP_EUR.</p><p>Job ID: {jid}</p>",
                        push_message=f"Tetto di spesa raggiunto: {job.get('property_name') or jid} aspetta", priority="high", tags=["warning"], kind="cap_wait")
        elif a["action"] == "hold":
            # 2026-12-10 (Michele): a possible duplicate waits for the operator. The operator was already told at creation (the duplicate alert
            # says it does not start by itself): no second message. Only the operator's "Genera Video" starts it.
            if prev.get("state") != "held":
                job["auto_start"] = {"state": "held", "reason": a["reason"], "at": now_iso}
                _save_job(jid)
                log.info(f"[Job {jid}] auto-start held: {a['reason']}")
        elif a["action"] == "refuse":
            job["auto_start"] = {"state": "refused", "reason": a["reason"], "at": now_iso}
            _save_job(jid)
            log.warning(f"[Job {jid}] auto-start refused: {a['reason']}")
            await _notify_operator(
                jid, "Auto-start refused",
                subject=f"Bozza non idonea, non avviata: {job.get('property_name') or jid}",
                body_html=f"<p>La bozza {job.get('property_name') or jid} non supera il controllo ed e' rimasta in bozza.</p><p>{a['reason']}</p><p>Job ID: {jid}</p>",
                push_message=f"Bozza {job.get('property_name') or jid} non avviata: controlla", tags=["warning"])
        elif a["action"] == "start":
            job["auto_start"] = {"state": "started", "reason": a["reason"], "at": now_iso}
            _save_job(jid)
            try:
                bt = BackgroundTasks()
                await start_generation_for_draft(jid, bt, luma_resolution=None)     # the SAME path as the "Genera Video" button / gial_start; instance default resolution
                asyncio.create_task(bt())
                log.info(f"[Job {jid}] auto-started ({a['reason']})")
            except Exception as e:
                job["auto_start"] = {"state": "waiting", "reason": f"start failed, will retry: {e}", "at": now_iso}
                _save_job(jid)
                log.warning(f"[Job {jid}] auto-start could not start the job: {e}")


async def _stalled_draft_tick(auto_start):
    """2026-12-13 (block 248, Michele): ONE e-mail per partner draft not started within auto_start.DRAFT_STALL_MINUTES, whether auto
    start is on or off (0db60b92 waited about 30 h unseen). Called by the loop AFTER _auto_start_tick, so a draft started now is not reported.
    2026-12-20 (F5, register 297, Michele): no alert during a generation pause (the operator paused on purpose), nor for DRAFT_STALL_MINUTES
    after the resume (the queued drafts get the usual time to start)."""
    _ps = _get_generation_pause_state()
    if _ps.get("paused"):
        return
    try:
        if _ps.get("resumed_at") and datetime.utcnow() - datetime.fromisoformat(_ps["resumed_at"]) < timedelta(minutes=auto_start.DRAFT_STALL_MINUTES):
            return
    except Exception:
        pass
    for jid, reason in auto_start.stalled_drafts(dict(JOBS), datetime.utcnow()):
        job = JOBS.get(jid)
        if not job:
            continue
        job["draft_stall_alerted"] = datetime.utcnow().isoformat()
        _save_job(jid)
        name = job.get("property_name") or jid
        log.warning(f"[Job {jid}] partner draft not started: {reason}")
        await _notify_operator(
            jid, "Draft stalled", subject=f"Bozza partner ferma, non avviata: {name}",
            body_html=f"<p>La bozza di <b>{name}</b> (richiesta del partner) e' pronta da piu' di {auto_start.DRAFT_STALL_MINUTES} minuti e non e' partita.</p>"
                      f"<p>Motivo: {reason}</p><p>Controlla l'avvio automatico o avviala a mano (Genera Video).</p><p>Job ID: {jid}</p>",
            push_message=f"Bozza partner ferma: {name}", priority="high", tags=["warning"])


async def _save_failed_tick():
    """2026-12-21 (F8, register 304): retries every job whose save failed; the ones still failing are told to the operator in ONE mail,
    once per failure episode (until the job saves again), so a full disk does not send a mail per minute."""
    if not _SAVE_FAILED:
        return
    import html
    for jid in list(_SAVE_FAILED):
        _save_job(jid)                         # success removes it; a job deleted from memory meanwhile is dropped
        if jid not in JOBS:
            _SAVE_FAILED.pop(jid, None)
    new = [(j, dict(v)) for j, v in list(_SAVE_FAILED.items()) if not v.get("reported")]
    if not new:
        return
    rows = "".join(f"<li><b>{html.escape(str((JOBS.get(j) or {}).get('property_name') or j))}</b> ({html.escape(j)}) - dal {html.escape(v.get('first_at') or '')} UTC: "
                   f"{html.escape(v.get('error') or '')}</li>" for j, v in new)
    body = ("<p>Non riesco a salvare su disco lo stato di questi video. In memoria è giusto, ma un riavvio del server (anche un rilascio) "
            "tornerebbe allo stato vecchio.</p><ul>" + rows + "</ul><p><b>Non riavviare il server</b> prima di aver risolto "
            "(spazio su disco, permessi). Riprovo da solo ogni minuto; non ti scrivo di nuovo per gli stessi video finché non si salvano.</p>")
    names = ", ".join(str((JOBS.get(j) or {}).get("property_name") or j) for j, _ in new)
    # marked as told even when mail and push both failed: send_notification has already put it on the operator page (a retry every minute
    # would add one entry there per minute while the mail is down; review of register 305)
    await _notify_operator(new[0][0] if len(new) == 1 else None, "Save failed", f"Salvataggio non riuscito: {len(new)} video",
                           body, f"Salvataggio su disco non riuscito: {names}. Non riavviare il server.", priority="high", kind="save_failed")
    for j, _ in new:
        e = _SAVE_FAILED.get(j)       # a worker thread may have saved it (and removed it) meanwhile
        if e:
            e["reported"] = True


async def _auto_start_loop():
    while True:
        try:
            await _auto_start_tick()
        except Exception as e:
            log.warning(f"[AutoStart] tick failed (non-fatal): {e}")
        try:
            await _pause_reminder_tick()   # 2026-12-20 (F5, register 299)
        except Exception as e:
            log.warning(f"[Pause] reminder failed (non-fatal): {e}")
        try:
            import auto_start
            await _stalled_draft_tick(auto_start)      # after the tick: a draft started in this tick is not reported
        except Exception as e:
            log.warning(f"[AutoStart] stalled-draft check failed (non-fatal): {e}")
        try:
            await _save_failed_tick()      # 2026-12-21 (F8, register 304)
        except Exception as e:
            log.warning(f"[Jobs] save-failed check failed (non-fatal): {e}")
        try:
            import heartbeat_watchdog      # 2026-11-23: mails once if the maintenance cron has stopped (blocking SMTP runs in a thread)
            await asyncio.to_thread(heartbeat_watchdog.tick)
        except Exception as e:
            log.warning(f"[Watchdog] tick failed (non-fatal): {e}")
        await asyncio.sleep(60)


@app.on_event("startup")
async def _auto_start_boot():
    import auto_start
    if auto_start.enabled():
        log.info(f"[AutoStart] ON: cap {auto_start.cap_eur():.0f} EUR / 24h, max {auto_start.max_active()} jobs at once")
    else:
        log.info("[AutoStart] start off (PVS_AUTO_START not set)")
    log.info(f"[Release] mode: {_release_mode()} (manual = the agency gets nothing until the operator releases the job)")
    asyncio.create_task(_auto_start_loop())      # one loop: the automatic start (if on) and the automatic release (if the mode is auto)


def _redo_scene_eur(j):
    """2026-12-03 (block 159): price of redoing ONE scene of this job, at the job's resolution (the page showed a fixed 1.1 EUR = 1080p). None if unknown."""
    try:
        from cost_tracker import one_scene_rework_eur
        return round(one_scene_rework_eur(j.get("model_tier") or "luma", job_resolution(j)), 2)
    except Exception:
        return None


def _listing_number(j, jid):
    """2026-11-08: the Relinx listing number (T-<n>-...) shown on the operator page, read by the ONE reader gial_consolidate.listing_ref; None when the job has none."""
    import gial_consolidate as _gc
    ref = _gc.listing_ref(j, jid)
    return None if ref == jid[:8] else ref


@app.get("/operator/status")
async def operator_status(q: str = ""):
    """Everything the operator page shows: the switches, the money committed, and one row per recent job."""
    import auto_start, agency_pronunciation
    now = datetime.utcnow()
    _ag_pending = {a["agency_id"] for a in cost_model.list_agencies() if agency_pronunciation.needs_validation(a)}
    rows = []
    for jid, j in JOBS.items():
        try:
            created = datetime.fromisoformat(j.get("created_at") or "")
        except ValueError:
            continue
        ql = (q or "").strip().lower()
        if ql:   # search: ANY job, any age (job id, listing number or name)
            if ql not in jid.lower() and ql not in str(_listing_number(j, jid) or "").lower() and ql not in str(j.get("property_name") or "").lower():
                continue
        elif (now - created > timedelta(hours=72) and j.get("status") == "done" and not j.get("review_pending")
              and not (j.get("source") == "relinx" and not j.get("released"))):   # 2026-12-03: a partner video waiting for a release always shows
            continue
        det, aw = [], (j.get("awaiting_scenes") if isinstance(j.get("awaiting_scenes"), dict) else {})
        for kind in ("rejected", "flagged", "failed"):
            for i in aw.get(kind) or []:
                qcr = next((x for x in (j.get("qc_results") or []) if x.get("scene") == i and x.get("type") == "video"), {}) or {}
                det.append({"scene": i, "kind": kind, "severity": qcr.get("severity"), "issues": [str(x)[:220] for x in (qcr.get("issues") or [])][:3]})
        rows.append({"job_id": jid, "name": j.get("property_name"), "source": j.get("source"), "status": j.get("status"),
                     "progress": j.get("progress"), "message": str(j.get("message") or "")[:140], "created_at": j.get("created_at"),
                     "cost_eur": auto_start.job_cost_eur(j), "auto_start": j.get("auto_start"), "redo_scene_eur": _redo_scene_eur(j),
                     "auto_reworked": len(j.get("auto_reworked") or []), "auto_approved": j.get("auto_approved") or [],
                     "rework_events": (j.get("rework_events") or [])[-8:], "failure_code": j.get("failure_code"), "operator_note": j.get("operator_note"),
                     "reject_reason": j.get("reject_reason"), "can_reject_draft": j.get("source") == "relinx" and j.get("status") == "draft",   # block 268
                     "rework_failed": sum(1 for x in (j.get("rework_events") or []) if x.get("kind") != "retry"),
                     "review_pending": bool(j.get("review_pending")), "released": bool(j.get("released")), "delivered_count": int(j.get("delivered_count") or 0), "stops": len(det), "stops_detail": det,
                     "auto_approved_scenes": [a.get("scene") for a in (j.get("auto_approved") or [])],
                     "needs_operator": bool(j.get("needs_operator")), "listing": _listing_number(j, jid),
                     "missing_rooms": _missing_rooms_italian(j, 1), "agency_pending": j.get("agency_id") in _ag_pending,
                     "can_rebuild": j.get("source") == "relinx" and j.get("status") == "draft" and isinstance(j.get("partner_payload"), dict)
                                    and not j["partner_payload"].get("_truncated"),   # 2026-12-10 (block 199): "Ricostruisci bozza"
                     "draft_rebuilds": len(j.get("draft_rebuilds") or [])})
    rows.sort(key=lambda r: r["created_at"] or "", reverse=True)
    on = lambda n: os.getenv(n, "0").strip().lower() in ("1", "true", "yes", "on")
    return {"now": now.isoformat(), "active": auto_start.active_count(JOBS), "max_active": auto_start.max_active(),
            "spent_24h_eur": round(auto_start.spent_24h(JOBS, now), 2), "cap_eur": auto_start.cap_eur(),
            "switches": {"auto_start": on("PVS_AUTO_START"), "auto_rework": on("PVS_AUTO_REWORK"),
                         "auto_approve_flags": on("PVS_AUTO_APPROVE_FLAGS"), "standard_enforce": on("PVS_STANDARD_ENFORCE"),
                         "luma_resolution": luma_resolution()},
            "release_mode": _release_mode(), "agencies_pending": _agencies_pending_payload(),
            "pause": _generation_pause_payload(),   # 2026-12-20 (F5, register 299): the page turns red while everything is stopped
            "inbox": _operator_inbox_snapshot(), "health": _health_snapshot(), "jobs": rows[:(300 if (q or "").strip() else 80)]}


def _operator_inbox_snapshot():
    try:
        import operator_inbox
        return operator_inbox.snapshot(JOBS)
    except Exception as e:
        log.warning(f"[Inbox] snapshot failed (non-fatal): {e}")
        return {"actions": [], "info": []}



@app.get("/operator/kpi")
async def operator_kpi(window: str = "24h"):
    """2026-11-24: the KPI tiles (chart of a value over a time window). Pure computation in kpi_stats; samples from health_kpi."""
    try:
        import kpi_stats, health_kpi
        return kpi_stats.build(dict(JOBS), health_kpi.load_samples(), datetime.utcnow(), window)
    except Exception as e:
        log.warning(f"[KPI] build failed (non-fatal): {e}")
        raise HTTPException(status_code=500, detail="KPI non disponibili")


@app.get("/operator/kpi/list")
async def operator_kpi_list(kind: str = "completed", n: int = 20):
    """2026-11-24: the drill-down list behind a tile: the last n jobs of a kind (completed, failed, cost, rework, gen_time) or the jobs stuck now."""
    import kpi_stats
    n = max(1, min(int(n), 200))
    if kind == "stuck":
        import maintenance_scheduler
        rows = []
        for jid, mins in maintenance_scheduler.find_stuck_jobs(JOBS_DIR, time.time()):
            j = JOBS.get(jid) or {}
            rows.append({"job_id": jid, "name": j.get("property_name"), "status": j.get("status"), "t": None, "approx": False, "value": mins})
        return {"kind": kind, "n": n, "rows": rows[:n]}
    if kind not in ("completed", "failed", "cost", "rework", "gen_time"):
        raise HTTPException(status_code=400, detail="kind sconosciuto")
    return {"kind": kind, "n": n, "rows": kpi_stats.list_items(dict(JOBS), kind, datetime.utcnow(), n)}


def _health_snapshot():
    """2026-11-23: the "Salute del sistema" card: the results of the maintenance checks plus the maintenance heartbeat (health_kpi)."""
    try:
        import health_kpi
        return health_kpi.snapshot()
    except Exception as e:
        log.warning(f"[Health] snapshot failed (non-fatal): {e}")
        return {"rows": [], "worst": "warn"}


@app.post("/operator/inbox/{entry_id}/done")
async def operator_inbox_done(entry_id: str):
    """2026-11-20: the operator closes one entry of the dashboard inbox ("Fatto"). Changes nothing else."""
    import operator_inbox
    if not operator_inbox.mark_done(entry_id):
        raise HTTPException(status_code=404, detail="Entry not found or already closed")
    return {"id": entry_id, "done": True}


@app.post("/operator/inbox-info-done")
async def operator_inbox_info_done():
    import operator_inbox
    return {"closed": operator_inbox.mark_all_info_done()}


@app.get("/operator/job/{job_id}/input")
async def operator_job_input(job_id: str):
    """What the tool was given and what it made of it, for the operator page: original listing link and text, every photo with its
    verdict (used / excluded and why), the scene facts and the narration."""
    j = JOBS.get(job_id)
    if not j:
        raise HTTPException(status_code=404, detail="Job not found")
    rep = j.get('selection_report') or {}   # single quotes on purpose: test_selection_report W1 counts the double-quoted keys of the job builders
    audit = [{"n": a.get("n"), "url": a.get("url"), "label": a.get("label"), "category": a.get("category"), "excluded": a.get("excluded"),
              "render": bool(a.get("render_accepted"))} for a in (rep.get("photo_audit") or [])][:80]
    return {"job_id": job_id, "name": j.get("property_name"), "listing_url": j.get("listing_url") or j.get("source_url"),
            "description": j.get('source_description'), "photo_audit": audit, "excluded_counts": rep.get("excluded_counts") or {},
            "photos_total": rep.get("photos_total"), "scene_facts": j.get("scene_facts"), "narration_text": j.get("narration_text"),
            "scenes": [{"i": i, "category": (c or {}).get("category")} for i, c in enumerate(j.get("scenes_config") or [])],
            "message": j.get("message")}


@app.get("/clip-review", response_class=FileResponse)
def clip_review_page():
    return FileResponse(BASE_DIR / "clip_review.html", headers={"Cache-Control": "no-cache"})


@app.get("/operator-page", response_class=FileResponse)
def operator_page():
    return FileResponse(BASE_DIR / "operator_page.html", headers={"Cache-Control": "no-cache"})


async def _apply_auto_approval(job_id: str, idxs: list, qc_results: list, notify: bool = True):
    """2026-11-05 (PVS_AUTO_APPROVE_FLAGS): scenes the system approved by itself are marked, listed for a LATER human review
    (job['auto_approved'], review_pending) and the operator is told once. Never touches rejected / failed scenes."""
    import auto_rework as _ar
    job = JOBS[job_id]
    for s_ in job.get("scenes", []) or []:
        if s_.get("index") in idxs:
            s_["qc_verdict"] = "approved"
            s_["auto_approved"] = True
    _prev = [r for r in (job.get("auto_approved") or []) if r.get("scene") not in idxs]
    job["auto_approved"] = _prev + _ar.review_record(qc_results, idxs)
    job["review_pending"] = True
    _save_job(job_id)
    log.info(f"[Job {job_id}] flags auto-approved: {idxs}")
    if notify:
        prop_name = job.get("property_name", "Property")
        try:
            await _notify_operator(
                job_id, "Auto-approved flags",
                subject=f"Scene auto-approvate da rivedere: {prop_name}",
                body_html=(f"<p><b>{prop_name}</b> - {len(idxs)} scene segnalate (difetto lieve) approvate in automatico, il video prosegue. "
                           f"Da rivedere quando puoi; se non vanno usa Rifai.</p><p>Job ID: {job_id}</p>"),
                push_message=f"{prop_name} - {len(idxs)} scene auto-approvate da rivedere",
                tags=["eyes"],
            )
        except Exception as e:
            log.warning(f"[Job {job_id}] auto-approval notification failed (non-fatal): {e}")


@app.get("/operator/review-queue")
async def review_queue():
    """Jobs with scenes approved by the system that a person has not looked at yet (newest first)."""
    rows = [{"job_id": jid, "property_name": j.get("property_name"), "status": j.get("status"),
             "created_at": j.get("created_at", ""), "scenes": j.get("auto_approved") or []}
            for jid, j in JOBS.items() if j.get("review_pending")]
    rows.sort(key=lambda r: r["created_at"], reverse=True)
    return {"total": len(rows), "jobs": rows}


@app.post("/jobs/{job_id}/review-done")
async def review_done(job_id: str):
    """Operator action: the auto-approved scenes of this job were looked at."""
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    JOBS[job_id]["review_pending"] = False
    _save_job(job_id)
    return {"job_id": job_id, "review_pending": False}


async def _rework_gate(job_id: str, scene_ids: list, force: bool = False):
    """2026-10-09 (stage 4): the ONE check every paid rework entry point calls
    before taking the job lock. Limits live in rework_policy. If a limit is
    hit: the job gets a needs_operator flag, the operator is notified ONCE,
    and the request is refused with 429. force=True is the operator's
    explicit decision: budget is reset (and recorded) and the rework goes on."""
    job = JOBS[job_id]
    if force:
        _rwp.reset_budget(job, "forzato dall'operatore")
        _save_job(job_id)
        return
    res = _rwp.evaluate(job, scene_ids)
    if res["allowed"]:
        return
    reason = "; ".join(res["reasons"])
    if _rwp.flag(job, reason, "rework_cap"):
        _save_job(job_id)
        try:
            await _notify_operator(
                job_id, "Rework cap",
                subject=f"Rework bloccato: {job.get('property_name') or job_id}",
                body_html=f"<p>Rework fermato dal tetto di sicurezza: {reason}.</p>"
                          f"<p>Job {job_id}. Decide l'operatore: reset del budget o chiusura cosi' com'e'.</p>",
                push_message=f"Rework bloccato ({reason}) - serve l'operatore",
                tags=["warning"],
            )
        except Exception as e:
            log.warning(f"[Job {job_id}] Rework-cap notification failed (non-fatal): {e}")
    raise HTTPException(
        status_code=429,
        detail=f"Rework bloccato: {reason}. Serve una decisione dell'operatore "
               f"(POST /jobs/{job_id}/rework-budget/reset oppure force_rework=1).")


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, "").strip())
    except ValueError:
        return default


class _NarrationNotRewritten(Exception):
    """2026-12-03 (review): the narration could not be written for the new scene order. The job never becomes failed for this (no partner
    webhook): it goes back to the operator with the previous video, if any."""


class _MissingClips(Exception):
    """2026-10-28 (P1): the assembly was asked to run while some scenes have no clip.
    A video is never assembled with scenes silently left out: the job stops in review."""
    def __init__(self, scenes):
        super().__init__(f"clip mancanti per le scene {scenes}")
        self.scenes = list(scenes)


def _awaiting_payload(rejected, flagged, failed):
    """The ONE shape of job['awaiting_scenes'] (QC gate in the pipeline AND the safety net at assembly)."""
    return {"rejected": list(rejected), "flagged": list(flagged), "failed": list(failed)}


def _missing_clip_scenes(job_id: str) -> list:
    """Indexes of the job's scenes that have no clip file (same resolver as the assembly)."""
    import clip_provenance
    job_dir = JOBS_DIR / job_id
    return [i for i, sc in enumerate(JOBS[job_id].get("scenes_config", []) or [])
            if clip_provenance.clip_file_for_scene(job_dir, i, (sc or {}).get("scene_id")) is None]


async def _rework_after(job_id: str, failed_ids: list, told_missing=None):
    """After a batch rework: scenes whose regeneration failed silently kept
    their OLD clip. The job must not look like a clean success.
    2026-12-20 (F8, register 296): told_missing = scene indexes the reassembly already reported in the "Clip mancanti" mail (no clip at all):
    they are left out of the "Rework incompleto" mail (one mail per problem); no mail when nothing is left. Job state as before."""
    job = JOBS.get(job_id)
    if not job:
        return
    if not failed_ids:
        if job.pop("rework_failed_scenes", None) is not None:
            _save_job(job_id)
        return
    job["rework_failed_scenes"] = list(failed_ids)
    reason = ("Rework incompleto: rigenerazione fallita per " + ", ".join(failed_ids)
              + " (resta la versione precedente)")
    _told = set(told_missing or [])
    _idx = {(sc or {}).get("scene_id"): i for i, sc in enumerate(job.get("scenes_config") or [])}
    _mail_ids = [f for f in failed_ids if _idx.get(f) not in _told]
    if _rwp.flag(job, reason, "rework_failed"):
        _save_job(job_id)
        if not _mail_ids:
            log.info(f"[Job {job_id}] Rework incompleto {failed_ids}: already in the 'Clip mancanti' mail, no second mail")
            return
        reason = ("Rework incompleto: rigenerazione fallita per " + ", ".join(_mail_ids) + " (resta la versione precedente)")
        try:
            await _notify_operator(
                job_id, "Rework failed",
                subject=f"Rework incompleto: {job.get('property_name') or job_id}",
                body_html=f"<p>{reason}.</p><p>Job {job_id}.</p>",
                push_message=reason, tags=["warning"],
            )
        except Exception as e:
            log.warning(f"[Job {job_id}] Rework-failed notification failed (non-fatal): {e}")
    else:
        _save_job(job_id)


@app.post("/jobs/{job_id}/rework-budget/reset")
async def reset_rework_budget(job_id: str, note: str = Form("")):
    """Operator action: fresh rework budget for this job and clears needs_operator."""
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    _rwp.reset_budget(JOBS[job_id], note)
    _save_job(job_id)
    return {"job_id": job_id, "rework_counts": {}, "rework_rounds": 0, "needs_operator": None}


@app.post("/jobs/{job_id}/keep")
async def set_job_keep(job_id: str, keep: bool = Form(True)):
    """2026-11-02: operator flag "tieni": a kept job is never deleted by the automatic cleanup (retention_policy.is_protected)."""
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    JOBS[job_id]["keep"] = bool(keep)
    _save_job(job_id)
    return {"job_id": job_id, "keep": bool(keep)}


def _redo_deps(job_id: str):
    """The real outside world for scene_rework.redo_scenes (tests inject fakes)."""
    import types as _types
    from voice_generation import generate_speech as _gen_speech

    def progress(pct, message):
        JOBS[job_id].update({"status": "running", "progress": pct, "message": message})
        status_log.note_phase(JOBS[job_id], "running", message)   # 2026-12-11 (T-V1, block 239): phase timing, never raises
        _save_job(job_id)
        log.info(f"[Job {job_id}] {pct}% — {message}")

    def audio_seconds(path):
        try:
            from pydub import AudioSegment
            return len(AudioSegment.from_file(path)) / 1000.0
        except Exception as e:
            log.warning(f"[Job {job_id}] Could not measure audio {path}: {e}")
            return None

    def enhance(src, dst, do_lighting, do_upscale):
        # 2026-10-29: the flags come from the job through scene_rework.enhance_flags (the same ones the first generation uses);
        # this used to be a hard-coded (True, True)
        from image_enhance import enhance_image
        return enhance_image(src, dst, do_lighting, do_upscale)

    def remove_watermark(src, dst):
        from watermark_removal import remove_watermark as _rm
        return _rm(src, dst)

    def generate_video(*args, **kwargs):
        from video_generation import generate_video_single
        ok = generate_video_single(*args, **kwargs)
        try:   # 2026-11-02: the REAL Claude cost of the described last view (described_view) goes into the job, as the clip QC's does
            import described_view as _dv
            _out = args[2] if len(args) > 2 else kwargs.get("output_path")
            if _out:
                _dv.merge_usage_into_job(JOBS.get(job_id), _out)
                import movement_director as _md
                _md.merge_into_job(JOBS.get(job_id), _out, Path(_out).stem)
        except Exception as _e:
            log.warning(f"[Job {job_id}] could not add the described-view cost: {_e}")
        return ok

    return _types.SimpleNamespace(
        generate_speech=_gen_speech, audio_seconds=audio_seconds, enhance=enhance, remove_watermark=remove_watermark,
        generate_video=generate_video, to_thread=asyncio.to_thread,
        save=lambda: _save_job(job_id), progress=progress, log=log,
        should_stop=lambda: _rework_should_stop(job_id),   # 2026-12-02: checked by redo_scenes before each scene
    )


def _rework_qc_enabled(job) -> bool:
    """The clip QC of reworked clips follows the job's own QC switch (default on) and PVS_REWORK_QC=0 turns it off."""
    return bool(job.get("enable_vision_qc", True)) and os.getenv("PVS_REWORK_QC", "1").strip().lower() not in ("0", "false", "no", "off")


def _alt_photo_deps():
    """The three outside calls of alt_photo_rework: the shared selection step, the ONE photo download (as the video uses it), the rework budget check."""
    import types as _types
    import listing_scraper as _ls

    def _fetch(url):
        f = _ls.fetch_photo_bytes(url, timeout=20)
        return f["content"] if f.get("ok") else None
    return _types.SimpleNamespace(pick=_ls.pick_alternative_photo, fetch=_fetch, evaluate=_rwp.evaluate)


async def _rework_qc_gate(job_id: str, job_dir, result: dict):
    """Runs scene_rework.qc_redone on the clips just made. True = the job was PARKED at awaiting_approval (no reassembly); False = go on;
    "alt" = (PVS_AUTO_ALT_PHOTO) alternative photo(s) put on the twice-rejected scene(s): the caller runs the rework once more."""
    job = JOBS[job_id]
    from vision_analysis import analyse_output
    deps = _redo_deps(job_id)
    deps.analyse_clip = analyse_output
    JOBS[job_id].update({"status": "running", "progress": 90, "message": "QC dei clip rigenerati…"})
    status_log.note_phase(JOBS[job_id], "running", "QC dei clip rigenerati…")   # 2026-12-11 (T-V1 review): rework QC is not clip time
    qc = await asyncio.to_thread(_sr.qc_redone, job, job_dir, result["redone"], deps)
    _save_job(job_id)
    # 2026-11-12 (point 3, PVS_AUTO_ALT_PHOTO, default off): the clips made with an alternative photo get their verdict recorded; a scene rejected
    # for the SECOND time (original + automatic rework) is redone ONCE with the best other photo of the same room (alt_photo_rework). Any doubt = park, as before.
    try:
        import alt_photo_rework as _apr
        _apr.record_outcome(job, [r["scene_id"] for r in result["redone"]], result["failed"], qc["rejected"], qc["flagged"])
        _save_job(job_id)
        if qc["rejected"] and not qc["flagged"] and _apr.enabled() and not _rework_should_stop(job_id):   # 2026-12-02: no alternative photo after a stop
            _alt = await asyncio.to_thread(_apr.prepare, job, job_dir, qc["rejected"], qc["flagged"], _alt_photo_deps())
            _save_job(job_id)
            if _alt["scene_ids"]:
                job["alt_pending"] = list(_alt["scene_ids"])
                job.update({"status": "running", "progress": 76, "message": f"Rework con foto alternativa: {', '.join(_alt['scene_ids'])}"})
                _save_job(job_id)
                log.info(f"[Job {job_id}] alternative photo for {_alt['scene_ids']}")
                return "alt"
            log.info(f"[Job {job_id}] no alternative photo tried: {_alt['reason']}")
    except Exception as _e:
        log.warning(f"[Job {job_id}] alternative photo step failed (non-fatal, the job parks as before): {_e}")
    if not (qc["rejected"] or qc["flagged"]):
        return False
    # 2026-11-06 (PVS_AUTO_APPROVE_FLAGS): after a rework only minor flags left -> approved by the system, listed for a later review, job goes on
    if not qc["rejected"] and qc["flagged"]:
        try:
            import auto_rework as _arq
            _clr = _arq.approvable_flags(job.get("qc_results") or [], qc["flagged"])
        except Exception as _e:
            log.warning(f"[Job {job_id}] auto-approve after rework failed (non-fatal): {_e}")
            _clr = []
        if _clr:
            await _apply_auto_approval(job_id, _clr, job.get("qc_results") or [])
            return False
    job["awaiting_scenes"] = _awaiting_payload(qc["rejected"], qc["flagged"], [])
    msg = (f"QC dopo rework: {len(qc['rejected'])} rifiutate, {len(qc['flagged'])} segnalate. "
           f"Il video non e' stato riassemblato: rivedi le scene e decidi.")
    job.update({"status": "awaiting_approval", "progress": 75, "message": msg})
    # no budget left for a scene that failed again: tell the operator it needs a person (a new rework is refused by the gate anyway)
    stuck = [s for s in ((job.get("scenes_config") or [])[i].get("scene_id") for i in qc["rejected"] + qc["flagged"])
             if not _rwp.evaluate(job, [s])["allowed"]]
    if stuck and _rwp.flag(job, f"QC dopo rework fallito e budget di rework esaurito per {', '.join(stuck)}", "rework_qc_failed"):
        log.warning(f"[Job {job_id}] rework QC failed and budget exhausted for {stuck}")
    _save_job(job_id)
    _warm_previews(job_id)
    prop_name = job.get("property_name", "Property")
    try:
        await _notify_operator(
            job_id, "Rework QC",
            subject=f"QC dopo rework da rivedere: {prop_name}",
            body_html=(f"<p><b>{prop_name}</b> - dopo il rework: {len(qc['rejected'])} scene rifiutate, {len(qc['flagged'])} segnalate. "
                       f"Il video non e' stato riassemblato.</p><p>Job ID: {job_id}</p>"),
            push_message=f"{prop_name} - QC dopo rework: {len(qc['rejected'])} rifiutate, {len(qc['flagged'])} segnalate",
            tags=["warning"],
        )
    except Exception as e:
        log.warning(f"[Job {job_id}] Rework-QC notification failed (non-fatal): {e}")
    return True


def _log_rework_event(job: dict, kind: str, scene_ids, detail: str = ""):
    """2026-11-16 (Michele): every failed rework step is kept in the job (rework_events, last 50) so it shows on the dashboard and is not lost:
    kind = retry | no_clip | crash | reassembly_failed. Internal only: never sent to the partner."""
    ev = job.setdefault("rework_events", [])
    ev.append({"at": datetime.utcnow().isoformat(), "kind": kind, "scenes": list(scene_ids or []), "detail": str(detail)[:300]})
    del ev[:-50]


async def _park_after_rework_crash(job_id: str, scene_ids: list, *, policy: bool, video: bool, err):
    """2026-11-16 (Michele): an UNEXPECTED error inside a rework never turns the whole job into "failed": the job goes back to what it was
    (done when a final video exists, otherwise awaiting_approval), the attempt is given back, the operator is told once. The partner hears
    nothing: a good video may exist and a rework is not the partner's business."""
    job = JOBS.get(job_id)
    if not job:
        return
    if policy and video:
        _rwp.give_back(job, scene_ids, round_too=True)
    try:
        had_video = bool(job.get("output_path")) and Path(job["output_path"]).exists()
    except Exception:
        had_video = False
    reason = f"Rework interrotto da un errore ({str(err)[:120]}): resta la versione precedente"
    _log_rework_event(job, "crash", scene_ids, repr(err))
    job.update({"status": "done" if had_video else "awaiting_approval", "message": reason})
    _rwp.end(job)
    first = _rwp.flag(job, reason, "rework_crashed")
    _save_job(job_id)
    if first:
        try:
            await _notify_operator(
                job_id, "Rework crashed",
                subject=f"Rework interrotto: {job.get('property_name') or job_id}",
                body_html=f"<p>{reason}.</p><p>Job {job_id}. Lo stato e' tornato com'era; il tentativo non e' stato contato.</p>",
                push_message=reason, tags=["warning"],
            )
        except Exception as e2:
            log.warning(f"[Job {job_id}] Rework-crash notification failed (non-fatal): {e2}")


def _stop_review_payload(job_id: str, previous, redone: list, rejected: list, flagged: list, untouched_ids: list) -> dict:
    """2026-12-02 (review of register block 123): what the operator must still look at after a stopped rework, in the ONE shape
    (_awaiting_payload). A scene redone before the stop gets its NEW QC verdict; a scene asked for but not redone (not started, or no
    new clip) keeps its previous verdict and is at least "flagged" (the operator asked to change it); a scene with NO clip file is
    "failed" (assembly would refuse it); every other entry of the previous list stays. Never an empty list by accident."""
    cfg = (JOBS.get(job_id) or {}).get("scenes_config") or []
    idx_of = {(sc or {}).get("scene_id"): i for i, sc in enumerate(cfg)}
    redone_idx = {idx_of[r["scene_id"]] for r in redone if r.get("scene_id") in idx_of}
    prev = previous if isinstance(previous, dict) else {}
    statuses = (JOBS.get(job_id) or {}).get("scenes") or []
    def approved(i):   # already decided: accepted by the operator/auto-approval, or passed the QC earlier in this same rework (alternative-photo pass)
        sid = (cfg[i] or {}).get("scene_id") if i < len(cfg) else None
        st = next((x for x in statuses if sid and x.get("scene_id") == sid), None) or \
             next((x for x in statuses if not x.get("scene_id") and x.get("index") == i), None) or {}
        return st.get("qc_verdict") in ("approved", "pass")
    keep = lambda key: {i for i in (prev.get(key) or []) if isinstance(i, int) and 0 <= i < len(cfg) and i not in redone_idx and not approved(i)}
    failed = set(_missing_clip_scenes(job_id))
    rej = (keep("rejected") | set(rejected)) - failed
    flg = (keep("flagged") | set(flagged) | {idx_of[s] for s in untouched_ids if s in idx_of}) - failed - rej
    return _awaiting_payload(sorted(rej), sorted(flg), sorted(failed))


async def _park_after_rework_stop(job_id: str, job_dir, result: dict, *, policy: bool, video: bool, qc_done: bool = False):
    """2026-12-02 (Michele, register block 122): a rework the operator stopped. The clips already made are kept and judged by the SAME clip QC
    (scene_rework.qc_redone) unless the QC already ran; nothing is reassembled; the job waits for the operator (awaiting_approval) with the QC
    findings in the usual place. The budget of the scenes that did not start was given back by _run_redo. A partner job gets the one stop
    alert (as the first generation); the partner itself hears nothing (no webhook: in_review, as a QC park)."""
    job = JOBS.get(job_id)
    if not job:
        return
    redone = list(result.get("redone") or [])
    not_started = list(result.get("stopped") or [])
    rejected, flagged = [], []
    if video and redone and not qc_done and _rework_qc_enabled(job):
        from vision_analysis import analyse_output
        deps = _redo_deps(job_id)
        deps.analyse_clip = analyse_output
        job.update({"status": "running", "progress": 90, "message": "Fermata richiesta: QC dei clip gia' rigenerati…"})
        status_log.note_phase(job, "running", "QC dei clip gia' rigenerati…")   # 2026-12-11 (T-V1 review): rework QC is not clip time
        qc = await asyncio.to_thread(_sr.qc_redone, job, job_dir, redone, deps)
        rejected, flagged = qc["rejected"], qc["flagged"]
        try:
            import alt_photo_rework as _apr
            _apr.record_outcome(job, [r["scene_id"] for r in redone], result.get("failed") or [], rejected, flagged)
        except Exception as _e:
            log.warning(f"[Job {job_id}] alt photo outcome after a stop not recorded (non-fatal): {_e}")
    job["awaiting_scenes"] = _stop_review_payload(job_id, job.get("awaiting_scenes"), redone, rejected, flagged,
                                                  not_started + list(result.get("failed") or []))
    msg = (f"Rifacimento fermato: {len(redone)} scene rifatte, {len(not_started)} non partite"
           + (f", {len(result.get('failed') or [])} senza clip" if result.get("failed") else "")
           + (f"; QC: {len(rejected)} rifiutate, {len(flagged)} segnalate" if (rejected or flagged) else "")
           + ". Il video non e' stato rimontato: rivedi le scene e decidi.")
    job.update({"status": "awaiting_approval", "progress": 75, "message": msg})
    if policy:
        _rwp.end(job)
    _save_job(job_id)
    log.info(f"[Job {job_id}] rework stopped: redone {[r.get('scene_id') for r in redone]}, not started {not_started}")
    _warm_previews(job_id)
    if job.get("source") == "relinx":   # same rule as the first generation: one alert per stop, partner jobs only
        _name = job.get("property_name") or job_id
        try:
            await _notify_operator(
                job_id, "Partner job stopped", subject=f"Rifacimento partner fermato: {_name}",
                body_html=f"<p>Il rifacimento di <b>{_name}</b> e' stato fermato. {msg}</p>"
                          f"<p>Il partner lo vede in revisione (in_review), come quando il QC ferma un job.</p><p>Job ID: {job_id}</p>",
                push_message=f"{_name} - rifacimento partner fermato", tags=["warning"])
        except Exception as e:
            log.warning(f"[Job {job_id}] stop notification failed (non-fatal): {e}")


async def _run_redo(job_id: str, scene_ids: list, *, video: bool, strict: bool,
                    policy: bool, label: str, trigger: str = None, reasons: dict = None, qc_scene_ids: list = None):
    """2026-10-22 (backlog 75, architecture discipline): the ONE runner behind
    every rework entry point. The per-scene work (voiceover, clip length,
    photo, clip, scene status) is scene_rework.redo_scenes; this adds what only
    the server can do: rework budget bookkeeping (policy), cost record, the
    single reassembly, the failure notice and the job lock.
      run_redo_scene       video=True  strict=True  policy=False  (a scene being ADDED)
      run_redo_scenes_batch video=True  strict=False policy=True   (QC redo + "Rifai")
      run_redo_audio_only  video=False strict=False policy=True   (voice only, no video cost)
    """
    try:
        job = JOBS[job_id]
        job_dir = JOBS_DIR / job_id
        if policy and scene_ids:   # 2026-12-03 (Michele): nothing to redo (a reassembly after a list change) is not a rework round
            # 2026-12-17 (PREV-4, register 278): the reason of each reworked scene, with the QC verdict as it is BEFORE the rework
            _rwp.log_reasons(job, scene_ids, trigger or ("manual" if video else "audio"), reasons, qc_scene_ids=qc_scene_ids)
            if video:
                _rwp.count(job, scene_ids)
            _rwp.begin(job, scene_ids, "video" if video else "audio")
            _save_job(job_id)

        result = await _sr.redo_scenes(job, job_dir, scene_ids, _redo_deps(job_id),
                                       video=video, strict=strict, label=label)
        # 2026-11-16 (Michele): a scene that gave no clip (fal 502, Luma error) is tried again, up to PVS_REWORK_NOGEN_RETRIES times
        # (default 2), only for the scenes that failed; the sum of redone/failed is what the rest of this runner sees.
        _tries = 0
        while (video and not strict and result.get("failed") and _tries < _env_int("PVS_REWORK_NOGEN_RETRIES", 2)
               and not result.get("stopped") and not _rework_should_stop(job_id)):   # 2026-12-02: no retry after a stop
            _tries += 1
            log.warning(f"[Job {job_id}] rework: no clip for {result['failed']}, retry {_tries}")
            _log_rework_event(job, "retry", result["failed"], f"nessun clip, riprova {_tries}")
            _again = await _sr.redo_scenes(job, job_dir, list(result["failed"]), _redo_deps(job_id),
                                           video=True, strict=False, label=label + " (riprova)")
            result["redone"] = list(result.get("redone") or []) + list(_again.get("redone") or [])
            result["failed"] = list(_again.get("failed") or [])
            result["skipped"] = list(result.get("skipped") or []) + list(_again.get("skipped") or [])
            if _again.get("stopped"):   # tried once already and possibly billed: they stay "failed" (lost_generations, no-clip give-back)
                result["failed"] = result["failed"] + list(_again["stopped"])
            if _again.get("watermark_failed"):
                result["watermark_failed"] = list(result.get("watermark_failed") or []) + list(_again["watermark_failed"])
        # 2026-11-16 (Michele): a rework that produced no clip is not an attempt: its count (and the round, if nothing at all was redone) is given back
        if policy and video and result.get("failed"):
            _log_rework_event(job, "no_clip", result["failed"], "nessun clip dopo le riprove: tentativo non contato")
            _rwp.give_back(job, result["failed"], round_too=not result.get("redone"))
            _save_job(job_id)
        # 2026-12-02 (register block 122): a scene the stop kept from starting is not an attempt either (the round only once, here or above)
        if policy and video and result.get("stopped"):
            _rwp.give_back(job, result["stopped"], round_too=not result.get("redone") and not result.get("failed"))
            _rip = job.get("rework_in_progress")
            if isinstance(_rip, dict):   # a restart before the park must not give these scenes back a second time (recovery_mark)
                _rip["scene_ids"] = [x for x in (_rip.get("scene_ids") or []) if x not in set(result["stopped"])]
            _save_job(job_id)
        if video and result.get("failed"):
            try:
                import alt_photo_rework as _apr0
                _apr0.record_outcome(job, [], result["failed"], [], [])   # an alternative-photo clip that was not generated
            except Exception as _e:
                log.warning(f"[Job {job_id}] alt photo outcome (failed) not recorded (non-fatal): {_e}")
        _sr.record_rework_cost(job, result["redone"], job.get("model_tier", "premium"), video, job_dir=job_dir)
        if result.get("watermark_failed"):
            log.warning(f"[Job {job_id}] rework: watermark removal failed for {result['watermark_failed']}, original photo used")
        # 2026-10-28 (P2): a rework that gave no clip but left a billed generation behind is still money spent
        if video:
            _lost = _sr.lost_generations(job_dir, result["failed"])
            if _lost:
                log.warning(f"[Job {job_id}] rework: {len(_lost)} billed generation(s) without a clip counted in the cost: "
                            f"{[x['lost_generation'] for x in _lost]}")
                _sr.record_rework_cost(job, _lost, job.get("model_tier", "premium"), True, job_dir=job_dir)
        _save_job(job_id)

        # 2026-12-02 (register block 122): after a stop nothing more runs by itself: no QC gate retries, no alternative photo, no reassembly
        if result.get("stopped") or _rework_should_stop(job_id):
            await _park_after_rework_stop(job_id, job_dir, result, policy=policy, video=video)
            return

        # 2026-11-02: the reworked clips are judged by the SAME clip QC as the first generation BEFORE anything is reassembled; a rejected or
        # flagged one goes back to the operator (awaiting_approval) instead of silently into the final video.
        if video and result["redone"] and _rework_qc_enabled(job):
            gate = await _rework_qc_gate(job_id, job_dir, result)
            if gate == "alt":
                # 2026-11-12: the gate put an alternative photo on the scene(s): the SAME runner goes once more (budget, cost, QC, reassembly all as usual)
                _alt_ids = JOBS[job_id].pop("alt_pending", None) or []
                if policy:
                    _rwp.end(JOBS[job_id])
                _save_job(job_id)
                if _alt_ids:
                    await _run_redo(job_id, _alt_ids, video=True, strict=False, policy=policy, label="Rework foto alternativa",
                                    trigger="alt_photo")
                    return
            if gate:
                if policy:
                    _rwp.end(JOBS[job_id])
                    _save_job(job_id)
                    await _rework_after(job_id, result["failed"])
                return

        if _rework_should_stop(job_id):   # a stop asked during the QC: the clips are judged already, nothing is reassembled
            await _park_after_rework_stop(job_id, job_dir, result, policy=policy, video=video, qc_done=True)
            return
        _told_missing = await run_reassemble_only(job_id)
        if policy:
            _rwp.end(JOBS[job_id])
            _save_job(job_id)
            if video:
                await _rework_after(job_id, result["failed"], told_missing=_told_missing)

    except Exception as e:
        log.error(f"[Job {job_id}] redo (video={video}) failed: {e}", exc_info=True)
        await _park_after_rework_crash(job_id, scene_ids, policy=policy, video=video, err=e)
    finally:
        try:
            if _rwp.end(JOBS.get(job_id)):
                _save_job(job_id)
        except Exception:
            pass
        _release_job_lock(job_id)


async def run_redo_scene(job_id: str, scene_id: str):
    """Regenerates ONE scene in place (used when a scene is added), then
    reassembles the whole job. Thin wrapper: see _run_redo()."""
    await _run_redo(job_id, [scene_id], video=True, strict=True, policy=False, label="Rework")




_WEBHOOK_TASKS = set()    # strong references to the background retry tasks (a task nobody holds can be collected)


def _partner_webhook_payload(job_id: str, job: dict, event: str) -> dict:
    payload = {
        "id": job_id,
        "external_ref": job.get("external_ref"),
        "status": event,
    }
    if event == "completed":
        payload["video_url"] = _partner_download_url(job_id, job)
        if _has_delivered_copy(job):
            payload["version"] = max(1, int(job.get("delivered_count") or 0))   # 2026-12-15 (block 261)
            payload.update(_partner_expiry_fields(job))   # 2026-12-15 (block 267): until when the link works
        if int(job.get("delivered_count") or 0) > 1:   # 2026-12-03 (block 149, Michele): a NEW version of a video already delivered
            payload["updated_at"] = job.get("delivered_at")
    if event == "failed":
        payload.update(_partner_failure_fields({**job, "status": "failed"}))
    return payload


_UNSIGNED_WEBHOOK_WARNED = set()     # job ids already warned about an unsigned webhook (block 250: once per job, not per attempt)


def _post_partner_webhook_once(job_id: str, job: dict, event: str):
    """ONE delivery attempt, run in a thread. Returns (ok, http_status, error_name). The error is the exception NAME only: its text can carry the
    callback URL, which holds a token. 2026-12-13 (block 250): a partner with its own secret gets X-PVS-Timestamp + X-PVS-Signature
    (partner_webhook.signature_headers); otherwise as before: X-Signature with WEBHOOK_SIGNING_SECRET when set, else unsigned
    (the warning once per job, not per attempt)."""
    import requests, hmac, hashlib, json as _json
    body = _json.dumps(_partner_webhook_payload(job_id, job, event))
    headers = {"Content-Type": "application/json"}
    own = partner_api.webhook_secret(job.get("partner_id") or "")
    secret = os.getenv("WEBHOOK_SIGNING_SECRET", "")
    if own:
        headers.update(partner_webhook.signature_headers(own, body, int(time.time())))
    elif secret:
        headers["X-Signature"] = hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()
    elif job_id not in _UNSIGNED_WEBHOOK_WARNED:
        _UNSIGNED_WEBHOOK_WARNED.add(job_id)
        log.warning(f"[Job {job_id}] partner has no webhook secret and WEBHOOK_SIGNING_SECRET is not set -- sending unsigned webhook")
    try:
        resp = requests.post(job["callback_url"], data=body, headers=headers, timeout=10)
    except Exception as e:
        return False, None, type(e).__name__
    return partner_webhook.is_ok_http(resp.status_code), resp.status_code, None


async def _webhook_attempt(job_id: str, state: dict) -> str:
    """One recorded attempt for the delivery described by `state` (the object stored in job["webhook_delivery"]). Returns "delivered", "retry",
    "failed" or "stop" (the delivery was replaced or the job is gone). When the last attempt fails the operator is told once. Never raises,
    never touches the job's own status."""
    job = JOBS.get(job_id)
    if not job or job.get("webhook_delivery") is not state:
        return "stop"
    event = state.get("event")
    try:
        ok, http, err = await asyncio.to_thread(_post_partner_webhook_once, job_id, job, event)
    except Exception as e:
        ok, http, err = False, None, type(e).__name__
    decision = partner_webhook.record_attempt(state, ok, http, err)
    _save_job(job_id)
    log.info(f"[Job {job_id}] Partner webhook ({event}) attempt {state['attempts']}: {decision} (HTTP {http}, error {err})")
    if decision == "failed":
        try:
            await _notify_operator(job_id, "Webhook failed", subject=f"Webhook non consegnato: {job.get('property_name') or job_id}",
                                   body_html=partner_webhook.failure_html(job_id, job, state),
                                   push_message=f"Webhook {event} non consegnato dopo {state['attempts']} tentativi", priority="high", tags=["warning"])
        except Exception as e:
            log.warning(f"[Job {job_id}] webhook failure notification failed (non-fatal): {e}")
    return decision


async def _webhook_retry_loop(job_id: str, state: dict, first_delay=None):
    """Background retries (1, 5, 15 minutes). Stops as soon as the delivery succeeds, fails for good or is replaced by a newer one."""
    try:
        while True:
            job = JOBS.get(job_id)
            if not job or job.get("webhook_delivery") is not state or state.get("status") != "pending":
                return
            delay = first_delay if first_delay is not None else partner_webhook.retry_delay(state)
            first_delay = None
            if delay is None:
                return
            await asyncio.sleep(delay)
            job = JOBS.get(job_id)
            if not job or job.get("webhook_delivery") is not state or state.get("status") != "pending":
                return
            if await _webhook_attempt(job_id, state) != "retry":
                return
    except Exception as e:
        log.warning(f"[Job {job_id}] webhook retry loop stopped (non-fatal): {e}")


def _schedule_webhook_retries(job_id: str, state: dict, first_delay=None):
    t = asyncio.create_task(_webhook_retry_loop(job_id, state, first_delay))
    _WEBHOOK_TASKS.add(t)
    t.add_done_callback(_WEBHOOK_TASKS.discard)


async def _send_partner_webhook(job_id: str, event: str):
    """
    Backlog item 48 (Relinx): notifies a partner's callback_url when a job reaches a state they care about. No-op for any job without a
    callback_url -- every manual/URL-scraped job never has one, so this is safe to call unconditionally from shared completion/failure paths.
    2026-11-20: first attempt at once (as before), then up to 3 background retries after 1, 5 and 15 minutes; the result is stored in
    job["webhook_delivery"] and the operator is told once if all fail (partner_webhook.py). Best-effort: never raises, never changes the job's
    status, a failed or slow webhook must never break the pipeline that calls this. The retries live in memory, so a restart resumes the pending
    ones from the stored state (_resume_pending_webhooks).

    video_url points at the partner-key authenticated download endpoint under /v1/.
    """
    job = JOBS.get(job_id)
    if not job or not job.get("callback_url"):
        return
    if job.get("video_expired_at"):   # 2026-12-15 (block 267): nothing more is ever sent about an expired video
        return
    if event == "failed" and _has_delivered_copy(job):
        log.info(f"[Job {job_id}] 'failed' webhook not sent: the partner keeps the video already delivered")   # 2026-12-03 (block 149)
        return
    try:
        state = partner_webhook.new_state(event)
        job["webhook_delivery"] = state
        if await _webhook_attempt(job_id, state) == "retry":
            _schedule_webhook_retries(job_id, state)
    except Exception as e:
        log.warning(f"[Job {job_id}] Partner webhook ({event}) failed (non-fatal): {e}")


@app.on_event("startup")
async def _resume_pending_webhooks():
    """A restart must not lose a webhook that was waiting for a retry: resume each pending delivery from its stored state after 30 seconds."""
    try:
        pending = partner_webhook.pending_event_jobs(JOBS)
        for jid, st in pending:
            _schedule_webhook_retries(jid, st, first_delay=30)
        if pending:
            log.info(f"[Webhook] resuming {len(pending)} pending partner webhook(s) after restart")
    except Exception as e:
        log.warning(f"[Webhook] could not resume pending webhooks (non-fatal): {e}")


async def _notify_operator(job_id: str, event: str, subject: str, body_html: str,
                            push_message: str, priority: str = "default", tags: list = None, level: str = "action", kind: str = None):
    try:
        import maintenance_scheduler
        result = await asyncio.to_thread(
            maintenance_scheduler.send_notification,
            subject, body_html, push_message=push_message, priority=priority, tags=tags, job_id=job_id, level=level, kind=kind,
        )
        if result["email"] or result["push"]:
            log.info(f"[Job {job_id}] {event} alert sent (email={result['email']}, push={result['push']})")
            return True   # 2026-12-20 (F8, register 296): True = told on at least one channel (callers may ignore it)
        log.warning(f"[Job {job_id}] {event} alert NOT sent on either channel")
    except Exception as e:
        log.warning(f"[Job {job_id}] {event} alert failed (non-fatal): {e}")
    return False


def _missing_rooms_italian(job, min_missing: int = 2) -> list:
    """Italian names of the core rooms no final scene shows ([] when the job has no scenes yet). The ONE caller-side wrapper of
    listing_scraper.missing_core_rooms: the alerts and the operator page use it, nobody recomputes."""
    try:
        import listing_scraper as _ls
        cfg = (job or {}).get("scenes_config") or []
        if not cfg:
            return []
        return [_ls.CATEGORY_ITALIAN_LABELS.get(c, c) for c in _ls.missing_core_rooms([s.get("category") for s in cfg], min_missing)]
    except Exception:
        return []


def _auto_start_on() -> bool:
    import auto_start
    return bool(auto_start.enabled())


async def _notify_new_agency_setup(agency_id: str, job_id: str):
    """2026-11-19 (Michele): ONE notice per new partner agency: its pronunciation is to be validated and its first logo may be missing.
    Warns only, never blocks the job. Best-effort: never raises."""
    try:
        import agency_pronunciation as _ap
        ag = cost_model.get_agency(agency_id)
        if not _ap.needs_validation(ag) or ag.get("setup_notified"):
            return
        cost_model.mark_agency_setup_notified(agency_id)
        has_logo = bool(ag.get("logo_path")) and not ag.get("logo_hidden")
        logo_txt = "il logo e' presente" if has_logo else "<b>il logo manca</b>: il video esce con la sola etichetta AI finche' non ne arriva uno"
        await _notify_operator(
            job_id, "New agency", subject=f"Nuova agenzia da validare: {ag['name']}",
            body_html=f"<p>E' arrivata una nuova agenzia: <b>{ag['name']}</b>.</p>"
                      f"<p>Pronuncia proposta: <b>{_ap.effective(ag)}</b> (non validata); {logo_txt}.</p>"
                      f"<p>Finche' la pronuncia non e' validata il rilascio automatico dei suoi video e' fermo; il rilascio manuale resta possibile.</p>"
                      f"<p>Valida la pronuncia dalla dashboard (Stato operativo). Job ID: {job_id}</p>",
            push_message=f"Nuova agenzia {ag['name']}: valida la pronuncia" + ("" if has_logo else " (logo mancante)"), tags=["office"])
    except Exception as e:
        log.warning(f"[Job {job_id}] new-agency notice failed (non-fatal): {e}")


def _agencies_pending_payload() -> list:
    """The agencies waiting for the operator (dashboard card): name as received, the pronunciation that would be spoken now, logo status."""
    import agency_pronunciation as _ap
    out = []
    for a in cost_model.list_agencies():
        if _ap.needs_validation(a):
            out.append({"agency_id": a["agency_id"], "name": a["name"], "proposal": _ap.effective(a),
                        "has_logo": bool(a.get("logo_path")) and not a.get("logo_hidden"), "created_at": a.get("created_at")})
    return out


@app.post("/operator/agency/{agency_id}/pronunciation")
async def set_agency_pronunciation_endpoint(agency_id: str, pronunciation: str = Form(...), confirm: str = Form("0")):
    """2026-11-19: stores the pronunciation; confirm=1 also marks it validated (the agency's videos can then be released automatically)."""
    import agency_pronunciation as _ap
    ag = cost_model.get_agency(agency_id)
    if not ag:
        raise HTTPException(status_code=404, detail="Agency not found")
    pron = _ap.clean_pronunciation(pronunciation)
    if not pron:
        raise HTTPException(status_code=400, detail="Pronuncia vuota")
    done = cost_model.set_agency_pronunciation(agency_id, pron, confirm.strip().lower() in ("1", "true", "yes", "on"))
    log.info(f"[Agency {agency_id}] pronunciation set to {pron!r}, validated={done.get('pronunciation_validated')}")
    started = _start_pronunciation_holds(agency_id) if done.get("pronunciation_validated") else []   # block 266: its held videos start
    return {"agency_id": agency_id, "pronunciation": pron, "validated": bool(done.get("pronunciation_validated")), "started_jobs": started}


@app.post("/operator/agency/{agency_id}/listen")
async def listen_agency_pronunciation(agency_id: str, pronunciation: str = Form(...)):
    """2026-11-19: a short sample of how the voice will say this agency name (a few cents of TTS), so the operator validates by ear."""
    import agency_pronunciation as _ap
    ag = cost_model.get_agency(agency_id)
    if not ag:
        raise HTTPException(status_code=404, detail="Agency not found")
    pron = _ap.clean_pronunciation(pronunciation)
    if not pron:
        raise HTTPException(status_code=400, detail="Pronuncia vuota")
    data = await _pronunciation_sample_mp3(pron)
    if not data:
        raise HTTPException(status_code=502, detail="Audio non generato")
    return Response(content=data, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


async def _pronunciation_sample_mp3(pron: str):
    """THE pronunciation sample (operator "Ascolta" and the partner sample call): "Video presentato da <pron>." as mp3 bytes; None on failure."""
    import voice_generation, tempfile
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, "listen.mp3")
        ok = await asyncio.to_thread(voice_generation.generate_speech, f"Video presentato da {pron}.", out)
        if not ok or not os.path.exists(out):
            return None
        return open(out, "rb").read()


# ── 2026-12-15 (block 266, Michele): agency setup through the partner API (profile, pronunciation sample, music previews) ──
# NOT to be released before Relinx agrees (rule 4). The agency is the partner's own agency_external_id.
class AgencyProfileUpdate(BaseModel):
    agency_name: str = None
    pronunciation: str = None
    pronunciation_confirmed: bool = None
    defaults: dict = None


class PronunciationSampleRequest(BaseModel):
    pronunciation: str


def _partner_agency_or_404(partner: dict, agency_external_id: str) -> dict:
    a = cost_model.find_agency_by_partner_ref(partner["partner_id"], agency_external_id)
    if not a:
        raise HTTPException(status_code=404, detail="Agency not found for your account")
    return a


def _agency_profile_payload(a: dict, agency_external_id: str) -> dict:
    import agency_pronunciation as _ap, video_assembly
    pres = _normalise_presentation(a.get("presentation"))
    tracks = _music_tracks()
    return {
        "agency_external_id": agency_external_id,
        "agency_name": a.get("name"),
        "pronunciation": _ap.effective(a),
        "pronunciation_confirmed": not _ap.needs_validation(a),
        "pronunciation_samples_left": _ap.samples_left(a),
        "defaults": {"voice": pres["voice"], "music": pres["music"] or False, "captions": pres["captions"], "font": pres["font"]},
        "music_options": [False, "auto"] + tracks,
        "music_previews": {t: f"https://api.propertyvideostudioai.com/v1/music/{t}" for t in tracks},
        "font_options": sorted(PARTNER_CAPTION_FONTS),   # block 286: the partner list, not every operator font
    }


@app.get("/v1/agencies/{agency_external_id}/profile")
async def get_agency_profile(agency_external_id: str, partner: dict = Depends(get_current_partner)):
    return _agency_profile_payload(_partner_agency_or_404(partner, agency_external_id), agency_external_id)


@app.put("/v1/agencies/{agency_external_id}/profile")
async def put_agency_profile(agency_external_id: str, body: AgencyProfileUpdate, partner: dict = Depends(get_current_partner)):
    """Creates the agency when new (agency_name required), saves its pronunciation, its confirmation and its defaults. A confirmation starts
    the agency's videos waiting for it. Every check comes BEFORE anything is saved (422 = nothing changed)."""
    import agency_pronunciation as _ap
    a = cost_model.find_agency_by_partner_ref(partner["partner_id"], agency_external_id)
    if not a and not str(body.agency_name or "").strip():
        raise HTTPException(status_code=422, detail="agency_name is required for a new agency")
    if body.defaults is not None:
        bad = _partner_presentation_error(body.defaults) if isinstance(body.defaults, dict) else "defaults must be an object"
        if bad:
            raise HTTPException(status_code=422, detail=bad.replace("presentation", "defaults"))
    pron = None
    if body.pronunciation is not None:
        pron = _ap.clean_pronunciation(body.pronunciation)
        if not pron:
            raise HTTPException(status_code=422, detail="pronunciation is empty")
    if not a:
        a = cost_model.create_agency_for_partner(body.agency_name.strip(), partner["partner_id"], agency_external_id)
    if body.defaults is not None:
        a = cost_model.set_agency_presentation(a["agency_id"], _normalise_presentation(body.defaults))
    started = []
    if pron is not None or body.pronunciation_confirmed is not None:
        confirmed = (not _ap.needs_validation(a)) if body.pronunciation_confirmed is None else bool(body.pronunciation_confirmed)
        a = cost_model.set_agency_pronunciation(a["agency_id"], pron or _ap.effective(a), confirmed)
        if confirmed:
            started = _start_pronunciation_holds(a["agency_id"])
    log.info(f"[Agency {a['agency_id']}] profile saved by partner {partner['partner_id']} (confirmed={not _ap.needs_validation(a)}, started={started})")
    return _agency_profile_payload(a, agency_external_id)


@app.post("/v1/agencies/{agency_external_id}/pronunciation/sample")
async def agency_pronunciation_sample(agency_external_id: str, body: PronunciationSampleRequest, partner: dict = Depends(get_current_partner)):
    """A short mp3 of how the voice says the agency name. At most agency_pronunciation.MAX_SAMPLES per agency (a few cents of voice each)."""
    import agency_pronunciation as _ap
    a = _partner_agency_or_404(partner, agency_external_id)
    pron = _ap.clean_pronunciation(body.pronunciation)
    if not pron:
        raise HTTPException(status_code=422, detail="pronunciation is empty")
    if _ap.samples_left(a) <= 0:
        raise HTTPException(status_code=429, detail=f"Sample limit reached ({_ap.MAX_SAMPLES} per agency): save the pronunciation without listening, or contact us")
    data = await _pronunciation_sample_mp3(pron)
    if not data:
        raise HTTPException(status_code=502, detail="Audio sample not generated, please retry")
    cost_model.count_agency_sample(a["agency_id"])
    return Response(content=data, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


@app.get("/v1/music/{track}")
async def partner_music_preview(track: str, partner: dict = Depends(get_current_partner)):
    """The mp3 of a background music track, so the agency can choose one."""
    if track not in _music_tracks():
        raise HTTPException(status_code=404, detail="Unknown track")
    return FileResponse(str(_music_dir() / f"{track}.mp3"), media_type="audio/mpeg")


async def _send_new_partner_job_alert(job_id: str):
    """
    Backlog item 48: alerts the operator by email when a new job arrives
    from a CRM partner, so there's no need to poll the job list manually.
    Reuses communication.py's generic send_custom_email() -- NOT
    maintenance_scheduler.send_maintenance_alert(), whose cooldown logic
    exists to suppress repeated maintenance errors, the wrong semantics
    for "alert me on every new job". Reuses the SAME recipient list as
    maintenance alerts (load_alert_emails()) rather than a separate
    config mechanism. Best-effort: never raises, a failed alert email
    must not break job creation.
    """
    job = JOBS.get(job_id)
    if not job:
        return
    try:
        import maintenance_scheduler
        _mr = _missing_rooms_italian(job)
        subject = f"Nuovo job da {job.get('source', 'partner')}: {job.get('property_name', 'Property')}"
        body_html = (
            f"<p>È arrivato un nuovo job da {job.get('source', 'partner')}.</p>"
            f"<p><b>Immobile:</b> {job.get('property_name', 'Property')}<br>"
            f"<b>External ref:</b> {job.get('external_ref', 'N/A')}<br>"
            f"<b>Job ID:</b> {job_id}</p>"
            + ("<p>La generazione parte da sola: ti avviso solo se serve il tuo intervento e quando il video e' pronto da rilasciare.</p>"
               if _auto_start_on() else "<p>Apri l'app per rivedere scene e narrazione prima di generare il video.</p>")
            + (f"<p><b>Attenzione:</b> tra le scene non ci sono: {', '.join(_mr)}. Il job prosegue; controllalo prima di rilasciarlo.</p>" if _mr else "")
        )
        push_message = (f"{job.get('property_name', 'Property')} - in coda, parte da solo" if _auto_start_on()
                        else f"{job.get('property_name', 'Property')} - in attesa di revisione")
        result = await asyncio.to_thread(maintenance_scheduler.send_notification, subject, body_html,
                                          push_message=push_message, tags=["inbox_tray"], job_id=job_id, level="info")
        if result["email"] or result["push"]:
            log.info(f"[Job {job_id}] New-job alert sent (email={result['email']}, push={result['push']})")
        else:
            log.warning(f"[Job {job_id}] New-job alert NOT sent on either channel")
    except Exception as e:
        log.warning(f"[Job {job_id}] New-job alert failed (non-fatal): {e}")


async def run_reassemble_only(job_id: str):
    """Reassembles the final video from whatever clips currently exist for
    this job's scenes_config, in order. Does not regenerate anything —
    pure assembly step, using each scene's stable scene_id to find its clip.
    """
    def update(status, progress, message):
        JOBS[job_id].update({"status": status, "progress": progress, "message": message})
        status_log.note_phase(JOBS[job_id], status, message)   # 2026-12-11 (T-V1, block 239): phase timing, never raises
        _save_job(job_id)
        log.info(f"[Job {job_id}] {progress}% — {message}")


    try:
        job = JOBS[job_id]
        job_dir = JOBS_DIR / job_id
        scenes_config = job.get("scenes_config", [])
        if job.pop("delivery_blocked", None):   # Opus PR 27 note 1: a new assembly (e.g. after the low-resolution scenes were redone) is checked again at release
            log.info(f"[Job {job_id}] delivery block cleared: the video is assembled again and will be checked at the next release")
        try:   # 2026-12-03 (block 149): a partner video released before delivered copies existed: keep what was delivered BEFORE it is overwritten
            if _sync_delivery_state(job_id, job):
                _save_job(job_id)
        except Exception as e:
            log.warning(f"[Job {job_id}] delivered copy of the released video failed (non-fatal): {e}")


        update("running", 85, "Riassemblaggio video finale…")



        clip_paths  = []
        audio_paths = []
        missing_clips = []
        for scene_idx, scene in enumerate(scenes_config):
            sid = scene.get("scene_id")
            clip_path  = job_dir / "clips" / f"{sid}.mp4"
            audio_path = job_dir / "audio" / f"{sid}.mp3"


            # FALLBACK: some jobs predate the scene_id architecture and
            # only have legacy scene_NNN.mp4 / scene_NNN.mp3 files. If the
            # scene_id-named file isn't found, fall back to the legacy
            # index-based name — and self-heal by copying it to the new
            # scene_id name, so this fallback is never needed again for
            # this job on future reassembly calls.
            import clip_provenance as _cp
            _legacy_ok = _cp.legacy_allowed(job_dir)   # 2026-11-30: off once ids are frozen (the position no longer says which clip is whose)
            if _legacy_ok and not clip_path.exists():
                legacy_clip = job_dir / "clips" / f"scene_{scene_idx:03d}.mp4"
                if legacy_clip.exists():
                    shutil.copy2(str(legacy_clip), str(clip_path))
                    log.info(f"[Job {job_id}] Migrated legacy clip scene_{scene_idx:03d}.mp4 → {sid}.mp4")


            if _legacy_ok and not audio_path.exists():
                legacy_audio = job_dir / "audio" / f"scene_{scene_idx:03d}.mp3"
                if legacy_audio.exists():
                    shutil.copy2(str(legacy_audio), str(audio_path))
                    log.info(f"[Job {job_id}] Migrated legacy audio scene_{scene_idx:03d}.mp3 → {sid}.mp3")


            if not clip_path.exists():
                # 2026-10-28 (P1): the old code dropped the scene silently: it vanished from the video while the voice kept
                # talking about it (job cc33f8af). Now collected and the job stops below.
                log.warning(f"[Job {job_id}] Missing clip for scene {sid} (index {scene_idx}) — assembly will not run")
                missing_clips.append(scene_idx)
                continue
            clip_paths.append(str(clip_path))
            audio_paths.append(str(audio_path) if audio_path.exists() else None)


        if missing_clips:
            raise _MissingClips(missing_clips)
        if not clip_paths:
            raise RuntimeError("Nessuna clip disponibile per l'assemblaggio")

        _pres0 = _job_presentation(job)
        if job.get("narration_stale") and not _pres0["voice"]:
            # 2026-12-14 (block 254): voice off: no rewrite (nothing paid); the mark stays for when the voice is turned on again
            log.info(f"[Job {job_id}] narration rewrite skipped: the presentation has no voice")
        elif job.get("narration_stale"):
            # 2026-12-03 (block 146): scenes reordered / photo replaced on an anchored job: the voice follows the new order BEFORE the assembly (after the clip check:
            # nothing is spent when a clip is missing).
            # A failure goes to the existing "reassembly failed" path below: the previous video stays, the operator is told, the mark stays.
            update("running", 85, "Riscrivo la narrazione per il nuovo ordine delle scene…")
            _why = await _rewrite_anchored_narration(job_id)
            if _why:
                raise _NarrationNotRewritten(_why)
            update("running", 88, "Riassemblaggio video finale…")


        # 2026-10-23 (Patch J, backlog 82): anchor-driven timeline. Only when the job carries one, every scene has its clip
        # (a missing clip would shift the targets) and the scene count is the one the timeline was calculated for.
        _targets = None
        _tl = job.get("timeline") if _job_presentation(job)["voice"] else None   # 2026-12-14 (block 255): no voice = classic 5 s clips (an old timeline may be stale)
        if _tl and _tl.get("mode") == "anchored":
            _t = _tl.get("targets") or []
            if len(_t) == len(scenes_config) == len(clip_paths):
                _targets = [float(x) for x in _t]
                log.info(f"[Job {job_id}] Anchor-driven timeline: clip targets {_targets}")
            else:
                log.warning(f"[Job {job_id}] Anchor-driven timeline NOT applied: {len(_t)} targets, {len(scenes_config)} scenes, "
                            f"{len(clip_paths)} clips -> normal assembly")

        output_path = str(job_dir / f"{job.get('property_name','Property').replace(' ','_')}_final.mp4")
        # 2026-07-22 (backlog item 7): resolve this job's client logo, if
        # any, from the shared agency record -- reads job["agency_id"]
        # (already set at creation, see backlog item 39), no separate
        # per-job logo field needed.
        _logo_path = None
        _job_agency_id = job.get("agency_id")
        if _job_agency_id:
            _agency = cost_model.get_agency(_job_agency_id)
            # 2026-11-02: agency flag logo_hidden = no logo on the video (file stays)
            if _agency and _agency.get("logo_path") and not _agency.get("logo_hidden") and os.path.exists(_agency["logo_path"]):
                _logo_path = _agency["logo_path"]
        from video_assembly import assemble_property_video
        ok = await asyncio.to_thread(
            assemble_property_video,
            scenes_config=scenes_config,
            video_clip_paths=clip_paths,
            audio_paths=audio_paths,
            image_paths=clip_paths,
            output_path=output_path,
            property_name=job.get("property_name", "Property"),
            transition_style=job.get("transition_style", "fade"),
            output_format=job.get("output_format", "landscape"),
            logo_path=_logo_path,
            show_captions=_job_presentation(job)["captions"],  # 2026-10-08: default OFF; 2026-12-14 (block 253): the job's presentation
            caption_font=_job_presentation(job)["font"],   # 2026-12-15 (block 264)
            scene_target_secs=_targets,   # 2026-10-23 (Patch J): None for every job without an anchor-driven timeline
        )
        if not ok:
            raise RuntimeError("Assemblaggio fallito")


        # Apply narration audio if this job has a single continuous
        # narration track — this is what makes "narration changed but
        # video durations unchanged" work correctly: reassembly still
        # runs and picks up the LATEST narration file every time.
        # 2026-12-14 (block 253): the job's presentation decides: voice off = no narration track even if one exists; music = a bed under it, or alone
        _pres = _job_presentation(job)
        narration_path = job.get("narration_path") if _pres["voice"] else None
        if narration_path and not os.path.exists(narration_path):
            narration_path = None
        _music = _music_path(_pres["music"])
        if _pres["music"] and not _music:
            # 2026-12-14 (block 257, Michele: a silent video is allowed): the video is made without music and the operator is told once per assembly
            log.warning(f"[Job {job_id}] music track {_pres['music']!r} not found in {_music_dir()}: video without music")
            await _notify_operator(job_id, "Music track missing",
                subject=f"Brano non trovato, video montato senza musica: {job.get('property_name') or job_id}",
                body_html=f"<p>Il brano <b>{_pres['music']}</b> scelto per {job.get('property_name') or job_id} non è nella cartella musica del server: "
                          f"il video è stato montato senza musica.</p><p>Job ID: {job_id}</p>",
                push_message=f"Brano {_pres['music']} mancante: {job.get('property_name') or job_id} senza musica", tags=["warning"])
        if narration_path or _music or not _pres["voice"]:   # block 257: a video without voice gets the same pads (and a silent track) even with no music
            update("running", 95, "Applying narration audio…" if narration_path else ("Applying music…" if _music else "Silent audio track…"))
            await asyncio.to_thread(_overlay_narration_audio, output_path, narration_path, job.get("transition_style", "fade"), _music)
            log.info(f"[Job {job_id}] Audio applied: narration {narration_path}, music {_music}")

        # 2026-12-17 (block 272, Michele): option "also vertical": the SAME assembly on the same clips, timeline, texts and logo, on a 9:16
        # canvas (each landscape clip centre cropped), then the same audio. Zero cost. A failure here never touches the landscape video.
        job["output_path_vertical"] = None
        # review (block 272): never on a partner job: the second assembly would delay the partner's release and webhook (rule 4)
        if _pres["vertical"] and job.get("output_format", "landscape") == "landscape" and not job.get("partner_id"):
            vertical_path = output_path[:-len(".mp4")] + "_9x16.mp4"
            try:
                update("running", 97, "Versione verticale 9:16…")
                ok_v = await asyncio.to_thread(
                    assemble_property_video,
                    scenes_config=scenes_config, video_clip_paths=clip_paths, audio_paths=audio_paths, image_paths=clip_paths,
                    output_path=vertical_path, property_name=job.get("property_name", "Property"),
                    transition_style=job.get("transition_style", "fade"), output_format="portrait", logo_path=_logo_path,
                    show_captions=_pres["captions"], caption_font=_pres["font"], scene_target_secs=_targets,
                    vertical_style=True,   # 2026-12-18 (block 287): the new 9:16 style only on this copy
                )
                if not ok_v:
                    raise RuntimeError("assemblaggio 9:16 fallito")
                if narration_path or _music or not _pres["voice"]:
                    await asyncio.to_thread(_overlay_narration_audio, vertical_path, narration_path, job.get("transition_style", "fade"), _music)
                job["output_path_vertical"] = vertical_path
                log.info(f"[Job {job_id}] Vertical 9:16 copy made: {vertical_path}")
            except Exception as e:
                log.warning(f"[Job {job_id}] vertical 9:16 copy NOT made ({e}): the landscape video is unchanged", exc_info=True)
                try:
                    await _notify_operator(job_id, "Vertical copy failed",
                        subject=f"Versione 9:16 non creata: {job.get('property_name') or job_id}",
                        body_html=f"<p>La versione verticale non è stata creata ({str(e)[:200]}). Il video orizzontale è pronto.</p><p>Job ID: {job_id}</p>",
                        push_message=f"9:16 non creato: {job.get('property_name') or job_id}", tags=["warning"])
                except Exception as e2:
                    log.warning(f"[Job {job_id}] vertical-failure notification failed (non-fatal): {e2}")

        job["output_path"] = output_path
        if _has_delivered_copy(job) and job.get("released"):
            # 2026-12-03 (block 149): a new version of a delivered video waits for a release; the partner keeps the old one. Said here directly
            # (a fresh assembly IS a new version); _sync_delivery_state covers the paths where the file may have been rewritten without this line.
            job["released"] = False
            _RELEASE_NOTIFIED.discard(job_id)   # manual release mode: the operator is told again that this NEW version is ready
        job["awaiting_scenes"] = []  # 2026-10-08: clear QC-wait data once the job is finished (was never cleared, left stale on done jobs)
        update("done", 100, "Video pronto per il download")
        _warm_previews(job_id, include_final=True)   # 2026-10-27: light copies ready before anybody opens them
        # 2026-10-02: webhook "completed" spostato su /jobs/{id}/release


    except _NarrationNotRewritten as nn:
        # 2026-12-03 (review of the narration re-sync): never "failed" and never a partner webhook for this; the mark stays for a retry
        _job = JOBS[job_id]
        try:
            _had_video = bool(_job.get("output_path")) and Path(_job["output_path"]).exists()
        except Exception:
            _had_video = False
        _msg = f"Narrazione non riscritta per il nuovo ordine ({str(nn)[:150]}): " + ("resta il video precedente" if _had_video else "video non montato")
        log.warning(f"[Job {job_id}] {_msg}")
        _log_rework_event(_job, "reassembly_failed", [], _msg)
        _job.update({"status": "done" if _had_video else "awaiting_approval", "message": _msg})
        _rwp.flag(_job, _msg, "narration_not_rewritten")
        _save_job(job_id)
        try:
            await _notify_operator(job_id, "Narration not rewritten", subject=f"Narrazione non riscritta: {_job.get('property_name') or job_id}",
                                   body_html=f"<p>{_msg}.</p><p>Job {job_id}. Riprova con «Rigenera solo audio».</p>", push_message=_msg, tags=["warning"])
        except Exception as e2:
            log.warning(f"[Job {job_id}] narration-not-rewritten notification failed (non-fatal): {e2}")
    except _MissingClips as mc:
        job = JOBS[job_id]
        job["awaiting_scenes"] = _awaiting_payload([], [], mc.scenes)
        update("awaiting_approval", 75,
               f"Assemblaggio non eseguito: clip mancante per le scene {mc.scenes}. Rifai queste scene dalla revisione.")
        try:
            if await _notify_operator(
                job_id, "Clip missing",
                subject=f"Clip mancanti: {job.get('property_name') or job_id}",
                body_html=f"<p>Assemblaggio fermato: nessuna clip per le scene {mc.scenes}.</p><p>Job {job_id}.</p>",
                push_message=f"{job.get('property_name') or job_id} - clip mancanti {mc.scenes}", tags=["warning"],
            ):
                return list(mc.scenes)   # 2026-12-20 (F8, register 296): told to the operator; the caller leaves them out of the rework mail
        except Exception as e2:
            log.warning(f"[Job {job_id}] Missing-clips notification failed (non-fatal): {e2}")
    except Exception as e:
        log.error(f"[Job {job_id}] reassembly failed: {e}", exc_info=True)
        _job = JOBS[job_id]
        try:
            _had_video = bool(_job.get("output_path")) and Path(_job["output_path"]).exists()
        except Exception:
            _had_video = False
        if _had_video:
            # 2026-11-16 (Michele): a reassembly that fails when a final video already exists (after a rework) leaves the job as it was
            _msg = f"Riassemblaggio non riuscito ({str(e)[:120]}): resta il video precedente"
            try:
                _sync_delivery_state(job_id, _job)   # 2026-12-03: the file may have been rewritten before the error: then it waits for a release
            except Exception:
                pass
            _log_rework_event(_job, "reassembly_failed", [], repr(e))
            _job.update({"status": "done", "message": _msg})
            _rwp.flag(_job, _msg, "reassembly_failed")
            _save_job(job_id)
            try:
                await _notify_operator(job_id, "Reassembly failed", subject=f"Riassemblaggio non riuscito: {_job.get('property_name') or job_id}",
                                       body_html=f"<p>{_msg}.</p><p>Job {job_id}.</p>", push_message=_msg, tags=["warning"])
            except Exception as e2:
                log.warning(f"[Job {job_id}] Reassembly-failed notification failed (non-fatal): {e2}")
        else:
            JOBS[job_id].update({"status": "failed", "message": f"Errore assemblaggio: {str(e)[:200]}"})
            _save_job(job_id)
            await _send_partner_webhook(job_id, "failed")
    finally:
        _release_job_lock(job_id)


def _delivery_block_reason(job_id: str, job: dict):
    """2026-11-11 (Michele): on a production instance a video that is not 1080p never reaches the partner. None = may be released.
    2026-12-03 (blocks 155-156): the resolution is chosen per job (360p / 720p upscaled to 1080p / 1080p). EVERY clip of the current scenes is measured
    (before, only the first file of clips/, which could be an old clip of a replaced scene): one clip under 1080p (a failed upscale, a 360p job) blocks.
    No clip measurable -> the old rule (the job's field, else the date). The 360p test instance is never blocked; manual / link jobs (no partner) are
    never blocked: their resolution is the operator's own choice."""
    if luma_resolution() == "360p" or job.get("source") != "relinx":
        return None
    import listing_registry as _lr
    import clip_provenance
    low, measured, unknown = [], 0, []
    for i, sc in enumerate(job.get("scenes_config") or []):
        p = clip_provenance.clip_file_for_scene(JOBS_DIR / job_id, i, (sc or {}).get("scene_id"))
        side = _lr.short_side_of(p) if p else None
        if side:
            measured += 1
            if _lr.rank(_lr.res_class(side)) < _lr.rank("1080p"):
                low.append(f"{i + 1} ({_lr.res_class(side)})")
        else:
            unknown.append(str(i + 1))
    if measured and unknown:   # review of block 155: a clip that cannot be measured is never taken as 1080p
        low += [f"{n} (non misurabile)" for n in unknown]
    if low:
        return ("Clip non a 1080p nelle scene " + ", ".join(low) + ": il video non viene consegnato al partner. "
                "Se era un ingrandimento non riuscito, rifai quelle scene.")
    if measured:
        return None
    res, _src = _lr.resolution_of(JOBS_DIR / job_id, job)
    if _lr.rank(res) >= _lr.rank("1080p"):
        return None
    return f"Il video e' a {res}, non a 1080p: non viene consegnato al partner."


@app.post("/jobs/{job_id}/reject")
async def reject_job(job_id: str, note: str = Form(""), reason: str = Form("")):
    """2026-11-16 (Michele): the operator refuses a finished video instead of releasing it. The job becomes "failed" with the public code
    rejected_by_operator, the partner gets the "failed" webhook, nothing is deleted (keep=True, files stay). The note is INTERNAL only."""
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.get("released") or _has_delivered_copy(job):   # 2026-12-03: an update of a delivered video is not rejected: the delivered one stays valid
        raise HTTPException(status_code=400, detail="Job already released: it cannot be rejected any more")
    # 2026-12-15 (block 268, Michele): a partner DRAFT can be refused too, before anything is generated: the partner gets "failed" with
    # input_not_suitable and the sentence of the reason chosen (partner_messages.DRAFT_REJECT_REASONS). Same lock, same webhook, files kept.
    is_draft = job.get("status") == "draft" and job.get("source") == "relinx"
    if is_draft and reason not in partner_messages.DRAFT_REJECT_REASONS:
        raise HTTPException(status_code=400, detail=f"Motivo mancante o sconosciuto: {sorted(partner_messages.DRAFT_REJECT_REASONS)}")
    if job.get("status") not in ("done", "awaiting_approval") and not is_draft:
        raise HTTPException(status_code=400, detail=f"Job not ready to reject (status: {job.get('status')})")
    if not _acquire_job_lock(job_id, "reject"):
        lock = _job_lock_status(job_id)
        raise HTTPException(status_code=409, detail=f"Job is busy ({lock.get('operation')})")
    try:
        note = (note or "").strip()[:500]
        if job.get("status") != ("draft" if is_draft else job.get("status")):   # the draft started meanwhile (auto start): not refused
            raise HTTPException(status_code=409, detail="La bozza e' appena partita: non si puo' piu' rifiutare come bozza.")
        job.update({"status": "failed", "failure_code": "rejected_by_operator", "operator_note": note,
                    "rejected_at": datetime.utcnow().isoformat(), "keep": True,
                    "message": "Rifiutato dall'operatore" + (": " + note if note else "")})
        if is_draft:
            job.update({"failure_code": "rejected_draft", "reject_reason": reason,
                        "failure_public_message": partner_messages.DRAFT_REJECT_REASONS[reason],
                        "message": f"Bozza rifiutata dall'operatore ({reason})" + (": " + note if note else "")})
        job.pop("needs_operator", None)
        _save_job(job_id)
        if job.get("source") == "relinx":
            await _send_partner_webhook(job_id, "failed")
    finally:
        _release_job_lock(job_id)
    return {"job_id": job_id, "status": "failed", "failure_code": job.get("failure_code"), "partner_notified": job.get("source") == "relinx"}


@app.post("/jobs/{job_id}/release")
async def release_job(job_id: str, force: bool = False):
    """2026-10-02: operatore conferma che il video e pronto -- per ogni job;
    per uno Relinx, questo e il momento in cui parte il webhook al partner."""
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    job = JOBS[job_id]
    if job["status"] != "done":
        raise HTTPException(status_code=400, detail=f"Job not ready to release (status: {job['status']})")
    if job.get("released"):
        raise HTTPException(status_code=400, detail="Job already released")
    _why = None if force else _delivery_block_reason(job_id, job)
    if _why:
        if not job.get("delivery_blocked"):
            job["delivery_blocked"] = _why
            _save_job(job_id)
            try:
                await _notify_operator(job_id, "Delivery blocked", subject=f"Consegna bloccata: {job.get('property_name') or job_id}",
                                       body_html=f"<p>{_why}</p><p>Job {job_id}. Per consegnarlo comunque: POST /jobs/{job_id}/release?force=1.</p>",
                                       push_message=f"Consegna bloccata ({_why})", tags=["warning"])
            except Exception as e:
                log.warning(f"[Job {job_id}] delivery-block notification failed (non-fatal): {e}")
        raise HTTPException(status_code=409, detail=_why + " Per consegnarlo comunque: release?force=1.")
    if job.get("source") == "relinx":
        # 2026-12-03 (block 149): what the partner sees and downloads from now on, until the next release. Under the job lock (the release
        # button and the automatic release must not copy at the same time, nor a reassembly start meanwhile), in a thread (a large file).
        if not _acquire_job_lock(job_id, "release"):
            raise HTTPException(status_code=409, detail=f"Job is busy ({_job_lock_status(job_id).get('operation')})")
        try:
            if job.get("released") or job.get("status") != "done":
                raise HTTPException(status_code=400, detail="Job already released or not ready")
            if not await asyncio.to_thread(_deliver_copy, job_id, job):
                raise RuntimeError("final video missing")
        except HTTPException:
            raise
        except Exception as e:
            log.error(f"[Job {job_id}] delivered copy failed: {e}")
            raise HTTPException(status_code=500, detail=f"Copia del video da consegnare non riuscita ({type(e).__name__}): nulla e' stato consegnato.")
        finally:
            _release_job_lock(job_id)
    job["released"] = True
    if not job.get("released_at"):   # 2026-12-03: the FIRST release stays the delivery time (kpi_stats); a later version has delivered_at
        job["released_at"] = datetime.utcnow().isoformat()   # 2026-12-02 (block 132): the release leaves no status change; kpi_stats.step_times reads it
    _save_job(job_id)
    if job.get("source") == "relinx":
        await _send_partner_webhook(job_id, "completed")
    return {"job_id": job_id, "released": True, "partner_notified": job.get("source") == "relinx"}




# ══════════════════════════════════════════════════════════════════════════════
# Batch redo (NEW SOLID JOB MODEL) — multiple scenes, one locked operation,
# one reassembly. Replaces the legacy /rework endpoint below for the main
# "Genera video" button's rework path (2026-07-16 migration). Until 2026-10-22
# this duplicated run_redo_scene's per-scene steps; all three redo runners now
# share ONE engine (scene_rework.redo_scenes via _run_redo).
# ══════════════════════════════════════════════════════════════════════════════


@app.post("/jobs/{job_id}/scenes/redo-audio-only")
async def redo_audio_only(
    job_id: str,
    background_tasks: BackgroundTasks,
    scene_ids: str = Form(...),
):
    """2026-07-23: regenerates ONLY the TTS audio for the given scenes,
    reusing their existing video clips untouched -- no Luma/Veo cost at
    all, just the cheap ElevenLabs charge. Built for fixing or testing
    audio timing (e.g. the lead/trail buffer) without paying to
    regenerate video that was already fine."""
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    job = JOBS[job_id]

    if job.get("status") not in ("done", "failed", "awaiting_approval"):
        raise HTTPException(
            status_code=400,
            detail=f"Job must be completed before an audio-only rework (current status: {job.get('status')})"
        )

    try:
        ids = json.loads(scene_ids)
        if not isinstance(ids, list):
            raise ValueError("scene_ids must be a JSON array")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid payload: {e}")

    # 2026-11-19: anchored jobs have ONE aligned narration and no per-scene voiceover (this path used to do nothing for them):
    # route to the same revoice as POST /narration/revoice-anchored, whatever scenes were selected. Same job_id answer, so the UI polls as before.
    _route = _audio_only_route(job, ids)
    if _route == "revoice":
        return await revoice_anchored(job_id, background_tasks)
    if _route == "none":
        raise HTTPException(status_code=400, detail="Seleziona almeno una scena da rigenerare")

    if not _acquire_job_lock(job_id, f"audio-only redo {len(ids)} scene(s)"):
        lock = _job_lock_status(job_id)
        raise HTTPException(
            status_code=409,
            detail=f"Job is currently being modified ({lock.get('operation')}) -- please wait and try again."
        )

    _clear_old_stop(job_id)
    job["status"]  = "running"
    job["message"] = f"Rework audio: rigenerazione di {len(ids)} scena/e in corso..."
    _save_job(job_id)

    background_tasks.add_task(run_redo_audio_only, job_id=job_id, scene_ids=ids)
    return {"job_id": job_id, "status": "running", "scenes_to_redo": ids}


@app.post("/jobs/{job_id}/scenes/redo-batch")
async def redo_scenes_batch(
    job_id: str,
    background_tasks: BackgroundTasks,
    scenes_config: str = Form(...),
    redo_scene_ids: str = Form(...),
    new_images: list[UploadFile] = File(default=[]),
    new_image_indices: list[str] = Form(default=[]),
    transition_style: str = Form(None),
    force_rework: str = Form(None),
    rework_reasons: str = Form(None),   # 2026-12-17 (PREV-4): {scene_id: code or {"code","note"}} chosen by the operator; optional
):
    """
    Batches multiple scene redos into ONE locked operation with ONE final
    reassembly, and persists the FULL current scene list (captions/voiceover
    for every scene, not just the ones being redone) -- matching what the
    legacy endpoint did, but in-place in this job's own directory with no
    sibling job ever created.
    """
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    job = JOBS[job_id]

    # SAFETY NET (2026-07-17 fix): the frontend has a known pre-existing gap
    # where a freshly-created draft job's currentJobStatus can incorrectly
    # read as not-draft, misrouting a narration-triggered duration change
    # into a rework call for a job that was never actually generated. The
    # legacy /rework endpoint always caught this with a clear error; this
    # endpoint didn't, and would silently misprocess a draft job as if it
    # were a rework. Restoring that same guard here.
    if job.get("status") not in ("done", "failed", "awaiting_approval"):
        raise HTTPException(
            status_code=400,
            detail=f"Job must be completed before rework (current status: {job.get('status')})"
        )

    try:
        new_scenes_config = json.loads(scenes_config)
        redo_ids = json.loads(redo_scene_ids)
        if not isinstance(new_scenes_config, list) or not isinstance(redo_ids, list):
            raise ValueError("scenes_config and redo_scene_ids must be JSON arrays")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid payload: {e}")

    if not _acquire_job_lock(job_id, f"batch redo {len(redo_ids)} scene(s)"):
        lock = _job_lock_status(job_id)
        raise HTTPException(
            status_code=409,
            detail=f"Job is currently being modified ({lock.get('operation')}) — please wait and try again."
        )

    try:
        new_scenes_config = _ensure_scene_ids(new_scenes_config)
        if _anchored_list_change(job, new_scenes_config, []) == "rewrite":
            # 2026-12-04 (blocks 164-166): the rewritten narration needs the room of every scene. An ADDED scene (not a replacement, which inherits it)
            # must bring a recognised room: refused BEFORE any photo is saved or any clip is paid.
            from listing_scraper import CATEGORIES as _CATS
            _old_ids = {(sc or {}).get("scene_id") for sc in (job.get("scenes_config") or [])}
            _no_room = [i + 1 for i, sc in enumerate(new_scenes_config) if isinstance(sc, dict) and sc.get("scene_id") not in _old_ids
                        and not sc.get("replaces") and sc.get("category") not in _CATS]
            if _no_room:
                raise HTTPException(status_code=409, detail=(
                    f"Stanza non riconosciuta per la scena nuova {', '.join(map(str, _no_room))}: la narrazione allineata va riscritta e ha bisogno della stanza. "
                    "Aspetta la fine dell'analisi della foto o usa una foto piu' chiara."))
        if _anchored_list_change(job, new_scenes_config, []) == "count":
            raise HTTPException(status_code=409, detail=(
                "Questo video ha la narrazione allineata alle scene: puo' avere da 5 a 7 scene. "
                "Per cambiare una foto usa «Sostituisci foto»."))

        job_dir = JOBS_DIR / job_id
        img_dir = job_dir / "images"
        img_dir.mkdir(parents=True, exist_ok=True)
        _photo_ids = []   # 2026-12-03 (block 146): scenes that received a new photo

        # 2026-12-03 (block 152, Michele: the same rule as the automatic selection): a new photo of the other shape than the video (a portrait photo in a
        # landscape video) is refused BEFORE anything is saved; same measure as the job's format vote (photo_format.trimmed_size). Unreadable = checked below.
        _contents = [await u.read() for u in new_images]
        _fmt = job.get("output_format", "landscape")
        for _c, _idx_str in zip(_contents, new_image_indices):
            try:
                _w, _h = _trimmed_dimensions(_c)
            except Exception:
                continue
            if ("portrait" if _h > _w else "landscape") != _fmt:
                try:
                    _n = int(_idx_str) + 1
                except Exception:
                    _n = "?"
                raise HTTPException(status_code=409, detail=(
                    f"La foto nuova della scena {_n} è " + ("verticale" if _fmt == "landscape" else "orizzontale")
                    + " e il video è " + ("orizzontale" if _fmt == "landscape" else "verticale") + ": usa una foto " + ("orizzontale." if _fmt == "landscape" else "verticale.")))

        for upload, content, idx_str in zip(new_images, _contents, new_image_indices):
            try:
                idx = int(idx_str)
                if idx >= len(new_scenes_config):
                    continue
                if len(content) > 20 * 1024 * 1024:
                    log.warning(f"[BatchRedo] New image at index {idx} exceeds 20MB, skipping")
                    continue
                if not _validate_image_bytes(content):
                    log.warning(f"[BatchRedo] New image at index {idx} failed validation, skipping")
                    continue
                # 2026-07-17: normalize to the job's already-established
                # output_format -- inherit, don't re-vote, since this job
                # already has generated scenes locked to a specific canvas
                content = _normalize_photo_to_format(content, job.get("output_format", "landscape"))
                new_scene_id = new_scenes_config[idx]["scene_id"]
                ext = Path(upload.filename).suffix.lower() or ".jpg"
                if upload.content_type == "image/jpeg": ext = ".jpg"
                elif upload.content_type == "image/png":  ext = ".png"
                elif upload.content_type == "image/webp": ext = ".webp"
                dest = img_dir / f"{new_scene_id}{ext}"
                with open(dest, "wb") as f:
                    f.write(content)
                _photo_ids.append(new_scene_id)
                if new_scene_id not in redo_ids:
                    redo_ids.append(new_scene_id)
            except Exception as e:
                log.error(f"[BatchRedo] Failed to save new image at index {idx_str}: {e}")

        valid_ids = {s.get("scene_id") for s in new_scenes_config}
        redo_ids = [rid for rid in redo_ids if rid in valid_ids]
        if not redo_ids and job.get("status") == "awaiting_approval":
            # 2026-12-03 (review): a list change alone would assemble scenes the operator has not approved yet (and, on a first generation,
            # with no previous video to fall back to)
            raise HTTPException(status_code=409, detail="Il video aspetta la revisione delle scene: approva o rifai prima le scene segnalate, poi sposta le scene.")
        if redo_ids:   # 2026-12-03 (Michele): a list change with no clip to make (reassembly only) is not a rework: no budget check
            await _rework_gate(job_id, redo_ids, force=str(force_rework or "").strip().lower() in ("1", "true", "yes"))

        if transition_style:
            job["transition_style"] = transition_style

        import clip_provenance as _cp
        _cp.freeze_ids(job_dir, job.get("scenes_config", []))   # 2026-11-30: bind OLD scenes to their clips BEFORE the new list replaces it
        job["awaiting_scenes"] = _review_list_by_ids(job.get("awaiting_scenes"), job.get("scenes_config"), new_scenes_config)
        new_scenes_config = _keep_scene_fields(job.get("scenes_config"), new_scenes_config)   # 2026-12-02: what the page does not send is not erased
        if _anchored_list_change(job, new_scenes_config, _photo_ids) == "rewrite":
            # 2026-12-03 (block 146): the voice must follow the new order of rooms: run_reassemble_only writes it again before assembling
            job["scene_facts"] = _facts_by_ids(job, new_scenes_config)
            job["narration_stale"] = True
        _qc_ids_before = [str((c or {}).get("scene_id") or "") for c in (job.get("scenes_config") or [])]   # PREV-4 review: qc_results use the OLD order
        job["scenes_config"] = new_scenes_config
        job["total_scenes"]  = len(new_scenes_config)
        _clear_old_stop(job_id)
        job["status"]  = "running"
        job["message"] = f"Rework: rigenerazione di {len(redo_ids)} scena/e in corso…"
        _save_job(job_id)
    except Exception:
        _release_job_lock(job_id)
        raise

    try:
        _reasons = json.loads(rework_reasons) if rework_reasons else None
    except Exception:
        _reasons = None   # a malformed reason never blocks a rework: logged as "non_indicato"
    background_tasks.add_task(run_redo_scenes_batch, job_id=job_id, scene_ids=redo_ids, trigger="manual",
                              reasons=_reasons if isinstance(_reasons, dict) else None, qc_scene_ids=_qc_ids_before)
    return {"job_id": job_id, "status": "running", "scenes_to_redo": redo_ids}


async def run_redo_scenes_batch(job_id: str, scene_ids: list, trigger: str = "manual", reasons: dict = None, qc_scene_ids: list = None):
    """Regenerates MULTIPLE scenes in one locked operation, then reassembles
    once at the end. See redo_scenes_batch() above for context. Thin wrapper:
    see _run_redo()."""
    await _run_redo(job_id, scene_ids, video=True, strict=False, policy=True, label="Rework", trigger=trigger, reasons=reasons,
                    qc_scene_ids=qc_scene_ids)


async def run_redo_audio_only(job_id: str, scene_ids: list):
    """2026-07-23: regenerates ONLY the TTS audio for the given scenes, reusing
    their EXISTING video clips untouched -- no Luma/Veo cost, just the cheap
    ElevenLabs charge. Thin wrapper: see _run_redo() (2026-10-22)."""
    await _run_redo(job_id, scene_ids, video=False, strict=False, policy=True, label="Rework audio")


# ══════════════════════════════════════════════════════════════════════════════
# LEGACY sibling-directory rework model — kept only for any old in-flight jobs.
# Do not build new features on this. Use the endpoints above instead.
# ══════════════════════════════════════════════════════════════════════════════


# 2026-07-21: the legacy /jobs/{id}/rework endpoint (sibling-directory
# model) was removed here, along with run_rework() (see the end of this
# file) -- confirmed via direct grep zero remaining callers in ui.html.
# Fully superseded by /jobs/{id}/scenes/redo-batch.
# ── Pipeline runner ────────────────────────────────────────────────────────────


def _record_actual_cost(job_id, scenes_config, models_used, audio_chars,
                        do_upscale, enable_vision_qc, model_tier, clip_paths=None):
    """Single place that computes and stores a job's actual generation cost
    (2026-10-09). Called when the pipeline pauses at the QC gate AND when it
    finishes without one -- before this, only the second path recorded it."""
    claude_cost_eur = JOBS[job_id].get("claude_usage", {}).get("cost_eur", 0.0)
    from cost_tracker import calculate_actual_cost, format_cost_display
    import clip_provenance
    # 2026-10-26: price each clip by the model that REALLY made it (sidecar), not by the tier name
    used_models = [clip_provenance.used_model_of(clip_provenance.clip_file_for_scene(JOBS_DIR / job_id, i, (sc or {}).get("scene_id")))
                   for i, sc in enumerate(scenes_config or [])]
    # 2026-12-10 (blocks 204-205, 14d49346): a clip this run did not make is not priced, unless a billed generation was left behind (.lost.json,
    # written by video_generation next to the clip it was making). Built from THIS run's clip list, not by probing the folder (stale files).
    video_billed = None
    if clip_paths is not None:
        _clips = JOBS_DIR / job_id / "clips"
        video_billed = [bool((clip_paths[i] if i < len(clip_paths) else None) and Path(clip_paths[i]).exists())
                        or bool(clip_provenance.read_lost(_clips / f"scene_{i:03d}.mp4"))
                        for i in range(len(scenes_config or []))]
    actual = calculate_actual_cost(
        scenes_config, models_used, audio_chars,
        do_upscale=do_upscale, do_vision_qc=enable_vision_qc,
        model_tier=model_tier, claude_cost_eur=claude_cost_eur,
        used_models=used_models,
        resolution=job_resolution(JOBS[job_id]),   # 2026-12-03 (block 156): priced at the job's resolution, not the current switch
        actual_monthly_jobs=_get_rolling_monthly_job_count(exclude_job=job_id),   # 2026-12-03 (blocks 159, 162): the same server share as the estimate; never itself twice
        video_billed=video_billed,
    )
    JOBS[job_id]["cost_actual_raw"] = actual
    JOBS[job_id]["cost_actual"] = format_cost_display(actual, previous_reworks=JOBS[job_id].get("reworks", []))


async def run_pipeline(
    job_id:           str,
    job_dir:          Path,
    image_paths:      list,
    scenes_config:    list,
    property_name:    str,
    voice_id:         str,
    do_lighting:      bool,
    do_upscale:       bool,
    transition_style: str  = "fade",
    enable_vision_qc: bool = True,
    do_video_upscale: bool = True,
    model_tier:       str  = "standard",
    lighting:         str  = "bright_natural",
    intensity:        str  = DEFAULT_INTENSITY,
    output_format:    str  = "landscape",  # 2026-07-27 URGENT FIX: was incorrectly job.get(...) with no local job variable
    resume:           bool = False,  # 2026-10-08: reuse valid images/audio/clips already on disk
):
    def update(status, progress, message):
        JOBS[job_id].update({"status": status, "progress": progress, "message": message})
        status_log.note_phase(JOBS[job_id], status, message)   # 2026-12-11 (T-V1, block 239): phase timing, never raises
        log.info(f"[Job {job_id}] {progress}% — {message}")


    # Store scenes_config for approval step
    JOBS[job_id]["scenes_config"] = scenes_config
    JOBS[job_id]["luma_resolution"] = job_resolution(JOBS[job_id])   # 2026-11-10: explicit flag (360p test videos must never be mistaken for 1080p deliveries); the registry reads it. 2026-12-03 (block 156): the job's own choice wins over the instance default


    try:
        update("running", 2, "Starting pipeline…")


        from credit_monitor import check_and_alert
        credit_status = check_and_alert(job_id=job_id, property_name=property_name)
        JOBS[job_id]["credits"] = credit_status


        enhanced_dir    = job_dir / "enhanced"
        audio_dir       = job_dir / "audio"
        video_clips_dir = job_dir / "clips"
        for d in [enhanced_dir, audio_dir, video_clips_dir]:
            d.mkdir(exist_ok=True)


        n              = len(image_paths)
        enhanced_paths = []
        audio_paths    = []
        video_clip_paths = []
        scene_statuses = []
        qc_results     = []
        models_used    = []
        audio_chars    = []


        # ── Stage 1: Watermark removal (explicit per-scene, AI-driven) ────
        # Only runs for scenes where the user explicitly checked the
        # "remove watermark" toggle — never automatic. If removal fails,
        # we fall back to the original image and flag it as a QC issue
        # rather than silently using a possibly-botched result.
        from watermark_removal import remove_watermark
        watermark_qc_issues = []
        working_image_paths = list(image_paths)  # may get swapped per-scene below


        for i, scene in enumerate(scenes_config):
            if not scene.get("remove_watermark"):
                continue
            update("running", int(2 + (i/n)*3), f"Rimozione watermark scena {i + 1}…")
            wm_out = str(enhanced_dir / f"scene_{i:03d}_dewatermarked.jpg")
            if resume and _reusable_image(wm_out):
                wm_result = {"ok": True}
            else:
                wm_result = await asyncio.to_thread(remove_watermark, image_paths[i], wm_out)
            if wm_result.get("ok"):
                working_image_paths[i] = wm_out
                log.info(f"[Job {job_id}] Watermark removed for scene {i}")
            else:
                watermark_qc_issues.append(i)
                log.warning(f"[Job {job_id}] Watermark removal failed for scene {i} — "
                            f"using original image, flagged for QC review")


        # ── Stage 2: Image enhancement ────────────────────────────────────
        from image_enhance import enhance_image
        for i, img_path in enumerate(working_image_paths):
            update("running", int(5 + (i/n)*15), f"Enhancing image {i+1} of {n} (scena {i+1})…")
            out    = str(enhanced_dir / f"scene_{i:03d}_enhanced.jpg")
            # 2026-10-09: with do_lighting the final file is "<out>_lit.jpg" (image_enhance.py),
            # not <out> itself, so the reuse check must look for it too
            _prev = [out.replace(".jpg", "_lit.jpg"), out] if do_lighting else [out]
            _prev_ok = next((c for c in _prev if _reusable_image(c)), None) if resume else None
            if _prev_ok:
                result = _prev_ok
            else:
                result = await asyncio.to_thread(enhance_image, img_path, out, do_lighting, do_upscale)
            enhanced_paths.append(result)


        # Surface any watermark removal failures as QC issues now that
        # enhancement is done and qc_results exists to append into
        for i in watermark_qc_issues:
            qc_results.append({
                "scene": i, "type": "watermark",
                "verdict": "flag",
                "issues": ["Rimozione watermark non riuscita — immagine originale usata, watermark ancora presente"],
            })


        # ── Stage 3: TTS audio + TTS QC → sets actual clip duration ──────
        from voice_generation import generate_speech as generate_voice
        from vision_analysis  import analyse_tts


        actual_durations = []   # per scene — set from audio or user slider
        # 2026-07-27: real bug -- a TTS failure here (e.g. an invalid
        # voice ID) previously fell through to the exact same audio_paths
        # None as a scene with NO voiceover text at all, silently, with
        # no log warning and no way for the UI to distinguish "nothing to
        # say" from "tried to generate audio and it failed" -- both
        # showed as "skipped". This list tracks the real failures so both
        # get labeled correctly and surfaced.
        tts_failed_scenes = []


        for i, (scene, img) in enumerate(zip(scenes_config, enhanced_paths)):
            voiceover     = scene.get("voiceover", "").strip()
            audio_out     = str(audio_dir / f"scene_{i:03d}.mp3")
            user_duration = int(scene.get("duration", 10))
            update("running", int(20 + (i/n)*15), f"Generating audio {i+1} of {n} (scena {i+1})…")


            if voiceover:
                if resume and _reusable_audio(audio_out):
                    ok = True
                else:
                    ok = await asyncio.to_thread(
                        generate_voice, voiceover, audio_out,
                        voice_id=voice_id or None
                    )
                if ok:
                    # TTS QC — also measures actual duration
                    tts_qc = await asyncio.to_thread(analyse_tts, audio_out, voiceover)
                    log.info(f"[Job {job_id}] TTS QC scene {i}: {tts_qc['verdict']}")


                    if tts_qc["verdict"] == "reject":
                        log.warning(f"[Job {job_id}] TTS rejected scene {i}: {tts_qc['issues']}")
                        audio_paths.append(None)
                        actual_durations.append(user_duration)
                    else:
                        audio_paths.append(audio_out)
                        # Set clip duration = actual audio duration + 2s buffer
                        # Snap to nearest valid duration, minimum 6s
                        audio_secs   = tts_qc.get("duration_seconds", 0)
                        if audio_secs > 0:
                            # 2026-10-22: the rule lives in scene_rework (one definition,
                            # also used by every rework): +2 s, even, min 6, max 20.
                            snapped  = _sr.clip_seconds_for_audio(audio_secs, user_duration)
                            log.info(
                                f"[Job {job_id}] Scene {i}: audio={audio_secs:.1f}s "
                                f"→ clip duration={snapped}s"
                            )
                            actual_durations.append(snapped)
                        else:
                            actual_durations.append(user_duration)


                    qc_results.append({"scene": i, "type": "tts", **tts_qc})
                else:
                    log.warning(f"[Job {job_id}] TTS generation FAILED for scene {i} "
                                f"(voiceover: {voiceover[:60]!r}) -- audio will be missing for this scene")
                    tts_failed_scenes.append(i)
                    audio_paths.append(None)
                    actual_durations.append(user_duration)
                audio_chars.append({"chars": len(voiceover)})
            else:
                audio_paths.append(None)
                audio_chars.append({"chars": 0})
                actual_durations.append(user_duration)


        # ── Stage 3: Video generation + Vision QC ─────────────────────────
        from video_generation  import generate_video_single
        from vision_analysis   import analyse_output


        flagged_scenes  = []
        rejected_scenes = []
        failed_scenes   = []   # 2026-10-28 (P1): clip not generated at all


        for i, (scene, img) in enumerate(zip(scenes_config, enhanced_paths)):
            # Check for cancellation request between scenes
            if JOBS.get(job_id, {}).get("cancel_requested"):
                log.info(f"[Job {job_id}] Cancellation requested — stopping before scene {i}")
                update("stopped", int(35 + (i/n)*40),
                       f"Fermato dall'utente — {i} di {n} scene completate. "
                       f"Puoi riassemblare con le scene già pronte, o riavviare la generazione.")
                _save_job(job_id)   # 2026-12-01: update() here only changes memory; without this a restart turned a stopped job into "interrupted"
                if JOBS[job_id].get("source") == "relinx":   # 2026-12-01 (Michele): one alert per stop, partner jobs only; nothing changes for the partner
                    _name = JOBS[job_id].get("property_name") or job_id
                    await _notify_operator(
                        job_id, "Partner job stopped", subject=f"Job partner fermato: {_name}",
                        body_html=f"<p>Il job di <b>{_name}</b> e' stato fermato prima della scena {i + 1} di {n}. Le clip gia' pronte restano.</p>"
                                  f"<p>Il partner lo vede ancora in lavorazione. Puoi riprenderlo dalla libreria.</p><p>Job ID: {job_id}</p>",
                        push_message=f"{_name} - job partner fermato", tags=["warning"])
                return


            clip_out     = str(video_clips_dir / f"scene_{i:03d}.mp4")
            # Use actual audio duration if available, fall back to user setting
            duration     = actual_durations[i] if i < len(actual_durations) else int(scene.get("duration", 10))
            caption      = scene.get("caption", "")
            space_type   = scene.get("space_type",   "large")
            pov_movement = scene.get("pov_movement", "walk_in_explore")
            update("running", int(35 + (i/n)*40), f"Generating video clip {i+1} of {n} (scena {i+1}, {duration}s)…")


            if resume and _reusable_clip(clip_out):
                ok = True
                log.info(f"[Job {job_id}] Resume: reusing existing clip for scene {i}")
            else:
                ok = await asyncio.to_thread(
                    generate_video_single,
                    img, duration, clip_out,
                    space_type=space_type,
                    pov_movement=pov_movement,
                    lighting=lighting,
                    intensity=intensity,
                    model_tier=model_tier,
                    output_format=output_format,  # 2026-07-27 URGENT FIX: use the local parameter, not a nonexistent job dict
                    do_video_upscale=do_video_upscale,
                    resolution=JOBS[job_id]["luma_resolution"],   # 2026-12-03 (block 156)
                    **camera_plan.intent_kwargs(scene),   # 2026-10-27: {} unless PVS_ANCHOR=1 and the scene has a safe anchor
                )


            try:   # 2026-11-02: REAL Claude cost of the described last view (described_view) into the job, as the clip QC's (Patch X)
                import described_view as _dv
                _dv.merge_usage_into_job(JOBS[job_id], clip_out)
                import movement_director as _md
                _md.merge_into_job(JOBS[job_id], clip_out, scene.get("scene_id") or f"scene_{i:03d}")
            except Exception as _e:
                log.warning(f"[Job {job_id}] could not add the described-view / director cost: {_e}")

            model = model_tier


            models_used.append(model)
            video_clip_paths.append(clip_out if ok else None)


            # Vision QC
            video_verdict = "pass"
            if ok and enable_vision_qc and Path(clip_out).exists():
                update("running", int(35 + (i/n)*40), f"QC check on clip {i+1} of {n} (scena {i+1})…")
                original_img = image_paths[i]
                vid_qc = await asyncio.to_thread(analyse_output, clip_out, original_img, space_type)
                video_verdict = vid_qc["verdict"]
                # Patch X (2026-10-25): the clip QC is billed by Claude: its REAL usage is added to the job's claude_usage (which
                # _record_actual_cost / cost_model already read), never estimated and never left in the process-wide counter
                import listing_scraper as _ls_qc
                JOBS[job_id]["claude_usage"] = _ls_qc.merge_claude_usage(JOBS[job_id].get("claude_usage"), vid_qc.get("claude_usage"))
                log.info(f"[Job {job_id}] Video QC scene {i}: {video_verdict}")
                qc_results.append({"scene": i, "type": "video", **vid_qc})
                # 2026-11-04: shadow-mode scene risk registry (records only; never raises, never changes the verdict)
                try:
                    import scene_risk as _scene_risk
                    _scene_risk.record(job_id, scene.get("scene_id") or f"scene_{i:03d}", scene, video_verdict, stage="first", movement=pov_movement, tier=model_tier)
                except Exception:
                    pass


                if video_verdict == "reject":
                    rejected_scenes.append(i)
                elif video_verdict == "flag":
                    flagged_scenes.append(i)
            elif not ok:
                video_verdict = "failed"
                failed_scenes.append(i)
                try:
                    import scene_risk as _scene_risk
                    _scene_risk.record(job_id, scene.get("scene_id") or f"scene_{i:03d}", scene, "failed", stage="first", movement=pov_movement, tier=model_tier)
                except Exception:
                    pass


            scene_statuses.append({
                "index":           i,
                "caption":         caption,
                "space_type":      space_type,
                "pov_movement":    pov_movement,
                "duration_used":   duration,
                "video":           "ok" if ok else "failed",
                "audio":           "ok" if audio_paths[i] else ("failed" if i in tts_failed_scenes else "skipped"),
                "qc_verdict":      video_verdict,
            })


        JOBS[job_id]["scenes"]     = scene_statuses
        JOBS[job_id]["qc_results"] = qc_results
        if tts_failed_scenes:
            JOBS[job_id]["tts_failures"] = tts_failed_scenes
        _save_job(job_id)


        # ── QC gate: pause if any scenes rejected or flagged ──────────────
        # 2026-11-05 (PVS_AUTO_APPROVE_FLAGS, default off): minor flags are approved by the system and listed for a later review.
        # With no reject / failed scene left, the stop disappears and the pipeline goes on to assembly.
        _cleared = []
        try:
            import auto_rework as _ar0
            # 2026-12-10 (block 202, Michele): also with a clip not generated; the approval is then applied once, inside the rework branch below
            _cleared = _ar0.approvable_flags(qc_results, flagged_scenes)
        except Exception as _e:
            log.warning(f"[Job {job_id}] auto-approve check failed (non-fatal): {_e}")
        if _cleared and not rejected_scenes and not failed_scenes:
            await _apply_auto_approval(job_id, _cleared, qc_results)
            flagged_scenes = []
        if rejected_scenes or flagged_scenes or failed_scenes:
            awaiting = _awaiting_payload(rejected_scenes, flagged_scenes, failed_scenes)
            JOBS[job_id]["awaiting_scenes"]  = awaiting
            JOBS[job_id]["video_clip_paths"] = video_clip_paths
            JOBS[job_id]["audio_paths"]      = audio_paths
            JOBS[job_id]["enhanced_paths"]   = enhanced_paths
            # 2026-11-05: first automatic rework (PVS_AUTO_REWORK, default off) when the WHOLE stop is measured rejects.
            # Same runner as "Rifai" (_run_redo); a still-rejected result parks the job for the operator there.
            try:
                import auto_rework as _ar
                _ap = _ar.plan(JOBS[job_id], qc_results, rejected_scenes, ([] if _cleared else flagged_scenes), failed_scenes, scenes_config, _rwp.evaluate)
            except Exception as _e:
                log.warning(f"[Job {job_id}] auto-rework plan failed (non-fatal): {_e}")
                _ap = {"scene_ids": []}
            if _ap["scene_ids"] and _acquire_job_lock(job_id, f"Auto rework {len(_ap['scene_ids'])} scene(s)"):
                if _cleared:
                    await _apply_auto_approval(job_id, _cleared, qc_results)
                    JOBS[job_id]["awaiting_scenes"] = _awaiting_payload(rejected_scenes, [], failed_scenes)   # 2026-12-10 (block 203): approved flags no longer listed as waiting
                JOBS[job_id].setdefault("auto_reworked", []).extend(_ap["scene_ids"])
                JOBS[job_id].update({"status": "running", "progress": 76,
                                     "message": f"Rework automatico (misura): {', '.join(_ap['scene_ids'])}"})
                _save_job(job_id)
                try:
                    _record_actual_cost(job_id, scenes_config, models_used, audio_chars,
                                        do_upscale, enable_vision_qc, model_tier, clip_paths=video_clip_paths)
                except Exception as e:
                    log.warning(f"[Job {job_id}] Could not record cost before auto rework (non-fatal): {e}")
                log.info(f"[Job {job_id}] auto rework on measured reject: {_ap['scene_ids']}")
                await _run_redo(job_id, _ap["scene_ids"], video=True, strict=False, policy=True, label="Rework automatico",
                                trigger="auto_qc")
                return
            update(
                "awaiting_approval", 75,
                f"QC review needed: {len(rejected_scenes)} rejected, "
                f"{len(flagged_scenes)} flagged, {len(failed_scenes)} clip not generated. Please review before assembly."
            )
            _save_job(job_id)
            _warm_previews(job_id)   # 2026-10-27: the QC screen opens the clip previews: build them now, in the background
            prop_name = JOBS[job_id].get("property_name", "Property")
            await _notify_operator(
                job_id, "QC flagged",
                subject=f"QC da rivedere: {prop_name}",
                body_html=(f"<p><b>{prop_name}</b> - QC ha fermato il job: "
                           f"{len(rejected_scenes)} scene rifiutate, {len(flagged_scenes)} segnalate, {len(failed_scenes)} clip non generate.</p>"
                           f"<p>Job ID: {job_id}</p>"),
                push_message=f"{prop_name} - QC: {len(rejected_scenes)} rifiutate, {len(flagged_scenes)} segnalate, {len(failed_scenes)} non generate",
                tags=["warning"],
            )
            # 2026-10-09: the money is already spent here (clips generated). Cost used to be
            # recorded only on the no-QC-flag path, so every job that paused here and was then
            # approved ended 'done' with NO cost recorded at all.
            try:
                _record_actual_cost(job_id, scenes_config, models_used, audio_chars,
                                    do_upscale, enable_vision_qc, model_tier, clip_paths=video_clip_paths)
                _save_job(job_id)
            except Exception as e:
                log.warning(f"[Job {job_id}] Could not record cost at the QC gate (non-fatal): {e}")
            return   # pipeline pauses here — resumed by /approve endpoint


        # ── Stage 4: Assembly ─────────────────────────────────────────────
        JOBS[job_id]["video_clip_paths"] = video_clip_paths
        JOBS[job_id]["audio_paths"]      = audio_paths
        JOBS[job_id]["enhanced_paths"]   = enhanced_paths
        # 2026-07-21 consolidation: run_assembly() and run_reassemble_only()
        # were near-duplicate "assemble the final video" implementations --
        # this one lacked the legacy-clip self-heal fallback the other had.
        # Now uses the single, more robust implementation everywhere.
        await run_reassemble_only(job_id)


        # ── Actual cost ───────────────────────────────────────────────────
        # 2026-07-21 fix (architecture assessment item 31): fold in real
        # Claude API cost for scraped jobs (stored on the job dict at
        # creation time by create_job_from_url) -- was captured but never
        # actually counted in the displayed total. Absent/0 for manual
        # jobs, which never call Claude at all.
        _record_actual_cost(job_id, scenes_config, models_used, audio_chars,
                            do_upscale, enable_vision_qc, model_tier, clip_paths=video_clip_paths)
        _save_job(job_id)


        check_and_alert(job_id=job_id, property_name=property_name)


    except Exception as e:
        log.error(f"[Job {job_id}] Pipeline failed: {e}", exc_info=True)
        JOBS[job_id].update({"status": "failed", "message": f"Error: {str(e)}", "failure_code": "generation_failed"})
        _save_job(job_id)
        # 2026-11-16 (Michele): a failure during the FIRST generation is told to the partner (generic message) and to the operator
        await _send_partner_webhook(job_id, "failed")
        try:
            await _notify_operator(job_id, "Job failed", subject=f"Job fallito: {JOBS[job_id].get('property_name') or job_id}",
                                   body_html=f"<p>Errore in generazione: {str(e)[:200]}</p><p>Job {job_id}.</p>",
                                   push_message=f"{JOBS[job_id].get('property_name') or job_id} - fallito in generazione", tags=["x"])
        except Exception as e2:
            log.warning(f"[Job {job_id}] Job-failed notification failed (non-fatal): {e2}")




# ── Assembly: run_assembly() removed 2026-07-21 -- was a near-duplicate of
# run_reassemble_only() (see that function, above run_pipeline), which is
# now the single implementation used by run_pipeline, /approve, and every
# redo/rework path. Removed rather than left unused, per an explicit
# decision to keep the architecture simple -- no duplicate paths unless
# strictly necessary, and this one wasn't. Rollback: git revert to commit
# af826498c462729d0b5b1e31c8a3661ad5145b62 if this causes a real problem.


# ── Rework runner: run_rework() removed 2026-07-21 -- along with the
# /jobs/{id}/rework endpoint that called it (confirmed via direct grep:
# zero references anywhere in ui.html). This was the legacy sibling-
# directory rework model, fully superseded by run_redo_scenes_batch()
# and the single-directory job model. Removed rather than left unused,
# per the same architecture-discipline decision as run_assembly()'s
# removal earlier the same day.
