"""test_partner_states.py - 2026-12-01 (Michele): the partner sees processing until the video is released or the job fails (docs/registro.md, block 98).
No network: the app's functions are taken from api_server.py; the tools' wait uses temporary folders."""
import ast, json, sys, tempfile
from pathlib import Path

fails = []
def check(n, ok, info=""):
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"  -- {info}"))
    if not ok: fails.append(n)

src = Path("api_server.py").read_text()
want = {"_map_internal_status_to_partner_status", "_partner_failure_fields", "_partner_status_payload"}
import partner_messages
ns = {"partner_messages": partner_messages}
exec("\n\n".join(ast.get_source_segment(src, n) for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name in want), ns)
m, payload = ns["_map_internal_status_to_partner_status"], ns["_partner_status_payload"]

ALL = ["queued", "preparing", "draft", "running", "awaiting_approval", "stopped", "interrupted", "done", "failed", "something_new", None]
got = {(s, r): m(s, r) for s in ALL for r in (False, True)}
exp = {(s, r): "failed" if s == "failed" else "completed" if (s == "done" and r) else "processing" for s in ALL for r in (False, True)}
check("PS1 every state, released or not: completed only for done+released, failed only for failed, processing for the rest", got == exp, {k: v for k, v in got.items() if v != exp[k]})
check("PS2 the released argument is still optional (used by the creation answer)", m("queued") == "processing" and m("done") == "processing")
check("PS3 the video link appears with completed and only then", all(("video_url" in payload("a", {"status": s, "released": r}, "a")) == (exp[(s, r)] == "completed") for s in ALL for r in (False, True)))
def uses_in_review(code):   # the value in the code; comments and docstrings do not count
    return any(isinstance(n, ast.Constant) and n.value == "in_review" for n in ast.walk(ast.parse(code)))
check("PS4 in_review is not in the app's code any more (comments aside)", not uses_in_review(src))

import relinx_pilot_check as rp
over = getattr(rp, "partner_wait_over", None)
check("PS5 one shared wait function in relinx_pilot_check", callable(over))
if over:
    t = Path(tempfile.mkdtemp(prefix="pstates_"))
    def meta(status):
        (t / "j1").mkdir(exist_ok=True); (t / "j1" / "job_meta.json").write_text(json.dumps({"status": status}))
    r = {}
    for s in ("queued", "preparing", "running", "stopped", "interrupted", "draft", "awaiting_approval", "done", "failed"):
        meta(s); r[s] = over("processing", t, "j1")
    check("PS6 ends for the old in_review cases (draft, awaiting_approval, done), goes on for the others", {s for s, v in r.items() if v} == {"draft", "awaiting_approval", "done"}, r)
    check("PS7 ends at once for completed and failed, even without a folder", over("completed", None, "x") and over("failed", None, "x"))
    (t / "j2").mkdir(); (t / "j2" / "job_meta.json").write_text("{half")
    check("PS8 no folder, missing job, half-written file: keeps waiting, never raises", not over("processing", None, "x") and not over("processing", t, "nope") and not over("processing", t, "j2"))
def wait_calls(code):   # an `if` (or an assignment later used by an `if`) that really CALLS the shared wait; its definition does not count
    return sum(isinstance(n, ast.Call) and (getattr(n.func, "id", None) == "partner_wait_over" or getattr(n.func, "attr", None) == "partner_wait_over") for n in ast.walk(ast.parse(code)))
def own_waits(code):    # `x in ("failed", "completed", ...)` written anywhere except inside the shared wait
    tree = ast.parse(code)
    skip = {id(n) for f in ast.walk(tree) if isinstance(f, ast.FunctionDef) and f.name == "partner_wait_over" for n in ast.walk(f)}
    return sum(isinstance(n, ast.Compare) and id(n) not in skip and any(isinstance(c, (ast.Tuple, ast.List, ast.Set)) and {"failed", "completed"} <= {getattr(e, "value", None) for e in c.elts} for c in n.comparators) for n in ast.walk(tree))
for f in ("relinx_pilot_check.py", "prod_post_payload.py", "prod_dryrun.py"):
    s = Path(f).read_text()
    check(f"PS9 {f} calls the shared wait, has no wait of its own and no in_review", wait_calls(s) == 1 and own_waits(s) == 0 and not uses_in_review(s), (wait_calls(s), own_waits(s)))
check("PS10 prod_post_payload reads the production folder only for the local production server",
      'PROD_JOBS if BASE == "http://127.0.0.1:8000" else None' in Path("prod_post_payload.py").read_text())
calls = [n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "_map_internal_status_to_partner_status"]
one_arg = [n for n in calls if len(n.args) + len(n.keywords) < 2]
check("PS11 the three answers use the one mapping, and only the creation answer ('queued') leaves out released",
      len(calls) == 3 and len(one_arg) == 1 and getattr(one_arg[0].args[0], "value", None) == "queued", (len(calls), len(one_arg)))
if over:
    check("PS12 the wait uses the internal status already read by the caller", over("processing", None, "x", "draft") and not over("processing", None, "x", "queued"))
print("\nFAILS", len(fails)); sys.exit(1 if fails else 0)
