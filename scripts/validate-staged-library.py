#!/usr/bin/env python3
"""Check every staged title against the staged-game contract.

WHAT THIS IS FOR. "Staged" is a promise: the agent can move a title onto a
freshly imaged machine and it simply works — no installer, no wizard, nobody at
the keyboard. That promise is easy to break by accident, and every way we have
broken it so far was silent: a launch.txt naming a file that is not there, a
line pushed past the agent's 1023-byte read, a launcher whose name contains
parentheses (unlaunchable through the agent but fine from a desktop shortcut),
an icon path with a typo that degrades quietly to the wrong artwork.

None of those show up until a box tries them, and by then the box is wrong. So
this runs on the SHARE, in seconds, and answers one question: **would this
library deploy cleanly to a brand-new machine right now?**

Run it before an imaging run, after any change to the library, and as the last
step of any staging work:

    python3 scripts/validate-staged-library.py            # human-readable
    python3 scripts/validate-staged-library.py --quiet    # only problems
    python3 scripts/validate-staged-library.py --json     # for tooling

Exit status is 0 only when every title passes. Nothing here is a style
preference: each check encodes a defect that actually reached a box.
"""

import argparse
import hashlib
import json
import os
import tempfile
import time
import re
import struct
import sys

# `call "%~dp0FLEETRES.BAT"`, optionally with -cap args. cmd.exe is
# case-insensitive, so this must be too.
FLEETRES_CALL_RE = re.compile(r'call\s+"%~dp0FLEETRES\.BAT"', re.I)

LIB_DEFAULT = "/mnt/retro-share/Files/Games-Library"

# The agent reads only the first this-many bytes of launch.txt
# (agent/src/gamesync.c: gs_make_game_shortcut reads sizeof(buf)-1).
LAUNCH_TXT_READ_LIMIT = 1023


class Problem:
    __slots__ = ("title", "severity", "check", "detail")

    def __init__(self, title, severity, check, detail):
        self.title = title
        self.severity = severity        # "fail" blocks a deploy, "warn" does not
        self.check = check
        self.detail = detail

    def as_dict(self):
        return {"title": self.title, "severity": self.severity,
                "check": self.check, "detail": self.detail}


def read_text(path):
    """Staged files are Windows-authored: latin1 never raises, and we only ever
    compare ASCII structure, so decoding cannot be the thing that fails."""
    with open(path, "rb") as fh:
        return fh.read().decode("latin1")


# The XP loader refuses a PE whose MajorSubsystemVersion is 6 or higher BEFORE
# a single instruction runs - it is a load-time check, not a runtime one, so
# there is no error dialog from the program and nothing in its own log. The
# whole fleet is XP (5.1), so anything >= 6.0 is a Vista-and-later binary that
# simply cannot start. GOG and re-release repacks are the usual offenders --
# SiN Gold shipped one and was unloadable on every box.
#
# Found by this check on 2026-08-30: UnrealTournament\System\magick.exe, a
# 39 MB ImageMagick 7 binary referenced by no launcher, left in the tree by
# whoever generated the icons. Dead weight on every box AND unloadable.
# `scripts/fleet/pe-audit.py` is the richer standalone sweep of the same
# territory - it also flags an impossible TimeDateStamp (a scene watermark).
# This is deliberately a SEPARATE, dependency-free parse rather than an import:
# the validator is the pre-imaging GATE and has to run on the share with
# nothing but the standard library. Keep the two in agreement on this rule.
MAX_SUBSYSTEM_MAJOR = 5          # 5.x = Win2000/XP. 6.0 = Vista.


def pe_subsystem_version(path):
    """(major, minor) from a PE optional header, or None if it is not a PE.

    Deliberately hand-rolled: the validator must run on the share with nothing
    installed but the standard library. Verified byte-for-byte against
    `objdump -p` on magick.exe (6.0), UnrealTournament.exe (5.1) and Tiberian
    Sun's GAME.EXE (4.0).
    """
    try:
        with open(path, "rb") as fh:
            head = fh.read(1024)
            if head[:2] != b"MZ":
                return None
            pe_off = struct.unpack_from("<I", head, 0x3C)[0]
            # The optional header can sit past our first read on a fat DOS stub.
            if pe_off + 0x50 > len(head):
                fh.seek(0)
                head = fh.read(pe_off + 0x100)
            if head[pe_off:pe_off + 4] != b"PE\0\0":
                return None
            magic = struct.unpack_from("<H", head, pe_off + 24)[0]
            if magic not in (0x10B, 0x20B):      # PE32 / PE32+
                return None
            # MajorSubsystemVersion is at optional-header offset 48 in both.
            major = struct.unpack_from("<H", head, pe_off + 24 + 48)[0]
            minor = struct.unpack_from("<H", head, pe_off + 24 + 50)[0]
            return (major, minor)
    except (OSError, struct.error):
        return None


# An explicit icon that EXISTS can still draw as a blank generic page, and it
# did, on every XP box, for four titles (measured on .123, 2026-09-28):
#   * a Vista-format .ico whose every image is PNG-compressed. XP's icon
#     loader cannot decode a PNG entry, so it has nothing to draw. The GOG
#     icons (Warcraft I/II) and Serious Sam's were all PNG-only;
#   * an .exe with no icon resource. Carmageddon 1's MAINPROG.EXE is a
#     DOS4GW/LE binary - no PE, no resources, so no icon to take.
# Windows 7 draws the PNG entries fine, which is how this hid: the file is
# there, the path resolves, and only the XP desktop shows a blank page.
# Returns None when the icon is drawable, else (severity, reason).
def icon_xp_problem(path):
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError as exc:
        return ("fail", "cannot be read: %s" % exc)
    low = path.lower()
    if low.endswith(".ico"):
        if len(data) < 6:
            return ("fail", "is too short to be an icon")
        reserved, kind, count = struct.unpack_from("<HHH", data, 0)
        if reserved != 0 or kind != 1 or count == 0:
            head = "a BMP" if data[:2] == b"BM" else "not an icon (no ICONDIR)"
            return ("warn", "is %s renamed .ico - XP happens to draw a BMP, "
                            "but it is not an icon; convert it" % head)
        bitmaps = 0
        for i in range(count):
            ent = 6 + 16 * i
            if ent + 16 > len(data):
                return ("fail", "has a truncated icon directory")
            off = struct.unpack_from("<I", data, ent + 12)[0]
            if data[off:off + 4] != b"\x89PNG":
                bitmaps += 1
        if bitmaps == 0:
            return ("fail", "holds only PNG-compressed images, which XP cannot "
                            "decode - every XP box shows a blank generic icon. "
                            "Re-save it with BMP entries (16/24/32/48)")
        return None
    if low.endswith((".exe", ".dll")):
        return None if pe_has_icon(data) else (
            "fail", "carries no icon resource (a DOS binary or an icon-less "
                    "PE) - the shortcut shows a blank generic icon everywhere")
    return None


# Windows 9x draws an .ico only from an image it can decode, and XP's 32-bit
# alpha images are not among them: an .ico holding nothing else - DXX-Rebirth's
# d1x-rebirth.ico, which every XP box draws - shows the generic MS-DOS icon on
# a 9x desktop. MEASURED on .243 (Win98 SE, a 256-colour desktop), 2026-09-29,
# one shortcut per kind side by side: an 8-bit icon (DESCENT9.ICO) and a
# 24-bit-only one (Redneck Rampage's rampage.ico) both drew; the 32-bit-only
# d1x-rebirth.ico showed the generic icon, as "Descent - DOS" had. A PNG entry
# decodes nowhere before Vista. Only .ico files are judged here: an .exe's icon
# is icon_xp_problem()'s. Returns None when a 9x desktop can draw it, else why.
def icon_9x_problem(path):
    if not path.lower().endswith(".ico"):
        return None
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError:
        return None
    if len(data) < 6:
        return None
    reserved, kind, count = struct.unpack_from("<HHH", data, 0)
    if reserved != 0 or kind != 1 or count == 0:
        return None                      # icon_xp_problem() reports these
    depths = set()
    for i in range(count):
        ent = 6 + 16 * i
        if ent + 16 > len(data):
            return None
        off = struct.unpack_from("<I", data, ent + 12)[0]
        if data[off:off + 4] == b"\x89PNG":
            depths.add("PNG")
            continue
        if off + 16 > len(data):
            continue
        bpp = struct.unpack_from("<H", data, off + 14)[0]
        if bpp <= 24:
            return None
        depths.add("%d-bit" % bpp)
    return ("holds only %s images - Windows 9x draws none of them (measured on "
            ".243), so a 9x desktop shows the generic MS-DOS icon. Add 8-bit "
            "32x32 and 16x16 BMP images, under a new filename (the shell caches "
            "an icon by path)" % " and ".join(sorted(depths)))


DESKTOP_FOLDER_MAX = 64      # agent/shared/deskset.h DS_FOLDER_MAX


def desktop_folder_ok(f):
    """launch.txt's 4th column, by the agent's own rule (deskset.h ds_folder_ok)."""
    if not f or len(f) > DESKTOP_FOLDER_MAX:
        return False
    if any(c in '\\/:*?"<>|' or ord(c) < 32 for c in f):
        return False
    return not (f[0] in " ." or f[-1] in " .")


def shortcut_os_range(req, target):
    """(min_os, max_os) for one launch.txt target: its own rule, else the title's."""
    rules = req.get("shortcuts") if isinstance(req.get("shortcuts"), dict) else {}
    sc = next((v for k, v in rules.items() if k.lower() == target.lower()), None)
    sc = sc if isinstance(sc, dict) else {}
    return (sc.get("min_os", req.get("min_os")), sc.get("max_os", req.get("max_os")))


def pe_has_icon(data):
    """True if a PE image has an RT_GROUP_ICON (14) resource."""
    if data[:2] != b"MZ" or len(data) < 0x40:
        return False
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    if data[pe:pe + 4] != b"PE\0\0":
        return False
    nsec = struct.unpack_from("<H", data, pe + 6)[0]
    optsz = struct.unpack_from("<H", data, pe + 20)[0]
    opt = pe + 24
    magic = struct.unpack_from("<H", data, opt)[0]
    dd = opt + (96 if magic == 0x10B else 112)
    rva, size = struct.unpack_from("<II", data, dd + 2 * 8)
    if not rva or not size:
        return False
    sec = opt + optsz
    for i in range(nsec):
        vsz, va, rawsz, raw = struct.unpack_from("<IIII", data, sec + 40 * i + 8)
        if va <= rva < va + max(vsz, rawsz):
            root = raw + (rva - va)
            named, ids = struct.unpack_from("<HH", data, root + 12)
            for j in range(named + ids):
                name = struct.unpack_from("<I", data, root + 16 + 8 * j)[0]
                if name == 14:
                    return True
            return False
    return False


def mz_kind(path):
    """'PE' | 'NE' | 'LE' | 'LX' | 'MZ' for an MZ image, else None.

    The distinction the DOSGAME.TXT check needs is exactly the one a filename
    cannot make: QUAKE.EXE and GLQUAKE.EXE sit in the same directory and only
    one of them is a DOS program.
    """
    try:
        with open(path, "rb") as fh:
            head = fh.read(0x40)
            if len(head) < 0x40 or head[:2] not in (b"MZ", b"ZM"):
                return None
            off = struct.unpack_from("<I", head, 0x3C)[0]
            if off < 0x40:
                return "MZ"
            fh.seek(off)
            sig = fh.read(2)
            return {b"PE": "PE", b"NE": "NE", b"LE": "LE",
                    b"LX": "LX"}.get(sig, "MZ")
    except (OSError, struct.error):
        return None


def find_ci(directory, name):
    """Case-insensitive lookup. We are a Linux host reading a Windows tree, and
    a case-sensitive miss here would report a staged file as absent."""
    try:
        for entry in os.listdir(directory):
            if entry.lower() == name.lower():
                return os.path.join(directory, entry)
    except OSError:
        pass
    return None


# Unreal Engine 1/2 builds User.ini - and every key and mouse binding, in its
# [Engine.Input] section - from DefUser.ini ONLY when User.ini is missing.
# Epic's installer leaves a User.ini holding just its own wizard's
# [WindowPositions]; a tree captured straight after setup ships that stub and
# the game runs with NOTHING bound. It rendered and joined the fleet server on
# every UT2004 box on 2026-09-29 and ignored keyboard and mouse on all of them.
# Returns None when fine, else the reason.
def ue_userini_problem(sysdir):
    defuser = find_ci(sysdir, "DefUser.ini")
    user = find_ci(sysdir, "User.ini")
    if not defuser or not user:
        return None
    def has_input(path):
        try:
            with open(path, "rb") as fh:
                return b"[engine.input]" in fh.read().lower()
        except OSError:
            return True        # unreadable: not evidence of the stub
    if has_input(defuser) and not has_input(user):
        return ("User.ini has no [Engine.Input] although DefUser.ini does - the "
                "installer stub; the engine only builds User.ini from DefUser.ini "
                "when it is MISSING, so every key and mouse button is unbound")
    return None

def ue_runtime_log_problem(sysdir):
    """An Unreal Engine title must not stage the engine's own <exe>.log.

    The engine writes System\\<ExeName>.log while it runs and holds it open, so
    a staged copy cannot be overwritten on any box where the game is running:
    GAMESYNC ends with failed_files 1 and skips its completion marker. Found
    2026-09-29 - the UT99 trees shipped an empty UNREALTOURNAMENT.log and every
    box syncing during a UT99 game failed on it."""
    try:
        names = os.listdir(sysdir)
    except OSError:
        return None
    low = {n.lower(): n for n in names}
    if "core.u" not in low and "core.dll" not in low:
        return None                      # not an Unreal Engine System dir
    hits = []
    for n in names:
        stem, ext = os.path.splitext(n)
        if ext.lower() == ".exe" and (stem.lower() + ".log") in low:
            hits.append(low[stem.lower() + ".log"])
    if hits:
        return ("System\\%s is the engine's own runtime log - the game rewrites "
                "it and holds it open, so a staged copy fails GAMESYNC on every "
                "box where the game is running; remove it from the library"
                % ", System\\".join(sorted(hits)))
    return None

UE2_INIS = ("UT2004.ini", "UT2003.ini")
# key -> (bad value, why). Each one is a stutter or input-lag cause measured
# against the fleet on 2026-09-30 (.123, Athlon 64 4000+ / HD 3850: "UT2004 and
# UT2003 stutter, every 30 s or so input does not work or hesitates").
_UE2_BAD = {
    "usespeechrecognition": ("true", "UT2004 runs Windows speech recognition on "
                             "the microphone the whole game - a known periodic "
                             "hitch, and nobody on the fleet uses voice commands"),
    "usevoip": ("true", "voice chat keeps the microphone capture open; the fleet "
                "has no microphones"),
    "reducemouselag": ("true", "makes the CPU wait for the GPU every frame - "
                       "input hesitation and stutter, worst on ATI cards"),
    "cachesizemegs": ("32", "the 32 MB default thrashes on these maps; 128 on "
                      "every box UT2003/2004 reaches"),
}
_UE2_DEAD_MASTERS = ("epicgames.com",)


def ue2_config_problems(sysdir):
    """Settings in a staged UT2003/UT2004 ini that make it stutter or keep it
    offline. A WARN, not a FAIL: the title still deploys and runs."""
    out = []
    for name in UE2_INIS:
        path = find_ci(sysdir, name)
        if not path:
            continue
        try:
            with open(path, "rb") as fh:
                text = fh.read().decode("latin-1")
        except OSError:
            continue
        for line in text.splitlines():
            if "=" not in line or line.lstrip().startswith(";"):
                continue
            k, v = line.split("=", 1)
            k, v = k.strip().lower(), v.strip().lower()
            bad = _UE2_BAD.get(k)
            if bad and v == bad[0]:
                out.append("%s %s=%s - %s" % (name, line.split("=", 1)[0].strip(),
                                              line.split("=", 1)[1].strip(), bad[1]))
            if (k.startswith("masterserveraddress") or k == "masterserverlist") and \
                    any(d in v for d in _UE2_DEAD_MASTERS):
                out.append("%s %s - Epic's masters are gone; point it at "
                           "utmaster.openspy.net:28902" % (name, line.strip()))
            if k == "masterserverlist" and ",group=" in v:
                out.append("%s %s - 3369 has no Group member (logs 'Unknown "
                           "member Group in MasterServerList' at every start)"
                           % (name, line.strip()))
    return sorted(set(out))


# --- id-engine configs ------------------------------------------------------
# Quake 1/2/3, SiN, SoF/SoF2, Hexen II, Jedi Academy, RTCW, GoldSrc and DOOM 3
# split a config line into commands at every ';' that is outside double quotes
# BEFORE the tokenizer looks for '//'. So a semicolon in a comment runs the
# rest of the line as a console command. MEASURED on .243's Quake II console at
# every start: `Can't "cmd", not connected` (from "invuse is its action key")
# and `Unknown command "nobody"` (from "nobody wants 1997 walk speed"). Prose
# today; a real command the day a comment starts with one. The rule is scoped
# to titles that carry an id-family engine, by the executable in the tree:
# LithTech (Shogo) and CryEngine (Far Cry) are other parsers.
ID_ENGINE_EXE_RE = re.compile(
    r"^(quake|glquake|winquake|glqwcl|qwcl|quake2|quake3|ioquake3[^/\\]*|sin|sof|"
    r"sof2|sof2mp|glh2|h2|hexen2|jasp|jamp|jk2sp|jk2mp|wolfsp|wolfmp|hl|hlds|"
    r"doom3|kingpin)\.exe$", re.I)
# What an id engine writes at the top of the config it saves on exit. A staged
# copy is one machine's state, and GAMESYNC copies it back over every box's own
# on each sync that walks the title (resolution, sound rate, binds - all of it).
GAME_WRITTEN_CFG_HEADER = "// generated by quake, do not modify"
# The engine EXECS these at startup through its command buffer, which is 8 KB
# in id Tech 1/2 (cmd_text, 8192 bytes; SiN, SoF, Kingpin, GoldSrc inherit it).
# Cbuf_AddText drops a file that does not fit - ALL of it, with one console
# line, `Cbuf_AddText: overflow`. MEASURED on .243, 2026-12-05: SiN Gold's
# 10,043-byte autoexec.cfg (mostly comments) was discarded at every start, so
# its `exec fleetres.cfg` - the launcher's resolution, texture and sound
# settings - never ran on any box. The margin leaves room for what is already
# queued when it is exec'd.
# 3DfxSpl.dll, 3dfxspl2.dll (Glide 2), 3dfxspl3.dll (Glide 3) - see check_title
SPLASH_PLUGIN_RE = re.compile(r"^3dfxspl\d?\.dll$", re.I)

STARTUP_CFGS = {"autoexec.cfg", "config.cfg", "default.cfg", "fleetres.cfg", "fleetkey.cfg"}
CBUF_BYTES = 8192
CBUF_SAFE = 7168


def is_id_engine_title(tdir):
    """True when the title root (or one level down) carries an id-family exe."""
    for root, dirs, files in os.walk(tdir):
        rel = os.path.relpath(root, tdir)
        depth = 0 if rel == "." else rel.count(os.sep) + 1
        if depth >= 1:
            dirs[:] = []
        if any(ID_ENGINE_EXE_RE.match(f) for f in files):
            return True
    return False


def comment_semicolon(line):
    """True when a ';' outside double quotes follows a '//' outside double
    quotes - Cbuf_Execute splits there and runs the rest. Quote parity counts
    from the start of the line, as the engine counts it. Mirrored by
    scripts/fleet/stage-fleetres.py comment_semicolons(), which fixes it."""
    q = 0
    in_comment = False
    i = 0
    while i < len(line):
        c = line[i]
        if c == '"':
            q += 1
        elif not in_comment and c == "/" and line[i:i + 2] == "//" and q % 2 == 0:
            in_comment = True
            i += 2
            continue
        elif in_comment and c == ";" and q % 2 == 0:
            return True
        i += 1
    return False


def id_engine_cfg_problems(tdir):
    """[(severity, check, detail)] for the .cfg files of an id-engine title."""
    out = []
    if not is_id_engine_title(tdir):
        return out
    for root, dirs, files in os.walk(tdir):
        dirs[:] = [d for d in dirs if not d.startswith("_")]
        for fn in files:
            if not fn.lower().endswith(".cfg"):
                continue
            path = os.path.join(root, fn)
            rel = os.path.relpath(path, tdir)
            text = read_text(path)
            for n, line in enumerate(text.splitlines(), 1):
                if comment_semicolon(line):
                    out.append(("fail", "config-semicolon",
                                "%s line %d has a ';' inside a // comment - the "
                                "engine splits commands there and runs the rest "
                                "of the line: %s" % (rel, n, line.strip()[:70])))
            size = os.path.getsize(path)
            if fn.lower() in STARTUP_CFGS and size > CBUF_SAFE:
                out.append(("fail", "config-too-big",
                            "%s is %d bytes; the engine execs it through an %d-byte "
                            "command buffer and DROPS THE WHOLE FILE when it does not "
                            "fit (Cbuf_AddText: overflow). Keep it under %d - move "
                            "commentary to a README" % (rel, size, CBUF_BYTES, CBUF_SAFE)))
            first = next((l.strip() for l in text.splitlines() if l.strip()), "")
            if first.lower().startswith(GAME_WRITTEN_CFG_HEADER):
                out.append(("warn", "per-box-config",
                            "%s is the engine's own saved config (%r) - one "
                            "machine's state, which GAMESYNC copies back over "
                            "every box's own at each sync. Stop shipping it"
                            % (rel, first[:40])))
    return out


def find_ci_path(base, relpath):
    """Case-insensitive lookup of a MULTI-COMPONENT relative path.

    find_ci() takes one name in one directory. Handing it "_disc\\image.iso"
    silently returns None for every title that has one - which is how the first
    version of the disc-mount check "found" that eleven working launchers all
    pointed at missing images. The measurement was the broken thing, not the
    library, and that is the exact shape CLAUDE.md warns about.
    """
    cur = base
    for part in relpath.replace("\\", "/").split("/"):
        if not part or part == ".":
            continue
        cur = find_ci(cur, part)
        if cur is None:
            return None
    return cur


def _bat_var(text, name):
    """Value of a `set "NAME=value"` line in a .bat, or ''."""
    m = re.search(r'(?mi)^\s*set\s+"%s=(.*?)"\s*$' % re.escape(name), text)
    return m.group(1) if m else ""


def _cue_binary(text):
    """The FILE named by a cue sheet's first FILE line, or ''."""
    m = re.search(r'(?mi)^\s*FILE\s+"([^"]+)"', text)
    if m:
        return m.group(1)
    m = re.search(r'(?mi)^\s*FILE\s+(\S+)', text)
    return m.group(1) if m else ""


# A Joliet descriptor is a Supplementary Volume Descriptor (type 2, version 1)
# whose escape sequence at bytes 88-90 names UCS-2 level 1, 2 or 3. Its label
# is UCS-2 BIG-endian at bytes 40-71. The library's ten Joliet images use %/@
# (JKA, MOHAA, Red Faction, System Shock 2) and %/E (BF1942, Max Payne, SoF,
# SoF II, both Serious Sams) - read from the share, 2026-12-04.
JOLIET_ESCAPES = (b"%/@", b"%/C", b"%/E")


def volume_labels_from_descriptors(read_sector):
    """(PVD label, Joliet label or None) from a disc's volume descriptor set.

    `read_sector(n)` returns the 2048-byte payload of logical sector n (short
    or empty past the end of the image), so the caller owns the geometry -
    scripts/fleet/mdf2iso.py --probe reads labels through this function too.
    Returns None when sector 16 does not begin a descriptor set, or the set
    holds no PVD.

    What Windows' CDFS does, and therefore what this does (the published CDFS
    sample, filesys/cdfs/fsctrl.c CdFindActiveVolDescriptor, agrees with what
    XP measured for Max Payne): it mounts through the FIRST Joliet descriptor
    when the disc has one, and the label is that descriptor's, with trailing
    NULs and spaces stripped - from either descriptor. A Joliet label that
    strips to nothing is a BLANK label (vol prints "has no label."), never a
    reason to show the PVD's: so a present-but-blank Joliet label is returned
    as "", and only a disc with no Joliet descriptor at all returns None.
    NUL padding is real here: Max Payne's Joliet label is 'Max Payne', a NUL,
    five UCS-2 spaces and a NUL; JKA's, SoF's and SoF II's are NUL-padded.

    The scan walks the set from sector 16 and STOPS at the terminator or at
    the first descriptor whose version byte is not 1 - both CDFS loops break
    there (CdFindPrimaryVd and CdFindActiveVolDescriptor test
    `CdRvdVersion != VERSION_1`). So an ISO 9660:1999 Enhanced Volume
    Descriptor (type 2, version 2), which genisoimage -iso-level 4 writes
    AHEAD of the Joliet SVD, hides the Joliet label from Windows: it shows
    the PVD's, and so does this. No image in the library has one today."""
    first = read_sector(16)
    if len(first) < 72 or first[1:6] != b"CD001":
        return None
    pvd = joliet = None
    for n in range(16, 32):                  # the set ends at type 255
        vd = first if n == 16 else read_sector(n)
        if (len(vd) < 120 or vd[1:6] != b"CD001" or vd[6] != 1
                or vd[0] == 255):
            break
        if vd[0] == 1 and pvd is None:
            pvd = vd[40:72].decode("latin1").rstrip("\x00 ")
        elif (vd[0] == 2 and joliet is None
              and vd[88:91] in JOLIET_ESCAPES):
            joliet = vd[40:72].decode("utf-16-be", "replace").rstrip("\x00 ")
    return (pvd, joliet) if pvd is not None else None


def _with_descriptors(path, fn):
    """fn(read_sector) for the first sector layout whose sector 16 begins a
    volume descriptor set; fn's answer, or None when no layout does or the
    file cannot be read.

    Handles the three sector layouts that actually turn up on this share:
    2048 (a plain .iso), 2352 (MODE1/2352 raw .bin) and 2448 (2352 plus 96
    bytes of subchannel, which is what a SafeDisc-capable dump has to carry).
    Reading the PVD at a flat offset 32768 gets ZEROS on the latter two - that
    arithmetic slip has already cost this project a wrong conclusion about the
    Generals images being malformed when they were not."""
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            for sector, offset in ((2048, 0), (2352, 16), (2448, 16)):
                if size % sector:
                    continue

                def read_sector(n, sector=sector, offset=offset):
                    f.seek(n * sector + offset)
                    return f.read(2048)

                head = read_sector(16)
                if len(head) < 72 or head[1:6] != b"CD001":
                    continue
                return fn(read_sector)
    except OSError:
        return None
    return None


def iso_volume_labels(path):
    """(PVD label, Joliet label or None), read from the image itself.

    The Joliet label is returned because it is the one Windows SHOWS. XP's CDFS
    mounts a disc through its Joliet descriptor when it has one, and `vol`
    prints that descriptor's label. Measured in the XP build VM, 2026-12-04:
    Max Payne's image carries PVD 'MAX_PAYNE' and Joliet 'Max Payne', and `vol`
    printed "Volume in drive D is Max Payne". A launcher's VOLID is compared
    with what `vol` prints, so a check that reads only the PVD is checking the
    wrong string. A Joliet label of "" is a disc Windows shows with NO label
    (volume_labels_from_descriptors).

    Returns None when no PVD can be found, which is a "could not check", not a
    failure - the caller must render those differently.
    """
    return _with_descriptors(path, volume_labels_from_descriptors)


def shown_label(labels):
    """The label `vol` prints, from iso_volume_labels()'s pair: the Joliet
    label whenever the disc HAS a Joliet descriptor - even a blank one - else
    the PVD's. None = could not read."""
    if labels is None:
        return None
    pvd, joliet = labels
    return joliet if joliet is not None else pvd


def iso_volume_label(path):
    """The label Windows shows for the image: its Joliet label when it has
    one, else its PVD's (iso_volume_labels). None = could not read."""
    return shown_label(iso_volume_labels(path))


def iso_disc_identity(path):
    """md5 of the disc's volume descriptor set - the 2048-byte payloads of
    sector 16 through the terminator - or None when it cannot be read.

    Two images with the same identity are copies of ONE disc, whatever their
    container (a .bin beside a .cue, a 2048-byte .iso): the PVD alone carries
    the volume's size, its creation time and where its root directory sits, so
    two different pressings do not share it. check_disc_label_collisions()
    uses it so that a title carrying a copy of another title's disc is not
    told it would start 'against the wrong disc'."""
    def identity(read_sector):
        h = hashlib.md5()
        for n in range(16, 32):
            vd = read_sector(n)
            if len(vd) < 2048 or vd[1:6] != b"CD001":
                break
            h.update(vd)
            if vd[0] == 255:
                break
        return h.hexdigest()
    return _with_descriptors(path, identity)


# The label tests a disc-mount launcher's :finddisc has carried. `vol` prints
# " Volume in drive D is <label>". The template's test was a SUBSTRING find
# until 2026-12-04, when Soldier of Fortune's VOLID 'SOF' was found to sit
# inside Soldier of Fortune II's label 'sofii_1' - read from the two images
# during the .124 stability campaign, then reproduced with the template's own
# :finddisc on XP in the build VM. It now matches the WHOLE label. A
# hand-copied launcher can still carry the old test (Brood War's does).
FINDDISC_TESTS = (
    ("whole", 'findstr /i /l /e /c:" %VOLID%"'),
    ("substring", 'find /i "%VOLID%"'),
)


_BAT_COMMENT = re.compile(r'(?i)^\s*(?:::|@?\s*rem(?:$|[\s.:/\\(=,;+]))')
_BAT_LABEL = re.compile(r'^\s*:(?!:)\s*(\S+)')


def _finddisc_lines(text):
    """The lines cmd can RUN as a launcher's label test: every :finddisc
    block's lines minus its comments. A block runs from its `:finddisc` label
    to the next label. A launcher with no :finddisc label at all gives every
    non-comment line, so a test written elsewhere is still seen.

    Comments are dropped because a launcher can carry the other test's text in
    a rem - a rolled-back line, a note - and every :finddisc block is kept
    because which one cmd runs depends on where it is called from."""
    live = [ln for ln in text.splitlines() if not _BAT_COMMENT.match(ln)]
    blocks, inside, seen = [], False, False
    for ln in live:
        m = _BAT_LABEL.match(ln)
        if m:
            inside = m.group(1).lower() == "finddisc"
            seen = seen or inside
            continue
        if inside:
            blocks.append(ln)
    return blocks if seen else live


def finddisc_rule(text):
    """Which label test a launcher's :finddisc runs: 'whole', 'substring' or
    None (neither - this check cannot model it).

    Only lines cmd can run count (_finddisc_lines), and a launcher that still
    carries the SUBSTRING test anywhere in them is 'substring' even when the
    whole-label line is there too: ambiguity resolves in the direction that
    warns and fails, never the one that goes quiet."""
    low = "\n".join(_finddisc_lines(text)).lower()
    found = [rule for rule, line in FINDDISC_TESTS if line.lower() in low]
    if "substring" in found:
        return "substring"
    return found[0] if found else None


def label_test_accepts(rule, volid, label):
    """Would a launcher running `rule` with this VOLID take a disc whose
    label is `label` for its own disc? Models the launcher's cmd line:

      whole      vol | findstr /i /l /e /c:" VOLID"  - the line must END with
                 a space and VOLID: VOLID is the whole label, or a tail of it
                 that starts after a space ('Payne' would pass 'Max Payne')
      substring  vol | find /i "VOLID"               - anywhere in the line

    Both measured on XP in the build VM, 2026-12-04 (fdtest.bat with the
    template's own :finddisc): with sofii_1 mounted, VOLID SOF was taken by
    the substring test and refused by the whole-label test."""
    if not volid or label is None:
        return False
    line = (" Volume in drive D is " + label) if label else \
        " Volume in drive D has no label."
    if rule == "whole":
        return line.upper().endswith(" " + volid.upper())
    if rule == "substring":
        return volid.upper() in line.upper()
    return False


def _mount_launchers(tdir):
    """Every disc-mount launcher in a title's tree, as (name relative to the
    title, the launcher's own directory, its text), top level first.

    One level down counts: StarCraft's Brood War launcher is
    BroodWar\\Play Brood War.bat, and its %~dp0 is BroodWar\\, so its image
    resolves from THERE. `_`-prefixed directories hold payloads (_disc\\),
    never launchers, and nothing deeper has ever held one."""
    out = []
    try:
        with os.scandir(tdir) as it:        # d_type from the listing: no stat
            top = sorted(it, key=lambda e: e.name)
    except OSError:
        return out
    subdirs = []
    for e in top:
        if e.name.lower().endswith(".bat"):
            out.append((e.name, tdir, e.path))
        elif not e.name.startswith("_") and e.is_dir():
            subdirs.append(e.name)
    for d in subdirs:
        try:
            names = sorted(os.listdir(os.path.join(tdir, d)))
        except OSError:
            continue
        for fn in names:
            if fn.lower().endswith(".bat"):
                out.append((d + "\\" + fn, os.path.join(tdir, d), os.path.join(tdir, d, fn)))
    found = []
    for rel, bdir, path in out:
        text = read_text(path)
        if 'set "VOLID=' in text and 'set "IMAGE=' in text:
            found.append((rel, bdir, text))
    return found


def _image_in_title(tdir, bdir, rel):
    """Resolve a launcher's %~dp0-relative IMAGE path inside its title.

    Returns (path or None, escapes). `..` is allowed while it stays inside
    the title: an expansion's launcher one level down (Title\\Expansion\\)
    may mount the parent's Title\\_disc\\ as %~dp0..\\_disc\\x.iso, and
    find_ci_path() cannot take `..` at all. A path that climbs OUT of the
    title is `escapes` = True: GAMESYNC copies each title on its own, so what
    it points at is another title's tree, or nothing."""
    try:
        stack = [p for p in os.path.relpath(bdir, tdir).split(os.sep)
                 if p not in ("", ".")]
    except ValueError:
        return None, True
    if any(p == ".." for p in stack):
        return None, True
    for part in rel.replace("\\", "/").split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            if not stack:
                return None, True
            stack.pop()
        else:
            stack.append(part)
    real = find_ci_path(tdir, "/".join(stack))
    if real is not None and not os.path.isfile(real):
        real = None                 # a directory is not a disc image
    return real, False


def _launcher_disc(tdir, bdir, text):
    """(VOLID, label-test rule, image file to read) for a disc-mount
    launcher of title `tdir` sitting in directory `bdir`, or None when the
    image does not resolve - check_title() reports every way that can
    happen."""
    image = _bat_var(text, "IMAGE")
    if not image.startswith("%~dp0"):
        return None
    real, escapes = _image_in_title(tdir, bdir, image[len("%~dp0"):])
    if real is None or escapes:
        return None
    probe = real
    if real.lower().endswith(".cue"):
        binname = _cue_binary(read_text(real))
        probe = find_ci(os.path.dirname(real), binname) if binname else None
        if probe is None:
            return None
    return _bat_var(text, "VOLID"), finddisc_rule(text), probe


# The capability gate's OS order (scripts/gamegate/SCHEMA.md, `min_os`).
OS_ORDER = ("win9x", "win2k", "winxp", "vista", "win7", "win8", "win10")


def title_is_vista_or_later(req):
    """True when the TITLE's own min_os keeps it off every XP box. A per-
    shortcut min_os does not count: the tree is still copied to XP then."""
    m = (req or {}).get("min_os")
    return m in OS_ORDER and OS_ORDER.index(m) >= OS_ORDER.index("vista")



# --- DirectX prerequisite (agent 1.103.0, agent/shared/dxprereq.h) ----------
DX_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,47}$")


def dx_ver(s):
    """'4.06.02.0436' -> (4, 6, 2, 436); None unless 2-4 numeric parts -
    the same acceptance as dx_ver_parse() in the agent."""
    if not isinstance(s, str):
        return None
    parts = s.strip().split(".")
    if not 2 <= len(parts) <= 4 or not all(p.isdigit() for p in parts):
        return None
    return tuple(int(p) for p in parts) + (0,) * (4 - len(parts))


# agent/src/gamesync.c reads redist.txt with gs_slurp(path, 4096), which returns
# NOTHING for a larger file - not the first 4096 bytes. Must match.
DX_REDIST_READ_BYTES = 4096


def dx_redist_parse(text):
    """redist.txt -> dict(version, run, max_os) or None, as dx_redist_parse()."""
    r = {"version": "", "run": "", "max_os": ""}
    for line in text.splitlines():
        if line.startswith("#") or "\t" not in line:
            continue
        k, v = line.split("\t", 1)
        if k in r:
            r[k] = v.rstrip("\r ")
    if dx_ver(r["version"]) is None or not r["run"]:
        return None
    prog = r["run"].split(" ", 1)[0]
    if prog.startswith(("\\", "/")) or (len(prog) > 1 and prog[1] == ":") or ".." in prog:
        return None
    return r


def directx_problems(lib, req):
    """Problems with a title's min_directx / directx_redist, [] when fine."""
    mn = req.get("min_directx")
    name = req.get("directx_redist")
    if mn is None and name is None:
        return []
    if mn is None:
        return ["directx_redist without min_directx does nothing"]
    if dx_ver(mn) is None:
        return ["min_directx %r is not the registry form (e.g. 4.06.02.0436)" % (mn,)]
    if name is None:
        return []
    if not isinstance(name, str) or not DX_NAME_RE.match(name):
        return ["directx_redist %r is not a plain folder name" % (name,)]
    rdir = find_ci(lib, "_redist")
    rdir = find_ci(rdir, name) if rdir else None
    rtxt = find_ci(rdir, "redist.txt") if rdir else None
    if not rtxt:
        return ["_redist/%s/redist.txt is missing - a box below DirectX %s gets "
                "nothing installed" % (name, mn)]
    size = os.path.getsize(rtxt)
    if size > DX_REDIST_READ_BYTES:
        return ["_redist/%s/redist.txt is %d bytes: the agent reads NONE of a redist.txt "
                "over %d (gs_slurp refuses it), so a box below DirectX %s logs it as "
                "missing and gets nothing installed - shorten the comments"
                % (name, size, DX_REDIST_READ_BYTES, mn)]
    r = dx_redist_parse(read_text(rtxt))
    if r is None:
        return ["_redist/%s/redist.txt does not parse (version + relative run line)" % name]
    if dx_ver(r["version"]) < dx_ver(mn):
        return ["_redist/%s installs %s, below the title's min_directx %s"
                % (name, r["version"], mn)]
    prog = r["run"].split(" ", 1)[0]
    exe = find_ci_path(rdir, prog.replace("\\", "/"))
    if not exe:
        return ["_redist/%s/%s (its run line) does not exist" % (name, prog)]
    # DXCORE 2 copies its folder off the share by DXCORE.LST and refuses to run
    # without one (a listing over Win98's client can end early and look whole)
    if os.path.basename(exe).upper() == "DXCORE.EXE":
        return ["_redist/%s: %s" % (name, p) for p in _dxmanifest().check(os.path.dirname(exe))]
    return []


_DXMANIFEST = None


def _dxmanifest():
    """scripts/fleet/dxmanifest.py, loaded by path (no sys.path change)."""
    global _DXMANIFEST
    if _DXMANIFEST is None:
        import importlib.util
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fleet", "dxmanifest.py")
        spec = importlib.util.spec_from_file_location("dxmanifest", path)
        _DXMANIFEST = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_DXMANIFEST)
    return _DXMANIFEST


def check_title(lib, title):
    """Every check below is a defect that really reached a box."""
    out = []
    tdir = os.path.join(lib, title)

    def fail(check, detail):
        out.append(Problem(title, "fail", check, detail))

    def warn(check, detail):
        out.append(Problem(title, "warn", check, detail))

    # --- launch.txt: without it the title deploys but is unreachable ---------
    lpath = os.path.join(tdir, "launch.txt")
    if not os.path.isfile(lpath):
        fail("launch.txt", "missing — the title would deploy with no shortcut, "
                           "so it lands on the box and nobody can start it")
        return out

    raw = read_text(lpath)

    # The agent stops reading at 1023 bytes. A data line past that is silently
    # lost, which reads as "that game has no shortcut" with nothing to explain
    # it. Comments above the data lines are how this happens in practice.
    data_lines = []
    for idx, line in enumerate(raw.splitlines()):
        s = line.strip()
        if s and not s.startswith("#"):
            data_lines.append((idx, line))

    if not data_lines:
        fail("launch.txt", "no data lines — only comments or blanks")

    # Where does the LAST data line end, in bytes?
    pos, last_end = 0, 0
    for line in raw.splitlines(True):
        s = line.strip()
        if s and not s.startswith("#"):
            last_end = pos + len(line.encode("latin1"))
        pos += len(line.encode("latin1"))
    if last_end > LAUNCH_TXT_READ_LIMIT:
        fail("launch.txt", "a data line ends at byte %d, past the agent's "
                           "%d-byte read — that shortcut is silently lost. "
                           "Move data lines above the comments."
                           % (last_end, LAUNCH_TXT_READ_LIMIT))

    try:
        with open(os.path.join(tdir, "requires.json"), encoding="utf-8") as fh:
            req = json.load(fh)
        req = req if isinstance(req, dict) else {}
    except (OSError, ValueError):
        req = {}
    icons_9x_cannot_draw = set()
    for prob in directx_problems(lib, req):
        fail("directx", prob)

    for _, line in data_lines:
        parts = line.rstrip("\r\n").split("\t")
        target = parts[0].strip()
        icon = parts[2].strip() if len(parts) >= 3 else ""

        if not target:
            fail("launch.txt", "a data line has an empty target")
            continue

        # The DISPLAY NAME becomes the .lnk filename, so it must be a legal
        # Windows filename. Redneck Rampage shipped "Redneck Rampage - Setup /
        # Network Config" and that shortcut has NEVER existed on any box: the
        # agent logs "could not create desktop shortcut" and moves on, so a
        # title quietly loses a launcher with nothing on the desktop to show
        # for it. Same family as the parentheses rule - a character that is
        # fine in prose and fatal in a path.
        # NB this applies to the display name ONLY. The target and icon fields
        # are PATHS and legitimately contain backslashes (AGAIN\BUBBA.ICO).
        disp = parts[1].strip() if len(parts) >= 2 else ""
        if disp:
            bad = [c for c in '\\/:*?"<>|' if c in disp]
            if bad:
                fail("launch.txt", "display name %r contains %s, which is "
                                   "illegal in a filename — the .lnk cannot be "
                                   "created and that launcher silently never "
                                   "appears" % (disp, " ".join(repr(c) for c in bad)))

        # The optional 4th column is a desktop FOLDER (agent 1.102.0,
        # agent/shared/deskset.h ds_folder_ok). A name the agent refuses puts
        # the icon flat on the desktop with only a log line to say why.
        folder = parts[3].strip() if len(parts) >= 4 else ""
        if folder and not desktop_folder_ok(folder):
            fail("launch.txt", "desktop folder %r is not a usable folder name - one "
                               "component, at most %d characters, none of \\ / : * ? \" < > |, "
                               "no leading or trailing blank or dot; the agent puts the "
                               "icon on the desktop instead" % (folder, DESKTOP_FOLDER_MAX))

        # ( and ) survive a desktop double-click and break agent launching,
        # so a broken launcher looks perfect to a human tester.
        if "(" in target or ")" in target:
            fail("filename", "%r contains parentheses — cannot be launched "
                             "through the agent (the double cmd /c loses the "
                             "quoting). Rename with a dash." % target)

        tpath = os.path.join(tdir, target.replace("\\", os.sep))
        if not os.path.isfile(tpath):
            fail("launch.txt", "names %r which is not in the tree — no shortcut "
                               "is made and nothing says why" % target)

        # An icon path that does not resolve degrades silently to auto-
        # resolution, i.e. to exactly the wrong icon the field exists to stop.
        if icon:
            ipath = os.path.join(tdir, icon.replace("\\", os.sep))
            if not os.path.isfile(ipath):
                fail("icon", "launch.txt names icon %r which is not in the "
                             "tree — it degrades silently to the auto-resolved "
                             "icon" % icon)
            else:
                prob = icon_xp_problem(ipath)
                if prob:
                    (fail if prob[0] == "fail" else warn)(
                        "icon", "icon %r %s" % (icon, prob[1]))
                prob9 = icon_9x_problem(ipath)
                min_os, max_os = shortcut_os_range(req, target)
                if prob9 and max_os == "win9x":
                    # A shortcut that exists ONLY for 9x boxes, with an icon
                    # no 9x box can draw: it defeats its own purpose.
                    fail("icon", "%r is a Windows 9x shortcut, and its icon %r "
                                 "%s" % (target, icon, prob9))
                elif prob9 and min_os in (None, "win9x"):
                    icons_9x_cannot_draw.add(icon)

    # One line per title, not per shortcut: today the gate keeps every one of
    # these off the only Win9x box (a CPU floor or an operator override), so
    # this is a latent defect for the next 9x box, not a broken desktop.
    for icon in sorted(icons_9x_cannot_draw):
        warn("icon", "icon %r %s - a Windows 9x box that receives this title "
                     "would show it" % (icon, icon_9x_problem(os.path.join(
                         tdir, icon.replace("\\", os.sep)))))

    # --- Unreal Engine User.ini: an installer stub unbinds every key --------
    for sysname in ("System", "SYSTEM"):
        sysdir = find_ci(tdir, sysname)
        if sysdir:
            why = ue_userini_problem(sysdir)
            if why:
                fail("user.ini", why)
            why = ue_runtime_log_problem(sysdir)
            if why:
                fail("runtime-log", why)
            for why in ue2_config_problems(sysdir):
                warn("ue2-config", why)
            break

    # --- install.reg: merged after copying; malformed = silently not merged --
    rpath = os.path.join(tdir, "install.reg")
    if os.path.isfile(rpath):
        reg = read_text(rpath)
        head = reg.lstrip()[:40].upper()
        # Two valid dialects, and the difference only matters off the NT family:
        #   REGEDIT4                              -> merges everywhere, incl. Win9x
        #   Windows Registry Editor Version 5.00  -> XP and later ONLY
        # The current fleet is XP + one Win7, so v5 is fine today. It is still
        # worth flagging: a Win9x box would merge nothing and report nothing,
        # and this project has had Win98 machines. Deliberately a WARN, not a
        # fail - claiming a deploy-breaker that is not one trains people to
        # ignore the tool.
        if head.startswith("REGEDIT4"):
            pass
        elif head.startswith("WINDOWS REGISTRY EDITOR VERSION 5"):
            warn("install.reg", "REGEDIT5 dialect — merges on XP/Win7 (the whole "
                                "current fleet) but silently does nothing on "
                                "Win9x. REGEDIT4 works on both.")
        else:
            fail("install.reg", "starts with neither REGEDIT4 nor 'Windows "
                                "Registry Editor Version 5.00' — regedit will "
                                "refuse it and report nothing")
        # REGEDIT4 is an ANSI, CRLF format. XP's regedit tolerates LF, so this
        # is a warning rather than a failure - but hex(2) values in a REGEDIT4
        # file are byte-per-character, and mixing conventions is how the
        # DevicePath truncation bug happened in the PXE image.
        if "\r\n" not in reg and "\n" in reg:
            warn("install.reg", "LF line endings (regedit expects CRLF; XP "
                                "tolerates it, Win9x is less forgiving)")

    # --- DOSBox titles: fullscreen is a user requirement --------------------
    confs = [f for f in os.listdir(tdir) if f.lower().endswith(".conf")]
    if confs:
        saw_fullscreen = False
        for c in confs:
            body = read_text(os.path.join(tdir, c))
            if re.search(r"^\s*fullscreen\s*=\s*true", body, re.I | re.M):
                saw_fullscreen = True
        if not saw_fullscreen:
            warn("fullscreen", "DOSBox title: no conf sets fullscreen=true "
                               "(all staged games must run fullscreen)")

    # --- DOSGAME.TXT: the title's REAL-DOS launcher --------------------------
    #
    # A DOS title's Windows shortcut starts the DOSBox staged beside it, and
    # DOSBox needs roughly a gigahertz of host CPU to emulate a 486. On the
    # fleet's Pentium 1 that is refused - while the DOS binary the emulator is
    # running is native to the machine. DOSGAME.TXT is how the tree tells the
    # real-mode DOS menu (DOSGAME.EXE, which already scans C:\GAMES) which file
    # to start, because no ranking of 8.3 names can pick the DOS build out of a
    # Windows-built tree. Generated by scripts/fleet/stage-dosnative.py.
    #
    # Every check here is a way the declaration could be WORSE than the guess
    # it replaces, which is the only way this feature can hurt.
    decl = find_ci(tdir, "DOSGAME.TXT")
    if decl:
        if os.path.basename(decl) != "DOSGAME.TXT":
            warn("dosgame.txt", "named %r; real DOS is case-blind so this "
                                "still resolves, but the library should be "
                                "consistent" % os.path.basename(decl))
        dlines = [l for l in read_text(decl).splitlines()
                  if l.strip() and not l.strip().startswith(("#", ";"))]
        if not dlines:
            fail("dosgame.txt", "no data line — DOSGAME.EXE falls back to "
                                "guessing, which on a staged tree picks a "
                                "Windows binary")
        else:
            # Only the FIRST data line is read, exactly like launch.txt.
            launcher = dlines[0].split("\t")[0].strip()
            if "(" in launcher or ")" in launcher:
                fail("dosgame.txt", "launcher %r contains a parenthesis" % launcher)
            stem, _, ext = launcher.partition(".")
            if len(stem) > 8 or len(ext) > 3 or not launcher:
                fail("dosgame.txt", "launcher %r is not an 8.3 name — real DOS "
                                    "would see a mangled 8.3 alias instead and "
                                    "the declaration would never match" % launcher)
            target = find_ci(tdir, launcher)
            if target is None:
                fail("dosgame.txt", "names %r, which is not in the tree "
                                    "(case-insensitive) — DOSGAME.EXE ignores "
                                    "the declaration and guesses" % launcher)
            elif launcher.lower().endswith((".exe", ".com")):
                kind = mz_kind(target)
                if kind in ("PE", "NE"):
                    fail("dosgame.txt", "names %r, which is a %s (Windows) "
                                        "binary — started from real DOS that is "
                                        "'This program cannot be run in DOS "
                                        "mode', not a game" % (launcher, kind))
                elif kind is None:
                    fail("dosgame.txt", "names %r, which is not an executable "
                                        "image at all" % launcher)

    # --- per-box resolution: FLEETRES ---------------------------------------
    #
    # ONE staged tree deploys to EIGHT monitors — four 1920x1080 LCDs and four
    # CRTs, two of them 4:3 tubes being driven at 5:4. A resolution written into
    # a staged config is therefore wrong somewhere BY CONSTRUCTION, and the
    # whole library used to be pinned at 1024x768 (Tiberian Sun at 640x480).
    # The fix is FLEETRES.EXE + FLEETRES.BAT staged in the title, called by its
    # launchers. These checks catch the half-applied version of that fix, which
    # is silent: the game still starts, just at the wrong size on most boxes.
    bats = [f for f in os.listdir(tdir) if f.lower().endswith(".bat")]
    bodies = {b: read_text(os.path.join(tdir, b)) for b in bats}
    has_exe = os.path.isfile(os.path.join(tdir, "FLEETRES.EXE"))
    has_bat = os.path.isfile(os.path.join(tdir, "FLEETRES.BAT"))

    if has_exe != has_bat:
        fail("fleetres", "FLEETRES.%s is staged without FLEETRES.%s — the "
                         "launchers would call a block that is not there, or "
                         "measure a panel nothing reads"
                         % ("EXE" if has_exe else "BAT",
                            "BAT" if has_exe else "EXE"))

    # A launcher that expands FR_* without calling the block gets empty strings
    # — i.e. `-w  -h ` on a command line, silently.
    #
    # A HELPER .bat INHERITS FR_* FROM THE LAUNCHER THAT CALLED IT, and this
    # check has to know that or it reports a working title as broken.
    # Quake III's FLEETGL.BAT is exactly that: every "Play ....bat" in the tree
    # does `call FLEETRES.BAT` and then `call FLEETGL.BAT`, so FR_W and FR_H are
    # already in the environment by the time the helper reads them. Requiring
    # every file that mentions %FR_* to call the block itself failed the whole
    # library on that one file - and a validator that cries wolf is one people
    # learn to ignore, which is the same argument that demoted the REGEDIT5
    # check to a warning.
    #
    # So the rule is: a file may inherit FR_* if some OTHER .bat in the same
    # tree calls it by name and that caller does satisfy the block. A helper
    # nothing calls is still a failure - it would run with empty variables.
    callers = {}
    for b, body in bodies.items():
        low = body.lower()
        for other in bodies:
            if other == b:
                continue
            if re.search(r"\bcall\b[^\r\n]*" + re.escape(other.lower()), low):
                callers.setdefault(other, []).append(b)

    for b, body in bodies.items():
        # The CALL, not the mention. Testing for the bare name "FLEETRES.BAT"
        # passes a launcher that only names it in a comment — and a good
        # comment DOES name it, to say where the resolution comes from.
        if "%FR_" not in body or FLEETRES_CALL_RE.search(body):
            continue
        inherited = [c for c in callers.get(b, [])
                     if FLEETRES_CALL_RE.search(bodies[c])]
        if inherited:
            continue
        if callers.get(b):
            fail("fleetres", "%r uses %%FR_*%% and is called only by %s, which "
                             "does not call FLEETRES.BAT either — so every one "
                             "of those expands to nothing"
                             % (b, ", ".join(sorted(callers[b]))))
        else:
            fail("fleetres", "%r uses %%FR_*%% but never calls FLEETRES.BAT, so "
                             "every one of those expands to nothing" % b)

    # `%%` is an escape ONLY inside a for loop. Anywhere else cmd.exe reduces
    # `"%%FR_GLIDE%%"` to the literal text `%FR_GLIDE%`, so a comparison against
    # it can never be true and the whole block is a silent no-op that reads
    # perfectly in review. This really shipped once, in the per-box render-device
    # block, and it is the same shape as every other defect this repo has paid
    # for: the tool reported success.
    # The distinction that makes this precise rather than noisy: a FOR loop
    # variable is ONE character (%%A, %%~K, %%D) and is never closed with a
    # second %%, while an environment variable is %%NAME%%. So match only a
    # doubled pair around a multi-character identifier, and skip any line that
    # carries a `for` anyway. Without both, this check fires on every mount
    # launcher in the library and trains people to ignore it.
    dbl = re.compile(r"%%[A-Za-z_][A-Za-z0-9_]+%%")
    for b, body in bodies.items():
        for line in body.splitlines():
            st = line.strip().lower()
            if st.startswith("rem") or st.startswith("::"):
                continue
            if re.search(r"(^|[\s(&|])for\s", st):
                continue
            m = dbl.search(line)
            if m:
                fail("fleetres-percent",
                     "%r contains %s outside a for loop — cmd.exe compares the "
                     "literal text, so this line silently does nothing"
                     % (b, m.group(0)))

    # A launcher that swaps the game-local nGlide wrapper must be able to swap
    # it BACK. A one-way rename strands the wrapper aside the moment the 3dfx
    # card comes out, and the six boxes with no Glide silicon depend on it.
    for b, body in bodies.items():
        if ".nglide" not in body.lower():
            continue
        if not re.search(r'move\s+/y\s+"[^"]*glide2x\.dll"\s+"[^"]*\.nglide"',
                         body, re.I):
            fail("fleetres-glide",
                 "%r mentions .nglide but never moves glide2x.dll aside" % b)
        # the way back may MOVE or COPY: since 2026-10-01 the library ships the
        # wrapper as .nglide and the generated launchers copy it in
        if not re.search(r'(?:move|copy)\s+/y\s+"[^"]*\.nglide"\s+"[^"]*glide2x\.dll"',
                         body, re.I):
            fail("fleetres-glide",
                 "%r moves the nGlide wrapper aside but never restores it — a "
                 "box that loses its 3dfx card would be left with no Glide "
                 "path at all" % b)

    # DOSBox: `fullresolution=original` changes the WHOLE DESKTOP to the DOS
    # mode. Measured on .145 with DISPLAYCFG: the desktop really does drop to
    # 640x480 and a 4:3 signal is handed to a 16:9 panel, and it is left behind
    # after a crash. `desktop` + `aspect=true` pillarboxes correctly instead —
    # but only on an LCD, so this cannot be a staged constant either way. The
    # launcher has to rewrite it per box.
    sdl_confs = [c for c in confs
                 if re.search(r"^\s*fullresolution\s*=", read_text(os.path.join(tdir, c)),
                              re.I | re.M)]
    if sdl_confs:
        rewritten = set()
        rw = re.compile(r"-ini\s+\"([^\"]+)\"\s+sdl\s+fullresolution\s+"
                        r"%FR_DOSFULLRES%", re.I)
        for body in bodies.values():
            for m in rw.finditer(body):
                # the path is a BATCH EXPRESSION, "%~dp0dosboxD1.conf", which
                # os.path.basename cannot split (there is no separator in it),
                # so match on the conf name appearing in it.
                rewritten.add(m.group(1).lower())
        for c in sdl_confs:
            if not any(c.lower() in r for r in rewritten):
                fail("fleetres-dosbox",
                     "%s sets [sdl] fullresolution but no launcher rewrites it "
                     "with FLEETRES (-ini ... sdl fullresolution "
                     "%%FR_DOSFULLRES%%). Left as a staged constant it is wrong "
                     "on half the fleet: `original` retargets the whole desktop "
                     "on an LCD, `desktop` is wrong on a CRT." % c)

    # id Tech 3: r_mode / r_customwidth / r_customheight / r_fullscreen are
    # CVAR_LATCH — they bite only at renderer init. A `seta r_mode` in the
    # staged autoexec.cfg runs after Com_StartupVariable and before R_Init, so
    # it BEATS the command line; that is exactly why passing +set r_mode on the
    # command line did nothing on .123. The mode has to come from the launcher,
    # and these two setas have to be gone for it to arrive.
    #
    # The same walk also looks for a LIVE 3dfx splash plugin (3dfxspl*.dll).
    # Glide loads it by name from the game folder first, so a copy in a title
    # tree replaces the splash the box's own Glide shows: on .124 Carmageddon
    # 2 showed AmigaMerlin's splash from its own folder instead of system32's
    # (2026-12-19). The library ships them as .game files
    # (stage-fleetres.py SPLASH_MD5).
    for root, dirs, files in os.walk(tdir):
        dirs[:] = [d for d in dirs if not d.startswith("_")]
        for fn in files:
            if SPLASH_PLUGIN_RE.match(fn):
                fail("splash-plugin",
                     "%s is a live 3dfx splash plugin - Glide loads it from the "
                     "game folder before the box's own; ship it as %s.game "
                     "(stage-fleetres.py renames)"
                     % (os.path.relpath(os.path.join(root, fn), tdir), fn))
                continue
            if fn.lower() != "autoexec.cfg":
                continue
            path = os.path.join(root, fn)
            rel = os.path.relpath(path, tdir)
            body = read_text(path)
            for n, line in enumerate(body.splitlines(), 1):
                m = re.match(r"\s*seta\s+(r_mode|r_fullscreen)\b", line, re.I)
                if m:
                    fail("idtech3-latch",
                         "%s line %d sets %s, a CVAR_LATCH cvar read at renderer "
                         "init — it silently beats the launcher's +set and pins "
                         "every monitor on the fleet to one resolution. Delete "
                         "it and let the launcher supply the mode: %s"
                         % (rel, n, m.group(1), line.strip()[:60]))

    # ---- engine configs: a double quote must not span a newline -----------
    #
    # Quake II's tokenizer (SiN, Quake 2, SoF, Hexen II ...) and LithTech's
    # (Shogo) let a QUOTED STRING RUN PAST THE END OF THE LINE. So a config
    # line holding an odd number of double quotes swallows the NEXT line into
    # a string. Two ways that bites, both seen in this library:
    #
    #   * a `bind`/`rangebind` with a missing closing quote simply does not
    #     take, and neither does the line after it. Shogo shipped
    #     `rangebind "##keyboard" "##9 0.0 0.0 "Weapon_7"` -- keys 8 and 9
    #     were dead in a staged game and nothing reported it.
    #   * a COMMENT that opens a quote on one line and closes it on the next
    #     puts the second line's `//` inside a string, so the comment marker
    #     stops working and the prose is executed as console commands.
    #
    # Either way the failure is silent and presents as "the config is not
    # taking" -- which sends you looking at the engine instead of the file.
    for root, dirs, files in os.walk(tdir):
        dirs[:] = [d for d in dirs if not d.startswith("_")]
        for fn in files:
            if fn.lower() not in ("autoexec.cfg", "config.cfg", "default.cfg"):
                continue
            path = os.path.join(root, fn)
            rel = os.path.relpath(path, tdir)
            for n, line in enumerate(read_text(path).splitlines(), 1):
                if line.count('"') % 2:
                    fail("config-quotes",
                         "%s line %d has an unmatched double quote, so the "
                         "quote spans into the next line and BOTH are "
                         "silently swallowed: %s"
                         % (rel, n, line.strip()[:70]))

    # ---- id-engine configs: comment semicolons, staged game-written state --
    for severity, check, detail in id_engine_cfg_problems(tdir):
        (fail if severity == "fail" else warn)(check, detail)

    # ---- PE subsystem version: XP refuses a Vista-only binary outright -----
    #
    # This is a LOAD-TIME refusal, so the failure is maximally silent: no
    # window, no dialog from the program, nothing in its own log, and the
    # launcher's `start ""` throws the exit code away. It presents as "the
    # game does nothing when you double-click it".
    #
    # A title whose requires.json says min_os vista or later never reaches an
    # XP box (the gate refuses it there, as a hard NO), so the XP loader rule
    # does not apply to it. HaloCE (2026-11-13) is the case: Chimera/Balltze
    # cannot run on XP at all, and its app-local UCRT DLLs are subsystem 10.0.
    for root, dirs, files in ([] if title_is_vista_or_later(req) else os.walk(tdir)):
        dirs[:] = [d for d in dirs if not d.startswith("_")]
        for fn in files:
            if not fn.lower().endswith((".exe", ".dll")):
                continue
            path = os.path.join(root, fn)
            ver = pe_subsystem_version(path)
            if ver and ver[0] > MAX_SUBSYSTEM_MAJOR:
                fail("pe-subsystem",
                     "%s is PE subsystem %d.%d — XP's loader refuses anything "
                     "from 6.0 (Vista) before a single instruction runs, with "
                     "no dialog and nothing in any log. Restage a build "
                     "targeting 5.x, or drop the file if nothing launches it."
                     % (os.path.relpath(path, tdir), ver[0], ver[1]))

    # --- disc-mount launchers: the image must exist AND the label must match -
    #
    # A mount launcher decides "is the disc already there?" with :finddisc,
    # which compares VOLID against what `vol` PRINTS for each drive - the
    # Joliet label when the disc has a Joliet descriptor, else the PVD's
    # (iso_volume_labels) - and only when no drive passes does it look for
    # the MARKER file. Get VOLID wrong and nothing says so: the label test can
    # never pass, so the disc is found only through its MARKER. If the marker
    # is on the disc the launcher works and hides the typo; if it is not,
    # :waitdisc spins out its ~30 seconds, :anydisc then finds the drive that
    # DID mount, and the launcher reports "MOUNT FAILED - started against an
    # unrelated disc" about its own disc - which reads as a broken mounter on
    # the box rather than a typo in the library. An IMAGE path that points at
    # a file GAMESYNC never deployed stops the launcher with "The disc image
    # is missing from the game folder", which is easy to cause and hard to
    # trace, because _disc\ is easy to forget when a title is copied.
    #
    # Both are checkable from here, against the image itself, so they are.
    for fn, bdir, text in _mount_launchers(tdir):
        volid = _bat_var(text, "VOLID")
        image = _bat_var(text, "IMAGE")
        if not image.startswith("%~dp0"):
            fail("disc-mount", "%s: IMAGE=%r is not relative to %%~dp0, so the "
                               "title does not relocate" % (fn, image))
            continue
        rel = image[len("%~dp0"):]
        real, escapes = _image_in_title(tdir, bdir, rel)
        if escapes:
            fail("disc-mount", "%s: IMAGE=%r climbs out of the title's own folder. "
                               "GAMESYNC copies each title on its own, so on a "
                               "box that path is another title's tree or nothing. "
                               "Keep the image inside this title (its _disc\\)"
                               % (fn, image))
            continue
        if real is None:
            fail("disc-mount", "%s: the disc image it mounts is not in the tree "
                               "(%s). Unless its disc is already in a drive, the "
                               "launcher stops with \"The disc image is missing "
                               "from the game folder\" and tells the operator to "
                               "re-run GAMESYNC - which cannot help, because the "
                               "library does not have the file." % (fn, image))
            continue
        ipath = real
        # A .cue names its own data file; check that too, and probe the image.
        probe = ipath
        if ipath.lower().endswith(".cue"):
            binname = _cue_binary(read_text(ipath))
            binpath = find_ci(os.path.dirname(ipath), binname) if binname else None
            if binpath is None:
                fail("disc-mount", "%s: the cue sheet %s names %r and that file "
                                   "is not beside it - Daemon Tools cannot mount "
                                   "a cue whose FILE line does not resolve"
                                   % (fn, os.path.basename(ipath), binname))
                continue
            probe = binpath
        labels = iso_volume_labels(probe)
        rule = finddisc_rule(text)
        if labels is None:
            warn("disc-mount", "%s: could not read an ISO9660 volume label out of "
                               "%s, so its VOLID could not be checked"
                               % (fn, os.path.basename(probe)))
        elif rule is None:
            # The ONLY report this launcher gets: check_disc_label_collisions()
            # cannot model a test it does not know, so it skips it.
            warn("disc-mount", "%s: its :finddisc runs neither label test this "
                               "check knows, so neither its VOLID nor whether it "
                               "takes another title's disc for its own could be "
                               "checked. Regenerate it from provisioning/discmount/"
                               "mount-launcher-template.bat" % fn)
        else:
            pvd, joliet = labels
            shown = shown_label(labels)
            if not shown:
                fail("disc-mount", "%s: its disc shows NO label - vol prints \"has "
                                   "no label.\"%s - so no VOLID (this one is %r) "
                                   "can identify it by label, and the launcher can "
                                   "find the disc only by its MARKER (if the marker "
                                   "is not on the disc, it reports MOUNT FAILED "
                                   "against its own disc). A disc with no label "
                                   "needs a template that tests the marker alone"
                                   % (fn, " (its Joliet label is blank; the PVD "
                                      "says %r)" % pvd if joliet == "" and pvd else "",
                                      volid))
            elif not label_test_accepts(rule, volid, shown):
                fail("disc-mount", "%s: VOLID=%r never matches its own disc, which "
                                   "Windows shows as %r%s. The label test can only "
                                   "fail, so the launcher can find the disc only by "
                                   "its MARKER - and if the marker is not on the "
                                   "disc, it reports MOUNT FAILED against its own "
                                   "disc. Set VOLID to the WHOLE label exactly as "
                                   "vol prints it."
                                   % (fn, volid, shown,
                                      " (the Joliet label; the ISO9660 PVD says "
                                      "%r)" % pvd if joliet and joliet != pvd else ""))
            if rule == "substring":
                warn("disc-mount", "%s: its :finddisc still runs the old SUBSTRING "
                                   "label test - any disc whose label CONTAINS "
                                   "VOLID passes it (SoF's 'SOF' passed on SoF "
                                   "II's 'sofii_1', reproduced on XP 2026-12-04). "
                                   "Regenerate it from provisioning/discmount/"
                                   "mount-launcher-template.bat" % fn)

    return out


# ---------------------------------------------------------------------------
# ONE VALIDATOR AT A TIME.
#
# This walks ~40 GB of staged tree over SMB, and today several agents ran it
# concurrently: 15 processes at once, 9 of them stuck in uninterruptible IO,
# the oldest 19 minutes in, none able to finish. Three separate agents read
# their own stall as a test failure and one nearly reported a pass that had
# actually been SIGTERMed at its timeout.
#
# A slow check is tolerable. A check that cannot finish, and whose stall looks
# exactly like a failure, is worse than no check - so serialise it. A waiter
# says what it is waiting for rather than sitting mute, and --no-wait exists
# for a caller that would rather be told than queue.
# ---------------------------------------------------------------------------
_LOCK_PATH = os.path.join(tempfile.gettempdir(), "validate-staged-library.lock")


def _acquire_lock(wait_s, quiet=False):
    """Return the held lock file, or None if we gave up waiting.

    Deliberately advisory and best-effort: on a platform without fcntl, or if
    anything about locking fails, the validator still RUNS. Refusing to check
    the library because a lock could not be taken would be a worse failure
    than the contention it guards against.
    """
    try:
        import fcntl
    except ImportError:
        return "unsupported"
    try:
        fh = open(_LOCK_PATH, "a+")
    except OSError:
        return "unsupported"
    deadline = time.time() + max(0, wait_s)
    announced = False
    while True:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return fh
        except OSError:
            pass
        if time.time() >= deadline:
            fh.close()
            return None
        if not announced and not quiet:
            print("waiting: another validate-staged-library.py holds the lock "
                  "(%s). This walks the whole share, so they are serialised.\n"
                  "  --no-wait          fail fast (exit 75) instead of queuing\n"
                  "  --library <path>   a SECOND TRANSPORT to the same server is\n"
                  "                     a real way past a contended mount: the\n"
                  "                     gvfs path is uncontended when the CIFS\n"
                  "                     mount is in IO wait, and a run that got\n"
                  "                     no timeslice in 25 minutes on /mnt\n"
                  "                     completed there. Same files, same server."
                  % _LOCK_PATH, file=sys.stderr)
            announced = True
        time.sleep(2.0)


def check_icon_names_9x(lib, titles):
    """Windows 98's shell caches an icon by its FILE NAME, not its path.

    Measured on .243 (2026-09-29): 39 Flight-* titles each shipped their own
    ICON.ICO, at 39 different paths, and every one of their desktop icons drew
    F-14 Fleet Defender's art. Uniquely named icons on the same desktop
    (DESCENT9.ICO, hexen2.ico, Q2.ico) drew correctly. So two Windows 9x
    shortcuts whose icons share a file name but differ in content FAIL."""
    seen = {}                      # NAME.ICO -> {md5: [title, ...]}
    for t in titles:
        tdir = os.path.join(lib, t)
        lpath = os.path.join(tdir, "launch.txt")
        if not os.path.isfile(lpath):
            continue
        try:
            with open(os.path.join(tdir, "requires.json"), encoding="utf-8") as fh:
                req = json.load(fh)
            req = req if isinstance(req, dict) else {}
        except (OSError, ValueError):
            req = {}
        for line in read_text(lpath)[:LAUNCH_TXT_READ_LIMIT].splitlines():
            if not line.strip() or line.strip().startswith("#"):
                continue
            parts = line.rstrip("\r\n").split("\t")
            icon = parts[2].strip() if len(parts) >= 3 else ""
            if not icon.lower().endswith(".ico"):
                continue
            if shortcut_os_range(req, parts[0].strip())[1] != "win9x":
                continue
            ipath = os.path.join(tdir, icon.replace("\\", os.sep))
            try:
                with open(ipath, "rb") as fh:
                    digest = hashlib.md5(fh.read()).hexdigest()
            except OSError:
                continue                # check_title() reports a missing icon
            name = os.path.basename(icon.replace("\\", "/")).upper()
            seen.setdefault(name, {}).setdefault(digest, set()).add(t)
    out = []
    for name, by_md5 in sorted(seen.items()):
        if len(by_md5) < 2:
            continue
        owners = sorted(set().union(*by_md5.values()))
        for t in owners:
            out.append(Problem(t, "fail", "icon", (
                "its Windows 9x shortcut's icon is named %s, like %d other title(s)' "
                "different icons (%s) - Windows 98 caches icons by FILE NAME, so "
                "all of them show one picture. Give each title its own icon name"
                % (name, len(owners) - 1, ", ".join(o for o in owners if o != t)[:200]))))
    return out


def check_disc_label_collisions(lib, titles):
    """No disc-mount launcher's label test may accept ANOTHER title's disc.

    Launchers never unmount, so a disc another title mounted stays in its
    drive, and :finddisc takes the first drive whose label passes its test -
    then skips its own mount. A test that passes on another title's label
    starts the game against the wrong disc. Soldier of Fortune's VOLID 'SOF'
    is a substring of SoF II's label 'sofii_1', and the template's own
    :finddisc took SoF II's disc for SoF's on XP in the build VM (2026-12-04):
    so once SoF II had been played, every SoF launcher would skip its mount,
    and SoF looks for its own CD. check_title() judges each launcher against
    its own disc only; this judges it against every other disc in the
    library.

    Two images of ONE disc (the same volume descriptors - iso_disc_identity)
    are not another title's disc: a launcher that takes the copy staged in a
    sibling title has its own disc in the drive. Two discs of one title
    (CD1 and CD2) ARE different discs, and are judged like any other pair.

    The remedy depends on the test and on the labels, so the message does
    too, and it names a remedy only after checking that it would refuse that
    disc (collision_cure)."""
    launchers, discs = [], {}
    for t in titles:
        tdir = os.path.join(lib, t)
        for fn, bdir, text in _mount_launchers(tdir):
            got = _launcher_disc(tdir, bdir, text)
            if got is None:
                continue                 # check_title() reports why
            volid, rule, probe = got
            key = os.path.realpath(probe)
            if key not in discs:
                discs[key] = (t, iso_volume_label(probe), iso_disc_identity(probe))
            launchers.append((t, fn, volid, rule, key))
    out = []
    for t, fn, volid, rule, mine in launchers:
        # A launcher whose label test this cannot model (rule None) is passed
        # over here; check_title()'s WARN about it is its only report.
        _, own_label, own_identity = discs[mine]
        for key, (owner, label, identity) in sorted(discs.items()):
            if key == mine or not label_test_accepts(rule, volid, label):
                continue
            if identity is not None and identity == own_identity:
                continue                 # another copy of this launcher's own disc
            head = ("%s: its label test (VOLID=%r) also accepts %s's disc, labelled "
                    "%r. Launchers never unmount, so once that disc has been mounted "
                    "this launcher takes it for its own, skips its mount and starts "
                    "the game against the wrong disc. " % (fn, volid, owner, label))
            cure = collision_cure(rule, volid, own_label, label)
            out.append(Problem(t, "fail", "disc-mount", head + cure))
    return out


_REGENERATE = ("regenerate it from provisioning/discmount/mount-launcher-template.bat "
               "with scripts/fleet/make-mount-launcher.py (a hand-copied launcher "
               "needs a spec in provisioning/discmount/specs/ first)")


def collision_cure(rule, volid, own_label, other_label):
    """The remedy check_disc_label_collisions() names for a launcher - label
    test `rule`, `volid` - whose own disc shows `own_label` (None = could not
    be read) and whose test also accepts a disc showing `other_label`.

    A remedy is named only once it is checked to refuse that disc (where its
    own disc's label could not be read, the advice says it is unchecked),
    because advice that leaves the same FAIL in place sends the operator
    round again:

      1. a SUBSTRING launcher whose VOLID the whole-label test would refuse
         there: regenerate it - the VOLID is already right (SoF's 'SOF');
      2. a VOLID the whole-label test still takes there (that disc's label,
         or a space-separated tail of it): set VOLID to its own disc's WHOLE
         label - after regenerating, for a substring launcher - when that
         label is refused there;
      3. its own whole label passes there too - and then so does every
         space-separated tail of it - or its disc shows no label at all: no
         VOLID taken from its own label separates the two discs, only a
         MARKER test can, and regenerating does not help. It says so."""
    substring = rule == "substring"
    lead = ("It still runs the old SUBSTRING label test, which passes any label "
            "that CONTAINS its VOLID")
    if substring and not label_test_accepts("whole", volid, other_label):
        return lead + " - the cure is the whole-label test, not another VOLID: " + _REGENERATE
    if own_label == "":
        stuck = ("its own disc shows NO label (vol prints \"has no label.\"), so no "
                 "VOLID can identify it; that needs a launcher that tests the MARKER "
                 "alone")
    elif own_label is not None and label_test_accepts("whole", own_label, other_label):
        stuck = ("its own disc's whole label, %r, passes on that disc too - and so "
                 "does every space-separated tail of it - so no VOLID taken from its "
                 "own label can tell the two discs apart; that needs a launcher that "
                 "tests the MARKER as well as the label, not a VOLID edit" % own_label)
    else:
        if own_label is None:
            fix = ("set VOLID to its own disc's WHOLE label exactly as vol prints it "
                   "(its image's label could not be read here, so whether that label "
                   "also passes on that disc is unchecked)")
        else:
            fix = ("set VOLID to its own disc's WHOLE label (%r), which the whole-label "
                   "test refuses on that disc - that test passes any VOLID that is "
                   "that disc's label or a space-separated tail of it" % own_label)
        if substring:
            return (lead + ", and with this VOLID the whole-label test would still "
                    "take that disc: " + _REGENERATE + ", AND " + fix)
        return fix[0].upper() + fix[1:]
    if substring:
        return (lead + ", but regenerating it onto the whole-label test will not "
                "cure this: " + stuck)
    return stuck[0].upper() + stuck[1:]


# The agent reads only this many bytes of <library>\_priority.txt
# (agent/src/gamesync.c: ReadFile(ph, buf, 8191, ...)). Must match.
PRIORITY_READ_BYTES = 8191


def check_priority_file(lib, titles):
    """_priority.txt orders GAMESYNC's copies, and the agent reads only its
    first 8191 bytes. Found 2026-12-05: the notes above the list had grown past
    that, so every title line was cut off, no agent logged "_priority.txt
    ordered ...", and the order the file documents was applied on no box -
    silently. A title line past the read, or a listed title that is not in the
    library, FAILs; an unlisted title only warns (it still syncs, last)."""
    path = os.path.join(lib, "_priority.txt")
    if not os.path.isfile(path):
        return []
    data = open(path, "rb").read()
    out = []

    def names(blob):
        got = []
        for raw in blob.replace(b"\r", b"\n").split(b"\n"):
            line = raw.decode("latin-1").strip()
            if line and not line.startswith(("#", ";")):
                got.append(line)
        return got

    listed = names(data)
    # The read may end mid-line; a cut line is a different name, so compare
    # only lines that END inside the window.
    head = data[:PRIORITY_READ_BYTES]
    cut = head.rfind(b"\n")
    seen = names(head[:cut + 1] if cut >= 0 else b"")
    lost = [t for t in listed if t not in seen]
    if lost:
        out.append(Problem("_priority.txt", "fail", "priority-read", (
            "%d of %d title line(s) lie past byte %d, which the agent never "
            "reads, so they are not ordered: %s. Keep the title list at the "
            "top of the file and the notes below it."
            % (len(lost), len(listed), PRIORITY_READ_BYTES, ", ".join(lost[:8])))))
    unknown = [t for t in listed if t not in titles]
    if unknown:
        out.append(Problem("_priority.txt", "fail", "priority-name", (
            "listed but not a library title (case and spelling must match the "
            "directory): %s" % ", ".join(unknown))))
    unlisted = [t for t in titles if t not in listed]
    if unlisted:
        out.append(Problem("_priority.txt", "warn", "priority-unlisted", (
            "%d title(s) not listed - they sync after every listed one: %s"
            % (len(unlisted), ", ".join(unlisted[:12])))))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--library", default=LIB_DEFAULT)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--quiet", action="store_true",
                    help="print only titles with problems")
    ap.add_argument("--no-wait", action="store_true",
                    help="exit 75 rather than queue behind another run")
    ap.add_argument("--lock-wait", type=int, default=1800, metavar="SECONDS",
                    help="how long to wait for another run (default 1800)")
    args = ap.parse_args()

    # Serialise: see _acquire_lock. Held for the whole run.
    _lock = _acquire_lock(0 if args.no_wait else args.lock_wait, args.quiet)
    if _lock is None:
        print("another validate-staged-library.py is already running; "
              "not queuing (--no-wait)", file=sys.stderr)
        return 75          # EX_TEMPFAIL - distinct from 1 (problems found)

    lib = args.library
    if not os.path.isdir(lib):
        print("library not found: %s" % lib, file=sys.stderr)
        return 2

    titles = sorted(d for d in os.listdir(lib)
                    if os.path.isdir(os.path.join(lib, d))
                    and not d.startswith("_"))

    problems = []
    for t in titles:
        problems.extend(check_title(lib, t))
    problems.extend(check_icon_names_9x(lib, titles))
    problems.extend(check_disc_label_collisions(lib, titles))
    problems.extend(check_priority_file(lib, titles))

    fails = [p for p in problems if p.severity == "fail"]
    warns = [p for p in problems if p.severity == "warn"]

    if args.json:
        print(json.dumps({
            "library": lib,
            "titles": len(titles),
            "deployable": not fails,
            "problems": [p.as_dict() for p in problems],
        }, indent=2))
        return 1 if fails else 0

    bad = {p.title for p in problems}
    print("Staged library: %s" % lib)
    print("%d titles checked\n" % len(titles))

    for t in titles + ["_priority.txt"]:
        mine = [p for p in problems if p.title == t]
        if not mine:
            if not args.quiet:
                print("  [ ok ] %s" % t)
            continue
        print("  [%s] %s" % ("FAIL" if any(p.severity == "fail" for p in mine)
                             else "warn", t))
        for p in mine:
            print("         %s: %s" % (p.check, p.detail))

    print()
    if fails:
        print("NOT DEPLOYABLE — %d problem(s) across %d title(s) would break a "
              "fresh box." % (len(fails), len({p.title for p in fails})))
    else:
        print("DEPLOYABLE — every title satisfies the staged-game contract.")
    if warns:
        print("%d warning(s); these do not block a deploy." % len(warns))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
