"""tools/speck_scan.py - 2026-12-11 (register block 228, Michele): zero-cost detector of small bright specks that FLOAT in a clip
("neve", f3c15388 scene 6). Read only: it opens clips, writes nothing under jobs/. Experiment, not used by the app yet.

Method (full resolution, no thumbnails): for consecutive frames sampled at FPS, the previous frame is warped onto the current one with
dense optical flow (the camera move), so everything that moves WITH the scene cancels out. What is left are things that move on their
own. A speck = a small (AREA_MIN..AREA_MAX px) bright blob in that residual (white top-hat above THRESH). Score of a clip = median count
of specks per frame pair after the first second (the photo and frame 0 are clean: the specks appear after 1-2 s).

STATUS 2026-12-11 (block 229): NOT a working detector yet. On f3c15388 scene 6 (the only known positive) the total count is ~650 vs
50-90 for the other scenes of the job, but exteriors with moving foliage/grass score 1,000-1,900 (false alarms), and the smooth-surface
count (specks on walls/doors only) does not separate the positive. Needs more labelled positive clips before any threshold.

Run: venv/bin/python tools/speck_scan.py CLIP.mp4 [CLIP2.mp4 ...] [--json OUT.json]
"""
import json
import sys

import cv2
import numpy as np

FPS = 6            # sampled frames per second
SCALE = 0.5        # flow computed at half size (speed); residual and blobs at full size
THRESH = 28        # top-hat brightness of a speck (0-255)
AREA_MIN, AREA_MAX = 2, 80
SKIP_SECS = 1.0
SMOOTH_WIN = 21    # px window for the smoothness test
SMOOTH_SD = 6.0    # local std below this = smooth surface


def _frames(path):
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 24
    step = max(1, int(round(fps / FPS)))
    i = 0
    while True:
        ok, f = cap.read()
        if not ok:
            break
        if i % step == 0:
            yield i / fps, cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
        i += 1
    cap.release()


def _warp(prev, cur):
    """prev warped onto cur with Farneback flow computed at SCALE."""
    h, w = cur.shape
    a = cv2.resize(prev, None, fx=SCALE, fy=SCALE)
    b = cv2.resize(cur, None, fx=SCALE, fy=SCALE)
    flow = cv2.calcOpticalFlowFarneback(b, a, None, 0.5, 4, 21, 3, 5, 1.1, 0)
    flow = cv2.resize(flow, (w, h)) / SCALE
    gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    return cv2.remap(prev, gx + flow[..., 0], gy + flow[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


_K = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))


def _specks(cur, warped):
    """Small bright blobs present in cur but not in the warped previous frame."""
    th_cur = cv2.morphologyEx(cur, cv2.MORPH_TOPHAT, _K)
    th_prev = cv2.morphologyEx(warped, cv2.MORPH_TOPHAT, _K)
    th_prev = cv2.dilate(th_prev, np.ones((5, 5), np.uint8))   # tolerate small flow errors
    resid = cv2.subtract(th_cur, th_prev)
    m = (resid > THRESH).astype(np.uint8)
    n, _, stats, cents = cv2.connectedComponentsWithStats(m, connectivity=8)
    keep = [(int(cents[i][0]), int(cents[i][1])) for i in range(1, n) if AREA_MIN <= stats[i, cv2.CC_STAT_AREA] <= AREA_MAX]
    # Only specks on SMOOTH surfaces count (walls, doors, floors, sky): foliage, grass and gravel move on their own and give
    # thousands of false specks (first calibration, block 228). Smoothness = local std of the median-filtered previous frame.
    base = cv2.medianBlur(warped, 5).astype(np.float32)
    mu = cv2.blur(base, (SMOOTH_WIN, SMOOTH_WIN))
    sd = np.sqrt(np.maximum(cv2.blur(base * base, (SMOOTH_WIN, SMOOTH_WIN)) - mu * mu, 0))
    smooth = [(x, y) for x, y in keep if sd[min(y, sd.shape[0] - 1), min(x, sd.shape[1] - 1)] < SMOOTH_SD]
    return keep, smooth


def scan(path):
    prev = None
    per = []
    for t, g in _frames(path):
        if prev is not None and t >= SKIP_SECS:
            k, sm = _specks(g, _warp(prev, g))
            per.append((round(t, 2), len(k), len(sm)))
        prev = g
    counts = [c for _, c, _ in per]
    smooth = [c for _, _, c in per]
    med = lambda v: float(np.median(v)) if v else None
    return {"clip": path, "pairs": len(per), "median": med(counts), "smooth_median": med(smooth),
            "p90": float(np.percentile(counts, 90)) if counts else None, "max": max(counts) if counts else None, "per_frame": per}


if __name__ == "__main__":
    args = sys.argv[1:]
    out = None
    if "--json" in args:
        i = args.index("--json"); out = args[i + 1]; args = args[:i] + args[i + 2:]
    res = []
    for p in args:
        r = scan(p)
        res.append(r)
        print(f"{r['median']!s:>6} {r['smooth_median']!s:>5} {r['max']!s:>5}  {p}", flush=True)
    if out:
        json.dump(res, open(out, "w"), indent=1)
