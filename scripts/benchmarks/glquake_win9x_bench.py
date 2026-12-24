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

The chat client RETRO_CHAT.EXE is LEFT RUNNING (since 2026-12-24, as
voodoo2/v2run.py has done since 12-23). It is a console program, and on Win98 a
PROCKILL of one orphans its DOS VM. Windows then will not shut down until
someone is at the box. Its polls wait parked in the agent. Until then this tool
stopped it for the run and started it again. No window is closed after the runs
either: the DOS-box sweep (scripts/fleet/win9xclose.py) acted on a person's
windows too (the review of 2026-12-23, finding A). The dialogs and DOS boxes up
afterwards are recorded instead, read-only. A game that will not quit while a
dialog is up is left alone: a PROCKILL of a faulted Win9x process froze the
whole guest (CLAUDE.md). Everything that ran is recorded in the result, so a
reader can judge the box state.

--env NAME=VALUE (GLQuake) starts the game from C:\\Q1B\\RUN.BAT, which SETs each
variable first (q1_run_bat). The batch is DELETEd after the runs, and that is read
back (meta.batch.removed). Without --env the LAUNCH line is unchanged. Every run
records "polls", its DOWNLOADs of qconsole.log: 1 means the first, --poll s after
the launch, already found the timedemo line, so no poll landed inside the demo.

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
import libmeta  # noqa: E402  (the COMMAND.COM dialect check every generated Win9x batch must pass)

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
    if folder.endswith(":"):
        folder += "\\"                 # "C:" alone is drive C's current folder, not its root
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


# --env NAME=VALUE (2026-12-24, GLQuake): a variable in the GAME's environment. A LAUNCH child gets
# the agent's own environment, so with --env the game starts from a batch, Q1_WORK\RUN.BAT. That is
# a work folder of its own: C:\Q2B is Quake II's, C:\V2 is v2run's. The batch SETs each variable,
# cds into the tree and starts the game with the direct LAUNCH's own arguments. Every line is
# measured before anything on the box changes. A line COMMAND.COM would cut is refused:
# COMMAND.COM keeps 127 characters of a line and drops the rest silently (q2_run_bat). Without --env
# the LAUNCH line is the old one, byte for byte (tests/python/test_glquake_win9x_bench.py pins it).
#
# Written for FX_GLIDE_SWAPINTERVAL=0 (voodoo-cleanroom/voodoo2/plans/glq_nosound_1224.sh).
# GLQuake never calls wglSwapIntervalEXT. Kingpin's MiniGL 1.48 opens every context at swap
# interval 1 and passes the interval to grBufferSwap, so every GLQuake run on .243 waited for the
# 60 Hz retrace. Two Glide 2 builds read the variable when Glide starts and then use it in
# grBufferSwap in place of the caller's interval:
#   - 3dfx's 3.02.02 kit (disassembly);
#   - ours (fork voodoo2-g3-iter gpci.c and gglide.c).
# GLQuake's qconsole.log names no Glide setting. So a run records the env it was given and says it
# is SET, not proven by the game.
# Quake II needs no --env. ref_gl finds WGL_EXT_swap_control in MiniGL 1.48 (.243's logs say
# "...enabling WGL_EXT_swap_control"), and bench.cfg sets gl_swapinterval 0.
Q1_WORK = "C:\\Q1B"
ENV_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,31}$")
# Refused in a value:
#   - COMMAND.COM expands % and redirects at < > |;
#   - cmd.exe also reads ^ & ";
#   - no value this project writes into a .bat carries a parenthesis (CLAUDE.md).
ENV_BAD = '%<>|^&"()'
ENV_PROOF = ("set by RUN.BAT before the game starts. That such a batch's variables reach the game's "
             "Glide is shown on .243 by q1shots.py (the same LAUNCH line; our Glide read FX_V2_SHOT "
             "from it and wrote the frames, results/glq148_1221/shots). Its effect is not proven by "
             "the game: GLQuake's qconsole.log names no Glide setting")


def parse_env(spec):
    """(NAME, VALUE) for one --env NAME=VALUE, or ValueError when COMMAND.COM would not hand the game
    exactly that. The name comes back upper-cased: COMMAND.COM's SET upper-cases it, and that is the
    name the game's getenv sees."""
    if "=" not in spec:
        raise ValueError("--env wants NAME=VALUE, not %r" % spec)
    name, value = spec.split("=", 1)
    if not ENV_NAME_RE.match(name):
        raise ValueError("--env name %r: a letter or _ first, then letters, digits and _ - no space, "
                         "at most 32" % name)
    if value == "":
        raise ValueError("--env %s= has no value: COMMAND.COM's SET with no value REMOVES the "
                         "variable" % name)
    bad = sorted({ch for ch in value if ch in ENV_BAD})
    if bad:
        raise ValueError("--env %s: %s in the value - COMMAND.COM expands %% and redirects at < > |, "
                         "cmd.exe also reads ^ & \", and no .bat value carries ( or )"
                         % (name, " ".join(bad)))
    if any(not " " <= ch <= "~" for ch in value):
        raise ValueError("--env %s: a control or non-ASCII character in the value" % name)
    if value != value.strip(" "):
        raise ValueError("--env %s: a space at an end of the value - SET keeps it, and nothing "
                         "shows it" % name)
    return name.upper(), value


def q1_game_args(base, w, h, bpp, extra, demo):
    """GLQuake's arguments after the exe, the same for a direct LAUNCH and for RUN.BAT. -basedir
    stays: a direct LAUNCH starts in C:\\ (agent/src/exec.c)."""
    return "-basedir %s -width %d -height %d -bpp %d%s -condebug +timedemo %s" % (
        base, w, h, bpp, (" " + extra) if extra else "", demo)


def q1_run_bat(base, exe, args, env):
    """The batch a GLQuake run with --env starts from. It is COMMAND.COM dialect: SET, the drive on
    its own line, no cd /d. It SETs each variable, cds into the tree and starts the exe by its path
    from there, with the arguments a direct LAUNCH passes. GLQuake builds its argv from the command
    line after the program name, so the game gets the same arguments either way. A line that does
    not fit COMMAND.COM's buffer, or that it would misread, is refused (ValueError). A cut line is
    cut silently, and the game then starts without the tail of its command line."""
    lines = ["@echo off", "rem written per run by glquake_win9x_bench.py"]
    lines += ["set %s=%s" % kv for kv in env]
    lines += [base[:2], "cd %s" % (base[2:] or "\\"), "%s %s" % (exe, args)]
    for line in lines:
        if len(line) > libmeta.COMMAND_COM_LINE_MAX:
            raise ValueError("a RUN.BAT line is %d characters; COMMAND.COM keeps 127 (%s)" % (len(line), line))
    data = "\r\n".join(lines + [""]).encode("ascii")
    probs = libmeta.command_com_problems(data)
    if probs:
        raise ValueError("RUN.BAT would misbehave under COMMAND.COM: %s" % "; ".join(probs))
    return data


def env_args(a):
    """--env, checked before anything on the box changes: [(NAME, VALUE)], or SystemExit. Every
    cell's batch is built here once, so a line COMMAND.COM would cut stops the invocation before it
    connects."""
    try:
        env = [parse_env(x) for x in (getattr(a, "env", None) or ())]
    except ValueError as e:
        raise SystemExit(str(e))
    if len({n for n, _v in env}) != len(env):
        raise SystemExit("--env names a variable twice: COMMAND.COM keeps the second, silently")
    if env and a.game != "glquake":
        raise SystemExit("--env is for --game glquake. Quake II needs none: its bench.cfg sets "
                         "gl_swapinterval 0, which ref_gl hands MiniGL 1.48 through WGL_EXT_swap_control")
    if env:
        base = a.basedir.rstrip("\\")
        for part in a.matrix.split(";"):
            mode, demos = part.split(":")
            w, h = (int(x) for x in mode.split("x"))
            for demo in demos.split(","):
                try:
                    q1_run_bat(base, a.exe.replace("/", "\\"),
                               q1_game_args(base, w, h, a.bpp, getattr(a, "game_args", ""), demo), env)
                except ValueError as e:
                    raise SystemExit("--env: %s - nothing was run" % e)
    return env


def env_fields(env):
    """what a result carries about --env: nothing without it"""
    if not env:
        return {}
    return {"env": dict(env), "env_shown_by_game": False, "env_proof": ENV_PROOF}


# Which GLIDE2X.DLL a run's MiniGL loads. Windows 9x looks in this order (MSDN LoadLibrary, and
# "Dynamic-Link Library Search Order" without SafeDllSearchMode, which 9x predates):
#   1. the folder the application loaded from;
#   2. the current directory;
#   3. the system folder.
# So a GLIDE2X.DLL beside GLQUAKE.EXE wins over C:\WINDOWS\SYSTEM's. On .243 that is proven by
# q1shots.py: our Glide staged there wrote the FX_V2_SHOT frames, and only our fork writes them
# (results/glq148_1221/shots). A direct LAUNCH starts the game in C:\ (LAUNCH_CWD,
# agent/src/exec.c); a batch run starts it in the tree's folder. A GLIDE2X.DLL in either would
# come before SYSTEM's.
SYSTEM_GLIDE2X = "C:\\WINDOWS\\SYSTEM\\GLIDE2X.DLL"
LAUNCH_CWD = "C:\\"


async def glide2x_chain(c, exedir, cwd):
    """{"beside_exe", "cwd", "system"}, each {"path", "md5"}. md5 is "absent" when there is no
    file and "unreadable" when it cannot be read. There is no "cwd" entry when the game starts in
    its own folder. SYSTEM is read with no DIRLIST (the folder holds about 1,500 entries), so there
    "not read" covers absent and unreadable."""
    out = {}
    places = [("beside_exe", exedir.rstrip("\\") + "\\GLIDE2X.DLL")]
    if cwd.rstrip("\\").upper() != exedir.rstrip("\\").upper():
        places.append(("cwd", cwd.rstrip("\\") + "\\GLIDE2X.DLL"))
    for key, path in places:
        if await exists(c, path):
            d = await read_file(c, path)
            out[key] = {"path": path, "md5": _md5(d) if d is not None else "unreadable"}
        else:
            out[key] = {"path": path, "md5": "absent"}
    d = await read_file(c, SYSTEM_GLIDE2X)
    out["system"] = {"path": SYSTEM_GLIDE2X, "md5": _md5(d) if d is not None else "not read"}
    return out


# Where Glide 2 looks when the environment does not set a variable. 3dfx's 3.02.02 kit (the
# strings of 33688d39) and ours (fork voodoo2-g3-iter glide2x/cvg/init/parse.c sst1InitGetenv)
# read the same two keys under HKLM, in this order. Both read the environment first, so with --env
# these keys change nothing. They tell what the runs WITHOUT it had: 3dfx's display property sheet
# (3DFXV2PS.DLL) has the box "Don't sync buffer swaps to monitor refresh rate for Glide apps",
# which writes FX_GLIDE_SWAPINTERVAL.
GLIDE_REG_KEYS = ("Software\\3Dfx Interactive\\Voodoo2\\Glide", "Software\\3Dfx Interactive\\Voodoo2")


# REGREAD's answer for a key it cannot open: "Cannot open key: error N", N being GetLastError after
# RegOpenKeyEx (agent/src/registry.c). Error 2 or 3 says the key is not there; on Win9x that number
# need not be set, so any other answer is "not read" - the key may hold a setting nobody saw.
REG_ABSENT_RE = re.compile(r"Cannot open key: error [23]\b")


async def glide_registry(c):
    """{key: {value name: data} of EVERY value there (both Glides read any FX_* or SSTV2_* name from
    these keys, not only the swap interval), or "absent: ..." when REGREAD says the key is not
    there, or "not read: ..." when it cannot say}, read-only"""
    out = {}
    for key in GLIDE_REG_KEYS:
        st, d = await cmd(c, 'REGREAD HKLM "%s"' % key)
        text = (d or b"").decode("ascii", "replace")
        try:
            j = json.loads(d) if st != 0xFF else None
        except (ValueError, TypeError):
            j = None
        if not isinstance(j, dict):
            out[key] = "%s: %s" % ("absent" if st == 0xFF and REG_ABSENT_RE.search(text) else "not read",
                                   re.sub(r"^ERR ", "", text.strip())[:80])
            continue
        out[key] = {str(v.get("name")): v.get("data") for v in j.get("values") or [] if isinstance(v, dict)}
    return out


def cwd_shadow(chain):
    """None, or why the runs cannot start: the folder the game starts in holds a GLIDE2X.DLL, which
    Windows would load before SYSTEM's whenever none is beside the exe"""
    cwd = (chain or {}).get("cwd")
    if cwd and cwd["md5"] != "absent":
        return ("%s is there (%s). The game starts in that folder, and Windows searches it before "
                "C:\\WINDOWS\\SYSTEM, so a run with nothing beside the exe would not draw on "
                "SYSTEM's Glide. Nothing was run" % (cwd["path"], cwd["md5"]))
    return None


# The box's chat client is never stopped (as v2run.py CHAT_WHY, .243 2026-12-23)
CHAT_IMAGE = "RETRO_CHAT.EXE"
CHAT_WHY = ("left running: a console program - on Win98 a PROCKILL of one orphans its DOS VM "
            "(WINOA386.MOD), after which Windows will not shut down or restart until someone is at "
            "the box (.243, 2026-12-23). Its polls wait parked in the agent")
# v2run.py's mask: the agent's console title carries its last command
TITLE_SECRET_RE = re.compile(r"(?i)(/user:\S*|password\S*|NETMAP\s.*|net use\s.*|AUTOMAP\s.*)")


def chat_pids(proclist_json):
    """the chat client's pids in a PROCLIST answer, unsigned"""
    j = json.loads(proclist_json)
    lst = j if isinstance(j, list) else j.get("processes", [])
    return sorted(int(p["pid"]) & 0xFFFFFFFF for p in lst
                  if str(p.get("name", "")).split("\\")[-1].upper() == CHAT_IMAGE)


async def windows_up(c):
    """The DOS boxes (class tty) and dialogs (#32770) up now, read-only: [{title, class, pid}], with
    titles masked as v2run masks them. None when WINLIST cannot be read."""
    try:
        st, d = await cmd(c, "WINLIST")
        if st == 0xFF:
            return None
        j = json.loads(d)
        wins = j if isinstance(j, list) else j.get("windows", [])
        return [{"title": TITLE_SECRET_RE.sub("<masked>", str(w.get("title", ""))),
                 "class": w.get("class"), "pid": w.get("pid")}
                for w in wins if w.get("class") in ("tty", "#32770")]
    except (ValueError, TypeError, AttributeError):
        return None


async def one_run(c, a, w, h, demo):
    base = a.basedir.rstrip("\\")
    image = a.exe.replace("/", "\\").split("\\")[-1].upper()   # GLQUAKE.EXE, WINQUAKE.EXE ...
    log = base + "\\%s\\QCONSOLE.LOG" % getattr(a, "gamedir", "ID1")
    env = list(getattr(a, "env", None) or ())
    args = q1_game_args(base, w, h, a.bpp, getattr(a, "game_args", ""), demo)
    bat = None
    if env:
        # built before anything on the box changes (env_args already built every cell's)
        try:
            bat = q1_run_bat(base, a.exe.replace("/", "\\"), args, env)
        except ValueError as e:
            return dict({"demo": demo, "asked": "%dx%dx%d" % (w, h, a.bpp), "error": str(e)}, **env_fields(env))
    await cmd(c, "DELETE " + log)
    if bat is None:
        line = "LAUNCH %s\\%s %s" % (base, a.exe, args)
    else:
        await cmd(c, "MKDIR " + Q1_WORK)
        await cmd(c, "UPLOAD %s\\RUN.BAT" % Q1_WORK, binary_payload=bat)
        if await read_file(c, Q1_WORK + "\\RUN.BAT") != bat:
            return dict({"demo": demo, "asked": "%dx%dx%d" % (w, h, a.bpp),
                         "error": "%s\\RUN.BAT did not read back as written - not run" % Q1_WORK},
                        **env_fields(env))
        line = r"LAUNCH C:\WINDOWS\COMMAND.COM /E:4096 /C %s\RUN.BAT" % Q1_WORK
    t0 = time.time()
    st, d = await cmd(c, line)
    if st != 0:
        # Carry the cell: the CSV and the summary are keyed on it, and a bare
        # {"error"} used to raise KeyError there and lose EVERY run's result.
        return dict({"demo": demo, "asked": "%dx%dx%d" % (w, h, a.bpp),
                     "error": "LAUNCH failed: " + d.decode("ascii", "replace")}, **env_fields(env))
    text, m, polls = "", None, 0
    while time.time() - t0 < a.timeout:
        await asyncio.sleep(a.poll)
        polls += 1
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
           "wall_s": round(time.time() - t0, 1),
           # DOWNLOADs of qconsole.log, the first --poll s after the launch: 1 = the first already found
           # the timedemo line, so no poll landed inside the timed demo
           "polls": polls, "poll_s": a.poll}
    res.update(env_fields(env))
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
        # Never PROCKILL a faulted Win9x process: in the Win98 build VM that froze the whole guest
        # (CLAUDE.md). A game that will not quit while a dialog is up - or when WINLIST cannot say
        # whether one is - is left as it is, and the invocation stops.
        wins = await windows_up(c)
        up = None if wins is None else [x for x in wins if x["class"] == "#32770"]
        if up is None or up:
            res["left_running"] = True
            res["note"] = ("%s did not quit and %s - NOT killed (a PROCKILL of a faulted Win9x process "
                           "froze the guest); the box needs a person" % (
                               image, "WINLIST could not be read" if up is None else
                               "a dialog is up: " + ", ".join(repr(x["title"]) for x in up)[:200]))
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
            # the same guard as one_run: never PROCKILL a faulted Win9x process
            wins = await windows_up(c)
            up = None if wins is None else [x for x in wins if x["class"] == "#32770"]
            if up is None or up:
                res["left_running"] = True
                res["note"] = ("QUAKE2.EXE did not quit and %s - NOT killed (a PROCKILL of a faulted Win9x "
                               "process froze the guest); the box needs a person" % (
                                   "WINLIST could not be read" if up is None else
                                   "a dialog is up: " + ", ".join(repr(x["title"]) for x in up)[:200]))
            else:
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
    ap.add_argument("--env", action="append", default=[], metavar="NAME=VALUE",
                    help="glquake: NAME=VALUE in the game's environment (e.g. FX_GLIDE_SWAPINTERVAL=0); "
                         "the game then starts from C:\\Q1B\\RUN.BAT, which SETs each one first; "
                         "repeatable. Quake II needs none: bench.cfg sets gl_swapinterval 0")
    a = ap.parse_args()
    stages = [parse_stage(x) for x in a.stage]
    if len({n for n, _d, _p in stages}) != len(stages):
        raise SystemExit("--stage names a file twice")
    if stages and a.game != "glquake":
        raise SystemExit("--stage is for --game glquake (v2run.py stages Quake II's files)")
    a.env = env_args(a)             # SystemExit before anything on the box changes

    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    outdir = os.path.join(REPO, "scripts", "benchmarks", "results",
                          "%s_%s-%s_%s" % (a.host, a.game, a.card, stamp))
    os.makedirs(outdir, exist_ok=True)
    c = RetroConnection(a.host, int(os.environ.get("RETRO_AGENT_PORT", "9898")))
    await c.connect(SECRET, timeout=15.0)
    results, meta = [], {}
    if a.env:
        meta["env"] = dict(a.env)
        meta["env_proof"] = ENV_PROOF
        meta["batch"] = {"path": Q1_WORK + "\\RUN.BAT", "cwd": a.basedir.rstrip("\\")}
        print("env: %s - %s" % (" ".join("%s=%s" % kv for kv in a.env), ENV_PROOF), flush=True)
    chat_note = ""
    try:
        st, d = await cmd(c, "HWPROFILE")
        meta["hwprofile"] = json.loads(d)
        st, d = await cmd(c, "PROCLIST")
        meta["chat_client"] = {"pids_before": chat_pids(d), "why": CHAT_WHY}
        chat_note = "retro_chat left running" if meta["chat_client"]["pids_before"] else "retro_chat not running"
        print("%s: %s" % (CHAT_IMAGE, CHAT_WHY if meta["chat_client"]["pids_before"] else "not running"), flush=True)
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
            if a.game == "glquake":
                # which GLIDE2X.DLL the MiniGL will load, read after staging and before any run, and
                # what Glide reads when the environment does not set a variable
                meta["glide2x"] = await glide2x_chain(c, exedir, a.basedir.rstrip("\\") if a.env else LAUNCH_CWD)
                meta["glide_registry"] = await glide_registry(c)
                print("glide2x: %s" % ", ".join("%s %s" % (k, v["md5"]) for k, v in meta["glide2x"].items()), flush=True)
                print("glide registry: %s" % json.dumps(meta["glide_registry"]), flush=True)
                shadow = cwd_shadow(meta["glide2x"])
                if shadow:
                    raise RuntimeError(shadow)
            stop = False
            for part in a.matrix.split(";"):
                mode, demos = part.split(":")
                w, h = (int(x) for x in mode.split("x"))
                for demo in demos.split(","):
                    for r in range(a.runs):
                        if stop:
                            break
                        res = await (one_run_q2 if a.game == "quake2" else one_run)(c, a, w, h, demo)
                        res["run"] = r + 1
                        results.append(res)
                        print(json.dumps(res), flush=True)
                        if res.get("left_running"):
                            print("!!! %s - the remaining cells are not run" % res["note"], flush=True)
                            stop = True
        finally:
            if staged:
                meta["game_local_after"] = await restore_files(c, staged)
    finally:
        try:
            if a.env:
                # the batch holds the last cell's SET lines and command line: not left for another tool
                # to take for current. Read back: a DELETE's OK is not the post-condition.
                try:
                    await cmd(c, "DELETE %s\\RUN.BAT" % Q1_WORK)
                    meta["batch"]["removed"] = not await exists(c, Q1_WORK + "\\RUN.BAT")
                except Exception as e:  # noqa: BLE001 - report, never lose the results
                    meta["batch"]["removed"] = "unknown: %s" % e
                if meta["batch"]["removed"] is not True:
                    print("WARNING: %s\\RUN.BAT is still on the box (%s)" % (Q1_WORK, meta["batch"]["removed"]),
                          flush=True)
            await cmd(c, "LAUNCH %s\\%sDESKFIX9.EXE" % (a.basedir.rstrip("\\"),
                                                        "" if a.game == "quake2" else "VOODOO\\"))
            # No window is closed (the review of 2026-12-23, A): the dialogs and DOS boxes up now
            # are recorded, read-only. A DOS box left up holds a later restart at "Windows is
            # shutting down" (.243, 2026-12-05); scripts/fleet/safe-reboot.py closes them first.
            meta["windows_after"] = await windows_up(c)
            if meta["windows_after"] is None:
                print("WARNING: WINLIST could not be read after the runs", flush=True)
            for x in meta["windows_after"] or ():
                if x["class"] == "#32770":
                    print("!!! a dialog is up after the runs: %r - left alone" % x["title"], flush=True)
            try:
                st, d = await cmd(c, "PROCLIST")
                meta.setdefault("chat_client", {})["pids_after"] = chat_pids(d)
            except Exception as e:  # noqa: BLE001 - report, never lose the results
                meta.setdefault("chat_client", {})["pids_after"] = "unreadable: %s" % e
        finally:
            await c.close()
    hw = meta.get("hwprofile", {})
    summary = {"host": a.host, "card": a.card, "when": stamp, "exe": a.exe, "bpp": a.bpp,
               "cpu_mhz": (hw.get("cpu") or {}).get("mhz"), "agent": hw.get("agent_version"),
               "results": results, "meta": meta}
    with open(os.path.join(outdir, "results.json"), "w") as f:
        json.dump(summary, f, indent=2)
    staged_md5 = {n: _md5(dd) for n, dd, _p in stages}
    rows = [csv_row(r, a, hw, stamp, chat_note=chat_note, staged=staged_md5) for r in results]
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


def env_note(r):
    """the CSV notes' word on --env: what was set, and that the game does not show it"""
    if not r.get("env"):
        return ""
    return "env %s set by RUN.BAT, not shown by the game" % " ".join(
        "%s=%s" % kv for kv in sorted(r["env"].items()))


def csv_row(r, a, hw, stamp, chat_note="", staged=None):
    """One results.csv row - also for a run that failed before it produced a
    number (status "fail"), which is a result too. staged: {NAME: md5} of the
    files --stage put beside the exe; a staged GLIDE2X.DLL is the row's Glide."""
    osd = hw.get("os") or {}
    gpu = hw.get("gpu") or {}
    ram = hw.get("ram_mb")
    w, h, bpp = r["asked"].split("x")
    staged = staged or {}
    driver_pkg = "3dfx Voodoo2 reference 3.02.02 (Glide 2.56)"
    if "GLIDE2X.DLL" in staged:
        driver_pkg = ("Glide 2 %s staged as GLIDE2X.DLL beside the exe; 3dfx 3.02.02 kit in SYSTEM"
                      % staged["GLIDE2X.DLL"][:8])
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
            "game_exe": "quake2.exe" if a.game == "quake2" else a.exe, "driver_pkg": driver_pkg,
            "os_build": "%s %s" % (osd.get("product") or osd.get("name", ""), osd.get("version", "")),
            "agent_ver": hw.get("agent_version", ""),
            "gpu": "%s + %s" % (a.card, gpu.get("name", "")), "cpu_mhz": (hw.get("cpu") or {}).get("mhz", ""),
            "mem_avail_mb": ram or "",
            "status": "ok" if r.get("fps") else "fail",
            "notes": "; ".join(x for x in ("run %d" % r.get("run", 0), r.get("error", ""), r.get("note", ""),
                                            env_note(r),
                                            " ".join("staged %s=%s" % (n, m[:8]) for n, m in sorted(staged.items())),
                                            chat_note, a.notes) if x),
        })


if __name__ == "__main__":
    asyncio.run(main())
