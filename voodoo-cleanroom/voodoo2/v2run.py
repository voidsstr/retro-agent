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

mglx (voodoo-cleanroom/minigl, docs/v2-minigl-plan.md 6.5), staged with
--gl-driver mglx --gl-dll ../minigl/out/mglx.dll, is recognised by its RT_VERSION
(ProductName mglx), not by its name. Its log (MGLX_LOG, set to C:\\V2\\mglx.log) is the
proof it drew: the first line must name the staged file's version, and a STUB or
UNSUPPORTED line marks the run unverified. --pin NAME=VALUE pins a renderer cvar where
an early +set would act (through baseq2\\config.cfg - the command line has no room);
a --gl-dll or --pin run puts config.cfg back afterwards. Every run also looks for a
dialog (WINLIST, class #32770) left open when the game has gone.

    python3 voodoo-cleanroom/voodoo2/v2run.py --port 19930 --dll voodoo-cleanroom/voodoo2/out/glide2x_v2.dll \\
        --shots 2,10,20,30,45,60,80,400,1200 --vmshot 12 --label vm-ours

Step C is never run by accident (the review of 2026-12-23). Before anything is uploaded, a run
that stages mglx (by --gl-driver mglx, or by an mglx RT_VERSION in any staged DLL) is judged
against the export table of the glide2x.dll the game will load - the --dll file, or the box's
game-local or SYSTEM copy for keep and stock. If that glide2x exports the transport
(fxV2XGetTransport, any decoration) the run is refused unless --env MGLX_TRANSPORT=0 or 2 (2: the
zero-packet probe) or FX_V2_CMD_TRANSPORT=0 holds mglx at step B, or --step-c is given; --step-c
on any host but the 86Box VMs (127.0.0.1:19930/19931) also needs --attended OPERATOR. A plan
never carries either flag (v2batch.py refuses one that does). The verdict is results.json
"step_c_guard".

Rules this follows (CLAUDE.md, the Win9x sections): agent-internal commands
plus LAUNCH only - no EXEC of a shell; DOWNLOAD to read a file; a LAUNCH line
under 127 characters; a graceful close. RETRO_CHAT.EXE, the box's chat client,
is LEFT RUNNING, and the run says so (results.json "chat_client", and a line on
stdout): it is a console program, and on Win98 a PROCKILL of one orphans its
DOS VM (WINOA386.MOD), after which Windows will not shut down until someone is
at the box (.243, 2026-12-23). Until then this runner stopped it for the run
and started it again. A chat client that is gone, or another one, after the run
is a restore_error. The run closes, answers and types into no window but
quake2.exe's own (the review of 2026-12-23, A; there was a DOS-box sweep after every
run, scripts/fleet/win9xclose.py, that acted on any tty or dialog a person had
open). It reads WINLIST before the launch and after the restore: a dialog, or any
window that is not its own DOS box, the agent's console, the chat client's,
Windows' shell or a screensaver, is a person or a fault - before the launch the
run is REFUSED (exit 3, nothing changed), after it a restore_error (a batch
stops); the window is left alone. Its own DOS box still up is reported
(results.json "dos_boxes_left"). A Quake II that does not quit is asked to by console - typed only
while quake2.exe has the focus - and then: a fault dialog over it is closed with
its own Close button (hlrun.py's way; a faulted Win9x process is never
PROCKILLed), any other dialog is left alone and the run says so (restore_error:
a batch stops), and only with no dialog up is it killed (a kill degrades
DirectSound until the next reboot: the result says so). After a kill or a fault
exit, glreset9x hands the monitor back to the 2D card (results.json "glreset").
Only files this run changed are put back, each read back and compared.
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


# ---- mglx: who drew it, and what it could not do (docs/v2-minigl-plan.md 4.3, 4.4, 5.3, 6.5) ----
# The renderer string cannot tell mglx from 3dfx's builds: its personalities print 3dfx's strings
# byte for byte (DN2), so 332 says "3Dfx Interactive Voodoo(tm)" exactly as 332ee07b does. Its
# identity is its RT_VERSION (FileVersion 0.1.N.0, ProductName mglx) and its log, whose first line
# is "mglx 0.1.N <git short hash> <build date> personality=<p> exe=<name>". The log is the proof:
# deleted before the launch, it can only have been written by this run's mglx.dll.
MGLX_LOG_PATH = WORK + "\\mglx.log"
VS_KEY = "VS_VERSION_INFO".encode("utf-16-le") + b"\0\0"


def _vs_blocks(data, start, end):
    """(key, type, value offset, value length, block end) of each version-resource block in
    data[start:end] - the wLength/wValueLength/wType/szKey layout every VS_VERSIONINFO node has,
    each node on a 32-bit boundary from the node before."""
    p = start
    while p + 6 <= end:
        length, vlen, vtype = struct.unpack_from("<HHH", data, p)
        if length < 6 or p + length > end:
            return
        k = p + 6
        q = k
        while q + 1 < p + length and data[q:q + 2] != b"\0\0":
            q += 2
        if q + 1 >= p + length:
            return
        key = data[k:q].decode("utf-16-le", "replace")
        v = p + ((q + 2 - p + 3) & ~3)
        yield key, vtype, v, vlen, p + length
        p += (length + 3) & ~3


def _vs_text(data, v, end):
    q = v
    while q + 1 < end and data[q:q + 2] != b"\0\0":
        q += 2
    return data[v:q].decode("utf-16-le", "replace")


def version_info(data):
    """((major, minor, build, revision) of VS_FIXEDFILEINFO's file version or None,
    {string name: value}) of the first version resource in a PE's bytes; (None, {}) if none.
    Read from the resource bytes themselves, so no PE resource-directory walk is needed."""
    i = data.find(VS_KEY)
    if i < 6:
        return None, {}
    start = i - 6
    total, vlen, _ = struct.unpack_from("<HHH", data, start)
    end = min(len(data), start + total)
    v = start + ((i + len(VS_KEY) - start + 3) & ~3)
    fixed = None
    if vlen >= 52 and v + 52 <= end and struct.unpack_from("<I", data, v)[0] == 0xFEEF04BD:
        ms, ls = struct.unpack_from("<II", data, v + 8)
        fixed = (ms >> 16, ms & 0xFFFF, ls >> 16, ls & 0xFFFF)
    strings = {}
    child = v + ((vlen + 3) & ~3)
    for key, _, cv, cvlen, cend in _vs_blocks(data, child, end):
        if key != "StringFileInfo":
            continue
        for _, _, tv, _, tend in _vs_blocks(data, cv, cend):          # StringTable: 040904B0 ...
            for name, _, sv, _, send in _vs_blocks(data, tv, tend):    # String
                strings.setdefault(name, _vs_text(data, sv, send))
    return fixed, strings


def mglx_version(data):
    """'mglx 0.1.N' for a DLL whose RT_VERSION says ProductName mglx, else None (a 3dfx MiniGL
    carries 3dfx's own version resource, or none)."""
    fixed, strings = version_info(data or b"")
    if strings.get("ProductName", "").strip() != "mglx":
        return None
    if fixed:
        return "mglx %d.%d.%d" % fixed[:3]
    m = re.match(r"\s*(\d+)\.(\d+)\.(\d+)", strings.get("FileVersion", ""))
    return "mglx %s.%s.%s" % m.groups() if m else None


# ---- step C on silicon: never by accident (the review of 2026-12-23, R1 1 and R2 1) ---------------
# mglx writes packet-3 words into the CMDFIFO itself (step C) whenever the glide2x.dll in its process
# exports the transport and nothing holds it at step B (minigl/src/emit_pkt.c mgl_pkt_attach). Plan
# 6.5: no step C on .243 before a clean one in the 86Box VM, and the user present for the first.
TRANSPORT_NAME_RE = re.compile(r"_?fxV2XGetTransport(@\d+)?")   # the fork's .def exports four forms
SYSTEM_GLIDE2X = "C:\\WINDOWS\\SYSTEM\\GLIDE2X.DLL"           # what Win98 loads without a game-local one
VM_AGENTS = {("127.0.0.1", 19930), ("127.0.0.1", 19931)}       # the 86Box Win98 VMs (scripts/vm/win98)
MGLX_TRANSPORT_PROBE = 2                                       # minigl/src/mgl.h MGL_TRANSPORT_PROBE


def pe_exports(data):
    """the names in a PE's export table: a list ([] when it exports nothing), or None when the bytes
    are not a PE whose table can be read - which the guard reads as 'may have the transport'"""
    try:
        if not data or data[:2] != b"MZ":
            return None
        pe = struct.unpack_from("<I", data, 0x3C)[0]
        if data[pe:pe + 4] != b"PE\0\0":
            return None
        nsec = struct.unpack_from("<H", data, pe + 6)[0]
        optsize = struct.unpack_from("<H", data, pe + 20)[0]
        opt = pe + 24
        magic = struct.unpack_from("<H", data, opt)[0]
        if magic not in (0x10B, 0x20B):
            return None
        dd = opt + (96 if magic == 0x10B else 112)
        if struct.unpack_from("<I", data, dd - 4)[0] < 1:      # NumberOfRvaAndSizes
            return []
        erva = struct.unpack_from("<I", data, dd)[0]
        if not erva:
            return []
        secs = [struct.unpack_from("<IIII", data, opt + optsize + 40 * i + 8) for i in range(nsec)]

        def off(rva):
            for vsize, va, rawsize, rawptr in secs:
                if va <= rva < va + max(vsize, rawsize):
                    return rva - va + rawptr
            raise ValueError("RVA %#x lies in no section" % rva)

        e = off(erva)
        nnames, names_rva = struct.unpack_from("<I", data, e + 24)[0], struct.unpack_from("<I", data, e + 32)[0]
        if nnames > 65536:
            return None
        out = []
        if nnames:
            table = off(names_rva)
            for i in range(nnames):
                p = off(struct.unpack_from("<I", data, table + 4 * i)[0])
                out.append(data[p:data.index(b"\0", p)].decode("latin-1"))
        return out
    except (struct.error, ValueError, IndexError):
        return None


def transport_exports(data):
    """the transport export names a glide2x's bytes carry (a list, empty for none), or None when
    its export table cannot be read"""
    ex = pe_exports(data)
    return None if ex is None else [n for n in ex if TRANSPORT_NAME_RE.fullmatch(n)]


def mglx_env_int(value):
    """the number mglx reads from a switch's value (minigl/src/log.c env_int: decimal, or hex after
    0x, an optional '-', at most 31 characters), or None where it keeps the switch's default"""
    b = ("" if value is None else str(value)).encode("latin-1", "replace")
    if not b or len(b) >= 32:
        return None
    i, neg, seen, v = 0, False, False, 0
    if b[:1] == b"-":
        neg, i = True, 1
    if b[i:i + 1] == b"0" and b[i + 1:i + 2] in (b"x", b"X"):
        i += 2
        while i < len(b):
            ch = chr(b[i])
            d = int(ch, 16) if ch in "0123456789abcdefABCDEF" else -1
            if d < 0 or v > 0x0FFFFFFF:
                break
            v, i, seen = v * 16 + d, i + 1, True
    else:
        while i < len(b) and 48 <= b[i] <= 57:
            if v > 214748363:
                break
            v, i, seen = v * 10 + b[i] - 48, i + 1, True
    if not seen or i < len(b):
        return None
    v = v - (1 << 32) if v >= 1 << 31 else v
    return -v if neg else v


def env_value(env, name):
    """the value a Win9x process sees for name in --env's (NAME, VALUE) list: names in any case,
    the last one set wins; None when it is not set"""
    v = None
    for kv in env or ():
        if len(kv) == 2 and kv[0].upper() == name.upper():
            v = kv[1]
    return v


def step_b_by_env(env):
    """the --env setting that holds mglx at step B whatever glide2x it gets, or None: mglx's own
    switch at 0 (off) or 2 (the probe), or the fork's FX_V2_CMD_TRANSPORT exactly "0" (gsst.c
    fxV2XGetTransport reads it so: any other value leaves the transport on)"""
    t = mglx_env_int(env_value(env, "MGLX_TRANSPORT"))
    if t == 0:
        return "MGLX_TRANSPORT=0"
    if t == MGLX_TRANSPORT_PROBE:
        return "MGLX_TRANSPORT=2 (the zero-packet probe)"
    if env_value(env, "FX_V2_CMD_TRANSPORT") == "0":
        return "FX_V2_CMD_TRANSPORT=0"
    return None


def step_c_guard(mglx_staged, transport, env, step_c=False, attended="", host="", port=0):
    """(may_run, verdict) for one run, decided before anything is uploaded.

    mglx_staged: the run stages mglx (--gl-driver mglx, or an mglx RT_VERSION in a staged DLL).
    transport: the transport exports of the glide2x.dll the game will load (transport_exports():
    a non-empty list, [] for none, None when its bytes could not be read or parsed)."""
    vm = (host, port) in VM_AGENTS
    if step_c and not vm and not (attended or "").strip():
        return False, ("REFUSED: --step-c on %s:%s, which is not one of the 86Box VMs (127.0.0.1:19930 "
                       "or 19931), needs --attended OPERATOR - the person at the box" % (host, port))
    if not mglx_staged:
        return True, "no mglx staged: no step C is possible"
    held = step_b_by_env(env)
    if held:
        return True, "step B: %s" % held
    if transport == []:
        return True, "step B: the glide2x.dll the game loads exports no transport"
    what = ("exports %s" % ", ".join(transport)) if transport else \
        "could not be read as a PE, so nothing shows it lacks the transport"
    if not step_c:
        return False, ("REFUSED: this run stages mglx over a glide2x.dll that %s, and nothing holds "
                       "mglx at step B: it would write packets into the CMDFIFO (step C). Hold it at "
                       "step B with --env MGLX_TRANSPORT=0 (or FX_V2_CMD_TRANSPORT=0, or MGLX_TRANSPORT=2 "
                       "for the zero-packet probe), or give --step-c for an attended step C run" % what)
    return True, ("STEP C allowed (--step-c; the glide2x.dll %s; %s)"
                  % (what, "attended by %s" % attended.strip() if (attended or "").strip() else "an 86Box VM"))


STUB_RE = re.compile(r"!!! STUB\b\s*(\S*)")
UNSUPPORTED_RE = re.compile(r"!!! UNSUPPORTED\b\s*(.*)")
# what the run drew with (WP8): mglx logs its switches once, one "pkt: step C - ..." or
# "pkt: step B - <why>" line at each context (emit_pkt.c mgl_pkt_attach), and the packets it wrote
# in its summary ("pkts=N"). gate.py tells step C from step B by these, never by a label.
SWITCHES_RE = re.compile(r"^switches: (.*)$")
PKT_STEP_RE = re.compile(r"\bpkt: step ([BC])\b(?: - (.*))?")
PKTS_RE = re.compile(r"^summary\b.*?\bpkts=(\d+)")


PKT_COUNTERS = ("pkts", "pkt_verts", "pkt_refused", "pkt_preps")
PKT_COUNTER_RE = re.compile(r"\b(pkts|pkt_verts|pkt_refused|pkt_preps)=(\d+)")


# a log that lost lines, or lost what came before (minigl/src/log.c log_emit and log_open): an
# ordinary "pkt: step C" line can be among the dropped ones, so such a log proves nothing
LOG_INCOMPLETE_RE = re.compile(r"log truncated|log full|started again|dropped by MGLX_LOG_MAX")


def mglx_has_emitter(data):
    """True when an mglx build's bytes carry the step C emitter (its "pkt: step" lines and the
    transport's export name, minigl/src/emit_pkt.c), False when they do not, None for no bytes.
    The version line cannot tell: every build so far says "mglx 0.1.1"."""
    if not data:
        return None
    return b"pkt: step" in data or b"_fxV2XGetTransport@4" in data


def mglx_packet_proof(log, emitter=None):
    """does an mglx run's own log PROVE it wrote no packet into the CMDFIFO? (the .243 rule: no
    step C on silicon until the 86Box VM's clean step C and the user present, plan 6.5)

    mglx logs "pkt: step C - ..." or "pkt: step B - <why>" each time it attaches to a context
    (minigl/src/emit_pkt.c mgl_pkt_attach), and only an attach at step C can write a packet;
    its summary lines count pkts, pkt_verts, pkt_refused and pkt_preps when they are not 0
    (log.c mgl_summary). Proven: the log is whole (no "log truncated", "log full", "started
    again" or "dropped by MGLX_LOG_MAX" line), no step C line, and a step B line with a summary
    line whose pkt counters are all 0. Only a build shown to have no emitter (emitter False:
    v2run's results "mglx_emitter", read from the staged bytes) may leave the step line out;
    emitter None (nobody looked) is read as an emitter build.
    Returns (proven, why, info)."""
    text = (log or b"").decode("latin-1", "replace")
    steps, counters, summary, cut = [], {}, False, []
    for ln in text.splitlines():
        m = PKT_STEP_RE.search(ln)
        if m:
            steps.append(m.group(1))
        if ln.startswith("summary "):
            summary = True
            for k, v in PKT_COUNTER_RE.findall(ln):
                counters[k] = max(counters.get(k, 0), int(v))
        if LOG_INCOMPLETE_RE.search(ln):
            cut.append(ln.strip())
    info = {"steps": sorted(set(steps)), "summary": summary, "counters": counters,
            "incomplete": cut, "emitter": emitter}
    if log is None:
        return False, "no mglx log", info
    if "C" in steps:
        return False, "mglx attached at step C (a 'pkt: step C' line)", info
    nz = {k: v for k, v in counters.items() if v}
    if nz:
        return False, "the summary counts %s" % " ".join("%s=%d" % kv for kv in sorted(nz.items())), info
    if cut:
        return False, ("the log is not whole (%s): a 'pkt: step C' line may be among the lines it "
                       "lost" % cut[0][:100]), info
    if not steps:
        if emitter is False:
            return True, "no 'pkt: step' line from an mglx built without the emitter: no packet possible", info
        return False, ("no 'pkt: step' line, and the staged mglx %s: the step it drew with is not "
                       "shown" % ("has the step C emitter" if emitter else
                                  "is not known to lack the step C emitter")), info
    if not summary:
        return False, "step B logged, but no summary line: its pkt counters are not shown", info
    return True, "step B only, pkt counters 0 in the summary", info


# the zero-packet probe (MGLX_TRANSPORT=2, minigl/src/emit_pkt.c mgl_pkt_attach): the fork's
# transport looked up, called and checked as step C does, its fields logged, nothing written
PROBE_RE = re.compile(
    r"pkt: step B - MGLX_TRANSPORT=2 \(probe\): transport ABI (\d+), (\d+) bytes, flags 0x([0-9a-fA-F]+), "
    r"serial (\d+), paramMask 0x([0-9a-fA-F]+), cullStripHdr 0x([0-9a-fA-F]+), vertexBytes (-?\d+), "
    r"fifoRoom (-?\d+), fifoPtr ([0-9A-F]{8}), CMDFIFO mode as step C needs; nothing written")


def mglx_probe(log):
    """every probe line of an mglx log, in order, as {abi, size, flags, serial, paramMask,
    cullStripHdr, vertexBytes, fifoRoom, fifoPtr} (ints); [] when there is none"""
    out = []
    for ln in (log or b"").decode("latin-1", "replace").splitlines():
        m = PROBE_RE.search(ln)
        if m:
            g = m.groups()
            out.append({"abi": int(g[0]), "size": int(g[1]), "flags": int(g[2], 16),
                        "serial": int(g[3]), "paramMask": int(g[4], 16), "cullStripHdr": int(g[5], 16),
                        "vertexBytes": int(g[6]), "fifoRoom": int(g[7]), "fifoPtr": int(g[8], 16)})
    return out


def mglx_log_checks(expected, log, path=MGLX_LOG_PATH):
    """(what the log says, the '!!!' lines it costs the run) for a run that staged mglx `expected`
    ('mglx 0.1.N'). log: the bytes DOWNLOADed from MGLX_LOG, None when there was none. A run of
    mglx is evidence only when its log proves this build drew it and says it hit no stub, no
    unsupported argument and no cap."""
    info = {"expected": expected, "first_line": None, "first_line_ok": False, "lines": 0,
            "stub_lines": [], "unsupported_lines": [], "other_bang_lines": [], "truncated": False,
            "size": None, "md5": None, "switches": None, "switches_differ": False,
            "pkt_steps": [], "pkt_step_lines": [], "pkts": None}
    if log is None:
        return info, ["!!! mglx was staged and no log came back (%s) - nothing proves mglx drew this "
                      "run" % path]
    text = log.decode("latin-1", "replace")
    lines = text.splitlines()
    info.update(lines=len(lines), size=len(log), md5=md5(log))
    out = []
    first = lines[0].strip() if lines else ""
    info["first_line"] = first
    # whole words: a log saying "mglx 0.1.12" was not written by "mglx 0.1.1"
    info["first_line_ok"] = first.split()[:2] == expected.split()
    if not info["first_line_ok"]:
        out.append("!!! mglx.log's first line is %r, not the staged build's %s - another build wrote "
                   "it, or none started" % (first[:80], expected))
    for ln in lines:
        s, u = STUB_RE.search(ln), UNSUPPORTED_RE.search(ln)
        if s:
            info["stub_lines"].append(ln.strip())
        elif u:
            info["unsupported_lines"].append(ln.strip())
        elif "!!!" in ln:
            info["other_bang_lines"].append(ln.strip())
        if "log truncated" in ln:
            info["truncated"] = True
        m = SWITCHES_RE.match(ln.strip())
        if m:
            sw = dict(t.split("=", 1) for t in m.group(1).split() if "=" in t)
            if info["switches"] is None:
                info["switches"] = sw
            elif sw != info["switches"]:
                info["switches_differ"] = True
        m = PKT_STEP_RE.search(ln)
        if m:
            info["pkt_steps"].append(m.group(1))
            info["pkt_step_lines"].append(ln.strip())
        m = PKTS_RE.match(ln.strip())
        if m:
            info["pkts"] = max(info["pkts"] or 0, int(m.group(1)))
        elif ln.startswith("summary ") and info["pkts"] is None and "(more)" not in ln:
            info["pkts"] = 0
    if info["stub_lines"]:
        out.append("!!! mglx.log: the game called %d stub(s) - %s" % (
            len(info["stub_lines"]), ", ".join(STUB_RE.search(x).group(1) for x in info["stub_lines"][:8])))
    if info["unsupported_lines"]:
        out.append("!!! mglx.log: %d UNSUPPORTED line(s) - %s" % (
            len(info["unsupported_lines"]), "; ".join(info["unsupported_lines"][:4])))
    if info["other_bang_lines"]:
        out.append("!!! mglx.log: %d other '!!!' line(s) - %s" % (
            len(info["other_bang_lines"]), "; ".join(info["other_bang_lines"][:4])))
    if info["truncated"]:
        out.append("!!! mglx.log reached MGLX_LOG_MAX ('log truncated'): a STUB or UNSUPPORTED line "
                   "after the cap would be lost")
    return info, out


# ---- --pin: a renderer cvar set where an early +set acts (docs/v2-minigl-plan.md 6.5, R25) --------
# The renderer cvars both arms of every mglx plan pin. They are CVAR_ARCHIVE (ref_gl R_Register), so
# the box's baseq2\config.cfg decides them otherwise, and one unexpected value changes the GL stream:
# gl_ext_multitexture 0 draws the world in two passes, gl_vertex_arrays 1 sends the alias models
# through glArrayElement (an M1 stub), a trilinear gl_texturemode takes a mapping nobody has observed,
# gl_finish 1 adds a glFinish to every frame. vid_gamma is left alone: it reaches only the
# environment and the CLUT, which the shots do not see.
MGLX_PINS = (("gl_ext_multitexture", "1"), ("gl_ext_palettedtexture", "1"),
             ("gl_ext_swapinterval", "1"), ("gl_ext_compiled_vertex_array", "1"),
             ("gl_ext_pointparameters", "1"), ("gl_vertex_arrays", "0"), ("gl_finish", "0"),
             ("gl_texturemode", "GL_LINEAR_MIPMAP_NEAREST"), ("gl_texturealphamode", "default"),
             ("gl_texturesolidmode", "default"), ("gl_modulate", "1"), ("gl_shadows", "0"))
# Why not --cvar: COMMAND.COM keeps 127 characters of the game line (run_bat), and the twelve pins
# alone take about 340. Where they go instead, from Quake II 3.20's Qcommon_Init: the command line's
# +sets, exec default.cfg, exec config.cfg, the +sets again, then VID_Init loads the renderer, which
# reads them. So the run's copy of baseq2\config.cfg ends with "exec v2pins.cfg", and v2pins.cfg sets
# the pins: after everything config.cfg says and before the renderer, where an early +set acts (the
# command line's own +sets still follow, and still win). One exec line, not the pins themselves,
# because exec inserts the WHOLE file into Quake II's 8 KB command buffer and an overflow drops it
# all ("Cbuf_AddText: overflow", printed before qconsole.log opens). Quake II rewrites config.cfg
# at every clean quit - with the pinned values and the run's gl_driver in it - so the original is
# downloaded first and put back after the run, and the rewrite is read to confirm every pin held.
PINS_CFG = "v2pins.cfg"
PIN_LINES = ("// v2run.py --pin: the line below is this run's, and the file is put back after it",
             "exec " + PINS_CFG)
PIN_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
Q2_CMD_BUFFER = 8192          # qcommon/cmd.c cmd_text_buf
CFG_SET_RE = re.compile(r'^\s*set\s+(\S+)\s+(?:"([^"]*)"|(\S+))', re.M)


def pin_spec(spec):
    """(name, value) of one --pin NAME=VALUE; ValueError for a name that is not a cvar's or a value
    a config line cannot carry"""
    if "=" not in spec:
        raise ValueError("--pin wants NAME=VALUE, not %r" % spec)
    name, value = spec.split("=", 1)
    if not PIN_NAME_RE.match(name) or not value or any(ch in value for ch in '";\r\n') \
            or value != value.strip():
        raise ValueError("--pin %r: a cvar name and a non-empty value without quotes, ';' or "
                         "line breaks" % spec)
    return name, value


def config_cvars(data):
    """{cvar: value} of the set lines in a Quake II config file's bytes (later lines win)"""
    out = {}
    for m in CFG_SET_RE.finditer((data or b"").decode("latin-1", "replace")):
        out[m.group(1)] = m.group(2) if m.group(2) is not None else m.group(3)
    return out


def pins_cfg(pins):
    return "\r\n".join(["// written per run by v2run.py --pin"]
                       + ['set %s "%s"' % kv for kv in pins] + [""]).encode("ascii")


def pinned_config(original):
    """the run's config.cfg: the box's own (None: there was none), then the exec of v2pins.cfg"""
    body = original or b""
    if body and not body.endswith(b"\n"):
        body += b"\r\n"
    return body + "\r\n".join(PIN_LINES + ("",)).encode("ascii")


def config_fits(pinned, game_args_text):
    """does exec config.cfg still fit Quake II's command buffer beside what waits behind it (the
    command line's second +set pass)? An overflow drops the whole file, silently"""
    return len(pinned) + len(game_args_text) + 64 < Q2_CMD_BUFFER


def pin_checks(pins, after_run):
    """'!!!' lines when Quake II's own rewrite of config.cfg at quit does not carry every pinned value
    (its cvars are written as they were at quit; R_Init changes none of these). after_run None or
    still holding our exec line: Quake II did not rewrite it (no clean quit), so nothing confirms."""
    if not pins:
        return []
    if after_run is None or PIN_LINES[1].encode() in after_run:
        return ["!!! config.cfg is %s after the run, not Quake II's rewrite at quit - nothing confirms "
                "the pins held" % ("missing" if after_run is None else "still ours")]
    seen = config_cvars(after_run)
    bad = ["%s=%s (config.cfg says %s)" % (k, v, seen.get(k)) for k, v in pins if seen.get(k) != v]
    return ["!!! pins that did not hold: " + ", ".join(bad)] if bad else []


def cfg_info(data):
    if data is None:
        return None
    cv = config_cvars(data)
    return {"size": len(data), "md5": md5(data), "gl_driver": cv.get("gl_driver"),
            "pins_seen": {k: cv.get(k) for k, _ in MGLX_PINS}}


# ---- dialogs: a run that leaves one up is not a clean run (plan 1.3, correctness) -----------------
def dialogs(winlist_text):
    """[{hwnd, title, pid}] of the #32770 windows in a WINLIST answer (agent/src/input.c; an older
    agent answered a bare list)"""
    j = json.loads(winlist_text)
    wins = j if isinstance(j, list) else j.get("windows", [])
    return [{"hwnd": w.get("hwnd"), "title": w.get("title", ""), "pid": w.get("pid")}
            for w in wins if w.get("class") == "#32770"]


def dialog_checks(before, after):
    """'!!!' lines for the dialogs up once the game has gone - every one, the run's or not, since a
    benchmark box must have none; a dialog that was already up before the launch says so"""
    if after is None:
        return ["!!! WINLIST could not be read after the run - no dialog check"]
    had = {d["hwnd"] for d in (before or [])}
    return ["!!! a dialog was left open after the run: %r (pid %s)%s" % (
        d["title"], d["pid"], " - it was up before the launch too" if d["hwnd"] in had else "")
        for d in after]


def md5(b):
    return hashlib.md5(b).hexdigest()


def names(proclist_json):
    return [p["name"].split("\\")[-1].upper() for p in json.loads(proclist_json)]


# ---- the box's chat client is never stopped (.243, 2026-12-23) ----------------------------------
CHAT_IMAGE = "RETRO_CHAT.EXE"       # agent/tools/retro_chat.c; the agent starts it at logon
CHAT_TITLE = "Retro Chat"           # the title it gives its console (retro_chat.c SetConsoleTitleA)
CHAT_WHY = ("left running: a console program - on Win98 a PROCKILL of one orphans its DOS VM "
            "(WINOA386.MOD), after which Windows will not shut down or restart until someone is at "
            "the box (agent 1.85.4, agent/src/handlers.c; .243, 2026-12-23). Its polls wait parked "
            "in the agent")


def _procs(proclist_json):
    j = json.loads(proclist_json)
    return j if isinstance(j, list) else j.get("processes", [])


def chat_client(proclist_json):
    """the chat client in a PROCLIST answer: {"running", "pids", "vm_pids"}, pids unsigned (WINLIST
    gives a Win9x pid signed). vm_pids: the WINOA386.MOD processes it parents - Win98 runs a console
    program's console in one, and a WINLIST window may carry that pid rather than the program's"""
    procs = _procs(proclist_json)

    def base(p):
        return str(p.get("name", "")).split("\\")[-1].upper()
    pids = sorted(int(p["pid"]) & 0xFFFFFFFF for p in procs if base(p) == CHAT_IMAGE)
    vms = sorted(int(p["pid"]) & 0xFFFFFFFF for p in procs if base(p) == "WINOA386.MOD"
                 and p.get("parent_pid") is not None and (int(p["parent_pid"]) & 0xFFFFFFFF) in pids)
    return {"running": bool(pids), "pids": pids, "vm_pids": vms}


def is_chat_window(w, chat):
    """a WINLIST window of the RUNNING chat client: its pid or its console VM's (modulo 2**32), or
    the title it gives its console"""
    if not (chat or {}).get("running"):
        return False
    pid = w.get("pid")
    if pid is not None and (int(pid) & 0xFFFFFFFF) in set(chat["pids"]) | set(chat["vm_pids"]):
        return True
    return str(w.get("title", "")).strip().upper() == CHAT_TITLE.upper()


# ---- a run closes no window; one that is not the job's stops the batch (the review of 2026-12-23,
# finding A) ---------------------------------------------------------------------------------------
# Until 2026-12-23 every run ended with scripts/fleet/win9xclose.close_dos_boxes. Through WINKEY9X
# (a case-blind SUBSTRING title match, first visible window wins, past the agent's UIKEY guard) it
# sent WM_CLOSE + "Y" to every tty window and pressed the default button of every #32770 that was
# not the agent's or the chat client's: a person's DOS prompt, a "Confirm File Delete", a "System
# Settings Change ... restart now?". After each of a night's 90 cells. It came in (1a056ba3,
# 2026-12-19) beside the PROCKILL of the chat client, whose orphaned DOS VM it was there to close,
# and that PROCKILL is gone. No .243 run ever recorded it leaving or failing on a window. The run's
# own DOS box closes by itself [I]: RUN.BAT echoes nothing, quake2.exe is a GUI program, and Win98
# closes a DOS box whose screen is empty when its program ends (CLAUDE.md, measured on .243 with
# three marker-proven PIFs) - not yet observed on .243 without the sweep. So a run now closes,
# answers and types into no window but quake2.exe's own (quit_game, fault_close). It reads WINLIST
# and PROCLIST before the launch and after the restore:
#   - a dialog, or any window that is not the job's own DOS box, the agent's console, the chat
#     client's, Windows' shell or a screensaver, is a person or a fault. Before the launch the run is
#     REFUSED (nothing on the box has changed yet); after it, a restore_error, so v2batch stops.
#     Either way the window is left alone;
#   - the job's own DOS box still up is reported (results.json "dos_boxes_left") and left open;
#   - an unreadable WINLIST or PROCLIST, or a WINLIST at its 64-window cap, cannot show a person's
#     window: refused before the launch, a restore_error after it.
# The kinds are tools/box243.py classify_windows' (its check before and after each batch); the
# tests pin the two together. scripts/fleet/safe-reboot.py still closes the DOS boxes before a
# reboot - that is where Windows needs them gone.
JOB_TITLES = ("COMMAND", "RUN", "FINISHED - COMMAND", "FINISHED - RUN")   # = box243.JOB_WINDOWS
SHELL_WINDOWS = (("Progman", "Program Manager"),)                         # = box243.SHELL_WINDOWS
SHELL_TITLES = ("Welcome to Windows 98",)                                 # = box243.SHELL_TITLES
AGENT_IMAGE = "RETRO_AGENT.EXE"
WINLIST_CAP = 64                     # agent/src/input.c MAX_WINDOWS: a full list may hide a window
TITLE_SECRET_RE = re.compile(r"(?i)(/user:\S*|password\S*|NETMAP\s.*|net use\s.*|AUTOMAP\s.*)")  # = box243
SWEEP_NOT_RUN = ("not run: v2run closes, answers and types into no window (the review of 2026-12-23, "
                 "A); a window that is not the job's stops the batch instead")


def window_kinds(wins, procs):
    """each WINLIST window with its kind - dialog, shell, agent, chat, screensaver, job or other -
    as tools/box243.py classify_windows gives it. procs: PROCLIST's list. Titles are masked as
    box243 masks them (the agent's console carries its last command)."""
    def base(p):
        return str(p.get("name", "")).split("\\")[-1].upper()

    def u32(x):
        return None if x is None else int(x) & 0xFFFFFFFF
    agent = {u32(p["pid"]) for p in procs if base(p) == AGENT_IMAGE}
    chat = {u32(p["pid"]) for p in procs if base(p) == CHAT_IMAGE}
    chat_vm = {u32(p["pid"]) for p in procs if base(p) == "WINOA386.MOD" and u32(p.get("parent_pid")) in chat}
    savers = {u32(p["pid"]) for p in procs if base(p).endswith(".SCR")}
    out = []
    for w in wins:
        cls, title, pid = str(w.get("class", "")), str(w.get("title", "")), u32(w.get("pid"))
        if cls == "#32770":
            kind = "dialog"
        elif (cls, title) in SHELL_WINDOWS or title in SHELL_TITLES:
            kind = "shell"
        elif cls == "tty" and pid in agent:
            kind = "agent"
        elif chat and (pid in chat | chat_vm or title.strip().upper() == CHAT_TITLE.upper()):
            kind = "chat"
        elif cls == "WindowsScreenSaverClass" or pid in savers:
            kind = "screensaver"
        elif cls == "tty" and title.strip().upper() in JOB_TITLES:
            kind = "job"
        else:
            kind = "other"
        out.append({"kind": kind, "hwnd": w.get("hwnd"), "title": TITLE_SECRET_RE.sub("<masked>", title),
                    "class": cls, "pid": pid})          # unsigned, as PROCLIST gives it
    return out


def window_verdict(winlist_text, proclist_text):
    """the box's windows, read-only: {"windows": every one but the agent's console, with its kind;
    "foreign": the dialogs and the 'other' windows (not the job's - a person, or a fault); "job":
    the job's own DOS boxes; "unreadable": why the list cannot show a person's window, or None}"""
    rec = {"windows": [], "foreign": [], "job": [], "unreadable": None}
    try:
        procs = _procs(proclist_text)
    except (TypeError, ValueError, AttributeError) as e:
        rec["unreadable"] = "PROCLIST could not be read (%s)" % e
        return rec
    if winlist_text is None:
        rec["unreadable"] = "WINLIST could not be read"
        return rec
    try:
        j = json.loads(winlist_text)
        wins = j if isinstance(j, list) else j.get("windows", [])
        kinds = window_kinds(wins, procs)
    except (TypeError, ValueError, AttributeError, KeyError) as e:
        rec["unreadable"] = "WINLIST could not be read (%s)" % e
        return rec
    if len(wins) >= WINLIST_CAP:
        rec["unreadable"] = ("WINLIST holds %d windows, its cap: a window a person opened may not be in it"
                             % len(wins))
    rec["windows"] = [k for k in kinds if k["kind"] != "agent"]
    rec["foreign"] = [k for k in kinds if k["kind"] in ("dialog", "other")]
    rec["job"] = [k for k in kinds if k["kind"] == "job"]
    return rec


def windows_text(ws, most=4):
    t = ", ".join("%r (class %s, pid %s)" % (w["title"][:60], w["class"], w["pid"]) for w in ws[:most])
    return t + (" and %d more" % (len(ws) - most) if len(ws) > most else "")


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

    async def winlist_dialogs(self):
        """the #32770 windows up now, or None when WINLIST cannot be read"""
        try:
            st, d = await self.cmd("WINLIST")
            return None if st == 0xFF else dialogs(d)
        except (ValueError, KeyError, AttributeError):
            return None

    async def winlist(self):
        """WINLIST's answer as text, or None when it cannot be read"""
        try:
            st, d = await self.cmd("WINLIST")
        except Exception:  # noqa: BLE001 - an unreadable WINLIST is reported as such
            return None
        if st == 0xFF or d is None:
            return None
        return d.decode("latin-1", "replace") if isinstance(d, bytes) else d

    async def pids(self, image):
        """the pids of image (unsigned: WINLIST reports them signed on Win9x)"""
        st, d = await self.cmd("PROCLIST")
        if st == 0xFF:
            return set()
        j = json.loads(d)
        lst = j if isinstance(j, list) else j.get("processes", [])
        return {int(p["pid"]) & 0xFFFFFFFF for p in lst if p["name"].split("\\")[-1].upper() == image.upper()}


def add_restore_error(res, msg):
    res["restore_error"] = res["restore_error"] + "; " + msg if res.get("restore_error") else msg


# ---- quake2.exe that will not quit (the review of 2026-12-23, R2 2): hlrun.py's way -------------
# Keys go to the FOCUSED window, so a quit is typed only while quake2.exe has the focus. A Win9x
# fault dialog over it is closed with its own Close button: a faulted Win9x process is never
# PROCKILLed (CLAUDE.md: that froze the Win98 build VM, a held Win16Mutex). Any other dialog is
# left alone and the run says so. Only with no #32770 up is quake2.exe killed, and after a kill or
# a fault exit glreset9x hands the monitor back to the 2D card before the next Glide run.
IMAGE = "QUAKE2.EXE"
GLRESET = r"C:\RETRO_AGENT\GLRESET9.EXE"         # scripts/fleet/win9x/glreset9x.c
GLRESET_OUT = r"C:\RETRO_AGENT\GLRESET.TXT"
WINTEXT = r"C:\RETRO_AGENT\WINTEXT9.EXE"         # scripts/fleet/win9x/wintext9x.c
WINTEXT_OUT = r"C:\RETRO_AGENT\WINTEXT.TXT"


def foreground_of(winlist_text):
    try:
        j = json.loads(winlist_text)
    except (TypeError, ValueError):
        return None
    return None if isinstance(j, list) else (j.get("foreground") or {})


def game_focused(winlist_text, pids):
    """True when the foreground window is quake2.exe's and not a dialog: only then may keys be typed"""
    fg = foreground_of(winlist_text) or {}
    try:
        pid = int(fg.get("pid")) & 0xFFFFFFFF
    except (TypeError, ValueError):
        return False
    return pid in pids and fg.get("class") != "#32770"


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
    """a Win9x fault dialog is titled with the faulting program's module name - "Hl" for hl.exe
    (results/hl1222, .243), so "Quake2" for quake2.exe: only that one is the run's to close"""
    return str(dialog.get("title", "")).strip().upper() == IMAGE.rsplit(".", 1)[0].upper()


async def fault_close(box, out):
    """a Win9x fault dialog over quake2.exe: photograph it, open its Details (its own button), keep
    the text, then press its own Close button and wait for quake2.exe to go (hlrun.py fault_close;
    the parsers are hlrun's). Any other dialog - another program's fault dialog too - is left
    alone."""
    import hlrun   # here, not at the top: hlrun imports this module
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
    fd = hlrun.fault_dialogs(hlrun.parse_wintext(t))
    if not fd:
        rec["what"] = "the dialog is not a fault dialog - left alone"
        return rec
    mine = [x for x in fd if is_game_fault(x)]
    if not mine:     # another program's (a person's): never ours to close (the review of 2026-12-23, A)
        rec["what"] = "the fault dialog is not quake2.exe's (%s) - left alone" % ", ".join(
            repr(x["title"]) for x in fd)[:200]
        return rec
    d = mine[0]
    rec["title"] = d["title"]
    det = hlrun.button(d, "Details")
    if det:
        await box.cmd("UICLICK %d %d" % det)
        await asyncio.sleep(2.0)
        t2 = await read_dialogs(box)
        if t2:
            with open(os.path.join(out, "fault_wintext_2.txt"), "w") as f:
                f.write(t2)
            fd2 = [x for x in hlrun.fault_dialogs(hlrun.parse_wintext(t2)) if is_game_fault(x)]
            if fd2:
                d = fd2[0]
        await shot("fault_2.png")
    details = max((c["text"] for c in d["controls"] if c["cls"].lower() == "edit"), key=len, default="")
    rec["details"] = details[:1200]
    rec["summary"] = hlrun.fault_summary(details)
    cl = hlrun.button(d, "Close")
    if not cl:
        rec["what"] = "no Close button found - left alone"
        return rec
    await box.cmd("UICLICK %d %d" % cl)
    rec["closed_with"] = "its Close button"
    for _ in range(10):
        await asyncio.sleep(3)
        if not await box.running(IMAGE):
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


async def quit_game(box, res, out):
    """quake2.exe is still up after the timedemo. Returns how it ended: 'console quit', 'TILDE +
    console quit', 'exited', 'fault closed', 'killed', or 'left' (it is still running: a dialog is
    up that is not a fault dialog, WINLIST could not be read, or the close did not end it)"""
    # a disconnected client's console is already open: type quit there first. TILDE on a
    # disconnected client runs "d1" (the demo loop) rather than opening the console.
    for how, keys in (("console quit", ("UIKEY TEXT:quit", "UIKEY RETURN")),
                      ("TILDE + console quit", ("UIKEY TILDE", "UIKEY TEXT:quit", "UIKEY RETURN"))):
        pids = await box.pids(IMAGE)
        if not pids:
            return "exited"
        wl = await box.winlist()
        if not (wl and game_focused(wl, pids)):
            res.setdefault("quit_focus", []).append(foreground_of(wl) if wl else None)
            break
        for k in keys:
            await box.cmd(k)
            await asyncio.sleep(1.5)
        await asyncio.sleep(5)
        if not await box.running(IMAGE):
            return how
    if not await box.running(IMAGE):
        return "exited"
    wl = await box.winlist()
    if wl is None:
        add_restore_error(res, "quake2.exe did not quit and WINLIST could not be read - left alone "
                               "(no kill without knowing that no dialog is up)")
        return "left"
    up = dialogs(wl)
    if up:
        res["dialogs_at_quit"] = up
        rec = await fault_close(box, out)
        res["fault_close"] = rec
        if rec.get("exited"):
            res["note"] = ("quake2.exe faulted and its fault dialog was closed with its Close button: "
                           "DirectSound may be degraded until a reboot")
            return "fault closed"
        add_restore_error(res, "quake2.exe did not quit and a dialog is up (%s): %s - the box was "
                               "left as it is, it needs a person" % (
                                   ", ".join(repr(d["title"]) for d in up)[:200],
                                   rec.get("what") or "closing it did not end quake2.exe"))
        return "left"
    await box.kill(IMAGE)
    await asyncio.sleep(3)
    res["killed"] = True
    res["note"] = "quake2.exe had to be killed: DirectSound may be degraded until a reboot"
    return "killed"


async def restore_config(box, gd, cfg, saved, pins, out, res, ran=True):
    """After a --gl-dll or --pin run: keep Quake II's rewrite of config.cfg (config.cfg.after_run),
    confirm the pins from it, and put the box's own file back (none before: delete it). A restore
    that does not land is a restore_error, which stops a batch. ran False: the game was never
    launched, so there is no rewrite to judge the pins by."""
    info = res.setdefault("config_cfg", {})
    try:
        after = await box.read(cfg)
        if after is not None:
            with open(os.path.join(out, "config.cfg.after_run"), "wb") as f:
                f.write(after)
        info["after_run"] = cfg_info(after)
        bad = pin_checks(pins, after) if ran else []
        res.setdefault("unverified", []).extend(bad)
        info["pins_held"] = (not bad) if pins and ran else None
        if pins:
            await box.cmd("DELETE " + gd + "\\baseq2\\" + PINS_CFG)
        if saved is not None:
            await box.put(cfg, saved)
        else:
            await box.cmd("DELETE " + cfg)
        back = await box.read(cfg)
        ok = back is None if saved is None else (back is not None and md5(back) == md5(saved))
        info["restored"] = ok
        if not ok:
            add_restore_error(res, "baseq2\\config.cfg was NOT put back")
    except Exception as e:  # noqa: BLE001 - a failed restore is reported; the rest of the finally runs
        info["restored"] = False
        add_restore_error(res, "baseq2\\config.cfg was NOT put back (%s)" % e)


class Refused(RuntimeError):
    """the run was refused before anything on the box changed (the step C guard; a window that is
    not the job's before the launch)"""


async def restore(box, res, a, gd, cfg, cfg_saved, cfg_touched, launched, stage, saved, touched, out):
    """put back what this run changed, each step guarded: an exception is a restore_error ("restore
    not verified: ..."), never a silent skip of the steps after it. Last, the window check (closes
    nothing): a window that is not the job's is a restore_error. The chat client is never stopped,
    so nothing here starts it (chat_after checks it)"""
    try:
        if await box.running(IMAGE):
            add_restore_error(res, "quake2.exe still running - the game folder was left as it is")
            return
    except Exception as e:  # noqa: BLE001
        add_restore_error(res, "restore not verified: PROCLIST failed (%s) - nothing was put back" % e)
        return
    if cfg_touched:      # first: it reports its own failure and never raises
        await restore_config(box, gd, cfg, cfg_saved, a.pin, out, res, launched)
    for name, local, _ in stage:
        if name not in touched:
            continue
        here = gd + "\\" + name
        try:
            if local is not None:
                await box.cmd("DELETE " + here)
            if name in saved:
                await box.put(here, saved[name])
            back = await box.read(here)
            res.setdefault("game_local_after", {})[name] = \
                None if back is None else {"size": len(back), "md5": md5(back)}
            if name in saved and (back is None or md5(back) != md5(saved[name])):
                add_restore_error(res, "the original game-local %s was NOT put back" % name)
            if name not in saved and back is not None:
                add_restore_error(res, "%s is still in the game folder" % name)
        except Exception as e:  # noqa: BLE001
            add_restore_error(res, "restore not verified: %s (%s)" % (name, e))
    try:
        await box.cmd("DELETE " + gd + "\\baseq2\\bench.cfg")
        dfx = gd + "\\DESKFIX9.EXE"
        if await box.exists(dfx):
            await box.cmd("LAUNCH " + dfx)
    except Exception as e:  # noqa: BLE001
        add_restore_error(res, "restore not verified: bench.cfg / DESKFIX9 (%s)" % e)
    # the window check (finding A of the review of 2026-12-23): read-only, it closes nothing
    res["dos_box_sweep"] = SWEEP_NOT_RUN
    try:
        st, d = await box.cmd("PROCLIST")
        if st == 0xFF:
            raise RuntimeError("PROCLIST -> %r" % d[:120])
        v = window_verdict(await box.winlist(), d)
        res["windows_after"] = v["windows"]
        # how WINLIST names the chat client's console on this box (by its pid or its VM's)
        res.setdefault("chat_client", {})["windows"] = [
            {k: w[k] for k in ("hwnd", "title", "class", "pid")} for w in v["windows"] if w["kind"] == "chat"]
        if v["job"]:
            res["dos_boxes_left"] = [w["title"] for w in v["job"]]     # the job's own: left open
        if v["unreadable"]:
            add_restore_error(res, "restore not verified: %s after the run - a window a person opened "
                                   "would not be seen" % v["unreadable"])
        if v["foreign"]:
            res["windows_not_the_jobs"] = v["foreign"]
            add_restore_error(res, "a window this run did not open is up after it: %s - left alone, "
                                   "nothing closed (a person at the box, or a fault)" % windows_text(v["foreign"]))
    except Exception as e:  # noqa: BLE001
        add_restore_error(res, "restore not verified: the window check after the run failed (%s)" % e)


async def chat_after(box, res, chat):
    """the chat client as the run leaves it (results.json "chat_client" "after"). One that was
    running as the run began and is gone, or runs under another pid, is a restore_error: this run
    never stops or starts it, so a person at the box or a fault did - and a batch stops there."""
    rec = res.setdefault("chat_client", {})
    try:
        st, d = await box.cmd("PROCLIST")
        if st == 0xFF:
            raise RuntimeError("PROCLIST -> %r" % d[:120])
        rec["after"] = after = chat_client(d)
    except Exception as e:  # noqa: BLE001
        if (chat or {}).get("running"):
            add_restore_error(res, "restore not verified: %s after the run (%s)" % (CHAT_IMAGE, e))
        return
    if not (chat or {}).get("running"):
        return
    if not after["running"]:
        add_restore_error(res, "%s was running when the run began (pid %s) and is not now - this run "
                               "never stops it: a person at the box, or it died; nothing was started in "
                               "its place" % (CHAT_IMAGE, ", ".join(map(str, chat["pids"]))))
    elif after["pids"] != chat["pids"]:
        add_restore_error(res, "%s ran as pid %s when the run began and as pid %s now - this run never "
                               "stops or starts it: something else did" % (
                                   CHAT_IMAGE, ", ".join(map(str, chat["pids"])),
                                   ", ".join(map(str, after["pids"]))))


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
    ap.add_argument("--pin", action="append", default=[], type=pin_spec, metavar="NAME=VALUE",
                    help="quake2: a renderer cvar set where an early +set acts, for the ones the "
                         "127-character command line has no room for (through baseq2\\config.cfg, "
                         "which is put back after the run, and confirmed from Quake II's rewrite of "
                         "it); the mglx plans pin MGLX_PINS in both arms")
    ap.add_argument("--timeout", type=int, default=240)
    ap.add_argument("--poll", type=int, default=8)
    ap.add_argument("--vmshot", type=float, default=0.0,
                    help="photograph the 86Box display for this many seconds after the launch")
    ap.add_argument("--vmshot-every", type=float, default=0.5)
    ap.add_argument("--nextserver", default=NEXTSERVER_DEFAULT,
                    help='the commands run when the timedemo ends (default "quit"); written AFTER '
                         'demomap, because SV_Map clears nextserver for a map name without a +')
    ap.add_argument("--label", default="run")
    ap.add_argument("--step-c", action="store_true",
                    help="let mglx write packets (step C) over a glide2x that exports the transport. "
                         "Never from a plan (v2batch.py refuses one that carries it); on any host but "
                         "the 86Box VMs it also needs --attended")
    ap.add_argument("--attended", default="", metavar="OPERATOR",
                    help="the person at the box for a --step-c run on real hardware")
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
    res = {"label": a.label, "host": a.host, "port": a.port, "when": stamp, "game_dir": gd, "launched": False,
           "step_c": bool(a.step_c), "attended": a.attended.strip() or None,
           "gl_driver": a.gl_driver,
           "glide": {n: ("stock (SYSTEM)" if b is None else "%s md5 %s" % (os.path.basename(w), md5(b)))
                     for n, b, w in stage},
           "gl_dll": ({"name": gl_stage[0], "source": gl_stage[2], "md5": md5(gl_stage[1]),
                       "size": len(gl_stage[1])} if gl_stage else None),
           "demo": a.demo, "mode": a.mode,
           "env": dict(a.env), "cvars": dict(a.cvar), "late": dict(a.late), "shots": a.shots,
           "pins": dict(a.pin)}
    if len({k for k, _ in a.pin}) != len(a.pin):
        raise SystemExit("--pin names a cvar twice")
    # mglx is known by its RT_VERSION; a --gl-driver mglx whose bytes are not mglx proves nothing
    mglx = mglx_version(gl_stage[1]) if gl_stage else None
    # the step C guard: is mglx in this run at all (under any staged name)?
    mglx_staged = a.gl_driver == "mglx" or any(b is not None and mglx_version(b) for _, b, _ in stage)
    if mglx:
        res["mglx_emitter"] = mglx_has_emitter(gl_stage[1])
    more = []
    if a.gl_driver == "mglx" and not mglx:
        more.append("!!! --gl-driver mglx, but the staged %s carries no mglx RT_VERSION - this is not "
                    "mglx's run" % (gl_stage[2] if gl_stage else "(nothing: no --gl-dll)"))
    mglx_log = None
    if mglx:
        given = dict(a.env).get("MGLX_LOG")
        mglx_log = None if (given or "").strip().lower() == "off" else (given or MGLX_LOG_PATH)
        res["mglx_log"] = mglx_log
        if mglx_log is None:
            more.append("!!! MGLX_LOG=off: mglx's log is the proof it drew - this run proves nothing "
                        "about which MiniGL drew it")
    cfg = gd + "\\baseq2\\config.cfg"
    cfg_managed = bool(gl_stage or a.pin)     # Quake II writes the run's gl_driver and pins back
    cfg_saved = None                          # (bytes or None for none) once it has been read
    cfg_touched = False
    launched = False
    touched = set()       # the game-local names this run deleted or wrote: only these are put back
    began = False         # nothing on the box was changed before this turns True

    c = RetroConnection(a.host, a.port)
    await c.connect(SECRET, timeout=20.0)
    box = Box(c)
    saved = {}
    chat = {}             # chat_client() as the run began: never stopped, never started (CHAT_WHY)
    try:
        res["hwprofile"] = json.loads(await box.ok("HWPROFILE"))
        # step C on silicon never by accident: judged against the glide2x.dll the game will load,
        # before anything on the box changes
        g2 = {"source": None, "transport_exports": None}
        if mglx_staged:
            mine = [b for n, b, _ in stage if n.lower() == "glide2x.dll"]
            if mine and mine[0] is not None:
                g2["source"], g2_bytes = "--dll %s" % a.dll, mine[0]
            else:
                here = gd + "\\glide2x.dll"
                if not mine and await box.exists(here):
                    g2["source"], g2_bytes = here, await box.read(here)
                else:
                    g2["source"], g2_bytes = SYSTEM_GLIDE2X, await box.read(SYSTEM_GLIDE2X)
            if g2_bytes is not None:
                g2["md5"] = md5(g2_bytes)
                g2["transport_exports"] = transport_exports(g2_bytes)
        may, why = step_c_guard(mglx_staged, g2["transport_exports"], a.env, a.step_c, a.attended,
                                a.host, a.port)
        res["step_c_guard"] = dict(g2, mglx_staged=mglx_staged, may_run=may, verdict=why)
        if not may:
            res["refused"] = why
            raise Refused(why)
        # the box as the run finds it, before anything on it changes: the chat client (never
        # stopped) and every window. One that is not the job's is a person or a fault: nothing is
        # staged or started, and nothing is closed (finding A of the review of 2026-12-23)
        st, d = await box.cmd("PROCLIST")
        if st == 0xFF:
            raise RuntimeError("PROCLIST -> %r" % d[:120])
        chat = chat_client(d)
        res["chat_client"] = dict(chat, image=CHAT_IMAGE, left_running=True, why=CHAT_WHY)
        print("%s %s" % (CHAT_IMAGE, "runs (pid %s): %s" % (", ".join(map(str, chat["pids"])), CHAT_WHY)
                         if chat["running"] else "is not running"), flush=True)
        pre = window_verdict(await box.winlist(), d)
        res["windows_before"] = pre["windows"]
        if pre["unreadable"] or pre["foreign"]:
            why = "before the launch, with nothing on the box changed: %s" % (
                "%s - a window a person opened would not be seen" % pre["unreadable"] if pre["unreadable"] else
                "a window this run did not open is up: %s - a person at the box, or a fault; nothing "
                "closed" % windows_text(pre["foreign"]))
            res["refused"] = why
            raise Refused(why)
        began = True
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
                touched.add(name)
                await box.ok("DELETE " + here)
                if await box.exists(here):
                    raise RuntimeError("%s could not be deleted" % here)
            if local is not None:
                touched.add(name)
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
        if mglx_log:
            # deleted first and checked gone: a log left by an earlier run would prove nothing
            if "MGLX_LOG" not in dict(a.env):
                env.append(("MGLX_LOG", mglx_log))
            await box.cmd("DELETE " + mglx_log)
            if await box.exists(mglx_log):
                raise RuntimeError("%s could not be deleted - it would stand as this run's log" % mglx_log)
        log = gd + "\\baseq2\\qconsole.log"
        await box.cmd("DELETE " + log)
        await box.put(gd + "\\baseq2\\bench.cfg", bench_cfg(a.demo, a.nextserver, a.late))
        res["nextserver"] = a.nextserver
        await box.put(gd + "\\baseq2\\fleetres.cfg", fleetres_cfg(a.gl_driver, Q2_MODES[(w, h)]))
        args = game_args(a.gl_driver, Q2_MODES[(w, h)], a.cvar)
        if cfg_managed:
            # the box's config.cfg, kept and put back after the run (R21): Quake II rewrites it at quit
            if await box.exists(cfg):
                cfg_saved = await box.read(cfg)
                if cfg_saved is None:
                    raise RuntimeError("%s exists but could not be read - not touching it" % cfg)
            res["config_cfg"] = {"before": cfg_info(cfg_saved), "pinned": bool(a.pin)}
            if cfg_saved is not None:
                with open(os.path.join(out, "config.cfg.original"), "wb") as f:
                    f.write(cfg_saved)
            cfg_touched = True
            if a.pin:
                pinned = pinned_config(cfg_saved)
                if not config_fits(pinned, args):
                    raise RuntimeError("config.cfg with the pin line is %d bytes: Quake II's %d-byte "
                                       "command buffer would drop it whole" % (len(pinned), Q2_CMD_BUFFER))
                await box.put(gd + "\\baseq2\\" + PINS_CFG, pins_cfg(a.pin))
                await box.put(cfg, pinned)
        await box.put(WORK + "\\RUN.BAT", run_bat(gd, "quake2.exe", args, trace,
                                                   WORK + "\\S", ",".join(map(str, shot_list)), env))
        res["dialogs_before"] = await box.winlist_dialogs()
        # COMMAND.COM with room for the variables (a default one can run out)
        line = r"LAUNCH C:\WINDOWS\COMMAND.COM /E:4096 /C %s\RUN.BAT" % WORK
        if len(line) - 7 > 127:
            raise RuntimeError("launch line too long")
        t0 = time.time()
        await box.ok(line)
        launched = True
        res["launched"] = True      # gate.py / inertjudge.py --boot-proof count the launches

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
            if not await box.running(IMAGE):
                res["quit"] = "exited"
                break
        else:
            res["quit"] = await quit_game(box, res, out)
            if res["quit"] in ("killed", "fault closed"):
                # the Voodoo 2's passthrough may still show the 3D side: hand it back to the 2D card
                res["glreset"] = await glreset(box)
                if not res["glreset"].startswith("OK"):
                    add_restore_error(res, "glreset9x after the %s: %s" % (
                        "kill" if res["quit"] == "killed" else "fault", res["glreset"]))
        await asyncio.sleep(3)
        # before DESKFIX9 (the finally); the window check after the restore reads them again
        res["dialogs_after"] = await box.winlist_dialogs()
        more += dialog_checks(res["dialogs_before"], res["dialogs_after"])

        # mglx's log: fetched with DOWNLOAD (never EXEC type, on Win9x), capped at MGLX_LOG_MAX
        if mglx_log:
            lg = await box.read(mglx_log)
            if lg is not None:
                with open(os.path.join(out, "mglx.log"), "wb") as f:
                    f.write(lg)
            res["mglx"], lines = mglx_log_checks(mglx, lg, mglx_log)
            more += lines
            ok, why, _ = mglx_packet_proof(lg, res.get("mglx_emitter"))
            res["mglx_packet_proof"] = {"proven": ok, "why": why}
            res["mglx_probe"] = mglx_probe(lg)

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
                                       res.get("trace_lines"), family=family) + more
    finally:
        try:
            if began:
                await restore(box, res, a, gd, cfg, cfg_saved, cfg_touched, launched, stage, saved,
                              touched, out)
                await chat_after(box, res, chat)
        finally:
            await c.close()
            with open(os.path.join(out, "results.json"), "w") as f:
                json.dump(res, f, indent=2)
    print(json.dumps({k: v for k, v in res.items() if k != "hwprofile"}, indent=1))
    for line in res.get("unverified") or []:
        print(line)
    print("results:", out)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Refused as e:
        print("REFUSED:", e)
        sys.exit(3)
