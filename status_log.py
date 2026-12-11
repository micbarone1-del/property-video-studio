"""status_log.py - 2026-11-24 (KPI dashboard): the moment of every job status change, kept INSIDE the job record.
ONE function, called from the single place that saves a job (api_server._save_job). It only WRITES two extra keys
("status_log": [{"s": status, "t": iso time}], "status_last") and never reads them to decide anything.
Old jobs (no status_last): the current status is recorded as "already known" WITHOUT a time, so an old job never gets a made-up
time; only the changes after the deploy are logged. A job created within NEW_JOB_SECS gets its first status logged with the time."""
from datetime import datetime

NEW_JOB_SECS = 120
MAX_ENTRIES = 40


def note_status(job: dict, now: datetime = None) -> bool:
    """Returns True when the job record was changed (nothing is raised: a failure here must never block saving the job)."""
    try:
        st = job.get("status")
        if not st:
            return False
        now = now or datetime.utcnow()
        last = job.get("status_last")
        if last == st:
            return False
        log = job.setdefault("status_log", [])
        if last is None and not log:
            try:
                age = (now - datetime.fromisoformat(job.get("created_at") or "")).total_seconds()
            except ValueError:
                age = None
            if age is None or age > NEW_JOB_SECS:
                job["status_last"] = st      # an old job: current status known, its time is not
                return True
        log.append({"s": st, "t": now.isoformat()})
        del log[:-MAX_ENTRIES]
        job["status_last"] = st
        return True
    except Exception:
        return False


def first_time(job: dict, *statuses):
    """The time (iso) of the FIRST entry whose status is one of `statuses`, or None."""
    for e in job.get("status_log") or []:
        if e.get("s") in statuses:
            return e.get("t")
    return None


def last_time(job: dict, *statuses):
    for e in reversed(job.get("status_log") or []):
        if e.get("s") in statuses:
            return e.get("t")
    return None


# 2026-12-11 (T-V1 phase timing, register block 239): the moment the generation moves to another PHASE, kept inside the job record like
# the status changes. Called ONLY from the progress callbacks that already exist (run_pipeline, run_reassemble_only, scene_rework via
# _redo_deps). It only WRITES "phase_log": [{"p": phase, "t": iso time}]; nothing reads it to decide anything (kpi_stats.phase_times reports).
PHASE_MAX_ENTRIES = 120
# message start -> phase; the messages are the ones the callbacks already show to the operator (first match wins, case-insensitive)
_PHASE_BY_MESSAGE = (
    ("starting pipeline", "avvio"),
    ("rimozione watermark", "watermark"), ("tolgo il watermark", "watermark"),
    ("enhancing image", "foto"), ("miglioro immagine", "foto"),
    ("generating audio", "voce"), ("rigenero voiceover", "voce"),
    ("generating video clip", "clip"), ("rigenero clip", "clip"),
    ("qc check on clip", "qc"), ("qc dei clip", "qc"),
    ("riscrivo la narrazione", "montaggio"), ("riassemblaggio", "montaggio"), ("applying narration", "montaggio"),
)


def phase_of(status: str, message: str) -> str:
    """The phase of a progress update. A status other than running (done, awaiting_approval, failed, stopped...) IS the phase: it ends
    the previous one. Unknown running messages give 'altro', so a new message is counted somewhere and never lost."""
    if status and status != "running":
        return str(status)
    m = str(message or "").lower()
    for key, phase in _PHASE_BY_MESSAGE:
        if key in m:
            return phase
    return "altro"


def note_phase(job: dict, status: str, message: str, now: datetime = None) -> bool:
    """Appends the phase when it changes. Never raises (a failure here must never block the generation)."""
    try:
        phase = phase_of(status, message)
        log = job.setdefault("phase_log", [])
        # same phase again: not logged, UNLESS a status change was saved after it (e.g. the job parked in awaiting_approval without a
        # progress update and a new rework starts with the same phase): then the phase starts again (review of block 239)
        st = job.get("status_log") or []
        resumed = bool(st) and log and str(st[-1].get("t") or "") > str(log[-1].get("t") or "")
        if log and log[-1].get("p") == phase and not resumed:
            return False
        log.append({"p": phase, "t": (now or datetime.utcnow()).isoformat()})
        del log[:-PHASE_MAX_ENTRIES]
        return True
    except Exception:
        return False
