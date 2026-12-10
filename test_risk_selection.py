"""RISK-SELECTION (2026-12-10, register block 221): PROVISIONAL risk criteria in the photo selection. Zero cost: the checklist call is replaced
by a fake describe(); the real selection functions run on fake photos. Run: venv/bin/python test_risk_selection.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import listing_scraper as ls
res = []
def check(n, ok, info=""):
    res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"  -- {info}"))

def P(cat, name, **flags):
    return {"url": f"https://example.invalid/{name}.jpg", "category": cat, "name": name, "_flags": flags}
def describe(cat, p):
    if p["_flags"].get("fail"):
        return None
    return ls.risk_clean({k: v for k, v in p["_flags"].items()})
names = lambda bc: {c: [p["name"] for p in pl] for c, pl in bc.items()}

# R1-R4: deprioritise and exclude inside one category
bc = {"bathrooms": [P("bathrooms", "b1", mirror_near_camera=True), P("bathrooms", "b2"), P("bathrooms", "b3", busy_clutter=True, mirror_near_camera=True)],
      "living": [P("living", "l1"), P("living", "l2")], "exterior": [P("exterior", "e1")], "bedrooms": [P("bedrooms", "r1")]}
s = ls.filter_risky_candidates(bc, describe=describe)
check("R1 the 14d49346 case: a bathroom with a mirror near the camera goes behind a safer bathroom photo", names(bc)["bathrooms"] == ["b2", "b1", "b3"], names(bc))
check("R2 the ranking breaks ties (same score: order unchanged)", names(bc)["living"] == ["l1", "l2"])
check("R3 the report fields: flags and score on each described photo", bc["bathrooms"][1]["risk"] == {"mirror_near_camera": True} and bc["bathrooms"][2]["risk_score"] == 2)
check("R4 summary: moved category listed, nothing excluded", s["moved"] == ["bathrooms"] and s["excluded"] == 0 and s["described"] == 7, s)

bc = {"living": [P("living", "l1", people_or_pets=True), P("living", "l2", busy_clutter=True)], "exterior": [P("exterior", "e1")], "kitchen": [P("kitchen", "k1")]}
ls.filter_risky_candidates(bc, describe=describe)
check("R5 a photo with people leaves the pool even when it ranked first", names(bc)["living"] == ["l2"] and bc["living"][0]["risk_excluded"] is False)

# R6-R9: skipping a room, minimum 3 rooms, exteriors never skipped
bc = {"exterior": [P("exterior", "e1")], "living": [P("living", "l1")], "kitchen": [P("kitchen", "k1")], "bathrooms": [P("bathrooms", "b1", people_or_pets=True)]}
s = ls.filter_risky_candidates(bc, describe=describe)
check("R6 an interior room with only excluded photos is skipped when 3 rooms remain", bc["bathrooms"] == [] and s["rooms_skipped"] == ["bathrooms"], s)
bc = {"exterior": [P("exterior", "e1")], "living": [P("living", "l1")], "bathrooms": [P("bathrooms", "b1", people_or_pets=True)]}
s = ls.filter_risky_candidates(bc, describe=describe)
check("R7 fewer than 3 rooms would remain: the room is kept with its photo (report: kept_risky)", names(bc)["bathrooms"] == ["b1"] and s["kept_risky"] == ["bathrooms"], s)
bc = {"exterior": [P("exterior", "e1", people_or_pets=True), P("exterior", "e2", people_or_pets=True, street_or_vehicles=True)], "living": [P("living", "l1")],
      "kitchen": [P("kitchen", "k1")], "bedrooms": [P("bedrooms", "r1")]}
s = ls.filter_risky_candidates(bc, describe=describe)
check("R8 an exterior is never skipped, its photos stay", names(bc)["exterior"] == ["e1", "e2"] and "exterior" in s["kept_risky"], s)
bc = {"exterior": [P("exterior", "e1", street_or_vehicles=True, far_background=True), P("exterior", "e2", mirror_near_camera=True)]}
ls.filter_risky_candidates(bc, describe=describe)
check("R9 exteriors are scored with the exterior flags (a mirror does not count outside)", names(bc)["exterior"] == ["e2", "e1"])

# R10-R12: safety
bc = {"kitchen": [P("kitchen", "k1", fail=True, people_or_pets=True), P("kitchen", "k2")]}
s = ls.filter_risky_candidates(bc, describe=describe)
check("R10 a failed description keeps the photo, score 0, not excluded", names(bc)["kitchen"] == ["k1", "k2"] and bc["kitchen"][0]["risk"] is None and s["failed"] == 1, s)
bc = {"bedrooms": [P("bedrooms", "r1"), P("bedrooms", "r2", busy_clutter=True)]}
bc["bedrooms"][0]["feature_visible"] = False
ls.filter_risky_candidates(bc, describe=describe)
check("R11 a photo without the room's feature (no bed) stays behind even when it is safer", names(bc)["bedrooms"] == ["r2", "r1"])
bc = {"living": [P("living", "l1", busy_clutter=True), P("living", "l2")]}
ls.filter_risky_candidates(bc, describe=lambda c, p: 1 / 0)
check("R12 the call raising keeps the ranking unchanged, no exception", names(bc)["living"] == ["l1", "l2"])
os.environ["PVS_RISK_SELECTION"] = "0"
bc = {"living": [P("living", "l1", people_or_pets=True)]}
check("R13 PVS_RISK_SELECTION=0: nothing asked, nothing changed", ls.filter_risky_candidates(bc, describe=describe) == {"enabled": False} and names(bc)["living"] == ["l1"])
os.environ.pop("PVS_RISK_SELECTION")
pool = [P("living", f"l{i}", busy_clutter=(i == 0)) for i in range(8)]
asked = []
ls.filter_risky_candidates({"living": pool}, describe=lambda c, p: asked.append(p["name"]) or describe(c, p))
check("R14 only the ranking pool is described (6 photos: the cost bound)", len(asked) == 6, asked)

# R15-R16: wiring
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "listing_scraper.py")).read()
car = src[src.index("def _categorize_and_rank_photos"):src.index("QUALITY_RANKING_PROMPT =")]
check("R15 one place: inside _categorize_and_rank_photos, after the quality filter and before order_distinct_views",
      car.index("filter_poor_quality_candidates(by_category)") < car.index("filter_risky_candidates(by_category)") < car.index("order_distinct_views(by_category)"))
import exp_risk_features as rf
check("R16 the experiment tool uses the production checklist and rules (one implementation)",
      rf.PROMPT is ls.RISK_PROMPT and rf.FLAGS is ls.RISK_FLAGS and rf.risk_of is ls.risk_of and rf.MIN_ROOMS == ls.RISK_MIN_ROOMS)

# R17: end to end through the real selection (ranking and other vision filters off / faked, no network)
os.environ.update({"PVS_QUALITY_CHECK": "0", "PVS_FEATURE_GATE": "0"})
ls.rank_photos_by_quality = lambda cat, c, max_to_compare=6: ls._tag_rank(c, "test")
ls.order_distinct_views = lambda bc, check=None: {}
ls._risk_checklist = describe
photos = [P("exterior", "e1"), P("living", "l1"), P("kitchen", "k1"), P("bedrooms", "r1"),
          P("bathrooms", "b1", mirror_near_camera=True), P("bathrooms", "b2"), P("outdoor", "o1", people_or_pets=True), P("outdoor", "o2")]
sel = ls.select_photos_for_scene_count(photos, 6)
picked = {c: [p["name"] for p in pl] for c, pl in sel["selected"].items()}
check("R17 real selection: bathroom without the mirror chosen, outdoor photo with people not chosen", picked.get("bathrooms") == ["b2"] and picked.get("outdoor") == ["o2"], picked)

print(f"\nRESULT: {sum(res)} PASS / {len(res) - sum(res)} FAIL")
sys.exit(0 if all(res) else 1)
