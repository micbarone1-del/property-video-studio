#!/usr/bin/env python3
"""Demo only (2026-12-08): English voice lines for the job 9da3088e demo.

Generates one MP3 per scene line with Google TTS (Chirp3 HD) for two voices,
so the best one can be chosen and laid on the finished video.
No app code, no job folder is read or written.

Run as root, with the production key loaded in the environment (never printed):
    set -a; . /var/www/property-video-studio/.env; set +a
    python3 tools/demo_en_voice.py /home/pvsdev/demo/voice            # standard, 2 voices
    python3 tools/demo_en_voice.py /home/pvsdev/demo/voice premium    # premium, Aoede

Cost: about 900 characters in total (6 lines x 2 voices), a few cents.
"""
import base64
import os
import sys

import requests

URL = "https://texttospeech.googleapis.com/v1/text:synthesize"
VOICES = ["en-US-Chirp3-HD-Charon", "en-US-Chirp3-HD-Aoede"]

# One line per scene; same order and slot as the Italian narration.
# "standard" = job 9da3088e (720p + upscale), "premium" = job da983c2e (1080p native).
SETS = {}
SETS["standard"] = [
    "Your Studio presents a one-of-a-kind apartment on Via Giulia, in the heart of Rome.",
    "It sits inside Palazzo Donarelli Ricci, behind a striking sgraffito facade.",
    "Renaissance masters Polidoro da Caravaggio and Maturino da Firenze left their mark here.",
    "Rare charm, real history, and beautifully crafted rooms.",
    "Here, beauty isn't just the setting. It's a way of life.",
    "A Renaissance courtyard to fall in love with. Call Your Studio today.",
]
SETS["premium"] = [
    "Your Studio presents an apartment on Via Giulia, in the heart of Rome.",
    "A generous 110 square meters.",
    "The spacious living room centers on a full library.",
    "Here, beauty isn't just the setting. It's a way of life.",
    "Charm, history and beautiful rooms make it rare.",
    "Behind a sgraffito facade. Call Your Studio today.",
]


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "/home/pvsdev/demo/voice"
    which = sys.argv[2] if len(sys.argv) > 2 else "standard"
    lines = SETS[which]
    voices = VOICES if which == "standard" else ["en-US-Chirp3-HD-Aoede"]
    prefix = "" if which == "standard" else which + "_"
    key = os.environ.get("GOOGLE_TTS_API_KEY", "").strip()
    if not key:
        sys.exit("GOOGLE_TTS_API_KEY not set: load the .env first (see the top of this file)")
    os.makedirs(out, exist_ok=True)
    chars = 0
    for voice in voices:
        short = voice.rsplit("-", 1)[-1].lower()
        for i, text in enumerate(lines, 1):
            body = {
                "input": {"text": text},
                "voice": {"languageCode": "en-US", "name": voice},
                "audioConfig": {"audioEncoding": "MP3", "sampleRateHertz": 44100},
            }
            r = requests.post(f"{URL}?key={key}", json=body, timeout=60)
            if r.status_code != 200:
                sys.exit(f"{voice} line {i}: HTTP {r.status_code} {r.text[:300]}")
            path = os.path.join(out, f"{prefix}{short}_{i}.mp3")
            with open(path, "wb") as f:
                f.write(base64.b64decode(r.json()["audioContent"]))
            os.chmod(path, 0o644)
            chars += len(text)
            print(f"ok {path}")
    print(f"done: {chars} characters")


if __name__ == "__main__":
    main()
