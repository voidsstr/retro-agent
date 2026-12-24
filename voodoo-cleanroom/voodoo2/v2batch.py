#!/usr/bin/env python3
"""v2batch.py - a batch of v2run.py cells on a Win9x Voodoo 2 box, one clean boot.

    python3 voodoo-cleanroom/voodoo2/v2batch.py --host 192.168.1.243 --plan PLAN.json [--reboot]

PLAN.json:

    {"name": "ab1220",
     "common": ["--game-dir", "E:\\\\GAMES\\\\Quake2Win9x", "--cvar", "s_khz=22"],
     "cells": [{"label": "stock2_w", "timing": false, "args": ["--dll", "stock"]},
               {"label": "ours2_a",  "args": ["--dll", "out/glide2x_v2.dll"]}, ...]}

What it adds to running v2run.py by hand, each for a reason this lane has paid for:

- **It waits for GAMESYNC to be idle first, and holds retro-autodeploy off the box for
  the whole batch** (scripts/fleet/deployhold.py, in-process). A sync's SMB reads and disk
  writes on a 166 MHz Pentium are not free; a cell measured under one is not a timing. With
  no live hold it holds the box under its own name, refreshes that before every cell and
  releases only that (deployhold.release by=its name). A live hold taken by hand
  (`deployhold.py hold`, or --job-hold HOLDER) is the job's: the batch runs under it, never
  refreshes, shortens or releases it, and stops before a cell it would not cover. Anyone
  else's live hold: REFUSED, that hold left alone (the review of 2026-12-23, finding C).
  summary.json "hold" says which, and what was left.
- **`--reboot` starts from one clean boot** (scripts/fleet/safe-reboot.py), then settles.
- **It stops at the first cell that needed a kill.** Every kill of quake2.exe left .243's
  DirectSound degraded until a reboot (fps 25 -> 16.6, then a hang at "Initializing
  DirectSound"), so every later cell in that boot would measure the damage, not the Glide.
  The bench no longer kills (it sets nextserver after demomap - test_q2_bench_nextserver.py);
  a kill now means something new, and the batch says so instead of carrying on.
- **It reads each cell's results.json, not v2run's exit code**, and writes a summary
  (summary.json, summary.md) naming every cell's Glide md5s, fps and notes.
- Paths in "args" that exist relative to this directory are made absolute.
- **It DOWNLOADs the game's baseq2\\config.cfg into the batch folder before the first cell
  and after the last** (config_before.cfg, config_after.cfg; summary.json "config_cfg"):
  Quake II archives the renderer cvars and gl_driver there, nobody had read .243's, and the
  mglx gate needs it naming 3dfxgl again at the end (docs/v2-minigl-plan.md 1.3, 6.5, R21, R25).

- **It stops at the first cell v2run.py did not finish cleanly**: any nonzero exit (a refused
  run, an exception), a kill, a fault dialog closed, a dialog left up, a restore_error. A
  stop that leaves the box needing a reboot (a kill, a fault, a failed glreset9x, quake2.exe
  still up) is "needs_reboot" in summary.json, and **the next batch on that host refuses to
  start without --reboot** (DirectSound stays degraded until one).
- **The plan is checked before anything on the box changes** (the review of 2026-12-23):
  no "--step-c" or "--attended" in any args (step C is the operator's choice, never a
  plan's); a plan that stages mglx says "step": "B" or "C"; in a step B plan every mglx cell
  holds itself at step B with its own --env (MGLX_TRANSPORT=0 or 2, FX_V2_CMD_TRANSPORT=0); a
  plan's "md5" ({path: md5}) pins every file it stages - required with "step" - and each file
  must still hash to it. A step C plan runs only with v2batch --step-c, and on any host but
  the 86Box VMs also --attended OPERATOR --stepc-record FILE (gate.stepc_record_problems: a
  passing VM step C batch, a passing inert check on this host, the asm packet diff); the
  record goes into summary.json "attended".
- **It reads the game folder before the first cell and after the last** (summary.json
  "box_initial", "box_final": the md5s of glide2x.dll, glide3x.dll and 3dfxgl.dll and every
  DLL there), matched against the plan's "box_final" ({"glide2x.dll": md5, ..., "absent":
  [...]}) or, without one, against what it found first. A box not as the plan expects is
  refused before the first cell; a mismatch at the end prints a banner, and gate.py and
  tools/inertjudge.py FAIL the batch.
- **It records the host services' journal lines naming the box** (summary.json
  "host_contacts", per cell): retro-gameindex is held off by deployhold; retro-chat-daemon is
  not, and is not stopped - it serves every Win98 agent, and a Win98 box's Winsock does not
  survive an RST. Its long-poll and keepalive are not journaled at all.

- **A plan names the runner its cells run under** ("runner", default "v2run"; RUNNERS):
  "ue1run" runs each cell with ue1run.py - Unreal Gold's castle-flyby timedemo, the [S2]
  period target (plans/ue1p1224.json). One runner per plan (a cell may repeat the plan's,
  never name another): the batch reads one game folder. For a ue1run plan the batch reads
  <game dir>\\System (where GlideDrv loads GLIDE2X.DLL from: glide2x.dll, glide3x.dll and
  3dfxspl2.dll, and every DLL there) and System\\User.ini (UE1 rewrites it at exit) instead
  of the Quake II folder and baseq2\\config.cfg, passes each cell --held-by <the live hold's
  holder> (ue1run refuses a box another job holds, as the batch does), and judges every
  cell's arguments with ue1run's own parser before anything on the box changes; such a plan
  has no "step", carries none of the batch's own flags (--host, --port, --label, --held-by)
  and pins the md5 of every file it stages. Every refusal above applies to it as well. Each
  ue1run row carries the cell's HWPROFILE clock and RAM (cpu_mhz, ram_mb).
- **A cell that did not put the game folder back keeps the hold.** When the last cell's
  restore_error says so (NOT_PUT_BACK: a put-back that never ran - the game still up, the box
  not answering; ue1run's "left on the box: ..." - or a file that did not land), the batch
  does not release its own hold: it refreshes it for max(--cell-hold, 60) min, so it lapses
  by itself, and a job's hold is left as it is either way. retro-autodeploy then does not
  sync that folder before someone puts it back. summary.json "hold" says "kept" and why;
  `deployhold.py release <ip>` once the box is put back.
- **needs_reboot also reads ue1run's log facts**: a game that recorded a crash, or ended by
  itself without the timedemo's appRequestExit(0), may have left Glide holding the Voodoo 2.

The batch's own folder is results/batch_<stamp>_<name>/: plan.json, batch.log, and the
summary; each cell's run folder is the usual results/<stamp>_<label>/, named in the summary.
"""
import argparse
import asyncio
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)
from client.retro_protocol import RetroConnection  # noqa: E402

sys.path.insert(0, os.path.join(ROOT, "scripts", "fleet"))
import deployhold  # noqa: E402

HOLD_DIR = None                       # deployhold's own (~/.retro-fleet/autodeploy-holds); tests point it elsewhere

SECRET = os.environ.get("RETRO_AGENT_SECRET", "retro-agent-secret")
BUSY = ("sizing", "copying")          # agent/src/gamesync.c state names
GAME_DIR_DEFAULT = r"C:\Games\Quake2Win9x"   # v2run.py --game-dir's default
VM_AGENTS = {("127.0.0.1", 19930), ("127.0.0.1", 19931)}   # the 86Box Win98 VMs (v2run.VM_AGENTS)
NEVER_IN_A_PLAN = ("--step-c", "--attended")
FILE_FLAGS = ("--dll", "--dll3", "--gl-dll")       # v2run.py: FILE, or keep / stock (not --gl-dll)
BOX_DLLS = ("glide2x.dll", "glide3x.dll", "3dfxgl.dll")
JOURNAL_UNITS = ("retro-gameindex", "retro-chat-daemon")
# what each runner's cells need from the batch. v2run: Quake II (v2run.py). ue1run: Unreal Gold's
# castle-flyby timedemo (ue1run.py), which runs in <game dir>\System and rewrites System\User.ini
RUNNERS = {
    "v2run": {"script": "v2run.py", "game_dir": GAME_DIR_DEFAULT, "box_dir": "", "dlls": BOX_DLLS,
              "config": "baseq2\\config.cfg", "config_name": "config.cfg",
              "config_files": ("config_before.cfg", "config_after.cfg"), "image": "quake2.exe",
              "held_by": False, "row_extra": (), "row_hw": False},
    "ue1run": {"script": "ue1run.py", "game_dir": r"E:\GAMES\UnrealGold", "box_dir": "\\System",
               "dlls": ("glide2x.dll", "glide3x.dll", "3dfxspl2.dll"),
               "config": "System\\User.ini", "config_name": "User.ini",
               "config_files": ("user_ini_before.ini", "user_ini_after.ini"), "image": "unreal.exe",
               "held_by": True,
               "row_extra": ("arm", "sound", "res", "vsync", "cycles", "cycle2_fps", "warm", "target_fps",
                             "gap_fps", "gap_pct", "accepted", "refusals", "period_comparable",
                             "glide2x_md5", "glide2x_is_kit", "banner_expected"),
               "row_hw": True},
}
BATCH_OWN = ("--host", "--port", "--label", "--held-by")    # the batch passes these to a ue1run cell


def runner_name(plan):
    return plan.get("runner") or "v2run"


def runner_of(plan):
    """the plan's RUNNERS entry (v2run's for a runner plan_problems refuses)"""
    return RUNNERS.get(runner_name(plan), RUNNERS["v2run"])


def log(fh, msg):
    line = "[%s] %s" % (time.strftime("%H:%M:%S"), msg)
    print(line, flush=True)
    fh.write(line + "\n")
    fh.flush()


async def agent_json(host, port, cmd, timeout=20.0):
    c = RetroConnection(host, port)
    await c.connect(SECRET, timeout=timeout)
    try:
        return json.loads(await c.command_text(cmd))
    finally:
        await c.close()


async def agent_download(host, port, path, timeout=20.0):
    """the bytes of a file on the box (DOWNLOAD, never EXEC type), or None when it has none"""
    c = RetroConnection(host, port)
    await c.connect(SECRET, timeout=timeout)
    try:
        st, d = await c.send_command("DOWNLOAD " + path)
        return d if st == 1 or (st == 0 and d and not d.startswith(b"ERR")) else None
    finally:
        await c.close()


def game_dir_of(plan):
    """the --game-dir the plan's cells run in: the last one given, as argparse takes it, from the
    common args and then the first cell's (default: the runner's own default)"""
    gd = runner_of(plan)["game_dir"]
    args = list(plan.get("common", [])) + list((plan.get("cells") or [{}])[0].get("args", []))
    for i, x in enumerate(args[:-1]):
        if x == "--game-dir":
            gd = args[i + 1]
    return gd.rstrip("\\")


def config_record(bdir, name, data, quake=True):
    """config.cfg as found: saved under bdir/name, summarised (v2run.cfg_info) - None if absent.
    quake False (a ue1run plan's User.ini): its size and md5 only"""
    if data is None:
        return None
    with open(os.path.join(bdir, name), "wb") as f:
        f.write(data)
    if not quake:
        return {"size": len(data), "md5": hashlib.md5(data).hexdigest(), "file": name}
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    import v2run
    return dict(v2run.cfg_info(data), file=name)


async def ping(host, port):
    try:
        c = RetroConnection(host, port)
        await c.connect(SECRET, timeout=10.0)
        try:
            return (await c.command_text("PING")).strip() == "PONG"
        finally:
            await c.close()
    except Exception:  # noqa: BLE001 - not answering is the answer
        return False


def cli_holder():
    """who a hold taken by hand is by: scripts/fleet/deployhold.py's CLI writes this, always"""
    return "deployhold.py (%s)" % os.environ.get("USER", "?")


class Holds:
    """The batch's deployhold (finding C of the review of 2026-12-23). Until then each hold was a
    `deployhold.py hold` (check=True) and the batch ended with an unconditional `deployhold.py
    release`, which deletes ANY holder's hold: one that failed because another job held the box
    then lifted that job's hold, and every batch lifted the night's own job hold.

    Now, decided once, before anything else touches the box:
    - no live hold: the batch holds the box under its OWN name, refreshes it before every cell and
      releases it in the finally - deployhold.release(by=its name), so never another's;
    - a live hold by `job` (default: the CLI's holder, i.e. a hold taken by hand with
      deployhold.py hold): the batch runs UNDER it - never refreshes, shortens or releases it - and
      stops before a cell (or the reboot) the hold would not cover by `need` minutes;
    - a live hold by anyone else: REFUSED, nothing run, that hold left as it is."""

    def __init__(self, host, own, job, why, hold_dir=None):
        self.host, self.own, self.job, self.why, self.dir = host, own, job, why, hold_dir
        self.mode, self.held, self.rec = None, False, None

    def start(self, minutes):
        cur, none = deployhold.read(self.host, self.dir)
        if cur is None:
            self.mode = "own"
            self.refresh(minutes)
            return "held %s until %s as %r (%s)" % (self.host, self.rec["until_text"], self.own, none)
        if cur.get("by") == self.job:
            self.mode, self.rec = "job", cur
            self.cover(minutes)
            return ("running under the job's hold: %s until %s (%s) - this batch neither refreshes nor "
                    "releases it" % (cur["by"], cur.get("until_text"), cur.get("why")))
        self.mode, self.rec = "refused", cur
        raise RuntimeError("REFUSED: %s is held by %s until %s (%s) - not this batch's hold and not the job's "
                           "(%s): another job may be using the box. Nothing was run; that hold is left as it is"
                           % (self.host, cur.get("by"), cur.get("until_text"), cur.get("why"), self.job))

    def refresh(self, minutes):
        """before every cell: refresh the batch's own hold, or check the job's still covers it"""
        if self.mode == "job":
            return self.cover(minutes)
        try:
            self.rec = deployhold.hold(self.host, minutes, self.own, self.why, hold_dir=self.dir)
        except deployhold.HoldTaken as e:
            self.held = False           # ours lapsed and another job took the box: never released by us
            raise RuntimeError("the batch's own hold on %s could not be refreshed: %s" % (self.host, e))
        self.held = True

    def cover(self, minutes):
        cur, none = deployhold.read(self.host, self.dir)
        if cur is None or cur.get("by") != self.job:
            raise RuntimeError("the job's hold on %s is gone (%s) - stopped; take it again before any "
                               "batch" % (self.host, none or "now held by %s" % cur.get("by")))
        left = (cur["until"] - time.time()) / 60.0
        if left < minutes:
            raise RuntimeError("the job's hold on %s ends at %s, %.0f min from now - not the %d min the "
                               "next step needs: refresh it (deployhold.py hold %s 720 ...) and run the "
                               "rest" % (self.host, cur.get("until_text"), left, minutes, self.host))
        self.rec = cur

    def end(self):
        """the finally: release the batch's own hold only - by its name - and say what is left"""
        out = {"mode": self.mode, "by": (self.rec or {}).get("by"), "until": (self.rec or {}).get("until_text"),
               "released": False}
        if self.mode == "own" and self.held:
            out["released"] = deployhold.release(self.host, self.dir, by=self.own)
        cur, none = deployhold.read(self.host, self.dir)
        out["after"] = ("held by %s until %s (%s)" % (cur["by"], cur.get("until_text"), cur.get("why"))
                        if cur else none)
        return out


async def wait_sync_idle(fh, host, port, max_s):
    t0 = time.time()
    while True:
        try:
            st = await agent_json(host, port, "GAMESYNC STATUS")
        except Exception as e:  # noqa: BLE001
            log(fh, "GAMESYNC STATUS unreadable (%s) - retrying" % str(e)[:80])
            st = {"state": "unknown"}
        if st.get("state") not in BUSY and st.get("state") != "unknown":
            log(fh, "GAMESYNC %s (titles %s/%s, failed_files %s)" % (
                st.get("state"), st.get("titles_done"), st.get("titles_total"), st.get("failed_files")))
            return st
        if time.time() - t0 > max_s:
            raise RuntimeError("GAMESYNC still %s after %d s - not benchmarking under it"
                               % (st.get("state"), max_s))
        log(fh, "GAMESYNC %s: %s (%s/%s titles) - waiting" % (
            st.get("state"), st.get("current_title"), st.get("titles_done"), st.get("titles_total")))
        await asyncio.sleep(60)


def absolutize(args):
    out = []
    for a in args:
        p = os.path.join(HERE, a)
        out.append(p if not os.path.isabs(a) and os.path.exists(p) else a)
    return out


def newest_run(label, after):
    best = None
    for d in os.listdir(os.path.join(HERE, "results")):
        if not d.endswith("_" + label):
            continue
        p = os.path.join(HERE, "results", d)
        if os.path.getmtime(p) >= after - 2 and (best is None or d > os.path.basename(best)):
            best = p
    return best


def v2run_module():
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import v2run
    return v2run


def ue1run_module():
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import ue1run
    return ue1run


def file_md5(path):
    with open(path, "rb") as f:
        return hashlib.md5(f.read()).hexdigest()


def plan_files(plan):
    """[(where, flag, path as written)] for every file the plan stages: --dll/--dll3/--gl-dll FILE
    and --stage NAME=FILE, in common and in every cell"""
    out = []
    for where, args in [("common", plan.get("common", []))] + [
            (c.get("label"), c.get("args", [])) for c in plan.get("cells", [])]:
        for i, x in enumerate(args[:-1]):
            v = args[i + 1]
            if x in FILE_FLAGS and v not in ("keep", "stock", ""):
                out.append((where, x, v))
            elif x == "--stage" and "=" in v:
                out.append((where, x, v.split("=", 1)[1]))
    return out


def cell_args(plan, cell):
    return list(plan.get("common", [])) + list(cell.get("args", []))


def arg_values(args, flag):
    return [args[i + 1] for i, x in enumerate(args[:-1]) if x == flag]


def cell_env(args):
    return [tuple(v.split("=", 1)) for v in arg_values(args, "--env")]


def stages_mglx(plan, cell):
    """the cell stages mglx: --gl-driver mglx, or a staged file whose bytes carry its RT_VERSION"""
    args = cell_args(plan, cell)
    if "mglx" in arg_values(args, "--gl-driver"):
        return True
    v2run = v2run_module()
    for f in arg_values(args, "--gl-dll") + [v.split("=", 1)[1] for v in arg_values(args, "--stage") if "=" in v]:
        p = f if os.path.isabs(f) else os.path.join(HERE, f)
        try:
            with open(p, "rb") as fh:
                if v2run.mglx_version(fh.read()):
                    return True
        except OSError:
            pass
    return False


def plan_problems(plan, step_c=False, attended="", record=None, host="", port=0):
    """why this plan may not run as given; [] when it may. Decided before anything on the box changes."""
    bad = []
    for where, args in [("common", plan.get("common", []))] + [
            (c.get("label"), c.get("args", [])) for c in plan.get("cells", [])]:
        for x in args:
            if x in NEVER_IN_A_PLAN or x.startswith(("--step-c=", "--attended=")):
                bad.append("%s: a plan never carries %s - step C is the operator's choice, on the "
                           "v2batch.py command line" % (where, x))
    step = plan.get("step")
    if step not in (None, "B", "C"):
        bad.append('"step" is %r: "B" or "C"' % (step,))
    mg = [c for c in plan.get("cells", []) if stages_mglx(plan, c)]
    if mg and step is None:
        bad.append('the plan stages mglx (%s) and says no "step": "B" or "C"' % mg[0].get("label"))
    v2run = v2run_module()
    if step == "B":
        loose = [c.get("label") for c in mg if not v2run.step_b_by_env(cell_env(cell_args(plan, c)))]
        if loose:
            bad.append("a step B plan whose mglx cells do not hold themselves at step B (--env "
                       "MGLX_TRANSPORT=0 or 2, or FX_V2_CMD_TRANSPORT=0): %s" % ", ".join(map(str, loose)))
    if step == "C":
        if not step_c:
            bad.append("a step C plan: run it with v2batch.py --step-c, never by accident")
        elif (host, port) not in VM_AGENTS:
            if not (attended or "").strip():
                bad.append("a step C plan on %s:%s, which is not an 86Box VM: --attended OPERATOR "
                           "(the person at the box) is required" % (host, port))
            if plan.get("attended") is not True:
                bad.append('a step C plan on real hardware must say "attended": true')
            import gate
            rp = gate.stepc_record_problems(record, host) if record else \
                ["--stepc-record FILE is required for step C on real hardware"]
            bad += rp
    elif step_c:
        bad.append("--step-c given for a plan that is not a step C plan")
    pins = plan.get("md5")
    files = plan_files(plan)
    rn = runner_name(plan)
    if rn not in RUNNERS:
        bad.append('"runner" is %r: one of %s' % (rn, ", ".join(sorted(RUNNERS))))
    for c in plan.get("cells", []):
        if c.get("runner") not in (None, rn):
            bad.append("%s: its runner %r is not the plan's (%r) - one runner per plan: the batch reads "
                       "one game folder" % (c.get("label"), c.get("runner"), rn))
    if rn == "ue1run":
        if step is not None:
            bad.append('a ue1run plan has no "step" (that is an mglx plan\'s)')
        if pins is None and files:
            bad.append('a ue1run plan pins the md5 of every file it stages ("md5": {path: md5})')
        ue1 = ue1run_module()
        for c in plan.get("cells", []):
            args = cell_args(plan, c)
            own = sorted({x.split("=", 1)[0] for x in args if x.split("=", 1)[0] in BATCH_OWN})
            if own:
                bad.append("%s: a ue1run plan never carries %s - the batch passes its own"
                           % (c.get("label"), ", ".join(own)))
            for p in ue1.arg_problems(["--host", host or "plan-check", "--label", str(c.get("label"))]
                                      + absolutize(args)):
                bad.append("%s: %s" % (c.get("label"), p))
    if pins is None:
        if step is not None and files:
            bad.append('a plan with "step" pins the md5 of every file it stages ("md5": {path: md5})')
    else:
        for where, flag, f in files:
            want = pins.get(f)
            p = f if os.path.isabs(f) else os.path.join(HERE, f)
            if want is None:
                bad.append("%s: %s %s has no md5 pin in the plan" % (where, flag, f))
                continue
            try:
                got = file_md5(p)
            except OSError as e:
                bad.append("%s: %s cannot be read (%s)" % (where, f, e))
                continue
            if got != want:
                bad.append("%s: %s is %s, the plan pins %s" % (where, f, got, want))
    return sorted(set(bad), key=bad.index)


async def box_state(host, port, gd, dlls=BOX_DLLS):
    """the game folder as the box has it: the md5 of each of `dlls` (BOX_DLLS: Quake II's; None:
    absent) and every DLL there. One connection, closed gracefully; DIRLIST and DOWNLOAD only."""
    want = dlls
    c = RetroConnection(host, port)
    await c.connect(SECRET, timeout=20.0)
    try:
        st, d = await c.send_command("DIRLIST " + gd)
        if st == 0xFF:
            raise RuntimeError("DIRLIST %s -> %s" % (gd, d[:120]))
        names = sorted(e["name"] for e in json.loads(d) if not e.get("is_dir"))
        dlls = sorted(n for n in names if n.lower().endswith(".dll"))
        md5s = {}
        for n in want:
            hit = [x for x in dlls if x.lower() == n]
            if not hit:
                md5s[n] = None
                continue
            st, b = await c.send_command("DOWNLOAD %s\\%s" % (gd, hit[0]))
            ok = st == 1 or (st == 0 and b and not b.startswith(b"ERR"))
            md5s[n] = hashlib.md5(b).hexdigest() if ok else "UNREADABLE"
        return {"when": time.strftime("%Y-%m-%d %H:%M:%S"), "game_dir": gd, "md5": md5s, "dlls": dlls}
    finally:
        await c.close()


def box_compare(state, expect, initial=None, dlls=BOX_DLLS):
    """(match, why) for the game folder read back: every md5 the plan's "box_final" names (or, for
    a DLL of `dlls` it does not name, the one found before the first cell), nothing in its
    "absent" list, and no DLL that was not there before"""
    why = []
    if not state:
        return False, ["the game folder could not be read"]
    expect = expect or {}
    for n in dlls:
        if n in expect:
            if state["md5"].get(n) != expect[n]:
                why.append("%s is %s, the plan expects %s" % (n, state["md5"].get(n), expect[n]))
        elif initial is not None and state["md5"].get(n) != initial["md5"].get(n):
            why.append("%s is %s, it was %s before the first cell" % (n, state["md5"].get(n), initial["md5"].get(n)))
    have = {x.lower() for x in state.get("dlls", [])}
    for n in expect.get("absent", []):
        if n.lower() in have:
            why.append("%s is in the game folder" % n)
    if initial is not None:
        new = sorted(x for x in state.get("dlls", []) if x.lower() not in {y.lower() for y in initial.get("dlls", [])})
        if new:
            why.append("left in the game folder: %s" % ", ".join(new))
    return not why, why


def needs_reboot(res):
    """does a cell's results.json say the box needs a reboot before the next Glide timing? A kill,
    a fault, a failed glreset9x, the game still up - and (ue1run's "log") a game that recorded a
    crash or ended by itself without the timedemo's appRequestExit(0): a crash with no dialog up,
    or a fault dialog someone dismissed, ends the game as quietly as the timedemo does"""
    re_ = res.get("restore_error") or ""
    lg = res.get("log") if isinstance(res.get("log"), dict) else {}
    return bool(res.get("killed") or "killed" in (res.get("note") or "")
                or res.get("quit") in ("killed", "fault closed", "left")
                or "glreset9x" in re_ or "still running" in re_
                or lg.get("crash") or (res.get("quit") == "exited" and lg.get("exit_requested") is False))


# what a cell's restore_error says when its runner did not put the game folder back - the
# put-back never ran (the game still up, PROCLIST failed, the box did not answer; ue1run adds what
# is left, "left on the box: ...") or a file of it did not land (both runners' words): the batch
# then keeps its hold on the box. A restore_error about anything else (a window, glreset9x, the
# chat client) is not one of these: the reboot it may need is needs_reboot's
NOT_PUT_BACK = ("left on the box:", "the game folder was left as it is", "nothing was put back",
                "did not answer after the run", "was NOT put back", "is still in the game folder",
                "restore not verified: System\\", "restore not verified: Running.ini")


def box_left_unrestored(res):
    """the restore_error's own words for 'this cell's files are still in the game folder', or None"""
    re_ = (res or {}).get("restore_error") or ""
    return next((x for x in NOT_PUT_BACK if x in re_), None) and re_


def previous_batch(host, before):
    """(dir, summary) of the newest earlier batch on this host in results/, or (None, None)"""
    root = os.path.join(HERE, "results")
    for d in sorted((x for x in os.listdir(root) if x.startswith("batch_") and x < before), reverse=True):
        try:
            with open(os.path.join(root, d, "summary.json")) as f:
                summ = json.load(f)
        except (OSError, ValueError):
            continue
        if summ.get("host") == host:
            return d, summ
    return None, None


def previous_needs_reboot(summ):
    if not summ:
        return False
    if "needs_reboot" in summ:
        return bool(summ["needs_reboot"])
    return "needed a kill" in (summ.get("stopped") or "")      # a batch from before the field


IP_RE_CACHE = {}


def journal_contacts(host, since, until):
    """the host services' journal lines naming the box between two epoch times:
    {"lines": [{"t": epoch, "unit", "msg"}], "counts": {unit: n}} or {"unavailable": why}"""
    pat = IP_RE_CACHE.setdefault(host, re.compile(r"(?<![\d.])%s(?![\d])" % re.escape(host)))
    cmd = ["journalctl", "--user", "--no-pager", "-o", "json", "--since", "@%d" % int(since),
           "--until", "@%d" % int(until + 1)]
    for u in JOURNAL_UNITS:
        cmd += ["-u", u]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except Exception as e:  # noqa: BLE001 - the record says it could not be read
        return {"unavailable": "%s: %s" % (type(e).__name__, e)}
    if getattr(r, "returncode", 1) != 0:
        return {"unavailable": "journalctl exit %s: %s" % (r.returncode, (r.stderr or "")[:200])}
    lines, counts = [], {}
    for ln in (r.stdout or "").splitlines():
        try:
            j = json.loads(ln)
        except ValueError:
            continue
        msg = j.get("MESSAGE")
        if not isinstance(msg, str) or not pat.search(msg):
            continue
        unit = (j.get("_SYSTEMD_USER_UNIT") or j.get("USER_UNIT") or "?").replace(".service", "")
        counts[unit] = counts.get(unit, 0) + 1
        lines.append({"t": int(j.get("__REALTIME_TIMESTAMP", "0")) / 1e6, "unit": unit, "msg": msg[:200]})
    return {"lines": lines, "counts": counts}


async def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--host", required=True)
    ap.add_argument("--port", type=int, default=9898)
    ap.add_argument("--plan", required=True)
    ap.add_argument("--reboot", action="store_true", help="one safe-reboot.py boot before the first cell")
    ap.add_argument("--settle", type=int, default=150, help="seconds after the agent is back")
    ap.add_argument("--sync-wait", type=int, default=5400, help="the most to wait for GAMESYNC (s)")
    ap.add_argument("--cell-hold", type=int, default=20, help="minutes the hold is refreshed to, per cell")
    ap.add_argument("--job-hold", default=None, metavar="HOLDER",
                    help="a live deployhold by HOLDER is the job's own: run under it, never refresh or "
                         "release it (default: the CLI's holder, %r)" % cli_holder())
    ap.add_argument("--step-c", action="store_true",
                    help='run a "step": "C" plan (mglx writes packets); never needed for any other')
    ap.add_argument("--attended", default="", metavar="OPERATOR",
                    help="the person at the box: required with --step-c on any host but the 86Box VMs")
    ap.add_argument("--stepc-record", default="", metavar="FILE",
                    help="the step C record a step C plan on real hardware needs (gate.stepc_record_problems)")
    a = ap.parse_args()

    plan = json.load(open(a.plan))
    while True:     # one folder per batch: a second batch in the same second waits for the next one
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        bdir = os.path.join(HERE, "results", "batch_%s_%s" % (stamp, plan.get("name", "batch")))
        if not os.path.exists(bdir):
            break
        time.sleep(1)
    os.makedirs(bdir)
    json.dump(plan, open(os.path.join(bdir, "plan.json"), "w"), indent=1)
    fh = open(os.path.join(bdir, "batch.log"), "w")
    why = "v2batch.py pid %d (%s)" % (os.getpid(), plan.get("name", "batch"))
    holds = Holds(a.host, why, a.job_hold or cli_holder(), "batch %s -> %s" % (plan.get("name"), bdir), HOLD_DIR)
    hold_end = None
    cells_out = []
    cfgs = {}
    stopped = None
    reboot_needed = False       # this batch left the box needing one
    rebooted = False
    prev_needs = False
    box = {"initial": None, "final": None}
    last_res = {}               # the last cell's results.json: did it put the game folder back?
    attended = None
    t_start = time.time()
    gd = game_dir_of(plan)
    rn, R = runner_name(plan), runner_of(plan)
    folder = gd + R["box_dir"]          # the folder the cells' Glide loads from: box_initial / box_final
    quake = rn == "v2run"

    def cfg_text(rec):
        if rec is None:
            return "none on the box"
        return ("%(size)d bytes, gl_driver %(gl_driver)s" if quake else "%(size)d bytes, md5 %(md5)s") % rec
    try:
        log(fh, "batch %s on %s:%d - %d cell(s)" % (plan.get("name"), a.host, a.port, len(plan["cells"])))
        # read before anything can refuse: a refused batch carries the last one's need for a reboot
        # forward (its summary says needs_reboot), or the next batch would read this one and lose it
        prev_dir, prev = previous_batch(a.host, os.path.basename(bdir))
        prev_needs = previous_needs_reboot(prev)
        # the plan first: nothing on the box changes before it may run
        probs = plan_problems(plan, a.step_c, a.attended, a.stepc_record, a.host, a.port)
        if probs:
            raise RuntimeError("REFUSED, the plan may not run: " + "; ".join(probs))
        if plan.get("step") == "C" and (a.host, a.port) not in VM_AGENTS:
            with open(a.stepc_record if os.path.isabs(a.stepc_record) else os.path.join(HERE, a.stepc_record)) as f:
                attended = {"operator": a.attended.strip(), "stepc_record": a.stepc_record, "record": json.load(f)}
            log(fh, "STEP C on real hardware, attended by %s" % attended["operator"])
        if prev_needs and not a.reboot:
            raise RuntimeError("REFUSED: the last batch on %s (%s) stopped needing a reboot (%s) - run "
                               "this one with --reboot" % (a.host, prev_dir, (prev or {}).get("stopped")))
        log(fh, holds.start(a.cell_hold + 30))
        await wait_sync_idle(fh, a.host, a.port, a.sync_wait)
        if a.reboot:
            holds.refresh(a.cell_hold + 30)
            log(fh, "safe-reboot ...")
            r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "fleet", "safe-reboot.py"),
                                a.host], capture_output=True, text=True)
            fh.write(r.stdout + r.stderr)
            if r.returncode != 0:
                raise RuntimeError("safe-reboot.py exit %d" % r.returncode)
            t0 = time.time()
            while not await ping(a.host, a.port):
                if time.time() - t0 > 600:
                    raise RuntimeError("the agent did not answer on :%d within 10 min" % a.port)
                await asyncio.sleep(15)
            rebooted = True
            log(fh, "agent back; settling %d s" % a.settle)
            await asyncio.sleep(a.settle)
            await wait_sync_idle(fh, a.host, a.port, a.sync_wait)
        cfg_path = gd + "\\" + R["config"]
        cfgs["path"] = cfg_path
        try:
            before = await agent_download(a.host, a.port, cfg_path)
        except Exception as e:  # noqa: BLE001 - no cell runs without the box's own config.cfg on record
            raise RuntimeError("%s could not be read before the first cell (%s: %s)"
                               % (cfg_path, type(e).__name__, e))
        cfgs["before"] = config_record(bdir, R["config_files"][0], before, quake)
        log(fh, "%s before the first cell: %s" % (R["config_name"], cfg_text(cfgs["before"])))
        try:
            box["initial"] = await box_state(a.host, a.port, folder, R["dlls"])
        except Exception as e:  # noqa: BLE001 - no cell runs without the game folder on record
            raise RuntimeError("the game folder %s could not be read before the first cell (%s: %s)"
                               % (folder, type(e).__name__, e))
        log(fh, "game folder before the first cell: %s" % ", ".join(
            "%s %s" % (n, (m or "absent")[:8]) for n, m in box["initial"]["md5"].items()))
        if plan.get("box_final"):
            ok, bwhy = box_compare(box["initial"], plan["box_final"], dlls=R["dlls"])
            if not ok:
                raise RuntimeError("REFUSED: the box is not as the plan expects before the first cell: "
                                   + "; ".join(bwhy))
        for i, cell in enumerate(plan["cells"], 1):
            holds.refresh(a.cell_hold)
            args = [sys.executable, os.path.join(HERE, R["script"]), "--host", a.host, "--port", str(a.port),
                    "--label", cell["label"]] + absolutize(plan.get("common", [])) + absolutize(cell.get("args", []))
            if R["held_by"]:            # the live hold is the run's: ue1run refuses a box anyone else holds
                args += ["--held-by", (holds.rec or {}).get("by") or holds.own]
            if plan.get("step") == "C" and a.step_c:
                args += ["--step-c"] + (["--attended", a.attended.strip()] if a.attended.strip() else [])
            t0 = time.time()
            r = subprocess.run(args, capture_output=True, text=True)
            run = newest_run(cell["label"], t0)
            res = {}
            if run and os.path.exists(os.path.join(run, "results.json")):
                res = json.load(open(os.path.join(run, "results.json")))
            row = {"cell": i, "label": cell["label"], "timing": cell.get("timing", True),
                   "run": os.path.relpath(run, HERE) if run else None, "rc": r.returncode,
                   "fps": res.get("fps"), "glide": res.get("glide"), "gl_driver": res.get("gl_driver"),
                   "renderer": res.get("renderer"), "mode_ran": res.get("mode_ran"),
                   "note": res.get("note"), "error": res.get("error") or res.get("restore_error"),
                   "wedged": res.get("wedged"), "prof": bool(res.get("prof")), "shots_got": res.get("shots_got"),
                   "unverified": res.get("unverified") or [],
                   "gl_dll_md5": (res.get("gl_dll") or {}).get("md5"),
                   "mglx": (res.get("mglx") or {}).get("expected"), "pins": res.get("pins"),
                   "dialogs_after": res.get("dialogs_after"), "quit": res.get("quit"),
                   "glreset": res.get("glreset"), "step_c_guard": (res.get("step_c_guard") or {}).get("verdict"),
                   "runner": rn, "start": t0, "end": time.time()}
            row.update({k: res.get(k) for k in R["row_extra"]})
            if R["row_hw"]:             # the machine the cell measured, as HWPROFILE said (period_check)
                hw = res.get("hwprofile") if isinstance(res.get("hwprofile"), dict) else {}
                row["cpu_mhz"] = (hw.get("cpu") or {}).get("mhz") if isinstance(hw.get("cpu"), dict) else None
                row["ram_mb"] = hw.get("ram_mb")
            cells_out.append(row)
            last_res = res
            log(fh, "[%d/%d] %-10s fps %-6s %s%s" % (i, len(plan["cells"]), cell["label"], row["fps"],
                    ", ".join("%s=%s" % (k, v.split(" md5 ")[-1][:8] if " md5 " in v else v)
                              for k, v in (row["glide"] or {}).items()),
                    "" if not (row["note"] or row["error"]) else "  !! %s" % (row["note"] or row["error"])))
            for line in row["unverified"]:
                log(fh, "        %s" % line)
            if needs_reboot(res):
                reboot_needed = True
            if r.returncode != 0:
                fh.write(r.stdout[-3000:] + r.stderr[-3000:])
                detail = res.get("refused") or res.get("error") or res.get("restore_error")
                if detail and res.get("restore_error") and detail != res["restore_error"]:
                    detail += "; the put-back: " + res["restore_error"]     # an error AND a box not put back
                stopped = "cell %d (%s): %s exit %d%s%s" % (
                    i, cell["label"], rn, r.returncode, "" if res else " and no results.json",
                    " - %s" % detail if detail else "")
                break
            if res.get("note") and "killed" in res["note"]:
                stopped = ("cell %d (%s) needed a kill: DirectSound may be degraded for every later "
                           "cell in this boot" % (i, cell["label"]))
                break
            if res.get("quit") == "fault closed":
                stopped = ("cell %d (%s): %s faulted (its fault dialog was closed): every later "
                           "cell in this boot would measure the damage" % (i, cell["label"], R["image"]))
                break
            if res.get("restore_error"):
                stopped = "cell %d (%s): %s" % (i, cell["label"], res["restore_error"])
                break
    except Exception as e:  # noqa: BLE001
        stopped = "%s: %s" % (type(e).__name__, e)
    finally:
        if box["initial"] is not None:
            try:
                box["final"] = await box_state(a.host, a.port, folder, R["dlls"])
            except Exception as e:  # noqa: BLE001 - a box that cannot be read back does not match
                box["final"] = None
                box["final_error"] = "%s: %s" % (type(e).__name__, e)
        if "path" in cfgs:
            try:
                cfgs["after"] = config_record(bdir, R["config_files"][1],
                                              await agent_download(a.host, a.port, cfgs["path"]), quake)
                log(fh, "%s after the last cell: %s" % (R["config_name"], cfg_text(cfgs["after"])))
            except Exception as e:  # noqa: BLE001 - the summary says it could not be read
                cfgs["after"] = {"error": "%s: %s" % (type(e).__name__, e)}
                log(fh, "%s after the last cell could not be read: %s" % (R["config_name"], cfgs["after"]["error"]))
        try:
            kept = box_left_unrestored(last_res)
            if kept and holds.mode in ("own", "job"):
                # the cell's files are still in the game folder: a GAMESYNC now would copy the
                # library's over them (or sync around them) before anyone puts the box back
                if holds.mode == "own" and holds.held:
                    try:
                        holds.refresh(max(a.cell_hold, 60))
                    except RuntimeError as e:     # ours lapsed and another job holds the box now
                        log(fh, "!!! the batch's own hold could not be kept: %s" % e)
                cur, none = deployhold.read(a.host, HOLD_DIR)
                hold_end = {"mode": holds.mode, "by": (holds.rec or {}).get("by"),
                            "until": (holds.rec or {}).get("until_text"), "released": False,
                            "kept": "the last cell did not put the game folder back: " + kept[:300],
                            "after": ("held by %s until %s (%s)" % (cur["by"], cur.get("until_text"), cur.get("why"))
                                      if cur else none)}
                log(fh, "!!! hold kept (%s): the last cell left its files in the game folder - release it with "
                        "`deployhold.py release %s` once the box is put back; now %s"
                    % (holds.mode, a.host, hold_end["after"]))
            else:
                hold_end = holds.end()
                log(fh, "hold: %s%s; now %s" % (hold_end["mode"], " (released)" if hold_end["released"] else "",
                                                hold_end["after"]))
        except Exception as e:  # noqa: BLE001 - said, never raised out of the finally
            hold_end = {"mode": holds.mode, "error": "%s: %s" % (type(e).__name__, e)}
            log(fh, "!!! the hold could not be settled: %s" % hold_end["error"])
        box_final = None
        if box["initial"] is not None:
            ok, bwhy = box_compare(box["final"], plan.get("box_final"), box["initial"], dlls=R["dlls"])
            if box.get("final_error"):
                bwhy = ["the game folder could not be read back (%s)" % box["final_error"]]
            box_final = dict(box["final"] or {}, match=ok, why=bwhy, expected=plan.get("box_final"))
            if ok:
                log(fh, "game folder after the last cell: as it should be (%s)" % ", ".join(
                    "%s %s" % (n, (m or "absent")[:8]) for n, m in box["final"]["md5"].items()))
            else:
                log(fh, "!" * 72)
                log(fh, "!!! THE GAME FOLDER IS NOT AS IT SHOULD BE AFTER THE LAST CELL: %s" % "; ".join(bwhy))
                log(fh, "!" * 72)
        contacts = journal_contacts(a.host, t_start, time.time())
        for c in cells_out:
            c["host_contacts"] = [x for x in contacts.get("lines", []) if c["start"] <= x["t"] <= c["end"]]
        if contacts.get("counts"):
            log(fh, "host services naming %s in the journal: %s" % (a.host, ", ".join(
                "%s %d" % kv for kv in sorted(contacts["counts"].items()))))
        if stopped:
            log(fh, "STOPPED: %s" % stopped)
        needs = reboot_needed or (prev_needs and not rebooted)
        summ = {"name": plan.get("name"), "runner": rn, "host": a.host, "port": a.port, "when": stamp,
                "stopped": stopped,
                "reboot": bool(a.reboot), "needs_reboot": needs, "step": plan.get("step"),
                "attended": attended, "hold": hold_end, "config_cfg": cfgs, "box_initial": box["initial"],
                "box_final": box_final, "host_contacts": dict(contacts, source=(
                    "journalctl --user -u %s, lines naming %s; retro-gameindex is held off by deployhold, "
                    "retro-chat-daemon is not (its PROMPT_WAIT long-poll every 30 s and its keepalive "
                    "PING are not journaled)" % (" -u ".join(JOURNAL_UNITS), a.host))),
                "cells": cells_out}
        json.dump(summ, open(os.path.join(bdir, "summary.json"), "w"), indent=1)
        with open(os.path.join(bdir, "summary.md"), "w") as f:
            f.write("| # | cell | driver | Glide | fps | notes |\n|---|---|---|---|---|---|\n")
            for c in cells_out:
                g = ", ".join("%s %s" % (k, v.split(" md5 ")[-1][:8] if " md5 " in v else v)
                              for k, v in (c["glide"] or {}).items())
                notes = "; ".join(x for x in ((None if c["timing"] else "not a timing"),
                                              c["note"], c["error"], *c.get("unverified", [])) if x)
                f.write("| %d | %s | %s | %s | %s | %s |\n" % (c["cell"], c["label"], c["gl_driver"] or c["renderer"],
                                                               g, c["fps"], notes))
            for k in ("before", "after"):
                v = cfgs.get(k)
                if k in cfgs:
                    f.write("\n%s %s: %s\n" % (R["config_name"], k, "none" if v is None else v.get("error") or (
                        "gl_driver %s, md5 %s" % (v.get("gl_driver"), v.get("md5")) if quake else "md5 %s" % v.get("md5"))))
            if box_final is not None:
                f.write("\ngame folder after the last cell: %s\n" % (
                    "as it should be" if box_final["match"] else "**NOT AS IT SHOULD BE: %s**" % "; ".join(box_final["why"])))
            if stopped:
                f.write("\n**Stopped:** %s%s\n" % (stopped, " - **the next batch needs --reboot**" if needs else ""))
        log(fh, "summary: %s" % os.path.relpath(os.path.join(bdir, "summary.md"), ROOT))
        fh.close()
    return 1 if stopped else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
