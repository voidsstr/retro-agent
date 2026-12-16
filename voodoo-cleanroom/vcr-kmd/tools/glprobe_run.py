#!/usr/bin/env python3
"""glprobe_run.py - run glprobe.exe (tools/glprobe.c) on a box, or compare two runs.

    glprobe_run.py 192.168.1.124 render                       the default tests, windowed 640x480
    glprobe_run.py 192.168.1.124 render --env RETROGL_EMULATE=all --tests dot3_tex2,dot3_doom3
    glprobe_run.py 192.168.1.124 render --full --res 640x480 --bpp 32 --tests draw_far --dump \\
        --env RETROGL_TNL_COMPACT=0 --outdir evidence/glprobe/compact0
    glprobe_run.py 192.168.1.124 render --dll retrogl.dll --dll-file out/opengl32_retail.dll
                                          (the game-local route: glprobe loads the DLL by name
                                           and uses ITS wgl* - how Quake II/III reach our ICD)
    glprobe_run.py 192.168.1.124 render --full --res 640x480 --bpp 16 --skip-tests masks
                                          (the default run without masks: our ICD draws it in
                                           software at 16 bpp - run it alone, after)
    glprobe_run.py 192.168.1.124 render --env RETROGL_EMULATE=all --expect dot3_ambient_spread=fail
                                          (a known defect: exit 0 while it stays, 1 when it goes)
    glprobe_run.py 192.168.1.124 perf --tests perf_doom3 --frames 200 --env FX_GLIDE_SWAPINTERVAL=0
    glprobe_run.py 192.168.1.124 info
    glprobe_run.py 192.168.1.124 reap --pid 1234            (a glprobe STILL RUNNING after WM_CLOSE)
    glprobe_run.py --compare A/result.json B/result.json   (no box: frame by frame, pixel by pixel)

STAGED FILES. --dll-file and --stage PATH[:NAME] are uploaded beside glprobe.exe, and
every OTHER .dll in C:\\vcr\\glprobe is deleted first: Windows' loader searches the
program's directory before system32, for the system ICD's own imports too, so a
glide3x.dll left there by an earlier run would silently become this run's Glide. The
record lists what was staged (md5) and what was removed.

HOW IT RUNS. Uploads out/glprobe.exe (and the staged files) to C:\\vcr\\glprobe\\, writes a
batch there - `cd`, one `set "NAME=VALUE"` per --env (an empty VALUE removes the name
from the process environment: LAUNCH passes the AGENT's environment, which carries
whatever the 3dfx Control Panel left in HKCU\\Environment when the agent started),
glprobe.exe with --log/--result/--deadline, then the exit code into done.txt - LAUNCHes
it (a visible desktop process: a GL context needs one) and polls DIRLIST for done.txt;
then DOWNLOADs the result, the log and (--dump) every read-back frame. Never a file read
through EXEC. The RESULT, the runner's own record (host, arguments, environment asked
for, the md5 of the exe and of --dll-file) and the log land in --outdir (default
vcr-kmd/out/glprobe_runs/<stamp>_<host>_<mode>/; give an evidence/ path to keep it).

REFUSED before anything is uploaded: a game or another GL/Glide program running on the
box (GL_PROGRAMS - two programs on one board is not a measurement, and a fullscreen one
holds the CRT - and, the complete check where our display driver answers, `vcrctl info`
naming an exclusive_pid: whoever holds the board, whatever its name); arguments
glprobe.exe would refuse; an --env that is not NAME=VALUE with a plain value (a batch
file has to carry it); --tests / --hide-ext that are not plain names (they ride in the
batch line); a --res that is not one of the ICD's Glide resolutions (GLIDE_RES: a Glide
ICD opens the smallest Glide resolution the client fits, at the refresh the driver lists
for the CLIENT's size - for any other size, a mode the gate never checked) unless
--no-switch-expected; Diag\\SliAA armed, or Diag\\SliAALive set (multi-chip AA and
glprobe's read-back in every test is the cfg-3 freeze recipe); and a RISKY_ENV setting
- the AA LFB-read opt-in, FX_GLIDE_A0_READ_ABORT, an AA configuration, sample count or
path, a chip-count, clock or memory-timing override - in --env, or in a Glide registry
key (hwcGetenv reads the registry
when the environment lacks the name), without --allow-risky-env NAME. A Glide registry
key the agent cannot open ("Cannot open key: error N" - N is GetLastError garbage, 0 on
.124) is ABSENT; one it cannot READ (no answer, another error) refuses the run. The batch
pins RETRO_GLIDE_AA_LFB_READ to 0 (as glidelab.exe does) and removes every other
RISKY_ENV and REFRESH_ENV name the run does not set, so a value in the agent's own
environment never reaches glprobe; the Diag and Glide registry values and the
exclusive_pid are kept in the record.

THE MONITOR. glprobe paces every switch through vcr_pace.h on the box, including the
one a Glide ICD makes inside wglCreateContext: windowed, our ICD opens Glide FULLSCREEN
at the window's client size (640x480 by default) and the highest refresh the driver
lists there. So every run is gated like d3dprobe_run.py's --full (mode_sweep's
fullscreen_gate: `vcrctl info` / `vcrctl modes`, the monitor's EDID ranges at the highest
refresh listed) - windowed at the window size in any depth, --full at --res x --bpp AND
in any depth (the CDS's pick, then the ICD's: fxBestRefresh scans every depth) -
unless --test-bed (the loopback VM) or --no-switch-expected (an ICD that renders in a
window and switches nothing: say so, it is your claim). A refresh the ICD is TOLD to
open at is gated too (REFRESH_ENV: our Glide's FX_GLIDE_REFRESH from --env or a glide
registry key, else the ICD's FX_GLIDE_REFRESH_RATE / SSTV2_REFRESH_RATE /
MESA_FX_REFRESH snapped down to a Glide rate): WxH at that rate must be provably inside
the monitor as well, or the run is refused. --res must be one of the ICD's Glide
resolutions (GLIDE_RES) for the same reason.

THE MODE IT REALLY HAD. glprobe's RESULT says the display mode after the context was
made ("mode_during"), whether the context took the screen ("took_screen") and whether
its window ever had the foreground ("had_foreground"). The runner holds it against the
modes it gated (the timing: width, height, refresh): a gated mode is quiet; another mode
the host can prove inside the monitor's ranges is a NOTE; one it cannot, a screen taken
under --no-switch-expected, or a screen taken by a window that never had the foreground
(a deactivation - DirectDraw's unpaced revert - may have gone unseen) HALTS the run's
verdict like a lost focus (res["mode_check"]).

THE DEFAULT RUN stays on our ICD's hardware paths at 32 bpp: the two stencil2 rows that
send it into software (stencil2_ext_order, stencil2_ext_fallback - Mesa's swrast reading
and WRITING the depth/stencil buffer through Glide LFB locks, never taken on the 4-chip
board in a game) are GP_EXPLICIT: name each in a run of its own, last. `masks` goes to
software at --bpp 16 (FX_FALLBACK_COLORMASK) - run it alone there.

ENDING. glprobe stops itself at --deadline (the work budget) between tests and leaves
through its paced switches. If done.txt has not appeared when the budget (work + the
pace gate's worst case for every switch) is spent, the runner asks it to close - WM_CLOSE
through `taskkill /im glprobe.exe` WITHOUT /f, as v56k_bench.graceful_kill does - and
waits again. It NEVER force-kills a GL process on its own: a TerminateProcess skips the
ICD's and glide3x's DLL_PROCESS_DETACH, which on this stack has left a dead board
mapping for the next Glide process and a command FIFO on. A glprobe still running after
that is reported (STILL RUNNING, with its PID) and left: a new run refuses while it is up.
`glprobe_run.py HOST reap --pid N` (or --reap on the run itself) then kills it BY PID
through `vcrctl pace-kill` (paced, the revert stamped - mode_sweep.reap), the operator's
choice. pace-kill ends only the images vcr_pace.h lists - glprobe.exe since 2026-12-16:
a vcrctl.exe on the box built before that refuses it ("not a vcr-kmd tool"), and the
runner says so.

COMPARING. Every read-back frame has its CRC-32 in the RESULT ("frames"); with --dump the
bytes too (C:\\vcr\\glprobe\\dump -> <outdir>/dump/*.gpd). --compare A B pairs the tests
and their frames in order and says IDENTICAL or how they differ: the CRCs decide; where
both dumps are present the differing pixels are counted, with the largest channel
difference and the bounding box, and (with Pillow) a difference image is written beside
B. Exit 0 = every frame identical. That is how RETROGL_TNL_COMPACT=0 against 1, or
RETROGL_ZBIAS=0 against 1, is proven to draw the same picture on the card.

HOW IT ENDED. glprobe says its RESULT before wglDeleteContext (stage "before_release":
the step that can hang or crash the machine) and again, last, after it ("done"), and
exits with one of its own codes (GLPROBE_RC). done.txt's exit code is held against the
RESULT: a code that is not glprobe's (-1073741819 = 0xC0000005: a crash in the ICD's or
Glide's close, or in a DLL's detach), a RESULT left at stage before_release, or a code
the RESULT contradicts is an ENDED ABNORMALLY error - never a pass.

EXIT: 0 every test passed (skipped, not_drawn and info allowed - unless a test named
with --tests was skipped or not drawn: what was asked for did not run) or ended with the
status --expect TEST=STATUS names for it (a known defect: dot3_ambient_spread=fail); 1 a
failure, an approximation, an --expect not borne out (a known defect gone is news too),
a lost focus, a halt, a timeout, an abnormal end or no RESULT; 2 refused before
anything ran.
"""
import argparse
import asyncio
import hashlib
import json
import re
import struct
import sys
import time
import zlib
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
KMD = HERE.parent
sys.path.insert(0, str(KMD.parents[1]))
sys.path.insert(0, str(HERE))
from client.retro_protocol import RESP_ERROR, RetroConnection, RetroProtocolError  # noqa: E402
import mode_sweep as ms  # noqa: E402  (the monitor gate and the civil cleanup every lab shares)
import glidelab_run as gl  # noqa: E402  (where the Glides read their settings; the AA configurations)

DIR = r"C:\vcr\glprobe"
SECRET = "retro-agent-secret"
IMAGE = "glprobe.exe"
# Programs that hold a GL context, the Glide board or the screen: a run with any of
# them up is refused (lower case). The labs too - another session's d3dprobe or
# glidelab on the same board is not this run's.
GL_PROGRAMS = (
    "glprobe.exe", "doom3.exe", "doom3_v5.exe", "quake2.exe", "quake3.exe", "ioquake3.x86.exe",
    "glquake.exe", "winquake.exe", "hl.exe", "hlds.exe", "cstrike.exe", "serioussam.exe",
    "sam2.exe", "wolfsp.exe", "wolfmp.exe", "jk2sp.exe", "jk2mp.exe", "jasp.exe", "jamp.exe",
    "sof2.exe", "sof2mp.exe", "unrealtournament.exe", "unreal.exe", "ut2004.exe", "ut2003.exe",
    "deusex.exe", "halo.exe", "mohaa.exe", "rtcw.exe", "q3dm.exe", "glidelab.exe", "d3dprobe.exe",
    "ddlab.exe", "glide2probe.exe", "gdilab.exe", "3dmark2000.exe", "3dmark2001.exe",
    "3dmark2001se.exe", "3dmark99.exe", "giants.exe", "heretic2.exe", "kingpin.exe", "sin.exe",
    "sof.exe", "hexen2.exe", "glh2.exe", "fakk2.exe", "mdk2.exe", "homeworld.exe", "tribes2.exe",
    "stvoy.exe", "stvoyhm.exe", "codsp.exe", "codmp.exe", "coduo.exe", "alice.exe", "daikatana.exe",
    "descent 3.exe", "descent3.exe", "rune.exe", "d3dlab.exe", "3dfxctl.exe")
# The ICD's Glide resolutions (fork fxapi.c fxResolutions), inside --res's 256x256 to
# 2048x1536. A Glide ICD opens the SMALLEST of the board's that the client area fits
# (fxBestResolution) at the highest refresh the driver lists for the CLIENT's size
# (fxBestRefresh; 60 Hz when it lists none) - so a client that is not one of them opens a
# bigger mode at another size's rate: not the mode the gate checked.
GLIDE_RES = frozenset({
    (400, 256), (512, 256), (512, 384), (400, 300), (640, 350), (640, 400), (640, 480),
    (856, 480), (800, 600), (960, 720), (1024, 768), (1152, 864), (1280, 960), (1280, 1024),
    (1600, 1024), (1600, 1200), (1792, 1344), (1856, 1392), (1920, 1440), (2048, 1536)})
# Settings a run may not carry without --allow-risky-env NAME, and why. The Glide reads
# them through hwcGetenv: the process environment, else the glide registry keys (HKCU,
# then HKLM; fork minihwc.c) - so the registry is checked as well (registry_refusal).
RISKY_ENV = {
    "RETRO_GLIDE_AA_LFB_READ": "lets an LFB read through in a multi-chip AA mode (SLIAA-GUARD's "
                               "opt-in): the read that froze .124 in cfg 3 - and glprobe reads the "
                               "LFB back in every test",
    "FX_GLIDE_A0_READ_ABORT": "toggles the chips' SLI read enable in PCI config space on every LFB lock",
    "SSTH3_SLI_AA_CONFIGURATION": "an anti-aliasing configuration (1, 3, 4, 6, 7 or 8 - cfg 1 froze "
                                  ".124 on two kernels); 0, 2 and 5 are not AA",
    "FX_GLIDE_AA_SAMPLE": "forces an anti-aliasing sample count",
    "FX_GLIDE_FORCE_OLD_AA": "forces 3dfx's old anti-aliasing path (gpci.c forceOldAA)",
    "FX_GLIDE_NUM_CHIPS": "overrides the chip count the board is driven with (an SLI configuration "
                          "the SLI/AA guards never saw)",
    "H3_MEM_CLOCK": "overrides the memory clock",
    "SSTH3_MEMCLOCK": "overrides the memory clock",
    "SSTH3_GRXCLOCK": "overrides the graphics clock",
    # the memory timing and type the init code programs (cinit/h3cinit.c)
    "SSTH3_DRAMINIT0": "overrides the memory timing (dramInit0)",
    "SSTH3_DRAMINIT1": "overrides the memory timing (dramInit1)",
    "SSTH3_SDRAM": "overrides the memory type",
    "SSTH3_SGRAM_MODE": "overrides the SGRAM mode register",
    "SSTH3_SGRAMMODE": "overrides the SGRAM mode register",
    "SSTH3_SGRAM_222": "overrides the SGRAM timing",
    "SSTH3_SGRAM_COLOR": "overrides the SGRAM colour register",
    "SSTH3_SGRAM_MASK": "overrides the SGRAM mask register",
}
# the values of those that are NOT risky: the configurations without AA, no sample count
SAFE_ENV_VALUES = {"SSTH3_SLI_AA_CONFIGURATION": frozenset(str(c) for c in gl.SAFE_CFGS),
                   "FX_GLIDE_AA_SAMPLE": frozenset({"0", "1"}),
                   "FX_GLIDE_FORCE_OLD_AA": frozenset({"0"}),
                   "RETRO_GLIDE_AA_LFB_READ": frozenset({"0"})}
# The batch PINS this one to 0 unless the run allows it (glidelab.exe does the same):
# our Glide reads it with plain getenv and opts in only on "1" (fork glfb.c
# _grAaLfbReadOptIn) - the 0 shows in glprobe's RESULT env block as the evidence.
AA_LFB_READ = "RETRO_GLIDE_AA_LFB_READ"
# Refresh overrides - a rate the monitor gate must check, not the highest the driver
# lists at the client's size. FX_GLIDE_REFRESH is our Glide's (fork minihwc.c
# hwcInitVideo: `if (GETENV("FX_GLIDE_REFRESH")) refresh = atoi(..)` - whatever the ICD
# asked, read through hwcGetenv: the environment, else the glide registry keys; .124's
# HKLM 3dfxvs glide key held 75 until 2026-09-29, and the 3dfx Control Panel's
# "Fullscreen refresh rate" row writes it). The other three are the ICD's (fork fxapi.c
# fxBestRefresh, plain getenv, in this order; snapped DOWN to a Glide rate). Each one
# given (or found in the registry) is FOLDED INTO THE GATE: WxH at that rate must be
# provably inside the monitor too; the batch removes the ones the run does not give.
REFRESH_ENV = ("FX_GLIDE_REFRESH", "FX_GLIDE_REFRESH_RATE", "SSTV2_REFRESH_RATE", "MESA_FX_REFRESH")
GLIDE_REFRESH = "FX_GLIDE_REFRESH"
# fxapi.c fxSnapRefresh: the Glide timings an ICD rate is snapped DOWN to (60 below)
GLIDE_RATES = (120, 100, 90, 85, 80, 75, 72, 70, 60)
# glprobe.exe's exit codes (glprobe.c main) and what each says
GLPROBE_RC = {0: "every test passed", 1: "a test failed or approximated", 2: "refused",
              3: "could not start (no ICD, no window, no pixel format, no context, a lost context)",
              4: "a teardown switch was refused (the mode left for the exit hold)",
              5: "the window lost the foreground while a mode was held",
              6: "stopped by WM_CLOSE or the deadline"}
# the statuses a test can end with (glprobe.c end_test, not_run): --expect names one
STATUSES = ("pass", "fail", "approx", "skip", "not_drawn", "info", "ran")
# vcr-kmd's switches: SliAA arms multi-chip AA (refused while 0), SliAALive says the last AA
# session never ended (a freeze record)
DIAG = r"SYSTEM\CurrentControlSet\Services\vcrmp\Diag"
# a plain list of names: test names, extension names (they ride in the batch line)
NAMES = re.compile(r"^[A-Za-z0-9_]+(,[A-Za-z0-9_]+)*$")
# env names a batch can carry: a plain identifier; values: no quote, %, ! or newline
ENV_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
ENV_BAD = set('"%!\r\n')
POLL_S = 3
# a glprobe asked to close: the test it is in, then its paced exit (2 switches)
CLOSE_GRACE_S = 60


# ---- the agent ---------------------------------------------------------------------------
async def call(a, cmd, payload=None, timeout=60):
    """(status, bytes) of one command on a fresh connection."""
    c = RetroConnection(a.host, a.port)
    await c.connect(SECRET, timeout=20)
    try:
        if payload is not None:
            return await c.send_command(cmd, binary_payload=payload, timeout=timeout)
        return await c.send_command(cmd, timeout=timeout)
    finally:
        await c.close()


async def call_st(a, cmd, timeout=60):
    """(status, text) - mode_sweep's call shape"""
    st, d = await call(a, cmd, timeout=timeout)
    return st, d.decode("latin1", "replace")


async def download(a, path, timeout=120):
    """the file's bytes, or None (absent, or the agent refused)"""
    try:
        st, d = await call(a, f"DOWNLOAD {path}", timeout=timeout)
    except Exception:
        return None
    return d if st == 0x01 else None


async def dirlist(a, path):
    """{lower name: entry} of a directory, or None when it was not read"""
    try:
        st, d = await call(a, f"DIRLIST {path}", timeout=60)
        j = json.loads(d.decode("latin1", "replace"))
    except Exception:
        return None
    if not isinstance(j, list):
        return None
    return {str(e.get("name", "")).lower(): e for e in j if isinstance(e, dict)}


# ---- the arguments -------------------------------------------------------------------------
def parse_env(items):
    """[(name, value)] from NAME=VALUE strings, or raise ValueError naming the bad one"""
    out = []
    for it in items or []:
        if "=" not in it:
            raise ValueError(f"--env {it!r}: NAME=VALUE (an empty VALUE removes NAME)")
        k, v = it.split("=", 1)
        if not ENV_NAME.match(k):
            raise ValueError(f"--env {it!r}: {k!r} is not a plain variable name")
        if set(v) & ENV_BAD:
            raise ValueError(f"--env {it!r}: a value with \" % ! or a newline cannot ride in a batch file")
        out.append((k, v))
    return out


def risky(name, value):
    """why NAME=VALUE may not ride in a run without --allow-risky-env NAME, or None. An
    empty value removes NAME (never risky); the AA settings are risky only with AA on."""
    why = RISKY_ENV.get(str(name).upper())
    v = str(value).strip()
    if why is None or v == "" or v in SAFE_ENV_VALUES.get(str(name).upper(), ()):
        return None
    return why


def allowed(a):
    """the RISKY_ENV names --allow-risky-env lets through (upper case)"""
    return {n.upper() for n in getattr(a, "allow_risky_env", None) or []}


def arg_refusal(a):
    """None, or why the run may not start - before anything connects"""
    if not re.fullmatch(r"\d{3,4}x\d{3,4}", a.res.lower()):
        return f"--res {a.res}: WxH"
    w, h = (int(v) for v in a.res.lower().split("x"))
    if not (256 <= w <= 2048 and 256 <= h <= 1536):
        return f"--res {a.res}: 256x256 to 2048x1536"
    if a.mode != "list" and not (a.no_switch_expected and not a.full) and (w, h) not in GLIDE_RES:
        return (f"--res {a.res}: not a Glide resolution - a Glide ICD would open the smallest "
                "Glide resolution the client fits, at the refresh listed for the client's own size "
                "(60 Hz when none is): a mode the gate never checked. One of "
                + ", ".join(f"{x}x{y}" for x, y in sorted(GLIDE_RES))
                + " (or --no-switch-expected for an ICD that renders in a window)")
    if a.tests and not NAMES.match(a.tests):
        return f"--tests {a.tests!r}: test names separated by commas (it rides in a batch line)"
    if getattr(a, "skip_tests", None):
        if a.tests:
            return "--skip-tests with --tests: name the tests, or skip some of the default run - not both"
        if not NAMES.match(a.skip_tests):
            return f"--skip-tests {a.skip_tests!r}: test names separated by commas"
        try:
            default_minus(a)
        except ValueError as e:
            return str(e)
    if len(",".join(test_list(a))) > TESTS_MAX:
        return (f"--tests: {len(','.join(test_list(a)))} characters - glprobe.c reads at most "
                f"{TESTS_MAX} (list_buf), the rest would be cut off mid-name")
    if a.hide_ext and not NAMES.match(a.hide_ext):
        return f"--hide-ext {a.hide_ext!r}: all, or extension names separated by commas"
    if a.bpp not in (16, 32):
        return f"--bpp {a.bpp}: 16 or 32"
    if a.pfd and not re.fullmatch(r"\d{1,2},\d{1,2},\d{1,2},\d{1,2}", a.pfd):
        return f"--pfd {a.pfd}: C,D,A,S"
    if a.dll_file and not a.dll:
        return "--dll-file without --dll: name the DLL glprobe is to load"
    if a.dll and not re.fullmatch(r"[A-Za-z0-9_.-]+\.dll", a.dll):
        return f"--dll {a.dll}: a plain DLL file name (it is loaded from {DIR} or the search path)"
    if a.dll_file and not Path(a.dll_file).is_file():
        return f"--dll-file {a.dll_file}: no such file"
    try:
        staged = stage_list(a)
    except ValueError as e:
        return str(e)
    names = [n.lower() for _, n in staged]
    if len(names) != len(set(names)):
        return f"two staged files are both called {sorted(n for n in names if names.count(n) > 1)[0]}"
    try:
        env = parse_env(a.env)
    except ValueError as e:
        return str(e)
    for n in getattr(a, "allow_risky_env", None) or []:
        if n.upper() not in RISKY_ENV:
            return f"--allow-risky-env {n}: not one of {', '.join(sorted(RISKY_ENV))}"
    for k, v in env:
        why = risky(k, v)
        if why and k.upper() not in allowed(a):
            return f"--env {k}={v}: {why} - refused without --allow-risky-env {k}"
        if k.upper() in REFRESH_ENV and v != "" and not re.fullmatch(r"[1-9]\d{1,2}", v):
            return (f"--env {k}={v}: a refresh in Hz, 10 to 999 (or empty to remove it) - the gate "
                    "checks the mode it opens")
    try:
        parse_expect(getattr(a, "expect", None))
    except ValueError as e:
        return str(e)
    if a.mode != "perf" and (a.fill is not None or a.tris is not None):
        return "--fill / --tris are perf options"
    if a.pace is not None and not 0 <= a.pace <= ms.PACE_MAX_S * 1000:
        return (f"--pace {a.pace}: decimal milliseconds, 0 to {ms.PACE_MAX_S * 1000:g} "
                "(VCR_PACE_MAX_MS)")
    if a.test_bed and not ms.is_loopback(a.host):
        return f"--test-bed is for the VM test bed behind a loopback port; {a.host} is a real box"
    if not Path(a.exe).is_file():
        return f"{a.exe}: no glprobe.exe (make -C voodoo-cleanroom/vcr-kmd glprobe)"
    return None


def table_rows(path=None):
    """[(name, area, flags)] of glprobe.h's GLPROBE_TESTS, in the table's (the default
    run's) order"""
    src = Path(path or HERE / "glprobe.h").read_text()
    return [(n, ar, f.strip()) for n, ar, f in re.findall(r"X\((\w+),\s*(\w+),\s*([A-Z_| ]+),\s*\"", src)]


# glprobe.c main copies --tests into `char list_buf[1024]`
TESTS_MAX = 1023


def test_list(a):
    """the tests glprobe is told to run: --tests as given, or --skip-tests' default run
    minus the names; [] = glprobe's own default run"""
    if a.tests:
        return [a.tests]
    if getattr(a, "skip_tests", None):
        return default_minus(a)
    return []


def default_minus(a):
    """--skip-tests: the default run of the mode (glprobe.h's GP_DEFAULT rows for render,
    GP_PERF for perf, in the table's order) without the tests named - passed to glprobe as
    its --tests, but NOT "named" (a test of the default run that skips is not an error,
    as in the default run). ValueError for a name that is not in that run"""
    want = "GP_PERF" if a.mode == "perf" else "GP_DEFAULT"
    run = [n for n, _, f in table_rows() if want in f]
    skip = [n.strip() for n in a.skip_tests.split(",") if n.strip()]
    for n in skip:
        if n not in run:
            raise ValueError(f"--skip-tests {n}: not in the default {a.mode} run (glprobe.h)")
    return [n for n in run if n not in skip]


def stage_list(a):
    """[(local path, name on the box)] of --dll-file and every --stage PATH[:NAME]"""
    out = []
    if a.dll_file:
        out.append((Path(a.dll_file), a.dll))
    for item in a.stage or []:
        path, name = item, ""
        if ":" in item:                 # a host path (POSIX) and the name on the box
            head, _, tail = item.rpartition(":")
            if tail and "/" not in tail:
                path, name = head, tail
        name = name or Path(path).name
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
            raise ValueError(f"--stage {item}: {name!r} is not a plain file name")
        if not Path(path).is_file():
            raise ValueError(f"--stage {item}: no such file {path}")
        if name.lower() == IMAGE:
            raise ValueError(f"--stage {item}: {IMAGE} is the runner's own")
        out.append((Path(path), name))
    return out


def switches(a):
    """the paced switches a run makes: the context's create and delete (a Glide ICD's
    fullscreen open and close), and with --full the CDS in and out - plus the exit hold"""
    return (4 if a.full else 2) + 1


def pace_s(a):
    return None if a.pace is None else max(a.pace / 1000.0, ms.PACE_FLOOR_S)


def budget_s(a):
    """the whole wait for done.txt: the work, and the pace gate's worst case per switch"""
    return int(switches(a) * ms.switch_s(pace_s(a) or ms.PACE_FLOOR_S) + a.timeout)


def lab_args(a, log, result, dump):
    """glprobe.exe's command line"""
    args = [a.mode, "--res", a.res, "--bpp", str(a.bpp), "--log", log, "--result", result,
            "--deadline", str(a.timeout)]
    if a.full:
        args.append("--full")
    if a.pfd:
        args += ["--pfd", a.pfd]
    if test_list(a):
        args += ["--tests", ",".join(test_list(a))]
    if a.dll:
        args += ["--dll", a.dll]
    if a.hide_ext:
        args += ["--hide-ext", a.hide_ext]
    if a.frames is not None:
        args += ["--frames", str(a.frames)]
    if a.fill is not None:
        args += ["--fill", str(a.fill)]
    if a.tris is not None:
        args += ["--tris", str(a.tris)]
    if dump:
        args += ["--dump", dump]
    p = pace_s(a)
    if p is not None:
        args += ["--pace", str(int(round(p * 1000)))]
    return args


def launch_batch(a, args, done):
    """the batch the agent LAUNCHes: its environment, glprobe, the exit code last. LAUNCH
    passes the AGENT's environment (HKCU\\Environment when it started), and nothing left
    there may reach a program that reads the LFB back in every test, or open a mode the
    gate never checked: RETRO_GLIDE_AA_LFB_READ is PINNED to 0 (as glidelab.exe pins it)
    and every other RISKY_ENV and REFRESH_ENV name the run does not set itself is
    REMOVED, first"""
    lines = ["@echo off", f"cd /d {DIR}"]
    env = parse_env(a.env)
    given = {k.upper() for k, _ in env}
    for name in sorted(set(RISKY_ENV) | set(REFRESH_ENV)):
        if name not in given:
            lines.append(f'set "{name}=0"' if name == AA_LFB_READ else f'set "{name}="')
    for k, v in env:
        lines.append(f'set "{k}={v}"')
    lines.append(" ".join([IMAGE] + [f'"{x}"' if " " in x else x for x in args]))
    lines.append(f'>"{done}" echo rc=%ERRORLEVEL%')
    return ("\r\n".join(lines) + "\r\n").encode("ascii")


# ---- the verdict ---------------------------------------------------------------------------
def summarize(res):
    """one line a test, failures first"""
    out = []
    for t in res.get("tests", []) or []:
        st = t.get("status")
        why = t.get("first_bad") or t.get("skipped") or t.get("not_drawn") or ""
        extra = ""
        if t.get("approx_tol") is not None:
            extra = f" (max err {t.get('max_err')}, mean {t.get('mean_err')}, exact_ok {t.get('exact_ok')})"
        out.append((0 if st in ("fail", "approx") else 1, f"  {st:9s} {t.get('name')}{extra}"
                    + (f" - {why}" if why and st not in ("pass", "ran") else "")))
    return [s for _, s in sorted(out, key=lambda x: x[0])]


def parse_expect(items):
    """{test: status} from --expect TEST=STATUS strings, or raise ValueError naming the bad one"""
    out = {}
    for it in items or []:
        name, sep, st = str(it).partition("=")
        if not sep or not re.fullmatch(r"[A-Za-z0-9_]+", name) or st not in STATUSES:
            raise ValueError(f"--expect {it!r}: TEST=STATUS, STATUS one of {', '.join(STATUSES)}")
        if name in out and out[name] != st:
            raise ValueError(f"--expect {name}: two statuses ({out[name]}, {st})")
        out[name] = st
    return out


def named_not_run(a, res):
    """a test named with --tests that was skipped or not drawn - and not --expect'ed so:
    what was asked for did not run"""
    if not a.tests:
        return []
    named = {n.strip() for n in a.tests.split(",") if n.strip()}
    exp = parse_expect(getattr(a, "expect", None))
    return [t.get("name") for t in res.get("tests", []) or []
            if t.get("name") in named and t.get("status") in ("skip", "not_drawn")
            and exp.get(t.get("name")) != t.get("status")]


def expectations(a, res):
    """(met, unmet): --expect's TEST=STATUS held against the RESULT. unmet lists the
    expectations the run did not bear out - a known defect that is gone is news too (the
    prediction was wrong: record it), and so is an expected test the run never reached"""
    exp = parse_expect(getattr(a, "expect", None))
    got = {t.get("name"): t.get("status") for t in res.get("tests", []) or [] if isinstance(t, dict)}
    met, unmet = [], []
    for name, st in sorted(exp.items()):
        if got.get(name) == st:
            met.append(f"{name}={st}")
        else:
            unmet.append(f"{name}: expected {st}, got {got.get(name) or 'not run'}")
    return met, unmet


def rc_of(exit_txt):
    """the exit code done.txt records (`rc=N`; cmd's %ERRORLEVEL% is signed: a crash with
    0xC0000005 reads -1073741819), or None"""
    m = re.search(r"rc=(-?\d+)", exit_txt or "")
    return int(m.group(1)) if m else None


def rc_name(rc):
    return f"{rc} (0x{rc & 0xffffffff:08X})" if rc < 0 or rc > 255 else str(rc)


def end_problem(a, res, exit_txt):
    """None, or why done.txt's exit code and the RESULT do not tell the story of a run that
    ended the way glprobe ends one. glprobe says its RESULT BEFORE wglDeleteContext (stage
    "before_release": the step that can hang or crash the machine) and again, last, after it
    ("done"); its exit code is one of GLPROBE_RC and agrees with what the RESULT says. A
    crash inside the release - in the ICD's or Glide's close, or in a DLL's detach at exit -
    leaves a RESULT full of passes and an exit code like -1073741819 (0xC0000005): until
    2026-12-16 the runner judged the RESULT alone and called that a pass."""
    if exit_txt is None:
        return None                     # no done.txt: the wait's own error says why
    rc = rc_of(exit_txt)
    if rc is None:
        return f"done.txt holds no exit code ({exit_txt[:60]!r})"
    stage = res.get("stage")
    if rc not in GLPROBE_RC:
        return (f"glprobe ended abnormally - exit code {rc_name(rc)}, not one of its own"
                + (f"; its RESULT was said at stage {stage!r}" if stage else "")
                + (" - a crash in the context's release (the ICD's or Glide's close)"
                   if stage == "before_release" else
                   " - a crash after its last RESULT (a DLL's detach at exit?)" if stage == "done" else ""))
    if a.mode == "list":
        return None if rc == 0 else f"glprobe list exited {rc}: {GLPROBE_RC[rc]}"
    if stage == "before_release":
        return (f"glprobe exited {rc} ({GLPROBE_RC[rc]}) with its RESULT still at stage before_release "
                "- it ended inside the context's release, never said the last RESULT")
    if stage is None and "tests" in res:
        return f"glprobe exited {rc} and its RESULT has tests but no stage"
    if rc in (0, 1):
        if stage != "done":
            return f"glprobe exited {rc} without the last RESULT (stage {stage!r})"
        flagged = bool(res.get("focus_lost") or res.get("closed") or res.get("deadline"))
        failed = bool(res.get("fail") or res.get("approx"))
        if flagged or failed != (rc == 1):
            return (f"glprobe exited {rc} ({GLPROBE_RC[rc]}) but its RESULT says fail {res.get('fail')}, "
                    f"approx {res.get('approx')}, focus_lost {res.get('focus_lost')}, closed "
                    f"{res.get('closed')}, deadline {res.get('deadline')}")
    elif rc == 4:
        if stage != "teardown_refused" and not res.get("teardown_error"):
            return f"glprobe exited 4 ({GLPROBE_RC[4]}) but its RESULT names no refused teardown"
    elif rc == 5:
        if not res.get("focus_lost"):
            return f"glprobe exited 5 ({GLPROBE_RC[5]}) but its RESULT says focus_lost {res.get('focus_lost')}"
    elif rc == 6:
        if not (res.get("closed") or res.get("deadline")):
            return f"glprobe exited 6 ({GLPROBE_RC[6]}) but its RESULT says neither closed nor deadline"
    elif not res.get("error"):                  # 2, 3: fail_early always says why
        return f"glprobe exited {rc} ({GLPROBE_RC[rc]}) but its RESULT carries no error"
    return None


def exit_code(a, res):
    """0 = every test as expected: passed (skipped, not_drawn and info allowed, unless a test
    named with --tests did not run), or with the status --expect names for it; 1 otherwise -
    and for any error, a lost focus or a halt"""
    if not isinstance(res, dict) or res.get("error") or res.get("focus_lost") or res.get("halt"):
        return 1
    exp = parse_expect(getattr(a, "expect", None))
    if exp:
        _, unmet = expectations(a, res)
        if unmet:
            return 1
        for t in res.get("tests", []) or []:
            if isinstance(t, dict) and t.get("name") not in exp and t.get("status") in ("fail", "approx"):
                return 1
        if res.get("fail") is None and res.get("tests") is None:
            return 1
    elif res.get("fail") or res.get("approx"):
        return 1
    return 1 if named_not_run(a, res) else 0


# ---- what is armed on the box: registry, the board's owner ------------------------------------
class AgentBox:
    """the box object glidelab_run / v56k_bench helpers take: .text(cmd) is the answer,
    or RetroProtocolError for an error answer (through this module's call)"""

    def __init__(self, a):
        self.a = a

    async def text(self, cmd, timeout=60):
        st, d = await call(self.a, cmd, timeout=timeout)
        out = d.decode("latin1", "replace")
        if st == RESP_ERROR:
            raise RetroProtocolError(out.strip())
        return out


async def reg_values(a, root, key):
    """({name: data} | None when the key does not exist, None | why it could not be read).
    The agent answers a key it cannot open with "Cannot open key: error N", N being
    GetLastError() after RegOpenKeyExA - which RegOpenKeyExA does not set (it RETURNS its
    error): .124 answers an absent glide key "error 0" (evidence-refresh/secondary-
    shooters/boxes/124__REGREAD_HKCU_..._3dfxvs_Device0_glide.txt). So that answer, any N,
    is the absent key - glidelab_run.read_aa_value's rule. Anything else - no answer, a
    dropped connection, another error, an unparsable answer - is UNKNOWN, never "nothing
    armed"."""
    try:
        st, d = await call(a, f'REGREAD {root} "{key}"', timeout=30)
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"
    txt = d.decode("latin1", "replace")
    if st == RESP_ERROR:
        if txt.strip().startswith("Cannot open key"):
            return None, None
        return None, txt.strip()[:120] or "an error answer"
    try:
        j = json.loads(txt)
        vals = j.get("values")
        if not isinstance(vals, list):
            raise ValueError("no values list")
    except (ValueError, AttributeError) as e:
        return None, f"unreadable REGREAD answer ({e}): {txt[:80]!r}"
    return {str(v.get("name")): v.get("data") for v in vals if isinstance(v, dict)}, None


DISPLAY_CLASS = r"SYSTEM\CurrentControlSet\Control\Class\{4D36E968-E325-11CE-BFC1-08002BE10318}"


async def glide_keys(a):
    """([(root, key)], why | None): every place a Glide on the box reads its settings - the
    display-class key of the adapter driving the desktop (HWPROFILE's; AmigaMerlin's Glide
    reads it, v56k_bench.apply_aa_config writes it), and our fork's own service keys, HKCU
    before HKLM (minihwc.c getRegPath / hwcGetenv). Without HWPROFILE, EVERY display-class
    instance's key (which one drives the desktop is then unknown); without that list too,
    why - never a guessed 0000"""
    keys = []
    try:
        inst, _ = await gl.vb.find_display_instance(AgentBox(a))
        keys.append(("HKLM", gl.vb.GLIDE_KEY_TMPL.format(inst=inst)))
    except Exception as e:
        insts = []
        try:
            st, d = await call(a, f'REGREAD HKLM "{DISPLAY_CLASS}"', timeout=30)
            if st != RESP_ERROR:
                insts = [s for s in json.loads(d.decode("latin1", "replace")).get("subkeys") or []
                         if re.fullmatch(r"\d{4}", str(s))]
        except Exception:
            insts = []
        if not insts:
            return keys, (f"HWPROFILE did not say which display-class instance drives the desktop "
                          f"({type(e).__name__}: {e}) and the class key lists none - cannot tell "
                          "which Glide registry key is live")
        keys += [("HKLM", gl.vb.GLIDE_KEY_TMPL.format(inst=i)) for i in insts]
    for k in gl.GLIDE_SERVICE_KEYS:
        keys += [("HKCU", k), ("HKLM", k)]
    return keys, None


async def armed_on_box(a):
    """(record, refusal | None, {registry refresh overrides}): Diag (SliAA, SliAALive) and
    every Glide registry key, all their values kept; refused while multi-chip AA is armed,
    while the last AA session never ended, or while a Glide key holds a RISKY_ENV setting
    this run neither shadows (--env NAME=a value: hwcGetenv reads the environment first)
    nor allows (--allow-risky-env). The FX_GLIDE_REFRESH values found (unless --env
    FX_GLIDE_REFRESH shadows them) are returned for the gate to fold in"""
    rec, refresh = {}, set()
    diag, why = await reg_values(a, "HKLM", DIAG)
    rec["Diag"] = diag if diag is not None else ("unreadable: " + why if why else "absent")
    if why:
        return rec, (f"REGREAD HKLM\\{DIAG}: {why} - cannot tell whether multi-chip AA is armed"), refresh
    if diag:
        for name, what in (("SliAA", "multi-chip AA is ARMED"),
                           ("SliAALive", "the last AA session never ended (a freeze record - read "
                                         "vcrphases.py --prev first)")):
            v = str(diag.get(name, "0")).strip()
            if v not in ("0", "", "0x0"):
                return rec, (f"Diag\\{name} = {v}: {what}. glprobe reads the LFB back in every "
                             "test, and an LFB read in a multi-chip AA mode froze .124 (cfg 3) - "
                             f"set Diag\\{name} to 0 (and read it back) first"), refresh
    env = parse_env(a.env)
    given = {k.upper() for k, _ in env}
    shadow = {k.upper() for k, v in env if v != ""}
    keys, why = await glide_keys(a)
    if why:
        return rec, why, refresh
    for root, key in keys:
        vals, why = await reg_values(a, root, key)
        where = f"{root}\\{key}"
        rec[where] = vals if vals is not None else ("unreadable: " + why if why else "absent")
        if why:
            return rec, f"REGREAD {where}: {why} - cannot tell what the Glide there would read", refresh
        for name, data in (vals or {}).items():
            w = risky(name, data)
            if w and name.upper() not in shadow and name.upper() not in allowed(a):
                return rec, (f"{where} holds {name}={data}: {w} - the Glide reads it when the "
                             f"environment lacks it. Refused without --allow-risky-env {name} "
                             f"(or --env {name}=<a safe value>)"), refresh
            if name.upper() == GLIDE_REFRESH and GLIDE_REFRESH not in given:
                hz = hz_value(data)
                if hz is None:
                    return rec, (f"{where} holds {name}={data!r}: our Glide opens at atoi() of it - a "
                                 "refresh nobody can gate. Fix or delete the value (or give --env "
                                 f"{name}=<Hz>)"), refresh
                refresh.add(hz)
    return rec, None, refresh


def hz_value(v):
    """a refresh setting's Hz (what atoi makes of it), or None when it is not a plain rate"""
    s = str(v).strip()
    return int(s) if re.fullmatch(r"\d{1,3}", s) and int(s) > 0 else None


def snap_rate(hz):
    """fxapi.c fxSnapRefresh: the highest Glide timing at or below hz, 60 below them all"""
    return next((r for r in GLIDE_RATES if r <= hz), 60)


def fixed_refreshes(a, registry_hz=()):
    """{Hz: why}: the rates the Glide ICD will ASK for whatever the driver lists - our Glide's
    FX_GLIDE_REFRESH (--env, else every value the glide registry keys hold), which overrides
    the ICD; else the ICD's own override (FX_GLIDE_REFRESH_RATE, SSTV2_REFRESH_RATE,
    MESA_FX_REFRESH: the first set, snapped down to a Glide rate). Empty = neither: the ICD
    asks for the highest rate the driver lists at the client's size (the gate's own pick)"""
    env = {k.upper(): v for k, v in parse_env(a.env)}
    if env.get(GLIDE_REFRESH, "") != "":
        return {int(env[GLIDE_REFRESH]): f"--env {GLIDE_REFRESH}"}
    if registry_hz:
        return {hz: f"{GLIDE_REFRESH} in a glide registry key" for hz in sorted(registry_hz)}
    for name in REFRESH_ENV[1:]:
        if env.get(name, "") != "":
            return {snap_rate(int(env[name])): f"--env {name}={env[name]} (snapped to a Glide rate)"}
    return {}


def gate_specs(a, w, h):
    """the (w, h, bpp, any_depth) specs fullscreen_gate checks at the highest refresh the
    driver lists: windowed, the client size in any depth (the Glide ICD's pick - fxBestRefresh
    scans every depth); --full, the CDS at --bpp (XP's pick) AND the ICD's pick in any depth"""
    if a.full:
        return [(w, h, a.bpp, False), (w, h, a.bpp, True)]
    return [(w, h, a.bpp, True)]


def mode_key(m):
    """(w, h, hz) of a WxHxBPP@HZ mode string, or None - the timing a monitor sees does not
    depend on the depth"""
    mm = re.fullmatch(r"(\d+)x(\d+)x(\d+)@(\d+)", str(m or ""))
    return (int(mm.group(1)), int(mm.group(2)), int(mm.group(4))) if mm else None


def mode_check(a, res, gated, rng, calc):
    """(halt | None, {"gated", "during", "verdict"}): the mode glprobe saw after its context
    was made (mode_during) against the modes the gate checked (a list, or None when nothing
    was gated). A screen taken under --no-switch-expected, or another mode the host cannot
    prove inside the monitor's ranges, halts: a mode nobody checked was on the tube; so does
    a screen taken by a window that never had the foreground (had_foreground false: a
    deactivation - DirectDraw's unpaced revert - may never have been seen)"""
    md = res.get("mode_during") if isinstance(res, dict) else None
    if not isinstance(md, dict):
        return None, {"verdict": "unknown (no mode_during in the RESULT)"}
    try:
        during = f"{int(md['w'])}x{int(md['h'])}x{int(md['bpp'])}@{int(md['hz'])}"
    except (KeyError, TypeError, ValueError):
        return None, {"verdict": f"unknown (mode_during {md})"}
    rep = {"gated": gated, "during": during, "took_screen": bool(res.get("took_screen")),
           "had_foreground": res.get("had_foreground")}
    if not res.get("took_screen"):
        rep["verdict"] = "the desktop: no switch"
        return None, rep
    if a.no_switch_expected and not a.full:
        rep["verdict"] = "HALT"
        return (f"--no-switch-expected, but the context took the screen: {during} - a mode nobody "
                "gated"), rep
    if res.get("had_foreground") is False:
        rep["verdict"] = "HALT"
        return (f"the context took the screen ({during}) in a window that NEVER had the foreground - "
                "a deactivation, DirectDraw's unpaced revert, may have gone unseen"), rep
    if gated is None:
        rep["verdict"] = "not gated (test bed)"
        return None, rep
    if mode_key(during) in {mode_key(g) for g in gated}:
        rep["verdict"] = "a gated mode"
        return None, rep
    if int(md["hz"]) in (0, 1):
        # XP's "hardware default" answer, not a refresh (mode_sweep.lab_halt's rule)
        rep["verdict"] = "refresh unknown (0/1: the driver's default)"
        return None, rep
    bad = ms.out_of_range([during], rng, calc) if rng and calc else {during: "no monitor ranges"}
    if bad:
        rep["verdict"] = "HALT"
        return (f"the context opened {during}, the gate checked {', '.join(gated)}: {bad[during]} - "
                "a mode the gate never proved inside the monitor"), rep
    rep["verdict"] = f"another mode, inside the monitor's ranges ({ms.rates(calc, during).strip()})"
    return None, rep


def pace_kill_hint(rep):
    """a word for the operator when the box's vcrctl.exe refused glprobe.exe"""
    if any("not a vcr-kmd tool" in str(e) for e in (rep or {}).get("kill_errors", [])):
        return ("the box's vcrctl.exe predates glprobe.exe in vcr_pace.h's pace-kill list "
                "(2026-12-16): deploy a vcrctl.exe built from this tree first")
    return None


# ---- the run on a box ------------------------------------------------------------------------
async def run_box(a):
    box = lambda cmd, t: call_st(a, cmd, t)  # noqa: E731
    why = arg_refusal(a)
    if why:
        return refused(a, why)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    outdir = Path(a.outdir) if a.outdir else KMD / "out" / "glprobe_runs" / f"{stamp}_{a.host}_{a.mode}"
    exe = Path(a.exe).read_bytes()
    record = {"tool": "glprobe_run", "host": a.host, "port": a.port, "mode": a.mode, "started": stamp,
              "argv": sys.argv[1:], "env_asked": dict(parse_env(a.env)),
              "exe_md5": hashlib.md5(exe).hexdigest(), "exe_size": len(exe)}
    staged = stage_list(a)
    record["staged"] = {name: {"from": str(path), "md5": hashlib.md5(path.read_bytes()).hexdigest(),
                               "size": path.stat().st_size} for path, name in staged}
    # `list` loads no DLL, makes no window and no context: no gate, nothing to refuse
    touches_board = a.mode != "list"
    # 1. nothing else on the board or the screen
    procs = await ms.pids_of(box, list(GL_PROGRAMS)) if touches_board else []
    if procs is None:
        return refused(a, "PROCLIST did not answer - cannot tell whether a game holds the board")
    if procs:
        try:
            _, txt = await call_st(a, "PROCLIST", 30)
            names = sorted({p.get("name") for p in json.loads(txt)
                            if isinstance(p, dict) and str(p.get("name", "")).lower() in GL_PROGRAMS})
        except Exception:
            names = ["?"]
        return refused(a, f"a GL / Glide program is running on the box ({', '.join(names)}, pids "
                          f"{procs}) - close it first; glprobe never shares the board")
    rng = calc = gated = None
    reg_hz = set()
    if touches_board:
        # ... whatever its name: the display driver knows who holds the board (vcr-kmd's
        # VCR_ESC_DD_STATS; null from a driver that does not answer - then only the list above)
        info = await ms.box_json(box, f"EXEC {a.tool} info")
        record["exclusive_pid"] = info.get("exclusive_pid") if isinstance(info, dict) else None
        if record["exclusive_pid"]:
            return refused(a, f"the display driver says pid {record['exclusive_pid']} holds the board "
                              "exclusively (vcrctl info exclusive_pid) - a Glide program is up; close it "
                              "first")
        # ... and nothing armed that turns glprobe's read-backs into the cfg-3 freeze
        record["registry"], why, reg_hz = await armed_on_box(a)
        if why:
            return refused(a, why)
    # 2. the monitor, for the switch the context (or --full) makes
    w, h = (int(v) for v in a.res.lower().split("x"))
    fixed = fixed_refreshes(a, reg_hz) if touches_board else {}
    if fixed:
        record["fixed_refresh"] = {str(hz): src for hz, src in fixed.items()}
    if not touches_board:
        print("plan: glprobe list - the table only, no context, no switch", flush=True)
    elif a.test_bed:
        print("plan: test bed - no monitor gate (loopback only)", flush=True)
    elif a.no_switch_expected and not a.full:
        print("plan: windowed, --no-switch-expected: no monitor gate (the operator's claim that this "
              "ICD renders in a window)", flush=True)
    else:
        rng, calc, modes, why = await ms.fullscreen_gate(
            box, a.tool, gate_specs(a, w, h), a.monitor_info, a.i_have_checked_the_monitor)
        if why:
            return refused(a, why)
        # a rate the ICD or our Glide is told to open at, whatever the driver lists: that
        # mode too must be provably inside the monitor (the Glide falls back to the
        # driver's own pick - checked above - when the driver refuses it)
        extra = [f"{w}x{h}x{a.bpp}@{hz}" for hz in sorted(fixed)]
        bad = ms.out_of_range(extra, rng, calc) if extra else {}
        if bad:
            return refused(a, "a refresh override the ICD would open at is not provably inside the "
                              f"monitor ({ms.describe(rng)}): " + "; ".join(
                                  f"{m} ({fixed[mode_key(m)[2]]}) {why}" for m, why in bad.items()))
        gated = list(dict.fromkeys(list(modes) + extra))
        print(f"plan: glprobe {a.mode} {'fullscreen' if a.full else 'windowed (a Glide ICD takes the screen)'}"
              f" - gated {', '.join(f'{m} {ms.rates(calc, m).strip()}' for m in gated)}\n"
              f"  (the highest refresh the driver lists there"
              + (f"; and {', '.join(f'{hz} Hz from {src}' for hz, src in sorted(fixed.items()))}" if fixed else "")
              + f")\n  monitor {ms.describe(rng)}; {switches(a)} paced switches at least "
              f"{pace_s(a) or ms.PACE_FLOOR_S:g} s apart, budget {budget_s(a)} s", flush=True)
        record["gated_mode"] = gated[0]
        record["gated_modes"] = gated
    # 3. stage
    await call(a, f"MKDIR {DIR}")
    await call(a, rf"UPLOAD {DIR}\{IMAGE}", exe)
    # every DLL this run does not stage goes: the loader looks here before system32
    keep = {n.lower() for _, n in staged}
    record["removed_dlls"] = []
    for name, e in sorted((await dirlist(a, DIR) or {}).items()):
        if name.endswith(".dll") and name not in keep:
            st, _ = await call(a, rf"DELETE {DIR}\{e.get('name', name)}")
            record["removed_dlls"].append(e.get("name", name))
            print(f"  removed {DIR}\\{e.get('name', name)} (not staged by this run - it would shadow "
                  "system32)", flush=True)
    for path, name in staged:
        await call(a, rf"UPLOAD {DIR}\{name}", path.read_bytes())
    log, result, done = rf"{DIR}\{a.mode}.log", rf"{DIR}\{a.mode}.result", rf"{DIR}\done.txt"
    dump = rf"{DIR}\dump" if a.dump else None
    for f in (log, result, done, result + ".tmp"):
        try:
            await call(a, f"DELETE {f}")
        except Exception:
            pass
    if dump:
        old = await dirlist(a, dump)
        for name in (old or {}):
            if name.endswith(".gpd"):
                try:
                    await call(a, rf"DELETE {dump}\{name}")
                except Exception:
                    pass
    bat = rf"{DIR}\run.bat"
    await call(a, f"UPLOAD {bat}", launch_batch(a, lab_args(a, log, result, dump), done))
    spare = await ms.pids_of(box, [IMAGE])
    # 4. launch and wait for done.txt
    t0 = time.time()
    st, d = await call(a, f"LAUNCH {bat}")
    record["launch"] = d.decode("latin1", "replace").strip()[:200]
    finished, trouble = await wait_done(a, done, budget_s(a))
    if not finished:
        print(f"  glprobe did not finish in {budget_s(a)} s - asking it to close (WM_CLOSE, no /f)",
              flush=True)
        await call_st(a, f'EXEC cmd /c taskkill /im {IMAGE}', 60)
        finished, _ = await wait_done(a, done, CLOSE_GRACE_S + switches(a) * ms.switch_s(
            pace_s(a) or ms.PACE_FLOOR_S))
        trouble = "timed out; WM_CLOSE sent" + ("" if finished else " - STILL RUNNING")
        if not finished:
            left = await ms.pids_of(box, [IMAGE], spare)
            record["still_running"] = left
            ms.banner("STILL RUNNING", f"glprobe.exe {left} did not end after WM_CLOSE. Not force-"
                      "killed: a hard kill skips the ICD's and Glide's DLL_PROCESS_DETACH. Look at the "
                      "box; a new run refuses while it is up. To end it, paced and stamped: "
                      + "; ".join(f"glprobe_run.py {a.host} reap --pid {p}" for p in (left or ["<pid>"]))
                      + " (vcrctl pace-kill)")
            if a.reap:
                record["cleanup"] = await ms.reap(box, [IMAGE], a.tool, pace_s(a) or ms.PACE_FLOOR_S,
                                                  spare=spare)
                hint = pace_kill_hint(record["cleanup"])
                if hint:
                    record["cleanup"]["hint"] = hint
                    print(f"  cleanup: {hint}", flush=True)
    record["seconds"] = round(time.time() - t0, 1)
    # 5. fetch
    rc_txt = await download(a, done)
    record["exit"] = rc_txt.decode("latin1", "replace").strip() if rc_txt else None
    raw = await download(a, result)
    text = (await download(a, log) or b"").decode("latin1", "replace")
    res = None
    if raw:
        try:
            res = json.loads(raw.decode("latin1", "replace"))
        except ValueError:
            res = {"error": "unparsable result file"}
    if res is None:
        for ln in text.splitlines():
            if ln.startswith("RESULT "):
                try:
                    res = json.loads(ln[7:])
                except ValueError:
                    res = {"error": "unparsable RESULT line", "raw": ln[:400]}
    if res is None:
        res = {"mode": a.mode, "error": "no RESULT", "log_tail": text.splitlines()[-12:]}
    if trouble:
        res["error"] = trouble + (f" (and: {res['error']})" if res.get("error") else "")
    # how it ENDED: the exit code against the RESULT (a crash in the release leaves a
    # RESULT full of passes at stage before_release)
    ended = end_problem(a, res, record["exit"])
    if ended:
        record["ended"] = ended
        res["error"] = ended + (f" (and: {res['error']})" if res.get("error") else "")
        ms.banner("ENDED ABNORMALLY", ended)
    halt = ms.lab_halt(res, text)
    mhalt, record["mode_check"] = mode_check(a, res, gated, rng, calc) if touches_board else (None, None)
    halt = halt or mhalt
    if halt:
        res["halt"] = halt
        res["error"] = halt + (f" (and: {res['error']})" if res.get("error") else "")
    if record.get("mode_check") and record["mode_check"].get("verdict", "").startswith("another mode"):
        print(f"  NOTE: the context opened {record['mode_check']['during']}, the gate checked "
              f"{', '.join(gated or [])} - {record['mode_check']['verdict']}", flush=True)
    outdir.mkdir(parents=True, exist_ok=True)
    if dump and finished:
        record["dump_files"] = await fetch_dump(a, dump, outdir / "dump")
    nn = named_not_run(a, res)
    if nn:
        res["named_not_run"] = nn
    met, unmet = expectations(a, res)
    if met or unmet:
        record["expect"] = {"met": met, "unmet": unmet}
    record["result"] = res
    (outdir / "result.json").write_text(json.dumps(record, indent=1))
    (outdir / f"{a.mode}.log").write_text(text)
    print("\n".join(summarize(res)))
    print(f"glprobe {a.mode}: pass {res.get('pass')} fail {res.get('fail')} approx {res.get('approx')} "
          f"skipped {res.get('skipped')} not_drawn {res.get('not_drawn')} info {res.get('info')} "
          f"ran {res.get('ran')}" + (f"  ERROR: {res['error']}" if res.get("error") else ""))
    if nn:
        print(f"  named with --tests and NOT RUN (skipped / not drawn): {', '.join(nn)}")
    if met:
        print(f"  as --expect'ed: {', '.join(met)}")
    for u in unmet:
        print(f"  NOT AS EXPECTED: {u}")
    print(f"saved: {outdir / 'result.json'}")
    if a.verbose:
        print(text)
    return exit_code(a, res)


async def wait_done(a, done, seconds):
    """(finished, trouble): poll the directory for done.txt - at least once, however
    short the wait"""
    name = done.rsplit("\\", 1)[1].lower()
    end = time.time() + seconds
    while True:
        await asyncio.sleep(POLL_S)
        listing = await dirlist(a, DIR)
        if listing and name in listing:
            return True, None
        if time.time() >= end:
            return False, f"no {name} after {int(seconds)} s"


async def fetch_dump(a, dump, dest):
    """every .gpd of the box's dump directory into dest; [names]"""
    dest.mkdir(parents=True, exist_ok=True)
    listing = await dirlist(a, dump) or {}
    got = []
    for name, e in sorted(listing.items()):
        if not name.endswith(".gpd"):
            continue
        data = await download(a, rf"{dump}\{e.get('name', name)}")
        if data is None:
            print(f"  dump: {name} not fetched", flush=True)
            continue
        (dest / e.get("name", name)).write_bytes(data)
        got.append(e.get("name", name))
    print(f"  dump: {len(got)} frame(s) in {dest}", flush=True)
    return got


async def reap_box(a):
    """`glprobe_run.py HOST reap --pid N`: end ONE glprobe.exe that outlived WM_CLOSE (the
    STILL RUNNING banner names it) BY PID through `vcrctl pace-kill` - paced, the revert it
    makes stamped (mode_sweep.reap). Refused unless N is a glprobe.exe running now; every
    other glprobe.exe is left alone. Exit 0 when it is gone."""
    box = lambda cmd, t: call_st(a, cmd, t)  # noqa: E731
    if a.pid is None:
        return refused(a, "reap: --pid N (the STILL RUNNING banner names it)")
    pids = await ms.pids_of(box, [IMAGE])
    if pids is None:
        return refused(a, f"PROCLIST did not answer - cannot tell whether pid {a.pid} is {IMAGE}")
    if a.pid not in pids:
        return refused(a, f"pid {a.pid} is not a {IMAGE} running now ({IMAGE}: {pids or 'none'})")
    rep = await ms.reap(box, [IMAGE], a.tool, pace_s(a) or ms.PACE_FLOOR_S,
                        spare=[p for p in pids if p != a.pid])
    hint = pace_kill_hint(rep)
    if hint:
        rep["hint"] = hint
        print(f"  cleanup: {hint}", flush=True)
    print(json.dumps(rep))
    return 0 if rep.get("gone") else 1


def refused(a, why):
    ms.refuse(why)
    print(json.dumps({"mode": getattr(a, "mode", None), "error": f"REFUSED: {why}", "refused": True}))
    return 2


# ---- comparing two runs -----------------------------------------------------------------------
def load_run(path):
    """(the RESULT, the dump directory or None) of a saved run: the runner's result.json,
    a raw .result file, or a log with RESULT lines"""
    p = Path(path)
    txt = p.read_text(encoding="latin-1")
    try:
        j = json.loads(txt)
    except ValueError:
        j = None
        for ln in txt.splitlines():
            if ln.startswith("RESULT "):
                try:
                    j = json.loads(ln[7:])
                except ValueError:
                    pass
    if not isinstance(j, dict):
        raise ValueError(f"{path}: no RESULT in it")
    res = j.get("result") if isinstance(j.get("result"), dict) else j
    dump = p.parent / "dump"
    return res, (dump if dump.is_dir() else None)


def read_gpd(path):
    """(kind, w, h, bpp, bytes) of a glprobe dump file"""
    b = Path(path).read_bytes()
    if len(b) < 16 or b[:4] != b"GLPD":
        raise ValueError(f"{path}: not a glprobe dump")
    w, h = struct.unpack_from("<II", b, 4)
    kind, bpp = b[12], b[13]
    data = b[16:]
    if len(data) != w * h * bpp:
        raise ValueError(f"{path}: {len(data)} bytes of pixels, want {w * h * bpp}")
    return kind, w, h, bpp, data


def dump_crc(path):
    """the CRC-32 (zlib's, as glprobe writes into the RESULT) of a dump file's pixels"""
    try:
        return f"{zlib.crc32(read_gpd(path)[4]) & 0xffffffff:08x}"
    except (OSError, ValueError):
        return None


def pixel_diff(fa, fb):
    """{"pixels": n differing, "max": largest byte difference, "bbox": [x0, y0, x1, y1]}
    (y up, as glReadPixels) - depth frames compared as floats"""
    ka, w, h, bpp, da = read_gpd(fa)
    kb, wb, hb, bppb, db = read_gpd(fb)
    if (ka, w, h, bpp) != (kb, wb, hb, bppb):
        return {"error": "the two frames differ in kind or size"}
    n, mx, box = 0, 0, None
    for i in range(w * h):
        pa, pb = da[i * bpp:(i + 1) * bpp], db[i * bpp:(i + 1) * bpp]
        if pa == pb:
            continue
        n += 1
        if ka == 3:
            dv = abs(struct.unpack("<f", pa)[0] - struct.unpack("<f", pb)[0])
            mx = max(mx, dv)
        else:
            mx = max(mx, max(abs(x - y) for x, y in zip(pa, pb)))
        x, y = i % w, i // w
        box = [x, y, x, y] if box is None else [min(box[0], x), min(box[1], y), max(box[2], x),
                                                max(box[3], y)]
    return {"pixels": n, "max": mx, "bbox": box}


def diff_image(fa, fb, out):
    """a PNG beside B: the differing pixels white on the dimmed B frame (Pillow; skipped without)"""
    try:
        from PIL import Image
    except ImportError:
        return None
    ka, w, h, bpp, da = read_gpd(fa)
    _, _, _, _, db = read_gpd(fb)
    if ka != 1:
        return None
    img = Image.new("RGB", (w, h))
    px = img.load()
    for i in range(w * h):
        x, y = i % w, h - 1 - i // w
        a, b = da[i * 4:i * 4 + 3], db[i * 4:i * 4 + 3]
        px[x, y] = (255, 255, 255) if a != b else tuple(v // 3 for v in b)
    img.save(out)
    return str(out)


def compare(pa, pb, dump_a=None, dump_b=None, tests=None):
    """(identical, report lines)"""
    ra, da = load_run(pa)
    rb, db = load_run(pb)
    da = Path(dump_a) if dump_a else da
    db = Path(dump_b) if dump_b else db
    only = {t.strip() for t in tests.split(",")} if tests else None
    ta = {t["name"]: t for t in ra.get("tests", []) if isinstance(t, dict) and "name" in t}
    tb = {t["name"]: t for t in rb.get("tests", []) if isinstance(t, dict) and "name" in t}
    lines, same, frames_total, frames_diff = [], True, 0, 0
    for k in ("gl", "env", "pixel_format"):
        if ra.get(k) != rb.get(k):
            lines.append(f"note: {k} differs: A {json.dumps(ra.get(k))[:300]} | B {json.dumps(rb.get(k))[:300]}")
    names = [n for n in ta if n in tb and (only is None or n in only)]
    for n in sorted(set(ta) ^ set(tb)):
        if only is None or n in only:
            lines.append(f"{n}: only in {'A' if n in ta else 'B'}")
            same = False
    for n in names:
        a, b = ta[n], tb[n]
        fa, fb = a.get("frames") or [], b.get("frames") or []
        head = f"{n}: A {a.get('status')}, B {b.get('status')}"
        if a.get("status") != b.get("status"):
            same = False
            head += "  STATUS DIFFERS"
        if len(fa) != len(fb):
            same = False
            lines.append(f"{head}  frames A {len(fa)} B {len(fb)} - not the same run shape")
            continue
        diffs = []
        for i, (x, y) in enumerate(zip(fa, fb)):
            frames_total += 1
            if x.get("crc") == y.get("crc"):
                continue
            frames_diff += 1
            same = False
            d = {"frame": i, "kind": x.get("kind"), "label": x.get("label"), "crc_a": x.get("crc"),
                 "crc_b": y.get("crc")}
            if da and db and x.get("file") and y.get("file") and (da / x["file"]).is_file() \
                    and (db / y["file"]).is_file():
                for side, ddir, fr in (("A", da, x), ("B", db, y)):
                    if dump_crc(ddir / fr["file"]) != fr.get("crc"):
                        d[f"dump_{side}"] = "the dump file's CRC is not its RESULT's - not this run's frame"
                d.update(pixel_diff(da / x["file"], db / y["file"]))
                png = diff_image(da / x["file"], db / y["file"], db / (Path(y["file"]).stem + "_diff.png"))
                if png:
                    d["diff_png"] = png
            diffs.append(d)
        lines.append(f"{head}  {len(fa)} frame(s) " + ("IDENTICAL" if not diffs else
                                                       f"{len(diffs)} DIFFER"))
        for d in diffs:
            lines.append("    " + json.dumps(d))
    lines.append(f"compare: {frames_total - frames_diff}/{frames_total} frames identical"
                 + ("  - IDENTICAL" if same else "  - DIFFERENT"))
    return same, lines


# ---- main ------------------------------------------------------------------------------------------
def build_parser():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("host", nargs="?")
    ap.add_argument("mode", nargs="?", choices=("render", "perf", "info", "list", "reap"))
    ap.add_argument("--compare", nargs=2, metavar=("A", "B"),
                    help="compare two saved runs (result.json, a .result file or a log) - no box")
    ap.add_argument("--dump-a", help="--compare: A's dump directory (default: dump/ beside A)")
    ap.add_argument("--dump-b", help="--compare: B's dump directory (default: dump/ beside B)")
    ap.add_argument("--port", type=int, default=9898)
    ap.add_argument("--exe", default=str(KMD / "out" / "glprobe.exe"))
    ap.add_argument("--dll", help="glprobe loads this opengl32 replacement by name and uses its wgl*")
    ap.add_argument("--dll-file", help="upload this local file as --dll's name beside glprobe.exe")
    ap.add_argument("--stage", action="append", default=[], metavar="PATH[:NAME]",
                    help="upload a file beside glprobe.exe (a glide3x.dll the ICD should load, say); "
                         "every other .dll there is deleted first")
    ap.add_argument("--full", action="store_true", help="exclusive fullscreen at --res x --bpp")
    ap.add_argument("--res", default="640x480")
    ap.add_argument("--bpp", type=int, default=32)
    ap.add_argument("--pfd", help="the pixel format asked for: C,D,A,S bits")
    ap.add_argument("--tests", default="")
    ap.add_argument("--skip-tests", metavar="A,B",
                    help="the default run WITHOUT these (glprobe.h's table, e.g. masks at --bpp 16, where "
                         "our ICD draws it in software); a default test that skips is not an error")
    ap.add_argument("--hide-ext", help="all, or a,b: tests needing them must skip")
    ap.add_argument("--frames", type=int)
    ap.add_argument("--fill", type=int)
    ap.add_argument("--tris", type=int)
    ap.add_argument("--env", action="append", default=[], metavar="NAME=VALUE",
                    help="set in glprobe's environment (repeatable; NAME= removes it)")
    ap.add_argument("--allow-risky-env", action="append", default=[], metavar="NAME",
                    help="let this RISKY_ENV setting ride (in --env, or in a Glide registry key): "
                         "an AA opt-in, FX_GLIDE_A0_READ_ABORT, a clock override - your decision")
    ap.add_argument("--expect", action="append", default=[], metavar="TEST=STATUS",
                    help="a test's expected status (a known defect: dot3_ambient_spread=fail): the run "
                         "exits 0 when every test passed or ended as expected; a test that did NOT end "
                         "as expected - a known defect gone included - exits 1 (repeatable)")
    ap.add_argument("--dump", action="store_true", help="fetch every read-back frame into <outdir>/dump")
    ap.add_argument("--outdir")
    ap.add_argument("--timeout", type=int, default=300, help="seconds of WORK (glprobe's --deadline)")
    ap.add_argument("--pace", type=int, metavar="MS", help="raise glprobe's switch floor (ms)")
    ap.add_argument("--tool", default=r"C:\vcr\vcrctl.exe", help="vcrctl.exe on the box")
    ap.add_argument("--test-bed", action="store_true", help="the loopback VM: no monitor gate")
    ap.add_argument("--no-switch-expected", action="store_true",
                    help="windowed on an ICD that switches no mode: no monitor gate (your claim)")
    ap.add_argument("--monitor-info", help="under another driver: a saved `vcrctl info` (mode_sweep)")
    ap.add_argument(ms.CHECKED_FLAG, action="store_true")
    ap.add_argument("--reap", action="store_true",
                    help="a glprobe STILL RUNNING after WM_CLOSE: pace-kill it by PID")
    ap.add_argument("--pid", type=int, help="reap: the glprobe.exe to end (the STILL RUNNING banner names it)")
    ap.add_argument("-v", "--verbose", action="store_true")
    return ap


def main(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)
    if a.compare:
        same, lines = compare(a.compare[0], a.compare[1], a.dump_a, a.dump_b, a.tests or None)
        print("\n".join(lines))
        return 0 if same else 1
    if not a.host or not a.mode:
        ap.error("HOST and MODE (or --compare A B)")
    if a.mode == "reap":
        return asyncio.run(reap_box(a))
    return asyncio.run(run_box(a))


if __name__ == "__main__":
    sys.exit(main())
