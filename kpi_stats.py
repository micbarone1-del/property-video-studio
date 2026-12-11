"""kpi_stats.py - 2026-11-24 (KPI dashboard). PURE: jobs dict + health samples + a clock in, series and lists out (no server, no disk).
Windows: 24h = 24 hourly buckets, 7d = 28 buckets of 6 h, 30d = 30 daily buckets, the last one ending NOW.
Time of a job event: the logged status change (status_log.py) when it exists, otherwise the creation time of the job, marked approx=True
(jobs from before the deploy have no log; the counts, cost and rework are still right per day, the generation time is NOT estimated for them)."""
from datetime import datetime, timedelta

import status_log

WINDOWS = {"24h": (24, 3600), "7d": (28, 21600), "30d": (30, 86400)}
DEFAULT_N = 20


def _dt(iso):
    try:
        return datetime.fromisoformat(iso) if iso else None
    except (ValueError, TypeError):
        return None


def event_time(job, kind):
    """(datetime or None, approx). kind: done | failed."""
    if kind == "done":
        t = status_log.last_time(job, "done")
    else:
        t = status_log.first_time(job, "failed")
    if t:
        return _dt(t), False
    return _dt(job.get("created_at")), True


def gen_minutes(job):
    """Minutes from the first start (queued / preparing / running) to the first end (done / awaiting_approval); None when the log lacks either."""
    a = _dt(status_log.first_time(job, "queued", "preparing", "running"))
    b = _dt(status_log.first_time(job, "done", "awaiting_approval"))
    if not a or not b or b < a:
        return None
    return round((b - a).total_seconds() / 60.0, 1)


def cost_of(job):
    c = job.get("cost_actual")
    if isinstance(c, dict) and isinstance(c.get("grand_total_eur"), (int, float)):
        return float(c["grand_total_eur"])
    return None


def had_rework(job):
    return bool(job.get("auto_reworked")) or bool(job.get("reworks"))


def _buckets(now, window):
    n, step = WINDOWS[window]
    start = now - timedelta(seconds=n * step)
    return start, n, step


def _slot(t, start, n, step):
    if t is None or t < start:
        return None
    i = int((t - start).total_seconds() // step)
    return i if 0 <= i < n else (n - 1 if i == n else None)


def build(jobs, samples, now, window="24h"):
    """{"window", "now", "tiles": {key: {"label","unit","points":[{"t","v"}], "total","detail"}}}. v = None where a bucket has no data."""
    if window not in WINDOWS:
        window = "24h"
    start, n, step = _buckets(now, window)
    times = [(start + timedelta(seconds=i * step)).isoformat() for i in range(n)]
    done, failed, gen, cost, rw_n, rw_d = ([[] for _ in range(n)] for _ in range(6))
    approx_any = False
    for j in jobs.values():
        if not isinstance(j, dict):
            continue
        st = j.get("status")
        if st == "done":
            t, ap = event_time(j, "done")
            i = _slot(t, start, n, step)
            if i is not None:
                done[i].append(j); approx_any = approx_any or ap
                g = gen_minutes(j)
                if g is not None:
                    gen[i].append(g)
                c = cost_of(j)
                if c is not None:
                    cost[i].append(c)
                rw_d[i].append(1)
                if had_rework(j):
                    rw_n[i].append(1)
        elif st == "failed":
            t, ap = event_time(j, "failed")
            i = _slot(t, start, n, step)
            if i is not None:
                failed[i].append(j); approx_any = approx_any or ap
    avg = lambda xs: (round(sum(xs) / len(xs), 2) if xs else None)
    allgen = [x for b in gen for x in b]
    allcost = [x for b in cost for x in b]
    ndone, nfail = sum(len(b) for b in done), sum(len(b) for b in failed)
    ndr = sum(len(b) for b in rw_d)
    nrw = sum(len(b) for b in rw_n)
    tiles = {
        "completed": {"label": "Video completati", "unit": "", "points": [{"t": times[i], "v": len(done[i])} for i in range(n)], "total": ndone},
        "failed": {"label": "Video falliti", "unit": "", "points": [{"t": times[i], "v": len(failed[i])} for i in range(n)], "total": nfail,
                   "detail": ("riuscita %d%%" % round(100.0 * ndone / (ndone + nfail))) if (ndone + nfail) else "nessun video"},
        "gen_time": {"label": "Tempo di generazione", "unit": "min", "points": [{"t": times[i], "v": avg(gen[i])} for i in range(n)],
                     "total": avg(allgen), "detail": ("max %s min su %d video" % (max(allgen), len(allgen))) if allgen else "nessun dato ancora (si registra dal deploy)"},
        "cost_avg": {"label": "Costo medio per video", "unit": "EUR", "points": [{"t": times[i], "v": avg(cost[i])} for i in range(n)],
                     "total": avg(allcost), "detail": ("su %d video con costo noto" % len(allcost)) if allcost else "nessun costo noto"},
        "rework_pct": {"label": "Rework", "unit": "%", "points": [{"t": times[i], "v": (round(100.0 * len(rw_n[i]) / len(rw_d[i]), 1) if rw_d[i] else None)} for i in range(n)],
                       "total": (round(100.0 * nrw / ndr, 1) if ndr else None), "detail": ("%d video su %d con rework" % (nrw, ndr)) if ndr else "nessun video"},
    }
    cut = start.timestamp()
    smp = [s for s in (samples or []) if isinstance(s, dict) and s.get("t", 0) >= cut]

    def sseries(key):
        pts = [[] for _ in range(n)]
        for s in smp:
            i = _slot(datetime.utcfromtimestamp(s["t"]), start, n, step)
            if i is not None and isinstance(s.get(key), (int, float)):
                pts[i].append(s[key])
        return [{"t": times[i], "v": (round(sum(pts[i]) / len(pts[i]), 2) if pts[i] else None)} for i in range(n)]
    last = smp[-1] if smp else {}
    tiles["stuck"] = {"label": "Job fermi", "unit": "", "points": sseries("s"), "total": last.get("s"),
                      "detail": "ora" if last else "nessun campione ancora"}
    tiles["health"] = {"label": "Salute: disco e memoria", "unit": "%", "points": sseries("p"), "points2": sseries("m"), "total": last.get("p"),
                       "total2": last.get("m"), "detail": ("disco %s%% (linea piena), memoria %s%% (tratteggiata)" % (last.get("p"), last.get("m"))) if last else "nessun campione ancora"}
    return {"window": window, "now": now.isoformat(), "approx": approx_any, "tiles": tiles}


def list_items(jobs, kind, now, n=DEFAULT_N):
    """The drill-down lists: the last `n` items of a kind, newest first. kinds: completed | failed | cost | rework | gen_time."""
    rows = []
    for jid, j in jobs.items():
        if not isinstance(j, dict):
            continue
        st = j.get("status")
        base = {"job_id": jid, "name": j.get("property_name"), "status": st}
        if kind == "completed" and st == "done":
            t, ap = event_time(j, "done"); rows.append(dict(base, t=t, approx=ap, value=cost_of(j)))
        elif kind == "failed" and st == "failed":
            t, ap = event_time(j, "failed"); rows.append(dict(base, t=t, approx=ap, value=j.get("failure_code") or str(j.get("message") or "")[:80]))
        elif kind == "cost" and st == "done" and cost_of(j) is not None:
            t, ap = event_time(j, "done"); rows.append(dict(base, t=t, approx=ap, value=cost_of(j)))
        elif kind == "rework" and st in ("done", "awaiting_approval", "failed") and had_rework(j):
            t, ap = event_time(j, "done"); rows.append(dict(base, t=t, approx=ap, value=len(j.get("auto_reworked") or []) + len(j.get("reworks") or [])))
        elif kind == "gen_time" and st == "done" and gen_minutes(j) is not None:
            t, ap = event_time(j, "done"); rows.append(dict(base, t=t, approx=ap, value=gen_minutes(j)))
    rows = [r for r in rows if r["t"] is not None]
    rows.sort(key=lambda r: r["t"], reverse=True)
    if kind == "gen_time":
        rows = rows[:max(1, int(n))]
        rows.sort(key=lambda r: r["value"], reverse=True)   # the slowest first inside the last n
    else:
        rows = rows[:max(1, int(n))]
    for r in rows:
        r["t"] = r["t"].isoformat()
    return rows


# 2026-12-02 (register block 132): time per step, to separate the automatic time from the operator's time. Reads status_log + released_at only.
STEPS = ("preparazione", "attesa_avvio", "generazione", "revisione", "attesa_rilascio")
_GEN = ("queued", "preparing", "running")
_REVIEW = ("awaiting_approval", "interrupted", "stopped")


def step_times(job):
    """Seconds per step. preparazione: queued/preparing before the first draft (automatic). attesa_avvio: time in draft (automatic when
    auto_start started it, otherwise the operator). generazione: queued/preparing/running after the draft, or of a job without draft (automatic).
    revisione: awaiting_approval / interrupted / stopped, and a 'done' followed by a rework (operator). attesa_rilascio: the LAST done ->
    released_at (automatic when released_by is 'auto'). complete: logged from the creation and ended (released or failed), log not truncated.
    Nothing is estimated. Known choices (register block 132): 'interrupted' (server restart) counts as operator time, because the job waits for
    the operator to resume it; a draft started by hand after the automatic start waited (e.g. spend cap) counts as operator time; the times are
    the moments the job was SAVED with the new status (status_log); a rework after the release leaves the job incomplete."""
    log = [(e.get("s"), _dt(e.get("t"))) for e in (job.get("status_log") or [])]
    log = [(s, t) for s, t in log if s and t]
    steps = dict.fromkeys(STEPS, 0)
    avvio_auto = (job.get("auto_start") or {}).get("state") == "started"
    rilascio_auto = job.get("released_by") == "auto"
    seen_draft, draft_ahead = False, any(s == "draft" for s, _ in log)
    for i, (s, t) in enumerate(log[:-1]):
        secs = max(0, int((log[i + 1][1] - t).total_seconds()))
        if s == "draft":
            seen_draft = True
            steps["attesa_avvio"] += secs
        elif s in _GEN:
            steps["preparazione" if draft_ahead and not seen_draft else "generazione"] += secs
        elif s in _REVIEW or s in ("done", "failed"):   # done/failed followed by more statuses: the operator chose a rework or a retry
            steps["revisione"] += secs
    released = _dt(job.get("released_at"))
    ended = False
    if log and log[-1][0] == "done" and released and released >= log[-1][1]:
        steps["attesa_rilascio"] = int((released - log[-1][1]).total_seconds())
        ended = True
    elif log and log[-1][0] == "failed":
        ended = True
    auto = steps["preparazione"] + steps["generazione"] + (steps["attesa_avvio"] if avvio_auto else 0) + (steps["attesa_rilascio"] if rilascio_auto else 0)
    total = sum(steps.values())
    return {"steps": steps, "auto_s": auto, "manual_s": total - auto, "avvio_auto": avvio_auto, "rilascio_auto": rilascio_auto,
            "released": ended and log[-1][0] == "done",
            "complete": bool(log) and log[0][0] in _GEN + ("draft",) and ended and len(log) < status_log.MAX_ENTRIES}


# 2026-12-11 (T-V1 phase timing, register block 239): seconds per generation phase, from phase_log (status_log.note_phase) merged with
# status_log. A status change other than running ends the phase that was going on (some are saved without a progress update, e.g. a
# failure). Waiting statuses (draft, awaiting_approval, done...) are NOT generation time and are not counted. Nothing is estimated.
GEN_PHASES = ("coda", "avvio", "watermark", "foto", "voce", "clip", "qc", "montaggio", "altro")
_STATUS_PHASE = {"queued": "coda", "preparing": "coda"}


def phase_times(job):
    ev = []
    for e in job.get("phase_log") or []:
        t = _dt(e.get("t"))
        if t and e.get("p"):
            ev.append((t, 1, e["p"]))
    if not ev:
        return {"phases": dict.fromkeys(GEN_PHASES, 0), "gen_s": 0, "logged": False, "complete": False}
    first = ev[0][0]
    for e in job.get("status_log") or []:
        t, s = _dt(e.get("t")), e.get("s")
        if not t or not s or s == "running":
            continue
        if s in _STATUS_PHASE and t < first - timedelta(hours=6):
            continue   # an old queue before the logging started is not counted
        ev.append((t, 0, _STATUS_PHASE.get(s, s)))
    ev.sort()
    out = dict.fromkeys(GEN_PHASES, 0)
    for i in range(len(ev) - 1):
        p = ev[i][2]
        if p in out:
            out[p] += max(0, int((ev[i + 1][0] - ev[i][0]).total_seconds()))
    # complete = logged from the start (first phase avvio, not a job caught mid-run by the release) and no longer running
    complete = (job.get("phase_log") or [{}])[0].get("p") == "avvio" and job.get("status") not in ("queued", "preparing", "running")
    return {"phases": out, "gen_s": sum(v for k, v in out.items() if k != "coda"), "logged": True, "complete": complete}


if __name__ == "__main__":   # read only: python3 kpi_stats.py JOBS_DIR [--all]   (partner jobs only unless --all)
    import glob, json, os, sys, statistics
    if "--phases" in sys.argv:   # 2026-12-11 (T-V1): minutes per generation phase, jobs with a phase log only; python3 kpi_stats.py JOBS_DIR --phases [--all]
        prs = []
        for f in sorted(glob.glob(os.path.join(sys.argv[1], "*", "job_meta.json"))):
            try:
                j = json.load(open(f))
            except Exception:
                continue
            if j.get("source") != "relinx" and "--all" not in sys.argv:
                continue
            r = phase_times(j)
            if not r["logged"]:
                continue
            if r["complete"]:
                prs.append(r)   # medians: only jobs logged from the start and no longer running (review of block 239)
            print(f"{os.path.basename(os.path.dirname(f))} {str(j.get('status')):<18} "
                  + " ".join(f"{k}={r['phases'][k] / 60:.1f}" for k in GEN_PHASES) + f"  generazione={r['gen_s'] / 60:.1f} min"
                  + ("" if r["complete"] else "  (incompleto, fuori dalle mediane)"))
        if prs:
            print(f"mediane su {len(prs)} job: " + " ".join(f"{k}={statistics.median(r['phases'][k] for r in prs) / 60:.1f}" for k in GEN_PHASES)
                  + f"  generazione={statistics.median(r['gen_s'] for r in prs) / 60:.1f} min")
        else:
            print("nessun job con phase_log")
        sys.exit(0)
    rows = []
    for f in sorted(glob.glob(os.path.join(sys.argv[1], "*", "job_meta.json"))):
        try:
            j = json.load(open(f))
        except Exception:
            continue
        if j.get("source") != "relinx" and "--all" not in sys.argv:
            continue
        r = step_times(j)
        if not j.get("status_log"):
            continue
        rows.append(r)
        mins = " ".join(f"{k}={r['steps'][k] / 60:.0f}" for k in STEPS)
        print(f"{os.path.basename(os.path.dirname(f))} {str(j.get('status')):<18} {mins}  auto={r['auto_s'] / 60:.0f} manuale={r['manual_s'] / 60:.0f} min"
              + ("" if r["complete"] else "  (incompleto)"))
    done = [r for r in rows if r["complete"] and r["released"]]   # delivery times: released videos only, never the failed ones
    for k in ("auto_s", "manual_s"):
        v = [r[k] / 60 for r in done]
        if v:
            print(f"{k}: {len(v)} video rilasciati completi, mediana {statistics.median(v):.0f} min, massimo {max(v):.0f} min")
    print(f"falliti completi (esclusi dalle mediane): {sum(1 for r in rows if r['complete'] and not r['released'])}")
