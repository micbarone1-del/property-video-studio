"""test_auth_path.py - 2026-12-01: the operator key check looks at the same path the router uses, whatever the Host header says (docs/registro.md, block 110).
No server: the real auth_middleware and _check_access run on a small app with a dummy answer for EVERY route declared in api_server.py."""
import ast, hashlib, hmac, re, secrets, sys, time
from pathlib import Path

fails = []
def check(n, ok, info=""):
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"  -- {info}"))
    if not ok: fails.append(n)

from fastapi import FastAPI, Request, Response
from fastapi.testclient import TestClient
src = Path("api_server.py").read_text()
lines = src.splitlines()
KEY = "chiave-di-prova"
app = FastAPI()
ns = {"app": app, "UI_ACCESS_KEY": KEY, "Request": Request, "Response": Response, "re": re, "hmac": hmac, "hashlib": hashlib, "secrets": secrets, "time": time}
for n in ast.parse(src).body:
    name = getattr(n, "name", "") or (n.targets[0].id if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) else "")
    if name in ("_check_access", "auth_middleware", "MEDIA_LINK_SECS", "_MEDIA_LINK_SECRET", "_MEDIA_PATH", "_media_signature", "_media_link_ok"):
        exec("\n".join(lines[min([n.lineno] + [d.lineno for d in getattr(n, "decorator_list", [])]) - 1:n.end_lineno]), ns)
routes = sorted({(m, p) for m, p in re.findall(r'@app\.(get|post|put|delete|patch)\(\s*["\']([^"\']+)', src)})
for method, path in routes:
    app.add_api_route(path, lambda: {"reached": True}, methods=[method.upper()])
c = TestClient(app, raise_server_exceptions=False)
def code(method, path, host=None, key=None):
    h = {**({"Host": host} if host is not None else {}), **({"X-Access-Key": key} if key else {})}
    return c.request(method.upper(), path, headers=h).status_code

real = [(m, re.sub(r"\{[^}]+\}", "1", p)) for m, p in routes]
def is_open(p):   # the list of open paths; videos, clips and photos need the key or a temporary link (test_media_links.py)
    return p in ("/", "/health", "/operator-page", "/clip-review") or p.startswith(("/static", "/test-scratch/", "/v1/"))
closed, opened = [r for r in real if not is_open(r[1])], [r for r in real if is_open(r[1])]
HOSTS = ["x/health?", "x/health#", "x/v1/", "x/static", "x/test-scratch/", "x/a/clip/", "x/image/", "x/?", "x/operator-page?", "x/a/download?", "x/a/preview#", "x:80/health?", "/health?", "[", "[::1", "", "x@y/health?", "x\\health?"]

check("AP0 many routes of every kind are tested", len(closed) > 60 and len(opened) >= 10 and {"get", "post", "delete"} <= {m for m, _ in closed}, (len(closed), len(opened)))
bad = [(m, p, s) for m, p in closed if (s := code(m, p)) != 403]
check(f"AP1 normal request without the key: 403 on all {len(closed)} closed routes", not bad, bad[:5])
bad = [(h, m, p, s) for h in HOSTS for m, p in closed if (s := code(m, p, h)) != 403]
check(f"AP2 {len(HOSTS)} altered Host values, no key: always 403, never reached, never an error", not bad, (len(bad), bad[:5]))
bad = [(m, p, s) for m, p in closed if (s := code(m, p, None, KEY)) != 200]
check("AP3 with the key every closed route still works (positive control)", not bad, bad[:5])
check("AP4 a wrong key is refused, also with an altered Host", all(code(m, p, h, "altra") == 403 for m, p in closed[:20] for h in (None, "x/health?")))
bad = [(h, m, p, s) for h in [None] + HOSTS for m, p in opened if (s := code(m, p, h)) != 200]
check("AP5 the open pages and /v1 are still open to the middleware, whatever the Host", not bad, (len(bad), bad[:5]))
odd = ["//health/../operator/status", "/operator/status/", "/operator%2Fstatus", "/operator/status%0A", "/OPERATOR/status", "/x?/health", "/operator/status?/health", "/operator/status?x=/v1/"]
res = {p: code("get", p) for p in odd}
check("AP6 strange paths and queries do not open a closed route", all(v == 403 for v in res.values()), res)
print("\nFAILS", len(fails)); sys.exit(1 if fails else 0)
