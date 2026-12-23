#!/usr/bin/env python3
r"""putback.py - what the icd0105_rtcs step makes sure of around its put-back of .124 (clean-room lane, V5 6000
on vcr-kmd; written 2026-12-23 after review). The put-back swaps the ICD back and deletes the Glide copies
beside the games: under a running game it would swap files the game holds, and the hold released after it
would hand a busy box to autodeploy. TSE's settings are the player's: the bench puts them back after each
run (SeriousSam.cleanup), but not after a run it could not close, nor after a round that was killed.

    putback.py local <stepdir> [--wait S]      THIS HOST: a v56k_aa_round.py or v56k_bench.py of this step still
                                               running (one with an argument inside <stepdir> - a round ended
                                               by a signal can leave its bench behind)? Waits up to S s (900)
    putback.py running [--host H]              the box: a game (v56k_aa_round.GLIDE_APPS, doom3.exe,
                                               maxpayne.exe) or a tool (vcrctl.exe, glideprobe.exe) running?
    putback.py close [--host H] [--wait S]     the box: WM_CLOSE to every game running - taskkill WITHOUT /f,
                                               never PROCKILL - then PROCLIST every 5 s for S s (120). A tool is
                                               never closed: one still running may be stuck in the kernel
    putback.py tse save <file> [--host H]      the box: Serious Sam TSE's Scripts\PersistentSymbols.ini as the
                                               step finds it -> <file>, and <file>.json (present or absent, md5,
                                               and whether the bench's own files of the title were there)
    putback.py tse check <file> [--host H]     the box: that file as it was - put back (UPLOAD, read back) when
                                               it differs, removed again (proven gone) when it was absent; a
                                               bench file the step left is removed (proven gone). Nothing is
                                               touched while SeriousSam.exe runs
    putback.py --plan                          what each asks the box; no connection

Exit status: 0 nothing running / as found. 1 still running (local; running and close: a game) / NOT put back
(tse check). 2 could not ask (the agent did not answer; PROCLIST or a read failed). 3 only a tool runs
(running, close) / SeriousSam.exe runs and nothing was touched (tse check). 4 tse save: the record is there
already (an earlier run's evidence, not overwritten).
"""
import argparse
import asyncio
import hashlib
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True                  # nothing lands here, in scripts/benchmarks or in tools/
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import snap  # noqa: E402 - MORE_GAMES, TOOLS, running_of, load_round_module: ONE list of what counts

SCRIPTS = ("v56k_aa_round.py", "v56k_bench.py")
TSE_CELLS = ("cells_b1_tse.json", "cells_b2_tse.json")
POLL_S = 5


def md5(b):
    return hashlib.md5(b).hexdigest()


# ------------------------------------------------------------------------------------------ this host
def step_procs(stepdir, proc_root="/proc", me=None):
    """[(pid, argv)] of this host's processes running v56k_aa_round.py or v56k_bench.py (in argv[0..2]) with an
    argument - or a --name=value's value - inside stepdir, made absolute against the process's own working
    directory (one whose working directory cannot be read counts by its absolute arguments only). A process
    gone between the listing and the read is skipped."""
    step = os.path.realpath(stepdir)
    me = os.getpid() if me is None else me
    out = []
    try:
        pids = sorted(int(n) for n in os.listdir(proc_root) if n.isdigit())
    except OSError:
        return out
    for pid in pids:
        if pid == me:
            continue
        base = os.path.join(proc_root, str(pid))
        try:
            with open(os.path.join(base, "cmdline"), "rb") as f:
                raw = f.read()
        except OSError:
            continue
        argv = [x.decode("utf-8", "replace") for x in raw.split(b"\0") if x]
        if not any(os.path.basename(x) in SCRIPTS for x in argv[:3]):
            continue
        try:
            cwd = os.readlink(os.path.join(base, "cwd"))
        except OSError:
            cwd = None
        for x in argv[1:]:
            v = x.split("=", 1)[1] if x.startswith("--") and "=" in x else x
            if not v:
                continue
            if not os.path.isabs(v):
                if cwd is None:
                    continue
                v = os.path.join(cwd, v)
            p = os.path.realpath(v)
            if p == step or p.startswith(step + os.sep):
                out.append((pid, argv))
                break
    return out


def cmd_local(a):
    end = time.monotonic() + a.wait
    said = False
    while True:
        found = step_procs(a.stepdir, a.proc_root)
        if not found:
            print(f"LOCAL: no v56k_aa_round.py or v56k_bench.py of {a.stepdir} runs on this host"
                  + (" any more" if said else ""))
            return 0
        if not said:
            for pid, argv in found:
                print(f"LOCAL: pid {pid} still running: {' '.join(argv)[:300]}")
            print(f"LOCAL: waiting up to {a.wait:.0f} s for it to end by itself (nothing is killed)")
            said = True
        left = end - time.monotonic()
        if left <= 0:
            print(f"LOCAL: !!! still running after {a.wait:.0f} s: pid {', '.join(str(p) for p, _ in found)} - it may "
                  f"still talk to the box, so the box is NOT put back under it")
            return 1
        time.sleep(min(a.poll, left))


# ------------------------------------------------------------------------------------------ the box
async def ask_procs(host, ar):
    st, d = await ar.cmd(host, "PROCLIST", 60)
    if st == ar.RESP_ERROR:
        raise RuntimeError(d.decode("latin-1", "replace").strip()[:200])
    return json.loads(d.decode("latin-1", "replace"))


async def cmd_running(a, ar):
    try:
        games, tools = snap.running_of(await ask_procs(a.host, ar), ar)
    except Exception as e:                    # noqa: BLE001 - any failure: we cannot say what runs
        print(f"RUNNING: !!! PROCLIST could not be read on {a.host} ({type(e).__name__}: {e}) - cannot say what runs")
        return 2
    if games:
        print(f"RUNNING: {', '.join(games + tools)} on {a.host}")
        return 1
    if tools:
        print(f"RUNNING: {', '.join(tools)} on {a.host} - a vcr-kmd tool left running may be stuck in the kernel")
        return 3
    print(f"RUNNING: no game and no vcr-kmd tool on {a.host}")
    return 0


async def cmd_close(a, ar):
    try:
        games, tools = snap.running_of(await ask_procs(a.host, ar), ar)
    except Exception as e:                    # noqa: BLE001
        print(f"CLOSE: !!! PROCLIST could not be read on {a.host} ({type(e).__name__}: {e}) - nothing closed")
        return 2
    if not games:
        print(f"CLOSE: no game runs on {a.host}" + (f"; {', '.join(tools)} runs (a tool: never closed - it may be "
                                                     f"stuck in the kernel)" if tools else ""))
        return 3 if tools else 0
    print(f"CLOSE: {', '.join(games)} running on {a.host} - WM_CLOSE (taskkill without /f), then up to {a.wait:.0f} s")
    for g in games:
        try:
            out = await ar.text(a.host, f'EXEC cmd /c taskkill /im "{g}" 2>nul', 60)
            print(f'CLOSE: taskkill /im "{g}": {" ".join(out.split())[:200] or "(no output)"}')
        except Exception as e:                # noqa: BLE001 - the PROCLIST below decides
            print(f'CLOSE: taskkill /im "{g}" was not answered ({type(e).__name__}: {e})')
    end = time.monotonic() + a.wait
    while True:
        await asyncio.sleep(max(0.0, min(a.poll, end - time.monotonic())))
        err = None
        try:
            games, tools = snap.running_of(await ask_procs(a.host, ar), ar)
        except Exception as e:                # noqa: BLE001
            err = e
        if err is None and not games:
            print(f"CLOSE: every game ended after the WM_CLOSE" + (f"; {', '.join(tools)} still runs (a tool: never "
                                                                    f"closed)" if tools else ""))
            return 3 if tools else 0
        if time.monotonic() >= end:
            if err is not None:
                print(f"CLOSE: !!! PROCLIST could not be read after the WM_CLOSE ({type(err).__name__}: {err})")
                return 2
            print(f"CLOSE: !!! {', '.join(games)} still running {a.wait:.0f} s after WM_CLOSE - NOT forced (a forced "
                  f"kill is what this step is measuring the cost of)")
            return 1


def tse_title():
    """(title spec, PersistentSymbols.ini, {name: bench file}, process) of the step's TSE cells, from
    v56k_bench's own SeriousSam: one title in both cells files, or SystemExit"""
    snap.load_round_module()
    import v56k_bench as vb                   # noqa: E402 - beside v56k_aa_round; its constructors set attributes only
    specs = {c[1] for f in TSE_CELLS for c in json.loads((HERE / f).read_text()) if c[1].startswith("serioussam")}
    if len(specs) != 1:
        raise SystemExit(f"putback.py: the TSE cells name {sorted(specs)}, not one title")
    spec = specs.pop()
    tid, _, api = spec.partition(":")
    t = vb.TITLES[tid](api) if api else vb.TITLES[tid]()
    if not isinstance(t, vb.SeriousSam):
        raise SystemExit(f"putback.py: {spec} is not a SeriousSam title")
    bench = {"cfg": t.cfg, "bat": t.bat}
    if t.demo_copy:
        bench["demo"] = t.demo_copy
    return spec, t.persist, bench, t.proc


async def cmd_tse_save(a, ar):
    f = Path(a.file)
    rp = f.with_name(f.name + ".json")
    if f.exists() or rp.exists():
        print(f"TSE SAVE: {f} or {rp.name} is there already - an earlier run's evidence; not overwritten")
        return 4
    spec, persist, bench, _ = tse_title()
    state, data = await ar.probe_file(a.host, persist)
    if state == "unknown":
        print(f"TSE SAVE: !!! {persist} could not be read ({data}) - nothing recorded")
        return 2
    rec = {"title": spec, "host": a.host, "saved": datetime.now().isoformat(timespec="seconds"),
           "persist": {"path": persist, "state": state}, "bench_files": {}}
    if state == "present":
        rec["persist"].update(md5=md5(data), bytes=len(data))
    for k, p in bench.items():
        st, why = await ar.probe_file(a.host, p)
        if st == "unknown":
            print(f"TSE SAVE: !!! {p} could not be read ({why}) - nothing recorded")
            return 2
        rec["bench_files"][k] = {"path": p, "state": st}
    if state == "present":
        f.write_bytes(data)
    rp.write_text(json.dumps(rec, indent=1) + "\n")
    print(f"TSE SAVE: {persist} {state}" + (f", {len(data)} B md5 {md5(data)[:8]} -> {f.name}" if data else "")
          + "; " + ", ".join(f"{leaf(v['path'])} {v['state']}" for v in rec["bench_files"].values()))
    return 0


def leaf(p):
    """the last part of a Windows path, for the messages"""
    return p.rsplit("\\", 1)[-1]


async def cmd_tse_check(a, ar):
    f = Path(a.file)
    rp = f.with_name(f.name + ".json")
    try:
        rec = json.loads(rp.read_text())
        pr = rec["persist"]
        path, was = pr["path"], pr["state"]
        saved = f.read_bytes() if was == "present" else None
    except (OSError, ValueError, KeyError) as e:
        print(f"TSE CHECK: !!! no usable record {rp} ({type(e).__name__}: {e}) - TSE's settings cannot be checked")
        return 2
    _, _, _, proc = tse_title()
    try:
        names = {str(p.get("name", "")).lower() for p in await ask_procs(a.host, ar)}
    except Exception as e:                    # noqa: BLE001
        print(f"TSE CHECK: !!! PROCLIST could not be read ({type(e).__name__}: {e}) - nothing touched")
        return 2
    if proc.lower() in names:
        print(f"TSE CHECK: !!! {proc} is running - nothing touched")
        return 3
    bad = unknown = False
    state, now = await ar.probe_file(a.host, path)
    if state == "unknown":
        print(f"TSE CHECK: !!! {path} could not be read ({now})")
        unknown = True
    elif was == "present":
        if md5(saved) != pr.get("md5"):
            print(f"TSE CHECK: !!! {f.name} is not the copy recorded ({md5(saved)[:8]}, recorded "
                  f"{str(pr.get('md5'))[:8]}) - {path} NOT put back")
            bad = True
        elif state == "present" and md5(now) == pr["md5"]:
            print(f"TSE CHECK: {leaf(path)} as found ({len(now)} B, md5 {pr['md5'][:8]})")
        else:
            print(f"TSE CHECK: {leaf(path)} is " + (f"md5 {md5(now)[:8]}" if state == "present" else "absent")
                  + f", the step found md5 {pr['md5'][:8]} - putting it back")
            try:
                st, d = await ar.cmd(a.host, f"UPLOAD {path}", 120, payload=saved)
                sent = st != ar.RESP_ERROR
            except Exception as e:            # noqa: BLE001 - the read-back decides
                sent, d = False, str(e).encode()
            st2, back = await ar.probe_file(a.host, path)
            if st2 == "present" and md5(back) == pr["md5"]:
                print(f"TSE CHECK: {leaf(path)} put back ({len(back)} B, read back)")
            else:
                print(f"TSE CHECK: !!! {path} NOT put back (UPLOAD {'answered' if sent else 'failed'}; read back "
                      f"{st2}) - the player's TSE settings may be the bench's")
                bad = True
    elif state == "present":
        if await ar.delete_file(a.host, path):
            print(f"TSE CHECK: {leaf(path)} removed again (absent when the step started; proven gone)")
        else:
            print(f"TSE CHECK: !!! {path} was absent when the step started and could NOT be removed")
            bad = True
    else:
        print(f"TSE CHECK: {leaf(path)} absent, as found")
    for k, b in rec.get("bench_files", {}).items():
        if b.get("state") != "absent":
            continue                          # there before the step: not the step's to remove
        st, why = await ar.probe_file(a.host, b["path"])
        if st == "absent":
            continue
        if st == "unknown":
            print(f"TSE CHECK: !!! {b['path']} could not be read ({why})")
            unknown = True
        elif await ar.delete_file(a.host, b["path"]):
            print(f"TSE CHECK: {leaf(b['path'])} left by the bench - removed (proven gone)")
        else:
            print(f"TSE CHECK: !!! {b['path']} left by the bench could NOT be removed")
            bad = True
    return 1 if bad else 2 if unknown else 0


def plan_lines():
    spec, persist, bench, proc = tse_title()
    files = ", ".join(bench.values())
    return [f"local <stepdir>: this host's /proc only - a {' or '.join(SCRIPTS)} with an argument inside <stepdir>",
            f"running: PROCLIST (games: v56k_aa_round.GLIDE_APPS + {' '.join(snap.MORE_GAMES)}; "
            f"tools: {' '.join(snap.TOOLS)})",
            'close: PROCLIST; EXEC cmd /c taskkill /im "<game>" 2>nul per game (no /f, no PROCKILL); PROCLIST every '
            f'{POLL_S} s',
            f"tse save ({spec}): DOWNLOAD {persist}; DOWNLOAD {files} (present or absent)",
            f"tse check: PROCLIST ({proc} running: nothing touched); DOWNLOAD {persist}; when it differs UPLOAD it "
            f"and DOWNLOAD it back, when it was absent EXEC cmd /c del + DOWNLOAD (proven gone); the same delete for "
            f"a bench file the step left ({files})"]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--plan", action="store_true", help="what each subcommand asks; no connection")
    sub = ap.add_subparsers(dest="what")
    lo = sub.add_parser("local")
    lo.add_argument("stepdir")
    lo.add_argument("--wait", type=float, default=900)
    lo.add_argument("--poll", type=float, default=POLL_S)
    lo.add_argument("--proc-root", default="/proc")
    for name in ("running", "close"):
        p = sub.add_parser(name)
        p.add_argument("--host", default="192.168.1.124")
        if name == "close":
            p.add_argument("--wait", type=float, default=120)
            p.add_argument("--poll", type=float, default=POLL_S)
    ts = sub.add_parser("tse")
    ts.add_argument("op", choices=("save", "check"))
    ts.add_argument("file")
    ts.add_argument("--host", default="192.168.1.124")
    a = ap.parse_args(argv)
    if a.plan:
        for line in plan_lines():
            print("PUTBACK PLAN:", line)
        return 0
    if a.what is None:
        ap.error("a subcommand (local, running, close, tse) or --plan")
    if a.what == "local":
        return cmd_local(a)
    ar = snap.load_round_module()
    if a.what == "running":
        return asyncio.run(cmd_running(a, ar))
    if a.what == "close":
        return asyncio.run(cmd_close(a, ar))
    return asyncio.run(cmd_tse_save(a, ar) if a.op == "save" else cmd_tse_check(a, ar))


if __name__ == "__main__":
    sys.exit(main())
