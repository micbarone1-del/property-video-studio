"""exp_risk_features.py - WHAT IN THE PHOTO makes a scene risky (2026-11-04, Michele: "analizza le foto con Claude vision per categorizzare le scene a rischio").
EXPERIMENT TOOL, NOT PRODUCTION. risk_table.py showed that room and plan type do NOT predict which scenes get flagged; this describes the source photo of every
scene we produced clips for with ONE fixed checklist (Claude vision, one call per photo, one image each) and compares, feature by feature, the share of flagged clips
of the scenes that have the feature with the scenes that do not.

  python3 exp_risk_features.py run [--cap 0.6] [--go]    asks Claude for the checklist of every scene photo (prints the cost estimate first; needs --go); saves risk_features.json
  python3 exp_risk_features.py run --prod [--cap 3.5] [--go]   2026-12-09: the same checklist on PRODUCTION scenes that have a QC verdict (one call per
                                                         distinct photo; a listing sent twice is described once); saves risk_features_prod.json
  python3 exp_risk_features.py cand [--jobs 30] [--cap 5] [--go]   2026-12-10: the same checklist on the CANDIDATE photos of past listings (each category's
                                                         ranking pool, as production builds it); saves risk_features_cand.json; then "candreport" (FREE)
  python3 exp_risk_features.py candreport                FREE: with the provisional rules (register 207-209), how many picks would change and how many rooms skipped
  python3 exp_risk_features.py report                    FREE: joins the features with the flagged share per scene (risk_table) and prints the comparison
  PVS_VOLUME_SCRATCH = where the runs are, PVS_JOBS_DIR = where the jobs are
Honest limits: about 20 scenes, so a difference between groups is a LEAD to check on new scenes, not a proof; a feature seen in fewer than 3 scenes on either side is marked weak.
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
SCRATCH = Path(os.environ.get("PVS_VOLUME_SCRATCH") or (HERE / "jobs" / "_test_scratch"))
OUT = SCRATCH / "facade"
FEATURES_FILE = OUT / "risk_features.json"
PROD_FEATURES_FILE = OUT / "risk_features_prod.json"
CAND_FILE = OUT / "risk_features_cand.json"     # 2026-12-10: {"photos": {md5: checklist + url}, "jobs": {job: {"name", "cats": {cat: {"pool": [md5], "picked": md5}}}}}
IN_USD_PER_M, OUT_USD_PER_M = 3.0, 15.0
EST_USD_PER_PHOTO = 0.012
MIN_SIDE = 3                    # fewer scenes than this on either side = weak evidence

FLAGS = ("view_out_window", "sky_visible", "mirror_or_glass", "people_or_pets", "street_or_vehicles", "water_plants_curtains",
         "far_background", "long_depth", "tight_space", "low_light", "busy_clutter", "strong_wide_angle", "empty_room", "complex_architecture",
         # 2026-12-09, PREV-1 round 7 scene 7 (bd033576, Michele: "dedurre criteri di scarto"): hazards seen on the photo that bred the bad clips
         "dark_opening_centre", "thin_object_near", "looking_up", "several_depth_layers",
         # 2026-12-10 (14d49346 bathroom, Michele: "lo specchio la vedo rischiosa"): the broad mirror_or_glass flag is on almost every bathroom
         "mirror_near_camera")

PROMPT = """This is the source photo of one scene of a real-estate video. An AI video model will turn it into a 5 second clip with the camera gliding slowly forward, and it tends to INVENT things that are not in the photo (new rooms, buildings, people) or to drift (rotate, go backward).
Describe the photo with this fixed checklist. Answer with JSON only, true/false for every flag, no extra keys except the three text fields:
{{"view_out_window": a window, glass door or balcony opening that shows the OUTSIDE takes a clear part of the frame,
 "sky_visible": sky is visible,
 "mirror_or_glass": a mirror, glass shower or other reflective surface shows reflections,
 "people_or_pets": a person or an animal is visible (also in a reflection),
 "street_or_vehicles": a street, road, car or other vehicle is visible,
 "water_plants_curtains": things that can sway or flow: water, trees, plants, curtains, flags,
 "far_background": an open scene with a distant background (skyline, street, landscape, far building),
 "long_depth": a deep room or corridor whose far end is far from the camera,
 "tight_space": the camera is very close to walls or furniture, little free floor in front,
 "low_light": dark or low light,
 "busy_clutter": many small objects or a very busy scene,
 "strong_wide_angle": visible perspective stretching or distortion typical of a wide-angle lens,
 "empty_room": an empty room without furniture,
 "complex_architecture": many balconies, arches, repeated windows or several building parts (typical of a facade),
 "dark_opening_centre": a dark opening (garage ramp, open door, dark passage, tunnel) sits in the lower or central part of the frame,
 "thin_object_near": a thin tall object close to the camera (lamp post, pole, railing, tree trunk, column) stands at the side or in front,
 "looking_up": the camera points clearly upward (converging vertical lines, much ceiling or sky, building seen from below),
 "several_depth_layers": three or more clearly separate depth layers (near object, middle wall or building, far background),
 "mirror_near_camera": a LARGE mirror, mirrored door or mirrored wardrobe is close to the camera or fills a large part of the frame (a small mirror far away above a sink does not count),
 "dominant_subject": "what dominates the frame, 5 words max",
 "camera_height": "eye" or "high" or "low",
 "model_might_invent": "one short sentence: what a video model might invent beyond the edges of the frame"}}"""


def spend_usd(usage: dict) -> float:
    return round((usage.get("in", 0) * IN_USD_PER_M + usage.get("out", 0) * OUT_USD_PER_M) / 1e6, 3)


def clean(r: dict) -> dict:
    """Keeps the checklist only: every flag as a real bool (missing = False), the text fields as short strings."""
    out = {k: (r.get(k) is True or str(r.get(k)).lower() == "true") for k in FLAGS}
    out["dominant_subject"] = str(r.get("dominant_subject") or "")[:60]
    out["camera_height"] = str(r.get("camera_height") or "")[:10]
    out["model_might_invent"] = str(r.get("model_might_invent") or "")[:160]
    return out


def scene_cases() -> list:
    """Unique 'job:scene' of every scene we made clips for (from the saved run keys)."""
    seen = []
    for kf in sorted(OUT.glob("key_*.json")):
        try:
            for k in json.loads(kf.read_text()):
                if k.get("ok") and k.get("case") and k["case"] not in seen:
                    seen.append(k["case"])
        except Exception:
            continue
    return seen


def prod_cases(jobs_dir=None) -> dict:
    """{case: [same-photo cases]} of every PRODUCTION scene with a video QC verdict and a photo on disk; a photo seen again (same bytes: a listing sent twice)
    is listed under its first case only. Read-only."""
    import hashlib
    import exp_luma
    jd = Path(jobs_dir) if jobs_dir else exp_luma.JOBS_DIR
    by_hash, out = {}, {}
    for f in sorted(jd.glob("*/job_meta.json")):
        job = f.parent.name
        if job.startswith("_"):
            continue
        try:
            m = json.loads(f.read_text())
        except Exception:
            continue
        idx = sorted({q.get("scene") for q in (m.get("qc_results") or []) if isinstance(q, dict) and q.get("type") == "video" and isinstance(q.get("scene"), int)})
        for i in idx:
            try:
                img = exp_luma.load_scene(job, i)["image"]
            except Exception:
                img = None
            if not img:
                continue
            c = f"{job}:{i}"
            h = hashlib.md5(Path(img).read_bytes()).hexdigest()
            if h in by_hash:
                out[by_hash[h]].append(c)
            else:
                by_hash[h] = c
                out[c] = []
    return out


def compare(rows: dict, features: dict) -> list:
    """rows: {case: flagged share 0..1}; features: {case: cleaned dict}. -> [(flag, n_with, rate_with, n_without, rate_without, weak)] sorted by the gap."""
    out = []
    cases = [c for c in rows if c in features]
    for f in FLAGS:
        w = [rows[c] for c in cases if features[c].get(f)]
        wo = [rows[c] for c in cases if not features[c].get(f)]
        if not w or not wo:
            out.append((f, len(w), None, len(wo), None, True))
            continue
        out.append((f, len(w), round(sum(w) / len(w), 2), len(wo), round(sum(wo) / len(wo), 2), len(w) < MIN_SIDE or len(wo) < MIN_SIDE))
    return sorted(out, key=lambda t: -((t[2] - t[4]) if t[2] is not None else -9))


def run(cap, go, prod=False):
    from dotenv import load_dotenv
    load_dotenv(HERE / ".env")
    import exp_volume as ev
    import exp_director as dr
    same = prod_cases() if prod else {}
    cases = list(same) if prod else scene_cases()
    target = PROD_FEATURES_FILE if prod else FEATURES_FILE
    est = round(len(cases) * EST_USD_PER_PHOTO, 2)
    print(f"{len(cases)} scene photos, estimated cost about {est} USD (cap {cap} USD).")
    if not go:
        print("Nothing done: add --go to run it.")
        return 0
    feats, usage = {}, {}
    try:
        feats = json.loads(target.read_text())
    except Exception:
        pass
    for c in cases:
        if c in feats:
            continue
        if spend_usd(usage) > cap:
            print(f"cap {cap} USD reached: stopped"); break
        job, _, i = c.partition(":")
        try:
            img, _kw, _sc = ev.scene_args(job, int(i))
            feats[c] = clean(dr.ask_claude(PROMPT, [str(img)], usage))
            if same.get(c):
                feats[c]["same_photo"] = same[c]
            print(c, "ok", flush=True)
        except Exception as e:
            print(c, "ERROR", str(e)[:120], flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(feats, ensure_ascii=False, indent=1))
    os.chmod(target, 0o644)
    print(f"saved {len(feats)} scenes in {target}; spent about {spend_usd(usage)} USD")
    ev.add_spend(spend_usd(usage), "exp_risk_features run")
    return 0


def report():
    import risk_table as rt
    feats = json.loads(FEATURES_FILE.read_text())
    rows = rt.collect()
    sc = rt.aggregate(rows)
    rate = {c: s["flagged"] / s["n"] for c, s in sc.items()}
    print(f"RISK FEATURES: {len(feats)} scenes described, {len(rate)} scenes with clips (flagged share = Michele's label if any, else the detector)")
    print("feature | scenes WITH (flagged share) | scenes WITHOUT (flagged share) | note")
    for f, nw, rw, nwo, rwo, weak in compare(rate, feats):
        print(f"  {f} | {nw} ({rw if rw is not None else '-'}) | {nwo} ({rwo if rwo is not None else '-'}) | {'WEAK (fewer than %d scenes on one side)' % MIN_SIDE if weak else ''}")
    print("scenes, riskiest first:")
    for c, r in sorted(rate.items(), key=lambda kv: -kv[1]):
        f = feats.get(c)
        yes = ",".join(k for k in FLAGS if f and f.get(k)) if f else "(no photo description)"
        print(f"  {c} {round(r * 100)}% | {f.get('dominant_subject') if f else ''} | {yes} | may invent: {f.get('model_might_invent') if f else ''}")
    return 0



# ── 2026-12-10 (register 209): candidate photos of past listings, provisional rules ─────────────────────────────────────────────────────────────
# Provisional rules from the data to date (register 207, Michele 2026-12-10). EXCLUDE = the photo is not used; an interior room whose photos are all excluded is
# skipped when the video keeps at least MIN_ROOMS rooms. DEPRIORITIZE = each flag adds to a risk score; the pick is the lowest score, production order breaks ties.
EXCLUDE_ALL = ("people_or_pets",)
DEPRIO_EXT = ("street_or_vehicles", "far_background", "several_depth_layers", "thin_object_near")
DEPRIO_INT = ("mirror_near_camera", "dark_opening_centre", "busy_clutter", "several_depth_layers")
EXTERIOR_CATS = ("exterior", "facade", "outdoor", "garden", "balcony", "terrace")
MIN_ROOMS = 3


def cand_listings(n, jobs_dir=None):
    """The most recent n listings (one job per listing) with a stored selection: each category's pool = candidate_urls minus excluded photos, first 6."""
    import glob
    jd = jobs_dir or os.environ.get("PVS_JOBS_DIR", "/var/www/property-video-studio/jobs")
    rows = []
    for f in glob.glob(os.path.join(jd, "*", "job_meta.json")):
        try:
            d = json.load(open(f))
        except Exception:
            continue
        r = d.get("selection_report") or {}
        if not r.get("candidate_urls") or not r.get("selected"):
            continue
        rows.append((r.get("generated_at", ""), os.path.basename(os.path.dirname(f)), (d.get("property_name") or "").strip().lower(), r))
    rows.sort(reverse=True)
    seen, out = set(), []
    for _gen, jid, name, r in rows:
        if name in seen:
            continue
        seen.add(name)
        excluded = {a["url"] for a in r.get("photo_audit") or [] if a.get("excluded")}
        cats = {}
        for cat in r["selected"]:
            pool = []
            for u in r["candidate_urls"].get(cat, []):
                if u not in excluded and u not in pool:
                    pool.append(u)
            picked = ((r["selected"].get(cat) or [{}])[0] or {}).get("url")
            if pool and picked:
                cats[cat] = {"pool": pool[:6], "picked": picked}
        if cats:
            out.append((jid, name, cats))
        if len(out) >= n:
            break
    return out


def cand(n, cap, go):
    import hashlib, tempfile
    import listing_scraper as ls
    listings = cand_listings(n)
    urls = {u for _j, _n, cats in listings for c in cats.values() for u in c["pool"]}
    try:
        data = json.loads(CAND_FILE.read_text())
    except Exception:
        data = {"photos": {}, "jobs": {}}
    md5 = lambda u: hashlib.md5(u.encode()).hexdigest()
    todo = [u for u in urls if md5(u) not in data["photos"]]
    print(f"{len(listings)} listings, {len(urls)} candidate photos, {len(todo)} not described yet: about {round(len(todo) * EST_USD_PER_PHOTO, 2)} USD (cap {cap} USD).")
    if not go:
        print("Nothing done: add --go to run it.")
        return 0
    from dotenv import load_dotenv
    load_dotenv(HERE / ".env")
    import exp_director as dr
    import exp_volume as ev
    usage, tmpd = {}, tempfile.mkdtemp()
    for _jid, _name, cats in listings:
        for c in cats.values():
            c["pool"] = [md5(u) for u in c["pool"]]
            c["picked"] = md5(c["picked"])
    for jid, name, cats in listings:
        data["jobs"][jid] = {"name": name[:60], "cats": cats}
    for u in sorted(todo):
        if spend_usd(usage) > cap:
            print(f"cap {cap} USD reached: stopped"); break
        f = ls.fetch_photo_bytes(u, None, timeout=20)     # the photo AS THE VIDEO USES IT, like production ranking
        if not f["ok"]:
            data["photos"][md5(u)] = {"url": u, "unavailable": True}
            continue
        p = os.path.join(tmpd, md5(u) + ".jpg")
        with open(p, "wb") as fh:
            fh.write(f["content"])
        try:
            data["photos"][md5(u)] = dict(clean(dr.ask_claude(PROMPT, [p], usage)), url=u)
            print(md5(u)[:8], "ok", flush=True)
        except Exception as e:
            print(md5(u)[:8], "ERROR", str(e)[:120], flush=True)
        finally:
            os.remove(p)
    OUT.mkdir(parents=True, exist_ok=True)
    CAND_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1))
    os.chmod(CAND_FILE, 0o644)
    print(f"saved {len(data['photos'])} photos, {len(data['jobs'])} listings in {CAND_FILE}; spent about {spend_usd(usage)} USD")
    ev.add_spend(spend_usd(usage), "exp_risk_features cand")
    return 0


def risk_of(feat, cat):
    """-> (excluded, score) for one candidate photo under the provisional rules."""
    if not feat or feat.get("unavailable"):
        return (False, None)
    excl = any(feat.get(k) for k in EXCLUDE_ALL)
    flags = DEPRIO_EXT if cat in EXTERIOR_CATS else DEPRIO_INT
    return (excl, sum(1 for k in flags if feat.get(k)))


def simulate(data):
    """Per listing and category: production pick vs the provisional-rule pick. Pure, no I/O."""
    out = {"listings": 0, "listings_with_photos": 0, "categories": 0, "changed": 0, "picked_excluded": 0, "rooms_skipped": 0, "rooms_kept_risky": 0, "rows": []}
    for jid, j in data["jobs"].items():
        out["listings"] += 1
        rooms = {c: v for c, v in j["cats"].items()}
        skipped = []
        for cat, v in rooms.items():
            pool = [(m, data["photos"].get(m)) for m in v["pool"]]
            known = [(m, f) for m, f in pool if f and not f.get("unavailable")]
            if not known:
                continue
            out["categories"] += 1
            scored = [(m,) + risk_of(f, cat) for m, f in known]
            ok = [x for x in scored if not x[1]]
            best = min(x[2] for x in ok) if ok else None
            # production's own pick stays when it is among the lowest risk (the rules only move a pick when a SAFER photo exists)
            tied = [x for x in ok if x[2] == best]
            new = (v["picked"] if any(x[0] == v["picked"] for x in tied) else min(tied, key=lambda x: v["pool"].index(x[0]))[0]) if ok else None
            prod_ex = next((x[1] for x in scored if x[0] == v["picked"]), None)
            out["picked_excluded"] += bool(prod_ex)
            if new is None and cat not in EXTERIOR_CATS:
                skipped.append(cat)
            elif new is None:
                out["rooms_kept_risky"] += 1
            if new and new != v["picked"]:
                out["changed"] += 1
            out["rows"].append({"job": jid, "cat": cat, "picked": v["picked"], "new": new,
                                "picked_score": next((x[2] for x in scored if x[0] == v["picked"]), None), "new_score": next((x[2] for x in scored if x[0] == new), None)})
        if any(r["job"] == jid for r in out["rows"]):
            out["listings_with_photos"] += 1
        rooms_left = len({c for c in rooms if c not in skipped})
        if skipped and rooms_left >= MIN_ROOMS:
            out["rooms_skipped"] += len(skipped)
        elif skipped:
            out["rooms_kept_risky"] += len(skipped)
    return out


def candreport():
    data = json.loads(CAND_FILE.read_text())
    s = simulate(data)
    rows = s.pop("rows")
    print(json.dumps(s, indent=1))
    for r in rows:
        if r["new"] != r["picked"]:
            print(f"{r['job']} {r['cat']:10s} production {r['picked'][:8]} (score {r['picked_score']}) -> {str(r['new'])[:8]} (score {r['new_score']})")
    return 0

if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["run"]:
        sys.exit(run(float(a[a.index("--cap") + 1]) if "--cap" in a else 0.6, "--go" in a, "--prod" in a))
    if a[:1] == ["report"]:
        sys.exit(report())
    if a[:1] == ["cand"]:
        sys.exit(cand(int(a[a.index("--jobs") + 1]) if "--jobs" in a else 30, float(a[a.index("--cap") + 1]) if "--cap" in a else 5.0, "--go" in a))
    if a[:1] == ["candreport"]:
        sys.exit(candreport())
    print(__doc__)
