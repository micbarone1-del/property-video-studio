"""2026-12-04 (register blocks 164-166, Michele): anchored narration for 5, 6 and 7 scenes. Blocks of 2 or 3 scenes, never 1:
5 = 3+2 (alternative 2+3), 6 = 2+2+2 (as before), 7 = 2+3+2 (alternative 2+2+3). Pure planner, block rules, prompt, orchestration with
fakes (no network, no audio, no spend), server rules (text checks + pure functions). Run: venv/bin/python test_narration_5_7.py"""
import os, sys, types, json, re
sys.path.insert(0, os.getcwd())
try:
    import anthropic  # noqa
except Exception:
    m = types.ModuleType("anthropic"); m.Anthropic = object; sys.modules["anthropic"] = m
import scene_timing as T
import scene_script as ss
import listing_scraper as ls
from narration import split_into_sentences as SPLIT
ls._IT_SPELL = False

fails = []; total = 0
def check(name, cond, extra=""):
    global total
    total += 1
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))
    if not cond: fails.append(name)

# ---------------- L. the split rule (one place)
check("L1 rule: 5 -> 3+2 then 2+3, 6 -> 2+2+2 only, 7 -> 2+3+2 then 2+2+3", T.block_layouts(5) == [[3, 2], [2, 3]] and T.block_layouts(6) == [[2, 2, 2]]
      and T.block_layouts(7) == [[2, 3, 2], [2, 2, 3]], T.BLOCK_LAYOUTS)
check("L2 no block of 1 scene anywhere", all(k in (2, 3) for v in T.BLOCK_LAYOUTS.values() for lay in v for k in lay))
check("L3 every split covers its scene count", all(sum(lay) == n for n, v in T.BLOCK_LAYOUTS.items() for lay in v))
check("L4 4, 8, 0, None and garbage have no split", T.block_layouts(4) == [] and T.block_layouts(8) == [] and T.block_layouts(0) == [] and T.block_layouts(None) == [] and T.block_layouts("x") == [])
check("L5 scene_of / block_and_sentence are inverse (7 scenes, 2+3+2)", all(T.block_and_sentence([2, 3, 2], T.scene_of([2, 3, 2], b, k)) == (b, k)
      for b, n in enumerate([2, 3, 2]) for k in range(n)) and T.scene_of([2, 3, 2], 1, 2) == 4 and T.scene_of([2, 3, 2], 1, 3) is None)

# ---------------- P. timing (6 scenes unchanged, 5 and 7 placed on the cuts)
check("P1 6 scenes: offsets as before (5.1, 4.5, 4.5) and the same block starts", T.second_sentence_offsets(6) == [5.1, 4.5, 4.5] and T.sentence_offsets(6) == [[5.1], [4.5], [4.5]]
      and [round(x, 2) for x in T.block_nominal_starts(6, 2)[0]] == [0.0, 9.6, 18.6])
check("P2 5 scenes 3+2: block 1 sentences 2 and 3 at 5.1 and 9.6 s, block 2 starts on the cut of scene 4 (14.1 s)",
      T.sentence_offsets(5, [3, 2]) == [[5.1, 9.6], [4.5]] and [round(x, 2) for x in T.block_nominal_starts(5, sizes=[3, 2])[0]] == [0.0, 14.1], T.sentence_offsets(5, [3, 2]))
check("P3 7 scenes 2+3+2: the middle block has two later sentences (4.5, 9.0 s)", T.sentence_offsets(7, [2, 3, 2]) == [[5.1], [4.5, 9.0], [4.5]], T.sentence_offsets(7, [2, 3, 2]))
check("P4 block_pauses with 2 sentences = sentence_pause (any tempo)", all(abs(T.block_pauses([d, 3.0], r, [o])[0][0] - T.sentence_pause(d, r, offset=o)) < 1e-12
      for d in (2.0, 3.7, 4.2, 6.0) for r in (0.92, 1.0, 1.1) for o in (4.5, 5.1)))
check("P5 block_audio_secs_n with 2 sentences = block_audio_secs", all(abs(T.block_audio_secs_n([d, 3.3], r, [o]) - T.block_audio_secs(d, 3.3, r, o)) < 1e-12
      for d in (2.0, 4.2) for r in (0.95, 1.06) for o in (4.5, 5.1)))
ps, st_ = T.block_pauses([4.0, 4.1, 3.9], 1.0, [4.5, 9.0])
check("P6 3 sentences: each later sentence starts on its own offset when it fits (4.5, 9.0)", [round(x, 3) for x in st_] == [0.0, 4.5, 9.0] and [round(p, 3) for p in ps] == [0.5, 0.4], (ps, st_))
at = T.sentence_anchor_times([0.0, 9.6, 23.1], [[5.1], [4.5, 9.0], [4.5]], 7)
check("P7 anchors 7 scenes: scene 1 free, scenes 2-7 each tied to its own sentence", at == [None, 5.1, 9.6, 14.1, 18.6, 23.1, 27.6], at)
check("P8 the old call (one number per block) gives the same anchors as before", T.sentence_anchor_times([0, 9.6, 18.6], [5.1, 4.5, 4.5]) == [None, 5.1, 9.6, 14.1, 18.6, 23.1])
def secs_for(sizes, d=3.9):
    return [[d] * k for k in sizes]
for n in (5, 6, 7):
    for lay in T.block_layouts(n):
        pj = T.plan_blocks_joint(secs_for(lay), n)
        sp = [c["speed"] for c in pj["clip_plan"]["clips"]]
        check(f"P9 {n} scenes {lay}: 3.9 s sentences fit, {n} clips, speeds inside 0.8-1.25", pj["ok"] and len(sp) == n and all(0.8 - 1e-3 <= s <= 1.25 + 1e-3 for s in sp), (pj["problems"], sp))
try:
    T.plan_blocks_joint([[3.9, 3.9], [3.9, 3.9]], 5); _raised = False
except ValueError:
    _raised = True
check("P10 4 sentences for 5 scenes is an error, never a silent misplacement", _raised)

# ---------------- S. text rules and prompt
DESC = ("Villa in vendita a Roma, Olgiata. Abbiamo il piacere di proporre villa unifamiliare di 650 metri quadri "
        "completamente ristrutturata, con giardino di 3000 metri quadri, 5 camere da letto e 4 bagni. Soggiorno ampio, "
        "cucina abitabile, terrazza. Prezzo 1.680.000 euro.")
AG = "Coldwell Banker"; PRICE = "€ 1.680.000"
SEQ7 = ["exterior", "living", "living", "kitchen", "bedrooms", "bathrooms", "outdoor"]
B7 = ["Coldwell Banker presenta una villa in vendita a Olgiata. Di 650 metri quadri, è completamente ristrutturata.",
      "Il soggiorno è ampio e accogliente. La cucina è abitabile e funzionale. Ci sono 5 camere da letto in tutto.",
      "I 4 bagni sono curati nei dettagli. Il giardino è di 3000 metri quadri, contatta Coldwell Banker."]
SEQ5 = ["exterior", "living", "kitchen", "bathrooms", "outdoor"]
B5_23 = ["Coldwell Banker presenta una villa in vendita a Olgiata. Di 650 metri quadri, è completamente ristrutturata.",
         "La cucina è abitabile e funzionale. I 4 bagni sono curati nei dettagli. Il giardino è di 3000 metri quadri, contatta Coldwell Banker."]
pr = ss.validate_blocks(B7, DESC, AG, PRICE, split_fn=SPLIT, scene_sequence=SEQ7, sizes=[2, 3, 2])
check("S1 7 scenes 2+3+2: good blocks accepted", pr == [], pr)
pr = ss.validate_blocks(B7, DESC, AG, PRICE, split_fn=SPLIT, scene_sequence=SEQ7, sizes=[2, 2, 3])
check("S2 the same text checked as 2+2+3 is rejected (block 2 has 3 sentences, block 3 has 2)", any("block 2 has 3 sentences: it must have EXACTLY 2" in x for x in pr)
      and any("block 3 has 2 sentences: it must have EXACTLY 3" in x for x in pr), pr)
bad = list(B7); bad[1] = "Il soggiorno è ampio e accogliente. Ci sono 5 camere da letto in tutto. La cucina è abitabile e funzionale."
pr = ss.validate_blocks(bad, DESC, AG, PRICE, split_fn=SPLIT, scene_sequence=SEQ7, sizes=[2, 3, 2])
check("S3 room rule follows the split: 'camere' over scene 4 (kitchen) and 'cucina' over scene 5 (bedrooms) are rejected with the right scene numbers",
      any("block 2, sentence 2 is heard over scene 4 (kitchen)" in x for x in pr) and any("block 2, sentence 3 is heard over scene 5 (bedrooms)" in x for x in pr), pr)
check("S4 word band of a 3-sentence block = the same words per sentence as a block of 2 (18 / 26 / 34-35)", ss.block_word_band(2) == (12, 17, 23) and ss.block_word_band(3)[0] == 18 and ss.block_word_band(3)[2] in (34, 35))
pr = ss.validate_blocks(B5_23, DESC, AG, PRICE, split_fn=SPLIT, scene_sequence=SEQ5, sizes=[2, 3])
check("S5 5 scenes 2+3 (the alternative): accepted; the closing rule applies to the LAST sentence of the last block (sentence 3)", pr == [], pr)
long_close = list(B5_23); long_close[1] = long_close[1].replace("Il giardino è di 3000 metri quadri, contatta", "Il giardino è di 3000 metri quadri ed è molto curato in ogni sua parte, contatta")
pr = ss.validate_blocks(long_close, DESC, AG, PRICE, split_fn=SPLIT, scene_sequence=SEQ5, sizes=[2, 3])
check("S6 a too long closing sentence is reported as block 2, sentence 3", any(x.startswith("block 2, sentence 3 has") and "AT MOST" in x for x in pr), pr)
check("S7 parse_blocks reads 2 blocks for a 2-block split and refuses 3", ss.parse_blocks(json.dumps({"blocks": B5_23}), 2) == B5_23 and ss.parse_blocks(json.dumps({"blocks": B7}), 2) is None
      and ss.parse_blocks(json.dumps({"blocks": B7})) == B7)
fs = ss.build_sync_feedback([{"clip": 4, "kind": "too_slow", "seconds_over": 1.0}, {"clip": 6, "kind": "too_fast", "seconds_over": 0.8}], B7, sizes=[2, 3, 2])
check("S8 sync feedback maps clip 4 -> block 2 sentence 3, clip 6 -> block 3 sentence 2 (7 scenes)", "Block 2, sentence 3 (scene 5)" in fs and "Block 3, sentence 2 (scene 7)" in fs, fs)
cuts7 = T.nominal_cuts(7)
times = []
starts7, offs7 = [0.0, 9.6, 23.1], [[5.1], [4.5, 9.0], [4.5]]
import word_align as WA
for b, text in enumerate(B7):
    for k_, sent in enumerate(SPLIT(text)):
        t0 = starts7[b] + (0 if k_ == 0 else offs7[b][k_ - 1])
        for w_i, _ in enumerate(WA.tokens(sent)):
            times.append((t0 + 0.35 * w_i, t0 + 0.35 * w_i + 0.3))
rooms = ss.check_room_words(B7, SEQ7, times, cuts7, SPLIT, sizes=[2, 3, 2])
check("S9 room words of 7 scenes checked against their own pictures (soggiorno scene 3, cucina scene 4, camere scene 5, bagni scene 6, giardino scene 7)",
      [(r["room"], r["scene"]) for r in rooms] == [("living", 3), ("kitchen", 4), ("bedrooms", 5), ("bathrooms", 6), ("outdoor", 7)] and all(r["ok"] for r in rooms), rooms)
LAB7 = [ls.CATEGORY_ITALIAN_LABELS.get(c, c) for c in SEQ7]
p7 = ss.build_blocks_prompt(DESC, "Olgiata", AG, LAB7, SEQ7, [2, 3, 2])
check("S10 7-scene prompt: 35 seconds, 7 scenes, 3 blocks with block 2 of 3 sentences, a line for every sentence, closing on scene 7, JSON of 3 blocks",
      "35-second" in p7 and "shows 7 scenes" in p7 and "block 2 has EXACTLY 3 short sentences" in p7 and "Block 2, sentence 3 (heard over scene 5" in p7
      and "sentence 2 of block 3 (heard over scene 7)" in p7 and '{"blocks": ["<block 1>", "<block 2>", "<block 3>"]}' in p7 and "Blocks 2 and 3:" in p7)
LAB5 = [ls.CATEGORY_ITALIAN_LABELS.get(c, c) for c in SEQ5]
p5 = ss.build_blocks_prompt(DESC, "Olgiata", AG, LAB5, SEQ5, [3, 2])
check("S11 5-scene prompt 3+2: 25 seconds, 2 blocks, block 1 sentence 3 over scene 3, closing = sentence 2 of block 2 over scene 5, JSON of 2 blocks",
      "25-second" in p5 and "written as 2 BLOCKS" in p5 and "Block 1, sentence 3 (heard over scene 3" in p5 and "Sentence 3: about scene 3 as listed above." in p5
      and "sentence 2 of block 2 (heard over scene 5)" in p5 and '{"blocks": ["<block 1>", "<block 2>"]}' in p5 and "- Block 2: one short sentence per scene" in p5)
p6 = ss.build_blocks_prompt(DESC, "Olgiata", AG, [ls.CATEGORY_ITALIAN_LABELS.get(c, c) for c in SEQ7[:1] + SEQ7[2:]], SEQ7[:1] + SEQ7[2:])
check("S12 6-scene prompt: explicit 2+2+2 split gives the same text as no split", p6 == ss.build_blocks_prompt(DESC, "Olgiata", AG, [ls.CATEGORY_ITALIAN_LABELS.get(c, c) for c in SEQ7[:1] + SEQ7[2:]], SEQ7[:1] + SEQ7[2:], [2, 2, 2])
      and "30-second" in p6 and "EXACTLY 2 short sentences" in p6)

# ---------------- C. orchestration with fakes (no network, no audio)
class Seg:
    def __init__(self, ms): self.ms = int(ms)
    def __len__(self): return self.ms
prompts, replies = [], []
def fake_reply(client, prompt, max_tokens=1024, model=None):
    prompts.append(prompt)
    return replies.pop(0) if replies else replies_default[0]
replies_default = [""]
class FakeClient:
    def __init__(self, api_key=None): pass
ls.anthropic.Anthropic = FakeClient
ls._claude_text_reply = fake_reply
ls._proofread = lambda blocks, *a, **k: {"fixed": [], "remaining": [], "texts": blocks}
synth = []
def fake_synth(text, voice_id=None, expected=2):
    synth.append((text, expected))
    secs = [len(x.split()) / 2.1 for x in SPLIT(text)]
    if len(secs) == expected + 1:
        secs = secs[:expected - 1] + [secs[expected - 1] + T.CLOSING_PAUSE_SECS + secs[expected]]
    if len(secs) != expected:
        return {"ok": False}
    return {"ok": True, "clips": [Seg(x * 1000) for x in secs], "sentence_secs": secs}
ls._synthesize_block = fake_synth
def fake_segment(clips, rate, offset=None):
    offs = list(offset) if isinstance(offset, (list, tuple)) else [offset]
    return Seg(T.block_audio_secs_n([len(c) / 1000.0 for c in clips], rate, offs) * 1000)
ls._block_segment = fake_segment
def fake_asm(segments, rates, starts):
    return {"ok": True, "audio_path": "/tmp/fake_blocks.mp3", "duration_secs": starts[-1] + len(segments[-1]) / 1000.0 / rates[-1], "starts_secs": list(starts)}
ls._assemble_block_audio = fake_asm
import word_timing as WTM
WTM.transcribe_words = lambda path, language="it": None    # room words not verified here (covered by S9 and test_block_narration)

replies[:] = [json.dumps({"blocks": B7})]
r = ls._block_narration(DESC, "Olgiata", PRICE, "v", AG, SEQ7)
tl = (r.get("result") or {}).get("timeline") or {}
check("C1 7 scenes: first reply accepted, split 2+3+2, 7 targets, 3 blocks sent to the voice (the middle one with 3 sentences)",
      r["ok"] and tl.get("block_sizes") == [2, 3, 2] and len(tl.get("targets") or []) == 7 and [e for _, e in synth] == [2, 3, 2] and len(prompts) == 1, (r.get("reason"), tl.get("block_sizes"), synth))
check("C2 the middle block records where each of its 3 sentences starts", len((tl.get("blocks") or [{}, {}])[1].get("sentence_starts") or []) == 3 and "sentence_starts" not in tl["blocks"][0], tl.get("blocks"))
check("C3 the result is a 7-scene anchored narration with the closing as its own sentence", r["ok"] and r["result"]["scene_count"] == 7 and r["result"]["narration_mode"] == "anchored"
      and r["result"]["narration_text"].endswith(". Contatta Coldwell Banker."))
# alternative split: the model always writes 2+3 for 5 scenes; the rule (3+2) fails every attempt, then 2+3 is tried and accepted
prompts.clear(); synth.clear()
replies[:] = [json.dumps({"blocks": B5_23})] * (ls.BLOCK_MAX_ATTEMPTS + 1)
r = ls._block_narration(DESC, "Olgiata", PRICE, "v", AG, SEQ5)
tl = (r.get("result") or {}).get("timeline") or {}
check("C4 5 scenes: rule 3+2 rejected on every attempt, alternative 2+3 accepted at its first attempt, timeline says 2+3",
      r["ok"] and tl.get("block_sizes") == [2, 3] and len(prompts) == ls.BLOCK_MAX_ATTEMPTS + 1 and "block 1 has EXACTLY 3" in prompts[0] and "block 2 has EXACTLY 3" in prompts[-1]
      and len(tl.get("targets") or []) == 5, (r.get("reason"), tl.get("block_sizes"), len(prompts)))
check("C5 nothing was sent to the voice for the rejected split", [e for _, e in synth] == [2, 3], synth)
prompts.clear(); synth.clear()
replies[:] = ["not json"] * (2 * ls.BLOCK_MAX_ATTEMPTS)
r = ls._block_narration(DESC, "Olgiata", PRICE, "v", AG, SEQ5)
check("C6 both splits fail: not ok, the reason names both splits, no voice spent", (not r["ok"]) and "3+2:" in r["reason"] and "2+3:" in r["reason"] and synth == [] and len(prompts) == 2 * ls.BLOCK_MAX_ATTEMPTS, r)
prompts.clear()
replies[:] = ["not json"] * ls.BLOCK_MAX_ATTEMPTS
r = ls._block_narration(DESC, "Olgiata", PRICE, "v", AG, SEQ7[:1] + SEQ7[2:])
check("C7 6 scenes: one split only (no second round of attempts when it fails), as before", (not r["ok"]) and len(prompts) == ls.BLOCK_MAX_ATTEMPTS and "2+2+2" not in r["reason"], (len(prompts), r))
r = ls._block_narration(DESC, "Olgiata", PRICE, "v", AG, SEQ7 + ["kitchen"])
check("C8 8 scenes: no split, refused at once without any call", (not r["ok"]) and r["tts_calls"] == 0 and "no block split" in r["reason"])

# ---------------- W. wiring (text checks of the server and the page)
src = open("api_server.py", encoding="utf-8").read()
ui = open("ui.html", encoding="utf-8").read()
lsrc = open("listing_scraper.py", encoding="utf-8").read()
check("W1 first narration: 6, or 5 (only 5 usable photos, block 170); 7 ONLY on the rewrite of a generated video",
      ls._block_count_ok(["a"] * 6) and ls._block_count_ok(["a"] * 5) and not ls._block_count_ok(["a"] * 7) and not ls._block_count_ok(["a"] * 4)
      and ls._block_count_ok(["a"] * 5, True) and ls._block_count_ok(["a"] * 7, True) and not ls._block_count_ok(["a"] * 8, True) and not ls._block_count_ok([], True)
      and "if anchored_timeline_enabled() and (not premium) and _block_count_ok(scene_sequence, any_block_count):" in lsrc
      and "any_block_count=True,   # 2026-12-04 (blocks 164-167)" in src)
check("W2 server: a count change within 5-7 is a rewrite, outside it the old refusal", 'return "rewrite" if _st.block_layouts(len(new_ids)) else "count"' in src)
check("W3 server: an added scene without a recognised room is refused BEFORE photos are saved", src.index("Stanza non riconosciuta per la scena nuova") < src.index("_contents = [await u.read() for u in new_images]"))
check("W4 the rewrite accepts 5-7 scenes", "if not _st.block_layouts(len(cats)) or not all(cats):" in src)
check("W5 revoice records with the split the text was written with", '(job.get("timeline") or {}).get("block_sizes")' in src and "scraper.revoice_blocks, text, job.get(\"voice_id\") or None, n, _sz" in src)
check("W6 page: remove allowed down to 5, add up to 7 on a generated anchored video", "const ANCHORED_MIN_SCENES = 5, ANCHORED_MAX_SCENES = 7;" in ui
      and "return anchoredGenerated() && files.length <= ANCHORED_MIN_SCENES;" in ui and "files.length + newFiles.length > ANCHORED_MAX_SCENES" in ui)
check("W7 page: an added scene sends the room the analysis read", "!card.dataset.replaces && !card.dataset.sceneId && anchoredGenerated() && replacedRoom(" in ui)
check("W8 the page limits mirror the server split table", min(T.BLOCK_LAYOUTS) == 5 and max(T.BLOCK_LAYOUTS) == 7)

# _anchored_list_change and _keep_scene_fields run on sample jobs (sources executed, no server)
def _fn(name):
    m = re.search(r"\ndef " + name + r"\(.*?(?=\n\n\ndef |\n\n\n@app|\n\n\nasync def )", src, re.S)
    return m.group(0)
ns = {}
exec(_fn("_anchored_list_change"), ns)
job = {"narration_mode": "anchored", "scenes_config": [{"scene_id": f"s{i}"} for i in range(6)]}
check("W9 _anchored_list_change: remove one (5) -> rewrite, add one (7) -> rewrite, 4 or 8 -> count, same list -> none, not anchored -> none",
      ns["_anchored_list_change"](job, [{"scene_id": f"s{i}"} for i in range(5)], []) == "rewrite"
      and ns["_anchored_list_change"](job, [{"scene_id": f"s{i}"} for i in range(7)], []) == "rewrite"
      and ns["_anchored_list_change"](job, [{"scene_id": f"s{i}"} for i in range(4)], []) == "count"
      and ns["_anchored_list_change"](job, [{"scene_id": f"s{i}"} for i in range(8)], []) == "count"
      and ns["_anchored_list_change"](job, job["scenes_config"], []) == "none"
      and ns["_anchored_list_change"]({"scenes_config": job["scenes_config"]}, [{"scene_id": "s0"}], []) == "none")
ns2 = {}
exec(_fn("_keep_scene_fields"), ns2)
out = ns2["_keep_scene_fields"]([{"scene_id": "a", "category": "living"}], [{"scene_id": "a"}, {"scene_id": "n1", "category": "kitchen"}, {"scene_id": "n2", "category": "garage"}])
check("W10 _keep_scene_fields: an added scene keeps a valid room from the page, an invalid one is dropped", out[1].get("category") == "kitchen" and "category" not in out[2] and out[0]["category"] == "living", out)

# ---------------- F. first generation with 5 scenes (block 170): only when the duplicates of rooms cannot reach 6
_rk, _fp = ls.rank_photos_by_quality, ls.filter_poor_quality_candidates
ls.rank_photos_by_quality = lambda cat, p: p
ls.filter_poor_quality_candidates = lambda *a, **k: None
def _ph(c, n): return [{"url": "u_%s_%d" % (c, i), "category": c} for i in range(n)]
_s6 = ls.select_photos_for_scene_count(_ph("exterior", 1) + _ph("living", 3) + _ph("kitchen", 1) + _ph("bedrooms", 1), 6)
check("F1 4 rooms but 6 photos: the selection doubles up a room and keeps 6 scenes (no drop to 5)",
      _s6["total_selected"] == 6 and len(ls.standard_scene_sequence(_s6)) == 6 and not _s6["gaps"], _s6["total_selected"])
_s5 = ls.select_photos_for_scene_count(_ph("exterior", 1) + _ph("living", 1) + _ph("kitchen", 1) + _ph("bedrooms", 1) + _ph("bathrooms", 1), 6)
_q5 = ls.standard_scene_sequence(_s5)
check("F2 only 5 usable photos: 5 scenes, and the first narration may use the 5-scene blocks",
      _s5["total_selected"] == 5 and len(_q5) == 5 and ls._block_count_ok(_q5), _q5)
_r5 = ls.selection_for_narration(_s5, 5)
check("F2b the 6-photo selection reused for a 5-scene narration has NO gap note (else the job fails), same photos; 6 scenes: the very same object",
      _s5["gaps"] and _r5["gaps"] == [] and _r5["selected"] == _s5["selected"] and _r5["scene_count_requested"] == 5
      and ls.selection_for_narration(_s6, 6) is _s6 and ls.selection_for_narration(_s5, 6) is _s5, (_s5["gaps"], _r5["gaps"]))
ls.rank_photos_by_quality, ls.filter_poor_quality_candidates = _rk, _fp
_ate = ls.anchored_timeline_enabled
ls.anchored_timeline_enabled = lambda: True
prompts.clear(); synth.clear()
replies[:] = [json.dumps({"blocks": B5_23})] * (ls.BLOCK_MAX_ATTEMPTS + 1)
r = ls._generate_narration_core(DESC, "Olgiata", PRICE, "v", False, AG, None, SEQ5)
check("F5 first narration of a 5-scene listing (no rewrite flag): the anchored blocks are used, 5 targets",
      isinstance(r, dict) and r.get("ok") and r.get("narration_mode") == "anchored" and r.get("scene_count") == 5
      and len((r.get("timeline") or {}).get("targets") or []) == 5, (r.get("narration_mode") if isinstance(r, dict) else r, r.get("scene_count") if isinstance(r, dict) else None))
prompts.clear(); synth.clear()
replies[:] = ["not json"] * (2 * ls.BLOCK_MAX_ATTEMPTS)
r = ls._generate_narration_core(DESC, "Olgiata", PRICE, "v", False, AG, None, SEQ5)
check("F6 5 scenes, both block splits fail: a failure at once, no extra call to the 6-scene text modes",
      isinstance(r, dict) and not r.get("ok") and "block narration for 5 scenes failed" in (r.get("error") or "") and len(prompts) == 2 * ls.BLOCK_MAX_ATTEMPTS, (r, len(prompts)))
ls.anchored_timeline_enabled = _ate
check("F3 server (link and Relinx): the photos chosen first are kept when the narration has as many scenes as the sequence",
      src.count('narration["scene_count"] == len(scene_sequence or []):   # 6, or 5 with only 5 usable photos (block 170)') == 2
      and src.count('scraper.selection_for_narration(pre_selection, narration["scene_count"])') == 2
      and 'narration["scene_count"] == scraper.STANDARD_SCENES' not in src)
check("F4 the acceptance minimum is still 5 usable photos (so 5 is the only count below 6 at the first generation)", ls.MIN_USABLE_PHOTOS == 5 == ls.MIN_SCENES)

print("\n" + (f"ALL PASS ({total}/{total})" if not fails else f"{len(fails)} FAIL of {total}: {fails}"))
sys.exit(1 if fails else 0)
