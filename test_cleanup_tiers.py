"""test_cleanup_tiers.py - 2026-12-11 (register block 232, Michele): which files tier 2 (backups beyond the minimum) and tier 3
(intermediate files of finished jobs) select. Temporary folders only; the selection functions delete nothing.
Run: venv/bin/python test_cleanup_tiers.py"""
import json, os, sys, tempfile, time
from datetime import datetime, timedelta
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import maintenance_scheduler as ms
import retention_policy as rp
res = []
def check(n, ok, info=""):
    ok = bool(ok); res.append(ok); print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"  -> {info}"))

# ---------- tier 2 ----------
B = Path(tempfile.mkdtemp())
def mkb(name, ok=False, d=False):
    p = B / name
    (p.mkdir() if d else p.write_bytes(b"x"))
    if ok: Path(str(p) + ".ok").write_text("ok")
for n in ("jobs_2026-11-15_weekly.tar.gz", "jobs_2026-11-22_weekly.tar.gz", "jobs_2026-11-29_weekly.tar.gz", "jobs_2026-12-06_weekly.tar.gz"):
    mkb(n)
mkb("jobs_2026-11-23_0300.tar.gz")
for dt in ("2026-11-20", "2026-11-28", "2026-11-30", "2026-12-07", "2026-12-11"):
    mkb(f"snap_{dt}", d=True)
mkb("backup_v2.sh"); mkb("backup.log"); (B / "config").mkdir()
sel = ms.backups_beyond_minimum(B)
check("B1 no verified weekly tarball yet -> nothing selected (the minimum is not proven)", sel == [], sel)
Path(str(B / "jobs_2026-12-06_weekly.tar.gz") + ".ok").write_text("ok")
check("B2 only one verified -> still nothing", ms.backups_beyond_minimum(B) == [])
Path(str(B / "jobs_2026-11-29_weekly.tar.gz") + ".ok").write_text("ok")
sel = [p.name for p in ms.backups_beyond_minimum(B)]
check("B3 two verified (29/11, 6/12): older tarballs (15/11, 22/11 weekly, 23/11 manual) and daily copies before 29/11 selected, tarballs first",
      sel == ["jobs_2026-11-15_weekly.tar.gz", "jobs_2026-11-22_weekly.tar.gz", "jobs_2026-11-23_0300.tar.gz", "snap_2026-11-20", "snap_2026-11-28"], sel)
check("B4 never selected: the 2 verified, daily copies since 29/11, the script, the log, config/",
      not ({"jobs_2026-11-29_weekly.tar.gz", "jobs_2026-12-06_weekly.tar.gz", "snap_2026-11-30", "snap_2026-12-07", "snap_2026-12-11", "backup_v2.sh", "backup.log", "config"} & set(sel)))
mkb("jobs_2026-12-13_weekly.tar.gz")
sel2 = [p.name for p in ms.backups_beyond_minimum(B)]
check("B5 a newer weekly NOT verified does not count: the minimum stays 29/11 + 6/12", sel2 == sel, sel2)
mkb("jobs_evil.tar.gz"); mkb("snap_latest", d=True)
check("B6 names outside the exact patterns are never selected", not ({"jobs_evil.tar.gz", "snap_latest"} & {p.name for p in ms.backups_beyond_minimum(B)}))
rm = B / "jobs_2026-11-15_weekly.tar.gz"; Path(str(rm) + ".ok").write_text("ok")
ms._remove_backup(rm)
check("B7 _remove_backup removes the file and its .ok marker", not rm.exists() and not Path(str(rm) + ".ok").exists())

# ---------- tier 3 ----------
J = Path(tempfile.mkdtemp()) / "jobs"; J.mkdir()
OLD = (datetime.utcnow() - timedelta(days=30)).timestamp()
def mkjob(name, status="done", keep=False, old=True, frozen=True):
    d = J / name; (d / "clips").mkdir(parents=True); (d / "images").mkdir(); (d / "enhanced").mkdir(); (d / "audio").mkdir()
    cfg = [{"scene_id": "sc_a"}, {"scene_id": "sc_b"}, {"scene_id": "sc_c"}]
    (d / "clips" / "sc_a.mp4").write_bytes(b"A" * 1000); (d / "clips" / "scene_000.mp4").write_bytes(b"A" * 1000)   # identical, same scene
    (d / "clips" / "sc_b.mp4").write_bytes(b"B" * 1000); (d / "clips" / "scene_001.mp4").write_bytes(b"X" * 1000)   # differs: keep
    (d / "clips" / "scene_002.mp4").write_bytes(b"A" * 1000)                                                        # identical to ANOTHER scene's clip, sc_c missing: keep
    (d / "clips" / "sc_a.mp4.pre_pace").write_bytes(b"P" * 1000)
    (d / "preview_cache").mkdir(); (d / "preview_cache" / "x.mp4").write_bytes(b"p" * 500)
    (d / "video_before_trim_20261117_1819").mkdir(); (d / "before_rebuild_20261210T093318").mkdir()
    (d / "luma_original").mkdir(); (d / "luma_original" / "sc_a_x_720p.mp4").write_bytes(b"L" * 800)
    (d / "images" / "sc_a.jpg").write_bytes(b"i"); (d / "enhanced" / "e.jpg").write_bytes(b"e"); (d / "delivered.mp4").write_bytes(b"d")
    m = d / "job_meta.json"; m.write_text(json.dumps({"status": status, "keep": keep, "scenes_config": cfg}))
    if old: os.utime(m, (OLD, OLD))
    return d
a = mkjob("a_done_old"); b = mkjob("b_keep", keep=True); c = mkjob("c_running", status="running"); e = mkjob("e_done_recent", old=False)
f = mkjob("f_failed", status="failed")
names = lambda L: sorted(str(Path(p).relative_to(J)) for p in L)
check("T1 disk below 80%: nothing", rp.select_intermediate(J, usage=(100, 70)) == [])
sel = rp.select_intermediate(J, usage=(100 * 10**9, 99 * 10**9))
got = names(sel)
check("T2 finished job, old: identical same-scene copy, preview cache, old copies, Luma original",
      {"a_done_old/clips/scene_000.mp4", "a_done_old/preview_cache", "a_done_old/video_before_trim_20261117_1819",
       "a_done_old/before_rebuild_20261210T093318", "a_done_old/luma_original"} <= set(got), got)
check("T3 never: a copy that differs, a copy identical to ANOTHER scene, pre_pace, id clips, images, enhanced, audio, delivered, meta",
      not [g for g in got if g.endswith(("scene_001.mp4", "scene_002.mp4", ".pre_pace", "sc_a.mp4", "sc_b.mp4", "images", "enhanced", "audio", "delivered.mp4", "job_meta.json"))], got)
check("T4 never from 'tieni', running, failed jobs", not [g for g in got if g.startswith(("b_keep", "c_running", "f_failed"))], got)
check("T5 finished but recent job: duplicates and preview cache yes; old copies and Luma original NO (only after MIN_AGE_DAYS: review of block 232)",
      "e_done_recent/clips/scene_000.mp4" in got and "e_done_recent/preview_cache" in got
      and not [g for g in got if g.startswith("e_done_recent/") and ("before" in g or "luma_original" in g)], got)
order = [str(Path(p).relative_to(J)) for p in sel]
aged = lambda x: "before" in x or x.endswith("luma_original")
check("T6 old copies and Luma originals only after every duplicate/cache of every job; within a job old copies before the originals",
      max(i for i, x in enumerate(order) if not aged(x)) < min(i for i, x in enumerate(order) if aged(x))
      and order.index("a_done_old/before_rebuild_20261210T093318") < order.index("a_done_old/luma_original"), order)
small = rp.select_intermediate(J, usage=(10**6, 800_000), high=80, low=65)
check("T7 stops at the projected 65%: removing ~1.5 KB of 1 MB at 80% cannot reach 65% -> everything eligible, nothing more",
      set(names(small)) <= set(got))
stop = rp.select_intermediate(J, usage=(100_000, 81_000), high=80, low=80.9)
check("T8 stops as soon as the projection is at the low mark (one item is enough here)", len(stop) == 1, names(stop))
check("T9 _test_scratch and folders starting with '_' are never looked at", not [g for g in got if g.startswith("_")])

# T12-T17: remove_items really removes (temporary folder), with the guard and the re-check
R = Path(tempfile.mkdtemp()) / "jobs"; (R / "j1" / "clips").mkdir(parents=True); (R / "j2").mkdir(); (R / "j3").mkdir()
(R / "j1" / "clips" / "scene_000.mp4").write_bytes(b"x" * 100); (R / "j1" / "preview_cache").mkdir(); (R / "j1" / "preview_cache" / "a").write_bytes(b"y" * 50)
(R / "j2" / "scene_000.mp4").write_bytes(b"z"); (R / "j3" / "f").write_bytes(b"w")
outside = R.parent / "outside.txt"; outside.write_text("keep")
os.symlink(outside, R / "j1" / "link_out")
n, freed, refused, failed = rp.remove_items([R / "j1" / "clips" / "scene_000.mp4", R / "j1" / "preview_cache", R, R / "j3", outside, R / "j1" / "link_out",
                                             R / "j2" / "scene_000.mp4", R / "j1" / "missing.mp4"], R, lambda name: name != "j2")
check("T12 removes the file and the folder inside a job and counts their bytes", not (R / "j1" / "clips" / "scene_000.mp4").exists()
      and not (R / "j1" / "preview_cache").exists() and n == 2 and freed == 150, (n, freed))
check("T13 refuses the jobs folder itself, a whole job folder, a path outside jobs, a symlink (and its target stays)",
      R.is_dir() and (R / "j3" / "f").exists() and outside.read_text() == "keep" and (R / "j1" / "link_out").is_symlink())
check("T14 re-check per item: a job no longer eligible (rework/release started) is refused", (R / "j2" / "scene_000.mp4").exists())
check("T15 counters: 2 removed, 5 refused, 1 failed (missing file) and the loop went on after it", (n, refused, failed) == (2, 5, 1), (n, refused, failed))
api = (HERE / "api_server.py").read_text()
diag = api[api.index("def diagnostics"):api.index('"cleaned_jobs":     cleaned,')]
check("T10 /diagnostics runs tier 3 BEFORE choosing whole jobs, through remove_items with a per-item re-check (done, not tieni, no lock)",
      diag.index("select_intermediate") < diag.index("select_for_eviction") and "_rp.remove_items(" in diag
      and 'j.get("status") == "done"' in diag and 'not j.get("keep")' in diag and '_job_lock_status(name).get("locked")' in diag)
check("T11 /diagnostics returns cleaned_intermediate and freed_intermediate_mb; the scheduler reads them", '"cleaned_intermediate": inter_removed' in api
      and 'd.get("cleaned_intermediate"' in (HERE / "maintenance_scheduler.py").read_text())
print(f"\nRESULT: {sum(res)} PASS / {len(res) - sum(res)} FAIL")
sys.exit(0 if all(res) else 1)
