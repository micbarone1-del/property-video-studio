"""exp_orientation.py - MEASUREMENT (paid, small): can Claude tell a rotated photo? 2026-12-02 (register block 138). Michele's ok: about 3 EUR, cap 5 EUR.

Why: job 575efc11 got a sideways bathroom photo; the clip was sideways with an invented second toilet and the clip QC passed it (it compares
the clip with the photo, which was already sideways). The orientation word added on 2026-11-30 found 14/16 simulated rotations but 0/2 real
rotated bathrooms. This script measures, on the SAME photos, two methods. Nothing in the app changes.
  A  the app's current question (listing_scraper._describe_photo_bytes, third word: upright / sideways / inverted), one photo per call
  B  relative: the photo and its 3 other quarter turns in ONE call (labelled A-D), "which one is the right way up?"
Sample: orientation_sample.json (30 upright photos from finished jobs, chosen and checked by eye by Claude: 12 bathrooms, 6 bedrooms, 6 kitchens,
3 living rooms, 3 exteriors; duplicates removed) + 1 REAL sideways bathroom (job 575efc11 scene_005). Each upright photo is turned by 0, 90,
180 and 270 degrees; the real one is used as it is.

Run as root in the production folder (it needs the Claude key from .env; it only READS job photos):
    cd /var/www/property-video-studio && . venv/bin/activate && python3 -u /home/pvsdev/property-video-studio/exp_orientation.py
Results: /tmp/pvs_orientation/results.json and summary.txt (readable by pvsdev). Stops before the cost would pass CAP_EUR.
"""
import io, json, os, sys, time, base64
from pathlib import Path

PROD = "/var/www/property-video-studio"
sys.path.insert(0, PROD)                       # the production modules and their settings, not pvsdev's copy
os.chdir(PROD)
import listing_scraper as ls                   # noqa: E402  (loads .env from the production folder)
from PIL import Image                          # noqa: E402

CAP_EUR = 5.0
HERE = Path(__file__).resolve().parent
OUT = Path("/tmp/pvs_orientation")
LETTERS = "abcd"
PROMPT_B = (
    "These are FOUR copies of the SAME real-estate photo. Each copy is turned by a different amount (a quarter turn apart). "
    "They are given in order and labelled A, B, C and D.\n"
    "Which ONE copy shows the scene the right way up? The right way up means: the floor or the ground is at the BOTTOM, the ceiling or the "
    "sky is at the TOP, walls, door frames and windows are vertical, and fixtures that stand on the floor (toilet, bidet, bathtub, shower "
    "tray, bed, sofa, table, kitchen units) rest on the bottom edge, not on a side or at the top. Look at gravity, not at the style."
    "\n\nYou may write ONE short sentence of reasoning first. Then finish with ONE final line of exactly this form: ANSWER: <letter>"
)


def spent():
    u = ls._claude_usage
    return u["extra_cost_eur"] + ls.claude_cost_eur(u["input_tokens"], u["output_tokens"])


def jpeg(img):
    b = io.BytesIO()
    img.save(b, "JPEG", quality=90)
    return b.getvalue()


def b64(img):
    return ls._image_b64_for_vision(jpeg(img))


def expected_word(rot):
    return {0: "upright", 90: "sideways", 180: "inverted", 270: "sideways"}[rot]


def main():
    sample = json.loads((HERE / "orientation_sample.json").read_text())
    OUT.mkdir(parents=True, exist_ok=True)
    os.chmod(OUT, 0o755)
    print("model for both methods:", ls.vision_model() or ls.MODEL, "| cap", CAP_EUR, "EUR | photos", len(sample), flush=True)
    rows = []
    for n, item in enumerate(sample):
        if spent() > CAP_EUR - 0.40:
            print("STOP: the cap would be passed; spent %.2f EUR" % spent(), flush=True)
            break
        base = Image.open(item["path"]).convert("RGB")
        rots = [None] if item.get("real_sideways") else [0, 90, 180, 270]
        for rot in rots:
            v = base if rot is None else base.rotate(rot, expand=True)       # PIL turns counter-clockwise
            _what, _src, orient, ok_a = ls._describe_photo_bytes(jpeg(v), "orient-%d-%s" % (n, rot))
            cands = [b64(v.rotate(90 * k, expand=True)) for k in range(4)]   # copy k = v turned by a further 90*k
            word, ok_b = ls._vision_word_from_b64(cands, PROMPT_B, "orient-b-%d-%s" % (n, rot), words=1,
                                                  max_tokens=ls.VISION_REASONING_TOKENS, marker="answer:", model=ls.vision_model() or ls.MODEL)
            pick = LETTERS.index(word[0]) if word[:1] in LETTERS else None
            want = None if rot is None else (4 - rot // 90) % 4
            row = {"n": n, "category": item["category"], "path": item["path"], "rot": rot, "a_word": orient, "a_ok": ok_a,
                   "a_right": None if rot is None else (orient == expected_word(rot)), "b_word": word, "b_pick": pick, "b_want": want,
                   "b_right": None if rot is None else (pick == want)}
            rows.append(row)
            print("%2d %-9s rot=%-4s A=%-9s %s  B=%s want=%s %s  spent=%.3f" % (
                n, item["category"], rot, orient, "" if row["a_right"] is None else ("ok" if row["a_right"] else "WRONG"),
                pick, want, "" if row["b_right"] is None else ("ok" if row["b_right"] else "WRONG"), spent()), flush=True)
    (OUT / "results.json").write_text(json.dumps(rows, indent=1))
    lines = []
    for meth in ("a", "b"):
        for label, cond in (("upright photos (0)", lambda r: r["rot"] == 0), ("turned photos (90/180/270)", lambda r: r["rot"] in (90, 180, 270)),
                            ("turned BATHROOMS", lambda r: r["rot"] in (90, 180, 270) and r["category"] == "bathrooms")):
            sel = [r for r in rows if cond(r)]
            good = sum(1 for r in sel if r[meth + "_right"])
            lines.append("method %s, %s: %d right of %d" % (meth.upper(), label, good, len(sel)))
    real = [r for r in rows if r["rot"] is None]
    for r in real:
        lines.append("REAL sideways bathroom %s: method A said %s; method B picked copy %s (check by eye which copy is upright)" % (r["path"], r["a_word"], r["b_pick"]))
    lines.append("cost: %.3f EUR in %d calls" % (spent(), ls._claude_usage["calls"]))
    (OUT / "summary.txt").write_text("\n".join(lines) + "\n")
    for p in OUT.iterdir():
        os.chmod(p, 0o644)
    print("\n".join(lines), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
