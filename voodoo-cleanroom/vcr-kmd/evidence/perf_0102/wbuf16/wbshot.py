#!/usr/bin/env python3
r"""wbshot.py - a frozen game frame on .124 as the MONITOR gets it, for the W-buffer step (perf_0102/wbuf16,
clean-room lane, 2027-01-02). PREPARED, NOT YET RUN ON THE BOX.

perf_1219/trilin/trishot.py with two changes: it also freezes Quake II, and it takes no texture-mode pin
of its own (the frame is about depth, so each title keeps its bench filtering). The method is
trishot.py's: the bench's title class launches the game (v56k_bench prepare(): the box's configs kept,
the launcher staged, our ICD staged from V56K_CLEANROOM_ICD), its demo is played as a timedemo and
frozen after N frames, two `vcrctl fbshot --clut` captures are taken 3 s apart (pixel-identical, or
differing only in isolated rows - a flip race - when the scene is still), and the game is closed with
WM_CLOSE (run through ../../perf_1221/icd0105_xstrips/xshot.py, which waits 60 s so the ICD's exit
lines are written).

  quake3  demo four, bench.cfg replaced: timedemo 1, `wait N`, timedemo 0, cl_freezeDemo 1 (trishot.py's,
          measured still in perf_0102/icd0107trilin)
  rtcw    wolfbench, the launch line's timedemo replaced the same way (trishot.py's, measured still)
  quake2  demo1.dm2, bench.cfg replaced: timedemo 1, demomap, then N `wait` lines (Quake II's wait takes
          no count: one frame each), timedemo 0, `paused 1`. NEW: not yet seen on the box. Quake II's
          server stops reading the demo while `paused` is set; if that is wrong here the two captures
          differ and the control pair fails, which gatesum.py reports for Quake II as a note.

    wbshot.py <label> --title quake3|rtcw|quake2 [--res 1024x768] [--depth 16] [--at N] [--env K=V ...]
                      [--wait 35] [--hud] [--cvar NAME=VAL ...]

Run it only in a clean cfg 5 boot with the box held off autodeploy (run_step.sh does both).
"""
import argparse
import asyncio
import hashlib
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))

TOOL = r"C:\vcr\vcrctl.exe"
RT_TIMEDEMO = "+set timedemo 1 +demo wolfbench"
RT_FROZEN_AT = "+set timedemo 1 +demo wolfbench +wait {n} +timedemo 0 +cl_freezeDemo 1"
TITLES = ("quake3", "rtcw", "quake2")


def q3_cfg(n):
    return "\r\n".join([f"// wbshot.py: demo four frozen after {n} timedemo frames", 'seta com_maxfps "0"',
                        'seta r_swapInterval "0"', 'seta r_finish "0"', 'seta cg_drawFPS "0"',
                        'seta cg_draw2D "0"', 'seta timedemo "1"', "demo four", f"wait {n}",
                        "timedemo 0", "cl_freezeDemo 1", ""])


def q2_cfg(n, demo="demo1.dm2"):
    # demomap defers the rest of the buffer until the demo's map is loaded (Cbuf_CopyToDefer, see
    # v56k_bench Quake2.bench_cfg); Quake II's `wait` is one frame, with no count
    return "\r\n".join([f"// wbshot.py: {demo} frozen after {n} timedemo frames", 'set cl_maxfps "1000"',
                        'set gl_swapinterval "0"', 'set gl_finish "0"', 'set crosshair "0"',
                        'set timedemo "1"', f"demomap {demo}"] + ["wait"] * n +
                       ['set timedemo "0"', 'set paused "1"', ""])


def rt_frozen(line, n):
    if RT_TIMEDEMO not in line:
        raise SystemExit("the RtCW launch line no longer ends in the timedemo this script replaces")
    return line.replace(RT_TIMEDEMO, RT_FROZEN_AT.format(n=n))


def last_json(t):
    for ln in reversed((t or "").strip().splitlines()):
        if ln.startswith("{"):
            try:
                return json.loads(ln)
            except json.JSONDecodeError:
                return None
    return None


def isolated_rows(a, b):
    """(rows that differ, True when no two of them are adjacent) for two same-size RGB images"""
    w, h = a.size
    pa, pb = a.tobytes(), b.tobytes()
    rows = [y for y in range(h) if pa[y * w * 3:(y + 1) * w * 3] != pb[y * w * 3:(y + 1) * w * 3]]
    return len(rows), all(r2 - r1 > 1 for r1, r2 in zip(rows, rows[1:]))


async def shot(box, label, n, out):
    """one fbshot --clut -> out/fb<n>.png; returns (json, md5 of the image's pixels)"""
    r = await box.exec_(rf"{TOOL} fbshot C:\vcr\fb_{label}_{n}.bmp --clut", timeout=120)
    j = last_json(r) or r.strip()[:900]
    d = await box.download(rf"C:\vcr\fb_{label}_{n}.bmp")
    md5 = None
    if d and d[:2] == b"BM":
        bmp = out / f"fb{n}.bmp"
        bmp.write_bytes(d)
        from PIL import Image
        im = Image.open(bmp)
        md5 = hashlib.md5(im.tobytes()).hexdigest()
        im.save(out / f"fb{n}.png", optimize=True)
        bmp.unlink()
        await box.exec_(rf'cmd /c del /f /q "C:\vcr\fb_{label}_{n}.bmp"')
    return j, md5


def args(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("label")
    ap.add_argument("--host", default="192.168.1.124")
    ap.add_argument("--title", required=True, choices=TITLES)
    ap.add_argument("--res", default="1024x768")
    ap.add_argument("--depth", type=int, default=16)
    ap.add_argument("--at", type=int, default=300, help="freeze the demo after N timedemo frames")
    ap.add_argument("--env", action="append", default=[], help="K=V for the game's environment")
    ap.add_argument("--wait", type=int, default=35, help="seconds from the start to the first capture")
    ap.add_argument("--hud", action="store_true", help="keep the 2D layer (Quake III, RtCW)")
    ap.add_argument("--cvar", action="append", default=[], help="NAME=VAL, one more +set (Quake III, RtCW)")
    ap.add_argument("--print-plan", action="store_true", help="print the launch change and exit (host only)")
    return ap.parse_args(argv)


def plan_text(a):
    if a.title == "quake3":
        return "bench.cfg: " + q3_cfg(a.at).replace("\r\n", " ; ")
    if a.title == "quake2":
        return "bench.cfg: " + q2_cfg(a.at).replace("\r\n", " ; ")
    return "launch: " + RT_FROZEN_AT.format(n=a.at)


async def main(a):
    import v56k_bench as b
    w, h = map(int, a.res.split("x"))
    env = dict(e.split("=", 1) for e in a.env)
    out = HERE / os.environ.get("WBSHOT_DIR", "shots") / a.label
    out.mkdir(parents=True, exist_ok=True)
    box = b.Box(a.host)
    t = b.TITLES[a.title]("retrogl")
    pins = [] if (a.hud or a.title == "quake2") else ["cg_draw2D=0"]
    pins += a.cvar
    if a.title != "quake2":
        t.cvars = b.parse_cvar_args(pins)
    if a.title == "quake3":
        t.bench_cfg = lambda: q3_cfg(a.at)
    elif a.title == "quake2":
        t.bench_cfg = lambda: q2_cfg(a.at)
    else:
        plain = t.launch_bat
        t.launch_bat = lambda *x, **k: rt_frozen(plain(*x, **k), a.at)
    rec = {"label": a.label, "lane": t.tid, "res": a.res, "depth": a.depth, "pins": pins, "env": env,
           "launch": plan_text(a), "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    await t.identify(box)
    await t.prepare(box, w, h, a.depth, b.bench_env(5, env))
    try:
        await b.graceful_kill(box, t.proc)
        await asyncio.sleep(2)
        await t.start(box)
        await asyncio.sleep(a.wait + (a.at // 20 if a.title == "quake2" else 0))
        rec["info"] = last_json(await box.exec_(rf"{TOOL} info"))
        rec["displaycfg"] = (await box.text("DISPLAYCFG get")).strip()
        j1, m1 = await shot(box, a.label, 1, out)
        await asyncio.sleep(3)
        j2, m2 = await shot(box, a.label, 2, out)
        rec["fbshot"] = [j1, j2]
        rec["pixels_md5"] = [m1, m2]
        rec["still"] = bool(m1 and m1 == m2)
        rec["still_rows"] = rec["still"]
        if m1 and m2 and not rec["still"]:
            from PIL import Image
            n, iso = isolated_rows(Image.open(out / "fb1.png").convert("RGB"),
                                   Image.open(out / "fb2.png").convert("RGB"))
            rec["rows_differing"], rec["still_rows"] = n, iso
        print("info:", json.dumps({k: (rec["info"] or {}).get(k) for k in ("cur", "mode", "width", "height", "bpp", "refresh", "flags", "exclusive_pid")}))
        print("displaycfg:", rec["displaycfg"])
        print("fbshot 1:", json.dumps(j1)[:700])
        print("still:", rec["still"], "still_rows:", rec["still_rows"], rec.get("rows_differing"), m1, m2)
    finally:
        rec["close"] = await b.graceful_kill(box, t.proc)
        await asyncio.sleep(3)
        log = await box.download(t.log)
        if log:
            (out / "game.log").write_bytes(log)
        cleanup = getattr(t, "cleanup", None)      # Quake II has none (v56k_bench does the same)
        rec["cleanup"] = await cleanup(box) if cleanup else None
        (out / "run.json").write_text(json.dumps(rec, indent=1, default=str))
        print("evidence ->", out)
    return 0


if __name__ == "__main__":
    a = args()
    if a.print_plan:
        print(plan_text(a))
        sys.exit(0)
    sys.exit(asyncio.run(main(a)))
