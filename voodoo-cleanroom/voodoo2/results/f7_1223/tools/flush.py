#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""flush.py - where x87_10's FIFO bus stall falls: TRIS packets against strip and fan packets
(plan F7's review, 2026-12-23, finding p5-flush-remedy-overstated; clean-room lane, mglx).

    python3 flush.py <minigl/tools> <dis.txt> <demo1u.trace>

For every traced call of pass UX on the 10-word layout (0x0000bc00), p5model.py times the call
twice: once with pktcost.FifoStores (every MOV store through EDI that is not a drain into the
stack sink counts as a FIFO word, 7.56 clocks a word, two write buffers) and once with no bus.
The difference is the call's bus stall. A call is a TRIS call when it runs the TRIS loop's
pointer compare (cmp ebp,[esp+0x90] in _mgl_pkt_x87_10); every other call is a strip or fan.
The stall is summed by kind and divided by the packets and vertices the trace index records.
An estimate by p5model.py's rules, not a timing."""
import sys

sys.path.insert(0, sys.argv[1])
import p5model as P  # noqa: E402
import pktcost  # noqa: E402

dis, trace = sys.argv[2], sys.argv[3]
ins = P.load_disasm(open(dis).read())
calls = P.read_trace(open(trace, "rb").read())
index = P.read_index(open(trace + ".idx", "rb").read())
skip = ("_pt_one.isra.0", "_pt_one", "_tr_put")
tris_cmp = [a for a, i in ins.items()
            if i.func == "_mgl_pkt_x87_10" and "cmp    ebp,DWORD PTR [esp+0x90]" in i.text]
print("x87_10's FIFO bus stall by packet kind (pass UX, layout 0x0000bc00; p5model.py with and "
      "without pktcost.FifoStores)")
print("TRIS loop compare at", [hex(a) for a in tris_cmp])
mb, mn = P.Model(ins, pktcost.FifoStores()), P.Model(ins, None)
agg = {}
for cid, eips in calls:
    r = index.get(cid)
    if r is None or r["pass_"] != 4 or r["pm"] != 0xbc00:
        continue
    with_bus = mb.run(eips, skip)
    without = mn.run(eips, skip)
    cb = with_bus[0] if isinstance(with_bus, tuple) else with_bus
    cn = without[0] if isinstance(without, tuple) else without
    kind = "tris" if any(e in tris_cmp for e in eips) else "strip/fan"
    a = agg.setdefault(kind, [0, 0, 0, 0.0])
    a[0] += 1
    a[1] += r["pkts"]
    a[2] += r["verts"]
    a[3] += cb - cn
for k in sorted(agg):
    c, p, v, b = agg[k]
    print("%-9s calls %d packets %d vertices %d (%.1f a packet) bus %.0f (%.0f a packet, %.1f a "
          "vertex)" % (k, c, p, v, v / max(p, 1), b, b / max(p, 1), b / max(v, 1)))
print("sum bus %.0f over %d calls, %d vertices"
      % (sum(a[3] for a in agg.values()), sum(a[0] for a in agg.values()),
         sum(a[2] for a in agg.values())))
