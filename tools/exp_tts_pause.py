#!/usr/bin/env python3
"""Where does the voice pause? (Michele 2026-12-10, register 217: "1,5 [PAUSA] vani"). A few short sentences through the PRODUCTION
voice_generation.generate_speech (same voice, same cleaning), raw text vs spoken form, then the silences inside each sentence.
Cost: a few Google TTS characters (well under 0.01 EUR). Run as root:
    cd /var/www/property-video-studio && set -a && . ./.env && set +a
    venv/bin/python /home/pvsdev/property-video-studio/tools/exp_tts_pause.py OUT_DIR"""
import os, re, subprocess, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import voice_generation as vg  # noqa: E402

CASES = [("A_virgola_numero", "Le unità variano da 1,5 vani a 4 vani."),
         ("B_mezzo", "Le unità variano da un vano e mezzo a 4 vani."),
         ("C_mq_virgola", "Il terrazzo misura 62,5 metri quadri."),
         ("D_mq_parola", "Il terrazzo misura 62 virgola 5 metri quadri."),
         ("E_punto", "Il giardino misura 1.5 ettari.")]


def main(out):
    os.makedirs(out, exist_ok=True)
    real = vg.sanitize_for_tts
    vg.sanitize_for_tts = lambda t: t   # raw text to the voice: we test how the VOICE reads each written form (only in this process)
    for name, text in CASES:
        p = os.path.join(out, name + ".mp3")
        vg.generate_speech(text, p)
        sil = subprocess.run(["ffmpeg", "-i", p, "-af", "silencedetect=noise=-40dB:d=0.12", "-f", "null", "-"], capture_output=True, text=True).stderr
        gaps = re.findall(r"silence_start: ([0-9.]+).*?silence_duration: ([0-9.]+)", sil, re.S)
        dur = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p], capture_output=True, text=True).stdout.strip()
        os.chmod(p, 0o644)
        print(f"{name:18s} {dur:>8s} s  pauses inside: {[(round(float(a), 2), round(float(b), 2)) for a, b in gaps]}  | {text}")
    vg.sanitize_for_tts = real


if __name__ == "__main__":
    if len(sys.argv) > 1:
        main(sys.argv[1])
    else:
        import test_runs   # block 236: own run folder with a card
        from pathlib import Path
        main(str(test_runs.start("tts_pause", scratch=Path("/var/www/property-video-studio/jobs/_test_scratch"))))
