"""Rework caps, operator escalation and interrupted-rework marker.

2026-10-09 (task 4, stage 4). Pure functions on the job dict so they can be
tested without the server. api_server.py and job_recovery.py both use this
module; no limit or rule is re-implemented anywhere else.

Limits (env vars, read at call time, so a restart is enough to change them):
  PVS_REWORK_MAX_PER_SCENE  default 2  - times the same scene may be regenerated
  PVS_REWORK_MAX_ROUNDS     default 3  - rework rounds (batches) per job
  PVS_REWORK_MAX_COST_EUR   default 0  - 0 = off; total rework spend per job
A limit <= 0 switches that limit off.
"""
import os
from datetime import datetime


def _env_num(name, default, cast):
    try:
        return cast(os.environ.get(name, default))
    except (TypeError, ValueError):
        return cast(default)


def limits():
    return {
        "per_scene": _env_num("PVS_REWORK_MAX_PER_SCENE", 2, int),
        "rounds":    _env_num("PVS_REWORK_MAX_ROUNDS", 3, int),
        "cost_eur":  _env_num("PVS_REWORK_MAX_COST_EUR", 0, float),
    }


def spent_eur(job):
    total = 0.0
    for r in job.get("reworks") or []:
        if isinstance(r, dict):
            try:
                total += float(r.get("total_eur") or 0)
            except (TypeError, ValueError):
                pass
    return total


def evaluate(job, scene_ids):
    """Decides whether a rework of scene_ids may start. Never mutates job."""
    lim = limits()
    counts = job.get("rework_counts") or {}
    reasons, blocked = [], []
    if lim["per_scene"] > 0:
        blocked = [s for s in scene_ids if int(counts.get(s, 0)) >= lim["per_scene"]]
        if blocked:
            reasons.append(f"scene {', '.join(blocked)} gia' rifatte {lim['per_scene']} volte")
    if lim["rounds"] > 0 and int(job.get("rework_rounds", 0)) >= lim["rounds"]:
        reasons.append(f"gia' {lim['rounds']} cicli di rework su questo job")
    if lim["cost_eur"] > 0 and spent_eur(job) >= lim["cost_eur"]:
        reasons.append(f"spesa rework {spent_eur(job):.2f} EUR >= tetto {lim['cost_eur']:.2f} EUR")
    return {"allowed": not reasons, "reasons": reasons, "blocked_scene_ids": blocked}


def count(job, scene_ids):
    """Registers one rework round. Called when the rework actually starts."""
    counts = job.setdefault("rework_counts", {})
    for s in scene_ids:
        counts[s] = int(counts.get(s, 0)) + 1
    job["rework_rounds"] = int(job.get("rework_rounds", 0)) + 1


def give_back(job, scene_ids, round_too=True):
    """2026-11-16 (Michele): a rework that did not produce a clip (scene failed) or crashed is NOT an attempt: the count taken by count()
    is given back for those scenes (and the round when nothing at all was redone). Same arithmetic as recovery_mark, ONE place."""
    counts = job.get("rework_counts") or {}
    for s in scene_ids or []:
        if int(counts.get(s, 0)) > 0:
            counts[s] = int(counts[s]) - 1
    if round_too and int(job.get("rework_rounds", 0)) > 0:
        job["rework_rounds"] = int(job["rework_rounds"]) - 1
    done = job.get("auto_reworked")
    if done:
        job["auto_reworked"] = [x for x in done if x not in set(scene_ids or [])]


def begin(job, scene_ids, kind):
    job["rework_in_progress"] = {
        "scene_ids": list(scene_ids), "kind": kind,
        "started_at": datetime.utcnow().isoformat(),
    }


def end(job):
    """Clears the in-progress marker. True if there was one (caller saves)."""
    if not job:
        return False
    return job.pop("rework_in_progress", None) is not None


def flag(job, reason, kind):
    """Sets needs_operator. True only the FIRST time (caller notifies once)."""
    if job.get("needs_operator"):
        return False
    job["needs_operator"] = {"reason": reason, "kind": kind,
                             "since": datetime.utcnow().isoformat()}
    return True


def reset_budget(job, note=""):
    """Operator decision: start over with a fresh budget and clear the flag."""
    job.setdefault("rework_budget_resets", []).append({
        "at": datetime.utcnow().isoformat(), "note": note,
        "counts_before": dict(job.get("rework_counts") or {}),
        "rounds_before": int(job.get("rework_rounds", 0)),
    })
    job["rework_counts"] = {}
    job["rework_rounds"] = 0
    job.pop("needs_operator", None)
    job.pop("rework_failed_scenes", None)


def recovery_mark(job):
    """For startup recovery. If a rework was interrupted, converts the marker
    into rework_incomplete + needs_operator, gives the interrupted round back
    (it did not complete, it must not eat the budget) and returns the scene
    ids; otherwise returns None."""
    m = job.pop("rework_in_progress", None)
    if not m:
        return None
    ids = list(m.get("scene_ids") or [])
    job["rework_incomplete"] = m
    counts = job.get("rework_counts") or {}
    for s in ids:
        if int(counts.get(s, 0)) > 0:
            counts[s] = int(counts[s]) - 1
    if int(job.get("rework_rounds", 0)) > 0:
        job["rework_rounds"] = int(job["rework_rounds"]) - 1
    flag(job, f"Rework interrotto dal riavvio (scene: {', '.join(ids) or '?'}). "
              "Il video mostrato e' la versione precedente.", "rework_interrupted")
    return ids


# 2026-12-17 (PREV-4, register 278): the REASON of every rework, kept in the job (rework_log), so the next statistics of the causes are
# complete. Codes follow the causes of 2026-12-04 (A-G) plus specks and quality. The ONE list for server and page (ui.html reads it).
REWORK_REASONS = {
    "struttura_inventata":    "Porte, finestre o muri inventati ai bordi",
    "dettagli_cambiati":      "Arredi o oggetti inventati o cambiati",
    "inquadratura_sbagliata": "La camera si sposta troppo / inquadratura finale sbagliata",
    "posto_diverso":          "Scena rotta o posto diverso",
    "persona":                "Persona o figura",
    "deformazione":           "Deformazioni o sbavature",
    "scritte":                "Insegne o scritte deformate",
    "neve_puntini":           "Neve o puntini",
    "qualita":                "Qualità bassa o sfocata",
    "altro":                  "Altro",
}
REWORK_TRIGGERS = ("manual", "qc_review", "auto_qc", "alt_photo", "audio")
REWORK_LOG_MAX = 300


def _qc_snapshot(qc_results, idx):
    """The clip's latest QC verdict for scene index idx, reduced to what a cause statistic needs (None when there is none)."""
    last = None
    for q in qc_results or []:
        if isinstance(q, dict) and q.get("scene") == idx and q.get("type", "video") == "video":
            last = q
    if not last:
        return None
    return {"verdict": last.get("verdict"), "severity": last.get("severity"),
            "structural_hallucinations": last.get("structural_hallucinations"), "people_detected": last.get("people_detected"),
            "space_matches": last.get("space_matches"), "issues": [str(x)[:160] for x in (last.get("issues") or [])[:3]]}


def log_reasons(job, scene_ids, trigger, reasons=None, now=None, qc_scene_ids=None):
    """Appends one rework_log line per scene BEFORE the rework runs (so the verdict that caused it is kept: the rework's own QC
    overwrites qc_results). reasons = {scene_id: code or {"code", "note"}} from the operator; a QC trigger without one = "qc".
    Unknown codes are kept as "altro" with the code in the note. qc_scene_ids = the scene order qc_results refer to when the list was just
    reordered (review of PREV-4: qc_results keep the OLD positions); default the current order. Never raises; returns the lines added."""
    try:
        if not isinstance(job, dict) or not scene_ids:
            return []
        trigger = trigger if trigger in REWORK_TRIGGERS else "manual"
        reasons = reasons if isinstance(reasons, dict) else {}
        ids = [str((c or {}).get("scene_id") or "") for c in (job.get("scenes_config") or [])]
        qc_ids = [str(x or "") for x in qc_scene_ids] if isinstance(qc_scene_ids, list) else ids
        added = []
        for sid in scene_ids:
            r = reasons.get(sid)
            code, note = (r.get("code"), r.get("note")) if isinstance(r, dict) else (r, None)
            code = str(code or "").strip()
            if code and code not in REWORK_REASONS:
                note, code = (f"{code} {note or ''}".strip(), "altro")
            if not code:
                code = "qc" if trigger in ("qc_review", "auto_qc", "alt_photo") else "non_indicato"
            idx = ids.index(sid) if sid in ids else None
            qidx = qc_ids.index(sid) if sid in qc_ids else None
            added.append({"at": (now or datetime.utcnow()).isoformat(), "scene_id": sid,
                          "scene": (idx + 1) if idx is not None else None, "trigger": trigger, "reason": code,
                          "note": (str(note)[:200] if note else None),
                          "qc": _qc_snapshot(job.get("qc_results"), qidx) if qidx is not None else None})
        log = job.setdefault("rework_log", [])
        log.extend(added)
        del log[:-REWORK_LOG_MAX]
        return added
    except Exception:
        return []
