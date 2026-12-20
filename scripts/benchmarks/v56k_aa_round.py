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
     anti-aliased framebuffer back, which is why they come last (none in an
     --aaf round unless --aaf-shots: see below). They take the
     cells' gated Glide-key switches (FX_GLIDE_AA_FILTER=qx_sharp in every
     cell's --env -> the shots' too; shots_env_plan) - every launch BLANKS those
     names, so without this a Quincunx round photographed stock AA. Cells that
     disagree on one stop the round before its reboot until --shots-env says
     which; a "!!! NOT APPLIED" line from any cell or the shots goes into
     round.json (panel 2.4.2). An --aaf round's own switches reach its shots
     as they reach every cell (shots_round_env), and one that takes no shots
     refuses nothing for them;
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
    a BOARD STATE CHANGED line stops the round (exit 8), and so - since the
    094g final review, 2026-12-16 - does ANY register failure the Glide logged
    (AAF_FAIL_RE: a chip that did not read back what was written, an open that
    rolled back - "NOT active" - a chip a write was not for that changed, a
    close that found something else than the open wrote, a restore the chip
    did not take or that was skipped, a failed resume): a rollback that
    re-reads clean writes no banner, and the next cell is a new process that
    repeats the same writes. A cell whose game closed Glide must prove EVERY
    filtered chip on the close's own lines (still the filter, then restored
    and read back). Any AAF launch that failed its verdict fails the round
    (exit 8) even when another went ACTIVE, and so does a filter round in
    which no cell went ACTIVE;
  - an --aaf round takes NO screenshots unless --aaf-shots: each capture is
    one more filter-on Glide open (the scaler written again - 640x480 is in no
    cell) and the filter acts at scan-out, so no engine screenshot shows it;
    with --aaf-shots every capture is its own v56k_shots launch, judged like a
    cell (aaf_before_launch / aaf_judge_launch, the same stops);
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
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "scripts" / "fleet"))
from client.retro_protocol import RESP_ERROR, RESP_OK_BINARY, RetroConnection  # noqa: E402
import deployhold  # noqa: E402
# the gated Glide-key names every v56k_bench / v56k_shots launch blanks (panel 2.4.0+)
from v56k_bench import GLIDE_KEY_PINS  # noqa: E402

SECRET = "retro-agent-secret"
DIAG = r"SYSTEM\CurrentControlSet\Services\vcrmp\Diag"
GLIDE_SVC_KEY = r"SYSTEM\CurrentControlSet\Services\3dfxvs\Device0\glide"
CLASS_GUID = r"SYSTEM\CurrentControlSet\Control\Class\{4D36E968-E325-11CE-BFC1-08002BE10318}"
VCRCTL = r"C:\vcr\vcrctl.exe"

LABEL = {5: "4chip-noaa", 6: "4chip-2xaa", 7: "4chip-4xaa", 8: "4chip-8xaa"}
# The round keeps retro-autodeploy off its box (scripts/fleet/deployhold.py) from before its
# reboot to its end: on 2026-12-19 autodeploy answered three new library titles with a GAMESYNC
# on .124 at 20:45, in the middle of a round whose own reboot had just brought the box back, and
# two DOOM 3 cells ran during it with nothing on either row. A hold expires by itself, so it is
# refreshed before every cell (the longest one may run cell_timeout) and released on every exit.
HOLDER = "v56k_aa_round.py pid %d" % os.getpid()
HOLD_FIRST_MIN = 30
GAMESYNC_BUSY = ("sizing", "copying")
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
# The AAF Glide's own FAILURE lines (094g final review, 2026-12-16; h5aafilter.h h5AafWriteAll /
# h5AafRestoreAll / h5AafClose / h5AafSwap, hwcaaf.c hwcAafOpen / hwcAafRestoreSkipped): a chip
# that did not read back what was written ("-> MISMATCH"), an open that rolled back ("read-back
# MISMATCH", "<layout> NOT active - "), a chip a write was not for that CHANGED, a close that found
# something else than the open wrote or a restore the chip did not take, a restore skipped because
# the board never went idle, a resume that failed. A rollback that re-reads clean writes no BOARD
# STATE CHANGED banner - and the next cell is a new process that repeats the same writes - so each
# of these fails the cell AND stops the round (exit 8), like the banner.
AAF_FAIL_RE = re.compile(r"-> MISMATCH|read-back MISMATCH| NOT active - |CHANGED - a write reached a chip|"
                         r"NOT what the open wrote|the filtered chips were NOT restored|resume: FAILED")
# a log line without its "<date> <time> pid=<n> " prefix
AAF_LINE_PREFIX = re.compile(r"^\s*\S+ \S+ pid=\d+ ")
# An --aaf round takes no screenshots unless --aaf-shots (094g final review): each capture is one
# more filter-on Glide open - the scaler written again, 640x480 in no cell - and the filter acts at
# scan-out, so no engine screenshot can show it (round 4's stock control photographs the same
# frames). With --aaf-shots every capture is its own v56k_shots launch, judged like a cell.
AAF_SHOTS_SKIPPED = ("an --aaf round takes no screenshots without --aaf-shots: each capture would be one "
                     "more filter-on Glide open (the scaler written again) that no cell judges, and the "
                     "filter acts at scan-out, so no engine screenshot shows it")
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


def cell_env(extra):
    """{K: V} for every `--env K=V` (or `--env=K=V`) among a cell's extra v56k_bench args."""
    out, i, extra = {}, 0, [str(x) for x in (extra or [])]
    while i < len(extra):
        a = extra[i]
        kv = extra[i + 1] if a == "--env" and i + 1 < len(extra) else \
            a[len("--env="):] if a.startswith("--env=") else None
        if kv is not None:
            k, sep, v = kv.partition("=")
            if sep and k:
                out[k] = v
            i += 2 if a == "--env" else 1
            continue
        i += 1
    return out


def shots_env_plan(cells, shots_env):
    """The shots' environment for the gated Glide-key names (v56k_bench.GLIDE_KEY_PINS:
    FX_GLIDE_OSD*, FX_GLIDE_AA_FILTER, _AA_LOD_BIAS, _AA8_ROOKS) the cells arm:
    (env {K: V} - every --shots-env value, plus what is carried -, carried {K: V},
    problems [why], uncarried {K: [cell names]}).

    Panel 2.4.2 (review of 2.4.1, MAJOR): every v56k_shots launch BLANKS those names
    and the shots took only --shots-env - never a cell's --env - so a Quincunx round
    armed through its cells (as the v56k plan and DEPLOY.md said) photographed STOCK
    anti-aliasing beside cells whose C:\\glideaa.log said ACTIVE: its shots matched
    round A, "Quincunx changes nothing visible". Now:
      * a --shots-env K=V is the shots' value for K (the operator's word wins);
      * else a name every cell gives ONE value is carried to the shots (a blank or an
        absent name both mean the stock path);
      * else - some cells arm it and some do not, or with different values - there is
        no one picture to take: a PROBLEM, and the round refuses before it reboots,
        until --shots-env says which (`K= ` asks for the stock path).
    Every other --env of the cells (RETROGL_COLOR16, FX_GLIDE_SWAPPENDINGCOUNT ...)
    still does not reach the shots, as before - an A/B of those across a round's cells
    is normal (the pass-B cell files) - and is returned in `uncarried` to be said."""
    env = {}
    for e in shots_env or []:
        k, sep, v = str(e).partition("=")
        if sep and k:
            env[k] = v
    carried, problems, uncarried = {}, [], {}
    per = [(c[0], cell_env(c[4] if len(c) > 4 else [])) for c in cells]
    for name in GLIDE_KEY_PINS:
        votes = {}
        for cname, ce in per:
            v = ce.get(name)
            votes.setdefault(v if v is not None and v.strip() else None, []).append(cname)
        if name in env or set(votes) <= {None}:
            continue
        if len(votes) == 1:
            carried[name] = next(iter(votes))
            env[name] = carried[name]
            continue
        said = "; ".join(f"{'stock (unset/blank)' if v is None else repr(v)}: "
                         f"{', '.join(ns[:3])}{f' and {len(ns) - 3} more' if len(ns) > 3 else ''}"
                         for v, ns in votes.items())
        problems.append(f"the cells disagree on {name} ({said}) - the shots can take ONE "
                        f"picture: pass --shots-env {name}=<value> (`{name}= ` for the stock "
                        f"path), or give every cell the same --env")
    for cname, ce in per:
        for k in ce:
            if k not in GLIDE_KEY_PINS and k not in env:
                uncarried.setdefault(k, []).append(cname)
    return env, carried, problems, uncarried


# "!!! NOT APPLIED: ..." / "!!! NOT CHECKED: ..." - v56k_bench's campaign start,
# v56k_shots and v56k_repro_q3 (glide_key_values_blanked): a Glide-key value the
# launch blanked, or a check that could not be made
NOT_APPLIED_RE = re.compile(r"!!! NOT (?:APPLIED|CHECKED): [^\r\n]*")


def not_applied(text):
    """Every distinct "!!! NOT APPLIED/CHECKED" line in a cell's or the shots' output."""
    out = []
    for m in NOT_APPLIED_RE.findall(text or ""):
        if m not in out:
            out.append(m)
    return out


def shots_argv(a, cfg, shot_dir, env, games=None, res=None, python=sys.executable):
    """v56k_shots.py's command line for this round's screenshots: the round's games and
    resolutions - or ONE of each (an --aaf-shots launch) - at its cfg, in this boot
    (--no-reboot), every K=V of `env` (shots_round_env: an --aaf round's switches, then
    shots_env_plan's - every --shots-env, plus the cells' carried Glide-key switches) an --env."""
    argv = [python, str(HERE / "v56k_shots.py"), "--host", a.host, "--configs", str(cfg),
            "--games", games or a.shots_games or DEFAULT_SHOTS["games"],
            "--res", res or a.shots_res or DEFAULT_SHOTS["res"],
            "--depth", str(DEFAULT_SHOTS["depth"]), "--no-reboot", "--outdir", str(shot_dir)]
    for k, v in env.items():
        argv += ["--env", f"{k}={v}"]
    return argv


def shots_round_env(aaf_env, plan_env):
    """The shots' process environment {K: V}: an --aaf round's switches (aaf_cell_env - they
    reach every cell through bench_argv(env=...), never a cell's own --env, so shots_env_plan
    cannot see them), then shots_env_plan's (every --shots-env, the cells' carried Glide-key
    switches), which win a name both give: the operator's word, or what the cells' own --env
    gave them (it follows the --aaf switches on each cell's command line too)."""
    env = dict(str(kv).split("=", 1) for kv in aaf_env)
    env.update(plan_env)
    return env


def aaf_failed_launches(rec):
    """the cells and --aaf-shots captures whose C:\\glideaa.log verdict failed"""
    out = [row["name"] for row in rec.get("cells", []) if row.get("aaf") and not row["aaf"]["ok"]]
    shots = rec.get("shots") or {}
    out += [s["shot"] for s in (shots.get("aaf") or []) if not s["aaf"]["ok"]]
    return out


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


def aaf_line_text(line):
    """a log line's text, without its date, time and pid"""
    return AAF_LINE_PREFIX.sub("", line.strip())[:300]


def aaf_close_proof(text):
    """(filtered, still, back): the chips the open filtered ("filtered chips 0x.." - hwcaaf.c
    hwcAafOpen's line before the writes), and those a `close:` line reads "-> still the resolve
    filter" for (the filter ran the whole session) and "restored, read back ... -> ok (stock
    scaler)" for (the restore took). Only the close's own lines count: a rollback's, a suspend's
    and a refused jitter row's restores say "ok (stock scaler)" too."""
    m = re.search(r"filtered chips 0x([0-9a-fA-F]+)", text)
    filtered = {c for c in range(8) if m and int(m.group(1), 16) >> c & 1}
    still = {int(c) for c in re.findall(r"(?:^|\s)close: chip(\d) [^\r\n]*-> still the resolve filter", text, re.M)}
    back = {int(c) for c in re.findall(r"(?:^|\s)close: chip(\d) [^\r\n]*restored, read back [^\r\n]*"
                                       r"-> ok \(stock scaler\)", text, re.M)}
    return filtered, still, back


def aaf_cell_verdict(text, aaf, cfg):
    """C:\\glideaa.log after one cell -> {"ok", "why", "active", "refused",
    "board_changed", "close_proof", "failures"}. The filter acts at scan-out:
    this log is the only proof the cell ran with it. failures: every line the
    Glide logged as a register failure (AAF_FAIL_RE) - any one fails the cell
    (and stops the round). close_proof: EVERY filtered chip read "still the
    resolve filter" before the close's restore and "ok (stock scaler)" after
    it, on the close's own lines."""
    v = {"ok": False, "why": "", "active": None, "refused": None, "board_changed": False,
         "close_proof": False, "failures": []}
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
    v["failures"] = [aaf_line_text(ln) for ln in text.splitlines() if AAF_FAIL_RE.search(ln)]
    filtered, still, back = aaf_close_proof(text)
    v["close_proof"] = bool(filtered) and filtered <= still and filtered <= back
    if v["board_changed"]:
        v["why"] = "BOARD STATE CHANGED - a register write reached a chip it was not for"
        return v
    if v["failures"]:
        v["why"] = (f"the Glide logged {len(v['failures'])} register failure(s), the first: "
                    f"{v['failures'][0]}")
        return v
    wants = aaf_scaler_write(aaf, cfg) or (cfg == 8 and _word(aaf.get("FX_GLIDE_AA8_ROOKS")) in
                                           ("1", "on", "yes", "true"))
    if wants and not v["active"] and not v["refused"]:
        v["why"] = "a filter was asked for and the log says neither ACTIVE nor REFUSED"
        return v
    if v["active"] and aaf_scaler_write(aaf, cfg) and not v["close_proof"] and \
            re.search(r"(?:^|\s)close: ", text, re.M):
        # the game closed Glide and the close did not prove every filtered chip
        v["why"] = (f"ACTIVE {v['active']} - close-time proof INCOMPLETE: filtered chips "
                    f"{sorted(filtered) or '(none named)'}, still the filter at the close {sorted(still)}, "
                    f"restored and read back {sorted(back)}")
        return v
    v["ok"] = True
    v["why"] = ("ACTIVE " + v["active"]) if v["active"] else \
               ("REFUSED - " + v["refused"]) if v["refused"] else "decided (no filter asked here)"
    if v["active"] and aaf_scaler_write(aaf, cfg) and not v["close_proof"]:
        v["why"] += " - NO close-time proof (the game did not close Glide: the kernel re-copies the slaves)"
    return v


def aaf_stops_round(verdict, logged, ran):
    """One judged launch stops the round (exit 8): a BOARD STATE CHANGED, any register failure the
    Glide logged (the next launch is a new process that repeats the same writes), or a launch that
    produced its result (ran: an fps, a PNG) with no log - the AAF Glide never ran there, and the
    result would read as "the filter made no difference"."""
    return bool(verdict["board_changed"] or verdict["failures"] or (not logged and ran))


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


async def aaf_before_launch(ip, aaf_log, traced, tag):
    """Before one Glide launch of an --aaf round (a timed cell, or one capture of --aaf-shots):
    C:\\glideaa.log must be that launch's alone - deleted and PROVEN gone (a failed check is not a
    deletion), the trace too when the round is traced. Returns why the launch must not happen
    (the round stops, exit 8), or None."""
    if not await delete_file(ip, aaf_log):
        return f"{aaf_log} could not be deleted before {tag} - its verdict would mix launches"
    if traced:
        await delete_file(ip, AAF_TRACE)
    return None


async def aaf_judge_launch(ip, aaf_log, traced, outdir, tag, aaf, cfg, ran):
    """After one Glide launch of an --aaf round: read C:\\glideaa.log (DOWNLOAD, never EXEC type;
    AAF_READ_TRIES tries), keep it as <tag>_glideaa.log (the trace as <tag>_glidetrace.log) and judge
    it (aaf_cell_verdict). Returns (verdict, stop): stop is why the round must stop now (exit 8) or
    None - a log that could not be READ (that is not "the Glide never ran"), or aaf_stops_round.
    ran: the launch produced its result (an fps, a PNG). The cell loop and --aaf-shots both judge
    through here, so their rules cannot drift."""
    for attempt in range(AAF_READ_TRIES):
        if attempt:
            await asyncio.sleep(AAF_RETRY_S)
        state, data = await probe_file(ip, aaf_log)
        if state != "unknown":
            break
    if state == "unknown":
        why = f"{aaf_log} could not be READ after {tag} ({data}) - this launch cannot be judged"
        return ({"ok": False, "why": why, "active": None, "refused": None, "board_changed": False,
                 "close_proof": False, "failures": []}, why)
    if data:
        (Path(outdir) / f"{tag}_glideaa.log").write_bytes(data)
    if traced:
        tr = await fetch_file(ip, AAF_TRACE)
        if tr:
            (Path(outdir) / f"{tag}_glidetrace.log").write_bytes(tr)
    verdict = aaf_cell_verdict(data.decode("latin-1", "replace") if state == "present" else None, aaf, cfg)
    return verdict, (verdict["why"] if aaf_stops_round(verdict, bool(data), ran) else None)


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


def hold_box(a, rec, minutes):
    """Write (or refresh) this round's autodeploy hold on its box. A hold that could not be
    written is SAID - in the log and in round.json - never assumed."""
    try:
        h = deployhold.hold(a.host, minutes, HOLDER, why="benchmark round cfg %s -> %s" % (a.cfg, a.outdir))
        rec["autodeploy_hold"] = "held until " + h["until_text"]
        return True
    except deployhold.HoldTaken as e:   # held already - by someone else, whose hold we leave alone
        note = "held by %s until %s (not this round's hold)" % (e.record.get("by"), e.record.get("until_text"))
        if rec.get("autodeploy_hold") != note:
            log(f"  the box is already {note}")
        rec["autodeploy_hold"] = note
        return True
    except Exception as e:          # noqa: BLE001 - the round goes on, unprotected and saying so
        rec["autodeploy_hold"] = "NOT HELD: %s: %s" % (type(e).__name__, e)
        log(f"  !!! autodeploy hold not written ({type(e).__name__}: {e}) - a GAMESYNC may start "
            f"during the round")
        return False


def release_box(host):
    """Remove THIS round's hold (deployhold.release by=HOLDER: never another job's)."""
    try:
        if deployhold.release(host, by=HOLDER):
            log("autodeploy hold released")
    except Exception as e:          # noqa: BLE001
        log(f"!!! autodeploy hold NOT released ({type(e).__name__}: {e}) - it expires by itself")


async def gamesync_state(ip):
    """GAMESYNC STATUS as a dict, or {"unreadable": why}. Never raises."""
    try:
        st, d = await cmd(ip, "GAMESYNC STATUS", 30)
        txt = d.decode("latin-1", "replace")
        if st == RESP_ERROR:
            return {"unreadable": txt.strip()[:120]}
        j = json.loads(txt)
        return j if isinstance(j, dict) else {"unreadable": "not a JSON object"}
    except Exception as e:          # noqa: BLE001
        return {"unreadable": f"{type(e).__name__}: {e}"[:120]}


async def gamesync_wait(ip, wait_s, poll=30.0):
    """The box's GAMESYNC state once it is not syncing - or, after wait_s, the busy state.
    A run already going when the round starts (started before the hold, or by hand) would
    otherwise share the box with every cell."""
    end = time.time() + wait_s
    keep = ("state", "current_title", "elapsed_s", "files_written", "titles_done", "titles_total",
            "unreadable")
    while True:
        gs = await gamesync_state(ip)
        if gs.get("state") not in GAMESYNC_BUSY or time.time() >= end:
            return {k: gs.get(k) for k in keep if k in gs}
        log(f"  a GAMESYNC is {gs.get('state')} on the box ({gs.get('current_title') or '?'}) - "
            f"waiting for it to finish")
        await asyncio.sleep(poll)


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
    """The round (_amain); this round's autodeploy hold is released however it ends."""
    try:
        return await _amain(a)
    finally:
        if not getattr(a, "dry_run", False):
            release_box(a.host)


async def _amain(a):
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
    shots_plan = ("none" if a.no_shots else
                  "none (an --aaf round: --aaf-shots takes them)" if aaf and not getattr(a, "aaf_shots", False)
                  else DEFAULT_SHOTS)
    log(f"AA round cfg {cfg} ({LABEL.get(cfg)}) on {a.host}: {len(cells)} timed cell(s), "
        f"shots {shots_plan}"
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
    # panel 2.4.2: the shots get the cells' Glide-key switches (shots_env_plan) - decided
    # here, before the reboot, so a round whose cells disagree stops at no cost. An --aaf
    # round takes shots only with --aaf-shots (one launch per game and resolution, below):
    # its own switches lead their environment (shots_round_env), and a round that takes no
    # shots has no picture for the cells to disagree about
    takes_shots = not a.no_shots and (not aaf or getattr(a, "aaf_shots", False))
    plan_env, carried, problems, uncarried = shots_env_plan(cells, a.shots_env)
    shots_env = shots_round_env(aaf_env, plan_env)
    shot_cmd = shots_argv(a, cfg, outdir / "shots", shots_env) if takes_shots and not aaf else None
    if takes_shots:
        for k, v in carried.items():
            log(f"  shots: {k}={v} carried from the cells (every cell arms it)")
        for k, ns in uncarried.items():
            log(f"  shots: the cells' --env {k} ({', '.join(ns[:3])}{' ...' if len(ns) > 3 else ''}) "
                f"does not reach the shots (--shots-env {k}=<value> to photograph it)")
    if a.dry_run:
        for p in plan:
            print("  ", p)
        if shot_cmd:
            print("  ", " ".join(shot_cmd[1:]))
    if problems and takes_shots:
        rec["stopped"] = "shots: " + "; ".join(problems)
        for p in problems:
            log(f"  REFUSING: {p}")
        if not a.dry_run:
            (outdir / "round.json").write_text(json.dumps(rec, indent=1))
        return 8
    if a.dry_run:
        return 0
    rec["shots_env"] = shots_env

    def save_rec():
        rec["updated"] = datetime.now().isoformat(timespec="seconds")
        (outdir / "round.json").write_text(json.dumps(rec, indent=1))

    hold_box(a, rec, HOLD_FIRST_MIN)            # before the reboot: autodeploy answers a box that comes back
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

    gs = await gamesync_wait(a.host, getattr(a, "gamesync_wait", 1200))
    rec["gamesync_before"] = gs
    if gs.get("state") in GAMESYNC_BUSY:
        rec["stopped"] = (f"a GAMESYNC is {gs['state']} on the box ({gs.get('current_title') or '?'}) and did "
                          f"not finish in {getattr(a, 'gamesync_wait', 1200)} s - a round shares no box with one")
        save_rec()
        log(f"  PREFLIGHT: {rec['stopped']}")
        return 11
    if gs.get("unreadable"):
        log(f"  GAMESYNC STATUS could not be read ({gs['unreadable']}) - a sync during the round cannot be ruled out")
    class_key = await glide_class_key(a.host)
    diag = await read_diag(a.host)
    rec["diag_before"] = {k: diag.get(k) for k in ("SliAA", "SliAALive", "SliAAAutoOff", "SliPersistAll",
                                                   "SliAAVendorRecipe", "PalGuard", "ClutRead", "D3DSafe", "D3DFeat",
                                                   "AaFilter")}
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
                why = await aaf_before_launch(a.host, aaf_log, traced, name)
                if why:
                    log(f"  {why}")
                    rec["stopped"] = why
                    save_rec()
                    return 8
            hold_box(a, rec, max(HOLD_FIRST_MIN, a.cell_timeout / 60.0 + 15))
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
            # a Glide-key value this cell's launch blanked (v56k_bench says it at its
            # start): the cell measured the build's DEFAULT path for that name
            na = not_applied(out)
            if na:
                row["not_applied"] = na
            rec["cells"].append(row)
            log(f"  [{i}/{len(cells)}] {name:<14} {cell[1]:<15} {cell[2]}x{cell[3]}  "
                f"{f'{fps:.1f} fps' if fps is not None else 'NO RESULT: ' + row.get('note', '')}"
                f"{'' if rc == 0 else '  (timed out)' if rc is None else f'  (v56k_bench exit {rc})'}")
            for line in na:
                log(f"      {line}")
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
                # a log that could not be READ stops the round before any verdict is made of it
                # (it is not "no log", which would blame the Glide); a changed board, any register
                # failure the Glide logged, or an fps with no log stops it too (aaf_stops_round)
                verdict, stop = await aaf_judge_launch(a.host, aaf_log, traced, outdir, name, aaf, cfg,
                                                       fps is not None)
                row["aaf"] = verdict
                save_rec()
                log(f"      AAF: {'ok' if verdict['ok'] else 'FAILED'} - {verdict['why']}")
                if stop:
                    rec["stopped"] = f"AAF after {name}: {stop}"
                    save_rec()
                    log(f"  !!! {rec['stopped']} - stopping the round; no further Glide title is "
                        f"launched in this boot")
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

        # shots_env (shots_round_env) and shot_cmd were decided before the reboot
        if not a.no_shots and aaf and not getattr(a, "aaf_shots", False):
            rec["shots"] = {"skipped": AAF_SHOTS_SKIPPED}
            log(f"  shots: none - {AAF_SHOTS_SKIPPED} (--aaf-shots takes them, each judged like a cell)")
            save_rec()
        elif not a.no_shots and aaf:
            # --aaf-shots: ONE v56k_shots launch per game and resolution (its own order: resolution,
            # then game), each wrapped exactly like a cell - log deleted before, the agent alive
            # after, the log read and judged - and the same stops
            shot_dir = outdir / "shots"
            games = [g for g in (a.shots_games or DEFAULT_SHOTS["games"]).split(",") if g]
            resl = [r_ for r_ in (a.shots_res or DEFAULT_SHOTS["res"]).split(",") if r_]
            rec["shots"] = {"files": [], "aaf": [], "env": shots_env}
            for res_ in resl:
                for g in games:
                    tag = f"shot_{g}_{res_}"
                    why = await aaf_before_launch(a.host, aaf_log, traced, tag)
                    if why:
                        log(f"  {why}")
                        rec["stopped"] = why
                        save_rec()
                        return 8
                    pngs = lambda: set(shot_dir.glob("*.png")) if shot_dir.exists() else set()  # noqa: E731
                    before = pngs()
                    argv = shots_argv(a, cfg, shot_dir, shots_env, games=g, res=res_)
                    log(f"  {tag}: {' '.join(argv[2:])}")
                    hold_box(a, rec, max(HOLD_FIRST_MIN, a.cell_timeout / 60.0 + 15))
                    try:
                        r = subprocess.run(argv, capture_output=True, text=True, timeout=a.cell_timeout,
                                           cwd=str(REPO))
                        out = r.stdout + r.stderr
                    except subprocess.TimeoutExpired:
                        out = f"[v56k_aa_round: {tag} timed out after {a.cell_timeout} s]"
                    (outdir / f"{tag}.log").write_text(out)
                    new = sorted(p_.name for p_ in pngs() - before)
                    rec["shots"]["files"] += new
                    # a Glide-key value this capture's launch blanked (v56k_shots says it): the
                    # capture shows the build's DEFAULT path for that name (panel 2.4.2)
                    na = not_applied(out)
                    for line in na:
                        log(f"      {line}")
                        if line not in rec["shots"].setdefault("not_applied", []):
                            rec["shots"]["not_applied"].append(line)
                    save_rec()
                    if not await alive(a.host):
                        rec["stopped"] = (f"the agent stopped answering after {tag} - the box has probably "
                                          f"frozen")
                        save_rec()
                        log(f"  !!! {rec['stopped']}. A frozen .124 needs its power cut. After the power "
                            f"cycle DOWNLOAD {aaf_log}{' and ' + AAF_TRACE if traced else ''}. Stopping.")
                        return 6
                    verdict, stop = await aaf_judge_launch(a.host, aaf_log, traced, outdir, tag, aaf, cfg,
                                                           bool(new))
                    rec["shots"]["aaf"].append({"shot": tag, "files": new, "aaf": verdict,
                                                **({"not_applied": na} if na else {})})
                    save_rec()
                    log(f"      {len(new)} PNG(s); AAF: {'ok' if verdict['ok'] else 'FAILED'} - {verdict['why']}")
                    if stop:
                        rec["stopped"] = f"AAF after {tag}: {stop}"
                        save_rec()
                        log(f"  !!! {rec['stopped']} - stopping the round; no further Glide title is "
                            f"launched in this boot")
                        return 8
            log(f"  shots: {len(rec['shots']['files'])} PNG(s)")
        elif shot_cmd:
            hold_box(a, rec, max(HOLD_FIRST_MIN, a.cell_timeout * 3 / 60.0 + 15))
            shot_dir = outdir / "shots"
            argv = shot_cmd
            log(f"  shots: {' '.join(argv[2:])}")
            try:
                r = subprocess.run(argv, capture_output=True, text=True, timeout=a.cell_timeout * 3, cwd=str(REPO))
                out = r.stdout + r.stderr
            except subprocess.TimeoutExpired as e:
                out = f"[v56k_aa_round: shots timed out]"
            (outdir / "shots.log").write_text(out)
            files = sorted(p.name for p in shot_dir.glob("*.png")) if shot_dir.exists() else []
            rec["shots"] = {"files": files, "tail": out.strip().splitlines()[-4:], "env": shots_env}
            na = not_applied(out)
            if na:
                rec["shots"]["not_applied"] = na
            log(f"  shots: {len(files)} PNG(s)")
            for line in na:
                log(f"      {line}")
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
            f"{'  !!! NOT APPLIED/CHECKED (round.json)' if row.get('not_applied') else ''}"
            + (f"  AAF {'ok' if row['aaf']['ok'] else 'FAILED'}: {row['aaf']['why']}" if row.get("aaf") else ""))
    n_na = sum(1 for row in rec["cells"] if row.get("not_applied"))
    if n_na or (rec.get("shots") or {}).get("not_applied"):
        log(f"!!! {n_na} cell(s){' and the shots' if (rec.get('shots') or {}).get('not_applied') else ''} "
            f"said NOT APPLIED (a Glide-key value the launch blanked: they show the build's "
            f"DEFAULT path for it, not the value in the key) or NOT CHECKED (the key could not "
            f"be read) - see round.json")
    rc = 0
    if aaf and (aaf_scaler_write(aaf, cfg) or (cfg == 8 and _word(aaf.get("FX_GLIDE_AA8_ROOKS")) in
                                               ("1", "on", "yes", "true"))):
        if not any((row.get("aaf") or {}).get("active") for row in rec["cells"]):
            rec["aaf_never_active"] = True
            save_rec()
            log("  !!! the filter was asked for and NO cell ran it ACTIVE - this round says nothing "
                "about the filter (read the *_glideaa.log files)")
            rc = 8
    # one AAF launch that failed its own log's verdict fails the round: a failed cell never comes
    # with exit 0, whatever another cell did (094g final review, 2026-12-16)
    failed = aaf_failed_launches(rec)
    if aaf and failed:
        rec["aaf_cells_failed"] = failed
        save_rec()
        log(f"  !!! {len(failed)} AAF launch(es) FAILED their C:\\glideaa.log verdict: {', '.join(failed)} - "
            f"this round is NOT a pass (read their *_glideaa.log files)")
        rc = 8
    return rc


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
                    help="extra process environment for the SHOTS only (e.g. RETRO_GLIDE_AA_LFB_READ=1). "
                         "A gated Glide-key switch (FX_GLIDE_OSD*, FX_GLIDE_AA_*) every cell arms with one "
                         "value is carried to the shots without it; when the cells disagree the round "
                         "refuses until this names the shots' value ('K= ' = the stock path)")
    ap.add_argument("--no-shots", action="store_true")
    ap.add_argument("--aaf-shots", action="store_true",
                    help="an --aaf round takes no screenshots by default (each is a filter-on Glide open, "
                         "and the filter acts at scan-out, so no shot shows it); this takes them: one "
                         "v56k_shots launch per game and resolution, each judged by its own C:\\glideaa.log "
                         "like a cell, with the cells' stops")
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
    ap.add_argument("--gamesync-wait", type=int, default=1200,
                    help="seconds to wait for a GAMESYNC already running on the box before the first "
                         "cell; still running after that = the round stops (exit 11)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    a.only = [x for x in a.only.split(",") if x]
    bad = [e for e in a.shots_env if "=" not in e or not e.split("=", 1)[0]]
    if bad:
        ap.error(f"--shots-env takes K=V, got {bad}")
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
