"""test_photo_orientation.py - 2026-12-02 (register blocks 139-140): portrait photos are discarded in the selection, turned landscape photos are turned back.
Pure: no network, no spend (Claude and the downloads are replaced). Each test photo has a red band on its real FLOOR; the fake Claude picks the copy whose
red band is at the bottom, which is what the measured method B does on real photos (90/90 turned photos, 36/36 bathrooms, block 139)."""
import io, os, sys, base64
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.pop("PVS_ORIENTATION_CHECK", None)
from PIL import Image, ImageDraw
import listing_scraper as ls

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
    im = im.convert("RGB"); im = im.crop(photo_format.border_box(im, max_frac=0.45)); w, h = im.size   # the fake looks at the photo, not at a white frame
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
padded = Image.new("RGB", (1200, 800), (255, 255, 255)); padded.paste(upright(448, 800), (376, 0))   # a portrait photo in a white landscape frame (white on the sides); edges on the 8-px JPEG grid: a blurred edge column makes _edge_trim give up (existing limit)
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
import photo_format
wall = Image.new("RGB", (800, 600), (250, 250, 250)); ImageDraw.Draw(wall).rectangle([300, 0, 500, 600], fill=(120, 90, 60))
check("O18 border_box without the new limit is unchanged (default 25 %)", photo_format.border_box(padded) == (0, 0, 1200, 800) and photo_format.border_box(wall)[0] in (0, 300))
print("FAILS", FAILS); sys.exit(1 if FAILS else 0)
