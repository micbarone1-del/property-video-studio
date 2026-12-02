"""prod_post_payload.py - posts ONE partner request (a saved JSON payload) to PRODUCTION as our own test partner, like Relinx would (2026-11-17).

Usage (venv active, in the repo folder, inside screen: it must stay alive to receive the webhooks):   python3 prod_post_payload.py /tmp/marino_site_payload.json
2026-12-02 (register block 133): add  --until-release  to keep waiting (up to 72 h) after in_review until the operator releases the video, then
check the full partner path: ONE "completed" webhook, status completed + video_url, download with the key = the same bytes as the final file,
download without a key refused, and print the time per step (kpi_stats.step_times). Prints PASS/FAIL lines.
Safety: uses the partner "TEST prod-dryrun" (key in /root/pvs_prod_dryrun_key.txt, same as prod_dryrun.py); fresh external_ref (T-...);
callback goes to 127.0.0.1 only (no real partner is ever called); release mode stays manual (nothing is delivered); nothing is deleted anywhere.
The production auto-start then generates the video (about 8 EUR for 6 clips)."""
import os, sys, json, time, uuid, threading, http.server
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
BASE = os.environ.get("PVS_POST_BASE", "http://127.0.0.1:8000")
KEYFILE = Path("/root/pvs_prod_dryrun_key.txt")


def now():
    return time.strftime("%H:%M:%S", time.gmtime())


def main(argv):
    if len(argv) < 2:
        print(__doc__); return 2
    import requests
    from relinx_pilot_check import partner_wait_over
    key = os.environ.get("PVS_POST_KEY", "").strip()
    if not key:
        import partner_api
        if not str(partner_api.PARTNERS_FILE).startswith("/var/www/property-video-studio"):
            print("ABORT: the partner file is not in the production data folder:", partner_api.PARTNERS_FILE); return 2
        key = KEYFILE.read_text().strip() if KEYFILE.exists() else ""
        if not partner_api.verify_partner_key(key):
            key = partner_api.create_partner("TEST prod-dryrun")["api_key"]
            KEYFILE.write_text(key)
    hz = requests.get(BASE + "/health", timeout=5).json()
    if hz.get("fake_providers") is not False:
        print("ABORT: the target reports fake providers"); return 2
    hooks = []

    class Local(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            try:
                hooks.append(json.loads(raw))
            except Exception:
                hooks.append({"raw": True})
            print("  [%s] WEBHOOK received: %s" % (now(), json.dumps(hooks[-1], ensure_ascii=False)[:300]), flush=True)
            self.send_response(200); self.send_header("Content-Length", "0"); self.end_headers()

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Local)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    p = json.loads(Path(argv[1]).read_text())
    for k in ("external_ref", "agency_name", "description", "photos"):
        if not p.get(k):
            print("ABORT: the payload lacks", k); return 2
    p["external_ref"] = "T-%s-%s" % (str(p["external_ref"])[:30], uuid.uuid4().hex[:6])
    p["callback_url"] = "http://127.0.0.1:%d/hook" % srv.server_port
    auth = {"Authorization": "Bearer " + key}
    r = requests.post(BASE + "/v1/videos", headers=auth, json=p, timeout=90)
    print("POST -> HTTP", r.status_code, r.text[:200], flush=True)
    if r.status_code != 200:
        return 1
    jid = r.json()["id"]
    print("job id:", jid, "| external_ref:", p["external_ref"], flush=True)
    last, t0, over = None, time.time(), False
    while time.time() - t0 < 3000:
        try:
            g = requests.get(BASE + "/v1/videos/" + jid, headers=auth, timeout=30).json()
        except Exception:
            time.sleep(10); continue
        cur = (g.get("status"), str(g.get("message") or g.get("progress") or "")[:80])
        if cur != last:
            print("[%s] %s" % (now(), cur), flush=True); last = cur
        over = partner_wait_over(g.get("status"))
        if over:
            break
        time.sleep(15)
    time.sleep(3)
    print("FINAL status=%s%s | webhooks received: %d | job %s" % (last and last[0], "" if over else " (TIME OUT: not ready)", len(hooks), jid), flush=True)
    if "--until-release" not in argv:
        return 0
    return until_release(requests, auth, jid, p["external_ref"], hooks, last and last[0])


def until_release(requests, auth, jid, ext, hooks, status):
    """After in_review: wait for the operator's release, then check what the partner gets. Read only on the job; nothing deleted."""
    import hashlib, kpi_stats
    from relinx_pilot_check import partner_release_over
    bad = []

    def check(name, ok, detail=""):
        print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  -- " + str(detail)[:300]), flush=True)
        if not ok:
            bad.append(name)
    check("P1 before the release the partner sees in_review and no webhook", status == "in_review" and not [h for h in hooks if h.get("id") == jid], (status, hooks))
    print("[%s] waiting for the release from the operator page (up to 72 h)..." % now(), flush=True)
    t0, g = time.time(), {}
    while time.time() - t0 < 72 * 3600:
        try:
            g = requests.get(BASE + "/v1/videos/" + jid, headers=auth, timeout=30).json()
        except Exception:
            g = {}
        if partner_release_over(g.get("status")):
            break
        time.sleep(30)
    time.sleep(10)
    mine = [h for h in hooks if h.get("id") == jid]
    check("P2 the partner sees completed with a video_url", g.get("status") == "completed" and g.get("video_url"), g)
    check("P3 exactly ONE webhook 'completed' with id, external_ref and the same video_url",
          len(mine) == 1 and mine[0].get("status") == "completed" and mine[0].get("external_ref") == ext and mine[0].get("video_url") == g.get("video_url"), mine)
    meta = json.loads((Path(os.environ.get("PVS_JOBS_DIR", "/var/www/property-video-studio/jobs")) / jid / "job_meta.json").read_text())
    d = requests.get(BASE + "/v1/videos/%s/download" % jid, headers=auth, timeout=300)
    same = d.status_code == 200 and hashlib.sha256(d.content).hexdigest() == hashlib.sha256(Path(meta["output_path"]).read_bytes()).hexdigest()
    check("P4 download with the key: 200, video/mp4, the same bytes as the final file", same and "video/mp4" in d.headers.get("content-type", ""),
          (d.status_code, d.headers.get("content-type"), len(d.content)))
    n = requests.get(BASE + "/v1/videos/%s/download" % jid, timeout=30)
    check("P5 download without a key refused (401)", n.status_code == 401, n.status_code)
    r = kpi_stats.step_times(meta)
    check("P6 release time saved and the step times complete", bool(meta.get("released_at")) and r["complete"] and r["released"], (meta.get("released_at"), r))
    print("STEPS (min): " + " ".join("%s=%.1f" % (k, v / 60) for k, v in r["steps"].items())
          + " | automatico=%.1f manuale=%.1f | avvio %s, rilascio %s" % (r["auto_s"] / 60, r["manual_s"] / 60,
          "auto" if r["avvio_auto"] else "operatore", "auto" if r["rilascio_auto"] else "operatore"), flush=True)
    c = (meta.get("cost_actual") or {}).get("grand_total_eur")
    print("COST: %s EUR" % c, flush=True)
    print("RESULT: %d FAIL %s" % (len(bad), bad), flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
