"""test_partner_states.py - the partner states agreed with Relinx on 2026-09-30 (queued, processing, in_review, completed, failed) do not change
without Relinx's agreement (Michele, 2026-12-01; docs/registro.md, block 103). No network: the app's functions are taken from api_server.py."""
import ast, sys
from pathlib import Path

fails = []
def check(n, ok, info=""):
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"  -- {info}"))
    if not ok: fails.append(n)

src = Path("api_server.py").read_text()
want = {"_partner_hold_fields", "_map_internal_status_to_partner_status", "_partner_failure_fields", "_partner_status_payload", "_has_delivered_copy", "_partner_view_status"}   # 2026-12-03: delivered copies
import partner_messages
from datetime import datetime
ns = {"partner_messages": partner_messages, "Path": Path, "datetime": datetime}
exec("\n\n".join(ast.get_source_segment(src, n) for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name in want), ns)
m, payload = ns["_map_internal_status_to_partner_status"], ns["_partner_status_payload"]

AGREED = {"draft": "in_review", "awaiting_approval": "in_review", "queued": "processing", "running": "processing", "failed": "failed",
          "preparing": "processing", "stopped": "processing", "interrupted": "processing", "something_new": "processing", None: "processing"}
exp = {(s, r): v for s, v in AGREED.items() for r in (False, True)}
exp.update({("done", False): "in_review", ("done", True): "completed"})
got = {k: m(*k) for k in exp}
check("PS1 every internal state, released or not, gives the agreed partner state", got == exp, {k: v for k, v in got.items() if v != exp[k]})
check("PS2 the released argument is optional", m("queued") == "processing" and m("done") == "in_review")
check("PS3 the video link appears with completed and only then",
      all(("video_url" in payload("a", {"status": s, "released": r}, "a")) == (v == "completed") for (s, r), v in exp.items()))

import relinx_pilot_check as rp
over = {s: rp.partner_wait_over(s) for s in ("queued", "processing", "in_review", "completed", "failed", None)}
check("PS4 the tools' wait ends for in_review, completed and failed, and goes on for the rest",
      over == {"queued": False, "processing": False, "in_review": True, "completed": True, "failed": True, None: False}, over)
def wait_calls(code):
    return sum(isinstance(n, ast.Call) and "partner_wait_over" in (getattr(n.func, "id", None), getattr(n.func, "attr", None)) for n in ast.walk(ast.parse(code)))
def own_waits(code):    # `x in ("failed", "completed", ...)` written anywhere except inside the shared wait
    tree = ast.parse(code)
    skip = {id(n) for f in ast.walk(tree) if isinstance(f, ast.FunctionDef) and f.name in ("partner_wait_over", "partner_release_over") for n in ast.walk(f)}
    return sum(isinstance(n, ast.Compare) and id(n) not in skip and any(isinstance(c, (ast.Tuple, ast.List, ast.Set)) and {"failed", "completed"} <= {getattr(e, "value", None) for e in c.elts} for c in n.comparators) for n in ast.walk(tree))
for f in ("relinx_pilot_check.py", "prod_post_payload.py", "prod_dryrun.py"):
    s = Path(f).read_text()
    check(f"PS5 {f} calls the shared wait and has no wait of its own", wait_calls(s) == 1 and own_waits(s) == 0, (wait_calls(s), own_waits(s)))
calls = [n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "_map_internal_status_to_partner_status"]
one_arg = [n for n in calls if len(n.args) + len(n.keywords) < 2]
check("PS6 the answers use the one mapping (2026-12-03: through _partner_view_status), and only the creation answer ('queued') leaves out released",
      len(calls) == 2 and len(one_arg) == 1 and getattr(one_arg[0].args[0], "value", None) == "queued", (len(calls), len(one_arg)))
# 2026-12-22 (register 311, Michele "1c"): the pronunciation-hold expires_at is sent in whole seconds, like the video-link expires_at
_h = ns["_partner_hold_fields"]({"status": "queued", "language": "it", "pronunciation_hold": {"since": "2026-12-22T10:00:00.123456", "expires_at": "2026-12-29T10:00:00.123456"}})
check("PS-HOLD expires_at in whole seconds, message date unchanged", _h["expires_at"] == "2026-12-29T10:00:00" and "29/12/2026" in _h["message"], _h)
print("\nFAILS", len(fails)); sys.exit(1 if fails else 0)
