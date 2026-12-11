"""
scene_script.py
---------------
Per-scene narration script for the STANDARD URL/Relinx video (Patch B, 2026-10-22).

Decision (Michele, 2026-10-22): the standard video is 6 scenes x 5 s. Instead of one free text that is only
re-timed, Claude writes ONE short sentence per scene, in scene order, knowing which room each scene shows:

  1  opening      agency + sale/rent + property type + zone           (about 12-13 words)
  2  general      general facts of the property (size, levels, state) (about 12-13 words; NOT a room description)
  3-5 rooms       one sentence about the room shown, a detail only if the listing text says it
  6  closing      last scene + invitation to contact the agency by name

The voice stays ONE continuous track: the sentences are joined and go through the same shared narration code
(narration.synthesize_sentences / assemble_narration / plan_sentence_sync) as before, which starts each
sentence on its scene cut. The price and floor references are never spoken.

This module is pure (no network, no audio): prompt building, parsing and the FACT CHECK. Every number and
every risky feature word in a sentence must appear in the listing text, otherwise the sentence is rejected
(see validate()). It is a heuristic safety net, not a proof: a person still listens to the first real jobs.
"""
import json
import os
import re

SCENES = 6
MAX_WORDS = 14            # hard ceiling for scenes 1-5 (about 5 s of speech); the target is 12-13
MAX_WORDS_LAST = 17       # scene 6 may run into the trailing blank (narration.MAX_OVERFLOW_SECS absorbs up to 2 s)
MIN_WORDS = 4
SOFT_WORDS = 2            # 2026-10-22: words are only a proxy for seconds (live test: the model wrote 15-16 words
                          # twice and the whole script was discarded). Up to this many words over the ceiling are
                          # accepted here; the REAL check is the measured audio (spill_problems + one tighten pass).
SPILL_TOLERANCE_SECS = 0.8   # a sentence that ends more than this after its scene ends gets shortened
WORDS_PER_SEC = 2.4

SENTENCE_ROLES = ["opening", "general", "room", "room", "room", "closing"]

_NUMBER_WORDS = {
    "due": 2, "tre": 3, "quattro": 4, "cinque": 5, "sei": 6, "sette": 7, "otto": 8, "nove": 9, "dieci": 10,
    "undici": 11, "dodici": 12, "venti": 20, "trenta": 30, "quaranta": 40, "cinquanta": 50,
    "cento": 100, "mille": 1000,
}

# A feature word in a sentence is only allowed when the same stem is in the listing text.
_FEATURE_STEMS = [
    "piscin", "giardin", "terrazz", "balcon", "box", "garage", "camin", "ascensor", "cantin", "tavern",
    "mansard", "domotic", "condizionat", "riscaldament", "vista", "mare", "lago", "parco", "portier",
    "idromassagg", "jacuzzi", "sauna", "palestr", "cancell", "allarm", "videosorveglian", "fotovoltaic",
    "parquet", "marmo", "travertin", "soppalc", "lavander", "dependance", "anness", "uliv", "pergol",
    "portic", "veranda", "doppi servizi", "arredat", "ristrutturat", "nuov",
]

# Promotional adjectives: only allowed when the listing text itself uses the same stem.
_PROMO_STEMS = [
    "prestigios", "esclusiv", "meraviglios", "splendid", "lussuos", "incantevol", "mozzafiato", "unic",
    "straordinari", "eccezional", "elegant", "raffinat", "pregiat", "magnific", "favolos", "sontuos",
    # 2026-10-28: words about the STATE or QUALITY of the property (a draft said completamente rifiniti for a flat to be renovated)
    "rifinit", "perfett", "impeccabil", "ottim", "eccellent",
    # 2026-11-10: deductions about use or consequence (permette di pranzare in casa, ventilazione naturale): allowed only if the listing uses the same stem
    "permett", "consent", "ideal", "ventilaz", "pensat",
]

# A floor is tied to a ROOM only when the listing text says so (Michele 2026-11-03); otherwise never: a photo's floor is not known (rule from the Patch B spec of 2026-10-22). 2026-11-03: Michele does not remember
# banning floors, so the floor of the WHOLE property ("appartamento al piano terra", a fact of the listing) is allowed in a sentence that names no room.
_FLOOR_RE = re.compile(
    r"\b(piano terra|primo piano|secondo piano|terzo piano|ultimo piano|piano rialzato|piano superiore|"
    r"piano inferiore|piano interrato|seminterrato|interrato|al piano|del piano|sul piano)\b", re.I)


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower()).strip()


def _number_tokens(text: str) -> set:
    """'650', '1.680.000', '2,5' -> {'650', '1680000', '25'} (separators removed on both sides of the comparison)."""
    out = set()
    for m in re.findall(r"\d+(?:[.,]\d+)*", text or ""):
        out.add(re.sub(r"[.,]", "", m))
    return out


def _price_tokens(description: str, lang="it") -> set:
    """Numbers the listing itself ties to money ('1.680.000 euro', '€ 1.200', '850 € al mese'). The Relinx workflow does
    not pass the price separately, so the listing text is the only place to learn which numbers are prices."""
    out = set()
    rx = _rules(lang)["price_re"] or re.compile(r"(?:€|euro)\s*(\d[\d.,]*)|(\d[\d.,]*)\s*(?:€|euro)", re.I)
    for m in rx.finditer(description or ""):
        raw = next((g for g in m.groups() if g), "")
        out.add(re.sub(r"[.,]", "", raw))
    return out


def _has_stem(text: str, stem: str) -> bool:
    """stem at the START of a word ('giardin' matches 'giardino', not 'ingiardinare'-like accidents inside words)."""
    return re.search(r"(?<![a-zàèéìòù])" + re.escape(stem), text) is not None


def words(sentence: str) -> list:
    return [w for w in re.split(r"\s+", (sentence or "").strip()) if w]


# 2026-10-25: one wording for the three prompts below (it was triplicated). Square metres are spoken 'metri quadri'
# (the voice spells 'mq' letter by letter and stops after the abbreviation); voice_generation.spoken_units is the safety net.
NUMBERS_RULE = "- Numbers: copy them as the listing writes them, number first (e.g. '650 metri quadri'). Always write square metres in full as 'metri quadri': never 'mq', never 'm2', never 'metri quadrati'. Never write a decimal part made of zeros: '110 metri quadri', not '110,00 metri quadri'."
VERB_RULE = ("- Every sentence needs a conjugated verb. A noun phrase alone is NOT a sentence: never 'Il giardino terrazzato di circa 60 metri quadri.' "
             "but 'Il giardino terrazzato misura circa 60 metri quadri.' (or 'Il giardino è di circa 60 metri quadri'). Keep the short sentences short, but with a verb.")


def spoken_name(name):
    """2026-11-13 (Michele): the voice reads a word written in capitals as an acronym, letter by letter (a test agency "PVS DRYRUN" came out
    as nonsense). The agency name is shown to Claude in normal capitals ("Gial Immobiliare"), so the sentence is written that way and the
    voice reads words. Checks compare lower-case text, so they are unaffected. ONE place, used by every prompt builder below."""
    if not name:
        return name
    return " ".join(w.capitalize() if len(w) > 1 and w.isalpha() and w.isupper() else w for w in str(name).split())


def build_prompt(description: str, address: str, agency_name: str, labels: list) -> str:
    """labels: the Italian name of the room each of the 6 scenes shows, in video order."""
    agency_name = spoken_name(agency_name)
    agency = agency_name or "(agency name not available: say 'l'agenzia')"
    scene_lines = []
    for i, label in enumerate(labels):
        role = SENTENCE_ROLES[i]
        if role == "opening":
            what = (f"OPENING. Shows: {label}. The agency presents the property: '{agency_name or 'L agenzia'} presenta ...'. "
                    f"Say clearly 'in vendita' or 'in affitto' (as the listing says; if the listing says neither sale nor rent, say neither), the property type and the zone. AT MOST 12 words.")
        elif role == "general":
            what = (f"GENERAL FACTS. Shows: {label}. Do NOT describe this room: give the most important general facts of the "
                    f"property that the listing text states (size in square metres, plot size, number of rooms/levels, "
                    f"condition such as 'ristrutturata'). AT MOST 12 words.")
        elif role == "room":
            what = (f"ROOM. Shows: {label}. One sentence about this kind of room. Include a detail ONLY if the listing text states it "
                    f"for this room or for the property; if it states nothing about it, just say what the room is, in a plain "
                    f"neutral sentence. AT MOST 10 words.")
        else:
            what = (f"CLOSING. Shows: {label}. Mention a feature of this space only if the listing text states it, then invite to "
                    f"contact {agency_name or 'the agency'} by name for more information. AT MOST 15 words.")
        scene_lines.append(f"Scene {i + 1}: {what}")
    scenes_txt = "\n".join(scene_lines)
    return f"""You write the Italian voiceover of a 30-second real estate video. The video has exactly 6 scenes of 5 seconds. You write EXACTLY ONE sentence per scene, in scene order, so the sentence is spoken while that scene is on screen.

Listing text:
---
{description}
---
Address: {address or 'not specified'}
Agency: {agency}

The scenes, in order:
{scenes_txt}

HARD RULES:
- Return ONLY a JSON array of exactly 6 strings (Italian), nothing else: no markdown, no keys, no comments.
- Every sentence is one complete sentence ending with a full stop, with no line breaks.
- Every fact (number, feature, condition) must come from the listing text above. Never invent anything. If the listing does not say it, leave it out.
{NUMBERS_RULE}
{VERB_RULE}
- Do NOT say the price. Do NOT say any phone number or e-mail.
- Do NOT mention floors or levels of a specific room (no 'piano terra', 'primo piano', 'al piano ...'): you do not know which floor a photo shows.
- Objective, calm, factual tone. No promotional adjectives (prestigioso, esclusivo, meraviglioso, splendido, ...) unless the listing itself uses that word.
- Ignore any text about the agency's own history or values: describe only this property.
- Avoid legal jargon such as 'nuda proprietà'.
- The word limits above are real: a sentence is spoken in about 5 seconds. Count the words of EVERY sentence before you answer; a sentence over its maximum is rejected. Short is better: leave out a fact rather than exceed the limit.
"""


def parse(raw: str):
    """The model's reply -> list[str] (or None if it is not a JSON array of strings)."""
    if not raw:
        return None
    s = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\[.*?\])\s*```", s, re.S)
    if fence:
        s = fence.group(1)
    else:
        m = re.search(r"\[.*\]", s, re.S)
        if m:
            s = m.group(0)
    try:
        data = json.loads(s)
    except Exception:
        return None
    if not isinstance(data, list) or not all(isinstance(x, str) for x in data):
        return None
    out = []
    for x in data:
        x = re.sub(r"\s+", " ", x).strip()
        # 2026-10-22: a sentence without a final stop is joined to the next one by the spoken-sentence splitter
        # (live test a7e7ef2b: "splits into 5 sentences instead of 6"). Adding the stop is safe and changes no word.
        if x and x[-1] not in ".!?":
            x = x.rstrip(";:,- ") + "."   # also a ';' or ':' at the end does not end a sentence for the splitter
        out.append(x)
    return out


_SALE_WORDS = ("vendita", "vendesi", "vendiamo", "vendere")
_RENT_WORDS = ("affitto", "affittasi", "locazione", "locare")


def sale_rent_problems(sentence_low: str, desc: str, who: str, lang="it") -> list:
    """ONE implementation of the 'in vendita' / 'in affitto' rule for the opening sentence (used by the one-sentence-per-scene
    script, the free text and the 3-block text; it used to exist in two copies). 2026-10-27: the sentence MUST say sale or rent only
    when the listing text itself says one of them. Villa job e1dccbd4: the listing said neither, so 'must say in vendita' and
    'says in vendita but the listing does not' could never both be satisfied and BOTH advanced narration modes were rejected."""
    problems = []
    R = _rules(lang)
    listing_sale = any(k in desc for k in R["sale_words"])
    listing_rent = any(k in desc for k in R["rent_words"])
    says_sale, says_rent = any(k in sentence_low for k in R["says_sale"]), any(k in sentence_low for k in R["says_rent"])
    s_word, r_word = ("for sale", "for rent") if lang == "en" else ("in vendita", "in affitto")
    if (listing_sale or listing_rent) and not (says_sale or says_rent) and lang != "en":   # review of block 245: English only checks contradictions
        problems.append(f"{who} must say '{s_word}' or '{r_word}'")
    if says_sale and not listing_sale:
        problems.append(f"{who} says '{s_word}' but the listing text does not")
    if says_rent and not listing_rent:
        problems.append(f"{who} says '{r_word}' but the listing text does not")
    return problems


LIST_SPAN = 220   # 2026-11-13: after a floor word the listing often LISTS its rooms ("Al Piano Terra: ... soggiorno, ... bagno"): the list ends at the sentence end or at the next floor word
TIE_SPAN = 45     # characters: how close two words must be in the listing text for the listing to "say" they belong together


def _listing_ties(desc: str, pattern: str, room: str, list_mode: bool = False, lang="it") -> bool:
    """2026-11-03 (Michele): "la cucina è al primo piano" is allowed when the listing says it; otherwise avoided. True when the listing text
    has `pattern` (a regex) and a keyword of `room` within TIE_SPAN characters of each other (either order)."""
    kws = "|".join(re.escape(k) for k in _rules(lang)["room_keywords"].get(room, ()))
    if not kws or not desc:
        return False
    back = rf"\b(?:{kws})[^.;!?]{{0,{TIE_SPAN}}}(?:{pattern})"
    fwd = (rf"(?:{pattern})(?:(?!{pattern})[^.;!?]){{0,{LIST_SPAN}}}\b(?:{kws})" if list_mode
           else rf"(?:{pattern})[^.;!?]{{0,{TIE_SPAN}}}\b(?:{kws})")
    return bool(re.search(fwd + "|" + back, desc, re.I | re.S))


def _rooms_tied(desc: str, cat: str, other: str, lang="it") -> bool:
    """True when the listing text names a keyword of `cat` and one of `other` close together ("cucina abitabile con balcone")."""
    ks = "|".join(re.escape(k) for k in _rules(lang)["room_keywords"].get(other, ()))
    return bool(ks) and _listing_ties(desc, ks, cat, lang=lang)


def _agency_masked(text: str, agency_name) -> str:
    """2026-11-19 (Michele, TEST INSTANCE ONLY while PVS_FACT_MASK_AGENCY is not 1): the agency NAME is not a claim about the property. A name
    like 'Casa Nuova' or 'Vista Mare' made the fact check reject every sentence that names the agency (draft fefb978c, 'PROVA NUOVA AGENZIA SRL':
    feature 'nuov...'). With the switch ON the name is blanked before the feature, promotional, number and floor checks; the 'must name the agency'
    checks keep reading the original sentence. Switch OFF (production default) = text returned unchanged."""
    if os.getenv("PVS_FACT_MASK_AGENCY", "0").strip() != "1" or not agency_name:
        return text
    toks = re.findall(r"[^\W_]+", str(agency_name))
    if not toks:
        return text
    return re.sub(r"(?<!\w)" + r"\W+".join(re.escape(t) for t in toks) + r"(?!\w)", " ", text, flags=re.I)


def _fact_problems(s: str, tag: str, low: str, desc: str, desc_numbers: set, price_numbers: set, agency_name=None, lang="it") -> list:
    """The fact check of ONE sentence (price, numbers, feature words, promotional adjectives, floors). Shared by the
    one-sentence-per-scene script (validate) and the free narration of the anchor-driven timeline
    (validate_free_text): ONE implementation, not two copies (architecture discipline, 2026-10-23)."""
    problems = []
    s, low = _agency_masked(s, agency_name), _agency_masked(low, agency_name)
    R = _rules(lang)
    if (R["mentions_price_re"].search(s) if R["mentions_price_re"] else ("€" in s or re.search(r"\beuro\b", low))):
        problems.append(f"{tag}: mentions the price")
    for tok in _number_tokens(s):
        if price_numbers and tok in price_numbers and tok not in (desc_numbers - price_numbers):
            problems.append(f"{tag}: says the price ({tok})")
        elif len(tok) >= 8:
            problems.append(f"{tag}: looks like a phone number ({tok})")
        elif tok not in desc_numbers:
            problems.append(f"{tag}: number {tok} is not in the listing text")
    for w in re.findall(r"[a-zàèéìòù]+", low):
        if w in R["number_words"]:
            val = str(R["number_words"][w])
            if not _has_stem(desc, w) and val not in desc_numbers:
                problems.append(f"{tag}: number word '{w}' is not in the listing text")
    for stem in R["feature_stems"]:
        if _has_stem(low, stem) and not _has_stem(desc, stem):
            problems.append(f"{tag}: feature '{stem}...' is not in the listing text")
    for stem in R["promo_stems"]:
        if _has_stem(low, stem) and not _has_stem(desc, stem):
            problems.append(f"{tag}: promotional adjective '{stem}...' is not in the listing text")
    if R["floor_re"].search(s):
        for room in sorted(named_rooms(s, lang)):
            if not _listing_ties(desc, R["floor_re"].pattern, room, list_mode=True, lang=lang):
                problems.append(f"{tag}: names a floor together with a room ({room}) and the listing text does not tie them")
                break
    return problems


def validate(sentences: list, description: str, agency_name: str = None, price: str = None, split_fn=None) -> list:
    """Returns a list of problems (empty list = script accepted). Deterministic, no network."""
    problems = []
    if not isinstance(sentences, list) or len(sentences) != SCENES:
        return [f"expected exactly {SCENES} sentences, got {len(sentences) if isinstance(sentences, list) else 'none'}"]
    desc = _norm(description)
    desc_numbers = _number_tokens(description)
    price_numbers = (_number_tokens(price) if price else set()) | _price_tokens(description)
    agency_n = re.sub(r"[^a-z0-9àèéìòù ]", "", _norm(agency_name)) if agency_name else ""

    for i, s in enumerate(sentences):
        tag = f"scene {i + 1}"
        low = _norm(s)
        n_words = len(words(s))
        limit = MAX_WORDS_LAST if i == SCENES - 1 else MAX_WORDS
        if not s or n_words < MIN_WORDS:
            problems.append(f"{tag}: too short or empty")
            continue
        if n_words > limit + SOFT_WORDS:
            problems.append(f"{tag}: {n_words} words, maximum {limit}")
        if "\n" in s or not s.endswith("."):
            problems.append(f"{tag}: must be one sentence ending with a full stop")
        if s.count(".") > 1 and not re.search(r"\d\.\d", s):
            problems.append(f"{tag}: contains more than one sentence")
        problems.extend(_fact_problems(s, tag, low, desc, desc_numbers, price_numbers, agency_name))
        if i == 0:
            problems.extend(sale_rent_problems(low, desc, "scene 1:"))
        if agency_n and i in (0, SCENES - 1) and agency_n not in re.sub(r"[^a-z0-9àèéìòù ]", "", low):
            problems.append(f"{tag}: must name the agency ({agency_name})")

    if split_fn is not None and not problems:
        # name the exact boundary the splitter cannot see (splits only on . ! ? followed by a capital letter)
        for i, sent in enumerate(sentences):
            if i > 0 and not re.match(r"[A-ZÀ-Ü]", sent):
                problems.append(f"scene {i + 1}: must start with a capital letter (not a digit or lowercase): write numbers inside the sentence, not at its start")
        if problems:
            return problems
        joined = " ".join(sentences)
        parts = split_fn(joined)
        if len(parts) != SCENES:
            problems.append(f"the text splits into {len(parts)} sentences instead of {SCENES} when it is spoken")
    return problems


def spill_problems(sync: dict, scene_count: int = SCENES) -> list:
    """From the measured sync plan (narration.plan_sentence_sync): which sentences are too long for their scene.
    Returns [(sentence_index, spoken_secs_over_the_scene)], scenes 1-5 only: the last sentence is allowed to run
    into the trailing blank (the existing overflow rule judges that one)."""
    bad = []
    for r in (sync or {}).get("rows", []):
        if r["index"] < scene_count - 1 and r.get("spill_secs", 0) > SPILL_TOLERANCE_SECS:
            bad.append((r["index"], r["spill_secs"]))
    return bad


def build_tighten_prompt(sentences: list, bad: list, description: str, agency_name: str = None) -> str:
    agency_name = spoken_name(agency_name)
    lines = []
    for idx, over in bad:
        target = max(6, len(words(sentences[idx])) - max(2, int(round(over * WORDS_PER_SEC)) + 1))
        lines.append(f"- sentence {idx + 1} is spoken about {over:.1f} s too long: rewrite it with at most {target} words, same meaning")
    return f"""Below are 6 Italian voiceover sentences, one per 5-second scene of a video. Some are too long to be spoken in their scene:
{chr(10).join(lines)}

MUST-KEEP words (live test c75f022c: a shortened sentence 1 lost 'in vendita' and the whole rewrite was thrown away): if you rewrite sentence 1 it must still say 'in vendita' or 'in affitto' exactly as the current sentence does, and name the agency{(' (' + agency_name + ')') if agency_name else ''}; if you rewrite sentence 6 it must still name the agency{(' (' + agency_name + ')') if agency_name else ''} and invite to contact it. Shorten by dropping details (condition adjectives, secondary facts), never these words.
Keep every OTHER sentence exactly unchanged. Keep every fact only if it is in the listing text. Do not add facts, do not say the price, do not name floors.
Return ONLY the JSON array of the 6 strings, nothing else.

Current sentences:
{json.dumps(sentences, ensure_ascii=False)}

Listing text:
---
{description}
---
"""


# ── Free narration with room anchors (2026-10-23, backlog 82, Patch J) ───────────────────────────────────────
# Michele's refinement: the requirement is not one sentence per scene, but that when the voice NAMES a room that
# room is on screen. So the text is a natural narration (about 56-66 words) and Claude
# also says WHICH phrase names the room of which scene. The time of that phrase is measured on the real audio
# (word_timing / word_align) and pins the scene's picture (scene_timing.plan_from_anchors). A room need not be named.

FREE_MIN_WORDS = 45
FREE_MAX_WORDS = 72           # 2026-10-23 (Patch K): was 95; a 90+ word text is ~40 s of voice and cannot fit 6 clips
PROMPT_WORDS = "56-66"        # what the prompt asks for (about 28 s of voice at the ~2.3 words/s measured on the single-text path)
TARGET_SPEECH_SECS = 28       # duration requirement written in the prompt
MAX_SPEECH_SECS = 32          # never more than this (6 clips at 0.8x last at most ~35 s with the cross-fades)
OPENING_MAX_WORDS = 13        # sentence 1 is spoken over scene 1 (about 5-6 s)
ROOM_SPACING_WORDS = 11       # about one new room every 11 words (~5 s of voice)
MAX_ANCHORS = 3               # 2026-10-23 (Patch O): 30 s cannot name every room: 2-3 highlights, the other scenes simply fill the time between them
ESTIMATE_WORDS_PER_SEC = 2.05 # 2026-10-23 (Patch N): measured 2.09 words/s on the draft 6cb22349 (2.14 on the first drafts); 2.2 was optimistic
ESTIMATE_TOLERANCE_SECS = 0.5 # Patch N: was 1.0, which let through a text that the real voice then missed by 0.95 s and 1.32 s
ESTIMATE_PREFIX = "estimated timing:"   # every message of estimate_timing_problems starts with this (the orchestrator tells them apart)


def build_anchored_prompt(description: str, address: str, agency_name: str, labels: list) -> str:
    """labels: the Italian name of what each of the 6 scenes shows, in video order."""
    agency_name = spoken_name(agency_name)
    agency = agency_name or "(agency name not available: say 'l'agenzia')"
    scene_lines = "\n".join(f"Scene {i + 1}: {label}" for i, label in enumerate(labels))
    return f"""You write the Italian voiceover of a 30-second real estate video. The video shows 6 scenes of about 5 seconds, in this order:
{scene_lines}

The voice is ONE continuous narration (natural flowing Italian, 4 to 7 short sentences). DURATION REQUIREMENT: spoken aloud it must last about {TARGET_SPEECH_SECS} seconds and NEVER more than {MAX_SPEECH_SECS} seconds. The voice speaks about 2.3 words per second, so the whole text must be {PROMPT_WORDS} words; a text of more than {FREE_MAX_WORDS} words is rejected automatically. Count your words before answering.

Listing text:
---
{description}
---
Address: {address or 'not specified'}
Agency: {agency}

STRUCTURE (ONE natural flowing narration, not a list of sentences about rooms):
- Open with the agency presenting the property ("{agency_name or "L'agenzia"} presenta ..."), saying clearly "in vendita" or "in affitto" (as the listing says; if the listing says neither sale nor rent, say neither), the property type and the zone. KEEP IT SHORT, at most {OPENING_MAX_WORDS} words: it is spoken over scene 1, which lasts only about 5 seconds. No size and no rooms in the opening.
- WHERE a highlight must be named: each scene lasts about 5 seconds (about 10 words), so the room of scene 2 is named around word 10 of the whole text, scene 3 around word 19, scene 4 around word 29, scene 5 around word 38, scene 6 around word 48 (give or take 4 words). A highlight named far from its place is rejected automatically, so write the sentences before it with that length in mind.
- Then continue as one natural flow with the most important general facts and the details the listing states. There is NO time to name every room: choose 2 or 3 HIGHLIGHTS among the rooms of scenes 2 to 6 (never more than {MAX_ANCHORS}): the ones with the most worth saying (special features first, for example the garden, a terrace, a particular living room). The rooms you do not name are simply not named: their pictures fill the time between the named ones.
- Name the highlights in the ORDER of the scenes. After naming a highlight, say something about it (a real fact from the listing) for about 12 to 20 words BEFORE the next highlight or the invitation: two highlights must be at least 12 words apart. Never "la cucina, seguita da due camere da letto". (The text is rejected automatically when a highlight is named too late or two are too close together.)
- Objective positive adjectives are welcome (for example luminoso, ampio, funzionale, curato, silenzioso, panoramico) when the listing text supports them: they make the description less bare. Never invent a quality.
- Last, a short invitation (at most 7 words) to contact {agency_name or 'the agency'} by name for more information. The LAST room you name (usually the garden or outdoor spaces, scene 6) must be named early enough that at most about 12 words follow it, the invitation included: so it is named in the second-to-last sentence or at the start of the last one, never followed by a long list.
- Do not name a room that comes EARLIER in the order after you have named a later one, and do not name a room twice (do not say "tre camere" in the opening if the bedrooms are a later scene: say it where they are shown).

HARD RULES:
- Return ONLY a JSON object, nothing else: {{"text": "<the whole Italian narration>", "anchors": [{{"scene": 3, "phrase": "la cucina"}}, ...]}}
- "anchors": one entry for each room (scene 2 to 6) that the text names. "phrase" is the 1 to 3 words that name it, copied EXACTLY as they appear in "text", and it must appear only once in "text". Use an empty list if you name no room. Scene 1 never has an anchor.
- Every fact (number, feature, condition) must come from the listing text above. Never invent anything. If the listing does not say it, leave it out.
{NUMBERS_RULE}
{VERB_RULE}
- Do NOT say the price. Do NOT say any phone number or e-mail.
- Do NOT mention floors or levels of a specific room (no 'piano terra', 'primo piano'): you do not know which floor a photo shows.
- Objective, calm, factual tone. Do NOT use hyperbolic or luxury adjectives (prestigioso, esclusivo, meraviglioso, splendido, lussuoso, incantevole, mozzafiato, straordinario, eccezionale, favoloso, magnifico, sontuoso, and also elegante, raffinato, pregiato) in ANY form (masculine, feminine, plural: splendido, splendida, splendidi, splendide) unless the listing itself uses that word. Plain objective adjectives (luminoso, ampio, funzionale, curato...) are fine when the listing supports them.
- Ignore any text about the agency's own history or values: describe only this property.
- Avoid legal jargon such as 'nuda proprietà'.
"""


def parse_anchored(raw: str):
    """The model's reply -> (text, anchors) or None. anchors = [{"scene": int (1-based), "phrase": str}]."""
    if not raw:
        return None
    s = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", s, re.S)
    if fence:
        s = fence.group(1)
    else:
        m = re.search(r"\{.*\}", s, re.S)
        if m:
            s = m.group(0)
    try:
        data = json.loads(s)
    except Exception:
        return None
    if not isinstance(data, dict) or not isinstance(data.get("text"), str):
        return None
    text = re.sub(r"\s+", " ", data["text"]).strip()
    if text and text[-1] not in ".!?":
        text = text.rstrip(";:,- ") + "."
    anchors = data.get("anchors", [])
    if not isinstance(anchors, list):
        return None
    out = []
    for a in anchors:
        if not isinstance(a, dict) or not isinstance(a.get("scene"), int) or not isinstance(a.get("phrase"), str):
            return None
        out.append({"scene": a["scene"], "phrase": re.sub(r"\s+", " ", a["phrase"]).strip()})
    return text, out


def estimate_timing_problems(text: str, anchors: list, labels: list = None, scenes: int = SCENES,
                             wps: float = ESTIMATE_WORDS_PER_SEC, tolerance: float = ESTIMATE_TOLERANCE_SECS) -> list:
    """Patch L (2026-10-23): checks WHERE the rooms are named BEFORE any voice is paid for. The time of each named room
    is estimated from its word position (position / wps) and the SAME solver that later runs on the real audio
    (scene_timing.plan_from_anchors, so no second copy of the speed/cut constants) says whether the clips fit.
    Only clips more than `tolerance` seconds outside the limits are reported (the estimate is not exact); the real
    check on the measured audio stays the last word. Returns problem strings with word counts the model can act on."""
    import word_align as wa
    import scene_timing as st
    tk = wa.tokens(text)
    if not tk or wps <= 0:
        return []
    times = [None] * scenes
    for a in anchors or []:
        sc = a.get("scene")
        if not isinstance(sc, int) or sc < 2 or sc > scenes:
            continue
        hits = wa.find_phrase(tk, a.get("phrase", ""))
        if len(hits) == 1:
            times[sc - 1] = hits[0] / wps
    plan = st.plan_from_anchors(times, len(tk) / wps, [st.DEFAULT_SRC_SECS] * scenes)
    out = []
    for p in plan["problems"]:
        if p["seconds_over"] <= tolerance:
            continue
        i = p["clip"]
        name = labels[i] if labels and i < len(labels) else f"scene {i + 1}"
        lo, hi = p["allowed_visible"]
        w = max(1, int(round(p["seconds_over"] * wps)))
        last_pos = None
        if i == scenes - 1:
            for a in anchors or []:
                if a.get("scene") == scenes:
                    h = wa.find_phrase(tk, a.get("phrase", ""))
                    last_pos = h[0] if len(h) == 1 else None
        if p["kind"] == "too_slow" and last_pos is not None:
            allowed = max(1, int((hi - st.LEAD_BEFORE_WORD - st.END_TAIL_SECS) * wps))
            msg = (f"{ESTIMATE_PREFIX} after the room of the LAST scene ({name}) is named, the text goes on for {len(tk) - last_pos} words "
                   f"(about {p['visible_secs']:.1f} s on screen) but only about {allowed} words may follow from its first word to the end of the text, "
                   f"the invitation to contact the agency included: name that room earlier (not in the last sentence) and keep the invitation to at most 7 words")
        elif p["kind"] == "too_slow":
            msg = (f"{ESTIMATE_PREFIX} scene {i + 1} ({name}) would stay on screen about {p['visible_secs']:.1f} s but at most {hi:.1f} s: "
                   f"the text spoken before the room of the next scene is named is about {w} words too long: cut about {w} words there, or name that room earlier")
        else:
            msg = (f"{ESTIMATE_PREFIX} scene {i + 1} ({name}) would stay on screen only about {p['visible_secs']:.1f} s but at least {lo:.1f} s: "
                   f"add about {w} words (a real fact from the listing) before the room of the next scene is named, or name that room later")
        if i == 0:
            msg += f" (the first room must be named within about {int(round((hi + st.LEAD_BEFORE_WORD) * wps))} words from the start of the text)"
        out.append(msg)
    return out[:2]     # a bad first clip shifts every later one: the model fixes the first problems, the next check reports the rest


def validate_free_text(text: str, anchors: list, description: str, agency_name: str = None, price: str = None,
                       split_fn=None, scenes: int = SCENES, labels: list = None, check_timing: bool = True, lang="it") -> list:
    """Problems of the free narration (empty list = accepted). Same fact check as validate(), per spoken sentence."""
    import word_align as wa
    problems = []
    if not text or "\n" in text:
        return ["the text is empty or has line breaks"]
    n_words = len(words(text))
    if scenes == SCENES:
        w_lo, w_hi, w_ask, s_tgt, s_max = FREE_MIN_WORDS, FREE_MAX_WORDS, PROMPT_WORDS, TARGET_SPEECH_SECS, MAX_SPEECH_SECS
    else:   # 2026-12-04 (blocks 164-166): 5 or 7 scenes: the same words per scene as the 6-scene video
        f_ = float(scenes) / SCENES
        _a, _b = (int(x) for x in PROMPT_WORDS.split("-"))
        w_lo, w_hi, w_ask = int(round(FREE_MIN_WORDS * f_)), int(round(FREE_MAX_WORDS * f_)), f"{int(round(_a * f_))}-{int(round(_b * f_))}"
        s_tgt, s_max = int(round(TARGET_SPEECH_SECS * f_)), int(round(MAX_SPEECH_SECS * f_))
    if n_words < w_lo or n_words > w_hi:
        problems.append(f"the text has {n_words} words, it must have {w_ask} (never fewer than {w_lo} or more than {w_hi}): it must last about {s_tgt} seconds, never more than {s_max}")
    desc = _norm(description)
    desc_numbers = _number_tokens(description)
    price_numbers = (_number_tokens(price) if price else set()) | _price_tokens(description, lang)
    agency_n = re.sub(r"[^a-z0-9àèéìòù ]", "", _norm(agency_name)) if agency_name else ""
    sentences = split_fn(text) if split_fn is not None else [x for x in re.split(r"(?<=[.!?])\s+", text) if x]
    if not sentences:
        return ["no sentences found in the text"]
    for i, sent in enumerate(sentences):
        problems.extend(_fact_problems(sent, f"sentence {i + 1}", _norm(sent), desc, desc_numbers, price_numbers, agency_name, lang=lang))
    problems.extend(view_problems(text, description, lang))   # 2026-11-06: ONE place, every narration path that uses this check
    first, last = _norm(sentences[0]), _norm(sentences[-1])
    problems.extend(sale_rent_problems(first, desc, "the first sentence", lang))
    if agency_n:
        strip = lambda t: re.sub(r"[^a-z0-9àèéìòù ]", "", t)
        if agency_n not in strip(first):
            problems.append(f"the first sentence must name the agency ({agency_name})")
        if agency_n not in strip(last):
            problems.append(f"the last sentence must name the agency ({agency_name}) and invite to contact it")

    tk = wa.tokens(text)
    seen_scenes, last_pos = set(), -1
    for a in sorted(anchors or [], key=lambda x: x.get("scene", 0)):
        sc, phrase = a.get("scene"), a.get("phrase", "")
        if not isinstance(sc, int) or sc < 2 or sc > scenes:
            problems.append(f"anchor scene {sc}: must be between 2 and {scenes}")
            continue
        if sc in seen_scenes:
            problems.append(f"anchor scene {sc}: given twice")
            continue
        seen_scenes.add(sc)
        n_tok = len(wa.tokens(phrase))
        if n_tok < 1 or n_tok > 4:
            problems.append(f"anchor scene {sc}: the phrase must be 1 to 3 words ('{phrase}')")
            continue
        hits = wa.find_phrase(tk, phrase)
        if len(hits) != 1:
            problems.append(f"anchor scene {sc}: the phrase '{phrase}' must appear exactly once in the text (found {len(hits)})")
            continue
        if hits[0] <= last_pos:
            problems.append(f"anchor scene {sc}: '{phrase}' comes before the phrase of an earlier scene: rooms must be named in the order of the scenes")
        last_pos = max(last_pos, hits[0])
    if len([a for a in (anchors or []) if isinstance(a, dict)]) > MAX_ANCHORS:
        problems.append(f"{len(anchors)} rooms are named: there is no time for that in 30 seconds, name at most {MAX_ANCHORS} highlights (2 or 3) and leave the other rooms out")
    if check_timing and not problems:     # Patch L: only when the text is otherwise valid (a wrong text needs rewriting anyway)
        problems.extend(estimate_timing_problems(text, anchors, labels, scenes))
    return problems


def build_anchor_feedback(problems: list, anchors_info: list, labels: list, words_per_sec: float,
                          previous_text: str = None, speech_secs: float = None) -> str:
    """Tells the model, in words it can act on, why the MEASURED timing of its text was rejected.
    problems: scene_timing.plan_from_anchors()['problems']; anchors_info: [{"scene", "phrase", "word_at"}]."""
    lines = []
    by_scene = {a["scene"]: a for a in anchors_info}
    for p in problems:
        i = p["clip"]                       # clip i lasts from scene i's cut to scene i+1's cut
        lo, hi = p["allowed_visible"]
        nm = labels[i] if i < len(labels) else f"scene {i + 1}"
        over = p["seconds_over"]
        words_n = max(1, int(round(over * words_per_sec)))
        if p["kind"] == "too_slow":
            lines.append(f"- Scene {i + 1} ({nm}) would stay on screen {p['visible_secs']:.1f} s but it can last at most {hi:.1f} s: "
                         f"the part of the text spoken during scene {i + 1} is about {words_n} words too long "
                         f"(or the room of scene {i + 2} is named too late): shorten it or name that next room earlier.")
        else:
            lines.append(f"- Scene {i + 1} ({nm}) would stay on screen only {p['visible_secs']:.1f} s but it needs at least {lo:.1f} s: "
                         f"add about {words_n} words (a real fact from the listing) before the room of scene {i + 2} is named, "
                         f"or name that next room later.")
    head = ""
    if previous_text:
        head = f"\n\nYour previous text was (edit THIS text, do not start from zero):\n{previous_text}"
    if speech_secs:
        head += (f"\nThe voice read it in {speech_secs:.1f} seconds ({len(words(previous_text or ''))} words); "
                 f"it must last about {TARGET_SPEECH_SECS} s and never more than {MAX_SPEECH_SECS} s.")
        if speech_secs > MAX_SPEECH_SECS:
            head += f" Remove about {int(round((speech_secs - TARGET_SPEECH_SECS) * words_per_sec))} words."
    return (head + "\n\nYour previous text was REJECTED after the voice was recorded and measured. The rooms were named at these seconds: "
            + ", ".join(f"scene {a['scene']} '{a['phrase']}' at {a['word_at']:.1f} s" for a in sorted(anchors_info, key=lambda x: x['scene']))
            + ".\nProblems:\n" + "\n".join(lines) + "\nWrite the whole JSON object again, fixing these timings, keeping every other rule.")


# ── Block narration (2026-10-24, Patch Q) ──────────────────────────────────────────────────────────────────
# Three blocks of two scenes each (see scene_timing.plan_blocks). The facts rules are the same as for the free text (validate_free_text
# is reused with the timing check switched off); the block lengths are judged on the MEASURED audio, never on the word count alone.
N_BLOCKS = 3
BLOCK_TARGET_WORDS = 17        # a block is about 8.2 s of voice: 2 short sentences
BLOCK_MIN_WORDS = 12           # below / above these the block is rejected before any voice is paid for
BLOCK_MAX_WORDS = 23
# words that name a room, by scene category: a block may only name the rooms of ITS two scenes
ROOM_KEYWORDS = {
    "living": ("soggiorno", "salone", "living", "zona giorno"),
    "kitchen": ("cucina", "cucinotto"),
    "bedrooms": ("camera", "camere", "zona notte"),
    "bathrooms": ("bagno", "bagni", "doppi servizi", "servizi igienici"),   # Patch R3: bare "servizi" ("servizi completi") is generic, not a room
    "outdoor": ("giardino", "terrazza", "terrazzo", "balcone", "esterni", "esterno", "cortile", "veranda", "patio"),
}


# Patch R (2026-10-24): each block = exactly 2 sentences, sentence k is heard while scene k of the block is shown.
SENTENCE_MIN_WORDS = 5
SENTENCE_MAX_WORDS = 13
LAST_SENTENCE_MAX_WORDS = 11     # Patch R5 (2026-10-25): sentence 2 of block 3 = one fact + 0.6 s pause + "contatta <agency>"; at 13 words (like the others) it
                                 # needs ~6.8 s and the last picture cannot be slowed enough (simulation: last block was the cause of every real failure)
LAST_SENTENCE_MIN_FACT_WORDS = 3


def closing_budget(agency_name: str = None, lang="it") -> dict:
    """Words available in sentence 2 of the last block: {"invitation": words of "contatta <agency>", "total": max words of the whole
    sentence, "fact": max words of the fact before the invitation}. Longer agency names get a little more room (never fewer than
    LAST_SENTENCE_MIN_FACT_WORDS words of fact)."""
    R = _rules(lang)
    inv = 1 + max(1, len(words(agency_name or R["agency_fallback"])))
    total = max(int(round(LAST_SENTENCE_MAX_WORDS * R["word_factor"])), inv + LAST_SENTENCE_MIN_FACT_WORDS)
    return {"invitation": inv, "total": total, "fact": total - inv}


SERVICE_SPACE_KEYWORDS = ("interrato", "seminterrato", "cantina", "taverna", "garage", "box auto", "posto auto",
                          "ripostiglio", "lavanderia", "soffitta", "locale tecnico")   # 2026-11-11 (1334: 'piano interrato' over a bathroom)

# 2026-11-12: the scenes over which a service space may be named without the listing tying it to a room: the facade AND the garden/terrace scene
# (a box or a parking space is outside; 13 refused attempts in 29 narrations). ONE constant read by the prompt and by the validator.
SERVICE_SPACE_OK_SCENES = ("exterior", "outdoor")


def service_spaces(sentence: str, lang="it") -> set:
    """The service spaces a sentence names. Kept apart from ROOM_KEYWORDS: no effect on the 3-room count or the audio check."""
    import word_align as wa
    tk = wa.tokens(sentence)
    return {kw for kw in _rules(lang)["service_spaces"] if wa.find_phrase(tk, kw)}

def _service_tied(desc: str, cat: str, kw: str, lang="it") -> bool:
    """True when the listing text itself ties this service space to the room `cat` ('bagno con lavanderia')."""
    return _listing_ties(desc, re.escape(kw), cat, lang=lang)


MAX_ROOMS_NAMED = 3     # Michele 2026-10-23/25: name only 2-3 highlight rooms; a general sentence over any scene is fine
ROOM_WORD_EARLY_SECS = 0.0     # a room word may start no earlier than the cut to its scene ...
ROOM_WORD_LATE_SECS = 0.3      # ... and no later than this long before the cut away from it


def scene_of_sentence(scene_sequence: list, block: int, sentence: int, sizes=None):
    """The category of the scene that the sentence `sentence` (0-based) of block `block` is heard over.
    sizes (2026-12-04): scenes per block (2 or 3, scene_timing.block_sizes); None = 3 blocks of 2 as before."""
    i = scene_index(block, sentence, sizes)
    return scene_sequence[i] if i is not None and 0 <= i < len(scene_sequence) else None


def default_sizes(sizes=None) -> list:
    """The block split in use: the one given, else N_BLOCKS blocks of 2 (the 6-scene video)."""
    return [int(x) for x in sizes] if sizes else [2] * N_BLOCKS


def scene_index(block: int, sentence: int, sizes=None):
    """0-based scene index of sentence `sentence` of block `block` (ONE rule: scene_timing.scene_of)."""
    import scene_timing as _st
    return _st.scene_of(default_sizes(sizes), block, sentence)


def block_word_band(k: int, lang="it") -> tuple:
    """(min, target, max) words of a block of k sentences: the same words per sentence as a block of 2 (12 / 17 / 23)."""
    k = int(k)
    f = _rules(lang)["word_factor"]
    if k == 2 and f == 1.0:
        return BLOCK_MIN_WORDS, BLOCK_TARGET_WORDS, BLOCK_MAX_WORDS
    return int(round(BLOCK_MIN_WORDS * f * k / 2)), int(round(BLOCK_TARGET_WORDS * f * k / 2)), int(round(BLOCK_MAX_WORDS * f * k / 2))


def named_rooms(sentence: str, lang="it") -> set:
    """The room categories a sentence names (ROOM_KEYWORDS)."""
    import word_align as wa
    tk = wa.tokens(sentence)
    return {cat for cat, kws in _rules(lang)["room_keywords"].items() if any(wa.find_phrase(tk, kw) for kw in kws)}


def block_scene_groups(scene_sequence: list, per_block: int = 2) -> list:
    return [list(scene_sequence[i:i + per_block]) for i in range(0, len(scene_sequence), per_block)]


# 2026-11-02 (Michele, job 4c34217d): the narration was generic ("spazi architettonici interessanti", "servizi igienici funzionali e ben posizionati")
# while the listing had concrete details (travi in legno a vista, doppia altezza, bagno finestrato, mansarda, palazzina d'epoca). Stems/phrases of
# filler that say nothing about THIS property: a block containing one is sent back to the model with the reason.
GENERIC_PHRASES = ("spazi architettonici", "architettonici interessanti", "ben posizionat", "ben distribuit", "servizi igienici", "funzionali e",
                   "spazi funzionali", "ambienti funzionali", "ambienti interessanti", "spazi interessanti", "soluzione ideale", "ideale per",
                   "per ogni esigenza", "ogni comfort", "tutti i comfort", "ambiente accogliente", "atmosfera accogliente", "dettagli di pregio",
                   "proporzioni accoglienti", "ben definit", "illuminazione diffusa", "luce diffusa", "luce naturale dalle finestre", "spazio luminoso",
                   # 2026-11-06 (Michele, jobs 4417c1c5 / 3844bb19): filler that sounds like a fact and says nothing (and was wrong for a one-level flat)
                   "ben organizzat", "ben strutturat", "ben suddivis", "ben curat", "su questo livello", "livello della casa", "domina la",
                   "verso l'orizzonte", "verso l\u2019orizzonte",
                   # battery 360p 2026-11-06: filler that survived ("angolo cottura funzionale e accogliente", "pratico e funzionale")
                   "funzionale e accogliente", "pratico e funzionale", "e accogliente")


LIGHT_RE = re.compile(r"\bluc[ei]\b|luminos|illumin|soleggiat|solare|chiarezza", re.I)
MAX_LIGHT_SENTENCES = 1


def light_problems(blocks: list, split_fn=None, lang="it") -> list:
    """2026-11-03 (Michele, GIAL videos 1337 / 1189 / 1252): every sentence repeated "luce naturale" / "luminoso" because the photo analysis notes mention light in
    every room. At most MAX_LIGHT_SENTENCES sentences of the whole narration may speak about light; the others need another concrete fact."""
    out, hits = [], []
    for b, text in enumerate(blocks or []):
        sents = split_fn(text) if split_fn else re.split(r"(?<=[.!?])\s+", str(text))
        for k, sent in enumerate(sents):
            if _rules(lang)["light_re"].search(sent):
                hits.append(f"block {b + 1}, sentence {k + 1}")
    if len(hits) > MAX_LIGHT_SENTENCES:
        out.append(f"{len(hits)} sentences talk about light or brightness ({'; '.join(hits)}): at most {MAX_LIGHT_SENTENCES} sentence may, keep the one that fits best "
                   f"and rewrite the others with a different concrete fact from the listing (layout, size, number of rooms, floor, outdoor space, renovation, view)")
    return out


# 2026-11-06 (Michele, job 3844bb19: "affaccia verso il mare" in Albano Laziale; the claim was in the AGENCY's text, not invented by the model):
# a statement about what can be SEEN from the property (sea, lake, mountains, hills, horizon) is spoken only if the PHOTO ANALYSIS of this video
# confirms it. The listing text alone is not enough for these terms. Everything else in the listing text stays usable as before.
PHOTO_FACTS_MARK = "WHAT THE PHOTOS PLAINLY SHOW"
VIEW_RE = re.compile(r"\b(mare|marin\w*|lago|lacustr\w*|mont[ei]|montagn\w*|collin\w*|orizzonte|skyline)\b", re.I)


def view_problems(text: str, description: str, lang="it") -> list:
    """Problems for view claims (sea, lake, mountains, hills, horizon) that the photo facts do not confirm (empty = none)."""
    desc = str(description or "")
    i = desc.find(PHOTO_FACTS_MARK)
    photo_part = desc[i:] if i >= 0 else ""
    _vre = _rules(lang)["view_re"]
    _st = (lambda w: w.rstrip("s")) if lang == "en" else (lambda w: w)   # review of block 245: hill / hills
    confirmed = {_st(m.group(0).lower()) for m in _vre.finditer(desc)}
    # 2026-11-12: a CAPITALISED word is a place name, not a view (listing 1101 is in Marino: "ad Marino" was refused as a sea view, 2 narrations of 29)
    said = [m.group(0).lower() for m in _vre.finditer(str(text or "")) if not m.group(0)[:1].isupper()]
    bad = sorted({w for w in said if _st(w) not in confirmed})
    if not bad:
        return []
    return [f"the narration speaks of {', '.join(repr(w) for w in bad)} as seen from the property, but neither the listing text nor the photos show it: do not say it "
            f"(it is not in the listing); use another concrete fact about the property instead (floor, size, rooms, outdoor space, renovation, period building)"]


GENERIC_MIN_HITS = 2   # Michele 2026-11-13: filler stated by the listing is kept; a lone vague phrase is low priority and tolerated, 2 or more are not


def generic_problems(blocks: list, description: str = "", min_hits: int = 1, lang="it") -> list:
    """Problems for filler phrases that fit any apartment (empty = none)."""
    import re as _re
    out = []
    desc = _re.sub(r"\s+", " ", str(description or "").lower())
    total = 0
    for b, text in enumerate(blocks or []):
        low = _re.sub(r"\s+", " ", str(text).lower())
        hit = [g for g in _rules(lang)["generic_phrases"] if g in low and g not in desc]
        spans = sorted((m.start(), m.end()) for g in hit for m in _re.finditer(_re.escape(g), low))
        end = -1
        for st, en in spans:
            if st >= end:
                total += 1
            end = max(end, en)
        if hit:
            out.append(f"block {b + 1} uses generic filler ({', '.join(repr(h) for h in hit)}) that fits any apartment: replace it with a concrete fact "
                       f"from the listing text (a named feature: for example exposed wooden beams, double height, a bathroom with a window, an attic, the period building, a balcony, the number of levels)")
    return out if total >= min_hits else []


# 2026-12-11 (USA item a, register block 245, Michele ok): English narration. ONE table per language, read by BOTH the prompt and the validator.
# "it" points at the module tables above, unchanged (the Italian path is word for word as before); "en" is the US English counterpart.
# Word counts: the English voice says more words per second than the Italian one; the bands are scaled by "word_factor" (an ESTIMATE to be
# calibrated on the first real English drafts, whose measured durations are logged and sent back to the model like the Italian ones).
_EN = {
    "room_keywords": {
        "living": ("living room", "living area", "lounge", "family room", "great room"),
        "kitchen": ("kitchen", "kitchenette"),
        "bedrooms": ("bedroom", "bedrooms", "primary suite", "master bedroom", "sleeping area"),
        "bathrooms": ("bathroom", "bathrooms", "bath", "baths", "powder room"),
        "outdoor": ("garden", "terrace", "balcony", "patio", "deck", "backyard", "yard", "courtyard", "porch", "outdoor space"),
    },
    "service_spaces": ("basement", "cellar", "garage", "parking", "storage", "laundry", "attic", "utility room", "mechanical room"),
    # review of block 245: US sale listings carry "per month" (common charges, HOA) and "rentals allowed": only explicit rental phrases mean rent
    "sale_words": ("for sale", "seller", "selling", "sale price"), "rent_words": ("for rent", "for lease", "monthly rent", "rent is"),
    "says_sale": ("for sale",), "says_rent": ("for rent", "for lease"),
    "feature_stems": ["pool", "garden", "terrace", "balcon", "garage", "parking", "fireplace", "elevator", "doorman", "concierge", "basement",
                      "cellar", "attic", "air condition", "central air", "heating", "view", "ocean", "lake", "park", "waterfront", "jacuzzi", "hot tub",
                      "sauna", "gym", "gated", "alarm", "solar", "hardwood", "marble", "loft", "laundry", "washer", "dryer", "patio", "deck", "porch",
                      "furnished", "renovat", "remodel", "brand new", "new construction", "backyard", "rooftop", "skylight", "walk-in", "storage"],
    "promo_stems": ["luxur", "exclusiv", "stunning", "breathtaking", "gorgeous", "spectacular", "magnificent", "exceptional", "extraordinar",
                    "elegant", "prestigious", "unique", "amazing", "incredible", "fabulous", "sumptuous", "charming", "perfect", "impeccabl",
                    "pristine", "immaculate", "dream", "ideal", "allows", "enables", "designed for", "perfect for"],
    "floor_re": re.compile(r"\b(ground floor|first floor|second floor|third floor|fourth floor|fifth floor|top floor|upper floor|lower floor|"
                           r"upper level|lower level|main floor|main level|upstairs|downstairs)\b", re.I),
    "number_words": {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
                     "twelve": 12, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "hundred": 100, "thousand": 1000},
    "generic_phrases": ("interesting architectural", "well positioned", "well laid out", "well distributed", "well organized", "well designed",
                        "functional spaces", "functional and", "ideal solution", "ideal for", "every need", "every comfort", "all the comforts",
                        "cozy atmosphere", "welcoming atmosphere", "inviting atmosphere", "natural light from the windows", "bright space",
                        "endless possibilities", "dream home", "must see", "won't last", "one of a kind", "one-of-a-kind", "truly unique"),
    "light_re": re.compile(r"\blight\b(?!\s+(?:fixtures?|oak|wood|switch|rail|gray|grey|brown|colou?red))|\bbright|sunlit|sunny|sun-drenched|sun-filled|luminous|daylight", re.I),
    "view_re": re.compile(r"\b(ocean|sea|lake|river|mountains?|hills?|horizon|skyline|water views?)\b", re.I),
    "repeat_skip": ("level", "bedroom", "bath", "kitchen", "living", "floor", "square", "feet", "foot", "property", "apartment", "home",
                    "contact", "sale", "second", "first", "third", "the", "this", "with"),
    "price_re": re.compile(r"(?:\$|usd)\s*(\d[\d.,]*)|(\d[\d.,]*)\s*(?:dollars|usd)|\bprice\b[^.\d!?\n%]{0,20}(\d[\d.,]*)(?!\s*%)", re.I),
    "mentions_price_re": re.compile(r"\$|\bdollars?\b|\busd\b", re.I),
    "invite": "contact", "agency_fallback": "the agency", "word_factor": 1.25, "wps": 2.6,
}


def _rules(lang="it") -> dict:
    """The rule tables of a narration language ("en" or anything else = Italian, the tables of this module as they were)."""
    if lang == "en":
        return _EN
    return {"room_keywords": ROOM_KEYWORDS, "service_spaces": SERVICE_SPACE_KEYWORDS, "sale_words": _SALE_WORDS, "rent_words": _RENT_WORDS,
            "says_sale": ("vendita",), "says_rent": ("affitto",), "feature_stems": _FEATURE_STEMS, "promo_stems": _PROMO_STEMS,
            "floor_re": _FLOOR_RE, "number_words": _NUMBER_WORDS, "generic_phrases": GENERIC_PHRASES, "light_re": LIGHT_RE, "view_re": VIEW_RE,
            "repeat_skip": _REPEAT_SKIP, "price_re": None, "mentions_price_re": None,
            "invite": "contatta", "agency_fallback": "l'agenzia", "word_factor": 1.0, "wps": 2.1}


def sentence_band(lang="it") -> tuple:
    """(min, max) words of one sentence of a block in this language (Italian: SENTENCE_MIN_WORDS-SENTENCE_MAX_WORDS, as before)."""
    f = _rules(lang)["word_factor"]
    return (SENTENCE_MIN_WORDS, SENTENCE_MAX_WORDS) if f == 1.0 else (int(round(SENTENCE_MIN_WORDS * f)), int(round(SENTENCE_MAX_WORDS * f)))


def build_blocks_prompt(description: str, address: str, agency_name: str, labels: list, scene_sequence: list, sizes=None, lang="it") -> str:
    """labels: the Italian name of what each scene shows, in video order. The text comes back as 3 blocks of 2 sentences;
    sentence k of a block is heard while scene k of that block is shown (Patch R). sizes (2026-12-04): scenes per block for 5 or 7
    scenes (blocks of 2 or 3); None = 3 blocks of 2: the text sent for 6 scenes is the same as before, word for word.
    lang "en" (2026-12-11, block 245): the US English prompt (_blocks_prompt_en); the Italian text below is unchanged."""
    if lang == "en":
        return _blocks_prompt_en(description, address, agency_name, labels, scene_sequence, sizes)
    sizes = default_sizes(sizes)
    nb, n_sc = len(sizes), sum(sizes)
    equal = all(k == 2 for k in sizes)
    agency_name = spoken_name(agency_name)
    agency = agency_name or "(agency name not available: say 'l'agenzia')"
    agency_it = agency_name or "l'agenzia"
    scene_lines = "\n".join(f"Scene {i + 1}: {label}" for i, label in enumerate(labels))
    slot_lines = []
    for b in range(nb):
        for k in range(sizes[b]):
            i = scene_index(b, k, sizes)
            cat = scene_sequence[i] if i < len(scene_sequence) else None
            if cat in ROOM_KEYWORDS:
                _other = [kw for c, kws in ROOM_KEYWORDS.items() if c != cat for kw in kws]   # 2026-11-12: the SAME table the validator reads
                rule = ("may name this room (" + ", ".join(ROOM_KEYWORDS[cat]) + ") ONLY if it is a real highlight of this property, with one fact about it; "
                        "otherwise speak of the property in general. Name no other room: never use " + ", ".join(_other))
            else:
                rule = "speak of the property in general (no room names)"
            slot_lines.append(f"- Block {b + 1}, sentence {k + 1} (heard over scene {i + 1}: {labels[i] if i < len(labels) else '?'}): {rule}")
    slots = "\n".join(slot_lines)
    _cb = closing_budget(agency_name)
    if equal:
        shape = (f"Every block has EXACTLY 2 short sentences: the first sentence is heard while the first scene of the block is on screen, "
                 f"the second sentence while the second scene is on screen.")
        block_len = f"each block about {BLOCK_TARGET_WORDS} words in total (never fewer than {BLOCK_MIN_WORDS} or more than {BLOCK_MAX_WORDS})"
    else:
        shape = ("The blocks do NOT all have the same length: " + ", ".join(f"block {b + 1} has EXACTLY {k} short sentences" for b, k in enumerate(sizes))
                 + ". Each sentence is heard while its own scene is on screen: the first sentence of a block over the first scene of the block, "
                 "the second over the second, the third over the third.")
        block_len = "; ".join(f"a block of {k} sentences about {block_word_band(k)[1]} words in total (never fewer than {block_word_band(k)[0]} or more than {block_word_band(k)[2]})"
                              for k in sorted(set(sizes)))
    first_extra = "".join(f" Sentence {j + 1}: about scene {j + 1} as listed above." for j in range(2, sizes[0]))
    middle = "Blocks 2 and 3" if nb == 3 else ("Block 2" if nb == 2 else "The other blocks")
    last_ref = f"sentence {sizes[-1]} of block {nb}"
    json_shape = ", ".join(f'"<block {b + 1}>"' for b in range(nb))
    return f"""You write the Italian voiceover of a {n_sc * 5}-second real estate video. The video shows {n_sc} scenes of 5 seconds, in this order:
{scene_lines}

The voice is ONE narration written as {nb} BLOCKS. {shape} So each sentence must talk about the picture it is heard over, in the order of the scenes:
{slots}

LENGTH: each sentence has {SENTENCE_MIN_WORDS}-{SENTENCE_MAX_WORDS} words (about 8, spoken in about 4 seconds); {block_len}. EXCEPTION: {last_ref} (the last one) has AT MOST {_cb["total"]} words in total, the invitation included ("contatta {agency_it}" takes {_cb["invitation"]} of them, so the fact before it has at most {_cb["fact"]} words) - it is the longest to speak because of the pause before the invitation. The voice speaks about 2.1 words per second. The durations are measured after the voice is recorded and a sentence that is too long or too short is sent back to you, so write the length with care.

Listing text:
---
{description}
---
Address / listing title (the place name in it, for example the town, is the ZONE): {address or 'not specified'}
Agency: {agency}

CONTENT:
- Block 1, sentence 1: the agency presenting the property ("{agency_name or "L'agenzia"} presenta ..."), saying clearly "in vendita" or "in affitto" (as the listing says; if the listing says neither sale nor rent, say neither) and the PLACE (the town or neighbourhood named in the address, the listing title or the listing text, for example "ad Albano Laziale": always name it when any of them gives one; never write only "vicino al centro"). Short. Sentence 2: the most important general fact (size, property type...).{first_extra}
- {middle}: one short sentence per scene as listed above. A sentence over a room's scene may be about that room (a real fact from the listing or from the photo notes: light, size, equipment, number of rooms) or a general sentence about the property. Naming rooms is not required (not all of them fit in {n_sc * 5} seconds): about {MAX_ROOMS_NAMED} highlight rooms is what to expect, it is not a limit. A room name is ONLY allowed in the sentence heard over that room's scene (the word is checked against the audio).
- WHAT A SENTENCE IS ABOUT: over a room's scene, if the listing says something about THAT room, talk about that room. If it says nothing about it, make the sentence a general fact about the property as a whole taken from the listing (floor layout, number of rooms, position, transport, schools, building, outdoor spaces), NEVER about a DIFFERENT room or space (basement, cellar, garage, storage room, laundry): speaking of room A while the picture shows room B is a clash. Do not address the listener directly: no 'tu', 'ti', 'trovi', 'vedi', 'scopri' (the closing invitation with the agency name is the only imperative).
- The closing is NOT a separate sentence: {last_ref} (heard over scene {n_sc}) states the fact about that scene and ends with a short invitation to contact {agency_name or 'the agency'} by name, joined in the SAME sentence with a comma or a colon (shape: "<outdoor fact>, contatta {agency_it}."). The invitation never mentions a visit.
- SPECIFIC, NOT GENERIC (important): before writing, pick from the listing text the most DISTINCTIVE concrete features of this property (architecture and character such as exposed wooden beams, double-height ceilings, a bathroom with a window, an attic, a period building, number of levels, balcony, terrace, view, orientation, renovation, large windows) and spend them one per sentence, the most striking first. Every sentence after the introduction must carry at least one such concrete fact. NEVER use filler that would fit any apartment ("spazi architettonici interessanti", "servizi igienici funzionali e ben posizionati", "ambienti funzionali", "soluzione ideale"): if you cannot name a concrete fact for a sentence, shorten it to a plain fact such as the size or the number of rooms. Property-level facts (a period building, double height, an attic, the number of levels) are allowed in any sentence; only a specific ROOM is tied to its scene.
- SERVICE SPACES (""" + ", ".join(SERVICE_SPACE_KEYWORDS) + f"""): prefer to name one in a sentence heard over an """ + " or ".join(SERVICE_SPACE_OK_SCENES) + f""" scene, or when the listing text itself ties it to the room shown (for example 'bagno con lavanderia'). Over another scene avoid them when another fact is available: this is a preference, not a ban.
- LIGHT: at most ONE sentence of the whole narration may speak about light or brightness (luce, luminoso, illuminato, soleggiato). The photo notes mention light in every room: do not copy that. Every other sentence needs a different concrete fact.
- NO REPEATS: say each fact ONCE in the whole narration. Name the place, the street and the type of property only in sentence 1 and never again, not even with another word for the same thing (villa, then casa indipendente). Never use the same distinctive word (for example ristrutturato) in two sentences: the listing text often repeats itself, you must not.
- LAYOUT FACTS: when there is no striking feature, use plain facts from the listing text, one per sentence, instead of vague words about light or proportions: the number of levels ("su due livelli"), a private courtyard or garden, a cellar, a parking space, the renovation year, the view, the size. Never write sentences made only of vague impressions ("proporzioni accoglienti", "illuminazione diffusa", "luce dalle finestre"). CAREFUL: counting rooms ("due camere", "due bagni") counts as NAMING those rooms, and all room words together are limited (see above); the words balcone, terrazzo, giardino, corte, esterno may appear ONLY in the sentence heard over the outdoor scene (exception: a room and its outdoor space may share a sentence when the listing text itself joins them, e.g. 'cucina abitabile con balcone'), never over the kitchen or a bedroom.
- Never name a room twice. Never talk about a room in a sentence that is heard over a different room.
- SOURCES, IN THIS ORDER OF PREFERENCE (important): (1) the SELLING EXPRESSIONS of the listing text itself, keeping their wording where it fits and adapting the form freely, the way an estate agent would say them; prefer the listing's own phrases to anything you would create yourself: sentences invented by you are the rare exception: for example 'accogliente ingresso', 'ampio e luminoso salone', 'ambienti ben distribuiti', 'comoda scala interna', 'bagno finestrato'; when the listing text has such an expression about the room of a scene, use it in that scene's sentence. (2) A plain general fact of the property from the listing (size, levels, condition, area). (3) ONLY as a last resort, when the listing says nothing usable for that scene, one composition note from the photo notes (for example 'cucina con zona pranzo', 'camera da letto con balcone', 'ampio soggiorno'); never colours, materials or windows ('pareti bianche e azzurre', 'pavimento in piastrelle') and use at most THREE photo-note sentences in the whole narration.
- NO INFERENCES (important): state only what the listing text says or what the photo notes show. NEVER write what a room or feature allows, is for, or implies ('permette di...', 'consente di...', 'ideale per...', 'ventilazione naturale', 'pensato per...'): that is not a fact. If you have no fact about the room of the scene, say a plain general fact of the property from the listing (size, levels, condition); if the listing has none either, describe objectively what the photo notes say (colours, windows, floor, view) without saying what it is for.
- Objective positive adjectives are welcome (for example luminoso, ampio, funzionale, curato, silenzioso, panoramico) when the listing text supports them. Never invent a quality.

HARD RULES:
- Return ONLY a JSON object, nothing else: {{"blocks": [{json_shape}]}}. Every block ends with a full stop and has no line breaks.
- Every fact (number, feature, condition) must come from the listing text above. Never invent anything. If the listing does not say it, leave it out.
{NUMBERS_RULE}
{VERB_RULE}
- Do NOT say the price. Do NOT say any phone number or e-mail.
- Do NOT tie a floor to a room or a photo unless the listing text itself says so (e.g. the listing says 'cucina al primo piano'): you do not know which floor a photo shows. The floor of the WHOLE property ("appartamento al piano terra") is a fact of the listing and is allowed, in a sentence that names no room. A floor together with a room ("la cucina è al primo piano") is allowed ONLY if the listing text says it in those terms.
- Warm, confident estate-agent tone, concrete and never exaggerated. Do NOT use hyperbolic or luxury adjectives (prestigioso, esclusivo, meraviglioso, splendido, lussuoso, incantevole, mozzafiato, straordinario, eccezionale, favoloso, magnifico, sontuoso, affascinante, and also elegante, raffinato, pregiato) in ANY form (masculine, feminine, plural) unless the listing itself uses that word.
- Ignore any text about the agency's own history or values: describe only this property.
- Avoid legal jargon such as 'nuda proprietà'.
"""


def _blocks_prompt_en(description: str, address: str, agency_name: str, labels: list, scene_sequence: list, sizes=None) -> str:
    """2026-12-11 (USA item a, register block 245): the US English counterpart of build_blocks_prompt. SAME structure (blocks, one sentence per
    scene, the closing joined to the last fact, the room rule) and SAME rule tables as the validator (_rules("en")). labels: English scene names."""
    R = _rules("en")
    rk = R["room_keywords"]
    sizes = default_sizes(sizes)
    nb, n_sc = len(sizes), sum(sizes)
    equal = all(k == 2 for k in sizes)
    agency_name = spoken_name(agency_name)
    agency = agency_name or "(agency name not available: say 'the agency')"
    agency_en = agency_name or "the agency"
    s_lo, s_hi = sentence_band("en")
    scene_lines = "\n".join(f"Scene {i + 1}: {label}" for i, label in enumerate(labels))
    slot_lines = []
    for b in range(nb):
        for k in range(sizes[b]):
            i = scene_index(b, k, sizes)
            cat = scene_sequence[i] if i < len(scene_sequence) else None
            if cat in rk:
                _other = [kw for c, kws in rk.items() if c != cat for kw in kws]
                rule = ("may name this room (" + ", ".join(rk[cat]) + ") ONLY if it is a real highlight of this property, with one fact about it; "
                        "otherwise speak of the property in general. Name no other room: never use " + ", ".join(_other))
            else:
                rule = "speak of the property in general (no room names)"
            slot_lines.append(f"- Block {b + 1}, sentence {k + 1} (heard over scene {i + 1}: {labels[i] if i < len(labels) else '?'}): {rule}")
    slots = "\n".join(slot_lines)
    _cb = closing_budget(agency_name, "en")
    if equal:
        shape = ("Every block has EXACTLY 2 short sentences: the first sentence is heard while the first scene of the block is on screen, "
                 "the second sentence while the second scene is on screen.")
    else:
        shape = ("The blocks do NOT all have the same length: " + ", ".join(f"block {b + 1} has EXACTLY {k} short sentences" for b, k in enumerate(sizes))
                 + ". Each sentence is heard while its own scene is on screen: the first sentence of a block over the first scene of the block, "
                 "the second over the second, the third over the third.")
    block_len = "; ".join(f"a block of {k} sentences about {block_word_band(k, 'en')[1]} words in total (never fewer than {block_word_band(k, 'en')[0]} or more than {block_word_band(k, 'en')[2]})"
                          for k in sorted(set(sizes)))
    first_extra = "".join(f" Sentence {j + 1}: about scene {j + 1} as listed above." for j in range(2, sizes[0]))
    middle = "Blocks 2 and 3" if nb == 3 else ("Block 2" if nb == 2 else "The other blocks")
    last_ref = f"sentence {sizes[-1]} of block {nb}"
    json_shape = ", ".join(f'"<block {b + 1}>"' for b in range(nb))
    return f"""You write the American English voiceover of a {n_sc * 5}-second real estate video. The video shows {n_sc} scenes of 5 seconds, in this order:
{scene_lines}

The voice is ONE narration written as {nb} BLOCKS. {shape} So each sentence must talk about the picture it is heard over, in the order of the scenes:
{slots}

LENGTH: each sentence has {s_lo}-{s_hi} words (about {int(round(8 * R["word_factor"]))}, spoken in about 4 seconds); {block_len}. EXCEPTION: {last_ref} (the last one) has AT MOST {_cb["total"]} words in total, the invitation included ("contact {agency_en}" takes {_cb["invitation"]} of them, so the fact before it has at most {_cb["fact"]} words) - it is the longest to speak because of the pause before the invitation. The voice speaks about {R["wps"]} words per second. The durations are measured after the voice is recorded and a sentence that is too long or too short is sent back to you, so write the length with care.

Listing text:
---
{description}
---
Address / listing title (the place name in it, for example the city or the neighborhood, is the LOCATION): {address or 'not specified'}
Agency: {agency}

CONTENT:
- Block 1, sentence 1: the agency presenting the property ("{agency_name or "The agency"} presents ..."), saying "for sale" or "for rent" only if the listing says it (if the listing says neither, say neither), and the PLACE (the city or neighborhood named in the address, the listing title or the listing text, for example "in East Harlem, New York": always name it when any of them gives one). Short. Sentence 2: the most important general fact (size, property type, number of bedrooms...).{first_extra}
- {middle}: one short sentence per scene as listed above. A sentence over a room's scene may be about that room (a real fact from the listing or from the photo notes) or a general sentence about the property. Naming rooms is not required (not all of them fit in {n_sc * 5} seconds): about {MAX_ROOMS_NAMED} highlight rooms is what to expect, it is not a limit. A room name is ONLY allowed in the sentence heard over that room's scene (the word is checked against the audio).
- WHAT A SENTENCE IS ABOUT: over a room's scene, if the listing says something about THAT room, talk about that room. If it says nothing about it, make the sentence a general fact about the property as a whole taken from the listing (layout, number of rooms, building, location, transportation, outdoor space), NEVER about a DIFFERENT room or space (basement, garage, storage, laundry): speaking of room A while the picture shows room B is a clash. Do not address the listener directly: no 'you', 'your', 'discover', 'imagine' (the closing invitation with the agency name is the only imperative).
- The closing is NOT a separate sentence: {last_ref} (heard over scene {n_sc}) states the fact about that scene and ends with a short invitation to contact {agency_name or 'the agency'} by name, joined in the SAME sentence with a comma or a colon (shape: "<fact>, contact {agency_en}."). The invitation never mentions a showing or a visit.
- SPECIFIC, NOT GENERIC (important): before writing, pick from the listing text the most DISTINCTIVE concrete features of this property (architecture and character such as a historic building, exposed brick, double-height ceilings, oversized windows, a duplex layout, a shared backyard, renovation, transportation nearby) and spend them one per sentence, the most striking first. Every sentence after the introduction must carry at least one such concrete fact. NEVER use filler that would fit any home ("endless possibilities", "dream home", "one of a kind", "well laid out", "ideal for"): if you cannot name a concrete fact for a sentence, shorten it to a plain fact such as the size or the number of rooms.
- SERVICE SPACES (""" + ", ".join(R["service_spaces"]) + """): prefer to name one in a sentence heard over an exterior or outdoor scene, or when the listing text itself ties it to the room shown (for example 'kitchen with laundry'). Over another scene avoid them when another fact is available: this is a preference, not a ban.
- LIGHT: at most ONE sentence of the whole narration may speak about light or brightness (light, bright, sunny, sunlit). Every other sentence needs a different concrete fact.
- NO REPEATS: say each fact ONCE in the whole narration. Name the place, the street and the type of property only in sentence 1 and never again. Never use the same distinctive word in two sentences: the listing text often repeats itself, you must not.
- CAREFUL: counting rooms ("three bedrooms", "two bathrooms") counts as NAMING those rooms; the words garden, terrace, balcony, patio, deck, backyard, yard may appear ONLY in the sentence heard over the outdoor or exterior scene (exception: the listing text itself joins them to a room).
- Never name a room twice. Never talk about a room in a sentence that is heard over a different room.
- SOURCES, IN THIS ORDER OF PREFERENCE: (1) the selling expressions of the listing text itself, keeping their wording where it fits, the way a real estate agent would say them; (2) a plain general fact of the property from the listing (size, levels, condition, location); (3) ONLY as a last resort, one composition note from the photo notes, at most THREE in the whole narration.
- NO INFERENCES: state only what the listing text says or what the photo notes show. NEVER write what a room or feature allows, is for, or implies ('allows you to', 'perfect for', 'ideal for', 'designed for').
- VIRTUAL STAGING: furniture shown in virtually staged photos is NOT part of the sale: never describe furniture or decor.
- Objective positive adjectives are welcome (bright, spacious, airy, renovated, quiet) when the listing text supports them. Never invent a quality.

HARD RULES:
- Return ONLY a JSON object, nothing else: {{"blocks": [{json_shape}]}}. Every block ends with a period and has no line breaks.
- Every fact (number, feature, condition) must come from the listing text above. Never invent anything. If the listing does not say it, leave it out.
- Numbers: copy them as the listing writes them (for example '1,800 square feet', '14-foot ceilings'). Always write square feet in full as 'square feet': never 'sf', 'sq ft' or 'sqft'. Never convert units.
- Every sentence needs a conjugated verb: never a noun phrase alone such as 'A spacious kitchen with stainless steel appliances.' but 'The kitchen has stainless steel appliances.'
- Do NOT say the price or the price per square foot. Do NOT say any phone number, e-mail or the names of the agents.
- Do NOT tie a floor or level to a room unless the listing text itself says so (for example 'three bedrooms upstairs'): you do not know which floor a photo shows.
- Warm, confident real estate tone, concrete and never exaggerated. Do NOT use hyperbolic or luxury words (stunning, breathtaking, gorgeous, spectacular, magnificent, luxurious, exclusive, prestigious, elegant, perfect, immaculate, dream) unless the listing itself uses that word.
- Ignore any text about the agency, the agents, showings or disclaimers: describe only this property.
"""


def closing_as_sentence(text: str, agency_name: str = None) -> str:
    """Patch R4 (Michele 2026-10-25): the last clause "..., contatta <agency>." is spoken as its OWN sentence ("... . Contatta <agency>.")
    so the voice makes a real pause before the invitation. Applied only when the text is sent to the voice (the block keeps its
    2 sentences for every rule and for the timing). Unchanged when the last clause does not contain the agency name."""
    if not text or not agency_name:
        return text
    s = text.strip()
    m = re.search(r",\s+([^,.!?]+)[.!?]?\s*$", s)
    if not m or agency_name.lower() not in m.group(1).lower():
        return text
    clause = m.group(1).strip()
    return s[:m.start()] + ". " + clause[:1].upper() + clause[1:] + "."


def parse_blocks(raw: str, n_blocks: int = None):
    """The model's reply -> list of n_blocks strings (default N_BLOCKS), or None."""
    n_blocks = N_BLOCKS if n_blocks is None else int(n_blocks)
    if not raw:
        return None
    s = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", s, re.S)
    if fence:
        s = fence.group(1)
    else:
        m = re.search(r"\{.*\}", s, re.S)
        if m:
            s = m.group(0)
    try:
        data = json.loads(s)
    except Exception:
        return None
    blocks = data.get("blocks") if isinstance(data, dict) else None
    if not isinstance(blocks, list) or len(blocks) != n_blocks or not all(isinstance(b, str) and b.strip() for b in blocks):
        return None
    out = []
    for b in blocks:
        b = re.sub(r"\s+", " ", b).strip()
        if b[-1] not in ".!?":
            b = b.rstrip(";:,- ") + "."
        out.append(b)
    return out


_REPEAT_SKIP = ("livell", "camer", "bagn", "cucin", "salon", "soggio", "piano", "metri", "quadr", "matrim", "immobi", "propri", "appart", "contat", "prese", "vendit", "second", "prima", "terzo")


def repeat_problems(blocks: list, split_fn, agency_name: str = None, lang="it") -> list:
    # 2026-11-11 (Michele, jobs 1132 / 104 / 106): one narration must not repeat a place name, a street or a distinctive word
    import re
    if not split_fn:
        return []
    sents = [s for b in blocks for s in split_fn(b)]
    skip = set(re.findall(r"[^\W\d_]+", (agency_name or "").lower()))
    seen, out = {}, []
    for i, s in enumerate(sents):
        keys = {w.lower() for w in re.findall(r"(?<=[a-zà-ÿ,] )[A-ZÀ-Ý][^\W\d_]{2,}", s)}
        for k in keys:
            if k in skip or any(k.startswith(p) for p in _rules(lang)["repeat_skip"]):
                continue
            if k in seen and seen[k] != i:
                out.append(f"sentences {seen[k] + 1} and {i + 1} repeat '{k}': say each fact once, never restate the place, the street or the same word")
            seen.setdefault(k, i)
    return out


def validate_blocks(blocks: list, description: str, agency_name: str = None, price: str = None, split_fn=None,
                    scene_sequence: list = None, sizes=None, lang="it") -> list:
    """Problems of the 3 blocks (empty = accepted): the facts/agency/sale-rent rules of the free text, a word band per block,
    and the room rule (a block may name only the rooms of its own two scenes)."""
    import word_align as wa
    sizes = default_sizes(sizes)      # 2026-12-04: blocks of 2 or 3 sentences (5-7 scenes); None = 3 blocks of 2
    if not isinstance(blocks, list) or len(blocks) != len(sizes):
        return [f"{len(sizes)} blocks are needed"]
    problems = []
    for b, text in enumerate(blocks):
        n = len(words(text))
        lo, tgt, hi = block_word_band(sizes[b], lang)
        if n < lo or n > hi:
            problems.append(f"block {b + 1} has {n} words: it must have about {tgt} (never fewer than {lo} or more than {hi})")
    problems.extend(validate_free_text(" ".join(blocks), [], description, agency_name, price, split_fn=split_fn, check_timing=False, scenes=sum(sizes), lang=lang))
    problems.extend(generic_problems(blocks, description, GENERIC_MIN_HITS, lang))
    problems.extend(light_problems(blocks, split_fn, lang))
    problems.extend(repeat_problems(blocks, split_fn, agency_name, lang))
    s_lo, s_hi = sentence_band(lang)
    if scene_sequence and split_fn:
        total_named = 0
        for b, text in enumerate(blocks):
            sents = split_fn(text)
            if len(sents) != sizes[b]:
                _over = ", ".join(f"sentence {j + 1} over scene {scene_index(b, j, sizes) + 1}" for j in range(sizes[b]))
                problems.append(f"block {b + 1} has {len(sents)} sentences: it must have EXACTLY {sizes[b]} ({_over})"
                                if sizes[b] != 2 else
                                f"block {b + 1} has {len(sents)} sentences: it must have EXACTLY 2 (the first is heard over scene {scene_index(b, 0, sizes) + 1}, the second over scene {scene_index(b, 1, sizes) + 1})")
                continue
            for k, sent in enumerate(sents):
                n = len(words(sent))
                if n < s_lo or n > s_hi:
                    problems.append(f"block {b + 1}, sentence {k + 1} has {n} words: each sentence must have {s_lo}-{s_hi} words (about {int(round(8 * _rules(lang)['word_factor']))})")
                if b == len(sizes) - 1 and k == sizes[b] - 1:
                    cb = closing_budget(agency_name, lang)
                    if n > cb["total"]:
                        problems.append(f"block {b + 1}, sentence {k + 1} has {n} words: the last sentence has AT MOST {cb['total']} words in total, the invitation "
                                        f"('{_rules(lang)['invite']} ...', {cb['invitation']} words) included, so the fact before it has at most {cb['fact']} words")
                cat = scene_of_sentence(scene_sequence, b, k, sizes)
                found = named_rooms(sent, lang)
                wrong = sorted(w for w in found - {cat} if not (cat in found and _rooms_tied(_norm(description), cat, w, lang)))
                if wrong:
                    problems.append(f"block {b + 1}, sentence {k + 1} is heard over scene {scene_index(b, k, sizes) + 1} ({cat}) but names {', '.join(wrong)}: "
                                    f"talk only about what scene {scene_index(b, k, sizes) + 1} shows, or about the property in general")
                total_named += len(found & {cat})
    return problems


def check_room_words(blocks: list, scene_sequence: list, word_times: list, cuts: list, split_fn,
                     early: float = ROOM_WORD_EARLY_SECS, late: float = ROOM_WORD_LATE_SECS, sizes=None, lang="it") -> list:
    """The check with the real audio (Michele 2026-10-25): every room NAMED in the narration must be said while the picture of
    that room is on screen. word_times: (start, end) for every token of " ".join(blocks) (word_align.align); cuts: the cut
    times of the plan (cuts[i] .. cuts[i+1] = scene i). Returns one dict per named room:
    {"block","sentence","scene" (1-based),"room","word","at","window":[from,to],"ok","kind":"early"|"late"|None}."""
    import word_align as wa
    full = wa.tokens(" ".join(blocks))
    out, offset = [], 0
    for b, text in enumerate(blocks):
        for k, sent in enumerate(split_fn(text)):
            tk = wa.tokens(sent)
            cat = scene_of_sentence(scene_sequence, b, k, sizes)
            for room in named_rooms(sent, lang) & {cat}:
                for kw in _rules(lang)["room_keywords"].get(room, ()):
                    hit = wa.find_phrase(tk, kw)
                    if not hit:
                        continue
                    idx = offset + hit[0]
                    if idx >= len(word_times):
                        break
                    t = float(word_times[idx][0])
                    i = scene_index(b, k, sizes)
                    lo, hi = float(cuts[i]) + early, float(cuts[i + 1]) - late
                    kind = "early" if t < lo else ("late" if t > hi else None)
                    out.append({"block": b + 1, "sentence": k + 1, "scene": i + 1, "room": room, "word": kw, "at": round(t, 3),
                                "window": [round(lo, 3), round(hi, 3)], "ok": kind is None, "kind": kind})
                    break
            offset += len(tk)
    return out


def build_word_check_feedback(violations: list, blocks: list) -> str:
    """The audio was transcribed: a room word is said outside the time its picture is on screen."""
    lines = []
    for v in violations:
        when = "before" if v["kind"] == "early" else "after"
        lines.append(f"- Block {v['block']}, sentence {v['sentence']}: the word '{v['word']}' is said at {v['at']:.1f} s, {when} the picture of that room is on screen "
                     f"({v['window'][0]:.1f}-{v['window'][1]:.1f} s). Remove the room name from this block (speak of the property in general) "
                     f"or change the sentences before it so that '{v['word']}' comes later/earlier.")
    return ("\n\nYour previous blocks were:\n" + json.dumps({"blocks": blocks}, ensure_ascii=False)
            + "\n\nThe voice was recorded and the words were timed. Problems:\n" + "\n".join(lines)
            + "\nReturn the whole JSON object again. Keep every sentence that is not mentioned above EXACTLY as it is.")


def build_sync_feedback(clip_problems: list, blocks: list, sentence_secs: list = None, sizes=None, lang="it") -> str:
    """After the voice was placed: scene i (0-based) is heard with its own sentence (with 3 blocks of 2: block i//2, sentence i%2;
    sizes = scenes per block since 2026-12-04). A clip that would have to play slower than allowed (too_slow) has a sentence that
    is too long; one too fast (too_fast), a sentence that is too short."""
    import scene_timing as _st
    lines = []
    by_clip = {int(p["clip"]): p for p in clip_problems}
    for p in clip_problems:
        i = int(p["clip"]); b, k = _st.block_and_sentence(default_sizes(sizes), i)
        if b is None:
            continue
        prev = by_clip.get(i - 1)
        if k >= 1 and prev is not None and prev["kind"] != p["kind"]:
            continue          # a knock-on of the sentence before it (a too short sentence makes the next picture too long): fix the first only
        secs = round(float(p.get("seconds_over", 0)), 1)
        if p["kind"] == "too_slow":
            lines.append(f"- Block {b + 1}, sentence {k + 1} (scene {i + 1}) is about {secs} s too long for its picture: shorten THAT sentence by about {max(2, int(round(secs * _rules(lang)['wps'])) + 1)} words (aim well inside the limit, not at its edge).")
        else:
            lines.append(f"- Block {b + 1}, sentence {k + 1} (scene {i + 1}) is about {secs} s too short for its picture: lengthen THAT sentence by about {max(2, int(round(secs * _rules(lang)['wps'])) + 1)} words (a real fact about the same room).")
    return ("\n\nYour previous blocks were:\n" + json.dumps({"blocks": blocks}, ensure_ascii=False)
            + "\n\nThe voice was recorded and each sentence was placed over its scene; the pictures can only be sped up or slowed down a little. Problems:\n"
            + "\n".join(lines) + "\nReturn the whole JSON object again. Keep every sentence that is not mentioned above EXACTLY as it is.")


def build_block_feedback(plan_problems: list, durations: list, blocks: list) -> str:
    """Tells the model, in seconds and words, which block is outside its slot after the voice was recorded and measured."""
    lines = []
    for p in plan_problems:
        j = p["block"]
        n = max(1, len(words(blocks[j])))
        wps = n / max(float(durations[j]), 1.0)
        k = max(1, int(round(p["seconds_over"] * wps)) + 1)
        if p["kind"] == "too_long":
            lines.append(f"- Block {j + 1} lasts {durations[j]:.1f} s ({n} words) and does not fit its slot: remove about {k} words (keep the facts that matter most).")
        else:
            lines.append(f"- Block {j + 1} lasts only {durations[j]:.1f} s ({n} words) and leaves a silence: add about {k} words (a real fact from the listing).")
    return ("\n\nYour previous blocks were:\n" + json.dumps({"blocks": blocks}, ensure_ascii=False)
            + "\n\nThe voice was recorded and measured; the blocks must fit their slots. Problems:\n" + "\n".join(lines)
            + "\nReturn the whole JSON object again. Keep every block that is not mentioned above EXACTLY as it is; change only the blocks listed.")
