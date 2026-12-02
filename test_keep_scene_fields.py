"""test_keep_scene_fields.py - 2026-12-02 (register blocks 141-142): a scene list sent by the main page (7 fields) must not erase what the server knows about
each scene (category, anchor, depth, watermark finding...). Seen on real jobs 748be538 and 575efc11 (reworked from the main page): category/anchor/depth gone.
Pure: the helper is run on its own; the two routes are checked in the source."""
import ast, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
FAILS = 0
def check(name, ok, info=""):
    global FAILS
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  -- " + str(info)[:300])); FAILS += 0 if ok else 1
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "api_server.py"), encoding="utf-8").read()
tree = ast.parse(src)
fn = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_keep_scene_fields"), None)
check("K0 the helper exists", fn is not None)
ns = {}
if fn:
    exec(ast.get_source_segment(src, fn), ns)
    keep = ns["_keep_scene_fields"]
    old = [{"scene_id": "sc_a", "caption": "a", "category": "kitchen", "anchor": "the stove", "anchor_side": "left", "depth": "deep", "overlay_detected": True, "remove_watermark": True},
           {"scene_id": "sc_b", "caption": "b", "category": "living", "depth": "medium"}]
    sent = [{"scene_id": "sc_b", "caption": "B2", "duration": 6, "remove_watermark": False},
            {"scene_id": "sc_a", "caption": "A2", "remove_watermark": False},
            {"scene_id": "sc_new", "caption": "new"}]
    out = keep(old, sent)
    a, b, n = out[1], out[0], out[2]
    check("K1 the fields the page does not send come back from the saved scene (category, anchor, depth, watermark finding)",
          a.get("category") == "kitchen" and a.get("anchor") == "the stove" and a.get("anchor_side") == "left" and a.get("depth") == "deep" and a.get("overlay_detected") is True, a)
    check("K2 the fields the page sends win (caption, remove_watermark)", a["caption"] == "A2" and a["remove_watermark"] is False and b["caption"] == "B2" and b["duration"] == 6, (a, b))
    check("K3 matched by id, not by position (the page reordered the scenes)", b.get("category") == "living" and b.get("depth") == "medium", b)
    check("K4 a new scene inherits nothing", n == {"scene_id": "sc_new", "caption": "new"}, n)
    check("K5 order and length are the page's", [s["scene_id"] for s in out] == ["sc_b", "sc_a", "sc_new"])
    check("K6 the saved list is not changed", old[0]["caption"] == "a" and "duration" not in old[1])
    check("K7 no saved list / scenes without id: the page's list as it is", keep(None, sent) == sent and keep(old, [{"caption": "x"}]) == [{"caption": "x"}])
    lold = [{"scene_id": "sc_l", "pov_movement": "walk_in", "learn_applied": "r1", "learn_prev_move": "orbit", "depth": "deep"}]
    same = keep(lold, [{"scene_id": "sc_l", "pov_movement": "walk_in"}])[0]
    changed = keep(lold, [{"scene_id": "sc_l", "pov_movement": "pan_left"}])[0]
    check("K13 the learning marks stay when the movement is the same, and go when the operator picked another movement (Opus review)",
          same.get("learn_applied") == "r1" and "learn_applied" not in changed and "learn_prev_move" not in changed and changed.get("depth") == "deep", (same, changed))
def body(name):
    f = next(n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name)
    return ast.get_source_segment(src, f)
rb = body("redo_scenes_batch")
check("K8 redo-batch keeps the fields BEFORE it replaces the scene list",
      "_keep_scene_fields(" in rb and rb.index("_keep_scene_fields(") < rb.index('job["scenes_config"] = new_scenes_config'))
rd = body("resync_draft")
check("K9 the draft resync keeps them too", "_keep_scene_fields(" in rd and rd.index("_keep_scene_fields(") < rd.index('job["scenes_config"] = scenes_config'))
import listing_scraper as ls
sel = {"selected": {"exterior": [{"url": "e", "overlay_vision": "marked"}], "living": [{"url": "l", "overlay": "portal"}], "kitchen": [{"url": "k", "overlay": "none"}]}}
cfg = ls.build_standard_video_scenes_config(sel, {}, 5, remove_watermark=True)
flags = {c["category"]: c.get("overlay_detected") for c in cfg}
check("K10 the URL scenes say which photo has a watermark / logo (the page warns when removal is off)",
      flags.get("exterior") is True and flags.get("living") is True and flags.get("kitchen") is False, flags)
cfgp = ls.build_premium_video_scenes_config({"selected": {"exterior": [{"url": "e", "overlay_vision": "marked"}]}}, {}, 5, remove_watermark=True) if hasattr(ls, "build_premium_video_scenes_config") else []
check("K11 premium scenes say it too", bool(cfgp) and cfgp[0].get("overlay_detected") is True, cfgp[:1])
alt = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "alt_photo_rework.py"), encoding="utf-8").read()
check("K12 an alternative photo does not keep the old photo's anchor / depth (now kept by the merge)", 'for k in ("anchor", "anchor_side", "depth"):' in alt and "sc.pop(k, None)" in alt)
cfgr = ls.build_standard_video_scenes_config(sel, {}, 5, remove_watermark=False)
check("K14 partner jobs (removal off on purpose) never get the warning (Michele: link jobs only)", not any(c.get("overlay_detected") for c in cfgr), [c.get("overlay_detected") for c in cfgr])
check("K15 an alternative photo in a partner job does not get it either", 'job.get("source") != "relinx" and' in alt)
print("FAILS", FAILS); sys.exit(1 if FAILS else 0)
