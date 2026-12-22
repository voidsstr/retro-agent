#!/usr/bin/env python3
r"""fifostep.py - the chores around the FIFOSTAT step on .124 (clean-room lane, 2026-12-22).

The step (run_fifostat.sh) stages OUR h5 Glide's measurement build retro3dfx-094l-fifostat
(glide3x_h5_094l_fifostat_c_448c4535.dll) beside five games and turns its trace on in one cell per
game with FX_GLIDE_FIFOSTAT=C:\RETRO_AGENT\cr\fifostat_<cell>.bin. v56k_aa_round runs the cells;
this tool does everything around them:

    fifostep.py files CELLS.json...
        offline: the box files the cells name - a trace per traced cell, a g2on3 log per UE1 cell -
        and each traced cell's window. Exit 2 when a cell names a file this step does not own
        (anything but C:\RETRO_AGENT\cr\fifostat_<cell>.bin / g2on3_fs_<cell>.log), a window that
        is not <first>,<count>, or a UE1 +ours cell without FX_G2ON3_GLIDE3 on its staged file.
    fifostep.py bat CELLS.json NAME [--cfg N]
        offline: the launch batch v56k_bench writes for that cell (its `set` lines are the cell's
        environment) - the dry run checks that every trace variable reaches it.
    fifostep.py clear CELLS.json... --save DIR
        box: delete every file the cells name, and a fifostat.err in any of the titles' folders
        (copied into DIR first: only this build writes that name), then list each folder. Exit 1
        when one is still there, or a folder cannot be listed.
    fifostep.py fetch CELLS.json... DIR
        box: DOWNLOAD every file the cells name, and any fifostat.err, into DIR. A box file is
        deleted only when its copy holds the byte count the folder listing gave, and the folder is
        then listed again; a file that did not come back whole is LEFT on the box and named. Exit 1
        when a traced cell has no trace, a UE1 cell no g2on3 log, a file is left, or a
        fifostat.err was found (the trace refused something: it is printed).
    fifostep.py check CELLS.json... DIR
        offline: each traced cell's trace is this build's (the header's build string, exactly
        fifosim.BUILD_C: the v2 C build), from the title's exe, with the cell's window, written
        after the window ended, at the cell's resolution, on 4 chips with no AA (cfg 5), from the C
        triangle-setup build. Exit 1 if not. A trace written at the window's end says that its one
        write is in the traced cell's benchmark time (inside that frame's grBufferSwap).
    fifostep.py loads ROUND CELLS.json... --md5 M [--g2on3 DIR]
        offline: every cell's bench log (ROUND/<cell>.log) says the game loaded the glide3x.dll
        staged beside it with an md5 starting M, and every UE1 cell's g2on3 log says g2on3 loaded
        that file (GlideDrv reaches Glide 3 through system32's g2on3, which loads it by path).
    fifostep.py sim CELLS.json... DIR [--fit] [--slice 512,1024,...]
        offline: fifosim.py on every trace (DIR/<cell>.sim.txt, .sim.json, .frames.csv) and a
        table. Exit: the worst fifosim exit (0 ok, 1 self-check FAIL, 2 unreadable).
    fifostep.py close CELLS.json... [--wait S] [--close-wait C]
        box: a game of the cells still running (a round that was stopped mid-cell leaves its game
        up: v56k_bench's cancel never reaches its own close) is waited for up to S seconds (default
        60), then asked to close with WM_CLOSE - `taskkill /im` WITHOUT /f, the first half of
        v56k_bench's graceful_kill - and waited for up to C seconds more (default 120). NEVER forced
        (a Glide process killed with TerminateProcess never unmaps the board, and one stopped
        before its window ended never writes its trace at close). Run first in the step's cleanup,
        so a trace a game writes as it closes is complete before it is fetched (a trace whose window
        copy is whole is never rewritten: the close changes nothing in it). Exit 1 when a game still
        runs, 2 when PROCLIST cannot be read.
    fifostep.py unstage MD5 CELLS.json... [--wait S]
        box: a glide3x.dll left beside a game (a bench process that died before its own unstage)
        is deleted when its md5 starts with MD5 - this step's candidate - and the folder listed to
        prove it gone. Any other glide3x.dll is LEFT and named. A game of the cells still running
        holds its Glide: it is waited for up to S seconds (default 600) and NEVER stopped. Exit 1
        when a glide3x.dll is left, or a game is still running.
    fifostep.py selftest
        offline: every subcommand above against a simulated box and synthetic traces.

Every box call goes through v56k_bench's Box (one connection per command, closed after it).
Nothing here starts a game, switches a mode or touches a driver.
"""
import argparse
import asyncio
import contextlib
import hashlib
import inspect
import io
import json
import re
import struct
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True               # no __pycache__ beside the evidence
import fifosim  # noqa: E402

HOST = "192.168.1.124"
CR = r"C:\RETRO_AGENT\cr"
ERR_NAME = "fifostat.err"                    # fifostat.c FSG_ERR_FILE: the game's current folder
TRACE_RE = re.compile(r"C:\\RETRO_AGENT\\cr\\fifostat_(?P<cell>[A-Za-z0-9_]+)\.bin", re.I)
G2LOG_RE = re.compile(r"C:\\RETRO_AGENT\\cr\\g2on3_fs_(?P<cell>[A-Za-z0-9_]+)\.log", re.I)
UE1 = ("ut99", "unrealgold", "deusex")       # GlideDrv -> system32's glide2x.dll (g2on3) -> Glide 3
CFG5_CHIPS = 4                               # cfg 5: four chips, no AA
# every folder a lane stages a game-local glide3x.dll into (perf_1221/glide094i/local_glides.py)
STAGE_DIRS = [r"C:\Games\Quake3-TeamArena", r"C:\Games\Quake2Complete", r"C:\Games\Doom3",
              r"C:\Games\ReturnToCastleWolfenstein", r"C:\Games\SeriousSamSecondEncounter\Bin",
              r"C:\Games\CounterStrike16", r"C:\Games\UnrealTournament436\System",
              r"C:\Games\UnrealGold\System", r"C:\Games\DeusEx\System"]
LOAD_RE = re.compile(r"loads icd \S+ md5 [0-9a-f]+, glide3x (?P<path>[A-Za-z]:\\\S+) md5 (?P<md5>[0-9a-f]+)")
FPS_RE = re.compile(r"-> ([0-9.]+) fps")


def md5(data):
    return hashlib.md5(data).hexdigest()


def lower(p):
    return str(p).replace("/", "\\").lower()


# --------------------------------------------------------------------------- #
# the cells
# --------------------------------------------------------------------------- #

class CellError(Exception):
    pass


class Cell:
    """One cell of a cells file, with what this step reads from it. title: the v56k_bench title
    object (offline: nothing is contacted); trace / g2log: the box paths it names, or None."""

    def __init__(self, raw, src):
        import v56k_aa_round as ar
        import v56k_bench as vb
        self.name, self.tid, self.res, self.depth, self.extra = raw
        self.src = src
        self.env = ar.cell_env(self.extra)
        base, _, api = self.tid.partition(":")
        self.base = base
        self.title = vb.TITLES[base](api) if api else vb.TITLES[base]()
        self.w, self.h = (int(x) for x in self.res.split("x"))
        self.root = self.title.root
        self.stage_dir = getattr(self.title, "local_glide_dir", None) or self.root
        self.staged = self.stage_dir + r"\glide3x.dll"
        self.exe = self.title.proc
        self.trace = self.env.get("FX_GLIDE_FIFOSTAT") or None
        self.g2log = self.env.get("FX_G2ON3_LOG") or None
        self.frames = None
        if self.trace is not None:
            m = TRACE_RE.fullmatch(self.trace)
            if not m or m.group("cell") != self.name:
                raise CellError(f"{self.name}: FX_GLIDE_FIFOSTAT={self.trace} - this step writes only "
                                rf"{CR}\fifostat_{self.name}.bin")
            fr = self.env.get("FX_GLIDE_FIFOSTAT_FRAMES")
            m = re.fullmatch(r"(\d+),(\d+)", fr or "")
            if not m or int(m.group(2)) < 1:
                raise CellError(f"{self.name}: FX_GLIDE_FIFOSTAT_FRAMES={fr!r} is not <first>,<count>")
            self.frames = (int(m.group(1)), int(m.group(2)))
        elif any(k.startswith("FX_GLIDE_FIFOSTAT") for k in self.env):
            raise CellError(f"{self.name}: FX_GLIDE_FIFOSTAT_* without FX_GLIDE_FIFOSTAT")
        if self.g2log is not None:
            m = G2LOG_RE.fullmatch(self.g2log)
            if not m or m.group("cell") != self.name:
                raise CellError(f"{self.name}: FX_G2ON3_LOG={self.g2log} - this step writes only "
                                rf"{CR}\g2on3_fs_{self.name}.log")
        self.ue1 = base in UE1
        if self.ue1 and getattr(self.title, "local_glide", False):
            if lower(self.env.get("FX_G2ON3_GLIDE3", "")) != lower(self.staged) or self.g2log is None:
                raise CellError(f"{self.name}: a UE1 +ours cell needs FX_G2ON3_GLIDE3={self.staged} (g2on3 "
                                f"never loads a game-local Glide by itself) and FX_G2ON3_LOG")

    @property
    def trace_name(self):
        return self.trace.split("\\")[-1] if self.trace else None

    @property
    def g2_name(self):
        return self.g2log.split("\\")[-1] if self.g2log else None

    def err_dirs(self):
        """the folders a fifostat.err can land in: the game's current folder is one of these"""
        out = [self.root, self.stage_dir, self.title.bat.rsplit("\\", 1)[0]]
        return list(dict.fromkeys(out))


def load(files):
    import v56k_aa_round as ar
    cells, seen = [], set()
    for f in files:
        for raw in ar.load_cells(f):
            c = Cell(raw, f)
            if c.name in seen:
                raise CellError(f"{c.name}: two cells of that name")
            seen.add(c.name)
            cells.append(c)
    return cells


def err_dirs(cells):
    seen = {}
    for c in cells:
        for d in c.err_dirs():
            seen.setdefault(lower(d), d)
    return list(seen.values())


def dir_tag(d):
    return re.sub(r"[^A-Za-z0-9]+", "_", d.split(":", 1)[-1]).strip("_")


def do_files(cells):
    for c in cells:
        parts = []
        if c.trace:
            parts.append(f"trace {c.trace} window {c.frames[0]}+{c.frames[1]}")
        if c.g2log:
            parts.append(f"g2on3 log {c.g2log} (g2on3 loads {c.env.get('FX_G2ON3_GLIDE3')})")
        print(f"  {c.name:10s} {c.tid:32s} {c.res}x{c.depth}  staged {c.staged}"
              + ("  " + "; ".join(parts) if parts else "  (untraced)"))
    print(f"{len(cells)} cell(s), {sum(1 for c in cells if c.trace)} traced; a fifostat.err is looked for in: "
          + ", ".join(err_dirs(cells)))
    return 0


def do_bat(cells_file, name, cfg):
    import v56k_aa_round as ar
    import v56k_bench as vb
    cell = next((c for c in load([cells_file]) if c.name == name), None)
    if cell is None:
        print(f"!!! no cell {name} in {cells_file}")
        return 2
    raw = (cell.name, cell.tid, cell.res, cell.depth, cell.extra)
    argv = ar.bench_argv(raw, cfg, HOST, "OUTDIR")              # the round's own v56k_bench line
    extra = dict(a.split("=", 1) for a in (argv[i + 1] for i, x in enumerate(argv) if x == "--env"))
    env = vb.bench_env(cfg, extra)                             # what the bench hands launch_bat
    n = len(inspect.signature(cell.title.launch_bat).parameters)
    bat = cell.title.launch_bat(env) if n == 1 else cell.title.launch_bat(cell.w, cell.h, cell.depth, env)
    print(f"# {name}: v56k_bench {' '.join(argv[2:])}")
    print(f"# {cell.title.bat} as v56k_bench would write it:")
    print(bat.replace("\r\n", "\n"), end="" if bat.endswith("\n") else "\n")
    return 0


# --------------------------------------------------------------------------- #
# the box
# --------------------------------------------------------------------------- #

def real_box():
    from v56k_bench import Box
    return Box(HOST)


async def listing(b, folder):
    """{lower-case name: DIRLIST entry} for folder, or None when the agent will not list it"""
    st, out = await b.cmd(f"DIRLIST {folder}")
    if st != 0:
        return None
    try:
        return {str(e.get("name") or "").lower(): e for e in json.loads(out or "[]")}
    except (ValueError, AttributeError):
        return None


async def delete_proven(b, folder, name):
    """DELETE folder\\name, then list the folder: True only when it is gone"""
    st, out = await b.cmd(rf"DELETE {folder}\{name}")
    if st != 0:
        print(rf"    DELETE {folder}\{name}: {out.strip()[:160]}")
    names = await listing(b, folder)
    return names is not None and name.lower() not in names


async def do_clear(b, cells, save):
    save = Path(save)
    bad = 0
    mine = [n for c in cells for n in (c.trace_name, c.g2_name) if n]
    cr = await listing(b, CR)
    if cr is None:
        print(f"!!! {CR} cannot be listed - the traces would have nowhere to go")
        return 1
    for n in mine:
        if n.lower() in cr:
            ok = await delete_proven(b, CR, n)
            print(rf"  {CR}\{n}: an old copy - {'deleted, listed gone' if ok else '!!! STILL THERE after DELETE'}")
            bad += not ok
    for d in err_dirs(cells):
        names = await listing(b, d)
        if names is None:
            print(f"!!! {d} cannot be listed - is the title installed?")
            bad += 1
            continue
        if ERR_NAME not in names:
            continue
        data = await b.download(rf"{d}\{ERR_NAME}")
        if data is None:
            print(rf"!!! {d}\{ERR_NAME} is listed and cannot be read - LEFT")
            bad += 1
            continue
        save.mkdir(parents=True, exist_ok=True)
        keep = save / f"prev_{dir_tag(d)}_{ERR_NAME}"
        keep.write_bytes(data)
        ok = await delete_proven(b, d, ERR_NAME)
        print(rf"  {d}\{ERR_NAME}: an earlier run's ({len(data)} B, kept as {keep.name}) - "
              + ("deleted, listed gone" if ok else "!!! STILL THERE after DELETE"))
        bad += not ok
    print(f"CLEAR: {len(mine)} file name(s) this step writes are absent from {CR}"
          if not bad else f"CLEAR: !!! {bad} problem(s) above")
    return 1 if bad else 0


async def do_fetch(b, cells, outdir):
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    missing, left, errs, bad = [], [], [], 0
    cr = await listing(b, CR)
    if cr is None:
        print(f"!!! {CR} cannot be listed - nothing fetched")
        return 1
    want = [(c, c.trace_name, "trace") for c in cells if c.trace] + \
           [(c, c.g2_name, "g2on3 log") for c in cells if c.g2log]
    for c, n, what in want:
        e = cr.get(n.lower())
        if e is None:
            missing.append(n)
            print(rf"  !!! {c.name}: NO {what} on the box ({CR}\{n})")
            continue
        data = await b.download(rf"{CR}\{n}")
        if data is None:
            left.append(n)
            print(rf"  !!! {c.name}: {CR}\{n} is listed and cannot be read - LEFT on the box")
            continue
        (outdir / n).write_bytes(data)
        try:
            size = int(e.get("size"))
        except (TypeError, ValueError):
            size = -1
        if len(data) != size:
            left.append(n)
            print(f"  !!! {c.name}: the copy holds {len(data)} B, the listing {size} B - LEFT on the box")
            continue
        ok = await delete_proven(b, CR, n)
        print(f"  {c.name}: {what} {len(data)} B -> {n}; " + ("deleted from the box, listed gone" if ok
                                                             else "!!! STILL THERE after DELETE"))
        if not ok:
            left.append(n)
    for d in err_dirs(cells):
        names = await listing(b, d)
        if names is None:
            print(f"  !!! {d} cannot be listed - a fifostat.err there would be missed")
            bad += 1
            continue
        if ERR_NAME not in names:
            continue
        data = await b.download(rf"{d}\{ERR_NAME}")
        if data is None:
            print(rf"  !!! {d}\{ERR_NAME} is listed and cannot be read - LEFT")
            left.append(rf"{d}\{ERR_NAME}")
            continue
        keep = outdir / f"fifostat_err_{dir_tag(d)}.txt"
        keep.write_bytes(data)
        errs.append(keep.name)
        print("  " + "!" * 72)
        print(rf"  !!! THE TRACE REFUSED SOMETHING: {d}\{ERR_NAME} ({len(data)} B -> {keep.name}):")
        for line in data.decode("latin-1", "replace").splitlines()[:12]:
            print(f"  !!!   {line}")
        print("  " + "!" * 72)
        if not await delete_proven(b, d, ERR_NAME):
            print(rf"  !!! {d}\{ERR_NAME} is STILL THERE after DELETE")
            left.append(rf"{d}\{ERR_NAME}")
    n_ok = len(want) - len(missing) - len([n for n in left if "\\" not in n])
    print(f"FETCH into {outdir}: {n_ok} of {len(want)} file(s) fetched and removed from the box"
          + (f"; !!! missing {missing}" if missing else "") + (f"; !!! LEFT on the box {left}" if left else "")
          + (f"; !!! fifostat.err {errs}" if errs else "") + (f"; !!! {bad} folder(s) unlistable" if bad else ""))
    return 1 if (missing or left or errs or bad) else 0


async def running(b, exes):
    """the cells' game exes running now (lower-case names), or None when PROCLIST cannot be read"""
    st, out = await b.cmd("PROCLIST", timeout=60.0)
    if st != 0:
        return None
    try:
        names = {str(p.get("name") or "").lower() for p in json.loads(out or "[]")}
    except (ValueError, AttributeError):
        return None
    return sorted(names & {e.lower() for e in exes})


def close_command(exe):
    """What asks a game to close: taskkill WITHOUT /f sends WM_CLOSE (v56k_bench.graceful_kill's
    first half). The image name quoted: unquoted, a name with a space kills nothing."""
    return f'EXEC cmd /c taskkill /im "{exe}" 2>nul'


async def do_close(b, exes, wait=60, close_wait=120, poll=10, sleep=asyncio.sleep):
    """the cells' games gone: waited for, then asked with WM_CLOSE, never forced. 0 none runs,
    1 one still runs, 2 PROCLIST cannot be read."""
    waited, asked = 0, []
    spell = {e.lower(): e for e in exes}       # running() answers in lower case; ask by the title's name
    while True:
        run = await running(b, exes)
        if run is None:
            print("  !!! PROCLIST cannot be read - a game still running would not be seen")
            print("CLOSE: !!! the box's processes cannot be read")
            return 2
        if not run:
            print("CLOSE: " + (f"the games are gone after {waited} s" + (f" (asked to close: {', '.join(asked)})"
                                                                         if asked else "")
                               if waited else "no game of the cells is running"))
            return 0
        if waited >= wait + close_wait:
            print(f"  !!! still running {waited} s on, {close_wait} s after WM_CLOSE: {', '.join(run)} - NOT "
                  "forced (a Glide process killed outright never unmaps the board or writes its trace)")
            print("CLOSE: !!! a game of the cells is still running - close it at the box")
            return 1
        if waited >= wait:
            for e in (spell.get(x, x) for x in run):
                if e not in asked:
                    st, out = await b.cmd(close_command(e), timeout=30.0)
                    asked.append(e)
                    print(f"  {e} still running after {waited} s: asked to close (taskkill without /f = "
                          f"WM_CLOSE){'' if st == 0 else ' - the agent answered: ' + out.strip()[:120]}")
        elif not waited:
            print(f"  {', '.join(run)} still running - waiting up to {wait} s for it to leave by itself")
        await sleep(poll)
        waited += poll


async def do_unstage(b, want, exes=(), wait=600, poll=20, sleep=asyncio.sleep):
    bad = 0
    waited = 0
    while True:
        run = await running(b, exes)
        if run is None:
            print("  !!! PROCLIST cannot be read - a game still holding its glide3x.dll would not be seen")
            bad += 1
            break
        if not run:
            if waited:
                print(f"  the games exited after {waited} s")
            break
        if waited >= wait:
            print(f"  !!! still running after {waited} s: {', '.join(run)} - NOT stopped (this step never "
                  "stops a game); its folder's glide3x.dll cannot be deleted while it runs")
            bad += 1
            break
        if not waited:
            print(f"  {', '.join(run)} still running - waiting up to {wait} s for it to exit (never stopped)")
        await sleep(poll)
        waited += poll
    for d in STAGE_DIRS:
        names = await listing(b, d)
        if names is None:
            print(f"  !!! {d} cannot be listed")
            bad += 1
            continue
        if "glide3x.dll" not in names:
            continue
        data = await b.download(rf"{d}\glide3x.dll")
        h = md5(data) if data else None
        if h is None or not h.startswith(want.lower()):
            print(rf"  !!! {d}\glide3x.dll is not the candidate {want} (md5 {h or 'unreadable'}) - LEFT, "
                  "this step did not stage it")
            bad += 1
        elif await delete_proven(b, d, "glide3x.dll"):
            print(rf"  {d}\glide3x.dll: the staged {h[:8]} was still there - deleted, listed gone")
        else:
            print(rf"  !!! {d}\glide3x.dll ({h[:8]}) is STILL THERE after DELETE")
            bad += 1
    print("UNSTAGE: " + (f"no {want} glide3x.dll beside any game" if not bad else f"!!! {bad} problem(s) above"))
    return 1 if bad else 0


# --------------------------------------------------------------------------- #
# offline checks of what came back
# --------------------------------------------------------------------------- #

def check_trace(c, path):
    """[] when the trace is this cell's, else the problems; plus notes that are not failures"""
    tr = fifosim.Trace.load(path)
    h = tr.h
    bad, notes = [], []
    if h["build"] != fifosim.BUILD_C:
        bad.append(f"build {h['build']!r} is not {fifosim.BUILD_C!r}")
    if h["exe"].lower() != c.exe.lower():
        bad.append(f"exe {h['exe']!r}, the cell runs {c.exe}")
    if (h["first"], h["count"]) != c.frames:
        bad.append(f"window {h['first']}+{h['count']}, the cell asked {c.frames[0]}+{c.frames[1]}")
    if not h["flags"] & fifosim.H_WINDOW_DONE:
        bad.append(f"the window never ended ({h['rows']} frame(s) seen)")
    if not h["flags"] & fifosim.H_CTRISETUP:
        bad.append("not the C triangle-setup build (the asm build's triangles are not sessions)")
    if h["writes"] < 1 or h["opens"] < 1 or h["pid"] == 0:
        bad.append(f"writes {h['writes']} opens {h['opens']} pid {h['pid']}")
    if h["rec_n"] == 0:
        bad.append("no records")
    if (h["width"], h["height"]) != (c.w, c.h):
        bad.append(f"mode {h['width']}x{h['height']}, the cell runs {c.w}x{c.h}")
    if h["chips"] != CFG5_CHIPS or h["aa"] > 1:
        bad.append(f"{h['chips']} chip(s), AA {h['aa']} - not cfg 5 (4 chips, no AA)")
    if h["bpp"] != c.depth:
        notes.append(f"Glide's colour buffer is {h['bpp']} bpp for a {c.depth}-bit cell")
    if h["rec_dropped"]:
        notes.append(f"{h['rec_dropped']} record(s) dropped (buffer full: the window's tail frames are refused)")
    if h["frames_lost"]:
        notes.append(f"{h['frames_lost']} frame row(s) lost (table full)")
    return tr, bad, notes


def do_check(cells, outdir):
    outdir = Path(outdir)
    bad = 0
    for c in cells:
        if not c.trace:
            continue
        p = outdir / c.trace_name
        if not p.is_file():
            print(f"  !!! {c.name}: no trace {p}")
            bad += 1
            continue
        try:
            tr, probs, notes = check_trace(c, p)
        except fifosim.TraceError as e:
            print(f"  !!! {c.name}: {e}")
            bad += 1
            continue
        h = tr.h
        print(f"  {c.name}: {'ok' if not probs else '!!! ' + '; '.join(probs)}")
        print(f"      build \"{h['build']}\", {h['exe']} pid {h['pid']}, {h['width']}x{h['height']}x{h['bpp']}"
              f" {h['chips']} chips, TSC {h['tsc_hz'] / 1e6:.1f} MHz, hook {h['hook_cycles']} cycles, "
              f"{h['rows']} frame(s), window {h['first']}+{h['count']}, {h['rec_n']} record(s), "
              f"written {h['writes']}x, flags 0x{h['flags']:x}")
        if h["flags"] & fifosim.H_AT_WINDOW:
            print(f"      {p.stat().st_size / 1e6:.2f} MB written and flushed inside the window's last "
                  "grBufferSwap: that one write is in this cell's benchmark time (the trace cannot time it)")
        for n in notes:
            print(f"      note: {n}")
        bad += bool(probs)
    print("CHECK: " + ("every trace is this build's, from its cell" if not bad else f"!!! {bad} trace(s) wrong"))
    return 1 if bad else 0


def do_loads(round_dir, cells, want, g2dir=None):
    round_dir = Path(round_dir)
    bad = 0
    for c in cells:
        log = round_dir / f"{c.name}.log"
        if not log.is_file():
            print(f"  !!! {c.name}: no bench log {log}")
            bad += 1
            continue
        text = log.read_text(errors="replace")
        loads = LOAD_RE.findall(text)
        fps = FPS_RE.findall(text)
        probs = []
        if not loads:
            probs.append("the log names no glide3x.dll the game loads")
        else:
            path, h = loads[-1]
            if lower(path) != lower(c.staged) or not h.startswith(want.lower()):
                probs.append(f"glide3x {path} md5 {h[:8]} - not the staged {c.staged} {want}")
        if c.g2log:
            g = Path(g2dir or round_dir) / c.g2_name
            first = g.read_text(errors="replace").splitlines()[:1] if g.is_file() else []
            m = re.match(r"g2on3 \S+ over (.+)$", first[0].strip()) if first else None
            if not m:
                probs.append(f"no g2on3 log line 'g2on3 ... over <glide3x>' in {g}")
            elif lower(m.group(1).strip()) != lower(c.staged):
                probs.append(f"g2on3 loaded {m.group(1).strip()}, not the staged {c.staged}")
        print(f"  {c.name:10s} {fps[-1] + ' fps' if fps else 'NO fps':>10s}  "
              + ("ok - ran the staged " + want if not probs else "!!! " + "; ".join(probs)))
        bad += bool(probs)
    print("LOADS: " + ("every cell ran the staged build" if not bad else f"!!! {bad} cell(s) did not"))
    return 1 if bad else 0


def do_sim(cells, outdir, slices="512,1024,2048,4096", fit=False):
    outdir = Path(outdir)
    worst = 0
    rows = []
    for c in cells:
        if not c.trace:
            continue
        p = outdir / c.trace_name
        if not p.is_file():
            print(f"  !!! {c.name}: no trace {p}")
            worst = 2
            continue
        js = outdir / f"{c.name}.sim.json"
        argv = [str(p), "--subtract-hooks", "--slice", slices, "--csv", str(outdir / f"{c.name}.frames.csv"),
                "--json", str(js)] + (["--fit"] if fit else [])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            rc = fifosim.main(argv)
        (outdir / f"{c.name}.sim.txt").write_text(buf.getvalue())
        worst = max(worst, rc)
        s = json.loads(js.read_text()) if js.is_file() else {}
        if "today" not in s:
            rows.append(f"  {c.name:8s} rc {rc}: {s.get('error') or buf.getvalue().strip()[-160:]}")
            continue
        t, chk = s["today"], s["selfcheck"]
        bs = "  ".join(f"b{k}: {v['frame_ms']:.2f} ({v['change_pct']:+.1f} %)" for k, v in s["b"].items())
        fit_s = f"  fit R {s['fit'][0]['bus_mbps']} L {s['fit'][0]['lead']}" if s.get("fit") else ""
        fe = "" if chk.get("frame_err") is None else f", per-frame err {100 * chk['frame_err']:.0f} %"
        rows.append(f"  {c.name:8s} rc {rc}  {chk['verdict']:16s} frame {t['frame_ms']:.3f} ms, stall "
                    f"{t['stall_ms']:.3f} (model {t['model_stall_ms']:.3f}{fe}), {t['bytes_per_frame'] / 1024:.0f} KiB "
                    f"{t['sessions_per_frame']:.0f} sessions/frame, {len(s['usable'])} frame(s){fit_s}\n"
                    f"           {bs}")
    print("SIM (fifosim.py --subtract-hooks; R 230 MB/s, L 940 B; b<slice>: frame ms and change):")
    for r in rows:
        print(r)
    print(f"SIM: worst fifosim exit {worst} (0 ok, 1 self-check FAIL, 2 unreadable)")
    return worst


# --------------------------------------------------------------------------- #
# selftest: a simulated box, synthetic traces
# --------------------------------------------------------------------------- #

class FakeBox:
    """The agent commands this tool uses, over an in-memory disk. sticky: names DELETE cannot
    remove; liar: names DELETE answers OK for and leaves; short: names DOWNLOAD returns one byte
    short of; unlistable: folders DIRLIST refuses; proclist_fails: PROCLIST answers an error;
    closable: games a taskkill without /f (WM_CLOSE) ends - a forced one is refused outright."""

    def __init__(self, files=(), sticky=(), short=(), unlistable=(), liar=(), proclist_fails=False):
        self.disk = {}
        for path, data in files:
            self.put(path, data)
        self.sticky = {lower(s) for s in sticky}
        self.short = {lower(s) for s in short}
        self.unlistable = {lower(s) for s in unlistable}
        self.liar = {lower(s) for s in liar}
        self.proclist_fails = proclist_fails
        self.procs, self.exit_after = [], 0      # PROCLIST: these names for exit_after more reads
        self.closable, self.asked = set(), []    # games WM_CLOSE ends (lower case); the WM_CLOSEs sent
        self.log = []

    def put(self, path, data):
        d, n = path.rsplit("\\", 1)
        self.disk.setdefault(lower(d), {})[n.lower()] = (n, data)

    def has(self, path):
        d, n = path.rsplit("\\", 1)
        return n.lower() in self.disk.get(lower(d), {})

    async def cmd(self, command, timeout=60.0):
        self.log.append(command)
        verb, _, arg = command.partition(" ")
        if verb == "DIRLIST":
            if lower(arg) in self.unlistable or lower(arg) not in self.disk:
                return 1, "ERR cannot list"
            return 0, json.dumps([{"name": n, "size": len(b)} for n, b in self.disk[lower(arg)].values()])
        if verb == "PROCLIST":
            if self.proclist_fails:
                return 1, "ERR cannot enumerate"
            if self.exit_after <= 0:
                self.procs = []
            self.exit_after -= 1
            return 0, json.dumps([{"name": n, "pid": 100 + i} for i, n in enumerate(self.procs)])
        if verb == "EXEC" and arg.startswith("cmd /c taskkill /im "):
            if "/f" in arg.lower().split():
                return 1, "ERR this fake box refuses a forced kill"
            exe = arg.split('"')[1] if '"' in arg else arg[len("cmd /c taskkill /im "):].split()[0]
            self.asked.append(exe)
            if exe.lower() in self.closable:
                self.procs = [p for p in self.procs if p.lower() != exe.lower()]
            return 0, ""
        if verb == "DELETE":
            if lower(arg) in self.sticky:
                return 1, "ERR access denied"
            if lower(arg) in self.liar:
                return 0, "OK"
            d, n = arg.rsplit("\\", 1)
            if self.disk.get(lower(d), {}).pop(n.lower(), None) is None:
                return 1, "ERR not found"
            return 0, "OK"
        return 1, "ERR unknown"

    async def download(self, remote):
        self.log.append("DOWNLOAD " + remote)
        d, n = remote.rsplit("\\", 1)
        e = self.disk.get(lower(d), {}).get(n.lower())
        if e is None:
            return None
        return e[1][:-1] if lower(remote) in self.short else e[1]


def synth_trace(c, build=fifosim.BUILD_C, exe=None, frames=None, flags=None, chips=4, nframes=None):
    """A small FX_GLIDE_FIFOSTAT file for cell c in the documented format, shaped as the build's
    window copy: the frames up to the window's end (a window of frames of 120 sessions each, no
    stall, a swap per frame), written at the window's end and never again. nframes > first + count
    adds the later rows a close copy would carry (the first of them the write's frame)."""
    first, count = frames or c.frames
    nframes = nframes if nframes is not None else first + count
    hz = 2_000_000_000
    rows, recs = [], []
    t0 = 10 ** 9
    for f in range(nframes):
        inwin = first <= f < first + count
        frecs = []
        t = 5000
        byt = sess_cyc = 0
        if inwin:
            for k in range(120):
                b = 64 + 32 * (k % 9)
                dur = 300 + 2 * b                       # intrinsic only: no stall
                frecs.append((t, dur, b, (fifosim.T_SESSION << 28) | (1 << 16) | (100 + k % 7)))
                t += dur + 10000                        # > L/R: the bus idle at every start
                byt += b
                sess_cyc += dur
            frecs.append((t, 2000, 0, fifosim.T_SWAP << 28))
            t += 2000
        cycles = max(t, 18_000_000)
        marks = (fifosim.M_WINDOW if inwin else 0) | (fifosim.M_OPEN if f == 0 else 0) | \
                (fifosim.M_WRITE if f == first + count else 0)
        ev_n, ev_cyc = [0] * 16, [0] * 16
        if inwin:
            ev_n[fifosim.T_SWAP], ev_cyc[fifosim.T_SWAP] = 1, 2000
        row = [t0 & 0xFFFFFFFF, t0 >> 32, cycles, len(frecs) - 1 if inwin else 0, byt, sess_cyc, byt, 0, 0, 0,
               0, 0, 0, 0, 0, 0, len(recs), len(frecs), 0, 0, 0, marks] + ev_n + ev_cyc
        rows.append(row)
        recs += frecs
        t0 += cycles
    files = [b"gglide.c"]
    head = bytearray(fifosim.HEADER_BYTES)
    head[0:8] = fifosim.MAGIC
    vals = {"version": fifosim.VERSION, "header_bytes": fifosim.HEADER_BYTES, "rec_bytes": fifosim.REC_BYTES,
            "frame_bytes": fifosim.FRAME_BYTES, "file_bytes": fifosim.FILE_BYTES, "nfiles": len(files),
            "first": first, "count": count, "rec_n": len(recs), "rec_cap": 1 << 20, "rec_dropped": 0,
            "rows": len(rows), "frames_seen": len(rows), "frames_lost": 0, "ev_cap": 8192,
            "flags": (fifosim.H_CTRISETUP | fifosim.H_WINDOW_DONE | fifosim.H_AT_WINDOW) if flags is None else flags,
            "tsc_hz": hz, "hook_cycles": 90, "rdtsc_cycles": 30, "fifo_bytes": 262144, "chips": chips,
            "width": c.w, "height": c.h, "bpp": c.depth, "aa": 1, "fence_limit": 65536, "pid": 4242,
            "writes": 1, "opens": 1}
    for k, o, f in fifosim.HEADER_FIELDS:
        struct.pack_into(f, head, o, vals[k])
    bs = build.encode()[:63]
    head[128:128 + len(bs)] = bs
    es = (exe or c.exe).encode()[:63]
    head[192:192 + len(es)] = es
    out = bytes(head) + b"".join(x.ljust(fifosim.FILE_BYTES, b"\0") for x in files)
    out += b"".join(struct.pack("<54I", *r) for r in rows)
    out += b"".join(struct.pack("<4I", *r) for r in recs)
    return out


def selftest():
    fails, done = [], []

    def expect(what, got, want):
        done.append(what)
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {what}: {got!r}" + ("" if ok else f" (want {want!r})"))
        if not ok:
            fails.append(what)

    cfiles = sorted(HERE.glob("cells_*.json"))
    cells = load(cfiles)
    traced = [c for c in cells if c.trace]
    g2 = [c for c in cells if c.g2log]
    expect("the cells files load, every title traced once", sorted(c.base for c in traced),
           sorted({c.base for c in cells}))
    expect("every UE1 cell names a g2on3 log", all(c.g2log for c in cells if c.ue1), True)
    dirs = err_dirs(cells)

    def bad_cells(extra, tid="rtcw:allours", name="rt_fs"):
        with tempfile.TemporaryDirectory() as tdc:
            f = Path(tdc) / "cells_bad.json"
            f.write_text(json.dumps([[name.split("_")[0] + "_warm", tid, "1024x768", 16, []],
                                     [name, tid, "1024x768", 16, extra]]))
            try:
                load([f])
            except CellError:
                return "refused"
            return "accepted"
    fsenv = ["--env", r"FX_GLIDE_FIFOSTAT_FRAMES=150,100"]
    expect("cells: a trace outside C:\\RETRO_AGENT\\cr is refused",
           bad_cells(["--env", r"FX_GLIDE_FIFOSTAT=C:\WINDOWS\fifostat_rt_fs.bin"] + fsenv), "refused")
    expect("cells: a trace named for another cell is refused",
           bad_cells(["--env", "FX_GLIDE_FIFOSTAT=" + CR + r"\fifostat_rt_t.bin"] + fsenv), "refused")
    expect("cells: a window that is not <first>,<count> is refused",
           bad_cells(["--env", "FX_GLIDE_FIFOSTAT=" + CR + r"\fifostat_rt_fs.bin", "--env", "FX_GLIDE_FIFOSTAT_FRAMES=150"]),
           "refused")
    expect("cells: this step's own form is accepted",
           bad_cells(["--env", "FX_GLIDE_FIFOSTAT=" + CR + r"\fifostat_rt_fs.bin"] + fsenv), "accepted")
    expect("cells: a UE1 +ours cell without FX_G2ON3_GLIDE3 is refused",
           bad_cells(["--env", "FX_G2ON3_LOG=" + CR + r"\g2on3_fs_ut_fs.log"], tid="ut99:glide+ours", name="ut_fs"),
           "refused")

    def base_box(**kw):
        files = [(CR + r"\prof_rtm_01.txt", b"keep me")]
        return FakeBox(files=files, **kw)

    def with_dirs(b):
        for d in dirs + STAGE_DIRS:
            b.disk.setdefault(lower(d), {})
        return b

    def run(coro):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = asyncio.run(coro)
        return rc, out.getvalue()

    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        # clear: old copies of this step's files and an earlier fifostat.err go; nothing else does
        b = with_dirs(base_box())
        b.put(CR + "\\" + traced[0].trace_name, b"old trace")
        b.put(CR + "\\" + g2[0].g2_name, b"old log")
        b.put(traced[0].root + "\\" + ERR_NAME, b"glide3x h5 FX_GLIDE_FIFOSTAT: old\r\n")
        rc, out = run(do_clear(b, cells, td / "save"))
        expect("clear: rc with old files", rc, 0)
        expect("clear: old trace gone", b.has(CR + "\\" + traced[0].trace_name), False)
        expect("clear: old g2on3 log gone", b.has(CR + "\\" + g2[0].g2_name), False)
        expect("clear: old fifostat.err gone and kept", (b.has(traced[0].root + "\\" + ERR_NAME),
               (td / "save" / f"prev_{dir_tag(traced[0].root)}_{ERR_NAME}").is_file()), (False, True))
        expect("clear: another file in cr kept", b.has(CR + r"\prof_rtm_01.txt"), True)
        b = with_dirs(base_box(sticky=[CR + "\\" + traced[1].trace_name]))
        b.put(CR + "\\" + traced[1].trace_name, b"old")
        expect("clear: a file DELETE cannot remove fails", run(do_clear(b, cells, td / "s2"))[0], 1)
        b = with_dirs(base_box(liar=[CR + "\\" + traced[1].trace_name]))
        b.put(CR + "\\" + traced[1].trace_name, b"old")
        rc, out = run(do_clear(b, cells, td / "s2b"))
        expect("clear: a DELETE that answers OK and leaves the file fails", (rc, "STILL THERE" in out), (1, True))
        cs = next(c for c in cells if c.trace and lower(c.stage_dir) != lower(c.root))
        b = with_dirs(base_box())
        b.put(cs.stage_dir + "\\" + ERR_NAME, b"glide3x h5 FX_GLIDE_FIFOSTAT: old\r\n")
        rc, out = run(do_clear(b, cells, td / "s2c"))
        expect(f"clear: an old fifostat.err in {cs.name}'s stage folder (not its root) goes",
               (rc, b.has(cs.stage_dir + "\\" + ERR_NAME)), (0, False))
        b = with_dirs(base_box(unlistable=[CR]))
        expect("clear: cr unlistable fails", run(do_clear(b, cells, td / "s3"))[0], 1)
        b = base_box()
        for d in dirs[1:]:
            b.disk.setdefault(lower(d), {})
        expect("clear: a title folder missing fails", run(do_clear(b, cells, td / "s4"))[0], 1)

        # fetch: every trace and log comes back and leaves the box; a short or missing one is said
        def full_box(**kw):
            b = with_dirs(base_box(**kw))
            for c in traced:
                b.put(CR + "\\" + c.trace_name, synth_trace(c))
            for c in g2:
                b.put(CR + "\\" + c.g2_name, f"g2on3 0.1 over {c.staged}\r\n".encode())
            return b
        b = full_box()
        rc, out = run(do_fetch(b, cells, td / "f1"))
        expect("fetch: rc all there", rc, 0)
        expect("fetch: copies written", sorted(p.name for p in (td / "f1").iterdir()),
               sorted([c.trace_name for c in traced] + [c.g2_name for c in g2]))
        expect("fetch: box files gone", any(b.has(CR + "\\" + c.trace_name) for c in traced), False)
        expect("fetch: another file in cr kept", b.has(CR + r"\prof_rtm_01.txt"), True)
        b = full_box()
        b.disk[lower(CR)].pop(traced[2].trace_name.lower())
        rc, out = run(do_fetch(b, cells, td / "f2"))
        expect("fetch: a missing trace fails and is named", (rc, "NO trace on the box" in out), (1, True))
        b = full_box(short=[CR + "\\" + traced[0].trace_name])
        rc, out = run(do_fetch(b, cells, td / "f3"))
        expect("fetch: a short copy is LEFT on the box", (rc, b.has(CR + "\\" + traced[0].trace_name)), (1, True))
        b = full_box()
        b.put(traced[1].stage_dir + "\\" + ERR_NAME, b"glide3x h5 FX_GLIDE_FIFOSTAT: refused\r\n")
        rc, out = run(do_fetch(b, cells, td / "f4"))
        expect("fetch: a fifostat.err fails loudly, is kept and deleted",
               (rc, "THE TRACE REFUSED SOMETHING" in out, b.has(traced[1].stage_dir + "\\" + ERR_NAME)),
               (1, True, False))
        b = full_box()
        b.put(cs.stage_dir + "\\" + ERR_NAME, b"glide3x h5 FX_GLIDE_FIFOSTAT: refused\r\n")
        rc, out = run(do_fetch(b, cells, td / "f4b"))
        expect(f"fetch: a fifostat.err in {cs.name}'s stage folder (not its root) is found",
               (rc, "THE TRACE REFUSED SOMETHING" in out, b.has(cs.stage_dir + "\\" + ERR_NAME)), (1, True, False))
        b = full_box(liar=[CR + "\\" + traced[0].trace_name])
        rc, out = run(do_fetch(b, cells, td / "f6"))
        expect("fetch: a DELETE that answers OK and leaves the trace fails",
               (rc, "STILL THERE" in out, b.has(CR + "\\" + traced[0].trace_name)), (1, True, True))

        # unstage: only this step's candidate is deleted; a running game is waited for, never stopped
        exes = sorted({c.exe for c in cells})

        async def nosleep(_):
            return None

        # close: a game left running is waited for, then asked with WM_CLOSE, never forced
        b = with_dirs(base_box())
        rc, out = run(do_close(b, exes, sleep=nosleep))
        expect("close: nothing running -> 0, nothing asked", (rc, b.asked), (0, []))
        b = with_dirs(base_box())
        b.procs, b.exit_after = ["DOOM3.exe", "explorer.exe"], 3
        rc, out = run(do_close(b, exes, wait=60, close_wait=120, sleep=nosleep))
        expect("close: a game that leaves within the wait is never asked", (rc, b.asked, "gone after 30 s" in out),
               (0, [], True))
        b = with_dirs(base_box())
        b.procs, b.exit_after = ["DOOM3.exe", "explorer.exe"], 10 ** 6
        b.closable = {"doom3.exe"}
        rc, out = run(do_close(b, exes, wait=60, close_wait=120, sleep=nosleep))
        expect("close: a game that stays is asked once with WM_CLOSE after the wait, and goes",
               (rc, b.asked, [c for c in b.log if "taskkill" in c],
                next((i for i, c in enumerate(b.log) if "taskkill" in c), -1) >= 7),
               (0, ["DOOM3.exe"], ['EXEC cmd /c taskkill /im "DOOM3.exe" 2>nul'], True))
        b = with_dirs(base_box())
        b.procs, b.exit_after = ["wolfmp.exe"], 10 ** 6
        rc, out = run(do_close(b, exes, wait=60, close_wait=120, sleep=nosleep))
        expect("close: a game WM_CLOSE does not end fails, named, NEVER forced",
               (rc, "NOT forced" in out, b.asked, any("/f" in c.lower().split() or "PROCKILL" in c for c in b.log)),
               (1, True, ["WolfMP.exe"], False))
        b = with_dirs(base_box())
        b.procs, b.exit_after = ["explorer.exe", "notepad.exe"], 10 ** 6
        rc, out = run(do_close(b, exes, sleep=nosleep))
        expect("close: a process that is not one of the cells' games is left alone", (rc, b.asked), (0, []))
        b = with_dirs(base_box(proclist_fails=True))
        expect("close: PROCLIST unreadable -> 2", run(do_close(b, exes, sleep=nosleep))[0], 2)
        expect("close: an image name with a space is quoted (unquoted, taskkill closes nothing)",
               close_command("Descent 3.exe"), 'EXEC cmd /c taskkill /im "Descent 3.exe" 2>nul')
        b = with_dirs(base_box())
        ours, other = b"ours" * 100, b"other" * 100
        b.put(STAGE_DIRS[3] + r"\glide3x.dll", ours)
        b.put(STAGE_DIRS[0] + r"\glide3x.dll", other)
        rc, out = run(do_unstage(b, md5(ours)[:8], exes, sleep=nosleep))
        expect("unstage: ours deleted, another LEFT and failing",
               (rc, b.has(STAGE_DIRS[3] + r"\glide3x.dll"), b.has(STAGE_DIRS[0] + r"\glide3x.dll")), (1, False, True))
        b = with_dirs(base_box())
        b.put(STAGE_DIRS[3] + r"\glide3x.dll", ours)
        expect("unstage: only ours there -> 0", run(do_unstage(b, md5(ours)[:8], exes, sleep=nosleep))[0], 0)
        b = with_dirs(base_box())
        b.procs, b.exit_after = ["WolfMP.exe", "explorer.exe"], 2
        b.put(STAGE_DIRS[3] + r"\glide3x.dll", ours)
        rc, out = run(do_unstage(b, md5(ours)[:8], exes, wait=60, sleep=nosleep))
        expect("unstage: a game that exits within the wait -> waited, then deleted",
               (rc, "exited after 40 s" in out, b.has(STAGE_DIRS[3] + r"\glide3x.dll"), "PROCKILL" in " ".join(b.log)),
               (0, True, False, False))
        b = with_dirs(base_box(sticky=[STAGE_DIRS[3] + r"\glide3x.dll"]))
        b.procs, b.exit_after = ["WolfMP.exe"], 10 ** 6
        b.put(STAGE_DIRS[3] + r"\glide3x.dll", ours)
        rc, out = run(do_unstage(b, md5(ours)[:8], exes, wait=60, sleep=nosleep))
        expect("unstage: a game still running is named, never stopped, and fails",
               (rc, "NOT stopped" in out, "PROCKILL" in " ".join(b.log)), (1, True, False))
        b = with_dirs(base_box(proclist_fails=True))
        b.put(STAGE_DIRS[3] + r"\glide3x.dll", ours)
        rc, out = run(do_unstage(b, md5(ours)[:8], exes, sleep=nosleep))
        expect("unstage: PROCLIST unreadable fails, the Glide still deleted",
               (rc, b.has(STAGE_DIRS[3] + r"\glide3x.dll")), (1, False))
        b = with_dirs(base_box(liar=[STAGE_DIRS[3] + r"\glide3x.dll"]))
        b.put(STAGE_DIRS[3] + r"\glide3x.dll", ours)
        rc, out = run(do_unstage(b, md5(ours)[:8], exes, sleep=nosleep))
        expect("unstage: a DELETE that answers OK and leaves the Glide fails", (rc, "STILL THERE" in out), (1, True))

        # check: the fetched synthetic traces pass; each planted fault fails
        def chk(c, **kw):
            d = td / ("chk_" + c.name)
            d.mkdir(exist_ok=True)
            (d / c.trace_name).write_bytes(synth_trace(c, **kw))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                return do_check([c], d)
        c0 = traced[0]
        expect("check: the fetched set passes", run_sync(do_check, cells, td / "f1"), 0)
        expect("check: another build fails", chk(c0, build="retro3dfx-094i h5 glide3x"), 1)
        expect("check: the v1 build (its swap timed from the loop) fails",
               chk(c0, build=fifosim.BUILD_PREFIX + " h5 glide3x c-trisetup v1"), 1)
        expect("check: a close copy with rows after the window passes", chk(c0, nframes=c0.frames[0] + c0.frames[1] + 3), 0)
        d = td / "chk_note"
        d.mkdir(exist_ok=True)
        (d / c0.trace_name).write_bytes(synth_trace(c0))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = do_check([c0], d)
        expect("check: a window copy says its write is in the cell's time",
               (rc, "inside the window's last grBufferSwap" in out.getvalue()), (0, True))
        (d / c0.trace_name).write_bytes(synth_trace(c0, flags=fifosim.H_CTRISETUP | fifosim.H_WINDOW_DONE |
                                                    fifosim.H_AT_CLOSE))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = do_check([c0], d)
        expect("check: a copy written at close does not", (rc, "inside the window's last grBufferSwap" in out.getvalue()),
               (0, False))
        expect("check: another exe fails", chk(c0, exe="other.exe"), 1)
        expect("check: another window fails", chk(c0, frames=(c0.frames[0] + 1, c0.frames[1])), 1)
        expect("check: window not ended fails", chk(c0, flags=fifosim.H_CTRISETUP), 1)
        expect("check: the asm build fails", chk(c0, flags=fifosim.H_WINDOW_DONE), 1)
        expect("check: 1 chip fails", chk(c0, chips=1), 1)

        # loads: bench logs naming the staged build pass; a wrong md5 or g2on3 path fails
        rd = td / "round"
        rd.mkdir()
        good = "448c4535b384"

        def logs(md5s=good, g2path=None):
            for c in cells:
                (rd / f"{c.name}.log").write_text(
                    f"[00:00:00]     {c.tid} loads icd C:\\WINDOWS\\system32\\retroicd.dll md5 aa5b20e20f4d, "
                    f"glide3x {c.staged} md5 {md5s}\n[00:00:09]     -> 100.0 fps   [x]\n")
                if c.g2log:
                    (rd / c.g2_name).write_text(f"g2on3 0.1 over {g2path or c.staged}\r\ngrSstWinOpen(...)\r\n")
        logs()
        expect("loads: all staged", run_sync(do_loads, rd, cells, "448c4535"), 0)
        logs(md5s="877684c2b8fd")
        expect("loads: another md5 fails", run_sync(do_loads, rd, cells, "448c4535"), 1)
        logs(g2path=r"C:\WINDOWS\system32\glide3x.dll")
        expect("loads: g2on3 over system32's fails", run_sync(do_loads, rd, cells, "448c4535"), 1)

        # sim: fifosim reads every fetched trace and the table is drawn
        rc = run_sync(do_sim, cells, td / "f1")
        expect("sim: rc on the synthetic traces", rc, 0)
        bad = td / "f5"
        bad.mkdir()
        (bad / traced[0].trace_name).write_bytes(synth_trace(traced[0])[:-7])
        expect("sim: a torn trace -> 2", run_sync(do_sim, [traced[0]], bad), 2)
        expect("sim: a report per trace", all((td / "f1" / f"{c.name}.sim.txt").is_file() for c in traced), True)

    print(f"SELFTEST: all {len(done)} cases pass" if not fails else
          f"SELFTEST: {len(fails)} of {len(done)} cases FAILED: " + ", ".join(fails))
    return 1 if fails else 0


def run_sync(fn, *a):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        return fn(*a)


# --------------------------------------------------------------------------- #

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)
    p = sub.add_parser("files")
    p.add_argument("cells", nargs="+")
    p = sub.add_parser("bat")
    p.add_argument("cells")
    p.add_argument("name")
    p.add_argument("--cfg", type=int, default=5)
    p = sub.add_parser("clear")
    p.add_argument("cells", nargs="+")
    p.add_argument("--save", required=True)
    p = sub.add_parser("fetch")
    p.add_argument("cells", nargs="+")
    p.add_argument("outdir")
    p = sub.add_parser("check")
    p.add_argument("cells", nargs="+")
    p.add_argument("outdir")
    p = sub.add_parser("loads")
    p.add_argument("round")
    p.add_argument("cells", nargs="+")
    p.add_argument("--md5", required=True)
    p.add_argument("--g2on3")
    p = sub.add_parser("sim")
    p.add_argument("cells", nargs="+")
    p.add_argument("outdir")
    p.add_argument("--fit", action="store_true")
    p.add_argument("--slice", default="512,1024,2048,4096")
    p = sub.add_parser("close")
    p.add_argument("cells", nargs="+")
    p.add_argument("--wait", type=int, default=60)
    p.add_argument("--close-wait", type=int, default=120)
    p = sub.add_parser("unstage")
    p.add_argument("md5")
    p.add_argument("cells", nargs="+")
    p.add_argument("--wait", type=int, default=600)
    sub.add_parser("selftest")
    a = ap.parse_args(argv)
    if a.what == "selftest":
        return selftest()
    if a.what == "unstage" and len(a.md5) < 8:
        ap.error("an md5 prefix this short could match a Glide this step did not stage")
    if a.what == "bat":
        return do_bat(a.cells, a.name, a.cfg)
    try:
        cells = load(a.cells)
    except (CellError, ValueError, KeyError) as e:
        print(f"!!! {e}")
        return 2
    if a.what == "files":
        return do_files(cells)
    if a.what == "close":
        return asyncio.run(do_close(real_box(), sorted({c.exe for c in cells}), a.wait, a.close_wait))
    if a.what == "unstage":
        return asyncio.run(do_unstage(real_box(), a.md5, sorted({c.exe for c in cells}), a.wait))
    if a.what == "clear":
        return asyncio.run(do_clear(real_box(), cells, a.save))
    if a.what == "fetch":
        return asyncio.run(do_fetch(real_box(), cells, a.outdir))
    if a.what == "check":
        return do_check(cells, a.outdir)
    if a.what == "loads":
        return do_loads(a.round, cells, a.md5, a.g2on3)
    return do_sim(cells, a.outdir, a.slice, a.fit)


if __name__ == "__main__":
    sys.exit(main())
