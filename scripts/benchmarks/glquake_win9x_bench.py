#!/usr/bin/env python3
"""GLQuake timedemo benchmark for a Win9x box driven through the retro agent.

Written for .243 (Win98 SE, Pentium 166 without MMX, Voodoo 2 12 MB) on
2026-09-25, where GLQuake runs from C:\\GAMES\\Quake1\\VOODOO over the Quake II
3.20 3dfx MiniGL. v56k_bench.py is the XP/Voodoo 5 harness and assumes cmd.exe;
this one only uses agent-internal commands plus LAUNCH, because on a
single-threaded 9x agent EXEC of a shell is the pattern that has killed it.

One timedemo per launch. The result is read from GLQuake's own console log
(-condebug -> id1\\qconsole.log), never inferred from timing:
    "969 frames  22.4 seconds  43.3 fps"
After the timedemo, quake.rc's demo loop plays the next demo, so the console
must be opened (TILDE) before `quit` + Enter ends it cleanly
(a force-kill of a fullscreen Glide app can leave the desktop unpainted; the
DESKFIX9 helper repaints it at the end regardless).

Quiesce: retro_chat.exe (the local chat client, three 1 s pollers on 9x) is
stopped for the run and restarted afterwards. Everything else that ran is
recorded in the result so a reader can judge the box state.

    python3 scripts/benchmarks/glquake_win9x_bench.py --host 192.168.1.243
"""
import argparse
import asyncio
import datetime
import json
import os
import re
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, REPO)
from client.retro_protocol import RetroConnection  # noqa: E402
sys.path.insert(0, os.path.join(REPO, "scripts", "fleet"))
import win9xclose  # noqa: E402

# GLQuake 1.08 prints TWO spaces between the fields ("969 frames  22.4 seconds
# 43.3 fps") - a single-space pattern missed a finished run on 2026-09-25.
# Rows go in the V5 6000 campaign's CSV format (v56k_bench.CSV_COLS), so every
# score on the fleet reads the same way and the same tools can load it.
def _bench():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "v56k_bench", os.path.join(os.path.dirname(os.path.abspath(__file__)), "v56k_bench.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _csv_cols():
    return _bench().CSV_COLS


def append_csv(path, rows):
    """Append rows (dicts keyed by CSV_COLS) to results.csv, header on create.
    An existing file whose header predates a CSV_COLS change is migrated
    first (v56k_bench.migrate_header): appended under the OLD header, every
    field after a new column would shift by one in a well-formed file."""
    import csv
    from pathlib import Path
    m = _bench()
    cols = m.CSV_COLS
    os.makedirs(os.path.dirname(path), exist_ok=True)
    new = not os.path.exists(path)
    if not new:
        m.migrate_header(Path(path))
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        if new:
            w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in cols})


FPS_RE = re.compile(r"(\d+) frames\s+([\d.]+) seconds\s+([\d.]+) fps")
SECRET = os.environ.get("RETRO_AGENT_SECRET", "retro-agent-secret")


def names(proclist_json):
    return [p["name"].split("\\")[-1].upper() for p in json.loads(proclist_json)]


async def cmd(c, text, **kw):
    st, d = await c.send_command(text, **kw)
    return st, d


async def running(c, image):
    st, d = await cmd(c, "PROCLIST")
    return image.upper() in names(d)


async def kill_image(c, image):
    st, d = await cmd(c, "PROCLIST")
    for p in json.loads(d):
        if p["name"].split("\\")[-1].upper() == image.upper():
            await cmd(c, "PROCKILL %d" % p["pid"])


# --stage NAME=FILE (2026-12-21): a file beside the exe for this invocation only - another 3dfx
# MiniGL as VOODOO\OPENGL32.DLL, say. The file already there is read first and kept OUTSIDE the
# repo (KEEP_DIR: it is usually a vendor binary, and the results folder is committed), the staged
# bytes are read back before any run, and the original is put back - and read back - in a finally,
# whatever the runs did. An unreadable original stops the run before anything is touched.
STAGE_NAME_RE = re.compile(r"^[A-Za-z0-9_]{1,8}\.[Dd][Ll][Ll]$")
KEEP_DIR = os.path.expanduser(os.path.join("~", ".retro-fleet", "v2-evidence", "rollback"))


def parse_stage(spec):
    """(NAME upper-cased, bytes, local path) for one --stage NAME=FILE."""
    if "=" not in spec:
        raise ValueError("--stage wants NAME=FILE, not %r" % spec)
    name, path = spec.split("=", 1)
    if not STAGE_NAME_RE.match(name):
        raise ValueError("--stage name %r: an 8.3 .dll name beside the exe" % name)
    with open(path, "rb") as f:
        data = f.read()
    if data[:2] != b"MZ":
        raise ValueError("%s is not a DLL (no MZ header)" % path)
    return name.upper(), data, path


def _md5(b):
    import hashlib
    return hashlib.md5(b).hexdigest()


async def read_file(c, path):
    st, d = await cmd(c, "DOWNLOAD " + path)
    if st == 1 or (st == 0 and d and not d.startswith(b"ERR")):
        return d
    return None


async def exists(c, path):
    folder, name = path.rsplit("\\", 1)
    st, d = await cmd(c, "DIRLIST " + folder)
    try:
        j = json.loads(d)
    except (ValueError, TypeError):
        raise RuntimeError("DIRLIST %s did not answer JSON - cannot tell whether %s is there" % (folder, name))
    ents = j.get("entries", []) if isinstance(j, dict) else j
    return any(str(e.get("name", "")).upper() == name.upper() for e in ents)


async def stage_files(c, exedir, stages, done, keep_dir=None, host="box"):
    """Stage every (NAME, bytes, path) beside the exe. Each file is appended to the CALLER's list
    `done` - (remote path, original bytes or None, before {size, md5} or None) - before it is
    touched, so restore_files(done) puts back everything that was touched even when this raises
    part-way through."""
    keep_dir = keep_dir or os.path.join(KEEP_DIR, host)
    for name, data, path in stages:
        here = exedir + "\\" + name
        old = None
        if await exists(c, here):
            old = await read_file(c, here)
            if old is None:
                raise RuntimeError("%s exists but could not be read - not touching it" % here)
            os.makedirs(keep_dir, exist_ok=True)
            keep = os.path.join(keep_dir, "%s_%s" % (name, _md5(old)))
            if not os.path.exists(keep):
                with open(keep, "wb") as f:
                    f.write(old)
        done.append((here, old, {"size": len(old), "md5": _md5(old)} if old is not None else None))
        if old is not None:
            await cmd(c, "DELETE " + here)
            if await exists(c, here):
                raise RuntimeError("%s could not be deleted" % here)
        await cmd(c, "UPLOAD " + here, binary_payload=data)
        back = await read_file(c, here)
        if back is None or _md5(back) != _md5(data):
            raise RuntimeError("%s did not read back as %s (%s) - not run"
                               % (here, path, _md5(back)[:8] if back else "unreadable"))
    return done


async def restore_files(c, done):
    """Put every original back (or remove a file that was not there) and read it back.
    Returns {remote path: {"after": md5 or "absent", "ok": bool}}."""
    out = {}
    for here, old, _before in reversed(done):
        try:
            await cmd(c, "DELETE " + here)
            if old is not None:
                await cmd(c, "UPLOAD " + here, binary_payload=old)
                back = await read_file(c, here)
                ok = back is not None and _md5(back) == _md5(old)
                out[here] = {"after": _md5(back) if back else "unreadable", "ok": ok}
            else:
                gone = not await exists(c, here)
                out[here] = {"after": "absent" if gone else "still there", "ok": gone}
        except Exception as e:  # noqa: BLE001 - every file gets its attempt; the banner says it
            out[here] = {"after": "error: %s" % e, "ok": False}
        if not out[here]["ok"]:
            print("!" * 72 + "\n!!! %s WAS NOT PUT BACK (%s) - the box is not as found\n" % (here, out[here]["after"])
                  + "!" * 72, flush=True)
    return out


def renderer_check(expect, renderer):
    """None, or why a run with --expect-renderer cannot count."""
    if not expect:
        return None
    if renderer is None:
        return "no GL_RENDERER line in qconsole.log - which driver drew is unknown"
    if not renderer.startswith(expect):
        return "GL_RENDERER is %r, not %r - another driver drew this run" % (renderer, expect)
    return None


async def one_run(c, a, w, h, demo):
    base = a.basedir.rstrip("\\")
    image = a.exe.replace("/", "\\").split("\\")[-1].upper()   # GLQUAKE.EXE, WINQUAKE.EXE ...
    log = base + "\\%s\\QCONSOLE.LOG" % getattr(a, "gamedir", "ID1")
    await cmd(c, "DELETE " + log)
    extra = getattr(a, "game_args", "")
    line = ("LAUNCH %s\\%s -basedir %s -width %d -height %d -bpp %d%s -condebug +timedemo %s"
            % (base, a.exe, base, w, h, a.bpp, (" " + extra) if extra else "", demo))
    t0 = time.time()
    st, d = await cmd(c, line)
    if st != 0:
        # Carry the cell: the CSV and the summary are keyed on it, and a bare
        # {"error"} used to raise KeyError there and lose EVERY run's result.
        return {"demo": demo, "asked": "%dx%dx%d" % (w, h, a.bpp),
                "error": "LAUNCH failed: " + d.decode("ascii", "replace")}
    text, m = "", None
    while time.time() - t0 < a.timeout:
        await asyncio.sleep(a.poll)
        st, d = await cmd(c, "DOWNLOAD " + log)
        if st == 1 or (st == 0 and d and not d.startswith(b"ERR")):
            text = d.decode("latin-1", "replace")
            m = FPS_RE.search(text)
            if m:
                break
    renderer = re.search(r"GL_RENDERER: (.*)", text)
    mode = re.search(r"(\d+)x(\d+)x?(\d+)? ?(?:fullscreen)?", text)
    res = {"demo": demo, "asked": "%dx%dx%d" % (w, h, a.bpp),
           "renderer": renderer.group(1).strip() if renderer else None,
           "wall_s": round(time.time() - t0, 1)}
    if m:
        res.update(frames=int(m.group(1)), seconds=float(m.group(2)), fps=float(m.group(3)))
    else:
        res["error"] = "no timedemo line in qconsole.log within %ds" % a.timeout
        res["log_tail"] = text[-600:]
    unproven = renderer_check(getattr(a, "expect_renderer", None), res["renderer"])
    if unproven and "error" not in res:
        res["error"] = unproven         # a number from an unknown driver is not a result
    # Leave cleanly. After a timedemo quake.rc's demo loop plays the next demo,
    # so TILDE opens the console and `quit` from the console exits at once. If
    # nothing was playing, TILDE opened the main menu instead: ESCAPE drops back
    # to the console and the second attempt types into it.
    await asyncio.sleep(5)
    for attempt, keys in enumerate((("UIKEY TILDE", "UIKEY TEXT:quit", "UIKEY RETURN"),
                                    ("UIKEY ESCAPE", "UIKEY TEXT:quit", "UIKEY RETURN"))):
        for k in keys:
            await cmd(c, k)
            await asyncio.sleep(1.5)
        for _ in range(8):
            await asyncio.sleep(2)
            if not await running(c, image):
                break
        else:
            continue
        break
    else:
        await kill_image(c, image)
        res["note"] = "had to be killed"
    await asyncio.sleep(a.settle)
    return res


# ---------------------------------------------------------------- Quake II
# The V5 6000 campaign's method (v56k_bench.Quake2), so the numbers are made
# the same way: a per-run bench.cfg (timedemo 1, swapinterval 0, and a
# nextserver that quits after the demo) and a fleetres.cfg carrying the
# renderer, because the staged autoexec.cfg execs fleetres.cfg LAST.
Q2_FPS_RE = re.compile(r"(\d+) frames, ([\d.]+) seconds: ([\d.]+) fps")
Q2_MODES = {(320, 240): 0, (400, 300): 1, (512, 384): 2, (640, 480): 3,
            (800, 600): 4, (960, 720): 5, (1024, 768): 6}


Q2_WORK = "C:\\Q2B"   # on the box: the batch Quake II starts from

# What each gl_driver prints as GL_RENDERER (W98BUILD VM and .243, 2026-12-19/20). 3dfxgl names
# two MiniGL builds: the library's Quake II trees carry 1.48 ("Voodoo^2(tm)", Kingpin's) since
# 2026-12-21, and the 3.20 media's own build says "Voodoo(tm)". Either is 3dfx's MiniGL; the
# check is that the MiniGL drew - not 3dfx's ICD, not the system opengl32.
Q2_RENDERER_OF = {"3dfxgl": ("3Dfx Interactive Voodoo^2(tm)", "3Dfx Interactive Voodoo(tm)"),
                  "3dfxvgl": ("3Dfx/Voodoo2/",)}


def q2_game_args(ref, gl_driver, mode, cvars):
    """quake2.exe's command line. The renderer's cvars are EARLY +sets: Quake II applies those after
    config.cfg and before VID_Init loads the renderer. autoexec.cfg - and the fleetres.cfg it execs -
    runs after VID_Init, and config.cfg is saved at every clean quit, so a gl_driver set only in
    fleetres.cfg loses to the PREVIOUS run's, silently: a gl_driver change on its own restarts
    nothing (a vid_ref or gl_mode change does). Measured in the W98BUILD VM 2026-12-20
    (voodoo-cleanroom/voodoo2/results/20261220-093637_vm-repro-latedriver: asked 3dfxgl, drew
    3dfxvgl; tests/python/test_v2run_proves_its_driver.py). logfile is early too, so qconsole.log
    holds the GL_RENDERER line. --cvar values follow: Quake II runs S_Init (s_khz, s_initsound, ...)
    before autoexec.cfg too (measured on .243 2026-12-05)."""
    if ref == "soft":
        r = "+set vid_ref soft +set sw_mode %d" % mode
    else:
        r = "+set vid_ref gl +set gl_driver %s +set gl_mode %d" % (gl_driver, mode)
    return ("+set logfile 2 %s +exec bench.cfg" % r) + "".join(" +set %s %s" % kv for kv in cvars)


def q2_run_bat(base, args):
    """The batch Quake II starts from (COMMAND.COM dialect: the drive on its own line, no cd /d).
    It cds into the game folder, so the line needs no +set basedir - which is what leaves room for
    the renderer's +sets inside COMMAND.COM's 127 characters. A longer line is cut, silently."""
    game = "quake2.exe " + args
    if len(game) > 126:
        raise ValueError("the game line is %d characters; COMMAND.COM keeps 127 (%s)" % (len(game), game))
    return "\r\n".join(["@echo off", "rem written per run by glquake_win9x_bench.py",
                         base[:2], "cd %s" % (base[2:] or "\\"), game, ""]).encode("ascii")


def q2_renderer_check(ref, gl_driver, renderer):
    """What the run cannot prove about the driver that drew it - None when it can."""
    if ref != "gl":
        return None
    if renderer is None:
        return "no GL_RENDERER line in qconsole.log - which driver drew is unknown"
    want = Q2_RENDERER_OF.get(gl_driver)
    if want and not renderer.startswith(want):
        return "GL_RENDERER is %r, not %s's (%s) - another driver drew this run" % (
            renderer, gl_driver, " or ".join(want))
    return None


def q2_bench_cfg(demo):
    """The per-run baseq2\\bench.cfg. nextserver goes AFTER demomap: SV_Map sets it to "" for
    a map name without '+', so a value set before is gone by the demo's end - the game then runs
    killserver and sits at its console, which read as a hang on exit until 2026-12-20
    (tests/python/test_q2_bench_nextserver.py)."""
    return "\r\n".join(["// written per run by glquake_win9x_bench.py",
                        # also an early +set on the command line (q2_game_args),
                        # which is what catches the GL_RENDERER line
                        'set logfile "2"',
                        'set cl_maxfps "1000"', 'set gl_swapinterval "0"',
                        'set timedemo "1"', "demomap %s.dm2" % demo,
                        'set nextserver "quit"', ""]).encode("ascii")


async def one_run_q2(c, a, w, h, demo):
    base = a.basedir.rstrip("\\")
    log = base + "\\baseq2\\qconsole.log"
    mode = Q2_MODES[(w, h)]
    bench = q2_bench_cfg(demo)
    if a.ref == "soft":
        # ref_soft: DirectDraw, its own mode cvar; no gl_driver, no MiniGL
        fleetres = "\r\n".join(["// written per run by glquake_win9x_bench.py (the launcher rewrites it)",
                                  'set vid_ref "soft"', 'set sw_mode "%d"' % mode,
                                  'set vid_fullscreen "1"', ""]).encode("ascii")
    else:
        fleetres = "\r\n".join(["// written per run by glquake_win9x_bench.py (the launcher rewrites it)",
                                  'set vid_ref "gl"', 'set gl_driver "%s"' % a.gl_driver,
                                  'set gl_mode "%d"' % mode, 'set vid_fullscreen "1"', ""]).encode("ascii")
    await cmd(c, "DELETE " + log)
    await cmd(c, "UPLOAD %s\\baseq2\\bench.cfg" % base, binary_payload=bench)
    await cmd(c, "UPLOAD %s\\baseq2\\fleetres.cfg" % base, binary_payload=fleetres)
    # The renderer and --cvar are EARLY +sets on the game's command line (q2_game_args), started
    # from a batch that cds into the tree: on Win9x, agent 1.89.1+ gives a LAUNCH child its own
    # console and Windows then REFUSES a line over 127 characters (CreateProcess error 31,
    # measured on .243 2026-09-28), which a LAUNCH of quake2.exe with +set basedir and the
    # renderer's +sets would be. fleetres.cfg (above) stays for the launcher's other settings.
    try:
        bat = q2_run_bat(base, q2_game_args(a.ref, a.gl_driver, mode, getattr(a, "cvars", ())))
    except ValueError as e:
        return {"demo": demo, "asked": "%dx%dx16" % (w, h), "error": str(e)}
    await cmd(c, "MKDIR " + Q2_WORK)
    await cmd(c, "UPLOAD %s\\RUN.BAT" % Q2_WORK, binary_payload=bat)
    line = r"LAUNCH C:\WINDOWS\COMMAND.COM /E:4096 /C %s\RUN.BAT" % Q2_WORK
    t0 = time.time()
    st, d = await cmd(c, line)
    if st != 0:
        return {"demo": demo, "asked": "%dx%dx16" % (w, h),
                "error": "LAUNCH failed: " + d.decode("ascii", "replace")}
    text, m = "", None
    while time.time() - t0 < a.timeout:
        await asyncio.sleep(a.poll)
        st, d = await cmd(c, "DOWNLOAD " + log)
        if st == 1 or (st == 0 and d and not d.startswith(b"ERR")):
            text = d.decode("latin-1", "replace")
            m = Q2_FPS_RE.search(text)
            if m:
                break
    modes = re.findall(r"setting mode \d+:\s*(\d+)\s+(\d+)", text)
    ren = re.search(r"GL_RENDERER: (.*)", text)
    res = {"demo": demo, "asked": "%dx%dx16" % (w, h), "renderer": ren.group(1).strip() if ren else None,
           "mode_ran": "%sx%s" % modes[-1] if modes else None, "wall_s": round(time.time() - t0, 1)}
    unproven = q2_renderer_check(a.ref, a.gl_driver, res["renderer"])
    if m:
        res.update(frames=int(m.group(1)), seconds=float(m.group(2)), fps=float(m.group(3)))
        if modes and modes[-1] != (str(w), str(h)):
            res["error"] = "asked %dx%d, the timedemo ran at %sx%s" % (w, h, modes[-1][0], modes[-1][1])
    else:
        res["error"] = "no timedemo line in qconsole.log within %ds" % a.timeout
        res["log_tail"] = text[-600:]
    if unproven and "error" not in res:
        res["error"] = unproven         # a number from an unknown driver is not a result
    # it quits itself (nextserver); make sure
    for _ in range(15):
        await asyncio.sleep(2)
        if not await running(c, "QUAKE2.EXE"):
            break
    else:
        # a disconnected client's console is already open: type quit there first. TILDE on a
        # disconnected client runs "d1" (the demo loop) rather than opening the console.
        for keys in (("UIKEY TEXT:quit", "UIKEY RETURN"),
                     ("UIKEY TILDE", "UIKEY TEXT:quit", "UIKEY RETURN")):
            for k in keys:
                await cmd(c, k)
                await asyncio.sleep(1.5)
            await asyncio.sleep(4)
            if not await running(c, "QUAKE2.EXE"):
                break
        if await running(c, "QUAKE2.EXE"):
            await kill_image(c, "QUAKE2.EXE")
            res["note"] = "had to be killed"
    await asyncio.sleep(a.settle)
    return res


async def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--host", required=True)
    ap.add_argument("--game", choices=("glquake", "quake2"), default="glquake")
    ap.add_argument("--gl-driver", dest="gl_driver", default="3dfxgl",
                    help="quake2: gl_driver (3dfxgl = the MiniGL beside quake2.exe)")
    ap.add_argument("--ref", choices=("gl", "soft"), default="gl",
                    help="quake2: renderer - gl (the MiniGL in --gl-driver) or soft (ref_soft, DirectDraw)")
    ap.add_argument("--basedir", default=r"C:\GAMES\Quake1")
    ap.add_argument("--exe", default=r"VOODOO\GLQUAKE.EXE")
    ap.add_argument("--bpp", type=int, default=16)
    ap.add_argument("--matrix", default="640x480:demo1,demo2,demo3;512x384:demo1;800x600:demo1",
                    help="mode:demo,demo;mode:demo ...")
    ap.add_argument("--runs", type=int, default=2)
    ap.add_argument("--timeout", type=int, default=180)
    ap.add_argument("--poll", type=int, default=10)
    ap.add_argument("--settle", type=int, default=8)
    ap.add_argument("--card", default="voodoo2-12mb")
    ap.add_argument("--csv", default=None,
                    help="append rows (v56k CSV format) here; default "
                         "scripts/benchmarks/results/voodoo2_<host>/results.csv")
    ap.add_argument("--notes", default="", help="appended to every row's notes")
    ap.add_argument("--cvar", dest="cvars", action="append", default=[],
                    type=lambda kv: tuple(kv.split("=", 1)),
                    help="quake2: NAME=VALUE as an early +set on quake2.exe's command line "
                         "(applied before sound/video init); repeatable, 127-char limit")
    ap.add_argument("--gamedir", default="ID1",
                    help="glquake: the game folder that holds qconsole.log (Hexen II: DATA1)")
    ap.add_argument("--game-args", dest="game_args", default="",
                    help="glquake: more of the launcher's switches, before -condebug "
                         "(Hexen II's: --game-args='-heapsize 32768 -nocdaudio' - with the '=', "
                         "or argparse takes the leading '-' for an option)")
    ap.add_argument("--stage", action="append", default=[], metavar="NAME=FILE",
                    help="glquake: put FILE beside the exe as NAME for this invocation (e.g. "
                         "OPENGL32.DLL=<another 3dfx MiniGL>); the original is kept outside the repo "
                         "and put back afterwards; repeatable")
    ap.add_argument("--expect-renderer", dest="expect_renderer", default=None,
                    help="glquake: a run whose GL_RENDERER does not start with this is an error")
    a = ap.parse_args()
    stages = [parse_stage(x) for x in a.stage]
    if len({n for n, _d, _p in stages}) != len(stages):
        raise SystemExit("--stage names a file twice")
    if stages and a.game != "glquake":
        raise SystemExit("--stage is for --game glquake (v2run.py stages Quake II's files)")

    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    outdir = os.path.join(REPO, "scripts", "benchmarks", "results",
                          "%s_%s-%s_%s" % (a.host, a.game, a.card, stamp))
    os.makedirs(outdir, exist_ok=True)
    c = RetroConnection(a.host, int(os.environ.get("RETRO_AGENT_PORT", "9898")))
    await c.connect(SECRET, timeout=15.0)
    results, meta = [], {}
    chat_was_running = False
    try:
        st, d = await cmd(c, "HWPROFILE")
        meta["hwprofile"] = json.loads(d)
        st, d = await cmd(c, "PROCLIST")
        chat_was_running = "RETRO_CHAT.EXE" in names(d)
        if chat_was_running:
            await kill_image(c, "RETRO_CHAT.EXE")
        await asyncio.sleep(3)
        st, d = await cmd(c, "PROCLIST")
        meta["processes_during_run"] = sorted(set(names(d)))
        exedir = (a.basedir.rstrip("\\") + "\\" + a.exe.replace("/", "\\")).rsplit("\\", 1)[0]
        staged = []
        try:
            if stages:
                image = a.exe.replace("/", "\\").split("\\")[-1]
                if await running(c, image):
                    raise RuntimeError("%s is running - nothing is staged beside it" % image)
                await stage_files(c, exedir, stages, staged, host=a.host)
                meta["game_local_before"] = {h: b for h, _o, b in staged}
                meta["staged"] = {exedir + "\\" + n: {"source": p, "md5": _md5(dd)} for n, dd, p in stages}
            for part in a.matrix.split(";"):
                mode, demos = part.split(":")
                w, h = (int(x) for x in mode.split("x"))
                for demo in demos.split(","):
                    for r in range(a.runs):
                        res = await (one_run_q2 if a.game == "quake2" else one_run)(c, a, w, h, demo)
                        res["run"] = r + 1
                        results.append(res)
                        print(json.dumps(res), flush=True)
        finally:
            if staged:
                meta["game_local_after"] = await restore_files(c, staged)
    finally:
        try:
            await cmd(c, "LAUNCH %s\\%sDESKFIX9.EXE" % (a.basedir.rstrip("\\"),
                                                        "" if a.game == "quake2" else "VOODOO\\"))
            # Leave no DOS box behind: on 9x every LAUNCH child gets its own
            # console, and one left open after a killed run held .243's next
            # restart at "Windows is shutting down" until someone walked over
            # (2026-12-05). Closed BEFORE retro_chat comes back, so it is not
            # mistaken for one.
            try:
                left = await win9xclose.close_dos_boxes(c, log=print)
                if left:
                    print("WARNING: still open after the run, a restart will stall on: %s" % left,
                          flush=True)
            except Exception as e:  # noqa: BLE001 - report, never lose the results
                print("WARNING: could not close leftover DOS boxes: %s" % e, flush=True)
            if chat_was_running:
                await asyncio.sleep(5)
                await cmd(c, r"LAUNCH C:\RETRO_AGENT\retro_chat.exe")
        finally:
            await c.close()
    hw = meta.get("hwprofile", {})
    summary = {"host": a.host, "card": a.card, "when": stamp, "exe": a.exe, "bpp": a.bpp,
               "cpu_mhz": (hw.get("cpu") or {}).get("mhz"), "agent": hw.get("agent_version"),
               "results": results, "meta": meta}
    with open(os.path.join(outdir, "results.json"), "w") as f:
        json.dump(summary, f, indent=2)
    rows = [csv_row(r, a, hw, stamp) for r in results]
    csv_path = a.csv or os.path.join(REPO, "scripts", "benchmarks", "results",
                                      "voodoo2_%s" % a.host, "results.csv")
    append_csv(csv_path, rows)
    print("csv:", csv_path)
    rows = {}
    for r in results:
        rows.setdefault((r["asked"], r["demo"]), []).append(r.get("fps"))
    md = ["| mode | demo | runs (fps) | mean |", "|---|---|---|---|"]
    for (mode, demo), fps in rows.items():
        good = [x for x in fps if x]
        md.append("| %s | %s | %s | %s |" % (mode, demo, ", ".join("%.1f" % x if x else "fail" for x in fps),
                                             "%.1f" % (sum(good) / len(good)) if good else "-"))
    with open(os.path.join(outdir, "summary.md"), "w") as f:
        f.write("\n".join(md) + "\n")
    print("\n".join(md))
    print("results:", outdir)


def csv_row(r, a, hw, stamp):
    """One results.csv row - also for a run that failed before it produced a
    number (status "fail"), which is a result too."""
    osd = hw.get("os") or {}
    gpu = hw.get("gpu") or {}
    ram = hw.get("ram_mb")
    w, h, bpp = r["asked"].split("x")
    return ({
            "stamp": stamp,
            "title": (("Quake II software (%s)" if a.ref == "soft" else "Quake II (%s)") if a.game == "quake2"
                      else ("WinQuake (%s)" if "WINQUAKE" in a.exe.upper() else "GLQuake (%s)")) % r["demo"],
            "engine": "quake2.exe (3.20)" if a.game == "quake2" else a.exe,
            "api": ("ref_soft (software, DirectDraw)" if a.ref == "soft" else
                    "ref_gl -> %s (3dfx MiniGL)" % a.gl_driver) if a.game == "quake2"
                   else ("software (WinQuake, DirectDraw/DIB)" if "WINQUAKE" in a.exe.upper()
                         else "MiniGL (3dfxgl, Quake II 3.20)"),
            "res": "%sx%s" % (w, h), "mode_line": r.get("mode_ran") or "",
            "width": w, "height": h, "colordepth": bpp, "chips": 1, "aa_label": "off",
            "avg_fps": r.get("fps", ""), "frames": r.get("frames", ""),
            "seconds": r.get("seconds", ""), "gl_renderer": r.get("renderer") or "",
            "game_exe": "quake2.exe" if a.game == "quake2" else a.exe, "driver_pkg": "3dfx Voodoo2 reference 3.02.02 (Glide 2.56)",
            "os_build": "%s %s" % (osd.get("product") or osd.get("name", ""), osd.get("version", "")),
            "agent_ver": hw.get("agent_version", ""),
            "gpu": "%s + %s" % (a.card, gpu.get("name", "")), "cpu_mhz": (hw.get("cpu") or {}).get("mhz", ""),
            "mem_avail_mb": ram or "",
            "status": "ok" if r.get("fps") else "fail",
            "notes": "; ".join(x for x in ("run %d" % r.get("run", 0), r.get("error", ""), r.get("note", ""),
                                            "retro_chat stopped for the run", a.notes) if x),
        })


if __name__ == "__main__":
    asyncio.run(main())
