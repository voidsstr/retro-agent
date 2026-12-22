#!/usr/bin/env python3
"""q1shots.py - capture a Quake-1-engine timedemo's frames on .243's Voodoo 2, and compare two runs.

For a picture check of anything beside GLQUAKE.EXE (or Hexen II's GLH2.EXE) - another 3dfx
MiniGL, say. Our Glide 2 (voodoo2-g3, out/glide2x_v2.dll) writes the frames: FX_V2_SHOT /
FX_V2_SHOT_SWAPS, the mechanism v2run.py uses for Quake II. Quake 1 has no game-local Glide, so
the run stages ours beside the exe for its own duration, with the MiniGL under test, and puts
the tree back - and reads it back - afterwards (glquake_win9x_bench.stage_files/restore_files).

    # one run per MiniGL (frames land in <out>/shot_NNNN.png)
    python3 voodoo-cleanroom/voodoo2/q1shots.py run --label stock --out <dir>/stock
    python3 voodoo-cleanroom/voodoo2/q1shots.py run --label m148 --out <dir>/m148 \\
        --minigl voodoo-cleanroom/voodoo2/out/minigl/mgl148.dll
    # then
    python3 voodoo-cleanroom/voodoo2/q1shots.py compare <dir>/stock <dir>/m148

A double-buffered and a triple-buffered MiniGL can be one swap apart for the same picture
(lfb1221: 30 of 31 frames matched 3dfx's frame n+1), so compare matches each frame against its
neighbours n-1, n, n+1 and keeps the closest. Quake's particles are placed at random, so a few
hundred pixels inside a spray are not a rendering difference.
"""
import argparse
import asyncio
import io
import json
import os
import statistics
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts", "benchmarks"))
sys.path.insert(0, HERE)

WORK = "C:\\V2"                 # v2run.py's folder on the box: the batch and the captures
GLIDE = os.path.join(HERE, "out", "glide2x_v2.dll")
SECRET = os.environ.get("RETRO_AGENT_SECRET", "retro-agent-secret")
THRESH = 8                      # a channel more than this apart is a different pixel


def frame_diff(a, b, thresh=THRESH):
    """How many pixels of two same-size RGB images differ by more than thresh in any channel."""
    from PIL import ImageChops
    if a.size != b.size:
        raise ValueError("frames differ in size: %s against %s" % (a.size, b.size))
    r, g, bb = ImageChops.difference(a.convert("RGB"), b.convert("RGB")).split()
    m = ImageChops.lighter(ImageChops.lighter(r, g), bb)     # each pixel's largest channel gap
    return sum(m.histogram()[thresh + 1:])


def offsets(window):
    """0, 1, -1, 2, -2 ... window: the order ties are broken in (the same frame first)."""
    out = [0]
    for k in range(1, window + 1):
        out += [k, -k]
    return out


def best_match(frames_a, frames_b, thresh=THRESH, window=1):
    """{n: (offset, pixels)} - each of A's frames against B's n-window .. n+window (the closest
    kept). A run's frame N is the Nth frame drawn, but Quake's timedemo reads one demo message
    per frame only once signon is done, and how many frames came before that is a matter of
    real time - so two runs of the SAME driver can be a frame or more apart."""
    out = {}
    for n, img in sorted(frames_a.items()):
        cand = [(frame_diff(img, frames_b[n + k], thresh), rank, k)
                for rank, k in enumerate(offsets(window)) if n + k in frames_b]
        if cand:
            px, _rank, k = min(cand)
            out[n] = (k, px)
    return out


def load_frames(folder):
    from PIL import Image
    got = {}
    for name in os.listdir(folder):
        if name.startswith("shot_") and name.endswith(".png"):
            got[int(name[5:-4])] = Image.open(os.path.join(folder, name)).convert("RGB")
    return got


def summarize(match, total_px):
    if not match:
        return {"frames": 0}
    px = [p for _k, p in match.values()]
    return {"frames": len(match), "median_px": statistics.median(px), "max_px": max(px),
            "max_frame": max(match, key=lambda n: match[n][1]), "of_px": total_px,
            "offsets": {str(k): sum(1 for kk, _p in match.values() if kk == k)
                        for k in sorted({kk for kk, _p in match.values()})}}


async def run(a):
    import glquake_win9x_bench as gq
    import v2run
    from client.retro_protocol import RetroConnection
    os.makedirs(a.out, exist_ok=True)
    base = a.basedir.rstrip("\\")
    exedir = (base + "\\" + a.exe).rsplit("\\", 1)[0]
    image = a.exe.split("\\")[-1].upper()
    shots = [int(x) for x in a.shots.split(",") if x.strip()]
    stages = [gq.parse_stage("GLIDE2X.DLL=" + a.glide)]
    if a.minigl:
        stages.append(gq.parse_stage("OPENGL32.DLL=" + a.minigl))
    res = {"label": a.label, "host": a.host, "exe": base + "\\" + a.exe, "demo": a.demo,
           "staged": {n: {"source": p, "md5": gq._md5(d)} for n, d, p in stages},
           "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    c = RetroConnection(a.host, 9898)
    await c.connect(SECRET, timeout=20.0)
    staged = []
    try:
        if await gq.running(c, image):
            raise SystemExit("%s is running - not touching its folder" % image)
        await gq.stage_files(c, exedir, stages, staged, host=a.host)
        res["game_local_before"] = {h: b for h, _o, b in staged}
        await gq.cmd(c, "MKDIR " + WORK)
        for n in shots:
            await gq.cmd(c, "DELETE %s\\S_%d.bmp" % (WORK, n))
        log = "%s\\%s\\QCONSOLE.LOG" % (base, a.gamedir)
        await gq.cmd(c, "DELETE " + log)
        args = "-width 640 -height 480 -bpp 16%s -condebug +timedemo %s" % (
            (" " + a.game_args) if a.game_args else "", a.demo)
        bat = v2run.run_bat(base, a.exe, args, None, WORK + "\\S", ",".join(map(str, shots)),
                            [("FX_GLIDE_NO_SPLASH", "1")])
        await gq.cmd(c, "UPLOAD %s\\RUN.BAT" % WORK, binary_payload=bat)
        line = r"LAUNCH C:\WINDOWS\COMMAND.COM /E:4096 /C %s\RUN.BAT" % WORK
        st, d = await gq.cmd(c, line)
        if st != 0:
            raise RuntimeError("LAUNCH failed: %s" % d.decode("ascii", "replace"))
        t0, text, m = time.time(), "", None
        while time.time() - t0 < a.timeout:
            await asyncio.sleep(5)
            b = await gq.read_file(c, log)
            if b:
                text = b.decode("latin-1", "replace")
                m = gq.FPS_RE.search(text)
                if m:
                    break
        rend = gq.re.search(r"GL_RENDERER: (.*)", text)
        res["renderer"] = rend.group(1).strip() if rend else None
        res["timedemo"] = m.group(0) if m else None
        await asyncio.sleep(5)
        for keys in (("UIKEY TILDE", "UIKEY TEXT:quit", "UIKEY RETURN"),
                     ("UIKEY ESCAPE", "UIKEY TEXT:quit", "UIKEY RETURN")):
            for k in keys:
                await gq.cmd(c, k)
                await asyncio.sleep(1.5)
            for _ in range(8):
                await asyncio.sleep(2)
                if not await gq.running(c, image):
                    break
            else:
                continue
            break
        else:
            await gq.kill_image(c, image)
            res["note"] = "had to be killed - run glreset9x before the next Glide title"
        await asyncio.sleep(3)
        from PIL import Image
        got = []
        for n in shots:
            b = await gq.read_file(c, "%s\\S_%d.bmp" % (WORK, n))
            if b is None:
                continue
            Image.open(io.BytesIO(b)).save(os.path.join(a.out, "shot_%04d.png" % n))
            got.append(n)
            await gq.cmd(c, "DELETE %s\\S_%d.bmp" % (WORK, n))
        res["shots_got"] = got
    finally:
        if staged:
            res["game_local_after"] = await gq.restore_files(c, staged)
        await c.close()
        with open(os.path.join(a.out, "result.json"), "w") as f:
            json.dump(res, f, indent=1)
    print(json.dumps({k: v for k, v in res.items() if k != "staged"}, indent=1))
    bad = [h for h, r in res.get("game_local_after", {}).items() if not r["ok"]]
    if bad:
        raise SystemExit("!!! not put back: %s" % bad)
    if not res.get("shots_got"):
        raise SystemExit("!!! no frames came back")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="verb", required=True)
    r = sub.add_parser("run")
    r.add_argument("--host", default="192.168.1.243")
    r.add_argument("--label", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--basedir", default=r"E:\GAMES\Quake1")
    r.add_argument("--exe", default=r"VOODOO\GLQUAKE.EXE")
    r.add_argument("--gamedir", default="ID1", help="Hexen II: DATA1")
    r.add_argument("--game-args", dest="game_args", default="", help="Hexen II: -heapsize 32768 -nocdaudio")
    r.add_argument("--demo", default="demo1")
    r.add_argument("--shots", default="60,61,62,200,201,202,400,401,402,700,701,702,900,901,902")
    r.add_argument("--minigl", default=None, help="staged as OPENGL32.DLL; default: the tree's own")
    r.add_argument("--glide", default=GLIDE, help="our Glide 2 (it writes the frames)")
    r.add_argument("--timeout", type=int, default=180)
    c = sub.add_parser("compare")
    c.add_argument("a")
    c.add_argument("b")
    c.add_argument("--thresh", type=int, default=THRESH)
    c.add_argument("--window", type=int, default=1, help="match frame n against n-W .. n+W")
    a = ap.parse_args()
    if a.verb == "run":
        asyncio.run(run(a))
        return
    fa, fb = load_frames(a.a), load_frames(a.b)
    match = best_match(fa, fb, a.thresh, a.window)
    total = next(iter(fa.values())).size if fa else (0, 0)
    out = summarize(match, total[0] * total[1])
    out["per_frame"] = {str(n): {"offset": k, "px": p} for n, (k, p) in sorted(match.items())}
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
