"""test_test_runs.py - test material by events (test_runs.py, register block 236). Numbered PASS/FAIL. Everything in temporary folders:
no real scratch, store or job is touched. Run: venv/bin/python test_test_runs.py"""
import ast
import json
import os
import shutil
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

T = Path(tempfile.mkdtemp())
SCR = T / "jobs" / "_test_scratch"
SCR.mkdir(parents=True)
os.environ["PVS_VOLUME_SCRATCH"] = str(SCR)
os.environ.pop("PVS_TEST_RESULTS", None)
os.environ["PVS_BLOCK"] = "999"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_runs as tr  # noqa: E402

fails = []


def check(n, ok, info=""):
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"  -- {info}"))
    if not ok:
        fails.append(n)


def old(p: Path, days: float):
    t = time.time() - days * 86400
    os.utime(p, (t, t))


# --- start / card / links
r1 = tr.start("Exp Facade!", run_id="1211_100000")
c1 = tr.read_card(r1)
check("TR1 start: run folder <run_id>_<tool> in the scratch, open card with tool, block (PVS_BLOCK), opened",
      r1.parent == SCR and r1.name == "1211_100000_exp_facade" and c1["status"] == "open" and c1["block"] == "999" and c1["opened"], (r1, c1))
r1b = tr.start("exp_facade", run_id="1211_100000")
check("TR2 a second run with the same id never reuses the folder", r1b != r1 and r1b.name.endswith("_2") and tr.read_card(r1b), r1b)
check("TR3 public link = https .../test-scratch/<run>/<file>", tr.public(r1, "a.mp4") == tr.PUBLIC_BASE + "1211_100000_exp_facade/a.mp4")
check("TR4 store and results are next to the scratch folder (jobs/_test_results), not in the app folder",
      tr.results_dir() == T / "jobs" / "_test_results" and tr.store("facade") == T / "jobs" / "_test_results" / "facade" and tr.store("facade").is_dir())
try:
    tr.store("../x"); bad = False
except ValueError:
    bad = True
check("TR5 a family or run name with path tricks is refused", bad)

# --- close
(r1 / "abc.mp4").write_bytes(b"v" * 1000)
(r1 / "sheet.jpg").write_bytes(b"j" * 300)
(r1 / "key.json").write_text("{}")
(r1 / "sub").mkdir(); (r1 / "sub" / "log.txt").write_text("log")
tr.mark_result(r1, r1 / "sheet.jpg")
res = tr.close(r1.name, note="judged by Michele")
arch = T / "jobs" / "_test_results" / "exp_facade" / r1.name
check("TR6 close: data files and the listed media are archived, unlisted media are not",
      (arch / "key.json").is_file() and (arch / "sub" / "log.txt").is_file() and (arch / "sheet.jpg").is_file() and not (arch / "abc.mp4").exists(), sorted(p.name for p in arch.rglob("*")))
check("TR7 close: both cards say closed with the note and the archive; the run folder is NOT removed by close",
      tr.read_card(r1)["status"] == "closed" and tr.read_card(arch)["note"] == "judged by Michele" and tr.read_card(r1)["archive"] == str(arch) and (r1 / "abc.mp4").is_file())
errs = []
for name in (r1.name, "../x", "nope_run"):
    try:
        tr.close(name)
    except (ValueError, RuntimeError) as e:
        errs.append(type(e).__name__)
check("TR8 close refuses a run already closed, a bad name and a folder without a card", len(errs) == 3, errs)
r9 = tr.start("t9")
tr.mark_result(r9, "missing.jpg")
try:
    tr.close(r9.name); ok9 = False
except RuntimeError:
    ok9 = True
check("TR9 close refuses when a listed result is missing (run stays open)", ok9 and tr.read_card(r9)["status"] == "open")
shutil.rmtree(r9)

# --- clean
now = datetime.now()
r_open = tr.start("open_new")
(r_open / "x.mp4").write_bytes(b"x" * 500); (r_open / "x.json").write_text("{}")
r_old = tr.start("open_old")
c = tr.read_card(r_old); c["opened"] = (now - timedelta(days=20)).isoformat(timespec="seconds"); tr._write_card(r_old, c)
(r_old / "y.mp4").write_bytes(b"y" * 700); (r_old / "y.json").write_text("{}")
loose_old = SCR / "old_loose.mp4"; loose_old.write_bytes(b"o" * 100); old(loose_old, 40)
loose_20 = SCR / "loose_20d.mp4"; loose_20.write_bytes(b"m" * 100); old(loose_20, 20)
loose_new = SCR / "new_loose.mp4"; loose_new.write_bytes(b"n" * 100)
loose_json = SCR / "old_data.json"; loose_json.write_text("{}"); old(loose_json, 60)
fam = SCR / "facade" / "0101_000000"; fam.mkdir(parents=True)
(fam / "aaa.mp4").write_bytes(b"a" * 100); old(fam / "aaa.mp4", 35)
(SCR / "facade" / "key_0101_000000.json").write_text("[]"); old(SCR / "facade" / "key_0101_000000.json", 30)
outside = T / "outside.mp4"; outside.write_bytes(b"z"); old(outside, 40)
(SCR / "link.mp4").symlink_to(outside)

tr.LEGACY_BEFORE = datetime(2000, 1, 1)   # TR10-TR17: treat the material as written after the change (legacy: TR39)
d = tr.clean([SCR], now=now, dry=True)
check("TR10 dry run removes nothing", r1.is_dir() and loose_old.is_file() and (fam / "aaa.mp4").is_file() and d["items_removed"] >= 3, d)
r = tr.clean([SCR], now=now)
check("TR11 a CLOSED run whose archive checks out is removed", not r1.exists(), r)
check("TR12 OPEN runs are kept (media and data)", (r_open / "x.mp4").is_file() and (r_old / "y.mp4").is_file())
check("TR13 open runs older than OPEN_REMIND_DAYS are listed for the reminder, newer ones not",
      [o["run"] for o in r["open_old"]] == [r_old.name] and r["open_old"][0]["days"] == 20 and r["open_old"][0]["block"] == "999", r["open_old"])
check("TR14 loose media older than 30 days removed (also inside legacy folders), newer kept (20 days: kept)",
      not loose_old.exists() and not (fam / "aaa.mp4").exists() and loose_new.is_file() and loose_20.is_file(), r["removed"])
check("TR15 data files without a card are NEVER removed automatically (loose json, legacy keys)",
      loose_json.is_file() and (SCR / "facade" / "key_0101_000000.json").is_file())
check("TR16 a symlink in the scratch is neither followed nor removed; its target is untouched", (SCR / "link.mp4").is_symlink() and outside.is_file())
r = tr.clean([SCR], now=now, include_open=True)
check("TR17 at >= 90% (include_open) the MEDIA of open runs go, their data and card stay",
      not (r_open / "x.mp4").exists() and not (r_old / "y.mp4").exists() and (r_open / "x.json").is_file() and tr.read_card(r_open)["status"] == "open", r["removed"])

# closed but archive damaged -> kept
r18 = tr.start("t18"); (r18 / "k.json").write_text("{}"); tr.close(r18.name)
a18 = Path(tr.read_card(r18)["archive"]); (a18 / "k.json").unlink()
tr.clean([SCR], now=now)
check("TR18 a closed run whose archive is damaged (file missing) is NOT removed", r18.is_dir())

# --- helpers for the experiment tools
check("TR19 media_dir: the new run folder of a run id; else the legacy <scratch>/<family>/<run_id>; else None",
      tr.media_dir("facade", r_open.name.split("_open")[0]) is not None and tr.media_dir("facade", "0101_000000") == fam and tr.media_dir("facade", "9999_999999") is None)
check("TR20 clip_path falls back to the legacy place when nothing exists", tr.clip_path("facade", "9999_999999", "c.mp4") == SCR / "facade" / "9999_999999" / "c.mp4")
ra = tr.start("dir"); (ra / "endd_j_s1_log.json").write_text("old"); old(ra / "endd_j_s1_log.json", 2)
rb = tr.start("dir"); (rb / "endd_j_s1_log.json").write_text("new")
check("TR21 find_file: newest copy of a file written by an earlier run; None for unknown names or path tricks",
      tr.find_file("endd_j_s1_log.json").read_text() == "new" and tr.find_file("nope.json") is None and tr.find_file("../x") is None)
legacy_spend = SCR / "exp_spend.json"; legacy_spend.write_text('{"total_eur": 7.5}')
sp = tr.data_file("luma", "exp_spend.json", legacy=legacy_spend)
sp2 = tr.data_file("luma", "exp_spend.json", legacy=legacy_spend)
check("TR22 data_file: the legacy spend counter is COPIED into the store once (cap keeps counting), legacy kept",
      json.loads(sp.read_text())["total_eur"] == 7.5 and sp == sp2 and legacy_spend.is_file())
(SCR / "facade" / "judge_run_0101.json").write_text("[1]")
m = tr.migrate()
m2 = tr.migrate()
st = T / "jobs" / "_test_results" / "facade"
check("TR23 migrate copies the data files of legacy family folders into the store (no media), skips existing, deletes nothing",
      m.get("facade") == 2 and m2.get("facade") == 0 and (st / "key_0101_000000.json").is_file() and (st / "judge_run_0101.json").is_file()
      and not list(st.rglob("*.mp4")) and (SCR / "facade" / "judge_run_0101.json").is_file(), (m, m2))

# --- tools wired to it (static checks)
src = {f: Path(f).read_text() for f in ("exp_facade.py", "exp_volume.py", "exp_validate.py", "exp_res_compare.py", "exp_prompt_ab.py", "exp_luma.py",
                                        "exp_endframe.py", "exp_director.py", "camera_test_clips.py", "sync_preview.py", "clip_pace.py", "video_library.py")}
check("TR24 every paid/generating tool opens a run (test_runs.start or begin) before writing media",
      all(("test_runs.start(" in s or "test_runs.begin(" in s) for s in src.values()), [f for f, s in src.items() if "test_runs.start(" not in s and "test_runs.begin(" not in s])
check("TR25 no tool writes its concatenated review videos into the flat scratch any more (ev.SCRATCH / name)",
      not any("concat(parts, ev.SCRATCH" in s or "concat(parts, SCRATCH" in s for s in src.values()))
check("TR26 the experiment data (keys, spend) live in the store, not in the scratch: OUT = results_dir(...)",
      all("test_runs.results_dir(" in Path(f).read_text() for f in ("exp_facade.py", "exp_volume.py", "exp_res_compare.py", "exp_prompt_ab.py", "exp_judge.py", "risk_table.py")))

# --- maintenance_scheduler: check and cleanup use test_runs on BOTH scratch folders
import maintenance_scheduler as ms  # noqa: E402
SCR2 = T / "testinst" / "_test_scratch"; SCR2.mkdir(parents=True)
ro2 = tr.start("t27", scratch=SCR2)
c = tr.read_card(ro2); c["opened"] = (now - timedelta(days=30)).isoformat(timespec="seconds"); tr._write_card(ro2, c)
lo2 = SCR2 / "old.mp4"; lo2.write_bytes(b"o"); old(lo2, 40)
ms.TEST_SCRATCH_DIRS = [SCR, SCR2]
chk = ms.check_test_scratch()
check("TR27 the 6-hourly check warns (one alert a day) for open runs older than 14 days, naming them, in both scratch folders",
      chk["status"] == "warn" and ro2.name in chk["detail"] and ro2.name in chk["it"] and "test_scratch_size" in ms.WARN_ALERT_CHECKS, chk)
cl = ms.clean_test_scratch()
tr.LEGACY_BEFORE = datetime(2000, 1, 1)
check("TR28 clean_test_scratch covers the test instance scratch too (old loose media removed there), open run kept",
      not lo2.exists() and ro2.is_dir() and cl["items_removed"] >= 1, cl)

# --- api route /test-scratch/<run>/<file>
from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.responses import FileResponse  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
asrc = Path("api_server.py").read_text()
tree = ast.parse(asrc)
want = {"serve_test_scratch_run", "serve_test_scratch", "_scratch_file_response"}
parts = [n for n in tree.body if getattr(n, "name", None) in want]
app = FastAPI()
ns = {"app": app, "JOBS_DIR": T / "jobs", "HTTPException": HTTPException, "FileResponse": FileResponse, "Path": Path}
for n in parts:
    exec("\n".join(asrc.splitlines()[min([n.lineno] + [x.lineno for x in n.decorator_list]) - 1:n.end_lineno]), ns)
cl = TestClient(app)
rr = tr.start("route"); (rr / "v.mp4").write_bytes(b"vid"); (rr / "pace_review.json").write_text('{"a":1}'); (rr / "log.json").write_text("{}")
nocard = SCR / "facade"
check("TR29 route serves a media file of a run folder with a card (video/mp4) and the pace review index, but no other data file",
      cl.get(f"/test-scratch/{rr.name}/v.mp4").status_code == 200 and cl.get(f"/test-scratch/{rr.name}/v.mp4").headers["content-type"] == "video/mp4"
      and cl.get(f"/test-scratch/{rr.name}/pace_review.json").json() == {"a": 1} and cl.get(f"/test-scratch/{rr.name}/log.json").status_code == 404)
check("TR30 route refuses the card itself, legacy folders without a card, unknown files and path tricks",
      cl.get(f"/test-scratch/{rr.name}/card.json").status_code == 404 and cl.get("/test-scratch/facade/key_0101_000000.json").status_code == 404
      and cl.get(f"/test-scratch/{rr.name}/zz.mp4").status_code == 404 and cl.get(f"/test-scratch/{rr.name}/..%2Fx").status_code in (400, 404)
      and cl.get("/test-scratch/..%2F..%2Fetc/passwd").status_code in (400, 404))
(rr / "ln.mp4").symlink_to(outside)
check("TR31 route refuses a symlink inside a run folder", cl.get(f"/test-scratch/{rr.name}/ln.mp4").status_code == 404)
check("TR32 the old flat route still works (legacy links)", cl.get("/test-scratch/new_loose.mp4").status_code == 200)
check("TR33 the pace review page reads the review of a run (run= parameter)", "pace_review.json" in Path("clip_review.html").read_text() and "Q.get('run')" in Path("clip_review.html").read_text())
check("TR34 the CLI never removes anything (clean is a dry run)", "clean(dry=True)" in Path("test_runs.py").read_text())

check("TR35 a scratch folder with any other name (a test's temp folder) keeps its store INSIDE it, never shared in its parent",
      tr.results_dir(T / "tmpabc") == T / "tmpabc" / "_test_results" and tr.results_dir(SCR) == T / "jobs" / "_test_results")
_x = T / "tmpabc"; (_x / "_test_results").mkdir(parents=True); (_x / "_test_results" / "old.mp4").write_bytes(b"1"); old(_x / "_test_results" / "old.mp4", 40)
tr.clean([_x])
check("TR36 the cleanup never enters a store kept inside a scratch folder", (_x / "_test_results" / "old.mp4").is_file())
(SCR / "volume").mkdir(); (SCR / "volume" / "spend.json").write_text('{"total_usd": 3.5, "runs": []}')
import exp_volume as ev  # noqa: E402
check("TR37 a family spend counter (exp_volume) keeps the legacy total: copied into the store on first use, legacy kept",
      ev.spent() == 3.5 and (T / "jobs" / "_test_results" / "volume" / "spend.json").is_file() and (SCR / "volume" / "spend.json").is_file(), ev.SPEND)
ev.add_spend(0.06, "t")
check("TR38 new spend is added to the store total (3.56), the legacy file is not changed",
      abs(ev.spent() - 3.56) < 1e-9 and json.loads((SCR / "volume" / "spend.json").read_text())["total_usd"] == 3.5)
# --- review of block 236
tr.LEGACY_BEFORE = datetime(2026, 12, 12)
L = T / "leg" / "_test_scratch"; L.mkdir(parents=True)
lm = L / "old_legacy.mp4"; lm.write_bytes(b"l"); t = datetime(2026, 11, 20).timestamp(); os.utime(lm, (t, t))
tr.clean([L], now=datetime(2026, 12, 31))
k1 = lm.is_file()
tr.clean([L], now=datetime(2026, 12, 31), include_open=True)
check("TR39 media without a card written BEFORE the change (legacy) are never removed by age; only at >= 90% (include_open)", k1 and not lm.exists())
lm2 = L / "old_legacy2.mp4"; lm2.write_bytes(b"l"); os.utime(lm2, (t, t)); ld = L / "old_legacy2.json"; ld.write_text("{}"); os.utime(ld, (t, t))
tr.clean([L], now=datetime(2027, 1, 10)); k47 = lm2.is_file()
tr.clean([L], now=datetime(2027, 1, 11))
check("TR47 fixed rule (Michele 2026-12-11): legacy media kept until 2027-01-10, removed by the 30-day rule from 2027-01-11; legacy data files never",
      k47 and not lm2.exists() and ld.is_file())
r40 = tr.start("t40", scratch=L); (r40 / "a.json").write_text("{}"); tr.close(r40.name, scratch=L)
(r40 / "late_sheet.json").write_text("{}")
r = tr.clean([L], now=datetime.now())
check("TR40 a data file written into a run AFTER its close blocks the removal (reported, nothing lost)", r40.is_dir() and any("incomplete" in e for e in r["errors"]), r)
check("TR41 media_dir refuses glob characters and path tricks in a run id", tr.media_dir("facade", "*", L) is None and tr.media_dir("facade", "../x", L) is None)
r42 = tr.start("t42", scratch=L); c = tr.read_card(r42); c["tool"] = "../../evil"; tr._write_card(r42, c); (r42 / "d.json").write_text("{}")
res42 = tr.close(r42.name, scratch=L)
check("TR42 close never writes the archive outside the store, whatever the card says", Path(res42["archive"]).resolve().is_relative_to((L.parent / "_test_results").resolve()), res42)
class _M: pass
m = _M(); m.SCRATCH_ROOT = L; m.OUT_DIR = L; m.PUBLIC = ""
b1 = tr.begin("nest", m); b2 = tr.begin("nest", m)
check("TR43 begin twice in one process: the second run is NOT made inside the first", b1.parent == L and b2.parent == L and m.OUT_DIR == b2, (b1, b2))
os.environ["PVS_TEST_SCRATCH_URL"] = "http://test.example:8002/test-scratch/"
check("TR44 the link base can be set for a scratch served elsewhere (test instance)", tr.public(b1, "x.mp4") == f"http://test.example:8002/test-scratch/{b1.name}/x.mp4")
os.environ.pop("PVS_TEST_SCRATCH_URL")
msrc = Path("maintenance_scheduler.py").read_text()
check("TR45 the daily mail for test files is sent only for runs left open (remind), never for size alone; legacy data copied by the 6-hourly cleanup",
      'if _name == "test_scratch_size" and not _c.get("remind")' in msrc and "test_runs.migrate(TEST_SCRATCH_DIR)" in msrc)
rp = tr.start("publish", scratch=L); c = tr.read_card(rp); c["opened"] = "2026-01-01T00:00:00"; tr._write_card(rp, c)
check("TR46 library videos shared by link (tool publish) are never in the daily reminder", rp.name not in [o["run"] for o in tr.clean([L], dry=True)["open_old"]])
shutil.rmtree(T, ignore_errors=True)
print(f"\ntest_test_runs FAILS {len(fails)}")
sys.exit(1 if fails else 0)
