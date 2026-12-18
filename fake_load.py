"""fake_load.py - T-V3 load test on the FAKE instance (port 8001, zero cost, nothing leaves the machine). 2026-12-17 (register 282).

Plays Relinx: N partner requests at once (several agencies, so the agency limit is not what is measured), then the operator path for every job
(Genera Video -> approve a QC stop -> release) with at most K jobs generating at the same time, as the production auto start does (K=2 there).
Measures: intake answers and time to draft, time per generated job, videos per hour, CPU load, RAM, the fake server's memory, disk per job.
Checks the four invariants (AUTOMATION_TEST_PLAN T-V3): no job lost, no double cost, final state correct and visible (API + exactly one webhook),
operator told at most once per stop.

The fake instance shares the machine with PRODUCTION: this tool lowers the fake server's priority (renice) and starts NO new fake job while a
production job is generating (read-only look at the production jobs folder); it never touches production.
    python3 -u fake_load.py --n 10 --parallel 2            (pilot)
    python3 -u fake_load.py --n 50 --parallel 2 [--agencies 5]
Safety: refuses to run unless /health says fake_providers true and the partner file is in the fake data folder; deletes nothing.
"""
import argparse, json, os, sys, time, threading, uuid, random, tempfile, http.server, shutil
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fake_failure_paths import JOBS, STATE, BASE, OPH, outbox

PROD_JOBS = Path("/var/www/property-video-studio/jobs")
KEYFILE = STATE / "load_key.txt"


def now():
    return time.strftime("%H:%M:%S")


def meta(jid):
    try:
        return json.loads((JOBS / jid / "job_meta.json").read_text())
    except Exception:
        return {}


def production_busy() -> list:
    """Production jobs generating right now (read only). A job held for the agency's pronunciation is not generating."""
    busy = []
    for f in PROD_JOBS.glob("*/job_meta.json"):
        try:
            if f.stat().st_mtime < time.time() - 3 * 86400:
                continue
            d = json.loads(f.read_text())
        except Exception:
            continue
        if d.get("status") in ("running", "queued") and not d.get("pronunciation_hold"):
            busy.append(f.parent.name)
    return busy


def fake_server_procs():
    import psutil
    out = []
    for p in psutil.process_iter(["pid", "cmdline", "username"]):
        cl = " ".join(p.info.get("cmdline") or [])
        if "uvicorn" in cl and "--port 8001" in cl:
            out.append(p)
    return out


def tree_rss_mb(procs):
    import psutil
    tot = 0
    for p in procs:
        try:
            for q in [p] + p.children(recursive=True):
                tot += q.memory_info().rss
        except psutil.Error:
            pass
    return round(tot / 1e6)


def main():
    import requests
    import psutil
    from PIL import Image, ImageDraw
    import partner_api
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--parallel", type=int, default=2)
    ap.add_argument("--agencies", type=int, default=0, help="default: one agency per 15 requests")
    ap.add_argument("--photos", type=int, default=7)
    ap.add_argument("--timeout-min", type=int, default=600)
    a = ap.parse_args()
    if not str(partner_api.PARTNERS_FILE).startswith(str(STATE)):
        print("ABORT: partner file is not in the fake data folder:", partner_api.PARTNERS_FILE)
        return 2
    hz = requests.get(BASE + "/health", timeout=5).json()
    if hz.get("fake_providers") is not True:
        print("ABORT: port 8001 is not a fake instance:", hz)
        return 2
    procs = fake_server_procs()
    for p in procs:   # lower priority: production keeps the CPU first (children started later inherit it)
        try:
            for q in [p] + p.children(recursive=True):
                q.nice(15)
        except psutil.Error:
            pass
    print("INFO fake server processes reniced to 15:", [p.pid for p in procs], flush=True)

    key = KEYFILE.read_text().strip() if KEYFILE.exists() else ""
    if not partner_api.verify_partner_key(key):
        key = partner_api.create_partner("TEST fake-load")["api_key"]
        KEYFILE.write_text(key)
    auth = {"Authorization": "Bearer " + key}
    n_ag = a.agencies or max(1, -(-a.n // 15))
    tmp = Path(tempfile.mkdtemp(prefix="fakeload_"))
    hooks, hlock = [], threading.Lock()

    class Local(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *x, **k):
            super().__init__(*x, directory=str(tmp), **k)

        def log_message(self, *x):
            pass

        def do_POST(self):
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            try:
                d = json.loads(raw)
            except Exception:
                d = {"raw": True}
            with hlock:
                hooks.append(d)
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Local)
    local = "http://127.0.0.1:" + str(srv.server_port)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    # one shared photo set per agency (photos are fetched by URL: distinct query strings make them distinct requests)
    def photos_for(tag):
        d = tmp / tag
        if not d.exists():
            d.mkdir()
            for i in range(a.photos):
                r = random.Random("%s-%d" % (tag, i))
                im = Image.new("RGB", (1600, 1200), tuple(r.randint(90, 220) for _ in range(3)))
                dr = ImageDraw.Draw(im)
                for _ in range(40):
                    x, y = r.randint(0, 1400), r.randint(0, 1000)
                    dr.rectangle([x, y, x + r.randint(40, 300), y + r.randint(40, 250)], fill=tuple(r.randint(0, 255) for _ in range(3)))
                im.save(d / ("%d.jpg" % i), quality=90)
        return [{"url": "%s/%s/%d.jpg?u=%s" % (local, tag, i, uuid.uuid4().hex[:8]), "order": i, "category": ("living", "kitchen", "bedrooms")[i % 3]}
                for i in range(a.photos)]

    run = time.strftime("%m%d_%H%M%S")
    samples, stop_sampler = [], threading.Event()

    def sampler():
        while not stop_sampler.is_set():
            vm = psutil.virtual_memory()
            samples.append({"t": round(time.time()), "load1": os.getloadavg()[0], "cpu": psutil.cpu_percent(interval=None),
                            "mem_used_gb": round((vm.total - vm.available) / 1e9, 2), "fake_rss_mb": tree_rss_mb(fake_server_procs()),
                            "disk_free_gb": round(shutil.disk_usage(str(JOBS)).free / 1e9, 1)})
            stop_sampler.wait(5)

    threading.Thread(target=sampler, daemon=True).start()
    out0 = len(outbox())

    # ── Phase A: intake burst ────────────────────────────────────────────────────
    def post(i):
        tag = "ag%02d" % (i % n_ag)
        body = {"external_ref": "L-%s-%03d" % (run, i), "agency_name": "PVS FAKE LOAD %s %s" % (run, tag), "agency_external_id": "pvs-fake-load-%s-%s" % (run, tag),
                "property_name": "Carico %s %03d" % (run, i), "description": "Trilocale luminoso di prova con cucina abitabile, due camere e balcone. " * 2,
                "features": [], "photos": photos_for(tag), "voice_id": "", "callback_url": local + "/hook"}
        t0 = time.time()
        try:
            r = requests.post(BASE + "/v1/videos", headers=auth, json=body, timeout=120)
            return {"i": i, "code": r.status_code, "secs": round(time.time() - t0, 2), "id": (r.json().get("id") if r.status_code == 200 else None),
                    "text": r.text[:120] if r.status_code != 200 else "", "name": body["property_name"]}
        except Exception as e:
            return {"i": i, "code": None, "secs": round(time.time() - t0, 2), "id": None, "text": str(e)[:120], "name": body["property_name"]}

    # a narrated video of an agency whose pronunciation is not confirmed waits (block 266): the load agencies are confirmed first,
    # as the partner does once per agency, so the run measures the normal path and not the hold
    for k in range(n_ag):
        tag = "ag%02d" % k
        r = requests.put(BASE + "/v1/agencies/pvs-fake-load-%s-%s/profile" % (run, tag), headers=auth, timeout=60,
                         json={"agency_name": "PVS FAKE LOAD %s %s" % (run, tag), "pronunciation": "Pi Vi Esse Fake %s" % tag, "pronunciation_confirmed": True})
        if r.status_code != 200 or not r.json().get("pronunciation_confirmed"):
            raise SystemExit("agency %s not confirmed: %s %s" % (tag, r.status_code, r.text[:200]))
        photos_for(tag)   # made here, once: the 10 parallel requests below must not create the same folder together
    print("[%s] Phase A: %d requests, %d agencies, 10 at a time" % (now(), a.n, n_ag), flush=True)
    tA = time.time()
    with ThreadPoolExecutor(10) as ex:
        posted = list(ex.map(post, range(a.n)))
    codes = {}
    for p in posted:
        codes[p["code"]] = codes.get(p["code"], 0) + 1
    print("[%s] intake answers: %s in %.0f s; slowest answer %.1f s" % (now(), codes, time.time() - tA, max(p["secs"] for p in posted)), flush=True)
    jobs = {p["id"]: {"name": p["name"], "posted": tA} for p in posted if p["id"]}

    # ── Phase B: drafts, then the operator queue with at most K generating ────────
    t_end = time.time() + a.timeout_min * 60
    state = {j: "intake" for j in jobs}
    paused_for_prod = 0
    while time.time() < t_end and any(s not in ("released", "failed", "lost") for s in state.values()):
        active = 0
        for j in list(jobs):
            m = meta(j)
            st = m.get("status")
            if state[j] == "intake":
                if st == "draft":
                    state[j] = "draft"; jobs[j]["draft_at"] = time.time()
                elif st == "failed":
                    state[j] = "failed"; jobs[j]["failed_at_intake"] = m.get("message")
                elif m.get("pronunciation_hold"):
                    state[j] = "failed"; jobs[j]["failed_at_intake"] = "held: agency pronunciation not confirmed (tool setup error)"
            elif state[j] == "generating":
                active += 1
                if st == "awaiting_approval" and not jobs[j].get("approved"):
                    n = len(m.get("scenes_config") or [])
                    requests.post(BASE + "/jobs/%s/approve" % j, headers=OPH, timeout=60,
                                  data={"approval": json.dumps({"approved_scenes": list(range(n)), "redo_scenes": []})})
                    jobs[j]["approved"] = True
                elif st == "done":
                    jobs[j]["done_at"] = time.time()
                    rr = requests.post(BASE + "/jobs/%s/release" % j, headers=OPH, timeout=60)
                    if rr.status_code != 200:
                        rr = requests.post(BASE + "/jobs/%s/release" % j, params={"force": "true"}, headers=OPH, timeout=60)
                    jobs[j]["release_code"] = rr.status_code
                    state[j] = "released"; active -= 1
                elif st == "failed":
                    jobs[j]["failed_msg"] = m.get("message"); state[j] = "failed"; active -= 1
        busy = production_busy()
        for j in [j for j in jobs if state[j] == "draft"]:
            if active >= a.parallel:
                break
            if busy:
                paused_for_prod += 1
                if paused_for_prod % 12 == 1:
                    print("[%s] production is generating %s: no new fake job started" % (now(), busy), flush=True)
                break
            r = requests.post(BASE + "/jobs/%s/start-generation" % j, headers=OPH, timeout=60)
            if r.status_code == 200:
                state[j] = "generating"; jobs[j]["started_at"] = time.time(); active += 1
            else:
                jobs[j]["start_refused"] = "%s %s" % (r.status_code, r.text[:100])
        done_n = sum(1 for s in state.values() if s in ("released", "failed"))
        if int(time.time()) % 60 < 5:
            print("[%s] %d/%d finished, %d generating, states %s" % (now(), done_n, len(jobs), active,
                  {k: list(state.values()).count(k) for k in set(state.values())}), flush=True)
        time.sleep(5)
    for j in state:
        if state[j] not in ("released", "failed"):
            state[j] = "lost"
    time.sleep(20)   # last webhooks
    stop_sampler.set()

    # ── Invariants and measures ──────────────────────────────────────────────────
    res = []
    def check(name, ok, info=""):
        res.append((name, bool(ok)))
        print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  -- " + str(info)[:300]), flush=True)

    lost = [j for j, s in state.items() if s == "lost"]
    check("V3-1 no job lost: every accepted request ends released or failed", not lost and len(jobs) == codes.get(200, 0), lost[:10])
    per = {j: [h for h in hooks if h.get("id") == j] for j in jobs}
    bad_hooks = {j: len(h) for j, h in per.items() if len(h) != 1}
    check("V3-2 exactly one webhook per job (completed or failed)", not bad_hooks, bad_hooks)
    wrong = []
    for j in jobs:
        g = requests.get(BASE + "/v1/videos/" + j, headers=auth, timeout=30).json()
        want = "completed" if state[j] == "released" else "failed"
        if g.get("status") != want:
            wrong.append((j, g.get("status"), state[j]))
    check("V3-3 final state correct and visible in the partner API", not wrong, wrong[:10])
    dbl = [j for j in jobs if len(meta(j).get("reworks") or []) > 0 or (meta(j).get("cost_actual") or {}).get("type") not in ("actual", None)]
    check("V3-4 no double cost (no rework cost entries, one actual cost record)", not dbl, dbl[:10])
    new_out = outbox()[out0:]
    mails = {}
    for o in new_out:
        if o.get("kind") == "email":
            for j, v in jobs.items():
                if v["name"] in str(o.get("subject")):
                    mails.setdefault(j, []).append(o.get("subject"))
    many = {j: s for j, s in mails.items() if len(s) != len(set(s))}
    check("V3-5 operator told at most once per subject per job", not many, many)

    gen = [v["done_at"] - v["started_at"] for v in jobs.values() if v.get("done_at") and v.get("started_at")]
    drafts = [v["draft_at"] - v["posted"] for v in jobs.values() if v.get("draft_at")]
    rel = [v for v in jobs.values() if v.get("done_at")]
    span = (max(v["done_at"] for v in rel) - min(v["started_at"] for v in rel)) if rel else 0
    disk = []
    for j in jobs:
        try:
            disk.append(sum(f.stat().st_size for f in (JOBS / j).rglob("*") if f.is_file()) / 1e6)
        except Exception:
            pass
    pk = lambda k: max((s[k] for s in samples), default=None)
    summary = {"run": run, "n": a.n, "parallel": a.parallel, "agencies": n_ag, "intake_codes": codes,
               "intake_slowest_s": max(p["secs"] for p in posted), "time_to_draft_s": [round(min(drafts)), round(sorted(drafts)[len(drafts) // 2]), round(max(drafts))] if drafts else None,
               "generation_s_min_median_max": [round(min(gen)), round(sorted(gen)[len(gen) // 2]), round(max(gen))] if gen else None,
               "videos_per_hour": round(len(rel) / (span / 3600), 1) if span else None, "released": len(rel),
               "failed": sum(1 for s in state.values() if s == "failed"), "lost": len(lost),
               "peak_load1": pk("load1"), "peak_cpu_pct": pk("cpu"), "peak_mem_used_gb": pk("mem_used_gb"), "peak_fake_rss_mb": pk("fake_rss_mb"),
               "disk_free_gb_start_end": [samples[0]["disk_free_gb"], samples[-1]["disk_free_gb"]] if samples else None,
               "disk_mb_per_job_median": round(sorted(disk)[len(disk) // 2], 1) if disk else None,
               "paused_for_production_cycles": paused_for_prod,
               "failures": [v.get("failed_msg") or v.get("failed_at_intake") for v in jobs.values() if v.get("failed_msg") or v.get("failed_at_intake")][:5],
               "checks": res}
    out = Path.home() / "pvs_fake" / ("results_load_%s_n%d_k%d.json" % (run, a.n, a.parallel))
    out.write_text(json.dumps({"summary": summary, "samples": samples}, indent=1))
    print(json.dumps(summary, indent=1), flush=True)
    print("RESULT: %d PASS / %d FAIL  -> %s" % (sum(1 for _, o in res if o), sum(1 for _, o in res if not o), out), flush=True)
    return 0 if all(o for _, o in res) else 1


if __name__ == "__main__":
    sys.exit(main())
