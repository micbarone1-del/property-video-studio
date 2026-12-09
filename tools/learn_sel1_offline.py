#!/usr/bin/env python3
"""LEARN-SEL-1, option B (Michele 2026-12-09): offline comparison of the photo ranking, current text vs the NEAR/EYE text.

Why: the ranking text (QUALITY_RANKING_PROMPT, 2026-10-27) still rewards "a point of interest FAR from the camera", while the camera target for Luma
moved to NEAR (2026-11-04, blind rounds judged by Michele: "Luma tries to reach the target within the 5 s", a far target makes it rush) and then to EYE
(fixed vertical feature at eye level). This script asks: on past jobs, would a ranking aligned with that decision pick a different photo?

What it does, per past job (most recent first, one job per listing):
  - rebuilds each category's ranking pool from the stored selection_report (candidate_urls minus the photos excluded in photo_audit, first 6: same cap as production);
  - ranks the pool with the PRODUCTION function rank_photos_by_quality twice: current text (rerun, to see Luma-free model noise) and NEAR/EYE text
    (only the one "FAR" line swapped, nothing else);
  - writes the three first choices (recorded, current rerun, NEAR/EYE) and copies the photos AS USED into an output folder for Michele to look at.
Nothing in jobs/ is written. Luma texts are not touched. Production code is not changed (the prompt swap lives only in this process).

Cost: one Sonnet call per ranked category per text; hard stop at --cap EUR (default 2.0), counted from real usage.

Run as root (the key is only in the production .env, never printed):
    cd /var/www/property-video-studio && set -a && . ./.env && set +a
    venv/bin/python /home/pvsdev/property-video-studio/tools/learn_sel1_offline.py --out /home/pvsdev/demo/learn_sel1 --jobs 10 --cap 2.0
"""
import argparse
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import listing_scraper as ls  # noqa: E402

JOBS_DIR = os.environ.get("PVS_JOBS_DIR", "/var/www/property-video-studio/jobs")

FAR_LINE = ("- A clear, fixed point of interest FAR from the camera in the middle of the frame (a window with a view, the far end of the room, a balcony opening) "
            "is a plus: it gives the video camera a safe, natural place to move toward. A photo whose centre is a near object, a blank wall close up, or a door is weaker.")
# Same rule the director uses for the camera target since 2026-11-04 (movement_director._EYE_NEAR), written as a ranking criterion.
NEAR_LINE = ("- The video camera will advance slowly toward a fixed VERTICAL feature at about eye level and must reach it calmly within five seconds: the video model "
             "tries to ARRIVE at its target before the shot ends, so a far target makes the camera rush. A photo with a clear fixed feature at NEAR or MIDDLE distance "
             "in the middle of the frame (a stretch of the near or middle wall, a window, the front of a sofa, bed, table or counter, a fireplace) is a plus. A photo "
             "whose main interest is very far away (a long corridor, a very deep room, a distant view or the far end of a long space) is weaker. A photo whose centre is "
             "a door, a blank wall right in front of the camera, or the floor is weaker. Fewer things the video model may animate or invent (curtains, plants, water, "
             "screens, open doors, people) is better.")


def load_jobs(n):
    rows = []
    for f in glob.glob(os.path.join(JOBS_DIR, "*", "job_meta.json")):
        try:
            d = json.load(open(f))
        except Exception:
            continue
        r = d.get("selection_report") or {}
        if not r.get("candidate_urls") or not r.get("selected"):
            continue
        name = (d.get("property_name") or d.get("title") or os.path.basename(os.path.dirname(f))).strip().lower()
        rows.append((r.get("generated_at", ""), os.path.basename(os.path.dirname(f)), name, r))
    rows.sort(reverse=True)
    seen_names, seen_urls, out = set(), set(), []
    for gen, jid, name, r in rows:
        urls = {u for v in r["candidate_urls"].values() for u in v}
        # one job per listing: same name, or most of its photos already seen (the same listing re-sent under another title)
        if name in seen_names or (urls and len(urls & seen_urls) > len(urls) / 2):
            continue
        seen_names.add(name)
        seen_urls |= urls
        out.append((jid, name, r))
    return out    # all listings, most recent first; main() stops after n listings with photos that can still be downloaded


def pool_for(r, cat):
    excluded = {a["url"] for a in r.get("photo_audit") or [] if a.get("excluded")}
    labels = {a["url"]: a.get("label") for a in r.get("photo_audit") or []}
    urls = [u for u in r["candidate_urls"].get(cat, []) if u not in excluded]
    seen, pool = set(), []
    for u in urls:
        if u not in seen:
            seen.add(u)
            pool.append({"url": u, "original_url": None, "category": cat, "label_it": labels.get(u) or ""})
    return pool[:6]


def downloadable(pool):
    """Old Relinx photo links expire (404) and manual uploads used a temporary local address: such a pool cannot be ranked again. Download only, no cost."""
    return all(ls.fetch_photo_bytes(p["url"], None, timeout=15)["ok"] for p in pool)


def first_url(ranked):
    return ranked[0]["url"] if ranked else None


def save_photo(url, path):
    f = ls.fetch_photo_bytes(url, None, timeout=20)
    if f["ok"]:
        with open(path, "wb") as fh:
            fh.write(f["content"])
        os.chmod(path, 0o644)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/home/pvsdev/demo/learn_sel1")
    ap.add_argument("--jobs", type=int, default=10)
    ap.add_argument("--cap", type=float, default=2.0)
    a = ap.parse_args()
    assert FAR_LINE in ls.QUALITY_RANKING_PROMPT, "the production ranking text changed: update FAR_LINE before running"
    current_text = ls.QUALITY_RANKING_PROMPT
    near_text = current_text.replace(FAR_LINE, NEAR_LINE)
    os.makedirs(a.out, exist_ok=True)
    os.chmod(a.out, 0o755)
    ls.reset_claude_usage()
    results, stopped, used, skipped = [], False, 0, []
    for jid, name, r in load_jobs(a.jobs):
        if used >= a.jobs:
            break
        pools = {cat: pool_for(r, cat) for cat in r["selected"]}
        pools = {cat: p for cat, p in pools.items() if len(p) >= 2}
        if not pools or not all(downloadable(p) for p in pools.values()):
            skipped.append(jid)
            print(f"{jid} skipped: photos no longer downloadable", flush=True)
            continue
        used += 1
        for cat, pool in pools.items():
            sel = r["selected"][cat]
            if ls._claude_usage["extra_cost_eur"] >= a.cap:
                stopped = True
                break
            recorded = (sel or [{}])[0].get("url")
            ls.QUALITY_RANKING_PROMPT = near_text
            near = ls.rank_photos_by_quality(cat, [dict(p) for p in pool])
            ls.QUALITY_RANKING_PROMPT = current_text
            cur = ls.rank_photos_by_quality(cat, [dict(p) for p in pool])
            row = {"job": jid, "listing": name[:60], "category": cat, "pool": len(pool),
                   "recorded": recorded, "current_rerun": first_url(cur), "near_eye": first_url(near),
                   "near_status": near[0].get("rank_status"), "current_status": cur[0].get("rank_status"),
                   "near_order": [pool.index(next(q for q in pool if q["url"] == p["url"])) + 1 for p in near],
                   "current_order": [pool.index(next(q for q in pool if q["url"] == p["url"])) + 1 for p in cur],
                   "cost_eur_so_far": round(ls._claude_usage["extra_cost_eur"], 3)}
            row["near_differs_from_recorded"] = row["near_eye"] != recorded
            row["rerun_differs_from_recorded"] = row["current_rerun"] != recorded
            # the fair comparison is rerun vs NEAR/EYE (same pool, same moment, only the one line differs); the recorded pick also went through the later
            # filters (room feature, quality, distinct views), so it is shown for reference only
            if row["near_eye"] != row["current_rerun"]:
                tag = f"{jid}_{cat}"
                save_photo(row["current_rerun"], os.path.join(a.out, f"{tag}_A_regola_attuale.jpg"))
                save_photo(row["near_eye"], os.path.join(a.out, f"{tag}_B_regola_vicino.jpg"))
            results.append(row)
            print(f"{jid} {cat:10s} pool {len(pool)}  near!=rerun {row['near_eye'] != row['current_rerun']}  rerun!=recorded {row['rerun_differs_from_recorded']}  "
                  f"spent {row['cost_eur_so_far']:.2f} EUR", flush=True)
        if stopped:
            print(f"STOP: cap {a.cap} EUR reached")
            break
    n = len(results)
    summary = {"categories_compared": n, "jobs": sorted({r["job"] for r in results}), "skipped_jobs": skipped,
               "near_differs_from_recorded": sum(r["near_differs_from_recorded"] for r in results),
               "rerun_differs_from_recorded": sum(r["rerun_differs_from_recorded"] for r in results),
               "near_differs_from_rerun": sum(r["near_eye"] != r["current_rerun"] for r in results),
               "fallbacks": sum(not str(r["near_status"]).startswith("ranked") or not str(r["current_status"]).startswith("ranked") for r in results),
               "cost_eur": round(ls._claude_usage["extra_cost_eur"], 3), "stopped_at_cap": stopped}
    out = os.path.join(a.out, "results.json")
    with open(out, "w") as fh:
        json.dump({"summary": summary, "rows": results, "near_line": NEAR_LINE}, fh, indent=1)
    os.chmod(out, 0o644)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
