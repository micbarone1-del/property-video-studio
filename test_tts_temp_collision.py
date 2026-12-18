"""2026-12-18 (block 283, found by the T-V3 load test n=50): generate_speech wrote its temp file as "temp_<name>" in the
server's folder, the same name for every job, so narrations built together broke each other ("Error opening input file
temp_sentence_001.mp3" -> "TTS measurement failed on initial narration", 4 jobs of 50 failed, 37 failed attempts).
Zero cost: the voice provider is replaced by a local fake that returns a short silent mp3 after a small delay.

TC1 6 narrations of 4 sentences built together: all ok, every sentence clip present
TC2 nothing left behind: no temp_*.mp3 in the working folder, none next to the outputs
TC3 a single call still writes the output file (normal path)
"""
import base64, io, os, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ["TTS_PROVIDER"] = "google"
os.environ.setdefault("GOOGLE_TTS_API_KEY", "fake-test-key")
os.environ.setdefault("GOOGLE_API_KEY", "fake-test-key")

from pydub import AudioSegment
import voice_generation as VG
import narration as N

VG.TTS_PROVIDER = "google"
_buf = io.BytesIO()
AudioSegment.silent(duration=400).export(_buf, format="mp3")
MP3_B64 = base64.b64encode(_buf.getvalue()).decode()


class _Resp:
    status_code = 200
    text = ""
    def json(self):
        return {"audioContent": MP3_B64}


def fake_post(*a, **k):
    time.sleep(0.05)   # the provider's wait: lets the calls overlap as they do on the server
    return _Resp()


VG.requests.post = fake_post

results = []
def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  " + str(detail)[:300]))


work = Path(tempfile.mkdtemp(prefix="tc_tts_"))
os.chdir(work)   # the old code wrote temp_<name> into the current folder
TEXT = "Il soggiorno e' ampio. La cucina e' abitabile. Le camere sono due. Il balcone e' luminoso."

with ThreadPoolExecutor(6) as ex:
    outs = list(ex.map(lambda i: N.synthesize_sentences(TEXT, "it-IT-Chirp3-HD-Leda", tmp_parent=str(work)), range(6)))
check("TC1 6 narrations built together: all ok, 4 clips each",
      all(o["ok"] and len(o["clips"]) == 4 for o in outs), [(o["ok"], o.get("error")) for o in outs])

left = [str(p) for p in work.rglob("temp_*.mp3")]
check("TC2 no temp file left behind", not left, left)

out = work / "single.mp3"
check("TC3 a single call writes the output file", VG.generate_speech("Una frase di prova.", str(out), voice_id="it-IT-Chirp3-HD-Leda")
      and out.exists() and out.stat().st_size > 0)

import shutil; os.chdir("/"); shutil.rmtree(str(work), ignore_errors=True)
print("RESULT: %d PASS / %d FAIL" % (sum(results), len(results) - sum(results)))
sys.exit(0 if all(results) else 1)
