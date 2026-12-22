#!/usr/bin/env python3
r"""d3frames.py - ../../perf_1220/trilist/gate/d3shots_tl.py, writing into THIS folder (clean-room lane,
ICD 0.1.105 release gate, 2026-12-22).

d3shots_tl.py plays DOOM 3's demo1 (stock DOOM3.exe) on the box's system ICD, which must already be
the one named by --want-icd, with a Glide staged beside DOOM3.exe, and has the engine take its own
screenshots at fixed demo frames (`+wait 300 +screenshot` seven times). It saves the PNGs and the
console log in `<its own folder>/shots_d3`. This runs that code unchanged, loaded as a module, with
its folder pointed here (the module global HERE), so this gate's frames land in icd0105/shots_d3 and
the TRILIST gate's evidence is not touched. The arguments are d3shots_tl.py's own.

  d3frames.py --tag on1 --glide <h5 glide3x.dll> --want-icd a73eb2b5 --cvar image_useNormalCompression=1
              [--env RETROGL_COMPACT2=0] [--res 640x480] [--waits 300,300,...]

Whatever d3shots_tl.py does to the box, this does: it refuses unless the system ICD is --want-icd and
no glide3x.dll is already beside DOOM3.exe, and it removes the Glide it staged in a `finally`.

d3shots_tl.py itself returns normally when screenshots are missing ("!!! n of 7 screenshots") or the
staged Glide could not be removed, so a short run used to end with exit 0. This exits 1 then: unless
this run saved one PNG per --waits entry (<tag>_<res>_0.png to _<n-1>, written since it started) and
d3shots_tl.py said the staged Glide is gone ("(folder listed: gone)"). run_gate.sh stops the gate on
that, and gatesum.py gives the frames NO VERDICT, which decides.
"""
import argparse
import asyncio
import contextlib
import importlib.util
import io
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parents[1] / "perf_1220" / "trilist" / "gate" / "d3shots_tl.py"


def load():
    spec = importlib.util.spec_from_file_location("d3shots_tl", SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Tee(io.TextIOBase):
    """d3shots_tl.py's output, printed as it comes and kept"""

    def __init__(self, out):
        self.out, self.kept = out, []

    def write(self, s):
        self.out.write(s)
        self.kept.append(s)
        return len(s)

    def flush(self):
        self.out.flush()


def frames_saved(folder, tag, res, since):
    """sorted names of this run's frames: <tag>_<res>_<i>.png written at or after `since`"""
    return sorted(f.name for f in folder.glob(f"{tag}_{res}_*.png") if f.stat().st_mtime >= since - 2)


def problems(names, tag, res, n, said):
    want = [f"{tag}_{res}_{i}.png" for i in range(n)]
    out = []
    if names != want:
        out.append(f"{len(names)} of the {n} frames saved ({', '.join(sorted(set(want) - set(names))[:4]) or '-'} "
                   f"missing{'; not expected: ' + ', '.join(sorted(set(names) - set(want))[:4]) if set(names) - set(want) else ''})")
    if "(folder listed: gone)" not in said:
        out.append("d3shots_tl.py did not say the staged Glide is gone from beside DOOM3.exe")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--glide", required=True, help="the h5 glide3x.dll to stage beside DOOM3.exe")
    ap.add_argument("--want-icd", required=True, help="md5 prefix the box's system ICD must already be")
    ap.add_argument("--res", default="640x480")
    ap.add_argument("--waits", default="300,300,300,300,300,300,300")
    ap.add_argument("--env", action="append", default=[], metavar="KEY=VAL")
    ap.add_argument("--cvar", action="append", default=[], metavar="NAME=VAL")
    a = ap.parse_args()
    if not Path(a.glide).is_absolute():
        ap.error("--glide must be an absolute path")
    n = len([x for x in a.waits.split(",") if x.strip()])
    mod = load()
    mod.HERE = HERE
    since = time.time()
    tee = Tee(sys.stdout)
    with contextlib.redirect_stdout(tee):
        asyncio.run(mod.main(a))
    probs = problems(frames_saved(HERE / "shots_d3", a.tag, a.res, since), a.tag, a.res, n, "".join(tee.kept))
    for p in probs:
        print(f"!!! d3frames {a.tag}: {p}")
    print(f"D3FRAMES {a.tag}: " + ("all %d frames saved, the staged Glide gone" % n if not probs else
                                   "NOT WHOLE - this run cannot be judged"))
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main())
