"""
maintenance_scheduler.py

Tiered automatic health & maintenance checks for Property Video Studio.

Unlike a single "run everything once a day" script, each check below runs
on its OWN interval (see CHECK_INTERVALS). This file is designed to be
invoked FREQUENTLY (every 5 minutes, via cron — see deployment notes below),
but each individual check only actually executes once its own interval has
elapsed since it last ran. maintenance_last_run.json persists per-check
timestamps so this stays correct across restarts and repeated invocations.

WHY THE OUTER TRIGGER MUST BE EXTERNAL (cron), NOT AN IN-APP BACKGROUND TASK:
service_status is a health check on api_server.py itself. If that check
were scheduled from WITHIN api_server.py (e.g. an asyncio background task),
it could never detect the one failure mode that matters most — the app
process itself crashing or hanging — because the check would die along
with the thing it's supposed to be watching. Running this as an
independent, cron-triggered process is what makes it a real check.

Deployment (run once):
  apt-get install -y cron && systemctl enable cron && systemctl start cron
  (crontab -l 2>/dev/null; echo "*/5 * * * * cd /var/www/property-video-studio && venv/bin/python3 maintenance_scheduler.py >> /tmp/maintenance.log 2>&1") | crontab -

Checks and their intervals — see CHECK_INTERVALS below for the source of
truth; this table is illustrative:
  - service_status        every  5 min  — HTTP health check; outages need fast detection
  - disk_usage             every 30 min
  - stuck_jobs              every 30 min
  - credits                every  1 hr  — credit_monitor already alerts directly
                                          at job start/end; this is a backup net
  - fallback_rate          every  1 hr
  - test_scratch_size      every  6 hr  — low urgency
  - cleanup_verification   every 24 hr  — the only check with a real destructive
                                          side effect (triggers actual job deletion
                                          via /diagnostics) — deliberately the
                                          least frequent

On any RED-flag check (from the latest known state of ALL checks, not just
ones that happened to run this tick), sends an alert email to every address
in maintenance_alert_emails.json — throttled to at most one email per
ALERT_COOLDOWN_MINUTES for an ongoing issue, so a persistent problem doesn't
spam an email every 5 minutes.

NOTE ON JOB FILES (verified 2026-11-20 on the server): check_stuck_jobs() reads each
job folder's job_meta.json (the file _save_job writes) and treats status running or
preparing as in progress. A job is stuck when nothing in its folder was written for
STUCK_JOB_MINUTES. There is no job.json and no generation_started_at field.
"""

import os
import json
import shutil
import smtplib
import logging
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
from email.mime.multipart import MIMEMultipart
from pathlib import Path

import requests
from dotenv import load_dotenv
import credit_monitor
import health_kpi

load_dotenv()
log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

# ── Paths ──────────────────────────────────────────────────────────────────
BASE_DIR          = Path(__file__).parent
JOBS_DIR          = BASE_DIR / "jobs"
TEST_SCRATCH_DIR  = JOBS_DIR / "_test_scratch"
# 2026-12-11 (block 236): the cleanup by events (test_runs) also covers the TEST instance scratch, which had no cleanup at all
TEST_SCRATCH_DIRS = [TEST_SCRATCH_DIR, Path(os.environ.get("PVS_TEST_JOBS_DIR") or "/var/www/pvs_test_jobs") / "_test_scratch"]
STATUS_FILE       = BASE_DIR / "maintenance_status.json"
LAST_RUN_FILE     = BASE_DIR / "maintenance_last_run.json"
ALERT_EMAILS_FILE = BASE_DIR / "maintenance_alert_emails.json"
NTFY_TOPICS_FILE  = BASE_DIR / "notification_topics.json"
LOG_FILE          = Path("/tmp/property-video.log")  # confirmed via start.sh — screen session pipes uvicorn output here
API_BASE          = "http://localhost:8000"

# ── Per-check frequency, in minutes — the actual scheduling source of truth ──
CHECK_INTERVALS = {
    "service_status":       5,
    "disk_usage":           30,
    "backup_health":        60,
    "stuck_jobs":            10,
    "credits":               60,
    "fallback_rate":         60,
    "test_scratch_size":     360,
    "cleanup_verification":  1440,
    "learning_cycle":        1440,   # 2026-11-25: the automatic learning loop (learning_cycle.py), once a day
}
ALERT_COOLDOWN_MINUTES = 60  # don't re-email more than once/hour for an ongoing issue

# ── Thresholds (tune as needed) ─────────────────────────────────────────────
DISK_WARN_PCT             = 70   # 2026-12-11 (block 231, Michele): warning WITH what takes space, before the cleanup starts at retention_policy.HIGH_PCT (80)
DISK_ERR_ALERT_HOURS      = 6    # 2026-12-11 (block 231 review): a repeated disk-routine error (server down) is notified at most every 6 h
DISK_PAUSE_MARK           = "[disco]"   # 2026-12-11 (block 231): prefix of the generation pause set by disk_pressure; only a pause carrying it is lifted automatically
DISK_RED_PCT              = 90
DISK_FORECAST_WARN_DAYS   = 14   # 2026-11-23: days until full at the recent growth; below this = warn, below RED = red (even when the % looks low)
DISK_FORECAST_RED_DAYS    = 5
BACKUP_STALE_HOURS        = 30   # the backup runs nightly; older than this = red
BACKUP_SHARE_WARN         = 0.40 # the backup tarballs use more than this share of the disk = warn
WARN_ALERT_CHECKS         = ("disk_usage", "backup_health", "test_scratch_size")   # these also send ONE alert per day at "warn" (the generic alert only fires at red)
WARN_ALERT_COOLDOWN_HOURS = 24
STUCK_JOB_MINUTES         = 45
TEST_SCRATCH_WARN_MB      = 500
FALLBACK_RATE_RED         = 5
FALLBACK_LOG_TAIL_LINES   = 5000  # bound scan cost regardless of run frequency

EMAIL_FROM     = credit_monitor.EMAIL_FROM
EMAIL_PASSWORD = credit_monitor.EMAIL_PASSWORD

NTFY_SERVER = os.getenv("NTFY_SERVER", "https://ntfy.sh").rstrip("/")


# ── Recipient list (editable via API, not just .env) ───────────────────────

def load_alert_emails() -> list:
    if ALERT_EMAILS_FILE.exists():
        try:
            return json.loads(ALERT_EMAILS_FILE.read_text())
        except Exception:
            log.error("[Maintenance] Could not parse maintenance_alert_emails.json — using default.")
    default = os.getenv("ALERT_EMAIL_TO", "").strip()
    return [default] if default else []


def save_alert_emails(emails: list) -> None:
    ALERT_EMAILS_FILE.write_text(json.dumps(emails, indent=2))


def load_ntfy_topics() -> list:
    if NTFY_TOPICS_FILE.exists():
        try:
            return json.loads(NTFY_TOPICS_FILE.read_text())
        except Exception:
            log.error("[Maintenance] Could not parse notification_topics.json.")
    default = os.getenv("NTFY_DEFAULT_TOPIC", "").strip()
    return [default] if default else []


def save_ntfy_topics(topics: list) -> None:
    NTFY_TOPICS_FILE.write_text(json.dumps(topics, indent=2))


# ── Per-check scheduling state ──────────────────────────────────────────────

def _load_last_run() -> dict:
    if LAST_RUN_FILE.exists():
        try:
            return json.loads(LAST_RUN_FILE.read_text())
        except Exception:
            return {}
    return {}


def _save_last_run(data: dict) -> None:
    LAST_RUN_FILE.write_text(json.dumps(data, indent=2))


def _is_due(check_name: str, last_run: dict) -> bool:
    last = last_run.get(check_name)
    if not last:
        return True  # never run before
    interval = timedelta(minutes=CHECK_INTERVALS.get(check_name, 60))
    try:
        return datetime.now() - datetime.fromisoformat(last) > interval
    except Exception:
        return True


# ── Individual checks ────────────────────────────────────────────────────────
# Each check returns: name (internal id), title (human label), status
# (ok/warn/red — maps to green/amber/red), summary (plain-English sentence,
# the primary thing a non-technical reader sees), and detail (technical
# specifics, kept for troubleshooting but shown de-emphasized in the UI).

def check_disk() -> dict:
    total, used, free = shutil.disk_usage(BASE_DIR)
    pct = round(used / total * 100, 1)
    free_gb = free // (1024**3)
    status = "red" if pct >= DISK_RED_PCT else "warn" if pct >= DISK_WARN_PCT else "ok"
    try:   # 2026-11-24 (KPI dashboard): the same sample also carries disk %, memory % and the stuck jobs, so the dashboard has a history of them
        _stuck_now = len(find_stuck_jobs(JOBS_DIR, datetime.now().timestamp())) if JOBS_DIR.exists() else 0
    except Exception:
        _stuck_now = None
    days = health_kpi.forecast_days(health_kpi.record_disk(used, extra={"p": pct, "m": health_kpi.memory_pct(), "s": _stuck_now}), free)   # 2026-11-23: the trend, not only the level
    if days is not None and days < DISK_FORECAST_RED_DAYS:
        status = "red"
    elif days is not None and days < DISK_FORECAST_WARN_DAYS and status == "ok":
        status = "warn"
    trend = f" At the recent growth it is full in about {days:g} days." if days is not None and days < DISK_FORECAST_WARN_DAYS else ""
    if status == "ok":
        summary = f"Plenty of storage space available ({free_gb} GB free)."
    elif status == "warn":
        summary = f"Storage is getting full ({pct}% used, {free_gb} GB free) — worth keeping an eye on.{trend}"
    else:
        summary = f"Storage is almost full ({pct}% used, only {free_gb} GB free) — action needed soon.{trend}"
    it = f"{pct:g}% usato - {free_gb} GB liberi" + (f" - pieno tra circa {days:g} giorni" if days is not None else " - previsione in raccolta (servono 2 giorni di dati)")
    detail = f"{pct}% used ({free_gb} GB free)"
    if status != "ok":   # 2026-12-11 (block 231, Michele): the warning says WHAT takes the space
        b = disk_breakdown()
        what = f"backup (archivi) {b['backup_tar_gb']:g} GB, job {b['jobs_gb']:g} GB, file di test {b['test_gb']:g} GB"
        detail += f" - {what}"
        it += f" - occupano: {what}"
    return {"name": "disk_usage", "title": "Storage Space", "status": status,
            "summary": summary, "detail": detail, "it": it}


def _tree_bytes(path: Path) -> int:
    total = 0
    try:
        for f in Path(path).rglob("*"):
            try:   # review of block 231: a file removed during the walk must not zero the whole tree
                if f.is_file() and not f.is_symlink():
                    total += f.stat().st_size
            except OSError:
                pass
    except Exception:
        pass
    return total


def disk_breakdown() -> dict:
    """2026-12-11 (block 231): GB used by the backup tarballs (the daily copies share unchanged files by hard links: not counted),
    by the jobs (without the test files) and by the test files. Read only."""
    gb = 1024 ** 3
    test = sum(_tree_bytes(d) for d in TEST_SCRATCH_DIRS if d.exists())
    jobs = max(0, _tree_bytes(JOBS_DIR) - (_tree_bytes(TEST_SCRATCH_DIR) if TEST_SCRATCH_DIR.exists() else 0)) if JOBS_DIR.exists() else 0   # review 236: only the scratch INSIDE jobs/
    return {"backup_tar_gb": round(health_kpi.backup_info()["tar_bytes"] / gb, 1), "jobs_gb": round(jobs / gb, 1), "test_gb": round(test / gb, 1)}


# ── Disk threshold routine (2026-12-11, block 231, Michele: DOC-2026-12-10i) ─
# 70% warning with what takes space (check_disk). From retention_policy.HIGH_PCT (80%) automatic, step by step, until
# retention_policy.LOW_PCT (65%): (1) test files, (2) backups beyond the minimum and (3) intermediate files of delivered jobs = NOT
# built (Michele's decisions pending, block 230), (4) whole idle jobs with today's protections (retention_policy, run by the server
# through /diagnostics, the only place jobs are deleted). From DISK_RED_PCT (90%) new generations are paused (the existing pause);
# the routine lifts only its OWN pause (message starting with DISK_PAUSE_MARK) once the disk is back under 80%.

def _disk_pct() -> float:
    total, used, _free = shutil.disk_usage(BASE_DIR)
    return used / total * 100


def _server_cleanup() -> dict:
    """Runs the server's own cleanup (retention_policy) through /diagnostics, as check_cleanup_ran does: tier 3 (intermediate files of
    finished jobs) then tier 4 (whole idle jobs). Returns {"jobs": n, "items": n, "mb": freed MB of tier 3}."""
    resp = requests.get(f"{API_BASE}/diagnostics", headers=_diagnostics_headers(), timeout=120)
    resp.raise_for_status()
    d = resp.json()
    return {"jobs": int(d.get("cleaned_jobs", 0) or 0), "items": int(d.get("cleaned_intermediate", 0) or 0),
            "mb": float(d.get("freed_intermediate_mb", 0) or 0)}


def _pause_state() -> dict:
    resp = requests.get(f"{API_BASE}/admin/generation-status", headers=_diagnostics_headers(), timeout=15)
    resp.raise_for_status()
    return resp.json()


def _set_pause(paused: bool, message: str = "") -> bool:
    url = f"{API_BASE}/admin/{'pause' if paused else 'resume'}-generation"
    resp = requests.post(url, headers=_diagnostics_headers(), data={"message": message} if paused else None, timeout=15)
    resp.raise_for_status()
    return True


BACKUP_MIN_WEEKLY = 2   # 2026-12-11 (block 232, Michele): under disk pressure keep at least the last 2 VERIFIED weekly tarballs


def backups_beyond_minimum(directory=None) -> list:
    """Tier 2: backup files that can go when the disk is full: tarballs (oldest first), then old daily copies (read only, selection only).
    Normal days keep backup_v2.sh's own 30/28 days. Kept always: the last BACKUP_MIN_WEEKLY weekly tarballs that carry a ".ok"
    marker (written by backup_v2.sh after gzip -t + tar listing), every tarball or daily copy newer than the older of them, and the
    newest daily copy. Nothing is selected until BACKUP_MIN_WEEKLY verified weekly tarballs exist. Exact name patterns only."""
    import re
    d = Path(directory or health_kpi.backup_dir())
    if not d.is_dir():
        return []
    rx_w = re.compile(r"^jobs_(\d{4}-\d{2}-\d{2})_weekly\.tar\.gz$")
    rx_t = re.compile(r"^jobs_(\d{4}-\d{2}-\d{2})_\d{4}\.tar\.gz$")      # manual tarballs (jobs_2026-11-23_0300.tar.gz)
    rx_s = re.compile(r"^snap_(\d{4}-\d{2}-\d{2})$")
    weekly = sorted((rx_w.match(f.name).group(1), f) for f in d.iterdir() if f.is_file() and rx_w.match(f.name))
    verified = [(dt, f) for dt, f in weekly if Path(str(f) + ".ok").is_file()]
    if len(verified) < BACKUP_MIN_WEEKLY:
        return []
    keep = {f for _, f in verified[-BACKUP_MIN_WEEKLY:]}
    cutoff = verified[-BACKUP_MIN_WEEKLY][0]
    tars = [(dt, f) for dt, f in weekly if f not in keep and dt < cutoff]
    tars += [(rx_t.match(f.name).group(1), f) for f in d.iterdir() if f.is_file() and rx_t.match(f.name) and rx_t.match(f.name).group(1) < cutoff]
    snaps = sorted((rx_s.match(x.name).group(1), x) for x in d.iterdir() if x.is_dir() and rx_s.match(x.name))
    newest_snap = snaps[-1][1] if snaps else None
    old_snaps = [(dt, x) for dt, x in snaps if dt < cutoff and x != newest_snap]
    return [f for _, f in sorted(tars)] + [x for _, x in old_snaps]


def _remove_backup(p: Path) -> float:
    """Removes one selected backup item (and its .ok marker). Returns MB freed (a daily copy shares files by hard links: less)."""
    before = shutil.disk_usage(p.parent).free
    if p.is_dir():
        shutil.rmtree(p)
    else:
        p.unlink()
        Path(str(p) + ".ok").unlink(missing_ok=True)
    return max(0.0, (shutil.disk_usage(p.parent).free - before) / (1024**2))


def disk_pressure(pct_fn=None) -> dict:
    """One pass of the routine. Never raises: a failed step is recorded in the result and the next step still runs.
    Under 80% the pause is lifted when its message starts with DISK_PAUSE_MARK (only this routine writes it; review of block 231:
    no flag in maintenance_last_run.json, which could be lost on a full disk and leave the pause on forever)."""
    import retention_policy as rp
    _raw = pct_fn or _disk_pct
    last = {"p": None}
    def pct_fn():
        try:
            last["p"] = _raw()
        except Exception as e:
            out["errors"].append(f"disk usage: {e}")
            if last["p"] is None:
                raise
        return last["p"]
    out = {"start_pct": None, "end_pct": None, "steps": [], "paused": False, "resumed": False, "errors": []}
    try:
        p = pct_fn()
    except Exception:
        return out
    out["start_pct"] = round(p, 1)
    if p >= rp.HIGH_PCT:
        try:
            r = clean_test_scratch(include_open=p >= DISK_RED_PCT)   # block 236: at >= 90% also the media of OPEN test runs (Michele)
            out["steps"].append({"tier": 1, "what": "file di test" + (" (anche prove aperte)" if p >= DISK_RED_PCT else " (prove chiuse, file vecchi senza scheda)"),
                                 "items": r.get("items_removed", 0), "mb": r.get("reclaimed_mb", 0)})
        except Exception as e:
            out["errors"].append(f"tier 1: {e}")
        p = pct_fn()
        if p > rp.LOW_PCT:   # tier 2: backups beyond the minimum, one at a time until 65%
            n2, mb2 = 0, 0.0
            try:
                for item in backups_beyond_minimum():
                    if p <= rp.LOW_PCT:
                        break
                    mb2 += _remove_backup(item)
                    n2 += 1
                    log.warning(f"[Maintenance] disk routine tier 2 removed backup {item.name}")
                    p = pct_fn()
            except Exception as e:
                out["errors"].append(f"tier 2: {e}")
            out["steps"].append({"tier": 2, "what": "backup oltre il minimo", "items": n2, "mb": round(mb2, 1)})
            p = pct_fn()
        if p > rp.LOW_PCT:
            try:
                r = _server_cleanup()
                out["steps"].append({"tier": 3, "what": "file intermedi dei job finiti", "items": r["items"], "mb": r["mb"]})
                out["steps"].append({"tier": 4, "what": "job interi inattivi (retention_policy)", "jobs": r["jobs"]})
            except Exception as e:
                out["errors"].append(f"tier 3-4: {e}")
            p = pct_fn()
    out["end_pct"] = round(p, 1)
    try:
        if p >= DISK_RED_PCT or p < rp.HIGH_PCT:
            st = _pause_state()
            if p >= DISK_RED_PCT and not st.get("paused"):
                out["paused"] = _set_pause(True, f"{DISK_PAUSE_MARK} disco al {p:.0f}%: nuovi video in pausa finche' non scende sotto il {rp.HIGH_PCT:g}%")
            elif p < rp.HIGH_PCT and st.get("paused") and str(st.get("message") or "").startswith(DISK_PAUSE_MARK):
                out["resumed"] = _set_pause(False)
    except Exception as e:
        out["errors"].append(f"pause: {e}")
    return out


def _high_pct() -> float:
    import retention_policy as rp
    return rp.HIGH_PCT


def disk_pressure_message(r: dict):
    """Text of the one notification for a pass that did something (None when nothing happened)."""
    did = [s for s in r.get("steps", []) if s.get("items") or s.get("mb") or s.get("jobs")]
    if not (did or r.get("paused") or r.get("resumed") or (r.get("errors") and (r.get("end_pct") or 0) >= _high_pct())):   # errors under 80%: no mail every 30 min (a server down has its own alert)
        return None
    parts = [f"Disco da {r.get('start_pct')}% a {r.get('end_pct')}%."]
    for s in did:
        parts.append(f"Livello {s['tier']} ({s['what']}): " + (f"{s['jobs']} job rimossi" if "jobs" in s else f"{s['items']} elementi, {s['mb']} MB"))
    if r.get("paused"):
        parts.append("Nuovi video IN PAUSA (disco sopra il 90%).")
    if r.get("resumed"):
        parts.append("Pausa per disco tolta (disco sotto l'80%).")
    if r.get("errors"):
        parts.append("Errori: " + "; ".join(r["errors"]))
    return " ".join(parts)


def check_backup_health() -> dict:
    """2026-11-23: is the nightly backup there, recent, and not eating the disk? (On 2026-11-23 the backups were 141 of the 162 GB in use.)"""
    info = health_kpi.backup_info()
    total = shutil.disk_usage(BASE_DIR).total
    base = {"name": "backup_health", "title": "Backups"}
    if not info["dir_exists"] or info["count"] == 0:
        return {**base, "status": "red", "summary": "No backup found — the nightly backup may not be running.", "detail": "no backup", "it": "nessun backup trovato"}
    gb = round(info["tar_bytes"] / (1024**3))
    detail = f"{info['count']} backups, newest {info['newest_age_h']:g} h old, tarballs {gb} GB"
    it = f"{info['count']} copie - l'ultima di {info['newest_age_h']:g} ore fa - {gb} GB"
    if info["newest_age_h"] > BACKUP_STALE_HOURS:
        return {**base, "status": "red", "summary": f"The newest backup is {info['newest_age_h']:g} hours old — the nightly backup stopped.", "detail": detail, "it": it}
    if info["tar_bytes"] / total > BACKUP_SHARE_WARN:
        return {**base, "status": "warn", "summary": f"Backups use {round(info['tar_bytes'] / total * 100)}% of the disk — shorten the retention or make them incremental.", "detail": detail, "it": it}
    return {**base, "status": "ok", "summary": "Backups are recent.", "detail": detail, "it": it}


def check_credits() -> dict:
    try:
        credits = credit_monitor.get_all_credits()
        any_low = credits.get("any_low", False)
        fal_bal  = credits.get("fal", {}).get("balance")
        el_chars = credits.get("elevenlabs", {}).get("remaining_chars")
        parts = []
        if fal_bal is not None:
            parts.append(f"fal.ai: €{fal_bal:.2f} remaining")
        if el_chars is not None:
            parts.append(f"ElevenLabs: {el_chars:,} characters remaining")
        lu = credits.get("luma", {})
        if lu.get("credits") is not None:
            parts.append(f"Luma: {lu['credits']:,} crediti (circa ${lu['usd']:.0f})")
        elif lu.get("error") and not lu.get("ok", True):
            parts.append(f"Luma: {lu['error']}")
        anth = credits.get("anthropic", {})
        if anth:
            parts.append("Claude API: OK" if anth.get("ok") else "Claude API: FAILING")
        detail = ", ".join(parts) if parts else "balances unavailable"
        status = "red" if any_low else "ok"
        summary = ("One or more API credit balances are running low — top up soon to avoid interruptions."
                   if any_low else f"Credit balances look healthy ({detail}).")
        return {"name": "credits", "title": "API Credits", "status": status,
                "summary": summary, "detail": detail}
    except Exception as e:
        return {"name": "credits", "title": "API Credits", "status": "warn",
                "summary": "Couldn't check credit balances this time.", "detail": f"check failed: {e}"}


def check_service() -> dict:
    """Deployment runs via a `screen` session + uvicorn (see start.sh), not a
    systemd unit — so the real check is hitting the server's own /health
    endpoint, the same check start.sh itself uses to confirm a successful launch."""
    try:
        resp = requests.get(f"{API_BASE}/health", timeout=5)
        ok = resp.status_code == 200 and "ok" in resp.text
        status = "ok" if ok else "red"
        summary = "Server is online and responding normally." if ok \
                  else f"Server responded unexpectedly (HTTP {resp.status_code}) — may need attention."
        return {"name": "service_status", "title": "Server Status", "status": status,
                "summary": summary, "detail": f"HTTP {resp.status_code}: {resp.text[:80]}"}
    except Exception as e:
        return {"name": "service_status", "title": "Server Status", "status": "red",
                "summary": "Server is not responding — it may be down.", "detail": f"unreachable: {e}"}


STUCK_STATUSES = ("running", "preparing")  # queued waits for a free slot, so it is not "stuck"


def _job_last_activity(job_dir: Path) -> float:
    """Newest write time (epoch) of job_meta.json or any file in the job folder."""
    newest = 0.0
    for root, _dirs, files in os.walk(job_dir):
        for f in files:
            try:
                newest = max(newest, os.path.getmtime(os.path.join(root, f)))
            except OSError:
                pass
    return newest


def find_stuck_jobs(jobs_dir: Path, now: float, minutes: int = STUCK_JOB_MINUTES) -> list:
    """Jobs in a running status whose folder has not been written for `minutes`.
    Reads job_meta.json (the file _save_job really writes). Never changes anything."""
    stuck = []
    if not jobs_dir.exists():
        return stuck
    for job_dir in jobs_dir.iterdir():
        if not job_dir.is_dir() or job_dir.name.startswith("_"):
            continue
        meta_file = job_dir / "job_meta.json"
        if not meta_file.exists():
            continue
        try:
            meta = json.loads(meta_file.read_text())
        except Exception:
            continue
        if meta.get("status") not in STUCK_STATUSES:
            continue
        last = _job_last_activity(job_dir)
        if last and now - last > minutes * 60:
            stuck.append((job_dir.name, int((now - last) / 60)))
    return stuck


def check_stuck_jobs() -> dict:
    if not JOBS_DIR.exists():
        return {"name": "stuck_jobs", "title": "Stuck Jobs", "status": "ok",
                "summary": "No jobs directory found.", "detail": "no jobs directory"}
    stuck = find_stuck_jobs(JOBS_DIR, datetime.now().timestamp())
    if stuck:
        summary = f"{len(stuck)} job(s) appear stuck and may need attention."
    else:
        summary = "No stuck jobs - everything is processing normally."
    return {"name": "stuck_jobs", "title": "Stuck Jobs", "status": "red" if stuck else "ok",
            "summary": summary,
            "detail": ", ".join(f"{n[:8]} ({m} min)" for n, m in stuck[:8]) if stuck else "none"}


def check_test_scratch() -> dict:
    """Size of the test scratch folders (production + test instance) and, since block 236, the OPEN test runs older than
    test_runs.OPEN_REMIND_DAYS: they are never removed automatically, so they come back as a reminder (warn = one alert a day)."""
    import test_runs
    dirs = [d for d in TEST_SCRATCH_DIRS if d.exists()]
    if not dirs:
        return {"name": "test_scratch_size", "title": "Test Files", "status": "ok",
                "summary": "No test files directory found.", "detail": "directory does not exist"}
    mb = round(sum(_tree_bytes(d) for d in dirs) / (1024**2), 1)
    old = test_runs.clean(dirs, dry=True)["open_old"]
    status = "warn" if (mb >= TEST_SCRATCH_WARN_MB or old) else "ok"   # size alone: warn on the panel, no mail (as before); old open runs: daily mail
    if old:
        summary = f"{len(old)} test run(s) still open after {test_runs.OPEN_REMIND_DAYS} days ({mb} MB of test files)."
    elif status == "warn":
        summary = f"Test files taking up more space than usual ({mb} MB) — may need manual cleanup."
    else:
        summary = f"Test files are at a normal size ({mb} MB)."
    it = (f"{len(old)} prove ancora aperte dopo {test_runs.OPEN_REMIND_DAYS} giorni: "
          + ", ".join(f"{o['run']} (blocco {o['block'] or '?'}, {o['days']} gg)" for o in old[:8]) + " - da chiudere") if old else f"{mb} MB di file di test"
    return {"name": "test_scratch_size", "title": "Test Files", "status": status, "remind": bool(old),
            "summary": summary, "it": it,
            "detail": f"{mb} MB" + ("; open runs: " + ", ".join(f"{o['run']} (block {o['block'] or '?'}, {o['days']} d)" for o in old[:8]) if old else "")}


def _diagnostics_headers() -> dict:
    key = os.getenv("UI_ACCESS_KEY", "").strip()
    return {"X-Access-Key": key} if key else {}


def check_cleanup_ran() -> dict:
    """Triggers the server's REAL auto-cleanup (retention_policy: disk-pressure based) by calling its own
    /diagnostics endpoint over HTTP — that's the only place the deletion
    logic actually lives, so this reuses it rather than re-implementing
    deletion in a second place. Re-scans the filesystem afterward to
    confirm nothing past the retention window is still sitting there.
    Also captures job counts from that same call (job_stats) — informational
    only, refreshed at this check's own cadence since it shares the endpoint.
    """
    try:
        resp = requests.get(f"{API_BASE}/diagnostics", headers=_diagnostics_headers(), timeout=15)
        resp.raise_for_status()
        diag = resp.json()
        cleaned_by_diagnostics = diag.get("cleaned_jobs", 0)
        job_stats = {
            "total":   diag.get("jobs_total"),
            "done":    diag.get("jobs_done"),
            "failed":  diag.get("jobs_failed"),
            "running": diag.get("jobs_running"),
        }
    except Exception as e:
        return {"name": "cleanup_verification", "title": "Old Job Cleanup", "status": "warn",
                "summary": "Couldn't run the cleanup check this time.",
                "detail": f"could not reach /diagnostics: {e}"}

    if not JOBS_DIR.exists():
        return {"name": "cleanup_verification", "title": "Old Job Cleanup", "status": "ok",
                "summary": "No jobs directory found.", "detail": "no jobs directory", "job_stats": job_stats}

    # 2026-11-02: same rule as the cleanup itself (retention_policy): jobs are only "overdue" when the disk is at or above the high-water
    # mark AND the policy still lists candidates after the cleanup ran. A disk below the mark is not a problem however old the jobs are.
    import retention_policy
    try:
        total, used = retention_policy.disk_usage(JOBS_DIR)
        pct = round(used / total * 100, 1) if total else 0
        stale = retention_policy.select_for_eviction(JOBS_DIR)
    except Exception as e:
        return {"name": "cleanup_verification", "title": "Old Job Cleanup", "status": "warn",
                "summary": "Couldn't evaluate the retention policy.", "detail": str(e), "job_stats": job_stats}

    if stale:
        summary = f"Disk at {pct}% and {len(stale)} old job(s) should have been cleaned up but weren't — worth a look."
        detail = (f"disk {pct}% (high-water mark {retention_policy.HIGH_PCT:g}%), {len(stale)} job(s) still deletable after triggering cleanup "
                  f"(diagnostics reported {cleaned_by_diagnostics} cleaned this run): "
                  f"{', '.join(stale[:5])}{'...' if len(stale) > 5 else ''}")
        return {"name": "cleanup_verification", "title": "Old Job Cleanup", "status": "red",
                "summary": summary, "detail": detail, "job_stats": job_stats}

    if not cleaned_by_diagnostics:
        return {"name": "cleanup_verification", "title": "Old Job Cleanup", "status": "ok",
                "summary": f"Disk at {pct}%: no cleanup needed (jobs are kept until {retention_policy.HIGH_PCT:g}%).",
                "detail": f"disk {pct}%", "job_stats": job_stats}

    summary = (f"Cleaned up {cleaned_by_diagnostics} old job(s) automatically." if cleaned_by_diagnostics
               else "All old jobs are cleaned up — nothing needed removal.")
    return {"name": "cleanup_verification", "title": "Old Job Cleanup", "status": "ok",
            "summary": summary,
            "detail": f"{cleaned_by_diagnostics} job(s) removed this run" if cleaned_by_diagnostics else "clean",
            "job_stats": job_stats}


def _tail_lines(path: Path, n: int) -> list:
    """Efficiently reads roughly the last n lines of a (potentially large)
    log file, without loading the whole thing into memory."""
    try:
        with open(path, 'rb') as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            block = 8192
            data = b''
            while size > 0 and data.count(b'\n') <= n:
                step = min(block, size)
                size -= step
                f.seek(size)
                data = f.read(step) + data
        return data.decode(errors='ignore').splitlines()[-n:]
    except Exception:
        return []


def check_fallback_rate() -> dict:
    if not LOG_FILE.exists():
        return {"name": "fallback_rate", "title": "Video Generation Reliability", "status": "warn",
                "summary": "Couldn't check video generation logs this time.",
                "detail": "log file not found — check LOG_FILE path"}
    lines = _tail_lines(LOG_FILE, FALLBACK_LOG_TAIL_LINES)
    count = sum(1 for l in lines
                if "falling back to Veo" in l or "Luma failed" in l or "Veo Standard failed" in l)
    status = "red" if count >= FALLBACK_RATE_RED else "ok"
    summary = (f"{count} videos recently fell back to a backup model — possible issue with fal.ai or Luma."
               if status == "red" else "Video generation is running smoothly, no unusual fallbacks.")
    return {"name": "fallback_rate", "title": "Video Generation Reliability", "status": status,
            "summary": summary, "detail": f"{count} fallback event(s) in last {len(lines)} log lines scanned"}


# ── Housekeeping ─────────────────────────────────────────────────────────────

def clean_test_scratch(include_open: bool = False) -> dict:
    """2026-12-11 (block 236, Michele option A): cleanup by EVENTS (test_runs.clean): closed runs whose results are archived are removed;
    open runs never (only their media when include_open, i.e. disk >= 90%); material without a card: media older than
    test_runs.LOOSE_MAX_AGE_DAYS (was: everything older than 3 days). Data files are never removed automatically."""
    import test_runs
    try:   # review of block 236: the legacy data files are copied into the store automatically (idempotent, copies only what is missing)
        if TEST_SCRATCH_DIR.exists():
            test_runs.migrate(TEST_SCRATCH_DIR)
    except Exception as e:
        log.error(f"[Maintenance] test data migrate: {e}")
    r = test_runs.clean([d for d in TEST_SCRATCH_DIRS if d.exists()], include_open=include_open)
    for e in r["errors"]:
        log.error(f"[Maintenance] test cleanup: {e}")
    if r["removed"]:
        log.info(f"[Maintenance] test cleanup removed {r['items_removed']} item(s), {r['reclaimed_mb']} MB: {r['removed'][:20]}")
    return {"reclaimed_mb": r["reclaimed_mb"], "items_removed": r["items_removed"], "removed": r["removed"][:50], "errors": r["errors"]}


# ── Email ────────────────────────────────────────────────────────────────────

def send_maintenance_alert(subject: str, body_html: str, attachments=None) -> bool:   # attachments: [(file name, bytes)] (2026-11-23, backup_mail.py)
    recipients = load_alert_emails()
    if not recipients or not all([EMAIL_FROM, EMAIL_PASSWORD]):
        log.warning("[Maintenance] Alert email skipped — no recipients or SMTP creds not configured.")
        return False
    try:
        msg = MIMEMultipart("mixed" if attachments else "alternative")
        msg["Subject"] = subject
        msg["From"] = EMAIL_FROM
        msg["To"] = ", ".join(recipients)
        msg.attach(MIMEText(body_html, "html"))
        for _name, _data in (attachments or []):
            _part = MIMEBase("application", "octet-stream")
            _part.set_payload(_data)
            encoders.encode_base64(_part)
            _part.add_header("Content-Disposition", "attachment", filename=_name)
            msg.attach(_part)
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(EMAIL_FROM, EMAIL_PASSWORD)
            server.sendmail(EMAIL_FROM, recipients, msg.as_string())
        log.info(f"[Maintenance] Alert email sent to {recipients}")
        return True
    except Exception as e:
        log.error(f"[Maintenance] Failed to send alert email: {e}")
        return False


def send_ntfy_push(subject: str, message: str, priority: str = "default", tags: list = None) -> bool:
    topics = load_ntfy_topics()
    if not topics:
        log.warning("[Maintenance] Push skipped - no ntfy topics configured.")
        return False
    sent_any = False
    for topic in topics:
        try:
            resp = requests.post(
                f"{NTFY_SERVER}/{topic}",
                data=message.encode("utf-8"),
                headers={"Title": subject, "Priority": priority,
                         **({"Tags": ",".join(tags)} if tags else {})},
                timeout=10,
            )
            if resp.status_code == 200:
                sent_any = True
            else:
                log.warning(f"[Maintenance] ntfy push to '{topic}' returned HTTP {resp.status_code}")
        except Exception as e:
            log.warning(f"[Maintenance] ntfy push to '{topic}' failed (non-fatal): {e}")
    return sent_any


def send_notification(subject: str, body_html: str, push_message: str = None,
                       priority: str = "default", tags: list = None,
                       job_id: str = None, level: str = "action", kind: str = None) -> dict:
    try:   # 2026-11-20: every alert is also kept for the operator dashboard (operator_inbox.py), whatever happens to the mail or the push
        import operator_inbox
        operator_inbox.add(subject, push_message or body_html, job_id=job_id, level=level, kind=kind)
    except Exception as e:
        log.warning(f"[Maintenance] could not record the alert on the dashboard (non-fatal): {e}")
    email_sent = send_maintenance_alert(subject, body_html)
    push_sent = send_ntfy_push(subject, push_message or subject, priority=priority, tags=tags)
    return {"email": email_sent, "push": push_sent}


def _alert_is_on_cooldown(last_run: dict) -> bool:
    last_alert = last_run.get("_last_alert_sent")
    if not last_alert:
        return False
    try:
        return datetime.now() - datetime.fromisoformat(last_alert) < timedelta(minutes=ALERT_COOLDOWN_MINUTES)
    except Exception:
        return False


def _warn_alert_on_cooldown(last_run: dict, name: str, hours: float = None) -> bool:
    ts = last_run.get("_warn_alert_" + name)
    try:
        return bool(ts) and datetime.now() - datetime.fromisoformat(ts) < timedelta(hours=WARN_ALERT_COOLDOWN_HOURS if hours is None else hours)
    except Exception:
        return False


def check_learning_cycle() -> dict:
    """2026-11-25: runs the automatic learning loop (learning_cycle.py). Informational: it never goes red; a crash shows as a warn on the panel (no alert).
    The only notifications it sends are the two it decides itself (a rule fully proven and applied, a rule switched off by the revert check)."""
    base = {"name": "learning_cycle", "title": "Learning loop"}
    try:
        import learning_cycle
        r = learning_cycle.run()
    except Exception as e:
        return {**base, "status": "warn", "summary": "The learning cycle could not run.", "detail": str(e), "it": f"ciclo di apprendimento non eseguito: {e}"}
    if not r.get("ok"):
        return {**base, "status": "warn", "summary": "The learning cycle failed.", "detail": str(r.get("error")), "it": f"ciclo di apprendimento in errore: {r.get('error')}"}
    it = (f"{r['rules_holding']} regole che reggono - {r['scenes_firing']} scene in ombra - applicazione " + (f"ACCESA fino al {r['apply_until']}" if r["apply_on"] else "spenta"))
    return {**base, "status": "ok", "summary": "Learning loop ran.", "detail": it, "it": it}


# ── Registry — check name -> function ───────────────────────────────────────
CHECK_FUNCTIONS = {
    "service_status":       check_service,
    "disk_usage":           check_disk,
    "backup_health":        check_backup_health,
    "stuck_jobs":           check_stuck_jobs,
    "credits":              check_credits,
    "fallback_rate":        check_fallback_rate,
    "test_scratch_size":    check_test_scratch,
    "cleanup_verification": check_cleanup_ran,
    "learning_cycle":       check_learning_cycle,
}


# ── Main entry point ─────────────────────────────────────────────────────────

def run_due_checks() -> dict:
    """Call this frequently (every 5 min via cron — see module docstring).
    Each individual check only actually executes once its own interval has
    elapsed. Always writes a FULL, merged status snapshot — checks that
    weren't due this tick keep their last known result — so the UI panel
    and any consumer of maintenance_status.json always sees a complete
    picture, not just whatever happened to run in this particular tick.
    """
    last_run = _load_last_run()

    prior_status = {}
    prior_job_stats = None
    if STATUS_FILE.exists():
        try:
            prior = json.loads(STATUS_FILE.read_text())
            prior_status = {c["name"]: c for c in prior.get("checks", [])}
            prior_job_stats = prior.get("job_stats")
        except Exception:
            pass

    results = dict(prior_status)
    ran_this_tick = []

    for name, fn in CHECK_FUNCTIONS.items():
        if _is_due(name, last_run):
            try:
                results[name] = fn()
            except Exception as e:
                results[name] = {"name": name, "title": name, "status": "warn",
                                  "summary": "This check failed to run.", "detail": f"check crashed: {e}"}
            last_run[name] = datetime.now().isoformat()
            ran_this_tick.append(name)

    disk_routine = None
    if "disk_usage" in ran_this_tick:   # 2026-12-11 (block 231): the disk threshold routine runs with the disk check (every 30 min)
        try:
            disk_routine = disk_pressure()
            _only_errors = not ([x for x in disk_routine["steps"] if x.get("items") or x.get("mb") or x.get("jobs")]
                                or disk_routine["paused"] or disk_routine["resumed"])
            _msg = disk_pressure_message(disk_routine)
            if _msg and _only_errors:   # review of block 231: the same error (server down) is notified at most once every DISK_ERR_ALERT_HOURS
                if _warn_alert_on_cooldown(last_run, "disk_routine_err", hours=DISK_ERR_ALERT_HOURS):
                    _msg = None
                else:
                    last_run["_warn_alert_disk_routine_err"] = datetime.now().isoformat()
        except Exception as e:
            disk_routine, _msg = {"errors": [f"routine crashed: {e}"]}, None
            log.error(f"[Maintenance] disk routine crashed: {e}")
        if _msg:
            log.warning(f"[Maintenance] disk routine: {_msg}")
            send_notification("Property Video Studio — Disco", f"<p>{_msg}</p>", push_message=_msg,
                              priority="high" if disk_routine.get("paused") or disk_routine.get("errors") else "default", tags=["floppy_disk"])

    cleanup_result = (prior_status.get("_cleanup_housekeeping")
                       or {"reclaimed_mb": 0, "items_removed": 0})
    if "test_scratch_size" in ran_this_tick:
        cleanup_result = clean_test_scratch()

    # job_stats travels alongside cleanup_verification's result (shares the
    # same /diagnostics call) but is informational, not a RAG-checked item —
    # pull it out into its own top-level report field.
    job_stats = prior_job_stats
    if "cleanup_verification" in results and "job_stats" in results["cleanup_verification"]:
        job_stats = results["cleanup_verification"].pop("job_stats")

    checks_list = [v for k, v in results.items() if not k.startswith("_")]
    any_red  = any(c.get("status") == "red"  for c in checks_list)
    any_warn = any(c.get("status") == "warn" for c in checks_list)

    if any_red:
        overall = {"status": "red",
                   "summary": "Action needed: " + ", ".join(c["title"] for c in checks_list if c.get("status") == "red")}
    elif any_warn:
        overall = {"status": "warn",
                   "summary": "Worth a look: " + ", ".join(c["title"] for c in checks_list if c.get("status") == "warn")}
    else:
        overall = {"status": "ok", "summary": "All systems normal."}

    report = {
        "timestamp": datetime.now().isoformat(),
        "checks_ran_this_tick": ran_this_tick,
        "overall": overall,
        "checks": checks_list,
        "job_stats": job_stats,
        "cleanup": cleanup_result,
        "disk_routine": disk_routine,
        "any_red": any_red,
    }
    STATUS_FILE.write_text(json.dumps(report, indent=2))

    if any_red and not _alert_is_on_cooldown(last_run):
        red_checks = [c for c in checks_list if c.get("status") == "red"]
        body = "<h3>Property Video Studio — Maintenance Alert</h3><ul>"
        for c in red_checks:
            body += f"<li><b>{c['title']}</b>: {c['summary']}</li>"
        body += "</ul>"
        push_text = "; ".join(f"{c['title']}: {c['summary']}" for c in red_checks)
        result = send_notification(
            "Property Video Studio — Maintenance Alert", body,
            push_message=push_text, priority="high", tags=["rotating_light"],
        )
        if result["email"] or result["push"]:
            last_run["_last_alert_sent"] = datetime.now().isoformat()

    for _name in WARN_ALERT_CHECKS:   # 2026-11-23: disk and backups also alert at "warn", once a day each (the red alert above fires only at red)
        _c = results.get(_name) or {}
        if _name == "test_scratch_size" and not _c.get("remind"):   # block 236: the daily mail only for test runs left open, not for size
            continue
        if _c.get("status") == "warn" and not _warn_alert_on_cooldown(last_run, _name):
            _t = _c.get("title", _name)
            send_notification(f"Property Video Studio — {_t}", f"<h3>{_t}</h3><p>{_c.get('summary', '')}</p><p>{_c.get('detail', '')}</p>",
                              push_message=f"{_t}: {_c.get('summary', '')}", priority="default", tags=["warning"], level="action")
            last_run["_warn_alert_" + _name] = datetime.now().isoformat()   # set even if mail/push failed: the dashboard inbox already has it, no repeat every 5 minutes

    _save_last_run(last_run)
    log.info(f"[Maintenance] Tick complete. ran={ran_this_tick} any_red={any_red}")
    return report


if __name__ == "__main__":
    run_due_checks()
