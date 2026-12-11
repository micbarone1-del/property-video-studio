"""Narration prompt names the place and uses layout facts (2026-11-02, job de90cbaf). No network. Run: python3 test_narration_place.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scene_script as ss
fails = 0
def check(n, c):
    global fails
    print(("PASS " if c else "FAIL ") + n); fails += 0 if c else 1
pr = ss.build_blocks_prompt("appartamento al piano terra, due bagni, corte esclusiva", "Appartamento Albano Laziale", "GIAL", ["salone", "cucina", "camera", "bagno", "corte", "esterno"],
                            ["living", "kitchen", "bedrooms", "bathrooms", "outdoor", "exterior"])
check("NP1 the address / title line is in the prompt", "Appartamento Albano Laziale" in pr)
check("NP2 the prompt demands the place in block 1 sentence 1", "PLACE" in pr and "never write only" in pr)
check("NP3 layout facts rule present", "LAYOUT FACTS" in pr)
check("NP4 the floor of the whole property is allowed, a floor tied to a room is not", "WHOLE property" in pr and "Do NOT tie a floor to a room" in pr)
check("NP4c the validator accepts a whole-property floor and rejects a floor with a room", not [x for x in ss._fact_problems("L'appartamento si trova al piano terra.", "s", "l'appartamento si trova al piano terra.", "appartamento al piano terra", set(), set()) if "floor" in x]
      and [x for x in ss._fact_problems("La cucina si trova al piano terra.", "s", "la cucina si trova al piano terra.", "appartamento al piano terra", set(), set()) if "floor" in x])
check("NP4b layout facts warn that counting rooms names them and outdoor words belong to the outdoor scene", "counts as NAMING" in pr and "ONLY in the sentence heard over the outdoor scene" in pr)
bad = ["Lo spazio luminoso si trova vicino al centro.", "Gli ambienti mantengono proporzioni accoglienti e ben definite.", "La cucina riceve luce naturale dalle finestre.", "Ampie finestre con illuminazione diffusa."]
check("NP5 the four vague sentences of de90cbaf are rejected", all(ss.generic_problems([b]) for b in bad))
check("NP6 a concrete sentence passes", not ss.generic_problems(["Due bagni e una corte ad uso esclusivo al piano terra."]))
import re as _re
_split = lambda t: [x for x in _re.split(r"(?<=[.!?])\s+", t.strip()) if x]
b3 = ["Villa su due livelli. Gli ambienti sono luminosi e ben organizzati.", "Le camere hanno luce naturale abbondante. Il bagno ha una finestra con luce naturale.", "Il giardino misura 150 metri quadri. Contatta GIAL."]
check("NP7 light in 4 sentences is a problem (job 1337 style)", len(ss.light_problems(b3, _split)) == 1)
b1 = ["Villa su due livelli. Gli ambienti sono luminosi.", "Tre camere da letto. Il bagno ha una finestra.", "Il giardino misura 150 metri quadri. Contatta GIAL."]
check("NP8 one light sentence is allowed", ss.light_problems(b1, _split) == [])
check("NP9 the prompt carries the LIGHT rule", "at most ONE sentence" in pr and "LIGHT:" in pr)
check("NP10 validate_blocks calls the light check", "light_problems(blocks, split_fn, lang)" in open("scene_script.py").read())   # 2026-12-11 (block 245): with the language
fl = lambda s, d: [x for x in ss._fact_problems(s, "s", s.lower(), d, set(), set()) if "floor" in x]
check("NP11 floor + room allowed when the listing ties them", fl("La cucina si trova al primo piano.", "cucina al primo piano con vista") == [])
check("NP12 floor + room refused when the listing does not tie them", fl("La cucina si trova al primo piano.", "appartamento al primo piano. cucina abitabile e due camere, tanto altro testo qui per allontanare le parole fra loro nel testo") != [])
sq = ["outdoor", "living", "kitchen", "bedrooms", "bathrooms", "living"]
bl = ["GIAL presenta un attico ad Albano. L'immobile ha due livelli.", "Una cucina abitabile con balcone completa gli spazi. La zona notte ha due camere.", "Il bagno ha una finestra. Il soggiorno e ampio, contatta GIAL."]
d1 = "attico su due livelli, cucina abitabile con balcone, zona notte"
check("NP13 room+outdoor over the room scene is accepted when the listing says 'cucina con balcone'", not [x for x in ss.validate_blocks(bl, d1, "GIAL", None, split_fn=_split, scene_sequence=sq) if "names outdoor" in x])
check("NP14 same sentence refused when the listing does not tie them", [x for x in ss.validate_blocks(bl, "attico su due livelli. cucina abitabile. un balcone si trova altrove", "GIAL", None, split_fn=_split, scene_sequence=sq) if "names outdoor" in x])
print("ALL PASS" if not fails else f"{fails} FAIL"); sys.exit(1 if fails else 0)
