#!/usr/bin/env python3
"""hlbatch.py - a batch of hlrun.py cells on .243's Voodoo 2 (Voodoo 2 lane; the design is
results/hl1222/DESIGN.md section 6).

A cell is "[W]<arm>.<cond>[@WxH]", or "S<arm>" (a shot run), or "dproof" (the -d3d device
proof of section 3.3):

    arms   a  the tree's own 3dfxgl.dll (MiniGL 1.45) over SYSTEM's Glide (3dfx 3.02.02)
           b  MiniGL 1.48 staged as mgl148.dll, over SYSTEM's Glide
           x  M* (--mstar a|b) over SYSTEM's Glide
           c  M* over our Glide (out/glide2x_v2.dll staged in the root), traced
           v  the winner (--winner a|b|c|x)
           d  -d3d            e  -soft
    conds  ro  renderer only: -nosound, plus FX_GLIDE_SWAPINTERVAL=0 on a Glide arm
           ap  as played: sound and vsync as the staged launcher leaves them
    W      an untimed warm-up: polls from the launch, and its launch-to-frames-line time x 1.15
           becomes the quiet window of every later cell of that arm and mode (x --ap-factor more
           for an as-played cell: vsync and sound make it slower). An arm with no warm-up of its
           own takes the longest window known at its mode; a timed cell whose polls still landed
           in the demo raises its arm's window for the cells after it and is marked tainted

What it adds to hlrun.py: the hold on the box refreshed before every cell (one holder, so it is
one hold), GAMESYNC checked idle before every cell, RETRO_CHAT.EXE stopped once for the batch and
started again at the end, and a stop at the first cell that ends with a kill, a dialog, an error
or a restore that did not finish. batch.json and batch.csv sit beside the runs.

    python3 voodoo-cleanroom/voodoo2/hlbatch.py --tag h1 --cells "Wa.ro We.ro a.ro b.ro e.ro ..."
"""
import argparse
import asyncio
import csv
import datetime
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, REPO)
from client.retro_protocol import RetroConnection  # noqa: E402

SECRET = "retro-agent-secret"
OUT_ROOT = os.path.join(HERE, "results", "hl1222")
MGL148 = os.path.join(HERE, "out", "minigl", "mgl148.dll")
OUR_GLIDE = os.path.join(HERE, "out", "glide2x_v2.dll")
DEMO = os.path.expanduser("~/.retro-fleet/v2-evidence/hl1222/v2hl1.dem")
DEMO_MD5 = "70d6dba4cc23b838dd9a6311016fb45e"
SHOT_FRAMES = (120, 180, 360, 420, 540, 600, 720, 900)
CELL_RE = re.compile(r"^(W?)([abxcvde])\.(ro|ap)(?:@(\d{3,4}x\d{3,4}))?$")


def shot_list(frames=SHOT_FRAMES):
    """each frame with its neighbours (n-1, n, n+1): a MiniGL that keeps three buffers shows a
    front buffer one swap further back, and q1shots matches n against n-1..n+1"""
    out = set()
    for f in frames:
        out.update((f - 1, f, f + 1))
    return sorted(out)


def arm_args(arm, mstar, winner):
    """hlrun.py options for an arm (v and x resolve through --winner / --mstar)"""
    if arm == "v":
        arm = winner
    if arm == "x":
        arm = mstar
    if arm == "a":
        return ["--renderer", "gl"], False
    if arm == "b":
        return ["--renderer", "gl", "--gl-driver", "mgl148", "--gl-dll", MGL148], False
    if arm == "c":
        base, _ = arm_args(mstar, mstar, winner)
        return base + ["--dll", OUR_GLIDE], True
    if arm == "d":
        return ["--renderer", "d3d"], False
    if arm == "e":
        return ["--renderer", "soft"], False
    raise ValueError("unknown arm %r" % arm)


def parse_cell(cell, mstar, winner):
    """(label, args, timed, glide_arm, key) for one cell; key names its quiet window"""
    if cell == "dproof":
        args = ["--renderer", "d3d", "--nosound", "--read-quake-key", "--displaycfg",
                "--screenshot-at", "90,180,300", "--timeout", "1500"]
        return "dproof", args, False, False, ("d", "640x480")
    if cell.startswith("S"):
        arm, _, mode = cell[1:].partition("@")
        mode = mode or "640x480"
        a, ours = arm_args(arm, mstar, winner)
        args = a + ["--nosound", "--mode", mode + "x16", "--shots-at", ",".join(map(str, shot_list()))]
        if a[1] == "gl":
            args += ["--env", "FX_GLIDE_SWAPINTERVAL=0"]
        return "S" + arm + ("" if mode == "640x480" else "_" + mode), args, False, a[1] == "gl", (arm, mode)
    m = CELL_RE.match(cell)
    if not m:
        raise ValueError("a cell is [W]<arm>.<ro|ap>[@WxH], S<arm> or dproof, not %r" % cell)
    warm, arm, cond, mode = m.group(1), m.group(2), m.group(3), m.group(4) or "640x480"
    a, ours = arm_args(arm, mstar, winner)
    args = list(a) + ["--mode", mode + "x16", "--condition", cond, "--arm", arm]
    gl = a[1] == "gl"
    if cond == "ro":
        args.append("--nosound")
        if gl:
            args += ["--env", "FX_GLIDE_SWAPINTERVAL=0"]
    label = "%s%s_%s%s" % ("W" if warm else "", arm, cond, "" if mode == "640x480" else "_" + mode)
    return label, args, not warm, gl, (arm, mode)


async def agent(host, port, *cmds):
    c = RetroConnection(host, port)
    await c.connect(SECRET, timeout=15.0)
    out = []
    try:
        for cmd in cmds:
            st, d = await c.send_command(cmd, timeout=60)
            out.append((st, d.decode("latin-1", "replace")))
    finally:
        try:
            await c.close()
        except Exception:  # noqa: BLE001
            pass
    return out


def hold(ip, minutes, why):
    r = subprocess.run([sys.executable, os.path.join(REPO, "scripts", "fleet", "deployhold.py"), "hold", ip,
                        str(minutes), why], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise SystemExit("the hold on %s could not be refreshed: %s" % (ip, (r.stdout + r.stderr)[-300:]))
    return r.stdout.strip()


def quiet_for(quiet, key, label, ap_factor):
    """the quiet window for one cell: 0 for a warm-up and the proof run (they poll from the
    launch), the arm's own window, else the longest known at that mode; x ap_factor as played"""
    if label.startswith("W") or label == "dproof":
        return 0.0
    q = quiet.get(key) or max([v for (arm, mode), v in quiet.items() if mode == key[1]] or [0.0])
    return q * (ap_factor if "_ap" in label else 1.0)


def stop_reason(res, timed):
    """why the batch must stop after this cell, or None"""
    for k in ("killed", "restore_error", "finally_error", "error"):
        if res.get(k):
            return "%s: %s" % (k, res[k])
    f = res.get("fault")
    if f is not None:
        # a fault dialog closed with its own button after a finished demo is recorded and the
        # batch goes on; anything less is left for a person
        if not f.get("hl_exited"):
            return "a dialog was left up: %s" % (f.get("what") or f.get("title"))
        if res.get("renderer") == "gl" and not str(res.get("glreset", "")).startswith("OK"):
            # a Glide game that did not shut down: the passthrough must be handed back first
            return "after the fault, glreset9x said %r" % res.get("glreset")
    if res.get("dialogs_after"):
        return "a dialog after the run: %r" % res["dialogs_after"]
    if res.get("root_dlls_after"):
        return "the root holds %s after the run" % res["root_dlls_after"]
    if timed and res.get("fps") is None:
        return "a timed cell without a frames line"
    return None


async def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="192.168.1.243")
    ap.add_argument("--port", type=int, default=9898)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--cells", required=True, help="space-separated cells")
    ap.add_argument("--mstar", default="b", choices=("a", "b"))
    ap.add_argument("--winner", default="b", choices=("a", "b", "c", "x"))
    ap.add_argument("--quiet", action="append", default=[], metavar="ARM[@WxH]=SECONDS",
                    help="a quiet window carried over from an earlier batch's warm-up")
    ap.add_argument("--hold-minutes", type=int, default=240)
    ap.add_argument("--why", default="hl1222 Half-Life Voodoo 2 matrix")
    ap.add_argument("--pause", type=int, default=10, help="seconds between cells")
    ap.add_argument("--quiet-factor", type=float, default=1.15, help="warm-up time x this = the quiet window")
    ap.add_argument("--ap-factor", type=float, default=1.4, help="an as-played cell's window x this")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--hlrun-arg", action="append", default=[], metavar="ARG",
                    help="passed to every hlrun.py call (the XP VM: --game-dir=..., --windowed, --shell=...)")
    a = ap.parse_args(argv)

    cells = [parse_cell(c, a.mstar, a.winner) for c in a.cells.split()]
    quiet = {}
    for q in a.quiet:
        k, v = q.split("=")
        arm, _, mode = k.partition("@")
        quiet[(arm, mode or "640x480")] = float(v)
    if a.dry:
        for label, args, timed, gl, key in cells:
            print(label, "timed" if timed else "untimed", " ".join(args))
        return 0

    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    bdir = os.path.join(OUT_ROOT, "batch_%s_%s" % (stamp, a.tag))
    os.makedirs(bdir, exist_ok=True)
    rows, chat_stopped, stopped = [], False, None
    batch = {"tag": a.tag, "when": stamp, "host": a.host, "cells": a.cells, "mstar": a.mstar,
             "winner": a.winner, "demo_md5": DEMO_MD5, "rows": rows}
    try:
        # RETRO_CHAT.EXE off for the whole batch (hlrun.py then neither stops nor starts it per cell)
        st = await agent(a.host, a.port, "PROCLIST")
        for p in json.loads(st[0][1]):
            if p["name"].split("\\")[-1].upper() == "RETRO_CHAT.EXE":
                await agent(a.host, a.port, "PROCKILL %d" % p["pid"])
                chat_stopped = True
        batch["retro_chat_stopped"] = chat_stopped
        for i, (label, args, timed, gl, key) in enumerate(cells, 1):
            print("[%s] cell %d/%d %s: %s" % (time.strftime("%H:%M:%S"), i, len(cells), label,
                                              hold(a.host, a.hold_minutes, a.why)), flush=True)
            gs = await agent(a.host, a.port, "GAMESYNC STATUS")
            gtxt = gs[0][1]
            if re.search(r'"state"\s*:\s*"(sizing|copying)"', gtxt):
                stopped = "GAMESYNC is running on the box: %s" % gtxt[:200]
                break
            q = quiet_for(quiet, key, label, a.ap_factor)
            cmd = [sys.executable, os.path.join(HERE, "hlrun.py"), "--host", a.host, "--port", str(a.port),
                   "--hl-demo", DEMO, "--demo-md5", DEMO_MD5, "--out-root", bdir, "--label", label,
                   "--quiet-for", "%.0f" % q] + args + a.hlrun_arg
            t = time.time()
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
            with open(os.path.join(bdir, "%02d_%s.out" % (i, label)), "w") as f:
                f.write(r.stdout + "\n--- stderr ---\n" + r.stderr)
            m = re.search(r"^results: (.+)$", r.stdout, re.M)
            if not m:
                stopped = "cell %s wrote no results (rc %d): %s" % (label, r.returncode, r.stderr[-400:])
                break
            rdir = m.group(1).strip()
            res = json.load(open(os.path.join(rdir, "results.json")))
            pdd = res.get("polls_during_demo") or 0
            row = {"n": i, "cell": label, "timed": timed, "dir": os.path.relpath(rdir, OUT_ROOT),
                   "tainted": bool(timed and pdd),
                   "fps": res.get("fps"), "frames": res.get("frames"), "seconds": res.get("seconds"),
                   "renderer": res.get("renderer"), "gl_renderer": res.get("gl_renderer"),
                   "minigl_md5": (res.get("minigl") or {}).get("md5"), "engine_dll": res.get("engine_dll"),
                   "quiet_for": q, "seen_s": res.get("frames_line_seen_s"),
                   "polls_during_demo": res.get("polls_during_demo"), "quit": res.get("quit"),
                   "wall_s": round(time.time() - t), "unverified": res.get("unverified"),
                   "fault": (res.get("fault") or {}).get("summary") if res.get("fault") else None,
                   "glreset": res.get("glreset")}
            rows.append(row)
            print("   -> fps %s frames %s seen %ss quit %r unverified %s" % (
                row["fps"], row["frames"], row["seen_s"], row["quit"], len(row["unverified"] or [])), flush=True)
            seen = res.get("frames_line_seen_s")
            if label.startswith("W") and seen:
                quiet[key] = round(seen * a.quiet_factor / (a.ap_factor if "_ap" in label else 1.0))
                print("   quiet window for %s: %ss" % ("@".join(key), quiet[key]), flush=True)
            elif timed and pdd and seen:
                base = round(seen * a.quiet_factor / (a.ap_factor if "_ap" in label else 1.0))
                if base > quiet.get(key, 0):
                    quiet[key] = base
                    print("   !!! %d poll(s) landed in the demo - tainted; window for %s raised to %ss"
                          % (pdd, "@".join(key), base), flush=True)
            why = stop_reason(res, timed)
            if why:
                stopped = "%s: %s" % (label, why)
                break
            await asyncio.sleep(a.pause)
    finally:
        if chat_stopped:
            try:
                await asyncio.sleep(3)
                await agent(a.host, a.port, r"LAUNCH C:\RETRO_AGENT\retro_chat.exe")
                batch["retro_chat_relaunched"] = True
            except Exception as e:  # noqa: BLE001
                batch["retro_chat_relaunch_error"] = str(e)[:200]
        batch["stopped"] = stopped
        batch["quiet"] = {"@".join(k): v for k, v in quiet.items()}
        with open(os.path.join(bdir, "batch.json"), "w") as f:
            json.dump(batch, f, indent=2)
        with open(os.path.join(bdir, "batch.csv"), "w", newline="") as f:
            w = csv.writer(f)
            cols = ("n", "cell", "timed", "tainted", "fps", "frames", "seconds", "gl_renderer", "minigl_md5",
                    "engine_dll", "quiet_for", "seen_s", "polls_during_demo", "quit", "dir")
            w.writerow(cols)
            for r in rows:
                w.writerow([r.get(k) for k in cols])
    print("batch:", bdir, "STOPPED: " + stopped if stopped else "complete")
    return 1 if stopped else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
