"""2026-12-18 (block 284, Opus review of PR 100): MoviePy 2.1.1 write_videofile puts its temp audio in the process's current
folder as "<output stem>TEMP_MPY_wvf_snd.mp4". Two jobs with the same property name (same "<name>_final.mp4") assembled at
the same time share that file: a video can be muxed with the OTHER job's narration, silently. Every app write_videofile with
audio now passes temp_audiofile_path = the output's folder (the job folder). Zero cost, local only.

TM1 every write_videofile in the app files that can carry audio passes temp_audiofile_path
TM2 mechanism: 6 pairs of same-named outputs in two folders (440 Hz / 880 Hz), written together WITH the folder path:
    each output keeps its own tone, nothing left in the current folder
TM3 control: the same WITHOUT the path (the old call) -> shows the shared temp name in the current folder (collision possible)
"""
import os, re, sys, tempfile, shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from moviepy import ColorClip
from moviepy.audio.AudioClip import AudioArrayClip
from moviepy import AudioFileClip

results = []
def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  " + str(detail)[:400]))


# TM1: static guard on the app files
missing = []
for f in sorted(x for x in os.listdir(HERE) if x.endswith(".py") and not x.startswith("test_") and x != os.path.basename(__file__)):
    try:
        src = open(os.path.join(HERE, f)).read()
    except OSError:
        continue
    for m in re.finditer(r"\.write_videofile\(", src):
        call = src[m.end(): m.end() + 600]
        call = call[: call.find(")\n")] if ")\n" in call else call
        if "audio=False" in call:
            continue
        if "temp_audiofile_path" not in call:
            missing.append("%s:%d" % (f, src[: m.start()].count("\n") + 1))
check("TM1 every app write_videofile with audio passes temp_audiofile_path", not missing, missing)


def tone(freq, secs=1.0, fps=44100):
    t = np.arange(int(secs * fps)) / fps
    a = 0.5 * np.sin(2 * np.pi * freq * t)
    return AudioArrayClip(np.stack([a, a], axis=1), fps=fps)


def dominant(path):
    a = AudioFileClip(path)
    arr = a.to_soundarray(fps=22050)[:, 0]
    a.close()
    spec = np.abs(np.fft.rfft(arr))
    return float(np.fft.rfftfreq(len(arr), 1 / 22050)[spec.argmax()])


def write(out, freq, with_path):
    v = ColorClip((64, 64), color=(10, 10, 10), duration=1.0).with_audio(tone(freq))
    kw = {"temp_audiofile_path": os.path.dirname(out)} if with_path else {}
    v.write_videofile(out, fps=12, codec="libx264", audio_codec="aac", logger=None, **kw)
    v.close()


work = Path(tempfile.mkdtemp(prefix="tc_mpy_"))
cwd0 = os.getcwd()
os.chdir(work)
try:
    jobs = []
    for i in range(6):
        for freq, tag in ((440, "a"), (880, "b")):
            d = work / ("job%d%s" % (i, tag)); d.mkdir()
            jobs.append((str(d / "Villa_Rosa_final.mp4"), freq))
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(lambda j: write(j[0], j[1], True), jobs))
    got = [(round(dominant(p)), f) for p, f in jobs]
    wrong = [(p, g, f) for (p, f), (g, _) in zip(jobs, got) if abs(g - f) > 20]
    left = [p.name for p in work.glob("*TEMP_MPY*")]
    check("TM2 same-named outputs written together keep their own audio; nothing in the current folder", not wrong and not left, (wrong, left))

    # TM3 control: the old call puts the temp audio in the current folder, under a name shared by same-named outputs
    seen = set()
    import moviepy.audio.AudioClip as _AC
    _orig = _AC.AudioClip.write_audiofile
    def spy(self, filename, *a, **k):
        seen.add(os.path.abspath(filename)); return _orig(self, filename, *a, **k)
    _AC.AudioClip.write_audiofile = spy
    try:
        d1, d2 = work / "c1", work / "c2"; d1.mkdir(); d2.mkdir()
        write(str(d1 / "Villa_Rosa_final.mp4"), 440, False)
        write(str(d2 / "Villa_Rosa_final.mp4"), 880, False)
    finally:
        _AC.AudioClip.write_audiofile = _orig
    check("TM3 control: without the path both jobs use ONE temp audio file in the current folder", len(seen) == 1 and
          os.path.dirname(next(iter(seen))) == str(work), seen)
finally:
    os.chdir(cwd0)
    shutil.rmtree(str(work), ignore_errors=True)

print("RESULT: %d PASS / %d FAIL" % (sum(results), len(results) - sum(results)))
sys.exit(0 if all(results) else 1)
