#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""q2replay.py LOG OUT [--cull MODE] - a g2rec log's draws as input for the fork's packet oracle.

Every grDrawTriangle and grDrawPolygonVertexList in LOG (a g2rec FAKE-mode log, e.g. Quake II's
demo1 under Wine with mglx in step B) is written to OUT as the oracle's directives
(glide2x/cvg/glide/pktref/README.md): "state paramIndex=0x.. cull=..." whenever the layout
changes, then each vertex as "v @x @y z=@.. r=@.. ..." with the 15 GrVertex floats as logged
(bit-exact, "@" + hex), then "tri" or "poly". The layout is the one g2rec logged on its last
"@xport layout" line before the call, and the cull mode is read from that line's cullStripHdr,
exactly as voodoo2/tools/pktdiff.py's run_oracle converts step B's calls.
--cull negative|positive replaces the logged cull mode on every draw (Quake II over mglx culls
in software, so Glide's own cull is always "disable" there): a SYNTHETIC replay, which runs
the same vertices through Glide's culling code. Prints counts; exit 1 on a call it cannot read.
"""
import re
import sys

GRVERTEX = ("x", "y", "z", "r", "g", "b", "ooz", "a", "oow", "s0", "t0", "w0", "s1", "t1", "w1")
CULL, NEG, NOPP = 1 << 23, 1 << 24, 1 << 25
CULL_BY_BITS = {NOPP: "disable", CULL | NEG: "negative", CULL: "positive"}
LAYOUT_RE = re.compile(r"^@xport layout .*paramIndex=0x([0-9a-f]+) .*cullStripHdr=0x([0-9a-f]+)")
DRAWS = {"grDrawTriangle": "tri", "grDrawPolygonVertexList": "poly"}
OTHER = ("grDrawLine", "grDrawPoint", "grDrawPolygon", "grDrawPlanarPolygon",
         "grDrawPlanarPolygonVertexList", "grAADrawTriangle", "grAADrawPolygon",
         "grAADrawPolygonVertexList", "grAADrawLine", "grAADrawPoint")


def main():
    log, out = sys.argv[1], sys.argv[2]
    force = None
    if len(sys.argv) == 5 and sys.argv[3] == "--cull" and sys.argv[4] in ("negative", "positive"):
        force = sys.argv[4]
    elif len(sys.argv) != 3:
        sys.exit(__doc__)
    layout, cur = None, None
    pend = None                                  # [name, n, [vertex tuples], lineno]
    n = {"tri": 0, "poly": 0, "verts": 0, "layouts": 0, "states": 0, "other_draws": 0}
    bad = []

    def flush(fo):
        nonlocal pend, cur
        if pend is None:
            return
        name, k, verts, ln = pend
        pend = None
        if layout is None:
            bad.append("%d: %s before any @xport layout line" % (ln, name))
            return
        if len(verts) != k or any(len(v) != 15 for v in verts):
            bad.append("%d: %s with %d vertex line(s) for %d" % (ln, name, len(verts), k))
            return
        cull = force or CULL_BY_BITS.get(layout[1] & (CULL | NEG | NOPP))
        if cull is None:
            bad.append("%d: cullStripHdr 0x%08x has no cull mode" % (ln, layout[1]))
            return
        if (layout[0], cull) != cur:
            cur = (layout[0], cull)
            fo.write("state paramIndex=0x%02x cull=%s\n" % cur)
            n["states"] += 1
        for v in verts:
            fo.write("v @%08x @%08x " % (v[0], v[1]) +
                     " ".join("%s=@%08x" % (GRVERTEX[j], v[j]) for j in range(2, 15)) + "\n")
        fo.write(DRAWS[name] + "\n")
        n[DRAWS[name]] += 1
        n["verts"] += len(verts)

    with open(log, "rb") as fh, open(out, "w") as fo:
        for ln, raw in enumerate(fh, 1):
            line = raw.decode("latin-1").rstrip("\r\n")
            if not line:
                continue
            if line[0] == ".":
                if pend is not None and line.startswith(".v "):
                    pend[2].append(tuple(int(t, 16) for t in line.split()[1:]))
                continue
            flush(fo)
            if line.startswith("@xport layout"):
                m = LAYOUT_RE.match(line)
                if not m:
                    bad.append("%d: an @xport layout line g2rec does not write" % ln)
                    continue
                layout = (int(m.group(1), 16), int(m.group(2), 16))
                n["layouts"] += 1
                continue
            if line[0] in "@#!":
                continue
            name = line.split(" ", 1)[0]
            if name in DRAWS:
                if line.endswith(" +trunc"):
                    bad.append("%d: %s is cut (+trunc)" % (ln, name))
                    continue
                k = 3 if name == "grDrawTriangle" else int(line.split()[1])
                pend = [name, k, [], ln]
            elif name in OTHER:
                n["other_draws"] += 1
        flush(fo)
    print("q2replay: %s -> %s: %d grDrawTriangle, %d grDrawPolygonVertexList, %d vertices, "
          "%d layout line(s), %d state directive(s), %d other draw call(s), cull %s" % (
              log, out, n["tri"], n["poly"], n["verts"], n["layouts"], n["states"],
              n["other_draws"], force or "as logged"))
    for b in bad[:10]:
        print("q2replay: !!! " + b)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
