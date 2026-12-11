"""test_en_narration.py - 2026-12-11 (USA item a, register block 245): English narration.
Part 1: the Italian path is UNCHANGED (prompts, block checks, agency text, voice text fixes compared with the code of main, on the real
narrations of the production jobs, read only). Part 2: the English rules. Pure: no network, no key, no cost.
Run: venv/bin/python test_en_narration.py"""
import os, sys, json, glob, subprocess, importlib.util, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("PVS_FACT_MASK_AGENCY", "1")
import scene_script as ss
import voice_generation as vg
import listing_scraper as ls
import partner_messages as pm
from narration import split_into_sentences as split

FAILS = 0
def check(name, cond, extra=""):
    global FAILS
    print(("PASS " if cond else "FAIL ") + name + ("" if cond or not extra else f"  -- {extra}"))
    FAILS += 0 if cond else 1

def main_module(name):
    src = subprocess.run(["git", "show", f"main:{name}.py"], capture_output=True, text=True, check=True).stdout
    d = tempfile.mkdtemp()
    path = os.path.join(d, f"{name}_main.py")
    open(path, "w").write(src)
    spec = importlib.util.spec_from_file_location(f"{name}_main", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

ssm = main_module("scene_script")
vgm = main_module("voice_generation")

# ---------------- Part 1: Italian unchanged
JOBS = "/var/www/property-video-studio/jobs"
real = []
for f in sorted(glob.glob(os.path.join(JOBS, "*", "job_meta.json"))):
    try:
        j = json.load(open(f))
    except Exception:
        continue
    tl = j.get("timeline") or {}
    blocks = [b.get("text") for b in (tl.get("blocks") or []) if isinstance(b, dict) and b.get("text")]
    seq = [s.get("category") for s in (j.get("scenes_config") or [])]
    if blocks and j.get("source_description") is not None:
        real.append((os.path.basename(os.path.dirname(f)), blocks, j.get("source_description") or "", seq, tl.get("block_sizes")))
check("IT0 real narrations found in production to compare (read only)", len(real) >= 10, len(real))

labels6 = ["facciata/esterno dell'edificio", "soggiorno", "cucina", "camere da letto", "bagni", "spazi esterni (giardino/terrazza)"]
seq6 = ["exterior", "living", "kitchen", "bedrooms", "bathrooms", "outdoor"]
same_prompt = True
for agency in (None, "Gial Immobiliare", "PVS DRYRUN"):
    for sizes, labels, seq in ((None, labels6, seq6), ([2, 3], labels6[:5], seq6[:5]), ([3, 2, 2], labels6 + ["cucina"], seq6 + ["kitchen"])):
        a = ss.build_blocks_prompt("Descrizione di prova, 120 mq, in vendita.", "Roma", agency, labels, seq, sizes)
        b = ssm.build_blocks_prompt("Descrizione di prova, 120 mq, in vendita.", "Roma", agency, labels, seq, sizes)
        same_prompt &= (a == b)
check("IT1 the Italian block prompt is identical to main (6, 5 and 7 scenes, with and without agency)", same_prompt)

diff = []
for jid, blocks, desc, seq, sizes in real:
    for agency in (None, "Agenzia Test"):
        a = ss.validate_blocks(blocks, desc, agency, None, split_fn=split, scene_sequence=seq, sizes=sizes)
        b = ssm.validate_blocks(blocks, desc, agency, None, split_fn=split, scene_sequence=seq, sizes=sizes)
        if a != b:
            diff.append(jid)
check(f"IT2 the Italian block checks give the same answer as main on {len(real)} real narrations (x2 agency cases)", not diff, diff[:5])

lsm_src = subprocess.run(["git", "show", "main:listing_scraper.py"], capture_output=True, text=True, check=True).stdout
import re as _re
_m = _re.search(r"_AGENCY_TEXT_RE = (re\.compile\(.*\))\n", lsm_src)
old_rx = eval(_m.group(1), {"re": _re})
diff_ag = []
for jid, blocks, desc, seq, sizes in real:
    a = ls.strip_agency_text(desc)
    parts = [x for blk in _re.split(r"\n\s*\n", desc) for x in _re.split(r"(?<=[.!?])\s+", blk.strip())]
    old_removed = [x for x in parts if old_rx.search(x)]
    if a[1] and a[1] != old_removed:
        diff_ag.append(jid)
check("IT3 the Italian agency-text removal uses the same rule as main (real listings)", not diff_ag and ls._AGENCY_TEXT_RE.pattern == old_rx.pattern, diff_ag[:5])

samples = ["Appartamento di 110,00 mq. 60 al piano 1.5 & box", "da 1,5 a 4 vani, mq 80, 3.5 milioni, alle 10.30", "Engel & Völkers presenta 60m2",
           "1.000 metri quadrati e 2,50 ettari"]
check("IT4 the Italian voice text fixes are identical to main (sanitize_for_tts / spoken_units)",
      all(vg.sanitize_for_tts(x) == vgm.sanitize_for_tts(x) and vg.spoken_units(x) == vgm.spoken_units(x) for x in samples))
check("IT5 an Italian or unknown voice is Italian; only en-* is English",
      vg.text_language("it-IT-Chirp3-HD-Aoede") == "it" and vg.text_language("") == "it" and vg.text_language(None) == "it"
      and vg.text_language("b8jhBTcGAq4kQGWmKprT") == "it" and vg.text_language("en-US-Chirp3-HD-Aoede") == "en")
check("IT6 partner messages: no language = Italian as before", pm.normalize_language(None) == "it" and pm.normalize_language("") == "it")

# ---------------- Part 2: English
check("EN1 English voices registered; the default English voice is Aoede; resolve_voice keeps an English voice",
      vg.voice_for_language("en") == "en-US-Chirp3-HD-Aoede" and "en-US" in vg.TTS_LANGUAGES
      and (vg.TTS_PROVIDER != "google" or vg.resolve_voice("en-US-Chirp3-HD-Charon") == "en-US-Chirp3-HD-Charon"))
check("EN2 English voice text: square feet spoken in full, & is 'and', no Italian comma",
      vg.sanitize_for_tts("1,800 sf duplex & 14 sq ft, 2.5 baths, 110.00 sqft", "en") == "1,800 square feet duplex and 14 square feet, 2.5 baths, 110 square feet")
desc = open("/home/pvsdev/data_keep/us_test_listing_1/description.txt").read() if os.path.exists("/home/pvsdev/data_keep/us_test_listing_1/description.txt") else \
    "Major Price Reduction 699,000! $388 price per square foot! Expansive 1800sf Duplex Loft in a Historic 1899 Schoolhouse Conversion. Upstairs, three bedrooms. Shared backyard. For immediate showings email Jane Doe at Example Realty. Please note that some pictures are virtually stage."
clean, removed = ls.strip_agency_text(desc, "en")
check("EN3 English agency text: the showing / agents sentence and the virtual-staging note are dropped, the property text kept",
      any("showings" in r for r in removed) and any("virtually" in r for r in removed) and "Schoolhouse" in clean and "showings" not in clean, removed)
check("EN4 English price detection: '$388 price per square foot' and 'Price Reduction 699,000' are prices, the 1800 square feet is not",
      ss._price_tokens(desc, "en") >= {"388", "699000"} and "1800" not in ss._price_tokens(desc, "en"))
lab = ls.scene_labels(seq6, "en")
p_en = ss.build_blocks_prompt(desc, "East Harlem, New York", "Example Realty", lab, seq6, None, lang="en")
check("EN5 the English prompt: American English, square feet, 'contact <agency>', English room words, no Italian instructions",
      "American English voiceover" in p_en and "square feet" in p_en and "contact Example Realty" in p_en and "living room" in p_en
      and "contatta" not in p_en and "metri quadri" not in p_en and "in vendita" not in p_en)
good = ["Example Realty presents a duplex loft for sale in East Harlem. The home offers about 1,800 square feet in an 1899 schoolhouse.",
        "The living room has soaring 14-foot ceilings and exposed brick. The open kitchen sits on the main floor of the loft.",
        "The building dates from 1899 and keeps its character. Residents share an expansive backyard, contact Example Realty."]
seqx = ["exterior", "exterior", "living", "kitchen", "exterior", "outdoor"]
pr = ss.validate_blocks(good, desc, "Example Realty", None, split_fn=split, scene_sequence=seqx, lang="en")
check("EN6 a correct English narration passes the English checks", not pr, pr)
bad_price = [good[0], good[1], "The price is now $699,000 for this home. Residents share an expansive backyard, contact Example Realty."]
check("EN7 the price is refused", any("price" in x for x in ss.validate_blocks(bad_price, desc, "Example Realty", None, split_fn=split, scene_sequence=seqx, lang="en")))
bad_room = [good[0], "The kitchen has soaring 14-foot ceilings and exposed brick. The open kitchen sits on the main floor of the loft.", good[2]]
check("EN8 a room named over another room's scene is refused (kitchen over the living room)",
      any("names kitchen" in x for x in ss.validate_blocks(bad_room, desc, "Example Realty", None, split_fn=split, scene_sequence=seqx, lang="en")))
bad_feat = [good[0], "The living room has soaring 14-foot ceilings and a fireplace. The open kitchen sits on the main floor of the loft.", good[2]]
check("EN9 a feature not in the listing is refused (fireplace)",
      any("fireplace" in x for x in ss.validate_blocks(bad_feat, desc, "Example Realty", None, split_fn=split, scene_sequence=seqx, lang="en")))
bad_gen = [good[0], "The living room offers endless possibilities for a dream home. The open kitchen sits on the main floor of the loft.", good[2]]
check("EN10 English filler is refused only when the listing does not use it itself ('dream home' is in this listing: allowed; 'well laid out' is not)",
      not any("generic" in x for x in ss.generic_problems(bad_gen, desc, 2, "en"))
      and any("generic" in x for x in ss.generic_problems(["A well laid out home with every comfort."], "A home.", 1, "en")))
bad_floor = [good[0], "The living room sits on the second floor of the loft. The open kitchen sits on the main floor of the loft.", good[2]]
_plain = "A duplex loft of 1,800 square feet with a living room, an open kitchen and a shared backyard, for sale. Built in 1899."
check("EN11 a floor tied to a room without the listing saying so is refused (and allowed when the listing ties them)",
      any("floor together with a room" in x for x in ss.validate_blocks(bad_floor, _plain, "Example Realty", None, split_fn=split, scene_sequence=seqx, lang="en"))
      and not any("floor together with a room" in x for x in ss.validate_blocks(bad_floor, desc, "Example Realty", None, split_fn=split, scene_sequence=seqx, lang="en")))
check("EN12 'for sale' only when the listing says it", ss.sale_rent_problems("example realty presents a home for sale", "a home.", "x", "en") != []
      and ss.sale_rent_problems("example realty presents a home for sale", "a home for sale.", "x", "en") == [])
check("EN13 English word bands are larger than the Italian ones (the English voice says more words per second)",
      ss.sentence_band("en")[1] > ss.sentence_band("it")[1] and ss.block_word_band(2, "en")[2] > ss.block_word_band(2)[2]
      and ss.sentence_band("it") == (ss.SENTENCE_MIN_WORDS, ss.SENTENCE_MAX_WORDS))
check("EN14 English room words are found; Italian ones are not counted in English", ss.named_rooms("The kitchen and the bathroom.", "en") == {"kitchen", "bathrooms"}
      and ss.named_rooms("La cucina.", "en") == set())
check("EN15 partner messages in English", pm.normalize_language("en") == "en" and pm.public_failure({"language": "en", "status": "failed"})["failure_message"].startswith("The video"))
src = open("listing_scraper.py").read()
check("EN16 an English job never falls back to the Italian narration modes", "no Italian fallback" in src and src.count('_vg.text_language(voice_id) == "en"') >= 2)
check("EN17 the block narration passes the language to the prompt, both checks, the audio word check and the speech recogniser",
      "build_blocks_prompt(description, address, agency_name, labels, scene_sequence, sizes, lang=lang)" in src and src.count("sizes=sizes, lang=lang)") >= 3
      and "transcribe_words(audio[\"audio_path\"], language=lang)" in src)
api = open("api_server.py").read()
check("EN18 the partner intake: language en -> English voice, English agency-text rule, 'Features:'",
      "_voice = _vg_l.voice_for_language(\"en\")" in api and "strip_agency_text(payload.description, _lang)" in api and '"\\n\\nFeatures: " if _lang == "en"' in api)

# review of block 245
_hoa = "Two-bedroom condo with common charges of $650 per month. Rentals allowed."
check("EN19 a US sale listing with 'per month' charges is NOT a rental; English never forces 'for sale' / 'for rent'",
      ss.sale_rent_problems("example realty presents a condo in harlem", _re.sub(r"\s+", " ", _hoa.lower()), "x", "en") == []
      and ss.sale_rent_problems("example realty presents a condo for rent", _hoa.lower(), "x", "en") != [])
check("EN20 Italian still requires 'in vendita' when the listing says vendita (unchanged)", ss.sale_rent_problems("agenzia presenta una casa", "casa in vendita", "x") != [])
check("EN21 an English request with an Italian or ElevenLabs voice gets the English voice", 'if _lang == "en" and _vg_l.text_language(_voice) != "en":' in api)
check("EN22 the operator voice menu keeps the Italian voices only", '{k: v for k, v in _vg.TTS_LANGUAGES.items() if k == "it-IT"}' in api)
from narration import split_into_sentences_en
check("EN23 English splitter: 'W. 125th St. Harlem' is not split; real sentence ends are",
      split_into_sentences_en("The loft is on W. 125th St. Harlem is close. It has two baths.") == ["The loft is on W. 125th St. Harlem is close.", "It has two baths."]
      and split("Prima frase. Seconda frase.") == ["Prima frase.", "Seconda frase."])
check("EN24 'Price reduced 10%' is not a price; 'on the hardwood floor' is not a floor; 'light fixtures' is not light; hill matches hills",
      "10" not in ss._price_tokens("Price reduced 10% this week.", "en") and not ss._EN["floor_re"].search("on the hardwood floor")
      and not ss._EN["light_re"].search("new light fixtures") and ss.view_problems("a view of the hill", "views of the hills", "en") == [])
print("test_en_narration FAILS", FAILS); sys.exit(1 if FAILS else 0)
