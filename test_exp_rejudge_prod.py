"""Tests of exp_rejudge_prod.py: no network, no key, no cost (the judge is a stand-in). Writes only in a temporary folder."""
import contextlib, io, json, sys, tempfile
from pathlib import Path
import exp_rejudge_prod as x

fails = []
def check(n, ok, info=""):
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"  -- {info}"))
    if not ok: fails.append(n)

def quiet(argv):
    b = io.StringIO()
    with contextlib.redirect_stdout(b):
        rc = x.main(argv)
    return rc, b.getvalue()

t = Path(tempfile.mkdtemp(prefix="rejudge_"))
app, lab = t / "app", t / "lab"
plan = {"move": "forward", "travel": "short", "target": "sofa"}
ev = []
for i in range(4):
    d = app / "jobs" / f"job{i}" / "clips"; d.mkdir(parents=True)
    if i != 3: (d / "scene_000.mp4").write_bytes(b"x")
    ev.append({"job": f"job{i}", "scene": "scene_000", "plan": plan})
ev.append({"job": "job2", "scene": "scene_000", "plan": plan, "extended_scene": False, "revealed_no": 0})
(app / "standard_shadow_events.jsonl").write_text("\n".join(map(json.dumps, ev)))
(lab / "r1").mkdir(parents=True)
for c in ("aaa", "bbb"): (lab / "r1" / f"{c}.mp4").write_bytes(b"x")
(lab / "labels_r1.json").write_text(json.dumps({"bad": ["aaa", "gone"], "part": [], "ok": ["bbb"]}))
before = {p: p.read_bytes() for p in t.rglob("*") if p.is_file()}
qs = x.questions(app, lab)
check("RJ1 clips already in the measure and missing files are left out: 2 production x3, 2 labelled x2", len(qs) == 10, len(qs))
check("RJ2 P1 and P2 carry the plan, Q and the labelled clips do not", all((q[4] == plan) == (q[2] in ("P1", "P2")) for q in qs))

calls = []
def judge(cost=0.01, fail=False):
    def f(path, usage_out=None, plan=None):
        calls.append((path, plan))
        if fail: return {"judge": None, "geo": {}, "error": "boom"}
        if cost is not None: usage_out["cost_eur"] = cost
        return {"judge": {"verdict": "pass", "revealed": [], "extended_scene": "aaa" in path}, "geo": {"new_max": 0.2}, "error": None}
    return f
flags = lambda j: {} if j is None else {"revealed_no": 0, "extended_scene": j["extended_scene"]}

o1 = t / "o1.json"
why = x.run(qs, o1, 3.0, judge(), flags)
check("RJ3 every question asked once", why.startswith("all") and len(calls) == 10, (why, len(calls)))
x.run(qs, o1, 3.0, judge(), flags)
check("RJ4 a second run asks (and pays) nothing", len(calls) == 10, len(calls))
rep = x.report(x.load(o1))
check("RJ5 the report compares noise, plan and labels", "noise (same prompt twice): verdict: changed 0/2" in rep and "labels L1: X: defects 1/1, false alarms 0/1" in rep and "counted cost 0.100 EUR" in rep, rep)

calls.clear(); o2 = t / "o2.json"
why = x.run(qs, o2, 0.12, judge(0.04), flags)
check("RJ6 stops before a call could pass the cap", why.startswith("cap") and len(calls) == 2 and sum(r["eur"] for r in x.load(o2)) <= 0.12, (why, len(calls)))
x.run(qs, o2, 0.12, judge(0.04), flags)
check("RJ7 the cap also covers earlier runs", len(calls) == 2, len(calls))
calls.clear(); o3 = t / "o3.json"
why = x.run(qs, o3, 0.12, judge(None), flags)
check("RJ8 an unknown cost is counted as the highest", len(calls) == 2 and all(r["eur"] == x.CALL_MAX_EUR and not r["cost_known"] for r in x.load(o3)), (why, len(calls)))
calls.clear(); o4 = t / "o4.json"
why = x.run(qs, o4, 3.0, judge(fail=True), flags)
check("RJ9 three errors in a row stop the run, each counted at the highest cost", "errors in a row" in why and len(calls) == 3 and abs(sum(r["eur"] for r in x.load(o4)) - 0.15) < 1e-9, (why, len(calls)))
calls.clear()
why = x.run(qs, t / "o5.json", 3.0, judge(0.2), flags)
check("RJ10 a call dearer than expected stops the run", "more than" in why and len(calls) == 1, (why, len(calls)))
def dies(path, usage_out=None, plan=None): raise KeyboardInterrupt
o6 = t / "o6.json"
try: x.run(qs, o6, 3.0, dies, flags)
except KeyboardInterrupt: pass
check("RJ11 a run killed during a call still counts that call", [r["eur"] for r in x.load(o6)] == [x.CALL_MAX_EUR] and x.load(o6)[0]["error"], x.load(o6))

base = ["--app", str(app), "--labelled", str(lab)]
rc, txt = quiet(base + ["--out", str(t / "dry.json")])
check("RJ12 without --go: dry run, no output file, judge not imported", rc == 0 and "DRY RUN" in txt and not (t / "dry.json").exists() and "clip_standard" not in sys.modules, txt)
check("RJ13 refuses OUT in the app, the labelled folder or any jobs/ folder", all(quiet(base + ["--out", str(p)])[0] == 2 for p in (app / "o.json", lab / "o.json", t / "jobs" / "o.json")))
check("RJ14 refuses a cap above 3 EUR, zero or not a number", all(quiet(base + ["--out", str(t / "c.json"), "--cap", c])[0] == 2 for c in ("3.01", "0", "nan")))
check("RJ15 the input files are unchanged", all(p.read_bytes() == b for p, b in before.items()))
print("\nFAILS", len(fails)); sys.exit(1 if fails else 0)
