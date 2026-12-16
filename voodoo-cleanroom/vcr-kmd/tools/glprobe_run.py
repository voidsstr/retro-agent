#!/usr/bin/env python3
"""glprobe_run.py - run glprobe.exe (tools/glprobe.c) on a box, or compare two runs.

    glprobe_run.py 192.168.1.124 render                       the default tests, windowed 640x480
    glprobe_run.py 192.168.1.124 render --env RETROGL_EMULATE=all --tests dot3_tex2,dot3_doom3
    glprobe_run.py 192.168.1.124 render --full --res 640x480 --bpp 32 --tests draw_far --dump \\
        --env RETROGL_TNL_COMPACT=0 --outdir evidence/glprobe/compact0
    glprobe_run.py 192.168.1.124 render --dll retrogl.dll --dll-file out/opengl32_retail.dll
                                          (the game-local route: glprobe loads the DLL by name
                                           and uses ITS wgl* - how Quake II/III reach our ICD)
    glprobe_run.py 192.168.1.124 perf --tests perf_doom3 --frames 200 --env FX_GLIDE_SWAPINTERVAL=0
    glprobe_run.py 192.168.1.124 info
    glprobe_run.py --compare A/result.json B/result.json   (no box: frame by frame, pixel by pixel)

STAGED FILES. --dll-file and --stage PATH[:NAME] are uploaded beside glprobe.exe, and
every OTHER .dll in C:\\vcr\\glprobe is deleted first: Windows' loader searches the
program's directory before system32, for the system ICD's own imports too, so a
glide3x.dll left there by an earlier run would silently become this run's Glide. The
record lists what was staged (md5) and what was removed.

HOW IT RUNS. Uploads out/glprobe.exe (and the staged files) to C:\\vcr\\glprobe\\, writes a
batch there - `cd`, one `set "NAME=VALUE"` per --env (an empty VALUE removes the name
from the process environment: LAUNCH passes the AGENT's environment, which carries
whatever the 3dfx Control Panel left in HKCU\\Environment when the agent started),
glprobe.exe with --log/--result/--deadline, then the exit code into done.txt - LAUNCHes
it (a visible desktop process: a GL context needs one) and polls DIRLIST for done.txt;
then DOWNLOADs the result, the log and (--dump) every read-back frame. Never a file read
through EXEC. The RESULT, the runner's own record (host, arguments, environment asked
for, the md5 of the exe and of --dll-file) and the log land in --outdir (default
vcr-kmd/out/glprobe_runs/<stamp>_<host>_<mode>/; give an evidence/ path to keep it).

REFUSED before anything is uploaded: a game or another GL/Glide program running on the
box (GL_PROGRAMS - two programs on one board is not a measurement, and a fullscreen one
holds the CRT); arguments glprobe.exe would refuse; an --env that is not NAME=VALUE with
a plain value (a batch file has to carry it).

THE MONITOR. glprobe paces every switch through vcr_pace.h on the box, including the
one a Glide ICD makes inside wglCreateContext: windowed, our ICD opens Glide FULLSCREEN
at the window's client size (640x480 by default) and the highest refresh the driver
lists there. So every run is gated like d3dprobe_run.py's --full (mode_sweep's
fullscreen_gate: `vcrctl info` / `vcrctl modes`, the monitor's EDID ranges at the highest
refresh listed) - windowed at the window size in any depth, --full at --res x --bpp -
unless --test-bed (the loopback VM) or --no-switch-expected (an ICD that renders in a
window and switches nothing: say so, it is your claim).

ENDING. glprobe stops itself at --deadline (the work budget) between tests and leaves
through its paced switches. If done.txt has not appeared when the budget (work + the
pace gate's worst case for every switch) is spent, the runner asks it to close - WM_CLOSE
through `taskkill /im glprobe.exe` WITHOUT /f, as v56k_bench.graceful_kill does - and
waits again. It NEVER force-kills a GL process on its own: a TerminateProcess skips the
ICD's and glide3x's DLL_PROCESS_DETACH, which on this stack has left a dead board
mapping for the next Glide process and a command FIFO on. A glprobe still running after
that is reported (STILL RUNNING) and left; --reap then kills it BY PID through
`vcrctl pace-kill` (paced, the revert stamped - mode_sweep.reap), the operator's choice.

COMPARING. Every read-back frame has its CRC-32 in the RESULT ("frames"); with --dump the
bytes too (C:\\vcr\\glprobe\\dump -> <outdir>/dump/*.gpd). --compare A B pairs the tests
and their frames in order and says IDENTICAL or how they differ: the CRCs decide; where
both dumps are present the differing pixels are counted, with the largest channel
difference and the bounding box, and (with Pillow) a difference image is written beside
B. Exit 0 = every frame identical. That is how RETROGL_TNL_COMPACT=0 against 1, or
RETROGL_ZBIAS=0 against 1, is proven to draw the same picture on the card.

EXIT: 0 every test passed (skipped, not_drawn and info allowed - unless a test named
with --tests was skipped or not drawn: what was asked for did not run); 1 a failure,
an approximation, a lost focus, a timeout or no RESULT; 2 refused before anything ran.
"""
import argparse
import asyncio
import hashlib
import json
import re
import struct
import sys
import time
import zlib
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
KMD = HERE.parent
sys.path.insert(0, str(KMD.parents[1]))
sys.path.insert(0, str(HERE))
from client.retro_protocol import RetroConnection  # noqa: E402
import mode_sweep as ms  # noqa: E402  (the monitor gate and the civil cleanup every lab shares)

DIR = r"C:\vcr\glprobe"
SECRET = "retro-agent-secret"
IMAGE = "glprobe.exe"
# Programs that hold a GL context, the Glide board or the screen: a run with any of
# them up is refused (lower case). The labs too - another session's d3dprobe or
# glidelab on the same board is not this run's.
GL_PROGRAMS = (
    "glprobe.exe", "doom3.exe", "doom3_v5.exe", "quake2.exe", "quake3.exe", "ioquake3.x86.exe",
    "glquake.exe", "winquake.exe", "hl.exe", "hlds.exe", "cstrike.exe", "serioussam.exe",
    "sam2.exe", "wolfsp.exe", "wolfmp.exe", "jk2sp.exe", "jk2mp.exe", "jasp.exe", "jamp.exe",
    "sof2.exe", "sof2mp.exe", "unrealtournament.exe", "unreal.exe", "ut2004.exe", "ut2003.exe",
    "deusex.exe", "halo.exe", "mohaa.exe", "rtcw.exe", "q3dm.exe", "glidelab.exe", "d3dprobe.exe",
    "ddlab.exe", "glide2probe.exe", "gdilab.exe", "3dmark2000.exe", "3dmark2001.exe",
    "3dmark2001se.exe", "3dmark99.exe", "giants.exe", "heretic2.exe", "kingpin.exe", "sin.exe",
    "sof.exe", "hexen2.exe", "glh2.exe", "fakk2.exe", "mdk2.exe", "homeworld.exe")
# env names a batch can carry: a plain identifier; values: no quote, %, ! or newline
ENV_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
ENV_BAD = set('"%!\r\n')
POLL_S = 3
# a glprobe asked to close: the test it is in, then its paced exit (2 switches)
CLOSE_GRACE_S = 60


# ---- the agent ---------------------------------------------------------------------------
async def call(a, cmd, payload=None, timeout=60):
    """(status, bytes) of one command on a fresh connection."""
    c = RetroConnection(a.host, a.port)
    await c.connect(SECRET, timeout=20)
    try:
        if payload is not None:
            return await c.send_command(cmd, binary_payload=payload, timeout=timeout)
        return await c.send_command(cmd, timeout=timeout)
    finally:
        await c.close()


async def call_st(a, cmd, timeout=60):
    """(status, text) - mode_sweep's call shape"""
    st, d = await call(a, cmd, timeout=timeout)
    return st, d.decode("latin1", "replace")


async def download(a, path, timeout=120):
    """the file's bytes, or None (absent, or the agent refused)"""
    try:
        st, d = await call(a, f"DOWNLOAD {path}", timeout=timeout)
    except Exception:
        return None
    return d if st == 0x01 else None


async def dirlist(a, path):
    """{lower name: entry} of a directory, or None when it was not read"""
    try:
        st, d = await call(a, f"DIRLIST {path}", timeout=60)
        j = json.loads(d.decode("latin1", "replace"))
    except Exception:
        return None
    if not isinstance(j, list):
        return None
    return {str(e.get("name", "")).lower(): e for e in j if isinstance(e, dict)}


# ---- the arguments -------------------------------------------------------------------------
def parse_env(items):
    """[(name, value)] from NAME=VALUE strings, or raise ValueError naming the bad one"""
    out = []
    for it in items or []:
        if "=" not in it:
            raise ValueError(f"--env {it!r}: NAME=VALUE (an empty VALUE removes NAME)")
        k, v = it.split("=", 1)
        if not ENV_NAME.match(k):
            raise ValueError(f"--env {it!r}: {k!r} is not a plain variable name")
        if set(v) & ENV_BAD:
            raise ValueError(f"--env {it!r}: a value with \" % ! or a newline cannot ride in a batch file")
        out.append((k, v))
    return out


def arg_refusal(a):
    """None, or why the run may not start - before anything connects"""
    try:
        w, h = (int(v) for v in a.res.lower().split("x"))
    except ValueError:
        return f"--res {a.res}: WxH"
    if not (256 <= w <= 2048 and 256 <= h <= 1536):
        return f"--res {a.res}: 256x256 to 2048x1536"
    if a.bpp not in (16, 32):
        return f"--bpp {a.bpp}: 16 or 32"
    if a.pfd and not re.fullmatch(r"\d{1,2},\d{1,2},\d{1,2},\d{1,2}", a.pfd):
        return f"--pfd {a.pfd}: C,D,A,S"
    if a.dll_file and not a.dll:
        return "--dll-file without --dll: name the DLL glprobe is to load"
    if a.dll and not re.fullmatch(r"[A-Za-z0-9_.-]+\.dll", a.dll):
        return f"--dll {a.dll}: a plain DLL file name (it is loaded from {DIR} or the search path)"
    if a.dll_file and not Path(a.dll_file).is_file():
        return f"--dll-file {a.dll_file}: no such file"
    try:
        staged = stage_list(a)
    except ValueError as e:
        return str(e)
    names = [n.lower() for _, n in staged]
    if len(names) != len(set(names)):
        return f"two staged files are both called {sorted(n for n in names if names.count(n) > 1)[0]}"
    try:
        parse_env(a.env)
    except ValueError as e:
        return str(e)
    if a.mode != "perf" and (a.fill is not None or a.tris is not None):
        return "--fill / --tris are perf options"
    if a.pace is not None and not 0 <= a.pace <= ms.PACE_MAX_S * 1000:
        return (f"--pace {a.pace}: decimal milliseconds, 0 to {ms.PACE_MAX_S * 1000:g} "
                "(VCR_PACE_MAX_MS)")
    if a.test_bed and not ms.is_loopback(a.host):
        return f"--test-bed is for the VM test bed behind a loopback port; {a.host} is a real box"
    if not Path(a.exe).is_file():
        return f"{a.exe}: no glprobe.exe (make -C voodoo-cleanroom/vcr-kmd glprobe)"
    return None


def stage_list(a):
    """[(local path, name on the box)] of --dll-file and every --stage PATH[:NAME]"""
    out = []
    if a.dll_file:
        out.append((Path(a.dll_file), a.dll))
    for item in a.stage or []:
        path, name = item, ""
        if ":" in item:                 # a host path (POSIX) and the name on the box
            head, _, tail = item.rpartition(":")
            if tail and "/" not in tail:
                path, name = head, tail
        name = name or Path(path).name
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
            raise ValueError(f"--stage {item}: {name!r} is not a plain file name")
        if not Path(path).is_file():
            raise ValueError(f"--stage {item}: no such file {path}")
        if name.lower() == IMAGE:
            raise ValueError(f"--stage {item}: {IMAGE} is the runner's own")
        out.append((Path(path), name))
    return out


def switches(a):
    """the paced switches a run makes: the context's create and delete (a Glide ICD's
    fullscreen open and close), and with --full the CDS in and out - plus the exit hold"""
    return (4 if a.full else 2) + 1


def pace_s(a):
    return None if a.pace is None else max(a.pace / 1000.0, ms.PACE_FLOOR_S)


def budget_s(a):
    """the whole wait for done.txt: the work, and the pace gate's worst case per switch"""
    return int(switches(a) * ms.switch_s(pace_s(a) or ms.PACE_FLOOR_S) + a.timeout)


def lab_args(a, log, result, dump):
    """glprobe.exe's command line"""
    args = [a.mode, "--res", a.res, "--bpp", str(a.bpp), "--log", log, "--result", result,
            "--deadline", str(a.timeout)]
    if a.full:
        args.append("--full")
    if a.pfd:
        args += ["--pfd", a.pfd]
    if a.tests:
        args += ["--tests", a.tests]
    if a.dll:
        args += ["--dll", a.dll]
    if a.hide_ext:
        args += ["--hide-ext", a.hide_ext]
    if a.frames is not None:
        args += ["--frames", str(a.frames)]
    if a.fill is not None:
        args += ["--fill", str(a.fill)]
    if a.tris is not None:
        args += ["--tris", str(a.tris)]
    if dump:
        args += ["--dump", dump]
    p = pace_s(a)
    if p is not None:
        args += ["--pace", str(int(round(p * 1000)))]
    return args


def launch_batch(a, args, done):
    """the batch the agent LAUNCHes: its environment, glprobe, the exit code last"""
    lines = ["@echo off", f"cd /d {DIR}"]
    for k, v in parse_env(a.env):
        lines.append(f'set "{k}={v}"')
    lines.append(" ".join([IMAGE] + [f'"{x}"' if " " in x else x for x in args]))
    lines.append(f'>"{done}" echo rc=%ERRORLEVEL%')
    return ("\r\n".join(lines) + "\r\n").encode("ascii")


# ---- the verdict ---------------------------------------------------------------------------
def summarize(res):
    """one line a test, failures first"""
    out = []
    for t in res.get("tests", []) or []:
        st = t.get("status")
        why = t.get("first_bad") or t.get("skipped") or t.get("not_drawn") or ""
        extra = ""
        if t.get("approx_tol") is not None:
            extra = f" (max err {t.get('max_err')}, mean {t.get('mean_err')}, exact_ok {t.get('exact_ok')})"
        out.append((0 if st in ("fail", "approx") else 1, f"  {st:9s} {t.get('name')}{extra}"
                    + (f" - {why}" if why and st not in ("pass", "ran") else "")))
    return [s for _, s in sorted(out, key=lambda x: x[0])]


def named_not_run(a, res):
    """a test named with --tests that was skipped or not drawn: what was asked for did not run"""
    if not a.tests:
        return []
    named = {n.strip() for n in a.tests.split(",") if n.strip()}
    return [t.get("name") for t in res.get("tests", []) or []
            if t.get("name") in named and t.get("status") in ("skip", "not_drawn")]


def exit_code(a, res):
    if not isinstance(res, dict) or res.get("error") or res.get("focus_lost"):
        return 1
    if res.get("fail") or res.get("approx"):
        return 1
    return 1 if named_not_run(a, res) else 0


# ---- the run on a box ------------------------------------------------------------------------
async def run_box(a):
    box = lambda cmd, t: call_st(a, cmd, t)  # noqa: E731
    why = arg_refusal(a)
    if why:
        return refused(a, why)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    outdir = Path(a.outdir) if a.outdir else KMD / "out" / "glprobe_runs" / f"{stamp}_{a.host}_{a.mode}"
    exe = Path(a.exe).read_bytes()
    record = {"tool": "glprobe_run", "host": a.host, "port": a.port, "mode": a.mode, "started": stamp,
              "argv": sys.argv[1:], "env_asked": dict(parse_env(a.env)),
              "exe_md5": hashlib.md5(exe).hexdigest(), "exe_size": len(exe)}
    staged = stage_list(a)
    record["staged"] = {name: {"from": str(path), "md5": hashlib.md5(path.read_bytes()).hexdigest(),
                               "size": path.stat().st_size} for path, name in staged}
    # `list` loads no DLL, makes no window and no context: no gate, nothing to refuse
    touches_board = a.mode != "list"
    # 1. nothing else on the board or the screen
    procs = await ms.pids_of(box, list(GL_PROGRAMS)) if touches_board else []
    if procs is None:
        return refused(a, "PROCLIST did not answer - cannot tell whether a game holds the board")
    if procs:
        try:
            _, txt = await call_st(a, "PROCLIST", 30)
            names = sorted({p.get("name") for p in json.loads(txt)
                            if isinstance(p, dict) and str(p.get("name", "")).lower() in GL_PROGRAMS})
        except Exception:
            names = ["?"]
        return refused(a, f"a GL / Glide program is running on the box ({', '.join(names)}, pids "
                          f"{procs}) - close it first; glprobe never shares the board")
    # 2. the monitor, for the switch the context (or --full) makes
    w, h = (int(v) for v in a.res.lower().split("x"))
    if not touches_board:
        print("plan: glprobe list - the table only, no context, no switch", flush=True)
    elif a.test_bed:
        print("plan: test bed - no monitor gate (loopback only)", flush=True)
    elif a.no_switch_expected and not a.full:
        print("plan: windowed, --no-switch-expected: no monitor gate (the operator's claim that this "
              "ICD renders in a window)", flush=True)
    else:
        rng, calc, modes, why = await ms.fullscreen_gate(
            box, a.tool, [(w, h, a.bpp, not a.full)], a.monitor_info, a.i_have_checked_the_monitor)
        if why:
            return refused(a, why)
        print(f"plan: glprobe {a.mode} {'fullscreen' if a.full else 'windowed (a Glide ICD takes the screen)'}"
              f" at {modes[0]} (the highest refresh the driver lists there)  {ms.rates(calc, modes[0])}\n"
              f"  monitor {ms.describe(rng)}; {switches(a)} paced switches, budget {budget_s(a)} s",
              flush=True)
        record["gated_mode"] = modes[0]
    # 3. stage
    await call(a, f"MKDIR {DIR}")
    await call(a, rf"UPLOAD {DIR}\{IMAGE}", exe)
    # every DLL this run does not stage goes: the loader looks here before system32
    keep = {n.lower() for _, n in staged}
    record["removed_dlls"] = []
    for name, e in sorted((await dirlist(a, DIR) or {}).items()):
        if name.endswith(".dll") and name not in keep:
            st, _ = await call(a, rf"DELETE {DIR}\{e.get('name', name)}")
            record["removed_dlls"].append(e.get("name", name))
            print(f"  removed {DIR}\\{e.get('name', name)} (not staged by this run - it would shadow "
                  "system32)", flush=True)
    for path, name in staged:
        await call(a, rf"UPLOAD {DIR}\{name}", path.read_bytes())
    log, result, done = rf"{DIR}\{a.mode}.log", rf"{DIR}\{a.mode}.result", rf"{DIR}\done.txt"
    dump = rf"{DIR}\dump" if a.dump else None
    for f in (log, result, done, result + ".tmp"):
        try:
            await call(a, f"DELETE {f}")
        except Exception:
            pass
    if dump:
        old = await dirlist(a, dump)
        for name in (old or {}):
            if name.endswith(".gpd"):
                try:
                    await call(a, rf"DELETE {dump}\{name}")
                except Exception:
                    pass
    bat = rf"{DIR}\run.bat"
    await call(a, f"UPLOAD {bat}", launch_batch(a, lab_args(a, log, result, dump), done))
    spare = await ms.pids_of(box, [IMAGE])
    # 4. launch and wait for done.txt
    t0 = time.time()
    st, d = await call(a, f"LAUNCH {bat}")
    record["launch"] = d.decode("latin1", "replace").strip()[:200]
    finished, trouble = await wait_done(a, done, budget_s(a))
    if not finished:
        print(f"  glprobe did not finish in {budget_s(a)} s - asking it to close (WM_CLOSE, no /f)",
              flush=True)
        await call_st(a, f'EXEC cmd /c taskkill /im {IMAGE}', 60)
        finished, _ = await wait_done(a, done, CLOSE_GRACE_S + switches(a) * ms.switch_s(
            pace_s(a) or ms.PACE_FLOOR_S))
        trouble = "timed out; WM_CLOSE sent" + ("" if finished else " - STILL RUNNING")
        if not finished:
            left = await ms.pids_of(box, [IMAGE], spare)
            ms.banner("STILL RUNNING", f"glprobe.exe {left} did not end after WM_CLOSE. Not force-"
                      "killed: a hard kill skips the ICD's and Glide's DLL_PROCESS_DETACH. Look at the "
                      "box, or run again with --reap to pace-kill it by PID")
            if a.reap:
                record["cleanup"] = await ms.reap(box, [IMAGE], a.tool, pace_s(a) or ms.PACE_FLOOR_S,
                                                  spare=spare)
    record["seconds"] = round(time.time() - t0, 1)
    # 5. fetch
    rc_txt = await download(a, done)
    record["exit"] = rc_txt.decode("latin1", "replace").strip() if rc_txt else None
    raw = await download(a, result)
    text = (await download(a, log) or b"").decode("latin1", "replace")
    res = None
    if raw:
        try:
            res = json.loads(raw.decode("latin1", "replace"))
        except ValueError:
            res = {"error": "unparsable result file"}
    if res is None:
        for ln in text.splitlines():
            if ln.startswith("RESULT "):
                try:
                    res = json.loads(ln[7:])
                except ValueError:
                    res = {"error": "unparsable RESULT line", "raw": ln[:400]}
    if res is None:
        res = {"mode": a.mode, "error": "no RESULT", "log_tail": text.splitlines()[-12:]}
    if trouble:
        res["error"] = trouble + (f" (and: {res['error']})" if res.get("error") else "")
    halt = ms.lab_halt(res, text)
    if halt:
        res["halt"] = halt
        res["error"] = halt + (f" (and: {res['error']})" if res.get("error") else "")
    outdir.mkdir(parents=True, exist_ok=True)
    if dump and finished:
        record["dump_files"] = await fetch_dump(a, dump, outdir / "dump")
    nn = named_not_run(a, res)
    if nn:
        res["named_not_run"] = nn
    record["result"] = res
    (outdir / "result.json").write_text(json.dumps(record, indent=1))
    (outdir / f"{a.mode}.log").write_text(text)
    print("\n".join(summarize(res)))
    print(f"glprobe {a.mode}: pass {res.get('pass')} fail {res.get('fail')} approx {res.get('approx')} "
          f"skipped {res.get('skipped')} not_drawn {res.get('not_drawn')} info {res.get('info')} "
          f"ran {res.get('ran')}" + (f"  ERROR: {res['error']}" if res.get("error") else ""))
    if nn:
        print(f"  named with --tests and NOT RUN (skipped / not drawn): {', '.join(nn)}")
    print(f"saved: {outdir / 'result.json'}")
    if a.verbose:
        print(text)
    return exit_code(a, res)


async def wait_done(a, done, seconds):
    """(finished, trouble): poll the directory for done.txt - at least once, however
    short the wait"""
    name = done.rsplit("\\", 1)[1].lower()
    end = time.time() + seconds
    while True:
        await asyncio.sleep(POLL_S)
        listing = await dirlist(a, DIR)
        if listing and name in listing:
            return True, None
        if time.time() >= end:
            return False, f"no {name} after {int(seconds)} s"


async def fetch_dump(a, dump, dest):
    """every .gpd of the box's dump directory into dest; [names]"""
    dest.mkdir(parents=True, exist_ok=True)
    listing = await dirlist(a, dump) or {}
    got = []
    for name, e in sorted(listing.items()):
        if not name.endswith(".gpd"):
            continue
        data = await download(a, rf"{dump}\{e.get('name', name)}")
        if data is None:
            print(f"  dump: {name} not fetched", flush=True)
            continue
        (dest / e.get("name", name)).write_bytes(data)
        got.append(e.get("name", name))
    print(f"  dump: {len(got)} frame(s) in {dest}", flush=True)
    return got


def refused(a, why):
    ms.refuse(why)
    print(json.dumps({"mode": getattr(a, "mode", None), "error": f"REFUSED: {why}", "refused": True}))
    return 2


# ---- comparing two runs -----------------------------------------------------------------------
def load_run(path):
    """(the RESULT, the dump directory or None) of a saved run: the runner's result.json,
    a raw .result file, or a log with RESULT lines"""
    p = Path(path)
    txt = p.read_text(encoding="latin-1")
    try:
        j = json.loads(txt)
    except ValueError:
        j = None
        for ln in txt.splitlines():
            if ln.startswith("RESULT "):
                try:
                    j = json.loads(ln[7:])
                except ValueError:
                    pass
    if not isinstance(j, dict):
        raise ValueError(f"{path}: no RESULT in it")
    res = j.get("result") if isinstance(j.get("result"), dict) else j
    dump = p.parent / "dump"
    return res, (dump if dump.is_dir() else None)


def read_gpd(path):
    """(kind, w, h, bpp, bytes) of a glprobe dump file"""
    b = Path(path).read_bytes()
    if len(b) < 16 or b[:4] != b"GLPD":
        raise ValueError(f"{path}: not a glprobe dump")
    w, h = struct.unpack_from("<II", b, 4)
    kind, bpp = b[12], b[13]
    data = b[16:]
    if len(data) != w * h * bpp:
        raise ValueError(f"{path}: {len(data)} bytes of pixels, want {w * h * bpp}")
    return kind, w, h, bpp, data


def dump_crc(path):
    """the CRC-32 (zlib's, as glprobe writes into the RESULT) of a dump file's pixels"""
    try:
        return f"{zlib.crc32(read_gpd(path)[4]) & 0xffffffff:08x}"
    except (OSError, ValueError):
        return None


def pixel_diff(fa, fb):
    """{"pixels": n differing, "max": largest byte difference, "bbox": [x0, y0, x1, y1]}
    (y up, as glReadPixels) - depth frames compared as floats"""
    ka, w, h, bpp, da = read_gpd(fa)
    kb, wb, hb, bppb, db = read_gpd(fb)
    if (ka, w, h, bpp) != (kb, wb, hb, bppb):
        return {"error": "the two frames differ in kind or size"}
    n, mx, box = 0, 0, None
    for i in range(w * h):
        pa, pb = da[i * bpp:(i + 1) * bpp], db[i * bpp:(i + 1) * bpp]
        if pa == pb:
            continue
        n += 1
        if ka == 3:
            dv = abs(struct.unpack("<f", pa)[0] - struct.unpack("<f", pb)[0])
            mx = max(mx, dv)
        else:
            mx = max(mx, max(abs(x - y) for x, y in zip(pa, pb)))
        x, y = i % w, i // w
        box = [x, y, x, y] if box is None else [min(box[0], x), min(box[1], y), max(box[2], x),
                                                max(box[3], y)]
    return {"pixels": n, "max": mx, "bbox": box}


def diff_image(fa, fb, out):
    """a PNG beside B: the differing pixels white on the dimmed B frame (Pillow; skipped without)"""
    try:
        from PIL import Image
    except ImportError:
        return None
    ka, w, h, bpp, da = read_gpd(fa)
    _, _, _, _, db = read_gpd(fb)
    if ka != 1:
        return None
    img = Image.new("RGB", (w, h))
    px = img.load()
    for i in range(w * h):
        x, y = i % w, h - 1 - i // w
        a, b = da[i * 4:i * 4 + 3], db[i * 4:i * 4 + 3]
        px[x, y] = (255, 255, 255) if a != b else tuple(v // 3 for v in b)
    img.save(out)
    return str(out)


def compare(pa, pb, dump_a=None, dump_b=None, tests=None):
    """(identical, report lines)"""
    ra, da = load_run(pa)
    rb, db = load_run(pb)
    da = Path(dump_a) if dump_a else da
    db = Path(dump_b) if dump_b else db
    only = {t.strip() for t in tests.split(",")} if tests else None
    ta = {t["name"]: t for t in ra.get("tests", []) if isinstance(t, dict) and "name" in t}
    tb = {t["name"]: t for t in rb.get("tests", []) if isinstance(t, dict) and "name" in t}
    lines, same, frames_total, frames_diff = [], True, 0, 0
    for k in ("gl", "env", "pixel_format"):
        if ra.get(k) != rb.get(k):
            lines.append(f"note: {k} differs: A {json.dumps(ra.get(k))[:300]} | B {json.dumps(rb.get(k))[:300]}")
    names = [n for n in ta if n in tb and (only is None or n in only)]
    for n in sorted(set(ta) ^ set(tb)):
        if only is None or n in only:
            lines.append(f"{n}: only in {'A' if n in ta else 'B'}")
            same = False
    for n in names:
        a, b = ta[n], tb[n]
        fa, fb = a.get("frames") or [], b.get("frames") or []
        head = f"{n}: A {a.get('status')}, B {b.get('status')}"
        if a.get("status") != b.get("status"):
            same = False
            head += "  STATUS DIFFERS"
        if len(fa) != len(fb):
            same = False
            lines.append(f"{head}  frames A {len(fa)} B {len(fb)} - not the same run shape")
            continue
        diffs = []
        for i, (x, y) in enumerate(zip(fa, fb)):
            frames_total += 1
            if x.get("crc") == y.get("crc"):
                continue
            frames_diff += 1
            same = False
            d = {"frame": i, "kind": x.get("kind"), "label": x.get("label"), "crc_a": x.get("crc"),
                 "crc_b": y.get("crc")}
            if da and db and x.get("file") and y.get("file") and (da / x["file"]).is_file() \
                    and (db / y["file"]).is_file():
                for side, ddir, fr in (("A", da, x), ("B", db, y)):
                    if dump_crc(ddir / fr["file"]) != fr.get("crc"):
                        d[f"dump_{side}"] = "the dump file's CRC is not its RESULT's - not this run's frame"
                d.update(pixel_diff(da / x["file"], db / y["file"]))
                png = diff_image(da / x["file"], db / y["file"], db / (Path(y["file"]).stem + "_diff.png"))
                if png:
                    d["diff_png"] = png
            diffs.append(d)
        lines.append(f"{head}  {len(fa)} frame(s) " + ("IDENTICAL" if not diffs else
                                                       f"{len(diffs)} DIFFER"))
        for d in diffs:
            lines.append("    " + json.dumps(d))
    lines.append(f"compare: {frames_total - frames_diff}/{frames_total} frames identical"
                 + ("  - IDENTICAL" if same else "  - DIFFERENT"))
    return same, lines


# ---- main ------------------------------------------------------------------------------------------
def build_parser():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("host", nargs="?")
    ap.add_argument("mode", nargs="?", choices=("render", "perf", "info", "list"))
    ap.add_argument("--compare", nargs=2, metavar=("A", "B"),
                    help="compare two saved runs (result.json, a .result file or a log) - no box")
    ap.add_argument("--dump-a", help="--compare: A's dump directory (default: dump/ beside A)")
    ap.add_argument("--dump-b", help="--compare: B's dump directory (default: dump/ beside B)")
    ap.add_argument("--port", type=int, default=9898)
    ap.add_argument("--exe", default=str(KMD / "out" / "glprobe.exe"))
    ap.add_argument("--dll", help="glprobe loads this opengl32 replacement by name and uses its wgl*")
    ap.add_argument("--dll-file", help="upload this local file as --dll's name beside glprobe.exe")
    ap.add_argument("--stage", action="append", default=[], metavar="PATH[:NAME]",
                    help="upload a file beside glprobe.exe (a glide3x.dll the ICD should load, say); "
                         "every other .dll there is deleted first")
    ap.add_argument("--full", action="store_true", help="exclusive fullscreen at --res x --bpp")
    ap.add_argument("--res", default="640x480")
    ap.add_argument("--bpp", type=int, default=32)
    ap.add_argument("--pfd", help="the pixel format asked for: C,D,A,S bits")
    ap.add_argument("--tests", default="")
    ap.add_argument("--hide-ext", help="all, or a,b: tests needing them must skip")
    ap.add_argument("--frames", type=int)
    ap.add_argument("--fill", type=int)
    ap.add_argument("--tris", type=int)
    ap.add_argument("--env", action="append", default=[], metavar="NAME=VALUE",
                    help="set in glprobe's environment (repeatable; NAME= removes it)")
    ap.add_argument("--dump", action="store_true", help="fetch every read-back frame into <outdir>/dump")
    ap.add_argument("--outdir")
    ap.add_argument("--timeout", type=int, default=300, help="seconds of WORK (glprobe's --deadline)")
    ap.add_argument("--pace", type=int, metavar="MS", help="raise glprobe's switch floor (ms)")
    ap.add_argument("--tool", default=r"C:\vcr\vcrctl.exe", help="vcrctl.exe on the box")
    ap.add_argument("--test-bed", action="store_true", help="the loopback VM: no monitor gate")
    ap.add_argument("--no-switch-expected", action="store_true",
                    help="windowed on an ICD that switches no mode: no monitor gate (your claim)")
    ap.add_argument("--monitor-info", help="under another driver: a saved `vcrctl info` (mode_sweep)")
    ap.add_argument(ms.CHECKED_FLAG, action="store_true")
    ap.add_argument("--reap", action="store_true",
                    help="a glprobe STILL RUNNING after WM_CLOSE: pace-kill it by PID")
    ap.add_argument("-v", "--verbose", action="store_true")
    return ap


def main(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)
    if a.compare:
        same, lines = compare(a.compare[0], a.compare[1], a.dump_a, a.dump_b, a.tests or None)
        print("\n".join(lines))
        return 0 if same else 1
    if not a.host or not a.mode:
        ap.error("HOST and MODE (or --compare A B)")
    return asyncio.run(run_box(a))


if __name__ == "__main__":
    sys.exit(main())
