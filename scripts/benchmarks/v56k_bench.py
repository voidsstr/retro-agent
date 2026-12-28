#!/usr/bin/env python3
"""
v56k_bench.py - Voodoo 5 6000 benchmark campaign runner.

Built for the specpicks.com article comparing the AmigaMerlin driver stack
against our own builds on a real Voodoo 5 6000 AGP (4 x VSA-100, 128 MB).

Why this exists alongside benchmark_runner.py
---------------------------------------------
benchmark_runner.py models a run as (title x resolution x colordepth x fsaa)
but it NEVER APPLIES the fsaa value - it only logs "apply via the card's
driver profile if configured" and then writes the requested level into the CSV
as though it had taken effect.  On a card whose whole selling point is RGSS
anti-aliasing that produces an article's worth of confidently mislabeled rows:
"4x" numbers that were rendered with no AA at all.  This runner applies the
setting, reads it back, and refuses to record a row it could not verify.

The configuration axis
----------------------
On the VSA-100 stack the chip count and the AA level are not two knobs, they
are one: SSTH3_SLI_AA_CONFIGURATION.  The enumeration is not guessed - it is
read out of the driver's own 3dfx Tools descriptors on the card
(Settings\\Glide\\{Single,Dual,Quad}ChipAASLI, each of which carries a "List"
of human labels and a "Tweak Map" of the values they write):

    cfg  chips  samples   tools label
      0    1      1       "Single Chip Only"
      1    1      2       SingleChipAASLI "2-Sample Anti-Aliasing"
      2    2      1       DualChipAASLI  "Fastest Performance"
      3    2      2       DualChipAASLI  "2 Sample Anti-Aliasing"
      4    2      4       DualChipAASLI  "4 Sample Anti-Aliasing"
      5    4      1       QuadChipAASLI  "Fastest Performance"
      6    4      2       QuadChipAASLI  "2 Sample Anti-Aliasing"
      7    4      4       QuadChipAASLI  "4 Sample Anti-Aliasing"
      8    4      8       QuadChipAASLI  "8 Sample Anti-Aliasing"

cfg 8 is the reason this card exists: 8-sample RGSS needs four chips, so no
other 3dfx card - and nothing else of the era - can produce that row.

Applying it, and why both routes
--------------------------------
Glide takes these from the environment; 3dfx Tools persists them in the
display class's Settings\\Glide key.  This runner writes BOTH: the registry
value (so the state is what 3dfx Tools would have set, and is inspectable
after the fact) and an environment variable in the generated launcher (so the
value the game process actually sees is not a guess).  The registry write is
read back, because REGWRITE answers OK for a write that silently created a
subkey instead of setting a value.

Results are appended to the CSV after every single run, so an interrupted
campaign keeps everything it had measured, and re-running skips rows already
present (--resume, the default).
"""

import argparse
import asyncio
import csv
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from client.retro_protocol import RetroConnection, RetroProtocolError  # noqa: E402
# How a game wrote its config. Appended, not inserted: gameindex's own modules
# (db, status, ...) must never shadow anything the bench imports.
sys.path.append(str(Path(__file__).resolve().parents[1] / "gameindex"))
import cfgtext  # noqa: E402

SECRET = "retro-agent-secret"
PORT = 9898

# The display class key on this box; resolved at runtime but this is the shape.
GLIDE_KEY_TMPL = (r"SYSTEM\CurrentControlSet\Control\Class"
                  r"\{{4D36E968-E325-11CE-BFC1-08002BE10318}}\{inst}\Settings\Glide")

AA_CONFIGS = {
    0: {"chips": 1, "samples": 1, "label": "1chip-noaa"},
    1: {"chips": 1, "samples": 2, "label": "1chip-2xaa"},
    2: {"chips": 2, "samples": 1, "label": "2chip-noaa"},
    3: {"chips": 2, "samples": 2, "label": "2chip-2xaa"},
    4: {"chips": 2, "samples": 4, "label": "2chip-4xaa"},
    5: {"chips": 4, "samples": 1, "label": "4chip-noaa"},
    6: {"chips": 4, "samples": 2, "label": "4chip-2xaa"},
    7: {"chips": 4, "samples": 4, "label": "4chip-4xaa"},
    8: {"chips": 4, "samples": 8, "label": "4chip-8xaa"},
}

# WHAT ACTUALLY WEDGES THIS DRIVER: the NUMBER of topology changes since
# boot, not any particular configuration.
#
# This corrects an earlier reading of the same data. cfg 2 and cfg 8 were
# recorded as "box-killers" because each hung the display driver and took the
# agent with it. Then the card moved to .124 and cfg 5 - the DEFAULT, and a
# configuration that had already produced 150 fps on .191 - hung in exactly the
# same way. Lining up every hang by position in its boot session:
#
#   .191  cfg 0 ok -> cfg 5 ok                 2 changes, fine
#   .191  cfg 0 ok -> cfg 1 ok -> cfg 2 HUNG   3rd change
#   .191  cfg 5 ok -> cfg 8 HUNG               2nd change
#   .124  cfg 0 ok -> cfg 1 ok -> cfg 5 HUNG   3rd change
#   .124  (after reboot) cfg 5 ok              1st, fine
#
# cfg 5 hung as a 3rd change and worked as a 1st and as a 2nd. So no config is
# inherently bad; writing SSTH3_SLI_AA_CONFIGURATION repeatedly within one boot
# is what breaks it, on the second or third write. Everything measured after a
# hang is measured against broken hardware - which is how SIX false "wedges the
# driver" verdicts were produced on .124 in one screening run.
#
# The consequence for method: ONE AA CONFIG PER BOOT. A multi-config sweep in a
# single session cannot produce trustworthy numbers no matter how it is
# ordered. board_alive() exists so a wedge is detected and the campaign stops
# instead of blaming the next config for it.
#
# These two stay excluded by default only because a hang costs a trip to the
# machine, not because they are known-bad: on the evidence they are no worse
# than cfg 5.
HAZARD_CONFIGS = {
    2: "hung as a 3rd topology change on .191; NOT shown to be bad in itself "
       "- measure it in its own boot",
    8: "hung as a 2nd topology change on .191; NOT shown to be bad in itself "
       "- 8-sample AA is the card's headline feature and deserves its own boot",
}

# Never measured at all, in any boot. Kept separate from HAZARD_CONFIGS
# because "we looked and it failed" and "we never looked" must not render the
# same.
SUSPECT_CONFIGS = {
    3: "UNTESTED in a clean boot",
    4: "UNTESTED in a clean boot",
}

# Every row records WHAT WAS RUNNING, not just how fast it ran. A benchmark
# whose software versions are not in the row cannot be compared against a later
# one, and "which build was that?" is unanswerable a week later - so the game
# binary, the driver files and the OS/agent are captured per run, by md5 and
# size as well as by version string. (A version RESOURCE can be absent or
# stale; an md5 cannot.) migrate_header() rewrites an older CSV so these can be
# added mid-campaign without shifting every field.
CSV_COLS = ["stamp", "title", "engine", "api", "res", "width", "height",
            "colordepth",
            "aa_cfg", "chips", "samples", "aa_label", "avg_fps", "frames",
            "seconds", "gl_renderer", "gl_vendor", "mode_line", "pixelformat",
            "aa_verified",
            "game_exe", "game_size", "game_md5",
            "driver_pkg", "driver_ver", "glide3x_md5", "icd_md5",
            "os_build", "agent_ver", "gpu", "cpu_mhz",
            "mem_avail_mb", "mem_load_pct",
            # id Tech 3 rows: the texture filtering and compression the engine
            # REPORTED (its last gfxinfo), which every row is pinned to
            "texture_mode", "texture_compression",
            "status", "notes"]

# The INSTALLED driver package on this box - what the display class registered
# and what a stock title loads. It is the box's provenance, captured once per
# campaign.
#
# ⚠️ It is NOT automatically what the title under test loads. A game-local
# `retrogl.dll` or `glide3x.dll` shadows system32 for the process that has it
# (an ICD's imports resolve from the application directory first), and RtCW
# reaches our ICD through system32\retroicd.dll, never 3dfxOGL.dll. So a row's
# `icd_md5` / `glide3x_md5` come from `title_driver_paths()` below, and these
# entries stay in versions.json as the package the box is running.
VERSION_FILES = {
    "glide3x":  r"C:\WINDOWS\system32\glide3x.dll",
    "glide2x":  r"C:\WINDOWS\system32\glide2x.dll",
    "icd":      r"C:\WINDOWS\system32\3dfxOGL.dll",
    "display":  r"C:\WINDOWS\system32\3dfxvs.dll",
    "miniport": r"C:\WINDOWS\system32\drivers\3dfxvsm.sys",
    # vcr-kmd, our kernel driver pair (voodoo-cleanroom/vcr-kmd). Both pairs can
    # be installed at once and only one is bound: `display_class` (InfPath,
    # ProviderName) says which, these say which build of it.
    "vcr_display":  r"C:\WINDOWS\system32\vcrdd.dll",
    "vcr_miniport": r"C:\WINDOWS\system32\drivers\vcrmp.sys",
}


def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


# --------------------------------------------------------------------------- #
# agent plumbing
# --------------------------------------------------------------------------- #

class Box:
    """One agent connection, reopened per command batch.

    The agent is single-threaded and CLAUDE.md is explicit that a connection
    should be held briefly and closed gracefully, so this opens a connection
    per call rather than keeping one alive across a multi-minute game run.
    """

    def __init__(self, ip):
        self.ip = ip

    async def cmd(self, command, timeout=60.0):
        c = RetroConnection(self.ip, PORT)
        await c.connect(SECRET, timeout=20.0)
        try:
            st, d = await c.send_command(command, timeout=timeout)
            return st, d.decode("ascii", errors="replace")
        finally:
            await c.close()

    async def text(self, command, timeout=60.0):
        st, out = await self.cmd(command, timeout)
        if st != 0:
            raise RetroProtocolError(out.strip())
        return out

    async def exec_(self, cmdline, timeout=90.0):
        st, out = await self.cmd(f"EXEC {cmdline}", timeout)
        return out

    async def upload(self, remote, data):
        if isinstance(data, str):
            data = data.encode("ascii", errors="replace")
        c = RetroConnection(self.ip, PORT)
        await c.connect(SECRET, timeout=20.0)
        try:
            st, d = await c.send_command(f"UPLOAD {remote}", binary_payload=data)
            if st != 0:
                raise RetroProtocolError(d.decode("ascii", errors="replace"))
        finally:
            await c.close()

    async def download(self, remote):
        """Return file bytes, or None when it does not exist.

        DOWNLOAD, never `EXEC type` - reading a file through EXEC has taken a
        Win9x box down twice in this project, and it buffers the whole file
        through the command path even on XP.
        """
        c = RetroConnection(self.ip, PORT)
        await c.connect(SECRET, timeout=20.0)
        try:
            return await c.command_binary(f"DOWNLOAD {remote}", timeout=120.0)
        except RetroProtocolError:
            return None
        finally:
            await c.close()


# --------------------------------------------------------------------------- #
# the card's AA / SLI configuration
# --------------------------------------------------------------------------- #

async def find_display_instance(box):
    """Return the display-class instance subkey driving the desktop.

    HWPROFILE follows EnumDisplayDevices(ATTACHED_TO_DESKTOP) and then that
    adapter's own DeviceKey, which is the only reliable route: VIDEODIAG's
    adapters[0] can be a stale registry key for a card that is no longer
    fitted, and this fleet swaps cards constantly.
    """
    out = await box.text("HWPROFILE")
    prof = json.loads(out)
    for c in prof.get("video_cards", []):
        if c.get("attached_to_desktop"):
            return c.get("instance", "0000"), prof
    return "0000", prof


async def file_identity(box, path):
    """size + md5 of one file on the box.

    md5 rather than a version resource because a driver DLL here may carry no
    version at all, or carry the version of the package it was copied FROM -
    AmigaMerlin ships rebranded 3dfx binaries. A hash is what actually
    distinguishes two builds.
    """
    out = await box.exec_(f'cmd /c if exist "{path}" '
                          f'(for %I in ("{path}") do @echo %~zI) else (echo -)')
    size = out.strip().splitlines()[-1].strip() if out.strip() else "-"
    md5 = "-"
    try:
        data = await box.download(path)
        if data:
            import hashlib
            md5 = hashlib.md5(data).hexdigest()
            size = str(len(data))
    except Exception:
        pass
    return {"path": path, "size": size, "md5": md5}


async def graceful_kill(box, image, wait_s=10):
    """Close a game with WM_CLOSE first and force it only if it is still there.

    A Glide process killed with TerminateProcess never runs glide3x's
    DLL_PROCESS_DETACH, so it never sends HWCEXT_UNMAP_MEMORY; the display
    driver keys that state on the PID alone and hands the dead process's
    register mappings to the next process that reuses the PID - the "dead board
    mapping" c0000005 in grGlideInit seen on CS 1.6, Quake II and Quake III
    (retro-3dfx FINDINGS 2026-09-24; audit of the vintage HWCEXT.C). A hard
    kill mid-frame also preceded the 2026-09-24 total wedge of .124.
    Returns True when the image is gone."""
    await box.exec_(f'cmd /c taskkill /im "{image}" 2>nul', timeout=30)
    deadline = time.time() + wait_s
    while time.time() < deadline:
        out = await box.exec_(f'cmd /c tasklist /fi "imagename eq {image}" /nh', timeout=30)
        if image.lower() not in out.lower():
            return True
        await asyncio.sleep(2)
    await box.exec_(f'cmd /c taskkill /f /im "{image}" 2>nul', timeout=30)
    return False


# Files a game's DLLs write only as it CLOSES: RETROGL_PROF's histogram (fxprof.c, from the
# ICD's atexit handler) and FX_GLIDE_STATS's session line (gstats.c: grSstWinClose, or
# DLL_PROCESS_DETACH for a session still open). graceful_kill gives a game 10 s after WM_CLOSE
# and then FORCE-kills it, and a force-kill writes neither. Revision 4's light-split round on
# .124 (2026-12-19) lost both DOOM 3 profiles, most likely that way: revision 3's identical
# cells had written theirs, the screenshot run of the same build exited cleanly through
# grGlideShutdown, and nothing recorded whether the close was forced - which is the other half
# of this change (run_one notes a forced close on the row). A cell that asks for such a file
# waits longer.
EXIT_FILE_ENV = ("RETROGL_PROF", "FX_GLIDE_STATS")
EXIT_FILE_WAIT_S = 60


def close_wait_s(env, title=None):
    """Seconds run_one (and the campaign loop, after a cell that raised) lets a game exit after
    WM_CLOSE before forcing it: the longest of EXIT_FILE_WAIT_S when the cell sets a variable in
    EXIT_FILE_ENV (an empty value unsets it), the title's own `close_allowance_s` (DOOM 3: 60 s,
    measured - see Doom3), and 10."""
    wait = EXIT_FILE_WAIT_S if any((env or {}).get(k) for k in EXIT_FILE_ENV) else 10
    return max(wait, int(getattr(title, "close_allowance_s", 0) or 0))


# A GAMESYNC on the box during a cell (2026-12-19, .124: retro-autodeploy started one at 20:45,
# inside a DOOM 3 round, and two cells ran during it with nothing on their rows). GAMESYNC STATUS
# is read before the launch and after the close; elapsed_s counts from the START of the last run
# and keeps counting after it ends, so a run that began during the cell is one whose elapsed_s
# is shorter than the cell, even if it also finished inside it.
GS_BUSY = ("sizing", "copying")


async def gamesync_snapshot(box):
    """GAMESYNC STATUS as a dict, or {"unreadable": why}. Never raises."""
    try:
        st, out = await box.cmd("GAMESYNC STATUS", timeout=25)
    except Exception as e:      # noqa: BLE001
        return {"unreadable": f"{type(e).__name__}: {e}"[:120]}
    if st != 0:
        return {"unreadable": out.strip()[:120]}
    try:
        d = json.loads(out)
    except ValueError:
        return {"unreadable": f"unparsable: {out[:60]!r}"}
    return d if isinstance(d, dict) else {"unreadable": "not a JSON object"}


def gamesync_overlap(before, after, cell_s, slack=5):
    """What GAMESYNC did on the box while a cell ran, as a row note ("" = nothing)."""
    b, a = before or {}, after or {}
    bad = b.get("unreadable") or a.get("unreadable")
    if bad:
        return f"GAMESYNC STATUS could not be read around the cell ({bad}) - a sync during it is not ruled out"
    out = []
    if b.get("state") in GS_BUSY:
        out.append(f"a GAMESYNC was {b['state']} as the cell started ({b.get('current_title') or '?'})")
    if a.get("state") in GS_BUSY:
        out.append(f"a GAMESYNC was {a['state']} as the cell ended ({a.get('current_title') or '?'})")
    be, ae = b.get("elapsed_s"), a.get("elapsed_s")
    if not out and isinstance(ae, int) and isinstance(be, int) and 0 < ae <= cell_s + slack \
            and (be == 0 or ae + slack < be + cell_s):
        out.append(f"a GAMESYNC ran during the cell (now {a.get('state')}, "
                   f"{a.get('files_written')} file(s) written)")
    return "; ".join(out)


def add_note(row, text):
    """Append `text` to the row's notes ("; " between notes); nothing when text is empty."""
    if text:
        row["notes"] = ((row.get("notes", "") + "; ") if row.get("notes") else "") + text


async def collect_versions(box, glide_key):
    """Everything that decides what a benchmark number MEANS on this box.

    Captured once per campaign and written beside the CSV as versions.json, and
    the identifying fields are also stamped onto every row - a sidecar can be
    separated from its data, a row cannot.
    """
    v = {"probed": datetime.now(timezone.utc).isoformat(), "files": {}}
    for name, path in VERSION_FILES.items():
        v["files"][name] = await file_identity(box, path)
    try:
        prof = json.loads(await box.text("HWPROFILE"))
        v["agent_ver"] = prof.get("agent_version")
        v["os"] = prof.get("os") or prof.get("os_version")
        # A CSV cell holding a dict repr is not a version anyone can read or
        # sort on, so flatten it for the row while versions.json keeps the full
        # structure.
        o = v["os"]
        v["os_str"] = (" ".join(str(o.get(k, "")) for k in
                                ("product", "version", "service_pack")).strip()
                       if isinstance(o, dict) else str(o or ""))
        v["hostname"] = prof.get("hostname")
        # The CPU clock decides every CPU-bound cell. .124 came back from a
        # power cycle at 1503 MHz (BIOS reset to a 100 MHz FSB) instead of
        # 2004, and nothing in a row said so: Quake II 640x480 read 175 fps
        # against 215 the day before, on the same card and config.
        cpu = prof.get("cpu") or {}
        v["cpu_mhz"] = cpu.get("mhz")
        v["cpu"] = cpu.get("brand")
        for c in prof.get("video_cards", []):
            if c.get("attached_to_desktop"):
                v["gpu"] = {"name": c.get("name"), "driver_version":
                            c.get("driver_version"), "vram_mb": c.get("vram_mb"),
                            "pci": f"{c.get('pci_ven')}:{c.get('pci_dev')}"}
    except Exception as e:
        v["hwprofile_error"] = f"{type(e).__name__}: {e}"
    # The driver PACKAGE as the display class records it - this is what a reader
    # means by "which driver", and it is not derivable from any single file.
    try:
        cls = glide_key.rsplit("\\Settings\\Glide", 1)[0]
        out = await box.text(f"REGREAD HKLM {cls}")
        for val in json.loads(out).get("values", []):
            if val["name"] in ("DriverVersion", "DriverDesc", "ProviderName",
                               "InfPath", "DriverDate"):
                v.setdefault("display_class", {})[val["name"]] = val["data"]
    except Exception:
        pass
    v["glide_settings"] = await collect_glide_settings(box)
    return v


# Where Glide takes its settings from, outside every DLL: hwcGetenv (our h5 Glide's
# minihwc.c) answers the process environment first, then HKCU\<getRegPath()>, then
# HKLM\<getRegPath()> - and on XP getRegPath() is
# SYSTEM\CurrentControlSet\Services\3dfxvs\Device0\glide whenever the 3dfxvs\Device0
# key exists (its banshee\Device0 fallback is not read here). The 3dfx Control Panel
# writes the HKLM key. On 2026-12-15 its FX_GLIDE_LOD_DITHER=1 ("MIP Map Dithering",
# set by 12-05) turned out to cost Quake III 11% at 1024x768x32 (97.5 -> 108.2), and
# ten days of rows and a two-reboot kernel bisect had missed it, because no row
# recorded that key.
GLIDE_REG_PATH = r"SYSTEM\CurrentControlSet\Services\3dfxvs\Device0\glide"
GLIDE_SETTING_KEYS = (
    ("HKLM", GLIDE_REG_PATH),
    # recorded only: no Glide of ours reads it (hwcGetenv's per-user half is the
    # HKCU key at GLIDE_REG_PATH, below) - so it is in no precedence and no warning
    ("HKCU", r"Software\3Dfx Interactive\Voodoo5\glide"),
    ("HKCU", r"Environment"),
    ("HKLM", r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
    # panel 2.4.2 (review of 2.4.1): hwcGetenv's HKCU half, which wins over the HKLM
    # key. Until then the row recorded the Voodoo5 key above instead, so a value here
    # - FX_GLIDE_AA_FILTER=qx_sharp, read by Glide before the panel's HKLM one - was
    # neither recorded nor said "NOT APPLIED" (glide_key_values_blanked).
    ("HKCU", GLIDE_REG_PATH),
)
# The keys Glide reads, lowest precedence first (glide_settings_from's `effective`):
# the HKLM key, the HKCU key, then the environment a process gets - the machine's,
# then the user's, which wins over the machine's. Named, not indexed: an entry added
# to GLIDE_SETTING_KEYS must not silently move another into a precedence slot.
GLIDE_PRECEDENCE = (
    ("HKLM", GLIDE_REG_PATH),
    ("HKCU", GLIDE_REG_PATH),
    ("HKLM", r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
    ("HKCU", r"Environment"),
)
GLIDE_SETTING_PREFIXES = ("FX_", "SSTH3_", "SSTV2_", "SST_", "MESA_", "RETROGL_", "GLIDE")


def glide_settings_from(reads):
    """{"HKLM\\...": {name: data}} -> only the Glide/ICD-relevant values, and the
    effective value of each setting by Glide's precedence (machine/user
    environment > HKCU key > HKLM key, GLIDE_PRECEDENCE). `reads` maps the KEY
    STRINGS of GLIDE_SETTING_KEYS to REGREAD's parsed values (or None when
    unreadable)."""
    out = {"sources": {}, "effective": {}}
    for root, path in GLIDE_SETTING_KEYS:
        k = f"{root}\\{path}"
        vals = reads.get(k)
        if vals is None:
            out["sources"][k] = None
            continue
        keep = {n: d for n, d in vals.items() if n.upper().startswith(GLIDE_SETTING_PREFIXES)}
        out["sources"][k] = keep
    for k in (f"{r}\\{p}" for r, p in GLIDE_PRECEDENCE):
        for n, d in (out["sources"].get(k) or {}).items():
            out["effective"][n] = d
    return out


async def collect_glide_settings(box):
    reads = {}
    for root, path in GLIDE_SETTING_KEYS:
        try:
            q = f'REGREAD {root} "{path}"' if " " in path else f"REGREAD {root} {path}"
            j = json.loads(await box.text(q))
            reads[f"{root}\\{path}"] = {x["name"]: x.get("data") for x in j.get("values", [])
                                         if x.get("type") != "REG_BINARY"}
        except Exception:
            reads[f"{root}\\{path}"] = None
    return glide_settings_from(reads)


async def title_identity(box, title):
    """The GAME binary actually launched - the user's explicit requirement that
    the version of the game under test is tracked, not just the driver."""
    exe = getattr(title, "proc", None)
    root = getattr(title, "root", None)
    if not exe or not root:
        return {}
    for cand in (rf"{root}\{exe}", rf"{root}\System\{exe}"):
        ident = await file_identity(box, cand)
        if ident["md5"] != "-":
            ident["engine"] = getattr(title, "engine", "")
            return ident
    return {"path": exe, "size": "-", "md5": "-",
            "engine": getattr(title, "engine", "")}


def title_driver_paths(title):
    """The ICD and the Glide THIS TITLE loads - which is not always system32's.

    Found 2026-09-25 by reading back an all-ours sidecar: every row of the
    0.1.75 matrix carried `icd` md5 8912a138 - AmigaMerlin's `3dfxOGL.dll` -
    while `GL_RENDERER` on the same rows said `[voodoo-cleanroom 0.1.75]`. The
    numbers were right and the renderer readback saved them, but the provenance
    column named a driver that had not drawn a single frame, and a reader
    coming to the CSV later has no reason to distrust it.

    The lanes and what each actually loads:

      stock            the REGISTERED ICD     + system32\\glide3x.dll
                       (collect_effective_drivers reads OpenGLDrivers on the box;
                       3dfxOGL.dll below is only the offline default)
      retrogl (Q2/Q3)  <game>\\retrogl.dll     + system32\\glide3x.dll
      allours (Q2/Q3)  <game>\\retrogl.dll     + <game>\\glide3x.dll
      rtcw:retrogl     system32\\retroicd.dll  + system32\\glide3x.dll
      rtcw:allours     system32\\retroicd.dll  + <game>\\glide3x.dll
      rtcw:openglv5ours <game>\\gl\\openglv5.dll + <game>\\glide3x.dll (Wicked3D over ours)
      <ue1>:glide      GlideDrv: system32\\glide2x.dll (g2on3 on .124) + system32\\glide3x.dll
      <ue1>:glide+ours GlideDrv: g2on3 + <game>\\System\\glide3x.dll - ONLY because the cell
                       points FX_G2ON3_GLIDE3 at it (Unreal1.g2on3_plan); g2on3 never looks
                       in the game's folder. Each cell reads g2on3's log back for the file
                       it really loaded (Unreal1.glide_load_check).

    A title whose engine loads its driver BY NAME (`gl_load_name`: id Tech 2/3's
    gl_driver / r_glDriver) does not go through opengl32 and the registration at
    all: LoadLibrary(name) searches the game's folder, then system32. RtCW's
    Wicked3D lane loads <game>\\gl\\openglv5.dll; Quake II and Quake III's stock
    lanes load system32\\3dfxOGL.dll by name. Found 2026-12-19: every Wicked3D
    row of that night carried our registered retroicd.dll's md5 (b28e5e02) while
    its own GL_RENDERER said "3Dfx Interactive Voodoo5(tm)", so the dataset would
    have grouped Wicked3D with our ICD. (RtCW's other lanes do reach opengl32:
    WolfMP.exe 1.4 ignores r_glDriver on a 3dfx card - RTCW.gl_load_name.) Offline this answers the system32 copy
    for a bare name and the game-relative copy for a name with a folder in it;
    collect_effective_drivers resolves it on the box (by_name_icd).

    Both overrides are declared on the title (`icd_path`, `local_glide`) rather
    than recorded when the file is staged, so this answer is available before a
    frame is drawn and to the retroactive prober, which stages nothing.
    """
    icd = getattr(title, "icd_path", None)
    root = getattr(title, "root", None)
    name = getattr(title, "gl_load_name", None)
    if not icd and name and not loads_through_opengl32(name):
        cands = by_name_candidates(root, name)
        icd = cands[0] if ("/" in name or "\\" in name) else cands[-1]
    icd = icd or VERSION_FILES["icd"]
    # The staged copy sits beside the EXE, which is not always the title's root:
    # Serious Sam's is Bin\SeriousSam.exe. Until 2026-12-20 every TSE +ours row
    # named <root>\glide3x.dll (md5 "-") while the game loaded Bin\glide3x.dll -
    # its profile's module list showed the Bin copy at the candidate's image base.
    gdir = getattr(title, "local_glide_dir", None) or root
    glide = (rf"{gdir}\glide3x.dll"
             if gdir and getattr(title, "local_glide", False)
             else VERSION_FILES["glide3x"])
    return icd, glide


SYSTEM32 = r"C:\WINDOWS\system32"


def loads_through_opengl32(name):
    """True when an engine's driver name IS opengl32 - then the registered ICD draws."""
    base = str(name).replace("/", "\\").rsplit("\\", 1)[-1].lower()
    return base in ("opengl32", "opengl32.dll")


def by_name_candidates(root, name):
    """Where LoadLibrary(name) looks, in order, for the engines here: the game's
    folder (the exe's, which the launch .bat also makes current) and then system32.
    No extension -> LoadLibrary appends .dll. A relative name with a folder in it
    (gl/openglv5.dll) is appended to each directory in the same order."""
    rel = str(name).replace("/", "\\")
    if "." not in rel.rsplit("\\", 1)[-1]:
        rel += ".dll"
    return [rf"{d}\{rel}" for d in (root, SYSTEM32) if d]


async def by_name_icd(box, title, name):
    """(path, how) of the file LoadLibrary(name) loads on THIS box: the first of
    by_name_candidates that exists. None exists: the first candidate, said so."""
    cands = by_name_candidates(getattr(title, "root", None), name)
    for c in cands:
        out = await box.exec_(f'cmd /c if exist "{c}" (echo yes) else (echo no)')
        if (out.strip().splitlines() or [""])[-1].strip() == "yes":
            return c, f"loaded by name: {name} -> {c} (the first of {len(cands)} places LoadLibrary looks)"
    return cands[0], f"UNKNOWN - {name} is in none of {', '.join(cands)}; {cands[0]} is not a reading"


OPENGL_DRIVERS_KEY = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\OpenGLDrivers"


async def registered_icd(box):
    """(path, how) of the ICD opengl32.dll loads for a title with no ICD of its
    own: HKLM\\...\\OpenGLDrivers\\<key>\\DLL, in system32.

    Found 2026-10-02 on .124: the stock lane was stamped with AmigaMerlin's
    3dfxOGL.dll while OpenGLDrivers\\3dfx\\DLL named our retroicd.dll, so an
    OpenGL row named a driver that drew nothing - the same lie the 0.1.75
    all-ours rows told (title_driver_paths). Not exactly one registered ICD,
    or no DLL value: (None, why) - the caller says so, it never guesses."""
    try:
        top = json.loads(await box.text(f"REGREAD HKLM {OPENGL_DRIVERS_KEY}"))
        keys = top.get("subkeys") or []
        if len(keys) != 1:
            return None, f"{len(keys)} OpenGLDrivers keys, not one"
        sub = json.loads(await box.text(f"REGREAD HKLM {OPENGL_DRIVERS_KEY}\\{keys[0]}"))
    except Exception as e:                      # unreadable is an answer, not a crash
        return None, f"OpenGLDrivers unreadable ({e})"
    dll = next((str(v.get("data") or "") for v in sub.get("values", [])
                if str(v.get("name", "")).upper() == "DLL"), "")
    if not dll:
        return None, f"OpenGLDrivers\\{keys[0]} has no DLL value"
    path = dll if "\\" in dll else "C:\\WINDOWS\\system32\\" + dll
    return path, f"registered: OpenGLDrivers\\{keys[0]}\\DLL = {dll}"


async def collect_effective_drivers(box, title):
    """size + md5 of the ICD and Glide `title` loads, for versions.json + rows.

    Captured AFTER the title's identity probe has staged them: a game-local DLL
    that has not been uploaded yet hashes as "-", which would be a different
    lie from the one this replaces. A title with no ICD of its own loads the
    REGISTERED one, read from the box (registered_icd); `icd_source` says which
    answer the row carries.
    """
    icd, glide = title_driver_paths(title)
    name = getattr(title, "gl_load_name", None)
    if getattr(title, "icd_path", None):
        how = "the title's own ICD"
    elif name and not loads_through_opengl32(name):
        icd, how = await by_name_icd(box, title, name)
    else:
        reg, why = await registered_icd(box)
        if reg:
            icd, how = reg, why
        else:
            how = f"UNKNOWN - {why}; {icd} is the offline default, not a reading"
    out = {"lane": getattr(title, "api", ""),
           "icd": await file_identity(box, icd),
           "icd_source": how,
           "glide3x": await file_identity(box, glide)}
    # A title that knows HOW its Glide 3 is chosen says so (the UE1 GlideDrv lanes: g2on3,
    # Unreal1.glide3x_source) - the claim line and versions.json carry it. No other lane has one.
    src = getattr(title, "glide3x_source", None)
    if src:
        out["glide3x_source"] = src
    return out


async def apply_aa_config(box, glide_key, cfg):
    """Write SSTH3_SLI_AA_CONFIGURATION and prove THE WRITE LANDED.

    Returns (ok, readback).  Never trust the OK from REGWRITE: given a path
    with the value name folded in it creates a subkey and still answers OK.

    ⚠️ THIS IS NOT EVIDENCE THE CARD IS ANTI-ALIASING, and for a while this
    function's result was recorded in a column called `aa_verified`, which read
    as though it were. Measured 2026-09-15 on .124: the value writes, reads
    back, survives a reboot, and changes NOTHING - Quake III's own screenshot
    of a fixed demo frame at 4 chips/no AA and 4 chips/4x AA is byte-identical
    (same md5, zero pixel difference), and 2x AA on one chip costs 0.99x at a
    fill-bound 1024x768 where it must cost roughly half. Adding
    FX_GLIDE_AA_SAMPLE=4 produced the same md5 a third time.

    The only honest post-condition for "AA is applied" is that THE RENDERING
    CHANGED: a fps delta against the matching no-AA cell, or a pixel
    difference between the two screenshots. So the column now records
    `reg-readback-only`, which is what this actually checked all along.
    """
    await box.text(f"REGWRITE HKLM {glide_key} SSTH3_SLI_AA_CONFIGURATION REG_SZ {cfg}")
    out = await box.text(f"REGREAD HKLM {glide_key}")
    got = None
    for v in json.loads(out).get("values", []):
        if v["name"].upper() == "SSTH3_SLI_AA_CONFIGURATION":
            got = str(v["data"]).strip()
    return (got == str(cfg)), got


# --------------------------------------------------------------------------- #
# titles
# --------------------------------------------------------------------------- #

# Both id shapes: Quake III / Quake II write "1260 frames, 8.2 seconds: 154.2
# fps"; GLQuake writes "1260 frames 8.2 seconds 154.2 fps" with no punctuation.
def renderer_up(raw):
    """Did the renderer finish coming up in this log?

    The marker is deliberately the renderer IDENTITY rather than "the window
    opened": every engine here prints its GL_RENDERER / bound render device
    only once the driver has answered, which is the line after which a silence
    means "rendering" instead of "stuck".
    """
    return bool(re.search(r"GL_RENDERER:|Bound to |GR_RENDERER:", raw or ""))


FPS_RE = re.compile(
    r"(\d+)\s+frames[,\s]+([\d.]+)\s+seconds[:,\s]+([\d.]+)\s*fps", re.I)


# --------------------------------------------------------------------------- #
# id Tech 3 (Quake III, RtCW): the texture settings every row is pinned to,
# and the game's own config files put back byte for byte after every run
# --------------------------------------------------------------------------- #
# TEXTURE COMPRESSION, r_ext_compressed_textures 0 on every row. Since
# 2026-12-15 the box's own default is COMPRESSED (v56k_tune.py, the user's
# decision: our ICD stores an S3TC request as FXT1, Quake III +6%).
#   * Quake III: quake3.exe's own default ("0", ARCHIVE|LATCH) - what a
#     review at default settings ran - and every committed Quake III bench row
#     on .124 except the compression A/B's compressed arms and the one row the
#     misspelled pin let through (matrix_noaa/aborted_compressed, 114.5).
#   * RtCW: NOT id's default - WolfMP.exe registers "1" - and RtCW has no
#     published number to match, so the basis is this box's own rows: every
#     committed RtCW bench log since v56k_tune.py's first run (2026-10-02,
#     which wrote "0") ran uncompressed. The September rows in
#     voodoo-cleanroom/README.md §13.3 (ICD 0.1.74/0.1.75) very probably ran
#     COMPRESSED (.124's wolfconfig_mp.cfg held "1" then and its log said
#     "compressed textures: enabled") and are not like-for-like with these.
# Until 2026-12-15 the Quake III fleetres.cfg wrote r_ext_compress_textures, a
# name quake3.exe does not have, and every row took whatever q3config.cfg held.
# A compressed row is the A/B knob `--cvar r_ext_compressed_textures=1`.
#
# TEXTURE FILTERING, r_textureMode, pinned per title to what that title's
# committed rows ran with - the box's own value moves under the rows:
# v56k_tune.py writes trilinear, and the engine's new-renderer reset
# (GLimp_Init: GL_RENDERER differs from r_lastValidRenderer -> Cvar_Set
# r_textureMode GL_LINEAR_MIPMAP_NEAREST; quake3.exe file 0x5ad65, WolfMP.exe
# 0x78269) writes bilinear whenever a run reaches another ICD. The Quake III
# rows of 2026-12-05 logged trilinear and those of 2026-12-15 bilinear, with
# the same renderer string.
#   * Quake III: bilinear - id's default and every 2026-12-15 row (the non-AA
#     matrix, and the compression A/B that set the box's default).
#   * RtCW: trilinear - every RtCW row since 2026-12-05 (no lane switch reset
#     the tune's value there).
# A `+set` beats both the configs and the reset: the command line's `set`
# lines run again from the command buffer after R_Init, before the demo
# loads, and r_textureMode is not latched. The demo load runs R_Init again
# (RE_Shutdown(0) -> R_Init, gfxinfo printed again), so the log's LAST
# `texturemode:` line is what the timedemo ran with - verify_texmode().
#
# What our ICD then STORES for a compressed request is its own switch, the
# 3dfx Control Panel's Texture compression row (RETROGL_TEXCOMPRESS, ICD
# 0.1.89+, read with getenv). A game inherits the AGENT's environment from the
# agent's start (LAUNCH passes no environment block), not HKCU\Environment as
# it is now, so every launch pins it instead: ICD_ENV_PINS. A row that wants
# the panel's "Off" says `--env RETROGL_TEXCOMPRESS=0`, tagged on the row.
# versions.json's glide_settings records the box's own (panel) value, which
# these runs do NOT inherit.
#
# THE CONFIG FILES. Every cvar a run sets is ARCHIVE, and the engine writes its
# config on its FIRST FRAME (id's Com_Frame calls Com_WriteConfiguration as
# soon as an ARCHIVE cvar changed - Quake III 1.32 GPL qcommon/common.c), not
# at quit: every launch that got its renderer up leaves the run's resolution,
# depth, driver, compression, filtering and r_lastValidRenderer in the box's
# config, however it then ended (.124's q3config.cfg was found holding
# r_colorbits 16, r_texturebits 16 and r_glDriver 3dfxogl). So each file the
# engine or prepare() writes (`kept_cfgs`) is kept before the run and put back
# BYTE FOR BYTE after it, read back: from the title's cleanup() right after the
# kill, and again from the campaign loop after EVERY cell (put_back_after_cell)
# - run_one's cleanup is never reached when the launch or the run raised or the
# game would not die. Until the file is back, a KEEP FILE beside it on the box
# (`<config>.v56kkeep`, KEEP_SUFFIX) holds the original: an agent that dies
# mid-cell (routine on .124, why v56k_sweep runs one process per boot), a Ctrl-C
# or a host crash leaves it, and the next run restores from it instead of
# keeping the dead run's leftovers as the box's own. v56k_tune.py restores from
# a keep file it finds before it tunes, and deletes it.
TEXCOMP_CVAR = "r_ext_compressed_textures"
TEXCOMP_BENCH = "0"
TEXMODE_CVAR = "r_textureMode"
BILINEAR = "GL_LINEAR_MIPMAP_NEAREST"
TRILINEAR = "GL_LINEAR_MIPMAP_LINEAR"
# TEXTURE DEPTH, r_texturebits (LATCH): pinned to the row's colour depth, which
# is what every row has run with. A `--cvar r_texturebits=N` knob replaces that
# pin on BOTH routes, like the pins above: until 2026-12-19 a knob went on the
# command line after `+set r_texturebits <depth>` while fleetres.cfg still said
# <depth>, and on id Tech 3 a latched cvar in a cfg the staged autoexec execs
# can beat the command line (r_mode, measured on .123). The engine prints
# "texture bits: %d" at every R_Init, and the LAST line is the demo's -
# verify_texbits().
TEXBITS_CVAR = "r_texturebits"
# every launch's environment: our ICD's texture storage as the game asks
# ("game", the default; an empty `set` removes it from the game's environment).
# It rides in BENCH_ENV (the panel's environment rows, stated by bench_env() in
# every launch batch: run_one, v56k_shots, v56k_repro_q3).
ICD_ENV_PINS = {"RETROGL_TEXCOMPRESS": "",
                # panel 2.3.0 rows (ICD 0.1.90 RETROGL_COLOR16, 0.1.93 fxdoom3.h): unset =
                # the stack default, so a value the panel left in HKCU\\Environment never
                # rides into an arm that did not ask for it
                "RETROGL_COLOR16": "", "RETROGL_EMULATE": "", "RETROGL_DOT3": "",
                "RETROGL_CUBEMAP": "", "RETROGL_STENCIL2S": "", "RETROGL_ZBIAS": "",
                "RETROGL_AA_LOD_BIAS": "", "RETROGL_TNL_COMPACT": "",
                # panel 2.4.0 (ICD 0.1.94 RETROGL_TNL_REUSE; the cube map row's new
                # "face" rides in RETROGL_CUBEMAP above)
                "RETROGL_TNL_REUSE": "",
                # panel 2.4.4 (ICD 0.1.95 RETROGL_VBO): unset = "doom3", the ICD's own
                # default - DOOM 3 is not offered vertex buffers. A "1" left by the panel
                # would hand DOOM 3 its slipped colour pointers (perf_1217/d3sky).
                "RETROGL_VBO": ""}
# The 3dfx Control Panel's GLIDE-KEY rows whose every value is gated on our h5
# Glide's capability markers (panel 2.4.0: the on-screen statistics, fork
# retro3dfx-osd; the AA resolve filters, fork retro3dfx-quincunx). The panel
# stores them in the HKLM Glide key, and Glide reads them through hwcGetenv - the
# process environment FIRST, then HKCU, then HKLM - so `set NAME=` (which REMOVES
# the name from the game's environment) would let the panel's value through.
# Each is therefore SET to a single blank, deliberately: a set variable is what
# hwcGetenv answers before the registry, and our Glide reads an all-blank value
# as unset (gosd.h gosd_empty, h5aafilter.h h5AafUnset) - so the run renders
# each build's absent path, whatever the panel left in the key. Not the builds'
# default WORDS: any written FX_GLIDE_AA_* value - "stock" and "0" included -
# arms the filter hooks and the C:\glideaa.log lines (hwcaaf.c hwcAafEnv).
# ONE LOG LINE DIFFERS (review of panel 2.4.1): the OSD build (retro3dfx-osd
# 7889f81/60f2a0e, 094g) takes a set name as set whatever its value (gosd.c
# osdCopy: set = src != NULL), so with these blanks every Glide process logs
# "glide3x h5 OSD (init): FX_GLIDE_OSD=" " -> 0, ..." once (hwcTrace, and the
# RETRO_GLIDE_MAPLOG file when that is set). It still draws nothing: an OFF
# check reads the absence of a "glide3x h5 OSD session:" line, never "no OSD
# line at all". The AA-filter build logs nothing for a blank (hwcAafOn stays 0).
# An arm that wants a value says `--env FX_GLIDE_AA_FILTER=qx_sharp`, tagged on
# the row (v56k_aa_round carries a cell's value on to its shots); a value only in
# the Glide key never reaches a run, and the campaign, v56k_shots and
# v56k_repro_q3 say so (glide_key_values_blanked: "!!! NOT APPLIED").
# tests/python/test_v56k_bench.py holds this list to the panel's table.
GLIDE_KEY_PINS = {"FX_GLIDE_OSD": " ", "FX_GLIDE_OSD_KEY": " ", "FX_GLIDE_OSD_POS": " ",
                  "FX_GLIDE_AA_FILTER": " ", "FX_GLIDE_AA_LOD_BIAS": " ",
                  "FX_GLIDE_AA8_ROOKS": " "}


def glide_key_values_blanked(glide_settings, launch_env):
    """{name: ["<where>=<value>", ...]} for each GLIDE_KEY_PINS name the box holds with
    a real (non-blank) value anywhere Glide reads it - the HKLM and HKCU Glide keys, the
    user and machine environment (GLIDE_PRECEDENCE, from `glide_settings["sources"]`,
    collect_glide_settings) - while the launch BLANKS it (the pin is in force: the
    cell's --env gave it no real value). Such a value never reaches a run; the run gets
    the build's absent path. Said loudly at the start of a campaign (panel 2.4.1, the
    review of 2.4.0), by v56k_shots and by v56k_repro_q3 (2.4.2): the quincunx and OSD
    tracks' hw plans set their switches in the Glide key, and with the pins every one
    of those rounds would have run the stock path and read as "the filter does
    nothing". An arm passes --env NAME=value per cell instead. A recorded key Glide
    does not read (the HKCU Voodoo5 key) is not reported: its value would not reach a
    run with or without the pins."""
    out = {}
    sources = (glide_settings or {}).get("sources") or {}
    env = launch_env or {}
    for name in GLIDE_KEY_PINS:
        if str(env.get(name, "")).strip():
            continue                            # the cell arms it: its --env wins
        for where in (f"{r}\\{p}" for r, p in GLIDE_PRECEDENCE):
            for n, d in (sources.get(where) or {}).items():
                if n.upper() == name and str("" if d is None else d).strip():
                    out.setdefault(name, []).append(f"{where}={d}")
    return out


def glide_settings_unread(glide_settings):
    """True when nothing Glide reads could be read: every GLIDE_PRECEDENCE source is
    None. One key absent is normal (the HKCU Glide key usually is), but the machine
    environment key exists on every Windows box - so all of them None is a failed
    read, and a glide_key_values_blanked() of {} over it means "not checked", never
    "nothing blanked" (panel 2.4.2)."""
    srcs = (glide_settings or {}).get("sources") or {}
    return all(srcs.get(f"{r}\\{p}") is None for r, p in GLIDE_PRECEDENCE)


KEEP_SUFFIX = ".v56kkeep"
KEEP_MAGIC = b"v56k_bench keep file"
# (box ip, path lowercased) -> the file's bytes from before this process's
# first run that wrote it (None: it was not there). First-seen per process, so
# a put-back that failed is never taken for the box's own by the next cell.
KEPT = {}
# the keys whose keep file may be on the box - written by this process, or
# found from an earlier one - and has not been removed yet
KEEP_LIVE = set()


def _cvar_line_re(name):
    # the WHOLE name: r_ext_compress_textures is not r_ext_compressed_textures
    return re.compile(r'(?im)^(?P<lead>[ \t]*(?:seta|set)[ \t]+)(?P<name>' + re.escape(name) +
                      r')(?=[ \t]|\r?$)(?P<rest>[^\r\n]*)')


def cfg_cvar(text, name):
    """The value the LAST `seta`/`set` line for `name` in an id config gives it
    (the one the engine ends up with), or None when no line sets it."""
    val = None
    for m in _cvar_line_re(name).finditer(text or ""):
        rest = m.group("rest").strip()
        if rest.startswith('"'):
            end = rest.find('"', 1)
            val = rest[1:end] if end > 0 else rest[1:]
        else:
            val = rest.split()[0] if rest else ""
    return val


def _last_logged(raw, label):
    hits = re.findall(r"(?im)^" + re.escape(label) + r":[ \t]*(\S+)", raw or "")
    return hits[-1] if hits else None


def texcomp_logged(raw):
    """'enabled' / 'disabled' from the engine's LAST renderer init - Quake III
    1.32c and RtCW print "compressed textures: %s" at every R_Init, decided at
    GL init from the cvar AND the ICD's extension list - or None."""
    got = _last_logged(raw, "compressed textures")
    return got.lower() if got else None


def texmode_logged(raw):
    """r_textureMode as the engine's LAST R_Init printed it ("texturemode: %s",
    gfxinfo) - the demo load's, after the command line's `set` lines - or None."""
    return _last_logged(raw, "texturemode")


def texbits_logged(raw):
    """r_texturebits as the engine's LAST R_Init printed it ("texture bits: %d",
    gfxinfo) - or None."""
    return _last_logged(raw, "texture bits")


def texture_attribution(raw):
    """The texture settings a row RAN with, in the engine's own words."""
    return {k: v for k, v in (("texture_mode", texmode_logged(raw)),
                              ("texture_compression", texcomp_logged(raw))) if v}


def _atoi(s):
    """An id cvar's ->integer: atoi() of the string."""
    m = re.match(r"\s*([+-]?\d+)", s or "")
    return int(m.group(1)) if m else 0


def keep_blob(name, data):
    """The keep file for `data`, the bytes of the config `name` before a run
    (None: it was not there): a header that says which, then the bytes."""
    head = (KEEP_MAGIC + b" - " + name.encode("latin-1", "replace") +
            b" as it was before a bench run; v56k_bench puts it back from here\r\n")
    if data is None:
        return head + b"absent\r\n"
    import hashlib
    return head + b"present %d %s\r\n" % (len(data), hashlib.md5(data).hexdigest().encode()) + data


def parse_keep_blob(blob):
    """(True, bytes or None) from a whole keep file; (False, why) from anything
    else - a torn keep file is never taken for the box's config."""
    import hashlib
    if not blob or not blob.startswith(KEEP_MAGIC):
        return False, "not a v56k_bench keep file"
    i = blob.find(b"\r\n")
    j = blob.find(b"\r\n", i + 2) if i >= 0 else -1
    if j < 0:
        return False, "its header is cut short"
    state, body = blob[i + 2:j].split(), blob[j + 2:]
    if state == [b"absent"]:
        return (True, None) if not body else (False, "says absent but carries bytes")
    if len(state) == 3 and state[0] == b"present" and state[1].isdigit():
        md5 = hashlib.md5(body).hexdigest().encode()
        if len(body) == int(state[1]) and md5 == state[2]:
            return True, body
        return False, (f"its header says {int(state[1])} bytes md5 {state[2][:8].decode()}, "
                       f"it holds {len(body)} bytes md5 {md5[:8].decode()}")
    return False, "its header is not one this script writes"


def _pin_name(name):
    """A pinned cvar's canonical spelling for `name` (the engine ignores case),
    or None."""
    for pin in (TEXCOMP_CVAR, TEXMODE_CVAR):
        if name.lower() == pin.lower():
            return pin
    return None


def _same_as_pin(name, value, pin):
    if name == TEXCOMP_CVAR:
        return (_atoi(value) != 0) == (_atoi(pin) != 0)
    return value.lower() == pin.lower()


class _IdTech3Bench:
    """Quake III and RtCW bench runs (see the section above): the texture
    settings every row is pinned to, their check in the log, and the configs
    the run writes, kept and put back.

    Every caller that runs prepare() must call cleanup() once the game has
    gone: v56k_bench.run_one (and amain after every cell,
    put_back_after_cell), v56k_shots (Quake III and RtCW), v56k_repro_q3."""

    texcomp_cfg = None        # the engine's own config - its pins are logged when kept
    texcomp_default = "0"     # what the engine registers when no line sets it
    texmode_pin = BILINEAR    # this title's r_textureMode on every row
    kept_cfgs = ()            # every file the engine or prepare() writes

    def pinned(self, name, pin):
        """The row's own --cvar knob for `name` (case-insensitive, as the
        engine reads it), else the pin."""
        for k, v in (getattr(self, "cvars", None) or {}).items():
            if k.lower() == name.lower():
                return v
        return pin

    def texcomp(self):
        return self.pinned(TEXCOMP_CVAR, TEXCOMP_BENCH)

    def texmode(self):
        return self.pinned(TEXMODE_CVAR, self.texmode_pin)

    def pin_args(self):
        """The pins as `+set` - one value per cvar: a knob replaces its pin."""
        return f"+set {TEXCOMP_CVAR} {self.texcomp()} +set {TEXMODE_CVAR} {self.texmode()}"

    def texbits(self, depth):
        """r_texturebits for a row at colour depth `depth`: the depth, or the
        row's own --cvar knob. Both routes (fleetres.cfg and `+set`) use it."""
        return self.pinned(TEXBITS_CVAR, str(depth))

    def knob_args(self):
        """The row's --cvar knobs as `+set`, less the ones pin_args() and the
        texture depth already put on the line - never two values that happen
        to agree."""
        return cvar_args({k: v for k, v in (getattr(self, "cvars", None) or {}).items()
                          if not _pin_name(k) and k.lower() != TEXBITS_CVAR})

    def verify_texcomp(self, raw):
        """None when the engine's last renderer init ran with the texture
        compression this row asked for, else why not. A knob that asks for
        compression from an ICD without S3TC is caught here too."""
        want = self.texcomp()
        got = texcomp_logged(raw)
        if got is None:
            return ("no 'compressed textures:' line in the log - the texture "
                    "compression this row ran with is unknown")
        if (got == "enabled") != (_atoi(want) != 0):
            return f"asked {TEXCOMP_CVAR} {want}, the engine ran with compressed textures {got}"
        return None

    def verify_texbits(self, raw, depth):
        """None when the engine's last R_Init printed the texture depth this
        row asked for, else why not."""
        want = self.texbits(depth)
        got = texbits_logged(raw)
        if got is None:
            return ("no 'texture bits:' line in the log - the texture depth "
                    "this row ran with is unknown")
        if _atoi(got) != _atoi(want):
            return f"asked {TEXBITS_CVAR} {want}, the engine ran with texture bits {got}"
        return None

    def verify_texmode(self, raw):
        """None when the engine's last R_Init printed the texture filtering
        this row asked for, else why not."""
        want = self.texmode()
        got = texmode_logged(raw)
        if got is None:
            return ("no 'texturemode:' line in the log - the texture filtering "
                    "this row ran with is unknown")
        if got.lower() != want.lower():
            return f"asked {TEXMODE_CVAR} {want}, the engine ran with texturemode {got}"
        return None

    # ---- the configs: kept before the run, put back after it --------------- #

    @staticmethod
    def _key(box, path):
        return (getattr(box, "ip", ""), path.lower())

    @staticmethod
    def _name(path):
        return path.rsplit("\\", 1)[-1]

    @staticmethod
    async def _exists(box, path):
        """Asked only when DOWNLOAD returned nothing: Box.download answers None
        both for a file that is not there and for one the agent could not
        read, and only the first may be taken for 'not there'."""
        out = await box.exec_(f'cmd /c if exist "{path}" (echo V56K-CFG-PRESENT) '
                              f'else (echo V56K-CFG-ABSENT)')
        if "V56K-CFG-ABSENT" in (out or ""):
            return False
        if "V56K-CFG-PRESENT" in (out or ""):
            return True
        raise RuntimeError(f"could not tell whether {path} exists "
                           f"(the agent answered {(out or '').strip()[-60:]!r})")

    async def _read(self, box, path):
        """The file's bytes, or None when it is not there. A file that is there
        but could not be read raises: 'not there' would be a guess, and putting
        a guess back deletes the box's config."""
        raw = await box.download(path)
        if raw is None and await self._exists(box, path):
            raise RuntimeError(f"{path} is on the box but could not be read")
        return raw

    def _say_kept(self, path, data, source):
        name = self._name(path)
        size = "not there" if data is None else f"{len(data)} bytes"
        log(f"    {name}: {size}{source} - kept, put back byte for byte after every run")
        if path != self.texcomp_cfg:
            return
        val = None if data is None else cfg_cvar(data.decode("latin-1"), TEXCOMP_CVAR)
        eff = self.texcomp_default if val is None else val
        log(f"    {name}: " + (f"the box asks for {TEXCOMP_CVAR} {val!r}" if val is not None else
                               f"no {TEXCOMP_CVAR} line (the engine's own default, {eff!r})"))
        if _atoi(eff) == 0:
            log(f"    !! that is UNCOMPRESSED, not v56k_tune.py's compressed default - if the "
                f"box should be compressed, re-run v56k_tune.py after this campaign")

    async def keep_configs(self, box):
        """Before anything of the run's can reach them: remember each config's
        bytes (once per process) and leave them in its keep file on the box,
        read back - the copy a run that never puts the file back leaves behind.
        A keep file already there is an earlier run's that never got that far:
        it, not the file, holds the box's own - and it is never rewritten, so a
        write torn by a dying agent can never cost the only copy. A keep file
        this script cannot read as whole stops the cell."""
        for path in self.kept_cfgs:
            key = self._key(box, path)
            keep = path + KEEP_SUFFIX
            name = self._name(path)
            on_box = await self._read(box, keep)
            if on_box is not None:
                ok, data = parse_keep_blob(on_box)
                if not ok:
                    raise RuntimeError(
                        f"{keep}: {data}. It is the copy an earlier bench run kept of {name} "
                        f"and never put back, and it cannot be trusted - check {path} by hand "
                        f"(or re-run v56k_tune.py), then delete the keep file; not running a "
                        f"cell that could not be undone")
                if key not in KEPT:
                    KEPT[key] = data
                    self._say_kept(path, data, " in its keep file: an earlier run never put "
                                               "the file back, so the box's own is THAT")
                elif data != KEPT[key]:
                    raise RuntimeError(f"{keep} holds other bytes than this run kept of {name} - "
                                       f"another bench on this box? not running")
                KEEP_LIVE.add(key)
                continue
            if key not in KEPT:
                KEPT[key] = await self._read(box, path)
                self._say_kept(path, KEPT[key], "")
            blob = keep_blob(name, KEPT[key])
            KEEP_LIVE.add(key)        # before the upload: a torn one is removed again too
            await box.upload(keep, blob)
            if await box.download(keep) != blob:
                raise RuntimeError(f"{keep}: the keep file did not read back - not running a "
                                   f"cell whose {name} could not be put back")

    def _pins_said(self, before, after):
        """'r_ext_compressed_textures '0' -> '1'' for each pin the put-back
        changed in the engine's config (for the run log)."""
        if before is None or after is None:
            return ""
        out = []
        for name in (TEXCOMP_CVAR, TEXMODE_CVAR):
            a, b = (cfg_cvar(x.decode("latin-1"), name) for x in (before, after))
            if a != b:
                out.append(f"{name} {a!r} -> {b!r}")
        return f" ({', '.join(out)})" if out else ""

    async def put_back_configs(self, box):
        """Every kept config back to its bytes from before the run, read back
        (one there was none of: deleted again), and its keep file removed once
        it is. Returns (changed, what): changed is False when everything was
        already back; `what` is for the run log. Every file is tried; then the
        first that could not be put back raises - its keep file stays, for
        the next run."""
        changed, said, failed = False, [], []
        for path in self.kept_cfgs:
            key = self._key(box, path)
            name = self._name(path)
            if key not in KEPT:
                said.append(f"{name}: nothing kept, prepare() never ran")
                continue
            try:
                this = await self._put_back_one(box, path, KEPT[key], said)
                changed = changed or this
                if key in KEEP_LIVE or this:
                    keep = path + KEEP_SUFFIX
                    await box.exec_(f'cmd /c if exist "{keep}" del /f /q "{keep}"')
                    if await self._exists(box, keep):
                        raise RuntimeError(f"{keep}: could not be removed (the file is back; "
                                           f"the next run restores the same bytes from it)")
                    KEEP_LIVE.discard(key)
            except Exception as e:                  # noqa: BLE001 - every file is tried
                failed.append(e)
        if failed:
            raise failed[0]
        return changed, "; ".join(said)

    async def _put_back_one(self, box, path, was, said):
        """One config back as `was` (None: removed), read back. True when it
        had to be written."""
        name = self._name(path)
        now = await self._read(box, path)
        if now == was:
            said.append(f"{name}: as it was")
            return False
        if was is None:
            await box.exec_(f'cmd /c del /f /q "{path}"')
            if await self._exists(box, path):
                raise RuntimeError(f"{path}: the run created it and it could not be removed")
            said.append(f"{name}: the run's copy removed (there was none before)")
            return True
        await box.upload(path, was)
        if await box.download(path) != was:
            raise RuntimeError(f"{path}: the put-back did not read back - the box may keep "
                               f"the run's settings; its keep file stays")
        said.append(f"{name}: put back, {len(was)} bytes, read back" + self._pins_said(now, was))
        return True

    async def cleanup(self, box):
        """The title's cleanup (run_one after the kill, v56k_shots,
        v56k_repro_q3): put_back_configs(). Returns what it did, for the run
        log."""
        return (await self.put_back_configs(box))[1]


async def put_back_after_cell(box, title):
    """The campaign loop's look after EVERY cell (amain): put the title's
    configs back - run_one's cleanup is not reached when the launch or the run
    raised, or the game would not die, and the engine saved the run's settings
    on its first frame. Silent when everything is already back; a failure is
    said and never ends the campaign (every later row pins and checks its own
    settings, so no number can carry it; the keep file stays for the next
    run). Returns the line it logged ('' when nothing), for the tests."""
    put_back = getattr(title, "put_back_configs", None)
    if put_back is None:
        return ""
    try:
        changed, what = await put_back(box)
    except Exception as e:                          # noqa: BLE001 - said, never fatal
        line = (f"!! GAME CONFIG NOT PUT BACK for {getattr(title, 'name', '?')}: "
                f"{type(e).__name__}: {e}")
        log(line)
        # what happens next is the title's to say (DOOM 3's key file has no keep file)
        log("   " + (getattr(title, "put_back_hint", None) or
                     f"its keep file (<config>{KEEP_SUFFIX}) stays on the box: the next bench run "
                     f"of this title puts it back (or re-run v56k_tune.py)"))
        return line
    if changed:
        log(f"    {what}")
        return what
    return ""


class Quake3(_IdTech3Bench):
    takes_cvars = True      # --cvar NAME=VAL: +set on the command line (Com_StartupVariable)
    """Retail Quake III Arena 1.32c, `demo four` timedemo.

    The retail id binary is used rather than the ioquake3 beside it because
    r_glDriver lets the engine load the 3dfx ICD by name, which makes the
    measured stack unambiguous in the log; ioquake3 dropped that cvar and goes
    through SDL to whatever OPENGL32.DLL resolves to.
    """

    tid = "quake3"
    name = "Quake III Arena"
    engine = "quake3.exe (retail 1.32c)"
    proc = "quake3.exe"
    api = "opengl-icd"
    # `+set r_glDriver 3dfxogl` and the fleetres.cfg seta: id Tech 3 LoadLibrary()s that name
    # (title_driver_paths) - system32\3dfxOGL.dll, not the registered ICD
    gl_load_name = "3dfxogl"

    def supports(self, w, h, depth):
        return None

    def __init__(self, root=r"C:\Games\Quake3-TeamArena"):
        self.root = root
        self.log = rf"{root}\baseq3\qconsole.log"
        self.cfg = rf"{root}\baseq3\bench.cfg"
        self.bat = rf"{root}\V56KBENCH.BAT"
        # fs_homepath is the root (launch_bat): the config the engine rewrites
        # on its first frame, and the one v56k_tune.py tunes (quake3.exe
        # registers r_ext_compressed_textures "0": texcomp_default). Kept and
        # put back after every run with the fleetres.cfg prepare() overwrites,
        # which the staged autoexec.cfg execs at EVERY start - a pin left there
        # would ride into any start that does not rewrite it first (a bare
        # quake3.exe, benchmark_runner's quake3_bench). Rows run bilinear
        # (texmode_pin): see the id Tech 3 section.
        self.texcomp_cfg = rf"{root}\baseq3\q3config.cfg"
        self.kept_cfgs = (self.texcomp_cfg, rf"{root}\baseq3\fleetres.cfg")

    # r_mode / r_customwidth / r_customheight / r_colorbits and friends are
    # CVAR_LATCH: read once at R_Init.  The first design set them in a cfg
    # exec'd from the command line (which lands AFTER R_Init) and then issued
    # vid_restart to pick them up.  That works, but it means every run builds a
    # renderer twice - once at whatever the saved q3config asked for, then
    # again at the target - and the tear-down/re-init is what hung the driver
    # solid at 4-chip 8x AA, taking the agent down with it.
    #
    # So the latched cvars are set BEFORE R_Init by two routes that agree:
    #   - fleetres.cfg, which the staged autoexec.cfg execs (CLAUDE.md: a seta
    #     there runs after Com_StartupVariable and before R_Init, and therefore
    #     beats the command line - so it has to carry the same values, not be
    #     left holding the launcher's last per-box resolution);
    #   - `+set` on the command line, which Com_StartupVariable applies.
    # Whichever wins, the number is identical, and the renderer is built once.
    # The texture pins ride both routes too (r_ext_compressed_textures is LATCH,
    # and the box's q3config.cfg asks for "1" since 2026-12-15; r_textureMode
    # is also reset by a renderer change, which only the `+set` re-run after
    # R_Init survives): see the id Tech 3 section.
    def fleetres_cfg(self, w, h, depth):
        zbits = 24 if depth >= 32 else 16
        return "\r\n".join([
            '// written per run by v56k_bench.py - the box\'s own copy is kept',
            '// before the run and put back after it (Quake3.kept_cfgs).',
            'seta r_glDriver "3dfxogl"',
            'seta r_mode "-1"',
            f'seta r_customwidth "{w}"',
            f'seta r_customheight "{h}"',
            'seta r_customaspect "1"',
            'seta r_customPixelAspect "1"',
            f'seta r_colorbits "{depth}"',
            f'seta r_depthbits "{zbits}"',
            f'seta r_texturebits "{self.texbits(depth)}"',
            'seta r_stencilbits "0"',
            'seta r_fullscreen "1"',
            'seta r_picmip "0"',
            f'seta {TEXCOMP_CVAR} "{self.texcomp()}"',
            f'seta {TEXMODE_CVAR} "{self.texmode()}"',
            'seta r_vertexLight "0"',
            'seta r_subdivisions "4"',
            '',
        ])

    def verify_mode(self, raw, w, h, depth):
        modes = re.findall(r"MODE:\s*-?\d+,\s*(\d+)\s*x\s*(\d+)", raw)
        if not modes:
            return "no 'MODE:' line in the log"
        mw, mh = map(int, modes[-1])
        return None if (mw, mh) == (w, h) else f"asked {w}x{h}, the demo ran at {mw}x{mh}"

    # Only NON-latched settings and the run itself; no vid_restart.
    def bench_cfg(self):
        return "\r\n".join([
            '// generated per run by v56k_bench.py - do not edit',
            'seta com_maxfps "0"',
            'seta r_swapInterval "0"',
            'seta r_finish "0"',
            'seta cg_drawFPS "1"',
            'seta timedemo "1"',
            # exit cleanly when the demo ends: a taskkill'd Glide process can
            # leave the display driver handing its stale board mapping to the
            # next Glide app, which then faults in grGlideInit (2026-09-24)
            'set nextdemo "quit"',
            'demo four',
            '',
        ])

    def setargs(self, w, h, depth):
        zbits = 24 if depth >= 32 else 16
        return (f'+set r_glDriver 3dfxogl +set r_mode -1 '
                f'+set r_customwidth {w} +set r_customheight {h} '
                f'+set r_customaspect 1 +set r_colorbits {depth} '
                f'+set r_depthbits {zbits} +set r_texturebits {self.texbits(depth)} '
                f'+set r_stencilbits 0 +set r_fullscreen 1 +set r_picmip 0 '
                f'{self.pin_args()}')

    def launch_bat(self, w, h, depth, env):
        # `start` does not inherit the caller's working directory here - a bare
        # `cd /d ... && start game.exe` left the engine with fs_basepath C:\,
        # zero pk3s and "Running in restricted demo mode".  So: a .bat that cds
        # and runs the exe directly, with fs paths stated explicitly.
        lines = ["@echo off"]
        for k, v in env.items():
            lines.append(f'set {k}={v}')
        lines += [
            f'cd /d "{self.root}"',
            (f'quake3.exe +set fs_basepath "{self.root}" '
             f'+set fs_homepath "{self.root}" +set logfile 2 '
             f'{self.setargs(w, h, depth)}{self.knob_args()} +exec bench.cfg'),
        ]
        return "\r\n".join(lines) + "\r\n"

    async def prepare(self, box, w, h, depth, env):
        await self.keep_configs(box)      # the box's own configs first, before any run
        if not getattr(self, "local_glide", False):
            await _stage_local_glide(box, self.root, False)   # never a stray copy
        await box.upload(rf"{self.root}\baseq3\fleetres.cfg",
                         self.fleetres_cfg(w, h, depth))
        await box.upload(self.cfg, self.bench_cfg())
        await box.upload(self.bat, self.launch_bat(w, h, depth, env))
        await box.exec_(f'cmd /c del /f /q "{self.log}"')

    async def start(self, box):
        await box.text(f"LAUNCH {self.bat}")

    def parse(self, raw):
        m = None
        for m in FPS_RE.finditer(raw):
            pass                      # keep the LAST timedemo in the log
        if not m:
            return None
        return {"frames": int(m.group(1)), "seconds": float(m.group(2)),
                "avg_fps": float(m.group(3))}

    def attribution(self, raw):
        """Pull the renderer identity from the FINAL renderer init in the log.

        The first init is whatever the saved q3config asked for; the run we are
        measuring is the one after bench.cfg's vid_restart, so the last block
        is the one that describes the measured frames.
        """
        out = {}
        for key, pat in (("gl_renderer", r"GL_RENDERER:\s*(.+)"),
                         ("gl_vendor", r"GL_VENDOR:\s*(.+)"),
                         ("mode_line", r"(MODE:\s*.+)"),
                         ("pixelformat", r"(PIXELFORMAT:\s*.+)")):
            hits = re.findall(pat, raw)
            if hits:
                out[key] = hits[-1].strip()
        out.update(texture_attribution(raw))
        return out



class CellRefused(Exception):
    """A title's prepare() refusing its cell before anything is launched. run_one files the row
    with `status` and `note` - no launch, no wait - instead of the campaign's generic error row."""

    def __init__(self, status, note):
        super().__init__(f"{status}: {note}")
        self.status = status
        self.note = note


# DOOM 3's CD key, base\doomkey (2026-12-22, .124 - see Doom3). The library's copy is the
# reference: read on THIS host through the read-only share mount, and copied back onto a box with
# the agent's own FILECOPY from the share. THE KEY IS A SECRET: it is only ever compared, by
# equality - never printed, logged, put in a row, a note or an exception message. Everything said
# about it is sizes, key-line lengths and match / no match.
#
# It is judged the way DOOM 3 1.3 reads it, measured in the library's DOOM3.exe (md5 7cd77c22...,
# doom3_v5patch.STOCK_MD5): ReadCDKey reads the file's first 16 BYTES - push 0x10 before f->Read at
# 0x451172, Copynz(cdkey, buf, 0x11) at 0x45118d - not its first line, and CDKeysAreValid
# (0x451490) takes them when all 16 are in CDKEY_DIGITS "TWSBJCGD7PA23RLH" (0x755214), without
# upper-casing them. Whenever an archived cvar changes, WriteCDKey writes back
# Printf("%s%s", cdkey, CDKEY_TEXT) (0x451304-0x451316; idFile::Printf turns \n into \r\n), so
# where the file is writable every healthy run leaves DOOM 3's own 130-byte copy with a
# 16-character key line - while the library's line is the 18 characters a person types, the key
# and two check characters the engine never reads. Comparing whole lines called that valid copy
# a lost key after every run, put the library's back and said so on the row.
DOOM3_KEY_LIBRARY = Path("/mnt/retro-share/Files/Games-Library/Doom3/base/doomkey")
DOOM3_KEY_SHARE = r"\\192.168.1.122\files\Files\Games-Library\Doom3\base\doomkey"
DOOM3_KEY_LEN = 16                                      # ReadCDKey: f->Read(buf, 16)
DOOM3_KEY_SHAPE = re.compile(rb"[TWSBJCGD7PA23RLH]{16}")  # CDKeysAreValid: 16 of CDKEY_DIGITS, case kept
DOOM3_KEY_READ_S = 30                                  # a share that does not answer falls back to the shape


def doom3_key_line(data):
    """The key line of a doomkey file - its first line, stripped - as bytes (b"" for no file).
    Only its length is ever said: DOOM 3 reads bytes, not lines (doom3_engine_key)."""
    return (data or b"").split(b"\n", 1)[0].strip()


def doom3_engine_key(data):
    """The key DOOM 3 1.3 reads from a doomkey file: its first 16 bytes, up to a NUL (ReadCDKey's
    Copynz) - whatever follows them on the line, and however long the line is."""
    return (data or b"")[:DOOM3_KEY_LEN].split(b"\0", 1)[0]


async def doom3_library_key(path=None):
    """(key, None) - the 16 bytes DOOM 3 would read from the library's doomkey - or (None, why)
    when that copy cannot be read or holds no key DOOM 3 would accept (an empty or short key
    line, a character outside CDKEY_DIGITS): a copy that has lost its key is never the reference,
    the caller judges a box's key by its shape only, and says so. `why` names the file, its size
    and its key line's length, or the error - never its content."""
    path = Path(path or DOOM3_KEY_LIBRARY)
    try:
        data = await asyncio.wait_for(asyncio.to_thread(path.read_bytes), DOOM3_KEY_READ_S)
    except (OSError, asyncio.TimeoutError, TimeoutError) as e:
        return None, f"the library's copy {path} could not be read ({type(e).__name__})"
    key = doom3_engine_key(data)
    if not DOOM3_KEY_SHAPE.fullmatch(key):
        return None, (f"the library's copy {path} ({len(data)} bytes, key line "
                      f"{len(doom3_key_line(data))} characters) holds no CD key DOOM 3 would accept")
    return key, None


def doom3_key_verdict(data, lib_key, lib_why=None):
    """(valid, said) for a box's doomkey bytes (None = missing or unreadable), judged as DOOM 3
    reads them (doom3_engine_key): valid = those 16 bytes have a key's shape and equal the
    library's 16 exactly - its 18-character line and DOOM 3's own 16-character rewrite both pass,
    a lower-cased key does not (DOOM 3 refuses it); with no library key (lib_key None) a key's
    shape alone - said as a check BY SHAPE ONLY, with `lib_why`. `said` holds sizes, key-line
    lengths and match / no match: never the key."""
    if data is None:
        return False, "is missing (or could not be read)"
    key = doom3_engine_key(data)
    shaped = bool(DOOM3_KEY_SHAPE.fullmatch(key))
    shape = f"{len(data)} bytes, key line {len(doom3_key_line(data))} characters"
    if lib_key is None:
        return shaped, (f"({shape}) {'has' if shaped else 'has NOT'} the shape of a CD key DOOM 3 "
                        f"accepts - checked BY SHAPE ONLY: {lib_why or 'no library copy to compare with'}")
    ok = shaped and key == doom3_engine_key(lib_key)
    return ok, (f"({shape}) {'matches' if ok else 'does NOT match'} the library's key (the 16 "
                f"characters DOOM 3 reads)")


def attrib_readonly(out, path):
    """Whether `attrib "<path>"`'s output marks the file read-only: True / False, or None when the
    output shows no attributes for that file (a missing one reads "File not found - <path>")."""
    for line in (out or "").splitlines():
        i = line.lower().find(path.lower())
        if i < 0:
            continue
        flags = line[:i].split()
        if all(len(f) == 1 and f.isalpha() for f in flags):
            return any(f.upper() == "R" for f in flags)
    return None


class Doom3:
    """DOOM 3 1.3 (the official id patch - its DOOM3.exe has no SafeDisc), the
    industry-standard `timedemo demo1 usecache`: demo1 played once untimed to
    precache every image and model ("Precaching...", #str_04852), then again
    timed - the run HardOCP and the 2004-05 reviews reported. `+gfxInfo` runs
    first: id Tech 4 prints no GL strings at start-up, and without them no row
    can show which ICD build drew it (the first run read 'driver-mismatch'). The engine prints
    "N frames rendered in S seconds = F fps" and shows a result box; the runner
    then closes it with WM_CLOSE (graceful_kill), which id Tech 4 turns into a
    clean quit.

    Preset: the game's own Low spec - `com_machineSpec 0` + `execMachineSpec`,
    the cvars its menu applies (texture downsizing for a 255 MB box with 64 MB
    per chip). `base\\config.spec` is written before every run: without it the
    engine's first-run detection runs its own machine spec inside InitGame,
    AFTER the command line's startup variables were applied and BEFORE the
    renderer starts, and that spec sets r_mode 3 - the run would draw 640x480
    whatever the cell asked. With it, `+execMachineSpec` runs as a buffered
    startup command after the renderer is up: it sets the image cvars before
    the demo loads them, and its r_mode only reaches DoomConfig.cfg, which the
    next run's +set overrides again (id Tech 4 re-applies +set after the cfg).

    DOOM 3 opens 32-bit colour with an 8-bit stencil only (its shadow volumes),
    so a 16-bit cell is refused rather than mislabelled. It refuses to start
    at all without GL_ARB_multitexture, GL_ARB_texture_env_combine,
    GL_ARB_texture_cube_map and GL_ARB_texture_env_dot3 (#str_06780: "The
    current video card / driver combination does not support the necessary
    features.").

    The CD key, base\\doomkey, is guarded (2026-12-22, .124: five cells lost).
    The engine rewrites that file together with DoomConfig.cfg whenever an
    archived cvar changes - after the command line's +set start-up commands,
    and again after "guid set to ..." at the end of the demo - and a run that
    was force-killed 10 s after WM_CLOSE left it with an EMPTY key line.
    Retail 1.3 with no key runs none of its start-up commands: it reaches
    "--- Common Initialization Complete ---", prints no GL_VENDOR line (+gfxInfo
    is the first command the launcher gives it) and sits at its menu, and
    "making context current: succeeded" made that silent log look up, so the
    runner waited out --max-run (30 minutes) each time. So, against the
    library's copy (DOOM3_KEY_LIBRARY; by shape only, and said, when that
    cannot be read or holds no key), as DOOM 3 reads it - the file's first 16
    bytes, all from CDKEY_DIGITS (doom3_key_verdict: DOOM 3's own rewrite, 16
    characters where the library's line has 18, is a valid key) - and never
    by printing it:
      * before every launch (prepare: a DOOM 3 still running is closed first,
        so nothing rewrites the file between the check and the launch) - a key
        that is missing, empty or another one is put back from the library with
        the agent's FILECOPY, a read-only attribute kept (set again in a
        finally; one the agent could not set again is said and set at the next
        check), read back; if it cannot be, the cell is refused as
        `cd-key-invalid` and never launched;
      * after the close (after_close, on the row) and after EVERY cell
        (put_back_configs through put_back_after_cell - also when the cell
        raised, its launch failed or the game would not die);
      * a run that reaches its menu without running its start-up commands is
        ended once its log has been quiet for --stall-after, as
        `doom3-startup-commands-not-run` (stuck_at_menu), never a 30-minute
        wait. A healthy timedemo prints GL_VENDOR first and may then be silent
        for minutes: it is still waited for.

    DOOM 3 gets 60 s to exit after WM_CLOSE (close_allowance_s, used by every
    close of it). Counted on .124 on 2026-12-22, over the rounds whose rows
    record a forced close (run_one has said so since 2026-12-19): 44 DOOM 3
    runs were still running 10 s after WM_CLOSE and were force-killed - the
    close that emptied the key among them - while none of the cells given 60 s
    (the RETROGL_PROF / FX_GLIDE_STATS ones: d3p_off, d3p_on, d3_stk,
    d3_proof) had to be."""

    takes_cvars = True      # --cvar NAME=VAL -> +set (id Tech 4 applies them after the cfg)
    tid = "doom3"
    name = "DOOM 3"
    engine = "DOOM3.exe (1.3)"
    proc = "DOOM3.exe"
    api = "opengl-icd"
    # Seconds DOOM 3 gets to exit after WM_CLOSE before it is forced (close_wait_s): 10 s forced
    # 44 measured runs, one of which emptied base\doomkey; 60 s forced none (see the docstring).
    close_allowance_s = 60
    # put_back_after_cell's line when the key could not be put back after a cell
    put_back_hint = (r"base\doomkey stays as it is on the box: the next DOOM 3 cell checks it "
                     r"before its launch, puts the library's copy back or refuses the cell")
    # "up" = the context is current and no ERROR line followed: id Tech 4 prints
    # nothing during a timedemo, while a refused start sits at its error console
    # with the same silent log - only the ERROR line tells them apart.
    up_re = r"(?s)\A(?!.*\nERROR:).*making context current: succeeded"
    INIT_DONE = "--- Common Initialization Complete ---"
    STUCK_STATUS = "doom3-startup-commands-not-run"
    # (box ip, base\doomkey path) whose read-only attribute a put-back cleared and could not set
    # again (_set_readonly_again): owed to the next check of that file by ANY DOOM 3 lane - the
    # doom3 and doom3v5 lanes are separate titles sharing one C:\Games\Doom3\base\doomkey.
    KEY_READONLY_OWED = set()
    SPEC_MARKER = ("// written by v56k_bench.py before every DOOM 3 run: its presence stops the\r\n"
                   "// engine's first-run machine-spec detection from setting r_mode 3 before R_Init\r\n")

    def __init__(self, root=r"C:\Games\Doom3", spec=0, exe="DOOM3.exe"):
        self.root = root
        self.spec = spec
        self.exe = exe
        if exe.lower() != "doom3.exe":
            # DOOM3_V5.exe: the stock exe with the cube-map/DOT3 start check bypassed
            # (doom3_v5patch.py) - the ARB path without bump mapping
            self.tid = "doom3v5"
            self.name = "DOOM 3 (cube-map/DOT3 start check bypassed)"
            self.proc = exe
        self.log = rf"{root}\base\qconsole.log"
        self.bat = rf"{root}\V56KBENCH.BAT"
        self.key_path = rf"{root}\base\doomkey"
        self.key_said = ""      # what the check before this cell's launch did, for its row

    def supports(self, w, h, depth):
        if depth != 32:
            return "DOOM 3 renders 32-bit colour with an 8-bit stencil only (its shadow volumes need it)"
        return None

    # -- the CD key (see the docstring). Nothing here may put the key into a string. --------- #

    async def _copy_key_from_library(self, box):
        """FILECOPY the library's doomkey over base\\doomkey. CopyFile cannot replace a read-only
        file and .124's key was made read-only as a stop-gap (2026-12-22), so a read-only
        attribute is cleared for the copy and set again after it - in a finally, read back, so a
        FILECOPY (or an attrib -r) that raises, its answer lost or the share slower than 60 s,
        cannot leave the file writable unnoticed; the exception itself goes on. Returns what went
        wrong ("" = the copy and the attribute both took); the caller reads the file back."""
        path, problems = self.key_path, []
        readonly = attrib_readonly(await box.exec_(f'cmd /c attrib "{path}"'), path)
        try:
            if readonly:
                await box.exec_(f'cmd /c attrib -r "{path}"')
            st, out = await box.cmd(f"FILECOPY {DOOM3_KEY_SHARE}|{path}", 60.0)
            if not (st == 0 and '"status":"OK"' in (out or "").replace(" ", "")):
                code = re.search(r'"error_code"\s*:\s*(\d+)', out or "")
                problems.append(f"FILECOPY from {DOOM3_KEY_SHARE} failed"
                                + (f" (error {code.group(1)})" if code else f" (status {st})"))
        finally:
            if readonly:
                lost = await self._set_readonly_again(box)
                if lost:
                    problems.append(lost)
        return "; ".join(problems)

    def _readonly_debt(self, box):
        return (getattr(box, "ip", None), self.key_path)

    async def _set_readonly_again(self, box):
        """attrib +r on base\\doomkey, read back. Never raises - it runs in a finally, where an
        exception would replace the one on its way out. Returns "" when the file reads read-only
        again; otherwise says so loudly, owes it to the next check of the key by any DOOM 3 lane
        (KEY_READONLY_OWED, paid in ensure_key) and returns what went wrong."""
        path = self.key_path
        try:
            await box.exec_(f'cmd /c attrib +r "{path}"')
            back = attrib_readonly(await box.exec_(f'cmd /c attrib "{path}"'), path)
            why = "" if back else "attrib does not read it back read-only"
        except Exception as e:                      # noqa: BLE001 - said and owed, never raised here
            why = f"the agent did not answer ({type(e).__name__})"
        if not why:
            Doom3.KEY_READONLY_OWED.discard(self._readonly_debt(box))
            return ""
        Doom3.KEY_READONLY_OWED.add(self._readonly_debt(box))
        log(f"    !!! DOOM 3 CD KEY: read-only attribute NOT restored on {path} - {why}; the next "
            f"check of the key, by any DOOM 3 lane, sets it again")
        return "its read-only attribute could NOT be set again"

    async def ensure_key(self, box, when):
        """Check base\\doomkey against the library's copy and put that copy back when the box's is
        missing, empty or another key - judged as DOOM 3 reads it (doom3_key_verdict). Returns
        (state, said, by_shape): state "intact", "put-back" or "failed"; `said` is what was found
        and done - sizes, key-line lengths, match / no match, never the key; by_shape is why the
        key was judged by its shape only (the library's copy could not be read or holds no key),
        else None. Logs loudly whenever the key was not intact, and whenever the check could only
        go by the key's shape. A read-only attribute an earlier put-back could not set again is
        set first."""
        path = self.key_path
        if self._readonly_debt(box) in Doom3.KEY_READONLY_OWED and not await self._set_readonly_again(box):
            log(f"    !! DOOM 3 CD key {when}: {path} is read-only again (an earlier put-back had "
                f"cleared the attribute and could not set it back)")
        lib, lib_why = await doom3_library_key()
        if lib is None:
            log(f"    !! DOOM 3 CD key {when}: checked BY SHAPE ONLY - {lib_why}")
        ok, found = doom3_key_verdict(await box.download(path), lib, lib_why)
        if ok:
            return "intact", f"{path} {found}", lib_why
        log(f"    !!! DOOM 3 CD KEY {when}: {path} {found} - putting the library's copy back")
        trouble = await self._copy_key_from_library(box)
        ok, now = doom3_key_verdict(await box.download(path), lib, lib_why)
        if ok:
            log(f"    !!! DOOM 3 CD KEY PUT BACK from the library: {path} now {now}"
                + (f" - but {trouble}" if trouble else ""))
            return "put-back", f"{path} {found}; put back from the library" + (
                f" ({trouble})" if trouble else ""), lib_why
        log(f"    !!! DOOM 3 CD KEY NOT PUT BACK: {path} still {now}"
            + (f" - {trouble}" if trouble else ""))
        return "failed", (f"{path} {found}; the library's copy could not be put back"
                          + (f" ({trouble})" if trouble else "") + f", and it still {now}"), lib_why

    async def after_close(self, box):
        """run_one, right after the game was closed (forced or not): the key again, put back when
        the close damaged it. Returns the row's note ("" when nothing happened) - the check before
        the launch included. Never the key."""
        notes = [self.key_said] if self.key_said else []
        state, said, _ = await self.ensure_key(box, "AFTER THE CLOSE")
        if state == "put-back":
            notes.append(r"the close left base\doomkey without its CD key - put back from the library")
        elif state == "failed":
            notes.append(r"the close left base\doomkey without its CD key and the library's copy "
                         rf"could NOT be put back ({said}) - the next DOOM 3 cell tries again "
                         r"before its launch")
        return "; ".join(notes)

    async def put_back_configs(self, box):
        """After EVERY cell (put_back_after_cell): the key as the library has it. This is the
        check that still runs when the cell raised, its launch failed or the game would not die,
        where run_one's after_close is never reached. (changed, what); raises - said by
        put_back_after_cell, never fatal - when the key could not be put back."""
        state, said, _ = await self.ensure_key(box, "AFTER THE CELL")
        if state == "failed":
            raise RuntimeError(said)
        if state == "put-back":
            return True, f"base\\doomkey: put back from the library after the cell - {said}"
        return False, r"base\doomkey: CD key intact"

    def stuck_at_menu(self, raw):
        """(status, note) when the log shows DOOM 3 at its menu with its start-up commands never
        run - "--- Common Initialization Complete ---" with no "GL_VENDOR:" line after it (+gfxInfo
        is the first start-up command the launcher gives, and a healthy run prints GL_VENDOR right
        after the warnings block) and no ERROR line (a refused start keeps its own status). None
        otherwise. run_one asks only once the log has been quiet for --stall-after."""
        raw = raw or ""
        i = raw.rfind(self.INIT_DONE)
        if i < 0 or "GL_VENDOR:" in raw[i:] or re.search(r"(?m)^ERROR:", raw):
            return None
        return self.STUCK_STATUS, (
            rf"DOOM 3 reached its menu ('{self.INIT_DONE}') and ran none of its start-up commands "
            rf"(no GL_VENDOR line from +gfxInfo) - what it does when {self.key_path} holds no CD "
            r"key; checked again after the close")

    def setargs(self, w, h, depth):
        return (f"+set r_mode -1 +set r_customWidth {w} +set r_customHeight {h} +set r_fullscreen 1 "
                f"+set r_swapInterval 0 +set com_machineSpec {self.spec} +execMachineSpec")

    def launch_bat(self, w, h, depth, env):
        lines = ["@echo off"]
        for k, v in env.items():
            lines.append(f"set {k}={v}")
        lines += [
            f'cd /d "{self.root}"',
            (f'{self.exe} +set fs_basepath "{self.root}" +set fs_savepath "{self.root}" +set logFile 2 '
             f'{self.setargs(w, h, depth)}{cvar_args(getattr(self, "cvars", None))} +gfxInfo +timedemo demo1 usecache'),
        ]
        return "\r\n".join(lines) + "\r\n"

    async def stage_exe(self, box):
        """DOOM3_V5.exe is made ON THE BOX from that box's own stock DOOM3.exe
        (doom3_v5patch.patch refuses anything but the stock 1.3 or 1.3.1 bytes), read
        back and md5-checked - id's binary never leaves the box or enters git."""
        if self.exe.lower() == "doom3.exe":
            return
        import hashlib
        import doom3_v5patch as p
        dest = rf"{self.root}\{self.exe}"
        have = await box.download(dest)
        done = (p.PATCHED_MD5, getattr(p, "PATCHED_131_MD5", None))
        if have and hashlib.md5(have).hexdigest() in done:
            return
        out = p.patch(await box.download(rf"{self.root}\DOOM3.exe"))
        await box.upload(dest, out)
        have = await box.download(dest)
        if not have or hashlib.md5(have).hexdigest() != hashlib.md5(out).hexdigest():
            raise RetroProtocolError(f"{dest}: the patched exe did not land intact")

    async def prepare(self, box, w, h, depth, env):
        # The CD key first, so a refused cell costs nothing. A DOOM 3 still running (a cell that
        # raised, a game that would not die) is closed before the check - with DOOM 3's own
        # allowance - so nothing can rewrite base\doomkey between the check and the launch.
        await graceful_kill(box, self.proc, wait_s=self.close_allowance_s)
        self.key_said = ""
        state, said, by_shape = await self.ensure_key(box, "BEFORE THE LAUNCH")
        if state == "failed":
            raise CellRefused("cd-key-invalid", (
                f"{self.key_path} holds no valid CD key and the library's copy could not be put "
                f"back - not launched (DOOM 3 would sit at its menu without running its start-up "
                f"commands): {said}"))
        if state == "put-back":
            self.key_said = (r"base\doomkey had no valid CD key before the launch - put back "
                             r"from the library")
        if by_shape:      # said on the row too: a key of the right shape may still be another one
            self.key_said = "; ".join(n for n in (
                self.key_said, rf"base\doomkey checked BY SHAPE ONLY before the launch - {by_shape}") if n)
        await self.stage_exe(box)
        await box.upload(rf"{self.root}\base\config.spec", self.SPEC_MARKER)
        await box.upload(self.bat, self.launch_bat(w, h, depth, env))
        await box.exec_(f'cmd /c del /f /q "{self.log}"')

    async def start(self, box):
        await box.text(f"LAUNCH {self.bat}")

    DOOM3_FPS_RE = re.compile(r"(\d+)\s+frames rendered in\s+([\d.]+)\s+seconds\s*=\s*([\d.]+)\s*fps", re.I)
    FATAL_RE = re.compile(r"(?im)^.*(?:ERROR:|does not support the necessary features).*$")

    def parse(self, raw):
        m = None
        for m in self.DOOM3_FPS_RE.finditer(raw):
            pass
        if not m:
            return None
        return {"frames": int(m.group(1)), "seconds": float(m.group(2)), "avg_fps": float(m.group(3))}

    def verify_mode(self, raw, w, h, depth):
        """gfxInfo prints `MODE: <r_mode>, W x H fullscreen` from the mode the
        renderer really opened (its r_mode field shows 3 after execMachineSpec;
        the size is what counts), and `PIXELFORMAT: color(32-bits) ...`."""
        modes = re.findall(r"MODE:\s*-?\d+,\s*(\d+)\s*x\s*(\d+)", raw)
        if not modes:
            return "no gfxInfo 'MODE:' line in the log"
        mw, mh = map(int, modes[-1])
        if (mw, mh) != (w, h):
            return f"asked {w}x{h}, the demo ran at {mw}x{mh}"
        pf = re.findall(r"PIXELFORMAT:\s*color\((\d+)-bits\)", raw)
        if pf and int(pf[-1]) != depth:
            return f"asked {depth}-bit colour, the engine got {pf[-1]}-bit"
        return None

    def attribution(self, raw):
        out = {}
        for key, pat in (("gl_renderer", r"GL_RENDERER:\s*(.+)"), ("gl_vendor", r"GL_VENDOR:\s*(.+)"),
                         ("gl_version", r"GL_VERSION:\s*(.+)"), ("mode_line", r"(MODE:\s*.+)"),
                         ("pixelformat", r"(PIXELFORMAT:\s*.+)")):
            hits = re.findall(pat, raw)
            if hits:
                out[key] = hits[-1].strip()
        fatal = self.FATAL_RE.findall(raw)
        if fatal:
            out["fatal"] = fatal[-1].strip()[:200]
        return out

class Quake2:
    """Quake II 3.20, `timedemo 1` + `demomap demo1.dm2`.

    Runs through the 3dfx MiniGL (`3dfxgl.dll`, which is what the staged tree
    ships beside the exe) via ref_gl, so this measures the same Glide silicon
    through a different OpenGL front end than Quake III's full ICD.

    id Tech 2 has NO custom-resolution path: gl_mode indexes a fixed table, so
    a resolution outside it cannot be asked for at all.  1280x1024 in
    particular is absent - the table's 1280 entry is 1280x960 - which is a real
    engine limit, not a driver one, and is reported as such rather than being
    silently rounded.
    """

    tid = "quake2"
    name = "Quake II"
    engine = "quake2.exe (3.20)"
    proc = "quake2.exe"
    api = "opengl-minigl"
    # The demo the timedemo plays (baseq2\pak0.pak's demos\), and the map it must load. demo_map None:
    # not checked, as before 2026-12-24 - demo1.dm2 is every existing Quake II row. TITLES "quake2d2"
    # (2026-12-24, the ICD PGO step's out-of-sample cells) plays demo2.dm2, whose map is waste2
    # ("Pumping Station 1"); demo1.dm2 is base2 ("Installation"). verify_mode refuses a row whose log
    # says the timedemo loaded another map, so a demo name the box does not have cannot pass as demo1.
    demo = "demo1.dm2"
    demo_map = None

    # id Tech 2's fixed mode table.
    MODES = {(320, 240): 0, (400, 300): 1, (512, 384): 2, (640, 480): 3,
             (800, 600): 4, (960, 720): 5, (1024, 768): 6, (1152, 864): 7,
             (1280, 960): 8, (1600, 1200): 9}

    def __init__(self, root=r"C:\Games\Quake2Complete"):
        self.root = root
        self.log = rf"{root}\baseq2\qconsole.log"
        self.cfg = rf"{root}\baseq2\bench.cfg"
        self.bat = rf"{root}\V56KBENCH.BAT"

    def supports(self, w, h, depth):
        if (w, h) not in self.MODES:
            return (f"id Tech 2 has no {w}x{h} mode - gl_mode is a fixed table "
                    f"({', '.join(f'{a}x{b}' for a, b in sorted(self.MODES))})")
        return None

    def bench_cfg(self):
        return "\r\n".join([
            '// generated per run by v56k_bench.py',
            'set cl_maxfps "1000"',
            'set gl_swapinterval "0"',
            'set gl_picmip "0"',
            'set gl_finish "0"',
            'set timedemo "1"',
            # getattr: a caller may hand bench_cfg a bare namespace (test_q2_bench_nextserver.py does)
            f'demomap {getattr(self, "demo", Quake2.demo)}',
            # Clean exit after the demo (see Quake3.bench_cfg): killserver
            # first so the timedemo line is printed by the disconnect.
            # AFTER demomap, not before: retail 3.20's SV_Map resets
            # nextserver to "" for a map name without '+', so a value set
            # first was wiped by the demomap itself and only the default
            # "killserver" ran - Quake II then sat at the console until the
            # runner force-killed it, on every cell, and on our h5 Glide
            # every force-kill left the display driver a stale per-PID slot
            # (measured on .124, 2026-09-25). SV_Map defers the rest of the
            # buffer (Cbuf_CopyToDefer), so this runs once the demo loads.
            'set nextserver "killserver; quit"',
            '',
        ])

    def launch_bat(self, w, h, depth, env):
        mode = self.MODES[(w, h)]
        lines = ["@echo off"]
        for k, v in env.items():
            lines.append(f'set {k}={v}')
        lines += [
            f'cd /d "{self.root}"',
            (f'quake2.exe +set basedir "{self.root}" +set vid_ref gl '
             f'+set gl_driver {self.gl_driver} +set gl_mode {mode} '
             f'+set gl_bitdepth {16 if depth < 32 else 32} '
             f'+set vid_fullscreen 1 +set logfile 2 +exec bench.cfg'),
        ]
        return "\r\n".join(lines) + "\r\n"

    # The AmigaMerlin ICD straight from system32, by name - the same route
    # Quake III takes. The game-local 3dfxgl.dll is whatever the library
    # ships (the stock V1/V2 MiniGL, which cannot drive a VSA-100 and drops
    # the engine to ref_soft at 320x240) or a hand-placed ICD copy that the
    # next GAMESYNC restores away; neither is a stable thing to measure.
    gl_driver = "3dfxogl"

    @property
    def gl_load_name(self):
        """The name the engine hands LoadLibrary (title_driver_paths): it loads the
        driver by name, not through opengl32 and the OpenGLDrivers registration."""
        return self.gl_driver

    def fleetres_cfg(self, w, h, depth):
        """The launch line's +set decides the renderer: Quake II applies it
        after config.cfg and BEFORE VID_Init, and runs autoexec.cfg - which
        execs this file last - only after the renderer is loaded. Written per
        run with the same values the command line carries, so nothing changes
        and the renderer is built once.

        Until the library fix of 2026-12-20 that last claim was false at every
        mode but 1024x768: the staged autoexec also set gl_mode "6", this file
        then set the run's mode back, and the changed cvar made Quake II load
        the whole renderer a second time - at the run's mode and driver, so
        every timedemo still measured what its row says
        (docs/evidence/2026-12-20-q2-renderer-once)."""
        return "\r\n".join([
            '// written per run by v56k_bench.py - the launcher rewrites this',
            '// file at every start, so overwriting it is harmless.',
            f'set gl_mode "{self.MODES[(w, h)]}"',
            f'set gl_bitdepth "{16 if depth < 32 else 32}"',
            f'set gl_driver "{self.gl_driver}"',
            'set vid_ref "gl"',
            'set vid_fullscreen "1"',
            '',
        ])

    def verify_mode(self, raw, w, h, depth):
        """None when the LAST renderer init ran at w x h and depth, else why."""
        modes = re.findall(r"setting mode \d+:\s*(\d+)\s+(\d+)", raw)
        if not modes:
            return "no 'setting mode' line in the log"
        mw, mh = map(int, modes[-1])
        if (mw, mh) != (w, h):
            return f"asked {w}x{h}, the timedemo ran at {mw}x{mh}"
        bits = re.findall(r"using gl_bitdepth of (\d+)", raw)
        want = 16 if depth < 32 else 32
        if bits and int(bits[-1]) != want:
            return f"asked {want}-bit, ran at {bits[-1]}-bit"
        demo_map = getattr(self, "demo_map", None)
        if demo_map:
            # CL_PrepRefresh prints "Map: <name>\r" as the demo's level loads (qconsole.log, logfile 2);
            # on .124 it follows the level name's own line ("\x02Installation\r\nMap: base2\r"), and a
            # line its \r ended is taken too
            maps = re.findall(r"(?m)(?:^|\r)Map: ([A-Za-z0-9_/]+)", raw)
            if not maps:
                return f"asked {self.demo} (map {demo_map}), and the log names no map it loaded"
            if maps[-1].lower() != demo_map:
                return f"asked {self.demo} (map {demo_map}), the timedemo played map {maps[-1]}"
        return None

    async def prepare(self, box, w, h, depth, env):
        if not getattr(self, "local_glide", False):
            await _stage_local_glide(box, self.root, False)   # never a stray copy
        await box.upload(rf"{self.root}\baseq2\fleetres.cfg",
                         self.fleetres_cfg(w, h, depth))
        # `gl_driver 3dfxgl` loads whatever file sits beside quake2.exe under
        # that name. The staged library ships the real 3dfx MiniGL (142,848 B);
        # the driver-install sweep on .124 replaced it with a copy of the
        # AmigaMerlin ICD (2,646,009 B). Label the row by what is actually
        # loaded, measured at prepare time, not by what the class assumed.
        # The label is EVIDENCE, never a default. Twice on .124 this probe came
        # back empty and the row kept the class default "opengl-minigl" - the
        # specific name of a driver the cell did not run on - while its own
        # gl_renderer said "Mesa Glide v0.63", which no MiniGL can report.
        await self.identify(box)
        await box.upload(self.cfg, self.bench_cfg())
        await box.upload(self.bat, self.launch_bat(w, h, depth, env))
        await box.exec_(f'cmd /c del /f /q "{self.log}"')

    async def identify(self, box):
        """Measure which 3dfxgl.dll sits beside quake2.exe, ONCE. The runner
        calls this before the matrix is keyed, so the resume key, the row and
        the label all agree; prepare() only falls back to it."""
        if getattr(self, "_identified", False):
            return
        self._identified = True
        if self.gl_driver == "3dfxogl":
            self.api = "opengl-icd"
            self.engine = "quake2.exe (3.20; gl_driver 3dfxogl = the AmigaMerlin ICD in system32)"
            return
        size = ""
        for _ in range(3):
            out = await box.exec_(rf'cmd /c for %I in ("{self.root}\3dfxgl.dll") do @echo %~zI')
            size = (out.strip().splitlines() or [""])[-1].strip()
            if size.isdigit():
                break
            await asyncio.sleep(2)
        if size == "2646009":
            self.api, self.engine = "opengl-icd-gamelocal", "quake2.exe (3.20; game-local 3dfxgl.dll = AmigaMerlin ICD copy)"
        elif size == "142848":
            self.api, self.engine = "opengl-minigl", "quake2.exe (3.20; 3dfx MiniGL 3dfxgl.dll)"
        elif size.isdigit():
            self.api, self.engine = f"opengl-3dfxgl-{size}B", f"quake2.exe (3.20; 3dfxgl.dll {size} B, unidentified)"
        else:
            self.api, self.engine = "opengl-3dfxgl-unmeasured", "quake2.exe (3.20; 3dfxgl.dll size probe returned nothing)"

    async def start(self, box):
        await box.text(f"LAUNCH {self.bat}")

    def parse(self, raw):
        m = None
        for m in FPS_RE.finditer(raw):
            pass
        if not m:
            return None
        return {"frames": int(m.group(1)), "seconds": float(m.group(2)),
                "avg_fps": float(m.group(3))}

    def attribution(self, raw):
        out = {}
        for key, pat in (("gl_renderer", r"GL_RENDERER:\s*(.+)"),
                         ("gl_vendor", r"GL_VENDOR:\s*(.+)"),
                         ("mode_line", r"(MODE:\s*.+|setting mode \d+:.*)")):
            hits = re.findall(pat, raw)
            if hits:
                out[key] = hits[-1].strip()
        # Quake II renders the world in ONE pass when the ICD advertises
        # GL_SGIS_multitexture and in TWO otherwise - +63..71 % on one VSA-100.
        # voodoo-cleanroom 0.1.75 advertises it by default, so a row must say
        # which path it measured; the engine's own log line is the evidence.
        mt = re.findall(r"\.\.\.(using GL_SGIS_multitexture|GL_SGIS_multitexture not found)", raw)
        if mt:
            out["notes"] = ("world single-pass (GL_SGIS_multitexture)" if mt[-1].startswith("using")
                            else "world two-pass (no GL_SGIS_multitexture)")
        return out


class GLQuake:
    """GLQuake, `timedemo demo1`.

    The oldest OpenGL path on the box and the one closest to a pure 3dfx MiniGL
    workload.  CLAUDE.md records that GLQuake refuses to go above 1280x960, so
    1600x1200 is declared unsupported here rather than measured and blamed on
    the card.
    """

    tid = "glquake"
    name = "GLQuake"
    engine = "GLQUAKE.EXE"
    proc = "glquake.exe"
    api = "opengl-minigl"

    def __init__(self, root=r"C:\Games\Quake1"):
        self.root = root
        self.log = rf"{root}\id1\qconsole.log"
        self.cfg = rf"{root}\id1\bench.cfg"
        self.bat = rf"{root}\V56KBENCH.BAT"

    def supports(self, w, h, depth):
        if w > 1280 or h > 1024:
            return "GLQuake refuses modes above 1280x960 (measured, CLAUDE.md)"
        return None

    def bench_cfg(self):
        return "\r\n".join(['host_maxfps "1000"', 'timedemo demo1', ''])

    def launch_bat(self, w, h, depth, env):
        lines = ["@echo off"]
        for k, v in env.items():
            lines.append(f'set {k}={v}')
        lines += [
            f'cd /d "{self.root}"',
            (f'GLQUAKE.EXE -width {w} -height {h} -bpp {depth} -fullscreen '
             f'-condebug +exec bench.cfg'),
        ]
        return "\r\n".join(lines) + "\r\n"

    async def prepare(self, box, w, h, depth, env):
        await box.upload(self.cfg, self.bench_cfg())
        await box.upload(self.bat, self.launch_bat(w, h, depth, env))
        await box.exec_(f'cmd /c del /f /q "{self.log}"')

    async def start(self, box):
        await box.text(f"LAUNCH {self.bat}")

    def parse(self, raw):
        m = None
        for m in FPS_RE.finditer(raw):
            pass
        if not m:
            return None
        return {"frames": int(m.group(1)), "seconds": float(m.group(2)),
                "avg_fps": float(m.group(3))}

    def attribution(self, raw):
        out = {}
        for key, pat in (("gl_renderer", r"GL_RENDERER:\s*(.+)"),
                         ("gl_vendor", r"GL_VENDOR:\s*(.+)")):
            hits = re.findall(pat, raw)
            if hits:
                out[key] = hits[-1].strip()
        return out


def glide2_depth_refusal(api, depth):
    """UE1's GlideDrv is Glide 2.x: it has no 32-bit framebuffer, takes a 32-bit request and renders
    16-bit. Measured on UT 436: every "32-bit" GlideDrv row matched its 16-bit twin to within noise
    (57.82 vs 56.01 ...). The reason to refuse such a cell, or None."""
    if api == "glide" and depth >= 32:
        return "GlideDrv is Glide 2.x: no 32-bit framebuffer - a 32-bit request renders 16-bit"
    return None


# --------------------------------------------------------------------------- #
# g2on3: the Glide 3 a UE1 GlideDrv cell really runs on (2026-12-22)
# --------------------------------------------------------------------------- #
# UE1's GlideDrv (UT 436, Unreal Gold, Deus Ex) binds glide2x.dll by name, and on .124 that is
# system32's copy: our g2on3 (md5 2902ff25; fork voidsstr/retro3dfx-glide, branch
# retro3dfx-g2on3, 79983c9). g2on3 imports only KERNEL32 and msvcrt and loads its Glide 3 BY
# FULL PATH (glide2x/g2on3/g2on3.c, g3_open): the file FX_G2ON3_GLIDE3 names when it is set and
# not empty (that file or nothing), else glide3x.dll beside itself, else the system directory.
# It never looks in the game's folder. So a glide3x.dll staged in System\ beside the exe runs
# only when FX_G2ON3_GLIDE3 names it - every "+ours" UE1 cell before this ran system32's Glide 3
# (0.94g d2c099dc on .124) under a row that named the staged candidate: the 094i gate's UE1
# rows, COPYPLAN's UT row and ue1prof2 among them.
#
# g2on3 says what it did in the file FX_G2ON3_LOG names (g2log: fopen "a" at its first line,
# every line flushed; a folder that does not exist gives no log, silently), and "g2on3 <ver>
# over <path>" is the line it writes once it HAS loaded a Glide 3 - <path> being the file it
# handed LoadLibrary. Every UE1 Glide cell sets that log (Unreal1.g2on3_plan), deletes it before
# the run and reads it back after the close (Unreal1.glide_load_check): a cell whose log is
# missing, or names another Glide 3, fails on its row and is never filed under the candidate.
# Loading is not drawing: g2on3 also writes one line per grSstWinOpen with the context the Glide
# 3 handed back (00000000: no window). A game that never opened a Glide window, or whose last
# open failed, did not run its timedemo through that Glide 3 - UE1 then falls back to its
# software renderer and still prints an average - so that cell is not verified either.
G2ON3_LOG_NAME = "V56KG2ON3.LOG"   # in the title's System\ (always there): one log per cell
G2ON3_OVER_RE = re.compile(r"(?m)^g2on3 (\S+) over (.+?)[ \t\r]*$")            # g3_load
G2ON3_NOT_FOUND_RE = re.compile(r"(?m)^glide3x\.dll NOT FOUND[^\r\n]*")        # g3_open found none
G2ON3_MISSING_RE = re.compile(                                                 # g3_load refused it
    r"(?m)^(.+?): (\d+) Glide 3 entry point\(s\) missing - refusing to run on it")
G2ON3_REFUSED_RE = re.compile(r"(?m)^REFUSED (.+?) \(refusal #\d+\)")          # g2_unsupported
G2ON3_PER_CALL_RE = re.compile(r"(?m)^.*(?:LOD/aspect out of range|ITRGB_DELTA0 drawn as iterated RGB)")
G2ON3_OPEN_RE = re.compile(r"(?m)^grSstWinOpen\([^\r\n]*\) -> ctx ([0-9A-Fa-f]+)[ \t\r]*$")  # grSstWinOpen
# The names g2on3 reads, as a cell's --env may set them. Both are used by path on the box:
# prepare() deletes the log, the check reads the log and hashes the Glide 3 after the run.
# The Glide 3 must end in .dll: LoadLibrary adds .dll to a name with no extension, so any other
# value is a file the check would hash while g2on3 loaded another. The log needs an extension
# (a name without one is most often a folder).
G2ON3_ENV_NAMES = ("FX_G2ON3_LOG", "FX_G2ON3_GLIDE3")
_G2ON3_PATH_BAD = frozenset('*?"%^&|<>()')     # a wildcard, or a character cmd acts on
# The game's own log names the Glide 2 it bound: "Found Glide: 2.60.00.0415 g2on3 0.1 (glide3
# 3.10.00.40404)" is g2on3; "Found Glide: 2.70 1.00.01.0106GXP" is AmigaMerlin's glide2x, which
# the H8 A/B arm stages beside the exe (perf_1220/ue1_timedemo/stage_glide2.py) - a game that
# binds it never loads g2on3, so there is no g2on3 log to read.
GLIDE2_BANNER_RE = re.compile(r"Found Glide:[ \t]*([^\r\n]*)")
G2ON3_FAILS = ("driver-mismatch", "driver-unverified")


def _winpath_key(path):
    """A Windows path for comparison: trimmed, unquoted, backslashes, case-folded."""
    return str(path or "").strip().strip('"').replace("/", "\\").casefold()


def _winpath_absolute(path):
    return bool(re.match(r"^(?:[A-Za-z]:\\|\\\\)", str(path or "").strip().replace("/", "\\")))


def cmd_env_value(env, name):
    """(spellings, value) of `name` in a launch batch's environment. cmd's names are
    case-insensitive - `set fx_g2on3_log=...` sets FX_G2ON3_LOG - and the batch writes the
    cell's names in order, so the LAST spelling's value is the one the game gets. spellings: the
    keys that spell `name` ([] and None when nothing sets it)."""
    keys = [k for k in (env or {}) if str(k).upper() == name.upper()]
    return keys, (env[keys[-1]] if keys else None)


def g2on3_value_problem(name, value):
    """Why `value` cannot be a cell's `name` (FX_G2ON3_LOG / FX_G2ON3_GLIDE3), or None when it
    can. A blank value can: `set NAME=` unsets the name. Anything else must name one file by an
    absolute path on a drive, because the bench uses it on the box: prepare() deletes the log
    with cmd's del, which under /q takes every file of a folder - or every match of a wildcard -
    without asking; the check reads the log and hashes the Glide 3 after the run, through the
    agent, which would resolve a relative path against its own folder while g2on3 resolves it
    against the game's System\\ (the batch cds there)."""
    v = str(value)
    if v == "":
        return None
    if v != v.strip():
        return "has white space at an end"
    if "/" in v:
        return "uses / - write the path with backslashes"
    bad = sorted(set(v) & _G2ON3_PATH_BAD)
    if bad:
        return f"holds {' '.join(bad)} - a wildcard, or a character cmd acts on"
    if not re.match(r"[A-Za-z]:\\", v):
        return "is not an absolute path on a drive (X:\\...)"
    if v.endswith("\\"):
        return "ends in \\ - that names a folder, not a file"
    if "\\\\" in v:
        return "has an empty folder name (\\\\)"
    if name.upper() == "FX_G2ON3_GLIDE3":
        if not v.casefold().endswith(".dll"):
            return "does not end in .dll"
    elif not re.search(r"\.[A-Za-z0-9]{1,8}$", v.rsplit("\\", 1)[-1]):
        return "has no file extension (.log) - a name without one is most often a folder"
    return None


def glide2_banner(raw):
    """The last "Found Glide:" text of a game log (the Glide 2 the game bound), None if none."""
    found = [b.strip() for b in GLIDE2_BANNER_RE.findall(raw or "")]
    return found[-1] if found and found[-1] else None


def g2on3_verdict(log_text, expected, banner=None, ours=False):
    """What one UE1 Glide cell's g2on3 log says about the Glide 3 the cell ran on.

    log_text: the log, None when there is none. expected: the full path g2on3 must name (the
    cell's FX_G2ON3_GLIDE3 when set, else system32's glide3x.dll, g2on3's default on .124).
    banner: the game log's last "Found Glide:" text, None when it printed none. ours: a "+ours"
    cell, whose candidate is reachable only through g2on3.

    -> {"status", "expected", "loaded", "version", "over", "opens", "ctx", "refused", "per_call",
        "banner", "why"}
    status: "ok" (it ran on `expected` and its last grSstWinOpen got a context); "driver-mismatch"
    (it did not: another file, or none); "driver-unverified" (nothing shows which Glide 3 ran, or
    that a Glide window was ever open on it); "not-g2on3" (a plain cell whose game bound another
    glide2x - nothing of g2on3's to judge; the row only says so). opens: how many grSstWinOpen
    lines; ctx: the last one's context (hex). REFUSED and per-call lines are listed, and fail
    nothing by themselves."""
    text = log_text or ""
    over = [(v, p.strip()) for v, p in G2ON3_OVER_RE.findall(text)]
    opens = G2ON3_OPEN_RE.findall(text)
    out = {"status": "ok", "expected": expected, "loaded": over[-1][1] if over else None,
           "version": over[-1][0] if over else None, "over": [p for _, p in over],
           "opens": len(opens), "ctx": opens[-1].lower() if opens else None,
           "refused": [m.strip() for m in G2ON3_REFUSED_RE.findall(text)],
           "per_call": len(G2ON3_PER_CALL_RE.findall(text)), "banner": banner, "why": ""}

    def done(status, why):
        out.update(status=status, why=why)
        return out

    other_glide2 = bool(banner) and "g2on3" not in banner.casefold()
    if other_glide2:
        if text.strip():
            return done("driver-unverified",
                        f"the game says it bound 'Found Glide: {banner}', yet g2on3 wrote a log - the "
                        f"two disagree")
        if ours:
            return done("driver-unverified",
                        f"the game bound 'Found Glide: {banner}', not g2on3 - whether it ran the "
                        f"staged Glide 3 is not known")
        return done("not-g2on3", f"the game bound 'Found Glide: {banner}', not g2on3: which Glide 3 "
                                 f"it runs is not checked here")
    if log_text is None:
        return done("driver-unverified", "g2on3 wrote no log"
                    + (" although the game says it bound g2on3" if banner else ""))
    nf = G2ON3_NOT_FOUND_RE.findall(text)
    if nf:
        return done("driver-mismatch", f"g2on3 loaded no Glide 3 ({nf[-1].strip()})")
    miss = G2ON3_MISSING_RE.findall(text)
    if miss:
        return done("driver-mismatch", f"g2on3 refused {miss[-1][0].strip()}: {miss[-1][1]} Glide 3 "
                                       f"entry point(s) missing - it ran on no Glide 3")
    if not over:
        return done("driver-unverified", "g2on3's log has no 'over' line - it never said it loaded "
                                         "a Glide 3" if text.strip() else "g2on3's log is empty")
    wrong = [p for p in out["over"] if _winpath_key(p) != _winpath_key(expected)]
    if wrong:
        return done("driver-mismatch", f"g2on3 ran over {wrong[-1]}, not {expected}")
    # loaded is not drawing: the game must have opened its Glide window on it
    if not opens:
        return done("driver-unverified",
                    f"g2on3 loaded {out['loaded']}, but the game never opened a Glide window through "
                    f"it (no grSstWinOpen in the log) - the run did not draw on that Glide 3")
    if int(opens[-1], 16) == 0:
        return done("driver-unverified",
                    f"the game's last grSstWinOpen on {out['loaded']} failed (ctx {opens[-1]}) - the run "
                    f"did not draw on that Glide 3")
    return out


def g2on3_line(g):
    """The run log's line for a verdict. Every one contains `glide3x.dll md5 <md5>` - the md5 read
    back from the box, never the title's claim - because a runner script greps the LAST such
    line of a cell's log (perf_1221/glide094i/run_gate.sh: `glide3x[^ ]* md5 [0-9a-f]*`), and
    this line comes after the title's claim line. Where nothing was read the word is UNREAD,
    NONE or UNVERIFIED, none of which starts with a hex digit: the script gets an empty md5
    instead of the claim."""
    md5 = (g.get("md5") or "")[:12] or "UNREAD"
    st = g["status"]
    if st == "ok":
        return (f"    g2on3 {g['version']} over {g['loaded']}: glide3x.dll md5 {md5} - the Glide 3 "
                f"this cell expected")
    if st == "driver-mismatch":
        return (f"    !!! DRIVER MISMATCH (g2on3): {g['why']} - NOT the expected {g['expected']}: "
                f"glide3x.dll md5 {md5 if g.get('loaded') else 'NONE'}")
    if st == "driver-unverified":
        return (f"    !!! GLIDE 3 NOT VERIFIED (g2on3): {g['why']} - the fps cannot be filed under "
                f"{g['expected']}: glide3x.dll md5 UNVERIFIED")
    return f"    (no g2on3 in this cell: {g['why']} - glide3x.dll md5 UNVERIFIED)"


def g2on3_note(g):
    """The row's note for a verdict (add_note)."""
    st = g["status"]
    if st == "ok":
        s = f"g2on3 {g['version']} ran over {g['loaded']} (md5 {g.get('md5') or '?'}), read from its log"
    elif st == "driver-mismatch":
        s = (f"DRIVER MISMATCH (g2on3): {g['why']}"
             + (f" (md5 {g['md5']})" if g.get("md5") else "") + f" - expected {g['expected']}")
    elif st == "driver-unverified":
        s = f"GLIDE 3 NOT VERIFIED (g2on3): {g['why']} - expected {g['expected']}"
    else:
        s = g["why"]
    if g.get("extra"):
        s += "; " + "; ".join(g["extra"])
    if g.get("refused"):
        names = sorted(set(g["refused"]))
        s += f"; g2on3 REFUSED {len(g['refused'])} call(s): {', '.join(names)[:160]}"
    if g.get("per_call"):
        s += (f"; g2on3 logged {g['per_call']} per-call line(s) during the run, each a flushed "
              f"write")
    return s


def apply_g2on3(row, g, set_status=True):
    """Put a g2on3 verdict on the row: the md5 of the Glide 3 g2on3 loaded, read back from the
    box, replaces the title's claim in glide3x_md5; the note says what ran. With set_status, a
    cell that did not run on the Glide 3 it expected - or cannot show which one it ran - is
    failed the way verify_driver fails one (driver-mismatch / driver-unverified), so its fps is
    never filed under the candidate. None: nothing to apply."""
    if not g:
        return
    # ok / mismatch: g2on3 named the file it loaded, so its md5 is what drew. An unverified
    # verdict keeps the title's claim - the status and the note say it is not a reading.
    if g["status"] in ("ok", "driver-mismatch") and re.fullmatch(r"[0-9a-f]{32}", g.get("md5") or ""):
        row["glide3x_md5"] = g["md5"]
    add_note(row, g2on3_note(g))
    if set_status and g["status"] in G2ON3_FAILS:
        row["status"] = g["status"]


class Unreal1:
    """Unreal Engine 1 (UT99 / Unreal Gold / Deus Ex), `-benchmark -seconds=N`.

    This is the family that matters most on a Voodoo, because it is the only
    one here with a NATIVE GLIDE render device: GlideDrv.GlideRenderDevice
    talks to glide2x/glide3x directly with no OpenGL in the path at all.  Each
    title is therefore registered twice, `<tid>:glide` and `<tid>:opengl`, so
    the same card can be measured through both APIs.

    The render device and resolution are patched into the game's OWN ini
    (backed up once, first touch) rather than supplied through `-ini=`: UE1
    expects a complete ini and the partial override template that shipped with
    the old harness is not one.

    NOTE on Unreal Gold: its staged System\\ carries a 1,310,720-byte
    glide2x.dll which is the nGlide WRAPPER, and game-local wins at load time -
    so on this box, the one with real Glide silicon, the staged library
    guarantees the card is bypassed.  --neutralize-wrappers renames it aside
    for the run.
    """

    api_devices = {
        "glide": "GlideDrv.GlideRenderDevice",
        "opengl": "OpenGLDrv.OpenGLRenderDevice",
        "d3d": "D3DDrv.D3DRenderDevice",
    }

    # `--ini Section:Key=Value` knobs (e.g. Engine.GameEngine:CacheSizeMegs=32,
    # GlideDrv.GlideRenderDevice:RefreshRate=100Hz). _patch_ini applies them and
    # records what each key held BEFORE the first override; the runner calls
    # restore_ini_overrides after every cell.
    supports_ini_overrides = True
    ini_overrides = None
    _ini_override_orig = None

    def __init__(self, tid, name, root, exe, ini, logname, mapname, api="glide",
                 seconds=60):
        # "<api>+ours" (e.g. glide+ours, 2026-12-21): the pinned h5 Glide (V56K_CLEANROOM_GLIDE)
        # staged in System\ beside the exe. On the OpenGL lane the registered ICD imports
        # glide3x.dll by name, and the loader searches the exe's folder before system32, so that
        # is the copy it would load (not read back per cell). GlideDrv is different: it binds
        # system32's glide2x.dll (g2on3 on .124), and g2on3 has NO glide3x.dll import - it loads
        # its Glide 3 by FULL PATH, FX_G2ON3_GLIDE3 or else beside itself (system32), never from
        # the game's folder. Until 2026-12-22 this comment said the staged file reached GlideDrv
        # through an import that resolves from the exe's folder; it never did, and every
        # glide+ours cell ran system32's Glide 3. A Glide cell now points g2on3 at the staged
        # file and reads g2on3's log after the run (g2on3_plan, glide_load_check). D3DDrv goes
        # through Direct3D: nothing on a d3d+ours cell is known to load the staged file. Every
        # lane without +ours deletes a stray System\glide3x.dll (_stage_glide).
        ours = str(api).endswith("+ours")
        api = str(api)[:-len("+ours")] if ours else api
        self.tid = f"{tid}:{api}{'+ours' if ours else ''}"
        self.name = name
        self.api = api
        self.local_glide = ours
        self.local_glide_dir = rf"{root}\System"
        self.engine = f"{exe} ({self.api_devices[api].split('.')[0]})"
        self.proc = exe
        self.root = root
        self.exe = exe
        self.ini = rf"{root}\System\{ini}"
        self.log = rf"{root}\System\{logname}"
        self.bat = rf"{root}\System\V56KBENCH.BAT"
        self.mapname = mapname
        self.seconds = seconds
        self.wrapper = rf"{root}\System\glide2x.dll"
        self.g2on3_log = rf"{root}\System\{G2ON3_LOG_NAME}"
        self._g2on3 = None        # this cell's g2on3 plan (prepare), read by glide_load_check

    def supports(self, w, h, depth):
        return None

    async def _stage_glide(self, box):
        """Our pinned Glide in System\\ for a +ours lane; on every other lane a stray
        copy is deleted, so a candidate never outlives its rows (unstage_local_glide)."""
        return await _stage_local_glide(box, self.local_glide_dir, self.local_glide)

    def g2on3_plan(self, env):
        """(launch environment, plan) for one cell.

        A GlideDrv cell gets FX_G2ON3_LOG = this title's per-cell log and, on "+ours",
        FX_G2ON3_GLIDE3 = the staged file - each only where the cell's --env does not set it: an
        explicit value wins, and a blank one is `set NAME=`, which UNSETS the name (g2on3 then
        takes its own default, system32). The --env names are matched as cmd matches them, case
        and all: `fx_g2on3_log` is FX_G2ON3_LOG (cmd_env_value). The plan says where the log is
        and which Glide 3 g2on3 must name. The OpenGL and D3D lanes have no g2on3 in their
        path: (env, None)."""
        if self.api != "glide":
            return env, None
        env = dict(env or {})
        add = {}
        log_keys, log_env = cmd_env_value(env, "FX_G2ON3_LOG")
        g3_keys, g3 = cmd_env_value(env, "FX_G2ON3_GLIDE3")
        if not log_keys:
            add["FX_G2ON3_LOG"] = self.g2on3_log
        if g3:
            expected = g3
        elif not g3_keys and self.local_glide:
            add["FX_G2ON3_GLIDE3"] = expected = title_driver_paths(self)[1]
        else:
            expected = VERSION_FILES["glide3x"]
        plan = {"log": log_env if log_keys else self.g2on3_log, "expected": expected,
                "log_from_env": bool(log_keys),
                "glide3_from_env": bool(g3_keys), "glide3_env": g3}
        return {**add, **env}, plan

    def g2on3_env_problems(self, env):
        """Why this cell's own FX_G2ON3_LOG / FX_G2ON3_GLIDE3 cannot be used ([] when they can):
        a value g2on3_value_problem refuses, or a name spelled twice. Always [] off the GlideDrv
        lane, where no g2on3 reads them and they pass through untouched. Asked by main() before
        anything reaches the box, and by prepare() before it deletes anything."""
        if self.api != "glide":
            return []
        out = []
        for name in G2ON3_ENV_NAMES:
            keys, _ = cmd_env_value(env, name)
            if len(keys) > 1:
                out.append(f"{name} is set {len(keys)} times ({', '.join(keys)}) - cmd's names are "
                           f"case-insensitive, so the cell must say it once")
            for k in keys:
                why = g2on3_value_problem(name, env[k])
                if why:
                    out.append(f"--env {k}={env[k]} {why}")
        return out

    def g2on3_env(self, env):
        """The launch batch's environment: the cell's, plus g2on3's (g2on3_plan)."""
        return self.g2on3_plan(env)[0]

    @property
    def glide3x_source(self):
        """How a GlideDrv cell's Glide 3 is chosen, for versions.json and the run log's claim
        line (collect_effective_drivers). None off the GlideDrv lane."""
        if self.api != "glide":
            return None
        return (("expected: g2on3 is pointed at the staged file (FX_G2ON3_GLIDE3)" if self.local_glide
                 else "expected: g2on3's own default, system32")
                + " unless a cell's --env sets FX_G2ON3_GLIDE3; every cell reads g2on3's log for "
                  "the file it really loaded")

    async def _g2on3_ready(self, box, env):
        """Before the launch (never inside the timed run): this cell's g2on3 plan, and its log
        deleted and PROVEN gone - g2on3 appends, so a leftover would read as this cell's lines.
        Raises, and the cell is not run, when the cell's own FX_G2ON3_* values cannot be used
        (g2on3_env_problems - asked before this step's first box call, so nothing is deleted;
        main() refuses the same values before the bench touches the box at all), when the log
        path is a FOLDER on the box (cmd's `del /q <folder>` empties it: the del is guarded, and
        nothing is deleted), when the log is still there, or when the agent cannot say.
        A blank FX_G2ON3_LOG in the cell's --env (unset: no log) is left to the check after the
        run, which fails the cell as unverified. The OpenGL and D3D lanes: no plan, no box call."""
        probs = self.g2on3_env_problems(env)
        if probs:
            self._g2on3 = None
            raise RetroProtocolError("g2on3: " + "; ".join(probs) + " - not run, nothing deleted")
        self._g2on3 = plan = self.g2on3_plan(env)[1]
        if plan is None or not plan["log"]:
            return
        log_ = plan["log"]
        out = await box.exec_(f'cmd /c if exist "{log_}\\*" (echo V56K-G2ON3-LOG-IS-A-FOLDER) '
                              f'else (del /f /q "{log_}")')
        if "V56K-G2ON3-LOG-IS-A-FOLDER" in (out or ""):
            raise RetroProtocolError(
                f"FX_G2ON3_LOG {log_} is a folder on the box, not a file - nothing deleted, not run")
        if await _IdTech3Bench._exists(box, log_):
            raise RetroProtocolError(
                f"{log_} is still there after del: g2on3 appends to it, so this cell's "
                f"lines could not be told from an earlier run's - not run")

    async def glide_load_check(self, box, outdir, stem, raw, claimed_md5="", reachable=True):
        """After the close (never inside the timed run): which Glide 3 this cell really ran on.

        Fetches g2on3's log (kept as <stem>-g2on3.txt beside the cell's game log), judges it
        against the cell's plan (g2on3_verdict, with the game log's "Found Glide:" banner) and
        reads back the md5 of the file g2on3 named. A log that cannot be read is a verdict
        (driver-unverified), never a guess. None off the GlideDrv lane."""
        plan = getattr(self, "_g2on3", None)
        if self.api != "glide" or plan is None:
            return None
        banner = glide2_banner(raw)
        g, why, saved = None, None, None
        if not plan["log"]:
            why = "FX_G2ON3_LOG is blank in this cell's --env (unset), so g2on3 wrote no log"
        elif not reachable:
            why = "the game could not be closed (taskkill timed out), so g2on3's log was not read"
        else:
            data = await box.download(plan["log"])
            if data is None:
                # Box.download answers None for a file that is not there AND for one the agent
                # could not read; only the first may be taken for "no log"
                try:
                    there = await _IdTech3Bench._exists(box, plan["log"])
                except RuntimeError as e:
                    there, why = None, f"no telling whether g2on3's log {plan['log']} exists ({e})"
                if there:
                    why = f"g2on3's log {plan['log']} is there but could not be read"
                if why is None:
                    g = g2on3_verdict(None, plan["expected"], banner, self.local_glide)
            else:
                saved = Path(outdir) / f"{stem}-g2on3.txt"
                saved.parent.mkdir(parents=True, exist_ok=True)
                saved.write_bytes(data)
                g = g2on3_verdict(data.decode("latin-1", "replace"), plan["expected"], banner,
                                  self.local_glide)
        if g is None:
            g = g2on3_verdict(None, plan["expected"], banner, self.local_glide)
            if g["status"] != "not-g2on3":
                g.update(status="driver-unverified", why=why)
        extra = []
        if g["status"] in ("ok", "driver-mismatch") and g["loaded"]:
            if not _winpath_absolute(g["loaded"]):
                if g["status"] == "ok":
                    g.update(status="driver-unverified",
                             why=f"g2on3 was handed a relative path ({g['loaded']}): which file "
                                 f"LoadLibrary found is not known")
            else:
                ident = await file_identity(box, g["loaded"])
                g["size"] = ident["size"]
                g["md5"] = "" if ident["md5"] == "-" else ident["md5"]
                if g["status"] == "ok" and not g["md5"]:
                    g.update(status="driver-unverified",
                             why=f"g2on3 ran over {g['loaded']}, but that file could not be read "
                                 f"back for its md5")
        claim = claimed_md5 or ""
        if g["status"] == "ok" and re.fullmatch(r"[0-9a-f]{32}", claim) and g.get("md5") != claim:
            if plan["glide3_from_env"]:
                how = plan["glide3_env"] or "blank, i.e. unset: g2on3's own default"
                extra.append(f"the cell's --env set FX_G2ON3_GLIDE3 ({how}): glide3x_md5 is the file "
                             f"g2on3 loaded, not the title's {claim[:12]}")
            else:
                extra.append(f"the title probe hashed {claim[:12]}; after the cell {g['loaded']} read "
                             f"{g['md5'][:12]} - the row carries the later reading")
        g.update(log=plan["log"], log_saved=str(saved) if saved else None, extra=extra,
                 log_from_env=plan["log_from_env"], glide3_from_env=plan["glide3_from_env"])
        return g

    async def identify(self, box):
        """The runner's once-per-title probe: stage before the sidecar hashes the
        title's drivers, so a +ours row names the Glide it ran (title_driver_paths)."""
        await self._stage_glide(box)

    async def _patch_ini(self, box, w, h, depth):
        raw = await box.download(self.ini)
        if raw is None:
            raise RetroProtocolError(f"cannot read {self.ini}")
        # Decoded the way the game wrote it - and checked BEFORE the backup, so
        # a damaged file never becomes the "staged state" we restore later.
        text, codec = ue1_text(self.ini, raw)
        # back up once so the box is recoverable to its staged state
        if await box.download(self.ini + ".v56kbak") is None:
            await box.upload(self.ini + ".v56kbak", raw)
        wanted = {
            "Engine.Engine": {"GameRenderDevice": self.api_devices[self.api]},
            "WinDrv.WindowsClient": {
                "FullscreenViewportX": str(w),
                "FullscreenViewportY": str(h),
                "FullscreenColorBits": str(depth),
                "StartupFullscreen": "True",
                "UseJoystick": "False",
            },
            self.api_devices[self.api].split(".")[0] + "."
            + self.api_devices[self.api].split(".")[1]: {"UseVSync": "False"},
        }
        if self.ini_overrides:
            # The originals are taken ONCE, before the first override: the
            # glide3x-fault path runs a cell twice, and a second capture would
            # record the knob itself as the value to restore.
            if self._ini_override_orig is None:
                self._ini_override_orig = {
                    sec: {k: ini_value(text, sec, k) for k in kv}
                    for sec, kv in self.ini_overrides.items()}
            for sec, kv in self.ini_overrides.items():
                wanted.setdefault(sec, {}).update(kv)
        out, section = [], None
        seen = {s: set() for s in wanted}
        seen_sections = set()
        skipping_dup = False
        for line in text.splitlines():
            st = line.strip()
            if st.startswith("[") and st.endswith("]"):
                section = st[1:-1]
                # A second copy of a section we manage (left by an earlier
                # append) is dropped wholesale: UE1 honours the first copy and
                # the duplicate only confuses the next reader.
                skipping_dup = section in wanted and section in seen_sections
                seen_sections.add(section)
                if skipping_dup:
                    continue
            elif skipping_dup:
                continue
            elif section in wanted:
                key = st.split("=", 1)[0].strip() if "=" in st else None
                # UE1 reads keys case-insensitively, so `cachesizemegs` must
                # REPLACE CacheSizeMegs - an exact match would append a second
                # key and leave which one wins to the engine.
                hit = next((k for k in wanted[section] if key and k.lower() == key.lower()), None)
                if hit is not None:
                    out.append(f"{hit}={wanted[section][hit]}")
                    seen[section].add(hit)
                    continue
            out.append(line)
        # A key the section did not carry is inserted INTO that section's first
        # copy, right under its header. Appending a fresh "[Section]" block at
        # the end is what left UnrealTournament.ini with two
        # [WinDrv.WindowsClient] sections on .124 - UE1 reads the first one and
        # the values in the second are silently inert.
        for sec, kv in wanted.items():
            missing = {k: v for k, v in kv.items() if k not in seen.get(sec, ())}
            if not missing:
                continue
            header = f"[{sec}]"
            if header in out:
                idx = out.index(header) + 1
                out[idx:idx] = [f"{k}={v}" for k, v in missing.items()]
            else:
                out.append(header)
                out += [f"{k}={v}" for k, v in missing.items()]
        await box.upload(self.ini, cfgtext.encode("\r\n".join(out) + "\r\n", codec))

    def launch_bat(self, env):
        lines = ["@echo off"]
        for k, v in self.g2on3_env(env).items():
            lines.append(f'set {k}={v}')
        lines += [
            rf'cd /d "{self.root}\System"',
            (f'{self.exe} {self.mapname}?quickstart=true -benchmark '
             f'-seconds={self.seconds} -nosound'),
        ]
        return "\r\n".join(lines) + "\r\n"

    async def restore_ini_overrides(self, box):
        """Put every --ini key back to what it held before the first override
        (a key that was absent is removed again), then READ IT BACK. Raises if
        the ini cannot be read or the read-back disagrees - the runner stops."""
        orig = self._ini_override_orig
        if not orig:
            return "ini knobs: none applied"
        raw = await box.download(self.ini)
        if raw is None:
            raise RetroProtocolError(f"cannot read {self.ini}")
        text, codec = ue1_text(self.ini, raw)
        text = ini_set_values(text, orig)
        await box.upload(self.ini, cfgtext.encode(
            text.replace("\r\n", "\n").replace("\n", "\r\n"), codec))
        back = await box.download(self.ini)
        got = cfgtext.decode(back)[0] if back is not None else ""
        wrong = [f"{sec}:{k}" for sec, kv in orig.items() for k, v in kv.items()
                 if ini_value(got, sec, k) != v]
        if wrong:
            raise RetroProtocolError("read back wrong for " + ", ".join(wrong))
        self._ini_override_orig = None
        return "ini knobs restored: " + " ".join(
            f"{sec}:{k}={'(absent)' if v is None else v}" for sec, kv in orig.items() for k, v in kv.items())

    async def prepare(self, box, w, h, depth, env):
        await self._stage_glide(box)
        await self._g2on3_ready(box, env)
        await self._patch_ini(box, w, h, depth)
        await box.upload(self.bat, self.launch_bat(env))
        await box.exec_(f'cmd /c del /f /q "{self.log}"')
        # UE1 writes System\Running.ini while a session is live and removes it
        # on a CLEAN exit. A benchmark harness kills the game, so the marker
        # survives and the NEXT launch stops on a modal "Unreal Tournament
        # Recovery Mode" dialog instead of starting - which looks exactly like
        # a launch failure, and leaves a 0-byte log with nothing to parse.
        # CLAUDE.md records this file surviving a full redeploy for the same
        # reason. Clearing it is part of preparing the run, not cleanup.
        await box.exec_(rf'cmd /c del /f /q "{self.root}\System\Running.ini"')

    async def start(self, box):
        await box.text(f"LAUNCH {self.bat}")

    def parse(self, raw):
        # UE1's -benchmark line shape varies by build; accept the usual ones and
        # keep the raw log either way so a miss is calibratable rather than lost.
        for pat in (r"Avg(?:erage)?(?:\s*FPS)?[:=\s]+([\d.]+)",
                    r"([\d.]+)\s*(?:average\s*)?fps",
                    r"Frames\D+(\d+)\D+Time\D+([\d.]+)"):
            m = re.search(pat, raw, re.I)
            if m and m.lastindex == 1:
                return {"avg_fps": float(m.group(1))}
            if m and m.lastindex == 2:
                fr, t = float(m.group(1)), float(m.group(2))
                if t > 0:
                    return {"frames": int(fr), "seconds": t,
                            "avg_fps": round(fr / t, 2)}
        return None

    def attribution(self, raw):
        out = {}
        m = re.findall(r"(?:Bound to|Initialized)\s+(\S*(?:Glide|OpenGL|D3D)\S*)",
                       raw, re.I)
        if m:
            out["gl_renderer"] = m[-1].strip()
        m = re.findall(r"(Resolution[^\r\n]*|Setting res[^\r\n]*)", raw, re.I)
        if m:
            out["mode_line"] = m[-1].strip()
        return out


class SeriousSam:
    r"""Serious Sam (Serious Engine 1): the first auto-demo, timed by the
    engine's own demo profiler.

    How the engine does it (Croteam's SE1 source, Sources/SeriousSam/
    SeriousSam.cpp + Sources/GameMP/Game.cpp): `+script <file>` is run in
    Init() BEFORE the first mode set, so a preset (sam_iVideoSetup) set there
    is applied by ApplyGLSettings ("Different than last, applying new
    preferences"). With no level on the command line Init() ends in
    StartNextDemo() - the attract loop - so no demo has to be started by hand;
    sam_strIntroLevel="" drops the intro fly-by from the head of that list,
    leaving Demos\auto-demo0001. dem_bProfile records every frame time, and
    when the demo finishes dem_strPostExec runs IN THAT SAME FRAME (CGame::
    GameRedrawView), before DoGame() starts the next demo and clears the frame
    times: ReportDemoProfile() prints "Originally recorded: N frames in S
    seconds => F FPS average." to SeriousSam.log, DumpDemoProfile() writes
    Temp\DemoProfile.lst, Quit() ends the game. THE STAGED TSE IS v1.05 and
    has no dem_strPostExec ("Identifier 'dem_strPostExec' is not declared",
    .124 2026-10-03) - it does not need one: a profiled demo prints that same
    report BY ITSELF the frame it finishes (CGame::GameRedrawView: "if demo has
    been finished - end profile"), then the attract loop plays the next demo
    and the runner closes the game. The engine prints nothing while a demo
    plays, so `up_re` tells the runner a quiet log after "Started playing
    demo" is a healthy run, not a hang - the first run on the box was killed
    as gl-init-hung exactly that way.

    Every one of those variables is PERSISTENT (Scripts\PersistentSymbols.ini,
    written at exit), so a run would leave the player's game on the bench's
    mode, preset, intro and swap interval: prepare() keeps the box's file and
    cleanup() puts it back, read back byte for byte.

    The first harness used `+exec` (SE1 knows +script; it logs "Unknown
    option") and a StartDemoPlay() the shell does not have, and set
    sam_bFullScreenActive / sam_bWaitForVSync (the shell names are
    sam_bFullScreen and gap_iSwapInterval) - it never ran on the box.

    api: "opengl" or "d3d" (sam_iGfxAPI 0/1), optionally "-speed", "-normal"
    or "-quality" to set sam_iVideoSetup 0/1/2 for the run; without one the
    box's own preset is measured.
    """

    proc = "SeriousSam.exe"
    PRESETS = {"speed": 0, "normal": 1, "quality": 2}
    # --cvar NAME=VAL: one more `NAME=VAL;` line in the run's +script (2026-12-28). Made for
    # gap_iRefreshRate (TSE's name; TFE's is gfx_iRefreshRate): the launcher persists the
    # desktop's rate (FR_SE1HZ, 100 Hz on .124's CRT), and at 1280x1024 / 1600x1200 the driver
    # offers no 100 Hz, so the engine's mode set failed (DISP_CHANGE_BADMODE) and it ran its
    # 640x480 recovery mode - refused as wrong-mode (verify_mode), never a number.
    takes_cvars = True
    up_re = r"Started playing demo"

    DEMO_FIRST = "auto-0000v56k.dem"     # sorts before auto-demo0001 in the engine's Demos\\Auto-*.dem scan

    def __init__(self, tid, name, root, api="opengl", demo=None):
        # "+ours" (e.g. opengl-quality+ours): the pinned h5 Glide (V56K_CLEANROOM_GLIDE) beside
        # Bin\\SeriousSam.exe for the run - it shadows system32's for the system ICD's import
        api_full = api or "opengl"
        api, _, ours = api_full.partition("+")
        if ours not in ("", "ours"):
            raise SystemExit(f"{tid}: the only suffix is +ours, not +{ours}")
        self.local_glide = ours == "ours"
        self.local_glide_dir = rf"{root}\Bin"        # beside SeriousSam.exe (title_driver_paths)
        base, _, preset = (api or "opengl").partition("-")
        if base not in ("opengl", "d3d"):
            raise SystemExit(f"{tid}: api must be opengl or d3d (optionally -speed/-normal/-quality), not {api!r}")
        if preset and preset not in self.PRESETS:
            raise SystemExit(f"{tid}: unknown preset {preset!r} - one of {sorted(self.PRESETS)}")
        self.tid = f"{tid}:{api_full}"
        self.name = name
        self.api = base
        self.preset = preset or None
        # demo=None: the attract loop's first demo, auto-demo0001. demo="auto-demoMP0001" etc.: that
        # demo is COPIED for the run as Demos\\auto-0000v56k.dem, which the engine's directory scan
        # (Demos\\Auto-*.dem, NTFS name order) puts first - the shell has no command to start a
        # named demo and SeriousSam.exe no +demo switch. The copy is deleted in cleanup(), and a
        # run whose "Started playing demo:" line names any other file is refused (verify_mode).
        self.demo = demo
        self.demo_copy = rf"{root}\Demos\{self.DEMO_FIRST}" if demo else None
        self.engine = (f"SeriousSam.exe ({base}, "
                       + (f"{preset} preset" if preset else "the box's own preset")
                       + (f"; Demos\\{demo}.dem played first as Demos\\{self.DEMO_FIRST}" if demo
                          else "; Demos\\auto-demo0001")
                       + ", dem_bProfile)")
        self.root = root
        self.log = rf"{root}\SeriousSam.log"
        self.cfg = rf"{root}\Scripts\v56kbench.ini"
        self.persist = rf"{root}\Scripts\PersistentSymbols.ini"
        self.profile = rf"{root}\Temp\DemoProfile.lst"
        self.bat = rf"{root}\V56KBENCH.BAT"
        self._persist_backup = None
        self._persist_saved = False

    def supports(self, w, h, depth):
        return None

    def bench_cfg(self, w, h, depth):
        api = {"opengl": 0, "d3d": 1}[self.api]
        lines = [
            '// generated per run by v56k_bench.py (Serious Engine 1 shell)',
            '// all of these are persistent: v56k_bench restores PersistentSymbols.ini',
            'sam_bAutoAdjustAudio=0;',
            f'sam_iGfxAPI={api};',
            'sam_bFullScreen=1;',
            f'sam_iScreenSizeI={w};',
            f'sam_iScreenSizeJ={h};',
            f'sam_iDisplayDepth={1 if depth < 32 else 2};',   # DD_16BIT / DD_32BIT
            'gap_iSwapInterval=0;',
            # the fleet launcher's line too (stage-fleetres.py ssam_startup_ini):
            # the First Encounter's own auto-adjust sets 0, which renders into
            # a WS_CHILD canvas Glide cannot take exclusively (2026-10-03)
            'ogl_bExclusive=1;',
        ]
        if self.preset:
            lines.append(f'sam_iVideoSetup={self.PRESETS[self.preset]};')
        for k, v in (getattr(self, "cvars", None) or {}).items():
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k) or not re.fullmatch(r"-?[0-9.]+|\"[^\"\r\n]*\"", v):
                raise SystemExit(f"{self.tid}: --cvar {k}={v}: a Serious Engine variable takes a number or a quoted string")
            lines.append(f'{k}={v};')
        lines += [
            'sam_bAutoPlayDemos=1;',
            'sam_strIntroLevel="";',
            'dem_bProfile=1;',
            'dem_iProfileRate=5;',
            'dem_bOnScreenDisplay=0;',
            'dem_strPostExec="ReportDemoProfile();DumpDemoProfile();Quit();";',
            '',
        ]
        return "\r\n".join(lines)

    def launch_bat(self, env):
        """The staged title is a DISC-MOUNT launcher: the fleet template mounts
        _disc\\<image>, waits for the drive letter, then starts the game. The
        first harness launched Bin\\SeriousSam.exe directly and got the CD
        check the library was staged to prevent - a harness fault that was
        first written up as a library one. So the bench launcher is generated
        from the SAME template and spec, with the bench's args and env and the
        resolution block replaced (v56kbench.ini pins the mode)."""
        import importlib.util, json as _json
        repo = Path(__file__).resolve().parents[2]
        from pathlib import PureWindowsPath
        spec_file = repo / "provisioning" / "discmount" / "specs" / f"{PureWindowsPath(self.root).name}-Play.json"
        gen = repo / "scripts" / "fleet" / "make-mount-launcher.py"
        if not spec_file.exists() or not gen.exists():
            raise RuntimeError(f"no disc-mount spec/generator for {self.root} ({spec_file.name})")
        spec = dict(_json.loads(spec_file.read_text()))
        spec["title"] = spec.get("title", self.name) + " - V56K bench"
        spec["fleetres_block"] = "rem (bench: the resolution comes from Scripts\\v56kbench.ini)"
        spec["prelaunch"] = "\r\n".join(f"set {k}={v}" for k, v in env.items()) or "rem (none)"
        v = dict(spec.get("vars", {}))
        v["GTITLE"] = v.get("GTITLE", self.name) + " - V56K bench"
        v["GAMEARGS"] = "+script Scripts\\v56kbench.ini"
        spec["vars"] = v
        mspec = importlib.util.spec_from_file_location("make_mount_launcher", gen)
        mod = importlib.util.module_from_spec(mspec); mspec.loader.exec_module(mod)
        return mod.crlf(mod.substitute(mod.load_template(mod.DEFAULT_TEMPLATE), spec))

    async def prepare(self, box, w, h, depth, env):
        # the player's settings first: nothing below may run without them kept
        self._persist_backup = await box.download(self.persist)
        self._persist_saved = True
        g = await _stage_local_glide(box, self.local_glide_dir, self.local_glide)
        if g and "OUR h5 glide3x" not in self.engine:
            self.engine = self.engine.rstrip(")") + f"; OUR h5 glide3x md5 {g} game-local in Bin)"
        if self.demo:
            src = rf"{self.root}\Demos\{self.demo}.dem"
            await box.exec_(f'cmd /c copy /Y "{src}" "{self.demo_copy}" < nul')
            sizes = {(it.get("name") or "").lower(): it.get("size")
                     for it in json.loads(await box.text(rf"DIRLIST {self.root}\Demos") or "[]")}
            if not sizes.get(self.DEMO_FIRST) or sizes.get(self.DEMO_FIRST) != sizes.get(f"{self.demo.lower()}.dem"):
                raise RetroProtocolError(f"{self.demo_copy}: the demo copy did not land "
                                         f"({sizes.get(self.DEMO_FIRST)} vs {sizes.get(self.demo.lower() + '.dem')} B)")
        await box.upload(self.cfg, self.bench_cfg(w, h, depth))
        await box.upload(self.bat, self.launch_bat(env))
        await box.exec_(f'cmd /c del /f /q "{self.log}" "{self.profile}" '
                        f'"{self.root}\\mount-error.txt" 2>nul & echo ok')

    async def cleanup(self, box):
        """Put the player's PersistentSymbols.ini back (the run's mode,
        preset, intro and swap interval were all persisted at exit) and read
        it back. A file that was absent before is removed again."""
        if not self._persist_saved:
            return "nothing kept - prepare() never ran"
        if self.demo_copy:
            await box.exec_(f'cmd /c del /f /q "{self.demo_copy}" 2>nul & echo ok')
            left = {(it.get("name") or "").lower()
                    for it in json.loads(await box.text(rf"DIRLIST {self.root}\Demos") or "[]")}
            if self.DEMO_FIRST in left:
                raise RuntimeError(f"{self.demo_copy}: still there after the run - the attract loop "
                                   f"would play {self.demo} first for the player")
        if self._persist_backup:
            await box.upload(self.persist, self._persist_backup)
            back = await box.download(self.persist)
            if back != self._persist_backup:
                raise RuntimeError(f"{self.persist}: restore did not read back - the player's "
                                   f"Serious Sam settings may be the bench's")
            what = f"PersistentSymbols.ini restored ({len(back)} B, read back)"
        else:
            await box.text(f"DELETE {self.persist}")
            what = "PersistentSymbols.ini removed again (it was absent before the run)"
        await box.exec_(f'cmd /c del /f /q "{self.cfg}" "{self.bat}" 2>nul & echo ok')
        self._persist_saved = False
        return what

    async def start(self, box):
        await box.text(f"LAUNCH {self.bat}")

    async def mount_error(self, box):
        """The template writes mount-error.txt when the mounter is missing or no
        drive appeared - two different failures it reports differently."""
        data = await box.download(rf"{self.root}\mount-error.txt")
        return data.decode("latin-1", "replace").strip()[:200] if data else None

    def parse(self, raw):
        """ReportDemoProfile()'s summary (CGame::DemoReportAnalyzedProfile):
            Originally recorded: N frames in S seconds =>  F FPS average.
        A bare "N fps" anywhere in the console log is NOT this number."""
        m = re.search(r"Originally recorded:\s*(\d+) frames in\s*([\d.]+) seconds\s*=>\s*([\d.]+) FPS average",
                      raw, re.I)
        if not m:
            return None
        out = {"avg_fps": float(m.group(3))}
        n = re.search(r"Without excessive peaks:\s*(\d+) frames in\s*([\d.]+) seconds\s*=>\s*([\d.]+) FPS average",
                      raw, re.I)
        if n:
            out["notes"] = (f"{m.group(1)} frames in {m.group(2)} s; without excessive peaks "
                            f"{n.group(3)} fps")
        return out

    def attribution(self, raw):
        """ApplyGLSettings prints "Detected: <vendor> - <renderer> - <version>";
        the bare "Vendor:" line earlier in the log is the CPU's (it read
        AuthenticAMD on .124). The mode is "Starting display mode: WxHxD"."""
        out = {}
        d = re.findall(r"Detected:\s*(.*?) - (.*?) - ([^\r\n]*)", raw)
        if d:
            out["gl_renderer"] = d[-1][1].strip()
        m = re.findall(r"Starting display mode:\s*([^\r\n]*)", raw)
        if m:
            out["mode_line"] = m[-1].strip()
        return out

    def verify_mode(self, raw, w, h, depth):
        """The engine falls back to a recovery mode when the requested one
        cannot be set ("Requested display mode could not be set!") - a number
        from that run belongs to the fallback, not to this cell."""
        if re.search(r"Requested display mode could not be set", raw):
            return "the engine could not set the requested mode and fell back to a recovery mode"
        played = re.findall(r"Started playing demo:\s*([^\r\n]+)", raw)
        if self.demo and played and not played[0].strip().lower().endswith(self.DEMO_FIRST):
            return f"the attract loop played {played[0].strip()} first, not {self.demo} (as {self.DEMO_FIRST})"
        if not self.demo and played and played[0].strip().lower().endswith(self.DEMO_FIRST):
            # 2026-12-24: a named-demo run's copy LEFT BEHIND - a bench cancelled (SIGINT) or killed at
            # v56k_aa_round's cell timeout never reaches cleanup() - is played before the title's own
            # first demo, so the row would time another demo (TSE's auto-demo0002 since serioussam2_d2)
            return (f"the attract loop played {played[0].strip()} first - a named-demo run's copy left in "
                    f"Demos (a bench cut off before its cleanup), not the title's own first demo")
        m = re.findall(r"Starting display mode:\s*(\d+)x(\d+)x(\d+)", raw)
        if not m:
            return None
        got = tuple(int(x) for x in m[-1])
        if got != (w, h, depth):
            return f"the engine started {got[0]}x{got[1]}x{got[2]}, not {w}x{h}x{depth}"
        return None


class _KeptFiles:
    """The keep-file put-back of the id Tech 3 titles - _IdTech3Bench's own functions, not a copy -
    for a title that is not id Tech 3. Every file in `kept_cfgs` is kept before the run (in a keep
    file on the box, read back) and put back byte for byte after it: from cleanup() right after the
    cell, and from the campaign loop after EVERY cell (put_back_after_cell), so a bench that dies
    mid-cell leaves the keep file and the next run restores from it. A file that was not there
    before the run is deleted again."""
    texcomp_cfg = None        # _say_kept asks for it; no title here has an id Tech 3 config
    kept_cfgs = ()
    _key = _IdTech3Bench.__dict__["_key"]
    _name = _IdTech3Bench.__dict__["_name"]
    _exists = _IdTech3Bench.__dict__["_exists"]
    _read = _IdTech3Bench.__dict__["_read"]
    _say_kept = _IdTech3Bench.__dict__["_say_kept"]
    _pins_said = _IdTech3Bench.__dict__["_pins_said"]
    keep_configs = _IdTech3Bench.__dict__["keep_configs"]
    put_back_configs = _IdTech3Bench.__dict__["put_back_configs"]
    _put_back_one = _IdTech3Bench.__dict__["_put_back_one"]
    cleanup = _IdTech3Bench.__dict__["cleanup"]


class UnrealGoldFlyby(_KeptFiles, Unreal1):
    """Unreal Gold 226 (Unreal + Return to Na Pali): the castle flyby, timed by the engine's own
    TimeDemo - the benchmark Unreal shipped with (2026-12-20, queue H8).

    `-benchmark -seconds=N` never exits on UE1 (see UT99Bench), so this title was never measured.
    Unreal keeps its 1998 benchmark in Engine.TimeDemo: `timedemo 1 0 <n>` swaps the intro path's
    first InterpolationPoint (tag Path, Position 0) for a TimeDemoInterpolationPoint, which logs
    `Cycle #k: F FPS (N frames, S seconds)` each time the camera passes it, and runs `exit` after
    cycle n. Given at launch through UE1's `-EXEC=<file>` (the launcher execs the file on the
    viewport once the map is up, before the first tick), the swap happens before the Intro game's
    0.05 s timer puts the camera on the path, so the flyby starts AT the timing point. No keypress,
    and the game closes itself cleanly - never WM_CLOSE, which drops UE1's GlideDrv into a
    windowed re-open that fails (perf_1219/library_b3). Proven under Wine on the software renderer
    on 2026-12-20 (evidence/perf_1220/ue1_timedemo): at 640x480 `Cycle #1: 535.0 FPS (10381 frames,
    19.40 seconds)`, `#2: 525.9 (10383, 19.74)`; at 1600x1200 `#1: 124.2 (6448, 51.91)`, `#2: 124.0
    (6437, 51.91)`; then appRequestExit(0) both times. Below 200 fps a cycle is a fixed 51.9 s of
    real time. Above it the engine advances game time by 5.0 ms a frame, whatever the real interval
    (10381 frames x 5.0 ms = 51.9 s; Deus Ex's intro shows the same, DeusExIntro). That last part is
    inferred from these numbers, which agree to three figures in both titles. Every rate a Voodoo
    reaches is below 200 fps, so each cycle is a ~52 s A/B sample: the 1998 flyby benchmark,
    measured as it was then.

    The map is always named on the command line. Started bare, Unreal Gold may open Return to Na
    Pali's intro (UPack.unr) instead, although the ini says LocalMap=Unreal.unr: its flyby has no
    `Path` point at Position 0, so TimeDemo never logs a cycle or exits. Measured under Wine on
    2026-12-20: the same bare command line opened Unreal.unr once and UPack.unr the next time.

    The row is the WARM cycles (2..n), frames over seconds: cycle 1 carries the texture uploads
    and rides in the notes with every other cycle.
    """

    # one cold cycle (the texture uploads), then two timed ones, which also repeat each other
    CYCLES = 3
    EXEC_FILE = "V56KTD.TXT"
    # The load, plus three ~52 s cycles: about three minutes. Past this budget the game is quit
    # through its console, never with WM_CLOSE.
    WAIT_MAX_S = 600
    CYCLE_RE = re.compile(r"Cycle #(\d+): ([\d.]+) FPS \((\d+) frames, ([\d.]+) seconds\)")

    def __init__(self, api="glide", cycles=None):
        super().__init__("unrealgold", "Unreal Gold", r"C:\Games\UnrealGold", "Unreal.exe",
                         "Unreal.ini", "Unreal.log", "Unreal.unr", api=api)
        self.cycles = int(cycles or self.CYCLES)
        self.engine = (f"Unreal.exe 226 ({self.api_devices[self.api].split('.')[0]}, "
                       f"castle flyby timedemo x{self.cycles})")
        self.exec_path = rf"{self.root}\System\{self.EXEC_FILE}"
        self.kept_cfgs = (self.exec_path,)       # the bench's own file: removed after the run
        self.closed_itself = None

    def supports(self, w, h, depth):
        return glide2_depth_refusal(self.api, depth)

    def launch_bat(self, env):
        lines = ["@echo off"] + [f"set {k}={v}" for k, v in self.g2on3_env(env).items()]
        lines += [rf'cd /d "{self.root}\System"',
                  f"{self.exe} {self.mapname} -nosound -EXEC={self.EXEC_FILE}"]
        return "\r\n".join(lines) + "\r\n"

    async def prepare(self, box, w, h, depth, env):
        await self._stage_glide(box)
        await self._g2on3_ready(box, env)
        await self.keep_configs(box)
        await self._patch_ini(box, w, h, depth)
        await box.upload(self.exec_path, f"timedemo 1 0 {self.cycles}\r\n".encode("ascii"))
        await box.upload(self.bat, self.launch_bat(env))
        await box.exec_(f'cmd /c del /f /q "{self.log}"')
        # a Running.ini left by a killed session makes the next launch stop at the
        # "Recovery Mode" dialog (Unreal1.prepare)
        await box.exec_(rf'cmd /c del /f /q "{self.root}\System\Running.ini"')

    async def start(self, box):
        # The game exits itself after the last cycle. UE1 holds its log open exclusively while it
        # runs, so the end is read off the process list; the runner's log poll then finds the log
        # UE1 flushed as it closed. A PROCLIST every 20 s is one small request to the XP agent.
        await box.text(f"LAUNCH {self.bat}")
        import v56k_diag
        t0 = time.time()
        await asyncio.sleep(30)
        while time.time() - t0 < self.WAIT_MAX_S:
            if await v56k_diag.process_alive(box, self.proc) is False:
                self.closed_itself = True
                return
            await asyncio.sleep(20)
        self.closed_itself = False
        await box.text("UIKEY TILDE")
        await asyncio.sleep(1.5)
        await box.text("UIKEY TEXT:exit")
        await asyncio.sleep(0.5)
        await box.text("UIKEY RETURN")
        await asyncio.sleep(10)

    def parse(self, raw):
        cyc = [(int(n), float(f), int(fr), float(s)) for n, f, fr, s in self.CYCLE_RE.findall(raw)]
        warm = [c for c in cyc if c[0] >= 2]
        if not warm:
            return None
        frames = sum(c[2] for c in warm)
        secs = sum(c[3] for c in warm)
        if secs <= 0:
            return None
        note = "castle flyby cycles " + ", ".join(
            f"#{n} {f:.2f}" + (" (cold)" if n == 1 else "") for n, f, _, _ in cyc)
        if len(cyc) < self.cycles:
            note += f" - only {len(cyc)} of {self.cycles} cycles logged"
        if self.closed_itself is False:
            note += (f"; the game did not close itself within {self.WAIT_MAX_S} s - "
                     f"quit through its console")
        return {"frames": frames, "seconds": round(secs, 2), "avg_fps": round(frames / secs, 2),
                "notes": note}

    def attribution(self, raw):
        return UT99Bench.attribution(self, raw)


class DeusExIntro(_KeptFiles, Unreal1):
    """Deus Ex 1.112fm: the opening cinematic (00_Intro), timed by the engine's own TimeDemo
    (2026-12-20, queue H8).

    `-benchmark` never exits on UE1, and Deus Ex ignores a map named on its command line - it always
    starts at DX.dx, the menu (measured under Wine 2026-12-20: `Command line: 00_Intro ...`, then
    `LoadMap: DX.dx`), and from the exec file (`-EXEC=`, as UnrealGoldFlyby) only an ENGINE command
    takes effect: `ShowIntro`, the player's own exec function, did nothing there, while `open
    00_Intro` loaded the intro at once. So the file starts the timedemo and then opens the intro. The
    console's TimeDemo logs a summary at every level change (`NotifyLevelChange` -> StopTimeDemo,
    StartTimeDemo), and skips frames over half a second (loading, precaching), so the intro's own
    summary is written the moment the cinematic hands over to the next map; the row is the summary
    with the most frames. Then F10, bound to `Exit` for the run only (User.ini is kept and put back
    byte for byte, _KeptFiles), closes the game through its own quit - never WM_CLOSE. UE1 holds
    its log open while it runs, so the wait before F10 is sized (INTRO_WAIT_S), not read.
    """

    EXEC_FILE = "V56KTD.TXT"
    # Under -nosound (every cell's) the intro is 133.6 s of real time below 200 fps: Wine 2026-12-20,
    # 1600x1200 `18615 frames rendered in 133.55 seconds` (139 fps). Above 200 fps it runs fast,
    # 5.0 ms of game time a frame: 640x480 `26717 frames rendered in 49.12 seconds` (544 fps),
    # and 26717 x 5.0 ms = 133.6 s. F10 goes in INTRO_WAIT_S after the launch. That covers start-up,
    # the intro's load, the 134 s intro and the menu's load, with margin for .124's disk. A press
    # before the intro ends loses the summary, so the cell fails loudly: it cannot report a short intro.
    INTRO_WAIT_S = 300
    SUM_RE = re.compile(r"(\d+) frames rendered in ([\d.]+) seconds\.\s*Min ([\d.]+) Max ([\d.]+) Avg ([\d.]+) fps")

    def __init__(self, api="glide"):
        super().__init__("deusex", "Deus Ex", r"C:\Games\DeusEx", "DeusEx.exe",
                         "DeusEx.ini", "DeusEx.log", "DX.dx", api=api)
        self.engine = f"DeusEx.exe 1.112fm ({self.api_devices[self.api].split('.')[0]}, 00_Intro timedemo)"
        self.exec_path = rf"{self.root}\System\{self.EXEC_FILE}"
        self.user_ini = rf"{self.root}\System\User.ini"
        # User.ini carries the run's F10=Exit; the exec file is the bench's own. Both are put back
        # (_KeptFiles), so F10 is the player's augmentation key again after every cell.
        self.kept_cfgs = (self.user_ini, self.exec_path)
        self.closed_itself = None

    def supports(self, w, h, depth):
        return glide2_depth_refusal(self.api, depth)

    def launch_bat(self, env):
        lines = ["@echo off"] + [f"set {k}={v}" for k, v in self.g2on3_env(env).items()]
        lines += [rf'cd /d "{self.root}\System"', f"{self.exe} -nosound -EXEC={self.EXEC_FILE}"]
        return "\r\n".join(lines) + "\r\n"

    async def prepare(self, box, w, h, depth, env):
        await self._stage_glide(box)
        await self._g2on3_ready(box, env)
        await self.keep_configs(box)
        await self._patch_ini(box, w, h, depth)
        raw = await self._read(box, self.user_ini)
        if raw is None:
            raise RetroProtocolError(f"{self.user_ini} is not there - the game makes it at its first "
                                     f"start; start Deus Ex once on this box, then re-run")
        txt, codec = ue1_text(self.user_ini, raw)
        # [^\r\n]*, not .*$: in a CRLF file .*$ swallows the \r
        new = re.sub(r"(?m)^F10=[^\r\n]*", "F10=Exit", txt, count=1)
        if "F10=Exit" not in new:
            new = new.replace("[Engine.Input]", "[Engine.Input]\r\nF10=Exit", 1)
        if "F10=Exit" not in new:
            raise RetroProtocolError(f"{self.user_ini}: no [Engine.Input] section to bind F10 in")
        if new != txt:
            data = cfgtext.encode(new, codec)
            await box.upload(self.user_ini, data)
            if await box.download(self.user_ini) != data:
                raise RetroProtocolError(f"{self.user_ini}: the F10=Exit bind did not read back")
        await box.upload(self.exec_path, b"timedemo 1\r\nopen 00_Intro\r\n")
        await box.upload(self.bat, self.launch_bat(env))
        await box.exec_(f'cmd /c del /f /q "{self.log}"')
        await box.exec_(rf'cmd /c del /f /q "{self.root}\System\Running.ini"')

    async def start(self, box):
        await box.text(f"LAUNCH {self.bat}")
        await asyncio.sleep(self.INTRO_WAIT_S)
        # F10 = Exit, the game's own quit (never WM_CLOSE: it drops UE1's GlideDrv into a windowed
        # re-open that fails). The log is held open while the game runs, so the exit is read off
        # the process list; a second press covers a first that landed during a load.
        import v56k_diag
        for _ in range(2):
            await box.text("UIKEY F10")
            for _ in range(6):
                await asyncio.sleep(10)
                if await v56k_diag.process_alive(box, self.proc) is False:
                    self.closed_itself = True
                    return
        self.closed_itself = False

    def parse(self, raw):
        best = None
        for m in self.SUM_RE.finditer(raw):
            frames = int(m.group(1))
            if frames >= 500 and (best is None or frames > best[0]):
                best = (frames, float(m.group(2)), float(m.group(5)), m.group(3), m.group(4))
        if not best:
            return None
        note = f"00_Intro min {best[3]} max {best[4]} fps"
        if self.closed_itself is False:
            note += "; F10 (Exit) did not close the game"
        return {"frames": best[0], "seconds": best[1], "avg_fps": best[2], "notes": note}

    def attribution(self, raw):
        return UT99Bench.attribution(self, raw)



def _ut(api):
    return Unreal1("ut", "Unreal Tournament", r"C:\Games\UnrealTournament436",
                   "UnrealTournament.exe", "UnrealTournament.ini",
                   "UnrealTournament.log", "DM-Morpheus", api=api)


def _ugold(api):
    # The castle flyby (UnrealGoldFlyby, 2026-12-20). The old cell - DmDeck16 with
    # `-benchmark -seconds=N` - never exited, so it never produced a row.
    return UnrealGoldFlyby(api)


def _deusex(api):
    # The opening cinematic under the console's TimeDemo (DeusExIntro, 2026-12-20). The old cell -
    # 00_Training with `-benchmark` - never exited, and Deus Ex ignores a map on its command line.
    return DeusExIntro(api)



DEMOS = Path(__file__).resolve().parent / "demos"   # UTbench.dem and wolfbench.dm_60, committed with the runner


class UT99Bench(Unreal1):
    def supports(self, w, h, depth):
        base = getattr(super(), "supports", None)
        why = base(w, h, depth) if callable(base) else None
        if why:
            return why
        return glide2_depth_refusal(self.api, depth)

    """Unreal Tournament 436 through the fleet's proven UTbench.dem route.

    UE1's `-benchmark -seconds=N` never exits on this build (measured: 100% CPU
    past two and a half minutes with the log locked), so the timedemo is driven
    the way `.claude/skills/driver-bench/run_bench.py` proved on 25 earlier
    fleet runs: bind F9 to `timedemo 1|demoplay UTbench.dem` and F10 to `Exit`,
    launch to the menu, press F9, wait for the demo, press F10. UE1 accepts a
    synthetic keystroke in exclusive fullscreen (id Tech 3 does not), and the
    CLEAN exit is what flushes the locked log and leaves no Running.ini behind.

    The summary line UE1 prints on a finished timedemo:
        N frames rendered in S seconds. Min A Max B Avg C fps.

    The render device is patched into UnrealTournament.ini by the parent class
    (glide -> GlideDrv, opengl -> OpenGLDrv over the AmigaMerlin ICD, d3d ->
    D3DDrv over its D3D HAL) together with FullscreenColorBits, so a 32-bit
    request reaches every device - and the log records what each device
    actually did with it. UE1's GlideDrv is expected to stay 16-bit whatever
    the ini says; that is a result to record, not a failure to hide.
    """

    demo = "UTbench.dem"

    # --engine-shot (2026-12-20, queue H7): ONE engine screenshot during the timed demo - UE1's
    # own `Shot`, which reads the frame back through the render device (GlideDrv: grLfbLock READ).
    # The only picture there is under live multi-chip AA, where vcrctl fbshot refuses to read; our
    # glide3x refuses that read lock too unless RETRO_GLIDE_AA_LFB_READ=1 is in the game's
    # environment (--env). F11 is UT's own bind for `Shot`; F9's default `SShot` sets the brightness
    # and FLUSHES the caches, which no measurement should carry. Taken SHOT_AT_S into the demo
    # (mid-demo at every AA level: 2937 frames took 55-117 s): the row carries a note saying so,
    # since a read-back plus a BMP write costs that run a frame or two.
    supports_engine_shot = True
    engine_shot = False
    SHOT_KEY = "F11"
    SHOT_AT_S = 25

    def __init__(self, api="glide"):
        super().__init__("ut99", "Unreal Tournament 436", r"C:\Games\UnrealTournament436",
                         "UnrealTournament.exe", "UnrealTournament.ini", "bench.log",
                         "DM-Gothic", api=api)
        self.engine = f"UnrealTournament.exe 436 ({self.api_devices[self.api].split('.')[0]}, UTbench.dem)"
        self.user_ini = rf"{self.root}\System\User.ini"
        self.demo_path = rf"{self.root}\System\{self.demo}"

    def launch_bat(self, env):
        lines = ["@echo off"] + [f'set {k}={v}' for k, v in self.g2on3_env(env).items()]
        lines += [rf'cd /d "{self.root}\System"',
                  f'{self.exe} -log=bench.log -nosound']
        return "\r\n".join(lines) + "\r\n"

    async def _ensure_binds(self, box):
        raw = await box.download(self.user_ini)
        if raw is None:
            raise RetroProtocolError(f"cannot read {self.user_ini}")
        txt, codec = ue1_text(self.user_ini, raw)
        # [^\r\n]*, not .*$: in a CRLF file .*$ swallows the \r
        new = re.sub(r"(?m)^F9=[^\r\n]*", f"F9=timedemo 1|demoplay {self.demo}", txt, count=1)
        new = re.sub(r"(?m)^F10=[^\r\n]*", "F10=Exit", new, count=1)
        if "F9=" not in new:
            new = new.replace("[Engine.Input]", f"[Engine.Input]\r\nF9=timedemo 1|demoplay {self.demo}\r\nF10=Exit", 1)
        if self.engine_shot:
            key = self.SHOT_KEY
            if re.search(rf"(?m)^{key}=", new):
                new = re.sub(rf"(?m)^{key}=[^\r\n]*", f"{key}=Shot", new, count=1)
            else:
                new = new.replace("[Engine.Input]", f"[Engine.Input]\r\n{key}=Shot", 1)
        if new != txt:
            await box.upload(self.user_ini, cfgtext.encode(new, codec))

    async def _stage_demo(self, box):
        chk = await box.exec_(f'cmd /c if exist "{self.demo_path}" (echo Y) else (echo N)')
        if "Y" not in chk:
            await box.upload(self.demo_path, (DEMOS / self.demo).read_bytes())

    async def _list_shots(self, box):
        st, out = await box.cmd(rf"DIRLIST {self.root}\System", timeout=60.0)
        if st != 0:
            return None
        try:
            names = [e.get("name", "") for e in json.loads(out)]
        except ValueError:
            return None
        return {n for n in names if re.fullmatch(r"(?i)shot\d+\.bmp", n)}

    async def prepare(self, box, w, h, depth, env):
        await self._stage_glide(box)
        await self._g2on3_ready(box, env)
        await self._patch_ini(box, w, h, depth)
        await self._ensure_binds(box)
        await self._stage_demo(box)
        self._shots_before = await self._list_shots(box) if self.engine_shot else None
        await box.upload(self.bat, self.launch_bat(env))
        await box.exec_(f'cmd /c del /f /q "{self.log}"')
        await box.exec_(rf'cmd /c del /f /q "{self.root}\System\Running.ini"')
        try:
            cfg = int(str(env.get("SSTH3_SLI_AA_CONFIGURATION", "0")) or 0)
        except ValueError:
            cfg = 0
        self.wait_s = self.demo_wait_s(w, h, cfg)

    # UE1 holds its -log file open EXCLUSIVELY while it runs (DOWNLOAD answers
    # "Cannot open file: error 32", measured 2026-09-30), so the demo's end
    # cannot be read live - the summary only lands when the game exits. F10 is
    # therefore sent after a wait sized from the demo's measured cost: 2937
    # frames took 68 s at 4x AA and 117 s at 8x AA, 1024x768x16, on the V5
    # 6000 (a fixed 105 s cut the 8x demo short twice). Generous on purpose: a
    # cut demo loses the row, a long wait only costs time.
    WAIT_BASE_S = 105
    WAIT_AA = {6: 1.6, 7: 1.6, 8: 2.6}

    def demo_wait_s(self, w, h, cfg):
        px = max(1.0, (w * h) / (1024 * 768))
        return int(min(600, self.WAIT_BASE_S * px * self.WAIT_AA.get(cfg, 1.0)))

    async def start(self, box):
        # The whole timedemo is driven here; the runner's log poll then finds
        # the bench.log UE1 flushes as it exits. ~20 s to the menu, F9, the
        # sized wait, F10. F10 (the Exit bind) was ignored twice after a demo
        # had ended (2026-09-30) while the console's `exit` worked at once, so a
        # game still running after F10 is quit through the console.
        await box.text(f"LAUNCH {self.bat}")
        await asyncio.sleep(24)
        await box.text("UIKEY F9")
        wait = getattr(self, "wait_s", self.WAIT_BASE_S)
        if self.engine_shot:
            at = min(self.SHOT_AT_S, wait // 2)
            await asyncio.sleep(at)
            await box.text(f"UIKEY {self.SHOT_KEY}")
            self._shot_at = at
            wait -= at
        await asyncio.sleep(wait)
        await box.text("UIKEY F10")
        await asyncio.sleep(8)
        import v56k_diag
        if await v56k_diag.process_alive(box, self.proc):
            await box.text("UIKEY TILDE")
            await asyncio.sleep(1.5)
            await box.text("UIKEY TEXT:exit")
            await asyncio.sleep(0.5)
            await box.text("UIKEY RETURN")
            await asyncio.sleep(8)

    async def artifacts(self, box, outdir, stem):
        """The shot this run took (--engine-shot): the newest Shot*.bmp that was not there before
        the launch, kept as <stem>-shot.png and then deleted from the box (it is ours; a player's
        screenshots are never touched). Returns the row's note - a missing shot says so."""
        if not self.engine_shot:
            return ""
        before = getattr(self, "_shots_before", None)
        after = await self._list_shots(box)
        if before is None or after is None:
            return "engine shot: UNKNOWN - the System folder could not be listed"
        new = sorted(after - before)
        if not new:
            return (f"engine shot: NONE written ({self.SHOT_KEY}=Shot pressed "
                    f"{getattr(self, '_shot_at', '?')} s into the demo)")
        name = new[-1]
        data = await box.download(rf"{self.root}\System\{name}")
        if not data or data[:2] != b"BM":
            return f"engine shot: {name} written but could not be read back"
        from PIL import Image
        outdir.mkdir(parents=True, exist_ok=True)
        tmp = outdir / f"{stem}-shot.bmp"
        tmp.write_bytes(data)
        im = Image.open(tmp)
        size = f"{im.width}x{im.height}"
        im.convert("RGB").save(outdir / f"{stem}-shot.png")
        im.close()
        tmp.unlink()
        for n in new:
            await box.cmd(rf"DELETE {self.root}\System\{n}", timeout=60.0)
        return (f"engine shot {stem}-shot.png ({name} {size}, {self.SHOT_KEY}=Shot "
                f"{getattr(self, '_shot_at', '?')} s into the demo - this run read a frame back)")

    def parse(self, raw):
        # UE1 prints a summary every time timedemo is toggled, so the log holds a
        # "3 frames rendered in 0.11 seconds ... Avg 25.62 fps" blip from the
        # toggle BEFORE the demo's own "2937 frames rendered in 44.19 seconds
        # ... Avg 66.44 fps" (measured 2026-09-16). The demo is the summary with
        # the most frames, and only a run of at least 500 frames counts.
        # Min and Max ride along in the row's notes: they are the stutter signal
        # (2026-12-05, "UT stutters once in a while") that an average hides.
        best = None
        for m in re.finditer(r"(\d+) frames rendered in ([\d.]+) seconds\.\s*Min ([\d.]+) Max ([\d.]+) Avg ([\d.]+) fps", raw):
            frames = int(m.group(1))
            if frames >= 500 and (best is None or frames > best[0]):
                best = (frames, float(m.group(2)), float(m.group(5)), m.group(3), m.group(4))
        if not best:
            return None
        return {"frames": best[0], "seconds": best[1], "avg_fps": best[2],
                "notes": f"UTbench min {best[3]} max {best[4]} fps"}

    def attribution(self, raw):
        out = {}
        m = re.findall(r"GL_RENDERER\)?:?\s*(.+)", raw)
        if m:
            out["gl_renderer"] = m[-1].strip()[:120]
        else:
            m = re.findall(r"(?:Bound to|Initialized)\s+(\S*(?:Glide|OpenGL|D3D)\S*)", raw, re.I)
            if m:
                out["gl_renderer"] = m[-1].strip()
        # what the device actually did with the requested depth
        m = re.findall(r"(?im)^.*(?:Glide|OpenGL|D3D|Direct3D).*\b(\d{2})[- ]?bit.*$", raw)
        if m:
            out["pixelformat"] = re.findall(r"(?im)^(.*(?:Glide|OpenGL|D3D|Direct3D).*\b\d{2}[- ]?bit.*)$", raw)[-1].strip()[:120]
        m = re.findall(r"(?im)^(.*(?:Resolution|Setting res|SetRes|Mode:).*)$", raw)
        if m:
            out["mode_line"] = m[-1].strip()[:120]
        # GlideDrv reports what Glide 2 sees of the board: on the V5 6000 via
        # AmigaMerlin's glide2x it is "Type=0, fbRam=27262976 ... nTexelfx=2
        # Sli=0" - one chip's worth, SLI flag clear. Worth keeping on the row.
        m = re.findall(r"(?im)^.*(Found Glide:.*|Glide info:.*)$", raw)
        if m:
            out["pixelformat"] = (out.get("pixelformat", "") + " | " + " ; ".join(x.strip() for x in m)).strip(" |")[:200]
        return out


class RTCW(_IdTech3Bench):
    takes_cvars = True
    """Return to Castle Wolfenstein multiplayer engine, `timedemo 1 +demo wolfbench`.

    id Tech 3 fork with NO `r_mode -1` branch (it renders 640x480 rather than
    erroring), so a real mode index is used and an off-table resolution is
    declared unsupported. The demo `wolfbench.dm_60` was recorded on this fleet
    for the driver-bench skill and is committed beside the runner. The saved
    wolfconfig forces `r_glDriver "gl/openglv5.dll"` (the file staged with the
    game), and the engine set r_glDriver back over a +set, so the config is
    patched to name the AmigaMerlin ICD by its registered name, `3dfxogl`, the
    same way Quake III loads it - backed up once, first touch. (That was
    GLW_StartOpenGL's Wicked3D override - see ignore_wicked - not cvar
    precedence: an ordinary +set beats the saved config here.)
    """

    tid = "rtcw"
    name = "Return to Castle Wolfenstein"
    engine = "WolfMP.exe (wolfbench.dm_60)"
    proc = "WolfMP.exe"
    api = "opengl-icd"
    MODES = {(320, 240): 0, (400, 300): 1, (512, 384): 2, (640, 480): 3, (800, 600): 4,
             (960, 720): 5, (1024, 768): 6, (1152, 864): 7, (1280, 1024): 8, (1600, 1200): 9}

    def __init__(self, root=r"C:\Games\ReturnToCastleWolfenstein", api="amigamerlin"):
        # "amigamerlin" -> the registered 3dfxogl ICD (Mesa 6.3), the same file
        # Quake III measures; "openglv5" -> the 3dfx-era OpenGL ICD staged with
        # the game in gl\ (GL_VENDOR METABYTE/WICKED3D, GL_VERSION 1.1) - a
        # second driver's number on the same card, labelled as such.
        self.api = {"amigamerlin": "opengl-icd", "openglv5": "opengl-3dfx-openglv5"}.get(api, api)
        self.gldriver = {"amigamerlin": "3dfxogl", "openglv5": "gl/openglv5.dll"}.get(api, api)
        self.tid = "rtcw" if api == "amigamerlin" else f"rtcw:{api}"
        self.engine = f"WolfMP.exe (wolfbench.dm_60, r_glDriver {self.gldriver})"
        self.root = root
        self.log = rf"{root}\main\rtcwconsole.log"
        self.bat = rf"{root}\V56KBENCH.BAT"
        self.demo_path = rf"{root}\main\demos\wolfbench.dm_60"
        self.cfgs = (rf"{root}\main\wolfconfig_mp.cfg", rf"{root}\main\wolfconfig.cfg")
        # WolfMP.exe's own config (fs_homepath is the root): it holds the box's
        # r_ext_compressed_textures - "1" since 2026-12-15, and WolfMP.exe's own
        # default is "1" as well - and the engine rewrites it once it is up. A
        # `+set` beats it on this engine (measured on .240: `+set r_mode -1` ran
        # at mode -1 over a wolfconfig_mp.cfg and fleetres.cfg saying 7). Both
        # configs are kept and put back after every run: the engine writes the
        # MP one, _pin_gldriver both (prepare() pins the driver again before
        # every launch). Rows run trilinear (texmode_pin): see the id Tech 3
        # section.
        self.texcomp_cfg = self.cfgs[0]
        self.texcomp_default = "1"
        self.texmode_pin = TRILINEAR
        self.kept_cfgs = self.cfgs


    @property
    def gl_load_name(self):
        """What WolfMP.exe 1.4 hands LoadLibrary on a 3dfx card (title_driver_paths). It never
        honours r_glDriver there (RTCWCleanroom): r_glIgnoreWicked3D 0 loads gl/openglv5.dll by
        name (the Wicked3D lanes), 1 loads "opengl32" - every other lane draws with the
        REGISTERED ICD, which is why verify_driver refuses an AmigaMerlin row when that is ours."""
        return "gl/openglv5.dll" if self.gldriver == "gl/openglv5.dll" else "opengl32"
    def supports(self, w, h, depth):
        if (w, h) not in self.MODES:
            return (f"RtCW's id Tech 3 fork has no r_mode -1 and no {w}x{h} entry "
                    f"in its mode table (1280x1024, not 1280x960)")
        return None

    @property
    def ignore_wicked(self):
        """RtCW 1.4's GLW_StartOpenGL: while the cvar r_glIgnoreWicked3D (default
        0, ARCHIVE|LATCH) is 0 and a 3dfx card is present, it LoadLibrary's
        gl/openglv5.dll (then gl/openglv3.dll) and Cvar_Sets r_glDriver to
        whichever loads - overriding the command line and every config. That
        is the "something sets it back" of 2026-09-16, read out of WolfMP.exe
        (0x477ff6) on 2026-09-25: until then every RtCW row asked for another
        ICD had run on Wicked3D (the runner's GL_VENDOR check relabelled them).
        1 lets r_glDriver stand; the Wicked3D lane keeps 0."""
        return 0 if self.gldriver == "gl/openglv5.dll" else 1

    def launch_bat(self, w, h, depth, env):
        mode = self.MODES[(w, h)]
        zbits = 24 if depth >= 32 else 16
        lines = ["@echo off"] + [f'set {k}={v}' for k, v in env.items()]
        lines += [f'cd /d "{self.root}"',
                  (f'{self.proc} +set fs_basepath "{self.root}" +set fs_homepath "{self.root}" '
                   f'+set logfile 2 +set r_glIgnoreWicked3D {self.ignore_wicked} '
                   f'+set r_glDriver {self.gldriver} +set r_mode {mode} +set r_fullscreen 1 '
                   f'+set r_colorbits {depth} +set r_texturebits {self.texbits(depth)} +set r_depthbits {zbits} '
                   f'+set r_picmip 0 {self.pin_args()} '
                   f'+set r_swapInterval 0 +set com_maxfps 0 +set sv_pure 0 '
                   f'+set s_initsound 0{self.knob_args()} '
                   f'+set timedemo 1 +demo wolfbench')]
        return "\r\n".join(lines) + "\r\n"

    async def _pin_gldriver(self, box):
        """r_glDriver is CVAR_LATCH|ARCHIVE. Measured 2026-09-16: with no
        wolfconfig on disk and `+set r_glDriver 3dfxogl` on the command line the
        engine still loaded the game's staged gl/openglv5.dll (GL_VENDOR
        METABYTE/WICKED3D - the 3dfx-era ICD) and logged "r_glDriver will be
        changed upon restarting": something exec'd after the +set set it back.
        So the value goes into every config the engine reads - patched where
        the file exists, CREATED where it does not - and the runner's
        attribution records which library actually loaded either way."""
        for cfg in self.cfgs:
            raw = await box.download(cfg)
            if raw is None:
                await box.upload(cfg, (f'seta r_glDriver "{self.gldriver}"\r\n'
                                       f'seta r_glIgnoreWicked3D "{self.ignore_wicked}"\r\n').encode("latin-1"))
                continue
            txt = raw.decode("latin-1")
            if re.search(r'(?im)^seta?\s+r_glDriver\s+', txt):
                new = re.sub(r'(?im)^(seta?\s+r_glDriver\s+)"[^"]*"', rf'\g<1>"{self.gldriver}"', txt)
            else:
                new = txt.rstrip("\r\n") + f'\r\nseta r_glDriver "{self.gldriver}"\r\n'
            if re.search(r'(?im)^seta?\s+r_glIgnoreWicked3D\s+', new):
                new = re.sub(r'(?im)^(seta?\s+r_glIgnoreWicked3D\s+)"[^"]*"',
                             rf'\g<1>"{self.ignore_wicked}"', new)
            else:
                new = new.rstrip("\r\n") + f'\r\nseta r_glIgnoreWicked3D "{self.ignore_wicked}"\r\n'
            if new != txt:
                if await box.download(cfg + ".v56kbak") is None:
                    await box.upload(cfg + ".v56kbak", raw)
                await box.upload(cfg, new.encode("latin-1"))

    async def prepare(self, box, w, h, depth, env):
        await self.keep_configs(box)      # the box's own configs first, before any run
        chk = await box.exec_(f'cmd /c if exist "{self.demo_path}" (echo Y) else (echo N)')
        if "Y" not in chk:
            await box.exec_(rf'cmd /c if not exist "{self.root}\main\demos" mkdir "{self.root}\main\demos"')
            await box.upload(self.demo_path, (DEMOS / "wolfbench.dm_60").read_bytes())
        await self._pin_gldriver(box)
        # A game-local glide3x.dll shadows system32's for every ICD this engine
        # loads, so a copy left by an all-ours cell would silently turn the
        # next AmigaMerlin or our-ICD row into an all-ours one. Only the
        # all-ours lane keeps (re-stages) it.
        await _stage_local_glide(box, self.root, getattr(self, "local_glide", False))
        await box.upload(self.bat, self.launch_bat(w, h, depth, env))
        await box.exec_(f'cmd /c del /f /q "{self.log}"')

    def verify_driver(self, raw):
        """r_glDriver is CVAR_LATCH: pinning 3dfxogl does not take on the FIRST
        launch after a change (measured 2026-09-16 - the config read 3dfxogl yet
        R_Init loaded the game-staged gl/openglv5.dll and only latched the
        change). Retiring the wrong ICD to force a fallback WEDGED the box (the
        agent died on a fullscreen GL-init error, 2026-09-16), so instead the
        runner READS BACK which ICD actually loaded and says so, rather than
        forcing it blind. Returns (ok, note): ok is False when the loaded
        GL_VENDOR does not match the driver this cell asked for."""
        vends = re.findall(r"(?im)^GL_VENDOR:\s*(.+)$", raw)
        rends = re.findall(r"(?im)^GL_RENDERER:\s*(.+)$", raw)
        vend = vends[-1].strip() if vends else ""
        rend = rends[-1].strip() if rends else ""
        if not vend and not rend:
            return True, ""
        is_wicked = "wicked" in vend.lower() or "metabyte" in vend.lower()
        is_mesa = "mesa" in rend.lower() or "brian paul" in vend.lower()
        if self.api == "opengl-3dfx-openglv5":
            if is_wicked:
                return True, ""
            return False, f"driver-mismatch: asked for gl/openglv5.dll (Wicked3D), engine loaded GL_VENDOR '{vend[:40]}' / '{rend[:40]}'"
        # AmigaMerlin: a POSITIVE match. "not Wicked3D" would pass a GDI Generic
        # software fallback as if it were the ICD.
        # our ICD is Mesa too: with r_glIgnoreWicked3D 1 RtCW reaches the SYSTEM
        # ICD, which may be ours - that is not an AmigaMerlin row
        ours = cleanroom_tag_in_log(raw)
        if is_mesa and not ours:
            return True, ""
        got = ("gl/openglv5.dll (Wicked3D)" if is_wicked else
               f"our voodoo-cleanroom {ours} ICD ('{rend[:40]}') as the system ICD" if ours
               else f"GL_VENDOR '{vend[:40]}' / '{rend[:40]}'")
        return False, f"driver-mismatch: asked for {self.gldriver} (the Mesa ICD), engine loaded {got}"

    async def start(self, box):
        await box.text(f"LAUNCH {self.bat}")

    def parse(self, raw):
        m = None
        for m in FPS_RE.finditer(raw):
            pass
        if not m:
            return None
        return {"frames": int(m.group(1)), "seconds": float(m.group(2)), "avg_fps": float(m.group(3))}

    def attribution(self, raw):
        out = {}
        for key, pat in (("gl_renderer", r"GL_RENDERER:\s*(.+)"), ("gl_vendor", r"GL_VENDOR:\s*(.+)"),
                         ("mode_line", r"(MODE:\s*.+)"), ("pixelformat", r"(PIXELFORMAT:\s*.+)")):
            hits = re.findall(pat, raw)
            if hits:
                out[key] = hits[-1].strip()
        out.update(texture_attribution(raw))
        return out


class CS16:
    """Counter-Strike 1.6 (GoldSrc; the staged BC Romania build 4554 with the
    BCShield anti-cheat), `+timedemo cs16_bench` on de_dust.

    What the driver-bench skill learned the hard way, carried over:
    - GoldSrc IGNORES -w/-h for the fullscreen mode: it takes
      HKCU\\Software\\Valve\\Half-Life\\Settings ScreenWidth/ScreenHeight/
      ScreenBPP. So the mode is written there per cell and READ BACK - a
      REGWRITE "OK" is not evidence (CLAUDE.md, registry.c:284).
    - -condebug writes qconsole.log to the CS ROOT (the working dir), not
      cstrike\\.
    - BCShield blocks `timerefresh`, so a pre-recorded demo + `+timedemo` is
      the only automatable fps path; `record`/`stop`/`quit`/`wait` are allowed.
    - The engine prints "-1 frames 1.000 seconds -1.000 fps" priming lines
      while a demo loads; FPS_RE cannot match a negative count, so only the
      real result line is taken.

    The demo is recorded ONCE per box by `_ensure_demo()` - in the SOFTWARE
    renderer, windowed, so recording never touches the 3dfx card - from a
    listen server whose cstrike\\listenserver.cfg joins a team, walks the
    player round the map and records it. The .dem is kept in demos/ and
    uploaded to every later box, so every row plays the same frames.
    """

    tid = "cs16"
    name = "Counter-Strike 1.6"
    engine = "hl.exe (GoldSrc build 4554, cs16_bench.dem on de_dust)"
    proc = "hl.exe"
    api = "opengl-icd"
    DEMO = "cs16_bench"
    SETTINGS = r"Software\Valve\Half-Life\Settings"
    # GoldSrc prints no GL_RENDERER line on its own; these mark "the demo is
    # playing", after which a quiet log means rendering, not a hang.
    up_re = r"(?i)playing demo|demo from|timedemo|de_dust|GL_RENDERER"

    def __init__(self, root=r"C:\Games\CounterStrike16", local_glide=False):
        self.root = root
        # cs16:allours (2026-12-21): the pinned h5 Glide (V56K_CLEANROOM_GLIDE) beside hl.exe. The
        # registered ICD (system32) imports glide3x.dll, and that import resolves from the exe's
        # folder first - so the candidate draws with nothing in system32 changed. The plain lane
        # deletes a stray copy.
        self.local_glide = local_glide
        self.local_glide_dir = root
        if local_glide:
            self.tid = "cs16:allours"
        self.log = rf"{root}\qconsole.log"
        self.bat = rf"{root}\V56KBENCH.BAT"
        self.recbat = rf"{root}\V56KREC.BAT"
        self.demo_path = rf"{root}\cstrike\{self.DEMO}.dem"
        self.lscfg = rf"{root}\cstrike\listenserver.cfg"

    def supports(self, w, h, depth):
        return None     # GoldSrc takes any mode the driver lists

    def launch_bat(self, w, h, depth, env):
        # MESA_FORCE_SSE=1: the AmigaMerlin ICD is Mesa-based and, at
        # wglCreateContext, runs Mesa's SSE-exception probe - a deliberate
        # divps by zero it expects its unhandled-exception filter to swallow.
        # GoldSrc's own handler catches the trap first and shuts the engine
        # down, so without this every GL launch on the V5 dies before the
        # first frame (caught under ntsd on .124, 2026-09-23).
        lines = ["@echo off", "set MESA_FORCE_SSE=1"]
        for k, v in env.items():
            lines.append(f"set {k}={v}")
        lines += [
            f'cd /d "{self.root}"',
            (f"hl.exe -game cstrike -gl -full -w {w} -h {h} -condebug -noipx -nojoy "
             f"+fps_max 999 +gl_vsync 0 +timedemo {self.DEMO}"),
        ]
        return "\r\n".join(lines) + "\r\n"

    @staticmethod
    def record_cfg():
        """listenserver.cfg that records the benchmark demo. `wait` defers the
        rest of the buffer one frame; nested aliases keep the command buffer
        small (a flat 2,000-line wait chain overflows it)."""
        w10 = ";".join(["wait"] * 10)
        w100 = ";".join(["w10"] * 10)
        return "\r\n".join([
            "// generated by v56k_bench.py CS16._ensure_demo - deleted after recording",
            f'alias w10 "{w10}"',
            f'alias w100 "{w100}"',
            "w100", "chooseteam", "w10;w10", "menuselect 5", "w10;w10", "menuselect 5",
            "w100;w100;w100",                      # spawn
            f"record {CS16.DEMO}",
            "+forward", "w100;w100", "-forward",
            "+right", "w10;w10;w10;w10", "-right",
            "+forward", "w100;w100", "-forward",
            "+left", "w10;w10;w10;w10;w10;w10", "-left",
            "+forward", "w100;w100;w100", "-forward",
            "+right", "w10;w10;w10", "-right",
            "+forward", "w100;w100", "-forward",
            "stop",
            "w100;w100",                           # flush - else "Corrupt demo file"
            "quit",
            "",
        ])

    async def _demo_size(self, box):
        out = await box.exec_(rf'cmd /c for %I in ("{self.demo_path}") do @echo %~zI')
        s = (out.strip().splitlines() or [""])[-1].strip()
        return int(s) if s.isdigit() else 0

    async def _ensure_demo(self, box):
        if await self._demo_size(box) > 20000:
            return
        local = DEMOS / f"{self.DEMO}.dem"
        if local.exists():
            await box.upload(self.demo_path, local.read_bytes())
            if await self._demo_size(box) > 20000:
                return
        # Record it: software renderer, windowed - never touches the card.
        await box.upload(self.lscfg, self.record_cfg())
        await box.upload(self.recbat, "\r\n".join([
            "@echo off", f'cd /d "{self.root}"',
            ("hl.exe -game cstrike -soft -window -w 640 -h 480 -noipx -nojoy "
             "+sv_lan 1 +maxplayers 2 +mp_freezetime 0 +map de_dust"), ""]))
        await box.exec_(f'cmd /c del /f /q "{self.demo_path}" 2>nul')
        await box.text(f"LAUNCH {self.recbat}")
        t0 = time.time()
        await asyncio.sleep(20)
        while time.time() - t0 < 300:
            out = await box.exec_('cmd /c tasklist /fi "imagename eq hl.exe" /nh')
            if "hl.exe" not in out.lower():
                break
            await asyncio.sleep(10)
        await graceful_kill(box, "hl.exe")
        await box.exec_(f'cmd /c del /f /q "{self.lscfg}" 2>nul')
        size = await self._demo_size(box)
        if size <= 20000:
            raise RetroProtocolError(f"recording {self.DEMO}.dem failed ({size} B)")
        data = await box.download(self.demo_path)
        if data:
            DEMOS.mkdir(exist_ok=True)
            local.write_bytes(data)

    async def identify(self, box):
        """Which OpenGL driver will hl.exe load? A game-local opengl32.dll wins
        over the registered ICD; label by what is really there."""
        await _stage_local_glide(box, self.local_glide_dir, self.local_glide)
        if getattr(self, "_identified", False):
            return
        self._identified = True
        out = await box.exec_(rf'cmd /c for %I in ("{self.root}\opengl32.dll") do @echo %~zI')
        size = (out.strip().splitlines() or [""])[-1].strip()
        if size.isdigit() and size != "0":
            self.api = f"opengl-gamelocal-{size}B"
            self.engine += f"; game-local opengl32.dll {size} B"
        else:
            self.api = "opengl-icd"
            self.engine += "; system opengl32 -> registered ICD"
        await self._ensure_demo(box)

    async def _set_mode(self, box, w, h, depth):
        for name, val in (("ScreenWidth", w), ("ScreenHeight", h), ("ScreenBPP", depth),
                          ("EngineModeW", w), ("EngineModeH", h), ("EngineModeBPP", depth),
                          ("ScreenWindowed", 0), ("EngineModeWindowed", 0)):
            await box.text(f"REGWRITE HKCU {self.SETTINGS} {name} REG_DWORD {val}")
        got = json.loads(await box.text(f"REGREAD HKCU {self.SETTINGS}"))
        vals = {v["name"]: v["data"] for v in got.get("values", [])}
        if (vals.get("ScreenWidth"), vals.get("ScreenHeight"), vals.get("ScreenBPP")) != (w, h, depth):
            raise RetroProtocolError(f"GoldSrc mode did not stick: {vals}")

    async def prepare(self, box, w, h, depth, env):
        await self.identify(box)
        await self._set_mode(box, w, h, depth)
        await box.upload(self.bat, self.launch_bat(w, h, depth, env))
        await box.exec_(f'cmd /c del /f /q "{self.log}" "{self.root}\\cstrike\\qconsole.log" 2>nul')

    async def start(self, box):
        await box.text(f"LAUNCH {self.bat}")

    def parse(self, raw):
        m = None
        for m in FPS_RE.finditer(raw):
            pass
        if not m or float(m.group(3)) <= 0:
            return None
        return {"frames": int(m.group(1)), "seconds": float(m.group(2)),
                "avg_fps": float(m.group(3))}

    def attribution(self, raw):
        out = {}
        for key, pat in (("gl_renderer", r"GL_RENDERER:\s*(.+)"),
                         ("gl_vendor", r"GL_VENDOR:\s*(.+)")):
            hits = re.findall(pat, raw)
            if hits:
                out[key] = hits[-1].strip()
        return out


# --------------------------------------------------------------------------- #
# the clean-room lane: OUR MesaFX ICD (voodoo-cleanroom), game-local
# --------------------------------------------------------------------------- #

# Roadmap 17.1 Step 1: our ICD over AmigaMerlin's own Glide + display driver,
# loaded by name from beside the game's exe - nothing in system32 changes, so
# removing one file restores the retail stack. The DLL is the retail-linked
# build (imports the glide3x.dll already in system32).
def _cleanroom_icd(env=os.environ, here=Path(__file__).resolve()):
    """The ICD build the clean-room lanes stage: $V56K_CLEANROOM_ICD, else THIS
    checkout's own build - and nothing else. The path may not exist; staging
    refuses then (`require_icd_build`).

    There used to be a third choice, the MAIN tree's out/, for a fresh worktree
    that had built nothing. It is gone because it bit twice: on 2026-10-03 the
    main tree's 0.1.76 from 2026-09-28 went over .124's system32\\retroicd.dll,
    and on 2026-12-15 a fresh worktree staged that same 0.1.76 over Quake III's
    game-local 0.1.86 (and into Quake II's tree) before the run was stopped.
    A shared tree's gitignored build is whatever someone last built there."""
    if env.get("V56K_CLEANROOM_ICD"):
        return Path(env["V56K_CLEANROOM_ICD"])
    return here.parents[2] / "voodoo-cleanroom" / "out" / "opengl32_retail.dll"


def require_icd_build(path):
    """The bytes of the ICD build to stage, or a refusal that says what to do."""
    if not Path(path).is_file():
        raise RetroProtocolError(
            f"no ICD build at {path}: build it in THIS checkout "
            f"(voodoo-cleanroom/build-mesafx-retail.sh) or point V56K_CLEANROOM_ICD at the exact "
            f"build you mean - the bench never borrows another checkout's build")
    return Path(path).read_bytes()


def _ver_tuple(v):
    try:
        return tuple(int(p) for p in v.split("."))
    except (AttributeError, ValueError):
        return None


def icd_downgrade(ours, on_box):
    """Why staging ICD version `ours` would be a DOWNGRADE, or None.

    `on_box` maps a path on the box to the voodoo-cleanroom version found
    there ("unknown" or None for a file that is not ours, or absent). Staging
    an older build than the newest one the box already runs is refused unless
    V56K_ALLOW_ICD_DOWNGRADE=1 says it is meant (an A/B against an old build)."""
    mine = _ver_tuple(ours)
    if mine is None:
        return None
    newest = None
    for path, v in on_box.items():
        t = _ver_tuple(v)
        if t is not None and (newest is None or t > newest[0]):
            newest = (t, path, v)
    if newest and mine < newest[0]:
        return (f"the build to stage is voodoo-cleanroom {ours}, older than the {newest[2]} the box "
                f"already runs ({newest[1]}); set V56K_ALLOW_ICD_DOWNGRADE=1 if an old build is the point")
    return None


async def guard_icd_downgrade(box, data, paths, env=os.environ):
    """icd_downgrade() against the files on the box; raises on a downgrade."""
    if env.get("V56K_ALLOW_ICD_DOWNGRADE") == "1":
        return
    found = {}
    for p in paths:
        have = await box.download(p)
        found[p] = cleanroom_version(have) if have else None
    why = icd_downgrade(cleanroom_version(data), found)
    if why:
        raise RetroProtocolError(why)


CLEANROOM_ICD = _cleanroom_icd()
CLEANROOM_TRACE = r"C:\retrogl.log"


# Our ICD's build tag (fxdd.c rgl_build_tag): `[voodoo-cleanroom 0.1.N]` for a release, with a
# suffix for a candidate build (`[voodoo-cleanroom 0.1.100-lsplit4]`). Until 2026-12-19 only the
# release form was read, so every row a candidate drew was filed `driver-mismatch` as "not our ICD
# unknown" - and RTCW's AmigaMerlin check, which accepts a Mesa log that names no build of ours,
# would have filed a candidate of ours as AmigaMerlin. A suffixed version does not compare
# (_ver_tuple: None), so the downgrade guard ignores it, as it did "unknown"; v56k_dataset refuses
# a candidate's rows by name rather than file them under the release.
CLEANROOM_TAG = r"\[voodoo-cleanroom (\d+\.\d+\.\d+(?:-[A-Za-z0-9._]+)?)\]"


def cleanroom_version(data):
    m = re.search(CLEANROOM_TAG.encode(), data)
    return m.group(1).decode() if m else "unknown"


def cleanroom_tag_in_log(raw):
    """The voodoo-cleanroom ICD build a game log says drew, or None.

    Up to 0.1.82 the tag was in GL_RENDERER; from 0.1.83 it is in GL_VERSION
    (`1.2 Mesa 6.2.2 [voodoo-cleanroom 0.1.83]`, fxdd.c rgl_build_tag),
    because id Tech 3 and Torque remember the renderer string and reset their
    graphics to the low preset whenever it changes. Reads the LAST line of
    each kind: a log can hold several inits."""
    for key in ("GL_VERSION", "GL_RENDERER"):
        lines = re.findall(key + r":\s*(.+)", raw)
        if lines:
            m = re.search(CLEANROOM_TAG, lines[-1])
            if m:
                return m.group(1)
    return None


class _Cleanroom:
    """Mixin: put our ICD beside the exe as retrogl.dll and make sure the
    bytes on the box are the bytes we mean (md5 compared, never trusted)."""
    icd_name = "retrogl"

    @property
    def icd_path(self):
        """What `title_driver_paths()` stamps on the row: the game-local copy,
        not system32's AmigaMerlin ICD, which this lane never loads."""
        return rf"{self.root}\{self.icd_name}.dll"

    async def stage_icd(self, box):
        import hashlib
        data = require_icd_build(CLEANROOM_ICD)
        want = hashlib.md5(data).hexdigest()
        dest = rf"{self.root}\{self.icd_name}.dll"
        await guard_icd_downgrade(box, data, (dest, SYSTEM_ICD_DLL))
        have = await box.download(dest)
        if not have or hashlib.md5(have).hexdigest() != want:
            await box.upload(dest, data)
            have = await box.download(dest)
            if not have or hashlib.md5(have).hexdigest() != want:
                raise RetroProtocolError(f"{dest}: upload did not land intact")
        ver = cleanroom_version(data)
        self.api = f"opengl-cleanroom-{ver}"
        # the tracer from the previous run would be misread as this run's
        await box.exec_(f'cmd /c del /f /q "{CLEANROOM_TRACE}"')
        return ver


async def glide_label(box, game_root=None):
    """Name the glide3x.dll a title will load - from ITS BYTES, not from the
    lane's history. The clean-room lanes once said "over AmigaMerlin glide3x"
    unconditionally; since 2026-12-14 system32 holds OUR h5 Glide, so every
    row read as the wrong stack (the md5 column was right). A game-local copy
    shadows system32, so it is checked first. Our builds name themselves in
    their extension string (RETRO3DFX_*)."""
    import hashlib
    for path in ([rf"{game_root}\glide3x.dll"] if game_root else []) + [r"C:\WINDOWS\system32\glide3x.dll"]:
        data = await box.download(path)
        if data:
            who = "OUR h5 glide3x" if b"RETRO3DFX_" in data else "a non-retro3dfx glide3x"
            where = "game-local" if game_root and path.startswith(game_root) else "system32"
            return f"{who} ({where}) md5 {hashlib.md5(data).hexdigest()[:8]}"
    return "glide3x (unreadable)"


class Quake2Cleanroom(_Cleanroom, Quake2):
    tid = "quake2:retrogl"
    api = "opengl-cleanroom"

    gl_driver = "retrogl"

    def verify_driver(self, raw):
        if cleanroom_tag_in_log(raw):
            return True, ""
        r = re.findall(r"GL_RENDERER:\s*(.+)", raw)
        v = re.findall(r"GL_VERSION:\s*(.+)", raw)
        return False, (f"GL_RENDERER '{(r[-1] if r else '?').strip()[:60]}' / GL_VERSION "
                       f"'{(v[-1] if v else '?').strip()[:50]}' name no voodoo-cleanroom build - not our ICD")

    async def identify(self, box):
        if getattr(self, "_identified", False):
            return
        self._identified = True
        ver = await self.stage_icd(box)
        self.engine = f"quake2.exe (3.20; game-local retrogl.dll = voodoo-cleanroom {ver} over {await glide_label(box, self.root)})"


class Quake3Cleanroom(_Cleanroom, Quake3):
    tid = "quake3:retrogl"
    api = "opengl-cleanroom"

    def verify_driver(self, raw):
        return Quake2Cleanroom.verify_driver(self, raw)

    def fleetres_cfg(self, w, h, depth):
        return super().fleetres_cfg(w, h, depth).replace(
            'seta r_glDriver "3dfxogl"', f'seta r_glDriver "{self.icd_name}"')

    def setargs(self, w, h, depth):
        return super().setargs(w, h, depth).replace(
            "+set r_glDriver 3dfxogl", f"+set r_glDriver {self.icd_name}")

    async def identify(self, box):
        if getattr(self, "_identified", False):
            return
        self._identified = True
        ver = await self.stage_icd(box)
        self.engine = f"quake3.exe (retail 1.32c; game-local retrogl.dll = voodoo-cleanroom {ver} over {await glide_label(box, self.root)})"

    async def prepare(self, box, w, h, depth, env):
        await self.identify(box)
        await super().prepare(box, w, h, depth, env)


# --------------------------------------------------------------------------- #
# ALL-OURS lane: our ICD over OUR h5 Glide (roadmap 17.1 Step 5)
# --------------------------------------------------------------------------- #
# The game-local glide3x.dll shadows system32 for EVERY ICD the game loads
# (an ICD's imports resolve from the application directory first), so a stray
# copy would silently turn an AmigaMerlin or retail-Glide row into an all-ours
# one. Every Quake II / Quake III prepare() therefore removes it unless the
# title is all-ours, and an all-ours row must show our renderer string.
CLEANROOM_GLIDE_H5 = Path(os.environ.get(
    "V56K_CLEANROOM_GLIDE", CLEANROOM_ICD.parent / "glide3x_h5.dll"))


def glide_variant(path=None):
    """The build variant of our h5 Glide, taken from its file name, so a row
    names it in the api column rather than only in an md5: glide3x_h5.dll ->
    "" (the C triangle-setup build), glide3x_h5_x86.dll -> "x86" (3dfx's asm
    triangle setup + 3DNow!/SSE specialisations). Two builds of one lane must
    never average into one table cell."""
    stem = Path(path or CLEANROOM_GLIDE_H5).stem.lower()
    return stem[len("glide3x_h5"):].strip("_-") if stem.startswith("glide3x_h5") else stem


def allours_api(ver, path=None):
    v = glide_variant(path)
    return f"opengl-allours-{ver}" + (f"-{v}" if v else "")


# Every game-local glide3x.dll this run staged, so the end of the run can take
# it away again (unstage_local_glide).
STAGED_LOCAL_GLIDE = set()


async def _stage_local_glide(box, root, want):
    import hashlib
    dest = rf"{root}\glide3x.dll"
    if not want:
        await box.exec_(f'cmd /c if exist "{dest}" del /f /q "{dest}"')
        STAGED_LOCAL_GLIDE.discard(dest)
        return None
    data = CLEANROOM_GLIDE_H5.read_bytes()
    have = await box.download(dest)
    if not have or hashlib.md5(have).hexdigest() != hashlib.md5(data).hexdigest():
        await box.upload(dest, data)
        have = await box.download(dest)
        if not have or hashlib.md5(have).hexdigest() != hashlib.md5(data).hexdigest():
            raise RetroProtocolError(f"{dest}: upload did not land intact")
    STAGED_LOCAL_GLIDE.add(dest)
    return hashlib.md5(data).hexdigest()[:8]


async def unstage_local_glide(box):
    """Leave every title as the library ships it. The all-ours lanes stage a
    pinned glide3x.dll beside the game, and a game-local DLL beats system32 at
    load time: left behind, it silently replaced the box's Glide in NORMAL
    play - found on .124 2026-10-01, where Quake II and Quake III ran an
    older pinned build through the system ICD until it was deleted. Returns
    the copies removed."""
    gone = []
    for dest in sorted(STAGED_LOCAL_GLIDE):
        try:
            await box.exec_(f'cmd /c if exist "{dest}" del /f /q "{dest}"')
            gone.append(dest)
        except Exception as e:                      # noqa: BLE001
            log(f"    (could not remove the staged {dest}: {e} - delete it by hand)")
    STAGED_LOCAL_GLIDE.clear()
    return gone


# Every all-ours launch writes our h5 Glide's opt-in log: board mappings per
# PID, the SLI/AA request result, every UNMAP with its escape return, every
# refused (stale) mapping and the text of any fatal Glide error. It costs a
# few file appends at init and exit, none per frame. It is the only record of
# the PID-reuse stale-slot fault, which otherwise leaves nothing behind.
ALLOURS_MAPLOG = r"C:\RETRO_AGENT\cr\maplog.txt"


class _AllOursLog:
    def launch_bat(self, w, h, depth, env):
        return super().launch_bat(w, h, depth, {"RETRO_GLIDE_MAPLOG": ALLOURS_MAPLOG, **env})


class Quake2AllOurs(_AllOursLog, Quake2Cleanroom):
    tid = "quake2:allours"
    local_glide = True

    async def identify(self, box):
        if getattr(self, "_identified", False):
            return
        self._identified = True
        ver = await self.stage_icd(box)
        g = await _stage_local_glide(box, self.root, True)
        self.api = allours_api(ver)
        self.engine = f"quake2.exe (3.20; retrogl.dll voodoo-cleanroom {ver} over OUR h5 glide3x md5 {g})"


class Quake3AllOurs(_AllOursLog, Quake3Cleanroom):
    tid = "quake3:allours"
    local_glide = True

    async def identify(self, box):
        if getattr(self, "_identified", False):
            return
        self._identified = True
        ver = await self.stage_icd(box)
        g = await _stage_local_glide(box, self.root, True)
        self.api = allours_api(ver)
        self.engine = f"quake3.exe (retail 1.32c; retrogl.dll voodoo-cleanroom {ver} over OUR h5 glide3x md5 {g})"


SYSTEM_ICD_DLL = r"C:\WINDOWS\system32\retroicd.dll"
SYSTEM_ICD_KEY = r"HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\OpenGLDrivers\3dfx"


class RTCWCleanroom(_Cleanroom, RTCW):
    """RtCW on OUR ICD - reached as the SYSTEM ICD.

    RtCW 1.4 never honours a game-local r_glDriver on a 3dfx card: with
    r_glIgnoreWicked3D 0 it forces gl/openglv5.dll (Wicked3D), and with 1 it
    forces "opengl32" (WolfMP.exe 0x478042). So the only route to our ICD is
    Microsoft's opengl32 -> OpenGLDrivers\3dfx -> system32\retroicd.dll
    (README 10.5). Measured 2026-09-25: a game-local retrogl.dll 0.1.74 was
    staged and the row rendered on the system ICD's 0.1.66 - so the lane
    stages THAT file, checks the registration points at it, and refuses a row
    whose renderer string names any other build."""

    # NOT _Cleanroom's game-local retrogl.dll: this lane is reached through the
    # OpenGLDrivers\3dfx registration, so the file that draws is system32's.
    icd_path = SYSTEM_ICD_DLL

    def __init__(self):
        RTCW.__init__(self, api="retrogl")
        self.tid = "rtcw:retrogl"
        self.api = "opengl-cleanroom"
        self._ver = None

    async def identify(self, box):
        """The runner's once-per-title probe. `prepare()` stages again on every
        cell - deliberately, so a driver swapped mid-run is caught - but the
        sidecar and the resume key are written before the first cell, and
        without this they would describe whatever the previous campaign left in
        system32."""
        await self.stage_icd(box)
        await _stage_local_glide(box, self.root, getattr(self, "local_glide", False))

    async def stage_icd(self, box):
        import hashlib
        data = require_icd_build(CLEANROOM_ICD)
        want = hashlib.md5(data).hexdigest()
        await guard_icd_downgrade(box, data, (SYSTEM_ICD_DLL,))
        reg = await box.exec_(f'cmd /c reg query "{SYSTEM_ICD_KEY}" /v DLL')
        if not re.search(r"(?im)^\s*DLL\s+REG_SZ\s+retroicd\.dll\s*$", reg or ""):
            raise RetroProtocolError(
                f"OpenGLDrivers\\3dfx\\DLL is not retroicd.dll - RtCW would not reach our ICD "
                f"({(reg or '').strip()[-80:]})")
        have = await box.download(SYSTEM_ICD_DLL)
        if not have or hashlib.md5(have).hexdigest() != want:
            await box.upload(SYSTEM_ICD_DLL, data)
            have = await box.download(SYSTEM_ICD_DLL)
            if not have or hashlib.md5(have).hexdigest() != want:
                raise RetroProtocolError(f"{SYSTEM_ICD_DLL}: upload did not land intact")
        self._ver = cleanroom_version(data)
        self.api = f"opengl-cleanroom-{self._ver}"
        await box.exec_(f'cmd /c del /f /q "{CLEANROOM_TRACE}"')
        return self._ver

    async def prepare(self, box, w, h, depth, env):
        ver = await self.stage_icd(box)
        self.engine = (f"WolfMP.exe (wolfbench.dm_60; system ICD retroicd.dll = voodoo-cleanroom {ver} "
                       f"over {await glide_label(box)})")   # system ICD: system32's Glide (perf_1215 TSE)
        await RTCW.prepare(self, box, w, h, depth, env)

    def verify_driver(self, raw):
        """The EXACT build staged must be the one that drew: the tag in
        GL_VERSION (0.1.83+) or GL_RENDERER (<= 0.1.82), cleanroom_tag_in_log."""
        got = cleanroom_tag_in_log(raw)
        if self._ver and got == self._ver:
            return True, ""
        r = re.findall(r"GL_RENDERER:\s*(.+)", raw)
        rend = (r[-1] if r else "?").strip()
        return False, (f"the log names voodoo-cleanroom {got}, not the staged {self._ver}" if got
                       else f"GL_RENDERER is '{rend[:60]}' and no GL line names a voodoo-cleanroom "
                            f"build - not our ICD {self._ver}")

class Doom3Cleanroom(Doom3):
    """DOOM 3 on OUR ICD - reached as the SYSTEM ICD, the RtCW route.

    id Tech 4 sets its pixel format through GDI (ChoosePixelFormat /
    SetPixelFormat -> Microsoft's opengl32 -> the registered ICD) whatever
    r_glDriver names, so a game-local copy loaded by name would never see its
    own pixel format and its wglCreateContext would refuse. So this lane stages
    system32\\retroicd.dll (RTCWCleanroom.stage_icd: registration checked, md5
    read back), removes any stray game-local glide3x.dll, and refuses a row
    whose GL strings name another build."""
    icd_path = SYSTEM_ICD_DLL

    def __init__(self, exe="DOOM3.exe", local_glide=False):
        Doom3.__init__(self, exe=exe)
        # local_glide: the pinned h5 Glide (V56K_CLEANROOM_GLIDE) beside DOOM3.exe - a game-local
        # glide3x.dll shadows system32's for the ICD's import too; taken away at the end of the run
        self.local_glide = local_glide
        self.tid = f"{self.tid}:{'allours' if local_glide else 'retrogl'}"
        self.api = "opengl-cleanroom"
        self._ver = None

    async def stage_icd(self, box):
        return await RTCWCleanroom.stage_icd(self, box)

    async def identify(self, box):
        await self.stage_icd(box)
        await _stage_local_glide(box, self.root, self.local_glide)

    async def prepare(self, box, w, h, depth, env):
        ver = await self.stage_icd(box)
        await _stage_local_glide(box, self.root, self.local_glide)
        exe = (self.exe if self.exe.lower() == "doom3.exe" else
               f"{self.exe} = DOOM3.exe 1.3 with the cube-map/DOT3 start check bypassed, 2 bytes, doom3_v5patch")
        self.engine = (f"{exe} (timedemo demo1 usecache; system ICD retroicd.dll = voodoo-cleanroom "
                       f"{ver} over {await glide_label(box, self.root)})")
        await Doom3.prepare(self, box, w, h, depth, env)

    def verify_driver(self, raw):
        return RTCWCleanroom.verify_driver(self, raw)


class RTCWAllOurs(_AllOursLog, RTCWCleanroom):
    """RtCW on the whole clean-room stack: our ICD beside WolfMP.exe and OUR
    h5 glide3x.dll beside it too (the ICD's import resolves from the exe's
    directory first)."""
    local_glide = True

    def __init__(self):
        RTCWCleanroom.__init__(self)
        self.tid = "rtcw:allours"

    async def prepare(self, box, w, h, depth, env):
        ver = await self.stage_icd(box)
        g = await _stage_local_glide(box, self.root, True)
        self.api = allours_api(ver)
        self.engine = (f"WolfMP.exe (wolfbench.dm_60; system ICD retroicd.dll voodoo-cleanroom {ver} "
                       f"over OUR h5 glide3x md5 {g})")
        await RTCW.prepare(self, box, w, h, depth, env)


class RTCWWickedOurGlide(RTCW):
    """Wicked3D's ICD (gl/openglv5.dll, the 3dfx-era ICD staged with the game) over OUR h5
    glide3x.dll staged beside WolfMP.exe: `rtcw:openglv5ours`. RTCW.prepare deletes a game-local
    Glide on every other non-all-ours lane, so this lane declares local_glide and the row names the
    Glide that ran (title_driver_paths). Made 2026-12-19 to COUNT how Wicked3D submits RtCW's
    geometry - the stats build (V56K_CLEANROOM_GLIDE + FX_GLIDE_STATS) under Wicked3D, against the
    same counters under our ICD - after Wicked3D over our system32 Glide ran 118.0 fps where our ICD
    runs 101; a row with the stats build is a count, not a speed."""
    local_glide = True

    def __init__(self):
        RTCW.__init__(self, api="openglv5")
        self.tid = "rtcw:openglv5ours"

    async def identify(self, box):
        """The runner's once-per-title probe: the Glide is staged BEFORE the sidecar hashes the
        title's drivers (collect_effective_drivers). Staged only in prepare(), the lane's first
        round (round_rtcw_w3o, 2026-12-19) recorded glide3x "-" on every row."""
        await _stage_local_glide(box, self.root, True)

    async def prepare(self, box, w, h, depth, env):
        g = await _stage_local_glide(box, self.root, True)
        self.engine = (f"WolfMP.exe (wolfbench.dm_60, r_glDriver {self.gldriver} over OUR h5 glide3x "
                       f"md5 {g} beside the game)")
        await RTCW.prepare(self, box, w, h, depth, env)


def run_stem(tid, res, depth, cfg):
    """The per-run file name: `<title>_<res>_<depth>_cfg<cfg>`. A title id carries
    its variant after a colon (`quake3:allours`), and ':' is not a legal Windows
    filename character - committed as is, it breaks every Windows checkout of
    the repo (tests/python/test_repo_paths_windows_safe.py)."""
    return f"{tid}_{res}_{depth}_cfg{cfg}".replace(":", "-")


def quake2_demo2(api="retrogl"):
    """Quake II timing demo2.dm2 instead of demo1.dm2 (2026-12-24, for the ICD PGO step's out-of-sample
    cells, perf_1223/icd0106pgo_oos): the same class as "quake2" with that api, its demo and the map
    the log must show (waste2) changed, and its own title id, so its rows and files are never filed
    as demo1's. The clean-room lanes only: the AmigaMerlin/MiniGL row attribution keys on tid
    "quake2" and was not extended."""
    cls = {"retrogl": Quake2Cleanroom, "allours": Quake2AllOurs}.get(api)
    if cls is None:
        raise SystemExit(f"quake2d2: api must be retrogl or allours (the clean-room lanes), not {api!r}")
    t = cls()
    t.demo, t.demo_map = "demo2.dm2", "waste2"
    t.tid = "quake2d2" + t.tid[len("quake2"):]
    t.name = f"{t.name} (demo2.dm2)"
    return t


TITLES = {
    "cs16": lambda api=None: CS16(local_glide=(api == "allours")),
    # doom3:allours (2026-12-20): stock DOOM3.exe on our system ICD with the pinned h5 Glide beside
    # it (V56K_CLEANROOM_GLIDE) - a Glide A/B on the exe the ICD rounds measure. Before this,
    # "doom3:allours" fell through to Doom3(), AmigaMerlin's lane, with no word said.
    "doom3": lambda api=None: (Doom3Cleanroom(local_glide=(api == "allours"))
                               if api in ("retrogl", "allours") else Doom3()),
    "doom3v5": lambda api=None: (Doom3Cleanroom(exe="DOOM3_V5.exe", local_glide=(api == "allours"))
                                 if api in ("retrogl", "allours") else Doom3(exe="DOOM3_V5.exe")),
    "quake3": lambda api=None: {"retrogl": Quake3Cleanroom, "allours": Quake3AllOurs}.get(api, Quake3)(),
    "quake2": lambda api=None: {"retrogl": Quake2Cleanroom, "allours": Quake2AllOurs}.get(api, Quake2)(),
    "quake2d2": lambda api="retrogl": quake2_demo2(api),
    "glquake": lambda api=None: GLQuake(),
    "ut": lambda api="glide": _ut(api),
    "ut99": lambda api="glide": UT99Bench(api),
    "rtcw": lambda api="amigamerlin": (RTCWCleanroom() if api == "retrogl"
                                       else RTCWAllOurs() if api == "allours"
                                       else RTCWWickedOurGlide() if api == "openglv5ours"
                                       else RTCW(api=api or "amigamerlin")),
    "unrealgold": lambda api="glide": _ugold(api),
    "deusex": lambda api="glide": _deusex(api),
    "serioussam": lambda api="opengl": SeriousSam(
        "serioussam", "Serious Sam - The First Encounter",
        r"C:\Games\SeriousSamFirstEncounter", api=api),
    # The First Encounter's auto-demoMP0001 - the demo of ReinventFX's published chart
    # (HotHardware 2026-11-25: TFE 1.05, 1024x768x16, Quality) - for same-demo context.
    "serioussam_mp1": lambda api="opengl": SeriousSam(
        "serioussam_mp1", "Serious Sam - The First Encounter (auto-demoMP0001)",
        r"C:\Games\SeriousSamFirstEncounter", api=api, demo="auto-demoMP0001"),
    "serioussam2": lambda api="opengl": SeriousSam(
        "serioussam2", "Serious Sam - The Second Encounter",
        r"C:\Games\SeriousSamSecondEncounter", api=api),
    # TSE's second auto-demo, played first as Demos\auto-0000v56k.dem (the serioussam_mp1 route, proven on
    # TFE 2026-12-15); 2026-12-24, for the ICD PGO step's out-of-sample cells (perf_1223/icd0106pgo_oos)
    "serioussam2_d2": lambda api="opengl": SeriousSam(
        "serioussam2_d2", "Serious Sam - The Second Encounter (auto-demo0002)",
        r"C:\Games\SeriousSamSecondEncounter", api=api, demo="auto-demo0002"),
}

# The titles whose factory builds an Unreal1 - the only ones that run g2on3 (on their Glide
# lane). main() builds just these to check a cell's FX_G2ON3_* values before amain touches the
# box: their constructors only set attributes. tests pin this list against TITLES.
UE1_TIDS = ("ut", "ut99", "unrealgold", "deusex")


def ue1_g2on3_env_problems(specs, env):
    """main()'s check: for each (tid, api) spec of a UE1 title, why the cell's --env cannot run
    on its Glide lane (Unreal1.g2on3_env_problems), as one message per title. A spec that cannot
    be built is left to amain, which reports it as it always has; other titles are not looked at."""
    out = []
    for tid, api in specs:
        if tid not in UE1_TIDS:
            continue
        try:
            t = TITLES[tid](api) if api else TITLES[tid]()
        except Exception:       # noqa: BLE001 - amain says what is wrong with the spec
            continue
        probs = t.g2on3_env_problems(env) if isinstance(t, Unreal1) else []
        if probs:
            out.append(f"{t.tid}: " + "; ".join(probs))
    return out


# --------------------------------------------------------------------------- #
# one run
# --------------------------------------------------------------------------- #

# --------------------------------------------------------------------------- #
# game-local DLL safety - a wrong glide beside the exe is not a small mistake
# --------------------------------------------------------------------------- #

# Game-local wins at load time, so a DLL sitting beside a game's exe decides
# which Glide that game gets regardless of what is in system32.  Two kinds are
# known, and they are NOT the same kind of problem:
#
#   989,027  the clean-room/open glide3x_h5.dll from before the H1-H7 fixes.
#            FINDINGS 2026-09-04: on this 4-chip board it does not hang the
#            game, it HARD-FREEZES THE BOX - 100% ping loss, agent gone,
#            physical power cycle.  Refuse to run rather than discover that
#            again unattended.  Keyed on SIZE on purpose: two builds of that
#            size are on record with different md5s (1f1473bd..., the
#            2026-09-12 out/ build in voodoo-cleanroom/README.md section 8;
#            b97ea5f9..., archived 2026-12-02), because a rebuild of the same
#            source keeps its size and changes its timestamp.  An md5 key
#            would let such a rebuild through; a size key can only refuse too
#            much, which is the safe side.  The refusal names the md5.
#   nGlide   the WRAPPER (2.61, the files stage-fleetres.py stages as
#            .nglide: glide2x.dll 1,310,720 B, glide3x.dll 1,331,200 B).  It
#            translates Glide to Direct3D, so on a box with real Glide silicon
#            it guarantees the card is bypassed - which already cost a session
#            on .171.  Moved aside, and said so.  Moving a file changes the
#            box, so it happens only to a file whose md5 IS nGlide's.  A file
#            of an nGlide size with another md5 is NOT moved and the title is
#            refused: the bench cannot say which Glide that title would load.
#            Until 2026-12-24 this was keyed on 1,310,720 B alone, so any DLL
#            of that size was renamed .v56kbak, and nGlide's 1,331,200-byte
#            glide3x.dll was not recognised at all.
DANGEROUS_GLIDE = {989027: ("open-glide3x-h5",
                            "clean-room Glide: hard-freezes this 4-chip board "
                            "(FINDINGS 2026-09-04) - physical power cycle")}
# builds of a DANGEROUS_GLIDE size whose md5 is on record (only named in the refusal)
DANGEROUS_GLIDE_BUILDS = {
    "b97ea5f9ef673efa0e1b5f912345604b": "the open glide3x_h5.dll archived 2026-12-02",
}
# nGlide 2.61 - the same md5s as stage-fleetres.py NGLIDE_MD5 (a test pins them together)
WRAPPER_GLIDE = {
    "e4867e049c2ece234254c15f441ffc48": ("nglide-wrapper", "glide2x.dll", 1310720,
                                         "nGlide translates Glide to D3D and shadows the real card"),
    "8b6ba2452e0e317a501899893af8c641": ("nglide-wrapper", "glide3x.dll", 1331200,
                                         "nGlide translates Glide to D3D and shadows the real card"),
}
WRAPPER_GLIDE_SIZES = {v[2] for v in WRAPPER_GLIDE.values()}


async def _glide_md5(box, path):
    """md5 of a box file read with DOWNLOAD (never through EXEC), or None."""
    try:
        data = await box.download(path)
    except Exception:                           # unreadable is an answer, not a crash
        return None
    return None if data is None else hashlib.md5(data).hexdigest()


async def preflight_title_dlls(box, title, allow_open_glide=False):
    """Inspect the DLLs beside this title's exe before measuring it.

    Returns (ok, notes).  ok=False means do not run this title at all.
    A file is read (DOWNLOAD) only when its size is one of the sizes above.
    `allow_open_glide` (--allow-open-glide) runs a title with the open Glide
    beside it anyway, loudly - for a person at the box; until 2026-12-24 the
    flag was accepted and ignored.
    """
    notes = []
    root = getattr(title, "root", None)
    if not root:
        return True, ""
    out = await box.exec_(
        f'cmd /c dir /s /b /-c "{root}\\glide2x.dll" "{root}\\glide3x.dll" 2>&1',
        timeout=120)
    for line in out.splitlines():
        path = line.strip()
        if not path.lower().endswith(".dll") or ":" not in path:
            continue
        size_out = await box.exec_(f'cmd /c for %I in ("{path}") do @echo %~zI',
                                   timeout=60)
        try:
            size = int(size_out.strip().splitlines()[0])
        except (ValueError, IndexError):
            notes.append(f"could not size {path}")
            continue
        if size in DANGEROUS_GLIDE:
            tag, why = DANGEROUS_GLIDE[size]
            md5 = await _glide_md5(box, path)
            which = (DANGEROUS_GLIDE_BUILDS.get(md5, "a build of that size not on record")
                     if md5 else "unreadable")
            what = f"{tag} at {path} ({size} B, md5 {md5 or '?'}: {which})"
            if allow_open_glide:
                log(f"    !! --allow-open-glide: RUNNING {title.name} with the {what}")
                log(f"       {why}")
                notes.append(f"--allow-open-glide: ran with the {what}")
                continue
            log(f"    !! REFUSING {title.name}: {path} is the {tag} ({size} B, md5 {md5 or '?'}: {which})")
            log(f"       {why}")
            return False, f"blocked: {what} - {why}"
        if size in WRAPPER_GLIDE_SIZES:
            md5 = await _glide_md5(box, path)
            if md5 not in WRAPPER_GLIDE:
                log(f"    !! REFUSING {title.name}: {path} is {size} B, an nGlide size, but its md5 "
                    f"{md5 or '(unreadable)'} is not nGlide's - not moved")
                return False, (f"blocked: {path} is {size} B like nGlide's but its md5 "
                               f"{md5 or '(unreadable)'} is not - left in place; which Glide "
                               f"this title loads is unknown")
            tag, name, _, why = WRAPPER_GLIDE[md5]
            await box.exec_(f'cmd /c move /Y "{path}" "{path}.v56kbak"', timeout=60)
            still = await box.exec_(f'cmd /c if exist "{path}" echo STILL_THERE',
                                    timeout=60)
            if "STILL_THERE" in still:
                log(f"    !! could not move {tag} aside at {path}")
                return False, f"blocked: {tag} at {path} could not be moved aside"
            log(f"    moved {tag} ({name}, md5 {md5[:8]}) aside: {path} ({why})")
            notes.append(f"{tag} moved aside at {path}")
    return True, "; ".join(notes)


async def board_alive(box, probe=r"C:\RETRO_AGENT\glideprobe.exe"):
    """Is the BOARD still able to bring Glide up, or is it wedged?

    This is a different question from agent liveness and the difference is
    expensive. Screening the nine AA configs on .124 produced six "wedges the
    driver" verdicts that were all FALSE: one config wedged the board, the
    agent survived, and every later config was then measured against broken
    hardware and blamed for it. cfg 5 was among the six and works perfectly
    from a fresh boot.

    So a failed cell must be followed by asking the board whether IT is the
    broken thing, exactly as a negative result about a Windows file has to be
    re-run case-insensitively before it is reportable.

    Returns True (healthy), False (wedged), or None (could not tell).
    """
    try:
        st, out = await box.cmd(
            f"EXECW 90 {probe} --res 640x480 --noopen "
            r"--dll C:\WINDOWS\system32\glide3x.dll "
            r"--log C:\RETRO_AGENT\probe-health.log", timeout=140)
    except Exception:
        return None
    if "RESULT: probe-ok-noopen" in out:
        return True
    if "timed out" in out or "grGlideInit" in out:
        return False
    return None


async def agent_alive(box, tries=3):
    """Protocol-level liveness.

    A successful TCP connect proves nothing here: when the agent dies its alt
    listener on 9897 stays bound and keeps ACCEPTING while answering nothing,
    so a connect-only check reports a dead agent as healthy.  Only a completed
    PING round trip counts.
    """
    for _ in range(tries):
        try:
            st, out = await box.cmd("PING", timeout=25)
            if "PONG" in out.upper():
                return True
        except Exception:
            pass
        await asyncio.sleep(5)
    return False


async def quiesce(box):
    """Kill the background CPU thieves before measuring.

    These boxes are single core; CLAUDE.md records that a bench with
    retro-infer.exe live reads several fps low.  3dfxMan.exe is the 3dfx Tools
    tray app and belongs in the list on this card. ssstars.scr is XP's
    Starfield screensaver: an unattended box falls into it between titles
    (seen on .124, 2026-12-04), and a screensaver that holds the screen when
    a fullscreen title starts steals its focus and photographs as stars.
    """
    try:
        await box.cmd("AI_DISABLE")
    except Exception:
        pass
    for p in ("retro-infer.exe", "rotate_wall.exe", "wuauclt.exe", "3dfxMan.exe",
              "daemon.exe", "wmiprvse.exe", "dwwin.exe", "dumprep.exe", "ssstars.scr"):
        try:
            await box.exec_(f'cmd /c taskkill /f /im "{p}"', timeout=30)
        except Exception:
            pass
    # .124 raises a "Found New Hardware Wizard" after every boot since the
    # card swap (observed 2026-09-15/16). A modal dialog steals focus from a
    # fullscreen game and can eat the synthetic keystrokes the UE1 route
    # depends on, so it is closed by window title before every run.
    try:
        await box.exec_('cmd /c taskkill /f /fi "windowtitle eq Found New Hardware Wizard"', timeout=30)
    except Exception:
        pass


def _g2on3_set_aside(outdir, stem):
    """Before a cell's check: an earlier attempt's <stem>-g2on3.txt is moved into diag/ (as
    <stem>-g2on3-earlier-<HHMMSS>.txt), so the name only ever holds THIS attempt's log - a check
    that reads nothing (the game could not be closed, the log could not be read) must not leave
    the last attempt's lines under this cell's name. Never raises: the row matters more.
    -> None when there was nothing to move, else (old, new): new is where the earlier log is now
    (None: it had to be deleted; old: it could be neither moved nor deleted)."""
    old = Path(outdir) / f"{stem}-g2on3.txt"
    if not old.exists():
        return None
    diag = Path(outdir) / "diag"
    try:
        diag.mkdir(parents=True, exist_ok=True)
        base = f"{stem}-g2on3-earlier-{time.strftime('%H%M%S')}"
        dest, n = diag / f"{base}.txt", 1
        while dest.exists():
            n += 1
            dest = diag / f"{base}-{n}.txt"
        old.rename(dest)
        log(f"    (an earlier attempt's g2on3 log for this cell is kept as diag/{dest.name})")
        return old, dest
    except OSError as e:
        try:
            old.unlink()
            log(f"    (an earlier attempt's g2on3 log for this cell could not be kept ({e}) - deleted)")
            return old, None
        except OSError as e2:
            log(f"    !!! {old} is an earlier attempt's g2on3 log and could be neither moved nor "
                f"deleted ({e2}) - it is NOT this cell's")
            return old, old


async def g2on3_after_cell(box, title, args, stem, raw, claimed_md5, reachable, versions=None):
    """run_one's after-the-close step for a title with a glide_load_check (the UE1 titles): the
    verdict on the Glide 3 the cell ran on, said in the run log and kept in versions.json under
    "g2on3" -> <cell stem> (a list: a retried cell keeps both attempts). A check that raises is a
    verdict too (driver-unverified - or not-g2on3 when the game log says it bound another
    glide2x, as glide_load_check would judge it), never a lost row. None: nothing to check (not
    a GlideDrv cell)."""
    check = getattr(title, "glide_load_check", None)
    if check is None:
        return None
    if getattr(title, "_g2on3", None) is not None:
        moved = _g2on3_set_aside(args.outdir, stem)
        if moved and moved[1] != moved[0] and versions is not None:
            # an earlier attempt's entry names its saved log by path: follow it to diag/
            for earlier in versions.get("g2on3", {}).get(stem, []):
                if earlier.get("log_saved") == str(moved[0]):
                    earlier["log_saved"] = str(moved[1]) if moved[1] else None
    try:
        g = await check(box, args.outdir, stem, raw, claimed_md5, reachable=reachable)
    except Exception as e:      # noqa: BLE001 - the cell's row must survive its own check
        # judged as glide_load_check judges a log it could not read: the game log's banner
        # still decides whether g2on3 was in the path at all (a plain cell whose game bound
        # another glide2x is "not-g2on3", a note); anything else is unverified
        plan = getattr(title, "_g2on3", None) or {}
        g = g2on3_verdict(None, plan.get("expected", "?"), glide2_banner(raw),
                          getattr(title, "local_glide", False))
        failed = f"g2on3's log could not be checked ({type(e).__name__}: {e})"
        if g["status"] == "not-g2on3":
            g["extra"] = [f"(and {failed})"]
        else:
            g.update(status="driver-unverified", why=failed)
    if g is None:
        return None
    log(g2on3_line(g))
    if g.get("refused"):
        log(f"    !! g2on3 REFUSED {len(g['refused'])} call(s): "
            f"{', '.join(sorted(set(g['refused'])))[:160]}")
    if versions is not None:
        versions.setdefault("g2on3", {}).setdefault(stem, []).append(
            {k: g.get(k) for k in ("status", "why", "expected", "loaded", "version", "md5", "size",
                                   "over", "opens", "ctx", "refused", "per_call", "banner", "log",
                                   "log_saved", "log_from_env", "glide3_from_env", "extra")})
        try:
            (args.outdir / "versions.json").write_text(json.dumps(versions, indent=2))
        except OSError as e:
            log(f"    (versions.json not updated with the g2on3 verdict: {e})")
    return g


async def run_one(box, title, w, h, depth, cfg, glide_key, args, versions=None):
    meta = AA_CONFIGS[cfg]
    res = f"{w}x{h}"
    row = {c: "" for c in CSV_COLS}
    # What was running, stamped on the row itself. A sidecar can be separated
    # from its data; a row cannot.
    v = versions or {}
    files = v.get("files", {})
    dc = v.get("display_class", {})
    ti = v.get("titles", {}).get(getattr(title, "tid", ""), {})
    # The ICD and Glide THIS title loads, not the installed package - see
    # title_driver_paths(). `files` is the fallback for a title with no
    # override and for a probe that failed; on the stock lanes they are the
    # same two files.
    eff = v.get("effective", {}).get(getattr(title, "tid", ""), {})
    row.update({
        "game_exe": ti.get("path", ""), "game_size": ti.get("size", ""),
        "game_md5": ti.get("md5", ""),
        "driver_pkg": dc.get("DriverDesc", ""),
        "driver_ver": dc.get("DriverVersion", ""),
        "glide3x_md5": (eff.get("glide3x") or files.get("glide3x", {})).get("md5", ""),
        "icd_md5": (eff.get("icd") or files.get("icd", {})).get("md5", ""),
        "os_build": v.get("os_str") or v.get("os", ""),
        "agent_ver": v.get("agent_ver", ""),
        "gpu": (v.get("gpu") or {}).get("name", ""),
        "cpu_mhz": v.get("cpu_mhz", ""),
    })
    row.update({
        "stamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "title": title.name, "engine": title.engine, "res": res,
        "width": w, "height": h, "colordepth": depth, "aa_cfg": cfg,
        "chips": meta["chips"], "samples": meta["samples"],
        "aa_label": meta["label"], "api": getattr(title, "api", ""),
        "status": "pending",
    })
    # Free memory BEFORE the cell. A single cell is healthy in isolation, so the
    # thing that kills the agent on the ~5th cell of a boot is cumulative, and
    # this box has 255 MB. A monotonic decline across cells is the evidence that
    # separates a resource leak from a driver fault; without it both look like
    # "it died again". Cheap: SYSINFO is one call the runner already makes.
    try:
        import json as _json
        _si = _json.loads(await box.text("SYSINFO", timeout=30))
        _m = _si.get("memory", {})
        row["mem_avail_mb"] = _m.get("avail_mb", "")
        row["mem_load_pct"] = _m.get("load_percent", "")
    except Exception:
        pass
    log(f"--- {title.name} [{getattr(title,'api','')}]  {res}x{depth}  "
        f"cfg={cfg} ({meta['label']})")

    # An engine that cannot express this mode is a fact about the ENGINE, and
    # recording it as such keeps it out of the card's column.  Checked before
    # the card is reconfigured so a skipped cell costs nothing.
    why = title.supports(w, h, depth)
    if why:
        row["status"] = "unsupported-by-engine"
        row["notes"] = why
        log(f"    -> skipped: {why}")
        return row

    # 1. the card's configuration, applied and proven
    ok, got = await apply_aa_config(box, glide_key, cfg)
    # "the value read back", NOT "the card is anti-aliasing" - see
    # apply_aa_config. Anything downstream that wants the latter has to compare
    # this row against the matching no-AA cell.
    row["aa_verified"] = "reg-readback-only" if ok else f"NO(read={got})"
    if not ok:
        row["status"] = "aa-apply-failed"
        log(f"    AA config did not take (read back {got!r}) - not recording a number")
        return row

    # 2. stage config + launcher, clear the log. bench_env(): BENCH_ENV, the
    # 3dfx Control Panel's environment rows stated - among them ICD_ENV_PINS,
    # our ICD's texture storage as the game asks, whatever the panel left in
    # the environment the agent started with; a cell's --env replaces a stated
    # value and is tagged on the row.
    extra = dict(e.split("=", 1) for e in (getattr(args, "env", None) or []))
    env = bench_env(cfg, extra)     # BENCH_ENV: the panel's environment rows, stated
    ini = parse_ini_args(getattr(args, "ini", None))
    if ini:
        title.ini_overrides = ini
    cvars = parse_cvar_args(getattr(args, "cvar", None))
    if cvars:
        if not getattr(title, "takes_cvars", False):
            row["status"] = "unsupported-knob"
            row["notes"] = "--cvar is for the id Tech 3 titles (Quake III, RtCW)"
            log(f"    -> skipped: {row['notes']}")
            return row
        title.cvars = cvars
    if getattr(args, "engine_shot", False):
        if not getattr(title, "supports_engine_shot", False):
            row["status"] = "unsupported-knob"
            row["notes"] = "--engine-shot is for Unreal Tournament 436 (UE1's own Shot)"
            log(f"    -> skipped: {row['notes']}")
            return row
        title.engine_shot = True
    try:
        await title.prepare(box, w, h, depth, env)
    except CellRefused as e:
        # a cell its title can say in advance will not run (DOOM 3 with no CD key it can put
        # back): a status that names it, not a launch and a 30-minute wait
        row["status"] = e.status
        row["notes"] = e.note
        log(f"    -> {e.status}: not launched - {e.note}")
        return row
    # prepare() may have MEASURED the identity (Quake II probes 3dfxgl.dll);
    # the row was built before that, so refresh it - the class default
    # "opengl-minigl" reached a row that ran on the Mesa ICD this way.
    row["api"] = getattr(title, "api", row["api"])
    row["engine"] = getattr(title, "engine", row["engine"])
    tag = knob_tag(extra, ini, cvars, title)
    if tag:     # an A/B knob belongs to the row, not to the operator's memory
        row["engine"] += " " + tag
    await graceful_kill(box, title.proc, wait_s=close_wait_s(None, title))
    await asyncio.sleep(2)
    gs_before = await gamesync_snapshot(box)
    t_cell0 = time.monotonic()

    # 3. go
    try:
        # A crash record on the box belongs to whichever cell made it. Keep any
        # that is there (labelled pre-<this cell>), then clear, so the record a
        # failure fetches is THIS cell's - not an earlier title's.
        try:
            import v56k_diag
            pre = await v56k_diag.watson_fetch(box, args.outdir / "diag", f"pre-{run_stem(title.tid, res, depth, cfg)}")
            if pre:
                log(f"    (an earlier crash record was on the box - kept as pre-{run_stem(title.tid, res, depth, cfg)})")
            await v56k_diag.watson_clear(box)
        except Exception:
            pass
        await title.start(box)
    except RetroProtocolError as e:
        row["status"] = f"launch-failed: {e}"
        return row

    # 4. wait for the fps line to appear rather than for a fixed time; the id
    #    engine does not quit after a timedemo, it drops to the menu.
    #
    #    A stalled run is detected by the LOG not growing, not by the clock.
    #    4-chip 8x AA can hang inside Glide/ICD init with the card holding an
    #    exclusive fullscreen context; sitting out the full max_run there costs
    #    minutes per cell and risks the agent, so a quiet log is cut short.
    deadline = time.time() + args.max_run
    parsed, raw = None, ""
    last_size, last_growth = -1, time.time()
    wedged = False
    menu_stuck = None       # (status, note) from the title's stuck_at_menu
    modal = None
    exited = None
    t_launch = time.time()
    last_poll = 0.0
    poll_failures = 0
    await asyncio.sleep(12)
    while time.time() < deadline:
        # One slow poll is not the end of the run (2026-12-19, .124): a DOWNLOAD
        # of DOOM 3's log timed out while the game loaded, the TimeoutError left
        # run_one, and doom3.exe stayed running while the next two cells
        # (Quake III, Quake II) were measured beside it. A poll that fails is
        # counted and the loop keeps polling until max_run.
        try:
            data = await box.download(title.log)
        except (asyncio.TimeoutError, TimeoutError, OSError):
            poll_failures += 1
            data = None
        if data:
            raw = data.decode("ascii", errors="replace")
            parsed = title.parse(raw)
            if parsed:
                break
            if len(data) != last_size:
                last_size, last_growth = len(data), time.time()
            elif time.time() - last_growth > args.stall_after:
                # A quiet log is NOT evidence of a hang: an id engine prints
                # nothing at all between loading the map and finishing the
                # timedemo, so at 4x AA and 1600x1200 a perfectly healthy run
                # is silent for minutes. Only a run that never got the
                # renderer up is wedged; past that point wait out max_run.
                # Except a game the title can tell is at its MENU with its
                # start-up commands never run (DOOM 3 with no CD key, 2026-12-22:
                # its context-current line read as up, and each such cell waited
                # out a 30-minute max_run) - that run is over.
                stuck = getattr(title, "stuck_at_menu", None)
                menu_stuck = stuck(raw) if stuck is not None else None
                if menu_stuck:
                    break
                if renderer_up(raw) or (getattr(title, "up_re", None)
                                        and re.search(title.up_re, raw)):
                    last_growth = time.time()   # healthy, just slow - keep waiting
                else:
                    wedged = True
                    break
        # A game whose PROCESS IS GONE with no fps line can never produce one.
        # GLQuake crashed 5 s after GL init (a 1997 buffer vs a 1449-byte
        # GL_EXTENSIONS string) and the runner waited out the full max_run
        # five times over, 7 minutes each, for a log that would never grow.
        # Process and modal checks every 30 s, not every 6 s: each is a
        # connection to the single-threaded agent while the timed run is on,
        # and a bench with background work reads low. Tri-state on purpose:
        # None means the AGENT could not be asked, which must never read as
        # the GAME being gone - one slow PROCLIST mid-timedemo would otherwise
        # fail a healthy cell.
        if time.time() - t_launch > 20 and time.time() - last_poll >= 30:
            last_poll = time.time()
            try:
                import v56k_diag
                if exited is None:
                    alive = await v56k_diag.process_alive(box, title.proc)
                    if alive is False:
                        exited = True
                        break
                if modal is None:
                    modal = await v56k_diag.blocking_modal(box)
                    if modal:
                        break
            except Exception:
                pass
        await asyncio.sleep(6)

    # A game hung inside the driver can take longer than 30 s to die (CS 1.6
    # at 1600x1200 on one VSA-100, 2026-09-24): the kill then times out and
    # the cell used to become an anonymous "error: TimeoutError". It is a
    # real outcome - record it as such, and give the box time to settle.
    # A process wedged before its renderer came up is about to be killed, and
    # the kill destroys the only evidence of WHERE it was stuck. Take every
    # thread's stack first (noninvasive ntsd), symbolized against our own
    # unstripped Glide/ICD when this cell ran them.
    if wedged:
        try:
            import v56k_diag
            syms = {}
            if getattr(title, "local_glide", False):
                syms["glide3x"] = CLEANROOM_GLIDE_H5
            if hasattr(title, "stage_icd"):
                syms["retrogl"] = CLEANROOM_ICD
            st = await v56k_diag.hang_stacks(
                box, title.proc, args.outdir / "diag",
                run_stem(title.tid, res, depth, cfg), syms)
            log("       hang stacks captured" if st else "       (no hang stacks: process gone or ntsd silent)")
        except Exception as e:
            log(f"       (hang stack capture failed: {type(e).__name__}: {e})")
    unkillable = False
    wait = close_wait_s(env, title)
    closed = True
    try:
        closed = await graceful_kill(box, title.proc, wait_s=wait)
    except (asyncio.TimeoutError, TimeoutError):
        unkillable = True
        await asyncio.sleep(45)
    # A forced close is said on the row: files the game writes as it closes (EXIT_FILE_ENV) are
    # then missing, and a later reader must not have to guess why.
    close_note = ""
    if not closed and not unkillable:
        lost = [k for k in EXIT_FILE_ENV if env.get(k)]
        close_note = (f"{title.proc} was still running {wait} s after WM_CLOSE and was FORCE-killed"
                      + (f" - what it writes as it closes ({', '.join(lost)}) is missing" if lost else ""))
        log(f"    !! {close_note}")
    # The title's own check after the close (DOOM 3: base\doomkey, which a close that cuts the
    # engine's last config write short leaves without its CD key - put back, and said on the row
    # through close_note, on the failed and the measured row alike). Never fatal.
    after = getattr(title, "after_close", None)
    if after is not None:
        try:
            said = await after(box)
        except Exception as e:                      # noqa: BLE001 - said, never fatal
            said = f"the check after the close FAILED: {type(e).__name__}: {str(e)[:120]}"
            log(f"    !! {said}")
        close_note = "; ".join(n for n in (close_note, said) if n)
    gs_note = gamesync_overlap(gs_before, await gamesync_snapshot(box), time.monotonic() - t_cell0)
    if gs_note:
        log(f"    !! {gs_note}")
    await asyncio.sleep(3)
    # A title that changed the player's own settings to run puts them back
    # (Serious Sam persists the bench's mode and preset at exit). Logged, and a
    # restore that fails is said loudly - it is the player's config.
    cleanup = getattr(title, "cleanup", None)
    if cleanup is not None and not unkillable:
        try:
            what = await cleanup(box)
            if what:
                log(f"    cleanup: {what}")
        except Exception as e:
            log(f"    !! CLEANUP FAILED: {type(e).__name__}: {e}")
            row["notes"] = ((row.get("notes", "") + "; ") if row.get("notes") else "") + \
                f"CLEANUP FAILED: {e}"
    shot_note = ""
    artifacts = getattr(title, "artifacts", None)
    if artifacts is not None and not unkillable:
        try:
            shot_note = await artifacts(box, args.outdir, run_stem(title.tid, res, depth, cfg))
        except Exception as e:
            shot_note = f"engine shot FAILED: {type(e).__name__}: {e}"
        if shot_note:
            log(f"    {shot_note}")
    # Which Glide 3 a UE1 GlideDrv cell really ran on, from g2on3's own log, read after the
    # close and never inside the timed run (Unreal1.glide_load_check). Applied below: as a note
    # on a failed cell, as the status too on a measured one (apply_g2on3).
    g2 = await g2on3_after_cell(box, title, args, run_stem(title.tid, res, depth, cfg), raw,
                                row.get("glide3x_md5", ""), not unkillable, versions)

    if raw:
        (args.outdir / f"{run_stem(title.tid, res, depth, cfg)}.log").write_text(raw)
    if not parsed and raw:
        # the per-cell log above is overwritten by the next attempt at the same
        # cell, so a failure's log would be lost exactly when it matters
        faildir = args.outdir / "diag"
        faildir.mkdir(parents=True, exist_ok=True)
        (faildir / f"{run_stem(title.tid, res, depth, cfg)}-FAILED-{time.strftime('%H%M%S')}.log").write_text(raw)
    if not parsed:
        row["status"] = "no-fps-line(see raw log)"
        if modal:
            # Name the dialog. "no-fps-line" invites another attempt; "blocked
            # by a modal" tells the operator the cell can never pass as staged.
            row["status"] = "blocked-by-modal"
            row["notes"] = f"blocking dialog: {modal[:80]}"
        elif exited:
            # The process died before printing a result: a crash, which the
            # diagnostic capture below will name from Dr Watson.
            row["status"] = "process-exited"
            row["notes"] = "game process gone before any fps line"
        me = getattr(title, "mount_error", None)
        if me is not None:
            try:
                err = await me(box)
                if err:
                    row["status"] = "mount-failed"
                    row["notes"] = f"disc-mount launcher reported: {err}"
            except Exception:
                pass
        # These are real, reportable outcomes for a card/driver, not tool
        # failures - a mode this card cannot bring up belongs in the article.
        if unkillable:
            tail = (raw or "").strip().splitlines()[-1:] or [""]
            row["status"] = "hung-unkillable"
            row["notes"] = (f"{title.proc} ignored taskkill for 30 s; log "
                            f"stopped at: {tail[0].strip()[:80]}")
        elif wedged:
            tail = (raw or "").strip().splitlines()[-1:] or [""]
            row["status"] = "gl-init-hung"
            row["notes"] = f"log stopped growing at: {tail[0].strip()[:90]}"
        elif menu_stuck:
            row["status"] = menu_stuck[0]
            row["notes"] = f"{menu_stuck[1]} (ended once its log had been quiet for {args.stall_after:g} s)"
        elif raw and re.search(r"could not set the given mode|failed hard", raw, re.I):
            row["status"] = "mode-rejected-by-card"
        log(f"    -> {row['status']}  {row.get('notes','')}")
        row.update(title.attribution(raw))
        add_note(row, close_note)
        add_note(row, gs_note)
        add_note(row, shot_note)
        apply_g2on3(row, g2, set_status=False)     # the failure stays the status
        # A failed cell is the ONLY time the card will tell us why, so take the
        # flight recorder and the crash dump now. AmigaMerlin has no registry
        # ring of its own (measured: no RLog* anywhere), so this is Dr Watson +
        # the per-chip scanout dump - which is what named
        # glide3x!grDrawTriangle+0x2d as the Quake III "hang".
        if getattr(title, "local_glide", False):
            try:
                ml = await box.download(ALLOURS_MAPLOG)
                if ml:
                    (args.outdir / "diag").mkdir(parents=True, exist_ok=True)
                    (args.outdir / "diag" / f"{run_stem(title.tid, res, depth, cfg)}-maplog.tail").write_bytes(ml[-16384:])
            except Exception:
                pass
        try:
            import v56k_diag
            rep = await v56k_diag.capture(
                box, args.outdir / "diag", run_stem(title.tid, res, depth, cfg))
            w = (rep.get("watson") or {}).get("records") or []
            if w:
                row["notes"] = ((row.get("notes", "") + "; ") if row.get("notes") else "") + \
                    f"crash: {w[-1]['exception']} in {rep['watson'].get('fault_function')}"
                log(f"       crash: {w[-1]['exception']} in {rep['watson'].get('fault_function')}")
        except Exception as e:
            log(f"       (diagnostic capture failed: {type(e).__name__}: {e})")
        return row

    row.update(parsed)
    row.update(title.attribution(raw))
    add_note(row, close_note)
    add_note(row, gs_note)
    add_note(row, shot_note)
    row["status"] = "ok"
    if poll_failures:
        # said, not hidden: a poll that failed is the agent being slow, and a
        # number from a run the bench could not watch should carry that
        row["notes"] = ((row.get("notes", "") + "; ") if row.get("notes") else "") + \
            f"{poll_failures} log poll(s) failed (timeout/connection) and were retried"
    # What the engine REPORTED beats what a file-size probe guessed. A Mesa
    # renderer string is the AmigaMerlin ICD (or a copy of it); a 3dfx MiniGL
    # never says "Mesa". Reconcile the label, and say that it was reconciled.
    rend = (row.get("gl_renderer") or "")
    if "Mesa" in rend and getattr(title, "tid", "") == "quake2" and str(row.get("api", "")).startswith(("opengl-minigl", "opengl-3dfxgl-")):
        row["notes"] = ((row.get("notes", "") + "; ") if row.get("notes") else "") + \
            f"api relabelled from '{row['api']}' to opengl-icd-gamelocal: GL_RENDERER '{rend[:40]}' is the Mesa ICD"
        row["api"] = "opengl-icd-gamelocal"
        if getattr(title, "tid", "") == "quake2":
            row["engine"] = "quake2.exe (3.20; game-local 3dfxgl.dll = AmigaMerlin ICD copy, identified from GL_RENDERER)"
    # A title may READ BACK which driver actually loaded (RtCW's r_glDriver is
    # latched, so a pinned driver can lose the first launch after a change). A
    # mismatch is recorded visibly - never published as a clean number for the
    # wrong driver - per the make-failure-visible rule.
    verify = getattr(title, "verify_driver", None)
    if verify is not None:
        ok_drv, drv_note = verify(raw)
        if not ok_drv:
            row["status"] = "driver-mismatch"
            row["notes"] = (row.get("notes", "") + "; " if row.get("notes") else "") + drv_note
    # And which MODE it ran at. Every Quake II row until 2026-09-24 ran at
    # 640x480x16 whatever it was labelled: the staged autoexec.cfg execs
    # fleetres.cfg, which reset gl_mode and restarted the renderer at the
    # box's own mode before the timedemo. The log said so; nothing read it.
    vmode = getattr(title, "verify_mode", None)
    if vmode is not None:
        bad = vmode(raw, w, h, depth)
        if bad:
            row["status"] = "wrong-mode"
            row["notes"] = (row.get("notes", "") + "; " if row.get("notes") else "") + bad
    # And which texture DEPTH (Quake III, RtCW): a `--cvar r_texturebits` arm
    # that did not take would be a 32-bit-texture number filed as a 16-bit one.
    vbits = getattr(title, "verify_texbits", None)
    if vbits is not None:
        bad = vbits(raw, depth)
        if bad:
            row["status"] = "wrong-texture-depth"
            row["notes"] = (row.get("notes", "") + "; " if row.get("notes") else "") + bad
    # And which TEXTURES (Quake III, RtCW): compression - the box's own configs
    # ask for it since 2026-12-15 and it is worth ~6%, so a pin that did not take
    # would be a compressed number filed under an uncompressed label - and
    # filtering, which the box's config and the engine's new-renderer reset move.
    for hook, status in (("verify_texcomp", "wrong-texture-compression"),
                         ("verify_texmode", "wrong-texture-mode")):
        vt = getattr(title, hook, None)
        bad = vt(raw) if vt is not None else None
        if bad:
            row["status"] = status
            row["notes"] = (row.get("notes", "") + "; " if row.get("notes") else "") + bad
    # And which GLIDE 3 (the UE1 GlideDrv titles): g2on3's log names the file it loaded; a cell
    # that ran on another one, or cannot show which, is failed here like a driver mismatch.
    apply_g2on3(row, g2)
    log(f"    -> {parsed['avg_fps']} fps   [{row.get('gl_renderer','?')}]"
        f"  free={row.get('mem_avail_mb','?')}MB"
        + ("  !! " + row["notes"] if row["status"] in ("driver-mismatch", "wrong-mode",
                                                       "wrong-texture-compression",
                                                       "wrong-texture-mode",
                                                       "driver-unverified",
                                                       "wrong-texture-depth") else ""))
    return row


# --------------------------------------------------------------------------- #
# campaign
# --------------------------------------------------------------------------- #

INI_ARG_RE = re.compile(r"([^:=\[\]\s][^:=\[\]]*):([^:=\[\]\s][^:=\[\]]*)=([^\[\]]*)")


def parse_ini_args(items):
    """`--ini Section:Key=Value` (repeatable) -> {section: {key: value}}.

    Strict on purpose: a knob that is malformed and quietly dropped is an A/B
    arm measured WITHOUT its variable while its row says otherwise."""
    out = {}
    for it in items or []:
        m = INI_ARG_RE.fullmatch(str(it).strip())
        if not m:
            raise ValueError(f"--ini {it!r}: expected Section:Key=Value, e.g. "
                             "Engine.GameEngine:CacheSizeMegs=32")
        out.setdefault(m.group(1).strip(), {})[m.group(2).strip()] = m.group(3).strip()
    return out


def ue1_text(path, raw):
    """(text, codec) of a UE1 ini, decoded the way the GAME wrote it.

    Unreal engine 1 saves an ini as UTF-16LE (byte-order mark FF FE) once it
    holds one non-ASCII character; read as latin-1, every CR LF of such a file
    splits in two and the patched file no longer parses - on .124 Unreal Gold
    then opened its first-run wizard instead of the benchmark (2026-12-20,
    scripts/gameindex/cfgtext.py). Raises on a file that is already damaged
    that way: a benchmark against it measures the wizard."""
    text, codec = cfgtext.decode(raw)
    bad = cfgtext.mixed(text, codec)
    if bad:
        raise RetroProtocolError(f"{path}: {bad}. Restore it from the staged library "
                                 f"before benchmarking")
    return text, codec


def ini_value(text, section, key):
    """The value of `key` in the FIRST copy of [section] (the copy UE1 reads),
    or None when the section or the key is absent. Keys compare
    case-insensitively, as UE1 reads them."""
    sec = None
    first_seen = set()
    for line in text.splitlines():
        st = line.strip()
        if st.startswith("[") and st.endswith("]"):
            if sec is not None:
                first_seen.add(sec)
            sec = st[1:-1]
            continue
        if sec == section and section not in first_seen and "=" in st:
            k, v = st.split("=", 1)
            if k.strip().lower() == key.lower():
                return v.strip()
    return None


def ini_set_values(text, values):
    """Set {section: {key: value}} in the FIRST copy of each section; a value
    of None removes the key. A key the section lacks is inserted under its
    header; a section that is missing is appended."""
    lines = text.splitlines()
    out, sec, done_secs = [], None, set()
    pending = {s: dict(kv) for s, kv in values.items()}
    for line in lines:
        st = line.strip()
        if st.startswith("[") and st.endswith("]"):
            if sec in pending and sec not in done_secs:
                out += [f"{k}={v}" for k, v in pending[sec].items() if v is not None]
                pending[sec] = {}
                done_secs.add(sec)
            elif sec is not None:
                done_secs.add(sec)
            sec = st[1:-1]
            out.append(line)
            continue
        if sec in pending and sec not in done_secs and "=" in st:
            k = st.split("=", 1)[0].strip()
            hit = next((kk for kk in pending[sec] if kk.lower() == k.lower()), None)
            if hit is not None:
                v = pending[sec].pop(hit)
                if v is not None:
                    out.append(f"{k}={v}")
                continue
        out.append(line)
    if sec in pending and sec not in done_secs:
        out += [f"{k}={v}" for k, v in pending[sec].items() if v is not None]
        pending[sec] = {}
    for s, kv in pending.items():
        left = {k: v for k, v in kv.items() if v is not None}
        if left and s not in done_secs and s != sec:
            out.append(f"[{s}]")
            out += [f"{k}={v}" for k, v in left.items()]
    return "\r\n".join(out) + "\r\n"


_CVAR_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=([^\s\"]*)$")


def parse_cvar_args(items):
    """`--cvar NAME=VAL` (repeatable) -> {name: value}, in order. Strict, like
    --ini: a malformed knob that is quietly dropped is an A/B that silently
    measured nothing. A value may not hold blanks or quotes (it goes on a
    command line as `+set NAME VAL`)."""
    out = {}
    for it in items or []:
        m = _CVAR_RE.match(it)
        if not m:
            raise SystemExit(f"--cvar {it!r}: expected NAME=VALUE (no blanks or quotes in VALUE)")
        out[m.group(1)] = m.group(2)
    return out


def cvar_args(cvars):
    """' +set NAME VAL ...' for an id Tech 3 command line, or ''."""
    return "".join(f" +set {k} {v}" for k, v in (cvars or {}).items())


def cvar_knobs(cvars, title=None):
    """The --cvar knobs as a row records them. A cvar every row of `title` is
    pinned to (the id Tech 3 texture pins; with no title, texture compression,
    the one pin every such title shares) is spelled as the pin is - the engine
    reads names case-insensitively - and DROPPED when it asks for the pinned
    value: that is the same measurement as the row without it, and must not
    split into a second group or a second resume key."""
    pins = {TEXCOMP_CVAR: TEXCOMP_BENCH}
    if getattr(title, "texmode_pin", None):
        pins[TEXMODE_CVAR] = title.texmode_pin
    out = {}
    for k, v in (cvars or {}).items():
        name = _pin_name(k)
        if name in pins:
            if _same_as_pin(name, v, pins[name]):
                continue
            k = name
        out[k] = v
    return out


# The 3dfx Control Panel's environment rows (scripts/3dfx/3dfxctl/ctl_logic.h,
# store CTL_ST_ENV = HKCU\Environment) reach every program the retro agent
# starts once the agent has restarted - it inherits the user's environment at
# logon - and with it every bench run. A row must not depend on what the panel
# was last set to, so every launch batch STATES each of them: vsync off (as the
# published numbers ran), the rest unset (`set NAME=`: the stack's own default).
# A cell's --env NAME=VAL replaces one and is tagged on the row (knob_tag), so an
# A/B arm is explicit and part of the resume key; the default needs no tag, and
# is what every row before 2026-12-15 ran with on .124 (none of these was in its
# environment but FX_GLIDE_SWAPINTERVAL, which was already pinned).
# Found reviewing panel 2.2.0 (2026-12-15): its Texture compression row writes
# RETROGL_TEXCOMPRESS, which ICD 0.1.89+ reads - with "0" there (the panel's
# "Off", and its Maximum quality preset) a compressed arm
# (--cvar r_ext_compressed_textures=1) would store uncompressed textures and pass
# every check, because the game's own "compressed textures: enabled" line says
# what it ASKED for, not what the ICD stored (0.1.89: 116.7 against 109.7 fps).
# Not seen on a row: no recorded run's versions.json shows the name in .124's
# environment.
# FX_LOD_BIAS and FX_GLIDE_SWAPPENDINGCOUNT move the fps as well.
# tests/python/test_v56k_bench.py holds this list to the panel's table.
BENCH_ENV = {
    "FX_GLIDE_SWAPINTERVAL": "0",
    "FX_GLIDE_SWAPPENDINGCOUNT": "",
    "FX_GLIDE_NO_PLUGIN": "",
    "FX_GAMMA": "",
    "FX_DITHER": "",
    "FX_LOD_BIAS": "",
    **ICD_ENV_PINS,     # RETROGL_TEXCOMPRESS "": our ICD stores what the game asks
    **GLIDE_KEY_PINS,   # a blank: the panel's gated Glide-key rows read as unset
}


def bench_env(cfg, extra=None):
    """The environment one launch batch sets, as `set NAME=VALUE` lines (an
    empty value UNSETS the name): the cell's AA configuration, BENCH_ENV, then
    the cell's --env knobs, which win."""
    env = {"SSTH3_SLI_AA_CONFIGURATION": str(cfg), **BENCH_ENV}
    env.update(extra or {})
    return env


def knob_tag(env_extra, ini, cvars=None, title=None):
    """The A/B knobs a cell runs with, in the form the row's `engine` carries
    them. It is part of the RESUME KEY: until 2026-12-05 the key ignored the
    knobs, so a cell measured with one value made a later run with ANOTHER
    value in the same outdir skip that cell as "already measured". The cvar
    knobs as cvar_knobs() records them."""
    parts = []
    if env_extra:
        parts.append("[env " + " ".join(f"{k}={v}" for k, v in env_extra.items()) + "]")
    flat = [(sec, k, v) for sec, kv in (ini or {}).items() for k, v in kv.items()]
    if flat:
        parts.append("[ini " + " ".join(f"{sec}:{k}={v}" for sec, k, v in flat) + "]")
    cv = cvar_knobs(cvars, title)
    if cv:
        parts.append("[cvar " + " ".join(f"{k}={v}" for k, v in cv.items()) + "]")
    return " ".join(parts)


def row_knobs(engine):
    """The knob tag a recorded row was measured with (see knob_tag), its cvar
    knobs as cvar_knobs() records them now - a row an earlier run tagged
    `[cvar r_ext_compressed_textures=0]` (the 2026-12-15 matrix) is the pinned
    measurement, and resumes as one."""
    out = []
    for tag in re.findall(r"\[(?:env|ini|cvar) [^\]]*\]", engine or ""):
        if tag.startswith("[cvar "):
            cv = cvar_knobs(dict(kv.split("=", 1) for kv in tag[6:-1].split() if "=" in kv))
            if not cv:
                continue
            tag = "[cvar " + " ".join(f"{k}={v}" for k, v in cv.items()) + "]"
        out.append(tag)
    return " ".join(out)


def load_done(csv_path):
    done = set()
    rows = []
    if csv_path.exists():
        with csv_path.open(newline="") as fh:
            for r in csv.DictReader(fh):
                rows.append(r)
                if r.get("status") == "ok":
                    done.add((r["title"], r.get("api", ""), r["res"],
                              r["colordepth"], r["aa_cfg"],
                              row_knobs(r.get("engine", ""))))
    return done, rows


def migrate_header(csv_path):
    """Rewrite an existing CSV whose header predates a column change.

    append_row writes the header only when the file does not exist, so adding a
    column to CSV_COLS mid-campaign silently writes NEW rows in the NEW order
    underneath the OLD header - every field after the inserted one shifts by
    one and the file reads as garbage while looking perfectly well-formed.
    That happened here when `api` was added, so the migration is not
    hypothetical.  Old rows are preserved and read back through their OWN
    header, then rewritten under the current one.
    """
    if not csv_path.exists():
        return
    with csv_path.open(newline="") as fh:
        rd = csv.reader(fh)
        try:
            have = next(rd)
        except StopIteration:
            return
        if have == CSV_COLS:
            return
        rows = [dict(zip(have, r)) for r in rd]
    backup = csv_path.with_suffix(".csv.pre-migration")
    csv_path.replace(backup)
    with csv_path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_COLS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in CSV_COLS})
    log(f"migrated {csv_path.name} to the current columns "
        f"({len(rows)} row(s) kept; previous file at {backup.name})")


def _where(e):
    """'func:line' of the innermost traceback frame inside this script."""
    import traceback
    here = os.path.basename(__file__)
    frames = [f for f in traceback.extract_tb(e.__traceback__)
              if os.path.basename(f.filename) == here]
    return " > ".join(f"{f.name}:{f.lineno}" for f in frames[-3:])


def append_row(csv_path, row):
    new = not csv_path.exists()
    with csv_path.open("a", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_COLS, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerow({k: row.get(k, "") for k in CSV_COLS})


def _lock_path(ip):
    return Path(__file__).resolve().parent / "results" / f".box-{ip}.lock"


def _take_box_lock(ip, outdir):
    import os
    p = _lock_path(ip)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"pid": os.getpid(), "started": datetime.now(timezone.utc).isoformat(),
                             "outdir": str(outdir)}))
    return p


async def amain(args):
    _take_box_lock(args.host, args.outdir)
    box = Box(args.host)
    inst, prof = await find_display_instance(box)
    glide_key = GLIDE_KEY_TMPL.format(inst=inst)
    gpu = prof.get("gpu", {})
    log(f"box {args.host} {prof.get('hostname')}  agent {prof.get('agent_version')}")
    # A crash must fail the CELL, not the box: the Windows crash dialog sits
    # behind the exclusive fullscreen surface and reads as a wedge. Idempotent,
    # read back; HKLM so it survives reboots (not a re-image).
    try:
        import v56k_diag
        log(f"crash dialogs suppressed: {await v56k_diag.errors_quiet(box)}")
    except Exception as e:
        log(f"(could not suppress crash dialogs: {type(e).__name__})")
    log(f"gpu  {gpu.get('name')}  {gpu.get('vram_mb')} MB  "
        f"({gpu.get('pci_ven')}:{gpu.get('pci_dev')})")
    log(f"glide settings key: HKLM\\{glide_key}")

    if "121a" not in str(gpu.get("pci_ven", "")).lower():
        log("REFUSING: this is not a 3dfx card - the whole AA axis is VSA-100 specific")
        return 2

    args.outdir.mkdir(parents=True, exist_ok=True)
    csv_path = args.outdir / "results.csv"
    migrate_header(csv_path)
    done, _ = load_done(csv_path)
    if done:
        log(f"resuming: {len(done)} completed run(s) already recorded")

    if not args.no_quiesce:
        log("quiescing background processes")
        await quiesce(box)

    titles = [TITLES[t](api) if api else TITLES[t]() for t, api in args.titles]
    env_extra = dict(e.split("=", 1) for e in (getattr(args, "env", None) or []))
    ini = parse_ini_args(getattr(args, "ini", None))
    if ini:
        cannot = [t.tid for t in titles if not getattr(t, "supports_ini_overrides", False)]
        if cannot:
            log(f"REFUSING: --ini given, but {', '.join(cannot)} cannot apply ini "
                "knobs - its rows would claim a variable the run never had")
            return 2
    if not args.allow_hazards:
        for c in [c for c in args.configs if c in HAZARD_CONFIGS]:
            log(f"cfg {c} EXCLUDED (measured killer): {HAZARD_CONFIGS[c]}")
        for c in [c for c in args.configs if c in SUSPECT_CONFIGS]:
            log(f"cfg {c} EXCLUDED (untested, not proven bad): {SUSPECT_CONFIGS[c]}")
        args.configs = [c for c in args.configs
                        if c not in HAZARD_CONFIGS and c not in SUSPECT_CONFIGS]
    matrix = [(t, w, h, d, c)
              for t in titles
              for (w, h) in args.resolutions
              for d in args.depths
              for c in args.configs]
    log(f"matrix: {len(matrix)} run(s)")

    # ---- what is under test, captured before a single frame is drawn ------ #
    log("capturing software versions (driver files, game binaries, OS, agent)")
    versions = await collect_versions(box, glide_key)
    eff = (versions.get("glide_settings") or {}).get("effective") or {}
    log("  Glide settings in force (env > HKCU > HKLM 3dfxvs\\Device0\\glide): " +
        (" ".join(f"{k}={eff[k]}" for k in sorted(eff)) or "none found"))
    # ...except where every launch batch states the value itself (BENCH_ENV and
    # the --env knobs): the registry's value for one of those never reaches a run
    launch = bench_env("<per cell>", dict(e.split("=", 1) for e in (args.env or [])))
    versions["launch_env"] = launch
    log("  every launch batch sets: " +
        " ".join(f"{k}={v}" if v.strip() else f"{k}=(blank: unset, over the Glide key)" if v
                 else f"{k}=(unset)" for k, v in launch.items()) +
        " - a value above for one of these names does not reach a run")
    # ...and say it LOUDLY for the panel's gated Glide-key rows: a value set there for an
    # A/B (the AA filter, the OSD) is blanked in every launch - the run is the stock path
    blanked = glide_key_values_blanked(versions.get("glide_settings"), launch)
    versions["glide_key_blanked"] = blanked
    if glide_settings_unread(versions.get("glide_settings")):
        # (2.4.2) every key Glide reads failed: {} here means "not checked"
        versions["glide_key_blanked"] = None
        log("  !!! NOT CHECKED: no key Glide reads could be read - whether a Glide-key value "
            "is blanked in these runs is unknown")
    for name, where in sorted(blanked.items()):
        log(f"  !!! NOT APPLIED: {name} is set ({', '.join(where)}), but every launch blanks it "
            f"(GLIDE_KEY_PINS) - these runs get the build's DEFAULT path. To measure it, pass "
            f"--env {name}=<value> per cell (tagged on the row).")
    versions["titles"] = {}
    for t in titles:
        versions["titles"][t.tid] = await title_identity(box, t)
        ti = versions["titles"][t.tid]
        log(f"  {t.name}: {ti.get('path','?')}  {ti.get('size','?')} B  "
            f"md5 {str(ti.get('md5','?'))[:12]}")
    # Name the kernel pair that is BOUND, not whichever is installed: with
    # vcr-kmd bound, the vendor's 3dfxvs.dll is still on disk and its md5
    # identified nothing that drew (the first vcr-kmd rows, 2026-09-26).
    ours = "vcr-kmd" in str((versions.get("display_class") or {}).get("ProviderName", ""))
    for n in ("glide3x", "icd") + (("vcr_display", "vcr_miniport") if ours
                                   else ("display", "miniport")):
        f = versions["files"].get(n, {})
        log(f"  {n}: {f.get('size','?')} B  md5 {str(f.get('md5','?'))[:12]}")
    # Filled per title once its identity probe has staged the game-local DLLs,
    # so the sidecar names the driver that drew rather than the one installed.
    versions["effective"] = {}

    def write_versions():
        (args.outdir / "versions.json").write_text(json.dumps(versions, indent=2))

    write_versions()
    log(f"versions -> {args.outdir / 'versions.json'}")

    checked, blocked = {}, {}
    for i, (t, w, h, d, c) in enumerate(matrix, 1):
        # Once per title: what Glide is sitting beside this game's exe?  A
        # wrong one either bypasses the card silently or takes the box down.
        if t.tid not in checked:
            ident = getattr(t, "identify", None)
            if ident is not None:
                try:
                    await ident(box)       # so the resume key below uses the MEASURED label
                except Exception as e:
                    log(f"    (identity probe failed for {t.tid}: {type(e).__name__})")
            ok, why = await preflight_title_dlls(box, t, args.allow_open_glide)
            checked[t.tid] = why
            if not ok:
                blocked[t.tid] = why
            # After identify(), so a game-local ICD/Glide is on the box and
            # hashes as itself. Every row of this title is stamped from here.
            try:
                eff = await collect_effective_drivers(box, t)
                versions["effective"][t.tid] = eff
                log(f"    {t.tid} loads icd {eff['icd']['path']} "
                    f"md5 {str(eff['icd']['md5'])[:12]}, glide3x "
                    f"{eff['glide3x']['path']} md5 {str(eff['glide3x']['md5'])[:12]}"
                    + (f" - {eff['glide3x_source']}" if eff.get("glide3x_source") else ""))
                write_versions()
            except Exception as e:
                log(f"    (effective driver probe failed for {t.tid}: {type(e).__name__})")
        if t.tid in blocked:
            row = {k: "" for k in CSV_COLS}
            row.update({"stamp": datetime.now(timezone.utc).isoformat(),
                        "title": t.name, "api": getattr(t, "api", ""),
                        "res": f"{w}x{h}", "width": w, "height": h,
                        "colordepth": d, "aa_cfg": c,
                        "chips": AA_CONFIGS[c]["chips"],
                        "samples": AA_CONFIGS[c]["samples"],
                        "aa_label": AA_CONFIGS[c]["label"],
                        "status": "blocked-unsafe-game-local-dll",
                        "notes": blocked[t.tid]})
            append_row(csv_path, row)
            continue

        key = (t.name, getattr(t, "api", ""), f"{w}x{h}", str(d), str(c),
               knob_tag(env_extra, ini, parse_cvar_args(getattr(args, "cvar", None)), t))
        if args.resume and key in done:
            log(f"[{i}/{len(matrix)}] skip (already measured) {key}")
            continue
        log(f"[{i}/{len(matrix)}]")
        try:
            row = await run_one(box, t, w, h, d, c, glide_key, args, versions)
            if row.get("status") == "process-exited" and "glide3x!" in (row.get("notes") or ""):
                # AmigaMerlin's Glide sometimes gets a dead board mapping in
                # grGlideInit (ioRegs -> unmapped); the very next launch works.
                # Keep the failed row - it is a real event - and try once more.
                append_row(csv_path, row)
                log("    glide3x init fault - retrying the cell once")
                await asyncio.sleep(10)
                row = await run_one(box, t, w, h, d, c, glide_key, args, versions)
        except Exception as e:                      # keep the campaign alive
            row = {k: "" for k in CSV_COLS}
            row.update({"stamp": datetime.now(timezone.utc).isoformat(),
                        "title": t.name, "res": f"{w}x{h}", "colordepth": d,
                        "aa_cfg": c, "chips": AA_CONFIGS[c]["chips"],
                        "samples": AA_CONFIGS[c]["samples"],
                        "aa_label": AA_CONFIGS[c]["label"],
                        "api": getattr(t, "api", ""),
                        "status": f"error: {type(e).__name__}: {e}",
                        # a bare TimeoutError says nothing: name the call
                        # that timed out (innermost frame in this file)
                        "notes": _where(e)})
            log(f"    !! {row['status']}  at {row['notes']}")
            # A runner that died mid-cell may have left its game RUNNING
            # (2026-12-19: doom3.exe was still up through the next two cells
            # of the round, which then measured beside it). Close it now -
            # WM_CLOSE first, as after every run - and say what happened.
            try:
                gone = await graceful_kill(box, t.proc, wait_s=close_wait_s(None, t))
                row["notes"] += (f"; after the error {t.proc} was closed or not running" if gone
                                 else f"; after the error {t.proc} had to be FORCE-killed")
            except Exception as ke:
                row["notes"] += (f"; could not close {t.proc} after the error "
                                 f"({type(ke).__name__}) - LATER CELLS MAY RUN BESIDE IT")
            log(f"    {row['notes'].rsplit('; ', 1)[-1]}")
        if checked.get(t.tid) and not row.get("notes"):
            row["notes"] = checked[t.tid]
        append_row(csv_path, row)

        # An --ini knob is put back after EVERY cell, whatever happened to it
        # (a launch that failed never reaches the title's own cleanup). A knob
        # left in the game's ini would silently ride into every later run of
        # this title, which records no knob at all.
        restore = getattr(t, "restore_ini_overrides", None)
        if restore is not None and getattr(t, "ini_overrides", None):
            try:
                log(f"    {await restore(box)}")
            except Exception as e:
                log(f"!! INI KNOBS NOT RESTORED in {getattr(t, 'ini', '?')}: "
                    f"{type(e).__name__}: {e}")
                log("   Every later run of this title would inherit them, so "
                    "stopping here. The staged copy is beside it as .v56kbak.")
                if not await agent_alive(box):
                    log("AGENT IS NOT ANSWERING - that is why; it needs restarting on the machine.")
                return 5

        # The game's configs go back after EVERY cell as well (Quake III, RtCW -
        # see the id Tech 3 section): the engine saved the run's settings on its
        # first frame, and run_one's own cleanup is never reached when the
        # launch or the run raised, or the game would not die. Whatever the
        # row's status; before the board and agent checks below, which may end
        # the campaign; a failure is said and the campaign goes on.
        await put_back_after_cell(box, t)

        # A wedged fullscreen Glide context can take the agent process with it,
        # and on XP nothing restarts it - the Run key only fires at logon.  So
        # liveness is checked with a protocol PING between runs and a dead
        # agent STOPS the campaign: every later cell would fail identically
        # and the CSV would fill with noise that looks like driver results.
        # A cell that failed might be a bad config OR a board already wedged
        # by an earlier cell. Recording the former when it is the latter is how
        # six false verdicts got produced on .124.
        if row.get("status") not in ("ok", "unsupported-by-engine",
                                     "blocked-unsafe-game-local-dll"):
            health = await board_alive(box)
            if health is False:
                log("THE BOARD IS WEDGED - Glide will not initialise at all.")
                log("  Every later cell would fail for this reason and be "
                    "blamed on its own config, so stopping here.")
                log("  Reboot the box, then re-run to resume. One AA config "
                    "per boot is the only sound way to sweep them.")
                row["notes"] = ((row.get("notes") or "") +
                                " | board wedged after this cell").strip()
                append_row(csv_path, row)
                return 4
            if health is None:
                log("    (could not determine board health)")

        if not await agent_alive(box):
            log("AGENT IS NOT ANSWERING - stopping the campaign here.")
            log("  135/139/445 open with 9898 refused means the agent died, not "
                "the box; it needs restarting on the machine.")
            log(f"  {len(matrix) - i} run(s) not attempted; re-run to resume.")
            return 3

    # restore the card to its 4-chip no-AA default so the box is left usable
    await apply_aa_config(box, glide_key, 5)
    for dest in await unstage_local_glide(box):
        log(f"removed the staged {dest} - the title is back on the box's own Glide")
    log(f"done. results: {csv_path}")
    return 0


def parse_res_list(s):
    out = []
    for part in s.split(","):
        part = part.strip()
        if not part:
            continue
        w, h = part.lower().split("x")
        out.append((int(w), int(h)))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", required=True)
    ap.add_argument("--titles", default="quake3",
                    help="comma list of " + ",".join(TITLES))
    ap.add_argument("--resolutions", default="640x480,800x600,1024x768,1280x1024,1600x1200")
    ap.add_argument("--depths", default="16")
    ap.add_argument("--configs", default="0,1,2,3,4,5,6,7,8",
                    help="SSTH3_SLI_AA_CONFIGURATION values (chips x AA)")
    ap.add_argument("--max-run", type=float, default=420.0,
                    help="seconds to wait for a run's fps line")
    ap.add_argument("--stall-after", type=float, default=100.0,
                    help="give up on a run whose log has not grown for this "
                         "long (a hung GL/Glide init, not a slow demo)")
    ap.add_argument("--outdir", default=None)
    ap.add_argument("--no-resume", dest="resume", action="store_false")
    ap.add_argument("--no-quiesce", action="store_true")
    ap.add_argument("--env", action="append", default=[], metavar="KEY=VAL",
                    help="extra environment for the game's launch .bat (repeatable); "
                         "recorded in the row's notes so an A/B is never anonymous. Every launch "
                         "states the 3dfx Control Panel's environment rows (BENCH_ENV: "
                         "FX_GLIDE_SWAPINTERVAL=0, the rest unset - RETROGL_TEXCOMPRESS too, so our "
                         "ICD stores what the game asks for) and --env replaces one: "
                         "RETROGL_TEXCOMPRESS=0 measures the panel's 'Off'")
    ap.add_argument("--cvar", action="append", default=[], metavar="NAME=VAL",
                    help="an engine cvar for this run, as +set on the command line (repeatable; "
                         "Quake III and RtCW), e.g. r_primitives=1. Recorded in the row and "
                         "the resume key. The rows pin r_ext_compressed_textures 0 and r_textureMode "
                         "(Quake III GL_LINEAR_MIPMAP_NEAREST, RtCW GL_LINEAR_MIPMAP_LINEAR); a knob "
                         "replaces its pin (r_ext_compressed_textures=1 is the compressed arm), the "
                         "log must say it ran that way, and a knob equal to the pin is no knob")
    ap.add_argument("--ini", action="append", default=[], metavar="SECTION:KEY=VAL",
                    help="a key in the game's own ini for this run (repeatable; "
                         "Unreal Engine 1 titles), e.g. Engine.GameEngine:CacheSizeMegs=32. "
                         "Recorded in the row and the resume key, and put back "
                         "(read back) after every cell")
    ap.add_argument("--engine-shot", action="store_true",
                    help="Unreal Tournament 436: one engine screenshot (UE1's Shot, F11) mid-demo, kept "
                         "as <cell>-shot.png and noted on the row. Under multi-chip AA our glide3x refuses "
                         "the read unless --env RETRO_GLIDE_AA_LFB_READ=1; vcrctl fbshot never reads there")
    ap.add_argument("--allow-hazards", "--allow-8xaa", dest="allow_hazards",
                    action="store_true",
                    help="include the configs known or suspected to wedge the "
                         "driver (2, 3, 4, 8 on .191). Each may cost a trip to "
                         "the machine - never set this unattended.")
    ap.add_argument("--allow-open-glide", action="store_true",
                    help="run a title even when the clean-room Glide is staged "
                         "beside it. It hard-freezes this board and needs a "
                         "physical power cycle - never set this unattended.")
    args = ap.parse_args()

    specs = []
    for spec in args.titles.split(","):
        spec = spec.strip()
        if not spec:
            continue
        tid, _, api = spec.partition(":")
        if tid not in TITLES:
            ap.error(f"unknown title {tid!r}; have {sorted(TITLES)}")
        specs.append((tid, api or None))
    args.titles = specs
    args.resolutions = parse_res_list(args.resolutions)
    args.depths = [int(x) for x in args.depths.split(",")]
    args.configs = [int(x) for x in args.configs.split(",")]
    for c in args.configs:
        if c not in AA_CONFIGS:
            ap.error(f"config {c} is not one of {sorted(AA_CONFIGS)}")
    # Both refused HERE, before the box is touched: amain quiesces the box before it reads --env
    # (a KEY with no '=' used to crash it there), and a UE1 Glide cell's FX_G2ON3_LOG is deleted
    # on the box by prepare() - a folder, a wildcard or a relative path must never get that far.
    bad_env = [e for e in args.env if "=" not in e]
    if bad_env:
        ap.error(f"--env takes KEY=VAL, got {bad_env}")
    g2on3_probs = ue1_g2on3_env_problems(args.titles, dict(e.split("=", 1) for e in args.env))
    if g2on3_probs:
        ap.error(" | ".join(g2on3_probs))
    args.outdir = Path(args.outdir) if args.outdir else \
        Path(__file__).resolve().parent / "results" / f"v56k_{args.host}"

    try:
        raise SystemExit(asyncio.run(amain(args)))
    finally:
        try:
            _lock_path(args.host).unlink()
        except OSError:
            pass


if __name__ == "__main__":
    main()
