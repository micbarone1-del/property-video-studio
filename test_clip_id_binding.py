"""2026-11-30: clip <-> scene binding by id (job 575efc11: after removals the by-position fallback gave scenes the wrong clips)."""
import os, sys, tempfile, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pathlib import Path
import clip_provenance as cp
F = 0
def chk(n, c):
    global F
    print(("PASS " if c else "FAIL ") + n); F += (not c)
def mk(tmp):
    j = Path(tmp) / "job"; (j / "clips").mkdir(parents=True); (j / "audio").mkdir()
    for i, tag in enumerate(["FACADE", "TV", "SOFA", "KITCHEN_OLD", "BEDROOM"]):
        (j / "clips" / f"scene_{i:03d}.mp4").write_text(tag); (j / "audio" / f"scene_{i:03d}.mp3").write_text("A" + tag)
    return j
cfg = [{"scene_id": s} for s in ("sc_a", "sc_b", "sc_c", "sc_d", "sc_e")]
t = tempfile.mkdtemp()
try:
    j = mk(t)
    chk("B1 legacy job (never changed): by-position fallback still works", cp.clip_file_for_scene(j, 2, "sc_c").name == "scene_002.mp4")
    chk("B2 legacy_allowed is True before freeze", cp.legacy_allowed(j))
    done = cp.freeze_ids(j, cfg)
    chk("B3 freeze copies 5 clips + 5 audio to the id names", len(done) == 10 and (j / "clips" / "sc_c.mp4").read_text() == "SOFA" and (j / "audio" / "sc_e.mp3").read_text() == "ABEDROOM")
    chk("B4 freeze never moves/deletes the legacy files", all((j / "clips" / f"scene_{i:03d}.mp4").exists() for i in range(5)))
    chk("B5 legacy_allowed is False after freeze", not cp.legacy_allowed(j))
    # operator removes FACADE and KITCHEN_OLD, adds a new scene: positions shift
    new_cfg = [cfg[1], cfg[2], cfg[4], {"scene_id": "sc_new"}]
    names = [(cp.clip_file_for_scene(j, i, sc["scene_id"]) or Path("NONE")).name for i, sc in enumerate(new_cfg)]
    chk("B6 after the shift every kept scene keeps ITS clip (TV, SOFA, BEDROOM)", names[:3] == ["sc_b.mp4", "sc_c.mp4", "sc_e.mp4"])
    chk("B7 the new scene (index 3) gets NO clip, not the old kitchen that sits at position 3", names[3] == "NONE")
    chk("B8 freeze is idempotent (second run copies nothing, marker stays)", cp.freeze_ids(j, cfg) == [] and not cp.legacy_allowed(j))
    # old job where an id file already exists must not be overwritten
    (j / "clips" / "sc_a.mp4").write_text("REWORKED")
    cp.freeze_ids(j, cfg)
    chk("B9 an existing id file is never overwritten", (j / "clips" / "sc_a.mp4").read_text() == "REWORKED")
    # scene without id: skipped, no crash
    chk("B10 scene without scene_id is skipped without error", cp.freeze_ids(j, [{"caption": "x"}]) == [])
finally:
    shutil.rmtree(t, ignore_errors=True)
print("FAILURES:", F); sys.exit(1 if F else 0)
