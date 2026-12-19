#!/usr/bin/env python3
"""fifoscan.py - tally the triangle packets in vmsup.py snapshots.

    python3 fifoscan.py <dir> [--quads]

For every snapN.bin / snapN.json (and fbmem.bin / fbmem.json) in <dir>, walk
the CMDFIFO from its base through everything written this lap (the read
pointer plus the words still queued), the way 86Box sizes packets, and count
the packet-3 headers by setup mask and packed-colour bit. A header whose mask
has A without RGB while the packed-colour bit is set is flagged: 86Box reads
no colour word for it, while the hardware reads one.

--quads also prints each packet-3 packet's first vertex x/y.
"""
import argparse
import collections
import glob
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fifoparse import SETUP, pkt_words  # noqa: E402

FIFO_BYTES = 0x40000


def scan(fb, st):
    word = lambda off: struct.unpack_from('<I', fb, off & (len(fb) - 1))[0]
    base, rp = st['base'], st['rp']
    ahead = (st['depth_wr'] - st['depth_rd']) & 0xffffffff
    budget = (rp - base) // 4 + ahead      # words written this lap, if no wrap since rp
    at, walked, hdrs, stop = base, 0, [], 'budget'
    while walked < budget:
        h = word(at)
        n, desc = pkt_words(fb, at, h)
        if n is None:
            stop = f'rejected {h:08x} at {at:#x} ({desc})'
            break
        if (h & 0x3f) == 0x18:            # the wrap jump ends this lap
            stop = 'jump'
            break
        if (h & 7) == 3:
            hdrs.append((at, h))
        at += 4 * n
        walked += n
        if at >= base + FIFO_BYTES:
            stop = 'past the FIFO end'
            break
    return hdrs, stop, walked, budget


def label(h):
    mask = (h >> 10) & 0xff
    pc = bool(h & (1 << 28))
    names = '+'.join(n for i, n in enumerate(SETUP) if mask & (1 << i)) or '-'
    a_only_pc = pc and (mask & 2) and not (mask & 1)
    return f'{names}{" PC" if pc else ""} cmd{(h >> 3) & 7}', bool(a_only_pc)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('dir')
    ap.add_argument('--quads', action='store_true')
    a = ap.parse_args()
    total = collections.Counter()
    flagged = 0
    for js in sorted(glob.glob(os.path.join(a.dir, '*.json'))):
        name = os.path.splitext(os.path.basename(js))[0]
        binf = os.path.join(a.dir, name + '.bin')
        if not os.path.exists(binf) or name in ('fault',):
            continue
        st = json.load(open(js))
        if 'base' not in st or not st.get('plausible'):
            print(f'{name}: no plausible CMDFIFO state')
            continue
        fb = open(binf, 'rb').read()
        hdrs, stop, walked, budget = scan(fb, st)
        per = collections.Counter()
        for at, h in hdrs:
            lab, bad = label(h)
            per[lab] += 1
            total[lab] += 1
            if bad:
                flagged += 1
            if a.quads:
                x, y = struct.unpack_from('<ff', fb, (at + 4) & (len(fb) - 1))
                print(f'  {name} {at:#x} {h:08x} {lab}{" A-ONLY-PC" if bad else ""} v0=({x:.2f},{y:.2f})')
        print(f'{name}: rp {st["rp"]:#x}, walked {walked}/{budget} words ({stop}); '
              + ', '.join(f'{k} x{v}' for k, v in per.most_common()))
    print('all snapshots:', ', '.join(f'{k} x{v}' for k, v in total.most_common()))
    print('packed colour with A but not RGB:', flagged)


if __name__ == '__main__':
    main()
