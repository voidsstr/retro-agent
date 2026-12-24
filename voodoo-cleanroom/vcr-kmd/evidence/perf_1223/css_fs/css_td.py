#!/usr/bin/env python3
"""css_td.py - Counter-Strike: Source v34 timedemo on .124 (vcr-kmd D3D HAL), 2026-12-23.

A repeatable Direct3D scene for HAL transport A/Bs: record one de_dust2 bot match as a demo,
then play it back with the engine's own `+timedemoquit`, which renders every recorded frame as
fast as it can, prints "N frames S seconds F fps V fps variability" and quits by itself (both
strings are in the staged bin/engine.dll).

    css_td.py record --name fsab_d2b --secs 75 --out <dir>
    css_td.py play   --name fsab_d2b --tag A1 --out <dir> [--shots]

record: the css_v5 bot-match launch (+map de_dust2 +bot_quota 6, spectator in-eye, the MOTD
        closed by its OK button), then `record <name>`, --secs seconds, `stop`, `exit`.
play:   DELETEs cstrike\\console.log, launches -condebug +timedemoquit <name>, waits for
        hl2.exe to leave (bounded), DOWNLOADs console.log and parses the timedemo line.
        --shots takes two GDI frames while it plays (use it on a warm-up run only: a capture
        costs the game CPU).
One agent connection per call, closed gracefully (css_v5/css_bots.py's helpers). Keys only
while hl2.exe owns the foreground. A game still running at the bound is closed through its
console, then WM_CLOSE by PID, then a forced kill by PID - never by image name. An hl2.exe that
already runs before the launch is not this run's - someone else's CS:S, or an earlier run's that
was not closed - so record and play REFUSE (RuntimeError) before they delete, upload or launch
anything: nothing is typed into it and nothing closes it (2026-12-23 review: play collected every
hl2.exe it saw and closed it at the bound, a person's game included). No
vcrctl/vcrlog while hl2.exe exists (the .124 D3D rule): the caller reads the ring after.
"""
import argparse
import asyncio
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "css_v5"))
import css_bots as cb  # noqa: E402  (HOST, TREE, call, text, hl2_pids, winlist, shot, keys, log)

TD_RE = re.compile(r"(\d+) frames\s+([\d.]+) seconds\s+([\d.]+) fps\s+([\d.]+) fps variability")
CONSOLE = cb.TREE + r"\cstrike\console.log"


def base_args(a):
    return (f"-game cstrike -novid -fullscreen -w {a.w} -h {a.h} -freq {a.hz} -condebug "
            f"+sv_lan 1 +cl_showfps 0")


async def none_running(what):
    """before a launch: refuse while any hl2.exe runs (a failed PROCLIST raises, it never reads as none)"""
    pre = await cb.hl2_pids()
    if pre:
        raise RuntimeError(f"{what}: hl2.exe already runs (pid {', '.join(map(str, sorted(pre)))}) - not "
                           f"launched, nothing typed into it or closed: someone else's CS:S, or an earlier "
                           f"run's that was not closed")


async def dialogs(skip):
    wl = await cb.winlist()
    return [(w.get("title"), w.get("pid")) for w in (wl.get("windows") or [])
            if w.get("class") == "#32770" and w.get("hwnd") not in skip]


async def launch(name, args, out):
    wl = await cb.winlist()
    if ((wl.get("foreground") or {}).get("class")) == "WindowsScreenSaverClass":
        await cb.text("UIKEY SHIFT")
        await asyncio.sleep(3)
    skip = {w.get("hwnd") for w in (wl.get("windows") or []) if w.get("class") == "#32770"}
    bat = "\r\n".join(["@echo off", f'cd /d "{cb.TREE}"', f'start "" hl2.exe {args}', "exit", ""])
    (out / f"{name}.bat").write_text(bat)
    wrap = rf"C:\vcr\onbox\{name}.bat"
    await cb.text(r"MKDIR C:\vcr\onbox")
    await cb.call(f"UPLOAD {wrap}", payload=bat.encode("latin1"))
    reply = (await cb.text(f"LAUNCH {wrap}")).strip()
    cb.log(f"launched {name}: {reply[:90]}")
    return skip, reply


async def close_game(pids, rec):
    """console exit, then WM_CLOSE by PID, then a forced kill by PID."""
    rec["exit_keys_sent"] = await cb.keys(["TILDE", "TEXT:exit", "RETURN"], pids)
    for _ in range(10):
        await asyncio.sleep(4)
        if not (await cb.hl2_pids()) & pids:
            break
    left = (await cb.hl2_pids()) & pids
    if left:
        rec["wm_close"] = [(await cb.text(f"EXEC taskkill /pid {p}", 30)).strip()[:160] for p in left]
        await asyncio.sleep(20)
        left = (await cb.hl2_pids()) & pids
    if left:
        rec["forced"] = [(await cb.text(f"EXEC taskkill /f /pid {p}", 30)).strip()[:160] for p in left]
        await asyncio.sleep(5)
        left = (await cb.hl2_pids()) & pids
    rec["survived"] = sorted(left)


async def record(a):
    out = Path(a.out) / f"record_{a.name}"
    out.mkdir(parents=True, exist_ok=True)
    rec = {"mode": "record", "name": a.name, "t_start": time.strftime("%Y-%m-%d %H:%M:%S")}
    await none_running(f"record {a.name}")
    args = base_args(a) + f" +bot_quota {a.bots} +bot_join_after_player 0 +map {a.map}"
    rec["args"] = args
    rec["display_before"] = (await cb.text("DISPLAYCFG get")).strip()
    skip, rec["launch"] = await launch(f"td_rec_{a.name}", args, out)
    t0 = time.time()
    pids = set()
    while time.time() - t0 < a.load:
        await asyncio.sleep(30)
        pids |= await cb.hl2_pids()
        dlg = await dialogs(skip)
        alive = bool(await cb.hl2_pids())
        cb.log(f"  {time.time() - t0:5.0f}s hl2 alive={alive} dialogs={dlg}")
        if dlg or (pids and not alive):
            rec["stopped"] = {"t": round(time.time() - t0), "dialogs": dlg, "alive": alive}
            break
    pids = await cb.hl2_pids()
    rec["hl2_pids"] = sorted(pids)
    ok = False
    if pids and "stopped" not in rec:
        rec["spectate_keys_sent"] = await cb.keys(
            ["TILDE", "TEXT:jointeam 1", "RETURN", "TEXT:spec_mode 4", "RETURN", "TILDE"], pids)
        await asyncio.sleep(3)
        fx, fy = (float(v) for v in a.ok.split(","))
        x, y = round(fx * a.w), round(fy * a.h)
        fg = (await cb.winlist()).get("foreground") or {}
        if int(fg.get("pid") or 0) in pids:
            rec["motd_ok"] = (await cb.text(f"UICLICK {x} {y}", 30)).strip()[:80]
        await asyncio.sleep(5)
        rec["record_keys_sent"] = await cb.keys(["TILDE", f"TEXT:record {a.name}", "RETURN", "TILDE"], pids)
        t_rec = time.time()
        await asyncio.sleep(a.secs)
        rec["stop_keys_sent"] = await cb.keys(["TILDE", "TEXT:stop", "RETURN", "TILDE"], pids)
        rec["recorded_s"] = round(time.time() - t_rec, 1)
        await asyncio.sleep(5)
        ok = bool(rec["record_keys_sent"] and rec["stop_keys_sent"])
    if pids:
        await close_game(pids, rec)
    await asyncio.sleep(6)
    rec["display_after"] = (await cb.text("DISPLAYCFG get")).strip()
    rec["dialogs_after"] = await dialogs(skip)
    listing = await cb.text(rf"DIRLIST {cb.TREE}\cstrike", 60)
    try:
        ents = json.loads(listing)
        ents = ents if isinstance(ents, list) else ents.get("entries", ents.get("files", []))
        dem = [e for e in ents if (e.get("name") or "").lower() == f"{a.name}.dem".lower()]
    except ValueError:
        dem = []
    rec["demo"] = dem[0] if dem else None
    rec["ok"] = bool(ok and dem and not rec.get("survived"))
    rec["t_end"] = time.strftime("%Y-%m-%d %H:%M:%S")
    (out / "run.json").write_text(json.dumps(rec, indent=1))
    cb.log(f"record done: ok={rec['ok']} demo={rec['demo']} display {rec['display_after']}")
    return rec


async def play(a):
    out = Path(a.out) / f"play_{a.tag}"
    out.mkdir(parents=True, exist_ok=True)
    rec = {"mode": "play", "name": a.name, "tag": a.tag, "t_start": time.strftime("%Y-%m-%d %H:%M:%S")}
    await none_running(f"play {a.tag}")
    rec["display_before"] = (await cb.text("DISPLAYCFG get")).strip()
    st, d = await cb.call(f"DELETE {CONSOLE}", 30)
    rec["console_deleted"] = d.decode("latin1", "replace").strip()[:80]
    args = base_args(a) + f" +timedemoquit {a.name}"
    rec["args"] = args
    skip, rec["launch"] = await launch(f"td_play_{a.tag}", args, out)
    t0 = time.time()
    seen = set()
    shots = []
    while time.time() - t0 < a.bound:
        await asyncio.sleep(10)
        now = await cb.hl2_pids()
        seen |= now
        dlg = await dialogs(skip)
        el = time.time() - t0
        if dlg:
            rec["stopped"] = {"t": round(el), "dialogs": dlg}
            break
        if seen and not now:
            rec["exited_after_s"] = round(el)
            break
        if a.shots and now and el >= a.shot_at and len(shots) < 2:
            s = await cb.shot(out / f"td_{a.tag}_{len(shots):02d}.png")
            s["t"] = round(el, 1)
            shots.append(s)
        if int(el) % 60 < 10:
            cb.log(f"  {el:5.0f}s hl2={sorted(now)}")
    rec["shots"] = shots
    rec["hl2_pids"] = sorted(seen)
    left = (await cb.hl2_pids()) & seen
    if left:
        rec["bound_hit"] = True
        await close_game(left, rec)
    await asyncio.sleep(6)
    rec["display_after"] = (await cb.text("DISPLAYCFG get")).strip()
    rec["dialogs_after"] = await dialogs(skip)
    st, d = await cb.call(f"DOWNLOAD {CONSOLE}", 120)
    log_txt = d.decode("latin1", "replace") if st != 0xFF else ""
    (out / "console.log").write_text(log_txt)
    m = None
    for m in TD_RE.finditer(log_txt):
        pass
    if m:
        rec["frames"], rec["seconds"] = int(m.group(1)), float(m.group(2))
        rec["fps"], rec["variability"] = float(m.group(3)), float(m.group(4))
    rec["ok"] = bool(m and not rec.get("bound_hit") and not rec.get("stopped"))
    rec["t_end"] = time.strftime("%Y-%m-%d %H:%M:%S")
    (out / "run.json").write_text(json.dumps(rec, indent=1))
    cb.log(f"play {a.tag}: ok={rec['ok']} fps={rec.get('fps')} frames={rec.get('frames')} "
           f"s={rec.get('seconds')} var={rec.get('variability')} display {rec['display_after']}")
    return rec


def parser():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["record", "play"])
    ap.add_argument("--name", default="fsab_d2b", help="the demo's name (cstrike\\<name>.dem)")
    ap.add_argument("--tag", default="x", help="play: this run's label")
    ap.add_argument("--out", required=True)
    ap.add_argument("--w", type=int, default=800)
    ap.add_argument("--h", type=int, default=600)
    ap.add_argument("--hz", type=int, default=120)
    ap.add_argument("--map", default="de_dust2")
    ap.add_argument("--bots", type=int, default=6)
    ap.add_argument("--load", type=int, default=180, help="record: seconds for the map to load")
    ap.add_argument("--secs", type=int, default=75, help="record: seconds of play to record")
    ap.add_argument("--ok", default="0.219,0.778", help="record: the MOTD OK button, screen fractions")
    ap.add_argument("--bound", type=int, default=900, help="play: seconds before the game is closed")
    ap.add_argument("--shots", action="store_true", help="play: two GDI frames (warm-up runs only)")
    ap.add_argument("--shot-at", type=int, default=200, help="play: seconds after launch of the first frame")
    return ap


if __name__ == "__main__":
    a = parser().parse_args()
    r = asyncio.run(record(a) if a.mode == "record" else play(a))
    sys.exit(0 if r.get("ok") else 1)
