"""Automatic start of partner drafts (2026-11-06). Pure decision logic only: it never starts anything itself.
A draft (source relinx, status draft) is started by the system when ALL of these hold:
  1. the draft passes draft_check (the ONE draft criterion also used by the pilot tests): no FAIL;
  2. fewer than MAX_ACTIVE jobs are generating;
  3. money spent in the last 24 h + the estimate for this video stays under the daily cap;
  4. (2026-12-10, Michele: "segnaliamo doppione e chiediamo ad operatore conferma prima di partire") it is NOT flagged as a possible duplicate
     of an earlier partner request (possible_duplicate_of, set at creation by partner_duplicates): such a draft is held ("held") and only the
     operator starts it (the same "Genera Video" path). Relinx sees nothing new: a draft shows as in_review, as while waiting for the cap.
Anything else: refused (operator told once, job stays draft) or waiting (re-evaluated later). Switch PVS_AUTO_START, default off."""
import os
from datetime import datetime, timedelta

EST_VIDEO_EUR = 8.7          # measured average per video at 1080p (video 6.62 + Claude + infrastructure): ONLY when a job has no estimate of its own (block 159)
DEFAULT_CAP_EUR = 30.0
DEFAULT_MAX_ACTIVE = 2
DRAFT_STALL_MINUTES = 60     # 2026-12-13 (block 248, Michele: "1 ora"): a partner draft not started after this long is told to the operator once


def enabled():
    return os.getenv("PVS_AUTO_START", "0").strip().lower() in ("1", "true", "yes", "on")


def _num(name, default):
    try:
        return float(os.getenv(name, "").strip())
    except ValueError:
        return default


def cap_eur():
    return _num("PVS_AUTO_START_CAP_EUR", DEFAULT_CAP_EUR)


def max_active():
    return int(_num("PVS_AUTO_START_MAX_ACTIVE", DEFAULT_MAX_ACTIVE))


def not_before():
    """Optional PVS_AUTO_START_NOT_BEFORE (ISO time): drafts created BEFORE it are never auto-started (drafts left over from earlier tests)."""
    return os.getenv("PVS_AUTO_START_NOT_BEFORE", "").strip()


def job_cost_eur(job):
    c = job.get("cost_actual")
    if isinstance(c, dict) and isinstance(c.get("grand_total_eur"), (int, float)):
        return float(c["grand_total_eur"])
    return None


def _without_server_share(c):
    """grand_total_eur of a formatted cost minus its server share (rent, paid anyway: with few videos a month it would be most of the
    total and block the cap); None when the cost carries no number. Old costs without infra_eur count whole."""
    if isinstance(c, dict) and isinstance(c.get("grand_total_eur"), (int, float)):
        infra = c.get("infra_eur") if isinstance(c.get("infra_eur"), (int, float)) else 0.0
        return max(0.0, float(c["grand_total_eur"]) - float(infra))
    return None


def job_estimate_eur(job, default=EST_VIDEO_EUR):
    """2026-12-03 (block 159): the money the job will SPEND by its OWN estimate (its resolution), server share left out; the fixed average only when missing."""
    v = _without_server_share(job.get("cost_estimate"))
    return v if v is not None and v > 0 else default


def spent_cost_eur(job):
    """2026-12-03 (block 159): the money the job really SPENT (real cost, server share left out); None when not known yet."""
    return _without_server_share(job.get("cost_actual"))


def spent_24h(jobs, now, est=EST_VIDEO_EUR):
    """Money committed in the last 24 h (server share left out, block 159): the real cost where known, the estimate for generating jobs without one. Drafts, failed and
    interrupted jobs count only what they really cost."""
    cutoff = now - timedelta(hours=24)
    total = 0.0
    for j in jobs.values():
        try:
            created = datetime.fromisoformat(j.get("hold_released_at") or j.get("created_at") or "")   # block 266: a held job counts from its start
        except ValueError:
            continue
        if created < cutoff:
            continue
        if j.get("status") == "queued" and j.get("pronunciation_hold"):
            continue   # 2026-12-15 (block 266): waiting for the agency's pronunciation: nothing built, nothing committed yet
        real = spent_cost_eur(j)
        if real is not None:
            total += real
        elif j.get("status") in ("running", "queued") and (j.get("auto_start") or {}).get("state") == "started":
            total += job_estimate_eur(j, est)
        elif j.get("status") in ("running", "queued", "awaiting_approval", "done"):
            total += job_estimate_eur(j, est)
    return total


def active_count(jobs):
    """Jobs that are generating now. A partner job still 'queued' while its draft is being built is NOT generating."""
    n = 0
    for j in jobs.values():
        if j.get("status") == "running":
            n += 1
        elif j.get("status") == "queued" and (j.get("auto_start") or {}).get("state") == "started":
            n += 1
    return n


def decide(jobs, now, check, cap=None, max_act=None, est=EST_VIDEO_EUR):
    """jobs: {job_id: job dict}; check(job_id) -> [(level, id, message)] (draft_check results).
    Returns a list of {"job_id", "action": "start" | "refuse" | "wait" | "hold", "reason", "checks"?}, oldest draft first."""
    cap = cap_eur() if cap is None else cap
    max_act = max_active() if max_act is None else max_act
    spent = spent_24h(jobs, now, est)
    active = active_count(jobs)
    nb = not_before()
    cands = sorted(((jid, j) for jid, j in jobs.items()
                    if j.get("source") == "relinx" and j.get("status") == "draft"
                    and not (nb and (j.get("created_at") or "") < nb)
                    and (j.get("auto_start") or {}).get("state") not in ("refused", "started", "held")),
                   key=lambda kv: kv[1].get("created_at") or "")
    out = []
    for jid, j in cands:
        dups = j.get("possible_duplicate_of")
        if dups:     # 2026-12-10: a possible duplicate never starts by itself (about 7-8 USD lost on f3c15388): held for the operator
            ids = ", ".join(str((d or {}).get("job_id") or "")[:8] for d in dups if isinstance(d, dict)) or "?"
            out.append({"job_id": jid, "action": "hold", "reason": f"possible duplicate of {ids}: waits for the operator"})
            continue
        results = check(jid)
        fails = [f"{i}: {m}" for lvl, i, m in results if lvl == "FAIL"]
        if fails:
            out.append({"job_id": jid, "action": "refuse", "reason": "; ".join(fails)[:400]})
            continue
        if active >= max_act:
            out.append({"job_id": jid, "action": "wait", "reason": f"{active} jobs already generating (limit {max_act})"})
            continue
        mine = job_estimate_eur(j, est)
        if spent + mine > cap:
            out.append({"job_id": jid, "action": "wait", "reason": f"daily cap: {spent:.1f} EUR committed + {mine:.1f} > {cap:.0f} EUR"})
            continue
        out.append({"job_id": jid, "action": "start", "reason": "draft ok, within limits"})
        active += 1
        spent += mine
    return out


def _draft_since(job):
    """When the job last became a draft: the last "draft" entry of status_log, else created_at; None if unreadable."""
    for e in reversed(job.get("status_log") or []):
        if isinstance(e, dict) and e.get("s") == "draft":
            try:
                return datetime.fromisoformat(e.get("t") or "")
            except (ValueError, TypeError):
                break
    try:
        return datetime.fromisoformat(job.get("created_at") or "")
    except ValueError:
        return None


def stalled_drafts(jobs, now, minutes=DRAFT_STALL_MINUTES, on=None):
    """2026-12-13 (block 248): partner drafts (the same candidates as decide) still not started `minutes` after becoming a draft and
    not yet told to the operator: [(job_id, reason)], oldest first. Excluded: refused, held and daily-cap waits (already alerted
    once by their own path), drafts already alerted (draft_stall_alerted). on = auto start switch (None: read it). Pure: changes nothing.
    Why: 0db60b92 (a real Relinx request) waited about 30 h in draft with auto start off and no alert."""
    on = enabled() if on is None else on
    nb = not_before()
    out = []
    for jid, j in sorted(jobs.items(), key=lambda kv: str(kv[1].get("created_at") or "")):
        if j.get("source") != "relinx" or j.get("status") != "draft" or j.get("draft_stall_alerted"):
            continue
        if nb and str(j.get("created_at") or "") < nb:
            continue
        st = j.get("auto_start") or {}
        if st.get("state") in ("refused", "held", "started") or st.get("cap_alerted") or j.get("possible_duplicate_of"):
            continue      # possible duplicate: told at creation, also when auto start is off (no "held" state then)
        try:              # one unreadable record must not stop the check for the others
            since = _draft_since(j)
            if since is None or now - since < timedelta(minutes=minutes):
                continue
        except Exception:
            continue
        mins = int((now - since).total_seconds() // 60)
        if not on:
            reason = "automatic start is OFF (PVS_AUTO_START)"
        elif st.get("state") == "waiting":
            reason = f"waiting: {st.get('reason') or '?'}"
        else:
            reason = "not evaluated by the automatic start"
        out.append((jid, f"draft for {mins} min, {reason}"))
    return out
