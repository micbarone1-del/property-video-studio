"""2026-12-19 (F4-L1, register 291): Luma direct waits for a free slot (at most LUMA_MAX_IN_FLIGHT generations in this process) and retries a
429 create answer (Luma's concurrent / rate limit, not billed) after a wait. Fake HTTP, no network, no key, no cost.
Q1 two 429 then accepted: the clip is collected, 3 create calls, waits 15 s and 30 s
Q2 always 429: no clip, 6 create calls (1 + 5 retries), clear message "HTTP 429 (limite Luma, ritentato 5 volte)", no lost-generation note
Q3 402 (credits) and 422 (bad input): no retry, one create call, same notes as before
Q4 10 generations started together: never more than 4 in flight at the same time; all 10 collected
Q5 no free slot within the wait: no create call at all, clear message
Q6 the slot is given back after a failure (exception, 429, timeout): a following generation runs
Q8 a read time-out on a retry (after a 429): not sent again, noted as maybe billed
Q9 429 then 402: no more retries, the 402 message
Q10 a 429 that names a generation id is not sent again
Q7 one production caller, the request body is unchanged (model, resolution, start_frame, end_frame)
"""
import os, sys, json, threading, time as _time, types
sys.path.insert(0, os.getcwd())
os.environ["LUMA_API_KEY"] = "test-key"; os.environ.pop("PVS_FAKE_PROVIDERS", None)
for _m in ("fal_client", "anthropic"):
    try: __import__(_m)
    except ImportError: sys.modules[_m] = types.ModuleType(_m)
import video_generation as vg

fails = []
def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))
    if not cond: fails.append(name)

class Resp:
    def __init__(self, code, payload): self.status_code, self._p, self.text = code, payload, json.dumps(payload)
    def json(self): return self._p

real_sleep = _time.sleep
sleeps = []
def fake_sleep(s): sleeps.append(s)
vg.time.sleep = fake_sleep

def setup(create_codes, done=True):
    calls = {"post": 0, "bodies": []}
    codes = list(create_codes)
    def post(url, **kw):
        calls["post"] += 1; calls["bodies"].append(kw.get("json"))
        c = codes.pop(0) if codes else 201
        return Resp(c, {"id": "g1"} if c in (200, 201) else {"detail": "Rate limit exceeded" if c == 429 else "x"})
    def get(url, **kw):
        return Resp(200, {"state": "completed", "output": [{"url": "http://x/v.mp4"}]} if done else {"state": "dreaming"})
    vg.requests.post, vg.requests.get = post, get
    for k in ("direct_error", "lost_generation", "bad_input"):
        setattr(vg._LUMA_STATE, k, None)
    sleeps.clear()
    return calls

c = setup([429, 429, 201])
url = vg._generate_luma_direct("http://x/i.jpg", "p", 5)
check("Q1 two 429 then accepted: clip collected, 3 creates, waits 15 + 30 s", url == "http://x/v.mp4" and c["post"] == 3 and sleeps[:2] == [15, 30], (url, c["post"], sleeps[:3]))

c = setup([429] * 10)
url = vg._generate_luma_direct("http://x/i.jpg", "p", 5)
check("Q2 always 429: no clip, 1 + 5 creates, clear message, no lost note",
      url is None and c["post"] == 6 and "HTTP 429 (limite Luma, ritentato 5 volte)" in (vg._LUMA_STATE.direct_error or "")
      and not vg._LUMA_STATE.lost_generation and [s for s in sleeps if s >= 15] == [15, 30, 60, 90, 120], (c["post"], vg._LUMA_STATE.direct_error, sleeps))

c = setup([402]); url = vg._generate_luma_direct("http://x/i.jpg", "p", 5)
ok402 = url is None and c["post"] == 1 and "402" in (vg._LUMA_STATE.direct_error or "")
c = setup([422]); url = vg._generate_luma_direct("http://x/i.jpg", "p", 5)
check("Q3 402 / 422: no retry, notes as before", ok402 and url is None and c["post"] == 1 and vg._LUMA_STATE.bad_input is True)

# Q4: real concurrency, real (short) sleeps inside the poll
vg.time.sleep = lambda s: real_sleep(0.02)
inflight = {"now": 0, "max": 0}; lk = threading.Lock()
def post4(url, **kw):
    with lk:
        inflight["now"] += 1; inflight["max"] = max(inflight["max"], inflight["now"])
    return Resp(201, {"id": "g"})
n_get = {}
def get4(url, **kw):
    tid = threading.get_ident()
    n_get[tid] = n_get.get(tid, 0) + 1
    if n_get[tid] >= 5:
        n_get[tid] = 0
        with lk:
            inflight["now"] -= 1
        return Resp(200, {"state": "completed", "output": [{"url": "http://x/v.mp4"}]})
    return Resp(200, {"state": "dreaming"})
vg.requests.post, vg.requests.get = post4, get4
out = []
ths = [threading.Thread(target=lambda: out.append(vg._generate_luma_direct("http://x/i.jpg", "p", 5))) for _ in range(10)]
[t.start() for t in ths]; [t.join() for t in ths]
check("Q4 10 together: never more than 4 in flight, all 10 collected", inflight["max"] <= vg.LUMA_MAX_IN_FLIGHT == 4 and out.count("http://x/v.mp4") == 10, (inflight, out.count("http://x/v.mp4")))

# Q5: all slots taken, short wait
vg.time.sleep = fake_sleep
taken = [vg._LUMA_SLOTS.acquire(blocking=False) for _ in range(vg.LUMA_MAX_IN_FLIGHT)]
saved = vg.LUMA_SLOT_MAX_WAIT_SECS; vg.LUMA_SLOT_MAX_WAIT_SECS = 0.2   # (production: 1200 s)
c = setup([201]); url = vg._generate_luma_direct("http://x/i.jpg", "p", 5)
check("Q5 no free slot: no create call, clear message", all(taken) and url is None and c["post"] == 0 and "nessun posto libero" in (vg._LUMA_STATE.direct_error or ""))
for _ in taken: vg._LUMA_SLOTS.release()
vg.LUMA_SLOT_MAX_WAIT_SECS = saved

# Q6: failures give the slot back
def boom(url, **kw): raise RuntimeError("network down")
vg.requests.post = boom
for _ in range(6): vg._generate_luma_direct("http://x/i.jpg", "p", 5)
c = setup([429] * 10)
for _ in range(5): vg._generate_luma_direct("http://x/i.jpg", "p", 5)
free = [vg._LUMA_SLOTS.acquire(blocking=False) for _ in range(4)]
[vg._LUMA_SLOTS.release() for f in free if f]
check("Q6 after exceptions and 429s all 4 slots are free again", all(free), free)

import requests as _rq
seq = []
def post8(url, **kw):
    seq.append(1)
    if len(seq) == 1: return Resp(429, {"detail": "Rate limit exceeded"})
    raise _rq.exceptions.ReadTimeout("read timed out")
for k in ("direct_error", "lost_generation", "bad_input"): setattr(vg._LUMA_STATE, k, None)
vg.requests.post = post8
url = vg._generate_luma_direct("http://x/i.jpg", "p", 5)
check("Q8 read time-out on a retry: 2 creates only, noted as maybe billed", url is None and len(seq) == 2
      and (vg._LUMA_STATE.lost_generation or {}).get("reason") == "create_read_timeout_maybe_billed", (len(seq), vg._LUMA_STATE.lost_generation))
c = setup([429, 402]); url = vg._generate_luma_direct("http://x/i.jpg", "p", 5)
check("Q9 429 then 402: 2 creates, 402 message", url is None and c["post"] == 2 and "402" in (vg._LUMA_STATE.direct_error or ""))
calls10 = []
def post10(url, **kw):
    calls10.append(1); return Resp(429, {"id": "g-billed", "detail": "x"})
for k in ("direct_error", "lost_generation", "bad_input"): setattr(vg._LUMA_STATE, k, None)
vg.requests.post = post10
url = vg._generate_luma_direct("http://x/i.jpg", "p", 5)
check("Q10 a 429 naming a generation id is not sent again and is counted as maybe billed", url is None and len(calls10) == 1
      and (vg._LUMA_STATE.lost_generation or {}).get("reason") == "429_with_id_maybe_billed" and "con id" in (vg._LUMA_STATE.direct_error or ""))

src = open("video_generation.py", encoding="utf-8").read()
c = setup([201]); vg._generate_luma_direct("http://x/i.jpg", "PROMPT", 5, aspect_ratio="9:21", end_frame_url="http://x/e.jpg", resolution="720p")
b = c["bodies"][0]
check("Q7 one production caller; body unchanged (ray-3.2, prompt, 9:21 -> 9:16, resolution, start/end frame)",
      src.count("_generate_luma_direct(image_url, final_prompt") == 1 and b["model"] == "ray-3.2" and b["prompt"] == "PROMPT" and b["aspect_ratio"] == "9:16"
      and b["video"]["resolution"] == "720p" and b["video"]["start_frame"]["url"] == "http://x/i.jpg" and b["video"]["end_frame"]["url"] == "http://x/e.jpg", b)

print("RESULT: %d FAIL" % len(fails) if fails else "RESULT: ALL PASS")
sys.exit(1 if fails else 0)
