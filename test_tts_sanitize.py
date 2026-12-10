import re
"""2026-10-12: text sent to TTS must be SSML-safe ('&' in an agency name broke every job of that agency)."""
import os, sys, types, tempfile, base64, json
import xml.etree.ElementTree as ET
sys.path.insert(0, os.getcwd())
try:
    import pydub  # noqa
except Exception:
    pd = types.ModuleType("pydub")
    class AudioSegment:
        @staticmethod
        def from_mp3(p): raise RuntimeError("stub")
        @staticmethod
        def silent(duration=0): return None
    pd.AudioSegment = AudioSegment; sys.modules["pydub"] = pd
os.chdir(tempfile.mkdtemp()); sys.path.insert(0, os.environ.get("PVS_SRC", ""))
import voice_generation as vg

fails = []; total = 0
def check(name, cond, extra=""):
    global total
    total += 1
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))
    if not cond: fails.append(name)

sent = {}
class R:
    status_code = 200; content = b"abc"; text = ""
    def json(self): return {"audioContent": base64.b64encode(b"abc").decode()}
def fake_post(url, json=None, headers=None, **kw):
    sent["json"] = json; sent["url"] = url
    return R()
vg.requests.post = fake_post

TEXT = "Böhm & Müller Roma presenta un trilocale in vendita. Contattate Böhm & Müller per informazioni."   # 2026-11-20: a name the global pronunciation rules do not touch (Engel & Völkers is rewritten on purpose)

# Google (SSML)
vg.TTS_PROVIDER = "google"; os.environ["GOOGLE_TTS_API_KEY"] = "k"
ok = vg.generate_speech(TEXT, os.path.join(os.getcwd(), "o.mp3"), voice_id="it-IT-Chirp3-HD-Leda")
ssml = sent["json"]["input"]["ssml"]
try:
    ET.fromstring(ssml); valid = True
except Exception as e:
    valid = False
check("G1 google: request succeeds", ok is True)
check("G2 google: SSML is well-formed XML with '&' in the agency name", valid, ssml[:120])
check("G3 google: '&' spoken as 'e', accents kept", "Böhm e Müller Roma" in ssml and "&" not in ssml, ssml[:120])
check("G4 google: break tags still present", "<break" in ssml)
sent.clear()
vg.generate_speech("Prezzo <ottimo> & vista.\nSecondo paragrafo.", os.path.join(os.getcwd(), "o2.mp3"), voice_id="it-IT-Chirp3-HD-Leda")
try:
    ET.fromstring(sent["json"]["input"]["ssml"]); v2 = True
except Exception:
    v2 = False
check("G5 google: '<' '>' in the text do not break the SSML", v2, sent["json"]["input"]["ssml"][:150])

# ElevenLabs (text with break tags)
vg.TTS_PROVIDER = "elevenlabs"; os.environ["ELEVENLABS_API_KEY"] = "k"
sent.clear()
vg.generate_speech(TEXT, os.path.join(os.getcwd(), "o3.mp3"), voice_id="abc123")
t = sent["json"]["text"]
check("E1 elevenlabs: no '&', 'e' spoken, break tags kept", "&" not in t and "Böhm e Müller" in t and "<break" in t, t[:120])

# plain text is untouched
check("P1 plain text unchanged", vg.sanitize_for_tts("Appartamento luminoso, ampio. L'agenzia vi aspetta.") == "Appartamento luminoso, ampio. L'agenzia vi aspetta.")
check("P2 no double spaces, newlines kept", vg.sanitize_for_tts("A & B\nC  D") == "A e B\nC D", repr(vg.sanitize_for_tts("A & B\nC  D")))
check("P3 '&' glued to words", vg.sanitize_for_tts("Re/Max&Co") == "Re/Max e Co")

# units (2026-10-25)
U = vg.sanitize_for_tts
check("U1 'mq. 60' -> '60 metri quadri' (no stop after the abbreviation)", U("Il giardino terrazzato di mq. 60, contatta Gallo.") == "Il giardino terrazzato di 60 metri quadri, contatta Gallo.", U("Il giardino terrazzato di mq. 60, contatta Gallo."))
check("U2 '80 mq,' ", U("Appartamento di 80 mq, luminoso.") == "Appartamento di 80 metri quadri, luminoso.", U("Appartamento di 80 mq, luminoso."))
check("U3 '80mq' and '80 m2' and '80 m²'", U("80mq e 80 m2 e 80 m²") == "80 metri quadri e 80 metri quadri e 80 metri quadri", U("80mq e 80 m2 e 80 m²"))
check("U4 sentence-final '60 mq.' keeps its full stop", U("Sono 60 mq. Il bagno è nuovo.") == "Sono 60 metri quadri. Il bagno è nuovo.", U("Sono 60 mq. Il bagno è nuovo."))
check("U5 'metri quadrati' -> 'metri quadri'", U("Un attico di 120 metri quadrati.") == "Un attico di 120 metri quadri.", U("Un attico di 120 metri quadrati."))
check("U6 decimals", U("di 62,5 mq") == "di 62,5 metri quadri", U("di 62,5 mq"))
check("U7 unrelated words untouched", U("Il mqtt e il m2x restano, come 'camera 2'.") == "Il mqtt e il m2x restano, come 'camera 2'.", U("Il mqtt e il m2x restano, come 'camera 2'."))
check("U8 bare 'mq'", U("una superficie in mq totali") == "una superficie in metri quadri totali", U("una superficie in mq totali"))
import scene_script as _ss
_cnt = sum(1 for f, a in ((_ss.build_prompt, ("d", "a", "Gallo", ["x"] * 6)), (_ss.build_anchored_prompt, ("d", "a", "Gallo", ["x"] * 6))) if _ss.NUMBERS_RULE in f(*a))
check("U9 the two older prompts use the shared NUMBERS_RULE", _cnt == 2, str(_cnt))
check("U10 the blocks prompt uses it too", _ss.NUMBERS_RULE in _ss.build_blocks_prompt("d", "a", "Gallo", ["x"] * 6, list(range(6))))
check("U11 zero decimals are never spoken (real job da983c2e: '110,00')", U("Misura 110,00 metri quadri, poi 110.00 mq e 12,0 mq") == "Misura 110 metri quadri, poi 110 metri quadri e 12 metri quadri", U("Misura 110,00 metri quadri, poi 110.00 mq e 12,0 mq"))
check("U12 thousands and real decimals untouched", U("1.000 e 1.050 e 2,50 e 100,000") == "1.000 e 1.050 e 2,50 e 100,000", U("1.000 e 1.050 e 2,50 e 100,000"))
check("U13 the shared prompt rule says it", "decimal part made of zeros" in _ss.NUMBERS_RULE)
# 2026-12-10 (14d49346, Michele: "1,5 [PAUSA] vani"): half rooms said as an agent says them
for src, want in (("Le unità variano da 1,5 vani a 4 vani.", "Le unità variano da un vano e mezzo a 4 vani."),
                  ("Le unità variano da 1,5 a 4 vani, alcune su due livelli.", "Le unità variano da un vano e mezzo a 4 vani, alcune su due livelli."),
                  ("Un appartamento di 2,5 vani.", "Un appartamento di 2 vani e mezzo."),
                  ("Sono 3.5 locali.", "Sono 3 locali e mezzo."),
                  ("di 62,5 mq e 2,50 euro", "di 62,5 metri quadri e 2,50 euro")):
    check(f"U14 {src!r}", U(src) == want, U(src))
# 2026-12-10 (register 217, tools/exp_tts_pause.py on the production voice: "1.5 ettari" = two ~0.5 s pauses): a point decimal goes to the voice
# with the Italian comma, thousands untouched, "0,5 vani" -> "mezzo vano"
for src, want in (("Il giardino misura 1.5 ettari.", "Il giardino misura 1,5 ettari."), ("Costa 3.5 milioni.", "Costa 3,5 milioni."),
                  ("Sono 1.000 metri e 1.500 euro.", "Sono 1.000 metri e 1.500 euro."), ("Da 1.5 vani a 4 vani.", "Da un vano e mezzo a 4 vani."),
                  ("Un monolocale di 0,5 vani.", "Un monolocale di mezzo vano."),
                  ("Aperto alle 10.30, dal 12.10.2025.", "Aperto alle 10.30, dal 12.10.2025."), ("Costa 1.200.000 euro.", "Costa 1.200.000 euro.")):
    check(f"U15 {src!r}", U(src) == want, U(src))
import voice_generation as _vg, inspect as _in
_src = _in.getsource(_vg.generate_speech)
_pat = r"\.(?!(?<=\d\.)\d)"
check("U16 generate_speech puts no pause after a point BETWEEN two digits (same expression tested here)",
      _pat in _src and re.sub(_pat, "|", "Sono 1.000 metri. Poi 2.5 ettari. Fine.") == "Sono 1.000 metri| Poi 2.5 ettari| Fine|")
print(f"RESULT: {'ALL PASS' if not fails else 'FAILURES'} ({total - len(fails)}/{total})")
sys.exit(1 if fails else 0)
