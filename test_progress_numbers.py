"""test_progress_numbers.py - 2026-12-02 (register block 135): the progress messages of a generation count scenes from 1, like the rest of the UI."""
import os, re, sys
FAILS = 0
def check(name, ok, info=""):
    global FAILS
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  -- " + str(info))); FAILS += 0 if ok else 1
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "api_server.py"), encoding="utf-8").read()
msgs = re.findall(r'update\("running", [^\n]*f"(Enhancing image|Generating audio|Generating video clip|QC check on clip)([^"]*)"', src)
check("PN1 the four progress messages are found", len(msgs) == 4, msgs)
check("PN2 none counts from 0 or with total n-1", not [m for m in msgs if "{i} of" in m[1] or "{n-1}" in m[1] or "scene_{i:03d}" in m[1]], msgs)
check("PN3 all say {i+1} of {n} (scena {i+1}", all("{i+1} of {n} (scena {i+1}" in m[1] for m in msgs), msgs)
fsr = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fake_stop_resume.py"), encoding="utf-8").read()
check("PN4 fake_stop_resume waits for the SECOND clip with the new numbering", '"video clip 2 of"' in fsr and '"video clip 1 of"' not in fsr)
ffp = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fake_failure_paths.py"), encoding="utf-8").read()
check("PN5 fake_failure_paths T4 stops during the 2nd and the 4th clip with the new numbering", "m = stop_at(2)" in ffp and "m = stop_at(4)" in ffp and "stop_at(1)" not in ffp and "stop_at(3)" not in ffp)
print("FAILS", FAILS); sys.exit(1 if FAILS else 0)
