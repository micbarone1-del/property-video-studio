"""
video_generation.py  (real-estate edition v7 — POV immersive engine)
──────────────────────────────────────────────────────────────────────
Architecture:
  Eco tier:       Lyra 2.0 zoom  — 720p + Topaz upscale to 1080p
  Standard tier:  Kling 2.5 Turbo Pro — native 1080p, no upscale needed
  Premium tier:   Veo 3.1 Fast — native 1080p, best prompt adherence

Prompt system:
  Zero free text — all prompts assembled from structured token dictionaries
  POV immersive language — visitor walking through the property
  Space type + movement auto-suggested by Florence-2, user-overridable
  Crop-and-reveal pre-processing for walk-in movements (85% centre crop)
  Property-level: lighting + motion intensity
  Per-scene: space type + POV movement

Future hook:
  include_person=False parameter ready — when True routes to Kling 2.6 Pro
  with character consistency token (reviewed separately)
"""

import os
import io
import time
import logging
import requests
import threading
import fal_client
import clip_provenance
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()
log = logging.getLogger(__name__)

import concurrent.futures as _cf
_FAL_SUBSCRIBE_TIMEOUT_SECS = 480

def _subscribe_with_timeout(endpoint: str, arguments: dict) -> dict:
    # BUG FIXED: the previous version used "with ThreadPoolExecutor(...) as executor",
    # whose __exit__ unconditionally calls shutdown(wait=True) - which blocks the
    # CALLING thread until the stuck task itself finishes, silently defeating the
    # entire timeout. Confirmed via py-spy: a job was stuck for HOURS inside this
    # exact shutdown() call, waiting on the same hung fal.ai request the timeout
    # was supposed to escape from. Fix: no "with" block, explicit shutdown(wait=False)
    # so cleanup never blocks - the orphaned worker thread finishes or dies on its
    # own in the background, harmless since nothing waits on it.
    executor = _cf.ThreadPoolExecutor(max_workers=1)
    future = executor.submit(fal_client.subscribe, endpoint, arguments=arguments)
    try:
        result = future.result(timeout=_FAL_SUBSCRIBE_TIMEOUT_SECS)
        executor.shutdown(wait=False)
        return result
    except _cf.TimeoutError:
        log.error(f"[VideoGen] fal_client.subscribe() timed out after {_FAL_SUBSCRIBE_TIMEOUT_SECS}s on {endpoint}")
        executor.shutdown(wait=False)
        raise TimeoutError(f"fal.ai queue stalled after {_FAL_SUBSCRIBE_TIMEOUT_SECS}s")

# ── Model endpoints ────────────────────────────────────────────────────────────
LYRA_ENDPOINT   = "fal-ai/lyra-2/zoom"
KLING_ENDPOINT  = "fal-ai/kling-video/v2.5-turbo/pro/image-to-video"
VEO_ENDPOINT    = "fal-ai/veo3.1/image-to-video"       # fast mode via param
TOPAZ_ENDPOINT  = "fal-ai/topaz/upscale/video"
LTX_ENDPOINT    = "fal-ai/ltx-2.3/image-to-video/fast" # emergency fallback only

# ── Model tier mapping ─────────────────────────────────────────────────────────
MODEL_TIERS = {
    "eco":      LYRA_ENDPOINT,
    "standard": KLING_ENDPOINT,
    "premium":  VEO_ENDPOINT,
}

# ── Lyra frame mapping ─────────────────────────────────────────────────────────
_LYRA_FRAMES = {
    6: 81, 7: 81, 8: 81,
    9: 161, 10: 161, 11: 161, 12: 161,
    13: 161, 14: 161, 15: 161,
    16: 241, 17: 241, 18: 241, 19: 241, 20: 241,
}

# ── Space type detection (Italian + English) ───────────────────────────────────
_ELEVATED_KW  = [
    "balcony","terrace","loggia","rooftop","roof terrace",
    "balcone","terrazza","terrazzo","lastrico","tetto","roof garden",
]
_OUTDOOR_KW   = [
    "garden","pool","driveway","facade","courtyard","exterior","outdoor",
    "patio","backyard","front yard",
    "giardino","piscina","vialetto","facciata","cortile","esterno",
    "esterni","retro","fronte","entrata esterna",
]
_SMALLROOM_KW = [
    "bathroom","wc","toilet","ensuite","cloakroom","hallway","corridor",
    "laundry","utility","closet","pantry","storage",
    "bagno","toilette","antibagno","corridoio","lavanderia","ripostiglio",
    "dispensa","cabina armadio","sgabuzzino","disimpegno","ingresso",
]
_BEDROOM_KW   = [
    "bedroom","master bedroom","guest room","master suite","kids room","nursery",
    "camera","camera da letto","camera matrimoniale","camera singola",
    "camera doppia","camera degli ospiti","cameretta","suite padronale",
]
_CORRIDOR_KW  = [
    "corridor","hallway","entrance hall","foyer",
    "corridoio","disimpegno","ingresso","atrio",
]

def _detect_space(hint: str) -> str:
    h = hint.lower()
    if any(k in h for k in _ELEVATED_KW):  return "elevated"
    if any(k in h for k in _OUTDOOR_KW):   return "outdoor"
    if any(k in h for k in _CORRIDOR_KW):  return "corridor"
    if any(k in h for k in _SMALLROOM_KW): return "small"
    if any(k in h for k in _BEDROOM_KW):   return "bedroom"
    return "large"


# ── POV movement suggestions per space type ────────────────────────────────────
# Used by Florence-2 auto-suggest AND as fallback when camera_hint="auto".
# 2026-10-26: the table now lives in camera_plan.py (ONE source for the server, the photo analysis, the URL scraper and, checked by a
# test, ui.html); this name stays for the code that imports it.
from camera_plan import SPACE_DEFAULT_MOVEMENT   # noqa: E402
import camera_plan   # noqa: E402

# Single source of truth for the default motion pace (api_server.py imports it; ui.html mirrors it with its selected option).
def luma_resolution() -> str:
    """2026-11-10: the ONE reader of PVS_LUMA_RESOLUTION (it was read in four places): 360p only in the cheap test instance, 1080p otherwise."""
    return (os.environ.get("PVS_LUMA_RESOLUTION", "1080p") or "").strip() or "1080p"


DEFAULT_INTENSITY = "very_slow"

# ── Movements that use crop-and-reveal pre-processing ─────────────────────────
CROP_REVEAL_MOVEMENTS = {
    "walk_in_explore", "walk_in_gentle", "walk_in_turn_left",
    "walk_in_turn_right", "approach_reveal", "walk_toward",
    "stand_look_around", "subtle_rotate",
}


# ── Structured POV token dictionaries ─────────────────────────────────────────
# CRITICAL: Kling and Veo need completely different prompt languages.
# Kling image-to-video: MOTION ONLY — short, specific, no scene description.
#   Format: {camera_type} {direction} {endpoint}. {constraint}.
#   Max 3-4 elements. Never redescribe what's in the image.
# Veo image-to-video: Full narrative POV description works well.
# Lyra: Frozen-scene description — it's a zoom model not a motion model.


# ── KLING-specific motion tokens ───────────────────────────────────────────────
# These replace the verbose POV narrative for Kling.
# Each token is: camera type + direction + endpoint + stability note.

_KLING_MOTION = {
    # Large interior movements
    "walk_in_explore":    "Slow tracking push-in from the doorway toward the far wall, then settles. Camera level, no shake.",
    "walk_in_gentle":     "Gentle slow push-in, camera drifts slightly right to reveal the room, settles at centre. Level horizon.",
    "walk_in_turn_left":  "Push-in from entrance, camera pivots slowly left to reveal the room width, settles. Level.",
    "walk_in_turn_right": "Push-in from entrance, camera pivots slowly right to reveal the room width, settles. Level.",
    "walk_through":       "Slow tracking shot moving steadily forward through the space, camera level, settles at far end.",
    "stand_look_around":  "Slow pan left to right across the full room, camera stationary, settles back to centre.",
    # Small room / constrained space movements
    "approach_reveal":    "Slow lateral tracking shot moving left to right parallel to the main wall, reveals the full space. Camera level, no zoom.",
    # Exterior movements
    "walk_toward":        "Slow push-in toward the building facade, camera rises slightly, settles. Level horizon throughout.",
    "step_out_onto":      "Slow pan across the outdoor space left to right, camera stationary, settles. No zoom.",
}

# Kling intensity modifier (appended to motion token)
_KLING_INTENSITY = {
    "very_slow":    "Very slow speed.",
    "natural_pace": "Moderate slow speed.",
    "energetic":    "Confident smooth speed.",
}

# Kling anti-hallucination (minimal — Kling reads short prompts better)
_KLING_RULES = "No people. Camera stays within the visible scene. No new elements added."


# ── VEO-specific POV narrative tokens ─────────────────────────────────────────
# Veo follows longer narrative prompts accurately.

_VEO_SPACE_TOKENS = {
    "large":    "Stepping into a bright spacious living area",
    "medium":   "Entering a well-proportioned room",
    "bedroom":  "Walking gently into a private bedroom",
    "small":    "Moving carefully through a compact space",
    "corridor": "Walking along the entrance corridor",
    "outdoor":  "Walking toward the property from outside",
    "elevated": "Stepping out onto an elevated outdoor space",
}

# ── VEO-specific POV movement tokens — pace integrated ────────────────────────
# CRITICAL LESSONS FROM TESTING:
# - Push-forward on shallow rooms = 2D zoom. Use lateral or diagonal instead.
# - Separate intensity token is unreliable — Veo interprets pace relative to movement type.
# - Solution: embed pace directly in the movement token as a speed qualifier.
# - All movements include explicit frame boundary constraint.

# Movement tokens are now 3D dictionaries: [movement][intensity]
# This gives Veo a single coherent instruction rather than two separate signals.

_VEO_MOVEMENT_TOKENS = {
    # CRITICAL: Veo receives the FULL original image.
    # For genuine 3D movement, prompts must describe PARALLAX explicitly —
    # foreground objects moving faster than background objects.
    # "Drift" and "float" cause 2D image animation. "Parallax" forces 3D depth.
    # All movements constrained to original image boundaries.

    # Large rooms — slow dolly with parallax
    "walk_in_explore": {
        "very_slow":    "very slow 3D dolly shot moving through the room — foreground furniture moves faster than the background walls, creating natural depth parallax. Camera stays strictly within the space visible in the original photo. No doors, no new rooms",
        "natural_pace": "slow 3D dolly shot through the room with natural parallax — nearer objects move faster than distant walls. Camera movement constrained entirely to what is visible in the source photo",
        "energetic":    "3D dolly shot through the room with clear foreground-background parallax. Movement stays within the original photo boundaries",
    },
    # Bedrooms — lateral dolly with parallax
    "walk_in_gentle": {
        "very_slow":    "very slow lateral 3D dolly shot across the bedroom — foreground elements like the bed move faster than the back wall, creating genuine depth parallax. Strictly within the original photo frame",
        "natural_pace": "slow lateral 3D dolly across the bedroom with natural parallax depth — nearer furniture moves faster than distant walls. Within original photo boundaries",
        "energetic":    "lateral 3D dolly across the bedroom with foreground-background parallax. Within original photo frame",
    },
    # Pivot left
    "walk_in_turn_left": {
        "very_slow":    "very slow 3D pan to the left with depth parallax — foreground objects arc faster than the background. Maximum 30 degrees. Strictly within the left boundary of the original photo",
        "natural_pace": "slow 3D pan left with natural parallax depth. Maximum 30 degrees. Within original photo left boundary",
        "energetic":    "3D pan left with parallax. Maximum 30 degrees. Within original photo boundaries",
    },
    # Pivot right
    "walk_in_turn_right": {
        "very_slow":    "very slow 3D pan to the right with depth parallax — foreground objects arc faster than the background. Maximum 30 degrees. Strictly within the right boundary of the original photo",
        "natural_pace": "slow 3D pan right with natural parallax depth. Maximum 30 degrees. Within original photo right boundary",
        "energetic":    "3D pan right with parallax. Maximum 30 degrees. Within original photo boundaries",
    },
    # Corridor — forward dolly with strong parallax
    "walk_through": {
        "very_slow":    "very slow 3D forward dolly along the corridor — walls and ceiling move outward in perspective as the camera advances, strong depth parallax. Constrained to what is visible in the original photo",
        "natural_pace": "slow 3D forward dolly along the corridor with perspective parallax — walls spreading outward. Within original photo boundaries",
        "energetic":    "3D forward dolly along the corridor with perspective depth. Within original photo",
    },
    # Small rooms — subtle 3D parallax rotation
    "approach_reveal": {
        # 2026-07-27: was described as lateral movement here, while Luma's
        # version of this same movement name is forward/toward-the-space --
        # a real cross-model mismatch where the same button produced
        # different actual camera behavior depending on tier. Aligned to
        # the safer, forward description, matching Luma and matching its
        # role as the small-room fallback movement.
        "very_slow":    "very slow subtle 3D dolly toward the space, foreground slightly faster than background creating minimal parallax. Strictly within original photo frame",
        "natural_pace": "slow subtle 3D dolly toward the space with minimal parallax. Within original photo",
        "energetic":    "subtle 3D dolly toward the space with parallax. Within original photo",
    },
    # Partial pan
    "stand_look_around": {
        "very_slow":    "very slow 3D pan with depth parallax — maximum 30 degrees total, foreground objects arc faster than background. Camera strictly within the width of the original photo",
        "natural_pace": "slow 3D pan with parallax depth — maximum 30 degrees. Within original photo width",
        "energetic":    "3D pan with parallax — maximum 30 degrees. Within original photo",
    },
    # Small rooms — almost static with micro-parallax
    "subtle_rotate": {
        "very_slow":    "almost completely static shot with imperceptibly subtle 3D micro-parallax — maximum 15 degrees, barely perceptible foreground-background depth shift. Strictly within original photo",
        "natural_pace": "very subtle 3D micro-parallax movement — maximum 15 degrees. Within original photo boundaries",
        "energetic":    "subtle 3D micro-parallax — maximum 15 degrees. Within original photo",
    },
    # Exterior approach
    "walk_toward": {
        "very_slow":    "very slow 3D forward dolly approaching the building — foreground ground moves faster than the building facade, creating depth parallax. Within what is visible in the original photo",
        "natural_pace": "slow 3D forward dolly toward the building with natural perspective parallax. Within original photo boundaries",
        "energetic":    "3D forward dolly toward the building with parallax depth. Within original photo",
    },
    # Balcony/terrace
    "step_out_onto": {
        # 2026-07-27: was 60 degrees, directly contradicting _VEO_RULES'
        # own global "maximum camera movement is 30 degrees in any
        # direction" -- genuinely conflicting instructions in the same
        # prompt. Capped to match the global rule for consistency.
        "very_slow":    "very slow 3D forward dolly stepping out toward the open view beyond the railing, camera always facing outward away from the building and never turning back toward the interior, foreground railing or plants move faster than the distant view for depth parallax, maximum 30 degrees. Within original photo width",
        "natural_pace": "slow 3D forward dolly out toward the open view beyond the railing, camera always facing outward away from the building and never turning back toward the interior, with parallax depth, maximum 30 degrees. Within original photo boundaries",
        "energetic":    "3D forward dolly out toward the open view beyond the railing, camera always facing outward away from the building and never turning back toward the interior, with parallax. Maximum 30 degrees. Within original photo",
    },
    # Reveal pullback — reverse dolly from property outward
    # Camera starts close to the building/subject and moves backward,
    # foreground elements rushing past as the full scene opens up.
    # No cropping needed — describe the motion, Veo handles the 3D.
    "reveal_pullback": {
        "very_slow":    "reverse dolly shot — camera begins close to the property and very slowly moves backward away from it, foreground elements sliding past the frame edges as the full scene gradually reveals. Natural depth parallax throughout. The building facade stays fully visible and no branches, leaves or foliage ever cross in front of it or cover it",
        "natural_pace": "reverse dolly shot — camera starts near the building and pulls back smoothly, foreground rushing past as the complete property and surroundings come into view. Steady backward movement with natural parallax. The building facade stays fully visible and no branches, leaves or foliage ever cross in front of it or cover it",
        "energetic":    "confident reverse dolly — camera pulls back from the property with purpose, foreground sweeping past as the full exterior scene reveals itself. Strong depth parallax. The building facade stays fully visible and no branches, leaves or foliage ever cross in front of it or cover it",
    },
}

_VEO_LIGHTING_TOKENS = {
    "bright_natural":   "bright natural daylight, consistent and even, no flickering",
    "golden_hour":      "warm late-afternoon golden light, soft shadows, consistent",
    "overcast_soft":    "soft diffused overcast light, even and flattering",
    "evening_interior": "warm interior lighting, lamps and overhead lights on, evening atmosphere",
    "mixed_day":        "natural window light contrasting with warm interior ambient light",
}

_VEO_INTENSITY_TOKENS = {
    "very_slow":    "extremely slow and deliberate, appreciating every detail",
    "natural_pace": "natural comfortable walking pace",
    "energetic":    "confident and purposeful, excited about the space",
}

# Shared by every model's rules (2026-10-15): a camera operator's shadow or
# reflection kept showing up in clips. Defined once, used in _VEO_RULES and
# _LUMA_RULES so the wording cannot drift between models.
_NO_OPERATOR_TRACES = (
    "every shadow in the frame stays exactly as in the source photo and no new shadow appears, "
    "no shadow, silhouette or reflection of a photographer, camera operator, camera or tripod "
    "is cast on any floor, wall, ceiling, window or mirror"
)

_VEO_RULES = (
    "No people, no human hands, arms, legs, fingers, or body parts visible in any frame. "
    "No wind effects on any surface. "
    "No doors opening or closing — no room doors, wardrobe doors, cabinet doors, "
    "cupboard doors, or any hinged surface may move or open in any frame. "
    "Do not pass through any doorway or approach any door. "
    "No drawers opening. No furniture moving in any way. "
    "All architectural elements, furniture, and surfaces remain exactly as in the source image. "
    "The camera moves only within the boundaries of what is visible in the source photo — "
    "do not generate or reveal any content that was not visible in the original image. "
    "Maximum camera movement is 30 degrees in any direction. "
    "No new rooms, corridors, spaces, or architectural elements not present in the source photo. "
    "No flickering, no morphing of walls, floors, ceilings, or furniture. "
    "Also, " + _NO_OPERATOR_TRACES + "."
)

# ── LUMA RAY 2 — structured movement tokens ────────────────────────────────────
# Confirmed via real testing: Luma's volumetric 3D architecture produces
# genuine parallax with realistic physics from short, cinematography-style
# prompts — it does NOT need Veo's extensive anti-hallucination scaffolding.
# Same movement vocabulary as Veo/Lyra for consistency across tiers.
# 2026-07-21 rewrite (backlog item 37): reported as wobbly, with
# exaggerated manual-camera-style movement/steps simulating a person
# walking in, rather than a smooth dolly-in. Compared directly against
# _VEO_MOVEMENT_TOKENS above (which does NOT have this problem) and
# adopted the same two ingredients that were missing here: explicit
# "3D dolly" terminology (a specific cinematography term implying smooth
# linear translation, vs. generic "camera movement" which the model can
# interpret many ways) and explicit foreground/background parallax
# framing, plus a direct negative instruction against the exact reported
# artifact (stepping/bobbing) and degree limits (Luma had none at all
# before this). Same caveat as every other Luma prompt constraint in this
# file: probabilistic improvement, not a guarantee -- needs a real
# generation test to confirm, not just a plausible rewrite.
_LUMA_MOVEMENT_TOKENS = {
    "walk_in_explore":    "slow 3D dolly shot moving through the room, foreground elements moving faster than the background walls for natural depth parallax, smooth continuous motion, no stepping or bobbing, realistic physics",
    "walk_in_gentle":     "very slow lateral 3D dolly shot, foreground elements moving faster than the background wall for gentle depth parallax, smooth continuous motion, no stepping or bobbing, realistic physics",
    "walk_in_turn_left":  "slow 3D dolly panning gently left, foreground arcing faster than the background for depth parallax, maximum 20 degrees, smooth continuous motion, realistic physics",
    "walk_in_turn_right": "slow 3D dolly panning gently right, foreground arcing faster than the background for depth parallax, maximum 20 degrees, smooth continuous motion, realistic physics",
    "walk_through":       "slow steady forward 3D dolly along the space, walls and surfaces moving outward in perspective as the camera advances, strong depth parallax, smooth continuous motion, realistic physics",
    "stand_look_around":  "slow 3D pan with depth parallax, foreground arcing faster than background, maximum 20 degrees, smooth continuous motion, no stepping or bobbing, realistic physics",
    "subtle_rotate":      "almost static shot with imperceptibly subtle 3D micro-parallax, maximum 10 degrees, smooth continuous motion, realistic physics",
    "approach_reveal":    "slow subtle 3D dolly toward the space, foreground slightly faster than background for minimal depth parallax, smooth continuous motion, realistic physics",
    "walk_toward":        "slow 3D forward dolly approaching the building, foreground ground moving faster than the facade for depth parallax, smooth continuous motion, realistic physics",
    "step_out_onto":      "slow 3D forward dolly out toward the open view beyond the railing, camera always facing outward away from the building and never turning back toward the interior, foreground railing or plants moving faster than the distant view for depth parallax, maximum 30 degrees, smooth continuous motion, realistic physics",  # 2026-10-08: was a lateral pan with no outward direction; camera drifted back toward the interior
    "reveal_pullback":    "reverse 3D dolly shot, camera slowly moving backward as foreground elements slide past the frame edges, natural depth parallax throughout, the building facade stays fully visible and no branches, leaves or foliage ever cross in front of it or cover it, smooth continuous motion, realistic physics",
    # 2026-10-26 CANDIDATES (camera test round, Michele's brief): NOT the default of any space type yet. Both only ever show PART of the
    # starting image (no zoom-out): the pull-back of reveal_pullback invented a street and pavement around the facade (job 83ca6568 scene 0).
    "approach_facade":    "slow straight 3D forward dolly toward the building entrance, camera level and at the same height throughout, foreground ground moving faster than the facade for depth parallax, the frame only ever shows a part of the starting image: it never zooms out and never reveals anything outside the starting image, no street, pavement, road, wall or garden appears that is not already in the photo, smooth continuous motion, realistic physics",
    "outward_view":       "very slow 3D forward dolly facing outward, away from the building, toward the outdoor space already visible in the photo, foreground railing, plants or ground moving slightly faster than the distance for depth parallax, the frame only ever shows a part of the starting image: it never reveals anything outside the starting image and nothing is invented, the camera never turns back toward the building, maximum 20 degrees, smooth continuous motion, realistic physics",
}

_LUMA_INTENSITY_SUFFIX = {
    "very_slow":    "extremely slow and subtle",
    "natural_pace": "natural comfortable pace",
    "energetic":    "confident and smooth",
}

# HALLUCINATION FIX: Luma previously had almost no anti-hallucination
# constraints ("no people, no text overlays, no camera shake") on the
# assumption its 3D architecture didn't need them. Real-world results
# disproved this - warping, phantom mirrors, objects falling from ceilings.
# Luma now gets the same class of constraints Veo has always had.
_LUMA_RULES = (
    "no people, no human shadows or silhouettes, no text overlays, no camera shake, stable smooth motion, "
    "camera stays within the space visible in the source photo, "
    "do not invent or reveal anything not visible in the original image, "
    "no new rooms, doorways, corridors or architectural elements, "
    "no doors or drawers opening, no furniture moving, "
    "no mirrors or reflective surfaces that were not already present, "
    "any mirror, glass or shiny surface that is visible must reflect only the empty room exactly as in the source photo, "
    "with no person, no human figure, no face and no camera operator in any reflection, "
    "no falling objects, no floating particles, no leaves, "
    "walls, floors, ceilings and furniture stay solid and unchanged, "
    "no warping, no morphing, no distortion of any surface, "
    + _NO_OPERATOR_TRACES
)

# 2026-10-26: added to the Luma prompt ONLY when the photo analysis found a mirror / mirrored wardrobe / large glass door facing the camera.
_LUMA_MIRROR_RULE = (
    "the mirror and any large glass surface in the photo is a flat wall: it reflects only the empty room exactly as in the source photo, "
    "the camera never moves toward it, and no person, face, shadow or anything missing from the source photo ever appears in it"
)

# Lyra frozen-scene prompt (lighting only — Lyra controls camera via parameters)
_LYRA_SCENE = (
    "A high-end real estate interior. "
    "The scene is a completely frozen tableau — every surface, fixture, and element "
    "is perfectly still and motionless. {lighting}. "
    "No people, no wind, no movement of any kind. "
    "Cinema-grade HDR colour grading, 4K texture clarity."
)

_LYRA_LIGHTING = {
    "bright_natural":   "Bright natural daylight, fixed and consistent",
    "golden_hour":      "Warm golden-hour light, fixed, soft shadows",
    "overcast_soft":    "Soft diffused overcast light, even illumination",
    "evening_interior": "Warm interior lighting, stable and realistic",
    "mixed_day":        "Natural window light with warm interior ambient",
}


def _remap_movement(pov_movement: str, output_format: str) -> str:
    """2026-11-02: the movement remaps that assemble_pov_prompt always applied (stand_look_around everywhere; lateral/turning -> forward in
    portrait), extracted unchanged so the described last view (described_view) crops for the SAME movement the prompt really uses."""
    if pov_movement == "stand_look_around":
        log.info("[VideoGen] stand_look_around remap (all formats, confirmed broken): -> walk_in_explore")
        pov_movement = "walk_in_explore"

    _PORTRAIT_REMAPS = {
        "walk_in_gentle":     "walk_in_explore",  # lateral tracking -> forward dolly
        "walk_in_turn_left":  "walk_in_explore",  # left pivot -> forward dolly
        "walk_in_turn_right": "walk_in_explore",  # right pivot -> forward dolly
        "step_out_onto":      "walk_toward",      # widest pan of any movement (40/60 deg) -> forward approach, exterior-appropriate
    }
    if output_format == "portrait" and pov_movement in _PORTRAIT_REMAPS:
        _original_movement = pov_movement
        pov_movement = _PORTRAIT_REMAPS[pov_movement]
        log.info(f"[VideoGen] Portrait remap: {_original_movement} -> {pov_movement}")
    return pov_movement


def assemble_pov_prompt(
    space_type:   str,
    pov_movement: str,
    lighting:     str,
    intensity:    str,
    model_tier:   str,
    output_format: str = "landscape",
    reflective_surface: str = "none",   # 2026-10-26: none | small | large (photo analysis); only the Luma prompt uses it
    anchor:       str = "",             # 2026-10-27: the thing to push in toward (camera_plan; only the Luma prompt, only with PVS_ANCHOR=1)
    anchor_side:  str = "center",
    depth:        str = "",
    last_view:    str = "",           # 2026-11-02: described_view: Claude's description of the expected last frame; when given the POSITIVE rules replace _LUMA_RULES (Luma only)
    motion_override: str = "",        # 2026-11-02: movement_director: Claude's own movement sentence; replaces the movement token (Luma only)
) -> str:
    """
    Assembles a model-specific prompt from structured token dictionaries.
    Kling: short precise motion-only instructions (3-4 elements max)
    Veo:   full POV narrative (follows longer prompts accurately)
    Lyra:  frozen-scene description (camera controlled via API parameters)
    """
    # 2026-07-27 (backlog item 37, portrait-specific): a 9:16 frame has
    # roughly a third the horizontal field of view of 16:9 for the same
    # shot, so lateral/turning movements run past the edge of what the
    # source photo actually shows far sooner, forcing the model to invent
    # content. Explicit product decision, after ruling out both a flat
    # 2D pan/zoom (not realistic enough for a property walkthrough) and a
    # simple degree-value reduction (doesn't reliably hold since these
    # movement descriptions aren't deterministic camera parameters, e.g.
    # walk_in_explore's own language can drift laterally even when a
    # forward dolly is intended): remap the confirmed-problematic lateral/
    # turning movements to a forward-dolly movement, AND layer an explicit
    # anti-drift constraint on top so the constraint holds even if the
    # base movement language alone is interpreted loosely.
    # 2026-07-27: confirmed by the user to be broken in ANY orientation,
    # not just portrait -- unconditional remap, applied before the
    # portrait-specific checks below, regardless of output_format.
    pov_movement = _remap_movement(pov_movement, output_format)
    _PORTRAIT_ANTI_DRIFT = (
        ", camera moves strictly along a single forward axis, no lateral drift, "
        "no panning, no pivoting -- field of view stays fixed and centered "
        "throughout the shot"
    )

    if model_tier == "eco":
        # Lyra — frozen scene, camera via parameters
        light = _LYRA_LIGHTING.get(lighting, _LYRA_LIGHTING["bright_natural"])
        return _LYRA_SCENE.format(lighting=light)

    elif model_tier == "luma":
        # Luma Ray 2 — short cinematography-style prompt, confirmed via
        # real testing to need minimal anti-hallucination scaffolding
        motion = _LUMA_MOVEMENT_TOKENS.get(pov_movement, _LUMA_MOVEMENT_TOKENS["walk_in_explore"])
        pace   = _LUMA_INTENSITY_SUFFIX.get(intensity, _LUMA_INTENSITY_SUFFIX["natural_pace"])
        rules  = _LUMA_RULES
        if last_view:
            import described_view
            rules = described_view.rules_for(last_view, space_type)
        # 2026-10-27: camera direction toward an anchor (camera_plan). Only the straight forward movements, only when the analysis named a
        # safe anchor, and never together with the mirror / glass rule (its "never move toward glass" would contradict a glass-door anchor).
        if motion_override:
            motion = motion_override      # the director already aimed the move (target, travel limit); the anchor table must not replace it
        elif anchor and pov_movement in camera_plan.PRODUCTION_ANCHOR_MOVEMENTS and reflective_surface not in ("small", "large"):
            motion = camera_plan.anchor_motion_for(pov_movement, anchor, anchor_side, depth)
            rules  = rules + ", " + camera_plan.ANCHOR_STRICT
            log.info(f"[VideoGen] camera direction: {pov_movement} toward {anchor!r} (side={anchor_side}, depth={depth or '?'})")
        prompt = f"{motion}, {pace}, {rules}"
        if reflective_surface in ("small", "large"):
            prompt += ", " + _LUMA_MIRROR_RULE
        if output_format == "portrait":
            prompt += _PORTRAIT_ANTI_DRIFT
        log.info(f"[VideoGen] Luma prompt: {prompt}")
        return prompt

    elif model_tier == "premium":
        # Veo — pace integrated into movement token for consistency

        # Small room remapping: pivot movements don't work in shallow spaces
        # Small/corridor room remapping:
        # Push-forward and pivot movements produce 2D zoom or hallucinate doors.
        # subtle_rotate is the only reliably 3D movement for shallow rooms.
        _SMALL_ROOM_REMAPS = {
            "walk_in_explore":    "subtle_rotate",   # push-forward = zoom + hallucinated doors
            "walk_in_gentle":     "subtle_rotate",   # lateral zoom in shallow spaces
            "walk_in_turn_left":  "subtle_rotate",   # pivot needs depth
            "walk_in_turn_right": "subtle_rotate",   # pivot needs depth
            "approach_reveal":    "subtle_rotate",   # lateral zoom → rotation
        }
        if space_type in ("small", "corridor") and pov_movement in _SMALL_ROOM_REMAPS:
            original_movement = pov_movement
            pov_movement = _SMALL_ROOM_REMAPS[pov_movement]
            log.info(f"[VideoGen] Small room remap: {original_movement} → {pov_movement}")
        space    = _VEO_SPACE_TOKENS.get(space_type, _VEO_SPACE_TOKENS["large"])
        # Get movement with intensity baked in
        movement_dict = _VEO_MOVEMENT_TOKENS.get(pov_movement, _VEO_MOVEMENT_TOKENS["walk_in_explore"])
        if isinstance(movement_dict, dict):
            movement = movement_dict.get(intensity, movement_dict.get("natural_pace", ""))
        else:
            movement = movement_dict  # backward compat
        light    = _VEO_LIGHTING_TOKENS.get(lighting, _VEO_LIGHTING_TOKENS["bright_natural"])
        prompt   = (
            f"First-person POV shot: {space}. "
            f"Camera: {movement}. "
            f"Lighting: {light}. "
            f"{_VEO_RULES}"
        )
        if output_format == "portrait":
            prompt += _PORTRAIT_ANTI_DRIFT
        log.info(f"[VideoGen] Veo FULL prompt: {prompt}")
        return prompt

    else:
        # Kling — short precise motion instructions ONLY
        # Do NOT describe the scene — Kling sees the image directly
        motion    = _KLING_MOTION.get(pov_movement, _KLING_MOTION["walk_in_explore"])
        pace      = _KLING_INTENSITY.get(intensity, _KLING_INTENSITY["natural_pace"])
        prompt    = f"{motion} {pace} {_KLING_RULES}"
        log.info(f"[VideoGen] Kling prompt: {prompt}")
        return prompt


# ── Crop-and-reveal pre-processing ────────────────────────────────────────────

def _crop_for_reveal(image_path: str, crop_pct: float = 0.85) -> bytes:
    """
    Crops the image to a central subset before sending to the model.
    The model starts from the tighter crop and reveals outward —
    since it only knows the cropped region, it cannot hallucinate
    content beyond the original image boundaries.

    Returns the cropped image as JPEG bytes.
    Falls back to original image bytes on any error.
    """
    try:
        from PIL import Image
        img = Image.open(image_path).convert("RGB")
        w, h = img.size
        left   = int(w * (1 - crop_pct) / 2)
        top    = int(h * (1 - crop_pct) / 2)
        right  = w - left
        bottom = h - top
        cropped = img.crop((left, top, right, bottom))
        buf = io.BytesIO()
        cropped.save(buf, format="JPEG", quality=92)
        log.info(f"[VideoGen] Crop-and-reveal: {w}×{h} → {right-left}×{bottom-top}")
        return buf.getvalue()
    except Exception as e:
        log.warning(f"[VideoGen] Crop failed ({e}) — using full image")
        with open(image_path, "rb") as f:
            return f.read()


def _upload_bytes(data: bytes, filename: str = "image.jpg") -> str:
    """Uploads raw bytes to fal.ai and returns the URL."""
    import tempfile
    tmp = tempfile.mktemp(suffix=".jpg")
    try:
        with open(tmp, "wb") as f:
            f.write(data)
        last = None
        for attempt in range(3):   # 2026-11-11: a transient 502 from fal must not cost a scene
            try:
                return fal_client.upload_file(tmp)
            except Exception as e:
                last = e
                log.warning(f"[VideoGen] upload attempt {attempt + 1}/3 failed: {e}")
                if attempt < 2:
                    time.sleep(2 * (attempt + 1))
        raise last
    finally:
        try:
            os.remove(tmp)
        except Exception:
            pass


# ── Kling 2.5 Turbo Pro generation ────────────────────────────────────────────

def _generate_kling(image_url: str, prompt: str, duration: int) -> str | None:
    """Submits to Kling 2.5 Turbo Pro. Returns video URL or None.
    Kling only accepts duration '5' or '10' — snap to nearest valid value.
    """
    kling_dur = "5" if duration <= 7 else "10"
    try:
        log.info(f"[VideoGen] Kling 2.5 Turbo Pro — {kling_dur}s (requested {duration}s)")
        result = _subscribe_with_timeout(
            KLING_ENDPOINT,{
                "image_url":    image_url,
                "prompt":       prompt,
                "duration":     kling_dur,
                "aspect_ratio": "16:9",
                "mode":         "pro",
            }
        )
        return (result.get("video") or {}).get("url")
    except Exception as e:
        log.error(f"[VideoGen] Kling failed: {e}")
        return None


# ── Veo 3.1 Fast generation ───────────────────────────────────────────────────

def _snap_veo_duration(duration: int) -> str:
    """Veo 3.1 only accepts duration as a string: '4s', '6s', or '8s'.
    Snap to the nearest valid value, rounding UP so audio always fits.
    """
    if duration <= 4:
        return "4s"
    elif duration <= 6:
        return "6s"
    else:
        return "8s"


def _detect_aspect_ratio(width: int, height: int, model: str = "luma") -> str:
    """
    Maps an image's real pixel dimensions to the closest aspect ratio the
    target model actually supports (2026-07-17 fix). Previously every
    call hardcoded "16:9" regardless of input orientation -- confirmed
    cause of warped/hallucinated output on portrait client photos, since
    a portrait image forced into a 16:9 frame has to be stretched or have
    its missing width invented by the model.

    Luma Ray 2 genuinely supports 6 presets (confirmed via fal.ai docs,
    2026-07-17): 16:9, 9:16, 4:3, 3:4, 21:9, 9:21.
    Veo 3.1 only supports 16:9 or 9:16 -- "auto" (its own documented
    smart default) is used directly at the call site instead of this
    function for Veo, since it's simpler and more robust than guessing.
    """
    if not width or not height:
        return "16:9"  # safe fallback if dimensions couldn't be read
    ratio = width / height
    if model == "luma":
        options = {"21:9": 21/9, "16:9": 16/9, "4:3": 4/3, "3:4": 3/4, "9:16": 9/16, "9:21": 9/21}
    else:
        options = {"16:9": 16/9, "9:16": 9/16}
    return min(options, key=lambda k: abs(options[k] - ratio))


def _generate_veo(image_url: str, prompt: str, duration: int, aspect_ratio: str = "16:9") -> str | None:
    """Submits to Veo 3.1 Fast at 1080p. Returns video URL or None.
    1080p costs the same as 720p on fal.ai — always use 1080p.
    CRITICAL: Veo's duration parameter is called "duration" (not "duration_secs")
    and must be a string like "8s", not an integer. Only 4s/6s/8s are valid.
    """
    veo_dur = _snap_veo_duration(duration)
    try:
        log.info(f"[VideoGen] Veo 3.1 Fast — {veo_dur} (requested {duration}s) at 1080p")
        result = _subscribe_with_timeout(
            VEO_ENDPOINT,{
                "image_url":      image_url,
                "prompt":         prompt,
                "duration":       veo_dur,          # correct param name + string format
                "resolution":     "1080p",      # same price as 720p — always use 1080p
                "aspect_ratio":   aspect_ratio,   # 2026-07-17: was hardcoded "16:9", now matches the real input orientation
                "enhance_prompt": False,         # we control the prompt, no AI rewriting
                "generate_audio": False,         # ElevenLabs handles audio separately
                "fast_mode":      True,
            }
        )
        return (result.get("video") or {}).get("url")
    except Exception as e:
        log.error(f"[VideoGen] Veo failed: {e}")
        return None


# ── Luma Ray 2 generation ──────────────────────────────────────────────────────

LUMA_ENDPOINT = "fal-ai/luma-dream-machine/ray-2/image-to-video"

def _snap_luma_duration(duration: int) -> str:
    """Luma Ray 2 accepts '5s' or '9s' — snap to nearest valid value, rounding
    UP so audio always fits within the clip.
    """
    return "5s" if duration <= 6 else "9s"


def _generate_luma(image_url: str, prompt: str, duration: int, aspect_ratio: str = "16:9") -> str | None:
    """Submits to Luma Ray 2 at 1080p. Returns video URL or None.
    Confirmed via real testing: genuine 3D parallax, no warping, no
    hallucination on a photo that consistently caused problems with Veo.
    Cost: $0.50/5s clip (roughly matches Veo Fast pricing but far more
    reliable in practice for this use case).
    """
    luma_dur = _snap_luma_duration(duration)
    try:
        log.info(f"[VideoGen] Luma Ray 2 — {luma_dur} (requested {duration}s) at 1080p")
        result = _subscribe_with_timeout(
            LUMA_ENDPOINT,{
                "image_url":  image_url,
                "prompt":     prompt,
                "duration":   luma_dur,
                "resolution": "1080p",
                "aspect_ratio": aspect_ratio,   # 2026-07-17: was hardcoded "16:9", now matches the real input orientation
                "loop":       False,
            }
        )
        return (result.get("video") or {}).get("url")
    except Exception as e:
        log.error(f"[VideoGen] Luma failed: {e}")
        return None


# -- Luma Ray 3.2 -- DIRECT API (bypasses fal.ai) ----------------------------
# Switchable via LUMA_DIRECT env var (default: false, stays on fal.ai Ray 2).
# Confirmed via live account testing (Oct 2026): this account's direct API
# only offers Ray 3.2, not Ray 2. Still uses fal.ai's _upload_bytes() purely
# for image hosting (decoupled utility, not a model call). On ANY failure,
# falls back to the existing fal.ai Luma Ray 2 path untouched, then Veo --
# same cascade as before, with one more rung added at the top.

LUMA_DIRECT = os.environ.get("LUMA_DIRECT", "false").strip().lower() == "true"
# 2026-10-09 (stage 4b): per-thread note that Luma rejected the INPUT (HTTP 400/422).
# generate_video_single reads it to avoid escalating to pricier models for the same bad input.
_LUMA_STATE = threading.local()
# 2026-10-15 (Patch A): when the direct Luma API fails (e.g. HTTP 402, credits or budget
# used up), the code used to switch to fal.ai Luma Ray 2 (2.00 USD per clip, vs 1.20 USD
# direct) silently. Still ON by default; set FAL_FALLBACK_ENABLED=false in .env to stop
# the clip with a clear error instead. Either way the UI now shows a red warning.
FAL_FALLBACK_ENABLED = os.environ.get("FAL_FALLBACK_ENABLED", "true").strip().lower() != "false"
LUMA_DIRECT_API_URL = "https://agents.lumalabs.ai/v1/generations"  # Agents API, not classic Dream Machine
_LUMA_DIRECT_POLL_INTERVAL_SECS = 4
# 2026-10-28 (P2): was 300. On job cc33f8af two clips were abandoned at 300 s while Luma kept generating (and billing) them,
# and the log did not even keep the generation id. Now the SAME generation is followed up to 15 minutes.
_LUMA_DIRECT_MAX_WAIT_SECS = 900
# 2026-12-19 (F4-L1, register 291, T-V2 register 290): the Luma account accepts at most 4 generations at the same time and has a request-rate
# limit; above them it answers 429 BEFORE creating a generation (not billed). Every Luma generation of this process (all jobs, reworks, added
# scenes: ONE uvicorn process) takes a slot first; a 429 create answer is retried after a wait.
try:
    LUMA_MAX_IN_FLIGHT = max(1, min(4, int(os.environ.get("PVS_LUMA_MAX_IN_FLIGHT", "4"))))
except ValueError:
    LUMA_MAX_IN_FLIGHT = 4
    log.warning(f"[VideoGen] PVS_LUMA_MAX_IN_FLIGHT={os.environ.get('PVS_LUMA_MAX_IN_FLIGHT')!r} is not a whole number: using 4")
# review: 20 min wait + ~5 min retries + 15 min poll stays under the 45 min "stuck job" alert (maintenance_scheduler.STUCK_JOB_MINUTES)
LUMA_SLOT_MAX_WAIT_SECS = 1200
LUMA_429_BACKOFF_SECS = (15, 30, 60, 90, 120)   # Opus review: ~5 min, longer than one generation of another process on the same key
_LUMA_SLOTS = threading.BoundedSemaphore(LUMA_MAX_IN_FLIGHT)


def _snap_luma_direct_duration(duration: int) -> str | None:
    """Ray 3.2 Agents API accepts '5s' or '10s' -- but start_frame/end_frame
    (i.e. any image-to-video call, which is 100% of our use case) are
    REJECTED outright with duration '10s'. So in practice only '5s' is
    usable here; anything needing longer returns None so the caller skips
    straight to the fal.ai Luma Ray 2 fallback (which handles up to 9s with
    an image fine) instead of wasting a call the API will reject."""
    return "5s" if duration <= 6 else None


def _luma_create(key, prompt, aspect_ratio, resolution, luma_dur, image_url, end_frame_url):
    """The create request of a Luma direct generation (the body production sends; one place)."""
    return requests.post(
        LUMA_DIRECT_API_URL,
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
        json={
            "model": "ray-3.2",
            "type": "video",
            "prompt": prompt,
            "aspect_ratio": aspect_ratio,
            "video": {
                "resolution": resolution or luma_resolution(),   # 2026-12-03 (block 156): the job's own resolution when given, else the instance default
                "duration": luma_dur,
                "start_frame": {"url": image_url},
                **({"end_frame": {"url": end_frame_url}} if end_frame_url else {}),   # 2026-10-27: a crop of the photo (the first frame is its twin crop), see end_frame.py
            },
        },
        timeout=30,
    )


def _generate_luma_direct(image_url: str, prompt: str, duration: int, aspect_ratio: str = "16:9", end_frame_url: str = None, resolution: str = None) -> str | None:
    """2026-12-19 (F4-L1): takes one of the LUMA_MAX_IN_FLIGHT slots for the whole generation (create + poll), then runs it.
    No slot within LUMA_SLOT_MAX_WAIT_SECS = no call (no cost), the scene fails with a clear message."""
    t0 = time.monotonic()
    if not _LUMA_SLOTS.acquire(blocking=False):
        log.info(f"[VideoGen] Luma: {LUMA_MAX_IN_FLIGHT} generations already running in this server: waiting for a free slot")
        if not _LUMA_SLOTS.acquire(timeout=LUMA_SLOT_MAX_WAIT_SECS):
            _LUMA_STATE.direct_error = f"Luma diretto: nessun posto libero dopo {LUMA_SLOT_MAX_WAIT_SECS // 60} minuti ({LUMA_MAX_IN_FLIGHT} generazioni gia' in corso)"
            log.error(f"[VideoGen] {_LUMA_STATE.direct_error}")
            return None
        _waited = time.monotonic() - t0
    else:
        _waited = None
    try:
        if _waited is not None:
            log.info(f"[VideoGen] Luma: slot free after {_waited:.0f}s")
        return _luma_direct_generation(image_url, prompt, duration, aspect_ratio=aspect_ratio, end_frame_url=end_frame_url, resolution=resolution)
    finally:
        _LUMA_SLOTS.release()


def _luma_direct_generation(image_url: str, prompt: str, duration: int, aspect_ratio: str = "16:9", end_frame_url: str = None, resolution: str = None) -> str | None:
    """Submits to Luma Ray 3.2 via Luma's AGENTS API (agents.lumalabs.ai) --
    confirmed via live testing (Oct 2026) that this account's key only
    authenticates on this host, not the classic Dream Machine API. SDR
    (hdr omitted = off) -- confirmed via a real prior test: same visual
    quality as HDR, roughly half the cost. Returns video URL or None; any
    failure (bad param, timeout, duration >6s with an image, account
    issue) returns None so the caller falls back to the existing fal.ai path.
    """
    key = os.environ.get("LUMA_API_KEY")
    if not key:
        log.error("[VideoGen] LUMA_DIRECT is on but LUMA_API_KEY is not set")
        return None
    luma_dur = _snap_luma_direct_duration(duration)
    if luma_dur is None:
        log.info(f"[VideoGen] Luma direct: {duration}s needs '10s', not supported with an image -- skipping to fal.ai fallback")
        return None
    # Agents API supports 1:1 instead of 9:21 -- our shared aspect-ratio
    # detection was computed against the fal.ai Ray 2 option set, which
    # doesn't match this API's six values.
    if aspect_ratio == "9:21":
        aspect_ratio = "9:16"
    gen_id = None   # 2026-12-10 (block 205): known once Luma accepted the generation (billed from then on)
    try:
        log.info(f"[VideoGen] Luma Ray 3.2 DIRECT (Agents API) -- {luma_dur} (requested {duration}s) at 1080p SDR")
        for _attempt in range(len(LUMA_429_BACKOFF_SECS) + 1):
            resp = _luma_create(key, prompt, aspect_ratio, resolution, luma_dur, image_url, end_frame_url)
            if resp.status_code != 429 or _attempt == len(LUMA_429_BACKOFF_SECS):
                break
            try:
                _has_id = bool((resp.json() or {}).get("id"))
            except Exception:
                _has_id = False
            if _has_id:   # review: a 429 that still names a generation is never sent again (it could be billed twice)
                log.error(f"[VideoGen] Luma direct create HTTP 429 WITH a generation id: not retried {resp.text[:200]}")
                _LUMA_STATE.lost_generation = {"id": resp.json().get("id"), "reason": "429_with_id_maybe_billed"}   # Opus: counted in the cost
                _LUMA_STATE.direct_error = "Luma diretto: HTTP 429 con id di generazione (non ritentato, forse addebitato)"
                return None
            # 2026-12-19 (F4-L1): 429 = Luma's concurrent / rate limit, answered before a generation exists (not billed): wait and send again
            _w = LUMA_429_BACKOFF_SECS[_attempt]
            log.warning(f"[VideoGen] Luma direct create HTTP 429 ({resp.text[:120]}): retry {_attempt + 1}/{len(LUMA_429_BACKOFF_SECS)} in {_w}s")
            time.sleep(_w)
        if resp.status_code == 429:
            _LUMA_STATE.direct_error = f"Luma diretto: HTTP 429 (limite Luma, ritentato {len(LUMA_429_BACKOFF_SECS)} volte)"
            log.error(f"[VideoGen] Luma direct create failed: HTTP 429 after {len(LUMA_429_BACKOFF_SECS)} retries {resp.text[:300]}")
            return None
        if resp.status_code not in (200, 201):
            if resp.status_code in (400, 422):
                _LUMA_STATE.bad_input = True
            _LUMA_STATE.direct_error = (
                f"Luma diretto: HTTP {resp.status_code}"
                + (" - crediti o budget Luma esauriti" if resp.status_code == 402 else "")
            )
            log.error(f"[VideoGen] Luma direct create failed: HTTP {resp.status_code} {resp.text[:300]}")
            return None
        gen = resp.json()
        gen_id = gen.get("id")
        if not gen_id:
            log.error(f"[VideoGen] Luma direct: no generation id in response: {gen}")
            return None
        log.info(f"[VideoGen] Luma direct generation id {gen_id} created (follows it up to {_LUMA_DIRECT_MAX_WAIT_SECS}s)")

        waited = 0
        while waited < _LUMA_DIRECT_MAX_WAIT_SECS:
            time.sleep(_LUMA_DIRECT_POLL_INTERVAL_SECS)
            waited += _LUMA_DIRECT_POLL_INTERVAL_SECS
            poll = requests.get(
                f"{LUMA_DIRECT_API_URL}/{gen_id}",
                headers={"Authorization": f"Bearer {key}"},
                timeout=30,
            )
            if poll.status_code != 200:
                log.warning(f"[VideoGen] Luma direct poll HTTP {poll.status_code}, retrying")
                continue
            data = poll.json()
            state = data.get("state")
            if state == "completed":
                outputs = data.get("output") or []
                video_url = outputs[0].get("url") if outputs else None
                if video_url:
                    log.info(f"[VideoGen] Luma direct {gen_id} completed after ~{waited}s")
                    return video_url
                log.error(f"[VideoGen] Luma direct {gen_id} completed but no output: {data}")
                _LUMA_STATE.lost_generation = {"id": gen_id, "reason": "completed_without_output", "waited_secs": waited}   # billed, nothing to use
                return None
            if state == "failed":
                log.error(f"[VideoGen] Luma direct generation {gen_id} failed: {data.get('failure_reason')}")
                return None   # a generation Luma itself reports as failed is not assumed billed (to be checked on the Luma statement)

        log.error(f"[VideoGen] Luma direct {gen_id} timed out after {_LUMA_DIRECT_MAX_WAIT_SECS}s: it may still finish and is probably billed")
        _LUMA_STATE.lost_generation = {"id": gen_id, "reason": "timeout", "waited_secs": waited}
        return None
    except Exception as e:
        log.error(f"[VideoGen] Luma direct exception: {e}" + (f" (generation {gen_id} already accepted: probably billed)" if gen_id else " (before Luma returned a generation id)"))
        if gen_id:   # 2026-12-10 (block 205): e.g. a poll that timed out: the generation was accepted, so it counts as a billed call with no clip
            _LUMA_STATE.lost_generation = {"id": gen_id, "reason": "exception_after_create", "error": str(e)[:200]}
        elif isinstance(e, requests.exceptions.ReadTimeout):   # block 206 (Opus): the create request was SENT, Luma may have accepted and billed it;
            _LUMA_STATE.lost_generation = {"id": None, "reason": "create_read_timeout_maybe_billed", "error": str(e)[:200]}   # counted (spend cap stays safe)
        return None


# -- Lyra 2.0 generation (Eco tier) ----------------------------------------

def _generate_lyra(image_url: str, prompt: str, duration: int,
                   space_type: str, pov_movement: str) -> str | None:
    """Submits to Lyra 2.0 zoom. Returns video URL or None."""
    # Lyra uses its own camera parameters alongside the prompt
    _LYRA_FRAMES_MAP = {
        6: 81, 7: 81, 8: 81,
        9: 161, 10: 161, 11: 161, 12: 161,
        13: 161, 14: 161, 15: 161,
        16: 241, 17: 241, 18: 241, 19: 241, 20: 241,
    }
    _LYRA_MOTION = {
        "large":    {"zoom_direction":"in","zoom_in_trajectory":"horizontal_zoom_bend","zoom_in_strength":0.28},
        "bedroom":  {"zoom_direction":"in","zoom_in_trajectory":"horizontal_zoom","zoom_in_strength":0.20},
        "small":    {"zoom_direction":"in","zoom_in_trajectory":"horizontal_zoom","zoom_in_strength":0.13},
        "corridor": {"zoom_direction":"in","zoom_in_trajectory":"horizontal_zoom","zoom_in_strength":0.15},
        "outdoor":  {"zoom_direction":"in","zoom_in_trajectory":"orbit_horizontal","zoom_in_strength":0.25},
        "elevated": {"zoom_direction":"in","zoom_in_trajectory":"horizontal_zoom","zoom_in_strength":0.10},
    }
    motion = _LYRA_MOTION.get(space_type, _LYRA_MOTION["large"])
    try:
        log.info(f"[VideoGen] Lyra 2.0 Eco — {duration}s space={space_type}")
        result = _subscribe_with_timeout(
            LYRA_ENDPOINT,{
                "image_url":          image_url,
                "prompt":             prompt,
                "zoom_direction":     motion["zoom_direction"],
                "zoom_in_trajectory": motion["zoom_in_trajectory"],
                "zoom_in_strength":   motion["zoom_in_strength"],
                "num_frames":         _LYRA_FRAMES_MAP.get(duration, 81),
                "resolution":         "720p",
                "use_dmd":            True,
                "frames_per_second":  16,
                "guidance_scale":     5,
            }
        )
        return (result.get("video") or {}).get("url")
    except Exception as e:
        log.error(f"[VideoGen] Lyra failed: {e}")
        return None


# ── Topaz video upscale (Eco tier only) ───────────────────────────────────────

def _clip_short_side(video_path: str):
    """Short side in pixels of a clip, None if unreadable: the ONE measure, listing_registry.short_side_of (review of block 155: no second copy)."""
    try:
        from listing_registry import short_side_of
        return short_side_of(video_path)
    except Exception:
        return None


JOB_RESOLUTIONS = ("360p", "720p", "1080p")   # 2026-12-03 (block 156, Michele): the 3 choices per job; 720p = 720p clip upscaled to 1080p


def job_resolution(job) -> str:
    """2026-12-03 (block 156): the Luma resolution of ONE job: the one chosen for it (job["luma_resolution"]), else the instance default
    (PVS_LUMA_RESOLUTION). Reworks use it too, so a video never mixes resolutions."""
    r = str((job or {}).get("luma_resolution") or "").strip()
    return r if r in JOB_RESOLUTIONS else luma_resolution()


def luma_upscaled_to_1080(resolution: str = None) -> bool:
    """2026-12-03 (register block 155, Michele): Luma clips made at 720p are upscaled to 1080p by Topaz (about a third of the 1080p price, quality
    approved by Michele on a test clip). The ONE rule, read by the clip generation and by the cost (cost_tracker)."""
    return (resolution or luma_resolution()) == "720p"


def _upscale_video(video_path: str, output_path: str) -> bool:
    """Upscales a clip to 1080p (short side) via Topaz. Returns True on success.
    2026-12-03 (block 155): current fal parameters. Before: "scale" 2.0 (1440p, billed 0.08 USD/s instead of 0.02) and a model no longer listed."""
    try:
        short = _clip_short_side(video_path) or 720
        factor = round(1080 / short, 3)
        log.info(f"[VideoGen] Topaz upscale x{factor} (short side {short} -> 1080): {video_path}")
        video_url = fal_client.upload_file(video_path)
        result = _subscribe_with_timeout(
            TOPAZ_ENDPOINT,{
                "video_url":      video_url,
                "upscale_factor": factor,
                "model":          "Proteus",
                "H264_output":    True,
            }
        )
        url = (result.get("video") or {}).get("url")
        if not url:
            log.error(f"[VideoGen] Topaz returned no URL: {result}")
            return False
        resp = requests.get(url, stream=True, timeout=300)
        resp.raise_for_status()
        with open(output_path, "wb") as f:
            for chunk in resp.iter_content(8192):
                f.write(chunk)
        log.info(f"[VideoGen] Topaz upscale saved: {output_path}")
        return True
    except Exception as e:
        log.error(f"[VideoGen] Topaz failed: {e}")
        return False


# ── LTX emergency fallback ─────────────────────────────────────────────────────

_LTX_FALLBACK_PROMPT = (
    "Professional real estate interior. Slow steady camera push. "
    "No people, no wind, no hallucinated rooms. "
    "Level horizon, zero camera shake. HDR lighting."
)
_LTX_VALID = [6, 8, 10, 12, 14, 16, 18, 20]

def _snap_ltx(d):
    for v in _LTX_VALID:
        if v >= d: return v
    return _LTX_VALID[-1]


# ── Download helper ────────────────────────────────────────────────────────────

def download_video(url: str, output_path: str) -> bool:
    try:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        r = requests.get(url, stream=True, timeout=180)
        r.raise_for_status()
        with open(output_path, "wb") as f:
            for chunk in r.iter_content(8192):
                f.write(chunk)
        log.info(f"[VideoGen] Saved: {output_path}")
        return True
    except Exception as e:
        log.error(f"[VideoGen] Download failed: {e}")
        return False


# ── Main generation function ───────────────────────────────────────────────────

def generate_video_single(
    image_path:     str,
    duration:       int,
    output_path:    str,
    # Structured prompt parameters (no free text)
    space_type:     str  = "large",        # from Florence-2 or user dropdown
    pov_movement:   str  = "walk_in_explore", # from Florence-2 or user dropdown
    lighting:       str  = "bright_natural",  # property-level
    intensity:      str  = DEFAULT_INTENSITY,    # property-level
    model_tier:     str  = "standard",        # eco / standard / premium
    output_format:  str  = "landscape",       # landscape / portrait -- 2026-07-27, backlog item 37
    reflective_surface: str = "none",         # 2026-10-26: none | small | large (mirror / glass seen by the photo analysis)
    # Legacy parameter kept for backward compatibility
    prompt:         str  = "",
    camera_hint:    str  = "auto",
    # Options
    do_video_upscale: bool = True,         # Eco: Topaz; Standard/Premium: ignored
    include_person: bool = False,          # future hook
    test_mode:      bool = False,
    anchor:         str  = "",             # 2026-10-27: camera_plan.intent_kwargs(scene): the safe thing to push in toward (only with PVS_ANCHOR=1)
    anchor_side:    str  = "center",
    depth:          str  = "",
    qc_feedback:    str  = "",             # 2026-11-02: rework only: what the clip QC found on the previous attempt (movement_director)
    end_frame:      bool = None,           # 2026-10-27: Luma DIRECT only: first+last frame = two equal crops of the photo. None -> env PVS_END_FRAME (default off)
    resolution:     str  = None,           # 2026-12-03 (block 156): the job's Luma resolution (job_resolution); None -> the instance default
) -> bool:
    """
    Generates a single POV immersive video clip from a property photo.

    All video content is controlled by structured parameters — no free text.
    Model routing:
      eco      → Lyra 2.0 (720p) + Topaz upscale (1080p)
      standard → Kling 2.5 Turbo Pro (native 1080p)
      premium  → Veo 3.1 Fast (native 1080p, best realism)
    Falls back to LTX-2.3 if primary and secondary models fail.
    """
    if not os.path.exists(image_path):
        log.error(f"[VideoGen] Image not found: {image_path}")
        return False

    # Override space_type from legacy caption if structured params not provided
    if space_type == "large" and prompt:
        space_type = _detect_space(prompt)

    # Override pov_movement from camera_hint if structured params not provided
    if pov_movement == "walk_in_explore" and camera_hint != "auto":
        # Map old camera hints to new POV movements for backward compat
        _hint_map = {
            "gentle_arc":   "walk_in_explore",
            "straight_push":"walk_in_explore",
            "soft_orbit":   "stand_look_around",
            "minimal":      "step_out_onto",
            "spiral":       "walk_in_explore",
            "dolly_zoom":   "approach_reveal",
            "static":       "stand_look_around",
        }
        pov_movement = _hint_map.get(camera_hint, SPACE_DEFAULT_MOVEMENT.get(space_type, "walk_in_explore"))

    log.info(
        f"[VideoGen] tier={model_tier} space={space_type} "
        f"movement={pov_movement} lighting={lighting} intensity={intensity}"
    )

    try:
        if test_mode:
            sample = "https://v3b.fal.media/files/b/0a8866f6/dmGBclH_CBmaku8J31ZE8_output.mp4"
            return download_video(sample, output_path)

        # ── Assemble structured prompt ─────────────────────────────────────
        # 2026-11-02: positive Luma rules + Claude's description of the expected last frame (described_view), the standard for Luma clips;
        # PVS_POSITIVE_PROMPT=0 or any failure of the description keeps the old rules. ONE call site: first generation AND rework come through here.
        last_view = ""
        plan = None
        if model_tier == "luma":
            import described_view
            import movement_director
            # 2026-11-02: Claude decides the movement from the photo (movement_director); None (switch off / no answer) keeps the movement table
            if movement_director.enabled():
                plan = movement_director.plan(image_path, {
                    "space_type": space_type, "depth": depth, "anchor": anchor, "anchor_side": anchor_side,
                    "reflective_surface": reflective_surface, "output_format": output_format,
                }, output_path, qc_feedback)
            if described_view.enabled():
                last_view = described_view.describe(image_path, _remap_movement(pov_movement, output_format), space_type, output_path,
                                                    scale=plan["scale"] if plan else None, plan=plan)
        final_prompt = assemble_pov_prompt(
            space_type, pov_movement, lighting, "very_slow" if (plan and plan.get("slow")) else intensity, model_tier, output_format, reflective_surface,
            anchor, anchor_side, depth, last_view, plan["sentence"] if plan else "",
        )
        if model_tier == "luma":
            described_view.note_prompt(output_path, final_prompt, bool(last_view))
        log.info(f"[VideoGen] Prompt: {final_prompt[:120]}...")

        # ── Image preparation ──────────────────────────────────────────────
        # CRITICAL LESSON: Do NOT crop images sent to Veo.
        # When Veo receives a cropped image, it invents content outside the crop
        # because it has no knowledge of what was there in the original photo.
        # The full image must be sent so Veo knows exactly what exists in every
        # part of the scene. Hallucination prevention comes from prompt constraints,
        # not from hiding parts of the image from the model.
        #
        # Lyra is different — it uses parametric camera control, so the image
        # content is less critical. We still crop Lyra to guide its zoom direction.

        if model_tier == "eco" and pov_movement in CROP_REVEAL_MOVEMENTS:
            # Lyra only — crop guides zoom direction
            image_data = _crop_for_reveal(image_path, crop_pct=0.85)
        else:
            # Veo and all others — always send full image
            with open(image_path, "rb") as f:
                image_data = f.read()

        log.info(f"[VideoGen] Image: {'cropped 85%' if model_tier=='eco' else 'full'} → uploading")
        _w, _h = None, None
        try:
            from PIL import Image as _PIL_Image
            import io as _io
            _img = _PIL_Image.open(_io.BytesIO(image_data))
            _w, _h = _img.size
            if _w > 1920 or _h > 1920:
                _img.thumbnail((1920, 1920), _PIL_Image.LANCZOS)
                _buf = _io.BytesIO()
                _img.save(_buf, format='JPEG', quality=92)
                image_data = _buf.getvalue()
                log.info(f"[VideoGen] Image resized from {_w}x{_h} to {_img.size} (max 1920x1920)")
        except Exception as _resize_err:
            log.warning(f"[VideoGen] Image resize failed, uploading as-is: {_resize_err}")
        # 2026-10-27: optional FIRST + LAST frame (Luma DIRECT only; the fal fallback gets the whole photo and no last frame). OFF unless asked.
        # Both frames are equal-size crops of the photo (see camera_plan.FRAME_PAIR); forward movements have no pair and use the whole photo.
        end_frame_url = None
        image_url = None
        if end_frame is None:
            end_frame = os.environ.get("PVS_END_FRAME", "0").strip().lower() in ("1", "true", "yes")
        if end_frame and model_tier == "luma" and LUMA_DIRECT:
            import end_frame as _ef
            _pair = _ef.make_frame_pair_bytes(image_data, pov_movement)
            if _pair:
                try:
                    _first_url, end_frame_url = _upload_bytes(_pair[0]), _upload_bytes(_pair[1])
                    image_url = _first_url
                    log.info(f"[VideoGen] Luma first+last frame = two crops of the photo for movement {pov_movement}")
                except Exception as _ef_err:
                    end_frame_url, image_url = None, None
                    log.warning(f"[VideoGen] first/last frame upload failed, generating from the whole photo: {_ef_err}")
            else:
                log.info(f"[VideoGen] no frame-pair rule for movement {pov_movement}: whole photo as first frame, no last frame")
        if image_url is None:
            image_url = _upload_bytes(image_data)

        # 2026-07-17 fix: detect the real input orientation once here,
        # instead of every call hardcoding "16:9" -- see _detect_aspect_ratio().
        luma_aspect_ratio = _detect_aspect_ratio(_w, _h, model="luma")
        veo_aspect_ratio  = "auto"  # Veo's own documented smart default
        if _w and _h:
            log.info(f"[VideoGen] Input image {_w}x{_h} -> Luma aspect_ratio={luma_aspect_ratio}")

        # ── Route to correct model ─────────────────────────────────────────
        video_url  = None
        used_model = None

        if model_tier == "luma":
            # Luma Ray 2 — confirmed via real testing: genuine 3D parallax,
            # no warping, no hallucination, on the same photo that caused
            # persistent problems with Veo. New default recommendation.
            _LUMA_STATE.bad_input = False
            _LUMA_STATE.direct_error = None
            _LUMA_STATE.lost_generation = None
            clip_provenance.clear_lost(output_path)   # an older attempt's note must not be read as this one's
            if LUMA_DIRECT:
                video_url  = _generate_luma_direct(image_url, final_prompt, duration, aspect_ratio=luma_aspect_ratio, end_frame_url=end_frame_url, resolution=resolution)
                used_model = "luma-ray-3.2-direct"
                if getattr(_LUMA_STATE, "lost_generation", None):
                    clip_provenance.write_lost(output_path, _LUMA_STATE.lost_generation, duration)   # P2: a billed call with no clip is counted in the cost
                if not video_url:
                    if not getattr(_LUMA_STATE, "direct_error", None):
                        _LUMA_STATE.direct_error = "Luma diretto non riuscito (vedi log)"
                    if not FAL_FALLBACK_ENABLED:
                        log.error(f"[VideoGen] {_LUMA_STATE.direct_error}; FAL_FALLBACK_ENABLED=false -> "
                                  "NOT falling back to fal.ai, the operator must look at this scene")
                        return False
                    log.warning(f"[VideoGen] Luma direct failed ({_LUMA_STATE.direct_error}) — falling back to fal.ai Luma Ray 2 "
                                "(costs more per clip than the direct API, see cost_tracker.clip_price_usd)")
                    video_url  = _generate_luma(image_url, final_prompt, duration, aspect_ratio=luma_aspect_ratio)
                    used_model = "luma-ray-2-fallback"
            else:
                video_url  = _generate_luma(image_url, final_prompt, duration, aspect_ratio=luma_aspect_ratio)
                used_model = "luma-ray-2"
            if not video_url and getattr(_LUMA_STATE, "bad_input", False):
                log.error("[VideoGen] Luma rejected the input (HTTP 400/422) and the same-price fal Luma retry failed: "
                          "NOT escalating to Veo/LTX (pricier, same input) -- the operator must look at this scene")
                return False
            if not video_url:
                log.warning("[VideoGen] Luma failed — falling back to Veo Fast")
                video_url  = _generate_veo(image_url, final_prompt, duration, aspect_ratio=veo_aspect_ratio)
                used_model = "veo-3.1-fallback"

        elif model_tier == "premium_veo":
            # Veo 3.1 Standard — fast_mode=False, better quality, no circular wipe
            veo_dur = _snap_veo_duration(duration)
            try:
                log.info(f"[VideoGen] Veo 3.1 Standard — {veo_dur} (requested {duration}s)")
                result = _subscribe_with_timeout(
                    VEO_ENDPOINT,
                    {
                        "image_url": image_url, "prompt": final_prompt,
                        "duration": veo_dur, "resolution": "1080p",
                        "aspect_ratio": veo_aspect_ratio, "enhance_prompt": False,
                        "generate_audio": False, "fast_mode": False,
                    }
                )
                video_url  = (result.get("video") or {}).get("url")
                used_model = "veo-3.1-standard"
                if not video_url:
                    raise ValueError("No URL from Veo Standard")
            except Exception as e:
                log.warning(f"[VideoGen] Veo Standard failed: {e} — falling back to Veo Fast")
                video_url  = _generate_veo(image_url, final_prompt, duration)
                used_model = "veo-3.1-fast-fallback"

        elif model_tier == "premium":
            # Veo 3.1 Fast
            video_url  = _generate_veo(image_url, final_prompt, duration)
            used_model = "veo-3.1-fast"

        elif model_tier == "eco":
            # Lyra 2.0 + Topaz upscale
            raw_path  = output_path.replace(".mp4", "_720p.mp4")
            video_url = _generate_lyra(image_url, final_prompt, duration, space_type, pov_movement)
            used_model = "lyra-2-eco"

        else:
            # standard — Veo 3.1 Fast (Kling removed from UI)
            video_url  = _generate_veo(image_url, final_prompt, duration)
            used_model = "veo-3.1-fast"

        # ── LTX emergency fallback ─────────────────────────────────────────
        if not video_url:
            log.warning("[VideoGen] Primary and secondary failed — LTX emergency fallback")
            result = _subscribe_with_timeout(
                LTX_ENDPOINT,
                {
                    "image_url": image_url,
                    "prompt":    _LTX_FALLBACK_PROMPT,
                    "duration":  _snap_ltx(duration),
                }
            )
            video_url  = (result.get("video") or {}).get("url")
            used_model = "ltx-emergency"

        if not video_url:
            log.error("[VideoGen] All models failed")
            return False

        # ── Download generated clip ────────────────────────────────────────
        # 2026-12-03 (blocks 155-156): Luma at 720p is upscaled to 1080p like the eco clips (same code, same fallback to the 720p clip on error).
        # For Luma the choice "720p" IS "720p upscaled to 1080p" (Michele): do_video_upscale (an old eco-only checkbox, off by default on the page) is not read.
        _luma_up = model_tier == "luma" and used_model == "luma-ray-3.2-direct" and luma_upscaled_to_1080(resolution)
        _original = None   # block 227: path of the kept provider file, relative to the job folder
        if _luma_up or (model_tier == "eco" and do_video_upscale):
            # Download to a temp path OUTSIDE clips/ (review of block 155: nothing that lists clips/*.mp4 may see the 720p file), then Topaz upscale
            _tmp_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(output_path))), "_upscale_tmp")
            os.makedirs(_tmp_dir, exist_ok=True)
            raw_path = os.path.join(_tmp_dir, os.path.basename(output_path).replace(".mp4", "_720p.mp4"))
            if not download_video(video_url, raw_path):
                try: os.remove(raw_path)   # review of block 156: no partial file left behind
                except OSError: pass
                clip_provenance.write_lost(output_path, {"id": None, "reason": "download_failed", "model": used_model}, duration)   # 2026-12-10 (block 205): made and billed, not downloaded
                return False
            ok = _upscale_video(raw_path, output_path)
            # 2026-12-11 (block 227, Michele): keep the provider original of every generation (luma_original/), so a defect
            # can be traced to the provider or to Topaz (f3c15388 scene 6). Best effort: a failure to keep never fails the clip.
            _original = _keep_original(raw_path, output_path, move=bool(ok))
            if not ok:
                log.warning("[VideoGen] Topaz failed — using 720p clip")
                import shutil
                shutil.move(raw_path, output_path)
            elif not _original:
                try: os.remove(raw_path)
                except: pass
            # review of block 227: _upscale_tmp is no longer removed when empty: another scene could have just created it and
            # be about to download into it (a rmdir between its makedirs and its download lost a billed clip). An empty "_" folder is harmless.
        else:
            if not download_video(video_url, output_path):
                clip_provenance.write_lost(output_path, {"id": None, "reason": "download_failed", "model": used_model}, duration)   # 2026-12-10 (block 205)
                return False

        clip_provenance.write(output_path, used_model, model_tier,
                              reason=getattr(_LUMA_STATE, "direct_error", None) if model_tier == "luma" else None,
                              original=_original)
        log.info(f"[VideoGen] ✓ model_used={used_model} output={output_path}")
        return True

    except Exception as e:
        log.error(f"[VideoGen] Complete failure: {e}", exc_info=True)
        return False


ORIGINALS_DIRNAME = "luma_original"   # 2026-12-11 (block 227): <job>/luma_original/, outside clips/ like _upscale_tmp


def _keep_original(raw_path, output_path, move=True):
    """Keep the provider's file of this generation as <job>/luma_original/<clip stem>_<UTC time>_720p.mp4.
    move=True moves it (the upscale succeeded, the file is not needed any more); move=False copies it (the caller
    still moves raw_path into clips/). Returns the path relative to the job folder, or None. Never raises."""
    try:
        import shutil
        clips_dir = os.path.dirname(os.path.abspath(output_path))
        if os.path.basename(clips_dir) != "clips":   # review block 227: only inside a job (<job>/clips/), never e.g. jobs/_test_scratch -> jobs/
            return None
        job_dir = os.path.dirname(clips_dir)
        keep_dir = os.path.join(job_dir, ORIGINALS_DIRNAME)
        os.makedirs(keep_dir, exist_ok=True)
        stem = os.path.splitext(os.path.basename(output_path))[0]
        name = f"{stem}_{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}_720p.mp4"
        dst = os.path.join(keep_dir, name)
        n = 1
        while os.path.exists(dst):   # two generations of the same clip in the same second
            n += 1
            dst = os.path.join(keep_dir, name.replace("_720p.mp4", f"_{n}_720p.mp4"))
        (shutil.move if move else shutil.copy2)(raw_path, dst)
        return os.path.relpath(dst, job_dir)
    except Exception as e:
        log.warning(f"[VideoGen] could not keep the original clip {raw_path}: {e}")
        return None


# ── Batch wrapper ──────────────────────────────────────────────────────────────

def mass_generation(
    image_dict:   dict,
    output_dir:   str,
    duration:     int  = 8,
    model_tier:   str  = "standard",
    lighting:     str  = "bright_natural",
    intensity:    str  = DEFAULT_INTENSITY,
    test_mode:    bool = False,
) -> dict:
    """
    Batch generate. image_dict = {
      image_path: {
        "space_type": str,
        "pov_movement": str,
      }
    }
    """
    if not os.environ.get("FAL_KEY"):
        log.critical("[VideoGen] FAL_KEY not set.")
        return {}
    os.makedirs(output_dir, exist_ok=True)
    results = {}
    for image_path, meta in image_dict.items():
        space    = meta.get("space_type",   "large") if isinstance(meta, dict) else "large"
        movement = meta.get("pov_movement", SPACE_DEFAULT_MOVEMENT.get(space, "walk_in_explore"))
        base     = os.path.splitext(os.path.basename(image_path))[0]
        out      = os.path.join(output_dir, f"{base}_video.mp4")
        ok       = generate_video_single(
            image_path, duration, out,
            space_type=space, pov_movement=movement,
            lighting=lighting, intensity=intensity,
            model_tier=model_tier, test_mode=test_mode,
        )
        results[image_path] = out if ok else None
    return results


if __name__ == "__main__":
    import sys, json
    logging.basicConfig(level=logging.INFO)

    # Print available options
    if "--list" in sys.argv:
        print("Space types:", list(SPACE_DEFAULT_MOVEMENT.keys()))
        print("POV movements:", list(_MOVEMENT_TOKENS.keys()))
        print("Lighting:", list(_LIGHTING_TOKENS.keys()))
        print("Intensity:", list(_INTENSITY_TOKENS.keys()))
        print("Model tiers: eco, standard, premium")
        sys.exit(0)

    if len(sys.argv) < 3:
        print("Usage: python video_generation.py <image.jpg> <output.mp4>")
        print("       [--space large|bedroom|small|corridor|outdoor|elevated]")
        print("       [--move walk_in_explore|walk_through|stand_look_around|...]")
        print("       [--light bright_natural|golden_hour|overcast_soft|evening_interior|mixed_day]")
        print("       [--pace very_slow|natural_pace|energetic]")
        print("       [--tier eco|standard|premium]")
        print("       [--list]")
        sys.exit(1)

    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("image")
    p.add_argument("output")
    p.add_argument("--space",  default="large")
    p.add_argument("--move",   default=None)
    p.add_argument("--light",  default="bright_natural")
    p.add_argument("--pace",   default=DEFAULT_INTENSITY)
    p.add_argument("--tier",   default="standard")
    args = p.parse_args()

    movement = args.move or SPACE_DEFAULT_MOVEMENT.get(args.space, "walk_in_explore")
    ok = generate_video_single(
        args.image, 8, args.output,
        space_type=args.space, pov_movement=movement,
        lighting=args.light, intensity=args.pace,
        model_tier=args.tier,
    )
    sys.exit(0 if ok else 1)
