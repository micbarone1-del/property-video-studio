"""exp_rejudge_prod.py - EXPERIMENT TOOL, NOT PRODUCTION (2026-12-01, LETTURA C, docs/registro.md).
Re-runs the production clip judge (clip_standard.evaluate, the SAME code) on clips that already exist, to measure:
  noise     the same clip and the same prompt (with the plan) asked twice: variants P1 and P2
  plan      the same clip asked without the plan (no plan_check question): variant Q, compared with P1
  labels    the clips that have a human label, asked twice without the plan (L1, L2): defects caught and false alarms
No Luma, no new clip. It never writes into a job or the production measurement file (evaluate() does not record): only OUT, plus temporary frames.

  python3 exp_rejudge_prod.py --app /var/www/property-video-studio --labelled DIR --out FILE.json            FREE: shows what would be asked
  ... same command with --go [--cap 3.0]                                                                     spends; stops BEFORE a call could pass the cap
  python3 exp_rejudge_prod.py --app ... --labelled DIR --out FILE.json --report                              FREE: reads OUT and prints the comparison
Running it again continues from OUT (a finished question is never paid twice; spending adds up in OUT, so the cap covers every run).
"""
import argparse, json, os, sys
from pathlib import Path

CALL_MAX_EUR = 0.05   # highest cost accepted for one call; also charged when a call gives no cost (it may have been billed)
MAX_CAP_EUR = 3.0     # Michele's approval of 2026-12-01: --cap can only lower it
MAX_ERRORS = 3        # in a row


def questions(app: Path, labelled: Path):
    """[(set, clip id, variant, path, plan, label)]"""
    rows = [json.loads(x) for x in (app / "standard_shadow_events.jsonl").read_text().splitlines() if x.strip()]
    measured = {(r["job"], r["scene"]) for r in rows if r.get("extended_scene") is not None or r.get("revealed_no") is not None}
    plans = {(r["job"], r["scene"]): r["plan"] for r in rows if r.get("plan")}
    out = []
    for (job, scene), plan in sorted(plans.items()):
        p = app / "jobs" / job / "clips" / f"{scene}.mp4"
        if (job, scene) in measured or not os.access(p, os.R_OK):
            continue
        for v, pl in (("P1", plan), ("P2", plan), ("Q", None)):
            out.append(("production", f"{job}:{scene}", v, p, pl, None))
    for lf in sorted(labelled.glob("labels_*.json")):
        run = lf.stem[len("labels_"):]
        d = json.loads(lf.read_text())
        for label in ("bad", "ok"):
            for code in d.get(label) or []:
                p = labelled / run / f"{code}.mp4"
                if os.access(p, os.R_OK):
                    for v in ("L1", "L2"):
                        out.append(("labelled", f"{run}:{code}", v, p, None, label))
    return out


def load(out: Path):
    return json.loads(out.read_text()) if out.exists() else []


def save(out: Path, res):
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps(res, ensure_ascii=False, indent=1))
    os.replace(tmp, out)


def run(qs, out: Path, cap: float, evaluate, flags):
    """Asks the questions not yet answered. Returns the reason it ended."""
    res, errors = load(out), 0
    done = {(r["set"], r["clip"], r["variant"]) for r in res if not r["error"]}
    for s, clip, v, path, plan, label in qs:
        if (s, clip, v) in done:
            continue
        spent = sum(r["eur"] for r in res)
        if spent + CALL_MAX_EUR > cap:
            return f"cap: {spent:.3f} EUR counted, the next call could pass {cap:.2f}"
        # written BEFORE the call with the highest cost: if the process dies now, the possible charge is still counted
        rec = {"set": s, "clip": clip, "variant": v, "label": label, "eur": CALL_MAX_EUR, "error": "started, no answer saved"}
        res.append(rec)
        save(out, res)
        usage = {}
        r = evaluate(str(path), usage_out=usage, plan=plan)
        j, cost = r.get("judge"), usage.get("cost_eur")
        rec.update({"eur": float(cost) if cost else CALL_MAX_EUR, "cost_known": bool(cost), "verdict": (j or {}).get("verdict"), "new_max": (r.get("geo") or {}).get("new_max"),
                    "plan_check": (j or {}).get("plan_check"), "error": r.get("error") or (None if j else "no answer"), **flags(j)})
        save(out, res)
        if rec["eur"] > CALL_MAX_EUR:
            return f"one call cost {rec['eur']:.3f} EUR, more than {CALL_MAX_EUR}: stopped"
        errors = errors + 1 if rec["error"] else 0
        if errors >= MAX_ERRORS:
            return f"{MAX_ERRORS} errors in a row: stopped ({rec['error']})"
    return "all questions asked"


def signals(r):
    """What is compared; None = the model did not answer that question."""
    n = None if r.get("revealed_no") is None else r["revealed_no"] > 0
    x = r.get("extended_scene")
    rule = None if n is None or x is None or r.get("new_max") is None else bool((n or x) and r["new_max"] > 0.05)
    return {"verdict": r.get("verdict"), "N": n, "X": x, "(N or X) and new_max>0.05": rule}


def report(res):
    ok = {(r["set"], r["clip"], r["variant"]): signals(r) for r in res if not r["error"]}
    lines = [f"answers {len(ok)} | failed or unfinished {sum(bool(r['error']) for r in res)} | counted cost {sum(r['eur'] for r in res):.3f} EUR (unknown costs counted as {CALL_MAX_EUR})"]
    clips = sorted({c for s, c, _ in ok if s == "production"})
    for a, b, title in (("P1", "P2", "noise (same prompt twice)"), ("P1", "Q", "with the plan -> without")):
        for k in ("verdict", "N", "X", "(N or X) and new_max>0.05"):
            pairs = [(ok[("production", c, a)][k], ok[("production", c, b)][k]) for c in clips if ("production", c, a) in ok and ("production", c, b) in ok]
            pairs = [(p, q) for p, q in pairs if p is not None and q is not None]
            lines.append(f"{title}: {k}: changed {sum(p != q for p, q in pairs)}/{len(pairs)}")
    labels = {r["clip"]: r["label"] for r in res if r["set"] == "labelled"}
    for v in ("L1", "L2"):
        for k in ("N", "X", "(N or X) and new_max>0.05"):
            got = {lab: [ok[("labelled", c, v)][k] for c, l in labels.items() if l == lab and ("labelled", c, v) in ok and ok[("labelled", c, v)][k] is not None] for lab in ("bad", "ok")}
            lines.append(f"labels {v}: {k}: defects {sum(got['bad'])}/{len(got['bad'])}, false alarms {sum(got['ok'])}/{len(got['ok'])}")
    return "\n".join(lines)


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("--app", required=True, type=Path)
    a.add_argument("--labelled", required=True, type=Path)
    a.add_argument("--out", required=True, type=Path)
    a.add_argument("--cap", type=float, default=MAX_CAP_EUR)
    a.add_argument("--go", action="store_true")
    a.add_argument("--report", action="store_true")
    o = a.parse_args(argv)
    out = o.out.resolve()
    if "jobs" in out.parts or out.is_relative_to(o.app.resolve()) or out.is_relative_to(o.labelled.resolve()):
        print("ABORT: OUT must be outside the app, the labelled folder and any jobs/ folder")
        return 2
    if o.report:
        print(report(load(out)))
        return 0
    if not 0 < o.cap <= MAX_CAP_EUR:
        print(f"ABORT: the cap must be above 0 and at most {MAX_CAP_EUR} EUR")
        return 2
    qs = questions(o.app, o.labelled)
    done = {(r["set"], r["clip"], r["variant"]) for r in load(out) if not r["error"]}
    left = [q for q in qs if q[:3] not in done]
    count = lambda s: (len({q[1] for q in qs if q[0] == s}), sum(q[0] == s for q in qs))
    print("production clips/calls: %d/%d | labelled clips/calls: %d/%d" % (*count("production"), *count("labelled")))
    print(f"calls left: {len(left)} | about {len(left) * 1.24 / 120:.2f} EUR (1.24 EUR per 120 calls on 2026-11-23, without the plan) | cap {o.cap:.2f} EUR")
    if not o.go:
        print("DRY RUN: nothing was asked, nothing was spent")
        return 0
    os.environ["PVS_STANDARD_EXTRA"] = "1"   # as in production since 2026-11-24
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(o.app))
    import clip_standard as cs
    if not cs.extra_enabled():
        print("ABORT: the extra questions are off")
        return 2
    print("ended:", run(qs, out, o.cap, cs.evaluate, cs.extra_flags))
    print(report(load(out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
