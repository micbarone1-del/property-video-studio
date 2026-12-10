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

# R7c (Opus review of block 222): skipping must leave enough photos for a full standard video
bc = {"exterior": [P("exterior", "e1")], "living": [P("living", "l1")], "kitchen": [P("kitchen", "k1")], "bedrooms": [P("bedrooms", "r1")],
      "bathrooms": [P("bathrooms", "b1", people_or_pets=True), P("bathrooms", "b2", people_or_pets=True)]}
s = ls.filter_risky_candidates(bc, describe=describe, skip_rooms=True)
check("R7c 4 photos would be left (fewer than a 6-scene video): the room is kept, the job is not failed for missing photos",
      names(bc)["bathrooms"] == ["b1", "b2"] and s["rooms_skipped"] == [] and s["kept_risky"] == ["bathrooms"], s)

# R6-R9: skipping a room (phase 2, Michele: "3 ambienti compresi esterni"), only in the standard selection (skip_rooms)
bc = {"exterior": [P("exterior", "e1"), P("exterior", "e2")], "living": [P("living", "l1"), P("living", "l2")], "kitchen": [P("kitchen", "k1"), P("kitchen", "k2")],
      "bathrooms": [P("bathrooms", "b1", people_or_pets=True)]}
s = ls.filter_risky_candidates(bc, describe=describe, skip_rooms=True)
check("R6 an interior room with only excluded photos is skipped when 3 environments (exterior included) remain", bc["bathrooms"] == [] and s["rooms_skipped"] == ["bathrooms"], s)
bc = {"exterior": [P("exterior", "e1")], "living": [P("living", "l1")], "bathrooms": [P("bathrooms", "b1", people_or_pets=True)]}
s = ls.filter_risky_candidates(bc, describe=describe, skip_rooms=True)
check("R7 fewer than 3 would remain: the room is kept, its photo usable again (risk_kept)", names(bc)["bathrooms"] == ["b1"] and s["kept_risky"] == ["bathrooms"]
      and bc["bathrooms"][0]["risk_excluded"] is False and bc["bathrooms"][0]["risk_kept"] is True, s)
bc = {"exterior": [P("exterior", "e1")], "living": [P("living", "l1")], "kitchen": [P("kitchen", "k1")], "bathrooms": [P("bathrooms", "b1", people_or_pets=True)]}
s = ls.filter_risky_candidates(bc, describe=describe)
check("R7b without skip_rooms (premium: narration written first; alternative pool) no room is skipped", names(bc)["bathrooms"] == ["b1"] and s["rooms_skipped"] == [], s)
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
check("R14 the walk stops at 2 safe photos: l0 (clutter) does not count, l1 and l2 do, l3-l7 not asked", asked == ["l0", "l1", "l2"], asked)
pool = [P("living", f"l{i}", busy_clutter=True) for i in range(8)]
asked = []
ls.filter_risky_candidates({"living": pool}, describe=lambda c, p: asked.append(p["name"]) or describe(c, p))
check("R14b no safe photo: the whole ranking pool is described and no more (6 photos: the cost bound)", len(asked) == 6, asked)

# R23-R28: 2026-12-10 lazy walk (Michele: "le domande aggiuntive sulle foto che rimangono, cosi ne prende 10-15")
pool = [P("living", "l0", people_or_pets=True), P("living", "l1", mirror_near_camera=True), P("living", "l2"), P("living", "l3"), P("living", "l4")]
asked = []
bc = {"living": pool}
sm = ls.filter_risky_candidates(bc, describe=lambda c, p: asked.append(p["name"]) or describe(c, p))
check("R23 a photo with people and a risky one do not count as safe: walk l0-l3, l4 unchecked; l0 out; checked before unchecked",
      asked == ["l0", "l1", "l2", "l3"] and names(bc)["living"] == ["l2", "l3", "l1", "l4"] and sm["unchecked"] == 1, (asked, names(bc), sm))
pool = [P("living", "l0", fail=True), P("living", "l1", fail=True), P("living", "l2"), P("living", "l3")]
asked = []
ls.filter_risky_candidates({"living": pool}, describe=lambda c, p: asked.append(p["name"]) or describe(c, p))
check("R24 a failed description does not count as safe (the walk goes on)", asked == ["l0", "l1", "l2", "l3"], asked)
pool = [P("bedrooms", "r0"), P("bedrooms", "r1"), P("bedrooms", "r2")]
pool[0]["feature_visible"] = False
asked = []
ls.filter_risky_candidates({"bedrooms": pool}, describe=lambda c, p: asked.append(p["name"]) or describe(c, p))
check("R25 a photo without the room's feature does not count as safe", asked == ["r0", "r1", "r2"], asked)
# the view order moves an unchecked photo up: risk_vet_head checks it; with people it leaves the room
pool = [P("living", "l0"), P("living", "l1"), P("living", "l2", people_or_pets=True), P("living", "l3"), P("living", "l4")]
bc = {"living": pool}
asked = []
d = lambda c, p: asked.append(p["name"]) or describe(c, p)
ls.filter_risky_candidates(bc, describe=d)
bc["living"] = [bc["living"][0], bc["living"][2], bc["living"][3], bc["living"][1], bc["living"][4]]   # l1 same view as l0: moved behind
vs = ls.risk_vet_head(bc, describe=d, depth=3)
check("R26 after the view order the first 3 of a room are checked: l2 (people) leaves, l3 checked and moves up, l4 stays unchecked",
      names(bc)["living"] == ["l0", "l3", "l1", "l4"] and asked == ["l0", "l1", "l2", "l3"] and vs == {"checked": 2, "excluded": 1}
      and bc["living"][3].get("risk_unchecked"), (names(bc), asked, vs))
bc = {"living": [P("living", "l0", people_or_pets=True)]}
bc["living"][0]["risk_unchecked"] = True
ls.risk_vet_head(bc, describe=describe)
check("R27 risk_vet_head never empties a room: its last photo stays (risk_kept)", names(bc)["living"] == ["l0"] and bc["living"][0].get("risk_kept"))
os.environ["PVS_RISK_SELECTION"] = "0"
check("R28 PVS_RISK_SELECTION=0: risk_vet_head does nothing", ls.risk_vet_head({"living": [P("living", "x")]}, describe=describe) == {"enabled": False})
os.environ.pop("PVS_RISK_SELECTION")

# R18-R20: review of block 221
ls._RISK_CACHE.clear()
calls = []
real_unc = ls._risk_checklist_uncached
ls._risk_checklist_uncached = lambda p: calls.append(p["url"]) or ls.risk_clean({"busy_clutter": True})
a = ls._risk_checklist("living", {"url": "https://example.invalid/x.jpg"}); b = ls._risk_checklist("living", {"url": "https://example.invalid/x.jpg"})
check("R18 a photo is described once per process (the second selection of the same job does not pay again)", len(calls) == 1 and a == b and a["busy_clutter"])
ls._risk_checklist_uncached = real_unc
ls._RISK_CACHE.clear()
check("R19 the gap note names photos left out for people", "people or animals" in ls._quality_gap_note([{"risk_excluded": True}]) and ls._quality_gap_note([{}]) == "")
real_cr = ls._categorize_and_rank_photos
ls._categorize_and_rank_photos = lambda photos, cats: {cats[0]: [dict(photos[0], risk_excluded=True), dict(photos[1])]}
alt = ls.pick_alternative_photo({"candidate_urls": {"bathrooms": ["https://example.invalid/p1.jpg", "https://example.invalid/p2.jpg"]}, "selected": {}}, "bathrooms")
check("R20 an alternative photo for a rework is never one with people", alt["photo"] and alt["photo"]["url"].endswith("p2.jpg"), alt)
real_rc = ls._risk_checklist
ls._risk_checklist = lambda c, p: ls.risk_clean({"people_or_pets": p["url"].endswith("p2.jpg")})
ls._categorize_and_rank_photos = lambda photos, cats: {cats[0]: [dict(photos[0], risk_excluded=True), dict(photos[1], risk_unchecked=True), dict(photos[2], risk_unchecked=True)]}
alt = ls.pick_alternative_photo({"candidate_urls": {"bathrooms": [f"https://example.invalid/p{i}.jpg" for i in (1, 2, 3)]}, "selected": {}}, "bathrooms")
check("R31 an unchecked alternative photo is checked before use: p2 (people) skipped, p3 chosen", alt["photo"] and alt["photo"]["url"].endswith("p3.jpg"), alt)
ls._risk_checklist = real_rc
ls._categorize_and_rank_photos = real_cr

# R21-R22: the room order the narration is written from leaves a skipped room out; acceptance is unchanged
ph = [P("exterior", "e1"), P("living", "l1"), P("bathrooms", "b1")]
ph[2]["risk_excluded"] = True
check("R21 derive_available_category_order leaves out a room whose photos are excluded for risk", ls.derive_available_category_order(ph) == ["exterior", "living"])
src0 = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "listing_scraper.py")).read()
acc = src0[src0.index("def check_listing_acceptance"):]
acc = acc[:acc.index("\ndef ", 10)]
check("R22 the acceptance check (Relinx refusals) does not read the risk flags", "risk" not in acc)

# R15-R16: wiring
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "listing_scraper.py")).read()
car = src[src.index("def _categorize_and_rank_photos"):src.index("QUALITY_RANKING_PROMPT =")]
check("R15 one place: inside _categorize_and_rank_photos, after the quality filter and before order_distinct_views",
      car.index("filter_poor_quality_candidates(by_category)") < car.index("filter_risky_candidates(by_category, skip_rooms=skip_risky_rooms)") < car.index("order_distinct_views(by_category)"))
check("R15b risk_vet_head runs after order_distinct_views, inside the same shared step",
      car.index("order_distinct_views(by_category)") < car.index("risk_vet_head(by_category)"))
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
# R29: calls on a listing like the real ones (7 rooms x 6 photos, all safe): before 42 checklists, now 2 per room + head check of the 3rd
cnt = []
ls._risk_checklist = lambda c, p: cnt.append(1) or describe(c, p)
big = [P(c, f"{c}{i}") for c in ("exterior", "living", "kitchen", "bedrooms", "bathrooms", "outdoor") for i in range(6)]
sel = ls.select_photos_for_scene_count(big, 6)
check("R29 a 36-photo listing, all safe: 2 checklists per room (12, was 36), 6 scenes selected", len(cnt) == 12 and sel["total_selected"] == 6, len(cnt))
ls._risk_checklist = describe
# R30: the backfill takes a 3rd photo of a room: it is checked when taken; with people it is skipped and the next one is used
photos = [P("exterior", "e1"), P("exterior", "e2"), P("exterior", "e3", people_or_pets=True), P("exterior", "e4"), P("living", "l1"), P("living", "l2")]
cnt.clear()
ls._risk_checklist = lambda c, p: cnt.append(p["name"]) or describe(c, p)
sel = ls.select_photos_for_scene_count(photos, 5)
picked = {c: [p["name"] for p in pl] for c, pl in sel["selected"].items()}
check("R30 backfill: the 3rd exterior (people) is checked when taken and skipped, e4 used instead, nothing with people selected",
      "e3" not in sum(picked.values(), []) and "e4" in picked.get("exterior", []) and "e3" in cnt, (picked, cnt))
photos = [P("exterior", "e1"), P("exterior", "e2"), P("living", "l1"), P("living", "l2"), P("kitchen", "k1"), P("bedrooms", "r1"),
          P("bathrooms", "b1", people_or_pets=True), P("bathrooms", "b2", people_or_pets=True)]
sel = ls.select_photos_for_scene_count(photos, 6)
picked = {c: [p["name"] for p in pl] for c, pl in sel["selected"].items()}
order = ls.derive_available_category_order(photos)
sel2 = ls.select_photos_for_scene_count(photos, 5)
check("R17b real selection: the bathroom (only photos with people) is skipped, 6 scenes filled from other rooms, the narration's room order has no bathroom, a second selection agrees",
      "bathrooms" not in picked and sel["total_selected"] == 6 and "bathrooms" not in order and "bathrooms" not in sel2["selected"], (picked, order))

print(f"\nRESULT: {sum(res)} PASS / {len(res) - sum(res)} FAIL")
sys.exit(0 if all(res) else 1)
