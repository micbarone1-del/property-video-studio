"""
cost_tracker.py
───────────────
Tracks and estimates costs for each video generation job.
All amounts in EUR.

Pricing (as of June 2026):
  Lyra 2.0 fast (DMD):   ~€0.045 per 81 frames, ~€0.085 per 161 frames
  LTX-2.3 fast:          ~€0.020 per 8s clip
  fal-ai/aura-sr:        ~€0.030 per image upscale
  Florence-2 Large:      ~€0.0002 per image analysis
  ElevenLabs:            €0.0003 per character (Starter), €0.00024 (Creator+)
  Infrastructure:        monthly VPS cost / estimated monthly jobs

Set in .env:
  MONTHLY_JOBS_ESTIMATE=20        (your expected jobs per month)
  VPS_MONTHLY_COST_EUR=52.45      (your Hostinger VPS cost)
  ELEVENLABS_COST_PER_CHAR=0.0003 (adjust to your plan)
"""

import os
import json
import logging
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()
log = logging.getLogger(__name__)

# ── Pricing constants ──────────────────────────────────────────────────────────
# Lyra 2.0 DMD fast mode — billed per frame
LYRA_COST_81_FRAMES  = 0.045   # ~5s clip
LYRA_COST_161_FRAMES = 0.085   # ~10s clip
LYRA_COST_241_FRAMES = 0.125   # ~15s clip

# LTX-2.3 fallback — billed per clip
LTX_COST_PER_CLIP = 0.020

# Topaz video upscaling — per second of video
USD_TO_EUR = 0.92  # matches the rate already used for VPS_MONTHLY_EUR
TOPAZ_COST_PER_SEC     = 0.02   # USD per second of OUTPUT 720p-1080p (fal page, checked 2026-12-03: 0.01 up to 720p, 0.08 above 1080p). The ONE Topaz price (block 156)
UPSCALE_COST_PER_IMAGE = 0.030  # fal-ai/aura-sr image upscale per image

# Florence-2 vision analysis — per call
FLORENCE_COST_PER_CALL = 0.0002     # legacy Florence-2 (only the fallback of the input analysis); the clip QC is Claude since 2026-10-25
CLIP_QC_EST_EUR_PER_CLIP = 0.0093   # ESTIMATE of one clip QC with Sonnet 5.5 (photo + 2 frames; measured EUR 0.0557 / 6 clips on 2026-10-25, about 3285 tokens in / 340 out per clip). test_clip_qc E11 checks it against the price table. The ACTUAL is the real usage

# ElevenLabs TTS — per character
ELEVENLABS_COST_PER_CHAR = float(os.getenv("ELEVENLABS_COST_PER_CHAR", "0.0003"))

# Infrastructure — updated to annual Hostinger plan: $371.88 + 22% VAT = $453.69/year
VPS_MONTHLY_EUR      = float(os.getenv("VPS_MONTHLY_COST_EUR", "34.79"))  # ~$37.81/mo at 0.92 EUR/USD
MONTHLY_JOBS_DEFAULT = int(os.getenv("MONTHLY_JOBS_ESTIMATE", "20"))  # fallback if no rolling data yet

def get_infra_cost_per_job(actual_monthly_jobs: int = None) -> float:
    """
    Server share of ONE video = monthly VPS cost / (other videos finished in the last 30 days + this one).
    2026-12-03 (Michele, block 162): the video being priced counts itself - N videos share the rent N ways (it never counted itself
    before: 1 other video gave 34.79 EUR, 0 gave the fallback 1.74). actual_monthly_jobs = the OTHER finished videos (rolling count
    from api_server). None (no count passed: tools, tests) -> the static fallback MONTHLY_JOBS_DEFAULT.
    """
    if actual_monthly_jobs is None:
        return VPS_MONTHLY_EUR / max(MONTHLY_JOBS_DEFAULT, 1)
    return VPS_MONTHLY_EUR / (max(int(actual_monthly_jobs), 0) + 1)



# 2026-10-27: ONE voiceover rate per TTS provider (was a hard-coded ElevenLabs rate in 3 places here and in ui.html).
# Google Cloud TTS Chirp 3 HD: US$30 per 1 million characters (cloud.google.com/text-to-speech/pricing, checked 2026-10-27).
GOOGLE_TTS_CHIRP3_HD_USD_PER_CHAR = 0.00003


def tts_cost_per_char(provider: str = None) -> float:
    p = (provider or os.environ.get("TTS_PROVIDER", "elevenlabs")).strip().lower()   # same variable and default as voice_generation.TTS_PROVIDER
    if p == "google":
        return GOOGLE_TTS_CHIRP3_HD_USD_PER_CHAR * USD_TO_EUR
    return ELEVENLABS_COST_PER_CHAR

# Frame mapping (mirrors video_generation.py)
_DURATION_TO_FRAMES = {
    6: 81, 7: 81, 8: 81,
    9: 161, 10: 161, 11: 161, 12: 161,
    13: 161, 14: 161, 15: 161,
    16: 241, 17: 241, 18: 241, 19: 241, 20: 241,
}
_FRAME_COST = {
    81:  LYRA_COST_81_FRAMES,
    161: LYRA_COST_161_FRAMES,
    241: LYRA_COST_241_FRAMES,
}


# ── Cost estimation (before generation) ───────────────────────────────────────

# Per-clip cost by model tier (8s clip) -- kept as a fallback for any
# tier not in VIDEO_COST_PER_SEC_EUR below (e.g. "standard"/Kling, which
# is dead code per status.md, not worth pricing precisely).
TIER_COST_PER_CLIP = {
    "eco":      LYRA_COST_81_FRAMES + (8 * TOPAZ_COST_PER_SEC * USD_TO_EUR),  # Lyra + Topaz
    "standard": 0.56,   # Kling 2.5 Turbo Pro (kept for backward compat)
    "luma":     0.46,   # Luma Ray 2 — SUPERSEDED, see VIDEO_COST_PER_SEC_EUR below
    "premium":  0.80,   # Veo 3.1 Fast — SUPERSEDED, see VIDEO_COST_PER_SEC_EUR below
}

# Real per-second fal.ai rates (2026-07-20 fix, verified against fal.ai's
# own published pricing -- not yet cross-checked against a real invoice
# line-by-line, treat as a well-evidenced estimate pending that check).
# Audio is always off in our calls (ElevenLabs handles narration
# separately), and we always request 1080p resolution.
#   Luma Ray 2: 1080p costs 4x the BASE (540p) rate of $0.50/5s -- our old
#     flat €0.46/clip never applied this multiplier at all. Confirmed this
#     exactly explains a real reported case: a 10-clip video estimated at
#     ~€5 actually invoiced at ~$20 from fal.ai (10 x $2.00 = $20).
#   Veo 3.1 Fast / Standard: NO resolution multiplier (confirmed same
#     price at 720p or 1080p) -- old flat rates were already correct for
#     an exact 8s clip, just didn't scale down for the valid 4s/6s options.
# USD_TO_EUR is defined once near the top (moved 2026-12-03, block 156: the eco Topaz price above needs it)

# USD price points, defined ONCE (2026-10-15): VIDEO_COST_PER_SEC_EUR and
# clip_price_usd() below both read these, so the two can never drift apart.
LUMA_RAY2_FAL_USD_PER_CLIP = 2.00   # fal.ai Luma Ray 2, 1080p, one 5 s clip (4 x 0.50)
# 2026-11-12: Luma direct price per 5 s clip BY RESOLUTION, the ONE table (estimate, actual cost, rework, provenance and the page all read it).
# Measured on the Luma billing page: 360p 0.06, 1080p 1.20. Other resolutions are NOT measured: they are priced like 1080p (conservative) and
# luma_price_is_measured() says so, so the cost detail can flag them.
LUMA_DIRECT_USD_PER_CLIP_BY_RES = {"360p": 0.06, "720p": 0.30, "1080p": 1.20}   # 720p measured 2026-12-02 (register block 143: 100 credits = 0.30 USD)
# 2026-12-03 (register block 155): a 720p Luma clip is upscaled to 1080p (video_generation.luma_upscaled_to_1080): its price includes Topaz (TOPAZ_COST_PER_SEC).
LUMA_DIRECT_USD_PER_CLIP   = LUMA_DIRECT_USD_PER_CLIP_BY_RES["1080p"]   # Luma direct API Ray 3.2 1080p SDR, one 5 s clip
                                    # (Luma billing page, 7 Oct 2026: -1.20 per ray-3.2 usage line)
VEO_FAST_USD_PER_SEC       = 0.10   # Veo 3.1 Fast, no audio
VEO_STANDARD_USD_PER_SEC   = 0.20   # Veo 3.1 Standard, no audio

VIDEO_COST_PER_SEC_EUR = {
    # 2026-10-26: the luma tier runs on the DIRECT Luma API (USD 1.20 per 5 s clip, from the Luma billing page); a clip that fell back
    # to fal.ai is priced at its real model through video_cost_for_clip(used_model=...). It used to price EVERY luma clip at the fal
    # rate (USD 2.00), which over-reported every normal job (EUR 11.04 instead of 6.62 for 6 clips on job 6dddfd66).
    "luma":        (LUMA_DIRECT_USD_PER_CLIP / 5) * USD_TO_EUR,     # ~0.221 EUR/s at 1080p
    "premium":     VEO_FAST_USD_PER_SEC * USD_TO_EUR,              # ~0.092 EUR/s, Veo 3.1 Fast, no audio
    "premium_veo": VEO_STANDARD_USD_PER_SEC * USD_TO_EUR,          # ~0.184 EUR/s, Veo 3.1 Standard, no audio
}


def luma_resolution_now():
    """The resolution the Luma clips are generated at right now (video_generation.luma_resolution, the ONE reader of the switch)."""
    try:
        from video_generation import luma_resolution
        return luma_resolution()
    except Exception:
        return (os.environ.get("PVS_LUMA_RESOLUTION", "1080p") or "").strip() or "1080p"


def luma_price_is_measured(resolution=None):
    return (resolution or luma_resolution_now()) in LUMA_DIRECT_USD_PER_CLIP_BY_RES


def luma_direct_usd_per_clip(resolution=None):
    """USD of one 5 s Luma direct clip at `resolution` (default: the current switch). Unmeasured resolution -> the 1080p price.
    2026-12-03 (block 155): at 720p the clip is upscaled to 1080p, so its price includes Topaz (5 s x 0.02 = 0.10 USD): 0.40 USD in all.
    If the upscale fails the clip stays 720p and this over-counts 0.10 USD (conservative)."""
    res = resolution or luma_resolution_now()
    usd = LUMA_DIRECT_USD_PER_CLIP_BY_RES.get(res, LUMA_DIRECT_USD_PER_CLIP)
    if res == "720p":
        usd += TOPAZ_COST_PER_SEC * LUMA_CLIP_SECS
    return usd


def luma_eur_per_sec(resolution=None):
    return (luma_direct_usd_per_clip(resolution) / 5) * USD_TO_EUR


def clip_price_usd(used_model, duration_secs=5, resolution=None):
    """USD price of ONE clip made by the model that actually produced it
    (the `used_model` name from video_generation). None if unknown. Used to
    tell the operator what a fal.ai fallback really costs, and (2026-10-26)
    it is also what video_cost_for_clip(used_model=...) uses for the luma tier."""
    m = used_model or ""
    if m == "luma-ray-3.2-direct":
        return luma_direct_usd_per_clip(resolution)   # 2026-12-03 (block 156): the JOB's resolution when given (a switch change never reprices old clips)
    if m in ("luma-ray-2", "luma-ray-2-fallback"):
        return LUMA_RAY2_FAL_USD_PER_CLIP
    if m == "veo-3.1-standard":
        return round(VEO_STANDARD_USD_PER_SEC * float(duration_secs or 5), 2)
    if m.startswith("veo-3.1"):
        return round(VEO_FAST_USD_PER_SEC * float(duration_secs or 5), 2)
    if m == "ltx-emergency":
        return round(LTX_COST_PER_CLIP / USD_TO_EUR, 2)
    return None


# 2026-10-27: Luma is generated at ONE length only, 5 s per clip (narration.FIXED_SCENE_SECS_BY_TIER; the UI slider is 5-5), whatever the narration
# length of the scene says. The estimate (draft stage, UI and backend) used to multiply the scene's narration seconds (e.g. 8.3 s) by the per-second
# rate: EUR 11.04 shown for a job that really costs EUR 6.62 (job 26d7a774). test_cost_real_model checks this equals narration's table and the UI's.
LUMA_CLIP_SECS = 5


def video_cost_for_clip(model_tier: str, duration_secs, used_model=None, resolution=None) -> float:
    """
    Real per-clip video cost, scaled by actual clip duration -- replaces
    the flat TIER_COST_PER_CLIP lookup for tiers fal.ai genuinely bills
    per-second (Luma, Veo). Falls back to the flat rate for any tier not
    in VIDEO_COST_PER_SEC_EUR.
    used_model (2026-10-26): the model that REALLY made the clip (clip_provenance sidecar). For the luma tier, when it is known the
    clip is priced by clip_price_usd() (direct 1.20 / fal 2.00 per 5 s), scaled by duration; unknown -> the tier rate.
    """
    if model_tier == "luma":
        duration_secs = LUMA_CLIP_SECS
    if model_tier == "luma" and used_model:
        usd = clip_price_usd(used_model, duration_secs, resolution)
        if usd is not None:
            return (usd / 5.0) * float(duration_secs) * USD_TO_EUR
    if model_tier == "luma":
        return duration_secs * luma_eur_per_sec(resolution)
    if model_tier in VIDEO_COST_PER_SEC_EUR:
        return duration_secs * VIDEO_COST_PER_SEC_EUR[model_tier]
    return TIER_COST_PER_CLIP.get(model_tier, TIER_COST_PER_CLIP["premium"])


def estimate_job_cost(
    scenes:              list,
    do_upscale:          bool = True,
    do_video_upscale:    bool = True,
    do_vision_qc:        bool = True,
    model_tier:          str  = "premium",
    actual_monthly_jobs: int  = None,
    claude_cost_eur:     float = 0.0,
    narration_chars:     int   = 0,
    resolution:          str   = None,   # 2026-12-03 (block 156): the job's Luma resolution; None = instance default
) -> dict:
    """Estimates the total cost of a job before generation starts.
    narration_chars: length of the continuous narration text (URL / partner jobs keep it outside the per-scene voiceover fields).
    actual_monthly_jobs: real rolling count of jobs completed in the last
    30 days, passed from api_server.py — used to calculate the true
    per-video infrastructure share rather than a static guess.
    claude_cost_eur: real Claude API cost for URL-scraped jobs (listing
    extraction, narration writing, photo quality ranking, vision
    analysis) -- 2026-07-21 fix (architecture assessment item 31): this
    was captured (scraper.get_claude_cost()) and stored on the job dict,
    but never actually folded into the displayed cost estimate/actual --
    0.0 for manual jobs, which never call Claude at all.
    """
    n = len(scenes)

    # Video generation cost — tier-aware, duration-aware for Luma/Veo
    # (2026-07-20 fix: was a flat per-clip rate, ignoring both actual
    # per-scene duration and Luma's real resolution-based cost multiplier)
    video_cost = sum(video_cost_for_clip(model_tier, int(s.get("duration", 8)), resolution=resolution) for s in scenes)

    # Topaz upscale only applies to eco tier
    video_upscale_cost = 0.0
    if model_tier == "eco" and do_video_upscale:
        for scene in scenes:
            duration = int(scene.get("duration", 8))
            video_upscale_cost += duration * TOPAZ_COST_PER_SEC * USD_TO_EUR

    upscale_cost = (UPSCALE_COST_PER_IMAGE * n) if do_upscale else 0.0
    total_chars  = sum(len(s.get("voiceover", "")) for s in scenes) + narration_chars
    tts_cost     = total_chars * tts_cost_per_char()
    vision_calls = n if do_vision_qc else 0                      # clip QC, one Claude check per clip (Patch X)
    vision_cost  = vision_calls * CLIP_QC_EST_EUR_PER_CLIP
    infra_cost   = get_infra_cost_per_job(actual_monthly_jobs)
    total = video_cost + upscale_cost + video_upscale_cost + tts_cost + vision_cost + infra_cost + claude_cost_eur

    return {
        "type":               "estimate",
        "scenes":             n,
        "model_tier":         model_tier,
        "video_eur":          round(video_cost,          4),
        "upscale_eur":        round(upscale_cost,        4),
        "video_upscale_eur":  round(video_upscale_cost,  4),
        "tts_eur":            round(tts_cost,            4),
        "tts_chars":          total_chars,
        "vision_eur":         round(vision_cost,         4),
        "vision_calls":       vision_calls,
        "infra_eur":          round(infra_cost,          4),
        "claude_eur":         round(claude_cost_eur,      4),
        "total_eur":          round(total,               3),
        "calculated_at":      datetime.utcnow().isoformat(),
    }


# ── Actual cost tracking (after generation) ───────────────────────────────────

def calculate_actual_cost(
    scenes_generated: list,
    models_used:      list,
    audios_generated: list,
    do_upscale:       bool = True,
    do_vision_qc:     bool = True,
    model_tier:       str  = "premium",
    claude_cost_eur:  float = 0.0,
    used_models:      list = None,
    resolution:       str  = None,   # 2026-12-03 (block 156)
    actual_monthly_jobs: int = None, # 2026-12-03 (block 159): same rolling count as the estimate (was a fixed 34.79/20 = 1.74 EUR)
    video_billed:     list = None,   # 2026-12-10 (block 204): per scene, False = no clip and no billed generation -> no video cost; None = all billed
) -> dict:
    """Calculates the actual cost after generation completes.
    used_models: per scene, the model that really made the clip (None where unknown) - 2026-10-26.
    claude_cost_eur: see estimate_job_cost() docstring -- same real,
    previously-uncounted Claude API cost, for scraped jobs (2026-07-21 fix).
    """
    n = len(scenes_generated)

    # Video — tier-aware pricing
    video_cost  = 0.0
    veo_clips   = 0
    lyra_clips  = 0
    ltx_clips   = 0

    for i, scene in enumerate(scenes_generated):
        if video_billed is not None and i < len(video_billed) and not video_billed[i]:
            continue
        model    = models_used[i] if i < len(models_used) else model_tier
        duration = int(scene.get("duration", 10))

        if "ltx" in str(model):
            video_cost += LTX_COST_PER_CLIP
            ltx_clips  += 1
        elif "lyra" in str(model) or model_tier == "eco":
            frames      = _DURATION_TO_FRAMES.get(duration, 81)
            video_cost += _FRAME_COST.get(frames, LYRA_COST_81_FRAMES)
            # Add Topaz upscale cost for eco tier
            video_cost += duration * TOPAZ_COST_PER_SEC * USD_TO_EUR
            lyra_clips += 1
        else:
            # Veo or Luma — real per-second billing (2026-07-20 fix)
            video_cost += video_cost_for_clip(model_tier, duration, (used_models[i] if used_models and i < len(used_models) else None), resolution)
            veo_clips  += 1

    upscale_cost = (UPSCALE_COST_PER_IMAGE * n) if do_upscale else 0.0
    total_chars  = sum(a.get("chars", 0) for a in audios_generated)
    tts_cost     = total_chars * tts_cost_per_char()
    vision_calls = n if do_vision_qc else 0
    vision_cost  = 0.0     # Patch X: the clip QC is billed by Claude and its REAL usage is inside claude_cost_eur (adding an estimate here would count it twice)
    infra_cost   = get_infra_cost_per_job(actual_monthly_jobs)
    total = video_cost + upscale_cost + tts_cost + vision_cost + infra_cost + claude_cost_eur

    return {
        "type":          "actual",
        "scenes":        n if video_billed is None else sum(1 for i in range(n) if i >= len(video_billed) or video_billed[i]),   # clips priced (the label)
        "model_tier":    model_tier,
        "veo_clips":     veo_clips,
        "lyra_clips":    lyra_clips,
        "ltx_clips":     ltx_clips,
        "video_eur":     round(video_cost,   4),
        "upscale_eur":   round(upscale_cost, 4),
        "tts_eur":       round(tts_cost,     4),
        "tts_chars":     total_chars,
        "vision_eur":    round(vision_cost,  4),
        "vision_calls":  vision_calls,
        "infra_eur":     round(infra_cost,   4),
        "claude_eur":    round(claude_cost_eur, 4),
        "total_eur":     round(total,        3),
        "calculated_at": datetime.utcnow().isoformat(),
    }


# ── Rework incremental cost ────────────────────────────────────────────────────

def one_scene_rework_eur(model_tier: str, resolution: str = None) -> float:
    """2026-12-03 (block 159): price of redoing ONE 5 s scene, by the SAME function that prices a real rework (shown by the operator page)."""
    return calculate_rework_cost([{"duration": 5}], [model_tier], model_tier=model_tier, resolution=resolution)["total_eur"]


def calculate_rework_cost(
    scenes_redone:  list,
    models_used:    list,
    redo_video:     bool = True,
    redo_audio:     bool = False,
    audio_chars:    int  = 0,
    model_tier:     str  = "premium",
    used_models:    list = None,
    claude_eur:     float = 0.0,
    resolution:     str  = None,   # 2026-12-03 (block 156)
) -> dict:
    """
    Calculates the incremental cost of a rework run.
    claude_eur (2026-12-03, block 146): the measured Claude cost of a narration rewritten for a new scene order (0 for every other rework).
    Only charges for what was actually regenerated.

    Tier-aware pricing mirrors calculate_actual_cost() exactly, so a redo
    on a Luma/Veo/eco-tier job is priced the same as a fresh clip in that
    tier would be -- not a flat Lyra frame-rate fallback (2026-07-13 fix;
    previously this always used Lyra frame pricing regardless of tier).
    """
    n = len(scenes_redone)

    video_cost = 0.0
    if redo_video:
        for i, scene in enumerate(scenes_redone):
            model    = models_used[i] if i < len(models_used) else model_tier
            duration = int(scene.get("duration", 8))
            if "ltx" in str(model):
                video_cost += LTX_COST_PER_CLIP
            elif "lyra" in str(model) or model_tier == "eco":
                frames      = _DURATION_TO_FRAMES.get(duration, 81)
                video_cost += _FRAME_COST.get(frames, LYRA_COST_81_FRAMES)
                video_cost += duration * TOPAZ_COST_PER_SEC * USD_TO_EUR
            else:
                video_cost += video_cost_for_clip(model_tier, duration, (used_models[i] if used_models and i < len(used_models) else None), resolution)

    tts_cost    = (audio_chars * tts_cost_per_char()) if redo_audio else 0.0
    vision_cost = n * CLIP_QC_EST_EUR_PER_CLIP   # output QC only (estimate; Claude since Patch X)

    claude_cost = float(claude_eur or 0.0)
    total = video_cost + tts_cost + vision_cost + claude_cost

    return {
        "type":          "rework",
        "claude_eur":    round(claude_cost, 4),
        "scenes":        n,
        "model_tier":    model_tier,
        "video_eur":     round(video_cost,  4),
        "tts_eur":       round(tts_cost,    4),
        "vision_eur":    round(vision_cost, 4),
        "infra_eur":     0.0,
        "total_eur":     round(total,       3),
        "calculated_at": datetime.utcnow().isoformat(),
    }


# ── Format for UI display ──────────────────────────────────────────────────────

def format_cost_display(cost: dict, previous_reworks: list = None) -> dict:
    """
    Formats cost data for display in the UI.
    Includes running total if reworks have been done.

    Returns a display-ready dict with formatted strings.
    """
    rework_total = sum(r.get("total_eur", 0) for r in (previous_reworks or []))
    grand_total  = cost.get("total_eur", 0) + rework_total

    lines = []
    if cost.get("video_eur", 0) > 0:
        tier = cost.get("model_tier", "premium")
        tier_labels = {
            "eco":      "Lyra 2.0 + Topaz",
            "standard": "Kling 2.5 Turbo",
            "luma":     "Luma Ray 3.2",
            "premium":  "Veo 3.1 Fast",
        }
        model_label = tier_labels.get(tier, "Veo 3.1 Fast")
        if cost.get("ltx_clips", 0) > 0:
            model_label += f" + LTX fallback ({cost['ltx_clips']} clips)"
        lines.append({
            "label": f"Video generation — {cost.get('scenes',0)} clips ({model_label})",
            "value": f"€{cost['video_eur']:.3f}"
        })
    if cost.get("upscale_eur", 0) > 0:
        lines.append({
            "label": f"AI upscaling — {cost.get('scenes',0)} images",
            "value": f"€{cost['upscale_eur']:.3f}"
        })
    if cost.get("tts_eur", 0) > 0:
        lines.append({
            "label": f"Voiceover — {cost.get('tts_chars',0):,} characters",
            "value": f"€{cost['tts_eur']:.4f}"
        })
    if cost.get("vision_eur", 0) > 0:
        lines.append({
            "label": f"Vision QC — {cost.get('vision_calls',0)} checks",
            "value": f"€{cost['vision_eur']:.4f}"
        })
    if cost.get("infra_eur", 0) > 0:
        lines.append({
            "label": "Infrastructure share",
            "value": f"€{cost['infra_eur']:.2f}"
        })
    if cost.get("claude_eur", 0) > 0:
        lines.append({
            "label": "Claude API (scraping, narrazione, analisi foto)",
            "value": f"€{cost['claude_eur']:.4f}"
        })
    if rework_total > 0:
        lines.append({
            "label": f"Rework costs ({len(previous_reworks)} rework(s))",
            "value": f"€{rework_total:.3f}"
        })

    return {
        "type":        cost.get("type", "estimate"),
        "lines":       lines,
        "total":       f"€{grand_total:.2f}",
        "grand_total_eur": round(grand_total, 3),
        "infra_eur":   round(float(cost.get("infra_eur") or 0.0), 4),   # 2026-12-03 (block 159): the server share inside the total (the daily cap leaves it out)
        "is_estimate": cost.get("type") == "estimate",
    }


# ── CLI test ───────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import json
    logging.basicConfig(level=logging.INFO)

    test_scenes = [
        {"duration": 8,  "voiceover": "Benvenuti in questo splendido appartamento."},
        {"duration": 10, "voiceover": "Il soggiorno è luminoso e spazioso con grandi finestre."},
        {"duration": 6,  "voiceover": ""},
        {"duration": 8,  "voiceover": "La cucina moderna è completamente attrezzata."},
        {"duration": 8,  "voiceover": "Il bagno principale è elegante e funzionale."},
    ]

    print("=== COST ESTIMATE ===")
    estimate = estimate_job_cost(test_scenes, do_upscale=True, do_vision_qc=True)
    display  = format_cost_display(estimate)
    for line in display["lines"]:
        print(f"  {line['label']:<50} {line['value']}")
    print(f"  {'Total':<50} {display['total']}")
