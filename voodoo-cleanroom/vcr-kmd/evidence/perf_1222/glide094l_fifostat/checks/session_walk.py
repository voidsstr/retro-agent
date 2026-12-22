#!/usr/bin/env python3
r"""session_walk.py - where FIFO write sessions open and close in the h5 Glide source, read from
the PREPROCESSED translation units (clean-room lane, perf_1222/glide094l_fifostat). Host only.

The trace calls a session's start in GR_CHECK_FOR_FENCE (inside GR_SET_EXPECTED_SIZE) and its end
in GR_CHECK_SIZE. In the FIFOSTAT release build GR_END holds no GR_CHECK_SIZE, so a session that
only GR_END used to end is closed by the next room check instead and recorded NOEND. This walk
finds those, lexically: in each function body it follows _grFifoStatStart( / _grFifoStatEnd( /
_fsApiEnd( in text order and reports
  - "closed by GR_END": a session open when GR_END is reached  -> NOEND in this build;
  - "start while open": a room check with a session already open (a pre-reservation) -> the
    earlier one becomes NOEND;
  - "open at function end": a session still open at the closing brace (grCheckForRoom).
It is a TEXT walk, not a control-flow analysis: a branch that skips an end is not seen.

Input: the .c files preprocessed with the build's own flags (Makefile.mingw CFLAGS + the
generated fxgasm.h and fxbldno.h; i686-w64-mingw32-gcc -E ... -DGLIDE_USE_C_TRISETUP), from a
copy of the branch's src/ in which fxglide.h's FIFOSTAT GR_END line reads
    #define GR_END()        {_fsApiEnd(gc); GR_TRACE_EXIT(myName);}
so the walk can see each entry point's exit.

    python3 checks/session_walk.py <dir with *.i>
"""
import glob
import re
import sys
from collections import Counter


def walk(paths):
    res = Counter()
    detail = []
    pat = re.compile(r"_grFifoStatStart\s*\(|_grFifoStatEnd\s*\(|_fsApiEnd\s*\(|[A-Za-z_]\w*(?=\s*\()|\{|\}|;")
    for f in paths:
        s = re.sub(r"^#.*$", "", open(f, encoding="latin-1").read(), flags=re.M)
        depth = 0
        fname = last_ident = None
        open_ = False
        for m in pat.finditer(s):
            t = m.group(0)
            if t == "{":
                if depth == 0:
                    fname, open_ = last_ident, False
                depth += 1
            elif t == "}":
                depth -= 1
                if depth == 0:
                    if open_:
                        res["open at function end"] += 1
                        detail.append((f, fname, "open at function end"))
                    fname = None
            elif depth == 0:
                if re.match(r"[A-Za-z_]", t):
                    last_ident = t
            elif t.startswith("_grFifoStatStart"):
                if open_:
                    res["start while open"] += 1
                    detail.append((f, fname, "start while open"))
                open_ = True
                res["start"] += 1
            elif t.startswith("_grFifoStatEnd"):
                res["explicit end" if open_ else "end with none open"] += 1
                open_ = False
            elif t.startswith("_fsApiEnd"):
                if open_:
                    res["closed by GR_END"] += 1
                    detail.append((f, fname, "closed by GR_END"))
                else:
                    res["GR_END idle"] += 1
                open_ = False
    return res, detail


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    res, detail = walk(sorted(glob.glob(sys.argv[1].rstrip("/") + "/*.i")))
    print(dict(res))
    for f, fn, what in detail:
        print(f.rsplit("/", 1)[-1], fn, what)
