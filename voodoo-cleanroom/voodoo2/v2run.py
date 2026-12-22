#!/usr/bin/env python3
"""One Quake II timedemo on a Win9x Voodoo 2 box with a chosen Glide 2, plus our flight recorders.

Voodoo 2 lane (.243 and the W98BUILD 86Box VM). glquake_win9x_bench.py LAUNCHes
quake2.exe directly, so nothing can hand the game an environment; this runner
starts it from a small batch file instead, which is what FX_V2_TRACE (the Glide
flight recorder) and FX_V2_SHOT (the frame capture, swlibs/fxmisc/v2shot.h)
need. It is game-local only:

  --dll FILE     copy FILE into the game folder as glide2x.dll for the run
  --dll stock    run on whatever glide2x.dll Windows finds in SYSTEM (3dfx's kit)
  --dll keep     leave the game folder's glide2x.dll as it is (the default)
  --dll3 ...     the same for glide3x.dll - Quake II reaches Glide 3 through
                 3dfx's OpenGL ICD (--gl-driver 3dfxvgl, which imports glide3x.dll)
  a copy already in the game folder is downloaded first, kept in the results
  folder, and put back afterwards (its md5 is checked).

Results go to voodoo-cleanroom/voodoo2/results/<stamp>_<label>/: results.json
(the timedemo, the renderer, the md5 of the Glide the run used), trace.log, the
captured frames as PNG, and with --vmshot the 86Box display (W98_DISPLAY)
photographed every --vmshot-every seconds from the launch.

    python3 voodoo-cleanroom/voodoo2/v2run.py --port 19930 --dll voodoo-cleanroom/voodoo2/out/glide2x_v2.dll \\
        --shots 2,10,20,30,45,60,80,400,1200 --vmshot 12 --label vm-ours

Rules this follows (CLAUDE.md, the Win9x sections): agent-internal commands
plus LAUNCH only - no EXEC of a shell; DOWNLOAD to read a file; a LAUNCH line
under 127 characters; a graceful close; RETRO_CHAT.EXE stopped for the run and
started again. A Quake II that does not quit is asked to by console, and killed
only as a last resort (a kill degrades DirectSound until the next reboot: the
result says so).
"""
import argparse
import asyncio
import datetime
import hashlib
import io
import json
import os
import re
import struct
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts", "fleet"))
sys.path.insert(0, os.path.join(REPO, "scripts", "benchmarks"))
from client.retro_protocol import RetroConnection  # noqa: E402

Q2_FPS_RE = re.compile(r"(\d+) frames, ([\d.]+) seconds: ([\d.]+) fps")
Q2_MODES = {(320, 240): 0, (400, 300): 1, (512, 384): 2, (640, 480): 3,
            (800, 600): 4, (960, 720): 5, (1024, 768): 6}
SECRET = os.environ.get("RETRO_AGENT_SECRET", "retro-agent-secret")
WORK = "C:\\V2"            # on the box: the batch, the trace, the captures

# What each --gl-driver prints as GL_RENDERER, and the Glide it imports (W98BUILD VM, 2026-12-19/20).
# A run is only evidence for the driver and Glide it names if both are seen: on 2026-12-20 a
# 3dfxvgl profile run (results/20261220-092701_vm-g3-prof-skip120) left no trace, no profile and no
# GL_RENDERER line, read 33.3 fps - MiniGL over the stock glide2x reads that - and nothing in its
# results said so.
RENDERER_OF = {"3dfxgl": "3Dfx Interactive Voodoo^2(tm)", "3dfxvgl": "3Dfx/Voodoo2/"}
# The library's other 3dfx MiniGL builds name the chip "Voodoo^2": 226edb25 (SiN), d3d7c67f
# (Half-Life 1.45) and 4cfb7da7 (Kingpin 1.48) all print "3Dfx Interactive Voodoo^2(tm)" on .243
# (results/batch_20261221-165820_mgl1221), where Quake II's original 332ee07b prints "Voodoo(tm)".
# Since 2026-12-21 the library's Quake2Win9x/3dfxgl.dll IS 1.48 (scripts/fleet/stage-win9x.py
# Q2_MINIGL), so a game-own run must say "Voodoo^2(tm)": a "Voodoo(tm)" there is 332ee07b, a
# tree that has not been synced since. 3dfxvgl's "3Dfx/Voodoo2/..." still tells the ICD apart.
MINIGL_RENDERERS = ("3Dfx Interactive Voodoo(tm)", "3Dfx Interactive Voodoo^2(tm)")
GLIDE_OF = {"3dfxgl": "glide2x.dll", "3dfxvgl": "glide3x.dll"}


# --gl-dll stages another 3dfx MiniGL build beside the game under its own 8.3 name, and Quake II
# loads it through gl_driver (ref_gl LoadLibrary's the name; one without "opengl32" in it is run
# as a minidriver, as 3dfxgl is). The names the game folder already uses are refused: the run
# would replace the game's own driver for the run, and a MiniGL staged as 3dfxvgl would be checked
# as the ICD. (2026-12-21: four MiniGL builds sit in the library - 332ee07b Quake II, 226edb25 SiN,
# d3d7c67f Half-Life 1.45, 4cfb7da7 Kingpin 1.48 - and no Pentium comparison of them exists.)
GL_DLL_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,7}$")
GL_DLL_REFUSED = {"3dfxgl", "3dfxvgl", "opengl32", "glide2x", "glide3x", "ref_gl", "ref_soft"}


def gl_dll_stage(gl_driver, gl_dll):
    """(game-local file name, the DLL's bytes, its path) for --gl-dll, or None without one.
    Raises ValueError for a gl_driver that is not a fresh 8.3 stem."""
    if not gl_dll:
        return None
    if not GL_DLL_NAME_RE.match(gl_driver) or gl_driver in GL_DLL_REFUSED:
        raise ValueError("--gl-dll needs --gl-driver set to a new 8.3 name (a-z, 0-9, _; at most 8; "
                         "not one of %s), not %r" % (", ".join(sorted(GL_DLL_REFUSED)), gl_driver))
    with open(gl_dll, "rb") as f:
        data = f.read()
    if data[:2] != b"MZ":
        raise ValueError("%s is not a DLL (no MZ header)" % gl_dll)
    return (gl_driver + ".dll", data, gl_dll)


# --stage NAME=FILE: an extra game-local file for one run, saved and restored like the Glides.
# 8.3, no path, and never a name another option or the game owns.
STAGE_NAME_RE = re.compile(r"^[A-Za-z0-9_]{1,8}\.(dll|DLL)$")
STAGE_REFUSED = {"glide2x.dll", "glide3x.dll", "opengl32.dll", "ref_gl.dll", "ref_soft.dll", "3dfxgl.dll",
                 "3dfxvgl.dll", "gamex86.dll"}


def extra_stage(spec):
    """(game-local name, bytes, path) for one --stage NAME=FILE. The use it was made for: g2shot's
    G2STOCK.DLL, the renamed 3dfx Glide 2 the frame-capture proxy forwards to (tools/g2shot)."""
    if "=" not in spec:
        raise ValueError("--stage wants NAME=FILE, not %r" % spec)
    name, path = spec.split("=", 1)
    if not STAGE_NAME_RE.match(name) or name.lower() in STAGE_REFUSED:
        raise ValueError("--stage name %r: an 8.3 .dll name that is not %s" % (name, ", ".join(sorted(STAGE_REFUSED))))
    with open(path, "rb") as f:
        data = f.read()
    if data[:2] != b"MZ":
        raise ValueError("%s is not a DLL (no MZ header)" % path)
    return (name, data, path)


def run_checks(gl_driver, renderer, staged, trace_requested, trace_lines, family=None):
    """The '!!!' lines a run's results carry: what it cannot prove about which driver and Glide drew.
    staged maps a Glide's file name to True when OUR bytes were staged for it (False: stock).
    family names the driver whose renderer string and Glide gl_driver stands for: "3dfxgl" for a
    MiniGL build staged through --gl-dll under another name."""
    out = []
    gl_driver = family or gl_driver
    want = MINIGL_RENDERERS if family == "3dfxgl" else RENDERER_OF.get(gl_driver)
    if renderer is None:
        out.append("!!! no GL_RENDERER line in qconsole.log - which driver drew is unknown")
    elif want and not renderer.startswith(want):
        out.append("!!! GL_RENDERER is %r, not %s's - another driver drew this run" % (renderer, gl_driver))
    glide = GLIDE_OF.get(gl_driver)
    if trace_requested and glide and staged.get(glide) and not trace_lines:
        out.append("!!! our %s was staged and no trace came back - it did not run, so these numbers "
                   "belong to another Glide" % glide)
    return out


def md5(b):
    return hashlib.md5(b).hexdigest()


def names(proclist_json):
    return [p["name"].split("\\")[-1].upper() for p in json.loads(proclist_json)]


def run_bat(game_dir, exe, args, trace, shot_prefix, shot_list, env):
    """The batch the game starts from. COMMAND.COM dialect (Win98): no cd /d,
    no %~dp0; the drive is changed on its own line."""
    drive, path = game_dir[:2], game_dir[2:]
    lines = ["@echo off",
             "rem written per run by voodoo-cleanroom/voodoo2/v2run.py"]
    if trace:
        lines.append("set FX_V2_TRACE=%s" % trace)
    if shot_list:
        lines += ["set FX_V2_SHOT=%s" % shot_prefix, "set FX_V2_SHOT_SWAPS=%s" % shot_list]
    lines += ["set %s=%s" % kv for kv in env]
    game = "%s %s" % (exe, args)
    # COMMAND.COM reads a batch line into a 127-character buffer: a longer one is cut, silently,
    # and the game starts with the tail of its command line missing
    if len(game) > 126:
        raise ValueError("the game line is %d characters; COMMAND.COM keeps 127 (%s)" % (len(game), game))
    lines += [drive, "cd %s" % path, game, ""]
    return "\r\n".join(lines).encode("ascii")


# What runs when the timedemo ends. Quake II's SV_Map sets nextserver to "" for any map name
# without a '+', and demomap goes through SV_Map - so a nextserver set BEFORE demomap is gone
# by the end of the demo, the server runs killserver instead ("Server was killed.") and the game
# sits at its console. It was never a hang. The set after demomap is the one that counts.
NEXTSERVER_DEFAULT = "quit"


def bench_cfg(demo, nextserver=NEXTSERVER_DEFAULT, late=()):
    """late: (name, value) pairs set just before demomap - for a cvar Quake II reads at map
    load, after autoexec.cfg and the fleetres.cfg it execs have run (s_loadas8bit: S_LoadSound
    reads it when demomap registers the sounds, and fleetres.cfg sets it to 0). An early --cvar
    +set loses to those files; a late set does not reach S_Init (s_khz, s_primary)."""
    if '"' in nextserver:
        raise ValueError("--nextserver cannot contain a double quote")
    for name, value in late:
        if '"' in name + value or not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", name):
            raise ValueError("--late %s=%s: not a cvar name and a quote-free value" % (name, value))
    return "\r\n".join(["// written per run by v2run.py", 'set logfile "2"',
                        'set cl_maxfps "1000"', 'set gl_swapinterval "0"',
                        'set timedemo "1"']
                       + ['set %s "%s"' % kv for kv in late]
                       + ["demomap %s.dm2" % demo,
                          'set nextserver "%s"' % nextserver, ""]).encode("ascii")


def game_args(gl_driver, mode, cvars):
    """quake2.exe's command line. The renderer's cvars are EARLY +sets: Quake II applies a +set
    after it has run config.cfg and before VID_Init loads the renderer, while autoexec.cfg (and
    the fleetres.cfg it execs) runs after VID_Init and bench.cfg after that. config.cfg is saved
    at every clean quit, so a gl_driver set only in fleetres.cfg loses to the PREVIOUS run's: no
    restart follows a gl_driver change on its own (a vid_ref or gl_mode change does restart).
    Measured in the W98BUILD VM: results/20261220-093637_vm-repro-latedriver asked for 3dfxgl and
    drew with 3dfxvgl. logfile is early too, so qconsole.log holds the GL_RENDERER line.
    No +set basedir: the batch cds into the game folder, which is where basedir "." points."""
    return ("+set logfile 2 +set vid_ref gl +set gl_driver %s +set gl_mode %d +exec bench.cfg"
            % (gl_driver, mode) + "".join(" +set %s %s" % kv for kv in cvars))


def fleetres_cfg(gl_driver, mode):
    return "\r\n".join(["// written per run by v2run.py (the launcher rewrites it)",
                        'set vid_ref "gl"', 'set gl_driver "%s"' % gl_driver,
                        'set gl_mode "%d"' % mode, 'set vid_fullscreen "1"',
                        'set s_loadas8bit "0"', ""]).encode("ascii")


def vm_screen(display):
    """86Box's Xvfb screen as a PIL image (the decode of scripts/vm/win98/vmshot.py)."""
    from PIL import Image
    raw = subprocess.run(["xwd", "-root", "-silent", "-display", display],
                         check=True, capture_output=True).stdout
    h = struct.unpack(">25I", raw[:100])
    hsize, w, ht, bpp, bpl, ncolors = h[0], h[4], h[5], h[11], h[12], h[19]
    off = hsize + ncolors * 12
    mode = {24: ("RGB", "BGR"), 32: ("RGBX", "BGRX")}[bpp]
    img = Image.frombuffer(mode[0], (w, ht), raw[off:off + bpl * ht], "raw", mode[1], bpl, 1)
    img = img.convert("RGB")
    bbox = img.getbbox()
    return img.crop(bbox) if bbox else img


class Box:
    def __init__(self, c):
        self.c = c

    async def cmd(self, text, **kw):
        st, d = await self.c.send_command(text, **kw)
        return st, d

    async def ok(self, text, **kw):
        st, d = await self.cmd(text, **kw)
        if st == 0xFF:          # RESP_ERROR; 0 = text, 1 = binary
            raise RuntimeError("%s -> %s" % (text[:60], d[:200]))
        return d

    async def read(self, path):
        """bytes of path, or None when the box has no such file"""
        st, d = await self.cmd("DOWNLOAD " + path)
        if st == 1 or (st == 0 and d and not d.startswith(b"ERR")):
            return d
        return None

    async def exists(self, path):
        folder, name = path.rsplit("\\", 1)
        st, d = await self.cmd("DIRLIST " + folder)
        if st == 0xFF:
            return False
        return any(e["name"].lower() == name.lower() for e in json.loads(d))

    async def running(self, image):
        st, d = await self.cmd("PROCLIST")
        return image.upper() in names(d)

    async def kill(self, image):
        st, d = await self.cmd("PROCLIST")
        for p in json.loads(d):
            if p["name"].split("\\")[-1].upper() == image.upper():
                await self.cmd("PROCKILL %d" % p["pid"])

    async def put(self, path, data):
        """UPLOAD, then read it back: a write is believed only once it is seen."""
        await self.ok("UPLOAD " + path, binary_payload=data)
        back = await self.read(path)
        if back is None or md5(back) != md5(data):
            raise RuntimeError("UPLOAD %s did not land (%s)" % (path, "missing" if back is None else "md5 differs"))


async def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=9898)
    ap.add_argument("--game-dir", default=r"C:\Games\Quake2Win9x")
    ap.add_argument("--dll", default="keep", help="glide2x.dll to stage game-local: FILE, stock or keep")
    ap.add_argument("--dll3", default="keep", help="glide3x.dll to stage game-local: FILE, stock or keep")
    ap.add_argument("--gl-driver", default="3dfxgl")
    ap.add_argument("--gl-dll", default="",
                    help="a 3dfx MiniGL build to stage beside the game as <gl-driver>.dll for this "
                         "run (gl-driver must then be a new 8.3 name, e.g. mgl145); restored after")
    ap.add_argument("--stage", action="append", default=[], metavar="NAME=FILE",
                    help="an extra 8.3 DLL to put in the game folder for this run, restored after "
                         "(g2shot: --dll tools/g2shot/out/glide2x.dll --stage G2STOCK.DLL=<3dfx glide2x>)")
    ap.add_argument("--mode", default="640x480")
    ap.add_argument("--demo", default="demo1")
    ap.add_argument("--shots", default="", help="FX_V2_SHOT_SWAPS, e.g. 2,30,400")
    ap.add_argument("--no-trace", action="store_true")
    ap.add_argument("--prof", action="store_true",
                    help="FX_V2_PROF (fork swlibs/fxmisc/v2prof.h): sample the render thread about "
                         "once a ms; the profile comes back as prof.txt. The sampler costs a few "
                         "percent on a P166, so a --prof run is not a timing")
    ap.add_argument("--prof-swaps", type=int, default=0,
                    help="FX_V2_PROF_SWAPS: write the profile at that many swaps after the open")
    ap.add_argument("--prof-skip", type=int, default=0,
                    help="FX_V2_PROF_SKIP: count nothing before that many swaps after the open. "
                         "Quake II's level load swaps once per model it registers, and the swap "
                         "gate lets those windows in: demo1 made 804 swaps for 688 demo frames "
                         "(results/20261220-085717_vm-prof-whole), so 120 starts at the demo")
    ap.add_argument("--env", action="append", default=[], type=lambda kv: tuple(kv.split("=", 1)),
                    help="NAME=VALUE set in the batch before the game (repeatable)")
    ap.add_argument("--cvar", action="append", default=[], type=lambda kv: tuple(kv.split("=", 1)),
                    help="quake2: an early +set NAME VALUE on the command line")
    ap.add_argument("--late", action="append", default=[], type=lambda kv: tuple(kv.split("=", 1)),
                    help="quake2: NAME=VALUE set in bench.cfg just before demomap (a cvar read at map "
                         "load, such as s_loadas8bit, which fleetres.cfg would otherwise reset)")
    ap.add_argument("--timeout", type=int, default=240)
    ap.add_argument("--poll", type=int, default=8)
    ap.add_argument("--vmshot", type=float, default=0.0,
                    help="photograph the 86Box display for this many seconds after the launch")
    ap.add_argument("--vmshot-every", type=float, default=0.5)
    ap.add_argument("--nextserver", default=NEXTSERVER_DEFAULT,
                    help='the commands run when the timedemo ends (default "quit"); written AFTER '
                         'demomap, because SV_Map clears nextserver for a map name without a +')
    ap.add_argument("--label", default="run")
    a = ap.parse_args()

    w, h = (int(x) for x in a.mode.split("x"))
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = os.path.join(HERE, "results", "%s_%s" % (stamp, a.label))
    os.makedirs(out, exist_ok=True)
    gd = a.game_dir.rstrip("\\")
    # (game-local name, what the run gets: bytes = ours, None = SYSTEM's) - 'keep' = untouched
    stage = []
    for name, want in (("glide2x.dll", a.dll), ("glide3x.dll", a.dll3)):
        if want != "keep":
            stage.append((name, None if want == "stock" else open(want, "rb").read(), want))
    gl_stage = gl_dll_stage(a.gl_driver, a.gl_dll)
    family = "3dfxgl" if gl_stage else None
    if gl_stage:
        stage.append(gl_stage)
    extras = [extra_stage(x) for x in a.stage]
    if len({n.lower() for n, _, _ in extras}) != len(extras):
        raise SystemExit("--stage names a file twice")
    stage += extras
    res = {"label": a.label, "host": a.host, "port": a.port, "when": stamp, "game_dir": gd,
           "gl_driver": a.gl_driver,
           "glide": {n: ("stock (SYSTEM)" if b is None else "%s md5 %s" % (os.path.basename(w), md5(b)))
                     for n, b, w in stage},
           "gl_dll": ({"name": gl_stage[0], "source": gl_stage[2], "md5": md5(gl_stage[1]),
                       "size": len(gl_stage[1])} if gl_stage else None),
           "demo": a.demo, "mode": a.mode,
           "env": dict(a.env), "cvars": dict(a.cvar), "late": dict(a.late), "shots": a.shots}

    c = RetroConnection(a.host, a.port)
    await c.connect(SECRET, timeout=20.0)
    box = Box(c)
    saved = {}
    chat = False
    try:
        res["hwprofile"] = json.loads(await box.ok("HWPROFILE"))
        st, d = await box.cmd("PROCLIST")
        chat = "RETRO_CHAT.EXE" in names(d)
        if chat:
            await box.kill("RETRO_CHAT.EXE")
        if await box.running("QUAKE2.EXE"):
            raise RuntimeError("quake2.exe is already running on the box - not starting a second")

        # the game-local Glides: keep what is there, stage ours (or none, for stock)
        for name, local, _ in stage:
            here = gd + "\\" + name
            if await box.exists(here):
                old = await box.read(here)
                if old is None:
                    raise RuntimeError("%s exists but could not be read - not touching it" % here)
                with open(os.path.join(out, name + ".original"), "wb") as f:
                    f.write(old)
                saved[name] = old
                res.setdefault("game_local_before", {})[name] = {"size": len(old), "md5": md5(old)}
                await box.ok("DELETE " + here)
                if await box.exists(here):
                    raise RuntimeError("%s could not be deleted" % here)
            if local is not None:
                await box.put(here, local)

        # work folder, old outputs gone
        await box.cmd("MKDIR " + WORK)
        shot_list = [int(x) for x in a.shots.split(",") if x.strip()]
        for n in shot_list:
            await box.cmd("DELETE %s\\S_%d.bmp" % (WORK, n))
        trace = None if a.no_trace else WORK + "\\T.LOG"
        if trace:
            await box.cmd("DELETE " + trace)
        env = list(a.env)
        prof = WORK + "\\P.TXT" if a.prof else None
        if prof:
            await box.cmd("DELETE " + prof)
            env.append(("FX_V2_PROF", prof))
            if a.prof_swaps:
                env.append(("FX_V2_PROF_SWAPS", str(a.prof_swaps)))
            if a.prof_skip:
                env.append(("FX_V2_PROF_SKIP", str(a.prof_skip)))
            res["prof_note"] = "FX_V2_PROF was set: the sampler costs a few percent - not a timing"
        log = gd + "\\baseq2\\qconsole.log"
        await box.cmd("DELETE " + log)
        await box.put(gd + "\\baseq2\\bench.cfg", bench_cfg(a.demo, a.nextserver, a.late))
        res["nextserver"] = a.nextserver
        await box.put(gd + "\\baseq2\\fleetres.cfg", fleetres_cfg(a.gl_driver, Q2_MODES[(w, h)]))
        args = game_args(a.gl_driver, Q2_MODES[(w, h)], a.cvar)
        await box.put(WORK + "\\RUN.BAT", run_bat(gd, "quake2.exe", args, trace,
                                                   WORK + "\\S", ",".join(map(str, shot_list)), env))
        # COMMAND.COM with room for the variables (a default one can run out)
        line = r"LAUNCH C:\WINDOWS\COMMAND.COM /E:4096 /C %s\RUN.BAT" % WORK
        if len(line) - 7 > 127:
            raise RuntimeError("launch line too long")
        t0 = time.time()
        await box.ok(line)

        frames = []
        if a.vmshot > 0:
            disp = os.environ.get("W98_DISPLAY", ":22")
            while time.time() - t0 < a.vmshot:
                try:
                    img = vm_screen(disp)
                    p = os.path.join(out, "vm_%05.1fs.png" % (time.time() - t0))
                    img.save(p)
                    frames.append(os.path.basename(p))
                except Exception as e:  # noqa: BLE001 - a missed photo is not a failed run
                    res.setdefault("vmshot_errors", []).append(str(e))
                await asyncio.sleep(a.vmshot_every)
        res["vm_frames"] = frames

        text, m = "", None
        while time.time() - t0 < a.timeout:
            await asyncio.sleep(a.poll)
            d = await box.read(log)
            if d:
                text = d.decode("latin-1", "replace")
                m = Q2_FPS_RE.search(text)
                if m:
                    break
        with open(os.path.join(out, "qconsole.log"), "w") as f:
            f.write(text)
        ren = re.search(r"GL_RENDERER: (.*)", text)
        modes = re.findall(r"setting mode \d+:\s*(\d+)\s+(\d+)", text)
        res.update(renderer=ren.group(1).strip() if ren else None,
                   mode_ran="%sx%s" % modes[-1] if modes else None,
                   wall_s=round(time.time() - t0, 1))
        if m:
            res.update(frames=int(m.group(1)), seconds=float(m.group(2)), fps=float(m.group(3)))
        else:
            res["error"] = "no timedemo line in qconsole.log within %ds" % a.timeout
        for _ in range(15):
            await asyncio.sleep(2)
            if not await box.running("QUAKE2.EXE"):
                break
        else:
            # a disconnected client's console is already open: type quit there first. TILDE on a
            # disconnected client runs "d1" (the demo loop) rather than opening the console.
            for keys in (("UIKEY TEXT:quit", "UIKEY RETURN"),
                         ("UIKEY TILDE", "UIKEY TEXT:quit", "UIKEY RETURN")):
                for k in keys:
                    await box.cmd(k)
                    await asyncio.sleep(1.5)
                await asyncio.sleep(5)
                if not await box.running("QUAKE2.EXE"):
                    break
            if await box.running("QUAKE2.EXE"):
                await box.kill("QUAKE2.EXE")
                res["note"] = "quake2.exe had to be killed: DirectSound may be degraded until a reboot"
        await asyncio.sleep(3)

        # the flight recorder and the captures
        if trace:
            t = await box.read(trace)
            if t is not None:
                with open(os.path.join(out, "trace.log"), "wb") as f:
                    f.write(t)
                tt = t.decode("latin-1", "replace")
                res["trace_lines"] = tt.count("\n")
                res["wedged"] = [l for l in tt.splitlines() if "WEDGED" in l]
        if prof:
            pb = await box.read(prof)
            if pb is None:
                res["prof"] = {"error": "no profile at %s (see trace.log)" % prof}
            else:
                with open(os.path.join(out, "prof.txt"), "wb") as f:
                    f.write(pb)
                import icdprof
                hdr, rows = icdprof.parse_profile(pb.decode("latin-1", "replace"))
                total, per_mod, _ = icdprof.summarize(rows, {})
                res["prof"] = {"header": hdr, "by_address": total,
                               "by_module": dict(per_mod.most_common())}
        got = []
        for n in shot_list:
            b = await box.read("%s\\S_%d.bmp" % (WORK, n))
            if b is None:
                continue
            from PIL import Image
            Image.open(io.BytesIO(b)).save(os.path.join(out, "shot_%04d.png" % n))
            got.append(n)
            await box.cmd("DELETE %s\\S_%d.bmp" % (WORK, n))
        res["shots_got"] = got
        res["unverified"] = run_checks(a.gl_driver, res.get("renderer"),
                                       {n: b is not None for n, b, _ in stage}, bool(trace),
                                       res.get("trace_lines"), family=family)
    finally:
        try:
            if not await box.running("QUAKE2.EXE"):
                for name, local, _ in stage:
                    here = gd + "\\" + name
                    if local is not None:
                        await box.cmd("DELETE " + here)
                    if name in saved:
                        await box.put(here, saved[name])
                    back = await box.read(here)
                    res.setdefault("game_local_after", {})[name] = \
                        None if back is None else {"size": len(back), "md5": md5(back)}
                    if name in saved and (back is None or md5(back) != md5(saved[name])):
                        res["restore_error"] = "the original game-local %s was NOT put back" % name
                    if name not in saved and back is not None:
                        res["restore_error"] = "%s is still in the game folder" % name
            else:
                res["restore_error"] = "quake2.exe still running - the game folder was left as it is"
            await box.cmd("DELETE " + gd + "\\baseq2\\bench.cfg")
            dfx = gd + "\\DESKFIX9.EXE"
            if await box.exists(dfx):
                await box.cmd("LAUNCH " + dfx)
            try:
                import win9xclose
                left = await win9xclose.close_dos_boxes(c, log=lambda *x: None)
                if left:
                    res["dos_boxes_left"] = left
            except Exception as e:  # noqa: BLE001
                res["dos_box_close_error"] = str(e)
            if chat:
                await asyncio.sleep(3)
                await box.cmd(r"LAUNCH C:\RETRO_AGENT\retro_chat.exe")
        finally:
            await c.close()
            with open(os.path.join(out, "results.json"), "w") as f:
                json.dump(res, f, indent=2)
    print(json.dumps({k: v for k, v in res.items() if k != "hwprofile"}, indent=1))
    for line in res.get("unverified") or []:
        print(line)
    print("results:", out)


if __name__ == "__main__":
    asyncio.run(main())
