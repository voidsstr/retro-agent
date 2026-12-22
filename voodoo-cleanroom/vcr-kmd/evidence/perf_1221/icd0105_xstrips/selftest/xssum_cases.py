#!/usr/bin/env python3
"""xssum.py's offline cases (part of run_selftest.sh): a synthetic folder that must pass (mkgood.py
renders its ICD log lines from the format strings of the fork's fxapi.c at the DLL's own commit), the
xstrips2 reviewer's vacuous folder (vacuous/), and one damaged copy of the good folder per rule, each
of which must fail with the rule's own words. Reads nothing from a box; writes only in a temp dir.

    xssum_cases.py            XSSUM=<path> tests another copy (the mutation check's); XSWORK=<dir>
                              keeps the folders there; FXAPI=<path> uses that fxapi.c instead of git
"""
import json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
EV = HERE.parent                       # the evidence folder: xssum.py, the cells files
W = EV.parents[4]                      # the retro-agent checkout
COMMIT = "24232e6"                     # fork retro3dfx-gl: the source of opengl32_..._d8de66ed.dll
CLONES = (W / "voodoo-cleanroom/build/retro3dfx-gl",
          Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-gl"))
XSSUM = Path(os.environ.get("XSSUM", EV / "xssum.py"))
VACUOUS = HERE / "vacuous"
WORK = Path(os.environ.get("XSWORK") or tempfile.mkdtemp(prefix="xssum-cases-"))
GOOD = WORK / "good"


def fxapi_text():
    if os.environ.get("FXAPI"):
        try:
            return Path(os.environ["FXAPI"]).read_text(encoding="latin-1")
        except OSError as e:
            return f"!!! FXAPI={os.environ['FXAPI']}: {e}: the cases did NOT run"
    for c in CLONES:
        r = subprocess.run(["git", "-C", str(c), "show", f"{COMMIT}:src/mesa/drivers/glide/fxapi.c"],
                           capture_output=True)
        if r.returncode == 0:
            return r.stdout.decode("latin-1")
    return f"!!! no fork clone holds {COMMIT} ({', '.join(map(str, CLONES))}): the cases did NOT run"


FX = fxapi_text()
if FX.startswith("!!! "):
    if not os.environ.get("XSWORK"):
        shutil.rmtree(WORK, ignore_errors=True)
    print(FX)
    sys.exit(2)
WORK.mkdir(parents=True, exist_ok=True)
(WORK / "fxapi.c").write_text(FX, encoding="latin-1")
subprocess.run([sys.executable, str(HERE / "mkgood.py"), str(GOOD), str(WORK / "fxapi.c"), str(EV)],
               check=True, capture_output=True)


def run(folder):
    r = subprocess.run([sys.executable, str(XSSUM), str(folder)], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def edit(f, fn):
    f.write_text(fn(f.read_text(encoding="latin-1")), encoding="latin-1")


def sub(f, old, new, count=1):
    def g(s):
        assert s.count(old) >= 1, (f, old)
        return s.replace(old, new, count) if count else s.replace(old, new)
    edit(f, g)


def lines_without(f, pattern):
    edit(f, lambda s: "\r\n".join(l for l in s.splitlines() if not re.search(pattern, l)) + "\r\n")


def set_json(f, **kv):
    d = json.loads(f.read_text())
    d.update(kv)
    f.write_text(json.dumps(d))


def blocks_of(f):
    s = f.read_text(encoding="latin-1").splitlines()
    out, cur = [], None
    for l in s:
        if "PROCESS_ATTACH" in l:
            cur = [l]
            out.append(cur)
        else:
            cur.append(l)
    return out


def write_blocks(f, bl):
    f.write_text("\r\n".join(l for b in bl for l in b) + "\r\n", encoding="latin-1")


def no_exit(f, i=-1):
    """block i loses its DETACH and its exit lines (a terminated process)"""
    bl = blocks_of(f)
    bl[i] = [l for l in bl[i] if not re.search(r"PROCESS_DETACH|strip totals|strip last frame|cleangraphics", l)]
    write_blocks(f, bl)


def fcmp(d, pair, px=None, rows=None, line=None):
    f = d / "framecmp.txt"
    out = []
    for l in f.read_text().splitlines():
        if l.startswith(pair + ":"):
            if line is not None:
                l = line
            else:
                if px is not None:
                    l = re.sub(r": \d+ pixel", f": {px} pixel", l)
                if rows is not None:
                    l = re.sub(r"of \d+ rows compared", f"of {rows} rows compared", l)
        out.append(l)
    f.write_text("\n".join(out) + "\n")


def drop_pair(d, pair):
    f = d / "framecmp.txt"
    f.write_text("\n".join(l for l in f.read_text().splitlines() if not l.startswith(pair + ":")) + "\n")


def zero_fans(f):
    def g(s):
        s = re.sub(r"(strip totals: \d+ of \d+ listed triangles sent in \d+ strip\(s\), )\d+ in \d+",
                   r"\g<1>0 in 0", s)
        s = re.sub(r"(strip last frame: swap \d+ sent )\d+( of \d+ listed triangles in )\d+", r"\g<1>0\g<2>0", s)
        return s
    edit(f, g)


def tse_merge(d):
    pass


S = "icdlog_shot_"
CASES = [
    # (name, mutate(d), expect rc, expected substring)
    ("G0 the synthetic folder passes", lambda d: None, 0, "every required result is there"),
    ("G1 a TSE process that made no context is left out",
     lambda d: edit(d / "icdlog_tse.log", lambda s: "### DllMain PROCESS_ATTACH: retrogl LOADED by "
                    "'C:\\WINDOWS\\system32\\sspipes.scr' (pid=9) ###\r\n" + s),
     0, "made no context - left out"),
    ("G2 a shot that unloaded and reloaded the ICD (vid_restart) is one process",
     lambda d: edit(d / f"{S}q3x32.log", lambda s: s.replace(
         "cleangraphics: grGlideShutdown returned",
         "cleangraphics: grGlideShutdown returned\r\n" + s.splitlines()[0], 1)
         + "\r\n".join(s.splitlines()[1:]) + "\r\n"),
     0, "(2 loads)"),
    ("G3 a terminated s shot (forced close) is noted, its pixels still a control",
     lambda d: (no_exit(d / f"{S}q3s32.log"), set_json(d / "shots/q3s32/run.json", close=False)),
     0, "its last frame was not counted"),
    ("G4 a terminated o shot needs nothing at its exit",
     lambda d: no_exit(d / f"{S}q3o16.log"), 0, "nothing at its exit is needed"),
    ("G5 a FORCE-killed TSE cell that still exited is fine",
     lambda d: sub(d / "round_xs_tse/tse_s1.log", "closed", "!! SeriousSam.exe was still running 10 s "
                   "after WM_CLOSE and was FORCE-killed"), 0, "every required result is there"),
    ("G6 an earlier process before the round's last cell is left to the last",
     lambda d: edit(d / "icdlog_main.log", lambda s: (d / f"{S}q3o16.log").read_text(encoding="latin-1") + s),
     0, "2 processes in the log; the last is the round's last cell"),
    ("G7 an earlier process before DOOM 3's last cell is left to the last",
     lambda d: edit(d / "icdlog_d3.log", lambda s: (d / "icdlog_main.log").read_text(encoding="latin-1") + s),
     0, "2 processes in the log; the last is the round's last cell"),
    ("V0 the reviewer's vacuous folder fails", None, 1, "PROCESS_ATTACH"),
    ("F42 a round cell named x that runs RETROGL_STRIPS=0",
     lambda d: set_json(d / "round_xs_main/round.json", cells=[
         dict(c, extra=c["extra"] + ["--env", "RETROGL_STRIPS=0"]) if c["name"] == "q3_32_x2" else c
         for c in json.loads((d / "round_xs_main/round.json").read_text())["cells"]]), 1,
     "q3_32_x2: named the x arm, but its arguments run the o arm"),
    ("F43 a TSE cell named x that runs RETROGL_STRIPS=0, its process off",
     lambda d: ((d / "cells_xs_tse.json").write_text(json.dumps([
         c[:4] + [["--env", "RETROGL_STRIPS=0"]] if c[0] == "tse_x1" else c
         for c in json.loads((d / "cells_xs_tse.json").read_text())])),
         write_blocks(d / "icdlog_tse.log", (lambda b: [b[0], b[2]] + b[2:])(blocks_of(d / "icdlog_tse.log")))),
     1, "tse_x1: its RETROGL_STRIPS is no arm, or not the arm its name says"),
    ("F41 an empty shot log", lambda d: (d / f"{S}q3o32.log").write_text(""), 1,
     "no process loaded the ICD in it"),
    ("F1 every log sends 0 fans (vacuous, with headers)",
     lambda d: [zero_fans(f) for f in d.glob("icdlog_*.log")], 1, "NO FANS"),
    ("F2 a shot's process sent fans but its captured frame none",
     lambda d: edit(d / f"{S}q3x32.log", lambda s: re.sub(r"(strip last frame: swap \d+ sent )\d+( of \d+ "
                    r"listed triangles in )\d+", r"\g<1>0\g<2>0", s)),
     1, "NO VERDICT: the x shot is not valid (the captured frame sent no fan"),
    ("F3 an x shot force-closed: its exit lines lost",
     lambda d: (no_exit(d / f"{S}q3x16.log"), set_json(d / "shots/q3x16/run.json", close=False)),
     1, "NO VERDICT: the x shot is not valid (TERMINATED (no PROCESS_DETACH): its exit lines were lost - the close was forced)"),
    ("F3b an x shot terminated though run.json says it closed",
     lambda d: no_exit(d / f"{S}rtx16.log"), 1, "a crash?"),
    ("F4 an x shot from a DLL with no last-frame line",
     lambda d: lines_without(d / f"{S}q3x32.log", "strip last frame"), 1,
     "exited without its strip last frame: line"),
    ("F4b an x shot with no totals line",
     lambda d: lines_without(d / f"{S}q3x32.log", "strip totals"), 1, "exited without its strip totals: line"),
    ("F5 the q3x16 shot's log was not fetched",
     lambda d: (d / f"{S}q3x16.log").unlink(), 1, "icdlog_shot_q3x16.log is missing"),
    ("F6 a shot log with no PROCESS_ATTACH header",
     lambda d: lines_without(d / f"{S}rtx16.log", "PROCESS_ATTACH"), 1, "before the first PROCESS_ATTACH"),
    ("F7 the x shot ran strips off",
     lambda d: sub(d / f"{S}q3x32.log", "(fxstrip.h) exact", "(fxstrip.h) off"), 1, "ran off, not exact"),
    ("F8 an o shot ran the exact rule",
     lambda d: sub(d / f"{S}q3o32.log", "(fxstrip.h) off", "(fxstrip.h) exact"), 1,
     "NO VERDICT: the o shot is not valid (ran exact, not off)"),
    ("F9 an x shot's run.json has RETROGL_STRIPS=0",
     lambda d: set_json(d / "shots/q3x32/run.json", env={"RETROGL_STRIPS": "0"}), 1, "run.json's RETROGL_STRIPS"),
    ("F9b an s shot's run.json has no RETROGL_STRIPS",
     lambda d: set_json(d / "shots/rts16/run.json", env={}), 1, "run.json's RETROGL_STRIPS"),
    ("F10 a shot at the wrong depth", lambda d: set_json(d / "shots/q3o16/run.json", depth=32), 1,
     "run.json's depth is 32, not 16"),
    ("F10b a shot with no run.json", lambda d: (d / "shots/q3o32b/run.json").unlink(), 1, "run.json unreadable"),
    ("F11 a positive control of 0 pixels", lambda d: fcmp(d, "q3o32 vs q3s32", px=0), 1,
     "NO VERDICT: its title and depth's positive control saw no change"),
    ("F11b the 16 bpp control at 0 px blocks the 16 bpp claim", lambda d: fcmp(d, "q3o16 vs q3s16", px=0), 1,
     "NO CONTROL: 0 px"),
    ("F12 a control not in framecmp.txt", lambda d: drop_pair(d, "rto16 vs rts16"), 1,
     "NO CONTROL: rto16 vs rts16 is not in framecmp.txt"),
    ("F13 the claim fails: pixels differ", lambda d: fcmp(d, "rtx16 vs rto16", px=4), 1,
     "FAIL: 4 pixel(s) differ"),
    ("F14 the claim over too few rows", lambda d: fcmp(d, "q3x16 vs q3o16", rows=300), 1,
     "only 300 of 768 rows compared"),
    ("F14b a claim not in framecmp.txt", lambda d: drop_pair(d, "q3x32 vs q3o32"), 1,
     "NO VERDICT: q3x32 vs q3o32 is not in framecmp.txt"),
    ("F15 the repeat differs", lambda d: fcmp(d, "q3o32 vs q3o32b", px=2), 1, "the frozen frame does not repeat"),
    ("F16 no framecmp.txt", lambda d: (d / "framecmp.txt").unlink(), 1, "framecmp.txt is not there"),
    ("F17 a pair framecmp could not compare",
     lambda d: fcmp(d, "q3x32 vs q3o32", line="q3x32 vs q3o32: sizes differ (1024, 768) (800, 600)"), 1,
     "not compared: q3x32 vs q3o32: sizes differ"),
    ("F18 the main round's last cell sent no fan", lambda d: zero_fans(d / "icdlog_main.log"), 1,
     "the round timed the list path against itself"),
    ("F19 the main round's last cell terminated", lambda d: no_exit(d / "icdlog_main.log"), 1,
     "TERMINATED (no PROCESS_DETACH): its exit lines were lost"),
    ("F20 the rt round's last cell exited without totals",
     lambda d: lines_without(d / "icdlog_rt.log", "strip totals"), 1, "exited without its strip totals"),
    ("F21 the main round's last cell ran strips off",
     lambda d: sub(d / "icdlog_main.log", "(fxstrip.h) exact", "(fxstrip.h) off"), 1, "ran off, not exact"),
    ("F22 the main round's log is another title's",
     lambda d: shutil.copy(d / "icdlog_rt.log", d / "icdlog_main.log"), 1, "not the title's (*quake3*)"),
    ("F22b the round log is missing", lambda d: (d / "icdlog_rt.log").unlink(), 1, "icdlog_rt.log is missing"),
    ("F23 DOOM 3 ran the exact rule", lambda d: sub(d / "icdlog_d3.log", "(fxstrip.h) off", "(fxstrip.h) exact",
                                                    count=0), 1, "ran exact, not off"),
    ("F24 DOOM 3 off, but not for DOOM 3's reason",
     lambda d: sub(d / "icdlog_d3.log", ": strips stay off in DOOM 3 (RETROGL_EMULATE's scope, or the image "
                   "is doom3*.exe)", "", count=0), 1, "without DOOM 3's reason"),
    ("F24b one of DOOM 3's three contexts not for DOOM 3's reason",
     lambda d: sub(d / "icdlog_d3.log", ": strips stay off in DOOM 3 (RETROGL_EMULATE's scope, or the image "
                   "is doom3*.exe)", ""), 1, "without DOOM 3's reason"),
    ("F25 DOOM 3 printed strip totals",
     lambda d: edit(d / "icdlog_d3.log", lambda s: s + "### DllMain PROCESS_DETACH: retrogl process exit "
                    "(pid=512) ###\r\n" + [l for l in (d / "icdlog_main.log").read_text(encoding="latin-1")
                                          .splitlines() if l.startswith("strip totals")][0] + "\r\n"),
     1, "strip totals or last frame printed with strips off"),
    ("F25b an x process's builder is off for DOOM 3's reason in a TSE cell",
     lambda d: sub(d / "icdlog_tse.log", "(fxstrip.h) off - an indexed GL_TRIANGLES list goes to Glide as a list",
                   "(fxstrip.h) off - an indexed GL_TRIANGLES list goes to Glide as a list: strips stay off in "
                   "DOOM 3 (x)"), 1, "for DOOM 3's reason in a process that is not DOOM 3"),
    ("F26 a TSE cell's process missing",
     lambda d: write_blocks(d / "icdlog_tse.log", blocks_of(d / "icdlog_tse.log")[1:]), 1,
     "6 process(es) made a context for 7 cell(s)"),
    ("F27 TSE processes out of cell order",
     lambda d: write_blocks(d / "icdlog_tse.log", (lambda b: [b[0], b[2], b[1]] + b[3:])(
         blocks_of(d / "icdlog_tse.log"))), 1, "tse_x1: ran off, not exact"),
    ("F28 a terminated exact TSE process whose cell log shows no FORCE-kill",
     lambda d: sub(d / "round_xs_tse/tse_x2.log", "was FORCE-killed", "was closed"), 1, "did it crash?"),
    ("F29 a terminated exact TSE process with no cell log",
     lambda d: (d / "round_xs_tse/tse_x2.log").unlink(), 1, "there is no cell log"),
    ("F30 every exact TSE process terminated",
     lambda d: ([no_exit(d / "icdlog_tse.log", i) for i in (0, 1)],
                [sub(d / f"round_xs_tse/{c}.log", "closed", "was FORCE-killed") for c in ("tse_warm", "tse_x1")]),
     1, "UNMEASURED"),
    ("F31 no exact TSE process sent a fan", lambda d: zero_fans(d / "icdlog_tse.log"), 1, "NO FANS: no exact process"),
    ("F32 an exited 0.1.102 TSE process without totals",
     lambda d: write_blocks(d / "icdlog_tse.log", (lambda b: b[:3] + [[l for l in b[3] if "strip totals" not in l]]
                                                   + b[4:])(blocks_of(d / "icdlog_tse.log"))), 1,
     "tse_s1: exited without its strip totals"),
    ("F32b cells_xs_tse.json missing", lambda d: (d / "cells_xs_tse.json").unlink(), 1, "cells_xs_tse.json unreadable"),
    ("F33 an arm with no fps", lambda d: set_json(d / "round_xs_main/round.json", cells=[
        c for c in json.loads((d / "round_xs_main/round.json").read_text())["cells"]
        if not re.match(r"q3_16_x\d", c["name"])]), 1, "q3_16   !!! an arm is missing"),
    ("F34 an s shot's frame sent no strip",
     lambda d: edit(d / f"{S}q3s16.log", lambda s: re.sub(r"(listed triangles in \d+ fan\(s\) and )\d+( in )\d+",
                                                          r"\g<1>0\g<2>0", s)), 1, "its frame sent no strip"),
    ("F35 a control from an s shot that ran strips off",
     lambda d: sub(d / f"{S}rts16.log", "(fxstrip.h) 0.1.102", "(fxstrip.h) off"), 1,
     "NO CONTROL: 3 px, but a shot of the pair is not valid"),
    ("F36 a shot log whose process is another title's",
     lambda d: sub(d / f"{S}q3x32.log", "Quake3-TeamArena\\quake3.exe", "Doom3\\DOOM3.exe"), 1,
     "not the title's (*quake3*)"),
    ("F37 stray lines before the first header",
     lambda d: edit(d / f"{S}q3o32.log", lambda s: "left over from an earlier run\r\n" + s), 1,
     "1 line(s) before the first PROCESS_ATTACH header"),
    ("F38 a reload whose second load was terminated",
     lambda d: edit(d / f"{S}q3x32.log", lambda s: s + s.splitlines()[0] + "\r\n" + s.splitlines()[3] + "\r\n"),
     1, "NO VERDICT: TERMINATED"),
    ("F39 a shot log that is the previous label's (another process last)",
     lambda d: edit(d / f"{S}q3x32.log", lambda s: s + (d / f"{S}q3o32.log").read_text(encoding="latin-1")),
     1, "ran off, not exact"),
    ("F40 a builder line with an unknown value",
     lambda d: sub(d / f"{S}q3x32.log", "RETROGL_STRIPS=2 (fxstrip.h) exact",
                   "RETROGL_STRIPS=0 [unknown value: 0 applies] (fxstrip.h) off"), 1, "ran off, not exact"),
]

fail = 0
for name, mut, want_rc, want in CASES:
    if mut is None:
        folder = VACUOUS
    else:
        folder = WORK / re.sub(r"\W+", "_", name.split()[0])
        if folder.exists():
            shutil.rmtree(folder)
        shutil.copytree(GOOD, folder)
        mut(folder)
    rc, out = run(folder)
    ok = rc == want_rc and want in out
    fail |= not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}: rc={rc}" + ("" if ok else f" (want rc={want_rc} and {want!r})"))
    if not ok and os.environ.get("XSVERBOSE"):
        print(out)
print(f"== {len(CASES)} case(s), {'all as expected' if not fail else 'SOME NOT AS EXPECTED'}")
if os.environ.get("XSWORK") or fail:
    print(f"   (the folders are in {WORK})")
else:
    shutil.rmtree(WORK)
sys.exit(1 if fail else 0)
