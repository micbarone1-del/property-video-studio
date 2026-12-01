"""fake_media_links.py - temporary links for videos, clips and photos on the FAKE instance (port 8001, zero cost). 2026-12-01 (LETTURA K, docs/registro.md).

Start the fake instance first, then (same environment):   python3 -u fake_media_links.py        (restarts the instance once)
Uses the newest finished job that has all its files. Reads only: it creates, changes and deletes nothing in the jobs folder
(the app itself may write its light preview copies). Refuses to run unless port 8001 is a fake instance with a key on 127.0.0.1."""
import os, sys, json, subprocess, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import requests
from fake_failure_paths import JOBS, BASE, OPH, RES, check, info


def main():
    if os.getenv("UVICORN_HOST") != "127.0.0.1" or not os.getenv("UI_ACCESS_KEY") or not os.getenv("PVS_JOBS_DIR") or not os.getenv("PVS_FAKE_DIR"):
        print("ABORT: use the environment of the fake instance"); return 2
    if requests.get(BASE + "/health", timeout=5).json().get("fake_providers") is not True:
        print("ABORT: port 8001 is not a fake instance"); return 2
    get = lambda u, **k: requests.get(BASE + u, timeout=60, **k)

    jid = None
    for p in sorted(JOBS.glob("*/job_meta.json"), key=lambda x: -x.stat().st_mtime):
        try:
            m = json.loads(p.read_text())
        except Exception:
            continue
        if m.get("status") == "done" and get(f"/jobs/{p.parent.name}/download", headers=OPH).status_code == 200:
            jid = p.parent.name; break
    if not jid:
        print("ABORT: no finished job on the fake instance"); return 2
    info("job " + jid)
    paths = [f"/jobs/{jid}{t}" for t in ("/download", "/preview", "/clip/0", "/clip/0/preview", "/image/0")]
    st = lambda f: [f(p).status_code for p in paths]
    s = st(get)
    check("FM1 without key and without link: 403 for the five files", s == [403] * 5, s)
    s = st(lambda p: get(p, headers=OPH))
    check("FM2 with the key: 200 (positive control)", s == [200] * 5, s)
    r = requests.post(BASE + "/media-links", json={"paths": paths}, timeout=30)
    check("FM3 no links without the key", r.status_code == 403, r.status_code)
    r = requests.post(BASE + "/media-links", json={"paths": paths}, headers=OPH, timeout=30)
    links = r.json()["links"]
    same = [get(links[p]).content == get(p, headers=OPH).content and len(get(links[p]).content) > 0 for p in paths]
    check("FM4 each link gives exactly the same file as the key", all(same), same)
    rg = [get(links[p], headers={"Range": "bytes=10-99"}) for p in paths[:4]]
    check("FM5 byte ranges work for the videos (206, 90 bytes), as phones ask for them", all(x.status_code == 206 and len(x.content) == 90 for x in rg), [(x.status_code, len(x.content)) for x in rg])
    x = get(links[paths[0]])
    check("FM6 the download keeps its file name", "attachment" in x.headers.get("content-disposition", "") and "_video.mp4" in x.headers.get("content-disposition", ""), dict(x.headers))
    cc = [get(links[p]).headers.get("cache-control", "") for p in paths[1:4]]
    check("FM7 videos and clips are private for the caches", all("private" in c for c in cc), cc)
    x = get(paths[0] + "?" + links[paths[1]].split("?")[1])
    check("FM8 the link of one file does not open another", x.status_code == 403, x.status_code)
    x = [get(u).status_code for u in ("/", "/operator-page", "/clip-review", "/static/media_links.js", "/health")]
    check("FM9 pages and the shared script open without the key", x == [200] * 5, x)
    x = [get("/operator/status").status_code, get(f"/jobs/{jid}").status_code]
    check("FM10 the rest still needs the key", x == [403, 403], x)
    x = get(f"/v1/videos/{jid}/download").status_code
    check("FM11 the partner route still asks for the partner key, not for ours", x in (401, 403) and get(f"/v1/videos/{jid}/download", headers=OPH).status_code == x, x)
    p = subprocess.run(["./start_fake.sh"], cwd=os.path.dirname(os.path.abspath(__file__)), env=dict(os.environ), capture_output=True, text=True, timeout=120)
    time.sleep(3)
    old = get(links[paths[1]]).status_code
    new = requests.post(BASE + "/media-links", json={"paths": paths[1:2]}, headers=OPH, timeout=30).json()["links"][paths[1]]
    check("FM12 after a restart the old link is refused and a new one works", p.returncode == 0 and old == 403 and get(new).status_code == 200, (p.returncode, old))
    bad = [n for n, ok in RES if not ok]
    print(f"\n{len(RES) - len(bad)} PASS / {len(bad)} FAIL")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
