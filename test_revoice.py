"""2026-11-17: revoice_blocks (anchored narration recorded again from stored text). Fake TTS (silence of set lengths), real planner/assembly.
Run: python3 test_revoice.py"""
import os, sys, types
sys.path.insert(0, os.getcwd())
try:
    import anthropic  # noqa
except Exception:
    m = types.ModuleType("anthropic"); m.Anthropic = object; sys.modules["anthropic"] = m
import listing_scraper as ls
import scene_timing as st

fails = []; total = 0
def check(name, cond, extra=""):
    global total
    total += 1
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))
    if not cond: fails.append(name)

TEXT = ("Questo trilocale a Marino ha un ampio soggiorno. La cucina e' abitabile. "
        "Le camere sono tranquille. I bagni sono recenti. Fuori c'e' un giardino. Il posto e' comodo. Contatta GIAL Immobiliare.")
calls = []
class Seg:
    def __init__(self, ms): self.ms = ms
    def __len__(self): return self.ms
def fake_syn(text, voice_id=None, expected=2):
    calls.append(text)
    segs = [Seg(3800) for _ in range(expected)]
    return {"ok": True, "clips": segs, "sentence_secs": [3.8] * expected}
ls._synthesize_block = fake_syn
_p = {}
def fake_block_segment(clips, rate, offset=None):
    return Seg(int(sum(len(c) for c in clips) / rate) + 300)
def fake_assemble(segs, rates, starts):
    import tempfile
    f = tempfile.NamedTemporaryFile(suffix=".mp3", delete=False); f.write(b"x"); f.close()
    return {"ok": True, "audio_path": f.name, "duration_secs": starts[-1] + len(segs[-1]) / 1000.0, "starts_secs": list(starts)}
ls._block_segment = fake_block_segment
ls._assemble_block_audio = fake_assemble
r = ls.revoice_blocks(TEXT, None, 6)
check("R1 ok with 3 blocks recorded", r["ok"] and len(calls) == 3, r.get("reason"))
if r["ok"]:
    tl = r["timeline"]
    check("R2 timeline anchored/blocks with 6 targets", tl["mode"] == "anchored" and tl["method"] == "blocks" and len(tl["targets"]) == 6, tl.get("targets"))
    check("R3 revoiced flag and room words not verified", tl.get("revoiced") and tl["word_check"]["checked"] is False)
    check("R4 audio file exists and speech_secs > 20", os.path.exists(r["audio_path"]) and r["speech_secs"] > 20, r["speech_secs"])
    check("R5 last block text carries the closing sentence (3 sentences)", "GIAL" in calls[2] and calls[2].count(".") == 3, calls[2])
bad = ls.revoice_blocks("Una frase sola.", None, 6)
check("R6 wrong shape refused without TTS", (not bad["ok"]) and bad["tts_calls"] == 0, bad)
bad2 = ls.revoice_blocks(TEXT, None, 5)
check("R7 7 sentences for 5 scenes (split 3+2 needs 5, or 6 with the closing) refused", not bad2["ok"] and bad2["tts_calls"] == 0, bad2)
# 2026-12-04 (register blocks 164-166): 5 and 7 scenes, blocks of 2 or 3
T5 = "Questo trilocale a Marino ha un ampio soggiorno. La cucina e' abitabile. Le camere sono tranquille. I bagni sono recenti. Fuori c'e' un giardino. Contatta GIAL Immobiliare."
calls.clear(); r5 = ls.revoice_blocks(T5, None, 5)
check("R9 5 scenes: rule 3+2, two blocks recorded (3 sentences, then 2 + closing), 5 targets, block_sizes kept in the timeline",
      r5["ok"] and len(calls) == 2 and calls[0].count(".") == 3 and "GIAL" in calls[1] and len(r5["timeline"]["targets"]) == 5 and r5["timeline"]["block_sizes"] == [3, 2], (r5.get("reason"), calls))
T7 = T5.replace("Contatta", "Il posto e' comodo. Il palazzo e' curato. Contatta")
calls.clear(); r7 = ls.revoice_blocks(T7, None, 7)
check("R10 7 scenes: rule 2+3+2, the middle block has 3 sentences, 7 targets", r7["ok"] and len(calls) == 3 and calls[1].count(".") == 3 and len(r7["timeline"]["targets"]) == 7
      and r7["timeline"]["block_sizes"] == [2, 3, 2], (r7.get("reason"), calls))
calls.clear(); r7b = ls.revoice_blocks(T7, None, 7, [2, 2, 3])
check("R11 7 scenes recorded with the split the text was written with (alternative 2+2+3)", r7b["ok"] and calls[2].count(".") == 4 and r7b["timeline"]["block_sizes"] == [2, 2, 3], (r7b.get("reason"), calls))
check("R12 4 or 8 scenes: no split, refused without TTS", not ls.revoice_blocks(T5, None, 4)["ok"] and not ls.revoice_blocks(T7, None, 8)["ok"])
if r7["ok"]:
    a = r7["timeline"]["anchors"]
    check("R13 7 scenes: every scene after the first tied to its own sentence (block 2 sentences 1-3 = scenes 3-5)",
          [x["phrase"] for x in a][1:4] == ["(block 2, sentence 1)", "(block 2, sentence 2)", "(block 2, sentence 3)"] if r7["timeline"]["sentence_sync"] else True, a)
ls._synthesize_block = lambda t, v=None, e=2: {"ok": False, "error": "x"}
check("R8 TTS failure reported, nothing raised", not ls.revoice_blocks(TEXT, None, 6)["ok"])
print("\nALL PASS" if not fails else f"\n{len(fails)} FAIL of {total}: {fails}")
