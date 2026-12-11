"""test_runs.py - test material by EVENTS, not by age (2026-12-11, register block 236; Michele: option A, "una volta forever").

Every test tool writes its media (clips, stills, comparison videos) into ITS OWN run folder in the scratch folder, with a card:
    <scratch>/<stamp>_<tool>/card.json   {tool, block, status: open|closed, opened, results, note, closed, archive}
Data that must last (blind-code keys, judge answers, calibrations, spend counters, reports) goes to the permanent store
    <jobs>/_test_results/<family>/       (inside jobs/ so the nightly backups cover it; the app skips folders starting with "_")
A run is CLOSED (by Claude, through a root block, after the results are archived and Michele's judgment is recorded) with
    python3 test_runs.py close RUN --note "..."
which copies every data file of the run (and the media listed in card "results") to <jobs>/_test_results/<tool>/<RUN>/, checks the
copies, and marks the card closed. The cleanup (maintenance_scheduler, every 6 h, and tier 1 of the disk routine) then removes the
run folder. Open runs are never removed automatically, except their media at >= 90% disk (Michele 2026-12-11); open runs older than
OPEN_REMIND_DAYS are listed in the daily alert. Items without a card (legacy, or a tool run before this change): media files older
than LOOSE_MAX_AGE_DAYS (30) are removed, legacy media written before LEGACY_BEFORE only from LEGACY_UNTIL (2027-01-11) or at >= 90% disk;
data files (json/txt/log/csv...) are NEVER removed automatically.

  python3 test_runs.py list                      runs in the scratch folders (status, age, size)
  python3 test_runs.py close RUN [--note TEXT]   archive the results of RUN and mark it closed
  python3 test_runs.py clean                     what the cleanup would remove now (dry run: the CLI never removes anything)
  python3 test_runs.py migrate                   one time: COPY the data files of the legacy family folders into the store

Environment: PVS_VOLUME_SCRATCH or PVS_SCRATCH_DIR = the scratch folder (default <app>/jobs/_test_scratch); PVS_TEST_RESULTS = the
store (default: _test_results next to the scratch folder); PVS_BLOCK = register block written on the card when the tool has none.
"""
import json
import os
import re
import shutil
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
CARD = "card.json"
PUBLIC_BASE = "https://api.propertyvideostudioai.com/test-scratch/"
MEDIA_EXT = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".jpg", ".jpeg", ".png", ".webp", ".gif", ".wav", ".mp3", ".m4a", ".aac"}
LOOSE_MAX_AGE_DAYS = 30   # media without a card older than this are removed (Michele 2026-12-11: one month, old material is reused in tests); replaced the old 3-day rule
OPEN_REMIND_DAYS = 14     # open runs older than this are listed in the daily alert
# review of block 236: material WITHOUT a card written before this change is legacy: never removed automatically (only its media at
# >= 90% disk). The LOOSE_MAX_AGE_DAYS rule applies to loose media written after it, and to all legacy media from LEGACY_UNTIL.
LEGACY_BEFORE = datetime(2026, 12, 12)
# Michele 2026-12-11 ("trova una regola fissa e non chiedermi ogni volta"): from this date the legacy protection ends and legacy media
# follow the same LOOSE_MAX_AGE_DAYS rule as the rest (data files still never removed). No case-by-case sorting.
LEGACY_UNTIL = datetime(2027, 1, 11)
NO_REMIND_TOOLS = ("publish",)   # library videos shared by link (video_library --publish): they stay open by design, no daily reminder
_SAFE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,120}$")


def scratch_dir() -> Path:
    return Path(os.environ.get("PVS_VOLUME_SCRATCH") or os.environ.get("PVS_SCRATCH_DIR") or (HERE / "jobs" / "_test_scratch"))


def results_dir(scratch=None) -> Path:
    env = os.environ.get("PVS_TEST_RESULTS")
    if env:
        return Path(env)
    s = Path(scratch or scratch_dir())
    # the real scratch folders are called _test_scratch: the store sits next to them (<jobs>/_test_results, covered by the backups).
    # Any other folder (a test's temporary folder) keeps its store INSIDE it, so two runs never share one (review of block 236).
    return s.parent / "_test_results" if s.name == "_test_scratch" else s / "_test_results"


def store(family: str, scratch=None) -> Path:
    """Permanent folder for the data of a family of experiments (keys, judge answers, spend). Created if missing."""
    if not _SAFE.match(family or ""):
        raise ValueError(f"bad family name {family!r}")
    p = results_dir(scratch) / family
    p.mkdir(parents=True, exist_ok=True)
    return p


def data_file(family: str, name: str, legacy=None, scratch=None) -> Path:
    """A permanent data file (spend counter, key...) in store(family). The first time, an existing legacy copy (old flat scratch
    location) is COPIED in (never moved or deleted), so running totals such as spend caps keep counting. Call it lazily (not at import)."""
    p = store(family, scratch) / name
    if not p.exists() and legacy and Path(legacy).is_file() and not Path(legacy).is_symlink():
        shutil.copy2(str(legacy), str(p))
    return p


def adopt_legacy(path, scratch=None) -> None:
    """A spend counter (or other data file) of a family moved to the store: if it is not there yet, COPY the legacy
    <scratch>/<family>/<name> in first, so a running total (spend cap) never restarts from zero. Creates nothing otherwise."""
    p = Path(path)
    if p.exists():
        return
    legacy = Path(scratch or scratch_dir()) / p.parent.name / p.name
    if legacy.is_file() and not legacy.is_symlink() and legacy.resolve() != p.resolve():
        p.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(legacy), str(p))


def _tool_name(tool: str) -> str:
    t = re.sub(r"[^a-z0-9_]+", "_", (tool or "").lower()).strip("_")
    if not t:
        raise ValueError("tool name required")
    return t[:40]


def start(tool: str, block=None, scratch=None, run_id=None, note=None) -> Path:
    """Creates <scratch>/<run_id>_<tool>/ with an open card and returns it. run_id defaults to yymmdd_HHMMSS."""
    base = Path(scratch or scratch_dir())
    rid = run_id or time.strftime("%y%m%d_%H%M%S")
    if not _SAFE.match(rid):
        raise ValueError(f"bad run id {rid!r}")
    run = base / f"{rid}_{_tool_name(tool)}"
    n = 1
    while run.exists():
        n += 1
        run = base / f"{rid}_{_tool_name(tool)}_{n}"
    run.mkdir(parents=True)
    card = {"tool": _tool_name(tool), "run_id": rid, "block": block or os.environ.get("PVS_BLOCK"), "status": "open",
            "opened": datetime.now().isoformat(timespec="seconds"), "results": [], "note": note, "closed": None, "archive": None}
    (run / CARD).write_text(json.dumps(card, ensure_ascii=False, indent=1), encoding="utf-8")
    return run


def begin(tool: str, *modules, block=None, scratch=None, run_id=None) -> Path:
    """start() + point the OUT_DIR / PUBLIC globals of the given experiment modules at the new run (the endframe family shares
    exp_endframe.OUT_DIR / PUBLIC). Call it in the CLI entry point, after the plan and before anything is written."""
    if scratch is None and modules:
        # the module's configured scratch (absolute production path by default), kept in SCRATCH_ROOT so a second run never nests in the first
        scratch = getattr(modules[0], "SCRATCH_ROOT", None) or getattr(modules[0], "OUT_DIR", None)
    run = start(tool, block=block, scratch=scratch, run_id=run_id)
    for m in modules:
        if hasattr(m, "OUT_DIR"):
            m.OUT_DIR = run
        if hasattr(m, "PUBLIC"):
            m.PUBLIC = public(run)
    return run


def find_file(name: str, scratch=None):
    """A file written by an EARLIER run, by bare name: the newest match in the run folders, the archive, or the legacy flat scratch."""
    if not _SAFE.match(name or ""):
        return None
    base = Path(scratch or scratch_dir())
    hits = [p for p in list(base.glob(f"*/{name}")) + list(results_dir(base).glob(f"*/*/{name}")) + [base / name] if p.is_file()]
    return max(hits, key=lambda p: p.stat().st_mtime) if hits else None


def read_card(run: Path):
    try:
        c = json.loads((Path(run) / CARD).read_text(encoding="utf-8"))
        return c if isinstance(c, dict) else None
    except Exception:
        return None


def _write_card(run: Path, card: dict) -> None:
    tmp = Path(run) / (CARD + ".tmp")
    tmp.write_text(json.dumps(card, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(Path(run) / CARD)


def mark_result(run: Path, *paths) -> None:
    """Media files of the run that are RESULTS (archived at close, e.g. a comparison sheet). Data files are archived anyway."""
    run = Path(run)
    card = read_card(run)
    if card is None:
        return
    for p in paths:
        rel = str(Path(p).resolve().relative_to(run.resolve())) if Path(p).is_absolute() else str(p)
        if rel not in card["results"]:
            card["results"].append(rel)
    _write_card(run, card)


def public(run: Path, name: str = "") -> str:
    """https link of a file of a run in the PRODUCTION scratch folder (served by /test-scratch/<run>/<file>)."""
    base = os.environ.get("PVS_TEST_SCRATCH_URL") or PUBLIC_BASE   # review 236: another base for a scratch served elsewhere (test instance)
    return f"{base.rstrip('/')}/{Path(run).name}/{name}"


def media_dir(family: str, run_id: str, scratch=None):
    """Folder holding the media of an experiment run: the run folder <run_id>_*, else the legacy <scratch>/<family>/<run_id>. None if gone."""
    base = Path(scratch or scratch_dir())
    if not _SAFE.match(run_id or "") or any(ch in run_id for ch in "*?[]"):
        return None
    for d in sorted(base.glob(f"{run_id}_*")):
        if d.is_dir() and read_card(d):
            return d
    legacy = base / family / run_id
    return legacy if legacy.is_dir() else None


def clip_path(family: str, run_id: str, name: str, scratch=None) -> Path:
    """Path of a media file of an experiment run (new run folder or legacy <scratch>/<family>/<run_id>)."""
    d = media_dir(family, run_id, scratch)
    return (d or Path(scratch or scratch_dir()) / family / run_id) / name


LEGACY_FAMILIES = ("facade", "prompt_ab", "volume", "rescompare")


def migrate(scratch=None) -> dict:
    """One time (block 236): COPY the data files (not media) of the legacy family folders <scratch>/<family>/ into store(family),
    skipping files already there. Nothing is moved or deleted; the media stay where they are until the run is closed."""
    base = Path(scratch or scratch_dir())
    out = {}
    for fam in LEGACY_FAMILIES:
        src = base / fam
        if not src.is_dir() or src.is_symlink():
            continue
        n = 0
        for f in _files(src):
            if f.is_symlink() or is_media(f):
                continue
            dst = store(fam, base) / f.relative_to(src)
            if dst.exists():
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(str(f), str(dst))
            n += 1
        out[fam] = n
    return out


def is_media(p: Path) -> bool:
    return Path(p).suffix.lower() in MEDIA_EXT


def _files(d: Path):
    for r, _dirs, fs in os.walk(d):
        for f in fs:
            yield Path(r) / f


def _size(p: Path) -> int:
    if p.is_symlink():
        return 0
    if p.is_file():
        return p.stat().st_size
    return sum(f.stat().st_size for f in _files(p) if f.is_file() and not f.is_symlink())


def close(run_name: str, note=None, scratch=None) -> dict:
    """Archives the data files and the listed results of an OPEN run into <results>/<tool>/<run>/, checks every copy (size), then marks the
    run closed (scratch card and archive card). Nothing is deleted here: the cleanup removes the closed run later."""
    base = Path(scratch or scratch_dir())
    if not _SAFE.match(run_name or ""):
        raise ValueError(f"bad run name {run_name!r}")
    run = base / run_name
    card = read_card(run)
    if not run.is_dir() or run.is_symlink() or card is None:
        raise ValueError(f"{run} is not a run folder with a card")
    if card.get("status") != "open":
        raise ValueError(f"{run_name} is already {card.get('status')}")
    arch = results_dir(base) / _tool_name(card.get("tool") or "") / run_name
    arch.mkdir(parents=True, exist_ok=True)
    wanted = set(card.get("results") or [])
    copied = []
    for f in _files(run):
        rel = f.relative_to(run)
        if f.is_symlink() or str(rel) in (CARD, CARD + ".tmp"):
            continue
        if is_media(f) and str(rel) not in wanted:
            continue
        dst = arch / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(f), str(dst))
        if dst.stat().st_size != f.stat().st_size:
            raise RuntimeError(f"copy of {rel} does not match: run NOT closed")
        copied.append({"file": str(rel), "bytes": f.stat().st_size})
    missing = [r for r in wanted if not (arch / r).is_file()]
    if missing:
        raise RuntimeError(f"results listed on the card are missing: {missing}: run NOT closed")
    card.update({"status": "closed", "closed": datetime.now().isoformat(timespec="seconds"), "note": note or card.get("note"),
                 "archive": str(arch), "archived": copied})
    _write_card(arch, card)
    _write_card(run, card)
    return {"run": run_name, "archive": str(arch), "files": len(copied), "bytes": sum(c["bytes"] for c in copied)}


def _archived_ok(card: dict, run=None) -> bool:
    """The archive of a closed run is complete: every archived file is there with its size, AND (review of block 236) every data file and
    listed result now in the run folder is in the archive with the same size (a file written after the close blocks the removal)."""
    a = card.get("archive")
    if not a:
        return False
    ac = read_card(Path(a))
    if not ac or ac.get("status") != "closed":
        return False
    if not all((Path(a) / c["file"]).is_file() and (Path(a) / c["file"]).stat().st_size == c["bytes"] for c in ac.get("archived", [])):
        return False
    if run is not None:
        wanted = set(ac.get("results") or [])
        for f in _files(Path(run)):
            rel = str(f.relative_to(run))
            if f.is_symlink() or rel in (CARD, CARD + ".tmp") or (is_media(f) and rel not in wanted):
                continue
            g = Path(a) / rel
            if not g.is_file() or g.stat().st_size != f.stat().st_size:
                return False
    return True


def _age_days(ts: str, now: datetime):
    try:
        return (now - datetime.fromisoformat(ts)).total_seconds() / 86400
    except Exception:
        return None


def clean(scratches=None, now=None, include_open=False, dry=False) -> dict:
    """The cleanup by events. scratches: folders to look at (default: this app's). include_open: also the MEDIA of open runs (>= 90% disk).
    Returns {"items_removed", "reclaimed_mb", "removed": [...], "open_old": [...], "errors": [...]}. Never follows symlinks."""
    now = now or datetime.now()
    out = {"items_removed": 0, "reclaimed_mb": 0.0, "removed": [], "open_old": [], "errors": []}
    freed = 0
    loose_cut = now - timedelta(days=LOOSE_MAX_AGE_DAYS)

    def rm(p: Path, label: str):
        nonlocal freed
        size = _size(p)
        if not dry:
            shutil.rmtree(p) if (p.is_dir() and not p.is_symlink()) else p.unlink()
        freed += size
        out["items_removed"] += 1
        out["removed"].append(label)

    for base in [Path(s) for s in (scratches or [scratch_dir()])]:
        if not base.is_dir():
            continue
        for item in sorted(base.iterdir()):
            try:
                if item.is_symlink() or item.name == "_test_results":
                    continue
                card = read_card(item) if item.is_dir() else None
                if card is not None:
                    if card.get("status") == "closed":
                        if _archived_ok(card, item):
                            rm(item, f"{base.name}/{item.name} (chiusa)")
                        else:
                            out["errors"].append(f"{item.name}: closed but its archive is incomplete or files were added after the close: kept")
                    elif card.get("status") == "open":
                        age = _age_days(card.get("opened", ""), now)
                        if age is not None and age > OPEN_REMIND_DAYS and card.get("tool") not in NO_REMIND_TOOLS:
                            out["open_old"].append({"run": item.name, "tool": card.get("tool"), "block": card.get("block"), "days": int(age)})
                        if include_open:
                            for f in list(_files(item)):
                                if is_media(f) and not f.is_symlink():
                                    rm(f, f"{base.name}/{f.relative_to(base)} (prova aperta, disco >= 90%)")
                    continue
                # no card: loose material. Only MEDIA older than LOOSE_MAX_AGE_DAYS and written after LEGACY_BEFORE (legacy media only when
                # include_open, i.e. disk >= 90%, or from LEGACY_UNTIL on); data files are never removed automatically.
                files = [item] if item.is_file() else list(_files(item))
                for f in files:
                    if f.is_symlink() or not is_media(f):
                        continue
                    mt = datetime.fromtimestamp(f.stat().st_mtime)
                    if mt < loose_cut and (mt >= LEGACY_BEFORE or include_open or now >= LEGACY_UNTIL):
                        rm(f, f"{base.name}/{f.relative_to(base)}")
            except Exception as e:
                out["errors"].append(f"{item.name}: {e}")
    out["reclaimed_mb"] = round(freed / (1024 ** 2), 1)
    return out


def runs(scratches=None):
    rows = []
    for base in [Path(s) for s in (scratches or [scratch_dir()])]:
        if not base.is_dir():
            continue
        for item in sorted(base.iterdir()):
            card = read_card(item) if item.is_dir() and not item.is_symlink() else None
            rows.append({"scratch": str(base), "item": item.name, "card": card, "mb": round(_size(item) / 1e6, 1)})
    return rows


def main(argv) -> int:
    if len(argv) >= 2 and argv[1] == "list":
        for r in runs():
            c = r["card"]
            print(f"{r['item']:44s} {r['mb']:8.1f} MB  " + (f"{c.get('status'):6s} {c.get('tool')} block {c.get('block')} opened {c.get('opened')}" if c else "(no card)"))
        return 0
    if len(argv) >= 3 and argv[1] == "close":
        note = argv[argv.index("--note") + 1] if "--note" in argv else None
        print(json.dumps(close(argv[2], note=note), indent=1))
        return 0
    if len(argv) >= 2 and argv[1] == "migrate":
        print(json.dumps(migrate(), indent=1))
        return 0
    if len(argv) >= 2 and argv[1] == "clean":
        print(json.dumps(clean(dry=True), indent=1, ensure_ascii=False))   # dry only: removals happen in the scheduler
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
