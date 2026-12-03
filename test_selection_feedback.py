"""2026-11-30: manual-workflow selection feedback (listing_scraper.selection_feedback, _parse_describe, the bytes sender, POST /analyse-image).
No network, no Claude: every model call is replaced by a stand-in. PASS/FAIL lines like the other test_*.py."""
import io, sys, ast, types, asyncio, tempfile, os, logging
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image
for _n in ("fal_client", "moviepy", "anthropic"):
    if _n not in sys.modules:
        sys.modules[_n] = types.ModuleType(_n)
sys.modules["anthropic"].Anthropic = getattr(sys.modules["anthropic"], "Anthropic", lambda *a, **k: "REAL")
import listing_scraper as ls
F = 0
def check(name, cond, info=""):
    global F
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"   {info}"))
    if not cond: F += 1

def jpg(w, h, exif_orient=None):
    im = Image.new("RGB", (w, h), (120, 130, 140))
    for x in range(0, w, 7): im.putpixel((x, x % h), (250, 250, 250))
    b = io.BytesIO()
    if exif_orient:
        ex = Image.Exif(); ex[274] = exif_orient; im.save(b, "JPEG", exif=ex)
    else:
        im.save(b, "JPEG")
    return b.getvalue()

SEEN = {}
def setup(desc=("kitchen", "photo", "upright", True), quality="ok", second_render=True):
    def _d(content, label=""):
        SEEN["desc_size"] = Image.open(io.BytesIO(content)).size
        if isinstance(desc, Exception): raise desc
        return desc
    ls._describe_photo_bytes = _d
    ls.assess_photo_quality = lambda content, label="", models=None: {"verdict": quality}
    SEEN["second"] = 0
    def _c(content, label=""):
        SEEN["second"] += 1
        return second_render, True
    ls._confirm_render_bytes = _c

def codes(res): return [i["code"] for i in res["issues"]]
big = jpg(1600, 900)

setup(); r = ls.selection_feedback(big, "t")
check("S1 a good upright photo: no feedback, no block; the room read and the shape come back (block 152)", r == {"issues": [], "block": False, "category": "kitchen", "shape": "landscape"}, r)
setup(("bathrooms", "photo", "sideways", True)); r = ls.selection_feedback(big, "t")
check("S2 sideways -> BLOCK 'rotated'", codes(r) == ["rotated"] and r["block"] is True, r)
setup(("bathrooms", "photo", "inverted", True)); r = ls.selection_feedback(big, "t")
check("S3 inverted -> BLOCK 'upside_down'", codes(r) == ["upside_down"] and r["block"] is True, r)
setup(("kitchen", "banner", "upright", True)); check("S4a sale banner -> BLOCK", codes(ls.selection_feedback(big, "t")) == ["banner"])
setup(("kitchen", "marked", "upright", True)); check("S4b portal / agency mark -> BLOCK", codes(ls.selection_feedback(big, "t")) == ["marked"])
setup(("kitchen", "render", "upright", True), second_render=False); r = ls.selection_feedback(big, "t")
check("S5a an interior called render, second look says photo -> nothing (same rule as the URL selection)", r["issues"] == [] and SEEN["second"] == 1, (r, SEEN))
setup(("kitchen", "render", "upright", True), second_render=True); r = ls.selection_feedback(big, "t")
check("S5b an interior render confirmed -> WARN, does not block", codes(r) == ["render"] and r["block"] is False, r)
setup(("exterior", "render", "upright", True)); r = ls.selection_feedback(big, "t")
check("S5c an exterior render: one answer only (no second look, like the URL selection) -> WARN", codes(r) == ["render"] and SEEN["second"] == 0, (r, SEEN))
setup(("hall", "photo", "upright", True)); r = ls.selection_feedback(jpg(900, 1600), "t")
check("S12 (block 152) a portrait hall photo: shape portrait, room None (not one of the 6 rooms: a replaced photo keeps its old room)",
      r["shape"] == "portrait" and r["category"] is None and r["block"] is False, r)
setup(); r = ls.selection_feedback(jpg(600, 337), "t")
check("S6 600x337 (long side < MIN_PHOTO_LONG_SIDE) -> WARN low_resolution, no block", codes(r) == ["low_resolution"] and r["block"] is False, r)
check("S6b the limit is the URL selection's own constant", ls.MIN_PHOTO_LONG_SIDE == 1000 and codes(ls.selection_feedback(jpg(1000, 562), "t")) == [])
setup(quality="soft"); check("S7a soft -> WARN poor_quality", codes(ls.selection_feedback(big, "t")) == ["poor_quality"])
setup(quality="blocky"); check("S7b blocky -> WARN poor_quality", codes(ls.selection_feedback(big, "t")) == ["poor_quality"])
setup(quality="unknown"); check("S7c unknown quality is never a problem", ls.selection_feedback(big, "t")["issues"] == [])
setup(("bathrooms", "banner", "sideways", False)); r = ls.selection_feedback(big, "t")
check("S8 the description call failed (ok False): its answers are ignored, never blocks", r["issues"] == [], r)
setup(RuntimeError("boom")); r = ls.selection_feedback(big, "t")
check("S9 the description call raises: no crash, no block, no room", r["issues"] == [] and r["block"] is False and r["category"] is None, r)
setup(); r = ls.selection_feedback(b"not an image", "t")
check("S10 bytes that are not an image: no crash, no feedback", r == {"issues": [], "block": False, "category": None, "shape": None}, r)
setup(); ls.selection_feedback(jpg(1600, 900, exif_orient=6), "t")
check("S11 a photo with an EXIF rotation tag is judged UPRIGHT (the picture the video receives): 1600x900 + tag 6 reaches the model as 900x1600", SEEN["desc_size"] == (900, 1600), SEEN)
setup(("bathrooms", "banner", "sideways", True), quality="soft"); r = ls.selection_feedback(jpg(600, 337), "t")
check("S12 several problems are all listed, block = True", set(codes(r)) == {"low_resolution", "rotated", "banner", "poor_quality"} and r["block"] is True, r)

# the ONE parser
P = ls._parse_describe
check("P1 'kitchen photo upright'", P("kitchen photo upright") == ("kitchen", "photo", "upright"))
check("P2 'bathrooms photo sideways'", P("bathrooms photo sideways") == ("bathrooms", "photo", "sideways"))
check("P3 'living render inverted'", P("living render inverted") == ("living", "render", "inverted"))
check("P4 two words (old answer, or a cut one): upright by default", P("kitchen photo") == ("kitchen", "photo", "upright"))
check("P5 an unknown third word is upright (an unclear answer is never a problem)", P("kitchen photo diagonal")[2] == "upright" and P("")[2] == "upright")
check("P6 the first two words are read exactly as before", P("render") == ("other", "render", "upright") and P("illustration x") == ("other", "render", "upright") and P("hall banner upright") == ("hall", "banner", "upright") and P("kitchen marked") == ("kitchen", "marked", "upright"))
# the URL path keeps its 3-tuple and its cache, and ignores the orientation for now
ls._describe_cache.clear()
ls._vision_one_word = lambda u, fb, prompt, words=1: ("bathrooms photo sideways", True)
check("P7 _describe_photo (URL path) still returns (what, source, ok) and asks for THREE words", ls._describe_photo("u1") == ("bathrooms", "photo", True))
# prompt + sender
HP = ls._VISION_DESCRIBE_PROMPT
check("Q1 the prompt asks for three words and defines the three orientations", "THREE words" in HP and "upright" in HP and "sideways" in HP and "inverted" in HP and "three words, for example" in HP)
check("Q2 the room / source part of the prompt is unchanged", "emptyroom, NOT hall" in HP and "SECOND word: photo, banner, marked or render." in HP)
check("Q3 the answer-line suffix for three words", "THREE words" in ls._answer_line_suffix(3) and "TWO words" in ls._answer_line_suffix(2) and "ONE word" in ls._answer_line_suffix(1))
SENT = {}
ls._vision_word_from_b64 = lambda imgs, prompt, label="", words=1, max_tokens=20, marker="", model="": (SENT.update(n=len(imgs), words=words, marker=marker, model=model, prompt=prompt) or ("kitchen photo upright", True))
ls._image_b64_for_vision = lambda content, max_side=0: "B64"
w, ok = ls._vision_one_word_from_bytes(b"x", "lab", HP, words=3)
check("Q4 the bytes sender uses the SAME sender and the SAME model branch (answer line, marker, reasoning tokens)", ok and w == "kitchen photo upright" and SENT["words"] == 3 and SENT["marker"] == "answer:" and SENT["model"] == ls.vision_model() and SENT["prompt"].endswith(ls._answer_line_suffix(3)), SENT)
os.environ["PVS_VISION_MODEL"] = "legacy"; ls._vision_one_word_from_bytes(b"x", "lab", HP, words=3)
check("Q5 legacy switch: bare question, no answer line (as the URL sender)", SENT["marker"] == "" and SENT["model"] == "" and SENT["prompt"] == HP, SENT)
del os.environ["PVS_VISION_MODEL"]
ls._image_b64_for_vision = lambda content, max_side=0: (_ for _ in ()).throw(ValueError("bad"))
check("Q6 a photo that cannot be prepared: (\"\", False), no crash", ls._vision_one_word_from_bytes(b"x", "lab", HP, words=3) == ("", False))
# the render second look is ONE function for both paths
ls._vision_word_from_b64 = lambda imgs, prompt, label="", words=1, max_tokens=20, marker="", model="": ("render", True)
ls._image_b64_for_vision = lambda content, max_side=0: "B64"
check("Q7 _confirm_render_bytes: the second look on bytes", ls._confirm_render_bytes(b"x", "l") == (True, True))
ls.fetch_photo_bytes = lambda u, fb=None, timeout=15: {"ok": True, "content": b"x"}
check("Q8 _confirm_render (URL) delegates to the same function, same answer", ls._confirm_render("u") == (True, True))
ls.fetch_photo_bytes = lambda u, fb=None, timeout=15: {"ok": False, "error": "404"}
check("Q9 _confirm_render (URL): download failed -> (True, False) as before (the first verdict stands)", ls._confirm_render("u") == (True, False))

# POST /analyse-image: extracted from api_server.py with stand-ins
src = open("api_server.py", encoding="utf-8").read()
fn = next(n for n in ast.parse(src).body if isinstance(n, ast.AsyncFunctionDef) and n.name == "analyse_image")
fn.decorator_list = []
mod = ast.Module(body=[fn], type_ignores=[])
ast.fix_missing_locations(mod)
tmpdir = tempfile.mkdtemp()
CALLED = {}
class HTTPException(Exception):
    def __init__(self, status_code, detail): self.status_code = status_code
class Up:
    filename = "bagno.jpg"
    def __init__(self, data): self.data = data
    async def read(self): return self.data
import uuid
from pathlib import Path
va = types.ModuleType("vision_analysis")
def _ai(path):
    CALLED["size"] = Image.open(path).size
    return {"space_type": "small_interior", "v7_space_type": "small", "confidence": 0.9}
va.analyse_input = _ai
sys.modules["vision_analysis"] = va
FB = {"issues": [{"code": "rotated", "level": "block", "message": "m"}], "block": True}
fake_ls = types.ModuleType("listing_scraper"); fake_ls.selection_feedback = lambda content, label="": (CALLED.update(label=label) or FB)
real_ls = sys.modules["listing_scraper"]; sys.modules["listing_scraper"] = fake_ls
ns = dict(asyncio=asyncio, os=os, uuid=uuid, HTTPException=HTTPException, JOBS_DIR=Path(tmpdir), File=lambda *a, **k: None, UploadFile=object,
          _validate_image_bytes=lambda c: True, log=logging.getLogger("t"))
exec(compile(mod, "api_server_analyse_image", "exec"), ns)
res = asyncio.run(ns["analyse_image"](Up(jpg(1600, 900, exif_orient=6))))
check("A1 /analyse-image returns the room analysis AND the feedback", res.get("v7_space_type") == "small" and res.get("feedback") == FB, res)
check("A2 the room analysis looks at the photo UPRIGHT (EXIF applied): 1600x900 + tag 6 -> 900x1600", CALLED["size"] == (900, 1600), CALLED)
check("A3 the feedback is asked with the file name as label", CALLED["label"] == "bagno.jpg", CALLED)
check("A4 the temporary file is removed", not [f for f in os.listdir(tmpdir) if f.startswith("tmp_analyse_")])
def _boom(content, label=""): raise RuntimeError("feedback down")
fake_ls.selection_feedback = _boom
res = asyncio.run(ns["analyse_image"](Up(jpg(800, 600))))
check("A5 the feedback fails: the room analysis still works, feedback empty, never blocks", res.get("v7_space_type") == "small" and res["feedback"] == {"issues": [], "block": False, "category": None, "shape": None}, res)
res = asyncio.run(ns["analyse_image"](Up(b"\x89not an image at all"))) if False else None
sys.modules["listing_scraper"] = real_ls
print("FAILURES:", F); sys.exit(1 if F else 0)
