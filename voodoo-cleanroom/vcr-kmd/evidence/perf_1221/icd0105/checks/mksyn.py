#!/usr/bin/env python3
r"""mksyn.py - a synthetic run of the ICD 0.1.105 release gate, to check gatesum.py on the host
(clean-room lane, 2026-12-22). Never evidence of the card: every number here is made up, except
where the gate's own formats matter.

    mksyn.py <gate dir> <out dir> [mutation[,mutation...]]

Real where it matters: the RtCW frame records and game lines are ../../rtmodes' runs 01-08 (0.1.104
+ 094i on .124), and the ICD log lines are fxapi.c's strings as the candidates' logs on the card
show them - including how often they are printed. The counters are process-wide and printed at the
end of EVERY GL context: DOOM 3 ends three, the first two before its demo (zero totals), so a
DOOM 3 process that exits writes three "tnl compact totals" lines, the last its total
(../icd0105_d3sse/icdlog_d3sse.log, ../icd0105_xstrips/icdlog_d3.log); "compact2 totals" follows each
in a process with COMPACT2 on (r, t) and never elsewhere; "d3palsse totals" only once, at DOOM 3's
last context, in a 0.1.105 process; 0.1.104 prints neither. A process closed by force prints only
what its earlier contexts did. Quake III, Quake II, RtCW and CS 1.6 gather nothing (the gates'
logs); TSE gathers about 1800 draws a process (../icd0104/icdlog_tse.log) and some of its processes
are closed by force; DOOM 3's frames runs are mostly closed by force (../../perf_1220/trilist/gate).

The base run passes every criterion. Mutations (each a fault or a disturbance gatesum.py must see):
  the review's own synthetic cases (README.md, The review):
    nod3        no DOOM 3 frames run at all                 -> doom3 frames NO VERDICT, deciding
    offon       the two "off" frames runs ran COMPACT2 on   -> doom3 frames NO VERDICT, deciding;
                                                               compact2 on the card FAIL
    outlier     every r Quake III 16 bpp run 2.5 % slower, one o run 12 % low
                                                            -> speed q3_16 NO VERDICT (ceiling)
    notag       the o Quake III 16 bpp game logs name no build -> cells FAIL
  the fixes' own:
    d3short     frames run on2 saved six of its seven frames -> doom3 frames NO VERDICT, deciding
    d3pairnoise COMPACT2 within the noise of its partners    -> doom3 pairs NO VERDICT
    d3pairslow  COMPACT2 slower than its partners            -> doom3 pairs FAIL
    d3pairtiny  COMPACT2 faster in both pairs, one within the noise -> doom3 pairs NO VERDICT
    rtgamewide  (with rtnoprof) one RtCW game fps 10 % low   -> speed rt16 NO VERDICT (5 % ceiling)
    c2missing   d3_proof wrote no compact2 totals            -> compact2 on the card FAIL
    c2off       d3_c1 (COMPACT2=0) wrote compact2 totals     -> compact2 on the card FAIL
    c2sum       d3_proof's one pass + chunks != gathered     -> compact2 on the card FAIL
    c2chunked   every gather numbered chunk by chunk         -> compact2 on the card NO VERDICT
    c2quiet     d3_proof, frames run on2 and every TSE process closed by force
                                                            -> compact2 on the card NO VERDICT
    baseB       box_state_before.txt names ../deploy0104's baseline -> PASS, with the Glide note
  the first validation's planted faults and tolerated cases (README.md, Validated without the box):
    q3slow d3pair csclimb rtnoprof badicd obad sysextra pic32 noise32 pic16same pic16noise t16bad
    d3drift d3changed proofkill box
"""
import csv
import json
import random
import re
import shutil
import sys
from pathlib import Path

from PIL import Image

MD5 = {"r": "a73eb2b53d134e16d83e492016f6dbf2", "o": "c8a1f86d84f149cb9de5e269db243ae5"}
G = "877684c2b8fd60dd92fa6a5c9699aeb0"
ROUNDS = (("main_105a", "r"), ("main_104", "o"), ("main_105b", "r"), ("doom3_105a", "r"), ("doom3_104", "o"),
          ("doom3_105b", "r"), ("sys_105a", "r"), ("sys_104", "o"), ("sys_105b", "r"))
ROOT = {"q3_16": r"C:\Games\Quake3-TeamArena\quake3.exe", "q3_32": r"C:\Games\Quake3-TeamArena\quake3.exe",
        "q2": r"C:\Games\Quake2Complete\quake2.exe", "rt16": r"C:\Games\ReturnToCastleWolfenstein\WolfMP.exe",
        "d3": r"C:\Games\Doom3\DOOM3.exe", "cs": r"C:\Games\CounterStrike16\hl.exe",
        "tse": r"C:\Games\SeriousSamSecondEncounter\Bin\SeriousSam.exe"}
FPS = {"q3_16": 155.0, "q3_32": 120.0, "q2": 173.0, "rt16": 103.0, "d3": 12.0, "cs": 134.0, "tse": 51.0}
VER = {"r": "0.1.105", "o": "0.1.104"}
LINES = {
    ("d3palsse", "1"): "d3palsse: RETROGL_D3PALSSE=1 (fxd3psse.h) - each palette's entries four at a time with SSE "
                       "(bit-exact to fxd3pal.h's integer builders)",
    ("texround", "1"): "texround: RETROGL_TEXROUND=1 (texround16.h) - a 16-bit texel is stored as the code nearest "
                       "its source under the TMU's MSB replication",
    ("texround", "0"): "texround: RETROGL_TEXROUND=0 (texround16.h) - a 16-bit texel keeps its source's top bits (truncated)",
    ("ubcolor", "1"): "ubcolor: RETROGL_UBCOLOR=1 (fxubcol.h) - a GL_UNSIGNED_BYTE colour array goes into the vertex "
                      "as its own bytes when only the emit reads it (floats made otherwise)",
    ("compact2", "1"): "compact2: RETROGL_COMPACT2=1 (tnl/t_array_api.c) - on: one pass over the indices finds their "
                       "range and unique vertices and numbers a one-chunk gather, the gather copies every array in "
                       "prefetched blocks, and only the enabled arrays are saved (0.1.104's draws, byte for byte)",
    ("compact2", "0"): "compact2: RETROGL_COMPACT2=0 (tnl/t_array_api.c) - off: 0.1.104's compaction passes",
}
SWITCHES = {"r": (("d3palsse", "1"), ("texround", "1"), ("ubcolor", "1"), ("compact2", "1")),
            "c": (("d3palsse", "1"), ("texround", "1"), ("ubcolor", "1"), ("compact2", "0")),
            "t": (("d3palsse", "1"), ("texround", "0"), ("ubcolor", "1"), ("compact2", "1")),
            "o": (("ubcolor", "1"),)}


def tnl_line(gathered=0, chunks=None, mesa=0, rebased=0):
    chunks = gathered if chunks is None else chunks
    return (f"tnl compact totals: RETROGL_TNL_COMPACT=1 - glDrawElements: {mesa} on Mesa's own range path, "
            f"{rebased} rebased, {gathered} gathered ({chunks} chunk(s)), 0 per-index loopback; compacted draws: "
            f"{gathered * 174} indices, {gathered * 70} unique vertices, {gathered * 134} in their index ranges")


def c2_line(one=0, chunk=0, again=0):
    return (f"compact2 totals: RETROGL_COMPACT2=1 - of the gathered draws above, {one} drawn from the one pass's "
            f"numbering, {chunk} numbered chunk by chunk; {again} pass(es) ran again after the map grew; 0 draw(s) "
            f"numbered by the one pass then went to Mesa's range path or a rebase (0 indices numbered for nothing)")


def d3p_line(sse=627045, built=746857):
    return (f"d3palsse totals: RETROGL_D3PALSSE=1 - {sse} of the {built} palette(s) built above were built with "
            f"SSE (fxd3psse.h); the rest are flat palettes, fxd3pal.h's integer builders' or RETROGL_DOT3PAL=0's")


class Log:
    def __init__(self):
        self.pid = 1000

    def block(self, g, arm, contexts, detach=True, c2=None, c2arm=None, glide=None):
        """one process: its switch lines, then the totals each ended context printed (contexts = the
        (gathered, chunks, one, chunk, again, d3p) of each, cumulative), then its exit when detach.
        c2arm: the arm whose COMPACT2 state the totals follow (a fault can make it differ)."""
        self.pid += 4
        exe = ROOT[g]
        out = [f"### DllMain PROCESS_ATTACH: retrogl LOADED by '{exe}' (pid={self.pid}) ###",
               f"  host process : {exe}",
               f"  glide3x.dll  : {glide or exe.rsplit(chr(92), 1)[0] + chr(92) + 'glide3x.dll'} (module=6e440000)"]
        out += [LINES[k] for k in SWITCHES[arm]]
        on = (c2arm or arm) in ("r", "t") if c2 is None else c2
        for gathered, chunks, one, chunk, again, d3p in contexts:
            out.append(tnl_line(gathered, chunks, mesa=gathered and 1730577, rebased=gathered and 622099))
            if on:
                out.append(c2_line(one, chunk, again))
            if d3p and arm != "o":
                out.append(d3p_line())
        if detach:
            out.append(f"### DllMain PROCESS_DETACH: retrogl process exit (pid={self.pid}) ###")
        return out


ZERO = (0, 0, 0, 0, 0, False)
D3END = (1182384, 1189984, 1180000, 2384, 17, True)        # d3_proof's totals, the d3sse gate's tnl line
TSE_END = (1834, 1834, 1800, 34, 0, False)


def d3_contexts(clean, end=D3END):
    """DOOM 3's three contexts: two that end before the demo at zero, then the demo's (when it exits)"""
    return [ZERO, ZERO] + ([end] if clean else [])


def classify(name):
    m = re.match(r"^(.+)_([roc])(\d+)$", name)
    if m:
        return "timed", m[1], m[2], int(m[3])
    m = re.match(r"^(.+)_(warm\d*|proof)$", name)
    return ("warm" if m[2].startswith("warm") else "proof"), m[1], None, None


def main():
    gate, out = Path(sys.argv[1]), Path(sys.argv[2])
    mut = set((sys.argv[3] if len(sys.argv) > 3 else "").split(",")) - {""}
    rtm = gate.parent / "rtmodes"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for f in gate.glob("cells_*.json"):
        shutil.copy(f, out / f.name)
    rng = random.Random(7)
    rt_i = iter(range(1, 9))
    lg = Log()
    outlier_done = False
    for rnd, dll in ROUNDS:
        cells = json.loads((gate / f"cells_{rnd}.json").read_text())
        rd = out / f"round_{rnd}"
        rd.mkdir()
        rec, logb = [], []
        tse_n = 0
        for cell in cells:
            name = cell[0]
            kind, g, arm, n = classify(name)
            arm = arm or dll
            fps = FPS[g] * (1 + rng.uniform(-0.002, 0.002))
            if kind == "warm":
                fps *= 0.9 if g != "cs" else 0.5
            if "q3slow" in mut and g == "q3_16" and arm == "r":
                fps *= 0.97
            if "outlier" in mut and g == "q3_16" and kind == "timed":
                if arm == "r":
                    fps *= 0.975
                elif not outlier_done:
                    fps *= 0.88
                    outlier_done = True
            if "d3pair" in mut and name == "d3_r1":
                fps = FPS["d3"] * 0.99
            if "csclimb" in mut and name == "cs_r1":
                fps *= 0.9
            if g == "d3" and arm == "r" and kind == "timed":
                fps *= 1.01
                if "d3pairnoise" in mut:
                    fps = FPS["d3"] * (1.0005 if n == 1 else 0.9995)
                if "d3pairslow" in mut:
                    fps = FPS["d3"] * 0.98
                if "d3pairtiny" in mut:              # +0.05 % and +0.15 %: an r spread of 0.10 %
                    fps = FPS["d3"] * (1.0005 if n == 1 else 1.0015)
            if g == "d3" and arm == "c" and ("d3pairnoise" in mut or "d3pairslow" in mut or "d3pairtiny" in mut):
                fps = FPS["d3"]
            d = rd / name
            d.mkdir()
            frames, secs, notes, glide_md5, engine = "", "", "", G, "x"
            log = []
            if g == "d3":
                frames, secs = 2148, round(2148 / fps, 2)
                log.append(f"GL_VERSION: 1.2 Mesa 6.2.2 [voodoo-cleanroom {VER[dll]}]")
                log.append(f"{frames} frames rendered in {secs} seconds = {frames / secs:.1f} fps")
            elif g == "tse":
                glide_md5, engine = "-", f"SeriousSam.exe (OUR h5 glide3x md5 {G[:8]} game-local in Bin)"
                notes = f"{int(fps * 166.1)} frames in 166.1 s; without excessive peaks {fps + 0.5:.1f} fps"
            elif g == "cs":
                frames, secs = 1045, round(1045 / fps, 3)
            elif g == "rt16":
                if kind == "timed":
                    i = next(rt_i)
                    if "rtnoprof" not in mut:
                        (out / "prof").mkdir(exist_ok=True)
                        shutil.copy(rtm / f"prof_rtm_{i:02d}.txt.stk.xz", out / "prof" / f"{name}.txt.stk.xz")
                    gl = sorted((rtm / "round" / f"rtm_{i:02d}").glob("*.log"))[0].read_text(errors="replace")
                    line = [l for l in gl.splitlines() if " frames, " in l and "seconds:" in l][-1]
                    if "rtgamewide" in mut and name == "rt16_r1":
                        f0 = float(line.split()[-2]) * 0.9
                        line = f"421 frames, {421 / f0:.1f} seconds: {f0:.1f} fps"
                    log.append(line)
                    fps = float(line.split()[-2])
                else:
                    log.append(f"421 frames, 4.1 seconds: {fps:.1f} fps")
                log.insert(0, f"GL_VERSION: 1.2 Mesa 6.2.2 [voodoo-cleanroom {VER[dll]}]")
            else:
                if not ("notag" in mut and g == "q3_16" and arm == "o"):
                    log.append(f"GL_VERSION: 1.2 Mesa 6.2.2 [voodoo-cleanroom {VER[dll]}]")
            icd = MD5[dll]
            if "badicd" in mut and name == "q2_r2":
                icd = MD5["o"]
            with open(d / "results.csv", "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=["title", "engine", "api", "avg_fps", "frames", "seconds",
                                                  "glide3x_md5", "icd_md5", "status", "notes"])
                w.writeheader()
                w.writerow({"title": g, "engine": engine, "api": "x", "avg_fps": f"{fps:.1f}", "frames": frames,
                            "seconds": secs, "glide3x_md5": glide_md5, "icd_md5": icd, "status": "ok",
                            "notes": notes})
            (d / f"{g}_cfg5.log").write_text("\n".join(log) + "\n")
            rec.append({"name": name, "title": cell[1], "res": cell[2], "depth": cell[3], "extra": cell[4],
                        "fps": round(fps, 1), "seconds": 1.0, "bench_rc": 0})
            barm = "o" if dll == "o" else ("c" if arm == "c" else "r")
            if "obad" in mut and rnd == "main_104":
                barm = "r"
            c2 = None
            if g == "d3":
                clean = kind == "proof" and "proofkill" not in mut and "c2quiet" not in mut
                end = D3END
                if name == "d3_proof" and "c2sum" in mut:
                    end = (1182384, 1189984, 1180000, 2000, 17, True)
                if "c2chunked" in mut:
                    end = (1182384, 1189984, 0, 1182384, 0, True)
                if name == "d3_proof" and "c2missing" in mut:
                    c2 = False
                if name == "d3_c1" and "c2off" in mut:
                    c2 = True
                ctx = d3_contexts(clean, end)
                b = lg.block(g, barm, ctx, detach=clean, c2=c2)
            elif g == "tse":
                tse_n += 1
                clean = tse_n != 2 and "c2quiet" not in mut      # the round's second TSE process: by force
                end = TSE_END if "c2chunked" not in mut else (1834, 1834, 0, 1834, 0, False)
                b = lg.block(g, barm, [end] if clean else [], detach=clean)
            else:
                b = lg.block(g, barm, [ZERO], detach=True)
            logb = (logb + b) if rnd.startswith("sys_") else b
            if "sysextra" in mut and name == "cs_o1":
                logb += lg.block("cs", "o", [ZERO])
        (rd / "round.json").write_text(json.dumps({"cells": rec}))
        (out / f"icdlog_{rnd}.log").write_text("\n".join(logb) + "\n")
    # Quake III shots
    W, H = 64, 48
    base = Image.frombytes("RGB", (W, H), bytes(rng.randrange(256) for _ in range(W * H * 3)))
    b16o = base.copy()
    for y in range(10, 30):
        for x in range(0, W, 3):
            b16o.putpixel((x, y), (1, 2, 3))
    b16r = base.copy()
    for y in range(10, 30):
        for x in range(1, W, 3):
            b16r.putpixel((x, y), (9, 9, 9))
    pics = {"q3r32": base, "q3o32": base, "q3o32b": base, "q3r32b": base, "q3r16": b16r, "q3o16": b16o,
            "q3t16": b16o, "q3t16b": b16o, "q3o16b": b16o, "q3r16b": b16r}

    def rows_changed(im, rows, col=(0, 0, 0)):
        im = im.copy()
        for y in rows:
            im.putpixel((5, y), col)
        return im
    if "pic32" in mut:                      # a real change: 10 rows, both 0.1.104 shots
        pics["q3o32"] = rows_changed(base, range(35, 45))
        pics["q3o32b"] = rows_changed(base, range(35, 45))
    if "noise32" in mut:                    # run-to-run noise: 2 rows in one shot
        pics["q3o32"] = rows_changed(base, (40, 41))
    if "pic16same" in mut:
        pics["q3r16"] = pics["q3r16b"] = b16o
    if "pic16noise" in mut:                 # TEXROUND moved only 2 rows: no more than noise
        pics["q3r16"] = pics["q3r16b"] = rows_changed(b16o, (40, 41))
    if "t16bad" in mut:                     # TEXROUND=0 not honoured in one shot
        pics["q3t16b"] = b16r
    for label, im in pics.items():
        arm = label[2]
        depth = label[3:5]
        d = out / "shots" / label
        d.mkdir(parents=True)
        im.save(d / "fb1.png")
        im2 = im.copy()
        im2.putpixel((0, 3), (255, 255, 255))           # a flip race in row 3
        im2.save(d / "fb2.png")
        (d / "run.json").write_text(json.dumps({"label": label, "lane": "quake3:allours", "depth": int(depth),
                                                "env": {"RETROGL_TEXROUND": "0"} if arm == "t" else {},
                                                "glide": f"OUR h5 glide3x (game-local) md5 {G[:8]}", "close": True}))
        (d / "game.log").write_text(f"GL_VERSION: 1.2 Mesa 6.2.2 [voodoo-cleanroom {VER['o' if arm == 'o' else 'r']}]\n")
        (out / f"icdlog_shot_{label}.log").write_text("\n".join(lg.block("q3_16", arm, [ZERO])) + "\n")
    # DOOM 3 frames: mostly closed by force (the trilist gate: 5 of 6), so the two pre-demo contexts' zeros
    if "nod3" not in mut:
        sd = out / "shots_d3"
        sd.mkdir()
        for tag in ("on1", "on2", "off1", "off2"):
            arm = "r" if tag.startswith("on") else "c"
            for i in range(7):
                if i == 6 and tag == "on2" and "d3short" in mut:
                    continue
                if i >= 5 and "d3drift" not in mut:
                    im = base
                else:
                    r2 = random.Random(f"{tag}-{i}")
                    im = Image.frombytes("RGB", (W, H), bytes(r2.randrange(256) for _ in range(W * H * 3)))
                if "d3changed" in mut and i == 5 and arm == "c":
                    im = base.copy()
                    im.putpixel((3, 3), (0, 0, 0))
                im.save(sd / f"{tag}_640x480_{i}.png")
            (sd / f"{tag}_qconsole.log").write_text("GL_VERSION: 1.2 Mesa 6.2.2 [voodoo-cleanroom 0.1.105]\n")
            closed = "closed cleanly" if tag == "on2" else "still running 10 s after WM_CLOSE - forcing it"
            (out / f"d3frames_{tag}.log").write_text(f"system ICD {MD5['r'][:8]} (unchanged by this run)\n{closed}\n"
                                                     f"removed C:\\Games\\Doom3\\glide3x.dll (folder listed: gone)\n")
            barm = "r" if ("offon" in mut and arm == "c") else arm
            clean = tag == "on2" and "c2quiet" not in mut
            end = (1182384, 1189984, 0, 1182384, 0, True) if "c2chunked" in mut else D3END
            (out / f"icdlog_d3f_{tag}.log").write_text(
                "\n".join(lg.block("d3", barm, d3_contexts(clean, end), detach=clean)) + "\n")
    (out / "box_state_after.txt").write_text("BOX STATE: as found\n" if "box" not in mut else
                                             "BOX STATE: 1 difference(s): x\n")
    (out / "local_glides_after.txt").write_text("LOCAL GLIDES: none - as found\n")
    base_line = ("BASELINE: ICD c8a1f86d everywhere, system32 Glide 877684c2 - put back at the end" if "baseB" in mut
                 else "BASELINE: ICD aa5b20e2 everywhere, system32 Glide d2c099dc - put back at the end")
    (out / "box_state_before.txt").write_text(base_line + "\n")


if __name__ == "__main__":
    main()
