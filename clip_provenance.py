"""
clip_provenance.py
------------------
Which model really produced each clip, and the one shared way to find a
scene's clip file (2026-10-15, Patch A).

Why this exists: generate_video_single() knew which model made a clip
(`used_model`) but only wrote it to the log, so a silent switch from the
direct Luma API to fal.ai (Luma Ray 2 at about 2.00 USD per 5 s clip, or
Veo) was invisible and cost more than expected. Now every clip gets a small
sidecar file `<clip>.mp4.model.json`, and the API reads them back to show a
red warning in the UI.

Deliberately independent from fal_client / job state: no job state is
changed anywhere, the sidecars are only read to build a summary.
"""
import json
import time
from pathlib import Path

SIDECAR_SUFFIX = ".model.json"


FROZEN_MARKER = ".ids_frozen"


def is_fal_substitute(used_model, model_tier):
    """True when a clip came from fal.ai instead of the provider the tier is
    meant to use: any '-fallback' model, the LTX emergency model, or (for the
    luma tier, which is meant to run on the direct Luma API) any model that
    is not the direct one."""
    m = used_model or ""
    if m.endswith("-fallback") or m == "ltx-emergency":
        return True
    if model_tier == "luma" and not m.endswith("-direct"):
        return True
    return False


def sidecar_path(clip_path):
    return Path(str(clip_path) + SIDECAR_SUFFIX)


def write(clip_path, used_model, model_tier, reason=None, original=None):
    """Best effort: never raises (a failed note must not fail a paid clip)."""
    try:
        data = {
            "model": used_model,
            "tier": model_tier,
            "fal_substitute": bool(is_fal_substitute(used_model, model_tier)),
            "reason": reason,
            "original": original,   # 2026-12-11 (block 227): provider file kept in <job>/luma_original/ (relative to the job), or None
            "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }
        sidecar_path(clip_path).write_text(json.dumps(data), encoding="utf-8")
        return True
    except Exception:
        return False


def read(clip_path):
    try:
        return json.loads(sidecar_path(clip_path).read_text(encoding="utf-8"))
    except Exception:
        return None


LOST_SUFFIX = ".lost.json"


def lost_path(clip_path):
    return Path(str(clip_path) + LOST_SUFFIX)


def write_lost(clip_path, info, duration):
    """2026-10-28 (P2): a generation that was started (and is probably billed) but gave no usable clip. Best effort."""
    try:
        data = dict(info or {})
        data.update({"duration": int(duration), "at": time.strftime("%Y-%m-%dT%H:%M:%S")})
        lost_path(clip_path).write_text(json.dumps(data), encoding="utf-8")
        return True
    except Exception:
        return False


def read_lost(clip_path):
    try:
        return json.loads(lost_path(clip_path).read_text(encoding="utf-8"))
    except Exception:
        return None


def clear_lost(clip_path):
    try:
        lost_path(clip_path).unlink()
    except Exception:
        pass


def used_model_of(clip_path):
    """The model that really made this clip (from its sidecar), or None if unknown (clips made before the sidecars)."""
    meta = read(clip_path) if clip_path else None
    return (meta or {}).get("model")


def legacy_allowed(job_dir):
    """2026-11-30: the by-position fallback (scene_NNN.mp4 for scene N) is only valid while the scene order has never changed.
    Once ids are frozen (freeze_ids, called before any add/remove/reorder of scenes) a missing scene_id file means 'no clip',
    never 'the clip that happens to sit at this position' (job 575efc11: facade kept, bedroom lost)."""
    return not (Path(job_dir) / "clips" / FROZEN_MARKER).exists()


def freeze_ids(job_dir, scenes_config):
    """Bind every scene of the CURRENT scenes_config to its own files while positions are still right: copy (never move)
    scene_NNN.mp4 / scene_NNN.mp3 to <scene_id>.mp4 / .mp3 when the id file is missing, then write the marker that turns the
    by-position fallback off for this job. Call it BEFORE scenes_config is replaced. Returns the list of copied files."""
    import shutil
    job_dir = Path(job_dir)
    done = []
    positions_true = legacy_allowed(job_dir)   # 2026-12-10 (block 219): only the FIRST freeze may trust positions for the photos
    for i, sc in enumerate(scenes_config or []):
        sid = (sc or {}).get("scene_id")
        if not sid:
            continue
        if positions_true and not any((job_dir / "images" / f"{sid}{e}").exists() for e in IMAGE_EXTS):
            for e in IMAGE_EXTS:   # the original photo follows its scene too (job 14d49346: after a swap two cards showed the same photo)
                src = job_dir / "images" / f"scene_{i:03d}{e}"
                if src.exists():
                    shutil.copy2(str(src), str(job_dir / "images" / f"{sid}{e}"))
                    done.append(f"{sid}{e}")
                    break
        for sub, ext in (("clips", ".mp4"), ("audio", ".mp3")):
            dst = job_dir / sub / f"{sid}{ext}"
            src = job_dir / sub / f"scene_{i:03d}{ext}"
            if not dst.exists() and src.exists():
                shutil.copy2(str(src), str(dst))
                done.append(dst.name)
    (job_dir / "clips").mkdir(parents=True, exist_ok=True)
    (job_dir / "clips" / FROZEN_MARKER).write_text("scene ids frozen; by-position fallback off\n")
    return done


def clip_file_for_scene(job_dir, scene_index, scene_id=None):
    """The ONE resolver for 'which file is this scene's clip'. The scene's stable scene_id file first (a rework writes a
    new scene_id), then, only for jobs whose scene order never changed (legacy_allowed), the legacy scene_NNN.mp4.
    Returns None if neither exists."""
    clips = Path(job_dir) / "clips"
    if scene_id:
        p = clips / f"{scene_id}.mp4"
        if p.exists():
            return p
    if not legacy_allowed(job_dir):
        return None
    p = clips / f"scene_{int(scene_index):03d}.mp4"
    return p if p.exists() else None


IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp")


def image_file_for_scene(job_dir, scene_index, scene_id=None, director_history=None):
    """2026-12-10 (block 219): the ONE resolver for 'which file is this scene's ORIGINAL photo'. Same rule as the clips:
    the scene_id file first; the photo saved by position (scene_NNN) only while the scene order never changed. On a job
    already frozen before photos were bound (14d49346), the position the scene had when its first clip was made
    (director_history: scene_id + scene_NNN.mp4) is still true. Otherwise None: no photo is better than another scene's photo."""
    images = Path(job_dir) / "images"
    if scene_id:
        for e in IMAGE_EXTS:
            p = images / f"{scene_id}{e}"
            if p.exists():
                return p
    if legacy_allowed(job_dir):
        idx = int(scene_index)
    else:
        import re
        idx = None
        for h in (director_history or []):
            if not isinstance(h, dict):
                continue
            m = re.fullmatch(r"scene_(\d{3})\.mp4", str((h or {}).get("clip") or ""))
            if scene_id and m and (h or {}).get("scene_id") == scene_id:
                idx = int(m.group(1))
                break
        if idx is None:
            return None
    for e in IMAGE_EXTS:
        p = images / f"scene_{idx:03d}{e}"
        if p.exists():
            return p
    return None


def summarize(job_dir, scenes_config, resolution=None):   # resolution: the job's (2026-12-03, block 156); None = instance
    """Read-only summary for the API / UI. Clips without a sidecar (made
    before this patch) are simply not counted."""
    out = {"clips": [], "fal_clips": 0, "level": "none",
           "est_usd_on_fal": 0.0, "est_usd_if_direct": 0.0}
    try:
        from cost_tracker import clip_price_usd, luma_direct_usd_per_clip
    except Exception:
        clip_price_usd, luma_direct_usd_per_clip = (lambda m, d=5: None), (lambda r=None: None)
    for i, sc in enumerate(scenes_config or []):
        sid = (sc or {}).get("scene_id")
        f = clip_file_for_scene(job_dir, i, sid)
        if not f:
            continue
        meta = read(f)
        if not meta or not meta.get("fal_substitute"):
            continue
        model = meta.get("model")
        dur = (sc or {}).get("duration") or 5
        price = clip_price_usd(model, dur)
        out["clips"].append({
            "index": i, "scene_id": sid, "model": model,
            "reason": meta.get("reason"), "price_usd": price,
        })
        out["fal_clips"] += 1
        if price:
            out["est_usd_on_fal"] += price
        if luma_direct_usd_per_clip(resolution):
            out["est_usd_if_direct"] += luma_direct_usd_per_clip(resolution)
        if str(model).startswith("veo") or model == "ltx-emergency":
            out["level"] = "high"
        elif out["level"] != "high":
            out["level"] = "fal"
    out["est_usd_on_fal"] = round(out["est_usd_on_fal"], 2)
    out["est_usd_if_direct"] = round(out["est_usd_if_direct"], 2)
    return out
