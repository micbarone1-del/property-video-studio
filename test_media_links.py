"""test_media_links.py - 2026-12-01 (Michele): videos, clips and photos need the operator key or a one-hour link (docs/registro.md, LETTURA K).
No server: the app's access check, link functions and endpoint are cut out of api_server.py and run on a small FastAPI app with dummy files."""
import ast, re, sys, time
from pathlib import Path

fails = []
def check(n, ok, info=""):
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"  -- {info}"))
    if not ok: fails.append(n)

src = Path("api_server.py").read_text()
tree = ast.parse(src)
WANT = {"_check_access", "auth_middleware", "_media_signature", "_media_link_ok", "create_media_links", "MediaLinksRequest", "media_links_js",
        "MEDIA_LINK_SECS", "_MEDIA_LINK_SECRET", "_MEDIA_PATH"}
def name_of(n):
    return n.name if hasattr(n, "name") else n.targets[0].id if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) else None
parts = [n for n in tree.body if name_of(n) in WANT]
found = {name_of(n) for n in parts}
check("ML0 the pieces exist in api_server.py", found == WANT, sorted(WANT - found))
if found != WANT:
    print("\nFAILS", len(fails)); sys.exit(1)

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.testclient import TestClient
from pydantic import BaseModel
import hashlib, hmac, secrets

KEY = "chiave-di-prova"
def build(key):
    app = FastAPI()
    ns = {"app": app, "UI_ACCESS_KEY": key, "Request": Request, "Response": Response, "FileResponse": FileResponse, "HTTPException": HTTPException,
          "BaseModel": BaseModel, "BASE_DIR": Path("."), "re": re, "time": time, "hmac": hmac, "hashlib": hashlib, "secrets": secrets}
    for n in parts:
        seg = "\n".join(src.splitlines()[min([n.lineno] + [d.lineno for d in getattr(n, "decorator_list", [])]) - 1:n.end_lineno])
        exec(seg, ns)
    @app.api_route("/{p:path}", methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
    def anything(p: str):
        return {"reached": p}
    return ns, TestClient(app)

ns, c = build(KEY)
H = {"X-Access-Key": KEY}
MEDIA = [f"/jobs/{j}{t}" for j in ("abcd1234", "abcd1234_rw1") for t in ("/download", "/preview", "/clip/0", "/clip/12/preview", "/image/3")]
code = lambda u, m="GET", **k: c.request(m, u, **k).status_code

check("ML1 no key, no link: 403 for every video, clip and photo", all(code(p) == 403 for p in MEDIA), [(p, code(p)) for p in MEDIA])
check("ML2 with the operator key: allowed", all(code(p, headers=H) == 200 for p in MEDIA))
check("ML3 the links are given only with the key", code("/media-links", "POST", json={"paths": MEDIA[:1]}) == 403
      and code("/media-links", "POST", json={"paths": MEDIA[:1]}, headers={"X-Access-Key": "altra"}) == 403)
r = c.post("/media-links", json={"paths": MEDIA}, headers=H)
links = r.json().get("links", {}) if r.status_code == 200 else {}
check("ML4 one link per path, valid for one hour", set(links) == set(MEDIA) and r.json().get("expires_in") == 3600 == ns["MEDIA_LINK_SECS"], (r.status_code, r.text[:200]))
exps = {int(re.search(r"exp=(\d+)&", u)[1]) for u in links.values()}
check("ML4b the expiry WRITTEN in every link is one hour from now", len(exps) == 1 and all(3590 <= e - time.time() <= 3601 for e in exps), [e - time.time() for e in exps])
check("ML5 every link opens its file without the key, also for byte ranges", all(code(u) == 200 and code(u, headers={"Range": "bytes=0-9"}) == 200 for u in links.values()))
def q(u): return u.split("?", 1)[1]
check("ML6 a link opens ONLY its own file", all(code(a + "?" + q(links[b])) == 403 for a in MEDIA for b in MEDIA if a != b))
u = links[MEDIA[0]]
exp, sig = re.search(r"exp=([^&]+)", u)[1], re.search(r"sig=([^&]+)", u)[1]
bad = {"later expiry": f"exp={int(exp) + 60}&sig={sig}", "changed signature": f"exp={exp}&sig={'0' * len(sig)}", "no signature": f"exp={exp}", "no expiry": f"sig={sig}",
       "empty": "exp=&sig=", "not a number": f"exp=abc&sig={sig}", "not ascii": f"exp={exp}&sig=%C3%A8", "huge": f"exp={'9' * 5000}&sig={sig}", "negative": f"exp=-1&sig={sig}"}
got = {k: code(MEDIA[0] + "?" + v) for k, v in bad.items()}
check("ML7 changed, missing or strange values: 403, never an error", all(v == 403 for v in got.values()), got)
old = str(int(time.time()) - 1)
check("ML8 an expired link, correctly signed, is refused", code(f"{MEDIA[0]}?exp={old}&sig={ns['_media_signature'](MEDIA[0], old)}") == 403)
new = str(int(time.time()) + 30)
check("ML8b the same link before its expiry works (positive control)", code(f"{MEDIA[0]}?exp={new}&sig={ns['_media_signature'](MEDIA[0], new)}") == 200)
check("ML9 a link works only to read (GET/HEAD)", code(u, "HEAD") == 200 and code(u, "POST") == 403 and code(u, "DELETE") == 403)
OTHER = ["/jobs/", "/jobs/abcd1234", "/jobs/abcd1234/video-info", "/operator/status", "/jobs/abcd1234/release", "/x/clip/1", "/x/image/1", "/admin/download",
         "/jobs/a/b/download", "/jobs/abcd1234/clip/0/other", "/jobs/abcd1234/image/0/preview", "/jobs/../download", "/jobs/abcd1234/download\n"]
res = [c.post("/media-links", json={"paths": [p]}, headers=H).json().get("links") for p in OTHER]
check("ML10 no link for any other path", all(x == {} for x in res), list(zip(OTHER, res)))
mixed = c.post("/media-links", json={"paths": [OTHER[0], MEDIA[0], OTHER[-1]]}, headers=H).json()["links"]
check("ML10b a wrong path does not block the others in the same request", list(mixed) == [MEDIA[0]], list(mixed))
closed = [p for p in OTHER if "\n" not in p and ".." not in p]
signed = [code(f"{p}?exp={new}&sig={ns['_media_signature'](p, new)}") for p in closed]
check("ML11 the other paths stay closed even with a correct signature, also the ones the old rule left open", all(x == 403 for x in signed) and all(code(p) == 403 for p in closed), list(zip(closed, signed)))
check("ML12 open as before: pages, health, static, test-scratch, /v1 (it has its own key)", all(code(p) == 200 for p in
      ("/", "/health", "/operator-page", "/clip-review", "/static/x.js", "/test-scratch/a.mp4", "/v1/videos/abcd1234/download")))
check("ML13 too many paths at once, or none: refused", c.post("/media-links", json={"paths": MEDIA[:1] * 201}, headers=H).status_code in (400, 422)
      and c.post("/media-links", json={"paths": []}, headers=H).status_code in (400, 422))
# the path is the one the router uses: an altered Host or an encoded line end changes nothing
HOSTS = ["x/?", "x/health?", "x/static/", "x/v1/", "x#", "x?", "x/operator-page#", "x" + MEDIA[1] + "?", "x" + MEDIA[1] + "#", "["]
res = {(h, p): code(p, headers={"Host": h}) for h in HOSTS for p in MEDIA[:5] + ["/operator/status", "/media-links"]}
check("ML21 altered Host, no key, no link: always 403", all(x == 403 for x in res.values()), [k for k, x in res.items() if x != 403][:5])
q1 = q(links[MEDIA[1]])
res = {(h, p): code(f"{p}?{q1}", headers={"Host": h}) for h in HOSTS for p in (MEDIA[0], MEDIA[2], "/operator/status", "/jobs/abcd1234")}
check("ML22 altered Host and the link of ANOTHER file: always 403", all(x == 403 for x in res.values()), [k for k, x in res.items() if x != 403][:5])
check("ML23 a good link works whatever the Host (positive control)", all(code(links[MEDIA[1]], headers={"Host": h}) == 200 for h in HOSTS))
NL = ["/jobs/abcd1234/download%0A", "/jobs/abcd1234%0A/download", "/jobs/abcd1234/image/0%0A", "/%0Ajobs/abcd1234/preview"]
from urllib.parse import unquote
res = [(p, code(p), code(f"{p}?exp={new}&sig={ns['_media_signature'](unquote(p), new)}")) for p in NL]
check("ML24 an encoded line end never opens anything, not even correctly signed", all(x[1:] == (403, 403) for x in res), res)
# 2026-12-01: the old rule looked only at the end or the middle of the path, for every method
WRITE = [f"/jobs/abcd1234/{t}" for t in ("scenes/download", "scenes/preview", "sales/download", "x/clip/1", "x/image/1", "download", "preview", "clip/0", "clip/0/preview", "image/0")]
res = {(m, p): (code(p, m), code(f"{p}?exp={new}&sig={ns['_media_signature'](p, new)}", m)) for m in ("DELETE", "POST", "PUT", "PATCH", "OPTIONS") for p in WRITE}
check("ML25 no command without the key on any such path, not even correctly signed", all(x == (403, 403) for x in res.values()), [(k, x) for k, x in res.items() if x != (403, 403)][:5])
check("ML25b with the key they still reach the app (positive control)", all(code(p, "DELETE", headers=H) == 200 for p in WRITE))

ns2, c2 = build(KEY)
check("ML14 after a restart (new secret) the old links are refused", c2.get(u).status_code == 403 and ns2["_MEDIA_LINK_SECRET"] != ns["_MEDIA_LINK_SECRET"] and len(ns["_MEDIA_LINK_SECRET"]) >= 32)
ns3, c3 = build("")
check("ML15 no access key set: open as before", c3.get(MEDIA[0]).status_code == 200)
r = c.get("/static/media_links.js")
check("ML16 the shared script is served as JavaScript, without the key", r.status_code == 200 and "javascript" in r.headers["content-type"] and "media-links" in r.text, (r.status_code, r.headers.get("content-type")))
check("ML17 the key is not in the links", KEY not in "".join(links.values()) and hmac.new(KEY.encode(), f"{exp}:{MEDIA[0]}".encode(), hashlib.sha256).hexdigest() != sig)

# wiring: the real routes and the three pages
routes = re.findall(r'@app\.get\("(/jobs/\{job_id\}/(?:download|preview|image/[^"]+|clip/[^"]+))"', src)
check("ML18 the five real media routes all match the rule", len(routes) == 5 and all(ns["_MEDIA_PATH"].fullmatch(r.replace("{job_id}", "abcd1234").replace("{scene_index}", "3")) for r in routes), routes)
mw = next(n for n in tree.body if name_of(n) == "auth_middleware")
words = sorted({n.value for n in ast.walk(mw) if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value.startswith("/")} | {n.value for n in ast.walk(mw) if n and isinstance(n, ast.Constant) and n.value == ""})
tests = sorted({n.func.attr for n in ast.walk(mw) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)} - {"middleware"})
check("ML18b the open paths are EXACTLY these, by equality or first part only", words == ["", "/", "/clip-review", "/health", "/operator-page", "/static", "/test-scratch/", "/v1/"] and tests == ["startswith"], (words, tests))
mp4 = next(n for n in tree.body if name_of(n) == "_serve_mp4_file")
check("ML19 these files are never stored by shared caches", [d.value for d in mp4.args.defaults] == ["private, max-age=3600"] and "public, max-age" not in src)
for page in ("ui.html", "operator_page.html", "clip_review.html"):
    t = Path(page).read_text()
    direct = re.findall(r'(?<!data-)\b(?:src|href)\s*=\s*["\'`]/jobs/[^>\n]{0,80}?/(?:download|preview|clip/|image/)[^>\n]{0,20}', t) + re.findall(r"\.(?:src|href)\s*=\s*(?:dlUrl|clipUrl|`\$\{API_BASE\}/jobs/)[^\n]{0,40}", t)
    check(f"ML20 {page} loads the shared script and has no direct media address", '<script src="/static/media_links.js"></script>' in t and not direct, direct)
def used(page, *want):
    t = Path(page).read_text()
    miss = [w for w in want if w not in t]
    check(f"ML26 {page} asks for exactly the right files", not miss, miss)
used("ui.html", 'data-media="/jobs/${j.job_id}/download" download', 'video data-media="/jobs/${baseJobId}/clip/${i}/preview"', 'data-media="/jobs/${jobId}/preview"></video>',
     'data-media="/jobs/${jobId}/download" download', "const clipUrl  = `/jobs/${currentJobId}/clip/${idx}/preview`;", '<video data-media="${clipUrl}"',
     "pv.dataset.media = `/jobs/${jobId}/preview`;", "dl.dataset.media = `/jobs/${jobId}/download`;")
used("operator_page.html", """<a data-media="/jobs/' + j.job_id + '/preview\"""", """<a data-media="/jobs/' + j.job_id + '/download\"""", """data-media="/jobs/' + id + '/clip/' + s.scene + '/preview\"""", """data-media="/jobs/' + id + '/image/' + sc.i + '\"""")
used("clip_review.html", "v.dataset.media=v.dataset.src;", "v.dataset.media!==v.dataset.orig", "v.dataset.media=v.dataset.orig;", "await mediaLink(v.dataset.src)")
check("ML27 clip_review.html never sets an address by itself: only the shared script does", not re.search(r"\bv\.src\s*=", Path("clip_review.html").read_text()))
print("\nFAILS", len(fails)); sys.exit(1 if fails else 0)
