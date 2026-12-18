import os
import sys
import json
import argparse
import shutil
import datetime
import uuid
from moviepy import AudioFileClip, VideoFileClip, ImageClip, CompositeAudioClip

# PIL-based caption overlay (no ImageMagick required)
try:
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
    import numpy as np
    _PIL_AVAILABLE = True
except ImportError:
    _PIL_AVAILABLE = False

# 2026-12-14 (block 253, Michele): on-screen texts with the graphics of demo 2: Montserrat (SIL Open Font License, assets/fonts),
# white text with a soft shadow over a light dark gradient, lower left. Size follows the video height (landscape and portrait).
_FONTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "fonts")
# 2026-12-15 (blocks 260/264, Michele): the font of the texts, chosen per job / agency (presentation "font"). key -> (file, weight, size
# factor: Josefin and Playfair look smaller than Montserrat at the same size). All SIL Open Font License, licences next to the files.
CAPTION_FONTS = {
    "moderno": ("Montserrat.ttf", "Medium", 1.0),
    "elegante": ("Raleway.ttf", "Medium", 1.0),
    "anni20": ("JosefinSans.ttf", "SemiBold", 1.1),
    "classico": ("PlayfairDisplay.ttf", "Medium", 1.05),
    "sottile": ("Inter-Light.ttf", "Light", 0.85),   # 2026-12-18 (block 286, Michele): the thin font of the London 9:16 video; an OPTION
}
DEFAULT_CAPTION_FONT = "moderno"

# 2026-12-18 (block 286, Michele): the 9:16 copy shows texts and the agency logo with a smooth fade in / fade out (the London video):
# texts centred low, no dark band; the agency logo centred at the start and at the end instead of the corner. Landscape unchanged.
VERTICAL_FADE_SECS = 1.0      # length of every fade in / fade out of a text or of the logo
VERTICAL_RISE = 0.01          # the text rises by this share of the height while it fades in


def _smootherstep(x):
    x = min(max(float(x), 0.0), 1.0)
    return x * x * x * (x * (x * 6 - 15) + 10)


def _caption_font(size, font_key=DEFAULT_CAPTION_FONT):
    fname, weight, factor = CAPTION_FONTS.get(font_key) or CAPTION_FONTS[DEFAULT_CAPTION_FONT]
    try:
        f = ImageFont.truetype(os.path.join(_FONTS_DIR, fname), max(1, int(size * factor)))
        try:
            f.set_variation_by_name(weight)
        except Exception:
            pass
        return f
    except Exception:
        try:
            return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", size)
        except Exception:
            return ImageFont.load_default()


def _caption_overlay(w, h, caption_text, font_key=DEFAULT_CAPTION_FONT):
    """The RGBA layer of one caption (drawn ONCE per clip, then composited on every frame). None if there is nothing to draw."""
    text = " ".join(str(caption_text or "").split())
    if not text:
        return None
    size = max(18, int(h * 0.042))
    font = _caption_font(size, font_key)
    margin_x, margin_y = int(w * 0.05), int(h * 0.11)   # above the "Generated with AI" label (bottom left, 40 px margin, 24 px high)
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    band = int(h * 0.32)
    grad = Image.new("L", (1, band))
    for y in range(band):
        grad.putpixel((0, y), int(150 * (y / max(1, band - 1)) ** 1.6))
    shade = Image.new("RGBA", (w, band), (0, 0, 0, 255))
    shade.putalpha(grad.resize((w, band)))
    overlay.alpha_composite(shade, (0, h - band))
    draw = ImageDraw.Draw(overlay)
    max_w = int(w * 0.80)
    while size > 18 and draw.textlength(text, font=font) > max_w:   # a long text gets smaller, never cut
        size -= 2
        font = _caption_font(size, font_key)
    tx, ty = margin_x, h - margin_y - size
    sh = max(1, size // 18)
    draw.text((tx + sh, ty + sh), text, font=font, fill=(0, 0, 0, 140))
    draw.text((tx, ty), text, font=font, fill=(255, 255, 255, 245))
    return overlay


def _caption_overlay_vertical(w, h, caption_text, font_key=DEFAULT_CAPTION_FONT):
    """2026-12-18 (block 286): the caption layer of the 9:16 copy: centred low, no dark band, soft shadow; the thin font in spaced capitals.
    None if there is nothing to draw."""
    text = " ".join(str(caption_text or "").split())
    if not text:
        return None
    spaced = font_key == "sottile"
    if spaced:
        text = text.upper()
    size = max(16, int(h * (0.017 if spaced else 0.024)))
    font = _caption_font(size, font_key)
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    track = size * 0.28 if spaced else 0

    def width(f):
        return sum(draw.textlength(c, font=f) for c in text) + track * (len(text) - 1) if spaced else draw.textlength(text, font=f)
    max_w = int(w * 0.86)
    while size > 16 and width(font) > max_w:   # a long text gets smaller, never cut
        size -= 2
        font = _caption_font(size, font_key)
        track = size * 0.28 if spaced else 0
    y = int(h * 0.86)
    if spaced:
        x = w / 2 - width(font) / 2
        for c in text:
            draw.text((x, y), c, font=font, fill=(248, 250, 252, 250), anchor="lm")
            x += draw.textlength(c, font=font) + track
    else:
        draw.text((w / 2, y), text, font=font, fill=(248, 250, 252, 250), anchor="mm")
    alpha = np.array(overlay)[:, :, 3]
    shadow = Image.fromarray((alpha * 0.45).astype("uint8")).filter(ImageFilter.GaussianBlur(max(2, size // 4)))
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    out.putalpha(shadow)
    out.alpha_composite(overlay)
    return out


def _fade_alpha(t, start, end, hold_to_end=False):
    """Opacity of a fading element shown from start to end (seconds): smooth fade in, smooth fade out (none when hold_to_end)."""
    if t < start or t > end:
        return 0.0
    a = _smootherstep((t - start) / VERTICAL_FADE_SECS)
    if not hold_to_end:
        a = min(a, _smootherstep((end - t) / VERTICAL_FADE_SECS))
    return a


def _blend_region(frame, rgb, alpha, x, y, a):
    """Blend an RGBA patch (rgb 0-255 float, alpha 0-1 float) at (x, y) with opacity a; only the patch region is touched."""
    h, w = alpha.shape[:2]
    out = frame.copy()
    reg = out[y:y + h, x:x + w].astype("float32")
    al = alpha * a
    out[y:y + h, x:x + w] = (rgb * al + reg * (1 - al)).astype("uint8")
    return out


_SMALL_WORDS = {"di", "del", "della", "delle", "dei", "degli", "dello", "da", "dal", "dalla", "in", "nel", "nella", "a", "al", "alla", "ai",
                "e", "ed", "o", "con", "su", "per", "tra", "fra", "of", "the", "and", "in", "on", "at", "to"}


def _display_name(property_name):
    """The property name as shown under the logo: spaces normalised; a name written ALL in capitals, all in lower case or starting in
    lower case gets capital initials (small words lower case); a name already written properly is left as it is; "Property" = nothing."""
    name = " ".join(str(property_name or "").split())
    if name.lower() == "property":
        return ""
    letters = [c for c in name if c.isalpha()]
    if letters and (all(c.isupper() for c in letters) or all(c.islower() for c in letters) or name[:1].islower()):   # also "via teleuda 55, Roma"
        words = name.lower().split(" ")
        name = " ".join(w if (i > 0 and w in _SMALL_WORDS) else w[:1].upper() + w[1:] for i, w in enumerate(words))
    return name


def _wrap_lines(draw, text, font, max_w):
    """The title under the logo on one line, else two: broken after a comma or at " - " when there is one and both parts fit, else at
    the space that makes the two lines most even; never cuts a word. More than two lines only when two are not enough (caller shrinks)."""
    if draw.textlength(text, font=font) <= max_w:
        return [text]
    for sep, keep in ((", ", ","), (" - ", "")):
        if sep in text:
            a, b = text.split(sep, 1)
            a = a + keep
            if draw.textlength(a, font=font) <= max_w and draw.textlength(b, font=font) <= max_w:
                return [a, b]
    words = text.split(" ")
    best = None
    for k in range(1, len(words)):
        a, b = " ".join(words[:k]), " ".join(words[k:])
        wa, wb = draw.textlength(a, font=font), draw.textlength(b, font=font)
        if wa <= max_w and wb <= max_w and (best is None or max(wa, wb) < best[0]):
            best = (max(wa, wb), [a, b])
    if best:
        return best[1]
    lines, cur = [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if cur and draw.textlength(t, font=font) > max_w:
            lines.append(cur); cur = w
        else:
            cur = t
    return lines + ([cur] if cur else [])


def _vertical_title_and_logo(final, W, H, logo_path, property_name, font_key=DEFAULT_CAPTION_FONT):
    """2026-12-18 (block 286, Michele): the 9:16 copy shows the AGENCY logo (none if the agency has none) centred with the property name
    under it at the start (fade in / fade out), and the logo alone at the end (fade in, it stays to the last frame). Never raises."""
    try:
        logo = None
        if logo_path and os.path.exists(str(logo_path)):
            logo = Image.open(str(logo_path)).convert("RGBA")
            bb = logo.getbbox()
            if bb:
                logo = logo.crop(bb)
            lw = int(W * 0.28)   # Michele 2026-12-18: 0.42 was too big
            lh = int(logo.height * lw / logo.width)
            if lh > int(H * 0.08):
                lh = int(H * 0.08)
                lw = max(1, int(logo.width * lh / logo.height))
            logo = logo.resize((lw, lh), Image.LANCZOS)
        name = _display_name(property_name)

        def layer(with_name):
            parts_h = (logo.height if logo else 0)
            size = max(16, int(H * 0.022))
            font = _caption_font(size, font_key)
            d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
            text = name if with_name else ""
            lines = _wrap_lines(d, text, font, W * 0.80) if text else []
            while len(lines) > 2 and size > 16:   # a long name goes on two lines; smaller only if two lines are not enough
                size -= 2
                font = _caption_font(size, font_key)
                lines = _wrap_lines(d, text, font, W * 0.80)
            lines = lines[:2]
            line_h = int(size * 1.35)
            gap = int(size * 1.7) if (lines and logo) else 0   # Michele 2026-12-18: the name a little lower under the logo
            th = line_h * len(lines)
            if not logo and not lines:
                return None
            pad = max(12, int(H * 0.012))
            img = Image.new("RGBA", (W, parts_h + gap + th + 2 * pad), (0, 0, 0, 0))
            if logo:
                img.alpha_composite(logo, ((W - logo.width) // 2, pad))
            for k, ln in enumerate(lines):
                ImageDraw.Draw(img).text((W / 2, pad + parts_h + gap + line_h * k + line_h / 2), ln, font=font, fill=(248, 250, 252, 250), anchor="mm")
            sh = Image.fromarray((np.array(img)[:, :, 3] * 0.35).astype("uint8")).filter(ImageFilter.GaussianBlur(pad // 2))
            out = Image.new("RGBA", img.size, (0, 0, 0, 0))
            out.putalpha(sh)
            out.alpha_composite(img)
            arr = np.array(out).astype("float32")
            return arr[:, :, :3], arr[:, :, 3:4] / 255.0

        intro, outro = layer(True), (layer(False) if logo else None)
        if intro is None:
            return final
        dur = final.duration
        t_in = (0.3, min(3.4, dur * 0.3))
        t_out = (max(t_in[1] + 0.5, dur - 3.0), dur)
        y_of = lambda lay: int(H * 0.40) - lay[0].shape[0] // 2

        def _apply(get_frame, t):
            frame = get_frame(t)
            a = _fade_alpha(t, *t_in)
            if a > 0:
                return _blend_region(frame, intro[0], intro[1], 0, y_of(intro), a)
            if outro is not None:
                a = _fade_alpha(t, *t_out, hold_to_end=True)
                if a > 0:
                    return _blend_region(frame, outro[0], outro[1], 0, y_of(outro), a)
            return frame
        return final.transform(_apply)
    except Exception as e:
        print(f"[Assemble] 9:16 title/logo failed, continuing without it: {e}")
        return final


def _burn_caption(clip, caption_text, font_size=None, font_key=DEFAULT_CAPTION_FONT, vertical=False):
    """Burn the scene's on-screen text into a MoviePy clip (PIL, no ImageMagick). Keeps fps/size/duration/audio.
    font_size is ignored since 2026-12-14 (the size follows the video height); kept for old callers."""
    if not caption_text or not _PIL_AVAILABLE:
        return clip
    try:
        w, h = clip.size
        if vertical:
            # 2026-12-18 (block 286): the 9:16 copy: the text fades in after the scene's crossfade and fades out before the next one
            overlay = _caption_overlay_vertical(w, h, caption_text, font_key)
            if overlay is None:
                return clip
            rise = int(h * VERTICAL_RISE)
            bb = overlay.getbbox()
            if not bb:
                return clip
            y0, y1 = max(0, bb[1] - rise - 2), min(h, bb[3] + 2)   # only the text rows (and the rise) are blended
            arr = np.array(overlay.crop((0, y0, w, y1))).astype("float32")
            rgb, alpha = arr[:, :, :3], arr[:, :, 3:4] / 255.0
            start, end = 0.35, max(0.4, clip.duration - 0.35)

            def _fade_caption(get_frame, t):
                frame = get_frame(t)
                a = _fade_alpha(t, start, end)
                if a <= 0:
                    return frame
                dy = int(round((1 - _smootherstep((t - start) / VERTICAL_FADE_SECS)) * rise))
                r, al = (np.roll(rgb, dy, axis=0), np.roll(alpha, dy, axis=0)) if dy else (rgb, alpha)
                return _blend_region(frame, r, al, 0, y0, a)
            return clip.transform(_fade_caption)
        overlay = _caption_overlay(w, h, caption_text, font_key)
        if overlay is None:
            return clip

        def add_caption_to_frame(frame):
            base = Image.fromarray(frame).convert("RGBA")
            return np.array(Image.alpha_composite(base, overlay).convert("RGB"))

        try:
            return clip.image_transform(add_caption_to_frame)
        except AttributeError:
            return clip.fl_image(add_caption_to_frame)
    except Exception as e:
        print(f"[Caption] Failed to burn caption: {e}")
        return clip

# Import pandas for Excel support
try:
    import pandas as pd
except ImportError:
    print("Error: 'pandas' and 'openpyxl' libraries are required for Excel support.")
    print("Please install them: pip install pandas openpyxl")
    sys.exit(1)

# Import custom modules
try:
    from video_generation import generate_video_single, download_video
    from voice_generation import generate_speech
    from video_editor import StorySequencer
except ImportError as e:
    print(f"Error importing modules: {e}")
    print("Please ensure 'video_generation.py', 'voice_generation.py', and 'video_editor.py' are in the current directory.")
    sys.exit(1)

# --- Configuration Constants ---
IMAGE_INPUT_DIR = "image_input"
VIDEO_INPUT_DIR = "video_input"
GEN_VIDEO_DIR = "generated_videos"
GEN_AUDIO_DIR = "generated_audio"
OUTPUT_VIDEO_DIR = "output_videos"
DEFAULT_RES = [1920, 1080]

def load_config(config_path):
    """
    Loads configuration from JSON or Excel.
    Returns a dictionary with a 'scenes' list.
    """
    if not os.path.exists(config_path):
        print(f"Error: Configuration file '{config_path}' not found.")
        sys.exit(1)
    
    ext = os.path.splitext(config_path)[1].lower()
    
    if ext == '.json':
        with open(config_path, 'r', encoding='utf-8') as f:
            return json.load(f)
            
    elif ext in ['.xlsx', '.xls']:
        try:
            df = pd.read_excel(config_path)
            # Fill NaN values with empty strings or False for booleans
            df = df.fillna("")
            
            # Convert to list of dicts
            scenes = df.to_dict('records')
            
            # Normalize boolean columns
            bool_cols = ['video_redo', 'only_video', 'tts', 'tts_redo']
            for scene in scenes:
                for col in bool_cols:
                    if col in scene:
                        val = scene[col]
                        # Handle Excel True/False/1/0/"True"
                        if isinstance(val, str):
                            scene[col] = val.lower() in ['true', '1', 'yes']
                        else:
                            scene[col] = bool(val)
                            
            return {"scenes": scenes}
        except Exception as e:
            print(f"Error reading Excel file: {e}")
            sys.exit(1)
    else:
        print("Unsupported file format. Use .json or .xlsx")
        sys.exit(1)

def run_content_generation(config):
    """Step 1: Generates Audio and Video assets based on flags."""
    print("\n=== STEP 1: Content Generation & Validation ===")
    
    scenes = config.get("scenes", [])
    
    # Ensure directories exist
    for d in [GEN_VIDEO_DIR, GEN_AUDIO_DIR, IMAGE_INPUT_DIR, VIDEO_INPUT_DIR]:
        if not os.path.exists(d):
            os.makedirs(d)
    
    for i, scene in enumerate(scenes):
        item_name = scene.get("item_name")
        if not item_name:
            print(f"Skipping row {i+1}: Missing 'item_name'.")
            continue

        base_name = os.path.splitext(item_name)[0]
        print(f"\nProcessing Item: {item_name}")

        # --- 1. Audio Generation Logic ---
        audio_duration = 0
        audio_path = None
        
        should_tts = scene.get("tts", False)
        title_text = scene.get("caption", "").strip() + ". "
        
        if should_tts and title_text:
            audio_filename = f"{base_name}_audio.mp3"
            audio_path = os.path.join(GEN_AUDIO_DIR, audio_filename)
            
            # Check Redo Flag
            if scene.get("tts_redo", False) and os.path.exists(audio_path):
                print(f"  [Audio] Redo requested. Removing old file.")
                os.remove(audio_path)
            
            if not os.path.exists(audio_path):
                print(f"  [Audio] Generating speech...")
                success = generate_speech(title_text, audio_path)
                if not success:
                    print("  [Error] Audio generation failed.")
            else:
                print(f"  [Audio] Found existing file.")
            
            # Get Duration
            if os.path.exists(audio_path):
                try:
                    with AudioFileClip(audio_path) as clip:
                        audio_duration = clip.duration
                except Exception as e:
                    print(f"  [Error] Could not measure audio: {e}")
        elif should_tts and not title_text:
            print("  [Audio] TTS is True but 'title' is empty. Skipping.")

        # --- 2. Video Logic ---
        only_video = scene.get("only_video", False)
        
        if only_video:
            # --- Case A: User Provided Video ---
            source_video = os.path.join(VIDEO_INPUT_DIR, item_name)
            if not os.path.exists(source_video):
                print(f"  [Error] only_video=True but file not found: {source_video}")
                continue
                
            # Validation: Audio longer than Video?
            if audio_duration > 0:
                try:
                    with VideoFileClip(source_video) as clip:
                        vid_duration = clip.duration
                    
                    if audio_duration > vid_duration:
                        print(f"  [CRITICAL ERROR] Audio ({audio_duration:.2f}s) is longer than input video ({vid_duration:.2f}s).")
                        print("  Stopping execution as requested.")
                        sys.exit(1) 
                except Exception as e:
                    print(f"  [Error] Could not validate video duration: {e}")

        else:
            # --- Case B: AI Generation ---
            source_image = os.path.join(IMAGE_INPUT_DIR, item_name)
            if not os.path.exists(source_image):
                print(f"  [Warning] Source image not found: {source_image}")
                continue
                
            target_video_path = os.path.join(GEN_VIDEO_DIR, f"{base_name}_video.mp4")
            
            # Check Redo Flag
            if scene.get("video_redo", False) and os.path.exists(target_video_path):
                print(f"  [Video] Redo requested. Removing old file.")
                os.remove(target_video_path)
                
            # Calculate Duration: Audio + 1s (min 5s fallback if no audio)
            calc_duration = int(audio_duration) + 1 if audio_duration > 0 else 5
            
            # If audio is >20s, we enforce a static video. Check if an old (too short) video exists and overwrite it.
            if audio_duration > 20 and os.path.exists(target_video_path):
                try:
                    with VideoFileClip(target_video_path) as clip:
                        vid_len = clip.duration
                    if vid_len < calc_duration - 1:
                        print(f"  [Video] Audio > 10s. Existing video is too short ({vid_len}s). Overwriting with static image...")
                        os.remove(target_video_path)
                except Exception:
                    os.remove(target_video_path)
            
            if not os.path.exists(target_video_path):
                if audio_duration > 20:
                    print(f"  [Video] Audio is {audio_duration:.2f}s (> 20s). Creating static video from image...")
                    try:
                        img_clip = ImageClip(source_image)
                        
                        # Ensure dimensions are even (required by libx264 codec)
                        w, h = img_clip.w, img_clip.h
                        safe_w = w - (w % 2)
                        safe_h = h - (h % 2)
                        
                        static_clip = img_clip.cropped(
                            width=safe_w, 
                            height=safe_h, 
                            x_center=w/2, 
                            y_center=h/2
                        ).with_duration(calc_duration)
                        
                        # Render static video seamlessly so the editor pipeline doesn't crash expecting an mp4
                        static_clip.write_videofile(
                            target_video_path, 
                            fps=24, 
                            codec='libx264', 
                            audio=False, 
                            logger=None
                        )
                    except Exception as e:
                        print(f"  [Error] Could not create static video: {e}")
                else:
                    print(f"  [Video] Generating AI Video (Duration: {calc_duration}s)...")
                    generate_video_single(
                        image_path=source_image,
                        prompt=scene.get("video_hint", ""),
                        duration=calc_duration,
                        output_path=target_video_path,
                        model_endpoint="fal-ai/ltx-2.3/image-to-video/fast"
                    )
            else:
                print(f"  [Video] Found existing generated video.")

def run_editor(config):
    """Step 2: Assembles the final video."""
    print("\n=== STEP 2: Final Assembly (MoviePy) ===")
    
    if not os.path.exists(OUTPUT_VIDEO_DIR):
        os.makedirs(OUTPUT_VIDEO_DIR)
    
    # Global Configs (JSON might provide these, Excel won't, so defaults apply)
    output_res = config.get("output_resolution", DEFAULT_RES)
    
    # Generate dynamic filename: YYYYMMDD_HHMMSS_shortid.mp4
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    short_id = str(uuid.uuid4())[:6]
    final_filename = os.path.join(OUTPUT_VIDEO_DIR, f"story_{timestamp}_{short_id}.mp4")
    
    scenes = config.get("scenes", [])
    
    sequencer = StorySequencer(output_width=output_res[0], output_height=output_res[1])
    
    scenes_added = 0

    for i, scene in enumerate(scenes):
        item_name = scene.get("item_name")
        if not item_name: continue
        
        base_name = os.path.splitext(item_name)[0]
        only_video = scene.get("only_video", False)
        
        # 1. Resolve Video Path
        if only_video:
            video_path = os.path.join(VIDEO_INPUT_DIR, item_name)
        else:
            video_path = os.path.join(GEN_VIDEO_DIR, f"{base_name}_video.mp4")
            
        if not os.path.exists(video_path):
            print(f"[Skipping] Video not found: {video_path}")
            continue

        # 2. Resolve Audio Path
        audio_path = None
        if scene.get("tts", False):
            cand_path = os.path.join(GEN_AUDIO_DIR, f"{base_name}_audio.mp3")
            if os.path.exists(cand_path):
                audio_path = cand_path

        # 3. Resolve Text
        title = str(scene.get("title", "")).strip()
        caption = str(scene.get("caption", "")).strip()
        
        # Logic: If both empty, pass empty strings (Sequencer handles "no black bar" logic)
        # Note: Sequencer.create_sidebar_clip checks `if title or caption`.
        
        # 4. Add to Sequencer
        print(f"Adding scene: {item_name}")
        
        trans_path = str(scene.get("transition_video_path", "")).strip()
        if not trans_path:
            trans_path = "testing_tools/green_screen_template.mp4"
            
        trans_audio = str(scene.get("transition_audio_path", "")).strip()
        if not trans_audio:
            trans_audio = "testing_tools/transition_sound.mp3"
            
        cut_time = scene.get("transition_cut_time")
        cut_time = float(cut_time) if cut_time else 0.5
        
        # Ensure we capture a custom logo path if available, or default to "logo.png"
        raw_logo_path = str(scene.get("logo_path", "logo.png")).strip()
        
        # Toggle Logic: Hide logo if 'only_video' is True, show otherwise.
        default_show_logo = False
        
        # Allow user to override by explicitly adding a 'show_logo' column in Excel
        if "show_logo" in scene and scene["show_logo"] != "":
            val = scene["show_logo"]
            if isinstance(val, str):
                show_logo = val.lower() in ['true', '1', 'yes']
            else:
                show_logo = bool(val)
        else:
            show_logo = default_show_logo
            
        final_logo_path = raw_logo_path if show_logo else None
        
        sequencer.add_scene(
            video_path=video_path,
            title=title,
            caption=caption,
            effects_duration=float(scene.get("effects_duration", 0.5)),
            text_direction=scene.get("text_direction", "bottom"), # Changed default to bottom for the news ticker
            audio_path=audio_path,
            ui_style=str(scene.get("ui_style", "box")), # Defaults to the new box template
            box_width_pct=float(scene.get("box_width_pct", 0.88)),
            box_bottom_margin=int(scene.get("box_bottom_margin", 35)),
            title_size=int(scene.get("title_size", 48)),
            caption_size=int(scene.get("caption_size", 40)),
            box_padding=int(scene.get("box_padding", 20)),
            transition_video_path=trans_path,
            transition_cut_time=cut_time,
            transition_audio_path=trans_audio,
            logo_path=final_logo_path
        )
        scenes_added += 1

    if scenes_added > 0:
        print(f"Rendering {scenes_added} scenes to {final_filename}...")
        sequencer.render(final_filename, fps=24)
        print(f"Done! Video saved to: {final_filename}")
        return final_filename
    else:
        print("No valid scenes found to render.")
        return None

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Excel-based AI Video Generator")
    
    parser.add_argument(
        "action", 
        choices=["video", "edit", "all"], 
        help="'video': Generate assets. 'edit': Combine them. 'all': Do both."
    )
    
    parser.add_argument(
        "config_file", 
        help="Path to .xlsx (Excel) or .json config file."
    )

    args = parser.parse_args()

    # Environment Check
    if args.action in ["video", "all"]:
        if "FAL_KEY" not in os.environ or "ELEVENLABS_API_KEY" not in os.environ:
            print("WARNING: FAL_KEY or ELEVENLABS_API_KEY missing in environment.")

    # Load Config
    config_data = load_config(args.config_file)

    # Execute
    if args.action == "video" or args.action == "all":
        run_content_generation(config_data)
        
    if args.action == "edit" or args.action == "all":
        final_path = run_editor(config_data)
        if final_path:
            print(f"\nProcess completed successfully. Final video at: {final_path}")

# 2026-12-08 (register block 177, Michele): ONE place for the encoder settings of the delivered video. Used by the assembly below and by
# api_server._overlay_narration_audio (the second and last encode). PVS_FINAL_QUALITY=standard (default) keeps the 4 Mbps of 2026-07-03;
# "high" = 8 Mbps (12 Mbps peak; 22 Mbps until 2026-12-10, register 213) with the BT.709 colour tags the source clips carry. Visible to Relinx (file size): switched on
# only after they agree. The light preview for the operator (preview_proxy.py) is a separate file and does not change.
def final_video_encode_args() -> dict:
    q = (os.environ.get("PVS_FINAL_QUALITY", "standard") or "").strip().lower()
    if q == "high":
        # 2026-12-10 (register 213, Relinx "riduciamo size", Michele "1080 a 30MB"): was 22000k (about 90 MB per 30 s); 8 Mbps = about 30 MB
        # per 30 s, SSIM 0.987 against the 22 Mbps file of 14d49346 (our clips are 720p upscaled: above 8 Mbps adds size, not detail)
        return {"bitrate": "8000k",
                "ffmpeg_params": ["-maxrate", "12M", "-bufsize", "16M",
                                  "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709"]}
    return {"bitrate": "4000k"}


def assemble_property_video(scenes_config, video_clip_paths, audio_paths, image_paths, output_path, property_name, transition_style="fade", output_format="landscape", logo_path=None, show_captions=False, scene_target_secs=None, caption_font=DEFAULT_CAPTION_FONT, vertical_style=False):
    """Assembles the final property video with the selected transition style.
    Supports: cut, fade, slide_left, slide_right.

    2026-10-23 (Patch J, backlog 82): scene_target_secs (optional, one number per clip in the same order as video_clip_paths)
    is the length each clip must have ON THE TIMELINE (cross-fade overlap included), decided from the measured voice by
    scene_timing.plan_from_anchors. The clip is sped up or slowed down to that length (speed = real length / target); nothing
    is cut. None = every clip keeps its own length (all other jobs, unchanged).

    2026-12-18 (block 287, Opus review): vertical_style=True ONLY for the 9:16 copy of a landscape job: texts and agency logo fade, property
    name under the start logo. A native portrait job (manual / URL / partner) keeps the old style.
    """
    try:
        from moviepy import (
            VideoFileClip, AudioFileClip, ImageClip, ColorClip,
            CompositeVideoClip, concatenate_videoclips
        )
        import moviepy.video.fx as vfx
        import os, math

        # 2026-10-23: ONE value shared with scene_timing (the timeline calculation must use the very same overlap)
        from scene_timing import TRANSITION_SECS as TRANSITION_DURATION   # seconds of overlap for fade/slide (0.5)
        # 2026-07-17: canvas now depends on the job's chosen output format
        # (exactly two supported: landscape or portrait) instead of always
        # being hardcoded landscape -- see api_server.py's
        # _decide_job_format_from_bytes()/_normalize_photo_to_format().
        if output_format == "portrait":
            TARGET_W, TARGET_H = 1080, 1920
        else:
            TARGET_W, TARGET_H = 1920, 1080
        FPS = 24
        # 2026-07-22: per-scene voiceover audio previously started at the
        # exact instant its scene began, with zero lead-in silence -- a
        # genuinely different mechanism from the continuous-narration
        # track (narration.py's LEAD_SECS/TRAIL_SECS, applied later at
        # assembly via _overlay_narration_audio) fixed earlier this
        # session, and never touched by that fix. Confirmed real: the
        # first fraction of a second of speech was getting cut when a
        # video was forwarded through a messaging app, same class of
        # problem as the earlier WhatsApp-trim issue, just a different
        # code path. Uses smaller values than narration.py's 1.0s/1.0s
        # deliberately -- a per-scene clip has a genuinely tighter, fixed
        # time budget (5-10s) that cannot be extended the way a full
        # video's total length can, so a full 1.0s+1.0s here would eat
        # too deeply into real speech room on short scenes.
        SCENE_AUDIO_LEAD_SECS  = 0.5
        SCENE_AUDIO_TRAIL_SECS = 0.5

        # --- Load and prepare each scene clip ---
        clips = []
        audio_segments = []   # (AudioFileClip, start_time_in_final_timeline)
        timeline_cursor = 0.0

        for i, scene in enumerate(scenes_config):
            video_path = video_clip_paths[i] if i < len(video_clip_paths) else None
            audio_path = audio_paths[i] if i < len(audio_paths) else None
            image_path = image_paths[i] if i < len(image_paths) else None

            if not video_path or not os.path.exists(str(video_path)):
                if image_path and os.path.exists(str(image_path)):
                    ac = AudioFileClip(str(audio_path)) if audio_path and os.path.exists(str(audio_path)) else None
                    dur = (ac.duration + SCENE_AUDIO_LEAD_SECS + SCENE_AUDIO_TRAIL_SECS) if ac else 5.0
                    clip = ImageClip(str(image_path)).with_duration(dur)
                    if ac:
                        audio_segments.append((ac, timeline_cursor + SCENE_AUDIO_LEAD_SECS))
                else:
                    continue
            else:
                clip = VideoFileClip(str(video_path)).without_audio()  # strip fal.ai ambient audio
                _target = scene_target_secs[i] if (scene_target_secs and i < len(scene_target_secs)) else None
                if _target and _target > 0 and abs(clip.duration - _target) > 0.02:
                    print(f"[Assemble] scene {i}: clip {clip.duration:.2f}s -> {_target:.2f}s on the timeline (speed {clip.duration / _target:.3f}x)")
                    clip = clip.with_effects([vfx.MultiplySpeed(final_duration=_target)])
                if audio_path and os.path.exists(str(audio_path)):
                    ac = AudioFileClip(str(audio_path))
                    available = max(0.5, clip.duration - SCENE_AUDIO_LEAD_SECS - SCENE_AUDIO_TRAIL_SECS)
                    if ac.duration > available:
                        # Trim audio to clip duration — never loop the video
                        ac = ac.subclipped(0, available)
                    # Trim audio to clip duration if audio is longer
                    # Never trim the clip — clip always runs its full duration
                    # timeline_cursor must advance by clip.duration not audio duration
                    audio_segments.append((ac, timeline_cursor + SCENE_AUDIO_LEAD_SECS))

            if clip.size != (TARGET_W, TARGET_H):
                # 2026-12-17 (block 272): a clip of another shape (the 9:16 copy of a landscape job) is CENTRE CROPPED to the canvas shape,
                # never stretched; a clip already in the canvas shape is only resized, as before.
                _cw, _ch = clip.size
                if abs(_cw / _ch - TARGET_W / TARGET_H) > 0.01:
                    if _cw / _ch > TARGET_W / TARGET_H:
                        _nw = int(round(_ch * TARGET_W / TARGET_H)) // 2 * 2
                        clip = clip.cropped(x_center=_cw / 2, width=_nw)
                    else:
                        _nh = int(round(_cw * TARGET_H / TARGET_W)) // 2 * 2
                        clip = clip.cropped(y_center=_ch / 2, height=_nh)
                clip = clip.resized((TARGET_W, TARGET_H))
            # Burn caption text onto clip if provided
            scene_caption = str(scene.get("caption", "")).strip() if scene else ""
            # 2026-10-08: captions OFF by default; text stays stored on the scene, only the burn-in is gated here.
            if show_captions and scene_caption:
                clip = _burn_caption(clip, scene_caption, font_key=caption_font, vertical=(vertical_style and output_format == "portrait"))
            # Add 1s tail on last scene — prevents audio cutting at final frame
            if i == len(clips) - 1:
                clip = clip.with_duration(clip.duration + 1.0)
            timeline_cursor += clip.duration
            clips.append(clip)
        if not clips:
            import logging
            logging.error("assemble_property_video: no clips to assemble")
            return False

        # --- Build final video with chosen transition ---
        td = TRANSITION_DURATION

        if transition_style == "cut" or len(clips) == 1:
            final = concatenate_videoclips(clips, method="compose")

        elif transition_style == "fade":
            # 2026-10-03 (confirmed live, root-caused): the previous manual
            # with_start()+CompositeVideoClip([bg]+result) approach showed
            # a real ~0.5s solid-black gap at EVERY transition once 3+
            # clips were involved (confirmed via direct frame-by-frame
            # luminosity scan of a real produced video, reproduced in an
            # isolated 5-clip test using the exact same code, and absent
            # in a 2-clip test -- a genuine multi-clip compositing bug,
            # not a caching or perception issue). MoviePy's own built-in
            # concatenate_videoclips(..., padding=-td, method="compose")
            # mechanism -- designed exactly for this -- was verified clean
            # (zero dark frames) on the same 5-clip case and is used here
            # instead of the manual composite.
            faded_clips = []
            for idx, clip in enumerate(clips):
                if idx > 0:
                    clip = clip.with_effects([vfx.CrossFadeIn(td)])
                faded_clips.append(clip)
            final = concatenate_videoclips(faded_clips, padding=-td, method="compose")

        elif transition_style in ("slide_left", "slide_right"):
            side = "left" if transition_style == "slide_left" else "right"
            result = []
            current_start = 0.0
            for idx, clip in enumerate(clips):
                c = clip.with_start(current_start)
                if idx > 0:
                    c = c.with_effects([vfx.SlideIn(td, side)])
                result.append(c)
                current_start += clip.duration if idx == len(clips) - 1 else clip.duration - td
            total_dur = current_start
            bg = ColorClip(size=(TARGET_W, TARGET_H), color=(0, 0, 0), duration=total_dur)
            final = CompositeVideoClip([bg] + result)

        else:
            final = concatenate_videoclips(clips, method="compose")

        # 2026-10-03 (confirmed live, root-caused, SECOND attempt): neither
        # post-transition CompositeVideoClip([final, overlay]) (breaks the
        # crossfade -- solid black at every transition) nor pre-transition
        # per-clip CompositeVideoClip (breaks the overlay's OWN transparency
        # instead -- solid black box throughout, confirmed on real
        # production clips) works. Nesting ANY CompositeVideoClip around a
        # concatenate_videoclips(padding=-td) result breaks something.
        # Manual numpy alpha-blending via .transform() bypasses MoviePy's
        # mask/composite system entirely -- verified clean on real clips.
        import numpy as np
        from PIL import Image as _PILImage

        if vertical_style and output_format == "portrait":
            # 2026-12-18 (block 286, Michele): the 9:16 copy: agency logo + property name centred at the start, logo at the end, with fades
            final = _vertical_title_and_logo(final, TARGET_W, TARGET_H, logo_path, property_name, caption_font)
        elif logo_path and os.path.exists(logo_path):
            try:
                logo_img = _PILImage.open(logo_path).convert("RGBA")
                # Normalize for visual consistency: crop to the logo's actual
                # non-transparent content FIRST, then resize to the target
                # width. Without this, two logo files of the same pixel size
                # but different amounts of transparent padding render at
                # visibly different sizes on screen -- confirmed real case:
                # GIAL's logo fills ~97% of its own canvas edge-to-edge,
                # while another client's logo has real padding around the
                # mark, so sizing off raw file width alone made GIAL look
                # much bigger even at the identical target_logo_w.
                content_bbox = logo_img.getbbox()
                if content_bbox:
                    logo_img = logo_img.crop(content_bbox)
                target_logo_w = int(TARGET_W * 0.12)
                logo_h = int(logo_img.height * target_logo_w / logo_img.width)
                logo_img = logo_img.resize((target_logo_w, logo_h))
                logo_arr = np.array(logo_img).astype(float)
                logo_rgb = logo_arr[:, :, :3]
                logo_alpha = logo_arr[:, :, 3:4] / 255.0
                margin = int(TARGET_W * 0.02)
                lx, ly = TARGET_W - target_logo_w - margin, TARGET_H - logo_h - margin

                def _add_logo(get_frame, t, _lx=lx, _ly=ly, _lw=target_logo_w, _lh=logo_h, _rgb=logo_rgb, _a=logo_alpha):
                    frame = get_frame(t).copy().astype(float)
                    region = frame[_ly:_ly+_lh, _lx:_lx+_lw]
                    frame[_ly:_ly+_lh, _lx:_lx+_lw] = _rgb * _a + region * (1 - _a)
                    return frame.astype("uint8")

                final = final.transform(_add_logo)
            except Exception as e:
                print(f'[Assemble] Logo overlay failed, continuing without it: {e}')

        PVS_WATERMARK_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'pvs_watermark.png')
        if os.path.exists(PVS_WATERMARK_PATH):
            try:
                wm_img = _PILImage.open(PVS_WATERMARK_PATH).convert("RGBA")
                wm_w = 420
                wm_h = int(wm_img.height * wm_w / wm_img.width)
                wm_img = wm_img.resize((wm_w, wm_h))
                wm_arr = np.array(wm_img).astype(float)
                wm_rgb = wm_arr[:, :, :3]
                wm_alpha = wm_arr[:, :, 3:4] / 255.0
                wm_margin = 40
                wx, wy = wm_margin, TARGET_H - wm_h - wm_margin

                def _add_watermark(get_frame, t, _wx=wx, _wy=wy, _ww=wm_w, _wh=wm_h, _rgb=wm_rgb, _a=wm_alpha):
                    frame = get_frame(t).copy().astype(float)
                    region = frame[_wy:_wy+_wh, _wx:_wx+_ww]
                    frame[_wy:_wy+_wh, _wx:_wx+_ww] = _rgb * _a + region * (1 - _a)
                    return frame.astype("uint8")

                final = final.transform(_add_watermark)
            except Exception as e:
                print(f'[Assemble] PVS watermark overlay failed, continuing without it: {e}')
        # Attach all TTS audio tracks positioned correctly on the final timeline
        if audio_segments:
            positioned = [ac.with_start(t) for ac, t in audio_segments]
            # 2026-07-23: ALWAYS wrap in CompositeAudioClip, even for a
            # single segment -- .with_audio() ignores an audio clip's own
            # .start offset unless it's wrapped in a composite, confirmed
            # via an isolated moviepy test. The len(positioned) > 1 else
            # positioned[0] shortcut silently broke the SCENE_AUDIO_LEAD_SECS
            # buffer (added earlier this session) for any job with only
            # one scene carrying audio -- the single most common case.
            combined_audio = CompositeAudioClip(positioned)
            final = final.with_audio(combined_audio)

        print(f"[Assemble] transition_style={transition_style!r}, clips={len(clips)}, output={output_path}")
        final.write_videofile(
            str(output_path),
            temp_audiofile_path=os.path.dirname(os.path.abspath(str(output_path))),   # 2026-12-18 (block 284): MoviePy's temp audio in the JOB folder, not the server cwd
            fps=FPS,
            codec="libx264",
            audio_codec="aac",
            audio_bitrate="128k",
            preset="medium",
            threads=2,
            logger=None,
            **final_video_encode_args(),   # 2026-12-08: was a fixed 4000k (2026-07-03); still the default
        )
        for c in clips:
            try: c.close()
            except: pass
        return True

    except Exception as e:
        import logging, traceback
        logging.error(f"assemble_property_video error: {e}")
        traceback.print_exc()
        return False
