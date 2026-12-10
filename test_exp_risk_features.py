"""test_exp_risk_features.py - offline checks of exp_risk_features (no network, no spend)."""
import os, sys, json, tempfile
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import exp_risk_features as rf
fails = 0
def check(n, c, info=""):
    global fails
    print(("PASS " if c else "FAIL ") + n + ("" if c else f" -- {info}"))
    fails += 0 if c else 1
c = rf.clean({"view_out_window": True, "sky_visible": "true", "people_or_pets": "false", "dominant_subject": "x" * 100, "camera_height": "eye"})
check("F1 clean: real bools, missing = False, long text cut", c["view_out_window"] is True and c["sky_visible"] is True and c["people_or_pets"] is False and c["mirror_or_glass"] is False and len(c["dominant_subject"]) == 60 and set(rf.FLAGS) <= set(c))
check("F2 the prompt names every flag", all(f in rf.PROMPT for f in rf.FLAGS))
rows = {f"j:{i}": r for i, r in enumerate([0.6, 0.5, 0.5, 0.4, 0.1, 0.0, 0.1, 0.2])}
feats = {k: rf.clean({"view_out_window": i < 4, "sky_visible": i == 0}) for i, k in enumerate(rows)}
cmp = {t[0]: t for t in rf.compare(rows, feats)}
check("F3 window group 4 scenes at 0.5 vs 4 at 0.1, not weak", cmp["view_out_window"] == ("view_out_window", 4, 0.5, 4, 0.1, False), cmp["view_out_window"])
check("F4 a feature on 1 scene is weak", cmp["sky_visible"][5] is True and cmp["sky_visible"][1] == 1)
check("F5 a feature nobody has gives no rate, weak", cmp["mirror_or_glass"][2] is None and cmp["mirror_or_glass"][5] is True)
check("F6 sorted by the gap, the biggest first", rf.compare(rows, feats)[0][0] == "view_out_window")
d = Path(tempfile.mkdtemp()); rf.OUT = d
(d / "key_a.json").write_text(json.dumps([{"case": "j:1", "ok": True}, {"case": "j:1", "ok": True}, {"case": "j:2", "ok": False}, {"case": "k:0", "ok": True}]))
check("F7 scene_cases: unique, only clips that exist", rf.scene_cases() == ["j:1", "k:0"], rf.scene_cases())
check("F8 the scene-7 hazards are in the checklist", {"dark_opening_centre", "thin_object_near", "looking_up", "several_depth_layers"} <= set(rf.FLAGS))
import exp_luma
j = Path(tempfile.mkdtemp())
def mk(job, scenes, qc, photos):
    (j / job / "images").mkdir(parents=True)
    (j / job / "job_meta.json").write_text(json.dumps({"scenes_config": [{"scene_id": s} for s in scenes], "qc_results": qc}))
    for s, b in photos.items():
        (j / job / "images" / f"{s}.jpg").write_bytes(b)
mk("a1", ["s0", "s1", "s2"], [{"type": "video", "scene": 0}, {"type": "video", "scene": 1}, {"type": "photo", "scene": 2}], {"s0": b"A", "s1": b"B", "s2": b"C"})
mk("b2", ["t0", "t1"], [{"type": "video", "scene": 0}, {"type": "video", "scene": 1}, "old-string"], {"t0": b"A"})
(j / "_test_scratch").mkdir()
exp_luma.JOBS_DIR = j
pc = rf.prod_cases(j)
check("F9 prod_cases: video verdict + photo only; same photo listed once with its twin", pc == {"a1:0": ["b2:0"], "a1:1": []}, pc)

# 2026-12-10 (register 209): provisional rules on candidate photos (pure simulation, no I/O)
F = lambda **k: dict({f: False for f in rf.FLAGS}, **k)
data = {"photos": {"e1": F(far_background=True, street_or_vehicles=True), "e2": F(), "l1": F(busy_clutter=True), "l2": F(),
                   "b1": F(people_or_pets=True), "k1": F(), "r1": F(mirror_near_camera=True)},
        "jobs": {"j1": {"cats": {"exterior": {"pool": ["e1", "e2"], "picked": "e1"}, "living": {"pool": ["l1", "l2"], "picked": "l1"},
                                 "bathrooms": {"pool": ["b1"], "picked": "b1"}, "kitchen": {"pool": ["k1"], "picked": "k1"},
                                 "bedrooms": {"pool": ["r1"], "picked": "r1"}}}}}
sim = rf.simulate(data)
row = {r["cat"]: r for r in sim["rows"]}
check("F10 exterior: the photo with fewer risk flags is picked (e1 street+far -> e2)", row["exterior"]["new"] == "e2", row["exterior"])
check("F11 interior: deprioritized photo replaced by a clean one (l1 clutter -> l2)", row["living"]["new"] == "l2")
check("F12 a room whose only photo is excluded (people) is skipped when >= 3 rooms remain", row["bathrooms"]["new"] is None and sim["rooms_skipped"] == 1, sim)
check("F13 a large mirror near the camera is only deprioritized: the only bedroom photo is kept", row["bedrooms"]["new"] == "r1")
check("F14 counts: 2 picks changed, 1 production pick was an excluded photo", sim["changed"] == 2 and sim["picked_excluded"] == 1, sim)
small = {"photos": {"b1": F(people_or_pets=True), "k1": F(), "x1": F(people_or_pets=True)},
         "jobs": {"j2": {"cats": {"bathrooms": {"pool": ["b1"], "picked": "b1"}, "kitchen": {"pool": ["k1"], "picked": "k1"},
                                  "exterior": {"pool": ["x1"], "picked": "x1"}}}}}
s2 = rf.simulate(small)
tie = {"photos": {"a": F(), "b": F()}, "jobs": {"j3": {"cats": {"living": {"pool": ["a", "b"], "picked": "b"}}}}}
check("F16 same risk: production's own pick stays", rf.simulate(tie)["rows"][0]["new"] == "b" and rf.simulate(tie)["changed"] == 0)
check("F15 fewer than 3 rooms left: the risky interior room is kept; an exterior is never skipped", s2["rooms_skipped"] == 0 and s2["rooms_kept_risky"] == 2, s2)
print("FAILS:", fails)
sys.exit(1 if fails else 0)
