#!/usr/bin/env python3
"""Make a synthetic xstrips gate folder that must PASS xssum.py, with every ICD log line rendered from
the format strings in the branch's own fxapi.c (so the summary's regexes are checked against the source).
Part of the gate's offline self-test (run_selftest.sh); it reads nothing from a box.

    mkgood.py <out dir> <the fork's fxapi.c, as built> <evidence dir (for the cells_xs_*.json)>
"""
import json, re, shutil, sys
from pathlib import Path

out, fxapi, ev = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
src = fxapi.read_text(encoding="latin-1")


def literal_after(marker):
    """the adjacent C string literals of the rgl_log call whose format starts with `marker`, joined"""
    i = src.index('rgl_log("' + marker)
    j = src.index(";", i)
    call = src[i:j]
    lits = re.findall(r'"((?:[^"\\]|\\.)*)"', call)
    return lits


def fmt_of(marker):
    lits = literal_after(marker)
    # the format: the literals up to the first one that closes the format argument (followed by ',')
    i = src.index('rgl_log("' + marker)
    body = src[i + len("rgl_log("):]
    m = re.match(r'\s*((?:"(?:[^"\\]|\\.)*"\s*)+),', body)
    return "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', m.group(1)))


TOTALS = fmt_of("strip totals:").replace("%lu", "%d")
LAST = fmt_of("strip last frame:").replace("%lu", "%d")
BUILDER = fmt_of("strips: RETROGL_STRIPS=").replace("%lu", "%d")
blits = "".join(literal_after("strips: RETROGL_STRIPS="))
REASON = {}
for key, start in (("d3", "an indexed GL_TRIANGLES list goes to Glide as a list: strips stay off in"),
                   ("off", "an indexed GL_TRIANGLES list goes to Glide as a list"),
                   ("exact", "an indexed GL_TRIANGLES list goes to Glide as fans wherever"),
                   ("0.1.102", "an indexed GL_TRIANGLES list goes to Glide as strips wherever")):
    assert start in blits, key
REASON["d3"] = ("an indexed GL_TRIANGLES list goes to Glide as a list: strips stay off in"
                " DOOM 3 (RETROGL_EMULATE's scope, or the image is doom3*.exe)")
REASON["off"] = "an indexed GL_TRIANGLES list goes to Glide as a list"
REASON["exact"] = ("an indexed GL_TRIANGLES list goes to Glide as fans wherever its triangles"
                   " in a row are a fan's own triples (pivot, the last one's third vertex, a"
                   " new one) with no y tie, no area in doubt and no triangle Glide culls - the"
                   " order the setup sees is the list's - the rest as lists")
REASON["0.1.102"] = ("an indexed GL_TRIANGLES list goes to Glide as strips wherever this many"
                     " triangles in a row chain, the rest as lists - 0.1.102's builder, NOT"
                     " exact (for an A/B)")
for k, v in REASON.items():
    assert v in blits, k   # every reason is the source's own text
assert BUILDER == "strips: RETROGL_STRIPS=%d%s (fxstrip.h) %s - %s", BUILDER

EXES = {"quake3": r"C:\Games\Quake3-TeamArena\quake3.exe",
        "wolf": r"C:\Games\ReturnToCastleWolfenstein\WolfMP.exe",
        "doom3": r"C:\Games\Doom3\DOOM3.exe",
        "tse": r"C:\Games\SeriousSamSecondEncounter\Bin\SeriousSam.exe"}
pid = [500]


def block(exe, arm, exited="FreeLibrary", fans=(9000, 2000, 1200), last=(300, 120, 500, 40, 0, 0),
          contexts=1, d3=False):
    """one process's lines: ATTACH, the builder line per context, DETACH, the exit lines"""
    pid[0] += 4
    p = pid[0]
    word = {"x": "exact", "o": "off", "s": "0.1.102"}[arm] if not d3 else "off"
    val = {"x": 2, "o": 0, "s": 2}[arm] if not d3 else 0
    reason = REASON["d3"] if d3 else REASON[word]
    L = [f"### DllMain PROCESS_ATTACH: retrogl LOADED by '{exe}' (pid={p}) ###",
         "  host process: whatever", "  glide3x.dll: C:\\Games\\glide3x.dll"]
    for _ in range(contexts):
        L.append(BUILDER % (val, "", word, reason))
        L.append("ubcolor: RETROGL_UBCOLOR=1 (fxubcol.h) - x")
    if exited:
        L.append(f"### DllMain PROCESS_DETACH: retrogl {'process exit' if exited == 'exit' else 'FreeLibrary'} (pid={p}) ###")
        if val:
            tris, fanned, nfans = fans
            stripped, strips = (3000, 900) if arm == "s" else (0, 0)
            if arm == "s":
                fanned, nfans = 0, 0
            L.append(TOTALS % (stripped, tris, strips, fanned, nfans, 77, 5, 3, 2))
            swap, lf_fanned, lf_tris, lf_fans, lf_str, lf_strips = last
            if arm == "s":
                lf_fanned, lf_fans, lf_str, lf_strips = 0, 0, 200, 60
            L.append(LAST % (swap, lf_fanned, lf_tris, lf_fans, lf_str, lf_strips))
        L.append("cleangraphics: process exit -> grGlideShutdown()")
        L.append("cleangraphics: grGlideShutdown returned")
    return L


def write(rel, lines):
    f = out / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("\r\n".join(lines) + "\r\n", encoding="latin-1")


if out.exists():
    shutil.rmtree(out)
out.mkdir(parents=True)
shutil.copy(ev / "cells_xs_tse.json", out / "cells_xs_tse.json")

# rounds: fps
def rnd(name, cells_file, fps_of):
    cells = json.loads((ev / cells_file).read_text())
    rec = {"cells": [{"name": c[0], "title": c[1], "res": c[2], "depth": c[3], "extra": c[4],
                      "fps": fps_of(c[0])} for c in cells]}
    (out / f"round_{name}").mkdir(parents=True, exist_ok=True)
    (out / f"round_{name}" / "round.json").write_text(json.dumps(rec))
    return cells

def fps(name):
    arm = re.search(r"_([xos])\d+$", name)
    return 100.0 + {"x": 1.0, "o": 0.0, "s": 0.5}[arm.group(1)] if arm else 99.0

rnd("xs_main", "cells_xs_main.json", fps)
rnd("xs_rt", "cells_xs_rt.json", fps)
rnd("xs_d3", "cells_xs_d3.json", fps)
tse_cells = rnd("xs_tse", "cells_xs_tse.json", fps)

write("icdlog_main.log", block(EXES["quake3"], "x"))
write("icdlog_rt.log", block(EXES["wolf"], "x", exited="exit"))
write("icdlog_d3.log", block(EXES["doom3"], "x", exited=None, contexts=3, d3=True))

# TSE: one block per cell in order; tse_o1 terminated (no exit lines needed), tse_x2 FORCE-killed
lines = []
for c in tse_cells:
    name = c[0]
    env = dict(kv.split("=", 1) for f, kv in zip(c[4], c[4][1:]) if f == "--env")
    arm = {"0": "o", "2": "s"}.get(env.get("RETROGL_STRIPS"), "x")
    exited = None if name in ("tse_o1", "tse_x2") else "exit"
    lines += block(EXES["tse"], arm, exited=exited)
    note = ("[11:47:31]     !! SeriousSam.exe was still running 10 s after WM_CLOSE and was FORCE-killed"
            if name in ("tse_x2", "tse_o1") else "[11:47:31]   closed")
    write(f"round_xs_tse/{name}.log", ["[11:40:00] cell " + name, note])
write("icdlog_tse.log", lines)

# shots
SHOTS = {"q3x32": ("quake3", "x", 32), "q3o32": ("quake3", "o", 32), "q3s32": ("quake3", "s", 32),
         "q3o32b": ("quake3", "o", 32), "q3x16": ("quake3", "x", 16), "q3o16": ("quake3", "o", 16),
         "q3s16": ("quake3", "s", 16), "rtx16": ("wolf", "x", 16), "rto16": ("wolf", "o", 16),
         "rts16": ("wolf", "s", 16)}
for label, (exe, arm, depth) in SHOTS.items():
    write(f"icdlog_shot_{label}.log", block(EXES[exe], arm))
    env = {} if arm == "x" else {"RETROGL_STRIPS": {"o": "0", "s": "2"}[arm]}
    (out / "shots" / label).mkdir(parents=True, exist_ok=True)
    (out / "shots" / label / "run.json").write_text(json.dumps(
        {"label": label, "depth": depth, "env": env, "close": True, "still": True}))

pairs = [("q3o32", "q3o32b", 0), ("q3x32", "q3o32", 0), ("q3o32", "q3s32", 7), ("q3x16", "q3o16", 0),
         ("q3o16", "q3s16", 5), ("rtx16", "rto16", 0), ("rto16", "rts16", 3)]
fl = []
for a, b, n in pairs:
    fl.append(f"{a} vs {b}: {n} pixel(s) differ in {min(n, 5)} of 740 rows compared "
              f"(1024x768; 9 and 19 rows left out as flip races)" + ("; first rows 78, 114" if n else ""))
(out / "framecmp.txt").write_text("\n".join(fl) + "\n")
print(f"made {out}")
