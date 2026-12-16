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

A cell whose v56k_bench said THE BOARD IS WEDGED (its own board check after a
failed cell; it exits 4) also stops the round, always: every later cell would
launch a Glide title fullscreen on a VSA-100 that will not initialise, and a
wedge one safe-reboot clears can become a frozen box. With
--stop-on-cell-failure ANY failed cell stops it - v56k_bench exited non-zero,
the cell timed out, or it printed no fps (the asm Glide A/B, run_ab.sh). Exit
10, the cell named in round.json's "stopped"; a staged game-local glide3x.dll
may be left beside the game (v56k_bench removes it only when a cell list
finishes).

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
  - the same keys may not hold a STORED value of our Glide's other switches
    (GLIDE_SWITCHES_NOT_STORED: FX_GLIDE_OSD, _OSD_KEY, _OSD_POS - the on-screen
    statistics - and FX_GLIDE_NO_CPU_EXTENSIONS - the asm build's CPU dispatch;
    2026-12-16, the 094g integration, the first DLL that reads them beside the
    filters'): every cell would carry it on no row, so the preflight refuses
    it. This tool never deletes one - a cell passes them with --env.

Usage:
    python3 v56k_aa_round.py --host 192.168.1.124 --cfg 7 --outdir <repo dir>
    python3 v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot --outdir ...  # no-AA reference
    python3 v56k_aa_round.py ... --dry-run          # print the plan, touch nothing
    python3 v56k_aa_round.py --host 192.168.1.124 --cfg 7 --aaf FX_GLIDE_AA_FILTER=qx_sharp \\
        --attended --outdir <repo dir>                  # the FIRST Q4 sharper round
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
# Our Glide's OTHER switches, read through the same hwcGetenv and so from the same keys
# (2026-12-16, the 094g integration - one DLL with the overlay, the AA filters and, in its asm
# build, the CPU dispatch): a STORED value reaches every Glide program a round launches, on no
# row - FX_GLIDE_OSD* draws the on-screen statistics in every non-AA cell (1-3 % and its pixels
# in every capture; refused under AA), FX_GLIDE_NO_CPU_EXTENSIONS turns an asm Glide's
# 3DNow!/MMX off. The preflight refuses one like an AAF leftover, whatever its value, and never
# deletes it (--remove-aaf-leftovers is the filters' own): a cell passes these with --env, as
# vcr-kmd/evidence/perf_1216/glide094/cells_094g_osd.json does.
GLIDE_SWITCHES_NOT_STORED = ("FX_GLIDE_OSD", "FX_GLIDE_OSD_KEY", "FX_GLIDE_OSD_POS",
                             "FX_GLIDE_NO_CPU_EXTENSIONS")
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


# v56k_bench's own board check after a failed cell (it exits 4 after printing it)
WEDGED_TEXT = "THE BOARD IS WEDGED"
CELL_FAILED_RC = 10        # the round stopped after a failed cell (8 and 9 are the AA-filter rounds')


def cell_failure(rc, out, fps):
    """Why a finished cell counts as FAILED, or None. rc: v56k_bench's exit
    status, None when the cell timed out (v56k_bench: 4 = THE BOARD IS WEDGED,
    3 = the agent stopped answering, 5 = an ini knob not put back, 2 = a
    refusal); out: what it printed; fps: parse_fps(out)."""
    if WEDGED_TEXT in (out or ""):
        return f"v56k_bench: {WEDGED_TEXT} (exit {rc})"
    if rc is None:
        return "the cell timed out"
    if rc != 0:
        return f"v56k_bench exit {rc}"
    if fps is None:
        return "no fps"
    return None


def stops_round(why, out, stop_on_cell_failure):
    """A failed cell stops the round: always when the board is wedged, any
    failure with --stop-on-cell-failure."""
    return bool(why) and (stop_on_cell_failure or WEDGED_TEXT in (out or ""))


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


def preflight_problems(diag, procs, aaf_leftovers=None, aaf_unreadable=None, stored_switches=None):
    """Why the box is not in a state to start an AA round, as a list.
    aaf_unreadable: keys an AAF value could hide in whose read FAILED - not
    "no leftovers", a key nobody looked into. stored_switches: the
    GLIDE_SWITCHES_NOT_STORED values those keys hold (stored_glide_switches)."""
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
    for root, path, name, data in stored_switches or ():
        out.append(f"{name}={data!r} is stored in {root}\\{path}: every Glide program this round launches "
                   f"reads it (hwcGetenv: the environment, HKCU, HKLM) and it is on no row. Pass it in a "
                   f"cell's own environment (--env) instead; delete it with: EXEC reg delete \"{root}\\{path}\" "
                   f"/v {name} /f - a VALUE, never the key")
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


def stored_glide_switches(reads):
    """the same reads -> [(root, path, name, data)] of every GLIDE_SWITCHES_NOT_STORED
    value a key holds (case does not count). An absent key holds nothing; an
    unreadable one (None) is aaf_unreadable's - it refuses the preflight anyway."""
    out = []
    for (root, path), vals in reads.items():
        if not isinstance(vals, dict):
            continue
        for name, data in vals.items():
            if str(name).upper() in GLIDE_SWITCHES_NOT_STORED:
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


# --------------------------------------------------------------------------- #

def reboot(ip):
    r = subprocess.run([sys.executable, str(REPO / "scripts" / "fleet" / "safe-reboot.py"), ip],
                       capture_output=True, text=True, timeout=600)
    return r.returncode == 0, (r.stdout + r.stderr).strip()


async def disarm(ip, class_key, rec):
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
    cells = load_cells(a.cells_file) if a.cells_file else (AAF_CELLS if aaf else DEFAULT_CELLS)
    if a.only:
        cells = [c for c in cells if c[0] in a.only]
    aaf_env = aaf_cell_env(aaf, cfg, a.filter_proven, a.no_trace) if aaf else []
    rec = {"host": a.host, "cfg": cfg, "label": LABEL.get(cfg), "started": datetime.now().isoformat(timespec="seconds"),
           "cells": [], "shots": None, "stopped": None,
           "aaf": aaf, "aaf_env": aaf_env, "attended": bool(a.attended),
           "filter_proven": bool(a.filter_proven)}
    plan = [" ".join(bench_argv(c, cfg, a.host, outdir, env=aaf_env)[1:]) for c in cells]
    log(f"AA round cfg {cfg} ({LABEL.get(cfg)}) on {a.host}: {len(cells)} timed cell(s), "
        f"shots {DEFAULT_SHOTS if not a.no_shots else 'none'}"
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
    if a.dry_run:
        for p in plan:
            print("  ", p)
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
    stored = stored_glide_switches(aaf_reads)
    rec["glide_switches_stored_before"] = [f"{r}\\{p}:{n}={d}" for r, p, n, d in stored]
    if leftovers and a.remove_aaf_leftovers:
        removed, leftovers, unread = await remove_aaf(a.host, class_key)
        log(f"  removed {len(removed)} AAF leftover value(s): {rec['aaf_leftovers_before']}"
            f"{'' if not leftovers else ' - SOME STAYED'}"
            f"{'' if not unread else ' - SOME KEYS COULD NOT BE READ BACK'}")
    probs = preflight_problems(diag, await procs(a.host), leftovers, unread, stored)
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
            rc = None
            try:
                r = subprocess.run(argv, capture_output=True, text=True, timeout=a.cell_timeout, cwd=str(REPO))
                out = r.stdout + r.stderr
                rc = r.returncode
            except subprocess.TimeoutExpired as e:
                out = ((e.stdout or b"").decode("latin-1", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")) \
                    + f"\n[v56k_aa_round: cell timed out after {a.cell_timeout} s]"
            (outdir / f"{name}.log").write_text(out)
            fps = parse_fps(out)
            row = {"name": name, "title": cell[1], "res": cell[2], "depth": cell[3], "extra": cell[4],
                   "fps": fps, "seconds": round(time.time() - t0, 1), "bench_rc": rc}
            st = re.findall(r"status[=:]\s*(\S+)", out)
            if fps is None:
                row["note"] = (out.strip().splitlines() or ["(no output)"])[-1][:300]
            rec["cells"].append(row)
            log(f"  [{i}/{len(cells)}] {name:<14} {cell[1]:<15} {cell[2]}x{cell[3]}  "
                f"{f'{fps:.1f} fps' if fps is not None else 'NO RESULT: ' + row.get('note', '')}"
                f"{'' if rc == 0 else '  (timed out)' if rc is None else f'  (v56k_bench exit {rc})'}")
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
            why = cell_failure(rc, out, fps)
            if stops_round(why, out, getattr(a, "stop_on_cell_failure", False)):
                rec["stopped"] = f"{name} failed: {why}"
                save_rec()
                log(f"  !!! {rec['stopped']} - stopping: no further Glide title is launched in this boot "
                    f"({len(cells) - i} cell(s) not run). Safe-reboot the box before anything else; a "
                    f"glide3x.dll this cell staged may still sit beside the game exe.")
                return CELL_FAILED_RC

        if not a.no_shots:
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
                await disarm(a.host, class_key, rec)
            rec["diag_after"] = {k: v for k, v in (await read_diag(a.host)).items()
                                 if k in ("SliAA", "SliAALive", "SliAAAutoOff", "SliPersistAll")}
            n = await save_ring(a.host, outdir, f"cfg{cfg}")
            log(f"  diag after: {rec['diag_after']}; ring {n} bytes")
        else:
            log("  box not answering - nothing disarmed (the kernel does it at the next boot)")
        rec["finished"] = datetime.now().isoformat(timespec="seconds")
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
    ap.add_argument("--stop-on-cell-failure", action="store_true",
                    help="stop the round (exit 10) after ANY failed cell - v56k_bench exited non-zero, "
                         "the cell timed out or printed no fps - not only after THE BOARD IS WEDGED")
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
    if "/tmp/" in str(Path(a.outdir).resolve()) and not a.dry_run:
        ap.error("REFUSING a results directory under /tmp: reboots are unrecoverable hardware time")
    raise SystemExit(asyncio.run(amain(a)))


if __name__ == "__main__":
    main()
