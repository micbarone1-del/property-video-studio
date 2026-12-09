"""test_photo_orientation.py - 2026-12-02 (register blocks 139-140): portrait photos are discarded in the selection, turned landscape photos are turned back.
Pure: no network, no spend (Claude and the downloads are replaced). Each test photo has a red band on its real FLOOR; the fake Claude picks the copy whose
red band is at the bottom, which is what the measured method B does on real photos (90/90 turned photos, 36/36 bathrooms, block 139)."""
import io, os, sys, base64
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.pop("PVS_ORIENTATION_CHECK", None)
from PIL import Image, ImageDraw
import listing_scraper as ls
ls.MIN_PHOTO_LONG_SIDE = 500     # 2026-12-09: the test photos are small (800 px); the size check (check_photo_size, S1-S8 below) is tested on its own

FAILS = 0


def check(name, ok, info=""):
    global FAILS
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  -- " + str(info)[:300])); FAILS += 0 if ok else 1


def upright(w, h):
    """A photo the right way up: grey, with a red band on the floor (bottom)."""
    im = Image.new("RGB", (w, h), (150, 150, 150))
    ImageDraw.Draw(im).rectangle([0, int(h * 0.6), w, h], fill=(220, 20, 20))    # thick: the 16:9 cut of the video drops part of the bottom
    return im


def jpeg(im):
    b = io.BytesIO(); im.save(b, "JPEG", quality=92); return b.getvalue()


def red_at_bottom(im):
    import photo_format
    im = im.convert("RGB"); im = im.crop(photo_format.border_box(im, max_frac=0.45, soft=3)); w, h = im.size   # the fake looks at the photo, not at a white frame
    bottom = im.crop((0, int(h * 0.9), w, h)).resize((1, 1)).getpixel((0, 0))
    return bottom[0] > 150 and bottom[1] < 100


CALLS = []
MODE = {"answer": "auto"}


def fake_sender(b64_images, prompt, label="", words=1, max_tokens=20, marker="", model=""):
    CALLS.append((len(b64_images), prompt))
    if MODE["answer"] == "fail":
        return "", False
    if MODE["answer"] == "unclear":
        return "", True
    for k, b in enumerate(b64_images):
        if red_at_bottom(Image.open(io.BytesIO(base64.b64decode(b)))):
            return "abcd"[k], True
    return "", True


FILES = {}


class Resp:
    def __init__(self, content): self.status_code, self.content = 200, content
    def raise_for_status(self): pass


ls._vision_word_from_b64 = fake_sender
ls.requests.get = lambda u, timeout=20, **kw: Resp(FILES[u.split("?")[0]])

cases = {
    "http://x/upright.jpg": upright(800, 600),                                          # 1 landscape, right way up
    "http://x/inverted.jpg": upright(800, 600).rotate(180, expand=True),                 # 4 landscape upside down -> turn, keep
    "http://x/landscape_sideways.jpg": upright(800, 600).rotate(90, expand=True),        # 3 landscape saved sideways (file is 600x800) -> turn, keep
    "http://x/portrait.jpg": upright(600, 800),                                          # 1 portrait, right way up -> out
    "http://x/portrait_sideways.jpg": upright(600, 800).rotate(270, expand=True),        # 2 portrait saved sideways (file is 800x600) -> out
}
padded = Image.new("RGB", (1200, 800), (255, 255, 255)); padded.paste(upright(450, 800), (375, 0))   # a portrait photo in a white landscape frame (white on the sides); the edge is OFF the 8-px JPEG grid: blurred columns (soft edge)
cases["http://x/portrait_padded.jpg"] = padded
for u, im in cases.items():
    FILES[u] = jpeg(im)
photos = [{"url": u, "category": "living"} for u in cases]

ls._PHOTO_TURN.clear(); CALLS.clear()
summary = ls.check_photo_orientation(photos)
by = {p["url"].rsplit("/", 1)[1]: p for p in photos}
check("O1 a landscape photo the right way up: kept, no turn", not by["upright.jpg"].get("portrait_rejected") and not ls._PHOTO_TURN.get("http://x/upright.jpg") and ls.photo_exclusion(by["upright.jpg"]) is None)
check("O2 a landscape photo upside down: kept and turned by 180", not by["inverted.jpg"].get("portrait_rejected") and ls._PHOTO_TURN.get("http://x/inverted.jpg") == 180, ls._PHOTO_TURN)
check("O3 a landscape photo saved sideways: kept and turned by a quarter", not by["landscape_sideways.jpg"].get("portrait_rejected") and ls._PHOTO_TURN.get("http://x/landscape_sideways.jpg") in (90, 270), ls._PHOTO_TURN)
check("O4 a portrait photo the right way up: out, reason 'foto verticale'", by["portrait.jpg"].get("portrait_rejected") and ls.photo_exclusion(by["portrait.jpg"]) == "foto verticale", ls.photo_exclusion(by["portrait.jpg"]))
check("O5 a portrait photo saved sideways (the file looks landscape): out", by["portrait_sideways.jpg"].get("portrait_rejected") and ls.photo_exclusion(by["portrait_sideways.jpg"]) == "foto verticale")
check("O6 a portrait photo inside a white landscape frame (site copies): out (the white border does not count)", by["portrait_padded.jpg"].get("portrait_rejected"))
check("O7 one call per photo, the 4 turns in ONE call", len(CALLS) == len(cases) and all(n == 4 for n, _ in CALLS), [n for n, _ in CALLS])
check("O8 the summary counts the photos out and the photos turned", summary.get("portrait_out") == 3 and summary.get("turned") == 2 and summary.get("checked") == 6, summary)
check("O9 the counts per reason include 'foto verticale'", ls.exclusion_counts(photos).get("foto verticale") == 3, ls.exclusion_counts(photos))

f = ls.fetch_photo_bytes("http://x/inverted.jpg", as_used=False)
check("O10 every later download of a turned photo gives it the right way up (original bytes)", f["ok"] and red_at_bottom(Image.open(io.BytesIO(f["content"]))))
f = ls.fetch_photo_bytes("http://x/landscape_sideways.jpg")
im = Image.open(io.BytesIO(f["content"]))
check("O11 ... and the cut used by the video is landscape and the right way up", f["ok"] and im.size[0] > im.size[1] and red_at_bottom(im), im.size)
f = ls.fetch_photo_bytes("http://x/upright.jpg", as_used=False)
check("O12 a photo with no turn is downloaded exactly as before", f["ok"] and f["content"] == FILES["http://x/upright.jpg"])

for mode in ("fail", "unclear"):
    MODE["answer"] = mode; ls._PHOTO_TURN.clear()
    ph = [{"url": "http://x/portrait_sideways.jpg", "category": "living"}, {"url": "http://x/inverted.jpg", "category": "living"}]
    ls.check_photo_orientation(ph)
    check("O13 %s answer: nothing changes (no photo out, no turn), as today" % mode, not any(p.get("portrait_rejected") for p in ph) and not ls._PHOTO_TURN)
MODE["answer"] = "auto"

os.environ["PVS_ORIENTATION_CHECK"] = "0"; CALLS.clear(); ls._PHOTO_TURN.clear()
ph = [{"url": "http://x/portrait.jpg", "category": "living"}]
s = ls.check_photo_orientation(ph)
check("O14 switch off (PVS_ORIENTATION_CHECK=0): no call, nothing changes", not CALLS and not ph[0].get("portrait_rejected") and s.get("checked") == 0)
os.environ.pop("PVS_ORIENTATION_CHECK")

ph = [{"url": "http://x/portrait.jpg", "category": "uncategorized", "category_source": "partner_floorplan"}, {"url": "", "category": "living"}]
CALLS.clear(); ls.check_photo_orientation(ph)
check("O15 floor plans and photos without an address are not asked about", not CALLS)

check("O16 the question is the measured one (method B, register block 139)", "FOUR copies of the SAME real-estate photo" in ls.ORIENTATION_PROMPT and "ANSWER: <letter>" in ls.ORIENTATION_PROMPT)

api = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "api_server.py"), encoding="utf-8").read()
import re
pairs = re.findall(r"scraper\.check_photo_orientation[^\n]*\n[^\n]*scraper\.resolve_uncategorized_photos", api)
check("O17 both workflows (URL and partner) check the orientation right BEFORE the other photo checks", len(pairs) == 2, len(pairs))

# O19-O23 (review, register block 140)
_orig = (ls.rank_photos_by_quality, ls.filter_missing_feature_candidates, ls.filter_poor_quality_candidates, ls.order_distinct_views)
ls.rank_photos_by_quality = lambda cat, lst: lst
ls.filter_missing_feature_candidates = ls.filter_poor_quality_candidates = ls.order_distinct_views = lambda by: None
pool = [{"url": "u_portrait", "category": "kitchen", "portrait_rejected": True}, {"url": "u_mark", "category": "kitchen", "overlay_rejected": True},
        {"url": "u_dup", "category": "kitchen", "duplicate_of": "u_ok"}, {"url": "u_ok", "category": "kitchen"}]
by = ls._categorize_and_rank_photos(pool, ["kitchen"])
check("O19 the selection never takes an excluded photo (portrait, watermark/logo, duplicate): only the usable one is a candidate (job 0ad424d8 used a marked kitchen)",
      [x["url"] for x in by["kitchen"]] == ["u_ok"], [x["url"] for x in by["kitchen"]])
ls._PHOTO_TURN.clear()
report = {"candidate_urls": {"kitchen": ["u_sel", "u_portrait", "u_turned"]}, "selected": {"kitchen": [{"url": "u_sel"}]},
          "photo_audit": [{"url": "u_sel"}, {"url": "u_portrait", "excluded": "foto verticale", "turn": 90}, {"url": "u_turned", "turn": 180}]}
alt = ls.pick_alternative_photo(report, "kitchen")
check("O20 the alternative photo of a rework skips excluded photos and takes the turned one", (alt.get("photo") or {}).get("url") == "u_turned", alt)
check("O21 ... and the turn found at selection time is known again (it lives in the job's report, also after a restart)", ls._PHOTO_TURN.get("u_turned") == 180, ls._PHOTO_TURN)
ls.rank_photos_by_quality, ls.filter_missing_feature_candidates, ls.filter_poor_quality_candidates, ls.order_distinct_views = _orig
ls._PHOTO_TURN.clear(); ls._PHOTO_TURN["http://x/inverted.jpg"] = 180
MODE["answer"] = "unclear"; ls.check_photo_orientation([{"url": "http://x/inverted.jpg", "category": "living"}]); MODE["answer"] = "auto"
check("O22 an unclear answer never removes a turn already found (e.g. by another job on the same photo)", ls._PHOTO_TURN.get("http://x/inverted.jpg") == 180)
wallshot = Image.new("RGB", (800, 600), (150, 150, 150)); ImageDraw.Draw(wallshot).rectangle([0, 360, 800, 600], fill=(220, 20, 20))
ImageDraw.Draw(wallshot).rectangle([0, 0, 296, 600], fill=(255, 255, 255))                 # a blown-out white wall on ONE side, 37 % of the width
FILES["http://x/wall.jpg"] = jpeg(wallshot); ph = [{"url": "http://x/wall.jpg", "category": "living"}]
ls.check_photo_orientation(ph)
check("O23 a landscape photo with a white wall on ONE side is not measured as portrait (the wide trim needs equal bars on both sides)", not ph[0].get("portrait_rejected"))
import photo_format
wall = Image.new("RGB", (800, 600), (250, 250, 250)); ImageDraw.Draw(wall).rectangle([300, 0, 500, 600], fill=(120, 90, 60))
check("O18 border_box without the new limit is unchanged (default 25 %)", photo_format.border_box(padded) == (0, 0, 1200, 800) and photo_format.border_box(wall)[0] in (0, 300))

ph = [{"url": "v%d" % i, "category": "living", "portrait_rejected": True} for i in range(6)] + [{"url": "h%d" % i, "category": c} for i, c in enumerate(["living", "kitchen"])]
acc = ls.check_listing_acceptance(ph)
check("O24 refused with MOST photos portrait (Michele's choice B): insufficient_photos, the Italian text names the 6 'foto verticale' (Relinx: input_not_suitable)",
      not acc["ok"] and acc["code"] == "insufficient_photos" and acc["message"].startswith("Annuncio non idoneo") and "6 foto verticale" in acc["message"], acc)
import partner_messages as pm
pf = pm.public_failure({"failure_code": acc["code"], "failure_public_message": acc["message"]})
check("O24b what Relinx receives for it: input_not_suitable", pf.get("failure_code") == "input_not_suitable", pf)
ph = [{"url": "v%d" % i, "category": "living", "portrait_rejected": True} for i in range(2)] + [{"url": "h%d" % i, "category": c} for i, c in enumerate(["living", "kitchen", "bedrooms"])]
acc = ls.check_listing_acceptance(ph)
check("O25 refused with FEW portrait photos: insufficient_photos as before, the reasons list 'foto verticale'", not acc["ok"] and acc["code"] == "insufficient_photos" and "2 foto verticale" in acc["message"], acc.get("message"))
check("O26 api_server's job-level vote uses the same text", "_msg = scraper.PORTRAIT_REFUSAL_MESSAGE" in api)

_o = (ls.rank_photos_by_quality, ls.filter_missing_feature_candidates, ls.filter_poor_quality_candidates, ls.order_distinct_views)
ls.rank_photos_by_quality = lambda cat, lst: lst
ls.filter_missing_feature_candidates = ls.filter_poor_quality_candidates = ls.order_distinct_views = lambda by: None
by = ls._categorize_and_rank_photos([{"url": "l1", "category": "laundry"}, {"url": "g1", "category": "garage"}, {"url": "g2", "category": "garage", "portrait_rejected": True}],
                                    ["laundry", "garage"])
check("O27 premium extra rooms (laundry, garage) stay candidates; only flagged photos leave", [x["url"] for x in by["laundry"]] == ["l1"] and [x["url"] for x in by["garage"]] == ["g1"], by)
ls.rank_photos_by_quality, ls.filter_missing_feature_candidates, ls.filter_poor_quality_candidates, ls.order_distinct_views = _o
tall = Image.new("RGB", (900, 1200), (255, 255, 255)); tall.paste(upright(900, 506), (0, 347))   # a 16:9 landscape photo in a 3:4 portrait frame (bars of ~29 % above and below)
FILES["http://x/tall.jpg"] = jpeg(tall); ph = [{"url": "http://x/tall.jpg", "category": "living"}]
ls.check_photo_orientation(ph)
check("O28 a landscape photo inside a tall white frame (equal bars above and below) is landscape: kept", not ph[0].get("portrait_rejected"))
# 2026-12-09 (Michele, job 14d49346): too-small photos are out BEFORE selection and narration
ls.MIN_PHOTO_LONG_SIDE = 1000
for name, (w, h) in {"big_room": (1024, 576), "small_room": (688, 387), "big_bed": (1500, 843), "small_bed": (807, 454)}.items():
    FILES[f"http://x/{name}.jpg"] = jpeg(upright(w, h))
FILES["http://x/notimage.jpg"] = b"not an image"
ph = [{"url": "http://x/small_room.jpg", "category": "living"}, {"url": "http://x/big_room.jpg", "category": "living"},
      {"url": "http://x/small_bed.jpg", "category": "bedrooms"}, {"url": "http://x/big_bed.jpg", "category": "bedrooms"},
      {"url": "http://x/notimage.jpg", "category": "kitchen"}, {"url": "http://x/missing.jpg", "category": "kitchen"}]
_get = ls.requests.get
def _get2(u, timeout=20, **kw):
    if u.endswith("missing.jpg"):
        raise ls.requests.ConnectionError("down")
    return Resp(FILES[u.split("?")[0]])
ls.requests.get = _get2
CALLS.clear()
s = ls.check_photo_orientation(ph)
by = {p["url"].rsplit("/", 1)[1]: p for p in ph}
check("S1 a photo under 1000 px is marked too small, with its size", by["small_room.jpg"].get("too_small") == "688x387" and by["small_bed.jpg"].get("too_small") == "807x454", ph)
check("S2 its exclusion reason is 'foto troppo piccola' (the selection and the acceptance read it)", ls.photo_exclusion(by["small_room.jpg"]) == "foto troppo piccola" and ls.flagged_exclusion(by["small_bed.jpg"]) == "foto troppo piccola")
check("S3 large photos are untouched", not by["big_room.jpg"].get("too_small") and ls.photo_exclusion(by["big_room.jpg"]) is None and ls.photo_exclusion(by["big_bed.jpg"]) is None)
check("S4 a file that is not an image or not downloadable is left to the later steps", not by["notimage.jpg"].get("too_small") and not by["missing.jpg"].get("too_small"))
check("S5 no vision (orientation) call on a too-small photo: only the 2 large ones are asked", len(CALLS) == 2, len(CALLS))
check("S6 the summary counts the size check", s.get("size_checked") == 4 and s.get("too_small") == 2, s)
os.environ["PVS_ORIENTATION_CHECK"] = "0"
ph2 = [{"url": "http://x/small_room.jpg", "category": "living"}]
CALLS.clear(); ls.check_photo_orientation(ph2); os.environ.pop("PVS_ORIENTATION_CHECK")
check("S7 the size check runs also with the orientation check switched off (and no vision call)", ph2[0].get("too_small") == "688x387" and not CALLS)
_o = (ls.rank_photos_by_quality, ls.filter_missing_feature_candidates, ls.filter_poor_quality_candidates, ls.order_distinct_views)
ls.rank_photos_by_quality = lambda cat, lst: lst
ls.filter_missing_feature_candidates = ls.filter_poor_quality_candidates = ls.order_distinct_views = lambda by: None
by_cat = ls._categorize_and_rank_photos([dict(p) for p in ph if not p["url"].endswith(("notimage.jpg", "missing.jpg"))], ["living", "bedrooms"])
ls.rank_photos_by_quality, ls.filter_missing_feature_candidates, ls.filter_poor_quality_candidates, ls.order_distinct_views = _o
cands = {c: [p["url"].rsplit("/", 1)[1] for p in v] for c, v in by_cat.items()}
check("S8 the selection candidates keep the large photo of each room and drop the small one", cands.get("living") == ["big_room.jpg"] and cands.get("bedrooms") == ["big_bed.jpg"], cands)
FILES["http://x/up_big.jpg"] = jpeg(upright(1600, 900))
def _get3(u, timeout=20, **kw):
    if u.endswith("up_big.jpg"):
        raise ls.requests.ConnectionError("throttled")
    return Resp(FILES[u.split("?")[0]])
ls.requests.get = _get3
FILES["http://x/wide.jpg"] = jpeg(upright(1024, 424)); FILES["http://x/tall_big.jpg"] = jpeg(upright(843, 1500))
ph4 = [{"url": "http://x/wide.jpg", "category": "living"}, {"url": "http://x/tall_big.jpg", "category": "living"}]
ls.check_photo_size(ph4)
check("S10 a wide 1024x424 photo is judged as the video uses it (cut to 16:9, about 754x424): too small, like the download says (job 14d49346)",
      ph4[0].get("too_small", "").endswith("x424") and ls.photo_usability(ls._photo_as_used(FILES["http://x/wide.jpg"]))["ok"] is False, ph4[0])
check("S11 a tall file (portrait, or a landscape saved sideways) gets no size verdict here", not ph4[1].get("too_small"), ph4[1])
ph3 = [{"url": "http://x/up_big.jpg", "original_url": "http://x/small_room.jpg", "category": "living"}]
ls.check_photo_size(ph3)
check("S9 the large URL fails, the small fallback is downloaded: the photo is NOT marked too small (the download step decides)", not ph3[0].get("too_small"), ph3)
ls.requests.get = _get
print("FAILS", FAILS); sys.exit(1 if FAILS else 0)
