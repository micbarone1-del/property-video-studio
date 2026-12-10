"""The ONE rework engine (2026-10-22, backlog 75 + architecture discipline).

Before this module the same rework logic lived in three functions in
api_server.py (run_redo_scene, run_redo_scenes_batch, run_redo_audio_only):
audio -> clip length -> source image -> enhance -> video -> scene status ->
cost. The copies drifted: the scene-status step looked a scene up by scene_id,
but first-generation status entries only carry "index", so EVERY rework
appended a second entry for the same scene and the library kept showing the
stale first one (job 83ca6568: 6 scenes, 7 entries, scene 5 still "reject");
and a rework clip length used a different rule (4-8 s, rounded up) from the
first generation (6-20 s, rounded to nearest) so a scene whose original clip
was 12 s came back 8 s.

Everything here is plain Python with the outside world injected (TTS, video,
image enhancement, audio measurement, saving), so it is tested offline with
fakes (test_scene_rework.py). api_server.py supplies the real functions and
keeps what only the server can do: the job lock, the rework policy
(count/begin/end/gate), notifications and the final reassembly.
"""
import shutil
from pathlib import Path

import camera_plan

IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp")


def _job_resolution(job):
    """2026-12-03 (block 156): the job's Luma resolution (video_generation.job_resolution, the ONE rule); None (instance default) if it cannot be read."""
    try:
        from video_generation import job_resolution
        return job_resolution(job)
    except Exception:
        return (job or {}).get("luma_resolution") or None

# First-generation clip length rule (api_server job pipeline, Stage 2):
# clip = spoken audio + 2 s buffer, snapped to an even number of seconds,
# minimum 6, maximum 20. ONE definition: first generation and every rework use it.
CLIP_BUFFER_SECS = 2.0
CLIP_MIN_SECS = 6
CLIP_MAX_SECS = 20


def clip_seconds_for_audio(audio_secs, fallback):
    """Clip length for a scene whose own voiceover lasts audio_secs.
    No usable measurement -> fallback (the scene's configured duration)."""
    try:
        audio_secs = float(audio_secs)
    except (TypeError, ValueError):
        return fallback
    if audio_secs <= 0:
        return fallback
    buffered = audio_secs + CLIP_BUFFER_SECS
    return max(CLIP_MIN_SECS, min(CLIP_MAX_SECS, int(round(buffered / 2) * 2)))


def enhance_flags(job):
    """(do_lighting, do_upscale) exactly as the first generation reads them from the job (api_server run_pipeline):
    job["enhance_images"] and job["upscale_images"], both True when the job does not say. 2026-10-29: the rework used to
    force (True, True) whatever the job said, so a job created without the 4x upscale got it back on the first "Rifai"."""
    return bool(job.get("enhance_images", True)), bool(job.get("upscale_images", True))


def dewatermarked_name(scene_id):
    """File (in enhanced/) that holds a scene's photo after watermark removal, made by the rework. Named by scene id, NOT by
    position: the first generation's scene_NNN_dewatermarked.jpg is by position and a scene swapped or moved since would
    point at another photo."""
    return f"{scene_id}_dewatermarked.jpg"


def enhanced_name(scene_id, watermark_removed, do_lighting, do_upscale):
    """File (in enhanced/) the rework sends to the video model. The name carries what was done to the photo, so a file made
    earlier with other settings (for example by the old forced lighting+upscale) is never reused by mistake."""
    return f"{scene_id}{'_dewm' if watermark_removed else ''}_L{int(do_lighting)}U{int(do_upscale)}_enhanced.jpg"


def find_source_image(job_dir, scene_id, scene_idx, log=None, director_history=None):
    """Original photo of a scene. 2026-12-10 (block 219): the shared resolver clip_provenance.image_file_for_scene
    ({scene_id}.ext first; scene_NNN.ext only while the scene order never changed, or at the position its first clip
    was made from). The photo found by position is copied to the {scene_id} name ONLY while the order never changed
    (then the position is true); after a reorder a position file may be another scene's photo (14d49346)."""
    import clip_provenance
    p = clip_provenance.image_file_for_scene(job_dir, scene_idx, scene_id, director_history)
    if p is None or not scene_id or p.stem == scene_id:
        return p
    if not clip_provenance.legacy_allowed(job_dir):
        return p
    new_name = p.with_name(f"{scene_id}{p.suffix}")
    shutil.copy2(str(p), str(new_name))
    if log:
        log.info(f"Migrated legacy image {p.name} -> {new_name.name}")
    return new_name


def update_scene_status(statuses, scene_id, scene_idx, scene, **fields):
    """Updates the status entry of ONE scene in place and returns it.

    Match order: same scene_id; else the entry with the same "index" (every
    first-generation entry has an index and no scene_id: this is the case the
    old code missed); else append a new entry (scene added later). The entry
    always ends up with its scene_id so the next lookup is exact."""
    entry = next((s for s in statuses if s.get("scene_id") == scene_id), None)
    if entry is None:
        entry = next((s for s in statuses
                      if not s.get("scene_id") and s.get("index") == scene_idx), None)
    if entry is None:
        entry = {"scene_id": scene_id, "index": scene_idx,
                 "caption": scene.get("caption", ""), "video": "ok",
                 "audio": "skipped", "qc_verdict": "pass"}
        statuses.append(entry)
    entry["scene_id"] = scene_id
    entry.update(fields)
    # Jobs reworked by the old code carry a stale first entry plus an appended
    # twin for the same scene: keep ONE (at the earliest position, which is
    # where the library looks first).
    twins = [s for s in statuses if s is not entry and s.get("index") == scene_idx]
    if twins:
        first_pos = min(i for i, s in enumerate(statuses) if s is entry or s in twins)
        statuses[:] = [s for s in statuses if s is not entry and s not in twins]
        statuses.insert(min(first_pos, len(statuses)), entry)
    return entry


def lost_generations(job_dir, failed_scene_ids, scenes_config=None):
    """2026-10-28 (P2): for scenes whose rework gave NO clip, the generations the provider started and probably billed
    (clip_provenance .lost.json, written by video_generation). Returned in the shape record_rework_cost takes."""
    import clip_provenance
    out = []
    for sid in failed_scene_ids or []:
        clip = Path(job_dir) / "clips" / f"{sid}.mp4"
        info = clip_provenance.read_lost(clip)
        clip_provenance.clear_lost(clip)   # counted once: a later failed round must not count the same call again
        if info:
            out.append({"scene_id": sid, "duration": info.get("duration", 5), "lost_generation": info.get("id")})
    return out


def record_rework_cost(job, redone, model_tier, redo_video, job_dir=None, claude_eur=0.0):
    """Prices one rework round and folds it into job["cost_actual"].
    redone = list of {"duration", "had_voiceover", "voiceover_chars"}.
    Returns the rework record (or None if nothing was redone)."""
    if not redone:
        return None
    from cost_tracker import calculate_rework_cost, format_cost_display
    import clip_provenance
    # 2026-10-26: price the new clips by the model that really made them (sidecar next to <scene_id>.mp4)
    used_models = [clip_provenance.used_model_of(Path(job_dir) / "clips" / f"{r.get('scene_id')}.mp4")
                   if (job_dir and r.get("scene_id")) else None for r in redone] if redo_video else []
    rework_cost = calculate_rework_cost(
        scenes_redone=[{"duration": r.get("duration", 0)} for r in redone] if redo_video else [],
        models_used=[model_tier] * len(redone) if redo_video else [],
        redo_video=redo_video,
        redo_audio=any(r.get("had_voiceover") for r in redone),
        audio_chars=sum(r.get("voiceover_chars", 0) for r in redone),
        model_tier=model_tier,
        used_models=used_models,
        claude_eur=claude_eur,
        resolution=_job_resolution(job),   # 2026-12-03 (block 156)
    )
    job.setdefault("reworks", []).append(rework_cost)
    original_raw = job.get("cost_actual_raw")
    if original_raw:
        job["cost_actual"] = format_cost_display(original_raw, previous_reworks=job["reworks"])
    else:
        # Job predates cost_actual_raw: use its existing total as the baseline.
        legacy_total = (job.get("cost_actual") or {}).get("grand_total_eur", 0)
        pseudo_raw = {"type": "actual", "total_eur": legacy_total, "model_tier": model_tier}
        job["cost_actual"] = format_cost_display(pseudo_raw, previous_reworks=job["reworks"])
    return rework_cost


class RedoError(Exception):
    """Raised only in strict mode (a scene being ADDED must not be skipped)."""


def _director_feedback(job, scene_idx, scene_id) -> str:
    try:
        import movement_director
        return movement_director.qc_feedback_for(job, scene_idx, scene_id) if movement_director.enabled() else ""
    except Exception:
        return ""


async def redo_scenes(job, job_dir, scene_ids, deps, *, video=True, strict=False, label="Rework"):
    """Regenerates the given scenes in place. Does NOT lock, count against the
    rework budget, reassemble or notify: the caller does (api_server).

    video=True : voiceover (if the scene has one) -> clip length -> photo ->
                 enhance -> new clip. video=False: voiceover only, the existing
                 clip is untouched (no Luma/Veo cost).
    strict=True: a missing scene / photo / failed clip raises RedoError (adding
                 a scene); otherwise the scene is skipped and reported.

    deps (all injected): generate_speech(text, out_path, voice_id=None)->bool,
    audio_seconds(path)->float|None, enhance(src, dst, do_lighting, do_upscale),
    remove_watermark(src, dst)->{"ok": bool, ...} (only called for a scene whose
    own remove_watermark flag is set), generate_video(img, seconds, out, **kw)->bool,
    to_thread(fn, *a, **kw) awaitable, save(), progress(percent, message), log.
    Returns {"redone": [...], "failed": [scene_id], "skipped": [scene_id]}
    (plus "watermark_failed": [scene_id] when a requested removal did not work, and "stopped": [scene_id] = the scenes
    not started because deps.should_stop() said so before them; a scene already started always finishes)."""
    job_dir = Path(job_dir)
    scenes_config = job.get("scenes_config", [])
    statuses = job.setdefault("scenes", [])
    tier = job.get("model_tier", "premium")
    n = max(len(scene_ids), 1)
    out = {"redone": [], "failed": [], "skipped": []}
    log = deps.log
    should_stop = getattr(deps, "should_stop", None)   # 2026-12-02 (register block 122): optional; deps without it never stop

    for idx, scene_id in enumerate(scene_ids):
        if should_stop and should_stop():
            out["stopped"] = list(scene_ids[idx:])   # not started: no voice, no clip, no cost
            log.info(f"[rework] stop requested: {len(out['stopped'])} scene(s) not started")
            break
        scene_idx = next((i for i, s in enumerate(scenes_config) if s.get("scene_id") == scene_id), None)
        if scene_idx is None:
            if strict:
                raise RedoError(f"Scene {scene_id} not found")
            log.warning(f"[rework] scene {scene_id} not found, skipping")
            out["skipped"].append(scene_id)
            continue
        scene = scenes_config[scene_idx]
        voiceover = (scene.get("voiceover") or "").strip()
        seconds = int(scene.get("duration", 10))

        # ── voiceover ────────────────────────────────────────────────────
        if voiceover:
            audio_dir = job_dir / "audio"
            audio_dir.mkdir(exist_ok=True)
            audio_out = str(audio_dir / f"{scene_id}.mp3")
            deps.progress(int(5 + (idx / n) * 80), f"{label}: rigenero voiceover ({idx+1}/{n})…")
            ok_audio = await deps.to_thread(deps.generate_speech, voiceover, audio_out,
                                            voice_id=job.get("voice_id") or None)
            if not ok_audio or not Path(audio_out).exists():
                if video:
                    log.warning(f"[rework] TTS failed for {scene_id}; keeping the previous audio file if any")
                else:
                    log.error(f"[rework] audio-only: TTS failed for {scene_id}")
                    out["skipped"].append(scene_id)
                    continue
            elif video:
                seconds = clip_seconds_for_audio(deps.audio_seconds(audio_out), seconds)
        elif not video:
            log.warning(f"[rework] audio-only: scene {scene_id} has no voiceover text, skipping")
            out["skipped"].append(scene_id)
            continue

        if not video:
            update_scene_status(statuses, scene_id, scene_idx, scene, audio="ok")
            out["redone"].append({"scene_id": scene_id, "duration": 0,
                                  "had_voiceover": True, "voiceover_chars": len(voiceover)})
            continue

        # ── photo ────────────────────────────────────────────────────────
        source_img = find_source_image(job_dir, scene_id, scene_idx, log, job.get("director_history"))
        if not source_img:
            if strict:
                raise RedoError(f"No source image found for scene {scene_id}")
            log.error(f"[rework] no source image for scene {scene_id}, skipping")
            out["failed"].append(scene_id)
            continue
        enhanced_dir = job_dir / "enhanced"
        enhanced_dir.mkdir(exist_ok=True)

        # 2026-10-29: the SAME preparation the first generation does: watermark removal only on a scene that asks for it
        # (the scene's own remove_watermark flag: set from a scraped listing, never from the partner API), then the job's own
        # lighting / upscale flags. A failed removal falls back to the original photo, as the first generation does.
        working_img = source_img
        watermark_removed = False
        if scene.get("remove_watermark"):
            wm_img = enhanced_dir / dewatermarked_name(scene_id)
            wm_ok = wm_img.exists() and wm_img.stat().st_size > 0
            if not wm_ok:
                deps.progress(int(8 + (idx / n) * 80), f"{label}: tolgo il watermark ({idx+1}/{n})…")
                wm = await deps.to_thread(deps.remove_watermark, str(source_img), str(wm_img))
                wm_ok = bool(wm and wm.get("ok")) and wm_img.exists()
            if wm_ok:
                working_img = wm_img
                watermark_removed = True
            else:
                log.warning(f"[rework] watermark removal failed for {scene_id}: original photo used, watermark still present")
                out.setdefault("watermark_failed", []).append(scene_id)
        do_lighting, do_upscale = enhance_flags(job)
        enhanced_img = enhanced_dir / enhanced_name(scene_id, watermark_removed, do_lighting, do_upscale)
        if not enhanced_img.exists():
            deps.progress(int(10 + (idx / n) * 80), f"{label}: miglioro immagine ({idx+1}/{n})…")
            await deps.to_thread(deps.enhance, str(working_img), str(enhanced_img), do_lighting, do_upscale)
        img_for_generation = str(enhanced_img) if enhanced_img.exists() else str(working_img)

        # ── clip ─────────────────────────────────────────────────────────
        clips_dir = job_dir / "clips"
        clips_dir.mkdir(exist_ok=True)
        clip_out = str(clips_dir / f"{scene_id}.mp4")
        deps.progress(int(15 + (idx / n) * 80), f"{label}: rigenero clip {idx+1}/{n} ({seconds}s)…")
        ok_video = await deps.to_thread(
            deps.generate_video, img_for_generation, seconds, clip_out,
            space_type=scene.get("space_type", "large"),
            pov_movement=scene.get("pov_movement", "walk_in_explore"),
            lighting=job.get("lighting", "bright_natural"),
            intensity=job.get("intensity", "natural_pace"),
            model_tier=tier,
            output_format=job.get("output_format", "landscape"),
            do_video_upscale=job.get("do_video_upscale", True),
            resolution=_job_resolution(job),   # 2026-12-03 (block 156): a rework uses the job's resolution (a video never mixes resolutions)
            qc_feedback=_director_feedback(job, scene_idx, scene_id),   # 2026-11-02: movement director: what the clip QC found last time (rework used to reuse the same prompt)
            **camera_plan.intent_kwargs(scene),   # 2026-10-27: the scene's own anchor (same as the first generation); {} when off
        )
        if not ok_video:
            if strict:
                raise RedoError("Video generation failed")
            log.error(f"[rework] video generation failed for scene {scene_id}")
            out["failed"].append(scene_id)
            continue

        update_scene_status(statuses, scene_id, scene_idx, scene, video="ok",
                            audio="ok" if voiceover else "skipped",
                            duration_used=seconds, qc_verdict="pass")
        out["redone"].append({"scene_id": scene_id, "duration": seconds,
                              "had_voiceover": bool(voiceover),
                              "voiceover_chars": len(voiceover)})

    job["scenes"] = statuses
    deps.save()
    return out


# ── Clip QC of the reworked clips (2026-11-02, Michele: "se QC fallisce al rework si va in escalation, non in assembly") ─────────────────────
# Before this, a rework wrote qc_verdict="pass" for every redone scene WITHOUT looking at the new clip and the caller reassembled at once: a worse
# clip went straight into the final video. Now the SAME clip QC the first generation uses (vision_analysis.analyse_output, injected as
# deps.analyse_clip) judges every redone clip; the caller (api_server._run_redo) reassembles only when none is rejected or flagged.
def qc_redone(job, job_dir, redone, deps):
    """Runs the clip QC on the clips just regenerated. `redone` = the list redo_scenes returned. Updates the scene status verdict and job["qc_results"]
    (the previous video entry of that scene is replaced; its verdict is kept as "previous_verdict") and adds the REAL Claude cost to job["claude_usage"].
    Returns {"checked": [scene ids], "rejected": [scene idx], "flagged": [scene idx], "unchecked": [scene ids]}.
    A clip the QC could not judge (error) is reported as unchecked and does NOT block (same as the first generation: an error is never a reject)."""
    import listing_scraper as ls
    scenes_config = job.get("scenes_config", [])
    statuses = job.setdefault("scenes", [])
    qc_results = job.setdefault("qc_results", [])
    out = {"checked": [], "rejected": [], "flagged": [], "unchecked": []}
    for r in redone:
        sid = r.get("scene_id") if isinstance(r, dict) else r
        idx = next((i for i, sc in enumerate(scenes_config) if sc.get("scene_id") == sid), None)
        if idx is None:
            continue
        scene = scenes_config[idx]
        clip = Path(job_dir) / "clips" / f"{sid}.mp4"
        src = find_source_image(job_dir, sid, idx, deps.log, job.get("director_history"))
        if not clip.exists() or not src:
            out["unchecked"].append(sid)
            continue
        try:
            qc = deps.analyse_clip(str(clip), str(src), scene.get("space_type", "large"))
        except Exception as e:
            deps.log.warning(f"[rework] QC of the new clip of {sid} failed: {e}")
            out["unchecked"].append(sid)
            continue
        job["claude_usage"] = ls.merge_claude_usage(job.get("claude_usage"), qc.get("claude_usage"))
        if qc.get("error") and qc.get("verdict") not in ("reject", "flag"):
            out["unchecked"].append(sid)
            continue
        verdict = qc.get("verdict", "pass")
        prev = next((q for q in reversed(qc_results) if q.get("type") == "video" and q.get("scene") == idx), None)
        job["qc_results"] = qc_results = [q for q in qc_results if not (q.get("type") == "video" and q.get("scene") == idx)]
        qc_results.append({"scene": idx, "type": "video", "rework": True, "previous_verdict": (prev or {}).get("verdict"), **qc})
        update_scene_status(statuses, sid, idx, scene, qc_verdict=verdict)
        # 2026-11-04: shadow-mode scene risk registry: the QC of the REGENERATED clip (pass = the first problem was resolved, flag/reject = it persisted)
        try:
            import scene_risk
            scene_risk.record(Path(job_dir).name, sid, scene, verdict, stage="rework", previous=(prev or {}).get("verdict"), movement=scene.get("pov_movement"))
        except Exception:
            pass
        out["checked"].append(sid)
        if verdict == "reject":
            out["rejected"].append(idx)
        elif verdict == "flag":
            out["flagged"].append(idx)
    deps.save()
    return out

