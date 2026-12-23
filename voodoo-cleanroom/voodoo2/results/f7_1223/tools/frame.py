#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""frame.py - what emit_x87u.S's bodies would cost a frame on .243, by the P5 model scaled by the
factors the existing x87 bodies measured there (plan F7, 2026-12-23; clean-room lane, mglx).

    python3 frame.py <cost243.json> <reweight.txt> <p5u.txt>

cost243.json is plan c's (voodoo2/results/mglx1223/pkttime/): the reference frame, and each
layout's measured .243 rate and vertices a frame under the build as it is. reweight.txt gives the
model's figure for pass UX over the whole recording, and the three factors (.243 over the model,
recording column): x87_7's packed pass (low), x87_9's (central) and x87_9's packed pass (high).
p5u.txt gives the model's FIFO bus wait a vertex (clk/v+bus less clk/v), which pkttime cannot see.
A body's rate is its model figure times the factor; the 5-word layout keeps its measured rate.
Arithmetic on an estimate: nothing here is a timing."""
import json
import re
import sys

cost = json.load(open(sys.argv[1]))
rew = open(sys.argv[2]).read().splitlines()
p5u = open(sys.argv[3]).read().splitlines()

ref = cost["ref_frame_clocks"]
rows = {r["pmask"]: r for r in cost["assumptions"]["as_built"]["rows"]}
built = sum(r["clocks_per_vertex"] * r["vertices_per_frame"] for r in rows.values())


def rew_row(pas, pm):
    for ln in rew:
        f = ln.split()
        if len(f) > 2 and f[0] == pas and f[1] == pm:
            return ln
    raise SystemExit("reweight.txt has no %s %s row" % (pas, pm))


def rec_model(pas, pm):
    """the model's figure over the recording: the third number after the '|'"""
    return float(rew_row(pas, pm).split("|")[1].split()[2])


def factor(pas, pm):
    """the recording factor, as reweight.txt prints it (3 decimals)"""
    return float(re.findall(r"x(\d+\.\d+)", rew_row(pas, pm))[-1])


def bus(pas, pm):
    for ln in p5u:
        f = ln.split()
        if len(f) > 9 and f[0] == pas and f[1] == pm:
            return float(f[9]) - float(f[8])
    raise SystemExit("p5u.txt has no %s %s row" % (pas, pm))


m10, m9 = rec_model("UX", "0x0000bc00"), rec_model("UX", "0x0002b800")
v10 = rows["0x0000bc00"]["vertices_per_frame"]
v9 = rows["0x0002b800"]["vertices_per_frame"]
v5 = rows["0x0000a000"]["vertices_per_frame"]
r10 = rows["0x0000bc00"]["clocks_per_vertex"]
r9 = rows["0x0002b800"]["clocks_per_vertex"]
r5 = rows["0x0000a000"]["clocks_per_vertex"]
b10 = bus("UX", "0x0000bc00")
b9x, b9o = bus("UX", "0x0002b800"), bus("UA", "0x0002b800")
extra = b10 * v10 + (b9x - b9o) * v9   # the 10-word C path waits 0 for the bus in the model

print("emit_x87u.S on .243 by the P5 model x the x87 bodies' measured factors (est, not a timing)")
print("reference frame %.0f clocks; as built (plan c, measured) %.0f = %.1f %% of it"
      % (ref, built, 100 * built / ref))
print("model over the recording, pass UX: x87_10 %.1f, a9 %.1f clocks a vertex" % (m10, m9))
print("bus a vertex (model): x87_10 %.1f, a9 %.1f, x87_9 %.1f, 10-word C 0; under asmu %.0f clocks "
      "a frame more = %.2f %% of the reference frame" % (b10, b9x, b9o, extra, 100 * extra / ref))
for name, pas, pm in (("low (x87_7, PA 7 w)", "PA", "0x1000bc00"),
                      ("central (x87_9, UA 9 w)", "UA", "0x0002b800"),
                      ("high (x87_9, PA 9 w)", "PA", "0x0002b800")):
    f = factor(pas, pm)
    p10, p9 = m10 * f, m9 * f
    fr = p10 * v10 + p9 * v9 + r5 * v5
    s10, s9 = (r10 - p10) * v10, (r9 - p9) * v9
    print("%-24s x%.3f: x87_10 %.1f (%.3f of C's %.1f), a9 %.1f (%.3f of x87_9's %.1f); frame %.0f;"
          " saves %.0f = %.2f %% (x87_10 %.0f = %.2f %%, a9 %.0f = %.2f %%); in game less the bus "
          "%.2f %%; UA - UX on .243 %.1f" % (
              name, f, p10, p10 / r10, r10, p9, p9 / r9, r9, fr, built - fr, 100 * (built - fr) / ref,
              s10, 100 * s10 / ref, s9, 100 * s9 / ref, 100 * (built - fr - extra) / ref, r10 - p10))
g = 0.03 * ref
print("the 3 %% rule: %.0f clocks a frame = %.2f a ten-word vertex; with the bus %.2f (C.1); "
      "the frame share it needs with the bus: %.2f %% (C.3)"
      % (g, g / v10, g / v10 + b10, 100 * (g + extra) / ref))
