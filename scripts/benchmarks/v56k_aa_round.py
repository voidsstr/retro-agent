#!/usr/bin/env python3
"""
v56k_aa_round.py - ONE unattended anti-aliasing round on the Voodoo 5 6000.

One AA setting (Glide's SSTH3_SLI_AA_CONFIGURATION, 4 chips: 6 = 2x, 7 = 4x,
8 = 8x) per CLEAN boot, as the first Glide work of that boot:

  1. scripts/fleet/safe-reboot.py (activation check + PXE hold), a completed
     PING, then a settle period;
  2. preflight: no Glide game running, Diag\\SliAALive 0 (a 1 means the last AA
     session never ended - a freeze record, not a state to run on top of),
     Diag\\SliPersistAll 0 (the ~9 s diagnostic enable that garbles the screen);
  3. arm Diag\\SliAA = 1 and READ IT BACK (vcr-kmd refuses every AA request
     while it is 0 - VCR_SLI_EDENIED, reason AA_OFF);
  4. the timed cells, one v56k_bench.py per cell (a warm-up first per title:
     a cold first run reads low), fill before any read-back;
  5. the matched-frame screenshots (v56k_shots.py --no-reboot): the engine's
     own capture at a fixed demo frame, lossless, our ICD - these READ the
     anti-aliased framebuffer back, which is why they come last;
  6. ALWAYS, if the box still answers: Diag\\SliAA = 0 and cfg 5 in both Glide
     keys, each read back, and the kernel's ring saved.

Between steps the agent must answer a PING. A box that stops answering in the
middle of an AA round has frozen: the round stops, says so, and leaves the
recovery to the kernel (SliAALive makes the next boot disarm AA by itself)
and to a person (a frozen .124 needs its power cut).

User authorisation, 2026-12-15: "the aa runs can be unsupervised - you have a
process of restarting the right way before testing so you can do that."

OUR h5 Glide's AA resolve filters (fork retro3dfx-quincunx, `--aaf K=V`;
voodoo-cleanroom/docs/research/doom3-v5/impl-quincunx.md). Review 2026-12-16:
  - the switches go to each cell through the PROCESS ENVIRONMENT (`--env`,
    which Glide's hwcGetenv reads first): they end with the game, and every
    row carries them in its knob tag. A FX_GLIDE_AA_* value found in a glide
    key (or the environment keys) is a leftover that would silently apply to
    every later AA open: the preflight refuses it (--remove-aaf-leftovers
    deletes it, read back absent) and the disarm tail always deletes them;
  - a filter that WRITES a feeder's overlay scaler (FX_GLIDE_AA_FILTER=
    qx_sharp|qx_smooth at cfg 7) puts a never-tried video state on a board
    that has frozen hard before (a power cycle): its first rounds run
    --attended, with FX_GLIDE_TRACE=2 (flushed steps) - --filter-proven only
    after an attended round of that filter ran clean. FX_GLIDE_AA_FILTER_PULSE
    / _THOLD (restart a live feeder's video processor / its pixel FIFO) run
    ONLY --attended, never in a sweep;
  - each cell is judged by C:\\glideaa.log (deleted before it, downloaded
    after it): no log = the AAF Glide never ran (an :allours title stages its
    own glide3x.dll beside the game - refused unless V56K_CLEANROOM_GLIDE is an
    AAF build; a Glide 2 lane never reaches glide3x - refused);
    a BOARD STATE CHANGED line stops the round; a filter round in which no cell
    went ACTIVE fails;
  - a read that FAILED is never "nothing there": a key is absent only on the
    agent's own "Cannot open key", a file only on its "Cannot open file: error
    2/3". A key that could not be read refuses the preflight and makes the
    disarm's read-back not "ok"; a log that could not be read stops the round
    (it is not "the Glide never ran"); a deletion is proven by the agent saying
    the file is gone.

OUR h5 Glide's per-chip AA SAMPLE DUMP (fork retro3dfx-aafscan, `--aa-dump
SETS`; voodoo-cleanroom/docs/research/doom3-v5/impl-aafscan.md): the round's
captures are dump cells instead of the shots - one Quake III matched-frame
capture each (v56k_shots.py, r_ignorehwgamma 1), the dump armed in its process
environment (RETRO_GLIDE_AA_DUMP + RETRO_GLIDE_AA_LFB_READ=1, lock:1 - the
engine's own screenshot lock), chip 0 carrying the sample the cell names. Every
file is DOWNLOADed, its size and CRC-32 checked, the remote copy removed and
proven gone; each cell is judged by its own C:\\glideaa.log; the first cell
that is not clean stops the round. The FIRST dump round AT EACH CFG (and each
--dump-regs level) runs --attended with FX_GLIDE_TRACE=2; a clean one is
recorded in voodoo-cleanroom/vcr-kmd/evidence/aadump_proven.json, and only a
cfg recorded there may run --dump-proven. --dump-regs defaults to 0 (the
safety reads only); 1 reads the slaves' video registers and needs the box's
vcr-kmd Diag\\AaDumpSlaveRegs = 1, which the lead sets once impl-quincunx's
Round B ran clean. voodoo-cleanroom/tools/aaf_scanout.py then runs over the
dumps (scanout/report.json), V0 (each cell's own TGA) included.

Usage:
    python3 v56k_aa_round.py --host 192.168.1.124 --cfg 7 --outdir <repo dir>
    python3 v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot --outdir ...  # no-AA reference
    python3 v56k_aa_round.py ... --dry-run          # print the plan, touch nothing
    python3 v56k_aa_round.py --host 192.168.1.124 --cfg 7 --aaf FX_GLIDE_AA_FILTER=qx_sharp \\
        --attended --outdir <repo dir>                  # the FIRST Q4 sharper round
    python3 v56k_aa_round.py --host 192.168.1.124 --cfg 7 --aa-dump stock,q4,cfg6,a1 \\
        --attended --outdir <repo dir>                  # the FIRST cfg 7 sample-dump round
    python3 v56k_aa_round.py --host 192.168.1.124 --cfg 6 --aa-dump plain \\
        --attended --outdir <repo dir>                  # V4's cfg 6 read-back (first at cfg 6)
"""

import argparse
import asyncio
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO))
from client.retro_protocol import RESP_ERROR, RESP_OK_BINARY, RetroConnection  # noqa: E402

SECRET = "retro-agent-secret"
DIAG = r"SYSTEM\CurrentControlSet\Services\vcrmp\Diag"
GLIDE_SVC_KEY = r"SYSTEM\CurrentControlSet\Services\3dfxvs\Device0\glide"
CLASS_GUID = r"SYSTEM\CurrentControlSet\Control\Class\{4D36E968-E325-11CE-BFC1-08002BE10318}"
VCRCTL = r"C:\vcr\vcrctl.exe"

LABEL = {5: "4chip-noaa", 6: "4chip-2xaa", 7: "4chip-4xaa", 8: "4chip-8xaa"}
AA_CFGS = {6, 7, 8}
# 1 = a malformed 4-chip request that froze the box (2026-09-26); 3 and 4 are
# 2-chip AA shapes never measured in a clean boot. Not for an unattended round.
REFUSED_CFGS = {1, 3, 4}

GLIDE_APPS = ("quake3.exe", "quake2.exe", "hl.exe", "wolfmp.exe", "wolfsp.exe",
              "serioussam.exe", "unrealtournament.exe", "unreal.exe",
              "ioquake3.x86.exe", "glquake.exe", "3dfxctl.exe", "glidelab.exe",
              "d3dprobe.exe", "shock2.exe")

# (name, bench title, WxH, depth, extra v56k_bench args). Cheap, well-trodden
# cells first; the 1600x1200 ones (the most memory per chip under AA) last.
Q3NC = ["--cvar", "r_ext_compressed_textures=0"]    # like-for-like with the published rows
DEFAULT_CELLS = [
    ("q3_warm", "quake3:retrogl", "1024x768", 32, Q3NC),
    ("q3_640x32", "quake3:retrogl", "640x480", 32, Q3NC),
    ("q3_800x32", "quake3:retrogl", "800x600", 32, Q3NC),
    ("q3_1024x16", "quake3:retrogl", "1024x768", 16, Q3NC),
    ("q3_1024x32", "quake3:retrogl", "1024x768", 32, Q3NC),
    ("q3_1280x32", "quake3:retrogl", "1280x1024", 32, Q3NC),
    ("q2_warm", "quake2:retrogl", "1024x768", 16, []),
    ("q2_800x16", "quake2:retrogl", "800x600", 16, []),
    ("q2_1024x16", "quake2:retrogl", "1024x768", 16, []),
    ("q2_1024x32", "quake2:retrogl", "1024x768", 32, []),
    ("q2_1280x32", "quake2:retrogl", "1280x960", 32, []),
    ("ut_warm", "ut99:glide", "1024x768", 16, []),
    ("ut_800x16", "ut99:glide", "800x600", 16, []),
    ("ut_1024x16", "ut99:glide", "1024x768", 16, []),
    ("tse_warm", "serioussam2", "1024x768", 32, []),
    ("tse_1024x32", "serioussam2", "1024x768", 32, []),
    ("tse_1024x16", "serioussam2", "1024x768", 16, []),
    ("cs_warm", "cs16", "1024x768", 32, []),
    ("cs_1024x32", "cs16", "1024x768", 32, []),
    ("rtcw_warm", "rtcw:retrogl", "1024x768", 32, []),
    ("rtcw_1024x32", "rtcw:retrogl", "1024x768", 32, []),
    ("q3_1600x32", "quake3:retrogl", "1600x1200", 32, Q3NC),
    ("q2_1600x16", "quake2:retrogl", "1600x1200", 16, []),
]
DEFAULT_SHOTS = {"games": "quake3,quake2", "res": "640x480,800x600,1024x768", "depth": 32}

# ---- our h5 Glide's AA resolve filters (--aaf) ------------------------------
# Any value of these three - "0" included - turns the Glide hooks on.
AAF_SWITCHES = ("FX_GLIDE_AA_FILTER", "FX_GLIDE_AA_LOD_BIAS", "FX_GLIDE_AA8_ROOKS")
# read only when a filter is about to be written; the two that change a LIVE
# feeder's video unit beyond the scaler run only with someone at the box
AAF_DIAG = ("FX_GLIDE_AA_FILTER_MODE", "FX_GLIDE_AA_FILTER_PULSE", "FX_GLIDE_AA_FILTER_THOLD",
            "FX_GLIDE_AA_FILTER_PHASE_X", "FX_GLIDE_AA_FILTER_PHASE_Y")
AAF_ATTENDED_ONLY = ("FX_GLIDE_AA_FILTER_PULSE", "FX_GLIDE_AA_FILTER_THOLD")
AAF_NAMES = AAF_SWITCHES + AAF_DIAG + ("FX_GLIDE_AA_LOG",)
AAF_LOG = r"C:\glideaa.log"
AAF_TRACE = r"C:\glideaa_trace.log"           # FX_GLIDE_TRACE_FILE of a traced round
# Where a VALUE of those names would reach a game without being on the row:
# Glide's hwcGetenv reads HKCU and then HKLM at the device's glide path (the
# 3dfxvs service key on XP - the SAME path under both roots), the panel writes
# the class key (added per box), and a reboot loads the environment keys into
# every process.
AAF_KEYS = (
    ("HKLM", GLIDE_SVC_KEY),
    ("HKCU", GLIDE_SVC_KEY),
    ("HKCU", r"Software\3Dfx Interactive\Voodoo5\glide"),
    ("HKCU", r"Environment"),
    ("HKLM", r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
)
# The resolve filter needs our h5 glide3x. Glide 2 lanes (UT/Unreal/Deus Ex
# GlideDrv: glide2x.dll) never reach it; an :allours lane stages
# V56K_CLEANROOM_GLIDE beside the game, which shadows system32.
AAF_GLIDE2_API = "glide"
AAF_MARKER = b"RETRO3DFX_CAP:FX_GLIDE_AA_FILTER="
# A read or a file check that FAILED is never "nothing there" (review follow-up,
# 2026-12-16): a key is ABSENT only when the agent answers its own "Cannot open
# key: ..." (agent/src/registry.c handle_regread), a file only on its "Cannot
# open file: error 2/3" (agent/src/files.c handle_download, CreateFileA's
# not-found codes). Anything else - no answer, another error, an unparsable
# reply - is UNREADABLE: the preflight refuses, the disarm is not "ok", the
# cell is not judged. Each is asked AAF_READ_TRIES times, AAF_RETRY_S apart.
AAF_KEY_ABSENT = "absent"
AAF_READ_TRIES = 3
AAF_RETRY_S = 2.0
FILE_ABSENT_RE = re.compile(r"Cannot open file: error (2|3)\b")
# an AAF round's default cells: Quake III on our ICD (the plan's first cells)
AAF_CELLS = [
    ("q3_warm", "quake3:retrogl", "1024x768", 32, Q3NC),
    ("q3_800x32", "quake3:retrogl", "800x600", 32, Q3NC),
    ("q3_1024x32", "quake3:retrogl", "1024x768", 32, Q3NC),
    ("q3_1024x16", "quake3:retrogl", "1024x768", 16, Q3NC),
]


# ---- our h5 Glide's per-chip AA SAMPLE DUMP (--aa-dump) ----------------------
# Fork branch retro3dfx-aafscan; voodoo-cleanroom/docs/research/doom3-v5/
# impl-aafscan.md. Each dump cell is ONE matched-frame Quake III capture
# (v56k_shots.py: timedemo, `wait 400`, the engine's own screenshot) whose
# process environment arms the dump: the Glide copies the frame inside the
# screenshot's own READ lock (lock:1 - the read proven on .124 on 2026-12-15),
# chip 0 carrying the sample the cell names (FX_GLIDE_AA4_OFFSET_X0/_Y0), and
# writes it with the registers it read back. The round downloads every file,
# checks its size and CRC-32, deletes it from the box (proven gone), and runs
# voodoo-cleanroom/tools/aaf_scanout.py over what it got.
DUMP_REMOTE = r"C:\aadump"
DUMP_SETS = ("stock", "q4", "cfg6", "a1", "plain")
# one row per clean ATTENDED dump round: a cfg (and a --dump-regs level) is
# proven only on the box, at the cfg, where such a round ran - never globally
DUMP_PROVEN = REPO / "voodoo-cleanroom" / "vcr-kmd" / "evidence" / "aadump_proven.json"
DUMP_SLAVE_GATE = "AaDumpSlaveRegs"   # vcr-kmd Diag: 1 once impl-quincunx's Round B ran clean
DUMP_GAME = "quake3"
DUMP_RES = "1024x768"
DUMP_CVARS = ("r_ignorehwgamma=1",)   # no game gamma ramp: the TGA is the raw frame (V0), the CLUT identity
# the stock rows (gpci.c's strings) and r08 7.3's Q4 positions, lower-left (MesaFX)
DUMP_STOCK_REGS = ((0x06, 0x02), (0x0a, 0x0e), (0x02, 0x0a), (0x0e, 0x06))
DUMP_CFG6_REGS = ((0x04, 0x04), (0x0c, 0x0c))
DUMP_Q4_POS = {"qx_sharp": ((-4, 0), (-8, -8), (0, 4), (4, -4)),
               "qx_smooth": ((-2, 2), (-10, -10), (2, -2), (-6, -6))}
# names a dump round passes per process, never through a key: one found in a
# key would change the samples of every later AA game (hwcGetenv reads the
# glide keys) - or, RETRO_GLIDE_AA_* in an environment key, arm a dump in
# every process after the next reboot. The preflight refuses them; the disarm
# deletes those that are never a user's setting (FX_GLIDE_AA_CLIP may be one:
# refused, not deleted; SSTH3_OVERLAYMODE is the control panel's: recorded)
DUMP_LEFTOVER_RE = re.compile(r"^(RETRO_GLIDE_AA_\w+|FX_GLIDE_AA[248]_OFFSET_[XY][0-7]|"
                              r"FX_GLIDE_SCREENSHOT_KEY|FX_GLIDE_A0_READ_ABORT|FX_GLIDE_AA_CLIP)$", re.I)
DUMP_DELETABLE_RE = re.compile(r"^(RETRO_GLIDE_AA_\w+|FX_GLIDE_AA[248]_OFFSET_[XY][0-7]|"
                               r"FX_GLIDE_SCREENSHOT_KEY|FX_GLIDE_A0_READ_ABORT)$", re.I)


def dump_reg_string(reg):
    """the FX_GLIDE_AA*_OFFSET_* string Glide parses into this 3.4 field
    (h5aadump.h h5AadRegString): (reg - 8) / 16 - GLIDE_34GETENV's inverse"""
    r = reg & 0x7f
    if r >= 64:
        r -= 128
    v = r - 8
    sign = "-" if v < 0 else ""
    v = abs(v)
    return f"{sign}{v // 16}.{(v % 16) * 625:04d}"


def dump_q4_regs(name):
    """a Q4 table's aaCtrl fields for the lower-left origin (v = -s, v_y = +s_y)"""
    return tuple(((-sx + 8) & 0x7f, (sy + 8) & 0x7f) for sx, sy in DUMP_Q4_POS[name])


def dump_cells(sets):
    """[{name, as, env}] for the asked sets. Every Q4 cell renders with the
    filter OFF (an LFB read never meets a filtered feeder) and FX_GLIDE_AA_CLIP=0
    as a filtered open would; the cfg6 cells are row 10's samples A and B,
    captured at cfg 7 for the V4 check (the cfg 6 read-back is the 'plain'
    cell of a cfg 6 boot)"""
    out = []

    def cell(name, as_, reg=None, extra=None):
        env = {}
        if reg is not None:
            env["FX_GLIDE_AA4_OFFSET_X0"] = dump_reg_string(reg[0])
            env["FX_GLIDE_AA4_OFFSET_Y0"] = dump_reg_string(reg[1])
        env.update(extra or {})
        out.append({"name": name, "as": as_, "env": env})

    for st in sets:
        if st == "plain":
            cell("plain", "own")
        elif st == "stock":
            cell("stock_k0", "own")
            cell("stock_k0_again", "own")                       # V1: the same cell twice
            cell("stock_k0_explicit", "stock:0", DUMP_STOCK_REGS[0])   # V2: its own string, explicit
            for c in (1, 2, 3):
                cell(f"stock_k{c}", f"stock:{c}", DUMP_STOCK_REGS[c])
        elif st == "q4":
            for name in ("qx_sharp", "qx_smooth"):
                for c, reg in enumerate(dump_q4_regs(name)):
                    cell(f"{name}_k{c}", f"{name}:{c}", reg, {"FX_GLIDE_AA_CLIP": "0"})
        elif st == "cfg6":
            cell("cfg6_A", "cfg6:0", DUMP_CFG6_REGS[0])
            cell("cfg6_B", "cfg6:1", DUMP_CFG6_REGS[1])
        elif st == "a1":
            for c in range(4):
                cell(f"a1_k{c}", "own" if c == 0 else f"stock:{c}",
                     None if c == 0 else DUMP_STOCK_REGS[c], {"SSTH3_OVERLAYMODE": "-1"})
    return out


def parse_dump_sets(text):
    sets = [x.strip().lower() for x in str(text or "").split(",") if x.strip()]
    bad = [x for x in sets if x not in DUMP_SETS + ("all",)]
    if not sets or bad:
        raise ValueError(f"--aa-dump {text!r}: a comma list of {', '.join(DUMP_SETS)} (or all)")
    if "all" in sets:
        return ["stock", "q4", "cfg6", "a1"]
    return sets


def load_dump_proven(path=None):
    """the rows of the proven ledger: [] when the file does not exist; a file
    that is there and cannot be read is never "nothing proven" - ValueError"""
    path = Path(path or DUMP_PROVEN)
    if not path.exists():
        return []
    try:
        rows = json.loads(path.read_text())
    except (OSError, ValueError) as e:
        raise ValueError(f"{path} could not be read ({e}) - no cfg can be taken as proven")
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ValueError(f"{path} is not a list of rows - no cfg can be taken as proven")
    return rows


def dump_proven_row(rows, host, cfg, regs):
    """the clean attended round that proves (host, cfg) at this --dump-regs
    level (a round at a higher level proves the lower ones), or None"""
    for r in rows or ():
        if r.get("host") == host and int(r.get("cfg", -1)) == int(cfg) and r.get("clean") is True \
                and r.get("attended") is True and r.get("traced") is True \
                and int(r.get("regs", -1)) >= int(regs):
            return r
    return None


def record_dump_proven(row, path=None):
    """append one clean attended round to the ledger (read back)"""
    path = Path(path or DUMP_PROVEN)
    rows = load_dump_proven(path)
    rows.append(row)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows, indent=1) + "\n")
    back = load_dump_proven(path)
    return back[-1:] == [row]


def dump_refusal(cfg, sets, aaf, attended=False, dump_proven=False, host=None, regs=0,
                 proven_rows=None, no_trace=False, envelope_off=False):
    """why this --aa-dump round must not run as asked, or None. proven_rows:
    the ledger's rows (load_dump_proven) - --dump-proven needs a clean
    attended round of THIS cfg (and a --dump-regs level >= regs) on THIS host"""
    if _word(aaf.get("FX_GLIDE_AA_FILTER")) not in ("", "stock", "0", "off"):
        return ("--aa-dump with an AA resolve filter: an LFB read never meets a filtered feeder (the Glide "
                "refuses it too) - capture the samples with no filter; read a filtered session's registers "
                "with vcrctl aafilter")
    if any(k in aaf for k in AAF_ATTENDED_ONLY):
        return "--aa-dump never runs beside FX_GLIDE_AA_FILTER_PULSE/_THOLD"
    if cfg not in (5, 6, 7, 8):
        return f"--aa-dump at cfg {cfg}: the AA read is proven at cfg 6, 7 and 8 (and 5, no AA) on .124"
    if cfg != 7 and any(st != "plain" for st in sets):
        return (f"--aa-dump {','.join(sets)} at cfg {cfg}: the permutation cells are cfg 7 sessions "
                f"(chip 0 carries another chip's 4x sample); at cfg {cfg} only 'plain'")
    if regs not in (0, 1, 2):
        return f"--dump-regs {regs}: 0, 1 or 2"
    if regs == 2 and not attended:
        return "--dump-regs 2 reads registers never read under AA on this board: --attended only"
    if envelope_off and not attended:
        return "--dump-envelope-off reads outside the proven envelope: --attended only"
    if attended and dump_proven:
        return "--attended and --dump-proven together: the first is the proving round, the second needs one"
    if not (attended or dump_proven):
        return ("--aa-dump adds reads the proven path never made (config reads inside the read lock, a "
                "second pass over the frame): its first round AT EACH CFG runs --attended (with "
                "FX_GLIDE_TRACE=2); --dump-proven once an attended dump round of that cfg ran clean")
    if attended and no_trace:
        return (f"--no-trace on an attended (unproven) dump round at cfg {cfg}: the first round at a cfg "
                f"carries FX_GLIDE_TRACE=2, so a freeze names the read it died in")
    if dump_proven:
        row = dump_proven_row(proven_rows, host, cfg, regs)
        if row is None:
            return (f"--dump-proven at cfg {cfg} (--dump-regs {regs}) on {host}: no clean attended dump round "
                    f"of that cfg at that --dump-regs level (or higher) is recorded in "
                    f"{DUMP_PROVEN.relative_to(REPO)} - run it --attended first (a cfg 7 round proves "
                    f"nothing about cfg 6: 2-way SLI plus AA reads differently)")
    return None


def dump_diag_problems(diag, regs):
    """the box's vcr-kmd Diag values a dump round depends on -> [problems]"""
    out = []
    if not diag:
        out.append("vcr-kmd Diag could not be read (or holds nothing) - the dump's kill switch and gate unknown")
        return out
    if "AaDump" in diag and as_int(diag.get("AaDump"), -1) == 0:
        out.append("Diag\\AaDump = 0 (the kill switch): every dump would be refused - delete it, or leave it "
                   "and run no dump round")
    if regs >= 1 and as_int(diag.get(DUMP_SLAVE_GATE), -1) != 1:
        out.append(f"--dump-regs {regs} reads the slave chips' video registers, never read on this board "
                   f"before impl-quincunx's Round B: Diag\\{DUMP_SLAVE_GATE} is "
                   f"{diag.get(DUMP_SLAVE_GATE, 'absent')!r}. Once Round B ran clean: REGWRITE HKLM {DIAG} "
                   f"{DUMP_SLAVE_GATE} REG_DWORD 1 (and read it back) - or run --dump-regs 0")
    return out


def dump_cell_env(cell, remote_dir, regs_level=0, traced=False, envelope_off=False):
    """K=V pairs for one dump cell's process (the shot tool's --env): both
    switches the Glide needs, the cell's sample, its name. The Glide's ATTENDED
    goes only where something needs it (REGS=2, the envelope lifted): an
    attended round keeps the envelope, so a game that opens at a mode it was
    not asked for is still refused"""
    env = [f"RETRO_GLIDE_AA_LFB_READ=1", f"RETRO_GLIDE_AA_DUMP={remote_dir}",
           f"RETRO_GLIDE_AA_DUMP_AS={cell['as']}", f"RETRO_GLIDE_AA_DUMP_TAG={cell['name']}",
           "RETRO_GLIDE_AA_DUMP_AT=lock:1", "RETRO_GLIDE_AA_DUMP_MAX=1",
           f"RETRO_GLIDE_AA_DUMP_REGS={regs_level}"]
    if regs_level == 2 or envelope_off:
        env.append("RETRO_GLIDE_AA_DUMP_ATTENDED=1")
    if envelope_off:
        env.append("RETRO_GLIDE_AA_DUMP_ENVELOPE_OFF=1")
    env += [f"{k}={v}" for k, v in cell["env"].items()]
    if traced:
        env += ["FX_GLIDE_TRACE=2", f"FX_GLIDE_TRACE_FILE={AAF_TRACE}"]
    return env


def dump_leftovers_from(reads):
    """[(root, path, name, data)] of every dump-round name a key holds"""
    out = []
    for (root, path), vals in reads.items():
        if isinstance(vals, dict):
            out += [(root, path, n, d) for n, d in vals.items() if DUMP_LEFTOVER_RE.match(str(n))]
    return out


def dump_log_verdict(text):
    """C:\\glideaa.log after one dump cell -> {ok, why, armed, done, refused, lines}"""
    v = {"ok": False, "why": "", "armed": False, "done": False, "refused": None, "lines": []}
    if text is None:
        v["why"] = "NO C:\\glideaa.log - the dump Glide never opened (system32 holds another glide3x?)"
        return v
    lines = [l for l in text.splitlines() if " dump: " in l or l.startswith("aaf: dump: ")]
    v["lines"] = lines[-40:]
    v["armed"] = any("dump: ARMED" in l for l in lines)
    v["done"] = any(re.search(r"dump: frame \d+ DONE", l) for l in lines)
    m = [re.search(r"REFUSED - (.*)$", l) for l in lines if "REFUSED" in l]
    v["refused"] = next((x.group(1) for x in m if x), None)
    bad = [l for l in lines if "NOT WRITTEN" in l or "INCOMPLETE" in l or "NO chip file" in l]
    if not lines:
        v["why"] = "the log has no dump line - RETRO_GLIDE_AA_DUMP never reached the Glide"
    elif v["refused"]:
        v["why"] = "REFUSED - " + v["refused"]
    elif bad:
        v["why"] = bad[-1].split(" dump: ", 1)[-1]
    elif not v["armed"]:
        v["why"] = "never ARMED"
    elif not v["done"]:
        v["why"] = "ARMED, but no frame was dumped (the engine took no matching READ lock?)"
    else:
        v["ok"] = True
        v["why"] = "ARMED, frame dumped"
    return v


def verify_dump_files(d):
    """every header in a downloaded cell directory: its raw file there, the
    size and CRC-32 it states. -> (problems, {kind: frame})"""
    import zlib
    probs, kinds = [], {}
    for j in sorted(Path(d).glob("f*_*.json")):
        try:
            h = json.loads(j.read_text())
        except ValueError as e:
            probs.append(f"{j.name}: not JSON ({e})")
            continue
        if h.get("format") != "retro-aadump 1":
            probs.append(f"{j.name}: not a dump header")
            continue
        kinds[h.get("kind")] = h.get("frame")
        if h.get("kind") == "regs":
            continue
        raw = j.with_name(str(h.get("raw", "")))
        if not raw.is_file():
            probs.append(f"{j.name}: its raw file {raw.name} is missing")
            continue
        data = raw.read_bytes()
        want = int(h["width"]) * int(h["height"]) * int(h["bpp"]) // 8
        if len(data) != want:
            probs.append(f"{raw.name}: {len(data)} bytes, the header says {want}")
        crc = "0x%08x" % (zlib.crc32(data) & 0xffffffff)
        if crc != str(h.get("crc32", "")).lower():
            probs.append(f"{raw.name}: crc32 {crc}, the header says {h.get('crc32')}")
    if "glide_readback" not in kinds:
        probs.append("no f<frame>_glide_readback header")
    if "regs" not in kinds:
        probs.append("no f<frame>_regs.json")
    return probs, kinds


def log(m):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {m}", flush=True)


# --------------------------------------------------------------------------- #
# pure helpers (tests/python/test_v56k_aa_round.py)
# --------------------------------------------------------------------------- #

def refuse_cfg(cfg, allow_suspect=False):
    """A reason this cfg must not run unattended, or None."""
    if cfg in REFUSED_CFGS and not allow_suspect:
        return (f"cfg {cfg} is not run unattended: 1 froze the box as a malformed 4-chip "
                f"request (2026-09-26), 3/4 were never measured in a clean boot")
    if cfg not in LABEL and cfg not in REFUSED_CFGS:
        return f"cfg {cfg} is not a 4-chip setting this round knows ({sorted(LABEL)})"
    return None


def bench_argv(cell, cfg, host, outdir, python=sys.executable, env=()):
    """The v56k_bench.py command line for one cell. env: extra K=V pairs for
    the game's process environment (the --aaf switches), each a `--env` - so
    the row's knob tag carries them."""
    name, title, res, depth, extra = cell
    argv = [python, str(HERE / "v56k_bench.py"), "--host", host,
            "--titles", title, "--resolutions", res, "--depths", str(depth),
            "--configs", str(cfg), "--env", "FX_GLIDE_SWAPINTERVAL=0",
            *[a for kv in env for a in ("--env", kv)],
            "--no-resume", *extra, "--outdir", str(Path(outdir) / name)]
    if cfg == 8:
        argv.insert(argv.index("--no-resume"), "--allow-hazards")
    return argv


FPS_RE = re.compile(r"->\s+([0-9.]+)\s+fps")


def load_cells(path):
    """A cell list from JSON: [[name, title, "WxH", depth, [extra v56k_bench args]], ...].
    Every title must get a warm-up before its first real cell (a cold first run
    reads low), so a list whose first cell for a title is not *_warm is refused."""
    cells = [tuple(c[:4]) + (list(c[4]) if len(c) > 4 else [],) for c in json.loads(Path(path).read_text())]
    seen = set()
    for name, title, res, depth, extra in cells:
        if not re.fullmatch(r"\d+x\d+", str(res)) or int(depth) not in (16, 32):
            raise ValueError(f"{name}: bad resolution/depth {res}/{depth}")
        base = title.split(":")[0]
        if base not in seen:
            if not name.endswith("_warm"):
                raise ValueError(f"{name}: the first {title} cell must be a *_warm warm-up")
            seen.add(base)
    return [(n, t, r, int(d), x) for n, t, r, d, x in cells]


def parse_fps(text):
    """The last `-> N fps` line v56k_bench printed, or None."""
    m = FPS_RE.findall(text or "")
    return float(m[-1]) if m else None


def diag_values(regread_json):
    """REGREAD output -> {name: data}."""
    try:
        return {v["name"]: v["data"] for v in json.loads(regread_json).get("values", [])}
    except Exception:
        return {}


def as_int(v, default=0):
    try:
        return int(str(v).strip(), 0)
    except Exception:
        return default


def preflight_problems(diag, procs, aaf_leftovers=None, aaf_unreadable=None):
    """Why the box is not in a state to start an AA round, as a list.
    aaf_unreadable: keys an AAF value could hide in whose read FAILED - not
    "no leftovers", a key nobody looked into."""
    out = []
    running = sorted({p for p in procs if p.lower() in GLIDE_APPS})
    if running:
        out.append(f"Glide/OpenGL program(s) already running: {', '.join(running)}")
    if as_int(diag.get("SliAALive", 0)):
        out.append("Diag\\SliAALive = 1: the last AA session never ended (a freeze record) - "
                   "read vcrphases.py --prev before anything else")
    if as_int(diag.get("SliPersistAll", 0)):
        out.append("Diag\\SliPersistAll = 1 (diagnostic ~9 s enable, garbles the screen) - delete it first")
    for root, path, name, data in aaf_leftovers or ():
        out.append(f"{name}={data!r} is set in {root}\\{path}: a leftover that silently applies to "
                   f"every AA open on this box and is on no row. Pass AAF switches with --aaf; "
                   f"delete this one with: EXEC reg delete \"{root}\\{path}\" /v {name} /f "
                   f"(or --remove-aaf-leftovers) - a VALUE, never the key")
    for root, path in aaf_unreadable or ():
        out.append(f"{root}\\{path} could not be read ({AAF_READ_TRIES} tries; the agent did not answer "
                   f"with the key or with its own 'Cannot open key'): a FX_GLIDE_AA_* value there would "
                   f"apply to every AA open on this box, unseen - not a clean key, an unread one")
    return out


def parse_aaf(items):
    """--aaf K=V ... -> {K: V}. Only our Glide's AA filter names; a value must
    not be empty (an empty `set` removes a variable: it would not be passed)."""
    out = {}
    for kv in items or ():
        k, sep, v = kv.partition("=")
        k = k.strip().upper()
        if not sep or not v.strip():
            raise ValueError(f"--aaf {kv!r}: K=V with a value")
        if k not in AAF_NAMES:
            raise ValueError(f"--aaf {k}: not one of our Glide's AA filter switches ({', '.join(AAF_NAMES)})")
        out[k] = v.strip()
    return out


def _word(v):
    return str(v or "").strip().lower()


def aaf_scaler_write(aaf, cfg):
    """A round that WRITES a feeder's overlay scaler: qx_sharp/qx_smooth at
    cfg 7 (4 chips, the only 4-chip layout the tables cover; at any other cfg
    the Glide refuses it, logged, and writes nothing)."""
    return _word(aaf.get("FX_GLIDE_AA_FILTER")) in ("qx_sharp", "qx_smooth") and cfg == 7


def aaf_refusal(aaf, cfg, attended=False, filter_proven=False):
    """Why this --aaf round must not run as asked, or None."""
    if not aaf:
        return None
    if not any(k in aaf for k in AAF_SWITCHES):
        return (f"--aaf without {' / '.join(AAF_SWITCHES)}: the Glide reads the rest only when one "
                f"of those is set")
    if _word(aaf.get("FX_GLIDE_AA_LOG")) in ("0", "off", "no", "false"):
        return ("FX_GLIDE_AA_LOG=0 turns off C:\\glideaa.log, the record every AAF cell is judged by")
    risky = [k for k in AAF_ATTENDED_ONLY if k in aaf and _word(aaf[k]) not in ("0", "off", "no", "false")]
    if risky and not attended:
        return (f"{' / '.join(risky)} restart(s) a LIVE feeder's video processor or change its pixel "
                f"FIFO threshold mid-session - never tried on a V5 6000, which has frozen hard (a "
                f"power cycle) from one slave video-timing field: only with someone at the box "
                f"(--attended), never in a sweep")
    if aaf_scaler_write(aaf, cfg) and not (attended or filter_proven):
        return ("a resolve filter writes feeder chips' overlay scalers - a video state never run on a "
                "V5 6000 (Quincunx 1.1 was proven on a 5500 slave), on a board that has frozen hard "
                "before: its first rounds run --attended (with FX_GLIDE_TRACE=2); --filter-proven "
                "once an attended round of this filter ran clean")
    return None


def aaf_cell_env(aaf, cfg, filter_proven=False, no_trace=False):
    """The K=V pairs every cell of an --aaf round gets: the switches, and for a
    scaler-writing round not yet proven the flushed Glide step trace
    (FX_GLIDE_TRACE=2: per open, not per frame) to its own file."""
    env = [f"{k}={v}" for k, v in aaf.items()]
    if aaf_scaler_write(aaf, cfg) and not filter_proven and not no_trace:
        env += ["FX_GLIDE_TRACE=2", f"FX_GLIDE_TRACE_FILE={AAF_TRACE}"]
    return env


def aaf_log_path(aaf):
    return aaf.get("FX_GLIDE_AA_LOG") or AAF_LOG


def aaf_cell_problem(cell, glide_path=None):
    """Why our Glide's AA filter cannot reach this cell, or None."""
    name, title = cell[0], cell[1]
    api = title.partition(":")[2]
    if api == AAF_GLIDE2_API:
        return (f"{name}: {title} is a Glide 2 lane (glide2x.dll) - the AA filter lives in our "
                f"glide3x and never reaches it")
    if api == "allours":
        p = Path(glide_path) if glide_path else None
        try:
            ok = bool(p) and AAF_MARKER in p.read_bytes()
        except OSError:
            ok = False
        if not ok:
            return (f"{name}: {title} stages V56K_CLEANROOM_GLIDE ({glide_path}) beside the game, "
                    f"which shadows system32 - and that DLL carries no AA filter. Run the :retrogl "
                    f"lane, or point V56K_CLEANROOM_GLIDE at the AAF build")
    return None


def bench_glide_path(env=None):
    """The glide3x.dll v56k_bench stages beside an :allours title
    (CLEANROOM_GLIDE_H5): $V56K_CLEANROOM_GLIDE, else glide3x_h5.dll beside the
    ICD build it stages ($V56K_CLEANROOM_ICD, else this checkout's out/)."""
    env = os.environ if env is None else env
    if env.get("V56K_CLEANROOM_GLIDE"):
        return Path(env["V56K_CLEANROOM_GLIDE"])
    icd = (Path(env["V56K_CLEANROOM_ICD"]) if env.get("V56K_CLEANROOM_ICD")
           else REPO / "voodoo-cleanroom" / "out" / "opengl32_retail.dll")
    return icd.parent / "glide3x_h5.dll"


def aaf_key_read(reply):
    """One REGREAD reply (the agent's text) -> {name: data} when the agent read
    the key ({} = a key with no values), AAF_KEY_ABSENT when it answered its own
    "Cannot open key: ..." (no such key - or none its user, whose games run
    under the same account, can open), None for anything else: an error that
    is not that one, an unparsable reply, no reply. None is UNREADABLE, never
    "no leftovers"."""
    if reply is None:
        return None
    s = str(reply).strip()
    if s.startswith("Cannot open key"):
        return AAF_KEY_ABSENT
    try:
        j = json.loads(s)
    except ValueError:
        return None
    if not isinstance(j, dict) or not isinstance(j.get("values"), list):
        return None
    return {v["name"]: v.get("data") for v in j["values"] if isinstance(v, dict) and "name" in v}


def aaf_leftovers_from(reads):
    """{(root, path): {name: data} | AAF_KEY_ABSENT | None} -> [(root, path,
    name, data)] of every AAF name a key holds (case does not count: Windows).
    An absent key holds nothing; an unreadable one (None) is aaf_unreadable's."""
    out = []
    for (root, path), vals in reads.items():
        if not isinstance(vals, dict):
            continue
        for name, data in vals.items():
            if str(name).upper() in AAF_NAMES:
                out.append((root, path, name, data))
    return out


def aaf_unreadable(reads):
    """[(root, path)] of every key whose read FAILED (None) - a key nobody
    looked into, which is not a key with no leftovers in it."""
    return [(root, path) for (root, path), vals in reads.items() if vals is None]


def aaf_cell_verdict(text, aaf, cfg):
    """C:\\glideaa.log after one cell -> {"ok", "why", "active", "refused",
    "board_changed", "close_proof"}. The filter acts at scan-out: this log is
    the only proof the cell ran with it."""
    v = {"ok": False, "why": "", "active": None, "refused": None, "board_changed": False,
         "close_proof": False}
    if text is None:
        v["why"] = ("NO C:\\glideaa.log - the AAF Glide never ran in this cell (system32 holds "
                    "another glide3x, or a game-local one shadows it)")
        return v
    if not text.strip():
        v["why"] = ("C:\\glideaa.log is EMPTY - the Glide opened it and wrote nothing (it died "
                    "before its first line, or the disk did not take the writes)")
        return v
    if "open: FX_GLIDE_AA_FILTER=" not in text:
        v["why"] = "the log has no open line - the Glide never decided for this cell"
        return v
    m = re.search(r"open: ACTIVE ([^\r\n]*)", text)
    v["active"] = m.group(1).strip() if m else None
    m = re.search(r"open: [^\r\n]*?REFUSED - ([^\r\n]*)", text)
    v["refused"] = m.group(1).strip() if m else None
    v["board_changed"] = "BOARD STATE CHANGED" in text
    v["close_proof"] = "still the resolve filter" in text and "ok (stock scaler)" in text
    if v["board_changed"]:
        v["why"] = "BOARD STATE CHANGED - a register write reached a chip it was not for"
        return v
    wants = aaf_scaler_write(aaf, cfg) or (cfg == 8 and _word(aaf.get("FX_GLIDE_AA8_ROOKS")) in
                                           ("1", "on", "yes", "true"))
    if wants and not v["active"] and not v["refused"]:
        v["why"] = "a filter was asked for and the log says neither ACTIVE nor REFUSED"
        return v
    v["ok"] = True
    v["why"] = ("ACTIVE " + v["active"]) if v["active"] else \
               ("REFUSED - " + v["refused"]) if v["refused"] else "decided (no filter asked here)"
    if v["active"] and aaf_scaler_write(aaf, cfg) and not v["close_proof"]:
        v["why"] += " - NO close-time proof (the game did not close Glide: the kernel re-copies the slaves)"
    return v


# --------------------------------------------------------------------------- #
# box plumbing
# --------------------------------------------------------------------------- #

async def cmd(ip, c, timeout=90, payload=None):
    con = RetroConnection(ip, 9898)
    await con.connect(SECRET, timeout=20.0)
    try:
        st, d = await con.send_command(c, timeout=timeout, binary_payload=payload) if payload is not None \
            else await con.send_command(c, timeout=timeout)
        return st, d
    finally:
        await con.close()


async def text(ip, c, timeout=90):
    st, d = await cmd(ip, c, timeout)
    return d.decode("latin-1", "replace")


async def alive(ip, tries=3):
    for _ in range(tries):
        try:
            if "PONG" in (await text(ip, "PING", 20)).upper():
                return True
        except Exception:
            pass
        await asyncio.sleep(10)
    return False


async def wait_agent(ip, timeout=900):
    """A completed PING, never a bare connect."""
    await asyncio.sleep(25)
    end = time.time() + timeout
    while time.time() < end:
        if await alive(ip, tries=1):
            return True
        await asyncio.sleep(15)
    return False


async def read_diag(ip):
    return diag_values(await text(ip, f"REGREAD HKLM {DIAG}"))


async def set_dword(ip, key, name, value):
    await text(ip, f"REGWRITE HKLM {key} {name} REG_DWORD {value}")
    got = diag_values(await text(ip, f"REGREAD HKLM {key}")).get(name)
    return as_int(got, -1) == value, got


async def set_sz(ip, key, name, value):
    await text(ip, f"REGWRITE HKLM {key} {name} REG_SZ {value}")
    got = diag_values(await text(ip, f"REGREAD HKLM {key}")).get(name)
    return str(got).strip() == str(value), got


def _regread_cmd(root, path):
    return f'REGREAD {root} "{path}"' if " " in path else f"REGREAD {root} {path}"


async def read_aaf(ip, class_key):
    """{(root, path): {name: data} | AAF_KEY_ABSENT | None} for every key an AAF
    value could hide in (AAF_KEYS + this box's class key). None = the read
    FAILED AAF_READ_TRIES times (aaf_key_read) - unreadable, never clean."""
    reads = {}
    for root, path in AAF_KEYS + (("HKLM", class_key),):
        got = None
        for attempt in range(AAF_READ_TRIES):
            if attempt:
                await asyncio.sleep(AAF_RETRY_S)
            try:
                got = aaf_key_read(await text(ip, _regread_cmd(root, path)))
            except Exception:
                got = None
            if got is not None:
                break
        reads[(root, path)] = got
    return reads


async def remove_aaf(ip, class_key):
    """Delete every AAF VALUE (never a key - deleting the key would take the whole
    glide key, SSTH3_SLI_AA_CONFIGURATION with it) and read the keys back.
    Returns (removed, still_there, unreadable): [(root, path, name, data)] twice,
    and [(root, path)] of the keys the last read could NOT read - a delete there
    is not proven, so it is not "removed and read back"."""
    reads = await read_aaf(ip, class_key)
    found = aaf_leftovers_from(reads)
    for root, path, name, _ in found:
        try:
            await text(ip, f'EXEC reg delete "{root}\\{path}" /v {name} /f', 60)
        except Exception:
            pass                        # the read-back below decides
    if found:
        reads = await read_aaf(ip, class_key)
    left = aaf_leftovers_from(reads) if found else []
    return found, left, aaf_unreadable(reads)


async def probe_file(ip, path):
    """("present", bytes) | ("absent", None) | ("unknown", why) - by DOWNLOAD,
    never EXEC type. "absent" only on the agent's own "Cannot open file: error
    2/3"; a check that failed (no answer, a sharing violation, any other error)
    is "unknown" - never "not there"."""
    try:
        st, d = await cmd(ip, f"DOWNLOAD {path}", 120)
    except Exception as e:
        return "unknown", f"{type(e).__name__}: {e}"
    if st == RESP_OK_BINARY:
        return "present", d or b""
    msg = (d or b"").decode("latin-1", "replace").strip()
    if st == RESP_ERROR and FILE_ABSENT_RE.match(msg):
        return "absent", None
    return "unknown", msg or f"status 0x{st:02x}"


async def fetch_file(ip, path):
    """A file's bytes (DOWNLOAD - never EXEC type), or None when it is not there
    or could not be read (probe_file tells the two apart)."""
    state, d = await probe_file(ip, path)
    return d if state == "present" and d else None


async def delete_file(ip, path):
    """Delete a file on the box and PROVE it is gone: True only when the agent
    says it is not there (probe_file "absent"); still there, or a check that
    failed AAF_READ_TRIES times, is False - a failed check is not a deletion."""
    try:
        await text(ip, f'EXEC cmd /c if exist "{path}" del /f /q "{path}"', 60)
    except Exception:
        pass                            # the check below decides
    for attempt in range(AAF_READ_TRIES):
        if attempt:
            await asyncio.sleep(AAF_RETRY_S)
        state, _ = await probe_file(ip, path)
        if state == "absent":
            return True
        if state == "present":
            return False
    return False


async def glide_class_key(ip):
    prof = json.loads(await text(ip, "HWPROFILE", 60))
    inst = "0000"
    for v in prof.get("video_cards", []):
        if v.get("attached_to_desktop"):
            inst = v.get("instance", "0000")
    return rf"{CLASS_GUID}\{inst}\Settings\Glide"


async def procs(ip):
    try:
        return [p["name"] for p in json.loads(await text(ip, "PROCLIST", 60))]
    except Exception:
        return []


async def save_ring(ip, outdir, tag):
    """The kernel's flight-recorder ring, while no title runs."""
    remote = rf"C:\vcr\ring_{tag}.txt"
    try:
        await text(ip, f'EXEC cmd /c {VCRCTL} log > {remote} 2>&1', 120)
        st, d = await cmd(ip, f"DOWNLOAD {remote}", 120)
        if st == 1 and d:
            (Path(outdir) / f"ring_{tag}.txt").write_bytes(d)
            return len(d)
    except Exception as e:
        log(f"  ring not saved: {type(e).__name__}: {e}")
    return 0


async def dirlist(ip, d):
    """[{name, is_dir, size}] or None when the listing could not be read
    (DIRLIST answers [] for a missing directory too - ask the parent)"""
    try:
        j = json.loads(await text(ip, f"DIRLIST {d}", 60))
    except Exception:
        return None
    return j if isinstance(j, list) else None


async def remote_dir_state(ip, d):
    """'present' | 'absent' | 'unknown', from the parent's listing"""
    parent, _, leaf = d.rstrip("\\").rpartition("\\")
    ls = await dirlist(ip, parent)
    if ls is None:
        return "unknown"
    return "present" if any(e.get("name", "").lower() == leaf.lower() and e.get("is_dir") for e in ls) \
        else "absent"


async def fresh_remote_dir(ip, d):
    """d, empty, proven: removed if there, made, listed empty"""
    await text(ip, f'EXEC cmd /c if exist "{d}" rd /s /q "{d}"', 60)
    await text(ip, f"MKDIR {d}", 60)
    if await remote_dir_state(ip, d) != "present":
        return False
    ls = await dirlist(ip, d)
    return ls == []


async def run_dump_cells(a, outdir, cfg, rec, cells):
    """every dump cell: a fresh remote directory, one matched-frame capture with
    the dump armed, every file DOWNLOADed and checked, the remote copy removed
    (proven), the cell judged by its own C:\\glideaa.log. Stops at the first
    cell that is not clean - a refusal repeats, a freeze needs the power cut."""
    rec["dump"] = {"sets": a.dump_sets, "cells": [], "remote": DUMP_REMOTE}
    traced = not a.dump_proven and not a.no_trace
    base = outdir / "dumps"
    base.mkdir(parents=True, exist_ok=True)
    await text(a.host, f"MKDIR {DUMP_REMOTE}", 60)
    for i, cell in enumerate(cells, 1):
        name = cell["name"]
        remote = f"{DUMP_REMOTE}\\{name}"
        local = base / name
        local.mkdir(parents=True, exist_ok=True)
        row = {"name": name, "as": cell["as"], "env": cell["env"], "ok": False}
        rec["dump"]["cells"].append(row)
        if not await delete_file(a.host, AAF_LOG):
            row["why"] = f"{AAF_LOG} could not be deleted before the cell - its verdict would mix cells"
            return 8
        if traced:
            await delete_file(a.host, AAF_TRACE)
        if not await fresh_remote_dir(a.host, remote):
            row["why"] = f"{remote} could not be made empty (and proven so)"
            return 8
        env = dump_cell_env(cell, remote, a.dump_regs, traced, a.dump_envelope_off)
        argv = [sys.executable, str(HERE / "v56k_shots.py"), "--host", a.host, "--configs", str(cfg),
                "--games", DUMP_GAME, "--res", a.dump_res, "--depth", "32", "--no-reboot",
                "--outdir", str(local / "shot")]
        for e in env:
            argv += ["--env", e]
        for c in DUMP_CVARS:
            argv += ["--cvar", c]
        row["argv"] = " ".join(argv[2:])
        log(f"  [dump {i}/{len(cells)}] {name}: AS {cell['as']} {cell['env'] or ''}")
        try:
            r = subprocess.run(argv, capture_output=True, text=True, timeout=a.cell_timeout, cwd=str(REPO))
            out = r.stdout + r.stderr
        except subprocess.TimeoutExpired:
            out = "[v56k_aa_round: dump cell timed out]"
        (local / "shot.log").write_text(out)
        if not await alive(a.host):
            row["why"] = "the agent stopped answering - the box has probably frozen"
            log(f"  !!! {name}: {row['why']}. A frozen .124 needs its power cut; after it DOWNLOAD "
                f"{AAF_LOG}{' and ' + AAF_TRACE if traced else ''}: the last flushed 'dump: step:' line "
                f"names the read it died in.")
            return 6
        state, data = await probe_file(a.host, AAF_LOG)
        if state == "present" and data is not None:
            (local / "glideaa.log").write_bytes(data)
        if traced:
            tr = await fetch_file(a.host, AAF_TRACE)
            if tr:
                (local / "glidetrace.log").write_bytes(tr)
        if state == "unknown":
            row["why"] = f"{AAF_LOG} could not be READ - this cell cannot be judged"
            return 8
        verdict = dump_log_verdict(data.decode("latin-1", "replace") if state == "present" else None)
        row["log"] = {k: verdict[k] for k in ("ok", "why", "armed", "done", "refused")}
        # the files, whatever the log says: what is there is evidence
        ls = await dirlist(a.host, remote)
        got = []
        for e in ls or []:
            if e.get("is_dir"):
                continue
            st, blob = await cmd(a.host, f"DOWNLOAD {remote}\\{e['name']}", 300)
            if st != RESP_OK_BINARY or blob is None or len(blob) != int(e.get("size", -1)):
                row["why"] = f"DOWNLOAD {e['name']} failed or short - the remote copy is KEPT"
                return 8
            (local / e["name"]).write_bytes(blob)
            got.append(e["name"])
        row["files"] = got
        probs, kinds = verify_dump_files(local)
        row["file_problems"] = probs
        row["kinds"] = kinds
        if ls is None:
            probs.append(f"{remote} could not be listed")
        if not probs:
            await text(a.host, f'EXEC cmd /c rd /s /q "{remote}"', 60)
            row["remote_removed"] = await remote_dir_state(a.host, remote) == "absent"
        row["ok"] = verdict["ok"] and not probs
        row["why"] = verdict["why"] if not probs else "; ".join(probs)
        log(f"      dump: {'ok' if row['ok'] else 'FAILED'} - {row['why']} - files {len(got)}"
            f"{'' if row.get('remote_removed', True) else ' (remote copy NOT proven removed)'}")
        if not row["ok"]:
            return 8
    return 0


def run_scanout(outdir, rec):
    """the host model over every downloaded dump (voodoo-cleanroom/tools/aaf_scanout.py):
    V0 for EVERY cell - each cell's own TGA (its shot/ directory) against the
    read-back in that cell's directory, never another cell's"""
    tool = REPO / "voodoo-cleanroom" / "tools" / "aaf_scanout.py"
    out = outdir / "scanout"
    argv = [sys.executable, str(tool), str(outdir / "dumps"), "--out", str(out), "--filter", "all"]
    tgas = sorted(p for p in (outdir / "dumps").rglob("*") if p.suffix.lower() == ".tga")
    r = subprocess.run(argv, capture_output=True, text=True, timeout=1800)
    (outdir / "scanout.log").write_text(r.stdout + r.stderr)
    rec["scanout"] = {"exit": r.returncode, "report": str(out / "report.json"), "tgas": len(tgas)}
    try:
        rep = json.loads((out / "report.json").read_text())
        v0 = [v for v in rep.get("validations", []) if str(v.get("check", "")).startswith("V0")]
        rec["scanout"].update({"verdict": rep.get("verdict"),
                               "v0": {"cells": len(v0), "pass": sum(1 for v in v0 if v.get("pass") is True),
                                      "fail": sum(1 for v in v0 if v.get("pass") is False)}})
    except (OSError, ValueError) as e:
        rec["scanout"]["verdict"] = f"report.json could not be read ({e})"
    log(f"  scanout: exit {r.returncode} - {rec['scanout'].get('verdict')} - V0 "
        f"{rec['scanout'].get('v0')} ({len(tgas)} TGA(s)) -> {out / 'report.json'}")
    return r.returncode


# --------------------------------------------------------------------------- #

def reboot(ip):
    r = subprocess.run([sys.executable, str(REPO / "scripts" / "fleet" / "safe-reboot.py"), ip],
                       capture_output=True, text=True, timeout=600)
    return r.returncode == 0, (r.stdout + r.stderr).strip()


async def remove_dump_names(ip, class_key):
    """a dump round's disarm: every name a dump round passes per process that
    is never a user's setting (DUMP_DELETABLE_RE) - deleted where found, as a
    VALUE, and read back. -> (removed, left, unreadable)"""
    reads = await read_aaf(ip, class_key)
    found = [x for x in dump_leftovers_from(reads) if DUMP_DELETABLE_RE.match(str(x[2]))]
    for root, path, name, _ in found:
        try:
            await text(ip, f'EXEC reg delete "{root}\\{path}" /v {name} /f', 60)
        except Exception:
            pass
    if found:
        reads = await read_aaf(ip, class_key)
    left = [x for x in dump_leftovers_from(reads) if DUMP_DELETABLE_RE.match(str(x[2]))] if found else []
    return found, left, aaf_unreadable(reads)


async def disarm(ip, class_key, rec, dump=False):
    ok1, got1 = await set_dword(ip, DIAG, "SliAA", 0)
    ok2, got2 = await set_sz(ip, GLIDE_SVC_KEY, "SSTH3_SLI_AA_CONFIGURATION", 5)
    ok3, got3 = await set_sz(ip, class_key, "SSTH3_SLI_AA_CONFIGURATION", 5)
    # our Glide's AA filter switches: none may outlive the round (any value,
    # "0" included, turns the hooks on at the next AA open) - each VALUE
    # deleted and read back absent, in every key Glide or a reboot reads
    removed, left, unread = await remove_aaf(ip, class_key)
    rec["disarm"] = {"SliAA": got1, "glide_svc_cfg": got2, "glide_class_cfg": got3,
                     "aaf_removed": [f"{r}\\{p}:{n}={d}" for r, p, n, d in removed],
                     "aaf_left": [f"{r}\\{p}:{n}={d}" for r, p, n, d in left],
                     "aaf_unreadable": [f"{r}\\{p}" for r, p in unread],
                     "ok": bool(ok1 and ok2 and ok3 and not left and not unread)}
    if dump:
        d_removed, d_left, d_unread = await remove_dump_names(ip, class_key)
        rec["disarm"]["dump_removed"] = [f"{r}\\{p}:{n}={d}" for r, p, n, d in d_removed]
        rec["disarm"]["dump_left"] = [f"{r}\\{p}:{n}={d}" for r, p, n, d in d_left]
        if d_left or d_unread:
            rec["disarm"]["ok"] = False
            log("  !!! dump names STILL SET / unreadable after the delete: "
                + "; ".join(rec["disarm"]["dump_left"] + [f"{r}\\{p}" for r, p in d_unread]))
    log(f"  disarmed: SliAA={got1} cfg(svc)={got2} cfg(class)={got3}"
        f"{f' AAF values removed: {len(removed)}' if removed else ''}"
        f"{'' if rec['disarm']['ok'] else '  <-- READ-BACK MISMATCH'}")
    if left:
        log("  !!! AAF values STILL SET after the delete: " + "; ".join(rec["disarm"]["aaf_left"]))
    if unread:
        log("  !!! these keys could NOT be read back - no FX_GLIDE_AA_* value there is proven gone: "
            + "; ".join(rec["disarm"]["aaf_unreadable"]))


async def amain(a):
    outdir = Path(a.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    cfg = a.cfg
    aaf = getattr(a, "aaf_map", None) or {}
    dump_sets = getattr(a, "dump_sets", None)
    cells = load_cells(a.cells_file) if a.cells_file else \
        ([] if dump_sets else (AAF_CELLS if aaf else DEFAULT_CELLS))
    dcells = dump_cells(dump_sets) if dump_sets else []
    if a.only:
        cells = [c for c in cells if c[0] in a.only]
    aaf_env = aaf_cell_env(aaf, cfg, a.filter_proven, a.no_trace) if aaf else []
    rec = {"host": a.host, "cfg": cfg, "label": LABEL.get(cfg), "started": datetime.now().isoformat(timespec="seconds"),
           "cells": [], "shots": None, "stopped": None,
           "aaf": aaf, "aaf_env": aaf_env, "attended": bool(a.attended),
           "filter_proven": bool(a.filter_proven)}
    plan = [" ".join(bench_argv(c, cfg, a.host, outdir, env=aaf_env)[1:]) for c in cells]
    log(f"AA round cfg {cfg} ({LABEL.get(cfg)}) on {a.host}: {len(cells)} timed cell(s), "
        f"shots {'none - the dump cells are the captures' if dump_sets else DEFAULT_SHOTS if not a.no_shots else 'none'}"
        + (f"; OUR GLIDE'S AA FILTER {aaf} -> every cell's environment {aaf_env}"
           f"{' - ATTENDED' if a.attended else ''}" if aaf else ""))
    if aaf:
        gpath = bench_glide_path()
        cant = [p for p in (aaf_cell_problem(c, gpath) for c in cells) if p]
        if cant:
            for p in cant:
                log(f"  AAF REFUSED: {p}")
            return 9
        if aaf_scaler_write(aaf, cfg):
            log("  a resolve filter writes the feeder chips' scalers: "
                + ("ATTENDED - be ready to cut the power; C:\\glideaa.log and "
                   f"{AAF_TRACE} name the last register write after a freeze"
                   if a.attended else "--filter-proven (an attended round of it ran clean)"))
    if dump_sets:
        log(f"  AA SAMPLE DUMP: {len(dcells)} cell(s) ({', '.join(dump_sets)}), {DUMP_GAME} {a.dump_res}x32, "
            f"lock:1, REGS {a.dump_regs}{' - ATTENDED (the first round at cfg %d)' % cfg if a.attended else ''}"
            f"{' - ENVELOPE OFF' if a.dump_envelope_off else ''}"
            + ("" if a.dump_proven or a.no_trace else ", FX_GLIDE_TRACE=2")
            + (f" - proven by {a.dump_proven_row.get('outdir')} ({a.dump_proven_row.get('finished')})"
               if getattr(a, "dump_proven_row", None) else ""))
    if a.dry_run:
        for p in plan:
            print("  ", p)
        for c in dcells:
            print("   dump", c["name"], " ".join(dump_cell_env(c, f"{DUMP_REMOTE}\\{c['name']}", a.dump_regs,
                                                            not a.dump_proven and not a.no_trace,
                                                            a.dump_envelope_off)))
        return 0

    def save_rec():
        rec["updated"] = datetime.now().isoformat(timespec="seconds")
        (outdir / "round.json").write_text(json.dumps(rec, indent=1))

    if not a.no_reboot:
        log("safe-reboot ...")
        ok, out = reboot(a.host)
        rec["reboot"] = out[-2000:]
        if not ok:
            rec["stopped"] = "safe-reboot refused"
            save_rec()
            log("  safe-reboot REFUSED:")
            for line in out.splitlines()[-8:]:
                log(f"    {line}")
            return 2
        if not await wait_agent(a.host):
            rec["stopped"] = "the box did not come back after the reboot"
            save_rec()
            log("  the box did not come back - stopping")
            return 3
        log(f"  agent back; settling {a.settle} s")
        await asyncio.sleep(a.settle)

    class_key = await glide_class_key(a.host)
    diag = await read_diag(a.host)
    rec["diag_before"] = {k: diag.get(k) for k in ("SliAA", "SliAALive", "SliAAAutoOff", "SliPersistAll",
                                                   "SliAAVendorRecipe", "PalGuard", "ClutRead", "D3DSafe", "D3DFeat")}
    aaf_reads = await read_aaf(a.host, class_key)
    leftovers = aaf_leftovers_from(aaf_reads)
    unread = aaf_unreadable(aaf_reads)
    rec["aaf_leftovers_before"] = [f"{r}\\{p}:{n}={d}" for r, p, n, d in leftovers]
    rec["aaf_unreadable_before"] = [f"{r}\\{p}" for r, p in unread]
    if leftovers and a.remove_aaf_leftovers:
        removed, leftovers, unread = await remove_aaf(a.host, class_key)
        log(f"  removed {len(removed)} AAF leftover value(s): {rec['aaf_leftovers_before']}"
            f"{'' if not leftovers else ' - SOME STAYED'}"
            f"{'' if not unread else ' - SOME KEYS COULD NOT BE READ BACK'}")
    probs = preflight_problems(diag, await procs(a.host), leftovers, unread)
    if dump_sets:
        rec["diag_before"].update({k: diag.get(k) for k in ("AaDump", DUMP_SLAVE_GATE)})
        probs += dump_diag_problems(diag, a.dump_regs)
        dleft = dump_leftovers_from(aaf_reads)
        rec["dump_leftovers_before"] = [f"{r}\\{p}:{n}={d}" for r, p, n, d in dleft]
        rec["overlaymode_in_keys"] = [f"{r}\\{p}:{n}={d}" for (r, p), vals in aaf_reads.items()
                                      if isinstance(vals, dict) for n, d in vals.items()
                                      if str(n).upper() == "SSTH3_OVERLAYMODE"]
        for r, p, n, d in dleft:
            probs.append(f"{n}={d!r} is set in {r}\\{p}: a dump round passes it per process only - in a key it "
                         f"would change the samples (or arm a dump) in every later game. Delete it with: "
                         f'EXEC reg delete "{r}\\{p}" /v {n} /f')
    if probs:
        rec["stopped"] = "preflight: " + "; ".join(probs)
        save_rec()
        for p in probs:
            log(f"  PREFLIGHT: {p}")
        return 4
    log(f"  preflight ok: {rec['diag_before']}")

    try:
        if cfg in AA_CFGS:
            ok, got = await set_dword(a.host, DIAG, "SliAA", 1)
            rec["arm"] = {"SliAA": got, "ok": ok}
            if not ok:
                rec["stopped"] = f"SliAA did not read back 1 (got {got})"
                save_rec()
                log(f"  SliAA did not read back 1 (got {got}) - stopping")
                return 5
            log("  armed: Diag\\SliAA = 1 (read back)")
        save_rec()

        aaf_log = aaf_log_path(aaf) if aaf else None
        traced = any(e.startswith("FX_GLIDE_TRACE=") for e in aaf_env)
        for i, cell in enumerate(cells, 1):
            name = cell[0]
            argv = bench_argv(cell, cfg, a.host, outdir, env=aaf_env)
            if aaf:
                # the log is judged per cell: it must be this cell's alone
                if not await delete_file(a.host, aaf_log):
                    log(f"  {aaf_log} could not be deleted before {name} - its verdict would mix cells")
                    rec["stopped"] = f"{aaf_log} could not be deleted before {name}"
                    save_rec()
                    return 8
                if traced:
                    await delete_file(a.host, AAF_TRACE)
            t0 = time.time()
            try:
                r = subprocess.run(argv, capture_output=True, text=True, timeout=a.cell_timeout, cwd=str(REPO))
                out = r.stdout + r.stderr
            except subprocess.TimeoutExpired as e:
                out = ((e.stdout or b"").decode("latin-1", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")) \
                    + f"\n[v56k_aa_round: cell timed out after {a.cell_timeout} s]"
            (outdir / f"{name}.log").write_text(out)
            fps = parse_fps(out)
            row = {"name": name, "title": cell[1], "res": cell[2], "depth": cell[3], "extra": cell[4],
                   "fps": fps, "seconds": round(time.time() - t0, 1)}
            st = re.findall(r"status[=:]\s*(\S+)", out)
            if fps is None:
                row["note"] = (out.strip().splitlines() or ["(no output)"])[-1][:300]
            rec["cells"].append(row)
            log(f"  [{i}/{len(cells)}] {name:<14} {cell[1]:<15} {cell[2]}x{cell[3]}  "
                f"{f'{fps:.1f} fps' if fps is not None else 'NO RESULT: ' + row.get('note', '')}")
            save_rec()
            if not await alive(a.host):
                rec["stopped"] = f"the agent stopped answering after {name} - the box has probably frozen"
                save_rec()
                log(f"  !!! {rec['stopped']}. A frozen .124 needs its power cut; on return the kernel "
                    f"disarms AA itself (SliAALive). Stopping."
                    + (f" After the power cycle DOWNLOAD {aaf_log}"
                       f"{' and ' + AAF_TRACE if traced else ''}: its last flushed line names the "
                       f"register write the board died in." if aaf else ""))
                return 6
            if aaf:
                for attempt in range(AAF_READ_TRIES):
                    if attempt:
                        await asyncio.sleep(AAF_RETRY_S)
                    state, data = await probe_file(a.host, aaf_log)
                    if state != "unknown":
                        break
                if state == "unknown":
                    # a check that failed is not "no log" (that would blame the Glide)
                    why = (f"{aaf_log} could not be READ after {name} ({data}) - this cell cannot be "
                           f"judged")
                    row["aaf"] = {"ok": False, "why": why, "active": None, "refused": None,
                                  "board_changed": False, "close_proof": False}
                    rec["stopped"] = f"AAF after {name}: {why}"
                    save_rec()
                    log(f"  !!! {rec['stopped']} - stopping the round")
                    return 8
                if data:
                    (outdir / f"{name}_glideaa.log").write_bytes(data)
                if traced:
                    tr = await fetch_file(a.host, AAF_TRACE)
                    if tr:
                        (outdir / f"{name}_glidetrace.log").write_bytes(tr)
                verdict = aaf_cell_verdict(data.decode("latin-1", "replace") if state == "present" else None,
                                           aaf, cfg)
                row["aaf"] = verdict
                save_rec()
                log(f"      AAF: {'ok' if verdict['ok'] else 'FAILED'} - {verdict['why']}")
                # a cell whose game RAN (an fps) without the AAF Glide would be read as "the
                # filter made no difference": stop; a cell that never ran is a failed cell
                if verdict["board_changed"] or (not data and fps is not None):
                    rec["stopped"] = f"AAF after {name}: {verdict['why']}"
                    save_rec()
                    log(f"  !!! {rec['stopped']} - stopping the round")
                    return 8
            d = await read_diag(a.host)
            if as_int(d.get("SliAALive", 0)) and not any(p.lower() in GLIDE_APPS for p in await procs(a.host)):
                rec["stopped"] = f"SliAALive still 1 after {name} with no Glide program running - the AA session never ended"
                save_rec()
                log(f"  !!! {rec['stopped']} - stopping before anything else touches the board")
                return 7

        if dump_sets:
            rc = await run_dump_cells(a, outdir, cfg, rec, dcells)
            save_rec()
            if rc:
                bad = next((c for c in rec["dump"]["cells"] if not c.get("ok")), {})
                rec["stopped"] = f"dump cell {bad.get('name')}: {bad.get('why')}"
                save_rec()
                log(f"  !!! {rec['stopped']} - stopping the round")
                return rc
        elif not a.no_shots:
            shot_dir = outdir / "shots"
            argv = [sys.executable, str(HERE / "v56k_shots.py"), "--host", a.host, "--configs", str(cfg),
                    "--games", a.shots_games or DEFAULT_SHOTS["games"], "--res", DEFAULT_SHOTS["res"],
                    "--depth", str(DEFAULT_SHOTS["depth"]), "--no-reboot", "--outdir", str(shot_dir)]
            for e in list(aaf_env) + list(a.shots_env):
                argv += ["--env", e]
            if a.shots_res:
                argv[argv.index("--res") + 1] = a.shots_res
            log(f"  shots: {' '.join(argv[2:])}")
            try:
                r = subprocess.run(argv, capture_output=True, text=True, timeout=a.cell_timeout * 3, cwd=str(REPO))
                out = r.stdout + r.stderr
            except subprocess.TimeoutExpired as e:
                out = f"[v56k_aa_round: shots timed out]"
            (outdir / "shots.log").write_text(out)
            files = sorted(p.name for p in shot_dir.glob("*.png")) if shot_dir.exists() else []
            rec["shots"] = {"files": files, "tail": out.strip().splitlines()[-4:]}
            log(f"  shots: {len(files)} PNG(s)")
            save_rec()
            if not await alive(a.host):
                rec["stopped"] = "the agent stopped answering after the screenshots - the box has probably frozen"
                save_rec()
                log(f"  !!! {rec['stopped']}. Stopping.")
                return 6
    finally:
        if await alive(a.host, tries=2):
            if cfg in AA_CFGS or rec.get("arm"):
                await disarm(a.host, class_key, rec, dump=bool(dump_sets))
            rec["diag_after"] = {k: v for k, v in (await read_diag(a.host)).items()
                                 if k in ("SliAA", "SliAALive", "SliAAAutoOff", "SliPersistAll")}
            n = await save_ring(a.host, outdir, f"cfg{cfg}")
            log(f"  diag after: {rec['diag_after']}; ring {n} bytes")
        else:
            log("  box not answering - nothing disarmed (the kernel does it at the next boot)")
        rec["finished"] = datetime.now().isoformat(timespec="seconds")
        save_rec()

    if dump_sets and a.attended:
        # a clean ATTENDED (traced) round proves this cfg - at this --dump-regs
        # level - on this box: the only thing --dump-proven accepts
        cells_ok = bool(rec.get("dump", {}).get("cells")) and all(c.get("ok") for c in rec["dump"]["cells"])
        traced = not a.no_trace
        # the disarm runs (and must read back) wherever AA was armed; cfg 5 arms nothing
        disarmed = (rec.get("disarm") or {}).get("ok") is True if (cfg in AA_CFGS or rec.get("arm")) else True
        clean = cells_ok and traced and disarmed and not rec.get("stopped")
        rec["dump_proves"] = clean
        if clean:
            row = {"host": a.host, "cfg": cfg, "regs": a.dump_regs, "envelope_off": bool(a.dump_envelope_off),
                   "sets": list(dump_sets), "cells": len(rec["dump"]["cells"]), "attended": True,
                   "traced": True, "clean": True, "finished": rec.get("finished"),
                   "outdir": str(outdir.resolve().relative_to(REPO)) if str(outdir.resolve()).startswith(
                       str(REPO)) else str(outdir)}
            ok = record_dump_proven(row)
            rec["dump_proven_recorded"] = ok
            save_rec()
            log(f"  cfg {cfg} (--dump-regs {a.dump_regs}) is now PROVEN on {a.host}: recorded in "
                f"{DUMP_PROVEN.relative_to(REPO)}{'' if ok else ' - THE WRITE DID NOT READ BACK'} "
                f"(commit it with the evidence)")
        else:
            log(f"  this attended round proves NOTHING (cells ok {cells_ok}, traced {traced}, disarmed "
                f"{disarmed}, stopped {rec.get('stopped')!r}) - no ledger row")
    if dump_sets and not a.no_scanout:
        run_scanout(outdir, rec)
        save_rec()
    log(f"round done -> {outdir}/round.json")
    for row in rec["cells"]:
        log(f"  {row['name']:<14} {row['res']}x{row['depth']:<3} "
            f"{row['fps'] if row['fps'] is not None else '-'}"
            + (f"  AAF {'ok' if row['aaf']['ok'] else 'FAILED'}: {row['aaf']['why']}" if row.get("aaf") else ""))
    if aaf and (aaf_scaler_write(aaf, cfg) or (cfg == 8 and _word(aaf.get("FX_GLIDE_AA8_ROOKS")) in
                                               ("1", "on", "yes", "true"))):
        if not any((row.get("aaf") or {}).get("active") for row in rec["cells"]):
            rec["aaf_never_active"] = True
            save_rec()
            log("  !!! the filter was asked for and NO cell ran it ACTIVE - this round says nothing "
                "about the filter (read the *_glideaa.log files)")
            return 8
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", required=True)
    ap.add_argument("--cfg", type=int, required=True, help="6 = 2x, 7 = 4x, 8 = 8x (4 chips); 5 = no-AA reference")
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--no-reboot", action="store_true",
                    help="run in the current boot (only for cfg 5, or a boot already clean for this cfg)")
    ap.add_argument("--settle", type=int, default=150)
    ap.add_argument("--cell-timeout", type=int, default=1500)
    ap.add_argument("--only", default="", help="comma list of cell names")
    ap.add_argument("--cells-file", default=None,
                    help="JSON cell list instead of DEFAULT_CELLS: [[name, title, WxH, depth, [extra args]], ...]")
    ap.add_argument("--shots-games", default=None, help="override the shot games (comma list), e.g. quake2")
    ap.add_argument("--shots-res", default=None, help="override the shot resolutions (comma list)")
    ap.add_argument("--shots-env", action="append", default=[], metavar="K=V",
                    help="extra process environment for the SHOTS only (e.g. RETRO_GLIDE_AA_LFB_READ=1)")
    ap.add_argument("--no-shots", action="store_true")
    ap.add_argument("--allow-suspect", action="store_true")
    ap.add_argument("--aaf", action="append", default=[], metavar="K=V",
                    help="our h5 Glide's AA filter switches for every cell (FX_GLIDE_AA_FILTER, "
                         "FX_GLIDE_AA_LOD_BIAS, FX_GLIDE_AA8_ROOKS, the FX_GLIDE_AA_FILTER_* "
                         "diagnostics, FX_GLIDE_AA_LOG) - through the process environment, on every row")
    ap.add_argument("--attended", action="store_true",
                    help="someone is at the box and can cut its power: required for the first rounds "
                         "of a scaler-writing --aaf filter and for FX_GLIDE_AA_FILTER_PULSE/_THOLD")
    ap.add_argument("--filter-proven", action="store_true",
                    help="an ATTENDED round of this --aaf filter already ran clean on this box "
                         "(lifts --attended for it; never for PULSE/THOLD; no FX_GLIDE_TRACE added)")
    ap.add_argument("--no-trace", action="store_true",
                    help="do not add FX_GLIDE_TRACE=2 to a first (unproven) scaler-writing --aaf round")
    ap.add_argument("--remove-aaf-leftovers", action="store_true",
                    help="delete FX_GLIDE_AA_* values the preflight finds in a glide/environment key "
                         "(read back absent) instead of refusing")
    ap.add_argument("--aa-dump", default=None, metavar="SETS",
                    help="our h5 Glide's per-chip AA sample dump instead of the shots: a comma list of "
                         "stock (chip 0's own sample + chips 1-3 by permutation, V1/V2 repeats), q4 (Q4 "
                         "sharper/smoother positions, no filter), cfg6 (row 10's samples A/B, for V4), a1 "
                         "(stock again with SSTH3_OVERLAYMODE=-1), plain (one cell - cfg 5/6/8) or all; "
                         "Quake III 1024x768x32, the engine's own screenshot lock (impl-aafscan.md)")
    ap.add_argument("--dump-proven", action="store_true",
                    help="an ATTENDED --aa-dump round of THIS cfg (at this --dump-regs level or higher) "
                         "already ran clean on this box - checked against "
                         "voodoo-cleanroom/vcr-kmd/evidence/aadump_proven.json (no FX_GLIDE_TRACE added)")
    ap.add_argument("--dump-regs", type=int, default=0, choices=(0, 1, 2),
                    help="RETRO_GLIDE_AA_DUMP_REGS: 0 (default) the safety reads only; 1 + every chip's video "
                         "registers - needs the box's Diag\\AaDumpSlaveRegs = 1, set once impl-quincunx's "
                         "Round B ran clean; 2 + never-read ones (--attended only)")
    ap.add_argument("--dump-envelope-off", action="store_true",
                    help="lift the Glide's envelope (16 bpp, > 1024x768): --attended only; an attended round "
                         "keeps the envelope without it")
    ap.add_argument("--dump-res", default=DUMP_RES,
                    help="the dump cells' resolution (x32), <= 1024x768 unless --dump-envelope-off")
    ap.add_argument("--no-scanout", action="store_true", help="do not run aaf_scanout.py after the round")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    a.only = [x for x in a.only.split(",") if x]
    why = refuse_cfg(a.cfg, a.allow_suspect)
    if why:
        ap.error(why)
    try:
        a.aaf_map = parse_aaf(a.aaf)
    except ValueError as e:
        ap.error(str(e))
    why = aaf_refusal(a.aaf_map, a.cfg, a.attended, a.filter_proven)
    if why:
        ap.error(why)
    a.dump_sets = None
    if a.aa_dump:
        try:
            a.dump_sets = parse_dump_sets(a.aa_dump)
        except ValueError as e:
            ap.error(str(e))
        try:
            rows = load_dump_proven() if a.dump_proven else []
        except ValueError as e:
            ap.error(str(e))
        why = dump_refusal(a.cfg, a.dump_sets, a.aaf_map, a.attended, a.dump_proven, host=a.host,
                           regs=a.dump_regs, proven_rows=rows, no_trace=a.no_trace,
                           envelope_off=a.dump_envelope_off)
        if why:
            ap.error(why)
        a.dump_proven_row = dump_proven_row(rows, a.host, a.cfg, a.dump_regs) if a.dump_proven else None
        w, _, h = a.dump_res.lower().partition("x")
        if not (w.isdigit() and h.isdigit()) or (int(w) * int(h) > 1024 * 768 and not a.dump_envelope_off):
            ap.error(f"--dump-res {a.dump_res}: WxH, at most 1024x768 (the proven envelope) unless "
                     f"--dump-envelope-off")
    elif a.dump_envelope_off or a.dump_proven or a.dump_regs:
        ap.error("--dump-envelope-off / --dump-proven / --dump-regs belong to --aa-dump")
    if "/tmp/" in str(Path(a.outdir).resolve()) and not a.dry_run:
        ap.error("REFUSING a results directory under /tmp: reboots are unrecoverable hardware time")
    raise SystemExit(asyncio.run(amain(a)))


if __name__ == "__main__":
    main()
