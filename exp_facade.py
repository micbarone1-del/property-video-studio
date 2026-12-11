"""exp_facade.py - blind study of the FACADE clip on the 360p draft tier (2026-11-04, Michele: "analizziamo facciate").

Why: in the volume check (drafts 3cfaa75f, c9e60007) the facade clips were wrong: 3cfaa75f scene 0 ran fast and NOT toward the building (the near-target rule written on
2026-11-04 says "aim at the ground in front of the building", the opposite of Michele's 2026-10-25 rule: the facade clip approaches the building); c9e60007 scene 0
had the plan 'static' and the facade still slid sideways fast over the cornice. Three variants on the SAME facade photos, 2 repetitions each, blind codes:
  G  ground    the production prompt as it is today (director near-target text: aim at the ground / drive in front of the building)
  B  building  the same chain, but the director's plan is overridden AFTER it answers: always a very slow forward push-in toward "the base of the front wall of the building"
               (still near, so it can be reached calmly within five seconds, but it is the BUILDING that is approached). The first attempt, changing the director's facade
               sentence, was stopped: the director kept choosing the road / the ground (3cfaa75f) or 'static' (c9e60007), so B would have been the same prompt as G
  S  still     the production prompt of G turned into the locked-off version (exp_prompt_ab.lock: "Stationary view, locked off camera ...")
The prompts of G and B are the REAL production prompts: video_generation.generate_video_single runs unchanged, only the final Luma call is intercepted (its prompt is
captured, nothing is sent, nothing is spent there; the director and the description cost a few cents of Claude). The clips are then generated at 360p with the same
Luma call exp_prompt_ab uses. Drafts are only read. Own spend cap (every started clip counts).

Round 2 (2026-11-04, after the blind judgement of run 1104_144423: G 5 clearly bad, B 9 good / 2 bad / 3 partial, S not really still and people/cars invented):
  D1  the director with the ORIGINAL facade rule (PVS_DIRECTOR_NEAR=0: toward the building, Michele's 2026-10-25 rule), a MINIMAL move (end view scale 1.05 instead of 1.12, a sentence
      without metres: the anchor ends only slightly larger in the frame) and the outdoor FROZEN-SCENE rule (buildings, vehicles, trees, signs and any figure fixed in place)
  D2  the same director and the same frozen-scene rule, but the normal move of today (scale 1.12, the old sentence): separates the effect of the rule from the effect of the small move
Round 3 (2026-11-04, Michele: "dobbiamo usare tutte le raccomandazioni"): L = the camera-only prompt Luma's support recommended (one sentence, no room description, no metres, no rules, no
  move/movement/down words, no names of things that can move, no rotation: a static plan becomes "Stationary view of the [room]. Locked off camera."), P = the production prompt of today.
  The anchor stays what the director chooses for each scene (not one fixed target). Compare with the G/B/S judgements already given.

Round 7 (2026-12-09, PREV-1, register 187-188, Michele's ok up to 4 EUR): production data show DEEP facades with the EYE target on the building rush (judge "fast" 17/24) while
  the same kind of scene with the target "centre of the frame" did not (0/8; small, not random). F0 = the production chain of today; F1 = the same chain, but a forward plan aims at
  camera_plan.CENTRE_ANCHOR with the slow sentence (exactly the production fallback, safe_plan). Scenes are given as JOB:SCENE (deep facades of real jobs, only read).
  python3 exp_facade.py run JOB:SCENE,JOB:SCENE,... --set f [--reps 2] [--cap 3.0] --go

  python3 exp_facade.py plan   JOB1,JOB2,... [--set d]            free: lists the facade scenes found ('exterior' scenes)
  python3 exp_facade.py run    JOB1,JOB2,... [--set d] [--reps 2] [--cap 4.5] [--max-scenes 12] --go     --set d = round 2 (D1, D2); --set c [--skip N] = round 5, the loop (C0..C3); --set e = round 4 (E1, E2, E3: eye-level anchor, words cleaned, camera only + height); --set l [--per-cat 2] = round 3 (P production vs L Luma-recommended, scenes of ALL categories); default = round 1 (G, B, S)
  python3 exp_facade.py reveal RUN_ID
  PVS_JOBS_DIR = where the drafts are (test instance: /var/www/pvs_test_jobs); PVS_VOLUME_SCRATCH = where the videos go (production scratch, served on port 8000)
"""
import json
import os
import random
import re
import string
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import exp_volume as ev

import test_runs   # block 236: data (keys, spend, captures) in the permanent store, clips in a run folder with a card
OUT = test_runs.results_dir(ev.SCRATCH) / "facade"
BUILDING_TARGET = "the base of the front wall of the building"
VARIANTS = ("G", "B", "S")
VARIANTS_D = ("D1", "D2")
VARIANTS_E = ("E1", "E2", "E3")      # round 4: E1 = production + eye-level director, E2 = E1 with the words Luma advised against removed, E3 = camera-only + same height/direction + eye-level director
VARIANTS_C = ("C0", "C1", "C2", "C3")   # round 5 (the loop): C0 = E1 reference, C1 = Luma recipe for still scenes, C2 = words cleaned, C3 = short camera-only WITH the speed words
VARIANTS_F = ("F0", "F1")   # round 7 (PREV-1): F0 = production today, F1 = forward plans aim at the centre of the frame (the production fallback)
SKIP = 0              # --skip N: take the scenes after the first N of each category (hold-out)
VARIANTS_L = ("P", "L")      # round 3: P = production prompt as it is today, L = the prompt Luma's support recommended (camera only)
ROOM_LABEL = {"living": "living room", "kitchen": "kitchen", "bedrooms": "bedroom", "bathrooms": "bathroom", "exterior": "building facade", "outdoor": "terrace"}
FORBIDDEN = re.compile(r"\b(move|moves|moving|moved|movement|movements|down)\b", re.I)                      # Luma support 2026-11-04: the model assigns these to the camera / pulls things into motion
MOVABLE = re.compile(r"\b(curtains?|plants?|water|trees?|flags?|vehicles?|cars?|people|persons?|figures?|wind)\b", re.I)   # Luma support: do not name things that can move
CATEGORY = "exterior"


def facade_scenes(job_ids) -> list:
    """[(job, scene_index)] of the 'exterior' scenes of the drafts."""
    out = []
    for jid in job_ids:
        try:
            meta = json.loads((ev.JOBS_DIR / jid / "job_meta.json").read_text())
        except Exception:
            continue
        for i, sc in enumerate(meta.get("scenes_config") or []):
            if str(sc.get("category") or sc.get("room") or "").lower() == CATEGORY:
                out.append((jid, i))
    return out


def building_plan(plan: dict) -> dict:
    """The director's plan with its move and target replaced: a very slow forward push-in toward the base of the front wall (travel short, scale of a short travel)."""
    import movement_director as md
    p = dict(plan)
    p.update(move="forward", target=BUILDING_TARGET, travel="short", slow=True, scale=md._clip_scale("short"), sentence=md.forward_sentence(BUILDING_TARGET, True))
    return p


FROZEN_OUTDOOR = ("frozen photograph of a still outdoor scene: every building, wall, balcony, window, door, gate, parked vehicle, tree, sign, flag, shadow and every figure present "
                  "is fixed in its place and keeps exactly the same")
_FROZEN_RE = re.compile(r"frozen photograph of [^:]*:\s*every .*?keeps exactly the same", re.S | re.I)


def frozen_outdoor(prompt: str) -> tuple:
    """(prompt with the interior list of fixed things replaced by the outdoor one, 1 if the clause was NOT found). Positive wording only: nothing says 'no people'."""
    new, n = _FROZEN_RE.subn(FROZEN_OUTDOOR, prompt, count=1)
    return new, (0 if n else 1)


def minimal_sentence(target: str) -> str:
    """Round 2 move sentence: no metres (Luma does not measure them), the goal is a framing: the anchor ends only slightly larger than at the start."""
    import movement_director as md
    return (f"Extremely slow, barely perceptible straight forward camera push-in toward {target}, the camera keeps the same height and direction, "
            f"{target} ends only slightly larger in the frame than at the start, {md.TAIL}")


def minimal_plan(plan: dict) -> dict:
    """D1: when the director chose a forward move, keep ITS anchor and make the move minimal (end view scale 1.05); any other plan is left as it is."""
    import movement_director as md
    p = dict(plan)
    if p.get("move") == "forward" and p.get("target"):
        p.update(slow=True, travel="short", scale=md.STATIC_SCALE, sentence=minimal_sentence(p["target"]))
    return p


class _env:
    def __init__(self, **kw):
        self.kw = kw
    def __enter__(self):
        self.old = {k: os.environ.get(k) for k in self.kw}
        os.environ.update(self.kw)
    def __exit__(self, *a):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def lint(prompt: str) -> dict:
    """{'forbidden': [...], 'movable': [...]}: the words Luma's support advised against, found in a prompt (deterministic, free)."""
    return {"forbidden": sorted({m.group(0).lower() for m in FORBIDDEN.finditer(prompt)}), "movable": sorted({m.group(0).lower() for m in MOVABLE.finditer(prompt)})}


def l_prompt(plan: dict, category: str) -> tuple:
    """(prompt L, 1 if the director's move was not a plain forward one and became a locked-off shot). Camera only; no room description, no metres, no rules, no negations.
    Rotation and sideways glides are avoided (Luma support), so they become the 'Stationary view ... Locked off camera' recipe."""
    room = ROOM_LABEL.get(str(category or "").lower(), "room")
    if plan and plan.get("move") == "forward" and plan.get("target"):
        return f"Slow steady forward push-in toward {plan['target']}.", 0
    return f"Stationary view of the {room}. Locked off camera.", 1


def sanitize(prompt: str) -> str:
    """E2: the prompt without the words Luma's support advised against: move/moves/moving/movement/down are rephrased, names of things that can move are dropped.
    Deterministic text surgery only (no new content); the result is checked with lint() by the caller."""
    out = re.sub(r"\bmovements?\b", "camera motion", prompt, flags=re.I)
    out = re.sub(r"\bmoves\b", "changes", out, flags=re.I)
    out = re.sub(r"\b(?:moving|moved|move)\b", "going", out, flags=re.I)
    out = re.sub(r"\bdown\b", "along", out, flags=re.I)
    out = MOVABLE.sub("", out)
    out = re.sub(r"\s+([,.])", r"\1", out)
    out = re.sub(r"(?:,\s*){2,}", ", ", out)
    out = re.sub(r"\(\s*,", "(", out)
    return re.sub(r"[ \t]{2,}", " ", out)


def l2_prompt(plan: dict, category: str) -> str:
    """E3: camera only, plus the sentence the support did not forbid and L lacked: the camera keeps its height and direction. A static plan becomes a very slow
    push-in toward the centre (Michele: a completely still picture, bzv, is not acceptable)."""
    if plan and plan.get("move") == "forward" and plan.get("target"):
        target = plan["target"]
    else:
        target = "the centre of the frame"
    return f"Slow steady forward push-in toward {target}, the camera keeps the same height and direction."


def pick_scenes(job_ids, per_cat: int, skip: int = 0) -> list:
    """[(job, scene, category)]: up to per_cat scenes of EACH category over the drafts, in draft order."""
    seen, out = {}, []
    for jid in job_ids:
        try:
            meta = json.loads((ev.JOBS_DIR / jid / "job_meta.json").read_text())
        except Exception:
            continue
        for i, sc in enumerate(meta.get("scenes_config") or []):
            cat = str(sc.get("category") or sc.get("room") or "").lower()
            if not cat:
                continue
            n = seen.get(cat, 0)
            seen[cat] = n + 1
            if skip <= n < skip + per_cat:
                out.append((jid, i, cat))
    return out


def capture_prompt(job: str, i: int, force_building: bool = False, transform=None):
    """(prompt, plan text) the production chain would send to Luma for this scene. The Luma call is replaced by a function that only records the prompt."""
    import movement_director as md
    import video_generation as vg
    if not vg.LUMA_DIRECT:
        raise SystemExit("LUMA_DIRECT is off: refusing (the fal.ai path would spend and is not the production path)")
    img, kw, _ = ev.scene_args(job, i)
    got = []
    saved = (vg._generate_luma_direct, vg._generate_luma, vg._generate_veo, vg.FAL_FALLBACK_ENABLED, md.plan)
    vg._generate_luma_direct = lambda image_url, prompt, *a, **k: (got.append(prompt), None)[1]
    vg._generate_luma = vg._generate_veo = lambda *a, **k: None
    vg.FAL_FALLBACK_ENABLED = False
    used = []      # the plan the chain REALLY used (the director's history file holds its own answer, before any override)
    real_plan = md.plan

    def recording_plan(*a, **k):
        p = real_plan(*a, **k)
        if p and force_building:
            p = building_plan(p)
        elif p and transform:
            p = transform(p)
        used.append(p)
        return p
    md.plan = recording_plan
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = OUT / f"cap_{job}_{i}_{''.join(random.choice(string.ascii_lowercase) for _ in range(5))}.mp4"
    try:
        vg.generate_video_single(str(img), 5, str(tmp), **kw)
    finally:
        vg._generate_luma_direct, vg._generate_luma, vg._generate_veo, vg.FAL_FALLBACK_ENABLED, md.plan = saved
    pl = used[-1] if used else None
    capture_prompt.last_plan = pl          # the plan dict itself (round 3 builds prompt L from it)
    return (got[0] if got else None), (f"{pl.get('move')} -> {pl.get('target')}" if pl else "?"), img


def build_cases_l(scenes):
    """Round 3: P (production prompt of today) and L (camera-only) for each scene. Exterior scenes use the director with the ORIGINAL facade rule (PVS_DIRECTOR_NEAR=0) for BOTH."""
    cases = []
    for job, i, cat in scenes:
        env = {"PVS_DIRECTOR_NEAR": "0"} if cat in ("exterior", "outdoor") else {}
        with _env(**env):
            pp, pplan, img = capture_prompt(job, i)
        plan = getattr(capture_prompt, "last_plan", None)
        if not pp or not plan:
            ev.say(f"{job}:{i} no production prompt captured: skipped"); continue
        lp, became_static = l_prompt(plan, cat)
        ev.say(f"{job}:{i} [{cat}] plan: {pplan}{' -> L locked off' if became_static else ''}\n    L: {lp}\n    lint P {lint(pp)} | lint L {lint(lp)}")
        cases.append({"job": job, "scene": i, "img": str(img), "prompts": {"P": pp, "L": lp}, "plans": {"P": pplan, "L": "locked off" if became_static else pplan}})
    return cases


SPEED_WORDS = "extremely slow and subtle, smooth constant slow speed"


def c3_prompt(plan: dict, c0_prompt: str) -> str:
    """C3: camera only, WITH the speed words (round 4 showed camera-only prompts rushed: speeds 10-28 against 6-9 for the long ones). A still plan keeps the production prompt."""
    if plan and plan.get("move") == "forward" and plan.get("target"):
        return f"Extremely slow, smooth constant-speed forward camera push-in toward {plan['target']}, the camera keeps the same height and direction, {SPEED_WORDS}."
    return c0_prompt


def c1_prompt(plan: dict, c0_prompt: str, category: str) -> str:
    """C1: Luma's recipe for a still scene replaces the production still prompt; a forward plan stays C0."""
    if plan and plan.get("move") == "forward" and plan.get("target"):
        return c0_prompt
    return f"Stationary view of the {ROOM_LABEL.get(str(category or '').lower(), 'room')}. Locked off camera."


def build_cases_c(scenes):
    """Round 5: four configurations of the loop, all with the eye-level director."""
    cases = []
    for job, i, cat in scenes:
        with _env(PVS_DIRECTOR_EYE="1"):
            c0, plan_text, img = capture_prompt(job, i)
        plan = getattr(capture_prompt, "last_plan", None)
        if not c0 or not plan:
            ev.say(f"{job}:{i} no production prompt captured: skipped"); continue
        pr = {"C0": c0, "C1": c1_prompt(plan, c0, cat), "C2": sanitize(c0), "C3": c3_prompt(plan, c0)}
        ev.say(f"{job}:{i} [{cat}] plan: {plan_text}\n    C3: {pr['C3'][:140]}\n    lint " + " | ".join(f"{k} {lint(v)}" for k, v in pr.items() if k != "C0"))
        cases.append({"job": job, "scene": i, "img": str(img), "prompts": pr, "plans": {k: plan_text for k in pr}})
    return cases


def build_cases_e(scenes):
    """Round 4: the director runs with the EYE-level rule (PVS_DIRECTOR_EYE=1); same chain as production for E1, then E2 (words removed) and E3 (camera only)."""
    cases = []
    for job, i, cat in scenes:
        with _env(PVS_DIRECTOR_EYE="1"):
            e1, plan_text, img = capture_prompt(job, i)
        plan = getattr(capture_prompt, "last_plan", None)
        if not e1 or not plan:
            ev.say(f"{job}:{i} no production prompt captured: skipped"); continue
        e2 = sanitize(e1)
        e3 = l2_prompt(plan, cat)
        ev.say(f"{job}:{i} [{cat}] EYE plan: {plan_text}\n    E3: {e3}\n    lint E1 {lint(e1)} | E2 {lint(e2)} | E3 {lint(e3)}")
        cases.append({"job": job, "scene": i, "img": str(img), "prompts": {"E1": e1, "E2": e2, "E3": e3}, "plans": {"E1": plan_text, "E2": plan_text, "E3": plan_text}})
    return cases


def centre_plan(plan: dict) -> dict:
    """F1: a forward plan keeps everything but aims at the centre of the frame, with the slow sentence: the same text safe_plan (production) sends."""
    import camera_plan
    import movement_director as md
    p = dict(plan)
    if p.get("move") == "forward":
        p.update(target=camera_plan.CENTRE_ANCHOR, slow=True, travel="short", scale=md._clip_scale("short"), sentence=md.forward_sentence(camera_plan.CENTRE_ANCHOR, True))
    return p


def given_scenes(items) -> list:
    """['JOB:SCENE', ...] -> [(job, scene)]."""
    out = []
    for x in items:
        job, _, sc = x.partition(":")
        if job and sc.isdigit():
            out.append((job, int(sc)))
    return out


def build_cases_f(scenes):
    """Round 7: F0 (production) and F1 (centre target) for each given deep facade scene. Two director calls per scene (each variant gets its own, as production would)."""
    cases = []
    for job, i in scenes:
        f0, f0plan, img = capture_prompt(job, i)
        f1, f1plan, _ = capture_prompt(job, i, transform=centre_plan)
        if not f0 or not f1:
            ev.say(f"{job}:{i} no production prompt captured: skipped"); continue
        ev.say(f"{job}:{i} F0 plan: {f0plan}\n{job}:{i} F1 plan: {f1plan}\n    F1 prompt starts: {f1[:170]}")
        cases.append({"job": job, "scene": i, "img": str(img), "prompts": {"F0": f0, "F1": f1}, "plans": {"F0": f0plan, "F1": f1plan}})
    return cases


def build_cases(job_ids, max_scenes, variants=VARIANTS, per_cat=2):
    import exp_prompt_ab as ab
    cases = []
    if variants == VARIANTS_F:
        return build_cases_f(given_scenes(job_ids)[:max_scenes])
    if variants == VARIANTS_E:
        return build_cases_e(pick_scenes(job_ids, per_cat)[:max_scenes])
    if variants == VARIANTS_C:
        return build_cases_c(pick_scenes(job_ids, per_cat, SKIP)[:max_scenes])
    if variants == VARIANTS_L:
        return build_cases_l(pick_scenes(job_ids, per_cat)[:max_scenes])
    for job, i in facade_scenes(job_ids)[:max_scenes]:
        if variants == VARIANTS_D:
            with _env(PVS_DIRECTOR_NEAR="0"):        # the original facade rule: toward the building (Michele 2026-10-25)
                d2, d2plan, img = capture_prompt(job, i)
                d1, d1plan, _ = capture_prompt(job, i, transform=minimal_plan)
            if not d1 or not d2:
                ev.say(f"{job}:{i} no production prompt captured: skipped"); continue
            d1, m1 = frozen_outdoor(d1); d2, m2 = frozen_outdoor(d2)
            ev.say(f"{job}:{i} D1 plan used: {d1plan}\n    D1 prompt starts: {d1[:170]}\n{job}:{i} D2 plan used: {d2plan}\n    frozen clause not found: D1 {m1} D2 {m2}")
            cases.append({"job": job, "scene": i, "img": str(img), "prompts": {"D1": d1, "D2": d2}, "plans": {"D1": d1plan, "D2": d2plan}})
            continue
        g, gplan, img = capture_prompt(job, i)
        b, bplan, _ = capture_prompt(job, i, True)
        if not g or not b:
            ev.say(f"{job}:{i} no production prompt captured: skipped"); continue
        s, miss = ab.lock(g)
        ev.say(f"{job}:{i} G plan used: {gplan}\n    G prompt starts: {g[:150]}\n{job}:{i} B plan used: {bplan}\n    B prompt starts: {b[:150]}\n{job}:{i} S clauses not found: {miss}")
        cases.append({"job": job, "scene": i, "img": str(img), "prompts": {"G": g, "B": b, "S": s}, "plans": {"G": gplan, "B": bplan, "S": "locked off"}})
    return cases


def run(job_ids, reps, cap, max_scenes, go, variants=VARIANTS, per_cat=2):
    if variants == VARIANTS_F:
        scenes = given_scenes(job_ids)
    else:
        scenes = pick_scenes(job_ids, per_cat, SKIP) if variants in (VARIANTS_L, VARIANTS_E, VARIANTS_C) else facade_scenes(job_ids)
    ev.say(f"{len(scenes)} facade scene(s): {scenes}")
    n_clips = min(len(scenes), max_scenes) * len(variants) * reps
    ev.say(f"{n_clips} clips x {ev.CLIP_USD} = {round(n_clips * ev.CLIP_USD, 2)} USD (cap {cap})")
    if not go:
        ev.say("Nothing done (no --go)."); return 0
    from dotenv import load_dotenv
    load_dotenv(ev.HERE / ".env")
    ev.OUT = OUT; ev.SPEND = OUT / "spend.json"
    import exp_prompt_ab as ab
    base = ev.spent()      # 2026-12-09: the cap is for THIS run (spend.json keeps the total of every round, about 19 USD already)
    ev.say(f"spend.json total before this run: {base:.2f} USD; cap for this run: {cap} USD of Luma clips")
    cases = build_cases(job_ids, max_scenes, variants, per_cat)
    tasks = []
    for c in cases:
        for v in variants:
            for r in range(reps):
                tasks.append((c, v, r + 1))
    random.shuffle(tasks)
    run_id = time.strftime("%m%d_%H%M%S")
    run_dir = test_runs.start("facade", scratch=ev.SCRATCH, run_id=run_id)
    codes, key = set(), []

    def code():
        while True:
            c = "".join(random.choice(string.ascii_lowercase) for _ in range(3))
            if c not in codes:
                codes.add(c); return c
    coded = [(code(), c, v, r) for c, v, r in tasks]

    def one(t):
        cd, c, v, r = t
        if ev.spent() - base + ev.CLIP_USD > cap:
            return {"code": cd, "case": f"{c['job']}:{c['scene']}", "variant": v, "rep": r, "ok": False, "why": "cap"}
        ev.add_spend(ev.CLIP_USD, f"{c['job']}:{c['scene']} {v}")
        out = run_dir / f"{cd}.mp4"
        ok = ab.generate_luma(Path(c["img"]), c["prompts"][v], out)
        row = {"code": cd, "case": f"{c['job']}:{c['scene']}", "variant": v, "rep": r, "ok": bool(ok and out.exists()), "plan": c["plans"][v], "prompt": c["prompts"][v]}
        if row["ok"]:
            row["speed"] = ev.probe(out)
        ev.say(f"{row['case']} {cd} {'ok' if row['ok'] else 'FAILED'}")
        return row
    with ThreadPoolExecutor(max_workers=3) as ex:
        key = list(ex.map(one, coded))
    (OUT / f"key_{run_id}.json").write_text(json.dumps(key, ensure_ascii=False, indent=1))
    ev.say("=" * 20, "VIDEOS (one per facade scene, codes in yellow; judge each code: hallucination / direction / speed)")
    for c in cases:
        mine = [k for k in key if k["case"] == f"{c['job']}:{c['scene']}" and k["ok"]]
        random.shuffle(mine)
        parts = []
        for k in mine:
            lab = run_dir / f"lab_{k['code']}.mp4"
            if ev.label_clip(run_dir / f"{k['code']}.mp4", lab, k["code"]):
                parts.append(lab)
        name = f"{'lum' if variants in (VARIANTS_L, VARIANTS_E, VARIANTS_C) else 'facade'}_{run_id}_{c['job']}_{c['scene']}.mp4"
        if parts and ev.concat(parts, run_dir / name):
            ev.say(f"{c['job']} scena {c['scene']}: {test_runs.public(run_dir, name)}\n   ordine: {' '.join(k['code'] for k in mine)}")
    ev.say(f"RUN {run_id} done. Look at the codes, tell me what you see, THEN: python3 exp_facade.py reveal {run_id}")
    return 0


def reveal(run_id):
    for k in json.loads((OUT / f"key_{run_id}.json").read_text()):
        sp = k.get("speed") or {}
        print(k["code"], k["case"], k["variant"], f"rep{k['rep']}", "ok" if k["ok"] else "FAILED", f"e_all={sp.get('e_all', 0):.2f}", k.get("plan", ""))
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]

    def opt(name, default):
        return a[a.index(name) + 1] if name in a else default
    SKIP = int(opt("--skip", "0"))
    if len(a) >= 2 and a[0] in ("plan", "run"):
        sys.exit(run([x for x in a[1].split(",") if x], int(opt("--reps", "2")), float(opt("--cap", "4.5")), int(opt("--max-scenes", "12")), a[0] == "run" and "--go" in a, {"d": VARIANTS_D, "l": VARIANTS_L, "e": VARIANTS_E, "c": VARIANTS_C, "f": VARIANTS_F}.get(opt("--set", ""), VARIANTS), int(opt("--per-cat", "2"))))
    elif len(a) >= 2 and a[0] == "reveal":
        sys.exit(reveal(a[1]))
    print(__doc__)
