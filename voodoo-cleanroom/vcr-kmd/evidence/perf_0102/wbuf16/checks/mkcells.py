#!/usr/bin/env python3
"""mkcells.py - the plan of the W-buffer step (perf_0102/wbuf16, clean-room lane, 2027-01-02): every fps
piece (one v56k_aa_round.py invocation) and every frozen frame, written as cells_<piece>.json,
pieces.txt and shots.txt. The plan is data, so run_step.sh and gatesum.py read the same files; --check
says whether the committed files are this plan (run_step.sh refuses to start otherwise).

    mkcells.py --write <step dir>      write cells_*.json, pieces.txt and shots.txt
    mkcells.py --check <step dir>      exit 1 unless the files on disk are exactly what --write writes

ARMS. Z = 0.1.106-wbuf16 584e701b with RETROGL_WBUFFER unset (the Z-buffer, 0.1.106's depth),
W = the SAME DLL with RETROGL_WBUFFER=1 (the W-buffer on a 16-bit depth, 16-bit colour context).
A = 0.1.106-pgo124h 5599d4d2, the box's own ICD: one reference frame (is Z today's picture?) and the
put-back. A is a PGO build and Z a plain one, so their fps are NOT compared (perf_0102/icd0107trilin:
a PGO layout alone moved Quake II 8 %); the fps question is W against Z, one DLL, one environment
variable.

FPS PIECES, all at 1024x768x16 (the W-buffer applies only to a 16-bit colour, 16-bit depth context):
Quake III (bilinear pin, as the smoke set), RtCW (bilinear pin), Quake II. Rounds Z1 W1 Z2 W2,
alternating so a drift of the box shows as Z1 != Z2; each piece a warm run and one timed run a title.
The first piece safe-reboots into cfg 5, every other is --no-reboot.

FROZEN FRAMES (wbshot.py, fbshot --clut at 16 bpp, 2D layer off): Quake III `demo four` frozen after
300 and 900 timedemo frames, RtCW's wolfbench after 300 and 600, Quake II demo1.dm2 after 200 frames.
Each view: Z, W, and Z again (the control: the method can tell "same"); Quake III's first view also A.
The views were chosen without seeing the box (the far distance is where a 16-bit Z-buffer runs out of
steps): README.md says how to read them.
"""
import json
import sys
from pathlib import Path

RT_BI = ["--cvar", "r_textureMode=GL_LINEAR_MIPMAP_NEAREST", "--cvar", "r_ext_compressed_textures=1",
         "--cvar", "nextdemo=quit"]
Q3_BI = ["--cvar", "r_ext_compressed_textures=0"]
W_ENV = ["--env", "RETROGL_WBUFFER=1"]
# title key -> (bench title, res, depth, args)
TITLES = [("q3_16", "quake3:retrogl", "1024x768", 16, Q3_BI),
          ("rt16", "rtcw:retrogl", "1024x768", 16, RT_BI),
          ("q2_16", "quake2:retrogl", "1024x768", 16, [])]
ROUNDS = [("z1", "Z"), ("w1", "W"), ("z2", "Z"), ("w2", "W")]
# views: (view, wbshot title, --at frames)
VIEWS = [("q3a", "quake3", 300), ("q3b", "quake3", 900), ("rta", "rtcw", 300), ("rtb", "rtcw", 600),
         ("q2a", "quake2", 200)]
A_VIEWS = ("q3a",)


def plan():
    """[(piece, arm, reboot, [cells])] in run order."""
    out = []
    for rnd, arm in ROUNDS:
        cells = []
        for key, t, res, depth, args in TITLES:
            a = list(args) + (W_ENV if arm == "W" else [])
            cells.append([f"{key}_warm", t, res, depth, a])
            cells.append([f"{key}_{rnd}", t, res, depth, a])
        out.append((f"fps_{rnd}", arm, not out, cells))
    return out


def shots():
    """[(label, arm, title, at)] in run order: per view Z, W, Z again (control), A where asked."""
    out = []
    for view, title, at in VIEWS:
        out += [(f"{view}_Z", "Z", title, at), (f"{view}_W", "W", title, at), (f"{view}_Zr", "Z", title, at)]
        if view in A_VIEWS:
            out.append((f"{view}_A", "A", title, at))
    return out


def files():
    f = {}
    lines = ["# <piece> <arm Z|W> <reboot 1|0> <cells file> - written by checks/mkcells.py --write"]
    for piece, arm, reboot, cells in plan():
        name = f"cells_{piece}.json"
        f[name] = json.dumps(cells, indent=1) + "\n"
        lines.append(f"{piece} {arm} {int(reboot)} {name}")
    f["pieces.txt"] = "\n".join(lines) + "\n"
    sl = ["# <label> <arm A|Z|W> <wbshot title> <--at frames> - written by checks/mkcells.py --write"]
    sl += [f"{lab} {arm} {title} {at}" for lab, arm, title, at in shots()]
    f["shots.txt"] = "\n".join(sl) + "\n"
    return f


def main(argv):
    if len(argv) != 3 or argv[1] not in ("--write", "--check"):
        raise SystemExit(__doc__)
    d = Path(argv[2])
    want = files()
    if argv[1] == "--write":
        for old in d.glob("cells_*.json"):
            if old.name not in want:
                old.unlink()
        for n, text in want.items():
            (d / n).write_text(text)
        print(f"wrote {len(want)} files ({len(plan())} pieces, {len(shots())} shots)")
        return 0
    bad = [n for n, text in want.items() if not (d / n).is_file() or (d / n).read_text() != text]
    bad += [p.name for p in d.glob("cells_*.json") if p.name not in want]
    if bad:
        print("NOT THE PLAN: " + ", ".join(sorted(bad)))
        return 1
    print(f"plan OK: {len(plan())} pieces, {len(shots())} shots")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
