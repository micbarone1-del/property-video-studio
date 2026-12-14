"""
listing_scraper.py

Extracts photos (with labels + categories), description, price, and address
from a real-estate listing page — using the Claude API's web_fetch server
tool, then selects the right photos per your priority order and flags gaps
requiring manual upload.

Generalized across immobiliare.it, idealista.it, and casa.it (the three
sites agreed as initial scope) rather than one hardcoded adapter per site —
since extraction works by having Claude read the page SEMANTICALLY (not via
brittle CSS/DOM selectors), the same extraction logic works across
differently-structured sites. Each site's own domain is checked against
SUPPORTED_DOMAINS; anything else logs a "site requested" entry instead of
guessing at an unsupported site's structure.

WHY CLAUDE-FETCH INSTEAD OF A DIRECT REQUEST: immobiliare.it returns a 403
Forbidden to direct requests.get() calls from this VPS — confirmed via live
testing (July 9 2026) to be IP-based blocking (a full realistic browser
header set made no difference; the same URL loaded fine from a real
residential browser). The Claude API's web_fetch tool runs server-side on
Anthropic's infrastructure, not this VPS, and is confirmed working. The same
approach is used preemptively for idealista.it/casa.it since they're
comparable commercial portals likely to have similar protections — this is
UNCONFIRMED for those two specifically until tested.

REQUIREMENTS:
  - `anthropic` Python package (in requirements.txt)
  - `ANTHROPIC_API_KEY` in .env

STATUS: immobiliare.it extraction fully tested and confirmed working
end-to-end (July 9 2026) — real listing, 45 photos, correct categorization,
correct description/price/address. idealista.it and casa.it use the same
code path but are UNTESTED — need a real listing URL from each to confirm
before trusting them.

KNOWN OPEN ITEMS (not blockers, flagged for follow-up):
  - Image resolution: attempts common CDN size-suffix upgrades via a cheap
    HEAD request before falling back to whatever Claude returned. This is a
    best-effort heuristic, not a confirmed-correct mechanism for every site.
  - Vision-QC fallback for "uncategorized" photos calls vision_analysis.py's
    analyse_input() — ASSUMING its return schema includes a "space_type" or
    similar field usable to derive one of our 6 categories. This assumption
    is NOT independently re-verified in this session; check real output
    against this assumption on first real use.
"""

import io
import os
import camera_plan
import re
import math
import narration_log as _nl
import json
import time
import logging
import threading
from pathlib import Path
from urllib.parse import urlparse, urljoin

import requests
import anthropic
from dotenv import load_dotenv

load_dotenv()
log = logging.getLogger(__name__)

# Claude API pricing - Haiku 4.5 (verified against Anthropic pricing, July 2026)
CLAUDE_INPUT_PER_MTOK  = 1.00   # USD per million input tokens
CLAUDE_OUTPUT_PER_MTOK = 5.00   # USD per million output tokens
USD_TO_EUR = 0.93

# Accumulates real token usage across every Anthropic call made while building
# one job (extraction, photo quality ranking, narration, captions). Reset per
# job by the caller via reset_claude_usage().
# 2026-10-29: input_tokens / output_tokens are the tokens billed at the price of MODEL (the default model). A call made with ANOTHER model
# (the photo-quality judge uses a second, cheaper model) is priced at its own price when it is made and summed in extra_cost_eur,
# so the job cost stays right without pretending that all tokens cost the same.
_claude_usage = {"input_tokens": 0, "output_tokens": 0, "calls": 0, "extra_cost_eur": 0.0}

def reset_claude_usage():
    _claude_usage.update({"input_tokens": 0, "output_tokens": 0, "calls": 0, "extra_cost_eur": 0.0})

_claude_lock = threading.Lock()


def _track_claude(response, model=None):
    """Counts the real usage of one call. model=None (or the default MODEL): tokens go to the default counters; another model: its own
    cost is added to extra_cost_eur (claude_cost_eur prices it by model)."""
    try:
        u = response.usage
        i_t = getattr(u, "input_tokens", 0) or 0
        o_t = getattr(u, "output_tokens", 0) or 0
        with _claude_lock:
            if model and model != MODEL:
                _claude_usage["extra_cost_eur"] += claude_cost_eur(i_t, o_t, model)
            else:
                _claude_usage["input_tokens"]  += i_t
                _claude_usage["output_tokens"] += o_t
            _claude_usage["calls"] += 1
    except Exception:
        pass
    return response

# USD per million tokens (input, output) by model. 5.5 models: platform.claude.com model pages, 2026-10-25 (prompts up to 100K tokens).
CLAUDE_PRICES = {
    "claude-haiku-4-5-20251001": (CLAUDE_INPUT_PER_MTOK, CLAUDE_OUTPUT_PER_MTOK),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
}


def claude_cost_eur(input_tokens, output_tokens, model=None):
    """THE cost formula (EUR) of a number of tokens of one model; an unknown model is priced like the default one (never zero)."""
    pin, pout = CLAUDE_PRICES.get(model or MODEL, (CLAUDE_INPUT_PER_MTOK, CLAUDE_OUTPUT_PER_MTOK))
    usd = (input_tokens / 1_000_000) * pin + (output_tokens / 1_000_000) * pout
    return round(usd * USD_TO_EUR, 4)


def merge_claude_usage(base, extra):
    """Sums two usage dicts ({input_tokens, output_tokens, calls, cost_eur}); either may be None. Used to add the usage of calls that were
    NOT counted in the per-job counter (the clip QC runs after the draft was made) to the job's claude_usage."""
    out = {"input_tokens": 0, "output_tokens": 0, "calls": 0, "cost_eur": 0.0}
    for d in (base, extra):
        for k in ("input_tokens", "output_tokens", "calls"):
            out[k] += int((d or {}).get(k, 0) or 0)
        out["cost_eur"] += float((d or {}).get("cost_eur", 0) or 0)
    out["cost_eur"] = round(out["cost_eur"], 4)
    return out


def get_claude_cost():
    """Real Claude API cost for the current job, in EUR."""
    i = _claude_usage["input_tokens"]; o = _claude_usage["output_tokens"]
    extra = round(_claude_usage.get("extra_cost_eur", 0.0), 6)
    return {
        "input_tokens": i, "output_tokens": o, "calls": _claude_usage["calls"],
        "extra_cost_eur": extra,
        "cost_eur": round(claude_cost_eur(i, o) + extra, 4),
    }

MODEL = "claude-haiku-4-5-20251001"  # cheapest current model; upgrade to
                                       # claude-sonnet-5 if extraction quality
                                       # proves unreliable on tricky listings

CATEGORIES = ["exterior", "living", "kitchen", "bedrooms", "bathrooms", "outdoor"]
PRIORITY_ORDER = ["exterior", "living", "kitchen", "bedrooms", "bathrooms", "outdoor"]

CATEGORY_ITALIAN_LABELS = {
    "exterior": "facciata/esterno dell'edificio",
    "living": "soggiorno",
    "kitchen": "cucina",
    "bedrooms": "camere da letto",
    "bathrooms": "bagni",
    "outdoor": "spazi esterni (giardino/terrazza)",
    "laundry": "lavanderia",
    "office": "studio",
    "garage": "garage",
}
# 2026-12-11 (USA item a, block 245): the same scene names in English, for the English narration prompt
CATEGORY_ENGLISH_LABELS = {
    "exterior": "building exterior / facade",
    "living": "living room",
    "kitchen": "kitchen",
    "bedrooms": "bedroom",
    "bathrooms": "bathroom",
    "outdoor": "outdoor space (garden / terrace)",
    "laundry": "laundry room",
    "office": "home office",
    "garage": "garage",
}


def scene_labels(categories, lang="it") -> list:
    """The scene names given to the narration prompt, in the narration language (Italian as before)."""
    table = CATEGORY_ENGLISH_LABELS if lang == "en" else CATEGORY_ITALIAN_LABELS
    return [table.get(c, c) for c in categories]


# 2026-11-16 (Michele): the labels an agency picks in Relinx ("Seleziona una didascalia...", 18 entries). ONE table for every spelling: the
# 18 Italian captions, the six English category names and plurals. Anything not in the table stays "uncategorized" (Claude vision decides, as
# before). "floorplan" is not a photo to animate: it never becomes a scene. Rooms that are not one of the six categories (entrance, corridor,
# cellar, garage, storeroom) are valid captions but stay "uncategorized": vision names them and they leave the selection, as today.
PARTNER_LABELS = {
    "bagno": "bathrooms", "bagni": "bathrooms", "bathroom": "bathrooms", "bathrooms": "bathrooms",
    "camera da letto": "bedrooms", "camere da letto": "bedrooms", "cameretta": "bedrooms", "bedroom": "bedrooms", "bedrooms": "bedrooms",
    "cucina": "kitchen", "kitchen": "kitchen",
    "salone": "living", "soggiorno": "living", "living": "living", "living room": "living",
    "facciata esterna": "exterior", "facciata": "exterior", "esterno": "exterior", "exterior": "exterior",
    "giardino": "outdoor", "terrazzo": "outdoor", "balcone": "outdoor", "cortile": "outdoor", "vista": "outdoor", "outdoor": "outdoor",
    "ingresso": "uncategorized", "corridoio": "uncategorized", "cantina": "uncategorized", "garage": "uncategorized", "ripostiglio": "uncategorized",
    "planimetria": "floorplan", "floorplan": "floorplan", "floor plan": "floorplan",
}


def normalise_label(text) -> str:
    """lower case, no accents or punctuation, single spaces, no trailing number ("Camera da letto 2" -> "camera da letto")."""
    import unicodedata
    t = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"[^a-z0-9]+", " ", t).strip()
    return re.sub(r"\s+\d+$", "", t)


def partner_photo_category(*texts):
    """The category a partner photo gets from the texts it came with (category field first, then the caption fields), the original text it
    was read from, and the table word. Returns (category, original_text, kind): category is one of CATEGORIES, "uncategorized" or "floorplan";
    kind is "label" when a text was recognised, "" when none was (category "uncategorized", original_text = first non-empty text or "")."""
    first = ""
    for t in texts:
        t = str(t or "").strip()
        if not t or t.lower() == "uncategorized":
            continue
        first = first or t
        hit = PARTNER_LABELS.get(normalise_label(t))
        if hit:
            return hit, t, "label"
    return "uncategorized", first, ""


def derive_available_category_order(photos: list, priority_order: list = None) -> list:
    """Returns the subset of priority_order categories that have at least
    one real photo, in priority_order's sequence -- this IS the actual
    scene sequence the video will show. Lightweight on purpose: only
    checks presence, no quality ranking, no API calls."""
    order = priority_order if priority_order is not None else PRIORITY_ORDER
    present = {p.get("category") for p in photos if not photo_exclusion(p) and not p.get("risk_excluded")}   # only photos that are really usable (2026-11-06; risk 2026-12-10)
    return [cat for cat in order if cat in present]

# 2026-11-03 (Michele): "teniamo i motivi delle selezioni per capire se funziona e come". For every photo: where its category came from and why it left the selection.
EXCLUSION_REASONS = {"vision_illustration": "illustrazioni o render", "vision_aerial": "viste aeree o dall'alto", "vision_hall": "ingressi o corridoi",
                     "vision_refine": "esterni non confermati", "vision_label_mismatch": "etichetta del partner non corrisponde alla foto", "vision_quality": "scarsa qualit\u00e0", "duplicate": "foto duplicata", "partner_floorplan": "planimetria", "vision_banner": "banner o scritta sulla foto (es. venduto)", "overlay": "watermark o logo sulla foto", "portrait": "foto verticale",
                     "too_small": "foto troppo piccola"}


def flagged_exclusion(p: dict):
    """2026-12-02: the reason a photo was FLAGGED out (duplicate, portrait, watermark/logo, poor quality), or None. Part of photo_exclusion; the selection uses
    only this part, because a photo in a category outside CATEGORIES (premium: laundry, office, garage) is usable there."""
    if p.get("duplicate_of"):
        return EXCLUSION_REASONS["duplicate"]
    if p.get("too_small"):                  # 2026-12-09 (Michele, job 14d49346): under MIN_PHOTO_LONG_SIDE, out BEFORE selection and narration (check_photo_size)
        return EXCLUSION_REASONS["too_small"]
    if p.get("portrait_rejected"):          # 2026-12-02 (Michele): landscape only; a portrait photo, also one saved sideways, is out (check_photo_orientation)
        return EXCLUSION_REASONS["portrait"]
    if p.get("overlay_rejected"):
        return EXCLUSION_REASONS["overlay"]
    if p.get("quality_rejected"):
        return EXCLUSION_REASONS["vision_quality"]
    return None


def photo_exclusion(p: dict):
    """The reason (Italian) why a photo is NOT usable, or None when it is. THE definition of "usable photo": the acceptance rule, the scene
    category order, the selection and the dashboard audit all read it (2026-11-06: before, the acceptance counted photos the selection threw away)."""
    flagged = flagged_exclusion(p)
    if flagged:
        return flagged
    cat = p.get("category")
    if cat in CATEGORIES:
        return None
    if p.get("category_source") == "vision_label_mismatch" and p.get("label_conflict"):
        lc = p["label_conflict"]
        names = {"living": "soggiorno", "kitchen": "cucina", "bedrooms": "camera", "bathrooms": "bagno", "exterior": "esterno", "outdoor": "spazio esterno"}
        names.update({k: v for k, v in OTHER_KINDS_IT.items() if k not in names})
        return "etichetta partner \u00ab" + names.get(lc.get("partner"), str(lc.get("partner"))) + "\u00bb ma la foto mostra: " + names.get(lc.get("vision"), str(lc.get("vision")))
    if p.get("category_source") == "vision_aerial" and p.get("other_kind") not in (None, "", "aerial", "other"):
        return OTHER_KINDS_IT.get(p["other_kind"], EXCLUSION_REASONS["vision_aerial"])      # 2026-11-08: flagged aerial, but a second look says what it really is
    if p.get("other_kind") and not EXCLUSION_REASONS.get(p.get("category_source")):
        return OTHER_KINDS_IT.get(p["other_kind"], "ambiente non riconosciuto")
    return EXCLUSION_REASONS.get(p.get("category_source")) or "ambiente non riconosciuto"


def build_photo_audit(photos: list) -> list:
    out, seen = [], set()
    for i, p in enumerate(photos or []):
        u = p.get("url")
        if u in seen:
            continue
        seen.add(u)
        out.append({"n": i + 1, "url": u, "label": p.get("label_it") or None, "category": p.get("category"),
                    "category_from_page": p.get("category_page") or p.get("category_before_source"),
                    "source": p.get("category_source") or "partner_or_page", "excluded": photo_exclusion(p),
                    "quality": p.get("quality"), "sharp": p.get("sharp"), "label_conflict": p.get("label_conflict"), "render_accepted": bool(p.get("render_accepted")),
                    "render_second_look": p.get("render_second_look"),
                    "turn": p.get("orientation_turn") or None})      # 2026-12-02: degrees the photo is turned by (read back by pick_alternative_photo after a restart)
    return out


# 2026-11-06 (Michele: two kitchen photos of the same picture were both selected): duplicates are recognised by the IMAGE, not only by the URL.
# One 256-bit difference hash per candidate photo; two photos closer than DUPLICATE_MAX_BITS bits are the same picture (re-encoded or resized copies
# differ by a few bits, different rooms by about half of them). The first photo in page order stays, the later ones get p["duplicate_of"]; photo_exclusion()
# then reports "foto duplicata", so the acceptance rule, the selection, the scene order and the dashboard all agree. PVS_PHOTO_DEDUPE=0 switches it off.
# 2026-12-09 (PHOTO-MIRROR-DUP, register 183/186): the same picture flipped left-right is also a duplicate (83bf8b76 living: plain distance 114 bits,
# mirrored 2). Each photo is also hashed flipped, and a photo is a copy when either hash is close to a photo already kept.
DUPLICATE_MAX_BITS = 8
DUPLICATE_MAX_PHOTOS = 60


def photo_dedupe_enabled() -> bool:
    return os.environ.get("PVS_PHOTO_DEDUPE", "1").strip().lower() not in ("0", "false", "no", "off")


def photo_hash_of_bytes(content: bytes, mirrored: bool = False) -> int:
    """Pure. 256-bit difference hash (16 rows of 16 left-right comparisons of a 17x16 grey thumbnail) of an image, as an integer.
    mirrored=True hashes the image flipped left-right (to recognise a mirrored copy)."""
    import io
    from PIL import Image
    im = Image.open(io.BytesIO(content)).convert("L")
    if mirrored:
        im = im.transpose(Image.FLIP_LEFT_RIGHT)
    im = im.resize((17, 16), Image.LANCZOS)
    px = list(im.getdata())
    bits = 0
    for row in range(16):
        for col in range(16):
            bits = (bits << 1) | (1 if px[row * 17 + col] > px[row * 17 + col + 1] else 0)
    return bits


def mark_duplicate_photos(photos: list, fetch=None) -> dict:
    """Tags later copies of the same picture with p["duplicate_of"] = url of the one kept. Only photos with a real category are looked at (at most
    DUPLICATE_MAX_PHOTOS). A photo that cannot be downloaded or read is simply kept. Never raises. Returns {"enabled", "checked", "duplicates"}."""
    if not photo_dedupe_enabled():
        return {"enabled": False}
    try:
        fetch = fetch or (lambda p: fetch_photo_bytes(p.get("url"), p.get("original_url"), timeout=20))
        cands, seen = [], set()
        for p in photos or []:
            u = p.get("url")
            if p.get("category") in CATEGORIES and u and u not in seen and not p.get("duplicate_of"):
                seen.add(u)
                cands.append(p)
        cands = cands[:DUPLICATE_MAX_PHOTOS]

        def one(p):
            try:
                r = fetch(p)
                return (photo_hash_of_bytes(r["content"]), photo_hash_of_bytes(r["content"], mirrored=True)) if r.get("ok") else None
            except Exception:
                return None
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=CLASSIFY_WORKERS) as ex:
            hashes = list(ex.map(one, cands))
        kept, dups = [], 0
        for p, hm in zip(cands, hashes):
            if hm is None:
                continue
            h, m = hm
            p["photo_hash"] = format(h, "064x")
            twin = next((q for qh, q in kept if min(bin(qh ^ h).count("1"), bin(qh ^ m).count("1")) <= DUPLICATE_MAX_BITS), None)
            if twin is not None:
                p["duplicate_of"] = twin.get("url")
                dups += 1
            else:
                kept.append((h, p))
        log.info(f"[Scraper] Photo duplicates: checked {len(cands)}, duplicates {dups}")
        return {"enabled": True, "checked": len(cands), "duplicates": dups}
    except Exception as e:
        log.warning(f"[Scraper] Photo duplicate check failed as a whole: {e}")
        return {"enabled": True, "error": str(e)[:160]}


def finish_photo_classification(photos: list) -> dict:
    """The ONE step both workflows (URL and Relinx) run after the categories are known: facade/balcony verified by vision, then duplicate pictures marked.
    Returns the classification summary stored in the job's selection_report."""
    summary = refine_exterior_outdoor_with_vision(photos)
    summary["duplicates"] = mark_duplicate_photos(photos)
    return summary


def refusal_report(photos: list) -> dict:
    """What the dashboard input panel shows for a listing that was REFUSED: the photo audit (every photo, its category and why it was excluded)."""
    seen = {p.get("url") for p in photos or []}
    return {"photo_audit": build_photo_audit(photos), "excluded_counts": exclusion_counts(photos), "photos_total": len(seen), "refused": True}


def exclusion_counts(photos: list) -> dict:
    n, seen = {}, set()
    for p in photos or []:
        u = p.get("url")
        if u in seen:
            continue
        seen.add(u)
        r = photo_exclusion(p)
        if r:
            n[r] = n.get(r, 0) + 1
    return n


MIN_USABLE_PHOTOS = 5

# 2026-11-16 (Michele, real Relinx jobs 748be538 / 12940f6f): every partner description ends with the AGENCY's own presentation (history, team, training), not the property:
# "ignore it, we will find it always or almost always". ONE place, used by the partner intake only (the sentences are dropped BEFORE narration, captions, validators and the stored source text).
_AGENCY_TEXT_RE = re.compile(r"\b(agenzia|agenzie|gruppo|professionisti|clientela|formazione)\b|esperienza consolidata|\bsi occupa dal\b|\bil nostro (team|staff|gruppo)\b|\b(contattaci|chiamaci)\b", re.I)
AGENCY_TEXT_MIN_KEEP_CHARS = 80


# 2026-12-11 (block 245): an English listing ends with the agents' names, the showing instructions and disclaimers ("For immediate showings email
# <agents> at <brokerage>", "some pictures are virtually staged"): dropped from the text the English narration is written from. Used ONLY for lang "en".
_AGENCY_TEXT_RE_EN = re.compile(r"\b(showings?|realtors?|brokers?|brokerage|listing agent|our team|contact us|call us|e-?mail|text us|"
                                r"virtually stage[d]?|virtual staging|real estate (?:group|team|company|international)|international real estate|"
                                r"equal housing|information deemed reliable|not guaranteed|sotheby|compass|corcoran|coldwell|keller williams|"
                                r"douglas elliman|re/max|remax|century 21|christie)", re.I)


def strip_agency_text(text: str, lang: str = "it") -> tuple:
    """(clean_text, removed_sentences). Drops the sentences that talk about the agency itself. Fail-safe: if nothing sensible would be left (less than
    AGENCY_TEXT_MIN_KEEP_CHARS characters) the ORIGINAL text is returned and nothing is reported as removed. Never raises. PVS_STRIP_AGENCY_TEXT=0 switches it off."""
    try:
        if os.getenv("PVS_STRIP_AGENCY_TEXT", "1").strip().lower() in ("0", "false", "no", "off"):
            return text, []
        original = str(text or "")
        kept_blocks, removed = [], []
        for block in re.split(r"(\n\s*\n)", original):
            if not block.strip() or re.fullmatch(r"\n\s*\n", block):
                kept_blocks.append(block)
                continue
            parts = re.split(r"(?<=[.!?])\s+", block.strip())
            _rx = _AGENCY_TEXT_RE_EN if lang == "en" else _AGENCY_TEXT_RE
            keep = [x for x in parts if not _rx.search(x)]
            removed.extend(x for x in parts if _rx.search(x))
            kept_blocks.append(" ".join(keep))
        clean = "".join(kept_blocks).strip()
        clean = re.sub(r"\n{3,}", "\n\n", clean)
        if not removed:
            return original, []
        if len(re.sub(r"\s+", "", clean)) < AGENCY_TEXT_MIN_KEEP_CHARS:
            return original, []
        return clean, removed
    except Exception:
        return text, []

MIN_ENVIRONMENT_TYPES = int(os.getenv("PVS_MIN_ENVIRONMENT_TYPES", "4"))   # 2026-11-06: default 4 = the rule; lowered ONLY by a deliberate test-instance switch (1327 forced trial)
_STANDARD_TYPES_IT = "facciata, soggiorno, cucina, camera da letto, bagno, balcone/giardino"


def check_listing_acceptance(photos: list) -> dict:
    """2026-10-12 (3B): standard-video acceptance rule, run BEFORE any narration/TTS is paid for.
    A listing is accepted only with at least MIN_USABLE_PHOTOS usable photos (a real category, de-duplicated
    by URL) AND at least MIN_ENVIRONMENT_TYPES distinct environment types. Otherwise it is rejected with the
    code "insufficient_photos" and an Italian reason an operator or a partner API can show as it is."""
    seen, by_cat = set(), {}
    for p in photos or []:
        cat, url = p.get("category"), p.get("url")
        if cat in CATEGORIES and url and url not in seen and not photo_exclusion(p):   # 2026-11-06: usable = photo_exclusion(p) is None (duplicates and quality rejects do not count)
            seen.add(url)
            by_cat[cat] = by_cat.get(cat, 0) + 1
    usable = sum(by_cat.values())
    types_found = [c for c in PRIORITY_ORDER if c in by_cat]
    missing = [c for c in PRIORITY_ORDER if c not in by_cat]
    result = {"ok": True, "code": None, "message": None, "usable_photos": usable,
              "environment_types": types_found, "missing_types": missing,
              "min_photos": MIN_USABLE_PHOTOS, "min_types": MIN_ENVIRONMENT_TYPES}
    if usable >= MIN_USABLE_PHOTOS and len(types_found) >= MIN_ENVIRONMENT_TYPES:
        return result
    found_it = ", ".join(CATEGORY_ITALIAN_LABELS[c] for c in types_found) or "nessuno"
    only_outside = bool(types_found) and set(types_found) <= {"exterior", "outdoor"}
    msg = (f"Annuncio non idoneo al video standard: {usable} foto utilizzabili e {len(types_found)} tipi di ambiente "
           f"(servono almeno {MIN_USABLE_PHOTOS} foto e {MIN_ENVIRONMENT_TYPES} ambienti diversi tra: {_STANDARD_TYPES_IT}). "
           f"Ambienti trovati: {found_it}.")
    if missing:
        msg += " Mancano: " + ", ".join(CATEGORY_ITALIAN_LABELS[c] for c in missing) + "."
    if only_outside:
        msg += " Le foto mostrano solo esterni: servono anche gli interni."
    excl = exclusion_counts(photos)
    if excl:
        msg += " Foto escluse: " + ", ".join(f"{n} {r}" for r, n in sorted(excl.items(), key=lambda x: -x[1])) + "."
    result["excluded"] = excl
    # 2026-12-02 (Michele, choice B): a listing refused because of portrait photos is "insufficient_photos" like any other (Relinx: input_not_suitable with this
    # Italian text, whose "Foto escluse" list names the "foto verticale"); NOT unsupported_format, which Relinx receives as generation_failed.
    result.update({"ok": False, "code": "insufficient_photos", "message": msg})
    log.warning(f"[Scraper] Listing rejected (insufficient_photos): {msg}")
    return result


# 2026-11-08 (Michele: "non possiamo avere 2 descrizioni che si possono contraddire"): the separate "furnished or empty" question is GONE.
# What a photo shows, empty rooms included, comes from the ONE vision answer (_describe_photo): an empty room is "emptyroom", excluded when it has no
# label from the partner and used when it has one. The refusal message lists the excluded photos (empty rooms included) as it always did.
ACCEPTANCE_SHORT_REASON = {"insufficient_photos": "foto insufficienti"}
PORTRAIT_REFUSAL_MESSAGE = "Photos are mostly vertical (portrait): this format is not supported at the moment."   # the SAME text as api_server's job-level vote


def acceptance_short_reason(acceptance: dict) -> str:
    # short Italian reason for a push notification, from the failure code (one table for every gate)
    return ACCEPTANCE_SHORT_REASON.get((acceptance or {}).get("code"), "non idoneo")


def check_listing_scope(photos: list) -> dict:
    """The ONE gate both workflows call before narration: the photo rule (check_listing_acceptance). Kept as a named gate so both callers stay as
    they are; the furnished rule that used to follow was a second description of the same photos and was removed (2026-11-08)."""
    return check_listing_acceptance(photos)


SUPPORTED_DOMAINS = {"immobiliare.it", "www.immobiliare.it", "idealista.it", "www.idealista.it",
                     "casa.it", "www.casa.it", "annunci.getrix.it"}

BASE_DIR = Path(__file__).parent
REQUESTED_SITES_FILE = BASE_DIR / "scraper_site_requests.json"

EXTRACTION_PROMPT = """Fetch this real estate listing page: {url}

Extract and return ONLY a JSON object (no other text, no markdown code fences) with this exact structure:

{{
  "photos": [
    {{"url": "...", "label_it": "...", "category": "one of: exterior, living, kitchen, bedrooms, bathrooms, outdoor, laundry, office, garage, uncategorized"}}
  ],
  "description": "...",
  "price": "...",
  "address": "..."
}}

Rules:
- Only include real property photos in "photos" — EXCLUDE floor plan diagrams and any agent/agency headshot or logo images.
- "label_it" is the photo's own caption/label as shown on the page, in whatever language the site uses.
- Map each photo's label to exactly one category: exterior (building facade, outdoor view of the property itself), living (living room, dining room, study; NOT entrance hall, corridor, hallway or stairs, which must be uncategorized), kitchen, bedrooms, bathrooms, outdoor (garden, terrace, courtyard, parking area, land/terrain), laundry (laundry/utility room -- 2026-07-24: previously lumped into bathrooms, now its own category so it can appear as an extra scene when a longer video needs it), office (study/home office, distinct from a general living-area study), garage (garage, carport, covered parking specifically -- distinct from general outdoor parking). If a label doesn't clearly fit any of these, use "uncategorized".
- If the page provides a larger/original-resolution version of each photo (e.g. via a lightbox, srcset, or a "view full size" link), use that URL instead of a thumbnail/compressed variant.
- "description" is the full property description text from the listing (not a shortened meta/preview version).
- "price" and "address" as shown on the page.
"""


# ── Domain support / "request a new site" workflow ──────────────────────────

def is_supported_domain(url: str) -> bool:
    domain = urlparse(url).netloc.lower()
    return domain in SUPPORTED_DOMAINS


def log_site_request(url: str) -> None:
    """Records a request for an unsupported domain so it can be reviewed for
    adding real support later, rather than silently failing or guessing at
    an unfamiliar site's structure."""
    domain = urlparse(url).netloc.lower()
    requests_log = []
    if REQUESTED_SITES_FILE.exists():
        try:
            requests_log = json.loads(REQUESTED_SITES_FILE.read_text())
        except Exception:
            requests_log = []
    requests_log.append({"domain": domain, "example_url": url,
                          "requested_at": __import__("datetime").datetime.now().isoformat()})
    REQUESTED_SITES_FILE.write_text(json.dumps(requests_log, indent=2))
    log.info(f"[Scraper] Logged unsupported-site request: {domain}")


# ── Image resolution upgrade (best-effort, cheap HEAD requests) ────────────

_RESOLUTION_UPGRADE_PATTERNS = [
    (r"/m-c\.jpg$", "/xl-c.jpg"),
    (r"/m-c\.jpg$", "/xl.jpg"),
    (r"/m-c\.jpg$", "/original.jpg"),
    (r"-c\.jpg$", ".jpg"),
    (r"_th\.jpg$", "_hd.jpg"),   # 2026-10-15: annunci.getrix.it serves thumbnails as _th and full size as _hd
]


_TRUNCATED_PHOTO_URL = re.compile(r"^(https?://[^/?#]+/image/\d+)/?$")


def normalize_photo_url(url: str) -> str:
    """2026-10-12: the page reader sometimes returns an immobiliare CDN photo URL WITHOUT its file
    name (".../image/1963262752/" -> 404; verified live: the same id answers 200 with "/m-c.jpg",
    "/xl-c.jpg" and "/xl.jpg"). Such a URL is rewritten to the canonical "/m-c.jpg" form, which the
    existing try_upgrade_resolution() then upgrades exactly like any other photo. Everything else
    is returned unchanged."""
    m = _TRUNCATED_PHOTO_URL.match(url or "")
    return (m.group(1) + "/m-c.jpg") if m else url


def try_upgrade_resolution(image_url: str) -> dict:
    """Attempts a few common CDN size-suffix substitutions via a cheap HEAD
    request, returning the first one that responds successfully. Falls back
    to the original URL if none work — this is a best-effort heuristic, not
    a confirmed-correct mechanism, since it hasn't been validated against
    which pattern (if any) actually serves a genuinely higher-resolution
    image rather than just a differently-named same-size file.

    Returns {"url": str, "upgraded": bool} — the upgraded flag makes this
    visible/loggable instead of a silent no-op when nothing works.
    """
    for pattern, replacement in _RESOLUTION_UPGRADE_PATTERNS:
        candidate = re.sub(pattern, replacement, image_url)
        if candidate == image_url:
            continue
        try:
            resp = requests.head(candidate, timeout=5)
            if resp.status_code == 200:
                return {"url": candidate, "upgraded": True}
        except Exception:
            continue
    return {"url": image_url, "upgraded": False}


# ── Shared photo fetch (2026-10-12, 3A) ─────────────────────────────────────
# ONE place that downloads a photo, used by download_photo(), rank_photos_by_quality()
# and classify_uncategorized_photo() -- they used to each call requests.get() on their
# own. try_upgrade_resolution() only checks the "upgraded" URL with a HEAD request, but
# the real GET can still answer 403 ("Bad Parameters"); the original URL is kept in
# photo["original_url"] and tried second, so one bad upgraded URL no longer fails a job.

def fetch_photo_bytes(url: str, fallback_url: str = None, timeout: int = 20, attempts: int = 1, as_used: bool = True, apply_turn: bool = True) -> dict:
    """Returns {"ok", "content", "url_used", "used_fallback", "error"}.
    2026-11-12 (Michele, listing 105): "content" is the photo AS THE VIDEO WILL USE IT (cut to the video shape, a portrait photo becomes a 16:9 band), because
    this is the ONE place every stage downloads a photo from (classification, duplicates, quality, ranking, room-feature check, scene facts, the download of
    the chosen photos): they all judge the same picture the video is made from. as_used=False gives the original bytes.
    Per URL: transient failures (timeout, connection error, HTTP 429/5xx) are retried up
    to `attempts` times with a short backoff; other 4xx are permanent for that URL."""
    urls = [url]
    if fallback_url and fallback_url != url:
        urls.append(fallback_url)
    errors = []
    for idx, u in enumerate(urls):
        last_error = "unknown"
        permanent = False
        for attempt in range(attempts):
            try:
                resp = requests.get(u, timeout=timeout)
                if resp.status_code == 429 or resp.status_code >= 500:
                    last_error = f"HTTP {resp.status_code}"
                else:
                    resp.raise_for_status()  # other 4xx -> permanent for this URL
                    raw = _turned(resp.content, _PHOTO_TURN.get(url) if apply_turn else None)   # 2026-12-02: a photo found turned is turned back BEFORE any stage sees it
                    return {"ok": True, "content": _photo_as_used(raw) if as_used else raw, "url_used": u,
                            "used_fallback": idx > 0, "error": None}
            except requests.HTTPError as e:
                last_error = f"download failed: {e}"
                permanent = True
                break
            except Exception as e:
                last_error = str(e)
            if attempt < attempts - 1:
                time.sleep(1.5 * (attempt + 1))
        errors.append(last_error if permanent else f"download failed after {attempts} attempts: {last_error}")
    return {"ok": False, "content": None, "url_used": None, "used_fallback": False,
            "error": " | fallback: ".join(errors)}


# ── Core extraction ─────────────────────────────────────────────────────────

# 2026-10-27: was 4096; a listing with many photos made the JSON stop in the middle (JSON parse failed, line 357). Output is billed only for what is written.
EXTRACTION_MAX_TOKENS = 12000


def extract_listing(url: str, attempt_resolution_upgrade: bool = True) -> dict:
    """
    Returns:
      {
        "ok": bool,
        "photos": [ {"url": str, "label_it": str, "category": str}, ... ],
        "description": str,
        "price": str | None,
        "address": str | None,
        "error": str | None,
      }
    """
    if not is_supported_domain(url):
        log_site_request(url)
        return {"ok": False, "photos": [], "description": "", "price": None,
                "address": None,
                "error": f"Site not yet supported: {urlparse(url).netloc}. "
                         f"Request logged — upload photos manually for now."}

    raw = ""
    json_str = ""
    try:
        client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        response = _track_claude(client.messages.create(
            model=MODEL,
            max_tokens=EXTRACTION_MAX_TOKENS,
            tools=[{"type": "web_fetch_20250910", "name": "web_fetch", "max_uses": 1}],
            extra_headers={"anthropic-beta": "web-fetch-2025-09-10"},
            messages=[{"role": "user", "content": EXTRACTION_PROMPT.format(url=url)}],
        ))

        text_parts = [b.text for b in response.content if getattr(b, "type", None) == "text"]
        raw = "".join(text_parts).strip()

        if getattr(response, "stop_reason", None) == "max_tokens":
            return {"ok": False, "photos": [], "description": "", "price": None, "address": None,
                    "error": f"Listing too large: the extraction answer was cut at {EXTRACTION_MAX_TOKENS} tokens (stop_reason=max_tokens), so it is not valid JSON."}

        if not raw:
            block_types = [getattr(b, "type", "?") for b in response.content]
            return {"ok": False, "photos": [], "description": "", "price": None,
                    "address": None,
                    "error": f"No text content in response. stop_reason={response.stop_reason}, "
                             f"content block types={block_types}"}

        json_str = raw
        fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.DOTALL)
        if fence_match:
            json_str = fence_match.group(1)
        else:
            brace_match = re.search(r"\{.*\}", raw, re.DOTALL)
            if brace_match:
                json_str = brace_match.group(0)

        data = json.loads(json_str)

        for p in data.get("photos", []):
            if p.get("url"):
                # 2026-10-15: some sites (annunci.getrix.it) write photo paths relative to the page ("/foto/7039/x_th.jpg");
                # made absolute here, in the single extraction point, so every site benefits.
                p["url"] = normalize_photo_url(urljoin(url, p["url"]))
            if p.get("category") not in CATEGORIES:
                p["category"] = "uncategorized"
            if attempt_resolution_upgrade and p.get("url"):
                p["original_url"] = p["url"]   # 2026-10-12: kept so a failing upgraded URL can fall back to it
                upgrade_result = try_upgrade_resolution(p["url"])
                p["url"] = upgrade_result["url"]
                p["resolution_upgraded"] = upgrade_result["upgraded"]

        data["ok"] = True
        data["error"] = None
        return data

    except json.JSONDecodeError as e:
        return {"ok": False, "photos": [], "description": "", "price": None,
                "address": None, "error": f"JSON parse failed: {e}. Extracted text was: {json_str[:500]}"}
    except Exception as e:
        return {"ok": False, "photos": [], "description": "", "price": None,
                "address": None, "error": str(e)}


# ── Uncategorized-photo fallback via existing vision QC ─────────────────────

_VISION_DESCRIBE_PROMPT = (
    "Look at this real estate photo and answer with THREE words: first WHAT it mainly shows, then WHAT KIND of picture it is, then HOW it is rotated.\n\n"
    "FIRST word (exactly one of these):\n"
    "- exterior: the building's exterior walls and windows seen from the street OR from an inner courtyard. If the main subject is the building's outer walls, it is exterior even if a courtyard is visible.\n"
    "- living: only when a sofa, lounge or dining table is the main subject.\n"
    "- kitchen: choose kitchen whenever cabinets, hob, sink or appliances are the main subject, even in an open-plan room.\n"
    "- bedrooms: a bedroom or sleeping area where a BED (or cot) is visible (also the sleeping area of a studio flat).\n"
    "- bathrooms: bathroom, toilet, shower room.\n"
    "- outdoor: a PRIVATE outdoor space belonging to this home: balcony, terrace, private garden, or the view from that balcony/terrace, or the view FROM A WINDOW of this home (skyline, rooftops, city, sea, countryside) when the view itself is the main subject. A shared or condominium space (courtyard, portico, shared balcony or walkway) is NOT outdoor: answer shared.\n"
    "- emptyroom: an EMPTY or unfurnished ordinary room (bare floor and walls, no furniture) whose use you cannot tell, e.g. an empty bedroom or living room. An empty or unfurnished living room or open-plan room is emptyroom, NOT hall.\n"
    "- hall: entrance hall, corridor, hallway or landing inside the home (a passage with doors, not a room to stay in). ALSO hall: any photo taken inside a passage, doorway or landing where two or more doorways or openings frame the view, even when a kitchen, bathroom or bedroom can be seen through them; this answer wins over every room answer below and above.\n"
    "- stairs: a staircase.\n"
    "- floorplan: a floor plan, drawing or map of the layout.\n"
    "- shared: shared building areas (courtyard, portico, lobby, lift, communal garden, street) and a landmark or monument photographed from outside the property (not as seen from this home's own balcony, terrace or window).\n"
    "- parking: a parking area, car park, parking spaces or driveway (outdoors or in a garage).\n"
    "- storage: a storage room, pantry or utility room (shelves, boxes, boiler).\n"
    "- closet: a walk-in closet or dressing room.\n"
    "- cellar: a cellar, basement or cantina.\n"
    "- aerial: a real photograph taken FROM THE AIR (drone or aerial view looking down on roofs, streets or land from high above), a satellite image or a map; ALSO a photo taken from a high point (upper-floor balcony, roof, terrace edge, hill) that looks clearly DOWNWARDS so that streets, roofs, gardens or cars below fill much of the picture. A view that looks straight out at the horizon from a balcony is NOT aerial.\n"
    "- detail: a close-up of a detail, an object, a single tree or plant, a door or a wall.\n"
    "- other: anything else.\n\n"
    "SECOND word: photo, banner, marked or render.\n"
    "- photo: a real photograph taken by a person.\n"
    "- banner: a real photograph with a ribbon, banner, stamp or big text laid over it that states the sale status or an offer (for example VENDUTO, SOLD, RISERVATO, AFFITTATO, TRATTATIVA RISERVATA, NUOVO PREZZO). A small logo or a faint watermark is NOT a banner: that is photo.\n"
    "- marked: a real photograph with a graphic laid OVER it that is not part of the room: a semi-transparent watermark or logo of a listing portal "
    "(for example immobiliare.it), or a logo, ribbon, banner or contact bar of the real estate agency. A sign, poster, notice, label or any printed text that is part "
    "of the scene itself (on a wall, a door, a product) is NOT marked: that is photo.\n"
    "- render: a drawing, an architectural render, a CGI image, a 3D visualisation or a sketch (even if it looks realistic, with perfect colours, "
    "people drawn as silhouettes or a computer-generated sky and plants).\n\n"
    "THIRD word: upright, sideways or inverted. This is ONLY about how the picture is ROTATED, never about the room or the photographer's style.\n"
    "- upright: the picture is the right way up: the floor is at the bottom, the ceiling or sky at the top, walls and door frames are vertical. A slightly tilted horizon or a deliberate wide-angle look is still upright. If you are not sure, answer upright.\n"
    "- sideways: the picture is turned by a quarter turn: the floor, the ground or the ceiling is along the LEFT or RIGHT edge, and walls, door frames, tubs or furniture that should be vertical run horizontally.\n"
    "- inverted: the picture is upside down: the floor or ground is at the TOP and the ceiling or sky at the bottom.\n\n"
    "Answer with ONLY three words, for example: kitchen photo upright"
)
DESCRIBE_WHAT = ("exterior", "living", "kitchen", "bedrooms", "bathrooms", "outdoor", "emptyroom", "hall", "stairs", "floorplan", "shared", "parking",
                 "storage", "closet", "cellar", "aerial", "detail", "other")
def _vision_side_from_env(default=768):
    try:
        return max(256, min(1568, int(os.environ.get("PVS_VISION_MAX_SIDE", default))))     # 2026-11-17: test knob (768 vs 1280), default unchanged
    except Exception:
        return default


VISION_MAX_SIDE = _vision_side_from_env()


def _image_b64_for_vision(content: bytes, max_side: int = 0) -> str:
    """Downscaled JPEG (max side VISION_MAX_SIDE) as base64: enough to recognise a room, far cheaper and faster than the
    full-resolution original. Falls back to the original bytes if Pillow cannot read the image."""
    import base64, io
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(content)).convert("RGB")
        side = max_side or VISION_MAX_SIDE
        img.thumbnail((side, side))
        buf = io.BytesIO(); img.save(buf, "JPEG", quality=80)
        return base64.b64encode(buf.getvalue()).decode("utf-8")
    except Exception:
        return base64.b64encode(content).decode("utf-8")


def _vision_word_from_b64(b64_images: list, prompt: str, label: str = "", words: int = 1, max_tokens: int = 20, marker: str = "", model: str = "") -> tuple:
    """The ONE place that sends one or more photos (already base64 JPEG) and a short question to Claude vision and returns the
    answer as one lowercase word (words=2: the first two words, joined by one space). (word, ok): ok is False only when the call itself failed.
    marker (e.g. "answer:"): the model may reason first; the words are read from AFTER the last marker (stronger models do not answer with
    the bare words: control test 2026-10-29), with max_tokens big enough for the reasoning (some models also "think" before the text).
    2026-10-29: split out of _vision_one_word so a question that needs a second image (the photo-quality check sends the whole
    photo and a crop at its real pixels) uses the same sender instead of a copy of it."""
    try:
        client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        content = [{"type": "text", "text": prompt}]
        for b64 in b64_images:
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}})
        response = client.messages.create(
            model=model or MODEL, max_tokens=max_tokens, messages=[{"role": "user", "content": content}],
        )
        response = _track_claude(response, model) if model else _track_claude(response)   # callers without a model keep the one-argument call
        raw = "".join(b.text for b in response.content if getattr(b, "type", None) == "text").strip().lower()
        if marker:
            if marker not in raw:
                return "", True          # no final answer line (reasoning cut off or ignored the format): unknown, never a problem
            raw = raw.rsplit(marker, 1)[1]
        if words > 1:
            return " ".join(re.findall(r"[a-z]+", raw)[:words]), True
        return re.sub(r"[^a-z]", "", raw), True
    except Exception as e:
        log.warning(f"[Scraper] Vision question failed for {label}: {e}")
        return "", False


# 2026-11-17: the classification question (room kind + photo / render / banner) ran on claude-haiku-4-5, the oldest model of the system. Test on the 16 GIAL
# photos: it called real interiors "render" (kitchen 5 of 5 times, a bedroom 2 of 3), saw the "VENDUTO" ribbon only 1 time in 3 (hall photos were fine).
# claude-sonnet-5-5 with the same prompt and room to reason in one sentence ("ANSWER: <kind> <source>") gave 48 of 48 stable answers on those photos.
# PVS_VISION_MODEL: "" / "default" / "legacy" = the old behaviour (MODEL, bare two words); any model id = that model with the ANSWER line.
VISION_REASONING_TOKENS = 300


def vision_model() -> str:
    v = os.environ.get("PVS_VISION_MODEL", "claude-sonnet-5-5").strip()
    return "" if v.lower() in ("", "default", "legacy", "off", "0") else v


def _answer_line_suffix(words: int) -> str:
    return ("\n\nYou may write ONE short sentence of reasoning first. Then finish with ONE final line of exactly this form, with exactly "
            + ("THREE words after the colon: ANSWER: <kind> <source> <orientation>" if words == 3 else
               "TWO words after the colon: ANSWER: <kind> <source>" if words == 2 else "ONE word after the colon: ANSWER: <word>"))


def _vision_one_word_from_bytes(content: bytes, label: str, prompt: str, words: int = 1) -> tuple:
    """2026-11-30: the sending half of _vision_one_word for a photo we already HAVE (manual upload: bytes, no URL). Same sender, same model branch.
    (word, ok): ok is False only when the call itself failed."""
    try:
        b64 = _image_b64_for_vision(content)
    except Exception as e:
        log.warning(f"[Scraper] Vision question failed for {label}: {e}")
        return "", False
    vm = vision_model()
    if not vm:
        return _vision_word_from_b64([b64], prompt, label, words=words)
    return _vision_word_from_b64([b64], prompt + _answer_line_suffix(words), label, words=words, max_tokens=VISION_REASONING_TOKENS, marker="answer:", model=vm)


def _vision_one_word(image_url: str, fallback_url: str, prompt: str, words: int = 1) -> tuple:
    """Downloads a listing photo, sends it downscaled with a short question to Claude vision (see _vision_word_from_b64) and
    returns the answer as one lowercase word. (word, ok): ok is False only when the call itself failed (download or API)."""
    try:
        fetched = fetch_photo_bytes(image_url, fallback_url, timeout=15)
        if not fetched["ok"]:
            raise RuntimeError(fetched["error"])
        b64 = _image_b64_for_vision(fetched["content"])
    except Exception as e:
        log.warning(f"[Scraper] Vision question failed for {image_url}: {e}")
        return "", False
    vm = vision_model()
    if not vm:
        return _vision_word_from_b64([b64], prompt, image_url, words=words)
    return _vision_word_from_b64([b64], prompt + _answer_line_suffix(words), image_url, words=words, max_tokens=VISION_REASONING_TOKENS, marker="answer:", model=vm)


_describe_cache: dict = {}


def _describe_photo(image_url: str, fallback_url: str = None) -> tuple:
    """THE one vision question per photo (2026-11-08): (what, source, ok). what is one of DESCRIBE_WHAT (anything else counts as "other"),
    source is "photo" or "render"; ok is False only when the call itself failed (never cached, callers keep their previous label).
    Room kind, render, aerial, hall / empty room / stairs / parking... are all READ from this single answer by the small wrappers below, so two checks
    can never describe the same photo differently. The answer is remembered per url for the run of one listing (cleared by resolve_uncategorized_photos)."""
    hit = _describe_cache.get(image_url)
    if hit is not None:
        return hit
    word, ok = _vision_one_word(image_url, fallback_url, _VISION_DESCRIBE_PROMPT, words=3)
    if not ok:
        return "other", "photo", False
    what, source, _orientation = _parse_describe(word)
    _describe_cache[image_url] = (what, source, True)
    return what, source, True


ORIENTATIONS = ("upright", "sideways", "inverted")


def _parse_describe(word: str) -> tuple:
    """(what, source, orientation) from the answer words of _VISION_DESCRIBE_PROMPT. The first two words are read exactly as before (the ONE parser, shared by
    the URL path and the manual path). 2026-11-30: the THIRD word is the orientation; missing or unknown = upright (an unclear answer is never a problem)."""
    toks = word.split()
    what = toks[0] if toks and toks[0] in DESCRIBE_WHAT else "other"
    source = "render" if len(toks) > 1 and toks[1] in ("render", "illustration", "rendering", "drawing", "sketch") else ("banner" if len(toks) > 1 and toks[1] == "banner" else ("marked" if len(toks) > 1 and toks[1] == "marked" else "photo"))
    if toks and toks[0] in ("render", "illustration"):
        what, source = "other", "render"
    orientation = toks[2] if len(toks) > 2 and toks[2] in ORIENTATIONS else "upright"
    return what, source, orientation


# ── 2026-12-02 (Michele, register blocks 139-140): landscape only. A portrait photo (also one saved sideways) is discarded in the selection; a landscape
# photo saved sideways or upside down is turned back. Method measured on 30 real photos turned 4 ways + the real sideways bathroom of job 575efc11:
# 90/90 turned photos and 36/36 turned bathrooms found, 30/30 upright photos left alone (the third word of _VISION_DESCRIBE_PROMPT found 56/90, 17/36).
ORIENTATION_PROMPT = (
    "These are FOUR copies of the SAME real-estate photo. Each copy is turned by a different amount (a quarter turn apart). "
    "They are given in order and labelled A, B, C and D.\n"
    "Which ONE copy shows the scene the right way up? The right way up means: the floor or the ground is at the BOTTOM, the ceiling or the "
    "sky is at the TOP, walls, door frames and windows are vertical, and fixtures that stand on the floor (toilet, bidet, bathtub, shower "
    "tray, bed, sofa, table, kitchen units) rest on the bottom edge, not on a side or at the top. Look at gravity, not at the style."
    "\n\nYou may write ONE short sentence of reasoning first. Then finish with ONE final line of exactly this form: ANSWER: <letter>"
)
ORIENTATION_BORDER_FRAC = 0.45   # a portrait photo padded to 16:9 has about 34 % white bars per side (photo_format.BORDER_MAX_FRAC, 25 %, is for the cut)
ORIENTATION_SOFT_EDGE_PX = 3     # JPEG blurs 1-2 lines between a white frame and the photo (measured: a frame edge off the 8-px grid had one blurred column)
_PHOTO_TURN = {}     # photo URL -> degrees to turn it (PIL, counter-clockwise); written ONLY by check_photo_orientation, read by fetch_photo_bytes


def orientation_check_enabled() -> bool:
    return os.getenv("PVS_ORIENTATION_CHECK", "1").strip().lower() not in ("0", "false", "no", "off")


def _turned(content: bytes, turn) -> bytes:
    """The photo turned by `turn` degrees (EXIF applied first). No turn: the bytes exactly as they are. Never raises: on error the original bytes."""
    if not turn:
        return content
    try:
        import photo_format
        img, _ = photo_format.open_upright(content)
        buf = io.BytesIO()
        img.rotate(turn, expand=True).save(buf, "JPEG", quality=95)
        return buf.getvalue()
    except Exception as e:
        log.warning(f"[Scraper] Could not turn the photo ({e}), using it as it is")
        return content


def photo_turn(content: bytes, label: str = "") -> tuple:
    """(turn, ok). turn = degrees that put the photo the right way up (0, 90, 180, 270), or None when the answer is not clear; ok is False only when the call
    itself failed. ONE call: the photo and its 3 other quarter turns, labelled A-D (copy k = the photo turned by 90*k)."""
    import photo_format
    try:
        img, _ = photo_format.open_upright(content)
        copies = []
        for k in range(4):
            buf = io.BytesIO()
            img.rotate(90 * k, expand=True).save(buf, "JPEG", quality=90)
            copies.append(_image_b64_for_vision(buf.getvalue()))
    except Exception as e:
        log.warning(f"[Scraper] Orientation check could not read {label}: {e}")
        return None, False
    word, ok = _vision_word_from_b64(copies, ORIENTATION_PROMPT, label, words=1, max_tokens=VISION_REASONING_TOKENS, marker="answer:",
                                     model=vision_model() or MODEL)
    if not ok:
        return None, False
    return (90 * "abcd".index(word), True) if len(word) == 1 and word in "abcd" else (None, True)


def check_photo_size(photos: list) -> dict:
    """2026-12-09 (Michele, job 14d49346: "Le foto si scartano prima di selezione e narrazione"): the pixel check of photo_usability on EVERY photo, before
    anything else, so a too-small photo is never selected and never narrated (before, it was found only when the chosen photos were downloaded, after the
    narration, and the scene was lost while a large photo of the same room existed). Measured on the photo as the video uses it (_photo_as_used, the same
    bytes download_photo checks); a tall file is left to the orientation check and the download. A photo that cannot be downloaded now is left as it is: the download step still checks it. Sets p["too_small"] = "WxH"."""
    from concurrent.futures import ThreadPoolExecutor
    summary = {"size_checked": 0, "too_small": 0}
    todo = [p for p in photos if p.get("url") and p.get("category_source") != "partner_floorplan"]

    def one(p):
        f = fetch_photo_bytes(p["url"], p.get("original_url"), timeout=15, attempts=DOWNLOAD_ATTEMPTS, as_used=False, apply_turn=False)
        # only the photo itself is judged: a fallback (the page's pre-upgrade, smaller URL) after a transient failure says nothing about it (review 2026-12-09)
        if not f["ok"] or f.get("used_fallback"):
            return None
        raw = photo_usability(f["content"])
        if raw.get("width") is None or raw["height"] > raw["width"]:
            return raw if raw.get("width") is None else None    # a tall file is portrait or a landscape saved sideways: the orientation check and the download decide
        # 2026-12-09 (job 14d49346, found on the real photos after release): judged on the photo AS THE VIDEO USES IT, the same bytes download_photo
        # checks. A wide 1024x424 photo becomes 753x424 once cut to 16:9: measured on the whole file it looked large and was dropped only later.
        return photo_usability(_photo_as_used(f["content"]))

    with ThreadPoolExecutor(max_workers=CLASSIFY_WORKERS) as ex:
        results = list(ex.map(one, todo))
    for p, use in zip(todo, results):
        if use is None or use.get("width") is None:      # not downloaded, or not an image: the later steps decide, as before
            continue
        summary["size_checked"] += 1
        if not use["ok"]:
            p["too_small"] = f"{use['width']}x{use['height']}"
            summary["too_small"] += 1
            log.info(f"[Scraper] photo too small, out before selection: {use['width']}x{use['height']} {p['url'][:90]}")
    return summary


def check_photo_orientation(photos: list) -> dict:
    """The FIRST photo check of both workflows (URL and partner), on the WHOLE photo (every later stage sees the 16:9 cut). For each photo: which way is up.
    Right way up and portrait -> p["portrait_rejected"] (photo_exclusion: "foto verticale"); landscape but turned -> the turn is registered for its URL and every
    later download (fetch_photo_bytes) gets it the right way up. A failed call or an unclear answer changes nothing (the photo is used as today)."""
    summary = {"checked": 0, "portrait_out": 0, "turned": 0, "not_clear": 0}
    summary.update(check_photo_size(photos))      # 2026-12-09: the size check runs first, in both workflows, also with the orientation check switched off
    if not orientation_check_enabled():
        return summary
    import photo_format
    from concurrent.futures import ThreadPoolExecutor
    todo = [p for p in photos if p.get("url") and p.get("category_source") != "partner_floorplan" and not p.get("too_small")][:MAX_SOURCE_CHECK]   # no vision call on a photo already out

    def one(p):
        f = fetch_photo_bytes(p["url"], p.get("original_url"), timeout=15, as_used=False, apply_turn=False)   # the photo as received
        if not f["ok"]:
            return None
        turn, ok = photo_turn(f["content"], p["url"])
        return (turn, ok, f["content"])

    with ThreadPoolExecutor(max_workers=CLASSIFY_WORKERS) as ex:
        results = list(ex.map(one, todo))
    for p, r in zip(todo, results):
        if not r or not r[1] or r[0] is None:
            summary["not_clear"] += 1
            continue
        turn, _ok, content = r
        try:
            img, _ = photo_format.open_upright(content)
            up = img.rotate(turn, expand=True) if turn else img
            W = up.size[0]
            l, t, rr, b = photo_format.border_box(up, soft=ORIENTATION_SOFT_EDGE_PX)    # the usual white border (25 %)
            wl, wt, wr, wb = photo_format.border_box(up, max_frac=ORIENTATION_BORDER_FRAC, soft=ORIENTATION_SOFT_EDGE_PX)
            H = up.size[1]
            sides = wl > 0 and W - wr > 0 and abs(wl - (W - wr)) <= 0.05 * W           # a wider frame counts only as padding: equal white bars on BOTH sides
            topbottom = wt > 0 and H - wb > 0 and abs(wt - (H - wb)) <= 0.05 * H      # ... or equal bars above AND below (a landscape photo in a tall frame)
            if sides or topbottom:
                l, t, rr, b = wl, wt, wr, wb
            w, h = rr - l, b - t
        except Exception as e:
            log.warning(f"[Scraper] Orientation: could not measure {p['url']}: {e}")
            summary["not_clear"] += 1
            continue
        summary["checked"] += 1
        p["orientation_turn"] = turn
        if h > w:
            p["portrait_rejected"] = True
            summary["portrait_out"] += 1
            log.info(f"[Scraper] Orientation: portrait, out ({w}x{h} once upright, turn {turn}): {p['url']}")
        elif turn:
            _PHOTO_TURN[p["url"]] = turn
            summary["turned"] += 1
            log.info(f"[Scraper] Orientation: turned by {turn}: {p['url']}")
        else:
            _PHOTO_TURN.pop(p["url"], None)          # a clear "right way up": no earlier turn of this URL is kept
    log.info(f"[Scraper] Orientation check: {summary}")
    return summary


def _describe_photo_bytes(content: bytes, label: str = "") -> tuple:
    """The same ONE question as _describe_photo, for a photo we already have (manual upload). (what, source, orientation, ok). Not cached."""
    word, ok = _vision_one_word_from_bytes(content, label, _VISION_DESCRIBE_PROMPT, words=3)
    if not ok:
        return "other", "photo", "upright", False
    what, source, orientation = _parse_describe(word)
    return what, source, orientation, True


def _classify_photo_vision(image_url: str, fallback_url: str = None) -> tuple:
    """Room kind read from the one answer. Returns (category, ok): category is one of CATEGORIES or "uncategorized" (hall, empty room, aerial, shared... );
    ok is False only when the call itself failed, so callers can keep a previous label."""
    what, _src, ok = _describe_photo(image_url, fallback_url)
    if not ok:
        return "uncategorized", False
    return (what if what in CATEGORIES else "uncategorized"), True


# ── Photo technical quality via Claude vision (2026-10-29) ───────────────────────────────────────────────────────────────
# Job cc33f8af: a portal photo full of JPEG blocks and with the portal's watermark across the main subject gave a bad clip
# start frame. The ranking prompt now also penalises such photos (rank_photos_by_quality, no extra call), but it skips a category
# with one candidate and it sees the photo scaled down, where blocks disappear. This is the absolute check on the photos
# that were chosen: the whole photo plus a crop at its real pixels.
PHOTO_QUALITY_PROMPT = (
    "You will see two images of the SAME real estate photo: first the whole photo scaled down, then a crop of its centre at the "
    "original pixels (100%). A video model will build a 5 second clip from this photo as the first frame, so its technical quality "
    "matters. You may write at most two short sentences of reasoning first. Then finish with ONE final line of exactly this form: "
    "ANSWER: <first word> <second word> (the answer line has exactly TWO words).\n"
    "FIRST word = the technical quality of the picture itself, whatever is written or drawn on it, never influenced by the second word:\n"
    "- ok: normal sharpness and detail (ordinary phone or camera photos are ok).\n"
    "- soft: clearly blurred, out of focus or smeared, or a low-resolution picture stretched up: smooth, no fine detail, edges look "
    "painted. Answer soft only when this is clearly visible.\n"
    "- blocky: clearly pixelated, with visible squares or JPEG blocks, banding, flat posterized colour patches or heavy noise.\n"
    "SECOND word = what is laid over the photo, independent of the first word:\n"
    "- none: nothing laid over the photo. A sign, notice, poster, label or any text that is part of the scene itself (printed on a wall, a door, a product) is none.\n"
    "- portal: a semi-transparent text or logo of a listing portal, such as immobiliare.it.\n"
    "- agency: a solid logo, banner, ribbon, contact bar or text of the real estate agency (for example kw HOME, a ribbon in a corner), laid over the photo and not part of the scene.\n"
    "Examples of final lines: ANSWER: ok none / ANSWER: soft portal / ANSWER: blocky agency / ANSWER: ok portal."
)
PHOTO_QUALITY_WORDS = ("ok", "soft", "blocky")
PHOTO_OVERLAY_WORDS = ("none", "portal", "agency")
# 2026-10-29 (Michele, after the calibration on 101 past photos): a portal watermark or an agency logo is NOT a reason to discard a photo
# (scraped photos nearly all carry one; the removal chosen in the UI handles it, API photos arrive clean). The overlay is only LABELLED
# (p["overlay"], selection_report). It is asked as a separate second word because with one combined answer the judge named the overlay and
# skipped the technical verdict (control test: 5 of 6 pixelated copies answered "portal"). TEMPORARY: review after the real GIAL job.
PHOTO_QUALITY_POOR = ("soft", "blocky")
QUALITY_JUDGE_MAX_TOKENS = 600          # room for a short reasoning (and for models that think first) before the ANSWER line
QUALITY_JUDGE_PER_CATEGORY = 4      # the best-ranked candidates of each category that get a verdict (the rest are never reached)


# 2026-10-29 (listing 1307, relinx.it page copies 4096 px wide): a centre crop at the REAL pixels of a very large photo is a tiny patch of plain wall
# and looked "soft" to the judge (33 of 36 photos above 3000 px, 0 of 7 between 1300 and 2000 px; Michele saw all of them sharp). The video is
# 1920x1080 whatever the photo size, so the photo is first brought to the video's scale (long side VIDEO_LONG_SIDE) and the crop is taken there.
VIDEO_LONG_SIDE = 1920


def to_video_scale(img):
    """Pure: the photo scaled DOWN so its long side is VIDEO_LONG_SIDE (the scale at which the video shows it); smaller photos are unchanged."""
    from PIL import Image
    w, h = img.size
    long_side = max(w, h)
    if long_side <= VIDEO_LONG_SIDE:
        return img
    k = VIDEO_LONG_SIDE / long_side
    return img.resize((max(1, round(w * k)), max(1, round(h * k))), Image.LANCZOS)


def _native_crop_b64(content: bytes, side: int = VISION_MAX_SIDE) -> str:
    """Centre crop of the photo at the video's scale (real pixels for photos up to VIDEO_LONG_SIDE), base64 JPEG: what a scaled-down picture hides."""
    import base64, io
    from PIL import Image
    img = to_video_scale(Image.open(io.BytesIO(content)).convert("RGB"))
    w, h = img.size
    cw, ch = min(side, w), min(side, h)
    x0, y0 = (w - cw) // 2, (h - ch) // 2
    buf = io.BytesIO(); img.crop((x0, y0, x0 + cw, y0 + ch)).save(buf, "JPEG", quality=95)
    return base64.b64encode(buf.getvalue()).decode("utf-8")


def photo_quality_models() -> tuple:
    """The models that judge a photo. Default: the default model plus claude-haiku-5-5 (control test 2026-10-29 on 6 photos x 3 deliberate
    damages: alone, Haiku 4.5 found 15 of 18, Haiku 5.5 15 of 18, but they miss DIFFERENT copies - together 18 of 18, with 0 false alarms
    on the 6 originals; Haiku 5.5 costs about a seventh). PVS_QUALITY_MODELS="a,b" overrides (one name = a single judge)."""
    env = os.environ.get("PVS_QUALITY_MODELS", "").strip()
    if env:
        return tuple(m.strip() for m in env.split(",") if m.strip())
    return (MODEL, "claude-haiku-5-5")


def _assess_with_model(images: list, model: str, label: str) -> dict:
    word, ok = _vision_word_from_b64(images, PHOTO_QUALITY_PROMPT, label, words=2, max_tokens=QUALITY_JUDGE_MAX_TOKENS, marker="answer:", model=model)
    if not ok:
        return {"verdict": "unknown", "overlay": "unknown", "call_ok": False}
    parts = word.split()
    tech = parts[0] if parts and parts[0] in PHOTO_QUALITY_WORDS else "unknown"
    overlay = parts[1] if len(parts) > 1 and parts[1] in PHOTO_OVERLAY_WORDS else "unknown"
    return {"verdict": tech, "overlay": overlay, "call_ok": True}


# 2026-10-29, measured on the server (calibrate_quality.py --blockiness): the 101 real photos of all past jobs score 1.03-1.436 (median 1.153,
# p95 1.326); the six q3 damaged copies score 3.246-7.174 (lowest 3.246). 2.5 keeps a wide margin on both sides (real max 1.44 -> 74% below;
# lowest damaged copy 3.25 -> 30% above). A photo at JPEG quality 50 scores about 1.6-1.9 and is NOT flagged; roughly quality 20 and below is.
BLOCKINESS_MAX_DEFAULT = 2.5
BLOCKINESS_CAP = 50.0


def photo_blockiness_max() -> float:
    """Score at or above which a photo counts as blocky without asking any model. PVS_BLOCKINESS_MAX overrides; 0 or less switches the check off."""
    try:
        return float(os.environ.get("PVS_BLOCKINESS_MAX", BLOCKINESS_MAX_DEFAULT))
    except ValueError:
        return BLOCKINESS_MAX_DEFAULT


# 2026-11-06 (Michele: a mathematical measure is more reliable than a model that is not deterministic): the second kind of free pixel check, from
# photo_metrics.relative_quality (scale-free: the photo is compared with itself, so a plain white wall is not flagged). Calibrated on 203 real photos of past
# jobs + 56 real photos of 1363/1290/1337/1312 + damaged copies (calibrate_quality.py --objective): real photos period <= 1.72, fine_mid >= 0.646;
# enlarged-pixel copies period 6.5-12.4, strong/medium blur copies fine_mid 0.50-0.51, light blur 0.52-0.55.
#   period >= PERIOD_MAX_DEFAULT          -> "blocky" on its own (OR with the models and the JPEG-block check: wide margin, no real photo near it)
#   a model says "soft" AND fine_mid < FINE_MID_MAX_DEFAULT -> "soft" (AND: neither is reliable alone; a model "soft" that the measure does not
#   confirm is recorded in "soft_unconfirmed" and does NOT discard the photo)
PERIOD_MAX_DEFAULT = 3.0
FINE_MID_MAX_DEFAULT = 0.60


def objective_quality_enabled() -> bool:
    return os.environ.get("PVS_OBJECTIVE_QUALITY", "1").strip().lower() not in ("0", "false", "no", "off")


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


def blockiness_score(content: bytes):
    """Free pixel check for JPEG blocking, no model involved: how much stronger the brightness jumps are ACROSS the 8-pixel block borders than
    inside the blocks, for rows and columns, at the best of the 8 possible grid offsets. About 1.0 = no block grid (also for blurred photos);
    a normal photo is roughly 1.0-1.5, heavy compression grows it (quality 50 about 1.6-1.9, 20 about 2-5, 10 and below 5 or much more).
    Capped at BLOCKINESS_CAP. None when the image cannot be read."""
    try:
        import io
        import numpy as np
        from PIL import Image
        a = np.asarray(Image.open(io.BytesIO(content)).convert("L"), dtype=np.float32)
        if a.shape[0] < 32 or a.shape[1] < 32:
            return None
        dh = np.abs(np.diff(a, axis=1)); dv = np.abs(np.diff(a, axis=0))
        ch = np.arange(dh.shape[1]) % 8; cv = np.arange(dv.shape[0]) % 8
        best = 0.0
        for phase in range(8):
            ih = ch == ((phase - 1) % 8); iv = cv == ((phase - 1) % 8)
            r_h = dh[:, ih].mean() / max(float(dh[:, ~ih].mean()), 1e-6)
            r_v = dv[iv, :].mean() / max(float(dv[~iv, :].mean()), 1e-6)
            best = max(best, (r_h + r_v) / 2)
        return round(min(float(best), BLOCKINESS_CAP), 3)
    except Exception:
        return None


def assess_photo_quality(content: bytes, label: str = "", models: tuple = None) -> dict:
    """{"verdict": ok|soft|blocky|unknown, "overlay": none|portal|agency|unknown, "call_ok": bool, "by_model": {judge: verdict}, "blockiness": float|None}
    Every judge model looks at the photo, and so does the free pixel check (blockiness_score against photo_blockiness_max, listed in
    by_model as "blockiness"). 2026-11-06: a second free check, photo_metrics.relative_quality, adds "period" (enlarged pixels -> "blocky", OR) and
    confirms or not a model's "soft" with fine_mid (AND; see PERIOD_MAX_DEFAULT). The photo is poor when ANY of them says blocky or a CONFIRMED soft
    (the first model that does decides the word, the pixel checks say "blocky"), ok when at least one model says ok and nothing a problem, otherwise unknown. A model whose call fails is
    ignored (one broken judge does not stop the others). "unknown" is never treated as a problem."""
    try:
        images = [_image_b64_for_vision(content), _native_crop_b64(content)]
    except Exception as e:
        log.warning(f"[Scraper] Photo quality: could not prepare {label}: {e}")
        return {"verdict": "unknown", "call_ok": False}
    results = [(m, _assess_with_model(images, m, label)) for m in (models or photo_quality_models())]
    worked = [(m, r) for m, r in results if r["call_ok"]]
    score = blockiness_score(content)
    limit = photo_blockiness_max()
    pixel_poor = score is not None and limit > 0 and score >= limit
    objective, soft_unconfirmed = {}, []
    if objective_quality_enabled():
        try:
            import photo_metrics
            objective = photo_metrics.relative_quality_of_bytes(content)
        except Exception:
            objective = {}
    period_poor = bool(objective) and objective.get("period", 0) >= _env_float("PVS_PERIOD_MAX", PERIOD_MAX_DEFAULT)
    if not worked and not pixel_poor and not period_poor:
        return {"verdict": "unknown", "call_ok": False, "blockiness": score}
    fine_mid = objective.get("fine_mid") if objective else None

    def counts(m, r):
        """A model's "soft" only counts when the measured fine_mid confirms it (or cannot be measured); "blocky" always counts."""
        if r["verdict"] != "soft" or not objective or fine_mid is None:
            return r["verdict"] in PHOTO_QUALITY_POOR
        if fine_mid < _env_float("PVS_FINE_MID_MAX", FINE_MID_MAX_DEFAULT):
            return True
        soft_unconfirmed.append(m)
        return False
    poor = next((r["verdict"] for m, r in worked if counts(m, r)), None)
    if poor is None and (pixel_poor or period_poor):
        poor = "blocky"
    verdict = poor or ("ok" if (soft_unconfirmed or any(r["verdict"] == "ok" for m, r in worked)) else "unknown")
    overlay = next((r["overlay"] for m, r in worked if r["overlay"] != "unknown"), "unknown")
    by_model = {m: r["verdict"] for m, r in worked}
    if score is not None and limit > 0:
        by_model["blockiness"] = "blocky" if pixel_poor else "ok"
    if period_poor:
        by_model["period"] = "blocky"      # listed only when it votes (a photo with no grid keeps the old by_model unchanged)
    return {"verdict": verdict, "overlay": overlay, "call_ok": True, "by_model": by_model, "blockiness": score,
            "objective": objective or None, "soft_unconfirmed": soft_unconfirmed or None}


def photo_quality_check_enabled() -> bool:
    return os.environ.get("PVS_QUALITY_CHECK", "1").strip().lower() not in ("0", "false", "no", "off")


def photo_quality_enforce_enabled() -> bool:
    """On by default (Michele 2026-10-29: the discard happens in the selection, so a blurred photo is never chosen). PVS_QUALITY_ENFORCE=0
    keeps only the measurement (verdicts saved in the selection report, nothing removed)."""
    return os.environ.get("PVS_QUALITY_ENFORCE", "1").strip().lower() not in ("0", "false", "no", "off")


def filter_poor_quality_candidates(by_category: dict, assess=None, enforce=None) -> dict:
    """The photo-quality filter of the SELECTION (one place, shared by the standard and the premium selection through
    _categorize_and_rank_photos, so both the URL path and the Relinx path get it). Runs on the best-ranked candidates of each category
    (QUALITY_JUDGE_PER_CATEGORY): downloads each, asks Claude vision for the verdict (whole photo + crop at real pixels), tags the
    photo p["quality"], and, when enforcing, removes the soft / blocky ones from the pool (p["quality_rejected"] = True),
    so the selection simply takes the next candidate. When too few photos are left the selection reports a gap and the job fails with
    a reason (see _quality_gap_note). Never raises; a failed call is "unknown" and keeps the photo."""
    if not photo_quality_check_enabled():
        return {"enabled": False}
    assess = assess or assess_photo_quality
    enforce = photo_quality_enforce_enabled() if enforce is None else bool(enforce)
    try:
        items = [(cat, p) for cat, plist in by_category.items() for p in plist[:QUALITY_JUDGE_PER_CATEGORY]]

        def one(item):
            cat, p = item
            try:
                fetched = fetch_photo_bytes(p.get("url"), p.get("original_url"), timeout=15)
                if not fetched["ok"]:
                    return {"verdict": "unknown", "call_ok": False}
                r = dict(assess(fetched["content"], label=f"{cat}"))
                try:
                    import photo_metrics
                    r["sharp"] = photo_metrics.sharpness_of_bytes(fetched["content"])     # 2026-11-04: measured next to the judge's verdict (no decision taken on it)
                except Exception:
                    r["sharp"] = {}
                return r
            except Exception as e:
                log.warning(f"[Scraper] Photo quality failed for {cat}: {e}")
                return {"verdict": "unknown", "call_ok": False}
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=CLASSIFY_WORKERS) as ex:
            results = list(ex.map(one, items))
        poor = 0
        for (cat, p), r in zip(items, results):
            p["quality"] = r["verdict"]
            p["sharp"] = r.get("sharp") or None
            p["overlay"] = r.get("overlay")
            # 2026-11-17 (Michele): in a partner job (reject_overlay, no watermark removal) a portal watermark or an agency logo takes the photo out:
            # the video model keeps it visible, hallucinates around it, and it can collide with our own logo. Logos/watermarks as a feature: backlog.
            # 2026-11-26: the Haiku overlay word is a LABEL only now (selection_report). The exclusion of a watermark / agency logo in a partner job is decided
            # by the one vision answer (Sonnet, "marked" in refine_exterior_outdoor_with_vision), so two checks can no longer disagree.
            p["quality_by_model"] = r.get("by_model")
            p["blockiness"] = r.get("blockiness")
            if r["verdict"] in PHOTO_QUALITY_POOR:
                poor += 1
                p["quality_poor"] = True
                if enforce:
                    p["quality_rejected"] = True
        if enforce:
            for cat in by_category:
                by_category[cat] = [p for p in by_category[cat] if not p.get("quality_rejected")]
        summary = {"enabled": True, "enforced": enforce, "checked": len(items), "poor": poor,
                   "unknown": sum(1 for r in results if r["verdict"] == "unknown")}
        log.info(f"[Scraper] Photo quality (selection): {summary}")
        return summary
    except Exception as e:
        log.warning(f"[Scraper] Photo quality filter failed as a whole: {e}")
        return {"enabled": True, "error": str(e)[:160]}


# Phrase inside the gap text that marks "photos were thrown away for quality"; api_server reads it to pick the partner failure code.
QUALITY_GAP_MARKER = "discarded for insufficient image quality"


def _quality_gap_note(photos: list) -> str:
    """Sentence added to a "not enough photos" gap when photos were discarded for quality, so the operator and the customer get the reason."""
    n = len({id(p) for p in photos if p.get("quality_rejected")})
    r = len({id(p) for p in photos if p.get("risk_excluded")})     # 2026-12-10 (review of block 221): photos left out for people / pets
    note = (f" {n} photo(s) of the listing were {QUALITY_GAP_MARKER} (blurred or pixelated).") if n else ""
    return note + (f" {r} photo(s) were left out because people or animals are visible." if r else "")


# 2026-10-27: a photo the listing page labels "living" is sometimes the entrance hall, a corridor or a staircase (villa job e1dccbd4: the only "living" photo
# was a corridor). 2026-11-08: read from the one answer (_describe_photo); an empty room or a staircase without any label is not a living room either.
HALL_LIKE = ("hall", "stairs", "emptyroom")


def _is_hall_photo(image_url: str, fallback_url: str = None) -> tuple:
    """(is_hall, ok). is_hall: entrance / corridor / stairs / bare room. ok False = the call failed, callers keep the page label."""
    what, _src, ok = _describe_photo(image_url, fallback_url)
    return what in HALL_LIKE, ok


# 2026-11-02 (Michele): only REAL photos go in the video, and no aerial view unless the agency says it shows the property.
#   - job 4c34217d: a drone / aerial photo labelled "exterior" became the opening scene and the video model invented a street-level zoom.
#   - job 50472245 (GIAL 1272, new building): scenes 0 and 1 were ILLUSTRATIONS / renders; animated they turned into cartoons.
# 2026-11-08: read from the one answer (_describe_photo): photo | aerial | illustration.
AERIAL_PROPERTY_CAPTION_WORDS = ("facciata", "prospetto", "immobile", "la proprieta", "la proprietà", "l'edificio", "palazzina", "villa", "la casa")
MAX_SOURCE_CHECK = 60


def aerial_filter_enabled() -> bool:
    """PVS_AERIAL_FILTER=0 turns the aerial / illustration exclusion off (default on)."""
    return os.getenv("PVS_AERIAL_FILTER", "1").strip().lower() not in ("0", "false", "no", "off")


INTERIOR_CATEGORIES = ("living", "kitchen", "bedrooms", "bathrooms")


def missing_core_rooms(categories, min_missing: int = 1) -> list:
    """2026-11-19 (Michele, 'da fare prima del test'): the core rooms (living, kitchen, bedrooms, bathrooms) that NONE of the final scenes shows.
    The acceptance rule only counts environment TYPES (MIN_ENVIRONMENT_TYPES); four types can be facade, hall, bathroom and bedroom. ONE list,
    used by the new-job alert, the ready-to-release notice and the operator page. A WARNING only: a studio flat has no separate kitchen."""
    # 2026-11-19 (real jobs, 29 of the last 60 would have been flagged): a scene WITHOUT a category (manual or older jobs) is unknown, not
    # "room missing": when no scene has one the answer is []; and the callers decide from how many rooms are missing (min_missing).
    present = {c for c in (categories or []) if c}
    if not present:
        return []
    missing = [c for c in INTERIOR_CATEGORIES if c not in present]
    return missing if len(missing) >= min_missing else []


def accept_renders_enabled() -> bool:
    """PVS_ACCEPT_RENDERS=1: a listing with no real photo may use renders of interior rooms (default off)."""
    return os.getenv("PVS_ACCEPT_RENDERS", "0").strip().lower() in ("1", "true", "yes", "on")


def _photo_source(image_url: str, fallback_url: str = None) -> tuple:
    """(word, ok): word is photo | aerial | illustration, read from the one answer. ok False = the call failed, callers keep the photo."""
    what, src, ok = _describe_photo(image_url, fallback_url)
    if src == "render":
        return "illustration", ok
    if src == "banner":
        return "banner", ok     # 2026-11-17 (Michele): a photo with a VENDUTO / SOLD banner is not used
    if src == "marked":
        return "marked", ok     # 2026-11-26: a portal watermark or an agency logo laid over the photo (the ONE overlay question, asked of Sonnet with the room kind)
    return ("aerial" if what == "aerial" else "photo"), ok


# 2026-11-17 (Michele: "non abbiamo abbastanza foto buone"): the first answer is ONE sample and called real, bright (HDR-looking) photos of old flats "render"
# (Marino: photos 2, 6 and 16 of the agency's own listing, all real; the job had no kitchen and no living room left). An INTERIOR photo called a render is looked at
# a second time, with a different question at a higher resolution; it leaves the selection only if the second look says render as well. A failed second call
# keeps the first verdict (the photo stays out). Exterior renders (new buildings) keep the single answer. PVS_RENDER_SECOND_LOOK=0 switches it off.
RENDER_SECOND_LOOK_SIDE = 1280
_RENDER_SECOND_LOOK_PROMPT = (
    "Look at this real estate picture closely. Is it a real photograph of a real place, or a computer-generated render / illustration?\n"
    "Real listing photos often look very bright, saturated or processed (HDR, wide angle, strong window light), and empty or renovated flats look clean: that is still a PHOTO. "
    "Old flats with imperfect walls, cables, switches, radiators, shadows, grain or lens distortion are real photos.\n"
    "Answer render ONLY if you see clear signs of computer generation: surfaces too perfect and plastic, no grain or imperfection anywhere, impossible or too perfect geometry, "
    "objects or people that look drawn, a painted sky. If in doubt, answer photo.\n"
    "Answer with ONE word: photo or render."
)


def render_second_look_enabled() -> bool:
    return os.getenv("PVS_RENDER_SECOND_LOOK", "1").strip().lower() not in ("0", "false", "no", "off")


def _confirm_render(image_url: str, fallback_url: str = None) -> tuple:
    """(is_render, ok): the second look at a photo the first answer called a render. ok False = the call failed (the first verdict then stands)."""
    try:
        fetched = fetch_photo_bytes(image_url, fallback_url, timeout=15)
        if not fetched["ok"]:
            raise RuntimeError(fetched["error"])
    except Exception as e:
        log.warning(f"[Scraper] Render second look failed for {image_url}: {e}")
        return True, False
    return _confirm_render_bytes(fetched["content"], image_url)


def _confirm_render_bytes(content: bytes, label: str = "") -> tuple:
    """The second look itself, on bytes (2026-11-30: shared by the URL path above and the manual feedback). (is_render, ok)."""
    try:
        b64 = _image_b64_for_vision(content, RENDER_SECOND_LOOK_SIDE)
    except Exception as e:
        log.warning(f"[Scraper] Render second look failed for {label}: {e}")
        return True, False
    word, ok = _vision_word_from_b64([b64], _RENDER_SECOND_LOOK_PROMPT, label, words=1, model=vision_model())
    return (word.startswith("render") or not ok), ok


def caption_ties_to_property(label: str) -> bool:
    low = str(label or "").lower()
    return any(w in low for w in AERIAL_PROPERTY_CAPTION_WORDS)


def classify_uncategorized_photo(image_url: str, fallback_url: str = None) -> str:
    """Room type of one photo via Claude vision (see _classify_photo_vision). Never raises; "uncategorized" if unsure.
    Limited to the 6 PRIORITY_ORDER categories on purpose (a value outside it would vanish in selection)."""
    return _classify_photo_vision(image_url, fallback_url)[0]


MAX_PHOTOS_TO_REFINE = 12
MAX_LIVING_TO_CHECK = 8     # 2026-10-27: first living-labelled photos checked for hall / corridor / stairs (ranking only compares 6 anyway)
CLASSIFY_WORKERS = 4


LABEL_ROOMS = ("living", "kitchen", "bedrooms", "bathrooms")


def label_conflict(label_cat: str, what: str) -> bool:
    """Pure. True only for a CLEAR disagreement between the partner label (an interior room) and what the one vision answer says the photo shows."""
    if label_cat not in LABEL_ROOMS:
        return False
    if what in LABEL_ROOMS:
        return what != label_cat and {label_cat, what} != {"living", "kitchen"}
    return what in ("exterior", "outdoor", "floorplan", "parking", "shared", "cellar", "aerial")


def refine_exterior_outdoor_with_vision(photos: list, max_photos: int = MAX_PHOTOS_TO_REFINE) -> dict:
    """2026-10-12 (A+): ONE shared check for the URL path and the Relinx path. Interior categories (living, kitchen,
    bedrooms, bathrooms) keep the label that came with the photo (listing page or CRM). Only photos labelled exterior or
    outdoor are looked at by Claude vision, because that is where labels are wrong: an entrance hall or corridor read as
    facade, a shared portico or condominium courtyard read as balcony.
      vision says exterior/outdoor -> that category (exterior and outdoor may swap)
      vision says anything else    -> category "uncategorized" (photo leaves the selection; interiors are never assigned here)
      vision call failed           -> label kept (p["category_source"] = "page_fallback")
    Photos already classified by vision (p["category_source"] == "vision", i.e. resolved from "uncategorized") are skipped.
    Returns a summary dict stored in the job's selection_report."""
    from concurrent.futures import ThreadPoolExecutor
    cands = [p for p in photos if p.get("category") in ("exterior", "outdoor") and p.get("category_source") != "vision" and p.get("url")]
    todo, over = cands[:max_photos], cands[max_photos:]
    def work(p):
        res = _classify_photo_vision(p["url"], p.get("original_url"))
        # an aerial view or a render is not "not an exterior": the source check below decides about it (with the agency caption rule), so keep the label here
        hit = _describe_cache.get(p["url"])
        if res[1] and res[0] not in CATEGORIES and hit and (hit[0] == "aerial" or hit[1] == "render"):
            return p.get("category"), True
        return res
    with ThreadPoolExecutor(max_workers=CLASSIFY_WORKERS) as ex:
        results = list(ex.map(work, todo))
    confirmed = swapped = excluded = fallback = 0
    for p, (cat, ok) in zip(todo, results):
        p["category_page"] = p.get("category")
        if not ok:
            p["category_source"] = "page_fallback"; fallback += 1
        elif cat in ("exterior", "outdoor"):
            p["category_source"] = "vision_refine"
            if cat == p["category"]:
                confirmed += 1
            else:
                swapped += 1
            p["category"] = cat
        else:
            p["category_source"] = "vision_refine"; p["category"] = "uncategorized"; excluded += 1
    for p in over:
        p["category_page"] = p.get("category"); p["category_source"] = "page_not_checked"
    # 2026-11-02: only real photos: illustrations / renders leave the selection (any category); aerial views leave it too unless the agency caption ties
    # them to the property (see _VISION_SOURCE_PROMPT). A failed call keeps the photo.
    src_check = [p for p in photos if p.get("category") in CATEGORIES and p.get("url")][:MAX_SOURCE_CHECK] if aerial_filter_enabled() else []
    with ThreadPoolExecutor(max_workers=CLASSIFY_WORKERS) as ex:
        src_results = list(ex.map(lambda p: _photo_source(p["url"], p.get("original_url")), src_check))
    aerials = illustrations = renders_kept = banners = second_look_saved = overlay_out = 0
    if render_second_look_enabled():
        again = [i for i, (p_, (w_, ok_)) in enumerate(zip(src_check, src_results)) if ok_ and w_ == "illustration" and p_.get("category") in INTERIOR_CATEGORIES]
        with ThreadPoolExecutor(max_workers=CLASSIFY_WORKERS) as ex:
            second = list(ex.map(lambda i: _confirm_render(src_check[i]["url"], src_check[i].get("original_url")), again))
        for i, (is_render, ok2) in zip(again, second):
            if ok2 and not is_render:
                src_check[i]["render_second_look"] = "photo"
                src_results[i] = ("photo", True); second_look_saved += 1
            elif ok2:
                src_check[i]["render_second_look"] = "render"
    # 2026-11-06 (PVS_ACCEPT_RENDERS, default off; Michele: "fammi vedere come viene" for new-build listings such as 1327): when the listing has NO real
    # photo at all, renders of INTERIOR rooms stay in the selection (marked render_accepted); exterior / aerial renders and everything else still leave it.
    real_n = sum(1 for (w, ok_) in src_results if ok_ and w in ("photo", "marked"))
    keep_renders = accept_renders_enabled() and real_n == 0
    for p, (word, ok) in zip(src_check, src_results):
        if not ok:
            continue
        if word == "illustration" and keep_renders and p.get("category") in INTERIOR_CATEGORIES:
            p["render_accepted"] = True; renders_kept += 1
            continue
        if word == "marked":
            # 2026-11-26 (Michele, job da983c2e): the overlay decision lives HERE, in the one vision answer (Sonnet), not in the Haiku quality call whose overlay word was
            # inconsistent (status 2026-10-29 BN; a wall notice read as "portal" once in three). Partner job (reject_overlay): the photo is out, reason "watermark o logo
            # sulla foto" (photo_exclusion reads overlay_rejected); URL job: only labelled.
            p["overlay_vision"] = "marked"
            if p.get("reject_overlay"):
                p["overlay_rejected"] = True; overlay_out += 1
            continue
        if word == "banner":
            p["category_before_source"] = p.get("category"); p["category"] = "uncategorized"; p["category_source"] = "vision_banner"; banners += 1
        elif word == "illustration":
            p["category_before_source"] = p.get("category"); p["category"] = "uncategorized"; p["category_source"] = "vision_illustration"; illustrations += 1
        elif word == "aerial" and p.get("category") in ("exterior", "outdoor") and not caption_ties_to_property(p.get("label_it")):
            p["category_before_source"] = p.get("category"); p["category"] = "uncategorized"; p["category_source"] = "vision_aerial"; aerials += 1
    # 2026-11-08 (Michele): the partner / page label is VERIFIED with the same one answer (no extra question: the source check above already asked it for
    # these photos). A clear disagreement (a "kitchen" that shows a bathroom, a "living" that is a floor plan or a parking lot) EXCLUDES the photo and the audit
    # shows both words (p["label_conflict"]). An empty room with a label is NOT a conflict (it is used); open-plan living / kitchen is not a conflict either.
    mismatched = 0
    verify = [p for p in photos if p.get("category") in LABEL_ROOMS and p.get("category_source") is None and p.get("url") and not p.get("render_accepted")][:MAX_SOURCE_CHECK]
    with ThreadPoolExecutor(max_workers=CLASSIFY_WORKERS) as ex:
        verify_results = list(ex.map(lambda p: _describe_photo(p["url"], p.get("original_url")), verify))
    for p, (what, _src, ok) in zip(verify, verify_results):
        if ok and label_conflict(p["category"], what):
            p["label_conflict"] = {"partner": p["category"], "vision": what}
            p["category_page"] = p["category"]; p["category"] = "uncategorized"; p["category_source"] = "vision_label_mismatch"
            if what in OTHER_KINDS_IT:
                p["other_kind"] = what
            mismatched += 1
    # 2026-10-27: photos labelled "living" are checked for the entrance hall / corridor / stairs mix-up (see _VISION_HALL_PROMPT).
    # A hall leaves the selection (category "uncategorized"); anything else keeps the page label. Standard video only has the
    # six rooms; a premium "entrance" scene is a separate backlog item.
    # 2026-10-28 (Michele): the agency label comes FIRST, Claude vision only when there is no label. A living photo that has a caption on the page keeps it
    # (an empty flat reads as a corridor to vision but its caption says living room); only a living photo WITHOUT a caption is checked for the hall mix-up.
    living = [p for p in photos if p.get("category") == "living" and p.get("category_source") is None and p.get("url")
              and not str(p.get("label_it") or "").strip()][:MAX_LIVING_TO_CHECK]
    with ThreadPoolExecutor(max_workers=CLASSIFY_WORKERS) as ex:
        hall_results = list(ex.map(lambda p: _is_hall_photo(p["url"], p.get("original_url")), living))
    halls = 0
    for p, (is_hall, ok) in zip(living, hall_results):
        p["category_page"] = p.get("category")
        if ok and is_hall:
            p["category"] = "uncategorized"; p["category_source"] = "vision_hall"; halls += 1
            hit = _describe_cache.get(p["url"])
            if hit and hit[0] in OTHER_KINDS_IT:
                p["other_kind"] = hit[0]
        else:
            p["category_source"] = "page_label_checked" if ok else "page_fallback"
    summary = {"method": "exterior_outdoor_check", "checked": len(todo), "confirmed": confirmed, "living_checked": len(living), "halls_removed_from_living": halls,
               "swapped_exterior_outdoor": swapped, "excluded_as_other": excluded,
               "kept_page_label_after_failure": fallback, "not_checked_over_cap": len(over), "label_mismatch_removed": mismatched, "aerial_removed": aerials, "illustrations_removed": illustrations, "banners_removed": banners, "overlay_removed": overlay_out, "renders_saved_by_second_look": second_look_saved, "renders_accepted": renders_kept}
    log.info(f"[Scraper] Exterior/outdoor check: {summary}")
    return summary


# 2026-11-03: the classifier answers "other" for entrance halls, corridors, stairs, shared areas, floor plans and details. For the per-photo audit (Michele: keep the
# reasons of the selection) one more cheap question says WHICH of them it is, only for the photos that ended up "uncategorized".
OTHER_KINDS_IT = {"hall": "ingresso o corridoio", "stairs": "scale", "floorplan": "piantina", "shared": "parti comuni dell'edificio", "detail": "dettaglio ravvicinato",
                  # 2026-11-08 (job 943133a7, listing 1363): the old list had no word for an empty room (read as "hall"), a parking lot (flagged "aerial"), a storage room.
                  # Audit label only: none of these kinds changes what is selected. The same list is the base of the extra categories for the premium video.
                  "emptyroom": "stanza vuota senza etichetta", "storage": "ripostiglio", "closet": "cabina armadio", "cellar": "cantina o seminterrato",
                  "parking": "parcheggio", "aerial": "vista aerea o dall'alto"}
def _other_kind(image_url: str, fallback_url: str = None) -> str:
    """Audit word for a photo that left the selection, read from the one answer (no second question)."""
    what, _src, ok = _describe_photo(image_url, fallback_url)
    return what if ok and what in OTHER_KINDS_IT else ""


def resolve_uncategorized_photos(photos: list) -> list:
    """Runs the vision-QC fallback on every 'uncategorized' photo, in place. A photo the classifier calls "other" gets p["other_kind"] (audit only)."""
    _describe_cache.clear()
    for p in photos:
        if p.get("category") == "uncategorized" and p.get("category_source") != "partner_floorplan":
            p["category"] = classify_uncategorized_photo(p["url"], p.get("original_url"))
            p["category_source"] = "vision"
            if p["category"] == "uncategorized":
                kind = _other_kind(p["url"], p.get("original_url"))
                if kind:
                    p["other_kind"] = kind
    return photos


# ── Download selected photos ──────────────────────────────────────────────
# CHANGED July 10 2026: previously ran watermark removal eagerly during
# scraping itself. Simplified per feedback — since scraped scenes already
# pass through the standard scene-review UI before generation (same as
# manual uploads), there's no need to spend fal.ai cost removing watermarks
# during the scrape, especially if a scene gets swapped/rejected before
# generation ever happens. Now just downloads the raw image; the existing
# per-scene "remove_watermark" toggle (already built into the standard
# pipeline) is pre-checked instead — see build_standard_video_scenes_config
# — so actual removal happens at generation time via the same one existing
# mechanism manual uploads already use, not a separate eager pass here.

DOWNLOAD_ATTEMPTS = 3

# 2026-10-29: a photo whose long side is under this is not a usable start frame for the video model. The video is 1920 px wide, so a
# photo of this size is enlarged by 1920 / MIN = 1.9x. Measured on the 360 photos of every job we have (block 212): the real photos of
# the listings are 1024 px or more (1024, 1195, 1200, 1350, 1440, 1575, 1600), the rubbish is far below (a 486x273 thumbnail in 14 jobs,
# 4x2 pixel files in bd3f0f77). Nothing was seen between 486 and 1024, so any value in that gap separates the two groups; 1000 keeps every
# real photo seen so far. The check is on the pixels of the downloaded file, not on the size the page declares.
MIN_PHOTO_LONG_SIDE = 1000


def photo_usability(content: bytes) -> dict:
    """{"ok", "width", "height", "reason"}: ok when the bytes open as an image and the long side is at least MIN_PHOTO_LONG_SIDE."""
    import io
    try:
        from PIL import Image
        with Image.open(io.BytesIO(content)) as im:
            w, h = im.size
    except Exception as e:
        return {"ok": False, "width": None, "height": None, "reason": f"file non leggibile come immagine ({type(e).__name__})"}
    if max(w, h) < MIN_PHOTO_LONG_SIDE:
        return {"ok": False, "width": w, "height": h, "reason": f"foto troppo piccola: {w}x{h} px (lato lungo minimo {MIN_PHOTO_LONG_SIDE} px)"}
    return {"ok": True, "width": w, "height": h, "reason": None}


def selection_feedback(content: bytes, label: str = "") -> dict:
    """2026-11-30 (Michele): the MANUAL workflow's selection feedback. In a manual job the operator picks the photos, so the app can only SAY what it sees. It asks
    the SAME questions the URL selection asks, through the SAME functions (photo_usability, _describe_photo_bytes, _confirm_render_bytes, assess_photo_quality),
    on the photo as the video will receive it (EXIF applied, photo_format.open_upright). Never raises; a failed or unclear check adds nothing ("unknown" is never a problem).
    Returns {"issues": [{"code", "level": "block"|"warn", "message"}], "block": bool, "category", "shape"}. block = rotated / upside down, a sale banner, a portal or agency mark;
    warn = low resolution, poor technical quality, a render. Categories the URL selection drops (aerial, shared...) are NOT reported: the operator chose this photo.
    2026-12-03 (block 152): "category" = the room read by the same answer (one of CATEGORIES, else None: a replaced photo then keeps its old room);
    "shape" = "portrait" / "landscape" by photo_format.trimmed_size (the measure of the job's format vote), None if unreadable. The caller decides (a generated
    video refuses a photo of the other shape, as the automatic selection drops portrait photos)."""
    issues = []
    shape = None
    try:
        import photo_format as _pf
        _w, _h = _pf.trimmed_size(content)
        shape = "portrait" if _h > _w else "landscape"
    except Exception:
        pass
    try:
        import io, photo_format
        img, _changed = photo_format.open_upright(content)
        buf = io.BytesIO(); img.save(buf, format="JPEG", quality=92)
        upright = buf.getvalue()
    except Exception as e:
        log.warning(f"[Scraper] Selection feedback: could not open {label}: {e}")
        return {"issues": [], "block": False, "category": None, "shape": shape}
    use = photo_usability(upright)
    if not use["ok"] and use["width"]:
        issues.append({"code": "low_resolution", "level": "warn",
                       "message": f"Risoluzione bassa: {use['width']}x{use['height']} px (sotto i {MIN_PHOTO_LONG_SIDE} px sul lato lungo). Il video potrebbe risultare sgranato."})
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=2) as ex:
        f_desc = ex.submit(_describe_photo_bytes, upright, label)
        f_qual = ex.submit(assess_photo_quality, upright, label)
        try:
            what, source, orientation, ok = f_desc.result()
        except Exception as e:
            log.warning(f"[Scraper] Selection feedback (describe) failed for {label}: {e}")
            what, source, orientation, ok = "other", "photo", "upright", False
        try:
            quality = f_qual.result()
        except Exception as e:
            log.warning(f"[Scraper] Selection feedback (quality) failed for {label}: {e}")
            quality = {"verdict": "unknown"}
    log.info(f"[Scraper] Selection feedback {label}: what={what} source={source} orientation={orientation} describe_ok={ok} quality={quality.get('verdict')}")   # 2026-11-30: the verdict was not logged anywhere
    if ok:
        if orientation == "sideways":
            issues.append({"code": "rotated", "level": "block", "message": "La foto sembra ruotata di lato: caricala dritta (o toglila) prima di generare."})
        elif orientation == "inverted":
            issues.append({"code": "upside_down", "level": "block", "message": "La foto sembra capovolta: caricala dritta (o toglila) prima di generare."})
        if source == "banner":
            issues.append({"code": "banner", "level": "block", "message": "Sulla foto c'è un banner (es. VENDUTO, RISERVATO): usa una foto senza banner."})
        elif source == "marked":
            issues.append({"code": "marked", "level": "block", "message": "Sulla foto c'è un watermark o un logo (portale o agenzia): usa una foto senza marchio."})
        elif source == "render":
            confirmed = True
            if what in INTERIOR_CATEGORIES and render_second_look_enabled():
                confirmed, _ok2 = _confirm_render_bytes(upright, label)      # same second look as the URL selection: an interior called a render must be confirmed
            if confirmed:
                issues.append({"code": "render", "level": "warn", "message": "La foto sembra un render o un'illustrazione, non una foto vera: il video potrebbe venire male."})
    if quality.get("verdict") in PHOTO_QUALITY_POOR:
        issues.append({"code": "poor_quality", "level": "warn",
                       "message": "Qualità tecnica scarsa (" + ("sfocata" if quality["verdict"] == "soft" else "a blocchi/pixelata") + "): il video potrebbe risultare di bassa qualità."})
    return {"issues": issues, "block": any(i["level"] == "block" for i in issues),
            "category": (what if ok and what in CATEGORIES else None), "shape": shape}


def download_photo(photo_url: str, output_dir: Path, filename_stem: str, fallback_url: str = None) -> dict:
    """
    Downloads one scraped photo. Returns:
      {"ok": bool, "path": str | None, "error": str | None, "url_used": str | None, "used_fallback": bool}
    2026-10-12: transient failures (timeouts, connection errors, HTTP 429/5xx) are retried
    with a short backoff; permanent ones (other 4xx, e.g. 404) are not. If the (possibly
    upgraded) URL fails, fallback_url (the original one) is tried -- see fetch_photo_bytes().
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    dest_path = output_dir / f"{filename_stem}.jpg"
    fetched = fetch_photo_bytes(photo_url, fallback_url, timeout=20, attempts=DOWNLOAD_ATTEMPTS)
    if not fetched["ok"]:
        return {"ok": False, "path": None, "error": fetched["error"], "url_used": None, "used_fallback": False}
    use = photo_usability(fetched["content"])
    if not use["ok"]:     # permanent: downloading again gives the same file, so the retry rounds skip it ("unusable")
        return {"ok": False, "path": None, "error": use["reason"], "url_used": fetched["url_used"],
                "used_fallback": fetched["used_fallback"], "unusable": True}
    dest_path.write_bytes(fetched["content"])
    return {"ok": True, "path": str(dest_path), "error": None,
            "url_used": fetched["url_used"], "used_fallback": fetched["used_fallback"]}


DOWNLOAD_RETRY_WAITS = (8, 20)   # 2026-10-27: extra rounds for photos that still failed (a source CDN throttling bursts is transient)


def download_selected_photos(selection: dict, output_dir: Path) -> dict:
    """
    Downloads every photo in a select_photos() result - only the selected subset, not the full scraped list.
    Watermark removal is NOT done here (see module note above) - it's handled at generation time via the existing per-scene toggle.

    Returns the same {"selected": {...}, "gaps": [...]} structure, with each selected photo dict augmented with "local_path".
    2026-10-27: photos that still fail after download_photo's own retries are tried again in DOWNLOAD_RETRY_WAITS rounds (the
    first live golden-set run lost a whole draft because 6 of 6 downloads failed at the same moment). Order inside each category is
    kept. Photos that fail every round are dropped and reported in "download_failures" with the real error, and each is logged.
    This one function serves BOTH the from-url and the partner-payload preparation, so the retry is in one place only.
    """
    todo = [(cat, i, p) for cat, photos in selection["selected"].items() for i, p in enumerate(photos)]
    got, errors, unusable = {}, {}, []
    for rnd in range(len(DOWNLOAD_RETRY_WAITS) + 1):
        if rnd:
            log.warning(f"[Scraper] {len(todo)} photo(s) failed to download, retry round {rnd} in {DOWNLOAD_RETRY_WAITS[rnd - 1]}s")
            time.sleep(DOWNLOAD_RETRY_WAITS[rnd - 1])
        still = []
        for cat, i, p in todo:
            result = download_photo(p["url"], output_dir, f"{cat}_{i:02d}", p.get("original_url"))
            if result["ok"]:
                p["local_path"] = result["path"]
                p["url_used"] = result["url_used"]
                p["used_fallback"] = result["used_fallback"]
                got[(cat, i)] = p
            elif result.get("unusable"):
                errors[(cat, i)] = result["error"]
                unusable.append((cat, i, p))      # never retried: the file itself is the problem
            else:
                errors[(cat, i)] = result["error"]
                still.append((cat, i, p))
        todo = still
        if not todo:
            break
    download_failures = []
    for cat, i, p in unusable:
        download_failures.append({"category": cat, "url": p["url"], "error": errors[(cat, i)], "unusable": True})
        log.warning(f"[Scraper] photo dropped, not usable: {cat}[{i}] {p['url'][:90]} -> {errors[(cat, i)]}")
    for cat, i, p in todo:
        download_failures.append({"category": cat, "url": p["url"], "error": errors[(cat, i)]})
        log.warning(f"[Scraper] photo dropped after {len(DOWNLOAD_RETRY_WAITS) + 1} rounds: {cat}[{i}] {p['url'][:90]} -> {errors[(cat, i)]}")
    for cat, photos in selection["selected"].items():
        selection["selected"][cat] = [got[(cat, i)] for i in range(len(photos)) if (cat, i) in got]
    selection["download_failures"] = download_failures
    return selection


# ── Selection report (2026-10-12, 3A) ───────────────────────────────────────
# Saved in every job built from a listing/partner payload (job["selection_report"]) so it is
# possible to say AFTER the fact which photos existed, which were chosen, why a category was
# not used, whether the quality ranking really ran, and which downloads failed and why.

def pick_alternative_photo(report: dict, category: str, exclude_urls=()) -> dict:
    """2026-11-12 (Michele, point 3): the scene was rejected twice with its photo -> the best OTHER photo of the same room that no scene uses.
    No second selection procedure: the pool goes through the same shared step as the first selection (_categorize_and_rank_photos: ranking, room-feature
    check, quality filter, all on the photo as the video uses it). A photo whose room feature is NOT visible is never an alternative.
    report = the job's selection_report (candidate_urls by category + selected). Returns {"photo": dict | None, "reason": str, "considered": int}.
    "photo" None = nothing to try: the caller stops and leaves the decision to the operator. Never raises."""
    try:
        used = set(exclude_urls or ())
        for lst in ((report or {}).get("selected") or {}).values():
            for sel in lst:
                used.update(u for u in (sel.get("url"), sel.get("original_url"), sel.get("url_used")) if u)
        audit = {a.get("url"): a for a in ((report or {}).get("photo_audit") or []) if a.get("url")}
        for u, a in audit.items():                     # 2026-12-02: the turns found at selection time, also after a restart (they live in the job's report)
            if a.get("turn"):
                _PHOTO_TURN[u] = a["turn"]
        urls = [u for u in (((report or {}).get("candidate_urls") or {}).get(category) or [])
                if u and u not in used and not (audit.get(u) or {}).get("excluded")]   # 2026-12-02: an excluded photo (portrait, watermark, duplicate...) is never an alternative
        if not urls:
            return {"photo": None, "reason": "no other photo of this room", "considered": 0}
        by = _categorize_and_rank_photos([{"url": u, "category": category} for u in urls], [category])
        pool = by.get(category) or []
        for p in pool:
            if p.get("risk_unchecked") and risk_selection_enabled():          # 2026-12-10: the lazy walk left it unchecked: checked now, before it is used
                _describe_risk(_risk_checklist, category, p)
            # 2026-12-10 (review of block 221): never a photo with people as alternative. Opus review of block 223: also not one whose room was KEPT with only
            # people photos (risk_kept clears risk_excluded) - the flag itself is read
            if p.get("feature_visible") is False or p.get("risk_excluded") or (p.get("risk") or {}).get("people_or_pets"):
                continue
            return {"photo": p, "reason": "ok", "considered": len(urls)}
        return {"photo": None, "reason": "no other photo of this room passes the quality / room-feature checks", "considered": len(urls)}
    except Exception as e:
        log.warning(f"[Scraper] Alternative photo failed for {category}: {e}")
        return {"photo": None, "reason": "error: " + str(e)[:120], "considered": 0}


def build_selection_report(photos: list, selection: dict, scene_count_requested=None, premium: bool = False) -> dict:
    from datetime import datetime
    candidates = {}
    seen = set()
    for p in photos:
        u = p.get("url")
        if u in seen:
            continue
        seen.add(u)
        candidates.setdefault(p.get("category") or "uncategorized", []).append(u)

    selected = {}
    for cat, plist in selection.get("selected", {}).items():
        selected[cat] = [{
            "url": p.get("url"), "original_url": p.get("original_url"),
            "url_used": p.get("url_used"), "used_fallback": bool(p.get("used_fallback", False)),
            "resolution_upgraded": p.get("resolution_upgraded"),
            "rank_position": p.get("rank_position"), "rank_status": p.get("rank_status"),
            "quality": p.get("quality"), "overlay": p.get("overlay"), "overlay_vision": p.get("overlay_vision"), "quality_by_model": p.get("quality_by_model"),
            "blockiness": p.get("blockiness"),
            "feature_visible": p.get("feature_visible"),      # 2026-11-12: answer of the room-feature check (fixtures / bed / kitchen visible); None = not asked
            "risk": p.get("risk"), "risk_score": p.get("risk_score"),   # 2026-12-10: flags of the provisional risk checklist (None = not described)
            "same_view_as_first": p.get("same_view_as_first"),   # 2026-11-12: True = the same view as the category's best photo (only used when nothing else existed)      # 2026-11-12: answer of the room-feature check (fixtures / bed / kitchen visible); None = not asked
        } for p in plist]

    used = {("outdoor" if c in ("outdoor_early", "outdoor_late") else c)
            for c, plist in selection.get("selected", {}).items() if plist}
    available = [c for c in PRIORITY_ORDER if candidates.get(c)]
    ranking = {}
    for p in photos:
        c = p.get("category")
        if c and p.get("rank_status") and c not in ranking:
            ranking[c] = p["rank_status"]

    report = {
        "generated_at": datetime.utcnow().isoformat(),
        "premium": bool(premium),
        "scene_count_requested": scene_count_requested,
        "photos_total": len(seen),
        "candidates_by_category": {c: len(v) for c, v in candidates.items()},
        "candidate_urls": candidates,
        "categories_available": available,
        "categories_used": [c for c in available if c in used],
        "categories_available_not_used": [c for c in available if c not in used],
        "selected": selected,
        "total_selected": selection.get("total_selected"),
        "ranking_by_category": ranking,
        "resolution_upgraded_count": sum(1 for p in photos if p.get("resolution_upgraded")),
        "fallback_used_count": sum(1 for lst in selected.values() for s in lst if s["used_fallback"]),
        "gaps": list(selection.get("gaps", [])),
        "download_failures": list(selection.get("download_failures", [])),
        # 2026-10-29: photo-quality filter of the selection (Claude vision): how many got a verdict and which were discarded
        "quality_checked": len({id(p) for p in photos if p.get("quality")}),
        "quality_rejected": [{"category": p.get("category"), "url": p.get("url"), "verdict": p.get("quality")}
                             for p in photos if p.get("quality_rejected")],
        "photo_audit": build_photo_audit(photos),          # 2026-11-03: every photo with the source of its category and the reason it was excluded
        "excluded_counts": exclusion_counts(photos),
    }
    log.info(f"[Scraper] selection report: scenes_requested={scene_count_requested} "
             f"candidates={report['candidates_by_category']} used={report['categories_used']} "
             f"not_used={report['categories_available_not_used']} ranking={ranking} "
             f"fallback_used={report['fallback_used_count']} download_failures={len(report['download_failures'])}")
    for f in report["download_failures"]:
        log.warning(f"[Scraper] photo download failed ({f.get('category')}): {f.get('url')} -> {f.get('error')}")
    return report


# ── Narration/caption auto-generation from scraped description ─────────────
# Per the agreed decision: auto-generate narration/captions from the scraped
# listing text rather than leaving it fully manual. Plain text generation —
# no web_fetch tool/beta header needed here, since the description text is
# already in hand from extract_listing().

NARRATION_PROMPT = """You are writing a short, natural-sounding Italian voiceover script for a real estate property video, based on this listing description:

---
{description}
---

Property details: {address}, {price}{agency_instruction}

Write a single continuous narration script (in Italian) covering this property naturally and completely. Should flow as ONE continuous piece, no headers, no scene labels. {opening_instruction}

The description above may also include promotional or biographical text about the real estate agency itself (e.g. company history, founding year, mission statement, values) that has nothing to do with THIS specific property — ignore any such agency-about-us content entirely; describe only the property itself.

{feature_scope_instruction}

{scene_order_instruction}

STAY OBJECTIVE AND FACTUAL — this is important, not a minor style note:
- Do NOT add subjective or promotional adjectives that aren't grounded in the description (e.g. don't call a location "prestigious," "esclusivo," "meraviglioso," or similar, unless the description itself uses language like that). A small town is not automatically "prestigious" just because it's in a real estate video.
- Describe features plainly and factually (size, room count, what's present) rather than editorializing about how impressive they are.
- If the description itself is promotional in tone, you may reflect that tone — but do not ADD MORE embellishment than what's actually there. When in doubt, favor the more neutral, factual phrasing.
- A calm, clear, informative tone is the goal — not a marketing voiceover.

DO NOT include phone numbers or the price in the spoken narration — phone numbers are not pronounced intelligibly by text-to-speech and neither is needed in the voiceover itself.

AVOID legal/administrative real estate jargon that means nothing to a general viewer or sounds jarring when spoken aloud — for example, do not say "nuda proprietà" (a specific bare-ownership legal structure) or generic filler like "appartamento di proprietà" (just say "appartamento") unless that jargon is actually essential to understanding the listing. Use natural, plain descriptive language a real person would use when showing someone a property.

IMPORTANT: clearly state whether the property is FOR SALE or FOR RENT ("in vendita" or "in affitto") near the beginning of the narration, based on what the listing description actually says — do not leave this ambiguous or assume one over the other.

Include one brief sentence about the property's location and accessibility (e.g. proximity to services, central position) if the description supports it.

{closing_instruction}

Return ONLY the narration text (no JSON, no markdown, no preamble, no quotation marks around it).

Base everything on the actual property description above — don't invent details, features, or qualities not mentioned there.
"""

CAPTIONS_PROMPT = """Based on this property description:
---
{description}
---

Write a short on-screen caption (3-6 words, in {language}) for each of these scenes/categories: {categories}

Each caption names the room and, when the description states one, ONE plain fact about it (for example its size, its view or what it opens onto).

Stay objective and factual — describe what's actually in the description plainly, don't add promotional or subjective adjectives (e.g. "moderna," "stupendo," "esclusivo") unless the description itself uses that language. A caption like "Cucina abitabile" is better than "Cucina abitabile moderna" if "moderna" isn't actually stated anywhere in the description.

Return ONLY a JSON object (no other text, no markdown fences): {{"category_name": "caption", ...}}
Base captions on the actual description — don't invent details or qualities not mentioned there.
"""

EXTEND_PROMPT = """The narration below was measured at {actual_secs:.1f} seconds of spoken audio, but should be closer to {target_secs:.0f} seconds. Extend it by about {extra_words} more words, using ONLY additional real detail from the original property description below — do not invent any facts, features, or details not present in the description, and do not add subjective/promotional adjectives (e.g. "prestigioso," "esclusivo") that aren't grounded in the description's own language. Stay factual and objective. Do not include phone numbers or price in the narration.

The property description may also include promotional or biographical text about the real estate agency itself (company history, founding year, mission, values) — do not pull any such agency-about-us content into the narration.

Preserve the narration's existing opening sentence (the agency introduction, if present) and closing sentence (the invitation to contact the agency, if present) essentially unchanged — add the extra detail to the descriptive portion in between, not by altering the opening/closing.

Original property description:
---
{description}
---

Current narration to extend:
---
{narration}
---

Return ONLY the full extended narration text (no JSON, no markdown, no preamble)."""

SHORTEN_PROMPT = """The narration below was measured at {actual_secs:.1f} seconds of spoken audio, but needs to fit within {target_secs:.0f} seconds — it MUST be shorter than that, not just close to it. Rewrite it at no more than {target_words} words. This is a hard ceiling — err on the side of cutting too much rather than too little.

Keep the most important property details (location, size, standout features) and drop secondary ones first. Always preserve the narration's existing opening sentence (the agency introduction, if present) and closing sentence (the invitation to contact the agency, if present) essentially unchanged — cut length from the descriptive middle portion, not from these bookends. Keep it flowing naturally. Stay factual and objective — don't add subjective or promotional adjectives that weren't already justified by the source material.

Current narration to shorten:
---
{narration}
---

Return ONLY the shortened narration text (no JSON, no markdown, no preamble)."""


TTS_MEASURE_ATTEMPTS = 3


def _retry_tts(once, attempts: int = TTS_MEASURE_ATTEMPTS) -> dict:
    """2026-10-24 (Patch Q): the ONE retry-with-backoff wrapper for the TTS steps (backoff 2 s, 4 s). `once` is a function with no
    arguments that returns a dict with "ok"; the last result is returned."""
    last = {"ok": False, "duration_secs": None, "audio_path": None}
    for n in range(attempts):
        last = once()
        if last.get("ok"):
            return last
        log.warning(f"[Scraper] TTS measurement attempt {n + 1}/{attempts} failed")
        if n < attempts - 1:
            time.sleep(2 * (n + 1))
    return last


def _measure_tts_duration(text: str, voice_id: str = None, attempts: int = TTS_MEASURE_ATTEMPTS, scene_secs: list = None) -> dict:
    """2026-10-12: retries the real TTS measurement on transient failure (backoff 2 s, 4 s).
    A single provider hiccup used to fail the whole job ("TTS measurement failed on initial narration").
    2026-10-15: scene_secs (fixed scene lengths) makes the audio come out already synchronised with the scenes."""
    return _retry_tts(lambda: _measure_tts_duration_once(text, voice_id, scene_secs), attempts)


def _measure_tts_duration_once(text: str, voice_id: str = None, scene_secs: list = None) -> dict:
    """Generates the real narration audio and measures its actual duration -- the
    only reliable way to know how long narration text will actually take
    to speak. Never estimated from word/character count for any decision
    that matters.

    2026-10-15 (Michele): this used to make ONE TTS call on the whole text, a different
    mechanism from the manual workflow (no pauses between sentences, no scene sync). It now
    goes through the single shared narration path (narration.synthesize_sentences /
    assemble_narration), so both workflows produce the same kind of audio. The sentence clips
    are returned so a different scene count can be applied later without paying for TTS again."""
    import tempfile
    from narration import synthesize_sentences, assemble_narration

    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
        tmp_path = f.name
    try:
        syn = synthesize_sentences(text, voice_id)
        if not syn["ok"]:
            return {"ok": False, "duration_secs": None, "audio_path": None, "error": syn.get("error")}
        res = assemble_narration(syn["sentences"], syn["clips"], tmp_path, scene_secs=scene_secs)
        if not os.path.exists(tmp_path) or os.path.getsize(tmp_path) == 0:
            return {"ok": False, "duration_secs": None, "audio_path": None}
        return {"ok": True, "duration_secs": res["duration_secs"], "audio_path": tmp_path,
                "sync": res.get("sync"), "sentences": syn["sentences"], "clips": syn["clips"]}
    except Exception as e:
        log.error(f"[Scraper] TTS measurement failed: {e}")
        return {"ok": False, "duration_secs": None, "audio_path": None, "error": str(e)}


def _resync_measurement(measurement: dict, scene_count: int):
    """Re-assembles the already generated sentence clips for a given scene count (no TTS call).
    Returns (audio_path, duration_secs, sync) or None when the clips are not available."""
    import tempfile
    from narration import assemble_narration
    if not measurement.get("clips"):
        return None
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
        tmp_path = f.name
    res = assemble_narration(measurement["sentences"], measurement["clips"], tmp_path,
                             scene_secs=[SCENE_CLIP_SECS] * scene_count)
    return tmp_path, res["duration_secs"], res.get("sync")


def _fade_out_and_trim(audio_path: str, target_secs: float, search_window_secs: float = 4.0) -> str:
    """
    Trims audio at or before target_secs. CHANGED July 9 2026: previously
    always cut at the exact millisecond mark and applied an 800ms fade —
    but since that fade lands on ACTUAL SPOKEN WORDS (not silence), it made
    the last words unintelligible, confirmed by direct listening.

    Now searches for a real pause (detected silence gap) at or shortly
    before target_secs and cuts there instead — a trim landing IN a
    natural gap between sentences needs no audible fade at all. Only
    falls back to a hard cut + short fade if no suitable gap is found
    nearby, which should now be rare.
    """
    from pydub import AudioSegment
    from pydub.silence import detect_silence

    audio = AudioSegment.from_file(audio_path)
    target_ms = int(target_secs * 1000)
    if len(audio) <= target_ms:
        return audio_path

    window_start_ms = max(0, target_ms - int(search_window_secs * 1000))
    search_region = audio[window_start_ms:target_ms + 500]
    silence_thresh = audio.dBFS - 16  # quieter than average speech level, relative not absolute

    try:
        silences = detect_silence(search_region, min_silence_len=200, silence_thresh=silence_thresh)
    except Exception:
        silences = []

    if silences:
        # cut at the MIDDLE of the last detected gap at or before target —
        # a real pause, so no fade is needed to avoid clipping a word
        last_gap_start, last_gap_end = silences[-1]
        cut_point = window_start_ms + (last_gap_start + last_gap_end) // 2
        cut_point = min(cut_point, target_ms + 500)
        trimmed = audio[:cut_point]
        log.info(f"[Scraper] Trimmed at a natural pause ({cut_point / 1000:.1f}s) instead of "
                 f"mid-speech — no fade needed.")
    else:
        # no natural gap found nearby — fall back to a hard cut with a
        # short fade (worse case, but rarer now that phone/price were
        # removed from narration, which also shortened it overall)
        trimmed = audio[:target_ms].fade_out(400)
        log.warning(f"[Scraper] No natural pause found near {target_secs}s — used a hard cut + short fade.")

    trimmed.export(audio_path, format="mp3")
    return audio_path


# 2026-10-12 (Michele): no on-screen/scene captions for URL jobs until the graphics are improved.
# One switch, used by both scene builders and by the caption generator (which then skips its Claude call).
SCENE_CAPTIONS_ENABLED = False


def _scene_caption(captions: dict, category: str) -> str:
    # 2026-12-14 (block 254): texts asked by the job's presentation are used even with the switch off (generate_captions_for_categories
    # returns {} when the switch is off and the job did not ask for texts, so nothing changes for those jobs)
    if SCENE_CAPTIONS_ENABLED:
        return captions.get(category, category)
    return (captions or {}).get(category, "")


_CAPTION_LANGUAGES = {"it": "Italian", "en": "American English"}


def generate_captions_for_categories(description: str, categories: list, language: str = "it", force: bool = False) -> dict:
    """Generates short on-screen captions for exactly the given categories —
    called AFTER scene count/category selection is known (see
    generate_narration_and_derive_scenes), not before, since which
    categories end up selected depends on the real narration length.
    2026-12-14 (block 254): force = the job's presentation asks for texts (written even with SCENE_CAPTIONS_ENABLED off), in the job's
    language; a forced call that fails returns {} (no raw category names on screen)."""
    if not (SCENE_CAPTIONS_ENABLED or force) or not categories:
        return {}
    prompt = CAPTIONS_PROMPT.format(description=description, categories=", ".join(categories),
                                    language=_CAPTION_LANGUAGES.get(language, "Italian"))
    try:
        client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        response = _track_claude(client.messages.create(model=MODEL, max_tokens=1024,
                                             messages=[{"role": "user", "content": prompt}]))
        raw = "".join(b.text for b in response.content if getattr(b, "type", None) == "text").strip()
        json_str = raw
        fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.DOTALL)
        if fence_match:
            json_str = fence_match.group(1)
        else:
            brace_match = re.search(r"\{.*\}", raw, re.DOTALL)
            if brace_match:
                json_str = brace_match.group(0)
        out = json.loads(json_str)
        return {str(k): str(v).strip() for k, v in out.items() if str(v or "").strip()} if isinstance(out, dict) else {}
    except Exception as e:
        if force:
            log.warning(f"[Scraper] Caption generation failed: no on-screen texts ({e})")
            return {}
        log.warning(f"[Scraper] Caption generation failed, using category names as fallback: {e}")
        return {cat: cat for cat in categories}


# ── Narration-first scene count derivation ──────────────────────────────────
# Redesigned July 9 2026 per explicit guidance: do NOT estimate timing from
# word/character count and force-fit narration into a pre-fixed video
# length. Instead — write one natural narration, measure it ONCE with real
# TTS, then DERIVE how many fixed-length scenes the video needs to contain
# it. This is simpler, cheaper (usually just 1 TTS call, at most 2), and
# avoids ever needing to awkwardly trim or pad narration to fit an
# arbitrary pre-decided box.

SCENE_CLIP_SECS = 5        # Luma Ray 2's native duration — zero snapping distortion

# 2026-07-21 unification (architecture assessment item 6): these now ALIAS
# the single shared source of truth in narration.py, instead of being an
# independent hardcoded pair. This file previously baked its own lead/trail
# silence directly into the narration audio (build_final_audio_track()),
# and assembly's _overlay_narration_audio() then added its OWN separate
# lead/trail blank-video padding on top -- confirmed real double-padding
# on every scraped job. Real padding now only ever applies ONCE, at
# assembly time, for both manual and scraped jobs (see create_job_from_url()
# in api_server.py). Kept as aliases, not removed, so every calculation
# below and build_final_audio_track() (now only used by this file's own
# standalone __main__ test block, not the live pipeline) keep working
# unchanged -- only the VALUES are now shared, not independently redefined.
from narration import LEAD_SECS, TRAIL_SECS, MAX_OVERFLOW_SECS, TOO_SHORT_THRESHOLD_SECS
LEAD_SILENCE_SECS  = LEAD_SECS    # was an independent 1.0 -- now the same 1.0 as narration.py
TRAIL_SILENCE_SECS = TRAIL_SECS   # was an independent 2.0 -- now the same 1.0 (the WhatsApp-trim evidence behind narration.py's value applies equally to scraped videos)
MIN_SCENES = 5             # 25s
MAX_SCENES = 7             # 35s -- stay "roughly 30s", not drift as wide as 20-40s
TARGET_SCENES = 6          # 30s -- the anchor; derived scene count should land here in the common case

# 2026-10-15 (Michele): the lead/trail blank frames are added AROUND the scenes at assembly time
# (api_server._overlay_narration_audio), they are not carved out of the scene time. So the speech has to fit
# scenes*5 s, may be at most TOO_SHORT_THRESHOLD_SECS shorter, and may run MAX_OVERFLOW_SECS past the last
# scene (absorbed by the trailing blank). Same two numbers narration.py uses for the manual workflow.
def _speech_band(scenes: int):
    return (scenes * SCENE_CLIP_SECS - TOO_SHORT_THRESHOLD_SECS, scenes * SCENE_CLIP_SECS + MAX_OVERFLOW_SECS)

MIN_SPEECH_SECS_FOR_RANGE, MAX_SPEECH_SECS_FOR_RANGE = _speech_band(MIN_SCENES)[0], _speech_band(MAX_SCENES)[1]

# 2026-10-12 (3B, Michele's decision): the STANDARD video is always exactly 6 scenes = 30 s (facade, living,
# kitchen, bedroom, bathroom, balcony/garden). 2026-10-15: speech band 26-32 s (was 24-28 with the buffers counted twice).
# Premium keeps its own wider band.
STANDARD_SCENES = TARGET_SCENES
STANDARD_MIN_SPEECH_SECS, STANDARD_MAX_SPEECH_SECS = _speech_band(STANDARD_SCENES)

# 2026-07-24 (backlog item 35): premium ~1-minute template. Same
# tightened-band mechanism as the standard format, just a wider target --
# a manual per-job toggle, URL-scrape only per explicit product decision.
MIN_SCENES_PREMIUM = 11    # ~55s
MAX_SCENES_PREMIUM = 13    # ~65s
MIN_SPEECH_SECS_FOR_RANGE_PREMIUM = _speech_band(MIN_SCENES_PREMIUM)[0]
MAX_SPEECH_SECS_FOR_RANGE_PREMIUM = _speech_band(MAX_SCENES_PREMIUM)[1]

# Premium sequence: outdoor appears twice -- once right after the facade,
# once again at the closing, per explicit product decision. Represented
# as two distinct pseudo-category keys (outdoor_early/outdoor_late) rather
# than a single "outdoor" entry, since build_standard_video_scenes_config()'s
# existing pattern groups ALL of one category's photos together and has
# no way to split them across two sequence positions -- this reuses that
# same "iterate an ordered category list, group by key" pattern rather
# than inventing a parallel one, just with outdoor pre-split into two keys.
PREMIUM_PRIORITY_ORDER = [
    "exterior", "outdoor_early", "living", "kitchen", "bedrooms",
    "bathrooms", "laundry", "office", "garage", "outdoor_late",
]
# Categories eligible for "expand instances" (fallback tier 1) --
# prioritizes outdoor and large rooms per explicit product decision.
_PREMIUM_EXPAND_PRIORITY = ["outdoor_early", "outdoor_late", "bedrooms", "living", "bathrooms", "kitchen"]
# New-to-the-template categories (fallback tier 2) -- only used if the
# listing actually has photos in them.
_PREMIUM_EXTRA_CATEGORIES = ["laundry", "office", "garage"]


def narration_model() -> str:
    """2026-11-10: the model that WRITES the narration text (PVS_NARRATION_MODEL; empty = MODEL, today's behaviour). ONE place for every writing call."""
    return os.getenv("PVS_NARRATION_MODEL") or MODEL


def narration_tokens(n: int) -> int:
    """A model other than MODEL may think before answering and the thinking counts in max_tokens (Sonnet 5.5 returned an empty text at 1200): at least 3000."""
    return n if narration_model() == MODEL else max(n, 3000)


def _claude_text_reply(client, prompt: str, max_tokens: int = 1024, model: str = None) -> str:
    response = _track_claude(client.messages.create(model=model or MODEL, max_tokens=max_tokens,
                                                    messages=[{"role": "user", "content": prompt}]), model=model)
    return "".join(b.text for b in response.content if getattr(b, "type", None) == "text").strip()


_IT_SPELL = None


def _italian_unknown_words():
    """The Italian dictionary lookup for italian_check (pyspellchecker): function(list of lowercase words) -> set of the unknown ones,
    or None when the package is not installed (italian_check then proofreads the whole text, which finds far fewer typos)."""
    global _IT_SPELL
    if _IT_SPELL is None:
        try:
            from spellchecker import SpellChecker
            _IT_SPELL = SpellChecker(language="it")
        except Exception as e:
            log.warning(f"[Scraper] Italian dictionary not available (pip install pyspellchecker): {e}")
            _IT_SPELL = False
    return (lambda words: set(_IT_SPELL.unknown(words))) if _IT_SPELL else None


def _proofread(texts: list, description: str = "", address: str = "", agency_name: str = "") -> dict:
    """2026-10-26: Italian spelling/grammar check of a narration (italian_check.py, ONE implementation for all narration paths).
    A dictionary finds the unknown words, Claude judges only those (a whole-text proofreading missed "garantono" with both Haiku 4.5 and
    Sonnet 5.5). Never raises. Returns italian_check.proofread()'s dict; checked=False when the Claude call did not work (the text goes on unchanged)."""
    import italian_check as ic
    try:
        client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        res = ic.proofread(texts, lambda prompt: _claude_text_reply(client, prompt, max_tokens=600),
                           " ".join(x for x in (description, address, agency_name) if x), unknown_fn=_italian_unknown_words())
    except Exception as e:
        log.warning(f"[Scraper] Italian check failed, text kept as it is: {e}")
        return {"texts": list(texts), "fixed": [], "remaining": [], "checked": False}
    if res["fixed"] or res["remaining"] or not res["checked"]:
        log.info(f"[Scraper] Italian check: checked={res['checked']} fixed={res['fixed']} remaining={res['remaining']}")
    return res


def _write_standard_scene_script(description: str, address: str, price: str, agency_name: str, sequence: list) -> dict:
    """2026-10-22 (Patch B): one sentence per scene for the standard video (see scene_script.py). Up to 3 Claude
    attempts (2026-10-22: was 2); each retry is told why the previous one was rejected by the fact check. Never raises.
    Returns {"ok", "sentences", "attempts", "problems", "error"}; ok=False means 'use the single-text narration'."""
    import scene_script as ss
    from narration import split_into_sentences
    labels = [CATEGORY_ITALIAN_LABELS.get(c, c) for c in sequence]
    base_prompt = ss.build_prompt(description, address, agency_name, labels)
    feedback, problems = "", []
    try:
        client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        for attempt in (1, 2, 3):
            sentences = ss.parse(_claude_text_reply(client, base_prompt + feedback, max_tokens=narration_tokens(1024), model=narration_model()))
            problems = (["the reply was not a JSON array of strings"] if sentences is None else
                        ss.validate(sentences, description, agency_name, price, split_fn=split_into_sentences))
            if not problems:
                lc = _proofread(sentences, description, address, agency_name)   # 2026-10-26: Italian check, applied only if the fact check still passes
                if lc["fixed"] and not lc["remaining"] and not ss.validate(lc["texts"], description, agency_name, price, split_fn=split_into_sentences):
                    sentences = lc["texts"]
                elif lc["fixed"] or lc["remaining"]:
                    log.warning(f"[Scraper] Per-scene script: Italian corrections not used (remaining {lc['remaining']}), original kept")
                return {"ok": True, "sentences": sentences, "attempts": attempt, "problems": [], "error": None}
            _nl.note("per_scene", attempt, problems)
            log.warning(f"[Scraper] Per-scene script attempt {attempt} rejected: {problems} | sentences: {sentences}")
            feedback = ("\n\nYour previous answer was REJECTED for these reasons. Fix all of them, return the full JSON array again:\n- "
                        + "\n- ".join(problems))
        return {"ok": False, "sentences": None, "attempts": 3, "problems": problems,
                "error": "per-scene script rejected by the fact check 3 times"}
    except Exception as e:
        return {"ok": False, "sentences": None, "attempts": 0, "problems": problems, "error": f"per-scene script failed: {e}"}


def _tighten_scene_script(sentences: list, bad: list, description: str, address: str, price: str, agency_name: str):
    """One rewrite of ONLY the sentences that are spoken too long for their scene. Returns the new 6 sentences when
    they pass the same fact check AND the untouched sentences are really unchanged; otherwise None."""
    import scene_script as ss
    from narration import split_into_sentences
    try:
        client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        revised = ss.parse(_claude_text_reply(client, ss.build_tighten_prompt(sentences, bad, description, agency_name), max_tokens=narration_tokens(1024), model=narration_model()))
    except Exception as e:
        log.warning(f"[Scraper] Tighten pass failed, keeping the first script: {e}")
        return None
    if not revised or len(revised) != len(sentences):
        log.warning(f"[Scraper] Tighten rewrite not used: the reply was not {len(sentences)} sentences ({revised})")
        return None
    changed = {i for i, _ in bad}
    moved = [i + 1 for i in range(len(sentences)) if i not in changed and revised[i] != sentences[i]]
    if moved:
        log.warning(f"[Scraper] Tighten rewrite not used: it changed sentences that must stay as they are: {moved} ({revised})")
        return None
    problems = ss.validate(revised, description, agency_name, price, split_fn=split_into_sentences)
    if problems:
        log.warning(f"[Scraper] Tighten rewrite not used: it fails the fact check: {problems} ({revised})")
        return None
    return revised


# ── Anchor-driven timeline (2026-10-23, backlog 82, Patch J) ────────────────────────────────────────────────
# OFF by default: set PVS_ANCHORED_TIMELINE=1 in .env (and restart) to try it. When it is on and the standard 6-scene
# sequence is known, the narration is a free text whose room phrases are timed on the real audio; every failure
# (text rejected twice, no speech recogniser, plan outside the speed limits) falls back to the previous modes.
ANCHORED_MAX_ATTEMPTS = 7      # 2026-10-23 (Patch N): total Claude calls (was 3 in Patch M, where the estimate used them all up before any voice was measured)
ANCHORED_MAX_MEASURED = 3      # Patch N: texts that may be voiced and measured (each costs one TTS call + one speech recognition)
ANCHORED_SOFT_RETRIES = 2      # Patch N: a text rejected ONLY on the estimate is rewritten at most this many times in a row, then the real voice decides
ANCHORED_MIN_COVERAGE = 0.6      # share of the written words that must be found in the recorded audio


def anchored_timeline_enabled() -> bool:
    return os.environ.get("PVS_ANCHORED_TIMELINE", "0").strip().lower() in ("1", "true", "yes", "on")


def _anchored_narration(description: str, address: str, price: str, voice_id: str, agency_name: str, scene_sequence: list) -> dict:
    """Free narration + room anchors + real timing. Returns {"ok": True, "result": <dict in the shape of
    generate_narration_and_derive_scenes>, "tts_calls": n} or {"ok": False, "reason": str, "tts_calls": n}. Never raises."""
    import scene_script as ss
    import scene_timing as st
    import word_align as wa
    import word_timing as wt
    from narration import split_into_sentences
    tts_calls = 0
    labels = [CATEGORY_ITALIAN_LABELS.get(c, c) for c in scene_sequence]
    n = len(scene_sequence)
    base_prompt = ss.build_anchored_prompt(description, address, agency_name, labels)
    feedback, reason = "", "not attempted"
    measured, soft = 0, 0
    try:
        client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        for attempt in range(1, ANCHORED_MAX_ATTEMPTS + 1):
            parsed = ss.parse_anchored(_claude_text_reply(client, base_prompt + feedback, max_tokens=narration_tokens(1500), model=narration_model()))
            if parsed is None:
                reason = "the reply was not the expected JSON object"
                feedback = "\n\nYour previous answer was not a JSON object with \"text\" and \"anchors\". Return exactly that object."
                log.warning(f"[Scraper] Anchored narration attempt {attempt}: {reason}")
                continue
            text, anchors = parsed
            problems = ss.validate_free_text(text, anchors, description, agency_name, price, split_fn=split_into_sentences, labels=labels)
            if problems and all(x.startswith(ss.ESTIMATE_PREFIX) for x in problems) and (soft >= ANCHORED_SOFT_RETRIES or attempt == ANCHORED_MAX_ATTEMPTS):
                # Patch N: only the ESTIMATE objects and it has had its tries: the measured audio is the real judge
                log.info(f"[Scraper] Anchored narration attempt {attempt}: only the estimate objects ({problems}), sending the text to the real voice")
                problems = []
            elif problems and all(x.startswith(ss.ESTIMATE_PREFIX) for x in problems):
                soft += 1
            if problems:
                reason = f"text rejected: {problems}"
                feedback = (f"\n\nYour previous text was (edit THIS text, do not start from zero):\n{text}\n\n"
                            "It was REJECTED for these reasons. Fix all of them, return the full JSON object again:\n- "
                            + "\n- ".join(problems))
                _nl.note("anchored", attempt, problems)
                log.warning(f"[Scraper] Anchored narration attempt {attempt} rejected: {problems} | text: {text}")
                continue
            meas = _measure_tts_duration(text, voice_id)
            tts_calls += 1
            measured += 1
            soft = 0       # after a real measurement the next text gets its own estimate tries
            if not meas["ok"]:
                return {"ok": False, "reason": "TTS measurement failed", "tts_calls": tts_calls}
            recognised = wt.transcribe_words(meas["audio_path"])
            if recognised is None:
                return {"ok": False, "reason": "word timing (speech recogniser) not available", "tts_calls": tts_calls}
            tk = wa.tokens(text)
            al = wa.align(tk, recognised)
            if al["coverage"] < ANCHORED_MIN_COVERAGE:
                return {"ok": False, "reason": f"only {al['coverage']:.0%} of the text was found in the audio", "tts_calls": tts_calls}
            anchor_times, infos = [None] * n, []
            for a in anchors:
                if a["scene"] - 1 >= n:
                    continue
                idx = wa.find_phrase(tk, a["phrase"])[0]
                t = al["times"][idx][0]
                anchor_times[a["scene"] - 1] = t
                infos.append({"scene": a["scene"], "phrase": a["phrase"], "word_at": round(t, 3)})
            speech_secs = max(float(meas["duration_secs"]), float(al["end"]))
            plan = st.plan_from_anchors(anchor_times, speech_secs, [SCENE_CLIP_SECS] * n)
            log.info(f"[Scraper] Anchored narration attempt {attempt}: {len(ss.words(text))} words, speech {speech_secs:.1f}s "
                     f"({len(ss.words(text)) / max(speech_secs, 1.0):.2f} words/s), anchors {infos}, "
                     f"ok={plan['ok']}, speeds {[c['speed'] for c in plan['clips']]} | text: {text}")
            if plan["ok"]:
                timeline = {"mode": "anchored", "targets": plan["targets"], "cuts": plan["cuts"], "speeds": [c["speed"] for c in plan["clips"]],
                            "video_secs": plan["video_secs"], "anchors": infos, "anchor_offsets": plan["anchors"],
                            "align_coverage": round(al["coverage"], 3), "speech_secs": round(speech_secs, 3)}
                result = {
                    "ok": True, "narration_text": text, "audio_path": meas["audio_path"], "speech_duration_secs": speech_secs,
                    "scene_count": n, "video_duration_secs": plan["video_secs"], "tts_calls_used": tts_calls, "was_trimmed": False,
                    "sync": None, "error": None, "narration_mode": "anchored", "script_attempts": attempt, "script_tightened": False,
                    "script_fallback_reason": None, "timeline": timeline,
                }
                return {"ok": True, "result": result, "tts_calls": tts_calls}
            wps = len(ss.words(text)) / max(speech_secs, 1.0)
            reason = f"timing outside the speed limits: {plan['problems']}"
            feedback = ss.build_anchor_feedback(plan["problems"], infos, labels, wps, previous_text=text, speech_secs=speech_secs)
            if attempt == ANCHORED_MAX_ATTEMPTS or measured >= ANCHORED_MAX_MEASURED:
                break
        return {"ok": False, "reason": reason, "tts_calls": tts_calls}
    except Exception as e:
        log.warning(f"[Scraper] Anchored narration failed: {e}")
        return {"ok": False, "reason": f"error: {e}", "tts_calls": tts_calls}



# ── Block narration (2026-10-24, Patch Q) ────────────────────────────────────────────────────────────────────
# The video leads: 6 Luma clips of 5 s. The voice is written as 3 blocks of two scenes (scene_script.build_blocks_prompt), every block is
# recorded on its own (the shared sentence-TTS path of narration.py), measured, and fitted to its slot with the pause between blocks and a
# small tempo change (scene_timing.plan_blocks); the clip speeds / cut points come from the SAME solver as before (plan_from_anchors).
BLOCK_MAX_ATTEMPTS = 6          # Claude calls (a block rewritten on facts, length, or measured duration each costs one)


def _synthesize_block(text: str, voice_id: str = None, expected: int = 2) -> dict:
    """One block (`expected` sentences: 2, or 3 since 2026-12-04) -> {"ok", "clips" (one pydub segment per sentence), "sentence_secs"};
    retried like every TTS step."""
    from narration import synthesize_sentences

    def once():
        syn = synthesize_sentences(text, voice_id)
        if not syn["ok"]:
            return {"ok": False, "error": syn.get("error")}
        clips = list(syn["clips"])
        if len(clips) == expected + 1:
            # Patch R4: the last sentence + the closing invitation (its own sentence) = ONE timing unit, with a real pause between them
            import scene_timing as st
            from narration import join_clips
            clips = clips[:expected - 1] + [join_clips(clips[expected - 1:], pause_ms=int(round(st.CLOSING_PAUSE_SECS * 1000)))]
        if len(clips) != expected:
            return {"ok": False, "error": f"the block has {len(clips)} sentences, not {expected}"}
        return {"ok": True, "clips": clips, "sentence_secs": [len(c) / 1000.0 for c in clips]}
    return _retry_tts(once)


def _block_segment(clips: list, rate: float, offset=None) -> object:
    """The block as ONE segment at normal tempo, with the silence between its sentences written so that, AFTER the tempo
    change `rate`, each later sentence starts on its own offset from the block start (scene_timing.block_pauses; with 2 sentences
    exactly scene_timing.sentence_pause). offset: one number (2 sentences), a list (one per later sentence), None = SECOND_OFFSET."""
    import scene_timing as st
    from narration import join_clips
    if len(clips) == 2 and not isinstance(offset, (list, tuple)):
        d1 = len(clips[0]) / 1000.0
        kw = {} if offset is None else {"offset": offset}
        return join_clips(clips, pause_ms=int(round(st.sentence_pause_pre(d1, rate, **kw) * 1000)))
    offs = list(offset) if isinstance(offset, (list, tuple)) else [st.SECOND_OFFSET_SECS if offset is None else offset]
    pauses, _ = st.block_pauses([len(c) / 1000.0 for c in clips], rate, offs)
    out = clips[0]
    for c, p_ in zip(clips[1:], pauses):
        out = join_clips([out, c], pause_ms=int(round(p_ * float(rate) * 1000)))
    return out


def _assemble_block_audio(segments: list, rates: list, starts: list) -> dict:
    """Places the blocks (tempo + silence) in ONE audio file. Returns {"ok", "audio_path", "duration_secs", "starts_secs"}."""
    import tempfile
    from narration import assemble_blocks
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
        path = f.name
    res = assemble_blocks(segments, rates, starts, path)
    res["audio_path"] = path
    return res


def _later_sentence_starts(sent_secs: list, rates: list, offsets: list) -> list:
    """For each block, where its sentences 2.. really start from the block start (after the tempo change), with the silences of
    _block_segment (scene_timing.block_pauses: ONE rule). offsets as passed to _block_segment (a number for a block of 2)."""
    import scene_timing as st
    out = []
    for secs, r, o in zip(sent_secs, rates, offsets):
        offs = list(o) if isinstance(o, (list, tuple)) else [o]
        out.append(st.block_pauses(secs, r, offs)[1][1:])
    return out


def _block_narration(description: str, address: str, price: str, voice_id: str, agency_name: str, scene_sequence: list) -> dict:
    """Narration in blocks fitted to the fixed 5 s clips, for 5, 6 or 7 scenes (2026-12-04, register blocks 164-166: blocks of 2 or 3
    scenes, scene_timing.block_layouts). The rule's split is tried first; only if it fails every attempt, the alternative split (5 and 7
    scenes) is tried once more before giving up. 6 scenes: one split, as before. Returns {"ok": True, "result": ..., "tts_calls": n} or
    {"ok": False, "reason": str, "tts_calls": n}. Never raises."""
    import scene_timing as st
    layouts = st.block_layouts(len(scene_sequence or []))
    if not layouts:
        return {"ok": False, "reason": f"no block split for {len(scene_sequence or [])} scenes", "tts_calls": 0}
    tts, reasons = 0, []
    for li, sizes in enumerate(layouts):
        if li:
            log.warning(f"[Scraper] Block narration: split {layouts[li - 1]} failed ({reasons[-1]}); trying the alternative split {sizes}")
        r = _block_narration_split(description, address, price, voice_id, agency_name, scene_sequence, sizes)
        tts += int(r.get("tts_calls") or 0)
        if r.get("ok"):
            return {**r, "tts_calls": tts}
        reasons.append(r.get("reason"))
    reason = reasons[0] if len(reasons) == 1 else " | ".join(f"{'+'.join(map(str, l))}: {x}" for l, x in zip(layouts, reasons))
    return {"ok": False, "reason": reason, "tts_calls": tts}


def _block_narration_split(description: str, address: str, price: str, voice_id: str, agency_name: str, scene_sequence: list, sizes: list) -> dict:
    """Narration in len(sizes) blocks (sizes = scenes per block, 2 or 3) fitted to the fixed 5 s clips. Same return as _block_narration."""
    import scene_script as ss
    import scene_timing as st
    from narration import split_into_sentences
    import voice_generation as _vg
    n = len(scene_sequence)
    sizes = [int(x) for x in sizes]
    first = st.block_first_scene(sizes)
    lang = _vg.text_language(voice_id)   # 2026-12-11 (block 245): the narration language follows the voice (Italian unless an en-* voice)
    labels = scene_labels(scene_sequence, lang)
    if lang == "en":   # review of block 245: US address abbreviations are not sentence ends
        from narration import split_into_sentences_en as split_into_sentences
    base_prompt = ss.build_blocks_prompt(description, address, agency_name, labels, scene_sequence, sizes, lang=lang)
    feedback, reason = "", "not attempted"
    tts_calls, cache = 0, {}
    try:
        client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        for attempt in range(1, BLOCK_MAX_ATTEMPTS + 1):
            raw_reply = _claude_text_reply(client, base_prompt + feedback, max_tokens=narration_tokens(1200), model=narration_model())
            blocks = ss.parse_blocks(raw_reply, len(sizes))
            if blocks is None:
                reason = "the reply was not the expected JSON object"
                # 2026-10-25 (Patch R3): the feedback of the previous attempt is KEPT (draft dd4d2b79: a lost feedback made attempt 6 start
                # from zero and ignore the measured-duration corrections of attempts 2-4)
                feedback = feedback + '\n\nYour previous answer was not a JSON object {"blocks": [3 strings]}. Return exactly that object, nothing else.'.replace("[3 strings]", f"[{len(sizes)} strings]")
                log.warning(f"[Scraper] Block narration attempt {attempt}: {reason} | reply starts: {str(raw_reply)[:300]!r}")
                continue
            problems = ss.validate_blocks(blocks, description, agency_name, price, split_fn=split_into_sentences, scene_sequence=scene_sequence, sizes=sizes, lang=lang)
            if problems:
                reason = f"blocks rejected: {problems}"
                feedback = ("\n\nYour previous blocks were:\n" + json.dumps({"blocks": blocks}, ensure_ascii=False)
                            + "\n\nThey were REJECTED for these reasons. Fix all of them, return the full JSON object again:\n- " + "\n- ".join(problems))
                _nl.note("blocks", attempt, problems)
                log.warning(f"[Scraper] Block narration attempt {attempt} rejected: {problems} | blocks: {blocks}")
                continue
            # 2026-10-26: Italian spelling/grammar check BEFORE any voice is spent on the text (draft 7ff8ec4b: "garantono"). The corrections are word
            # replacements; they are used only if the text still passes every check above. Anything left over goes back to the model as feedback.
            lc = _proofread(blocks, description, address, agency_name) if lang == "it" else {"fixed": [], "remaining": [], "texts": blocks}   # Italian spell check only
            if lc["fixed"] or lc["remaining"]:
                fixed_ok = (not ss.validate_blocks(lc["texts"], description, agency_name, price, split_fn=split_into_sentences, scene_sequence=scene_sequence, sizes=sizes))
                if lc["fixed"] and not lc["remaining"] and fixed_ok:
                    log.info(f"[Scraper] Block narration attempt {attempt}: Italian corrections applied {lc['fixed']}")
                    blocks = lc["texts"]
                elif attempt < BLOCK_MAX_ATTEMPTS:
                    import italian_check as _ic
                    reason = f"Italian errors: {lc['fixed'] + lc['remaining']}"
                    feedback = ("\n\nYour previous blocks were:\n" + json.dumps({"blocks": blocks}, ensure_ascii=False)
                                + "\n\nThey were REJECTED because of language errors. Fix them, keep everything else, return the full JSON object again:\n- "
                                + "\n- ".join(_ic.feedback_lines(lc["fixed"] + lc["remaining"])))
                    _nl.note("blocks_italian", attempt, reason)
                    log.warning(f"[Scraper] Block narration attempt {attempt} rejected: {reason} | blocks: {blocks}")
                    continue
                else:
                    log.warning(f"[Scraper] Block narration: last attempt keeps its text, Italian errors left: {lc['fixed'] + lc['remaining']}")
            syn_list = []
            for bi, b in enumerate(blocks):
                if b not in cache:
                    # only the last block carries the closing invitation: spoken as its own sentence (Patch R4)
                    syn = _synthesize_block(ss.closing_as_sentence(b, agency_name) if bi == len(blocks) - 1 else b, voice_id, sizes[bi])
                    tts_calls += 1
                    if not syn["ok"]:
                        return {"ok": False, "reason": "TTS failed on a narration block", "tts_calls": tts_calls}
                    cache[b] = syn
                syn_list.append(cache[b])
            # Patch R5 (2026-10-25): ONE authority. The clip plan (speed limits) decides whether the blocks fit; tempo of each block and
            # the silences between blocks are chosen by scene_timing.plan_blocks_joint (the old plan_blocks pre-judged with its own windows).
            sent_secs = [c["sentence_secs"] for c in syn_list]
            offs_nominal = [o[0] if len(o) == 1 else o for o in st.sentence_offsets(n, sizes)]   # 2 sentences: one number, as before
            plan = st.plan_blocks_joint(sent_secs, n)
            segs = [_block_segment(c["clips"], r, o) for c, r, o in zip(syn_list, plan["rates"], offs_nominal)]
            durations = [len(sg) / 1000.0 for sg in segs]
            log.info(f"[Scraper] Block narration attempt {attempt}: sentences {[['%.1f' % x for x in ss_] for ss_ in sent_secs]}, "
                     f"blocks {['%.1f' % d for d in durations]}, starts {plan['starts']}, rates {plan['rates']}, gaps {plan['gaps']}, "
                     f"speeds {[c['speed'] for c in plan['clip_plan']['clips']]}, ok={plan['ok']}, "
                     f"problems {plan['problems']} | blocks: {blocks}")
            if not plan["ok"]:
                reason = f"sentences outside their scenes: {plan['problems']}"
                if attempt < BLOCK_MAX_ATTEMPTS:
                    feedback = ss.build_sync_feedback(plan["problems"], blocks, sizes=sizes, lang=lang)
                    continue
                # last attempt: do not throw the text away - the checks below try the block starts alone (less strict); only if the clip
                # speeds still cannot follow, the narration falls back (reason recorded)
                log.warning(f"[Scraper] Block narration: last attempt does not fit sentence by sentence ({plan['problems']}); trying block starts only")
            audio = _assemble_block_audio(segs, plan["rates"], plan["starts"])
            if not audio.get("ok"):
                return {"ok": False, "reason": "block audio assembly failed", "tts_calls": tts_calls}
            speech_secs = float(audio["duration_secs"])
            real_starts = [float(x) for x in audio["starts_secs"]]
            later_starts = _later_sentence_starts(sent_secs, plan["rates"], offs_nominal)
            full = st.sentence_anchor_times(real_starts, later_starts, n)          # every scene tied to its own sentence
            blocks_only = [None] * n
            for b in range(1, len(blocks)):
                blocks_only[first[b]] = real_starts[b]
            clip_plan = st.plan_from_anchors(full, speech_secs, [SCENE_CLIP_SECS] * n)
            sentence_sync = clip_plan["ok"]
            if not sentence_sync:
                log.warning(f"[Scraper] Block narration attempt {attempt}: scenes cannot all follow their sentence: {clip_plan['problems']}")
                if attempt < BLOCK_MAX_ATTEMPTS:
                    reason = f"sentences outside their scenes: {clip_plan['problems']}"
                    feedback = ss.build_sync_feedback(clip_plan["problems"], blocks, sizes=sizes, lang=lang)
                    continue
                clip_plan = st.plan_from_anchors(blocks_only, speech_secs, [SCENE_CLIP_SECS] * n)      # last try: block starts only
                if not clip_plan["ok"]:
                    reason = f"clip speeds outside the limits: {clip_plan['problems']}"
                    log.warning(f"[Scraper] Block narration attempt {attempt}: {reason}")
                    return {"ok": False, "reason": reason, "tts_calls": tts_calls}
            # the check with the real audio: a room is only named while its picture is on screen (word timing of the final mp3)
            word_check = {"checked": False, "violations": 0, "rooms": []}
            if any(ss.named_rooms(x, lang) for b_ in blocks for x in split_into_sentences(b_)):
                import word_timing as wt
                import word_align as wa
                recognised = wt.transcribe_words(audio["audio_path"], language=lang)
                if recognised is None:
                    word_check["note"] = "speech recogniser not available: room words NOT verified"
                    log.warning(f"[Scraper] Block narration attempt {attempt}: {word_check['note']}")
                else:
                    al = wa.align(wa.tokens(" ".join(blocks)), recognised)
                    if al["coverage"] < ANCHORED_MIN_COVERAGE:
                        word_check["note"] = f"only {al['coverage']:.0%} of the text found in the audio: room words NOT verified"
                        log.warning(f"[Scraper] Block narration attempt {attempt}: {word_check['note']}")
                    else:
                        rooms = ss.check_room_words(blocks, scene_sequence, al["times"], clip_plan["cuts"], split_into_sentences, sizes=sizes, lang=lang)
                        bad = [r_ for r_ in rooms if not r_["ok"]]
                        word_check = {"checked": True, "violations": len(bad), "rooms": rooms, "coverage": round(al["coverage"], 3)}
                        log.info(f"[Scraper] Block narration attempt {attempt}: room words {rooms}")
                        if bad and attempt < BLOCK_MAX_ATTEMPTS:
                            reason = f"room words outside their pictures: {bad}"
                            feedback = ss.build_word_check_feedback(bad, blocks)
                            continue
                        if bad:
                            log.warning(f"[Scraper] Block narration: accepted on the last attempt WITH room words outside their pictures: {bad}")
            used = full if sentence_sync else blocks_only
            infos = []
            for i_, t_ in enumerate(used):
                if t_ is not None and i_ > 0:
                    _b, _k = st.block_and_sentence(sizes, i_)
                    infos.append({"scene": i_ + 1, "phrase": f"(block {_b + 1}, sentence {_k + 1})", "word_at": round(float(t_), 3)})
            timeline = {"mode": "anchored", "method": "blocks", "block_sizes": sizes, "sentence_sync": sentence_sync, "targets": clip_plan["targets"],
                        "cuts": clip_plan["cuts"], "speeds": [c["speed"] for c in clip_plan["clips"]], "video_secs": clip_plan["video_secs"],
                        "anchors": infos, "anchor_offsets": clip_plan["anchors"], "speech_secs": round(speech_secs, 3),
                        "word_check": word_check,
                        "blocks": [{"text": b, "start": real_starts[i], "rate": plan["rates"][i], "secs": round(durations[i], 3),
                                    "sentence_secs": [round(x, 3) for x in sent_secs[i]], "second_start": round(real_starts[i] + later_starts[i][0], 3),
                                    **({"sentence_starts": [round(real_starts[i] + x, 3) for x in [0.0] + later_starts[i]]} if len(later_starts[i]) > 1 else {})}
                                   for i, b in enumerate(blocks)]}
            result = {
                "ok": True, "narration_text": " ".join(blocks[:-1] + [ss.closing_as_sentence(blocks[-1], agency_name)]), "audio_path": audio["audio_path"], "speech_duration_secs": speech_secs,
                "scene_count": n, "video_duration_secs": clip_plan["video_secs"], "tts_calls_used": tts_calls, "was_trimmed": False,
                "sync": None, "error": None, "narration_mode": "anchored", "script_attempts": attempt, "script_tightened": False,
                "script_fallback_reason": None, "timeline": timeline,
            }
            return {"ok": True, "result": result, "tts_calls": tts_calls}
        return {"ok": False, "reason": reason, "tts_calls": tts_calls}
    except Exception as e:
        log.warning(f"[Scraper] Block narration failed: {e}")
        return {"ok": False, "reason": f"error: {e}", "tts_calls": tts_calls}


def revoice_blocks(narration_text: str, voice_id: str, n: int, sizes: list = None) -> dict:
    """2026-11-17 (Michele, job fd52a881): records AGAIN the narration of an anchored (3-block) job from its stored text, with the same
    planner as _block_narration (plan_blocks_joint, tempo, silences, sentence anchors, plan_from_anchors) but WITHOUT the model: the text is
    already written and accepted. Used when only the voice must change (pronunciation file, a voice that does not fit the clips).
    Returns {"ok", "audio_path", "speech_secs", "timeline", "tts_calls"} or {"ok": False, "reason", "tts_calls"}. Never raises.
    NOT done here: the room-word check against the final audio (timeline word_check says so).
    sizes (2026-12-04): scenes per block as written (timeline "block_sizes"); None = the rule for n scenes (scene_timing.block_sizes)."""
    import scene_timing as st
    from narration import split_into_sentences
    tts_calls = 0
    try:
        sents = split_into_sentences(narration_text or "")
        sizes = [int(x) for x in sizes] if sizes else st.block_sizes(n)
        if not sizes or sum(sizes) != n or len(sents) not in (n, n + 1):
            return {"ok": False, "reason": f"text has {len(sents)} sentences for {n} scenes: not the block shape {sizes}", "tts_calls": 0}
        nb = len(sizes)
        first = st.block_first_scene(sizes)
        blocks = [" ".join(sents[first[b]:first[b] + sizes[b]]) if b < nb - 1 else " ".join(sents[first[b]:]) for b in range(nb)]
        syn_list = []
        for bi, b in enumerate(blocks):
            syn = _synthesize_block(b, voice_id, sizes[bi])
            tts_calls += 1
            if not syn["ok"]:
                return {"ok": False, "reason": "TTS failed on a narration block", "tts_calls": tts_calls}
            syn_list.append(syn)
        sent_secs = [c["sentence_secs"] for c in syn_list]
        offs_nominal = [o[0] if len(o) == 1 else o for o in st.sentence_offsets(n, sizes)]
        plan = st.plan_blocks_joint(sent_secs, n)
        segs = [_block_segment(c["clips"], r, o) for c, r, o in zip(syn_list, plan["rates"], offs_nominal)]
        audio = _assemble_block_audio(segs, plan["rates"], plan["starts"])
        if not audio.get("ok"):
            return {"ok": False, "reason": "block audio assembly failed", "tts_calls": tts_calls}
        speech_secs = float(audio["duration_secs"])
        real_starts = [float(x) for x in audio["starts_secs"]]
        later_starts = _later_sentence_starts(sent_secs, plan["rates"], offs_nominal)
        full = st.sentence_anchor_times(real_starts, later_starts, n)
        blocks_only = [None] * n
        for b in range(1, nb):
            blocks_only[first[b]] = real_starts[b]
        clip_plan = st.plan_from_anchors(full, speech_secs, [SCENE_CLIP_SECS] * n)
        sentence_sync = clip_plan["ok"]
        if not sentence_sync:
            clip_plan = st.plan_from_anchors(blocks_only, speech_secs, [SCENE_CLIP_SECS] * n)
            if not clip_plan["ok"]:
                return {"ok": False, "reason": f"clip speeds outside the limits: {clip_plan['problems']}", "tts_calls": tts_calls}
        used = full if sentence_sync else blocks_only
        infos = [{"scene": i_ + 1, "phrase": "(block %d, sentence %d)" % tuple(x + 1 for x in st.block_and_sentence(sizes, i_)), "word_at": round(float(t_), 3)}
                 for i_, t_ in enumerate(used) if t_ is not None and i_ > 0]
        timeline = {"mode": "anchored", "method": "blocks", "block_sizes": sizes, "sentence_sync": sentence_sync, "targets": clip_plan["targets"],
                    "cuts": clip_plan["cuts"], "speeds": [c["speed"] for c in clip_plan["clips"]], "video_secs": clip_plan["video_secs"],
                    "anchors": infos, "anchor_offsets": clip_plan["anchors"], "speech_secs": round(speech_secs, 3),
                    "word_check": {"checked": False, "violations": 0, "rooms": [], "note": "revoice: room words NOT verified"},
                    "revoiced": True,
                    "blocks": [{"text": b, "start": real_starts[i], "rate": plan["rates"][i], "secs": round(len(segs[i]) / 1000.0, 3),
                                "sentence_secs": [round(x, 3) for x in sent_secs[i]], "second_start": round(real_starts[i] + later_starts[i][0], 3),
                                **({"sentence_starts": [round(real_starts[i] + x, 3) for x in [0.0] + later_starts[i]]} if len(later_starts[i]) > 1 else {})}
                               for i, b in enumerate(blocks)]}
        log.info(f"[Scraper] Revoice: blocks {[round(len(s) / 1000.0, 1) for s in segs]}, starts {plan['starts']}, rates {plan['rates']}, "
                 f"sentence_sync={sentence_sync}, speeds {timeline['speeds']}")
        return {"ok": True, "audio_path": audio["audio_path"], "speech_secs": speech_secs, "timeline": timeline, "tts_calls": tts_calls}
    except Exception as e:
        log.warning(f"[Scraper] Revoice failed: {e}")
        return {"ok": False, "reason": f"error: {e}", "tts_calls": tts_calls}


# ── Scene facts: what each of the 6 scenes plainly shows (2026-10-28, Michele option 1) ──
# The voice writers only knew the listing text: a thin listing gave short sentences and room names heard over the wrong scene (draft 832cb4f4).
# ONE vision call looks at the 6 selected photos. Its facts are appended to the listing text that BOTH the prompt and the validator read,
# so every existing fact rule applies to them unchanged. Facts hold no digits, so the number checks still come from the listing alone.
def scene_facts_enabled() -> bool:
    return os.environ.get("PVS_SCENE_FACTS", "0").strip().lower() in ("1", "true", "yes", "on")


SCENE_FACTS_PROMPT = (
    "You see {n} photos of ONE property, in the order of the scenes of a short video: photo 1 is scene 1, and so on. The room of each photo is given next to it.\n"
    "For each photo write ONE short Italian phrase (3 to 10 words) about the COMPOSITION and FUNCTION of the space that you can CLEARLY see, "
    "the way an estate agent would mention it, starting with the room name given. Examples: 'cucina con zona pranzo' (a dining table is visible), "
    "'camera da letto con balcone' (a balcony or balcony door is visible), 'ampio soggiorno' (the room is clearly large), 'ampio terrazzo' (clearly large), "
    "'soggiorno con angolo cottura'. Rules:\n"
    "- Say only what is CLEARLY visible and certain. When in doubt, write an empty string.\n"
    "- NEVER describe colours, materials (tiles, wood, brick...), windows, shutters, furniture style, light or the condition of the room. No numbers at all.\n"
    "- NEVER mention furniture or movable objects (bookcases, shelves, sofas, tables, chairs, beds, wardrobes, TV, lamps, rugs, plants, decorations): in a sale they can be removed. "
    "Only the layout and the fixed features count; a function of the space such as 'zona pranzo' or 'angolo cottura' is fine, the object itself ('tavolo', 'libreria') is not.\n"
    "- 'ampio' or 'spazioso' only if the room is clearly large; never 'luminoso'.\n"
    "- Outdoor features count only if visible (balcone, terrazzo, giardino); for a view say what is seen (alberi, edifici, cielo), never what kind of place it is.\n"
    "- No judgement of condition or value (new, renovated, luxury, recent), no price, no location, never say the room is empty.\n"
    "- Exterior photo (facade or building): one phrase on the building type or its outdoor spaces (for example 'edificio con balconi'), nothing about colours.\n"
    "Answer with ONLY a JSON array of {n} strings, in the photo order."
)
_SCENE_FACT_VISIBLE_OK = ("piscin", "giardin", "terrazz", "balcon", "vista", "mare", "lago", "parco", "pergol", "portic", "veranda", "uliv", "cancell", "camin")
_SCENE_FACT_WORDS = ("ristruttur", "recent", "lusso", "pregio", "€", "euro", "prezzo", "vuot", "terracott", "cotto", "ceramic", "legno",
                     "stanza", "cucina", "bagno", "camera", "soggiorno", "salone",
                     "piazz", "cortil", "strad", "cement", "pietra", "mattoni", "intonac", "metall", "ferro", "vetro", "granit", "graniglia", "plastic",
                     # 2026-11-25 (Michele, job da983c2e 'soggiorno con libreria centrale'): furniture and movable objects are never a fact of a sale
                     "libreri", "scaffal", " mobil", "arred", "divan", "poltron", "tavol", "sedi", "televis", "credenz", "comod", "lampad", "tappet", "pianta", "decora")


def _scene_fact_banned() -> tuple:
    # a fact is a place where a word becomes allowed in the voice, so it must not introduce a word a photo cannot prove: the promotional
    # stems and the feature stems of the validator (scene_script) are read from there, except the few that a photo can show
    import scene_script as ss
    # 2026-11-10: the room of each scene is given by us (the category), so a room word in a fact proves nothing new and is allowed
    _rooms_ok = ("bagno", "camera", "cucina", "salone", "soggiorno", "stanza")
    return ("finestr",) + tuple(w for w in _SCENE_FACT_WORDS if w not in _rooms_ok) + tuple(ss._PROMO_STEMS) + tuple(x for x in ss._FEATURE_STEMS if x not in _SCENE_FACT_VISIBLE_OK)


def parse_scene_facts(raw: str, n: int):
    # n short strings, or None when the reply is not usable. A phrase with a banned word, a digit or over 14 words becomes empty.
    try:
        data = json.loads(raw[raw.index("["):raw.rindex("]") + 1])
    except Exception:
        return None
    if not isinstance(data, list) or len(data) != n or not all(isinstance(x, str) for x in data):
        return None
    facts, banned = [], _scene_fact_banned()
    for x in data:
        x = " ".join(x.split())
        if len(x.split()) > 14 or any(c.isdigit() for c in x) or any(w in " " + x.lower() for w in banned):   # leading space: " mobil" must not hit "immobile"
            x = ""
        facts.append(x)
    return facts if any(facts) else None


def describe_scenes_for_narration(scene_photos: list) -> dict:
    # ONE vision call for the scene photos in scene order. Never raises: {"ok": True, "facts": [...]} or {"ok": False, "error": str}
    n = len(scene_photos)
    try:
        content = [{"type": "text", "text": SCENE_FACTS_PROMPT.format(n=n)}]
        for i, p in enumerate(scene_photos):
            fetched = fetch_photo_bytes(p.get("url"), p.get("original_url"), timeout=15)
            if not fetched["ok"]:
                why = fetched.get("error")
                return {"ok": False, "error": f"photo {i + 1} could not be downloaded: {why}"}
            content.append({"type": "text", "text": f"Photo {i + 1}" + (f" (room: {p['label']})" if p.get("label") else "") + ":"})
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": _image_b64_for_vision(fetched["content"])}})
        client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        response = _track_claude(client.messages.create(model=MODEL, max_tokens=700, temperature=0, messages=[{"role": "user", "content": content}]))
        raw = "".join(b.text for b in response.content if getattr(b, "type", None) == "text").strip()
        facts = parse_scene_facts(raw, n)
        if facts is None:
            return {"ok": False, "error": "the reply was not a usable list of facts: " + raw[:200]}
        return {"ok": True, "facts": facts}
    except Exception as e:
        return {"ok": False, "error": f"error: {e}"}


def scene_facts_block(facts: list, scene_sequence: list) -> str:
    # scene numbers are WORDS and there is no room label here: digits would weaken the number checks, and the labels hold words such as
    # giardino and terrazza that the validator would then accept for every listing
    words = ["one", "two", "three", "four", "five", "six", "seven", "eight"]
    lines = [f"Scene {words[i]}: {fact}" for i, fact in enumerate(facts) if fact and i < len(words)]
    # 2026-12-10 (register 211, 14d49346: 35 units, "La camera da letto ha una zona studio"): a photo of one of several rooms or units is ONE of them.
    # No Italian room word in this header: the description (with this block) is what the room checks read, a room word here would pass for every listing
    return ("WHAT THE PHOTOS PLAINLY SHOW (in the order of the video; true but LAST-RESORT material: use a photo note only when the listing text has nothing usable for that scene, see the SOURCES rule). "
            "When the listing has SEVERAL units or several rooms of the same kind (for example many flats, three bedrooms, two bathrooms), a photo shows only ONE of them: "
            "a photo note used in the text must say so (in Italian 'una delle ...', 'uno dei ...') and must never describe it as THE room of the property:\n"
            + "\n".join(lines))


def standard_scene_photos(selection: dict) -> list:
    return [photo for _, photo in standard_scene_slots(selection)]


_LISTING_ONLY_FACT_STEMS = ("balcon", "terrazz", "giardin", "isola", "vasca", "soppalc", "cabina")


def drop_unlisted_facts(facts: list, description: str) -> list:
    # a photo may not introduce a balcony, terrace or garden that the listing text never names (2026-11-11)
    d = (description or "").lower()
    return ["" if any(w in x.lower() and w not in d for w in _LISTING_ONLY_FACT_STEMS) else x for x in facts]


def generate_narration_and_derive_scenes(
    description: str, address: str = None, price: str = None, voice_id: str = None,
    premium: bool = False, agency_name: str = None, scene_category_order: list = None,
    scene_sequence: list = None, scene_photos: list = None, scene_facts: list = None, any_block_count: bool = False,
) -> dict:
    # the ONE entry point of both workflows. With PVS_SCENE_FACTS on (standard 6-scene video only) the plainly visible facts of the scene
    # photos are appended to the listing text, then the unchanged narration core runs. Any failure leaves the listing text as it was.
    # 2026-12-03 (block 146): scene_facts = facts already found for these scenes (a generated video whose scenes were reordered): used as they are,
    # no new vision call. None = as before.
    facts, facts_error = None, None
    _tok = _nl.begin()   # 2026-11-25 (learning loop phase 2): passive record of the rejection reasons
    # 2026-12-04 (register blocks 164-167): any_block_count = the rewrite of a GENERATED video whose scenes were removed/added (5-7 scenes, the counts
    # with a block split). 2026-12-04 (block 170, Michele): a first narration (URL / Relinx) takes 6 scenes, or 5 when the listing has only 5
    # usable photos (the selection already fills a missing room with a second photo of another room before falling short).
    _blocks_ok = _block_count_ok(scene_sequence, any_block_count)
    import voice_generation as _vg
    if _vg.text_language(voice_id) == "en":
        _blocks_ok_facts = False   # 2026-12-11 (block 245): the photo facts are written in Italian: not used for an English narration (first version)
    else:
        _blocks_ok_facts = _blocks_ok
    if (scene_facts is not None and scene_facts_enabled() and (not premium) and _blocks_ok_facts
            and len(scene_facts) == len(scene_sequence)):
        facts = drop_unlisted_facts([str(x or "") for x in scene_facts], description)
        description = (description or "") + "\n\n" + scene_facts_block(facts, scene_sequence)
    elif (scene_photos and scene_facts_enabled() and (not premium) and _blocks_ok_facts
            and len(scene_photos) == len(scene_sequence)):
        info = describe_scenes_for_narration([dict(ph, label=CATEGORY_ITALIAN_LABELS.get(c, c)) for ph, c in zip(scene_photos, scene_sequence)])
        if info["ok"]:
            facts = info["facts"]
            facts = drop_unlisted_facts(facts, description)
            description = (description or "") + "\n\n" + scene_facts_block(facts, scene_sequence)
        else:
            facts_error = info["error"]
            log.warning(f"[Scraper] Scene facts not used: {facts_error}")
    try:
        result = _generate_narration_core(description, address, price, voice_id, premium, agency_name, scene_category_order, scene_sequence,
                                          any_block_count=any_block_count)
    finally:
        _rej = _nl.end(_tok)
    if isinstance(result, dict):
        result["narration_rejections"] = _rej
        result["scene_facts"] = facts
        result["scene_facts_error"] = facts_error
    return result


def _block_count_ok(scene_sequence, any_block_count: bool = False) -> bool:
    """True when the block narration (and the photo facts) may run for this scene list: 6 or 5 scenes at the first narration
    (5 only happens when the listing has just 5 usable photos, block 170), or 5-7 for the rewrite of a generated video."""
    if not scene_sequence:
        return False
    if any_block_count:
        import scene_timing as _st
        return bool(_st.block_layouts(len(scene_sequence)))
    return len(scene_sequence) in (STANDARD_SCENES, MIN_SCENES)


def _generate_narration_core(
    description: str, address: str = None, price: str = None, voice_id: str = None,
    premium: bool = False, agency_name: str = None, scene_category_order: list = None,
    scene_sequence: list = None, any_block_count: bool = False,
) -> dict:
    """
    Writes ONE natural narration (no artificial length target), measures
    it ONCE with real TTS, then derives how many fixed SCENE_CLIP_SECS
    scenes the video needs (narration + lead + trail silence, rounded up).

    Keeps the result within a tightened band around 30s (MIN_SCENES=5 to
    MAX_SCENES=7, i.e. 25-35s) rather than letting it drift freely — if the
    natural narration falls outside MIN_SPEECH_SECS_FOR_RANGE /
    MAX_SPEECH_SECS_FOR_RANGE, ONE correction pass is made (shorten if too
    long, extend with real description content if too short), then
    re-measured. This is symmetric: too-long and too-short are both
    actively corrected toward the band, not just clamped afterward — a
    silent clamp-only approach could otherwise leave several scenes near
    the end playing with no narration if a listing's real content happens
    to be sparse.

    Bounded to at most 2 real TTS calls (1 initial + 1 correction pass). A
    fade-out trim remains as an absolute last-resort safety net if a
    single shorten pass still isn't enough.

    Returns:
      {"ok": bool, "narration_text": str, "audio_path": str | None (bare
       narration, NOT yet padded with lead/trail — see
       build_final_audio_track), "speech_duration_secs": float | None,
       "scene_count": int | None, "video_duration_secs": int | None,
       "tts_calls_used": int, "was_trimmed": bool, "error": str | None}
    """
    if agency_name:
        agency_instruction = f"\nAgency: {agency_name}"
        opening_instruction = f'Open the narration with the agency presenting the property, e.g. "{agency_name} presenta..." (adapt naturally to flow well).'
        closing_instruction = (f'End the narration with a brief, natural closing line inviting the viewer to contact {agency_name} by name '
                                f'for more information (e.g. "Contattate {agency_name} per maggiori informazioni") -- do NOT include a phone '
                                f'number or email, just the agency name and a general invitation to get in touch.')
    else:
        agency_instruction = ""
        opening_instruction = ""
        closing_instruction = ('End the narration with a brief, natural closing line inviting the viewer to contact the agency for more '
                                'information (e.g. "Contattate l\'agenzia per maggiori informazioni" or similar) -- do NOT include a phone '
                                'number or email in this closing line, just a general invitation to get in touch.')

    feature_scope_instruction = (
        "This is a longer-format video (~60 seconds) -- you may cover the property's features in fuller detail than a quick "
        "highlight reel, while still avoiding an exhaustive room-by-room list."
        if premium else
        "This is a SHORT-format video (~30 seconds) -- mention only 2-3 standout features of the property rather than "
        "describing every room; a brief highlight, not an exhaustive tour. The finished narration must take about 29 seconds "
        "to speak aloud (roughly 68-78 Italian words in total, including the opening and the closing line)."
    )

    if scene_category_order:
        labels = [CATEGORY_ITALIAN_LABELS.get(c, c) for c in scene_category_order]
        scene_order_instruction = (
            "The video will show the property in this exact order: " + ", poi ".join(labels) + ". "
            "Describe the property's features roughly following this same order, so the narration matches what's "
            "visible on screen at each point -- don't jump back to an earlier room after moving on."
        )
    else:
        scene_order_instruction = ""

    # 2026-10-22 (Patch B, Michele): the STANDARD video gets one sentence per scene, written knowing which room each
    # scene shows (scene_script.py). Used only when the caller passes the 6-scene sequence; anything else (premium,
    # no sequence, a script the fact check rejects twice) keeps the single-text path below, unchanged.
    # 2026-10-23 (Patch J): the anchor-driven timeline is tried first when it is switched on; any failure falls through
    # to the modes below, unchanged. The TTS calls it spent are added to the count.
    anchored_calls, anchored_fallback = 0, None
    if anchored_timeline_enabled() and (not premium) and _block_count_ok(scene_sequence, any_block_count):
        _an = _block_narration(description, address, price, voice_id, agency_name, scene_sequence)   # 2026-10-24 (Patch Q): blocks replace the free anchored text
        anchored_calls = _an["tts_calls"]
        if _an["ok"]:
            return _an["result"]
        anchored_fallback = _an["reason"]
        log.warning(f"[Scraper] Anchored timeline not used, falling back to the previous narration modes: {anchored_fallback}")
        if len(scene_sequence) != STANDARD_SCENES:
            # 2026-12-04 (review of block 170): the older modes are written for 6 scenes only; for 5 or 7 they would pay one more call
            # and still give a narration that does not fit the scenes. Fail here, as the outcome was already a failure.
            return {"ok": False, "narration_text": "", "audio_path": None, "speech_duration_secs": None,
                    "scene_count": None, "video_duration_secs": None, "tts_calls_used": anchored_calls,
                    "was_trimmed": False, "error": f"block narration for {len(scene_sequence)} scenes failed: {anchored_fallback}"}

    import voice_generation as _vg
    if _vg.text_language(voice_id) == "en":
        # 2026-12-11 (block 245): the modes below write ITALIAN only: an English job fails here instead of getting an Italian voiceover
        return {"ok": False, "narration_text": "", "audio_path": None, "speech_duration_secs": None,
                "scene_count": None, "video_duration_secs": None, "tts_calls_used": anchored_calls,
                "was_trimmed": False, "error": f"English narration needs the block narration (no Italian fallback): {anchored_fallback or 'block narration not available for this video'}"}

    per_scene = False
    script_info = None
    narration_text = None
    if (not premium) and scene_sequence and len(scene_sequence) == STANDARD_SCENES:
        script_info = _write_standard_scene_script(description, address, price, agency_name, scene_sequence)
        if script_info["ok"]:
            narration_text = " ".join(script_info["sentences"])
            per_scene = True
        else:
            log.warning(f"[Scraper] Per-scene script not used, falling back to the single-text narration: "
                        f"{script_info.get('error')} {script_info.get('problems')}")

    client = None
    if not per_scene:
        prompt = NARRATION_PROMPT.format(
            description=description, address=address or "non specificato", price=price or "non specificato",
            agency_instruction=agency_instruction, opening_instruction=opening_instruction,
            feature_scope_instruction=feature_scope_instruction, closing_instruction=closing_instruction,
            scene_order_instruction=scene_order_instruction,
        )
        try:
            client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
            response = _track_claude(client.messages.create(model=narration_model(), max_tokens=narration_tokens(2048),
                                                 messages=[{"role": "user", "content": prompt}]), model=narration_model())
            narration_text = "".join(b.text for b in response.content if getattr(b, "type", None) == "text").strip()
        except Exception as e:
            return {"ok": False, "narration_text": "", "audio_path": None, "speech_duration_secs": None,
                    "scene_count": None, "video_duration_secs": None, "tts_calls_used": 0,
                    "was_trimmed": False, "error": f"initial narration generation failed: {e}"}

    if not narration_text:
        return {"ok": False, "narration_text": "", "audio_path": None, "speech_duration_secs": None,
                "scene_count": None, "video_duration_secs": None, "tts_calls_used": 0,
                "was_trimmed": False, "error": "empty narration returned"}

    if not per_scene:
        _lc = _proofread([narration_text], description, address, agency_name)   # 2026-10-26: Italian check of the single text (replacements only)
        if _lc["fixed"] and not _lc["remaining"]:
            narration_text = _lc["texts"][0]

    # 2026-10-15: the standard video has a FIXED scene count, so the audio is built already synchronised with it.
    # Premium derives its scene count from the speech, so it is measured plain first and synchronised afterwards.
    _fixed_scene_secs = None if premium else [SCENE_CLIP_SECS] * STANDARD_SCENES
    measurement = _measure_tts_duration(narration_text, voice_id, scene_secs=_fixed_scene_secs)
    tts_calls_used = 1 + anchored_calls
    if not measurement["ok"]:
        return {"ok": False, "narration_text": narration_text, "audio_path": None,
                "speech_duration_secs": None, "scene_count": None, "video_duration_secs": None,
                "tts_calls_used": tts_calls_used, "was_trimmed": False,
                "error": "TTS measurement failed on initial narration"}

    speech_secs = measurement["duration_secs"]
    audio_path = measurement["audio_path"]
    sync = measurement.get("sync")
    was_trimmed = False

    # Per-scene mode: sentences 1-5 must be spoken within their own scene. If the real TTS shows some are too long,
    # ONE rewrite pass shortens only those sentences (the others stay unchanged), then the audio is measured again.
    # Adopted only if it is valid and no worse; otherwise the first version stays. Same two-TTS-call budget as before.
    scene_script_sentences = script_info["sentences"] if per_scene else None
    script_tightened = False
    if per_scene:
        import scene_script as _ss
        bad = _ss.spill_problems(sync, STANDARD_SCENES)
        if bad and (tts_calls_used - anchored_calls) < 2:
            revised_sents = _tighten_scene_script(scene_script_sentences, bad, description, address, price, agency_name)
            log.info(f"[Scraper] Tighten pass: sentences too long {bad} -> rewrite {'received' if revised_sents else 'not usable'}")
            if revised_sents:
                remeasure = _measure_tts_duration(" ".join(revised_sents), voice_id, scene_secs=_fixed_scene_secs)
                tts_calls_used += 1
                if remeasure["ok"] and len(_ss.spill_problems(remeasure.get("sync"), STANDARD_SCENES)) <= len(bad):
                    scene_script_sentences = revised_sents
                    narration_text = " ".join(revised_sents)
                    speech_secs, audio_path = remeasure["duration_secs"], remeasure["audio_path"]
                    measurement, sync = remeasure, remeasure.get("sync")
                    script_tightened = True
                else:
                    log.info(f"[Scraper] Tighten pass: rewrite measured but not better (remaining too long: {_ss.spill_problems(remeasure.get('sync'), STANDARD_SCENES)}), first script kept")

    # Single correction pass if outside the tightened band — symmetric:
    # both directions are actively corrected, not just clamped.
    if premium:
        _min_speech, _max_speech = MIN_SPEECH_SECS_FOR_RANGE_PREMIUM, MAX_SPEECH_SECS_FOR_RANGE_PREMIUM
        _min_scenes, _max_scenes = MIN_SCENES_PREMIUM, MAX_SCENES_PREMIUM
    else:
        _min_speech, _max_speech = STANDARD_MIN_SPEECH_SECS, STANDARD_MAX_SPEECH_SECS
        _min_scenes = _max_scenes = STANDARD_SCENES

    if speech_secs > _max_speech:
        target_speech = _max_speech - 2.0  # margin under the ceiling, not right at the edge
        naive_target_words = len(narration_text.split()) * (target_speech / speech_secs)
        target_words = max(15, int(naive_target_words * 0.85))  # models tend to undershoot cuts
        if not per_scene:   # per-scene mode never rewrites the whole text (it would break one-sentence-per-scene)
            try:
                shorten_prompt = SHORTEN_PROMPT.format(actual_secs=speech_secs, target_secs=target_speech,
                                                         target_words=target_words, narration=narration_text)
                response = _track_claude(client.messages.create(model=narration_model(), max_tokens=narration_tokens(2048),
                                                     messages=[{"role": "user", "content": shorten_prompt}]), model=narration_model())
                revised = "".join(b.text for b in response.content if getattr(b, "type", None) == "text").strip()
                if revised:
                    remeasure = _measure_tts_duration(revised, voice_id, scene_secs=_fixed_scene_secs)
                    tts_calls_used += 1
                    if remeasure["ok"]:
                        narration_text, speech_secs, audio_path = revised, remeasure["duration_secs"], remeasure["audio_path"]
                        measurement, sync = remeasure, remeasure.get("sync")
            except Exception as e:
                log.warning(f"[Scraper] Shorten pass failed, proceeding as-is: {e}")

        if speech_secs > _max_speech and audio_path:
            # still over after one pass — hard cap and fade-trim rather
            # than build an ever-longer video
            audio_path = _fade_out_and_trim(audio_path, _max_speech)
            speech_secs = _max_speech
            was_trimmed = True
            sync = None   # the audio was cut after the sync plan was made: the plan no longer describes it

    elif speech_secs < _min_speech and not per_scene:
        target_speech = _min_speech + 3.0  # margin above the floor
        words_per_second = len(narration_text.split()) / speech_secs  # measured from this narration, not a hardcoded estimate -- 2026-10-02 fix: WORDS_PER_SECOND_ESTIMATE was referenced but never defined anywhere, crashing with NameError (500 on /v1/videos) any time narration landed below the minimum speech length
        extra_words = int((target_speech - speech_secs) * words_per_second)
        try:
            extend_prompt = EXTEND_PROMPT.format(actual_secs=speech_secs, target_secs=target_speech,
                                                   extra_words=extra_words, description=description,
                                                   narration=narration_text)
            response = _track_claude(client.messages.create(model=narration_model(), max_tokens=narration_tokens(2048),
                                                 messages=[{"role": "user", "content": extend_prompt}]), model=narration_model())
            revised = "".join(b.text for b in response.content if getattr(b, "type", None) == "text").strip()
            if revised:
                remeasure = _measure_tts_duration(revised, voice_id, scene_secs=_fixed_scene_secs)
                tts_calls_used += 1
                if remeasure["ok"]:
                    narration_text, speech_secs, audio_path = revised, remeasure["duration_secs"], remeasure["audio_path"]
                    measurement, sync = remeasure, remeasure.get("sync")
        except Exception as e:
            log.warning(f"[Scraper] Extend pass failed, proceeding as-is "
                        f"(may result in a shorter-than-usual video — acceptable if the listing "
                        f"genuinely has little content, not silently forced): {e}")
        # NOTE: if still short after one extend attempt (e.g. genuinely
        # sparse listing), we deliberately do NOT loop further or invent
        # content — scene_count will just land at MIN_SCENES with a bit
        # more trailing silence than usual, which is preferable to padding
        # with unsupported claims.

    # 2026-10-15: the lead/trail blank frames are added around the scenes, so the scenes only need to cover the speech
    # (minus the MAX_OVERFLOW_SECS the trailing blank absorbs). It used to add 2 s here, counting the buffers twice.
    needed_secs = max(0.0, speech_secs - MAX_OVERFLOW_SECS)
    scene_count = math.ceil(needed_secs / SCENE_CLIP_SECS)
    scene_count = max(_min_scenes, min(_max_scenes, scene_count))

    # Always prefer the TIGHTEST-fitting scene count, not just whatever
    # ceil() lands on — rounding up can otherwise leave far more than
    # TRAIL_SILENCE_SECS of dead air (e.g. 28.4s speech needing 31.4s
    # total rounds all the way up to 35s, leaving 5.6s trailing instead of
    # ~2-3s). Since scene_count is already a ceiling, the trim needed to
    # drop to one fewer scene is mathematically always LESS than one full
    # SCENE_CLIP_SECS (i.e. under 5s) — a small, safe edit, not a big cut.
    # Only kept at the higher scene count if the lower one would be
    # unreachable (i.e. already at MIN_SCENES).
    if scene_count > _min_scenes and audio_path:
        lower_scene_count = scene_count - 1
        max_speech_for_lower = _speech_band(lower_scene_count)[1]
        if speech_secs > max_speech_for_lower:
            trim_amount = speech_secs - max_speech_for_lower
            audio_path = _fade_out_and_trim(audio_path, max_speech_for_lower)
            speech_secs = max_speech_for_lower
            scene_count = lower_scene_count
            was_trimmed = True
            sync = None
            log.info(f"[Scraper] Trimmed {trim_amount:.1f}s to fit {lower_scene_count} scenes "
                     f"instead of {lower_scene_count + 1} (avoids excess trailing silence)")

    if premium and not was_trimmed:
        for _ in range(3):   # pauses added by the sync can push the speech past the last scene: add a scene (11 -> 13 at most) and re-assemble
            resynced = _resync_measurement(measurement, scene_count)
            if not resynced:
                break
            audio_path, speech_secs, sync = resynced
            wanted = max(_min_scenes, min(_max_scenes, math.ceil(max(0.0, speech_secs - MAX_OVERFLOW_SECS) / SCENE_CLIP_SECS)))
            if wanted <= scene_count:
                break
            scene_count = wanted

    video_duration_secs = scene_count * SCENE_CLIP_SECS

    return {
        "ok": True,
        "narration_text": narration_text,
        "audio_path": audio_path,
        "speech_duration_secs": speech_secs,
        "scene_count": scene_count,
        "video_duration_secs": video_duration_secs,
        "tts_calls_used": tts_calls_used,
        "was_trimmed": was_trimmed,
        "sync": sync,
        "error": None,
        # 2026-10-22 (Patch B): how the text was produced. "per_scene" = one sentence per scene, fact-checked;
        # "single_text" = the previous one-text path (premium, or the per-scene script was rejected / unavailable).
        "narration_mode": "per_scene" if per_scene else "single_text",
        "script_attempts": (script_info or {}).get("attempts"),
        "script_tightened": script_tightened,
        "script_fallback_reason": ((script_info or {}).get("error") if (script_info and not per_scene) else None),
        "timeline": None,
        "timeline_fallback_reason": anchored_fallback,   # 2026-10-23 (Patch J): why the anchor-driven timeline was not used (None = not tried)
    }



def build_final_audio_track(audio_path: str, video_duration_secs: int) -> str:
    """Builds the COMPLETE audio track: lead silence + narration + trailing
    silence, padded to exactly video_duration_secs — ready to overlay
    directly onto the video. Called once scene_count (and therefore real
    video_duration_secs) is known."""
    from pydub import AudioSegment
    narration_audio = AudioSegment.from_file(audio_path)
    lead_silence = AudioSegment.silent(duration=int(LEAD_SILENCE_SECS * 1000))
    track_so_far_ms = len(lead_silence) + len(narration_audio)
    target_ms = int(video_duration_secs * 1000)
    trail_ms = max(int(TRAIL_SILENCE_SECS * 1000), target_ms - track_so_far_ms)
    trail_silence = AudioSegment.silent(duration=trail_ms)
    full_track = lead_silence + narration_audio + trail_silence
    final_path = audio_path.replace(".mp3", "_full_track.mp3")
    full_track.export(final_path, format="mp3")
    return final_path



# ── Build scenes_config for the standard automated video ───────────────────
# Converts a selection into the exact format api_server.py's job pipeline
# expects. Uses a single continuous narration track (applied separately at
# assembly time, same mechanism as the existing narration-first workflow),
# so each scene's own "voiceover" is left empty rather than duplicating audio.
#
# ASSUMPTION FLAGGED: space_type mapping below (exterior/outdoor/living/
# kitchen -> "large", bedrooms/bathrooms -> "small") is a reasonable default,
# not independently re-verified against the full set of valid space_type
# values in this session — check against real video_generation.py behavior
# before trusting on a real generation run.

_CATEGORY_TO_SPACE_TYPE = {
    "exterior": "large", "outdoor": "large", "living": "large", "kitchen": "large",
    "bedrooms": "small", "bathrooms": "small",
}

# 2026-10-26: the table lives in camera_plan.CATEGORY_MOVEMENT (ONE source; the two outside categories are derived from camera_plan.ROOM_MOVEMENT).
# History: July 10 2026 the table used invented movement names that matched no real option of the UI, so the dropdown always showed its
# first option; every value in camera_plan is checked by test_camera_plan.py against the UI list and the Luma prompt tokens.
_CATEGORY_TO_POV_MOVEMENT = camera_plan.CATEGORY_MOVEMENT


def build_standard_video_scenes_config(selection: dict, captions: dict, clip_duration_secs: int = 5, remove_watermark: bool = True) -> list:
    """
    Returns a scenes_config list in PRIORITY_ORDER, ONE SCENE PER SELECTED
    PHOTO (not one scene per category — a category can have more than one
    selected photo when scene_count > 6, e.g. exterior getting 2 photos).
    Each scene: {caption, voiceover, space_type, pov_movement, duration,
    local_image_path, category}.

    BUG FIXED July 9 2026: this previously only ever took photos[0] per
    category, silently dropping any additional photos a category received
    from select_photos_for_scene_count() when scene_count > 6 — confirmed
    via a live test where 7 photos were selected but only 6 scenes were
    built, silently losing the second exterior photo.

    CHANGED July 10 2026: "remove_watermark" is pre-set to True on every
    scene — scraped photos almost certainly carry the source portal's
    watermark, and this reuses the SAME existing per-scene toggle manual
    uploads already have, rather than a separate eager removal pass during
    scraping (see download_selected_photos).

    2026-10-29: remove_watermark is the value every scene gets: True (the default) for a listing scraped from a portal, whose
    photos carry the portal's watermark; the partner API passes False, because the photos a partner sends are the agency's own
    originals and our removal only smears the area it paints over (job cc33f8af, the tree).
    """
    scenes = []
    for category, photo in standard_scene_slots(selection):
        scenes.append({
            "caption": _scene_caption(captions, category),
            "voiceover": "",  # continuous narration track applied separately, not per-scene
            "space_type": _CATEGORY_TO_SPACE_TYPE.get(category, "large"),
            "pov_movement": _CATEGORY_TO_POV_MOVEMENT.get(category, camera_plan.DEFAULT_MOVEMENT),
            "duration": clip_duration_secs,
            "local_image_path": photo.get("local_path"),
            "category": category,
            "remove_watermark": bool(remove_watermark),
            # 2026-12-02 (Michele): the selection saw a watermark / logo on this photo -> the main page warns when its removal is off
            "overlay_detected": bool(remove_watermark) and (photo.get("overlay_vision") == "marked" or photo.get("overlay") in ("portal", "agency")),   # Michele: link jobs only
        })
    return scenes


def standard_scene_slots(selection: dict) -> list:
    """2026-10-22 (Patch B): the ONE place that says which scene shows which category, in video order:
    (category, photo) per selected photo, walking PRIORITY_ORDER. Both build_standard_video_scenes_config()
    and the per-scene narration (generate_narration_and_derive_scenes) read it, so the sentence written for
    scene N is about the room scene N really shows."""
    slots = []
    for category in PRIORITY_ORDER:
        for photo in selection["selected"].get(category, []):
            slots.append((category, photo))
    # 2026-11-12 (Michele): when several outside photos are used (facade + garden, or two of the same kind) ONE opens the video and the
    # others close it, never all at the start. The first outside photo stays first; the rest go after the rooms.
    outside = [x for x in slots if x[0] in ("exterior", "outdoor")]
    if len(outside) >= 2:
        rooms = [x for x in slots if x[0] not in ("exterior", "outdoor")]
        slots = [outside[0]] + rooms + outside[1:]
    return slots


def selection_for_narration(selection: dict, scene_count: int) -> dict:
    """2026-12-04 (register block 170, review): the photos chosen first for 6 scenes, kept for a narration of scene_count scenes.
    With only 5 usable photos the 6-photo selection carries the note "Only 5 usable photo(s) ... needed 6"; the narration was written
    for those 5, so the note no longer applies and would fail the job. Same photos, same order; 6 scenes: unchanged."""
    if selection.get("total_selected") == scene_count and selection.get("scene_count_requested") != scene_count:
        return dict(selection, gaps=[], scene_count_requested=scene_count)
    return selection


def standard_scene_sequence(selection: dict) -> list:
    """Just the categories of standard_scene_slots(), e.g. ['exterior','living','kitchen','bedrooms','bathrooms','outdoor']."""
    return [category for category, _ in standard_scene_slots(selection)]


# ── Photo selection: priority order + gap detection ─────────────────────────

DISTINCT_VIEW_CHECK_PER_CATEGORY = 3     # candidates after the best one that are compared with it (cost bound)

DISTINCT_VIEW_QUESTION = ("These are two photos of the same listing. Do they show the SAME place from nearly the same spot and direction "
                          "(the same scene, only a few steps closer or farther, or a slightly different zoom)? Two different rooms, or the same area seen from a clearly different "
                          "side, angle or part of it are NOT the same view. Answer with one word: yes or no.")


def distinct_views_enabled() -> bool:
    return os.environ.get("PVS_DISTINCT_VIEWS", "1").strip().lower() not in ("0", "false", "no", "off")


def _same_view(cat: str, a: dict, b: dict):
    """True / False from one cheap vision answer on the two photos AS USED; None when a photo or the call failed (the order is then kept)."""
    imgs = []
    for p in (a, b):
        f = fetch_photo_bytes(p.get("url"), p.get("original_url"), timeout=15)
        if not f["ok"]:
            return None
        imgs.append(_image_b64_for_vision(f["content"]))
    word, ok = _vision_word_from_b64(imgs, DISTINCT_VIEW_QUESTION, label=f"{cat} same view", words=1, max_tokens=20)
    if not ok or word not in ("yes", "no"):
        return None
    return word == "yes"


def order_distinct_views(by_category: dict, check=None) -> dict:
    """Shared step (inside _categorize_and_rank_photos: standard AND premium selection, URL AND Relinx path). For every category with 2+ candidates the best
    one stays first; the next DISTINCT_VIEW_CHECK_PER_CATEGORY candidates are compared with it and those that show the SAME view (p["same_view_as_first"] = True)
    move BEHIND the ones that do not. Nothing is deleted: when every one is the same view the order stays and the report says so. A failed call keeps the order
    (None). Never raises. PVS_DISTINCT_VIEWS=0 switches it off."""
    if not distinct_views_enabled():
        return {"enabled": False}
    check = check or _same_view
    summary = {}
    for cat, plist in list(by_category.items()):
        if len(plist) < 2:
            continue
        head, same, asked = plist[0], [], 0
        for p in plist[1:1 + DISTINCT_VIEW_CHECK_PER_CATEGORY]:
            try:
                r = check(cat, head, p)
            except Exception as e:
                log.warning(f"[Scraper] Distinct-view check failed for {cat}: {e}")
                r = None
            p["same_view_as_first"] = r
            asked += 1
            if r is True:
                same.append(p)
        if same:
            keep = [p for p in plist if all(p is not x for x in same)]
            by_category[cat] = keep + same
        summary[cat] = {"checked": asked, "same_view": len(same)}
    return summary


def _categorize_and_rank_photos(photos: list, categories: list, skip_risky_rooms: bool = False) -> dict:
    """
    Shared setup step used by every photo-selection function: groups
    photos by category (deduplicating by URL as a hard safeguard against
    the same photo ever being selected twice), then ranks each
    category's candidates by real quality via rank_photos_by_quality().

    Extracted 2026-07-24 -- this exact categorize+rank logic was
    duplicated identically between select_photos_for_scene_count() and
    select_photos_for_scene_count_premium(); this is the one shared
    place it lives now.
    """
    by_category = {cat: [] for cat in categories}
    seen_urls = set()
    for p in photos:
        cat = p.get("category")
        url = p.get("url")
        # 2026-11-06: an identical picture is never a second candidate. 2026-12-02 (review, block 140): ANY excluded photo (duplicate, watermark/logo,
        # portrait, poor quality) is never a candidate: before, only duplicates were skipped here, so a photo listed as "watermark o logo" could still be chosen (job 0ad424d8)
        if cat in by_category and url not in seen_urls and flagged_exclusion(p) is None and not p.get("risk_excluded"):   # 2026-12-10: people out (risk)
            by_category[cat].append(p)
            seen_urls.add(url)

    # Rank each category's candidates by real quality (no people, key room
    # elements present, natural light, spacious framing) BEFORE selecting —
    # only categories with more than one candidate incur the extra vision
    # call, and rank_photos_by_quality() itself skips the work for len<=1.
    for cat in by_category:
        by_category[cat] = rank_photos_by_quality(cat, by_category[cat])

    # 2026-11-12: the room's defining feature must be visible in the photo AS USED (see filter_missing_feature_candidates)
    filter_missing_feature_candidates(by_category)

    # 2026-10-29: the technical-quality filter (blurred / pixelated; watermark and agency logo are only labelled) acts HERE, on the ranked pool, so a
    # bad photo is never selected and the next candidate takes its place
    filter_poor_quality_candidates(by_category)

    # 2026-12-10 (Michele, Tor di Quinto bathroom with a mirrored door): PROVISIONAL risk criteria: a photo with people out, risky photos behind safer ones,
    # a room with only excluded photos kept (phase 1, see filter_risky_candidates)
    filter_risky_candidates(by_category, skip_rooms=skip_risky_rooms)

    # 2026-11-12 (Michele, listing 105: first and last scene were the same garden shot from a few steps apart): a SECOND photo of a room must show a
    # different view than the first. The hash duplicate rule only catches the same picture re-encoded; this one asks the model (see order_distinct_views).
    order_distinct_views(by_category)

    # 2026-12-10: a photo the risk walk did not check can reach the head of a room through the view order: it is checked now
    risk_vet_head(by_category)

    return by_category


QUALITY_RANKING_PROMPT = """You are selecting the best photo(s) of a "{category}" for a real estate video. You'll see {n} candidate photos, labeled Photo 1 through Photo {n}.

Rank them from best to worst based on:
- NO people visible in the photo — this is a significant penalty, avoid photos with people
- NO cars or other vehicles visible in the shot — same penalty as people; prefer a clean, uncluttered view of the property itself
- Clearly shows the defining features of a {category} (e.g. a visible bed for a bedroom, sink/counter/appliances for a kitchen, toilet/shower/sink for a bathroom, a clear building facade for exterior)
- The defining feature must be DIRECTLY visible, never only as a reflection: a bedroom photo where the bed shows up just in a mirror does NOT show the bed. If the room is empty (no furniture), judge by the page description given with each photo and by what the room clearly is (windows, fittings, layout).
- Mirrors, mirrored wardrobes and large glass surfaces dominating the frame are a penalty: reflections make the AI video model drift and invent things. A photo with the same room and no big reflective surface is better.
- A clear, fixed point of interest FAR from the camera in the middle of the frame (a window with a view, the far end of the room, a balcony opening) is a plus: it gives the video camera a safe, natural place to move toward. A photo whose centre is a near object, a blank wall close up, or a door is weaker.
- Natural light present, well-lit rather than dark or harshly artificial
- Technical quality of the picture itself: sharp and clean is better. Clearly visible blur, pixelation, blocky JPEG compression, heavy noise, or a large semi-transparent watermark, text or logo across the main subject (a portal's stamp over the room or the building) are a significant penalty: the video model builds the whole clip from this one picture and cannot repair them. An ordinary phone photo with normal sharpness is fine, only clearly visible problems count.
- The room/space is shown fully and spaciously in frame, not a cramped or heavily cropped angle — a fuller, more complete view is better. This also matters practically: a fuller frame gives the AI video-generation model more real visual information to work with, which reduces the risk of it inventing or distorting details in an ambiguous or heavily-cropped area.

Compare the photos in at most 5 short sentences. Then finish with a final line that contains ONLY the JSON array of integers, the photo numbers ordered best to worst, e.g. [3, 1, 2].
"""


def _tag_rank(photos: list, status: str) -> list:
    """Records on each photo dict how it was ordered (shown later in selection_report)."""
    for i, p in enumerate(photos):
        p["rank_status"] = status
        p["rank_position"] = i + 1
    return photos


# 2026-11-12 (Michele, listing 105, scene 5): the photo that is JUDGED must be the photo that is USED. The video cuts every photo to the job's shape
# (photo_format.normalize_photo_to_format); a portrait bathroom became a band of bare wall that the whole-photo judge had ranked first. Every stage now gets the
# cut photo from fetch_photo_bytes (the one download function), so no stage has its own cut.
# The comparison runs on a stronger model: on that bathroom the default model put the wall photo first 3 times out of 3, Sonnet put the good landscape one first 3 of 3.
RANK_MODEL = os.environ.get("PVS_RANK_MODEL", "claude-sonnet-5-5")
# 2026-11-12: measured on listing 105 (6 runs): Sonnet writes its comparison BEFORE the list, 200 tokens cut it off 5 times of 6 (stop_reason max_tokens) and the
# ranking silently fell back to the original order. The prompt now asks for a short comparison and the list on the LAST line; the parser takes the LAST list.
RANK_MAX_TOKENS = 700


PHOTO_SHAPE = os.environ.get("PVS_PHOTO_SHAPE", "landscape")      # the video shape the selection judges the photos for (every partner / URL job today is landscape)


def _photo_as_used(content: bytes) -> bytes:
    """The bytes of a photo as the video will see it (the ONE cut, shared with api_server). Never raises: on any error the original bytes are used."""
    try:
        import photo_format
        return photo_format.normalize_photo_to_format(content, PHOTO_SHAPE)
    except Exception as e:
        log.warning(f"[Scraper] Could not cut the photo to the video shape ({e}), judging the whole photo")
        return content


# Michele 2026-11-12: a bedroom must show its bed, a kitchen its kitchen, a bathroom its fixtures. One yes/no question per category, asked on the photo AS USED.
ROOM_FEATURE_QUESTION = {
    "bathrooms": ("Is a sink, shower, bathtub, bidet or the toilet bowl ITSELF visible in this bathroom photo? A flush plate, tiles, a wall, a window or a mirror alone "
                  "do NOT count. Answer with ONE word: yes or no."),
    "bedrooms": ("Is a bed itself visible in this bedroom photo (not only its reflection in a mirror)? Answer with ONE word: yes or no."),
    "kitchen": ("Are kitchen units, a hob or cooker, or a kitchen sink with worktop clearly visible in this kitchen photo? Answer with ONE word: yes or no."),
}
ROOM_FEATURE_CHECK_PER_CATEGORY = 6     # every ranked candidate is asked (same pool size the quality comparison looks at)


def room_feature_check_enabled() -> bool:
    return os.environ.get("PVS_FEATURE_GATE", "1").strip().lower() not in ("0", "false", "no", "off")


def filter_missing_feature_candidates(by_category: dict, check=None) -> dict:
    """Runs after the ranking, before the technical-quality filter (inside _categorize_and_rank_photos, so the URL path and the Relinx path both get it).
    For bathrooms / bedrooms / kitchen: walks the ranked candidates, asks whether the defining feature is visible in the photo AS USED; a candidate answering
    "no" is tagged p["feature_visible"] = False and moved BEHIND the ones that pass (nothing is deleted: when no candidate passes the order stays and the
    report shows it). Every candidate in the pool is asked (no early stop), so the selection report holds the answer for each photo. A failed call keeps the photo (unknown). Never raises."""
    if not room_feature_check_enabled():
        return {"enabled": False}
    check = check or _room_feature_visible
    summary = {}
    for cat, question in ROOM_FEATURE_QUESTION.items():
        plist = by_category.get(cat) or []
        if len(plist) < 1:
            continue
        failed, asked, passed = [], 0, False
        for p in plist[:ROOM_FEATURE_CHECK_PER_CATEGORY]:
            try:
                ok = check(cat, p, question)
            except Exception as e:
                log.warning(f"[Scraper] Room feature check failed for {cat}: {e}")
                ok = None
            p["feature_visible"] = ok
            asked += 1
            if ok is False:
                failed.append(p)
            else:
                passed = True
        if failed:
            keep = [p for p in plist if all(p is not f for f in failed)]
            by_category[cat] = keep + failed
        summary[cat] = {"checked": asked, "failed": len(failed), "passed": passed}
    return summary


# ── 2026-12-10 (register 207-209, 221; Michele: "Salta scena rischiosa, va nella selezione iniziale"): PROVISIONAL risk criteria in the selection ──────
# One fixed checklist per candidate photo (the same text measured on 336 scenes / 61 jobs and on 130 candidate photos, exp_risk_features.py, which now imports
# it from here). PROVISIONAL: each rule is to be confirmed statistically by the learning loop as videos accumulate (memory: provisional-risk-criteria).
# EXCLUDE = the photo is not used; DEPRIORITIZE = each flag adds 1 to a risk score and the category's candidates are ordered by it, the ranking breaking ties.
# An interior room whose candidates are ALL excluded is skipped only if the video keeps at least RISK_MIN_ROOMS rooms; exteriors are never skipped.
RISK_FLAGS = ("view_out_window", "sky_visible", "mirror_or_glass", "people_or_pets", "street_or_vehicles", "water_plants_curtains",
         "far_background", "long_depth", "tight_space", "low_light", "busy_clutter", "strong_wide_angle", "empty_room", "complex_architecture",
         # 2026-12-09, PREV-1 round 7 scene 7 (bd033576, Michele: "dedurre criteri di scarto"): hazards seen on the photo that bred the bad clips
         "dark_opening_centre", "thin_object_near", "looking_up", "several_depth_layers",
         # 2026-12-10 (14d49346 bathroom, Michele: "lo specchio la vedo rischiosa"): the broad mirror_or_glass flag is on almost every bathroom
         "mirror_near_camera")

RISK_PROMPT = """This is the source photo of one scene of a real-estate video. An AI video model will turn it into a 5 second clip with the camera gliding slowly forward, and it tends to INVENT things that are not in the photo (new rooms, buildings, people) or to drift (rotate, go backward).
Describe the photo with this fixed checklist. Answer with JSON only, true/false for every flag, no extra keys except the three text fields:
{{"view_out_window": a window, glass door or balcony opening that shows the OUTSIDE takes a clear part of the frame,
 "sky_visible": sky is visible,
 "mirror_or_glass": a mirror, glass shower or other reflective surface shows reflections,
 "people_or_pets": a person or an animal is visible (also in a reflection),
 "street_or_vehicles": a street, road, car or other vehicle is visible,
 "water_plants_curtains": things that can sway or flow: water, trees, plants, curtains, flags,
 "far_background": an open scene with a distant background (skyline, street, landscape, far building),
 "long_depth": a deep room or corridor whose far end is far from the camera,
 "tight_space": the camera is very close to walls or furniture, little free floor in front,
 "low_light": dark or low light,
 "busy_clutter": many small objects or a very busy scene,
 "strong_wide_angle": visible perspective stretching or distortion typical of a wide-angle lens,
 "empty_room": an empty room without furniture,
 "complex_architecture": many balconies, arches, repeated windows or several building parts (typical of a facade),
 "dark_opening_centre": a dark opening (garage ramp, open door, dark passage, tunnel) sits in the lower or central part of the frame,
 "thin_object_near": a thin tall object close to the camera (lamp post, pole, railing, tree trunk, column) stands at the side or in front,
 "looking_up": the camera points clearly upward (converging vertical lines, much ceiling or sky, building seen from below),
 "several_depth_layers": three or more clearly separate depth layers (near object, middle wall or building, far background),
 "mirror_near_camera": a LARGE mirror, mirrored door or mirrored wardrobe is close to the camera or fills a large part of the frame (a small mirror far away above a sink does not count),
 "dominant_subject": "what dominates the frame, 5 words max",
 "camera_height": "eye" or "high" or "low",
 "model_might_invent": "one short sentence: what a video model might invent beyond the edges of the frame"}}"""



RISK_EXCLUDE_ALL = ("people_or_pets",)
RISK_DEPRIO_EXT = ("street_or_vehicles", "far_background", "several_depth_layers", "thin_object_near")
RISK_DEPRIO_INT = ("mirror_near_camera", "dark_opening_centre", "busy_clutter", "several_depth_layers")
RISK_EXTERIOR_CATS = ("exterior", "facade", "outdoor", "garden", "balcony", "terrace", "outdoor_early", "outdoor_late")
RISK_MIN_ROOMS = 3
RISK_CHECK_PER_CATEGORY = 6     # the same pool the ranking compares
RISK_CLEAN_TARGET = 2           # 2026-12-10 (Michele: "controlla solo le foto che rimangono"): the walk of a room stops at this many safe photos
RISK_HEAD_DEPTH = 2             # after order_distinct_views, the first photos of every room (what a room uses) are always checked; a deeper backfill pick is checked when taken
RISK_MODEL = os.environ.get("PVS_RISK_MODEL", "claude-sonnet-5-5")   # the model the checklist was measured with (exp_director.MODEL)


def risk_selection_enabled() -> bool:
    return os.environ.get("PVS_RISK_SELECTION", "1").strip().lower() not in ("0", "false", "no", "off")


def risk_clean(r: dict) -> dict:
    """Keeps the checklist only: every flag as a real bool (missing = False), the text fields as short strings."""
    out = {k: (r.get(k) is True or str(r.get(k)).lower() == "true") for k in RISK_FLAGS}
    out["dominant_subject"] = str(r.get("dominant_subject") or "")[:60]
    out["camera_height"] = str(r.get("camera_height") or "")[:10]
    out["model_might_invent"] = str(r.get("model_might_invent") or "")[:160]
    return out


def risk_of(feat, cat):
    """-> (excluded, score) for one candidate photo under the provisional rules; (False, None) when the photo was not described."""
    if not feat or feat.get("unavailable"):
        return (False, None)
    excl = any(feat.get(k) for k in RISK_EXCLUDE_ALL)
    flags = RISK_DEPRIO_EXT if cat in RISK_EXTERIOR_CATS else RISK_DEPRIO_INT
    return (excl, sum(1 for k in flags if feat.get(k)))


_RISK_CACHE = {}     # url -> checklist (the second selection of a job and the alternative-photo pool do not pay again)


def _risk_checklist(cat: str, photo: dict):
    """The checklist of one candidate photo AS USED (fetch_photo_bytes cuts it to the video shape), or None when the photo or the call failed."""
    key = photo.get("url")
    if key and key in _RISK_CACHE:
        return _RISK_CACHE[key]
    feat = _risk_checklist_uncached(photo)
    if key and feat:
        _RISK_CACHE[key] = feat
    return feat


def _risk_checklist_uncached(photo: dict):
    fetched = fetch_photo_bytes(photo.get("url"), photo.get("original_url"), timeout=15)
    if not fetched["ok"]:
        return None
    b64 = _image_b64_for_vision(fetched["content"], max_side=1568)     # the size the checklist was measured at (exp_director._b64)
    client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
    content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}}, {"type": "text", "text": RISK_PROMPT}]
    for _ in range(2):      # one more try when the answer is not valid JSON
        r = _track_claude(client.messages.create(model=RISK_MODEL, max_tokens=1000, messages=[{"role": "user", "content": content}]), RISK_MODEL)
        text = "".join(b.text for b in r.content if getattr(b, "type", None) == "text")
        m = re.search(r"\{.*\}", text, re.S)
        try:
            return risk_clean(json.loads(m.group(0)))
        except Exception:      # no JSON object, or not valid: one more try
            continue
    return None


def filter_risky_candidates(by_category: dict, describe=None, skip_rooms: bool = False) -> dict:
    """PROVISIONAL risk criteria of the SELECTION (inside _categorize_and_rank_photos: standard AND premium, URL AND Relinx path), after the room-feature
    and quality filters, before order_distinct_views. Each candidate of the ranked pool (first RISK_CHECK_PER_CATEGORY) gets the checklist (p["risk"]).
    A photo with an EXCLUDE flag leaves the pool (p["risk_excluded"] = True). The pool is then ordered by (room feature missing, risk score), the ranking
    breaking ties, so a photo moves only when a SAFER one exists. A category whose candidates are ALL excluded (phase 2, Michele 2026-12-10: "3 ambienti
    compresi esterni"): with skip_rooms (the standard selection, which runs BEFORE the narration) an interior room is skipped - emptied, its photos stay
    risk_excluded so the room order of the narration (derive_available_category_order) and a later selection leave it out too - when at least
    RISK_MIN_ROOMS categories (exteriors included) keep a photo; otherwise, and always for an exterior or without skip_rooms, the room keeps its photos
    (risk_excluded cleared, risk_kept = True) and the summary lists it (kept_risky). A failed description keeps the photo with score 0. The checklist of a photo is asked once per process (_RISK_CACHE:
    the selection can run twice for one job). Never raises."""
    if not risk_selection_enabled():
        return {"enabled": False}
    describe = describe or _risk_checklist
    try:
        # 2026-12-10 (Michele: "le domande aggiuntive sulle foto che rimangono"): each room is walked in ranked order and the walk stops at
        # RISK_CLEAN_TARGET safe photos (not excluded, score 0, room feature not missing); the rest stays unchecked (p["risk_unchecked"]) and goes
        # behind the checked ones. risk_vet_head checks any unchecked photo that still reaches the head of a room later. Rooms run in parallel.
        def walk(cat_plist):
            cat, plist = cat_plist
            done, clean = [], 0
            for p in plist[:RISK_CHECK_PER_CATEGORY]:
                feat = _describe_risk(describe, cat, p)
                done.append((cat, p, feat))
                if feat and not p.get("risk_excluded") and not p.get("risk_score") and p.get("feature_visible") is not False:
                    clean += 1
                    if clean >= RISK_CLEAN_TARGET:
                        break
            return done
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=CLASSIFY_WORKERS) as ex:
            walked = [x for part in ex.map(walk, list(by_category.items())) for x in part]
        items = [(c, p) for c, p, _f in walked]
        results = [f for _c, _p, f in walked]
        checked = {id(p) for _c, p in items}
        for plist in by_category.values():
            for p in plist:
                p["risk_unchecked"] = id(p) not in checked
        summary = {"enabled": True, "described": sum(1 for r in results if r), "failed": sum(1 for r in results if not r),
                   "excluded": sum(1 for _c, p in items if p.get("risk_excluded")),
                   "unchecked": sum(1 for pl in by_category.values() for p in pl if p.get("risk_unchecked")),
                   "rooms_skipped": [], "kept_risky": [], "moved": []}
        # Premium and the alternative-photo pool pass skip_rooms=False: the premium narration is written BEFORE its selection, and one room alone has no
        # "3 rooms" to keep (Opus review of block 221).
        all_excluded = [c for c, pl in by_category.items() if pl and all(p.get("risk_excluded") for p in pl)]
        with_photos = [c for c, pl in by_category.items() if pl]
        can_skip = [c for c in all_excluded if c not in RISK_EXTERIOR_CATS]
        # Opus review of block 223: count only photos KNOWN usable (checked, not excluded); an unchecked photo may still have people. When short, the
        # unchecked photos of the kept rooms (within the ranking pool) are checked first; if still short, nothing is skipped (today's behaviour).
        def usable_left():
            return sum(1 for c in with_photos if c not in can_skip for p in by_category[c] if not p.get("risk_excluded") and not p.get("risk_unchecked"))
        if skip_rooms and can_skip and usable_left() < STANDARD_SCENES:
            for c in with_photos:
                if c in can_skip:
                    continue
                for p in by_category[c][:RISK_CHECK_PER_CATEGORY]:
                    if usable_left() >= STANDARD_SCENES:
                        break
                    if p.get("risk_unchecked"):
                        f = _describe_risk(describe, c, p)
                        items.append((c, p)); results.append(f)
            summary["described"] = sum(1 for r in results if r)
            summary["failed"] = sum(1 for r in results if not r)
            summary["excluded"] = sum(1 for _c, p in items if p.get("risk_excluded"))
            summary["unchecked"] = sum(1 for pl in by_category.values() for p in pl if p.get("risk_unchecked"))
        left_photos = usable_left()
        # Opus review of block 222: also the PHOTOS left must still fill a full standard video, or the narration asks for more scenes than there are
        # photos and the job fails (Relinx: insufficient_photos) where today it is made with the risky room
        skip = can_skip if skip_rooms and len(with_photos) - len(can_skip) >= RISK_MIN_ROOMS and left_photos >= STANDARD_SCENES else []
        for cat, plist in by_category.items():
            if not plist:
                continue
            first = plist[0]
            if cat in skip:
                by_category[cat] = []
                summary["rooms_skipped"].append(cat)
                continue
            keep = [p for p in plist if not p.get("risk_excluded")]
            if not keep:     # nothing safe and the room stays: its photos are usable again (also for the room order and a later selection)
                keep = list(plist)
                for p in keep:
                    p["risk_excluded"], p["risk_kept"] = False, True
                summary["kept_risky"].append(cat)
            order = {id(p): i for i, p in enumerate(keep)}
            # checked safe photos first, then unchecked ones (probably safe), then checked risky ones (Opus review of block 223: a 3rd photo should not be the cluttered one)
            keep.sort(key=lambda p: (p.get("feature_visible") is False, (p.get("risk_score") or 0) > 0, bool(p.get("risk_unchecked")), p.get("risk_score") or 0, order[id(p)]))
            by_category[cat] = keep      # an excluded photo is not kept as a later candidate (it could be picked as a second photo of the room)
            if by_category[cat] and by_category[cat][0] is not first:
                summary["moved"].append(cat)
        log.info(f"[Scraper] Risk criteria (selection, provisional): {summary}")
        return summary
    except Exception as e:
        log.warning(f"[Scraper] Risk criteria failed as a whole (selection unchanged): {e}")
        for plist in by_category.values():       # a half-done pass must not leave a room in the pool that the narration's room order drops
            for p in plist:
                p["risk_excluded"] = False
        return {"enabled": True, "error": str(e)[:160]}


def _describe_risk(describe, cat: str, p: dict):
    """Checklist of one photo -> sets p["risk"], p["risk_score"], p["risk_excluded"], p["risk_unchecked"] = False; returns the checklist (None = failed,
    the photo is kept with score None). The one place that turns a checklist into the photo's risk fields (walk and risk_vet_head)."""
    try:
        feat = describe(cat, p)
    except Exception as e:
        log.warning(f"[Scraper] Risk checklist failed for {cat}: {e}")
        feat = None
    excl, score = risk_of(feat, cat)
    p["risk"] = {k: True for k in RISK_FLAGS if feat and feat.get(k)} if feat else None
    p["risk_score"] = score
    p["risk_excluded"] = bool(excl)
    p["risk_unchecked"] = False
    return feat


def risk_vet_head(by_category: dict, describe=None, depth: int = RISK_HEAD_DEPTH) -> dict:
    """After order_distinct_views (which can move a later photo up to second place): every photo in the first `depth` places of a room that the walk of
    filter_risky_candidates left unchecked is checked now (cached per photo); one with people leaves the room and the next one moves up. Photos deeper
    than `depth` stay unchecked, as photos beyond RISK_CHECK_PER_CATEGORY always were. Never raises."""
    if not risk_selection_enabled():
        return {"enabled": False}
    describe = describe or _risk_checklist
    summary = {"checked": 0, "excluded": 0}
    try:
        for cat, plist in by_category.items():
            i = 0
            while i < min(depth, len(plist)):
                p = plist[i]
                if p.get("risk_unchecked"):
                    _describe_risk(describe, cat, p)
                    summary["checked"] += 1
                    if p.get("risk_excluded"):
                        if not any(not x.get("risk_excluded") for x in plist if x is not p):
                            p["risk_excluded"], p["risk_kept"] = False, True     # the room's last usable photo stays, as in filter_risky_candidates
                        else:
                            plist.pop(i)
                            summary["excluded"] += 1
                            continue
                i += 1
        if summary["checked"]:
            log.info(f"[Scraper] Risk check of the room heads after the view order: {summary}")
        return summary
    except Exception as e:
        log.warning(f"[Scraper] Risk check of the room heads failed: {e}")
        return {"error": str(e)[:160]}


def _room_feature_visible(cat: str, photo: dict, question: str):
    """True / False from one cheap vision answer on the photo as used (fetch_photo_bytes already cuts it); None when the photo or the call failed (the photo is kept)."""
    fetched = fetch_photo_bytes(photo.get("url"), photo.get("original_url"), timeout=15)
    if not fetched["ok"]:
        return None
    b64 = _image_b64_for_vision(fetched["content"])
    word, ok = _vision_word_from_b64([b64], question, label=f"{cat} feature", words=1, max_tokens=20)
    if not ok or word not in ("yes", "no"):
        return None
    return word == "yes"


def rank_photos_by_quality(category: str, candidates: list, max_to_compare: int = 6) -> list:
    """
    Ranks candidate photos for a category by real visual quality, per the
    agreed criteria above — replaces the previous behavior of just taking
    whichever photo was listed first with no quality judgment at all.

    Caps the comparison pool at max_to_compare (default 6) to bound cost
    and time — for categories with many candidates (e.g. 24 outdoor
    photos on a large villa), only the first max_to_compare are actually
    compared. This is a deliberate cost/quality tradeoff, not exhaustive
    optimization across every candidate.

    Returns the candidates list REORDERED best-first. Falls back to the
    original, unranked order if the vision call fails for any reason —
    this is a quality improvement, not something that should block
    selection if it errors.
    """
    if len(candidates) <= 1:
        return _tag_rank(candidates, "single_candidate")

    pool = candidates[:max_to_compare]
    remainder = candidates[max_to_compare:]

    try:
        import base64
        client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        content = [{"type": "text", "text": QUALITY_RANKING_PROMPT.format(category=category, n=len(pool))}]
        for i, photo in enumerate(pool):
            fetched = fetch_photo_bytes(photo["url"], photo.get("original_url"), timeout=15)
            if not fetched["ok"]:
                raise RuntimeError(fetched["error"])
            b64 = base64.b64encode(fetched["content"]).decode("utf-8")   # already the photo as the VIDEO will use it (see fetch_photo_bytes)
            lab = str(photo.get("label_it") or "").strip()[:80]
            content.append({"type": "text", "text": f"Photo {i + 1}:" + (f" (page description: {lab})" if lab else "")})
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}})

        response = _track_claude(client.messages.create(model=RANK_MODEL, max_tokens=RANK_MAX_TOKENS,
                                             messages=[{"role": "user", "content": content}]), RANK_MODEL)
        raw = "".join(b.text for b in response.content if getattr(b, "type", None) == "text").strip()
        lists = re.findall(r"\[\s*\d+(?:\s*,\s*\d+)*\s*\]", raw)
        if not lists:
            why = "cut off at the token limit" if getattr(response, "stop_reason", None) == "max_tokens" else "no list in the reply"
            log.warning(f"[Scraper] Quality ranking for {category}: {why}: {raw[:200]!r}")
            return _tag_rank(candidates, "fallback_original_order: unparseable model reply (" + why + ")")
        order = json.loads(lists[-1])
        ranked = [pool[i - 1] for i in order if 1 <= i <= len(pool)]
        ranked_ids = {id(p) for p in ranked}
        for p in pool:
            if id(p) not in ranked_ids:
                ranked.append(p)  # safety: include anything the model's ranking missed
        result = ranked + remainder
        for i, p in enumerate(result):
            p["rank_status"] = "ranked" if i < len(ranked) else "not_compared"
            p["rank_position"] = i + 1
        return result
    except Exception as e:
        log.warning(f"[Scraper] Quality ranking failed for {category}, using original order: {e}")
        return _tag_rank(candidates, "fallback_original_order: " + str(e)[:160])


def select_photos_for_scene_count(photos: list, scene_count: int) -> dict:
    """
    Selects exactly scene_count photos across PRIORITY_ORDER categories —
    this is what answers the "how many photos per category" question that
    was previously just a fixed placeholder: the answer is now derived
    from how much the property's real narration actually needs to say.

    FLEXIBLE CATEGORY HANDLING: if a category has zero candidates, its slot
    is backfilled from OTHER categories that have surplus photos rather
    than left as a gap. A real, reported gap only happens if there simply
    aren't enough USABLE photos across ALL categories combined.

    BUG FIXED July 10 2026 — when scene_count < 6, this previously took
    PRIORITY_ORDER[:scene_count] (the first N categories BY LIST POSITION),
    which meant "outdoor" (last in the list) was silently excluded EVERY
    time scene_count came in under 6 — regardless of how many good photos
    it had. Confirmed via real testing: outdoor had 20+ strong candidates
    and still got dropped entirely. Now drops whichever category has the
    FEWEST available photos first, using list position only as a tiebreak
    — availability decides what gets cut, not raw position in the list.

    Also deduplicates candidates by URL before selection, as a hard
    safeguard against the same photo ever being selected twice (confirmed
    via testing that this happened at least once — deduplicating at the
    source removes any possibility of it, regardless of exact cause).

    Returns the same {"selected": {...}, "gaps": [...]} shape as before,
    plus "scene_count_requested" for confirmation.
    """
    by_category = _categorize_and_rank_photos(photos, PRIORITY_ORDER, skip_risky_rooms=True)   # 2026-12-10: runs before the narration (Patch B)

    if scene_count >= len(PRIORITY_ORDER):
        base_categories = list(PRIORITY_ORDER)
    else:
        # Drop (len(PRIORITY_ORDER) - scene_count) categories — whichever
        # have the FEWEST available photos, using later list position only
        # as a tiebreak when counts are equal. This is what stops a
        # photo-rich category (e.g. outdoor) from being dropped just
        # because of where it sits in the priority list.
        num_to_drop = len(PRIORITY_ORDER) - scene_count
        drop_order = sorted(PRIORITY_ORDER, key=lambda cat: (len(by_category[cat]), -PRIORITY_ORDER.index(cat)))
        dropped = set(drop_order[:num_to_drop])
        base_categories = [cat for cat in PRIORITY_ORDER if cat not in dropped]

    selected = {cat: [] for cat in PRIORITY_ORDER}
    remaining = scene_count

    # Pass 1: one photo per base category, wherever available
    for cat in base_categories:
        if by_category[cat]:
            selected[cat].append(by_category[cat][0])
            remaining -= 1

    # Pass 2: backfill remaining slots (missing categories' slots, AND any
    # extra slots when scene_count > 6) from whichever categories have
    # surplus, in priority order — this is the actual "double up" behavior.
    # 2026-11-12 (Michele): without a facade photo, extra outdoor photos fill the slot BEFORE a room is shown twice
    fill_order = (["outdoor"] + [c for c in PRIORITY_ORDER if c != "outdoor"]) if not by_category["exterior"] else list(PRIORITY_ORDER)
    while remaining > 0:
        progress = False
        for cat in fill_order:
            if remaining <= 0:
                break
            already = len(selected[cat])
            available = by_category[cat]
            if len(available) > already and available[already].get("risk_unchecked"):
                risk_vet_head({cat: available}, depth=already + 1)    # 2026-12-10: a deeper photo is checked when the backfill takes it
            if len(available) > already:
                selected[cat].append(available[already])
                remaining -= 1
                progress = True
        if not progress:
            break  # truly no more photos available anywhere

    total_selected = sum(len(v) for v in selected.values())
    gaps = []
    if total_selected < scene_count:
        gaps.append(f"Only {total_selected} usable photo(s) found across all categories combined, "
                    f"needed {scene_count} — this listing may need manual photo upload." + _quality_gap_note(photos))

    return {
        "selected": {cat: photos_list for cat, photos_list in selected.items() if photos_list},
        "gaps": gaps,
        "total_selected": total_selected,
        "scene_count_requested": scene_count,
    }


def select_photos_for_scene_count_premium(photos: list, scene_count: int) -> dict:
    """
    2026-07-24 (backlog item 35): premium ~1-minute template selection.

    Explicit product decisions this implements:
    - Sequence includes a taxonomy of "main" + expanded instances per room
      type (e.g. multiple bedrooms/bathrooms/outdoor spaces), not just one
      photo per category -- built by reusing rank_photos_by_quality()'s
      existing best-first ordering: the first selected photo in a
      category is implicitly "main", any additional ones are "small"/
      "small_2" etc (no new quality mechanism needed -- that ranking
      already combines visual quality with content representativeness,
      e.g. "clearly shows a visible bed for a bedroom").
    - Outdoor appears both early (right after the facade) and again at
      the closing, via the two pseudo-category keys defined in
      PREMIUM_PRIORITY_ORDER.
    - Three-tier fallback when a category is sparse, in this exact
      order: (1) expand instances in OTHER large-room/outdoor categories
      that do have surplus, (2) add categories not in the base template
      (laundry/office/garage) if the listing has them, (3) last resort --
      reuse additional photos of the SAME room/space, same as the
      standard format's existing backfill.
    """
    real_categories = ["exterior", "outdoor", "living", "kitchen", "bedrooms", "bathrooms"] + _PREMIUM_EXTRA_CATEGORIES
    by_category = _categorize_and_rank_photos(photos, real_categories)

    # Split outdoor's ranked list into two pseudo-categories up front --
    # the best-ranked photo goes early (right after the facade), the
    # second-best (if it exists) is reserved for the closing.
    outdoor_ranked = by_category.pop("outdoor")
    by_category["outdoor_early"] = outdoor_ranked[:1]
    by_category["outdoor_late"] = outdoor_ranked[1:2]
    _outdoor_overflow = outdoor_ranked[2:]  # any additional outdoor photos beyond the two reserved slots

    selected = {cat: [] for cat in PREMIUM_PRIORITY_ORDER}
    remaining = scene_count

    # Pass 1: one slot each for the six core categories (outdoor's two
    # slots both count as "core" here, not fallback expansion).
    for cat in ["exterior", "outdoor_early", "living", "kitchen", "bedrooms", "bathrooms", "outdoor_late"]:
        if by_category.get(cat) and remaining > 0:
            selected[cat].append(by_category[cat][0])
            remaining -= 1

    # Pass 2 (Tier 1 -- expand instances, prioritizing large rooms/outdoor).
    # Includes the outdoor overflow pool so a photo-rich outdoor category
    # can still contribute a 3rd/4th shot here, not just its two reserved
    # early/late slots.
    _expand_pool = dict(by_category)
    _expand_pool["outdoor_early"] = by_category["outdoor_early"] + _outdoor_overflow
    while remaining > 0:
        progress = False
        for cat in _PREMIUM_EXPAND_PRIORITY:
            if remaining <= 0:
                break
            already = len(selected[cat])
            available = _expand_pool.get(cat, [])
            if len(available) > already and available[already].get("risk_unchecked"):
                risk_vet_head({cat: available}, depth=already + 1)    # 2026-12-10: a deeper photo is checked when taken
            if len(available) > already:
                selected[cat].append(available[already])
                remaining -= 1
                progress = True
        if not progress:
            break

    # Pass 3 (Tier 2 -- add categories not in the base template, only if
    # the listing actually has photos there).
    for cat in _PREMIUM_EXTRA_CATEGORIES:
        if remaining <= 0:
            break
        if by_category.get(cat):
            selected[cat].append(by_category[cat][0])
            remaining -= 1

    # Pass 4 (Tier 3 -- last resort: reuse any remaining surplus photo,
    # anywhere, same room shown from a different angle).
    while remaining > 0:
        progress = False
        for cat in PREMIUM_PRIORITY_ORDER:
            if remaining <= 0:
                break
            already = len(selected[cat])
            available = _expand_pool.get(cat, by_category.get(cat, []))
            if len(available) > already and available[already].get("risk_unchecked"):
                risk_vet_head({cat: available}, depth=already + 1)    # 2026-12-10: a deeper photo is checked when taken
            if len(available) > already:
                selected[cat].append(available[already])
                remaining -= 1
                progress = True
        if not progress:
            break  # truly no more photos available anywhere

    total_selected = sum(len(v) for v in selected.values())
    gaps = []
    if total_selected < scene_count:
        gaps.append(f"Only {total_selected} usable premium photo(s) found across all categories combined, "
                    f"needed {scene_count} -- this listing may not have enough photos for the premium template." + _quality_gap_note(photos))

    return {
        "selected": {cat: v for cat, v in selected.items() if v},
        "gaps": gaps,
        "total_selected": total_selected,
        "scene_count_requested": scene_count,
    }


def build_premium_video_scenes_config(selection: dict, captions: dict, clip_duration_secs: int = 5, remove_watermark: bool = True) -> list:
    """
    Premium counterpart to build_standard_video_scenes_config() -- same
    "one scene per selected photo" pattern, but iterates
    PREMIUM_PRIORITY_ORDER (which includes the outdoor_early/outdoor_late
    split) instead of PRIORITY_ORDER, mapping both back to the real
    "outdoor" category for caption/space_type/pov_movement lookups, since
    captions and the category-lookup tables are keyed by real category
    names, not the pseudo-split ones.
    """
    scenes = []
    for pseudo_category in PREMIUM_PRIORITY_ORDER:
        real_category = "outdoor" if pseudo_category in ("outdoor_early", "outdoor_late") else pseudo_category
        photos = selection["selected"].get(pseudo_category, [])
        for photo in photos:
            scenes.append({
                "caption": _scene_caption(captions, real_category),
                "voiceover": "",  # continuous narration track applied separately, not per-scene
                "space_type": _CATEGORY_TO_SPACE_TYPE.get(real_category, "large"),
                "pov_movement": _CATEGORY_TO_POV_MOVEMENT.get(real_category, camera_plan.DEFAULT_MOVEMENT),
                "duration": clip_duration_secs,
                "local_image_path": photo.get("local_path"),
                "category": real_category,
                "remove_watermark": bool(remove_watermark),
                "overlay_detected": bool(remove_watermark) and (photo.get("overlay_vision") == "marked" or photo.get("overlay") in ("portal", "agency")),   # as the standard builder
            })
    return scenes


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python3 listing_scraper.py <listing_url>")
        sys.exit(1)

    result = extract_listing(sys.argv[1])
    if not result["ok"]:
        print(json.dumps(result, indent=2, ensure_ascii=False))
        sys.exit(1)

    print(f"--- Extraction: {len(result['photos'])} photos found ---")
    by_cat = {}
    upgraded_count = 0
    for p in result["photos"]:
        by_cat.setdefault(p["category"], 0)
        by_cat[p["category"]] += 1
        if p.get("resolution_upgraded"):
            upgraded_count += 1
    for cat, count in by_cat.items():
        print(f"  {cat}: {count}")
    print(f"  Resolution upgrade: {upgraded_count}/{len(result['photos'])} photos got a higher-res URL")

    print("\n--- Resolving uncategorized photos via vision QC fallback ---")
    result["photos"] = resolve_uncategorized_photos(result["photos"])
    by_cat = {}
    for p in result["photos"]:
        by_cat.setdefault(p["category"], 0)
        by_cat[p["category"]] += 1
    for cat, count in by_cat.items():
        print(f"  {cat}: {count}")

    print(f"\nDescription: {result['description'][:100]}...")
    print(f"Price: {result['price']}")
    print(f"Address: {result['address']}")

    # NEW ORDER: narration is generated and measured FIRST — scene count
    # (and therefore how many photos to select) is DERIVED from the real
    # measured narration length, not decided upfront.
    print("\n--- Generating natural narration and measuring real TTS duration ---")
    narration = generate_narration_and_derive_scenes(result["description"], result["address"], result["price"])
    if not narration["ok"]:
        print(f"NARRATION GENERATION FAILED: {narration['error']}")
        sys.exit(1)

    print(f"\nNarration ({narration['tts_calls_used']} TTS call(s) used, "
          f"speech duration: {narration['speech_duration_secs']:.1f}s"
          f"{', TRIMMED via fade-out safety net' if narration['was_trimmed'] else ''}):\n")
    print(narration["narration_text"])
    print(f"\n--> Derived scene count: {narration['scene_count']} scenes x {SCENE_CLIP_SECS}s "
          f"= {narration['video_duration_secs']}s video")

    print(f"\n--- Selecting {narration['scene_count']} photos across categories (priority order) ---")
    selection = select_photos_for_scene_count(result["photos"], narration["scene_count"])
    for cat, photos in selection["selected"].items():
        print(f"  {cat}: {len(photos)} selected")
    if selection["gaps"]:
        print("\n  GAPS DETECTED — manual upload needed for:")
        for gap in selection["gaps"]:
            print(f"    {gap}")
    else:
        print("\n  No gaps — all categories satisfied.")

    print("\n--- Downloading selected photos + removing watermarks (default ON for scraped photos) ---")
    import test_runs   # block 236: the self-test writes into its own run folder with a card
    _run = test_runs.start("scraper_selftest", scratch=BASE_DIR / "jobs" / "_test_scratch")
    test_scratch_dir = _run / "photos"
    selection = download_selected_photos(selection, test_scratch_dir)
    for cat, photos in selection["selected"].items():
        for p in photos:
            print(f"  {cat}: {p.get('local_path')} (watermark removal deferred to generation-time toggle)")
    if selection["download_failures"]:
        print("\n  DOWNLOAD FAILURES:")
        for f in selection["download_failures"]:
            print(f"    {f['category']}: {f['error']}")

    print("\n--- Generating on-screen captions for selected categories ---")
    selected_categories = [cat for cat, photos in selection["selected"].items() if photos]
    if selected_categories:
        captions = generate_captions_for_categories(result["description"], selected_categories)
    else:
        captions = {}
        print("\n--- Skipping caption generation - no photos selected ---")
    for cat, caption in captions.items():
        print(f"  {cat}: {caption}")

    print("\n--- Building final audio track (lead silence + narration + trailing silence) ---")
    final_audio_path = build_final_audio_track(narration["audio_path"], narration["video_duration_secs"])
    print(f"Full audio track, exactly {narration['video_duration_secs']}s total: {final_audio_path}")
    print("Listen to this one — it's the exact track that would overlay onto the video.")

    scenes_config = build_standard_video_scenes_config(selection, captions, clip_duration_secs=SCENE_CLIP_SECS)
    print(f"\n--- scenes_config ready for job creation ({len(scenes_config)} scenes) ---")
    for s in scenes_config:
        print(f"  {s['category']}: {s['duration']}s, space_type={s['space_type']}, image={s['local_image_path']}")

    # ── Copy artifacts to STABLE, predictable filenames for browser viewing ──
    # Every run overwrites the same fixed names in jobs/_test_scratch/ (the
    # project's existing test-isolation directory), rather than leaving
    # random-named /tmp files that need fragile glob-matching in a separate
    # shell command to find. Always accessible at:
    #   http://<server>:8000/test-scratch/test_narration.mp3
    #   http://<server>:8000/test-scratch/test_<category>_<NN>.jpg
    import shutil as _shutil
    scratch_root = _run

    if final_audio_path and os.path.exists(final_audio_path):
        dest_audio = scratch_root / "test_narration.mp3"
        _shutil.copy2(final_audio_path, dest_audio)
        print(f"\nCopied narration to stable path: {dest_audio}")

    for s in scenes_config:
        src = s.get("local_image_path")
        if src and os.path.exists(src):
            dest = scratch_root / f"test_{Path(src).name}"
            _shutil.copy2(src, dest)

    print(f"\n--- Browser-viewable URLs (server must be running) ---")
    print(f"  Narration: {test_runs.public(_run, 'test_narration.mp3')}")
    for s in scenes_config:
        src = s.get("local_image_path")
        if src:
            print(f"  {s['category']}: {test_runs.public(_run, 'test_' + Path(src).name)}")

