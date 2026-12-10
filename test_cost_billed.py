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
ns = dict(Path=Path, JOBS=JOBS, JOBS_DIR=tmp, job_resolution=lambda j: "720p", _get_rolling_monthly_job_count=lambda exclude_job=None: 30)
exec(fn, ns)

def run(jid, made, lost=(), stale=(), pass_paths=True):
    cfg = [{"scene_id": f"sc{i}", "duration": 5} for i in range(6)]
    c = tmp / jid / "clips"; c.mkdir(parents=True)
    paths = []
    for i in range(6):
        f = c / f"scene_{i:03d}.mp4"
        if i in made or i in stale:
            f.write_bytes(b"x")          # a stale file: on disk, but THIS run did not make it
        paths.append(str(f) if i in made else None)
    for i in lost:
        cp.write_lost(c / f"scene_{i:03d}.mp4", {"id": "gen-1"}, 5)
    JOBS[jid] = {"claude_usage": {"cost_eur": 0.4}}
    ns["_record_actual_cost"](jid, cfg, ["luma"] * 6, [], True, True, "luma", **({"clip_paths": paths} if pass_paths else {}))
    return JOBS[jid]["cost_actual_raw"]

a = run("all", range(6))
check("C6 six clips made -> six priced", a["scenes"] == 6)
b = run("miss", [0, 1, 2, 4, 5])
check("C7 the 14d49346 case: scene 4 (index 3) has no clip and no billed generation -> 5 priced", b["scenes"] == 5 and abs(a["video_eur"] - b["video_eur"] - one) < 1e-3, b)
c = run("lost", [0, 1, 2, 4, 5], lost=[3])
check("C8 no clip but a billed generation left behind (.lost.json) -> still priced", c["scenes"] == 6)
d = run("stale", [0, 1, 2, 4, 5], stale=[3])
check("C9 a stale file of another run/position does NOT make the missing clip priced (the run's own list decides)", d["scenes"] == 5)
e = run("old", [0, 1, 2, 4, 5], pass_paths=False)
check("C10 a caller that passes no clip list keeps the old behaviour (every scene priced)", e["scenes"] == 6)
check("C11 ONE place decides: the three run_pipeline calls pass this run's clip list, nothing else calls calculate_actual_cost",
      SRC.count("clip_paths=video_clip_paths") == 3 and "video_billed=video_billed" in fn and SRC.count("calculate_actual_cost(") == 1)

# block 205: billed generations that left no note before
import video_generation as vg
class R:
    def __init__(self, code, data): self.status_code, self._d, self.text = code, data, ""
    def json(self): return self._d
os.environ["LUMA_API_KEY"] = "test-not-a-key"
vg.time.sleep = lambda s: None
def luma(post, get):
    vg.requests.post, vg.requests.get = post, get
    vg._LUMA_STATE.lost_generation = None
    return vg._generate_luma_direct("https://example.invalid/i.jpg", "p", 5), vg._LUMA_STATE.lost_generation
def raise_(e):
    raise e
real_post, real_get = vg.requests.post, vg.requests.get
url, lost = luma(lambda *a, **k: R(201, {"id": "gen-42"}), lambda *a, **k: raise_(vg.requests.exceptions.ReadTimeout("read timed out")))
check("C12 a poll that times out AFTER Luma accepted the generation -> billed call recorded (lost_generation with its id)",
      url is None and lost and lost["id"] == "gen-42" and lost["reason"] == "exception_after_create", lost)
url, lost = luma(lambda *a, **k: raise_(vg.requests.exceptions.ReadTimeout("read timed out")), real_get)
check("C13 a READ time-out on the create request (sent, maybe accepted) -> recorded as maybe billed (the spend cap stays safe)",
      url is None and lost and lost["id"] is None and lost["reason"] == "create_read_timeout_maybe_billed", lost)
url, lost = luma(lambda *a, **k: raise_(vg.requests.exceptions.ConnectionError("no route")), real_get)
check("C13b a connection error (request never reached Luma) -> nothing recorded", url is None and lost is None)
url, lost = luma(lambda *a, **k: R(201, {"id": "gen-7"}), lambda *a, **k: R(200, {"state": "completed", "output": [{"url": "https://example.invalid/v.mp4"}]}))
check("C14 a normal completion -> the url, nothing recorded", url == "https://example.invalid/v.mp4" and lost is None)
vg.requests.post, vg.requests.get = real_post, real_get
vsrc = open("video_generation.py").read()
check("C15 a made clip that could not be downloaded is recorded as billed (both download paths)",
      vsrc.count('clip_provenance.write_lost(output_path, {"id": None, "reason": "download_failed"') == 2)

print(f"\nRESULT: {'ALL PASS' if not fails else 'FAILURES'} ({total - len(fails)}/{total})")
for n in fails: print("FAIL", n)
raise SystemExit(1 if fails else 0)
