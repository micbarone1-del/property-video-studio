"""2026-12-18 (block 286, Michele): style of the 9:16 copy = the London video: texts centred low with a smooth fade in/out, the agency
logo centred at the start (fades in and out) and at the end (fades in, stays); no corner logo on the 9:16 copy; landscape unchanged;
font "sottile" (Inter Light) is an OPTION for the operator; the partner font list stays the 4 agreed fonts. No network, zero cost.
VS1 font option sottile exists, file + OFL licence in assets/fonts, default still moderno
VS2 partner: font_options and the presentation check list only the 4 fonts; "sottile" from a partner -> error message
VS3 UI: both font selects offer Sottile
VS4 portrait: the caption is faint at the very start of a scene and fully drawn in the middle (fade in)
VS5 portrait: the caption is centred (left and right of the text symmetric) and there is no dark band at the bottom
VS6 portrait: the agency logo is visible centred at the start, gone in the middle, visible again at the last frame
VS7 portrait: no logo in the bottom-right corner
VS8 landscape: the corner logo is still there for the whole video (unchanged)
VS9 portrait without an agency logo: no logo anywhere (logo = always the agency's)
VS10 portrait: the property name is written under the start logo, not under the end logo; the default name "Property" is never shown
VS11 portrait without logo: the property name alone at the start
VS12 the operator cannot save "sottile" as the default of a partner (Relinx) agency
VS13 a NATIVE portrait job (no vertical_style: manual / URL / partner) keeps the old style: corner logo, no centred logo
VS14 the operator cannot put "sottile" on a Relinx job
VS15 only the 9:16 copy call passes vertical_style=True
VS16 the name under the logo: capital initials for names in capitals / lower case, mixed names kept; long names on two lines broken at a comma or " - "
"""
import os, sys, types, logging, tempfile, subprocess, json, shutil
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.getcwd())
ok_all = True
def chk(name, cond, info=""):
    global ok_all
    print(("PASS " if cond else "FAIL ") + name + (f"  [{info}]" if (info and not cond) else ""))
    if not cond: ok_all = False

import video_assembly as va
src = open("api_server.py", encoding="utf-8").read()
ui = open("ui.html", encoding="utf-8").read()
tmp = Path(tempfile.mkdtemp(prefix="vstyle_"))

chk("VS1 font option sottile (Inter Light) with its OFL licence; default moderno",
    va.CAPTION_FONTS.get("sottile", ("",))[0] == "Inter-Light.ttf" and os.path.exists("assets/fonts/Inter-Light.ttf")
    and os.path.exists("assets/fonts/Inter-Light-OFL.txt") and va.DEFAULT_CAPTION_FONT == "moderno")

seg = src[src.index("# 2026-12-14 (block 253, Michele): presentation options"):src.index("from video_generation import DEFAULT_INTENSITY")]
sys.modules["cost_model"] = types.SimpleNamespace(DATA_DIR=tmp)
ns = {"os": os, "log": logging.getLogger("t")}
exec(compile(seg, "api_server_segment", "exec"), ns)
err = ns["_partner_presentation_error"]
chk("VS2 partner list unchanged: 4 fonts; sottile from a partner is refused, moderno accepted",
    tuple(ns["PARTNER_CAPTION_FONTS"]) == ("anni20", "classico", "elegante", "moderno") and err({"font": "sottile"}) and not err({"font": "moderno"})
    and '"font_options": sorted(PARTNER_CAPTION_FONTS)' in src)
ep = src[src.index("async def set_agency_presentation_ep("):src.index("@app.get('/sales')")]
chk("VS12 a partner agency cannot get the sottile default (refused before saving)",
    "get('partner_id') and pres['font'] not in PARTNER_CAPTION_FONTS" in ep and ep.index("PARTNER_CAPTION_FONTS") < ep.index("set_agency_presentation(agency_id, pres)"))
chk("VS3 UI: the job and agency font selects offer Sottile", ui.count('<option value="sottile">Sottile</option>') == 2)

def clip(path, color):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c={color}:s=640x360:d=5:r=24", "-pix_fmt", "yuv420p", str(path)], check=True)
c1, c2 = tmp / "c1.mp4", tmp / "c2.mp4"
clip(c1, "0x404040"); clip(c2, "0x404040")
logo = tmp / "logo.png"
im = Image.new("RGBA", (400, 120), (0, 0, 0, 0)); ImageDraw.Draw(im).rectangle([0, 0, 399, 119], fill=(230, 30, 30, 255)); im.save(logo)
scenes = [{"caption": "Soggiorno"}, {"caption": "Cucina"}]

def frame(p, t):
    W, H = size(p)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(p), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(H, W, 3).astype(int)
def size(p):
    d = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height", "-of", "json", str(p)], capture_output=True, text=True).stdout)
    return d["streams"][0]["width"], d["streams"][0]["height"]
def dur(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)], capture_output=True, text=True).stdout)

out = tmp / "p.mp4"
ok = va.assemble_property_video(scenes, [str(c1), str(c2)], [None, None], [str(c1), str(c2)], str(out), "Villa Rosa", transition_style="fade",
                                 output_format="portrait", vertical_style=True, logo_path=str(logo), show_captions=True, caption_font="sottile")
D = dur(out) if ok else 0
# the caption band: rows around 86% of the height; bright pixels = text
def text_px(f):
    band = f[int(1920 * 0.83):int(1920 * 0.89), :, :]
    return int((band.min(axis=2) > 150).sum())
f_start, f_mid = (frame(out, 0.4), frame(out, 2.4)) if ok else (None, None)
chk("VS4 portrait: caption faint at the start of the scene, fully drawn in the middle (fade in)",
    ok and text_px(f_mid) > 50 and text_px(f_start) < text_px(f_mid) * 0.3, (text_px(f_start), text_px(f_mid)) if ok else "assembly failed")
if ok:
    band = f_mid[int(1920 * 0.83):int(1920 * 0.89)]
    cols = np.where((band.min(axis=2) > 150).any(axis=0))[0]
    left, right = (cols.min(), 1080 - 1 - cols.max()) if len(cols) else (0, 999)
    bottom = f_mid[1890:1900, 500:580].mean()
chk("VS5 portrait: caption centred, no dark band at the bottom (background stays ~64)", ok and abs(left - right) < 30 and bottom > 55,
    (left, right, bottom) if ok else "")
def red(f):
    reg = f[int(1920 * 0.33):int(1920 * 0.47), 300:780]
    return int(((reg[:, :, 0] > 150) & (reg[:, :, 1] < 90)).sum())
fl = [frame(out, t) for t in (1.8, 4.6, D - 0.05)] if ok else []
chk("VS6 portrait: logo centred at the start, gone in the middle, back at the last frame",
    ok and red(fl[0]) > 5000 and red(fl[1]) == 0 and red(fl[2]) > 5000, [red(x) for x in fl])
chk("VS7 portrait: no logo in the bottom-right corner", ok and all(((x[1700:1900, 900:1070, 0] > 150) & (x[1700:1900, 900:1070, 1] < 90)).sum() == 0 for x in fl))

outl = tmp / "l.mp4"
okl = va.assemble_property_video(scenes, [str(c1), str(c2)], [None, None], [str(c1), str(c2)], str(outl), "T", transition_style="fade",
                                 output_format="landscape", logo_path=str(logo), show_captions=True, caption_font="moderno")
if okl:
    fs = [frame(outl, t) for t in (0.2, 4.6)]
    corner = [int(((x[950:1070, 1650:1910, 0] > 150) & (x[950:1070, 1650:1910, 1] < 90)).sum()) for x in fs]
chk("VS8 landscape: corner logo for the whole video (unchanged)", okl and all(c > 1000 for c in corner), corner if okl else "assembly failed")

outn = tmp / "n.mp4"
okn = va.assemble_property_video(scenes, [str(c1), str(c2)], [None, None], [str(c1), str(c2)], str(outn), "T", transition_style="fade",
                                 output_format="portrait", vertical_style=True, logo_path=None, show_captions=False)
chk("VS9 portrait without agency logo: no logo", okn and all(red(frame(outn, t)) == 0 for t in (1.8, dur(outn) - 0.05)))

def name_px(f):   # white text rows just under the logo band
    reg = f[int(1920 * 0.40):int(1920 * 0.48), 200:880]
    return int((reg.min(axis=2) > 150).sum())
chk("VS10 portrait: the property name under the start logo, not at the end", ok and name_px(fl[0]) > 100 and name_px(fl[2]) == 0, (name_px(fl[0]), name_px(fl[2])) if ok else "")
outd = tmp / "d.mp4"
okd = va.assemble_property_video(scenes, [str(c1), str(c2)], [None, None], [str(c1), str(c2)], str(outd), "Property", transition_style="fade",
                                 output_format="portrait", vertical_style=True, logo_path=None, show_captions=False)
def white(f):
    return int((f[int(1920 * 0.30):int(1920 * 0.55), 100:980].min(axis=2) > 150).sum())
okn2 = va.assemble_property_video(scenes, [str(c1), str(c2)], [None, None], [str(c1), str(c2)], str(tmp / "n2.mp4"), "Villa Rosa", transition_style="fade",
                                  output_format="portrait", vertical_style=True, logo_path=None, show_captions=False)
chk("VS10b the default name \"Property\" is not shown", okd and white(frame(outd, 1.8)) == 0)
chk("VS11 portrait without logo: the property name alone at the start", okn2 and white(frame(tmp / "n2.mp4", 1.8)) > 100)

outo = tmp / "o.mp4"
oko = va.assemble_property_video(scenes, [str(c1), str(c2)], [None, None], [str(c1), str(c2)], str(outo), "Villa Rosa", transition_style="fade",
                                 output_format="portrait", logo_path=str(logo), show_captions=True, caption_font="moderno")
if oko:
    fo = frame(outo, 1.8)
    corner_o = int(((fo[1700:1900, 900:1070, 0] > 150) & (fo[1700:1900, 900:1070, 1] < 90)).sum())
chk("VS13 native portrait job keeps the old style (corner logo, nothing centred)", oko and corner_o > 500 and red(fo) == 0, (corner_o, red(fo)) if oko else "")
jp = src[src.index("async def set_job_presentation("):]
jp = jp[:jp.index('job["presentation"] = {')]
chk("VS14 a Relinx job cannot get the sottile font", 'job.get("partner_id") and _caption_font_key(font) not in PARTNER_CAPTION_FONTS' in jp)
chk("VS15 only the 9:16 copy passes vertical_style=True", src.count("vertical_style=True") == 1
    and src.index("vertical_style=True") > src.index('output_path=vertical_path'))

from PIL import ImageFont
dn = va._display_name
d = ImageDraw.Draw(Image.new("RGBA", (1, 1))); fnt = va._caption_font(42, "moderno")
chk("VS16 display name and line breaks",
    dn("via teleuda 55, Roma") == "Via Teleuda 55, Roma" and dn("VILLA O VILLETTA ALBANO LAZIALE") == "Villa o Villetta Albano Laziale"
    and dn("Duplex loft in a converted 1899 schoolhouse") == "Duplex loft in a converted 1899 schoolhouse" and dn("Property") == ""
    and va._wrap_lines(d, "Via Madonna degli Angeli 9 P, Albano Laziale", fnt, 864) == ["Via Madonna degli Angeli 9 P,", "Albano Laziale"]
    and va._wrap_lines(d, "Palazzo Donarelli Ricci - Appartamento Unico nel Cuore di Roma", fnt, 864) == ["Palazzo Donarelli Ricci", "Appartamento Unico nel Cuore di Roma"])

shutil.rmtree(str(tmp), ignore_errors=True)
print("ALL PASS" if ok_all else "SOME FAIL")
sys.exit(0 if ok_all else 1)
