#!/usr/bin/env python3
"""ue1run.py - one Unreal Gold castle-flyby timedemo on a Win9x Voodoo 2 box, with the Glide chosen.

Voodoo 2 lane (.243: Compaq Deskpro 2000, Pentium 166 without MMX, one 12 MB Voodoo 2, Windows 98
SE). It measures the period target docs/research/v2-period-benchmarks.md names for Unreal:

    [S2] Phil's Computer Lab, Pentium 166: Unreal 2.26, `timedemo 1`, cycle #2, defaults,
    Glide 16-bit, vsync off - 640x480 17.06 fps (512x384 17.78, 800x600 15.97); sound not stated

A sibling of v2run.py and hlrun.py (it imports v2run's committed helpers: Box, the window and chat
checks, Refused), because v2run is Quake II's (qconsole.log, baseq2 cfgs, the mglx guard).

What one run does:

  - the Glide: --dll FILE copies our glide2x in as System\\GLIDE2X.DLL for the run; --dll stock
    leaves 3dfx's kit in C:\\WINDOWS\\SYSTEM. Either way a game-local GLIDE2X.DLL and 3dfx's splash
    plugin System\\3DFXSPL2.DLL found on the box are downloaded first, kept in the results folder,
    set aside for the run, put back and md5-checked (the Voodoo launcher deletes both at every
    start: GlideDrv would load either from the game folder first);
  - the settings: a run-only System\\V2UE1.INI, which is the tree's own System\\Default.ini with
    only these changed - GameRenderDevice, WindowedRenderDevice and RenderDevice
    GlideDrv.GlideRenderDevice (as the launcher's Voodoo.tpl), FullscreenViewportX/Y the --res,
    FullscreenColorBits=16, StartupFullscreen=True, and [GlideDrv.GlideRenderDevice]
    DisableVSync=True for --vsync off (the default, as [S2] ran). Not Voodoo.tpl: that is the
    launcher's lighter-detail profile (no detail textures, low-detail actors, 11 kHz sound);
  - vsync: GlideDrv 226 calls grBufferSwap(DisableVSync == 0) (disassembly of the staged
    GlideDrv.dll, Unlock at 0x107051b3: the config UBoolProperty DisableVSync at object offset
    0x174), and Default.ini does not set it, so a default Unreal waits for the retrace. [S2] says
    vsync off: the game's own switch is used, so both Glides get the same call from the game;
  - the sound: --sound off is Unreal's `-nosound` switch, which makes UGameEngine::Init create no
    audio subsystem at all (Audio stays NULL, Galaxy is never bound: the engine's null audio
    device). --sound on is Default.ini's Galaxy.GalaxyAudioSubsystem at its default 22050 Hz.
    [S2] does not state its sound, so a run must say which, and the log must show it: no
    "Bound to Galaxy.dll" with off, Galaxy bound and initialized with on;
  - the start: C:\\V2\\RUN.BAT (COMMAND.COM dialect) cds to System and starts
    `Unreal.exe Unreal.unr -INI=V2UE1.INI -EXEC=V2UE1TD.TXT [-nosound]` directly - not the
    launcher, which deletes System\\GLIDE2X.DLL. The map is named: a bare command line once
    opened UPack.unr, which has no flyby path, so no cycle is ever logged and the game never
    exits. FX_V2_TRACE=C:\\V2\\T.LOG (our fork's init/close-path flight recorder) is set for both
    arms, so the two start from the same environment; the kit ignores it. Every batch line and the
    LAUNCH line are measured BEFORE anything on the box changes: COMMAND.COM keeps 127
    characters of a line, silently;
  - the timing: V2UE1TD.TXT holds `timedemo 1 0 <cycles>`. Engine.u's TimeDemo logs
    "ScriptLog: Cycle #k: F FPS (N frames, S seconds)" to Unreal.log and runs "exit" after the
    last cycle. Cycle #1 is cold; cycle #2 is [S2]'s figure; the warm cycles 2..n are reported too;
  - the quiet window: after the LAUNCH the runner closes its connection and sends nothing for
    --quiet-for seconds (default 60 + 55 per cycle: .243's startup was 26 s and a cycle at
    ~17 fps is about 45-52 s), then reconnects and polls PROCLIST every --poll seconds until
    unreal.exe has gone. Every contact time is kept; one that may have landed inside the warm
    cycles (estimated from the log's startup time and cycle lengths) gets an '!!!' line;
  - the log: UE1 holds System\\Unreal.log open while it runs, so it is read with DOWNLOAD once the
    game has gone (the previous one is kept in the results folder and deleted first, so the log
    read is this run's). A run is ACCEPTED only when that log shows: Init: Version 226, this
    run's command line, Unreal.unr loaded with game class 'Intro' (the castle flyby), our
    V2UE1TD.TXT exec'd, GlideDrv bound and no other render device, every grSstOpen at the
    asked resolution, the Glide banner of the arm's own GLIDE2X.DLL ("Found Glide: <the DLL's
    @#% ident>": 2.56.00.0459 for the kit, 2.56 for our fork), the asked sound, cycles 1..n with
    a cycle #2, the timedemo's own exit (appRequestExit(0)) and no crash; and when the game left
    by itself and no dialog is up afterwards. Otherwise results.json says why ("refusals") and
    the exit code is 4. NB GlideDrv 226 prints its grSstOpen line with the labels SWAPPED:
    "grSstOpen Res=<refresh> Ref=<resolution>" (the disassembly, SetRes; .243 at 640x480 60 Hz
    logged "Res=0 Ref=7");
  - quitting: only the timedemo's own exit is a clean run. A game still up at --timeout is asked
    to by its console (TILDE, `exit`, RETURN - typed only while unreal.exe has the focus); a
    Windows fault dialog titled "Unreal" is closed with its own Close button after its Details,
    UE1's own "Critical Error" box (the game's pid) with its own OK button; any other dialog is
    left alone and the run says so; only with no dialog up is unreal.exe killed. A faulted Win9x
    process is never PROCKILLed. After a kill or a fault close, glreset9x hands the monitor back
    to the 2D card;
  - putting the box back (each read back and compared): GLIDE2X.DLL and 3DFXSPL2.DLL as found,
    V2UE1.INI and V2UE1TD.TXT gone (the engine rewrites the run ini at exit: that copy is kept
    as run_ini.after.ini), User.ini as found (UE1 rewrites it at exit). Running.ini - left by a
    crash or a kill, it raises the Recovery Mode dialog - is kept in the results folder and
    deleted, before and after, never put back (the launcher deletes it at every start too).
    The run's own Unreal.log is left on the box: the game writes one at every start.

Box holds (as v2run and v2batch): it refuses, before anything changes, a box where unreal.exe
already runs, where a window that is not the job's is up (a person, or a fault - v2run's window
check, which closes nothing), where GAMESYNC is busy or cannot be read, or which a live
deployhold of another job holds. With no deployhold at all it runs and says so ('!!!'): run it
from a v2batch.py plan ("runner": "ue1run"; the batch holds the box and passes --held-by), or
under `scripts/fleet/deployhold.py hold <ip> 60 <why>` by hand. RETRO_CHAT.EXE is left running
(v2run CHAT_WHY) and must be the same process afterwards. boxbusy.py is not used: on a Win9x box
it reads BUSY unless the box's system processes are passed in; the window check is this lane's
"a person at the box" test.

Results: voodoo-cleanroom/voodoo2/results/<stamp>_<label>/results.json (the Glide md5, arm,
sound, resolution, every cycle, the cycle-2 fps, the period target and the gap), Unreal.log,
trace.log, the batch, the run ini as written and as the engine left it. Exit 0 accepted, 3
refused before anything changed, 4 ran but not accepted, 5 accepted but the box was not put back
(restore_error), 1 an error.

    python3 voodoo-cleanroom/voodoo2/ue1run.py --host 192.168.1.243 --dll stock --sound off --label ue1_stock_ns
    python3 voodoo-cleanroom/voodoo2/ue1run.py --host 192.168.1.243 \\
        --dll voodoo-cleanroom/voodoo2/out/glide2x_v2.dll --sound on --label ue1_ours_snd

Rules this follows (CLAUDE.md, the Win9x sections): agent-internal commands plus LAUNCH only, no
EXEC; DOWNLOAD to read a file; every batch line and the LAUNCH line under 127 characters; graceful
connection closes (a Win98 Winsock does not survive an RST); never PROCKILL a faulted process;
nothing reboots.
"""
import argparse
import asyncio
import datetime
import io
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import v2run  # noqa: E402  (puts the repo, scripts/fleet and scripts/benchmarks on sys.path)
from v2run import (Box, Refused, add_restore_error, chat_after, chat_client, dialog_checks,  # noqa: E402
                   dialogs, foreground_of, game_focused, md5, window_verdict, windows_text)
from client.retro_protocol import RetroConnection  # noqa: E402
import deployhold  # noqa: E402  (scripts/fleet)
import hlrun  # noqa: E402  (its WINTEXT9 parsers: parse_wintext, fault_dialogs, button, fault_summary)

SECRET = v2run.SECRET
WORK = v2run.WORK                         # C:\V2 on the box: RUN.BAT and the trace
HOLD_DIR = None                           # deployhold's own; tests point it elsewhere
IMAGE = "UNREAL.EXE"
GAME_DIR_DEFAULT = r"E:\GAMES\UnrealGold"
SYSTEM_GLIDE2X = v2run.SYSTEM_GLIDE2X     # C:\WINDOWS\SYSTEM\GLIDE2X.DLL: 3dfx's 3.02.02 kit on .243
KIT_MD5 = "33688d39d219b8531397665d5d57e455"     # Files\Drivers\3DFX\Win9x\voodoo2-30202-fleet\GLIDE2X.DLL
DEFAULT_INI_MD5 = "37ea958c97c5c4c710984ebfb0354c56"   # Games-Library\UnrealGold\System\Default.ini (2026-08-29)
RUN_INI = "V2UE1.INI"                     # 8.3 names: the run ini and the exec file, both in System
EXEC_FILE = "V2UE1TD.TXT"
MAP = "Unreal.unr"                        # the castle flyby
INTRO_CLASS = "Intro"                     # its game class
VERSION = "226"
FIRST_RUN = 226                           # [FirstRun] FirstRun below this shows Unreal.exe's first-run dialogs
GLIDE_DEVICE = "GlideDrv.GlideRenderDevice"
OTHER_DEVICES = ("SoftDrv.dll", "D3DDrv.dll", "OpenGlDrv.dll", "MeTaLDrv.dll", "SglDrv.dll")
RENDER_DLLS = {x.lower() for x in OTHER_DEVICES + ("GlideDrv.dll",)}
SET_ASIDE = ("GLIDE2X.DLL", "3DFXSPL2.DLL")      # what GlideDrv would load from System first
TARGETS = {"640x480": 17.06, "512x384": 17.78, "800x600": 15.97}
TARGET_SOURCE = ("[S2] Phil's Computer Lab (2014-07), Pentium 166: Unreal 2.26, timedemo 1, cycle #2, "
                 "defaults, Glide 16-bit, vsync off; sound not stated")
RES_CODE = {"512x384": 3, "640x480": 7, "800x600": 8}     # GR_RESOLUTION_* as GlideDrv 226 picks them
GLRESET = v2run.GLRESET
GLRESET_OUT = v2run.GLRESET_OUT
WINTEXT = v2run.WINTEXT
WINTEXT_OUT = v2run.WINTEXT_OUT
BAT_LINE_MAX = 126                        # COMMAND.COM keeps 127 characters of a batch line (v2run.run_bat)
LAUNCH_MAX = 127                          # ... and of a command line
SLACK_S = 20.0                            # COMMAND.COM and Unreal.exe's load before the engine's clock runs
ENV_NAME_RE = re.compile(r"^[A-Z][A-Z0-9_]{0,31}$")
ENV_VALUE_RE = re.compile(r"^[A-Za-z0-9_.:\\,=+-]{0,80}$")

IDENT_RE = re.compile(rb"@#%([0-9][^\x00]{0,63})\x00")
SECTION_RE = re.compile(r"^\s*\[([^\]]+)\]\s*$")
CYCLE_RE = re.compile(r"Cycle #(\d+): ([\d.]+) FPS \((\d+) frames, ([\d.]+) seconds\)")
SSTOPEN_RE = re.compile(r"grSstOpen Res=(-?\d+) Ref=(-?\d+) Buffers=(-?\d+)")
SSTFAIL_RE = re.compile(r"grSstOpen failed \((-?\d+), (-?\d+)\)")
FALLBACK_RE = re.compile(r"Glide: (Refresh|Resolution|Color buffers) (-?\d+) failed, falling back")
CRASH_RE = re.compile(r"^(?:Critical: .*|.*General protection fault!.*|.*appError called.*)$", re.M)


def now():
    return time.time()


# ---- pure parts (tests/python/test_v2_ue1run.py) -------------------------------------------------
def glide_ident(data):
    """grGlideGetVersion's answer for a glide2x.dll's bytes - the first "@#%<digit>..." string
    (glideIdent + 3: diglide.c) - or None. GlideDrv logs it as "Init: Found Glide: <it>"."""
    m = IDENT_RE.search(data or b"")
    return m.group(1).decode("latin-1") if m else None


def parse_res(text):
    w, h = text.lower().split("x")
    return int(w), int(h)


def ini_set(data, changes):
    """An Unreal .ini (bytes) with each (section, key, value) of `changes` set. In the section's
    first copy the key's first line takes the value (the file's own spelling of the key kept);
    any later line for it - there or in a repeat of the section - is dropped; a missing key is
    added at the end of the section's first copy; a missing section at the end of the file.
    Every other line is kept as it was. CRLF out."""
    want = {}
    for s, k, v in changes:
        want.setdefault(s.lower(), (s, {}))[1][k.lower()] = (k, v)
    out, sec, met, written = [], None, set(), set()

    def close(sec, first):
        if sec not in want or not first:
            return
        missing = [(kl, kv) for kl, kv in want[sec][1].items() if (sec, kl) not in written]
        if missing:
            j = len(out)
            while j > 0 and not out[j - 1].strip():
                j -= 1
            out[j:j] = ["%s=%s" % kv for _, kv in missing]
            written.update((sec, kl) for kl, _ in missing)
    first = False
    for line in data.decode("latin-1").splitlines():
        m = SECTION_RE.match(line)
        if m:
            close(sec, first)
            sec = m.group(1).strip().lower()
            first = sec not in met
            met.add(sec)
            out.append(line)
            continue
        if sec in want and "=" in line and not line.lstrip().startswith(";"):
            key = line.split("=", 1)[0].strip()
            if key.lower() in want[sec][1]:
                if (sec, key.lower()) not in written and first:
                    out.append("%s=%s" % (key, want[sec][1][key.lower()][1]))
                    written.add((sec, key.lower()))
                continue
        out.append(line)
    close(sec, first)
    for s, (name, keys) in want.items():
        if s not in met:
            out += ["", "[%s]" % name] + ["%s=%s" % kv for kv in keys.values()]
    return ("\r\n".join(out) + "\r\n").encode("latin-1")


def ini_values(data):
    """{section (lower): {key (lower): value}} - each key's first value"""
    vals, sec = {}, None
    for line in (data or b"").decode("latin-1").splitlines():
        m = SECTION_RE.match(line)
        if m:
            sec = m.group(1).strip().lower()
            vals.setdefault(sec, {})
            continue
        if sec is not None and "=" in line and not line.lstrip().startswith(";"):
            k, v = line.split("=", 1)
            vals[sec].setdefault(k.strip().lower(), v.strip())
    return vals


def run_ini_changes(w, h, vsync):
    """What the run ini changes from Default.ini: the Voodoo, the resolution, 16-bit, vsync"""
    return [("Engine.Engine", "GameRenderDevice", GLIDE_DEVICE),
            ("Engine.Engine", "WindowedRenderDevice", GLIDE_DEVICE),   # a Voodoo cannot draw windowed
            ("Engine.Engine", "RenderDevice", GLIDE_DEVICE),
            ("WinDrv.WindowsClient", "FullscreenViewportX", str(w)),
            ("WinDrv.WindowsClient", "FullscreenViewportY", str(h)),
            ("WinDrv.WindowsClient", "FullscreenColorBits", "16"),
            ("WinDrv.WindowsClient", "StartupFullscreen", "True"),
            ("GlideDrv.GlideRenderDevice", "DisableVSync", "True" if vsync == "off" else "False")]


def run_ini(default_ini, w, h, vsync):
    """(the run ini's bytes, [{section, key, value, default}]) - Default.ini plus run_ini_changes"""
    ch = run_ini_changes(w, h, vsync)
    dv = ini_values(default_ini)
    rec = [{"section": s, "key": k, "value": v, "default": dv.get(s.lower(), {}).get(k.lower())}
           for s, k, v in ch]
    return ini_set(default_ini, ch), rec


def exec_file(cycles):
    return ("timedemo 1 0 %d\r\n" % cycles).encode("ascii")


def game_line(sound):
    return "Unreal.exe %s -INI=%s -EXEC=%s%s" % (MAP, RUN_INI, EXEC_FILE, " -nosound" if sound == "off" else "")


def bat_lines(game_dir, trace, env, sound):
    """RUN.BAT. COMMAND.COM dialect (Win98): the drive on its own line, no cd /d. Unreal.exe is a
    GUI program, so the batch ends at once and its DOS box closes (nothing is echoed)."""
    sysdir = game_dir.rstrip("\\") + "\\System"
    lines = ["@echo off", "rem written per run by voodoo-cleanroom/voodoo2/ue1run.py"]
    if trace:
        lines.append("set FX_V2_TRACE=%s" % trace)
    lines += ["set %s=%s" % kv for kv in env]
    return lines + [sysdir[:2], "cd %s" % sysdir[2:], game_line(sound)]


def launch_line():
    return r"LAUNCH C:\WINDOWS\COMMAND.COM /E:4096 /C %s\RUN.BAT" % WORK


def line_problems(lines, launch):
    """why COMMAND.COM would cut a line (it does so silently: the game then starts with the tail of
    its command line missing)"""
    bad = ["batch line %d is %d characters, COMMAND.COM keeps %d: %s" % (i + 1, len(x), BAT_LINE_MAX + 1, x[:80])
           for i, x in enumerate(lines) if len(x) > BAT_LINE_MAX]
    cmd = launch[len("LAUNCH "):]
    if len(cmd) > LAUNCH_MAX:
        bad.append("the LAUNCH line is %d characters, COMMAND.COM keeps %d: %s" % (len(cmd), LAUNCH_MAX, cmd[:80]))
    return bad


def parse_log(text):
    """what an Unreal 226 log says about one run"""
    t = text or ""

    def one(rx, cast=str):
        m = re.search(rx, t, re.M)
        return cast(m.group(1).strip()) if m else None
    bound = re.findall(r"^Log: Bound to (\S+)", t, re.M)
    sst = [{"refresh": int(a), "res": int(b), "buffers": int(c)} for a, b, c in SSTOPEN_RE.findall(t)]
    return {
        "version": one(r"^Init: Version: (\d+)"),
        "command_line": one(r"^Init: Command line: ?(.*)$"),
        "os": one(r"^Init: Detected: (.*)$"),
        "cpu_mhz": one(r"^Init: CPU Speed=([\d.]+) MHz", float),
        "cpu_features": one(r"^Init: CPU Features: (.*)$"),
        "bound": bound,
        "maps": re.findall(r"^Log: LoadMap: ([^?\s]+)", t, re.M),
        "game_classes": re.findall(r"^Log: Game class is '([^']*)'", t, re.M),
        "flyby_path": bool(re.search(r"^ScriptLog: \*{5,}\s*$", t, re.M)),
        "execed": re.findall(r"^Log: Execing (\S+)", t, re.M),
        "glide": one(r"^Init: Found Glide: (.*)$"),
        "glide_info": one(r"^Init: Glide info: (.*)$"),
        # GlideDrv 226 swaps the labels: "Res=" is the refresh, "Ref=" the resolution (the module docstring)
        "sst_open": sst,
        "sst_failed": [list(map(int, x)) for x in SSTFAIL_RE.findall(t)],
        "fallbacks": ["%s %s" % x for x in FALLBACK_RE.findall(t)],
        "galaxy": {"bound": "Galaxy.dll" in bound, "using": one(r"^Init: Galaxy is using (.*)$"),
                   "initialized": bool(re.search(r"^Init: Galaxy initialized", t, re.M))},
        "audio_failed": "Audio initialization failed" in t,
        "startup_s": one(r"^Log: Startup time: ([\d.]+) seconds", float),
        "cycles": [{"n": int(a), "fps": float(b), "frames": int(c), "seconds": float(d)}
                   for a, b, c, d in CYCLE_RE.findall(t)],
        "exit_requested": bool(re.search(r"appRequestExit\(0\)", t)),
        "app_exit": bool(re.search(r"^Exit: appExit", t, re.M)),
        "crash": [x.strip()[:200] for x in CRASH_RE.findall(t)][:5],
    }


def log_refusals(p, want):
    """why this log does not prove the run asked for (want: res, sound, banner, cycles); [] = it does"""
    bad = []
    if p["version"] != VERSION:
        bad.append("the log's Init: Version is %s, not %s - not the Unreal [S2] timed" % (p["version"], VERSION))
    cl = (p["command_line"] or "").lower()
    if p["command_line"] is None or "-ini=%s" % RUN_INI.lower() not in cl or "-exec=%s" % EXEC_FILE.lower() not in cl:
        bad.append("the log's command line is %r, not this run's - the log is not this run's" % (p["command_line"],))
    if not p["maps"] or p["maps"][-1].lower() != MAP.lower() or INTRO_CLASS not in p["game_classes"]:
        bad.append("the map is %s (game class %s), not %s's castle flyby (game class '%s')" % (
            p["maps"][-1] if p["maps"] else None, ", ".join(repr(x) for x in p["game_classes"]) or "none",
            MAP, INTRO_CLASS))
    if not any(x.lower() == EXEC_FILE.lower() for x in p["execed"]):
        bad.append("Unreal never ran %s (no 'Execing' line): no timedemo" % EXEC_FILE)
    others = [b for b in p["bound"] if b.lower() in {x.lower() for x in OTHER_DEVICES}]
    if "glidedrv.dll" not in [b.lower() for b in p["bound"]] or others:
        bad.append("the renderer is not GlideDrv: bound %s" % (", ".join(others) or "no GlideDrv.dll"))
    if not p["sst_open"] or p["sst_failed"]:
        bad.append("Glide was not opened (grSstOpen lines %d, failed %s)" % (len(p["sst_open"]), p["sst_failed"]))
    code = RES_CODE[want["res"]]
    wrong = [o["res"] for o in p["sst_open"] if o["res"] != code]
    if wrong or any(f.startswith("Resolution") for f in p["fallbacks"]):
        bad.append("grSstOpen opened Glide resolution %s, not %d (%s)%s" % (
            ", ".join(map(str, wrong)) or "as asked", code, want["res"],
            " - GlideDrv fell back: %s" % "; ".join(p["fallbacks"]) if p["fallbacks"] else ""))
    if p["glide"] != want["banner"]:
        bad.append("the log says Found Glide: %r, the arm's GLIDE2X.DLL is %r - another Glide ran" % (
            p["glide"], want["banner"]))
    g = p["galaxy"]
    if want["sound"] == "off":
        if "-nosound" not in cl or g["bound"] or g["initialized"]:
            bad.append("sound off was asked, and the log shows %s" % (
                "Galaxy bound" if g["bound"] else "no -nosound on the command line"))
    elif not (g["bound"] and g["initialized"]) or p["audio_failed"] or "-nosound" in cl:
        bad.append("sound on was asked, and the log shows %s" % (
            "-nosound" if "-nosound" in cl else "Audio initialization failed" if p["audio_failed"]
            else "no Galaxy initialized"))
    ns = [c["n"] for c in p["cycles"]]
    if 2 not in ns:
        bad.append("no Cycle #2 in the log (cycles logged: %s) - [S2]'s figure is cycle 2" % (ns or "none"))
    elif ns != list(range(1, len(ns) + 1)) or len(ns) != want["cycles"]:
        bad.append("the log holds cycles %s, the run asked for 1..%d" % (ns, want["cycles"]))
    if not p["exit_requested"]:
        bad.append("no appRequestExit(0) in the log - the timedemo did not end the game")
    if p["crash"]:
        bad.append("the log records a crash: %s" % " | ".join(p["crash"])[:300])
    return bad


def contacts_inside(contacts, p):
    """the contact times (s from the launch) that may have landed inside the cycles, and inside the
    warm cycles 2..n. Each cycle began after the engine's startup and the load before it, which
    is at most SLACK_S, so a contact before (startup + cycle 1 + ... + SLACK_S) may overlap."""
    cyc = p.get("cycles") or []
    if p.get("startup_s") is None or not cyc:
        return list(contacts), list(contacts)
    st, total = p["startup_s"], sum(c["seconds"] for c in cyc)
    first = cyc[0]["seconds"]
    inside = [t for t in contacts if st <= t <= st + total + SLACK_S]
    warm = [t for t in contacts if st + first <= t <= st + total + SLACK_S]
    return inside, warm


def warm_of(cycles):
    w = [c for c in cycles if c["n"] >= 2]
    if not w:
        return None
    fr, s = sum(c["frames"] for c in w), sum(c["seconds"] for c in w)
    return {"cycles": [c["n"] for c in w], "frames": fr, "seconds": round(s, 3),
            "fps": round(fr / s, 3) if s else None}


def period_check(res):
    """is this run [S2]'s setup? {"ok", "why": [...]}: version, flyby, cycle 2 and the log checks
    are the accepted run's; the settings are Default.ini's; 16-bit; vsync off; no --env; quiet"""
    why = []
    if not res.get("accepted"):
        why.append("the run was not accepted")
    if res.get("vsync") != "off":
        why.append("vsync on - [S2] ran with vsync off")
    if res.get("env"):
        why.append("--env %s - not the period's environment" % ", ".join("%s=%s" % kv for kv in res["env"].items()))
    d = (res.get("default_ini") or {}).get("md5")
    if d and d != DEFAULT_INI_MD5:
        why.append("the box's Default.ini (md5 %s) is not the library's (%s)" % (d, DEFAULT_INI_MD5))
    if res.get("contacts_inside_warm"):
        why.append("an agent contact may have landed inside the warm cycles (%s s after the launch)"
                   % ", ".join(map(str, res["contacts_inside_warm"])))
    return {"ok": not why, "why": why,
            "sound": "%s - [S2] does not state its sound; both are measured" % res.get("sound")}


# ---- the box ---------------------------------------------------------------------------------------
async def connect(host, port, tries=1, wait=0.0):
    last = None
    for i in range(tries):
        try:
            c = RetroConnection(host, port)
            await c.connect(SECRET, timeout=20.0)
            return c
        except Exception as e:  # noqa: BLE001 - retried, then raised
            last = e
            if i + 1 < tries:
                await asyncio.sleep(wait)
    raise last


async def close(c):
    if c is None:
        return
    try:
        await c.close()
    except Exception:  # noqa: BLE001 - a close that fails is not worth losing a run over
        pass


async def listing(box, folder):
    """{lower name: name} of a folder (DIRLIST), or None when the box has no such folder"""
    st, d = await box.cmd("DIRLIST " + folder)
    if st == 0xFF:
        return None
    j = json.loads(d)
    lst = j if isinstance(j, list) else j.get("entries", [])
    return {e["name"].lower(): e["name"] for e in lst if not e.get("is_dir")}


async def game_pids(box):
    """unreal.exe's pids (unsigned); an unreadable PROCLIST raises (it must not read as 'gone')"""
    st, d = await box.cmd("PROCLIST")
    if st == 0xFF:
        raise RuntimeError("PROCLIST -> %r" % d[:120])
    return {int(p["pid"]) & 0xFFFFFFFF for p in v2run._procs(d)
            if str(p.get("name", "")).split("\\")[-1].upper() == IMAGE}


async def gone_check(box, path):
    if await box.exists(path):
        raise RuntimeError("%s could not be deleted" % path)


async def read_dialogs(box):
    """every visible #32770 and its controls, through WINTEXT9 (None when it is not on the box)"""
    if not await box.exists(WINTEXT):
        return None
    await box.cmd("DELETE " + WINTEXT_OUT)
    await box.cmd("LAUNCH " + WINTEXT)
    for _ in range(10):
        await asyncio.sleep(1.0)
        t = await box.read(WINTEXT_OUT)
        if t and b"--end--" in t:
            return t.decode("latin-1", "replace")
    return None


def is_game_fault(dialog):
    """a Win9x fault dialog is titled with the faulting program's module name: "Unreal" for unreal.exe"""
    return str(dialog.get("title", "")).strip().upper() == IMAGE.rsplit(".", 1)[0]


def is_engine_error(dialog):
    """UE1's own crash box: a MessageBox titled "Critical Error" (Window.int [Errors] Critical;
    "Critical Error At Startup" from Unreal.exe)"""
    return str(dialog.get("title", "")).strip().upper().startswith("CRITICAL ERROR")


async def fault_close(box, out, pids, winlist_text):
    """A dialog over unreal.exe. Windows' fault dialog titled "Unreal": its Details, then its own
    Close button. UE1's own Critical Error box, owned by unreal.exe's pid: its own OK button. Any
    other dialog - another program's, a person's - is left alone."""
    rec = {}

    async def shot(name):
        try:
            st, bmp = await box.cmd("SCREENSHOT 0")
            from PIL import Image
            Image.open(io.BytesIO(bmp)).save(os.path.join(out, name), optimize=True)
            rec.setdefault("pngs", []).append(name)
        except Exception as e:  # noqa: BLE001 - a missed photo is not a failed close
            rec.setdefault("errors", []).append("%s: %s" % (name, str(e)[:100]))

    await shot("fault_1.png")
    t = await read_dialogs(box)
    if t is None:
        rec["what"] = "WINTEXT9 gave nothing - the dialog was left alone"
        return rec
    with open(os.path.join(out, "fault_wintext_1.txt"), "w") as f:
        f.write(t)
    parsed = hlrun.parse_wintext(t)
    owner = {}
    for d in dialogs(winlist_text or '{"windows": []}'):
        if d.get("pid") is not None:
            owner[str(d["hwnd"]).upper()] = int(d["pid"]) & 0xFFFFFFFF
    faults = [x for x in hlrun.fault_dialogs(parsed) if is_game_fault(x)]
    own = [x for x in parsed if is_engine_error(x) and owner.get(str(x["hwnd"]).upper()) in pids]
    if faults:
        d = faults[0]
        rec["title"], rec["kind"] = d["title"], "Windows fault dialog"
        det = hlrun.button(d, "Details")
        if det:
            await box.cmd("UICLICK %d %d" % det)
            await asyncio.sleep(2.0)
            t2 = await read_dialogs(box)
            if t2:
                with open(os.path.join(out, "fault_wintext_2.txt"), "w") as f:
                    f.write(t2)
                again = [x for x in hlrun.fault_dialogs(hlrun.parse_wintext(t2)) if is_game_fault(x)]
                if again:
                    d = again[0]
            await shot("fault_2.png")
        details = max((c["text"] for c in d["controls"] if c["cls"].lower() == "edit"), key=len, default="")
        rec["details"] = details[:1200]
        rec["summary"] = hlrun.fault_summary(details)
        btn, label = hlrun.button(d, "Close"), "its Close button"
    elif own:
        d = own[0]
        rec["title"], rec["kind"] = d["title"], "Unreal's own Critical Error box"
        rec["details"] = " | ".join(c["text"] for c in d["controls"] if c["cls"].lower() == "static")[:1200]
        btn, label = hlrun.button(d, "OK"), "its OK button"
    else:
        rec["what"] = "the dialog is not unreal.exe's fault or error box (%s) - left alone" % ", ".join(
            repr(x["title"]) for x in parsed)[:200]
        return rec
    if not btn:
        rec["what"] = "no %s found - left alone" % label.replace("its ", "")
        return rec
    await box.cmd("UICLICK %d %d" % btn)
    rec["closed_with"] = label
    for _ in range(10):
        await asyncio.sleep(3)
        if not await game_pids(box):
            rec["exited"] = True
            break
    return rec


async def glreset(box):
    """glreset9x after a killed or faulted Glide game: its answer (OK... / FAIL...), or why there is none"""
    if not await box.exists(GLRESET):
        return "GLRESET9.EXE not on the box"
    await box.cmd("DELETE " + GLRESET_OUT)
    await box.cmd("LAUNCH " + GLRESET)
    for _ in range(20):
        await asyncio.sleep(1.5)
        t = await box.read(GLRESET_OUT)
        if t and t.decode("latin-1", "replace").startswith(("OK", "FAIL")):
            return t.decode("latin-1", "replace").strip()
    return "no verdict in 30 s"


async def kill(box):
    st, d = await box.cmd("PROCLIST")
    for p in v2run._procs(d):
        if str(p.get("name", "")).split("\\")[-1].upper() == IMAGE:
            await box.cmd("PROCKILL %d" % (int(p["pid"]) & 0xFFFFFFFF))


async def quit_game(box, res, out):
    """unreal.exe is still up at --timeout. Returns how it ended: 'console exit', 'exited', 'fault
    closed', 'killed', or 'left' (still running: a dialog is up that is not its fault or error box,
    WINLIST could not be read, or the close did not end it)"""
    pids = await game_pids(box)
    if not pids:
        return "exited"
    wl = await box.winlist()
    if wl and game_focused(wl, pids):
        for k in ("UIKEY TILDE", "UIKEY TEXT:exit", "UIKEY RETURN"):     # UE1's console, then its exit
            await box.cmd(k)
            await asyncio.sleep(1.5)
        for _ in range(10):
            await asyncio.sleep(3)
            if not await game_pids(box):
                return "console exit"
    else:
        res.setdefault("quit_focus", []).append(foreground_of(wl) if wl else None)
    pids = await game_pids(box)
    if not pids:
        return "exited"
    wl = await box.winlist()
    if wl is None:
        add_restore_error(res, "unreal.exe did not quit and WINLIST could not be read - left alone "
                               "(no kill without knowing that no dialog is up)")
        return "left"
    up = dialogs(wl)
    if up:
        res["dialogs_at_quit"] = up
        rec = await fault_close(box, out, pids, wl)
        res["fault_close"] = rec
        if rec.get("exited"):
            res["note"] = ("unreal.exe faulted and its %s was closed with %s: DirectSound may be "
                           "degraded until a reboot" % (rec.get("kind"), rec.get("closed_with")))
            return "fault closed"
        add_restore_error(res, "unreal.exe did not quit and a dialog is up (%s): %s - the box was "
                               "left as it is, it needs a person" % (
                                   ", ".join(repr(d["title"]) for d in up)[:200],
                                   rec.get("what") or "closing it did not end unreal.exe"))
        return "left"
    await kill(box)
    await asyncio.sleep(3)
    res["killed"] = True
    res["note"] = "unreal.exe had to be killed: DirectSound may be degraded until a reboot"
    if await game_pids(box):
        add_restore_error(res, "unreal.exe still running after a PROCKILL")
    return "killed"


def save(out, name, data):
    with open(os.path.join(out, name), "wb") as f:
        f.write(data)


def info(data):
    return None if data is None else {"size": len(data), "md5": md5(data)}


async def restore(box, res, sysdir, gd, items, keep, out):
    """put back what this run changed, each step guarded: an exception is a restore_error
    ("restore not verified: ..."), never a silent skip of the steps after it. Last, the window
    check (closes nothing): a window that is not the job's is a restore_error."""
    try:
        if await game_pids(box):
            add_restore_error(res, "unreal.exe still running - the game folder was left as it is")
            return
    except Exception as e:  # noqa: BLE001
        add_restore_error(res, "restore not verified: PROCLIST failed (%s) - nothing was put back" % e)
        return
    after = res.setdefault("system_after", {})
    for key, it in items.items():
        if not (it["deleted"] or it["written"]):
            continue
        here = sysdir + "\\" + key
        try:
            if it["written"]:
                await box.cmd("DELETE " + here)
            if it["before"] is not None:
                # the read-back below decides, and records what the box holds when it did not land
                await box.ok("UPLOAD " + sysdir + "\\" + it["name"], binary_payload=it["before"])
            back = await box.read(here)
            after[key] = info(back)
            if it["before"] is not None and (back is None or md5(back) != md5(it["before"])):
                add_restore_error(res, "the original System\\%s was NOT put back" % it["name"])
            if it["before"] is None and back is not None:
                add_restore_error(res, "System\\%s is still in the game folder" % key)
        except Exception as e:  # noqa: BLE001
            add_restore_error(res, "restore not verified: System\\%s (%s)" % (key, e))
    # User.ini: UE1 rewrites it at exit
    ui = res.setdefault("user_ini", {})
    try:
        path = sysdir + "\\" + (keep["user"]["name"] or "User.ini")
        cur = await box.read(path)
        was = keep["user"]["before"]
        ui["after_run"] = info(cur)
        if was is None:
            if cur is not None:
                await box.cmd("DELETE " + path)
                await gone_check(box, path)
                ui["deleted"] = True
        elif cur is None or md5(cur) != md5(was):
            if cur is not None:
                save(out, "User.ini.after_run.original", cur)
            await box.put(path, was)
            ui["put_back"] = True
        back = await box.read(path)
        ui["after"] = info(back)
        if (back is None) != (was is None) or (was is not None and md5(back) != md5(was)):
            add_restore_error(res, "System\\User.ini was NOT put back")
    except Exception as e:  # noqa: BLE001
        add_restore_error(res, "System\\User.ini was NOT put back (%s)" % e)
    # Running.ini: a crash or a kill leaves it, and it raises Recovery Mode at the next start
    ri = res.setdefault("running_ini", {})
    try:
        path = sysdir + "\\Running.ini"
        cur = await box.read(path)
        ri["after_run"] = info(cur)
        if cur is not None:
            save(out, "Running.ini.after_run.original", cur)
            await box.cmd("DELETE " + path)
            await gone_check(box, path)
            ri["deleted_after"] = True
            res.setdefault("notes", []).append(
                "unreal.exe left Running.ini (it did not exit cleanly): deleted, as the launcher does at "
                "every start - it would raise the Recovery Mode dialog")
    except Exception as e:  # noqa: BLE001
        add_restore_error(res, "restore not verified: Running.ini (%s)" % e)
    try:
        dfx = gd + "\\DESKFIX9.EXE"
        if await box.exists(dfx):
            await box.cmd("LAUNCH " + dfx)
            res["deskfix"] = True
    except Exception as e:  # noqa: BLE001
        add_restore_error(res, "restore not verified: DESKFIX9 (%s)" % e)
    res["dos_box_sweep"] = v2run.SWEEP_NOT_RUN
    try:
        st, d = await box.cmd("PROCLIST")
        if st == 0xFF:
            raise RuntimeError("PROCLIST -> %r" % d[:120])
        v = window_verdict(await box.winlist(), d)
        res["windows_after"] = v["windows"]
        res.setdefault("chat_client", {})["windows"] = [
            {k: w[k] for k in ("hwnd", "title", "class", "pid")} for w in v["windows"] if w["kind"] == "chat"]
        if v["job"]:
            res["dos_boxes_left"] = [w["title"] for w in v["job"]]
        if v["unreadable"]:
            add_restore_error(res, "restore not verified: %s after the run - a window a person opened "
                                   "would not be seen" % v["unreadable"])
        if v["foreign"]:
            res["windows_not_the_jobs"] = v["foreign"]
            add_restore_error(res, "a window this run did not open is up after it: %s - left alone, "
                                   "nothing closed (a person at the box, or a fault)" % windows_text(v["foreign"]))
    except Exception as e:  # noqa: BLE001
        add_restore_error(res, "restore not verified: the window check after the run failed (%s)" % e)


def parser(cls=argparse.ArgumentParser):
    ap = cls(prog="ue1run.py", description=__doc__.split("\n")[0])
    ap.add_argument("--host", required=True)
    ap.add_argument("--port", type=int, default=9898)
    ap.add_argument("--game-dir", default=GAME_DIR_DEFAULT, help="the UnrealGold tree (the game runs in its System)")
    ap.add_argument("--dll", required=True, metavar="FILE|stock",
                    help="FILE: our glide2x, copied in as System\\GLIDE2X.DLL; stock: 3dfx's kit in SYSTEM")
    ap.add_argument("--res", default="640x480", choices=sorted(TARGETS))
    ap.add_argument("--sound", required=True, choices=("on", "off"),
                    help="off: -nosound (no audio subsystem); on: Default.ini's Galaxy (DirectSound, 22050 Hz)")
    ap.add_argument("--vsync", default="off", choices=("off", "on"),
                    help="off (default, as [S2]): [GlideDrv.GlideRenderDevice] DisableVSync=True")
    ap.add_argument("--cycles", type=int, default=3, help="timedemo cycles, at least 2 (cycle 2 is [S2]'s)")
    ap.add_argument("--quiet-for", type=float, default=None,
                    help="seconds of silence after the LAUNCH (default 60 + 55 per cycle)")
    ap.add_argument("--poll", type=float, default=10.0)
    ap.add_argument("--timeout", type=float, default=None, help="seconds from the LAUNCH (default quiet + 300)")
    ap.add_argument("--env", action="append", default=[], metavar="NAME=VALUE",
                    help="set in the batch before the game (repeatable); the run is then not [S2]'s")
    ap.add_argument("--no-trace", action="store_true", help="no FX_V2_TRACE")
    ap.add_argument("--held-by", default=None, metavar="HOLDER",
                    help="a live deployhold by HOLDER is this run's (default: deployhold.py's CLI "
                         "holder; v2batch.py passes its own)")
    ap.add_argument("--label", default="ue1")
    return ap


class ArgProblem(ValueError):
    pass


class _CheckParser(argparse.ArgumentParser):
    def error(self, message):
        raise ArgProblem(message)


def arg_problems(argv):
    """why these arguments would not run, [] when they would (v2batch.py checks a plan's cells with
    it before anything on the box changes): ue1run's own parser, then static_problems"""
    try:
        a = parser(_CheckParser).parse_args(list(argv))
    except ArgProblem as e:
        return [str(e)]
    except SystemExit:
        return ["--help is not a run"]
    return static_problems(a)


def static_problems(a):
    """what can be judged from the arguments alone, every batch line and the LAUNCH line included"""
    bad = []
    if a.cycles < 2:
        bad.append("--cycles %d: cycle 2 is [S2]'s figure, so at least 2" % a.cycles)
    if a.poll <= 0:
        bad.append("--poll %s: seconds between polls, more than 0" % a.poll)
    env = []
    for kv in a.env:
        k, eq, v = kv.partition("=")
        if not eq or not ENV_NAME_RE.match(k) or not ENV_VALUE_RE.match(v):
            bad.append("--env %s: NAME=VALUE with a plain name and value (COMMAND.COM)" % kv)
        else:
            env.append((k, v))
    if a.dll != "stock":
        if not os.path.isfile(a.dll):
            bad.append("--dll %s: no such file (FILE or stock)" % a.dll)
        else:
            with open(a.dll, "rb") as f:
                data = f.read()
            if data[:2] != b"MZ" or glide_ident(data) is None:
                bad.append("--dll %s is not a glide2x.dll with a Glide version string: the banner the log "
                           "must show cannot be predicted" % a.dll)
    gd = a.game_dir.rstrip("\\")
    if not re.match(r"^[A-Za-z]:\\[^\\]", gd):
        bad.append("--game-dir %s: a drive and a folder (X:\\...)" % a.game_dir)
    else:
        bad += line_problems(bat_lines(gd, None if a.no_trace else WORK + "\\T.LOG", env, a.sound), launch_line())
    return bad


async def main(argv=None):
    a = parser().parse_args(argv)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = os.path.join(HERE, "results", "%s_%s" % (stamp, a.label))
    os.makedirs(out, exist_ok=True)
    gd = a.game_dir.rstrip("\\")
    sysdir = gd + "\\System"
    w, h = parse_res(a.res)
    quiet = a.quiet_for if a.quiet_for is not None else 60.0 + 55.0 * a.cycles
    timeout = a.timeout if a.timeout is not None else quiet + 300.0
    held_by = a.held_by or "deployhold.py (%s)" % os.environ.get("USER", "?")
    env = [tuple(kv.split("=", 1)) for kv in a.env if "=" in kv]      # the others: static_problems
    trace = None if a.no_trace else WORK + "\\T.LOG"
    res = {"label": a.label, "host": a.host, "port": a.port, "when": stamp, "game_dir": gd,
           "arm": "stock" if a.dll == "stock" else "ours", "sound": a.sound, "vsync": a.vsync, "res": a.res,
           "cycles_asked": a.cycles, "env": dict(env), "trace": trace, "quiet_for": quiet, "timeout": timeout,
           "renderer": None, "gl_driver": None, "launched": False, "accepted": False, "fps": None,
           "cycle2_fps": None, "target_fps": TARGETS[a.res], "target_source": TARGET_SOURCE,
           "unverified": []}
    c = None
    began = False         # nothing on the box was changed before this turns True
    launched = False
    chat = {}
    box = None
    items = {}            # System\<key>: {"name", "before", "deleted", "written"} - what the run set aside or wrote
    keep = {"user": {"name": None, "before": None}}
    rc = 1
    try:
        bad = static_problems(a)
        ours = None
        if not bad and a.dll != "stock":
            with open(a.dll, "rb") as f:
                ours = f.read()
        if bad:
            raise Refused("before anything on the box changed: " + "; ".join(bad))
        lines = bat_lines(gd, trace, env, a.sound)
        bat = ("\r\n".join(lines) + "\r\n").encode("ascii")
        res["bat"] = lines

        c = await connect(a.host, a.port)
        box = Box(c)
        res["hwprofile"] = json.loads(await box.ok("HWPROFILE"))
        # the box's holds and state, read-only: a refusal here changes nothing
        hold, none = deployhold.read(a.host, HOLD_DIR)
        res["deployhold"] = {"by": hold.get("by"), "until": hold.get("until_text"), "why": hold.get("why")} \
            if hold else {"none": none}
        if hold and hold.get("by") != held_by:
            raise Refused("%s is held by %s until %s (%s) - not this run's (%s): another job may be using "
                          "the box; nothing changed" % (a.host, hold.get("by"), hold.get("until_text"),
                                                        hold.get("why"), held_by))
        if not hold:
            res["unverified"].append("!!! no deployhold on %s (%s): retro-autodeploy could start a GAMESYNC "
                                     "during the run - run it from a v2batch.py plan, or under "
                                     "deployhold.py hold %s 60 <why>" % (a.host, none, a.host))
        st, d = await box.cmd("GAMESYNC STATUS")
        try:
            gs = json.loads(d) if st != 0xFF else None
        except ValueError:
            gs = None
        res["gamesync"] = gs
        if not isinstance(gs, dict) or gs.get("state") in (None, "unknown"):
            raise Refused("GAMESYNC STATUS could not be read (%r) - not timing under a sync it cannot see"
                          % (d[:120] if isinstance(d, (bytes, str)) else d,))
        if gs.get("state") in ("sizing", "copying"):
            raise Refused("GAMESYNC is %s (%s) - not timing under it" % (gs.get("state"), gs.get("current_title")))
        st, d = await box.cmd("PROCLIST")
        if st == 0xFF:
            raise RuntimeError("PROCLIST -> %r" % d[:120])
        chat = chat_client(d)
        res["chat_client"] = dict(chat, image=v2run.CHAT_IMAGE, left_running=True, why=v2run.CHAT_WHY)
        print("%s %s" % (v2run.CHAT_IMAGE, "runs (pid %s): %s" % (", ".join(map(str, chat["pids"])), v2run.CHAT_WHY)
                         if chat["running"] else "is not running"), flush=True)
        if any(str(p.get("name", "")).split("\\")[-1].upper() == IMAGE for p in v2run._procs(d)):
            raise Refused("unreal.exe is already running on the box - nothing changed, no second started")
        pre = window_verdict(await box.winlist(), d)
        res["windows_before"] = pre["windows"]
        if pre["unreadable"] or pre["foreign"]:
            raise Refused("before the launch, with nothing on the box changed: %s" % (
                "%s - a window a person opened would not be seen" % pre["unreadable"] if pre["unreadable"] else
                "a window this run did not open is up: %s - a person at the box, or a fault; nothing "
                "closed" % windows_text(pre["foreign"])))
        have = await listing(box, sysdir)
        if not have:
            raise Refused("%s lists nothing (DIRLIST answers an empty list for a folder that is not "
                          "there) - not an UnrealGold tree" % sysdir)
        missing = [n for n in ("Unreal.exe", "GlideDrv.dll", "Default.ini") if n.lower() not in have]
        if missing:
            raise Refused("%s has no %s - not an UnrealGold tree" % (sysdir, ", ".join(missing)))
        default_ini = await box.read(sysdir + "\\" + have["default.ini"])
        if default_ini is None:
            raise Refused("System\\Default.ini could not be read")
        save(out, "Default.ini.original", default_ini)
        res["default_ini"] = dict(info(default_ini), library=md5(default_ini) == DEFAULT_INI_MD5)
        if md5(default_ini) != DEFAULT_INI_MD5:
            res["unverified"].append("!!! the box's Default.ini (md5 %s) is not the library's (%s): the run's "
                                     "settings are that file's" % (md5(default_ini), DEFAULT_INI_MD5))
        fr = ini_values(default_ini).get("firstrun", {}).get("firstrun", "")
        if not fr.isdigit() or int(fr) < FIRST_RUN:
            raise Refused("Default.ini's [FirstRun] FirstRun is %r: below %d Unreal.exe shows its first-run "
                          "dialogs and changes the settings" % (fr, FIRST_RUN))
        ini, changes = run_ini(default_ini, w, h, a.vsync)
        res["run_ini"] = {"name": RUN_INI, "changes": changes, "md5": md5(ini)}
        save(out, "run_ini.ini", ini)
        xf = exec_file(a.cycles)
        res["exec_file"] = {"name": EXEC_FILE, "text": xf.decode("ascii").strip()}
        # the arm's Glide and the banner it must print
        if ours is not None:
            g2 = ours
            res["glide"] = {"glide2x.dll": "%s md5 %s" % (os.path.basename(a.dll), md5(ours))}
        else:
            g2 = await box.read(SYSTEM_GLIDE2X)
            if g2 is None:
                raise Refused("the stock arm runs on %s, which could not be read" % SYSTEM_GLIDE2X)
            res["glide"] = {"glide2x.dll": "stock (SYSTEM)"}
        res["glide2x_md5"] = md5(g2)
        res["glide2x_is_kit"] = md5(g2) == KIT_MD5
        res["banner_expected"] = glide_ident(g2)
        if res["banner_expected"] is None:
            raise Refused("the arm's glide2x.dll carries no Glide version string: its banner cannot be predicted")
        if ours is None and not res["glide2x_is_kit"]:
            res["unverified"].append("!!! %s is md5 %s, not 3dfx's 3.02.02 kit (%s)" % (
                SYSTEM_GLIDE2X, md5(g2), KIT_MD5))
        # everything the run will change, read first (a file that cannot be read is not touched)
        for key in SET_ASIDE + (RUN_INI, EXEC_FILE):
            name = have.get(key.lower())
            before = None
            if name:
                before = await box.read(sysdir + "\\" + name)
                if before is None:
                    raise Refused("System\\%s exists but could not be read - not touching it" % name)
                save(out, key + ".original", before)
            items[key] = {"name": name or key, "before": before, "deleted": False, "written": False}
        res["system_before"] = {k: info(it["before"]) for k, it in items.items()}
        extra = {}
        for key in ("User.ini", "Running.ini", "Unreal.log"):
            name = have.get(key.lower())
            if name:
                b = await box.read(sysdir + "\\" + name)
                if b is None:
                    raise Refused("System\\%s exists but could not be read - not touching it" % name)
                save(out, key + ".original", b)
                extra[key] = (name, b)
        keep["user"] = {"name": extra.get("User.ini", (None, None))[0], "before": extra.get("User.ini", (None, None))[1]}
        res["user_ini"] = {"before": info(keep["user"]["before"])}
        res["running_ini"] = {"before": info(extra.get("Running.ini", (None, None))[1])}
        res["unreal_log_before"] = info(extra.get("Unreal.log", (None, None))[1])

        began = True      # ---- from here the box changes; the finally puts it back ----
        await box.cmd("MKDIR " + WORK)
        if trace:
            await box.cmd("DELETE " + trace)
            await gone_check(box, trace)
        for key in ("Running.ini", "Unreal.log"):
            if key in extra:
                path = sysdir + "\\" + extra[key][0]
                await box.ok("DELETE " + path)
                await gone_check(box, path)
                if key == "Running.ini":
                    res["running_ini"]["deleted_before"] = True
        for key in SET_ASIDE:
            it = items[key]
            if it["before"] is not None:
                path = sysdir + "\\" + it["name"]
                it["deleted"] = True
                await box.ok("DELETE " + path)
                await gone_check(box, path)
        if ours is not None:
            items["GLIDE2X.DLL"]["written"] = True
            await box.put(sysdir + "\\GLIDE2X.DLL", ours)
        for key, data in ((RUN_INI, ini), (EXEC_FILE, xf)):
            items[key]["written"] = True
            if items[key]["before"] is not None:
                await box.cmd("DELETE " + sysdir + "\\" + items[key]["name"])
            await box.put(sysdir + "\\" + key, data)
        await box.put(WORK + "\\RUN.BAT", bat)
        res["dialogs_before"] = await box.winlist_dialogs()
        t0 = now()
        await box.ok(launch_line())
        launched = True
        res["launched"] = True

        # the quiet window: nothing is sent while the game loads and the flyby runs
        await close(c)
        c, box = None, None
        await asyncio.sleep(max(0.0, quiet))
        c = await connect(a.host, a.port, tries=6, wait=20.0)
        box = Box(c)
        contacts = [round(now() - t0, 1)]
        gone_at = None
        while True:
            pids = await game_pids(box)
            contacts.append(round(now() - t0, 1))
            if not pids:
                gone_at = contacts[-1]
                break
            if now() - t0 >= timeout:
                break
            await asyncio.sleep(a.poll)
        res["contacts_s"] = contacts
        res["gone_at_s"] = gone_at
        if gone_at is not None:
            res["quit"] = "exited"
        else:
            res["quit"] = await quit_game(box, res, out)
            if res["quit"] in ("killed", "fault closed"):
                res["glreset"] = await glreset(box)
                if not res["glreset"].startswith("OK"):
                    add_restore_error(res, "glreset9x after the %s: %s" % (
                        "kill" if res["quit"] == "killed" else "fault", res["glreset"]))
        await asyncio.sleep(3)
        res["dialogs_after"] = await box.winlist_dialogs()
        left_open = dialog_checks(res["dialogs_before"], res["dialogs_after"])

        # the log, the trace, the run ini as the engine left it: DOWNLOAD only
        refusals = []
        log = await box.read(sysdir + "\\Unreal.log")
        if log is None:
            refusals.append("no System\\Unreal.log after the run")
        else:
            save(out, "Unreal.log", log)
        p = parse_log(log.decode("latin-1", "replace") if log else "")
        res["log"] = {k: p[k] for k in ("version", "command_line", "os", "cpu_mhz", "cpu_features", "maps",
                                        "game_classes", "flyby_path", "execed", "glide", "glide_info",
                                        "sst_open", "fallbacks", "galaxy", "startup_s", "exit_requested",
                                        "crash")}
        res["cycles"] = p["cycles"]
        res["renderer"] = next((b[:-4] for b in p["bound"] if b.lower() in RENDER_DLLS), None)
        if log is not None:
            refusals += log_refusals(p, {"res": a.res, "sound": a.sound, "banner": res["banner_expected"],
                                         "cycles": a.cycles})
        if res["quit"] != "exited":
            refusals.append("unreal.exe did not end by the timedemo's own exit (quit: %s)" % res["quit"])
        refusals += [x.lstrip("! ") for x in left_open]
        tr = await box.read(trace) if trace else None
        if tr is not None:
            save(out, "trace.log", tr)
            res["trace_lines"] = tr.decode("latin-1", "replace").count("\n")
            res["wedged"] = [x for x in tr.decode("latin-1", "replace").splitlines() if "WEDGED" in x]
        g = p["galaxy"]
        if a.sound == "on" and g["using"] and g["using"] != "DirectSound":
            res["unverified"].append("!!! Galaxy is using %s, not DirectSound" % g["using"])
        if ours is None and tr is not None:
            refusals.append("the stock arm wrote %s: our fork's Glide ran, not 3dfx's kit" % trace)
        if ours is not None and trace and tr is None:
            res["unverified"].append("!!! our glide2x.dll was staged and no trace came back (%s)" % trace)
        after_ini = await box.read(sysdir + "\\" + RUN_INI)
        if after_ini is not None:
            save(out, "run_ini.after.ini", after_ini)
            av = ini_values(after_ini)
            for ch in changes:
                got = av.get(ch["section"].lower(), {}).get(ch["key"].lower())
                if got is not None and got.lower() != ch["value"].lower():
                    res["unverified"].append("!!! the engine wrote %s %s=%s back to the run ini (the run set %s)"
                                             % (ch["section"], ch["key"], got, ch["value"]))
        inside, warm = contacts_inside(contacts, p)
        res["contacts_inside_cycles"], res["contacts_inside_warm"] = inside, warm
        if warm:
            res["unverified"].append("!!! %d agent contact(s) may have landed inside the warm cycles: %s s after "
                                     "the launch (--quiet-for %s)" % (len(warm), ", ".join(map(str, warm)), quiet))
        res["refusals"] = refusals
        res["accepted"] = not refusals
        two = [x for x in p["cycles"] if x["n"] == 2]
        res["warm"] = warm_of(p["cycles"])
        if res["accepted"] and two:
            res["cycle2_fps"] = res["fps"] = two[0]["fps"]
            res["gap_fps"] = round(two[0]["fps"] - TARGETS[a.res], 3)
            res["gap_pct"] = round(100.0 * (two[0]["fps"] - TARGETS[a.res]) / TARGETS[a.res], 1)
        else:
            res["error"] = "not accepted: " + "; ".join(refusals)
        res["mode_ran"] = a.res if res["accepted"] else None
        res["period_comparable"] = period_check(res)
        rc = 0 if res["accepted"] else 4
    except Refused as e:
        res["refused"] = str(e)
        rc = 3
    except Exception as e:  # noqa: BLE001 - written to results.json; the finally still puts the box back
        res["error"] = "%s: %s" % (type(e).__name__, e)
        rc = 1
    finally:
        try:
            if began:
                if box is None:
                    try:
                        c = await connect(a.host, a.port, tries=3, wait=20.0)
                        box = Box(c)
                    except Exception as e:  # noqa: BLE001
                        add_restore_error(res, "restore not verified: the box did not answer after the run (%s)" % e)
                if box is not None:
                    await restore(box, res, sysdir, gd, items, keep, out)
                    await chat_after(box, res, chat)
        finally:
            await close(c)
            if rc == 0 and res.get("restore_error"):
                rc = 5
            res["exit"] = rc
            with open(os.path.join(out, "results.json"), "w") as f:
                json.dump(res, f, indent=2)
    print(json.dumps({k: v for k, v in res.items() if k not in ("hwprofile", "windows_before", "windows_after")},
                     indent=1))
    for line in res.get("unverified") or []:
        print(line)
    if res.get("refused"):
        print("REFUSED:", res["refused"])
    for line in res.get("refusals") or []:
        print("NOT ACCEPTED:", line)
    if res.get("restore_error"):
        print("!!! THE BOX WAS NOT PUT BACK: %s" % res["restore_error"])
    if res.get("cycle2_fps") is not None:
        print("cycle 2: %.2f fps at %s, %s Glide, sound %s; [S2] %.2f (gap %+.2f fps, %+.1f %%)" % (
            res["cycle2_fps"], a.res, res["arm"], a.sound, TARGETS[a.res], res["gap_fps"], res["gap_pct"]))
    print("results:", out)
    return rc


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
