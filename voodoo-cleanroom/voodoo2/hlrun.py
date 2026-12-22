#!/usr/bin/env python3
"""hlrun.py - one Half-Life 1.1.0.8 timedemo on a Win9x Voodoo 2 box, with the renderer chosen.

Voodoo 2 lane (.243; also runs against the XP build VM for the checks that need no Voodoo).
The design is results/hl1222/DESIGN.md. This is the sibling runner its section 7.2 allows:
v2run.py and v2batch.py carry another agent's uncommitted work, so the Half-Life profile lives
here and imports only the v2run helpers that are committed (Box, run_bat, gl_dll_stage,
extra_stage). Quake II's runner is not changed.

What one run does:

  - the renderer: --renderer gl (hw.dll over the MiniGL named by -gldrv), d3d (hw.dll's
    GL-on-Direct3D wrapper) or soft (sw.dll);
  - the MiniGL: the tree's own 3dfxgl.dll, or another build staged beside hl.exe under a fresh
    8.3 name (--gl-driver mgl148 --gl-dll out/minigl/mgl148.dll) and loaded with -gldrv;
  - the Glide: SYSTEM's (3dfx's 3.02.02 kit, --dll keep/stock) or ours staged game-local
    (--dll out/glide2x_v2.dll), plus g2shot's G2STOCK.DLL through --stage;
  - the timing: timedemo of our own demo (--hl-demo, staged as valve\\<name>.dem) from a per-run
    valve\\v2hl.cfg given with +exec. -condebug writes valve\\qconsole.log one line at a time
    (open, append, close), so a DOWNLOAD reads it whole; the result is the line
    "N frames S seconds F fps";
  - the quiet window: after the LAUNCH the runner closes its connection and sends nothing for
    --quiet-for seconds, then polls the log every --poll seconds. results.json counts the polls
    that may have landed inside the timed demo, and any above zero gets a '!!!' line;
  - pictures (--shots-at N,...): GoldSrc's own snapshot at fixed demo frames through a chain of
    wait aliases, with host_framerate fixed so frame N is the same moment in every run. A shot
    run is never a timing;
  - the settings on record: v2hl.cfg prints them before the demo, and 'exec v2post.cfg' is typed
    at the console after the demo and prints them again. The second print is
    the one that counts: with -toconsole the engine execs valve\\config.cfg only when the demo's
    serverinfo arrives (measured in the XP build VM, 2026-12-22: fps_max, a bind and unbindall all
    changed at that moment), so anything set before timedemo that config.cfg also sets is
    overridden, and config.cfg's unbindall drops any bind made there. --cvar overrides are
    therefore also appended to config.cfg for the run (the original is restored, md5 checked);
  - quitting: the console. After a timedemo the engine sits at the forced-up console, where a bound
    key does nothing (bind F12 quit + UIKEY F12 left hl.exe running in the VM) and a typed quit
    exits cleanly. So: TEXT:quit + RETURN, then TILDE + quit, typed only while hl.exe has the
    foreground; then - only with no dialog up - a kill, glreset9x for a GL run, and a 'killed'
    note that stops a batch;
  - putting the box back: HKCU\\Software\\Valve\\Half-Life\\Settings value by value (hl.exe writes
    EngineType from the switch at every start), valve\\config.cfg (md5 checked), every staged DLL,
    and the demo, cfg, log and snapshots deleted and checked gone. Afterwards the tree root must
    hold no glide2x/glide3x/G2STOCK/mgl*.dll: one left there would change every Half-Life, TFC and
    DMC Voodoo launch on the box, and GAMESYNC never deletes.

Rules this follows (CLAUDE.md, Win9x): agent-internal commands and LAUNCH only, no EXEC of a
shell; DOWNLOAD to read a file; the LAUNCH line under 127 characters and the game line under 127
(run_bat refuses longer); graceful closes; RETRO_CHAT.EXE stopped for the run and started again;
never PROCKILL a process with a fault dialog up.

    python3 voodoo-cleanroom/voodoo2/hlrun.py --host 192.168.1.243 --game-dir E:\\GAMES\\HalfLife1 \\
        --hl-demo ~/.retro-fleet/v2-evidence/hl1222/v2hl1.dem --nosound --env FX_GLIDE_SWAPINTERVAL=0 \\
        --gl-driver mgl148 --gl-dll voodoo-cleanroom/voodoo2/out/minigl/mgl148.dll --label b_ro
"""
import argparse
import asyncio
import datetime
import io
import json
import os
import re
import struct
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import v2run  # noqa: E402  (puts the repo, scripts/fleet and scripts/benchmarks on sys.path)
from v2run import Box, run_bat, gl_dll_stage, extra_stage, md5, names  # noqa: E402
from client.retro_protocol import RetroConnection  # noqa: E402

SECRET = v2run.SECRET
WORK = v2run.WORK                      # C:\V2 on the box: RUN.BAT, the trace, our Glide's frames
RESULTS = os.path.join(HERE, "results", "hl1222", "runs")

HL_FPS_RE = re.compile(r"(\d+) frames ([\d.]+) seconds ([\d.]+) fps")
HL_BANNER_RE = re.compile(r"Half-Life (\d+)/(\S+) \((hw|sw) build (\d+)\)")   # drawn on the console; rarely logged
HL_EXEVER_RE = re.compile(r"Exe version (\S+)")                   # 'version' prints these
HL_EXEBUILD_RE = re.compile(r"Exe build: (.+)")
HL_VENDOR_RE = re.compile(r"GL Vendor: (.*)")
HL_RENDER_RE = re.compile(r"GL Renderer: (.*)")
HL_GLVER_RE = re.compile(r"GL Version: (.*)")
HL_CVAR_RE = re.compile(r'"(\w+)" is "([^"]*)"')
# what ends a run early: the demo did not load, or the engine refused the command
HL_FATAL_RE = re.compile(r"(ERROR: demo protocol outdated|ERROR: couldn't open|Unknown command \"timedemo\""
                         r"|couldn't open \S+\.dem)", re.I)

IMAGE = "HL.EXE"
EXE = "hl.exe"
MODDIR = "valve"
CFG_NAME = "v2hl.cfg"
POST_NAME = "v2post.cfg"
SETTINGS = r"Software\Valve\Half-Life\Settings"      # HKCU; shared by every GoldSrc title on a box
MODE_NAMES = ("ScreenWidth", "ScreenHeight", "ScreenBPP", "EngineModeW", "EngineModeH", "EngineModeBPP")
SECRET_VALUE_RE = re.compile(r"key|serial|password", re.I)    # never written to results
RESTORABLE = ("REG_SZ", "REG_EXPAND_SZ", "REG_DWORD")         # what REGWRITE can write back

# the cvars printed into the log before the demo, so the run's settings are on record
PRINT_CVARS = ("fps_max", "host_framerate", "gamma", "brightness", "texgamma", "lightgamma",
               "hisound", "volume", "gl_ztrick", "gl_overbright", "gl_dither", "gl_spriteblend",
               "gl_polyoffset", "gl_max_size", "gl_round_down", "gl_picmip", "gl_keeptjunctions",
               "gl_lightholes", "gl_wateramp", "gl_palette_tex", "r_dynamic")
CVAR_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,31}$")
DEMO_NAME_RE = re.compile(r"^[a-z0-9_]{1,8}$")
# a game-local DLL that must never outlive a run in the Half-Life root (the library's HalfLife1
# holds no opengl32.dll or glide2x.dll - checked case-insensitively, 2026-12-22 - so one there is
# a run's leftover, and it would change every GoldSrc launch on the box)
LEFTOVER_RE = re.compile(r"^(glide2x|glide3x|g2stock|opengl32)\.dll$|^mgl[a-z0-9_]{0,5}\.dll$", re.I)
SHELL_9X = r"C:\WINDOWS\COMMAND.COM /E:4096 /C"
SHELL_NT = r"C:\WINDOWS\system32\cmd.exe /C"
GLRESET = r"C:\RETRO_AGENT\GLRESET9.EXE"
WINTEXT = r"C:\RETRO_AGENT\WINTEXT9.EXE"       # scripts/fleet/win9x/wintext9x.c
WINTEXT_OUT = r"C:\RETRO_AGENT\WINTEXT.TXT"
DIALOG_RE = re.compile(r'^DIALOG hwnd=(\w+) "(.*?)" rect=(-?\d+),(-?\d+),(-?\d+),(-?\d+) fg=(\d)', re.M)
CONTROL_RE = re.compile(r'^  \[(.*?)\] id=(-?\d+) (DISABLED )?(CHECKED )? rect=(-?\d+),(-?\d+),(-?\d+),(-?\d+) '
                        r'text="(.*?)"(?=\r?\n(?:  \[|DIALOG |--end--)|\r?\n?\Z)', re.M | re.S)
FAULT_RE = re.compile(r"(\S+) caused an? (.+?) in\s+module (\S+) at ([0-9A-Fa-f]{4}:[0-9A-Fa-f]{8})", re.S)


# ---- pure parts (tests/python/test_v2run_hl.py) ----------------------------------------------
def parse_mode(text):
    """(w, h, bpp) of '640x480' or '640x480x16' (bpp 16: no Voodoo 1/2 has a 32-bit mode)"""
    m = re.match(r"^(\d{3,4})x(\d{3,4})(?:x(16|24|32))?$", text or "")
    if not m:
        raise ValueError("--mode wants WxH or WxHxBPP, not %r" % text)
    return int(m.group(1)), int(m.group(2)), int(m.group(3) or 16)


def mode_values(w, h, bpp=16):
    """the HKCU Settings values HLV9X.REG writes for a mode - the engine's EngineMode* and the
    launcher's Screen* are two sets, and both have to agree"""
    return {"ScreenWidth": w, "ScreenHeight": h, "ScreenBPP": bpp,
            "EngineModeW": w, "EngineModeH": h, "EngineModeBPP": bpp}


def hl_args(renderer, gldrv="3dfxgl.dll", w=640, h=480, nosound=False, windowed=False, extra=()):
    """hl.exe's command line after the exe name: the launcher's own switches (-nosierra -full
    -gl -gldrv ... -w -h -toconsole) plus -nocdaudio (the demo's cd commands would otherwise spin
    whatever disc is in the drive mid-timing), -condebug (the log), [-nosound] and +exec of the
    run's cfg, which runs after valve.rc's autoexec.cfg - so its settings win."""
    a = ["-nosierra", "-windowed" if windowed else "-full"]
    if renderer == "gl":
        if not re.match(r"^[A-Za-z0-9_]{1,8}\.dll$", gldrv or ""):
            raise ValueError("-gldrv wants an 8.3 .dll name, not %r" % gldrv)
        a += ["-gl", "-gldrv", gldrv]
    elif renderer == "d3d":
        a.append("-d3d")
    elif renderer == "soft":
        a.append("-soft")
    else:
        raise ValueError("--renderer is gl, d3d or soft, not %r" % renderer)
    a += ["-w", str(w), "-h", str(h), "-toconsole", "-nocdaudio", "-condebug"]
    if nosound:
        a.append("-nosound")
    a += list(extra)
    a += ["+exec", CFG_NAME]
    return " ".join(a)


def game_line(args):
    return "%s %s" % (EXE, args)


def wait_words(n):
    """the alias words that wait n frames: w100 n//100 times, w10, then single waits"""
    if n < 0:
        raise ValueError("cannot wait %d frames" % n)
    return ["w100"] * (n // 100) + ["w10"] * ((n % 100) // 10) + ["wait"] * (n % 10)


def shot_aliases(frames):
    """alias lines that take a snapshot at each of `frames`, counted in frames from the line
    after timedemo (the command buffer runs once a frame and each wait ends one frame's run)"""
    frames = sorted(set(int(f) for f in frames))
    if not frames or frames[0] <= 0:
        raise ValueError("--shots-at wants frame numbers above 0, not %r" % (frames,))
    lines = ['alias w10 "%s"' % ";".join(["wait"] * 10), 'alias w100 "%s"' % ";".join(["w10"] * 10)]
    prev = 0
    for i, f in enumerate(frames, 1):
        words = wait_words(f - prev) + ["snapshot"]
        words.append("v2s%d" % (i + 1) if i < len(frames) else "echo V2HL_SHOTS_DONE")
        lines.append('alias v2s%d "%s"' % (i, ";".join(words)))
        prev = f
    return lines


def check_cvars(cvars):
    for name, value in cvars:
        if not CVAR_NAME_RE.match(name or "") or value is None or any(c in value for c in '";\r\n') \
                or value != value.strip():
            raise ValueError("--cvar %s=%s: a cvar name and a value without quotes, ';' or line "
                             "breaks" % (name, value))


# GoldSrc demo frames (the HL SDK's demo_info_t; hldemo's layout): a 9-byte header (type, float
# time, int frame), then per type: 0/1 a network message (436 bytes of demo_info, 7 sequence
# ints, an int length and the message), 2 none, 3 a 64-byte console command, 4 32 bytes of
# client data, 5 the end of the segment, 6 an 84-byte event, 7 8 bytes of weapon animation,
# 8 a sound (two ints, the sample name, 16 bytes), 9 a buffer (int length + data).
DEMO_INFO = 436
DEMO_VIEWPORT = 4 + 208          # timestamp, then ref_params_t.viewport[4] at 208
DEMO_HARDWARE = 4 + 192          # ref_params_t.hardware


def demo_frames(d):
    """(offset of each network frame's demo_info, segment index) for every network frame, walking
    the directory's segments exactly; raises ValueError on anything it cannot account for"""
    if d[:8] != b"HLDEMO\0\0":
        raise ValueError("no HLDEMO header")
    diroff = struct.unpack_from("<I", d, 540)[0]
    n = struct.unpack_from("<i", d, diroff)[0]
    if not 0 < n < 64:
        raise ValueError("%d directory entries" % n)
    out = []
    for i in range(n):
        off, length = struct.unpack_from("<ii", d, diroff + 4 + i * 92 + 84)
        p, end = off, off + length
        while True:
            if p + 9 > end:
                raise ValueError("segment %d runs past its end at %d" % (i, p))
            typ = d[p]
            p += 9
            if typ in (0, 1):
                out.append((p, i))
                p += DEMO_INFO + 28
                p += 4 + struct.unpack_from("<i", d, p)[0]
            elif typ == 2:
                pass
            elif typ in (3, 4, 6, 7):
                p += {3: 64, 4: 32, 6: 84, 7: 8}[typ]
            elif typ == 5:
                break
            elif typ == 8:
                p += 8 + struct.unpack_from("<i", d, p + 4)[0] + 16
            elif typ == 9:
                p += 4 + struct.unpack_from("<i", d, p)[0]
            else:
                raise ValueError("frame type %d at %d" % (typ, p - 9))
    return out


def demo_viewports(d):
    """{(x, y, w, h): count} over the recorded network frames"""
    got = {}
    for p, _ in demo_frames(d):
        vp = struct.unpack_from("<4i", d, p + DEMO_VIEWPORT)
        got[vp] = got.get(vp, 0) + 1
    return got


def demo_with_viewport(d, w, h):
    """the demo with every recorded viewport that is not 0,0,0,0 rewritten to 0,0,w,h, and how many
    were rewritten. hw.dll (GL and -d3d) draws the 3D view into the viewport the demo recorded; sw.dll
    ignores it. v2hl1 was recorded by the software renderer at 400x300, so played as recorded it
    put the 3D view in a 400x300 corner of a 640x480 screen under every hardware renderer (measured
    on .243, 2026-12-22: snapshots and the -d3d GDI frames). Nothing else in the demo changes."""
    b = bytearray(d)
    n = 0
    for p, _ in demo_frames(d):
        if struct.unpack_from("<4i", d, p + DEMO_VIEWPORT) != (0, 0, 0, 0):
            struct.pack_into("<4i", b, p + DEMO_VIEWPORT, 0, 0, w, h)
            n += 1
    return bytes(b), n


def hl_cfg(demo, cvars=(), shots=(), host_framerate="0.04"):
    """valve\\v2hl.cfg: the settings printed, then timedemo and hideconsole. It holds no quit: a
    demo's end must never reach Host_Quit_f with an argument (the quit-prompt path), and the runner
    types quit at the console afterwards.

    hideconsole: with -toconsole the console stays half down for the whole timedemo - measured in
    the XP build VM (vm/experiments/console_down_frame*.png) - so every frame would also draw the
    console over the top half, a cost no player sees. Typed on the line after timedemo it is gone
    from the first demo frame (hideconsole_frame120.png); after the demo the engine forces the
    console up again, which is where the runner types.

    A shot run fixes the game clock (host_framerate, the demo's recorded frame time at fps_max 25,
    which config.cfg does not set, so it survives the exec at the demo's serverinfo) and runs the
    snapshot chain after timedemo. The chain's aliases survive that exec (measured)."""
    if not DEMO_NAME_RE.match(demo or ""):
        raise ValueError("the demo name is an 8.3 stem (a-z, 0-9, _), not %r" % demo)
    check_cvars(cvars)
    if shots and not re.match(r"^\d+(\.\d+)?$", host_framerate or ""):
        raise ValueError("host_framerate %r is not a number" % host_framerate)
    lines = ["// written per run by voodoo-cleanroom/voodoo2/hlrun.py - deleted after the run",
             'con_notifytime "0"', 'developer "0"', "echo V2HL begin", "version", "gl_dump"]
    lines += print_names(cvars)
    lines += ['%s "%s"' % kv for kv in cvars]
    if shots:
        lines.append('host_framerate "%s"' % host_framerate)
        lines += shot_aliases(shots)
    lines.append("echo V2HL timedemo")
    lines.append("timedemo %s" % demo)
    lines.append("hideconsole")
    if shots:
        lines.append("v2s1")
    if any(len(ln) > 200 for ln in lines):
        raise ValueError("a v2hl.cfg line is longer than 200 characters (a 307-character alias "
                         "line was dropped silently in the VM)")
    return ("\r\n".join(lines) + "\r\n").encode("ascii")


def print_names(cvars=()):
    return list(PRINT_CVARS) + [n for n, _ in cvars if n not in PRINT_CVARS]


def post_cfg(cvars=()):
    """valve\\v2post.cfg, typed as 'exec v2post.cfg' at the console after the demo: the settings the
    demo really ran with (config.cfg was executed at its serverinfo), and gl_dump again"""
    check_cvars(cvars)
    lines = ["// written per run by voodoo-cleanroom/voodoo2/hlrun.py - deleted after the run",
             "echo V2HL post", "version", "gl_dump"] + print_names(cvars) + ["echo V2HL post end"]
    return ("\r\n".join(lines) + "\r\n").encode("ascii")


def config_with_overrides(original, cvars):
    """valve\\config.cfg for the run: the box's own bytes, then the --cvar overrides, so they are
    still in force after the engine execs config.cfg at the demo's serverinfo"""
    check_cvars(cvars)
    if not cvars:
        return original
    tail = "\r\n// hlrun.py overrides for one run - the original is put back afterwards\r\n"
    tail += "".join('%s "%s"\r\n' % kv for kv in cvars)
    sep = b"" if original.endswith(b"\n") or not original else b"\r\n"
    return original + sep + tail.encode("ascii")


def parse_log(text):
    """what a run's qconsole.log says: the frames line, the exe version, gl_dump's strings and the
    printed cvars - from the post-demo print (v2post) when it is there, which is what the demo ran
    with, else from the pre-demo print. cvars_pre keeps the first print."""
    text = text or ""
    out = {}
    m = HL_FPS_RE.search(text)
    if m:
        out.update(frames=int(m.group(1)), seconds=float(m.group(2)), fps=float(m.group(3)))
    pre, _, post = text.partition("V2HL post")
    b = HL_BANNER_RE.search(text)
    if b:
        out["banner"] = b.group(0)
        out["engine"] = b.group(3)                    # hw or sw
    for key, rx in (("exe_version", HL_EXEVER_RE), ("exe_build", HL_EXEBUILD_RE)):
        g = rx.search(text)
        if g:
            out[key] = g.group(1).strip()
    for key, rx in (("gl_vendor", HL_VENDOR_RE), ("gl_renderer", HL_RENDER_RE), ("gl_version", HL_GLVER_RE)):
        g = rx.search(post) or rx.search(pre)
        if g:
            out[key] = g.group(1).strip()
    out["cvars_pre"] = dict(HL_CVAR_RE.findall(pre))
    out["cvars"] = dict(HL_CVAR_RE.findall(post)) if post else dict(out["cvars_pre"])
    out["post_printed"] = bool(post) and "V2HL post end" in post
    f = HL_FATAL_RE.search(text)
    if f:
        out["fatal"] = f.group(0)
    return out


def reg_values(regread_text):
    """{name: (type, data)} of a REGREAD key answer (values only)"""
    j = json.loads(regread_text)
    return {v["name"]: (v.get("type"), v.get("data")) for v in j.get("values", [])}


FP_KEY_FILE = os.path.expanduser("~/.retro-fleet/hlrun-fp.key")


def fp_key(path=FP_KEY_FILE):
    """the host-local secret behind fingerprint(): made once, 0600, never in the repo"""
    try:
        with open(path, "rb") as f:
            k = f.read()
        if len(k) >= 32:
            return k
    except FileNotFoundError:
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    k = os.urandom(32)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(k)
    return k


def fingerprint(value, key=None):
    """a keyed fingerprint of a secret value: enough to tell 'unchanged' from 'changed', and - unlike
    an md5 - no help to anyone holding the public repo (a 13-digit CD key's md5 falls to a brute
    force in minutes)"""
    import hmac
    return hmac.new(key or fp_key(), value.encode("latin-1", "replace"), "sha256").hexdigest()[:16]


def redacted(values, key=None):
    """the registry values for results.json: a value whose name says key/serial/password is kept as
    a keyed fingerprint and its length, never its text and never a plain hash (HKCU\\...\\Settings
    holds the CD key as "Key")"""
    out = {}
    for name, (t, d) in sorted(values.items()):
        if SECRET_VALUE_RE.search(name) and isinstance(d, str):
            out[name] = {"type": t, "fp": fingerprint(d, key), "len": len(d), "redacted": True}
        else:
            out[name] = {"type": t, "data": d}
    return out


def writable(name, t, data):
    """can REGWRITE put this value back exactly, without the agent's command log carrying a secret?
    (REGWRITE's value name is one token, its data the rest of the line with leading blanks dropped,
    and the agent logs the first 80 characters of every command)"""
    return (t in RESTORABLE and name and " " not in name and not SECRET_VALUE_RE.search(name)
            and not any(c in str(data) for c in "\r\n") and str(data) == str(data).lstrip())


def reg_restore_plan(before, after):
    """(writes, cannot, new) to put the key back as it was: writes = [(name, type, data)] for every
    value that changed or went missing and REGWRITE can write; cannot = the ones it cannot (a binary
    value, a name with a blank, a key/serial value); new = names the run added. A new value is
    reported, never deleted: REGDELETE deletes a whole KEY, recursively, and this key is every
    GoldSrc title's on the box."""
    writes, cannot = [], []
    for name, (t, d) in sorted(before.items()):
        if after.get(name) == (t, d):
            continue
        if writable(name, t, d):
            writes.append((name, t, d))
        else:
            cannot.append(name)
    new = sorted(n for n in after if n not in before)
    return writes, cannot, new


def regwrite_cmd(name, t, data):
    if not writable(name, t, data):
        raise ValueError("REGWRITE cannot carry %r" % name)
    if t == "REG_DWORD":
        data = str(int(data))
    return "REGWRITE HKCU %s %s %s %s" % (SETTINGS, name, t, data)


def leftovers(entries, allowed=()):
    """the Glide/MiniGL DLLs in a DIRLIST of the Half-Life root that are not `allowed`"""
    allowed = {a.lower() for a in allowed}
    return sorted(e["name"] for e in entries
                  if not e.get("is_dir") and LEFTOVER_RE.match(e["name"]) and e["name"].lower() not in allowed)


def polls_during_demo(miss_times, seen_at, seconds, poll):
    """how many of the polls that did NOT find the frames line may have landed inside the timed
    demo. The demo ended after the last miss and by seen_at, and lasted `seconds`, so it began
    after (last miss - seconds): a miss later than seen_at - seconds - poll may have overlapped."""
    if seen_at is None or seconds is None:
        return len(miss_times)
    return sum(1 for t in miss_times if t > seen_at - seconds - poll)


SNAP_RE = re.compile(r"^[a-z0-9_]{1,16}\d{4}\.bmp$", re.I)      # hw.dll/sw.dll: "%s%04d.bmp"


def new_shots(before_names, after_entries):
    """the snapshot BMPs this run wrote: <map>NNNN.bmp files that were not there before (a
    snapshot takes the next free number, so old ones shift the numbering), in number order"""
    before = {n.lower() for n in before_names}
    return sorted((e["name"] for e in after_entries
                   if not e.get("is_dir") and SNAP_RE.match(e["name"]) and e["name"].lower() not in before),
                  key=str.lower)


def dialogs(winlist_text, ignore=()):
    """[{hwnd, title, pid}] of the #32770 windows in a WINLIST answer, less the hwnds in `ignore`
    (the ones already up before the launch, which --allow-dialog let stand)"""
    j = json.loads(winlist_text)
    wins = j if isinstance(j, list) else j.get("windows", [])
    skip = {d.get("hwnd") if isinstance(d, dict) else d for d in ignore}
    return [{"hwnd": w.get("hwnd"), "title": w.get("title", ""), "pid": w.get("pid")}
            for w in wins if w.get("class") == "#32770" and w.get("hwnd") not in skip]


def foreground(winlist_text):
    j = json.loads(winlist_text)
    return {} if isinstance(j, list) else (j.get("foreground") or {})


ENGINE_TYPE = {"soft": 1, "gl": 2, "d3d": 3}


def engine_from_registry(after_run):
    """which engine DLL hl.exe loaded, from the Settings values the run left: EngineDLL where the
    tree's install wrote one (the XP VM), else EngineType, which hl.exe writes from its switch at
    every start - 2 and 3 load hw.dll, anything else sw.dll (hl.exe 0x423b40-0x423d40, 0x463cae)"""
    ed = (after_run.get("EngineDLL") or {}).get("data")
    et = (after_run.get("EngineType") or {}).get("data")
    out = {"engine_dll": ed, "engine_type_after": et}
    if ed:
        out["engine_dll_from"] = "EngineDLL"
    elif isinstance(et, int):
        out["engine_dll"] = "hw.dll" if et in (2, 3) else "sw.dll"
        out["engine_dll_from"] = "EngineType=%d" % et
    return out


def run_checks(res, renderer, staged_glide, trace_wanted, expect_minigl_md5=None):
    """the '!!!' lines: what this run cannot prove about which engine, renderer, MiniGL and Glide
    drew it, and anything that makes it not a clean timing"""
    out = []
    want_dll = "sw.dll" if renderer == "soft" else "hw.dll"
    eng = (res.get("engine_dll") or "").lower() or None
    if eng is None:
        out.append("!!! EngineDLL could not be read after the run - which engine ran is unknown")
    elif eng != want_dll:
        out.append("!!! hl.exe recorded EngineDLL=%s, not %s - another engine ran" % (eng, want_dll))
    et = res.get("engine_type_after")
    if isinstance(et, int) and et != ENGINE_TYPE[renderer]:
        out.append("!!! hl.exe recorded EngineType=%d, not %d - it parsed another renderer switch"
                   % (et, ENGINE_TYPE[renderer]))
    ren, ven = res.get("gl_renderer"), res.get("gl_vendor")
    if renderer == "gl":
        if ren is None:
            out.append("!!! no gl_dump 'GL Renderer:' line - which GL driver drew is unknown")
        elif not ren.startswith(v2run.MINIGL_RENDERERS):
            out.append("!!! GL Renderer is %r, not a 3dfx MiniGL's" % ren)
        md = (res.get("minigl") or {}).get("md5")
        if expect_minigl_md5 and md != expect_minigl_md5:
            out.append("!!! the MiniGL -gldrv named reads md5 %s on the box, not %s" % (md, expect_minigl_md5))
    elif renderer == "d3d":
        if ren is None or "Direct3D" not in (ren or "") or "Microsoft" not in (ven or ""):
            out.append("!!! gl_dump does not say Microsoft Corp. / Direct3D (vendor %r, renderer %r)" % (ven, ren))
    elif renderer == "soft" and (ren or ven):
        out.append("!!! a software run printed GL strings (%r / %r)" % (ven, ren))
    if trace_wanted and staged_glide and not res.get("trace_lines"):
        out.append("!!! our glide2x.dll was staged and no trace came back - it did not run, so these "
                   "numbers belong to another Glide")
    if res.get("fps") is not None and not res.get("post_printed"):
        out.append("!!! the post-demo print (v2post) is missing - the settings on record are the ones "
                   "from before config.cfg was executed")
    if res.get("polls_during_demo"):
        out.append("!!! %d poll(s) of the box may have landed inside the timed demo (--quiet-for too short)"
                   % res["polls_during_demo"])
    if res.get("shots_wanted") and res.get("fps") is not None:
        out.append("!!! a shot run (snapshots and a fixed host_framerate) - not a timing")
    if res.get("screens"):
        out.append("!!! agent SCREENSHOTs were taken during the run - not a timing")
    return out


# ---- the box ---------------------------------------------------------------------------------
class HLBox(Box):
    async def text(self, cmd):
        st, d = await self.cmd(cmd)
        if st == 0xFF:
            raise RuntimeError("%s -> %s" % (cmd[:60], d[:200]))
        return d.decode("latin-1", "replace")

    async def dirlist(self, folder):
        st, d = await self.cmd("DIRLIST " + folder)
        if st == 0xFF:
            return None
        return json.loads(d)

    async def winlist(self):
        try:
            return await self.text("WINLIST")
        except Exception:  # noqa: BLE001 - an unreadable WINLIST is reported as such
            return None

    async def regread(self, root, path):
        st, d = await self.cmd("REGREAD %s %s" % (root, path))
        if st == 0xFF:
            return None
        return reg_values(d)


def save(out, name, data):
    with open(os.path.join(out, name), "wb" if isinstance(data, bytes) else "w") as f:
        f.write(data)


def bmp_to_png(data, path):
    from PIL import Image
    Image.open(io.BytesIO(data)).save(path, optimize=True)


async def connect(host, port):
    c = RetroConnection(host, port)
    await c.connect(SECRET, timeout=20.0)
    return c


async def close(c):
    try:
        await c.close()
    except Exception:  # noqa: BLE001 - a close that fails is not worth losing a run over
        pass


def parse_wintext(text):
    """wintext9x's WINTEXT.TXT -> [{hwnd, title, rect, fg, controls: [{cls, id, text, rect}]}]; a
    control's text may hold line breaks (a fault dialog's details)"""
    out = []
    heads = list(DIALOG_RE.finditer(text or ""))
    for i, m in enumerate(heads):
        body = text[m.end():heads[i + 1].start() if i + 1 < len(heads) else len(text)]
        ctl = [{"cls": c.group(1), "id": int(c.group(2)), "enabled": not c.group(3),
                "rect": tuple(int(c.group(k)) for k in (5, 6, 7, 8)), "text": c.group(9)}
               for c in CONTROL_RE.finditer(body)]
        out.append({"hwnd": m.group(1), "title": m.group(2), "fg": m.group(7) == "1",
                    "rect": tuple(int(m.group(k)) for k in (3, 4, 5, 6)), "controls": ctl})
    return out


def fault_dialogs(parsed):
    """the 'has performed an illegal operation' dialogs among parse_wintext()'s"""
    return [d for d in parsed if any("illegal operation" in c["text"] for c in d["controls"])]


def button(dialog, label):
    """the centre of the dialog's push button whose text starts with label (& ignored), or None"""
    for c in dialog["controls"]:
        if c["cls"].lower() == "button" and c["text"].replace("&", "").startswith(label) and c["enabled"]:
            l, t, r, b = c["rect"]
            return (l + r) // 2, (t + b) // 2
    return None


def fault_summary(details):
    m = FAULT_RE.search(details or "")
    if not m:
        return None
    return {"program": m.group(1), "kind": " ".join(m.group(2).split()), "module": m.group(3),
            "address": m.group(4)}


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


def dialog_texts(parsed):
    """[{title, text}] for every dialog in a parsed WINTEXT dump: its static and edit texts joined,
    so a message box's message is on record"""
    out = []
    for d in parsed:
        txt = [c["text"] for c in d["controls"] if c["cls"].lower() in ("static", "edit") and c["text"].strip()]
        out.append({"title": d["title"], "text": " | ".join(t.replace("\r\n", " ").replace("\n", " ") for t in txt)[:600],
                    "buttons": [c["text"].replace("&", "") for c in d["controls"] if c["cls"].lower() == "button"]})
    return out


def is_launcher_menu(d):
    """hl.exe's own menu (the WON launcher: a 'Half-Life' #32770 of picture buttons and no text).
    It can show for a moment while the engine loads (seen under our Glide, 2026-12-22: 640x480 at
    0,0, buttons 1016/1017/1021/1015/1018/1024/1 and 1173/1174) and is no error"""
    btn = [c for c in d["controls"] if c["cls"].lower() == "button"]
    txt = [c for c in d["controls"] if c["cls"].lower() in ("static", "edit") and c["text"].strip()]
    return d["title"] == "Half-Life" and not txt and len(btn) >= 5


async def dialog_capture(box, out, tag):
    """photograph and read (WINTEXT9) the dialogs up now; touches nothing"""
    rec = {}
    try:
        st, bmp = await box.cmd("SCREENSHOT 0")
        bmp_to_png(bmp, os.path.join(out, "%s.png" % tag))
        rec["png"] = "%s.png" % tag
    except Exception as e:  # noqa: BLE001
        rec["screenshot_error"] = str(e)[:100]
    t = await read_dialogs(box)
    if t is not None:
        save(out, "%s_wintext.txt" % tag, t)
        parsed = parse_wintext(t)
        rec["dialogs"] = dialog_texts(parsed)
        rec["launcher_menu_hwnds"] = [d["hwnd"] for d in parsed if is_launcher_menu(d)]
        rec["only_launcher_menu"] = bool(parsed) and all(is_launcher_menu(d) for d in parsed)
    return rec


async def fault_close(box, out):
    """a Win9x fault dialog over hl.exe: photograph it, open its Details (its own button), keep the
    text, then press its own Close button and wait for hl.exe to go. A faulted Win9x process is
    never PROCKILLed (CLAUDE.md: that froze the Win98 build VM). Any other dialog is left alone."""
    rec = {}

    async def shot(name):
        try:
            st, bmp = await box.cmd("SCREENSHOT 0")
            bmp_to_png(bmp, os.path.join(out, name))
            rec.setdefault("pngs", []).append(name)
        except Exception as e:  # noqa: BLE001
            rec.setdefault("errors", []).append("%s: %s" % (name, str(e)[:100]))

    await shot("fault_1.png")
    t = await read_dialogs(box)
    if t is None:
        rec["what"] = "WINTEXT9 gave nothing - the dialog was left alone"
        return rec
    save(out, "fault_wintext_1.txt", t)
    fd = fault_dialogs(parse_wintext(t))
    if not fd:
        rec["what"] = "the dialog is not a fault dialog - left alone"
        return rec
    d = fd[0]
    rec["title"] = d["title"]
    det = button(d, "Details")
    if det:
        await box.cmd("UICLICK %d %d" % det)
        await asyncio.sleep(2.0)
        t2 = await read_dialogs(box)
        if t2:
            save(out, "fault_wintext_2.txt", t2)
            fd2 = fault_dialogs(parse_wintext(t2))
            if fd2:
                d = fd2[0]
        await shot("fault_2.png")
    details = max((c["text"] for c in d["controls"] if c["cls"].lower() == "edit"), key=len, default="")
    rec["details"] = details[:1200]
    rec["summary"] = fault_summary(details)
    cl = button(d, "Close")
    if not cl:
        rec["what"] = "no Close button found - left alone"
        return rec
    await box.cmd("UICLICK %d %d" % cl)
    rec["closed_with"] = "its Close button"
    for _ in range(10):
        await asyncio.sleep(3)
        if not await box.running(IMAGE):
            rec["hl_exited"] = True
            break
    return rec


async def glreset(box):
    """hand the monitor back to the 2D card after a KILLED Glide game (scripts/fleet/win9x/glreset9x.c)"""
    if not await box.exists(GLRESET):
        return "GLRESET9.EXE not on the box"
    await box.cmd("LAUNCH " + GLRESET)
    for _ in range(20):
        await asyncio.sleep(1.5)
        t = await box.read(r"C:\RETRO_AGENT\GLRESET.TXT")
        if t and t.decode("latin-1", "replace").startswith(("OK", "FAIL")):
            return t.decode("latin-1", "replace").strip()
    return "no verdict in 30 s"


def pids_of(proclist_text, image=IMAGE):
    """the pids of `image` in a PROCLIST answer, unsigned (WINLIST reports them signed on 9x)"""
    j = json.loads(proclist_text)
    lst = j if isinstance(j, list) else j.get("processes", [])
    return {int(p["pid"]) & 0xFFFFFFFF for p in lst if p["name"].split("\\")[-1].upper() == image}


def game_has_focus(winlist_text, pids):
    """True when the foreground window is hl.exe's and not a dialog: only then may keys be typed
    (a key goes to the FOCUSED window, whatever it is)"""
    fg = foreground(winlist_text)
    try:
        pid = int(fg.get("pid")) & 0xFFFFFFFF
    except (TypeError, ValueError):
        return False
    return pid in pids and fg.get("class") != "#32770"


async def focus_check(box):
    st, d = await box.cmd("PROCLIST")
    pids = pids_of(d) if st != 0xFF else set()
    wl = await box.winlist()
    return pids, wl, bool(wl) and game_has_focus(wl, pids)


async def type_line(box, text):
    """type one console line into the game, if (and only if) the game has the focus"""
    pids, wl, ok = await focus_check(box)
    if not ok:
        return False
    await box.cmd("UIKEY TEXT:" + text)
    await asyncio.sleep(0.5)
    await box.cmd("UIKEY RETURN")
    return True


async def quit_game(box, res, ignore=(), demo_done=True):
    """the console quit (the engine sits at the forced-up console after a timedemo), then TILDE +
    quit, each typed only while hl.exe has the focus; then - with no dialog up - a kill. With the
    demo not finished the console is down, so TILDE comes first: typed letters would otherwise
    reach the game's key binds"""
    steps = (("console quit", ()), ("TILDE + console quit", ("UIKEY TILDE",)))
    if not demo_done:
        steps = steps[::-1]
    for how, before in steps:
        pids, wl, ok = await focus_check(box)
        if not pids:
            return "already gone"
        if not ok:
            res.setdefault("quit_focus", []).append(foreground(wl) if wl else None)
            break
        for k in before:
            await box.cmd(k)
            await asyncio.sleep(2.5)    # the console's slide; a letter typed sooner was lost ('quit' -> 'uit')
        await type_line(box, "quit")
        for _ in range(10):
            await asyncio.sleep(3)
            if not await box.running(IMAGE):
                return how
    if not await box.running(IMAGE):
        return "exited"
    wl = await box.winlist()
    d = dialogs(wl, ignore) if wl else None
    if d:
        res["dialogs_at_quit"] = d
        return "not quit; a dialog is up - left alone (never PROCKILL a faulted Win9x process)"
    if res.get("dialog_during"):
        res["dialog_during_gone_by_quit"] = True     # the one seen while polling closed by itself
    await box.kill(IMAGE)
    await asyncio.sleep(3)
    res["killed"] = True
    res["note"] = "hl.exe had to be killed: DirectSound may be degraded and the passthrough may need glreset9x"
    return "killed"


async def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--host", default="192.168.1.243")
    ap.add_argument("--port", type=int, default=9898)
    ap.add_argument("--game-dir", default=r"E:\GAMES\HalfLife1")
    ap.add_argument("--renderer", choices=("gl", "d3d", "soft"), default="gl")
    ap.add_argument("--gl-driver", default="3dfxgl", help="the -gldrv stem (3dfxgl = the tree's own)")
    ap.add_argument("--gl-dll", default="", help="a MiniGL build staged as <gl-driver>.dll for the run")
    ap.add_argument("--dll", default="keep", help="glide2x.dll in the root for the run: FILE, stock or keep")
    ap.add_argument("--stage", action="append", default=[], metavar="NAME=FILE",
                    help="an extra 8.3 DLL beside hl.exe for the run (g2shot's G2STOCK.DLL)")
    ap.add_argument("--mode", default="640x480x16")
    ap.add_argument("--nosound", action="store_true", help="-nosound (the 'renderer only' condition)")
    ap.add_argument("--windowed", action="store_true", help="-windowed instead of -full (the XP VM)")
    ap.add_argument("--extra-arg", action="append", default=[], help="another hl.exe switch (counted in the 126)")
    ap.add_argument("--env", action="append", default=[], type=lambda kv: tuple(kv.split("=", 1)),
                    help="NAME=VALUE set in RUN.BAT before the game")
    ap.add_argument("--gamma-pin", action="store_true",
                    help="set SSTV2_GAMMA=1.000000 in RUN.BAT. Off by default: hw.dll sets it only when "
                         "its second QGL_Init string contains '3dfxgamma' (the helper at 0x1001e3d0 is "
                         "MSVC strstr), which the staged launch never passes - so as played, Glide's own "
                         "gamma applies. Gamma is the DAC table: no speed, and no capture sees it")
    ap.add_argument("--cvar", action="append", default=[], type=lambda kv: tuple(kv.split("=", 1)),
                    help="NAME=VALUE set in v2hl.cfg before timedemo")
    ap.add_argument("--hl-demo", required=True, help="the demo file on this host")
    ap.add_argument("--demo-md5", default="", help="refuse a --hl-demo whose md5 is not this")
    ap.add_argument("--demo-name", default="v2hl1")
    ap.add_argument("--demo-viewport", default="mode", choices=("mode", "keep"),
                    help="mode (default): rewrite the demo's recorded viewport to the run's mode before "
                         "staging it; keep: play it as recorded (v2hl1: 400x300, a corner of the screen "
                         "under hw.dll)")
    ap.add_argument("--shots-at", default="", help="snapshot at these demo frames (sets host_framerate)")
    ap.add_argument("--host-framerate", default="0.04")
    ap.add_argument("--fx-shots", default="", help="FX_V2_SHOT_SWAPS for our Glide or g2shot (swap numbers)")
    ap.add_argument("--no-trace", action="store_true")
    ap.add_argument("--screenshot-at", default="", help="agent SCREENSHOTs at these seconds after the "
                    "launch (a deliberate poke: the -d3d device proof, never a timing)")
    ap.add_argument("--quiet-for", type=float, default=0.0, help="seconds after the launch with no agent command")
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--poll", type=int, default=8)
    ap.add_argument("--shell", default=SHELL_9X, help="what LAUNCH starts RUN.BAT with (the XP VM: %s)" % SHELL_NT)
    ap.add_argument("--allow-dialog", action="store_true", help="launch even with a #32770 already up")
    ap.add_argument("--read-quake-key", action="store_true",
                    help="record HKLM\\Software\\Microsoft\\Quake (the Direct3D wrapper's Emulation switch)")
    ap.add_argument("--displaycfg", action="store_true", help="DISPLAYCFG get before and after")
    ap.add_argument("--condition", default="", help="a label for results.json (as-played, renderer-only)")
    ap.add_argument("--arm", default="", help="a label for results.json (a, b, c, d, e, x, v)")
    ap.add_argument("--out-root", default=RESULTS)
    ap.add_argument("--print", action="store_true", help="print RUN.BAT and v2hl.cfg and stop")
    ap.add_argument("--label", default="run")
    ap.add_argument("--restore-from", default="", metavar="DIR",
                    help="put the box back after a run that stopped with hl.exe still up (a dialog), "
                         "once a person or the operator has closed it: reads DIR/results.json and the "
                         "originals saved there, and records the outcome in DIR/restore.json")
    ap.add_argument("--glreset", action="store_true", help="with --restore-from: run glreset9x as well")
    if argv is None:
        argv = sys.argv[1:]
    if "--restore-from" in argv:
        ap.set_defaults(hl_demo="unused")
        for act in ap._actions:
            if act.dest == "hl_demo":
                act.required = False
    a = ap.parse_args(argv)
    if a.restore_from:
        return await restore_only(a)

    w, h, bpp = parse_mode(a.mode)
    gd = a.game_dir.rstrip("\\")
    mod = gd + "\\" + MODDIR
    shots = [int(x) for x in a.shots_at.split(",") if x.strip()]
    fx_shots = [int(x) for x in a.fx_shots.split(",") if x.strip()]
    sshots = [float(x) for x in a.screenshot_at.split(",") if x.strip()]
    demo = open(os.path.expanduser(a.hl_demo), "rb").read()
    if demo[:6] != b"HLDEMO":
        raise SystemExit("%s is not a Half-Life demo (no HLDEMO magic)" % a.hl_demo)
    if a.demo_md5 and md5(demo) != a.demo_md5:
        raise SystemExit("%s is md5 %s, not the pinned %s" % (a.hl_demo, md5(demo), a.demo_md5))
    demo_src = demo
    vp_recorded = demo_viewports(demo)
    vp_rewritten = 0
    if a.demo_viewport == "mode":
        demo, vp_rewritten = demo_with_viewport(demo, w, h)

    # the game-local files: (name, bytes or None for SYSTEM's, source)
    stage = []
    if a.dll != "keep":
        stage.append(("glide2x.dll", None if a.dll == "stock" else open(a.dll, "rb").read(), a.dll))
    gl_stage = gl_dll_stage(a.gl_driver, a.gl_dll) if a.renderer == "gl" else None
    if gl_stage:
        stage.append(gl_stage)
    elif a.gl_dll:
        raise SystemExit("--gl-dll is for --renderer gl")
    extras = [extra_stage(x) for x in a.stage]
    stage += extras
    if len({n.lower() for n, _, _ in stage}) != len(stage):
        raise SystemExit("a game-local file is named twice")
    gldrv = a.gl_driver + ".dll"
    args = hl_args(a.renderer, gldrv, w, h, a.nosound, a.windowed, a.extra_arg)
    cfg = hl_cfg(a.demo_name, a.cvar, shots, a.host_framerate)
    post = post_cfg(a.cvar)
    env = list(a.env)
    if a.renderer == "gl" and a.gamma_pin and "SSTV2_GAMMA" not in dict(env):
        env.append(("SSTV2_GAMMA", "1.000000"))
    if (shots or fx_shots) and "FX_GLIDE_NO_SPLASH" not in dict(env) and fx_shots:
        env.append(("FX_GLIDE_NO_SPLASH", "1"))
    trace = None if a.no_trace or a.renderer != "gl" else WORK + "\\T.LOG"
    bat = run_bat(gd, EXE, args, trace, WORK + "\\S", ",".join(map(str, fx_shots)), env)
    launch = "LAUNCH %s %s\\RUN.BAT" % (a.shell, WORK)
    if len(launch) - len("LAUNCH ") > 126:
        raise SystemExit("the LAUNCH line is too long for Win9x: %s" % launch)
    if a.print:
        print(bat.decode("ascii"))
        print(cfg.decode("ascii"))
        print(post.decode("ascii"))
        print("game line: %d characters" % len(game_line(args)))
        return 0

    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = os.path.join(a.out_root, "%s_%s" % (stamp, a.label))
    os.makedirs(out, exist_ok=True)
    res = {"label": a.label, "arm": a.arm, "condition": a.condition, "host": a.host, "port": a.port,
           "when": stamp, "game": "hl", "game_dir": gd, "renderer": a.renderer, "mode": "%dx%dx%d" % (w, h, bpp),
           "nosound": a.nosound, "windowed": a.windowed, "game_line": game_line(args),
           "game_line_chars": len(game_line(args)), "env": dict(env), "cvars": dict(a.cvar),
           "demo": {"name": a.demo_name, "source": a.hl_demo, "source_md5": md5(demo_src), "md5": md5(demo),
                    "size": len(demo), "viewport_recorded": {"%d,%d,%d,%d" % k: v for k, v in vp_recorded.items()},
                    "viewport_played": ("as recorded" if a.demo_viewport == "keep" else "0,0,%d,%d" % (w, h)),
                    "viewport_frames_rewritten": vp_rewritten},
           "shots_wanted": shots, "host_framerate": a.host_framerate if shots else None,
           "fx_shots": fx_shots, "quiet_for": a.quiet_for, "poll": a.poll,
           "glide": {n: ("stock (SYSTEM)" if b is None else "%s md5 %s" % (os.path.basename(s), md5(b)))
                     for n, b, s in stage},
           "gl_driver": a.gl_driver if a.renderer == "gl" else None,
           "gl_dll": ({"name": gl_stage[0], "source": gl_stage[2], "md5": md5(gl_stage[1])} if gl_stage else None)}
    save(out, "RUN.BAT", bat)
    save(out, CFG_NAME, cfg)
    save(out, POST_NAME, post)

    c = await connect(a.host, a.port)
    box = HLBox(c)
    saved = {}              # game-local name -> the bytes that were there before
    reg_before = None
    cfg_saved = None        # valve\config.cfg's bytes before
    cfg_existed = None      # unknown until checked: an early failure must not delete config.cfg
    pre_logs = {}           # a qconsole.log / fps.txt that was there before the run -> its bytes
    chat = False
    launched = False
    staged_any = False
    t0 = None
    try:
        res["hwprofile"] = json.loads(await box.ok("HWPROFILE"))
        st, d = await box.cmd("PROCLIST")
        procs = names(d)
        res["procs_before"] = sorted(set(procs))
        if IMAGE in procs:
            raise RuntimeError("hl.exe is already running on the box - not starting a second")
        wl = await box.winlist()
        res["dialogs_before"] = dialogs(wl) if wl else None
        if res["dialogs_before"] and not a.allow_dialog:
            raise RuntimeError("a dialog is up before the launch: %r" % res["dialogs_before"])
        root = await box.dirlist(gd)
        if root is None:
            raise RuntimeError("%s cannot be listed" % gd)
        left = leftovers(root)
        res["root_dlls_before"] = left
        if left:
            raise RuntimeError("the Half-Life root already holds %s - a run would be measured over a "
                               "leftover; clear it first" % left)
        modlist_before = await box.dirlist(mod)
        if modlist_before is None:
            raise RuntimeError("%s cannot be listed" % mod)
        rootnames_before = [e["name"] for e in root]
        res["mod_files_before"] = len(modlist_before)
        res["root_names_before"] = sorted(rootnames_before)
        res["mod_names_before"] = sorted(e["name"] for e in modlist_before)
        if a.read_quake_key:
            q = await box.regread("HKLM", r"Software\Microsoft\Quake")
            res["hklm_microsoft_quake"] = redacted(q) if q is not None else "absent"
        if a.displaycfg:
            res["displaycfg_before"] = (await box.cmd("DISPLAYCFG get"))[1].decode("latin-1", "replace")[:2000]

        # the registry key, kept value by value, then the run's mode written and read back
        reg_before = await box.regread("HKCU", SETTINGS)
        if reg_before is None:
            raise RuntimeError("HKCU\\%s cannot be read - not touching it" % SETTINGS)
        res["registry_before"] = redacted(reg_before)
        for name, value in mode_values(w, h, bpp).items():
            await box.ok("REGWRITE HKCU %s %s REG_DWORD %d" % (SETTINGS, name, value))
        back = await box.regread("HKCU", SETTINGS)
        bad = [n for n, v in mode_values(w, h, bpp).items() if (back or {}).get(n) != ("REG_DWORD", v)]
        if bad:
            raise RuntimeError("the mode values did not read back: %s" % bad)

        # valve\config.cfg: the engine execs it at the demo's serverinfo and rewrites it at quit
        cfgp = mod + "\\config.cfg"
        cfg_existed = await box.exists(cfgp)
        if cfg_existed:
            cfg_saved = await box.read(cfgp)
            if cfg_saved is None:
                raise RuntimeError("%s exists but could not be read" % cfgp)
            save(out, "config.cfg.before", cfg_saved)
        res["config_cfg_before"] = {"md5": md5(cfg_saved), "size": len(cfg_saved)} if cfg_saved else None
        lib_cfg = os.path.join("/mnt/retro-share/Files/Games-Library/HalfLife1/valve", "config.cfg")
        if cfg_saved is not None and os.path.isfile(lib_cfg):
            res["config_cfg_is_library"] = md5(open(lib_cfg, "rb").read()) == md5(cfg_saved)

        if "RETRO_CHAT.EXE" in procs:
            chat = True
            await box.kill("RETRO_CHAT.EXE")

        # game-local DLLs (none before: checked above), then the demo and the cfg
        for name, local, _ in stage:
            here = gd + "\\" + name
            if await box.exists(here):
                old = await box.read(here)
                if old is None:
                    raise RuntimeError("%s exists but could not be read - not touching it" % here)
                saved[name] = old
                save(out, name + ".original", old)
                await box.ok("DELETE " + here)
            staged_any = True
            if local is not None:
                await box.put(here, local)
        if a.renderer == "gl":
            # which MiniGL -gldrv names, read back from the box (1.45 and 1.48 print one renderer string)
            mg = await box.read(gd + "\\" + gldrv)
            res["minigl"] = {"name": gldrv, "md5": md5(mg) if mg else None, "size": len(mg) if mg else None}
        await box.cmd("MKDIR " + WORK)
        for p in (mod + "\\qconsole.log", gd + "\\qconsole.log", gd + "\\fps.txt"):
            if await box.exists(p):
                # not this run's: kept, and put back after it (the library ships none of them)
                b = await box.read(p)
                if b is None:
                    raise RuntimeError("%s exists but could not be read - not touching it" % p)
                pre_logs[p] = b
                save(out, pre_name(p, gd, mod), b)
                res.setdefault("preexisting", {})[p] = {"md5": md5(b), "size": len(b)}
            await box.cmd("DELETE " + p)
            if await box.exists(p):
                raise RuntimeError("%s could not be deleted - it would stand as this run's" % p)
        if trace:
            await box.cmd("DELETE " + trace)
        for n in fx_shots:
            await box.cmd("DELETE %s\\S_%d.bmp" % (WORK, n))
        await box.put(mod + "\\%s.dem" % a.demo_name, demo)
        await box.put(mod + "\\" + CFG_NAME, cfg)
        await box.put(mod + "\\" + POST_NAME, post)
        await box.put(WORK + "\\RUN.BAT", bat)
        if a.cvar:
            if cfg_saved is None:
                raise RuntimeError("--cvar needs the box's valve\\config.cfg to append to")
            await box.put(cfgp, config_with_overrides(cfg_saved, a.cvar))

        t0 = time.time()
        await box.ok(launch)
        launched = True

        # the quiet window: nothing is sent while the game loads and the demo runs
        shots_taken = []
        if a.quiet_for > 0 or sshots:
            await close(c)
            c = None
            tq = time.time()
            for s in sorted(sshots):
                await asyncio.sleep(max(0.0, t0 + s - time.time()))
                c2 = await connect(a.host, a.port)
                try:
                    st, bmp = await c2.send_command("SCREENSHOT 0", timeout=120)
                finally:
                    await close(c2)
                p = os.path.join(out, "screen_%03ds.png" % int(s))
                try:
                    bmp_to_png(bmp, p)
                    shots_taken.append(os.path.basename(p))
                except Exception as e:  # noqa: BLE001
                    res.setdefault("screenshot_errors", []).append(str(e)[:200])
            await asyncio.sleep(max(0.0, t0 + a.quiet_for - time.time()))
            res["quiet_s"] = round(time.time() - tq, 1)
            c = await connect(a.host, a.port)
            box = HLBox(c)
        res["screens"] = shots_taken

        text, misses, seen_at, unchanged, last = "", [], None, 0, None
        launcher_seen = set()
        while time.time() - t0 < a.timeout:
            d = await box.read(mod + "\\qconsole.log") or await box.read(gd + "\\qconsole.log")
            now = time.time() - t0
            if d:
                text = d.decode("latin-1", "replace")
            if HL_FPS_RE.search(text):
                seen_at = now
                break
            misses.append(round(now, 1))
            if HL_FATAL_RE.search(text):
                break
            unchanged = unchanged + 1 if d == last else 0
            last = d
            if unchanged and unchanged % 3 == 0:
                # the log is quiet while a demo plays, too: these two cost the box little
                if not await box.running(IMAGE):
                    res["error"] = "hl.exe is gone and no frames line was written"
                    break
                wl = await box.winlist()
                dl = dialogs(wl, res.get("dialogs_before") or ()) if wl else []
                dl = [x for x in dl if x["hwnd"] not in launcher_seen]
                if dl:
                    res.setdefault("dialogs_during", []).extend(dl)
                    cap = await dialog_capture(box, out, "dialog_during_%d" % len(res["dialogs_during"]))
                    res.setdefault("dialog_during", []).append(cap)
                    if cap.get("only_launcher_menu"):
                        # hl.exe's own menu showing while the engine loads: noted, not an error
                        launcher_seen.update(x["hwnd"] for x in dl)
                        res["launcher_menu_seen_s"] = round(now, 1)
                    else:
                        res["error"] = "a dialog came up during the run: %r" % [
                            (x.get("title"), x.get("text")) for x in (cap.get("dialogs") or dl)]
                        break
            await asyncio.sleep(a.poll)
        save(out, "qconsole.log", text)
        info = parse_log(text)
        res.update({k: v for k, v in info.items() if k != "cvars"})
        res["cvars_seen"] = info["cvars"]
        res["log_lines"] = text.count("\n")
        res["frames_line_seen_s"] = round(seen_at, 1) if seen_at is not None else None
        res["polls_before_line"] = len(misses)
        res["poll_times"] = misses
        res["polls_during_demo"] = polls_during_demo(misses, seen_at, res.get("seconds"), a.poll)
        if "fps" not in res and "error" not in res:
            res["error"] = info.get("fatal") or "no frames line in qconsole.log within %d s" % a.timeout

        # the shot chain ends ~frames after its last snapshot; give the last one time to land
        if shots and "fps" in res:
            await asyncio.sleep(5)
        if "fps" in res:
            # what the demo ran with: printed now, after config.cfg was executed
            res["post_typed"] = await type_line(box, "exec " + POST_NAME)
            await asyncio.sleep(4)
        res["quit"] = await quit_game(box, res, res.get("dialogs_before") or (), demo_done="fps" in res)
        if res["quit"].startswith("not quit; a dialog is up"):
            res["fault"] = await fault_close(box, out)
            if res["fault"].get("hl_exited"):
                sm = res["fault"].get("summary") or {}
                res["quit"] = "FAULTED at quit: %s in %s at %s - closed with its Close button" % (
                    sm.get("kind", "?"), sm.get("module", "?"), sm.get("address", "?"))
        res["wall_s"] = round(time.time() - t0, 1)
        d = await box.read(mod + "\\qconsole.log")
        if d:
            text = d.decode("latin-1", "replace")
            save(out, "qconsole.log", text)
            info = parse_log(text)
            for k in ("gl_vendor", "gl_renderer", "gl_version", "exe_version", "exe_build", "banner",
                      "engine", "post_printed", "cvars_pre"):
                if k in info:
                    res[k] = info[k]
            res["cvars_seen"] = info["cvars"]
            res["log_lines"] = text.count("\n")
        await asyncio.sleep(3)
        wl = await box.winlist()
        res["dialogs_after"] = dialogs(wl, res.get("dialogs_before") or ()) if wl else None
        if res["dialogs_after"]:
            try:
                st, bmp = await box.cmd("SCREENSHOT 0")
                bmp_to_png(bmp, os.path.join(out, "dialog_after.png"))
            except Exception as e:  # noqa: BLE001
                res["dialog_screenshot_error"] = str(e)[:200]
        if (res.get("killed") or (res.get("fault") or {}).get("hl_exited")) and a.renderer == "gl":
            # a Glide game that did not shut down may leave the Voodoo 2's passthrough switched in
            res["glreset"] = await glreset(box)

        # the evidence: trace, snapshots, our Glide's frames
        if trace:
            t = await box.read(trace)
            if t is not None:
                save(out, "trace.log", t)
                tt = t.decode("latin-1", "replace")
                res["trace_lines"] = tt.count("\n")
                res["wedged"] = [ln for ln in tt.splitlines() if "WEDGED" in ln]
                res["trace_open"] = [ln for ln in tt.splitlines() if "grSstWinOpen ok" in ln][:4]
        modlist_after = await box.dirlist(mod) or []
        rootlist_after = await box.dirlist(gd) or []
        # the snapshot lands in the current folder - the tree root (measured), not valve\
        got = []
        found = [(gd, n) for n in new_shots(rootnames_before, rootlist_after)] + \
                [(mod, n) for n in new_shots([e["name"] for e in modlist_before], modlist_after)]
        # the i-th new snapshot is the i-th frame asked for, when the counts agree: shot_<frame>.png,
        # the name q1shots.load_frames() reads
        by_frame = bool(shots) and len(found) == len(sorted(set(shots)))
        if shots and not by_frame:
            res.setdefault("shot_errors", []).append("%d snapshot(s) for %d frame(s) - kept by order, "
                                                     "not by frame" % (len(found), len(set(shots))))
        for i, (folder, name) in enumerate(found):
            b = await box.read(folder + "\\" + name)
            if b is None:
                res.setdefault("shot_errors", []).append("%s could not be read" % name)
                continue
            png = ("shot_%04d.png" % sorted(set(shots))[i]) if by_frame else \
                ("snap_%02d_%s.png" % (i + 1, name[:-4].lower()))
            try:
                bmp_to_png(b, os.path.join(out, png))
                got.append(folder + "\\" + name)
            except Exception as e:  # noqa: BLE001
                res.setdefault("shot_errors", []).append("%s: %s" % (name, str(e)[:100]))
        res["snapshots"] = got
        res["shots_by_frame"] = by_frame
        fx_got = []
        for n in fx_shots:
            b = await box.read("%s\\S_%d.bmp" % (WORK, n))
            if b is not None:
                bmp_to_png(b, os.path.join(out, "fxshot_%04d.png" % n))
                fx_got.append(n)
                await box.cmd("DELETE %s\\S_%d.bmp" % (WORK, n))
        res["fx_shots_got"] = fx_got
        # every file the run left in the mod folder that was not there before, by name
        before_names = {e["name"].lower(): (e.get("size"), e.get("modified")) for e in modlist_before}
        res["mod_new_files"] = sorted(e["name"] for e in modlist_after if e["name"].lower() not in before_names)
        res["mod_changed_files"] = sorted(e["name"] for e in modlist_after
                                          if e["name"].lower() in before_names
                                          and before_names[e["name"].lower()] != (e.get("size"), e.get("modified")))
        if a.displaycfg:
            res["displaycfg_after"] = (await box.cmd("DISPLAYCFG get"))[1].decode("latin-1", "replace")[:2000]
    finally:
        try:
            if c is None:
                c = await connect(a.host, a.port)
                box = HLBox(c)
            if launched and await box.running(IMAGE):
                res["restore_error"] = "hl.exe still running - the tree and registry were left as they are"
            else:
                await restore(box, a, res, out, gd, mod, stage, saved, staged_any, reg_before,
                              cfg_saved, cfg_existed, trace, shots, pre_logs=pre_logs)
            dfx = gd + "\\DESKFIX9.EXE"
            if launched and await box.exists(dfx):
                await box.cmd("LAUNCH " + dfx)
            if a.shell == SHELL_9X:
                try:
                    import win9xclose
                    # what it closes is recorded: it answers a dialog with its default button
                    leftw = await win9xclose.close_dos_boxes(
                        c, log=lambda *x: res.setdefault("win9xclose_log", []).append(" ".join(map(str, x))))
                    if leftw:
                        res["dos_boxes_left"] = leftw
                except Exception as e:  # noqa: BLE001
                    res["dos_box_close_error"] = str(e)[:200]
            if chat:
                await asyncio.sleep(3)
                await box.cmd(r"LAUNCH C:\RETRO_AGENT\retro_chat.exe")
        except Exception as e:  # noqa: BLE001 - recorded; results.json is still written
            res["finally_error"] = "%s: %s" % (type(e).__name__, str(e)[:300])
            res.setdefault("restore_error", "the restore did not finish: %s" % str(e)[:200])
        finally:
            if c is not None:
                await close(c)
            res.update(engine_from_registry(res.get("registry_after_run") or {}))
            if launched:
                res["unverified"] = run_checks(res, a.renderer, any(n == "glide2x.dll" and b is not None
                                                                     for n, b, _ in stage),
                                               bool(trace), (res.get("gl_dll") or {}).get("md5"))
            with open(os.path.join(out, "results.json"), "w") as f:
                json.dump(res, f, indent=2)
    print(json.dumps({k: v for k, v in res.items()
                      if k not in ("hwprofile", "registry_before", "registry_after", "registry_after_run",
                                   "cvars_seen", "procs_before", "poll_times", "root_names_before",
                                   "mod_names_before")}, indent=1))
    for line in res.get("unverified") or []:
        print(line)
    print("results:", out)
    return 0


def pre_name(path, gd, mod):
    """the evidence name for a log that was in the tree before a run"""
    name = path.rsplit("\\", 1)[-1]
    return name + ".preexisting" if path.lower().startswith(mod.lower() + "\\") else "root_" + name + ".preexisting"


def reg_before_from_results(saved, now, key=None):
    """registry_before as results.json keeps it (key/serial values only as a keyed fingerprint +
    length) turned back into {name: (type, data)} for reg_restore_plan: a redacted value whose
    fingerprint still matches counts as unchanged; one that does not is given a marker that can
    never match, so it is reported as not put back - never written"""
    out = {}
    for name, v in (saved or {}).items():
        if not v.get("redacted"):
            out[name] = (v.get("type"), v.get("data"))
            continue
        cur = now.get(name)
        if cur and isinstance(cur[1], str) and v.get("fp") and fingerprint(cur[1], key) == v.get("fp"):
            out[name] = cur
        else:
            out[name] = (v.get("type"), "<redacted value changed or missing>")
    return out


async def restore_only(a):
    """--restore-from DIR: the restore a run could not do because hl.exe was still up"""
    out = a.restore_from
    res = json.load(open(os.path.join(out, "results.json")))
    gd = res["game_dir"]
    mod = gd + "\\" + MODDIR
    rec = {"when": datetime.datetime.now().strftime("%Y%m%d-%H%M%S"), "from": out}
    c = await connect(a.host or res.get("host"), a.port or res.get("port"))
    box = HLBox(c)
    try:
        if await box.running(IMAGE):
            raise SystemExit("hl.exe is still running - close it with its own buttons first")
        stage, saved = [], {}
        for name, what in (res.get("glide") or {}).items():
            stage.append((name, None if str(what).startswith("stock") else b"", None))
            p = os.path.join(out, name + ".original")
            if os.path.isfile(p):
                saved[name] = open(p, "rb").read()
        cfgb = res.get("config_cfg_before", "unknown")
        if cfgb == "unknown":
            cfg_existed, cfg_saved = None, None             # the run stopped before it looked
        elif cfgb is None:
            cfg_existed, cfg_saved = False, None
        else:
            cfg_saved = open(os.path.join(out, "config.cfg.before"), "rb").read()
            if md5(cfg_saved) != cfgb.get("md5"):
                raise SystemExit("config.cfg.before does not match the md5 results.json recorded")
            cfg_existed = True
        reg_before = None
        if res.get("registry_before"):
            now = await box.regread("HKCU", SETTINGS) or {}
            reg_before = reg_before_from_results(res["registry_before"], now)
        # snapshots the run never collected: new <map>NNNN.bmp in the root and valve\
        snaps = []
        for folder, key in ((gd, "root_names_before"), (mod, "mod_names_before")):
            if key in res:
                lst = await box.dirlist(folder) or []
                snaps += [folder + "\\" + n for n in new_shots(res[key], lst)]
        rec["snapshots_deleted"] = snaps
        res2 = {"snapshots": snaps}
        pre_logs = {}
        for p, v in (res.get("preexisting") or {}).items():
            b = open(os.path.join(out, pre_name(p, gd, mod)), "rb").read()
            if md5(b) != v.get("md5"):
                raise SystemExit("%s does not match the md5 results.json recorded" % pre_name(p, gd, mod))
            pre_logs[p] = b
        ns = argparse.Namespace(demo_name=(res.get("demo") or {}).get("name", "v2hl1"))
        await restore(box, ns, res2, out, gd, mod, stage, saved, bool(stage), reg_before,
                      cfg_saved, cfg_existed, None, None, pre_logs=pre_logs)
        rec.update({k: v for k, v in res2.items() if k != "snapshots"})
        if a.glreset:
            rec["glreset"] = await glreset(box)
        dfx = gd + "\\DESKFIX9.EXE"
        if await box.exists(dfx):
            await box.cmd("LAUNCH " + dfx)
        if "RETRO_CHAT.EXE" in (res.get("procs_before") or []) and not await box.running("RETRO_CHAT.EXE"):
            await box.cmd(r"LAUNCH C:\RETRO_AGENT\retro_chat.exe")
            rec["retro_chat_relaunched"] = True
    finally:
        await close(c)
        with open(os.path.join(out, "restore.json"), "w") as f:
            json.dump(rec, f, indent=2)
    print(json.dumps({k: v for k, v in rec.items() if k != "registry_after_run"}, indent=1))
    return 1 if rec.get("restore_error") else 0


async def restore(box, a, res, out, gd, mod, stage, saved, staged_any, reg_before, cfg_saved, cfg_existed,
                  trace, shots, pre_logs=None):
    """put everything back and check each piece; any failure is a restore_error (stops a batch)"""
    errs = []
    # 1. game-local DLLs
    for name, local, _ in stage:
        here = gd + "\\" + name
        if local is not None or name in saved:
            await box.cmd("DELETE " + here)
        if name in saved:
            await box.put(here, saved[name])
        back = await box.read(here)
        res.setdefault("game_local_after", {})[name] = None if back is None else {"size": len(back), "md5": md5(back)}
        if name in saved and (back is None or md5(back) != md5(saved[name])):
            errs.append("the original game-local %s was NOT put back" % name)
        if name not in saved and back is not None:
            errs.append("%s is still in the Half-Life root" % name)
    # 2. the run's files
    for p in (mod + "\\%s.dem" % a.demo_name, mod + "\\" + CFG_NAME, mod + "\\" + POST_NAME,
              mod + "\\qconsole.log", gd + "\\qconsole.log", gd + "\\fps.txt"):
        await box.cmd("DELETE " + p)
        if await box.exists(p):
            errs.append("%s is still there" % p)
        elif p in (pre_logs or {}):
            try:
                await box.put(p, pre_logs[p])               # read back by put()
                res.setdefault("preexisting_restored", []).append(p)
            except Exception as e:  # noqa: BLE001
                errs.append("the earlier %s was NOT put back: %s" % (p, str(e)[:100]))
    for path in res.get("snapshots") or []:
        await box.cmd("DELETE " + path)
        if await box.exists(path):
            errs.append("snapshot %s is still there" % path)
    # 3. config.cfg
    cfgp = mod + "\\config.cfg"
    after = await box.read(cfgp)
    if after is not None:
        save(out, "config.cfg.after_run", after)
    if cfg_existed and cfg_saved is not None:
        if after is None or md5(after) != md5(cfg_saved):
            await box.cmd("DELETE " + cfgp)
            await box.put(cfgp, cfg_saved)
        back = await box.read(cfgp)
        ok = back is not None and md5(back) == md5(cfg_saved)
        res["config_cfg_restored"] = ok
        if not ok:
            errs.append("valve\\config.cfg was NOT put back")
    elif cfg_existed is False and after is not None:
        await box.cmd("DELETE " + cfgp)
    # 4. the registry, value by value
    if reg_before is not None:
        now = await box.regread("HKCU", SETTINGS) or {}
        res["registry_after_run"] = redacted(now)
        writes, cannot, new = reg_restore_plan(reg_before, now)
        res["registry_restored"] = [n for n, _, _ in writes]
        for name, t, d in writes:
            await box.ok(regwrite_cmd(name, t, d))
        back = await box.regread("HKCU", SETTINGS) or {}
        res["registry_after"] = redacted(back)
        still, cannot2, _ = reg_restore_plan(reg_before, back)
        if still or cannot or cannot2:
            errs.append("registry values NOT put back: %s" % ([n for n, _, _ in still] + cannot + cannot2))
        if new:
            res["registry_new_values"] = new           # reported, never deleted
    # 5. the root must hold no Glide or MiniGL of ours
    root = await box.dirlist(gd) or []
    left = leftovers(root)
    res["root_dlls_after"] = left
    if left:
        errs.append("!!! the Half-Life root holds %s after the run" % left)
    if errs:
        res["restore_error"] = "; ".join(errs)


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
