"""COST-MADE-CLIPS (2026-12-10, register block 204): the job cost prices only the clips the provider made, or a generation it started and
probably billed (.lost.json). Found on 14d49346: a Luma read time-out left no clip, but the cost listed "6 clips". The real _record_actual_cost
is cut out of api_server.py and run on a scratch folder. No network, no jobs/, no cost."""
import os, sys, ast, tempfile, types
from pathlib import Path
sys.path.insert(0, os.getcwd())
import cost_tracker as ct
import clip_provenance as cp

fails, total = [], 0
def check(n, c, e=""):
    global total
    total += 1
    print(("PASS " if c else "FAIL ") + n + (f"  [{e}]" if (e and not c) else ""))
    if not c: fails.append(n)

scenes = [{"duration": 5}] * 6
full = ct.calculate_actual_cost(scenes, ["luma"] * 6, [], model_tier="luma", resolution="720p")
five = ct.calculate_actual_cost(scenes, ["luma"] * 6, [], model_tier="luma", resolution="720p", video_billed=[True, True, True, False, True, True])
one = ct.video_cost_for_clip("luma", 5, None, "720p")
check("C1 no mask -> every scene priced (old behaviour)", full["scenes"] == 6 and abs(full["video_eur"] - 6 * one) < 1e-3)
check("C2 one scene not billed -> 5 clips priced, label says 5", five["scenes"] == 5 and abs(five["video_eur"] - 5 * one) < 1e-3, five)
check("C3 the rest of the cost is unchanged (server share, Claude, upscale)",
      five["infra_eur"] == full["infra_eur"] and five["upscale_eur"] == full["upscale_eur"] and abs((full["total_eur"] - five["total_eur"]) - one) < 2e-3)
check("C4 a short mask counts the missing tail as billed", ct.calculate_actual_cost(scenes, ["luma"] * 6, [], model_tier="luma", video_billed=[True])["scenes"] == 6)
check("C5 the label shows the priced clips", "5 clips" in ct.format_cost_display(five)["lines"][0]["label"])

SRC = open("api_server.py").read()
TREE = ast.parse(SRC)
fn = next(ast.get_source_segment(SRC, n) for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name == "_record_actual_cost")
tmp = Path(tempfile.mkdtemp())
JOBS = {}
ns = dict(JOBS=JOBS, JOBS_DIR=tmp, job_resolution=lambda j: "720p", _get_rolling_monthly_job_count=lambda exclude_job=None: 30)
exec(fn, ns)

def run(jid, made, lost=(), sid_named=False):
    cfg = [{"scene_id": f"sc{i}", "duration": 5} for i in range(6)]
    c = tmp / jid / "clips"; c.mkdir(parents=True)
    for i in made:
        (c / (f"sc{i}.mp4" if sid_named else f"scene_{i:03d}.mp4")).write_bytes(b"x")
    for i in lost:
        cp.write_lost(c / (f"sc{i}.mp4" if sid_named else f"scene_{i:03d}.mp4"), {"id": "gen-1"}, 5)
    JOBS[jid] = {"claude_usage": {"cost_eur": 0.4}}
    ns["_record_actual_cost"](jid, cfg, ["luma"] * 6, [], True, True, "luma")
    return JOBS[jid]["cost_actual_raw"]

a = run("all", range(6))
check("C6 six clips made -> six priced", a["scenes"] == 6)
b = run("miss", [0, 1, 2, 4, 5])
check("C7 the 14d49346 case: scene 4 has no clip and no billed generation -> 5 priced", b["scenes"] == 5 and abs(a["video_eur"] - b["video_eur"] - one) < 1e-3, b)
c = run("lost", [0, 1, 2, 4, 5], lost=[3])
check("C8 no clip but a billed generation left behind (.lost.json) -> still priced", c["scenes"] == 6)
d = run("sid", [0, 1, 2, 4, 5], sid_named=True)
check("C9 clips named by scene_id are found too", d["scenes"] == 5)
e = run("sidlost", [0, 1, 2, 4, 5], lost=[3], sid_named=True)
check("C10 a billed generation under the scene_id name is priced", e["scenes"] == 6)
check("C11 ONE place decides: _record_actual_cost passes the mask, nothing else calls calculate_actual_cost in the app",
      "video_billed=video_billed" in fn and SRC.count("calculate_actual_cost(") == 1)

print(f"\nRESULT: {'ALL PASS' if not fails else 'FAILURES'} ({total - len(fails)}/{total})")
for n in fails: print("FAIL", n)
raise SystemExit(1 if fails else 0)
