"""Retention of old job folders (2026-11-02). ONE place for the rule, used by the cleanup in api_server (/diagnostics) AND by the check in
maintenance_scheduler, so the two can never disagree again (before: a hard-coded "7 days" lived in both).

Why it changed: every job folder with no activity for 7 days was deleted whatever the free space, and videos that could be reused later
(GIAL) vanished. Now NOTHING is deleted while the disk is below HIGH_PCT. Above it, the job folders idle for the longest time go first, one by
one, until the projected usage is back at LOW_PCT. Never touched, whatever the disk says:
  - a job with "keep": true (the operator's "tieni" button in the library)
  - a job with activity in the last MIN_AGE_DAYS days
  - a job that is running or queued
The folders _test_scratch and _test_results have their own, separate cleanup (maintenance_scheduler.clean_test_scratch -> test_runs, block 236).
Values are PROPOSALS to revisit when the daily video volume is known; each can be changed with an environment variable without touching code.
"""
import os
import shutil
from datetime import datetime, timedelta
from pathlib import Path


def _num(name, default):
    try:
        return float(os.getenv(name, default))
    except Exception:
        return float(default)


HIGH_PCT = _num("PVS_RETENTION_HIGH_PCT", 80)       # start deleting only at or above this disk usage
LOW_PCT = _num("PVS_RETENTION_LOW_PCT", 65)         # stop when the projected usage is back at or below this
MIN_AGE_DAYS = _num("PVS_RETENTION_MIN_DAYS", 14)   # a job touched more recently than this is never deleted
BUSY_STATUSES = ("running", "queued")


def last_activity(job_dir: Path) -> datetime:
    """job_meta.json's own mtime (rewritten on every real state change); the folder's mtime when there is no meta (orphan folder)."""
    meta = Path(job_dir) / "job_meta.json"
    ts = meta.stat().st_mtime if meta.exists() else Path(job_dir).stat().st_mtime
    return datetime.utcfromtimestamp(ts)


def dir_size_bytes(job_dir: Path) -> int:
    return sum(f.stat().st_size for f in Path(job_dir).rglob("*") if f.is_file())


def disk_usage(path):
    u = shutil.disk_usage(str(path))
    return u.total, u.used


def is_protected(job_dir: Path, status=None, keep=None, now=None) -> bool:
    """True = never delete automatically. `keep` and `status` come from the in-memory job when known, else from job_meta.json."""
    now = now or datetime.utcnow()
    job_dir = Path(job_dir)
    if keep is None or status is None:
        try:
            import json
            m = json.load(open(job_dir / "job_meta.json"))
            keep = m.get("keep") if keep is None else keep
            status = m.get("status") if status is None else status
        except Exception:
            pass
    if keep:
        return True
    if status in BUSY_STATUSES:
        return True
    try:
        return last_activity(job_dir) >= now - timedelta(days=MIN_AGE_DAYS)
    except Exception:
        return True          # cannot read it: do not delete it


def select_for_eviction(jobs_dir, jobs=None, now=None, usage=None, high=None, low=None):
    """Job folder NAMES to delete now, oldest activity first. [] while the disk is below `high`.
    jobs: the in-memory JOBS dict (optional); usage: (total, used) bytes, default the real disk of jobs_dir."""
    high = HIGH_PCT if high is None else high
    low = LOW_PCT if low is None else low
    jobs_dir = Path(jobs_dir)
    now = now or datetime.utcnow()
    total, used = usage if usage else disk_usage(jobs_dir)
    if not total or used / total * 100 < high:
        return []
    cands = []
    for d in jobs_dir.iterdir():
        if not d.is_dir() or d.name == "_test_scratch":
            continue
        j = (jobs or {}).get(d.name) or {}
        if is_protected(d, status=j.get("status"), keep=j.get("keep"), now=now):
            continue
        try:
            cands.append((last_activity(d), d))
        except Exception:
            continue
    cands.sort(key=lambda t: t[0])
    chosen, projected = [], used
    for _, d in cands:
        if projected / total * 100 <= low:
            break
        chosen.append(d.name)
        projected -= dir_size_bytes(d)
    return chosen


# ── Tier 3 (2026-12-11, block 232, Michele "Ok"): intermediate files of finished jobs that a scene redo does not need ─────────────
# Only jobs with status "done", not "tieni", not busy. Removed in this order, oldest-activity job first, until the projected usage is
# back at LOW_PCT, and only while the disk is at or above HIGH_PCT:
#   (a) clips/scene_NNN.mp4 that is byte-identical to the clip of the SAME scene's id (clips/<scenes_config[N].scene_id>.mp4): the resolver
#       (clip_provenance.clip_file_for_scene) always takes the id file first, so the copy is never read; preview_cache/ (rebuilt on first
#       use by preview_proxy).
#   (b) only of jobs idle for MIN_AGE_DAYS: old copies video_before_trim_*/, images_before_trim/, before_rebuild_*/, then luma_original/
#       (block 227): the last step before whole jobs (tier 4).
# NEVER: images/, enhanced/, audio/, the id clips, *.pre_pace (the clip before the slowdown: clip_pace redo and measures read it), the
# final/delivered video, job_meta.json, sidecars.
OLD_COPY_PREFIXES = ("video_before_trim_", "images_before_trim", "before_rebuild_")


def _job_meta(job_dir: Path, jobs=None) -> dict:
    j = (jobs or {}).get(Path(job_dir).name)
    if j:
        return j
    try:
        import json
        return json.load(open(Path(job_dir) / "job_meta.json"))
    except Exception:
        return {}


def _identical(a: Path, b: Path) -> bool:
    import filecmp
    try:
        return a.stat().st_size == b.stat().st_size and filecmp.cmp(str(a), str(b), shallow=False)
    except OSError:
        return False


def intermediate_items(job_dir: Path, meta: dict) -> list:
    """Tier 3a items of ONE job (paths), whatever the disk says. Read only."""
    import re
    job_dir = Path(job_dir)
    out = []
    cfg = meta.get("scenes_config") or []
    clips = job_dir / "clips"
    if clips.is_dir():
        for f in sorted(clips.glob("scene_[0-9][0-9][0-9].mp4")):
            i = int(re.search(r"scene_(\d+)", f.name).group(1))
            sid = (cfg[i] or {}).get("scene_id") if i < len(cfg) and isinstance(cfg[i], dict) else None
            if sid and _identical(f, clips / f"{sid}.mp4"):
                out.append(f)
    if (job_dir / "preview_cache").is_dir():
        out.append(job_dir / "preview_cache")
    return out


def aged_items(job_dir: Path) -> list:
    """Tier 3b items of ONE job: old copies (the ONLY copy of earlier material: review of block 232, e.g. 748be538's old scene 4 in
    video_before_trim_*, rebuild-draft's before_rebuild_*), then the Luma originals. Only for jobs idle for MIN_AGE_DAYS (caller)."""
    job_dir = Path(job_dir)
    out = [d for d in sorted(job_dir.iterdir()) if d.is_dir() and d.name.startswith(OLD_COPY_PREFIXES)]
    if (job_dir / "luma_original").is_dir():
        out.append(job_dir / "luma_original")
    return out


def _size(p: Path) -> int:
    try:
        return dir_size_bytes(p) if p.is_dir() else p.stat().st_size
    except OSError:
        return 0


def select_intermediate(jobs_dir, jobs=None, now=None, usage=None, high=None, low=None) -> list:
    """Paths to remove now (tier 3a, then 3b), oldest-activity finished job first. [] while the disk is below `high`."""
    high = HIGH_PCT if high is None else high
    low = LOW_PCT if low is None else low
    jobs_dir = Path(jobs_dir)
    now = now or datetime.utcnow()
    total, used = usage if usage else disk_usage(jobs_dir)
    if not total or used / total * 100 < high:
        return []
    cands = []
    for d in jobs_dir.iterdir():
        if not d.is_dir() or d.name.startswith("_"):
            continue
        m = _job_meta(d, jobs)
        if m.get("status") != "done" or m.get("keep"):
            continue
        try:
            cands.append((last_activity(d), d, m))
        except Exception:
            continue
    cands.sort(key=lambda t: t[0])
    chosen, projected = [], used
    def take(p):
        nonlocal projected
        chosen.append(p)
        projected -= _size(p)
    for _, d, m in cands:                                    # (a) duplicates and rebuildable copies
        for p in intermediate_items(d, m):
            if projected / total * 100 <= low:
                return chosen
            take(p)
    for t, d, m in cands:                                    # (b) old copies, then Luma originals, only of jobs idle for MIN_AGE_DAYS
        if t >= now - timedelta(days=MIN_AGE_DAYS):
            continue
        for p in aged_items(d):
            if projected / total * 100 <= low:
                return chosen
            take(p)
    return chosen


def remove_items(items, jobs_dir, still_eligible) -> tuple:
    """Executes a tier 3 selection (called by the server's /diagnostics, the only place job files are deleted).
    Each path must be INSIDE a job folder (depth >= 2 under jobs_dir, never the jobs folder or a whole job, symlinks resolved);
    still_eligible(job_name) is asked again right before EACH removal (the job may have started a rework or a release since the
    selection). One failed item does not stop the others. Returns (removed, freed_bytes, refused, failed) - counted only if gone."""
    root = Path(jobs_dir).resolve()
    removed = freed = refused = failed = 0
    for p in items:
        p = Path(p)
        try:
            rp_ = p.resolve()
            if p.is_symlink() or root not in rp_.parents or len(rp_.relative_to(root).parts) < 2:
                refused += 1
                continue
            if not still_eligible(rp_.relative_to(root).parts[0]):
                refused += 1
                continue
            size = _size(p)
            if p.is_dir():
                shutil.rmtree(str(p))
            else:
                p.unlink()
            if not p.exists():
                removed += 1
                freed += size
            else:
                failed += 1
        except Exception:
            failed += 1
    return removed, freed, refused, failed


# ── 2026-12-15 (Michele, block 267): delivered partner videos are kept PARTNER_VIDEO_DAYS days after their LAST delivery, whatever the disk ──
# Then the whole job folder is removed except job_meta.json (the record stays for history and costs); the partner gets 410 on the download.
# Not removed: a job the operator keeps ("tieni"), a new version not delivered yet (released false), a job with an operation running (caller).
PARTNER_VIDEO_DAYS = 30


def partner_video_expires_at(job):
    """When the delivered video of a partner job stops being downloadable (datetime), None when nothing was delivered."""
    try:
        d = (job or {}).get("delivered_at")
        return datetime.fromisoformat(d) + timedelta(days=PARTNER_VIDEO_DAYS) if d else None
    except Exception:
        return None


def partner_video_expired(job, now=None) -> bool:
    """True when the job's delivered video is due for removal now (the caller still checks the job lock right before removing)."""
    now = now or datetime.utcnow()
    j = job or {}
    exp = partner_video_expires_at(j)
    return (j.get("source") == "relinx" and bool(j.get("released")) and j.get("status") == "done" and not j.get("keep")
            and not j.get("video_expired_at") and exp is not None and exp <= now)


def select_expired_partner(jobs_dir, jobs, now=None) -> dict:
    """{job name: [paths to remove]} for every delivered partner video due now: everything in its folder except job_meta.json."""
    jobs_dir = Path(jobs_dir)
    out = {}
    for name, j in (jobs or {}).items():
        try:   # review: one bad job never stops the others
            d = jobs_dir / name
            # due by date, or already marked expired with files left (a removal cut by a crash or a refused item: finished now)
            if not d.is_dir() or not (partner_video_expired(j, now) or (j or {}).get("video_expired_at")):
                continue
            items = [p for p in sorted(d.iterdir()) if p.name != "job_meta.json"]
            if items:
                out[name] = items
        except Exception:
            continue
    return out


# ── 2026-12-22 (register 317, Michele "3. Ok", "A", "B"): videos of MANUAL jobs are removed after MANUAL_VIDEO_DAYS idle days, whatever the disk ──
# Only the videos (every *.mp4 in the folder, preview_cache/): photos (images/, enhanced/), audio and json stay. Not touched: partner jobs
# (their own rule above), "tieni", running/queued (the caller also checks the job lock), a job already done this way (video_removed_at).
# A job waiting for approval is never removed silently: it is warned at MANUAL_VIDEO_DAYS - WARN_DAYS idle days (one notification), and removed
# only WARN_DAYS after the warning if nobody touched it since (any save after the warning cancels it: warned again later).
# Separate mark video_removed_at, NOT video_expired_at: select_expired_partner removes everything but job_meta.json of any job with that mark.
MANUAL_VIDEO_DAYS = 30
WARN_DAYS = 7
WARN_TOUCH_SLACK_S = 120     # the warning's own save moves the mtime: a later mtime beyond this = someone touched the job after the warning


def manual_video_items(job_dir: Path) -> list:
    """Video files of ONE job (paths): every *.mp4 at any depth, and preview_cache/ (only with a real video). Read only."""
    job_dir = Path(job_dir)
    pc = job_dir / "preview_cache"
    out = [f for f in sorted(job_dir.rglob("*.mp4")) if f.is_file() and not f.is_symlink() and pc not in f.parents]
    if out and pc.is_dir():   # a job with no real video (a draft) is never selected for its preview cache alone
        out.append(pc)
    return out


def _warning_valid(job: dict, idle_since: datetime) -> bool:
    try:
        w = datetime.fromisoformat(job.get("video_removal_warned_at"))
    except Exception:
        return False
    return idle_since <= w + timedelta(seconds=WARN_TOUCH_SLACK_S)


def select_expired_manual(jobs_dir, jobs, now=None) -> dict:
    """{"remove": {job name: [paths]}, "warn": [job names], "retry": {job name: [paths]}} for manual jobs, from the in-memory JOBS.
    retry = jobs already marked video_removed_at with video files left. Read only."""
    jobs_dir = Path(jobs_dir)
    now = now or datetime.utcnow()
    out = {"remove": {}, "warn": []}
    out["retry"] = {}
    for name, j in list((jobs or {}).items()):   # review: a copy, the live dict may change during the scan
        try:   # one bad job never stops the others
            j = j or {}
            d = jobs_dir / name
            if not d.is_dir() or j.get("source") == "relinx" or j.get("video_expired_at"):
                continue
            if j.get("video_removed_at"):   # review: a removal cut short (refused item, crash) is finished on a later run, no new notice
                items = manual_video_items(d)
                if items:
                    out["retry"][name] = items
                continue
            if j.get("keep") or j.get("status") in BUSY_STATUSES:
                continue
            idle_since = last_activity(d)
            if j.get("status") == "awaiting_approval":
                if _warning_valid(j, idle_since):
                    due = datetime.fromisoformat(j["video_removal_warned_at"]) + timedelta(days=WARN_DAYS) <= now
                    if due:
                        items = manual_video_items(d)
                        if items:
                            out["remove"][name] = items
                elif idle_since <= now - timedelta(days=MANUAL_VIDEO_DAYS - WARN_DAYS) and manual_video_items(d):
                    out["warn"].append(name)
                continue
            if idle_since <= now - timedelta(days=MANUAL_VIDEO_DAYS):
                items = manual_video_items(d)
                if items:
                    out["remove"][name] = items
        except Exception:
            continue
    return out
