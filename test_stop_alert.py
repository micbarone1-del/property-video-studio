"""test_stop_alert.py - 2026-12-01 (Michele): one alert when a PARTNER job is stopped (docs/registro.md, block 107). No network, no server.
The real stop branch of run_pipeline is cut out of api_server.py and run with fake helpers."""
import ast, asyncio, inspect, sys, types
from pathlib import Path

fails = []
def check(n, ok, info=""):
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"  -- {info}"))
    if not ok: fails.append(n)

src = Path("api_server.py").read_text()
fn = next(n for n in ast.parse(src).body if isinstance(n, ast.AsyncFunctionDef) and n.name == "run_pipeline")
branches = [n for n in ast.walk(fn) if isinstance(n, ast.If) and "cancel_requested" in ast.unparse(n.test)]
check("SA0 one stop branch in run_pipeline", len(branches) == 1, len(branches))
code = "async def stop_branch(JOBS, job_id, update, _save_job, _notify_operator, log, i, n):\n" + "\n".join("    " + l for l in ast.unparse(branches[0]).splitlines()) + "\n    log.info('WENT ON')"   # reached only if the branch does not return

notify_src = next(ast.get_source_segment(src, n) for n in ast.parse(src).body if isinstance(n, ast.AsyncFunctionDef) and n.name == "_notify_operator")
real = {"asyncio": asyncio, "log": types.SimpleNamespace(info=lambda *a: None, warning=lambda *a: None)}
exec(notify_src, real)

def run(job, send=None):
    """Runs the branch; returns the order of the calls and the alerts. send: the real _notify_operator is used, with this send_notification."""
    calls, alerts, jobs = [], [], {"abc": {**job, "cancel_requested": True}}
    def update(status, progress, message):
        jobs["abc"]["status"] = status; calls.append("update:" + status)
    async def notify(*a, **kw):
        b = inspect.signature(real["_notify_operator"]).bind(*a, **kw).arguments   # a wrong argument name raises, as in the app
        calls.append("notify"); alerts.append((b["job_id"], b))
        if send:
            sys.modules["maintenance_scheduler"] = types.SimpleNamespace(send_notification=send)
            await real["_notify_operator"](*a, **kw)
    class Log:
        def info(self, msg, *a):
            if msg == "WENT ON": calls.append("went on")
    ns = {}
    exec(code, ns)
    asyncio.run(ns["stop_branch"](jobs, "abc", update, lambda j: calls.append("save:" + str(jobs[j]["status"])), notify, Log(), 1, 6))
    return calls, alerts

calls, alerts = run({"source": "relinx", "property_name": "Villa"})
check("SA1 partner job: stopped, saved, THEN one alert", calls == ["update:stopped", "save:stopped", "notify"], calls)
kw = alerts[0][1] if alerts else {}
check("SA2 the alert names the job, in the subject and in the push", alerts and alerts[0][0] == "abc" and "Job partner fermato: Villa" == kw.get("subject")
      and "Villa" in kw.get("push_message", "") and "abc" in kw.get("body_html", "") and "prima della scena 2 di 6" in kw.get("body_html", ""), alerts)
check("SA3 no alert for other jobs", all(run(j) == (["update:stopped", "save:stopped"], []) for j in
      ({}, {"source": None}, {"source": "url"}, {"source": "relinx_duplicate_retry_1"})), run({}))
_, unnamed = run({"source": "relinx"})
check("SA4 a partner job without a name is named by its id", unnamed and unnamed[0][1].get("subject") == "Job partner fermato: abc", unnamed)
def broken(*a, **k): raise RuntimeError("mail down")
bad = {}
for name, send in (("exception", broken), ("not sent", lambda *a, **k: {"email": False, "push": False}), ("None", lambda *a, **k: None)):
    try:
        bad[name] = run({"source": "relinx"}, send)[0]
    except Exception as e:
        bad[name] = repr(e)
check("SA5 a failing alert never leaves the branch: the job is already stopped and saved", all(v == ["update:stopped", "save:stopped", "notify"] for v in bad.values()), bad)
stops = [n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Constant) and isinstance(n.value, str) and "Job partner fermato" in n.value]
check("SA6 this alert is written in one place in the app", len(stops) == 1, len(stops))
print("\nFAILS", len(fails)); sys.exit(1 if fails else 0)
