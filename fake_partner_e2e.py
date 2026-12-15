"""fake_partner_e2e.py - the NORMAL partner path end to end, on the FAKE instance (port 8001, zero cost, nothing leaves the machine). 2026-12-02.
Start the fake instance first (. ~/pvs_fake/env.sh && ./start_fake.sh), then:   python3 -u fake_partner_e2e.py      (about 5-10 minutes)

  E1  POST /v1/videos with a callback on 127.0.0.1          -> 200, an id, status processing (internal "queued" maps to "processing")
  E2  the same request by external_ref (GET /v1/videos?external_ref=)  -> the same job
  E3  the operator starts it ("Genera Video"), it finishes  -> done (an awaiting_approval is approved whole, as the operator would)
  E4  before the release                                    -> partner sees in_review, no video_url, download 400, NO webhook
  E5  the operator releases it (POST /jobs/{id}/release)    -> ONE webhook "completed" with id, external_ref, video_url
  E5s that webhook is signed with the partner's own secret (X-PVS-Timestamp, X-PVS-Signature)   (2026-12-13, block 250)
  E6  after the release                                     -> partner sees completed + the same video_url
  E7  download with the partner key                         -> 200, video/mp4, the SAME bytes as the operator's final file
  E8  download without a key / with another partner's key   -> refused (401 / not 200)
  E10 a second version (reassembly + release)              -> webhook version 2 ?v=2; ?v=1 / ?v=2 / no v give the right files
  E9  nothing for the partner leaves the machine except the callback on 127.0.0.1 (outbox)
  With PVS_E2E_PRESENTATION=novoice (2026-12-14, block 254): the request asks {"voice": false, "music": true, "captions": true}:
  P1  an invalid presentation is refused (422) and creates nothing
  P2  the draft has no narration (no file, mode "none"), on-screen texts on every scene, the presentation stored with a track
  P3  the final video has an audio track (the music) and lasts the 6 scenes + the lead/trail pads (no voice overflow)
  With PVS_E2E_PRESENTATION=silent (block 257): the same with {"voice": false, "music": false, "captions": true}: no music, an audio track of silence.
Safety: refuses to run unless /health says fake_providers true and the partner file is in the fake data folder; deletes nothing.
"""
import os, sys, json, time, uuid, random, threading, http.server, tempfile, hashlib
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fake_failure_paths import STATE, JOBS, BASE, OPH, check, info, outbox, set_faults, RES, now


def main():
    import requests
    from PIL import Image, ImageDraw
    import partner_api
    if not str(partner_api.PARTNERS_FILE).startswith(str(STATE)):
        print("ABORT: partner file is not in the fake data folder:", partner_api.PARTNERS_FILE)
        return 2
    if requests.get(BASE + "/health", timeout=5).json().get("fake_providers") is not True:
        print("ABORT: port 8001 is not a fake instance")
        return 2
    created = partner_api.create_partner("TEST fake-e2e " + uuid.uuid4().hex[:4])
    key, whsec = created["api_key"], created.get("webhook_secret") or ""
    other = partner_api.create_partner("TEST fake-e2e other " + uuid.uuid4().hex[:4])["api_key"]
    auth = {"Authorization": "Bearer " + key}
    tmp = Path(tempfile.mkdtemp(prefix="fakee2e_"))
    hooks = []
    signed = []      # (raw body, X-PVS-Timestamp, X-PVS-Signature, time received) of each webhook (block 250)

    class Local(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(tmp), **k)

        def log_message(self, *a):
            pass

        def do_POST(self):
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            signed.append((raw.decode("utf-8", "replace"), self.headers.get("X-PVS-Timestamp"), self.headers.get("X-PVS-Signature"), time.time()))
            try:
                hooks.append(json.loads(raw))
            except Exception:
                hooks.append({"raw": True})
            print("  [%s] WEBHOOK: %s" % (now(), json.dumps(hooks[-1], ensure_ascii=False)[:260]), flush=True)
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Local)
    local = "http://127.0.0.1:" + str(srv.server_port)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    d = tmp / "ph"
    d.mkdir()
    photos = []
    for i in range(8):
        r = random.Random("e2e-%d-%s" % (i, uuid.uuid4().hex))
        im = Image.new("RGB", (1600, 1200), tuple(r.randint(90, 220) for _ in range(3)))
        dr = ImageDraw.Draw(im)
        for _ in range(40):
            x, y = r.randint(0, 1400), r.randint(0, 1000)
            dr.rectangle([x, y, x + r.randint(40, 300), y + r.randint(40, 250)], fill=tuple(r.randint(0, 255) for _ in range(3)))
        im.save(d / ("%d.jpg" % i), quality=92)
        photos.append({"url": "%s/ph/%d.jpg?u=%s" % (local, i, uuid.uuid4().hex[:6]), "order": i, "category": ("living", "kitchen")[i % 2]})

    set_faults({})
    o0 = len(outbox())
    ext = "E2E-" + uuid.uuid4().hex[:8]
    body = {"external_ref": ext, "agency_name": "PVS FAKE E2E", "agency_external_id": "pvs-fake-e2e-" + ext[-8:],   # block 266: a NEW agency each run "property_name": "Prova e2e " + ext[-4:],
            "description": "Trilocale luminoso di prova, con cucina abitabile, due camere e balcone. " * 2,
            "features": [], "photos": photos, "voice_id": "", "callback_url": local + "/hook"}
    if os.getenv("PVS_E2E_LANGUAGE", "").strip().lower() == "en":   # 2026-12-11 (block 245): the same path with an English request
        body.update({"language": "en", "description": "Bright two-bedroom apartment for sale, with an eat-in kitchen and a balcony. " * 2})
    _pmode = os.getenv("PVS_E2E_PRESENTATION", "").strip().lower()
    novoice, silent = _pmode in ("novoice", "silent"), _pmode == "silent"   # silent (block 257): no voice, no music, texts
    if novoice:
        rb = requests.post(BASE + "/v1/videos", headers=auth, json=dict(body, external_ref=ext + "-bad", presentation={"voice": False, "music": "jazz-none"}), timeout=60)
        gb = requests.get(BASE + "/v1/videos", params={"external_ref": ext + "-bad"}, headers=auth, timeout=30)
        check("P1 an invalid presentation is refused (422) and creates nothing", rb.status_code == 422 and gb.status_code == 404, (rb.status_code, rb.text[:160], gb.status_code))
        body["presentation"] = {"voice": False, "music": (False if silent else True), "captions": True}
    r = requests.post(BASE + "/v1/videos", headers=auth, json=body, timeout=60)
    j = r.json() if r.status_code == 200 else {}
    jid = j.get("id")
    if novoice:   # block 266: a video without voice of a new agency is not held
        check("E1 POST /v1/videos -> 200, an id, processing (no voice: not held for the pronunciation)", r.status_code == 200 and jid and j.get("status") == "processing", (r.status_code, r.text[:200]))
    else:
        check("E1 (block 266) POST of a NARRATED video of a NEW agency -> 200, 'queued', reason, deadline and the user's sentence",
              r.status_code == 200 and jid and j.get("status") == "queued" and j.get("reason") == "waiting_agency_pronunciation" and j.get("expires_at")
              and "conferma" in str(j.get("message", "")).lower(), (r.status_code, r.text[:300]))
    if not jid:
        return 1
    if not novoice:
        agx = body["agency_external_id"]
        time.sleep(4)
        held = json.loads((JOBS / jid / "job_meta.json").read_text())
        pf = requests.get(BASE + "/v1/agencies/%s/profile" % agx, headers=auth, timeout=30)
        pfj = pf.json() if pf.status_code == 200 else {}
        check("H1 held: nothing built (no scenes), profile says NOT confirmed, proposal 'Pvs Fake E2E' (capitals dropped), 5 samples",
              held.get("status") == "queued" and not held.get("scenes_config") and pfj.get("pronunciation_confirmed") is False
              and pfj.get("pronunciation") == "Pvs Fake E2E" and pfj.get("pronunciation_samples_left") == 5, (held.get("status"), pf.status_code, pfj))
        sm = requests.post(BASE + "/v1/agencies/%s/pronunciation/sample" % agx, headers=auth, json={"pronunciation": "Pi Vi Es Fake"}, timeout=60)
        pf2 = requests.get(BASE + "/v1/agencies/%s/profile" % agx, headers=auth, timeout=30).json()
        check("H2 a pronunciation sample: 200 audio/mpeg, 4 samples left", sm.status_code == 200 and "audio/mpeg" in sm.headers.get("content-type", "")
              and pf2.get("pronunciation_samples_left") == 4, (sm.status_code, sm.headers.get("content-type"), pf2.get("pronunciation_samples_left")))
        pu = requests.put(BASE + "/v1/agencies/%s/profile" % agx, headers=auth, json={"pronunciation": "Pi Vi Es Fake", "pronunciation_confirmed": True}, timeout=60)
        time.sleep(3)
        g1 = requests.get(BASE + "/v1/videos/" + jid, headers=auth, timeout=30).json()
        check("H3 the partner confirms (PUT profile): confirmed, and the held video starts (no longer queued for the pronunciation)",
              pu.status_code == 200 and pu.json().get("pronunciation_confirmed") is True and g1.get("status") in ("processing", "in_review") and "reason" not in g1, (pu.status_code, pu.text[:200], g1))
    g = requests.get(BASE + "/v1/videos", params={"external_ref": ext}, headers=auth, timeout=30)
    gj = g.json() if g.status_code == 200 else {}
    gid = gj.get("id") if isinstance(gj, dict) else None
    check("E2 the job is found by external_ref", g.status_code == 200 and gid == jid, (g.status_code, g.text[:200]))

    # E3: the operator starts it
    for _ in range(90):
        try:
            if json.loads((JOBS / jid / "job_meta.json").read_text()).get("status") == "draft":
                break
        except Exception:
            pass
        time.sleep(2)
    if novoice:
        dm = json.loads((JOBS / jid / "job_meta.json").read_text())
        pres = dm.get("presentation") or {}
        caps = [c.get("caption") for c in dm.get("scenes_config") or []]
        check("P2 draft without voice: no narration, texts on every scene, presentation stored with a track",
              dm.get("narration_mode") == "none" and not dm.get("narration_path") and not (JOBS / jid / "narration.mp3").exists()
              and caps and all(caps) and pres.get("voice") is False and (not pres.get("music") if silent else bool(pres.get("music"))) and pres.get("captions") is True, (dm.get("narration_mode"), caps, pres))
    rs = requests.post(BASE + "/jobs/%s/start-generation" % jid, headers=OPH, timeout=60)
    info("start-generation -> HTTP %s %s" % (rs.status_code, rs.text[:100]))

    def meta():
        return json.loads((JOBS / jid / "job_meta.json").read_text())

    def wait(stop, secs):
        t0, last, m = time.time(), None, {}
        while time.time() - t0 < secs:
            m = meta()
            cur = (m.get("status"), str(m.get("message"))[:80])
            if cur != last:
                print("  [%s +%ds] %s | %s" % (now(), time.time() - t0, cur[0], cur[1]), flush=True)
                last = cur
            if m.get("status") in stop:
                return m
            time.sleep(3)
        return m

    m = wait(("done", "failed", "awaiting_approval"), 1500)
    if m.get("status") == "awaiting_approval":
        n = len(m.get("scenes_config") or [])
        info("the fake QC asked for a review: approving every scene (no redo), as the operator would")
        requests.post(BASE + "/jobs/%s/approve" % jid, headers=OPH, timeout=60,
                      data={"approval": json.dumps({"approved_scenes": list(range(n)), "redo_scenes": []})})
        m = wait(("done", "failed"), 600)
    check("E3 the job finishes (done) with a final video", m.get("status") == "done" and m.get("output_path") and Path(m["output_path"]).is_file(),
          (m.get("status"), m.get("message")))
    if m.get("status") != "done":
        return 1

    if novoice:
        import subprocess
        pr = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type:format=duration", "-of", "json", m["output_path"]],
                                       capture_output=True, text=True).stdout or "{}")
        dur = float((pr.get("format") or {}).get("duration") or 0)
        n_sc = len(m.get("scenes_config") or [])
        check("P3 the final video has the music as its audio and lasts the scenes + pads", "audio" in [x.get("codec_type") for x in pr.get("streams") or []]
              and n_sc * 5 - 2 <= dur <= n_sc * 5 + 4, (dur, n_sc, pr.get("streams")))

    # E4: before the release
    time.sleep(3)
    p0 = requests.get(BASE + "/v1/videos/" + jid, headers=auth, timeout=30).json()
    d0 = requests.get(BASE + "/v1/videos/%s/download" % jid, headers=auth, timeout=60)
    check("E4a before the release the partner sees in_review and no video_url", p0.get("status") == "in_review" and "video_url" not in p0, p0)
    check("E4b before the release the download is refused (400)", d0.status_code == 400, (d0.status_code, d0.text[:120]))
    check("E4c no webhook before the release", not [x for x in hooks if x.get("id") == jid], hooks)

    # E5: release
    rr = requests.post(BASE + "/jobs/%s/release" % jid, headers=OPH, timeout=60)
    info("release -> HTTP %s %s" % (rr.status_code, rr.text[:200]))
    if rr.status_code != 200:
        info("the release rule refused it; the operator's override (force) is used, as from the page")
        rr = requests.post(BASE + "/jobs/%s/release" % jid, params={"force": "true"}, headers=OPH, timeout=60)
        info("release force -> HTTP %s %s" % (rr.status_code, rr.text[:200]))
    t0 = time.time()
    while time.time() - t0 < 60 and not [x for x in hooks if x.get("id") == jid]:
        time.sleep(1)
    time.sleep(5)
    mine = [x for x in hooks if x.get("id") == jid]
    h = mine[0] if mine else {}
    check("E5 ONE webhook 'completed' with id, external_ref and video_url", rr.status_code == 200 and len(mine) == 1 and h.get("status") == "completed"
          and h.get("external_ref") == ext and str(h.get("video_url", "")).endswith("/v1/videos/%s/download?v=1" % jid)
          and h.get("version") == 1, (rr.status_code, mine))   # block 261: version 1 and the link ?v=1

    # E5s (block 250): the webhook carries the partner's own signature, verified as the partner would (partner_webhook.verify_signature)
    import partner_webhook
    mine_sig = [x for x in signed if ('"%s"' % jid) in x[0]]
    ok_sig = bool(whsec) and len(mine_sig) == 1 and partner_webhook.verify_signature(whsec, mine_sig[0][0], mine_sig[0][1], mine_sig[0][2], mine_sig[0][3])
    bad_sig = bool(mine_sig) and not partner_webhook.verify_signature("whsec_wrong", mine_sig[0][0], mine_sig[0][1], mine_sig[0][2], mine_sig[0][3])
    check("E5s the webhook is signed with the partner's secret (and a wrong secret fails)", ok_sig and bad_sig, [(m[1], (m[2] or "")[:12]) for m in mine_sig])

    # E6-E8
    p1 = requests.get(BASE + "/v1/videos/" + jid, headers=auth, timeout=30).json()
    check("E6 after the release the partner sees completed and the same video_url", p1.get("status") == "completed" and p1.get("video_url") == h.get("video_url"), p1)
    d1 = requests.get(BASE + "/v1/videos/%s/download" % jid, headers=auth, timeout=120)
    same = d1.status_code == 200 and hashlib.sha256(d1.content).hexdigest() == hashlib.sha256(Path(meta()["output_path"]).read_bytes()).hexdigest()
    check("E7 download with the partner key: 200, video/mp4, the same bytes as the operator's file",
          same and "video/mp4" in d1.headers.get("content-type", ""), (d1.status_code, d1.headers.get("content-type"), len(d1.content)))
    dv = requests.get(str(h.get("video_url")).replace("https://api.propertyvideostudioai.com", BASE), headers=auth, timeout=120)
    dv9 = requests.get(BASE + "/v1/videos/%s/download?v=9" % jid, headers=auth, timeout=30)
    check("E7b (block 261) the link of the webhook (?v=1) gives the same bytes; ?v=9 -> 404; GET says version 1",
          dv.status_code == 200 and dv.content == d1.content and dv9.status_code == 404 and p1.get("version") == 1, (dv.status_code, dv9.status_code, p1.get("version")))
    dn = requests.get(BASE + "/v1/videos/%s/download" % jid, timeout=30)
    do = requests.get(BASE + "/v1/videos/%s/download" % jid, headers={"Authorization": "Bearer " + other}, timeout=30)
    check("E8 download without a key or with another partner's key is refused", dn.status_code == 401 and do.status_code != 200, (dn.status_code, do.status_code))

    # E10 (block 263): a SECOND version of the delivered video, as Relinx will see it: reassembly (zero cost), release, webhook version 2
    import hashlib as _h
    sha = lambda b: _h.sha256(b).hexdigest()
    ra = requests.post(BASE + "/jobs/%s/narration/reassemble" % jid, headers=OPH, timeout=60)
    info("reassemble -> HTTP %s %s" % (ra.status_code, ra.text[:120]))
    time.sleep(5)
    wait(("done", "failed", "awaiting_approval"), 600)
    pm = requests.get(BASE + "/v1/videos/" + jid, headers=auth, timeout=30).json()
    check("E10a while the new version waits for the release the partner still sees version 1 and ?v=2 -> 404",
          pm.get("version") == 1 and pm.get("video_url", "").endswith("?v=1")
          and requests.get(BASE + "/v1/videos/%s/download?v=2" % jid, headers=auth, timeout=30).status_code == 404, pm)
    n_before = len([x for x in hooks if x.get("id") == jid])
    r2 = requests.post(BASE + "/jobs/%s/release" % jid, headers=OPH, timeout=60)
    if r2.status_code != 200:
        r2 = requests.post(BASE + "/jobs/%s/release" % jid, params={"force": "true"}, headers=OPH, timeout=60)
    info("second release -> HTTP %s %s" % (r2.status_code, r2.text[:160]))
    t0 = time.time()
    while time.time() - t0 < 60 and len([x for x in hooks if x.get("id") == jid]) <= n_before:
        time.sleep(1)
    h2 = ([x for x in hooks if x.get("id") == jid] or [{}])[-1]
    check("E10b second webhook 'completed': version 2, link ?v=2, updated_at", h2.get("status") == "completed" and h2.get("version") == 2
          and str(h2.get("video_url", "")).endswith("/download?v=2") and bool(h2.get("updated_at")), h2)
    m2 = meta()
    f1, f2 = Path(m2.get("delivered_files", {}).get("1", "")), Path(m2.get("delivered_files", {}).get("2", ""))
    g = lambda q: requests.get(BASE + "/v1/videos/%s/download%s" % (jid, q), headers=auth, timeout=120)
    a1, a2, a0 = g("?v=1"), g("?v=2"), g("")
    check("E10c ?v=1 = the first delivered file (same bytes as the first download), ?v=2 = the second file, no v = the second",
          f1.is_file() and f2.is_file() and a1.status_code == a2.status_code == a0.status_code == 200 and a1.content == d1.content
          and sha(a2.content) == sha(f2.read_bytes()) and a0.content == a2.content and sha(a1.content) == sha(f1.read_bytes()),
          (str(f1), str(f2), a1.status_code, a2.status_code, a0.status_code))
    p2 = requests.get(BASE + "/v1/videos/" + jid, headers=auth, timeout=30).json()
    check("E10d GET after the second release: version 2 and the same link as the webhook", p2.get("version") == 2 and p2.get("video_url") == h2.get("video_url"), p2)

    # E9
    out = [e for e in outbox()[o0:] if e.get("kind") not in ("email", "push")]
    external = [e for e in out if "127.0.0.1" not in json.dumps(e) and e.get("kind") in ("http", "webhook", "http_other")]
    check("E9 nothing for the partner left the machine (only the local callback)", not external, external[:3])

    bad = [n for n, ok in RES if not ok]
    print("\nRESULT: %d PASS / %d FAIL  (job %s)" % (len(RES) - len(bad), len(bad), jid))
    srv.shutdown()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
