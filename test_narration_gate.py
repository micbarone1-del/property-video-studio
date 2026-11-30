"""test_narration_gate.py - 2026-11-30 (Michele): a generation/reassembly whose narration does not fit the scenes is refused (409) unless the operator forces;
the operator can also remove the narration (video without audio, nothing deleted). No network, no keys: pure functions + the API helper extracted from api_server.py."""
import ast, os, sys, tempfile, shutil
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import narration as nar
F = 0
def chk(n, c):
    global F
    print(("PASS " if c else "FAIL ") + n); F += (not c)
anch = {"mode": "anchored", "targets": [5.0] * 6}
job = {"narration_path": "n.mp3", "narration_duration_secs": 28.0, "timeline": anch, "narration_text": "testo"}
chk("N1 job without narration: never blocked", nar.narration_gate({"narration_text": "x"}, [5] * 3) is None)
chk("N2 anchored, 6 scenes x 5 s, speech 28 s: goes on", nar.narration_gate(job, [5] * 6) is None)
m = nar.narration_gate(job, [5] * 5)
chk("N3 anchored narration for 6 scenes, video with 5: blocked, says 6 and 5", m and m.startswith(nar.SYNC_BLOCK_PREFIX) and "6 scene" in m and "5" in m)
m = nar.narration_gate(job, [5])
chk("N4 one-scene job with a 6-scene narration: blocked", bool(m))
chk("N5 speech 2 s past the scenes (the allowed overflow): goes on", nar.narration_gate({**job, "timeline": None, "narration_duration_secs": 32.0}, [5] * 6) is None)
chk("N6 speech 2.5 s past the scenes: blocked (too long)", "oltre le scene" in (nar.narration_gate({**job, "timeline": None, "narration_duration_secs": 32.5}, [5] * 6) or ""))
chk("N7 4 s of silence (the allowed minimum): goes on", nar.narration_gate({**job, "timeline": None, "narration_duration_secs": 26.0}, [5] * 6) is None)
chk("N8 more than 4 s of silence: blocked (too short)", "meno delle scene" in (nar.narration_gate({**job, "timeline": None, "narration_duration_secs": 25.0}, [5] * 6) or ""))
chk("N9 manual narration 14 s over one 5 s scene: blocked", bool(nar.narration_gate({"narration_path": "n.mp3", "narration_duration_secs": 14.0}, [5])))
chk("N10 force: goes on", nar.narration_gate(job, [5] * 5, force=True) is None)
chk("N11 message names both ways out", "rimuovere la narrazione" in m and "forzare" in m)
# detach
j = dict(job); j["narration_mode"] = "anchored"; j["narration_sync"] = {"x": 1}
out = nar.detach_narration(j)
chk("N12 detach removes the narration keys, keeps the text, records what it removed", "narration_path" not in j and "timeline" not in j and "narration_duration_secs" not in j and j["narration_text"] == "testo" and j["narration_removed"]["path"] == "n.mp3" and out.get("narration_mode") == "anchored")
chk("N13 detach on a job without narration: nothing, no crash", nar.detach_narration({"a": 1}) == {})
chk("N14 after detach the gate no longer blocks", nar.narration_gate(j, [5]) is None)
t = tempfile.mkdtemp()
try:
    d = Path(t); (d / "audio").mkdir()
    cfg = [{"scene_id": "sc_a", "voiceover": ""}, {"scene_id": "sc_b", "voiceover": "ciao"}]
    chk("N15 no per-scene voice file: single-track, removal allowed", not nar.scene_audio_in_use(d, cfg))
    (d / "audio" / "sc_b.mp3").write_text("x")
    chk("N16 a scene with text AND its own voice file: removal refused", nar.scene_audio_in_use(d, cfg))
    chk("N17 a voice file of a scene without text does not count", not nar.scene_audio_in_use(d, [{"scene_id": "sc_b", "voiceover": ""}]))
finally:
    shutil.rmtree(t, ignore_errors=True)
# API helper extracted from api_server.py
src = Path("api_server.py").read_text(); tree = ast.parse(src)
fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_narration_block")
class HTTPException(Exception):
    def __init__(self, status_code, detail): self.status_code, self.detail = status_code, detail
class Log:
    def warning(self, *a, **k): pass
saved = []
class DT:
    @staticmethod
    def utcnow():
        import datetime; return datetime.datetime.utcnow()
ns = {"JOBS": {"j1": dict(job)}, "HTTPException": HTTPException, "datetime": DT, "log": Log(), "_save_job": lambda i: saved.append(i)}
exec(compile(ast.Module([fn], []), "api_server_extract", "exec"), ns)
blk = ns["_narration_block"]
try: blk("j1", [5] * 5); chk("N18 API: out of sync -> 409", False)
except HTTPException as e: chk("N18 API: out of sync -> 409 with the reasons", e.status_code == 409 and e.detail.startswith(nar.SYNC_BLOCK_PREFIX))
chk("N19 API: in sync -> returns, nothing recorded", blk("j1", [5] * 6) is None and "narration_forced" not in ns["JOBS"]["j1"])
blk("j1", [5] * 5, "1")
chk("N20 API: forced -> goes on and the force is recorded in the job + saved", len(ns["JOBS"]["j1"]["narration_forced"]) == 1 and saved == ["j1"])
# wiring + UI text
chk("N21 gate wired in redo-batch, add scene and reassemble (3 calls + 1 definition)", src.count("_narration_block(") == 4)
ui = Path("ui.html").read_text()
chk("N22 the UI prefix is the same text as narration.SYNC_BLOCK_PREFIX", f"const NARRATION_BLOCK_PREFIX = '{nar.SYNC_BLOCK_PREFIX}'" in ui)
chk("N23 remove-narration endpoint exists and does not delete files (no unlink/remove/rmtree in it)", "/narration/remove" in src and not any(w in src[src.index("async def remove_narration"):src.index("@app.post(\"/jobs/{job_id}/narration/revoice-anchored\")")] for w in ("unlink", "rmtree", "os.remove", ".rename(")))
print("FAILURES:", F); sys.exit(1 if F else 0)
