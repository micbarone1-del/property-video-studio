#!/usr/bin/env python3
"""720p native vs 1080p upscaled (Michele 2026-12-10, register 212): ONE Luma clip at 720p, kept both as it comes from Luma and after the
production Topaz upscale to 1080p. Experiment only: the production function generate_video_single is used as is; in this process only,
_upscale_video is wrapped to keep a copy of the 720p file it receives. Cost: one Luma 720p clip (0.30 USD) + Topaz (0.10 USD).

Run as root (the keys are only in the production .env, never printed):
    cd /var/www/property-video-studio && set -a && . ./.env && set +a
    venv/bin/python /home/pvsdev/property-video-studio/tools/exp_res_compare.py PHOTO.jpg OUT_DIR
"""
import os
import shutil
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import video_generation as vg  # noqa: E402


def main(photo, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    keep = os.path.join(out_dir, "clip_720p_native.mp4")
    real = vg._upscale_video

    def wrapped(raw_path, output_path):
        shutil.copy2(raw_path, keep)
        return real(raw_path, output_path)

    vg._upscale_video = wrapped
    out = os.path.join(out_dir, "clip_1080p_upscaled.mp4")
    ok = vg.generate_video_single(photo, 5, out, space_type="large", pov_movement="walk_in_explore", model_tier="luma",
                                  output_format="landscape", resolution="720p")
    for p in (keep, out):
        if os.path.exists(p):
            os.chmod(p, 0o644)
    print("ok", ok, "| 720p kept:", os.path.exists(keep), "| 1080p:", os.path.exists(out))
    return 0 if ok and os.path.exists(keep) else 1


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1], sys.argv[2]))
