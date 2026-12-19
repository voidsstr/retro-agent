#!/usr/bin/env python3
"""fifoparse.py - walk a Voodoo 2 command FIFO the way 86Box's emulation reads it.

    python3 fifoparse.py fbmem.bin --start 0x1c2000 [--size 0x40000] [--stop RP] [--tail 40]

fbmem.bin is the 4 MB frame-buffer memory vmsup.py dumped from a paused 86Box.
The walk starts at --start (the FIFO base: the page after the last colour/aux
buffer, fbiInit4's memory-FIFO row base), sizes every packet exactly as
86Box's vid_voodoo_fifo.c does for a Voodoo 2, follows packet-0 jumps, and
stops at the first header 86Box would reject - or at --stop, the read
pointer 86Box printed (it points one word PAST the bad header).

What it prints is the tail of the packet stream before the stop: which packet
was last parsed in step, and the words that follow it. A packet whose header
announces fewer words than the code wrote leaves its surplus words to be read
as the next "header" - the dump shows both.
"""
import argparse
import struct

PKT3_PC = 1 << 28
SETUP = ['RGB', 'A', 'Z', 'Wb', 'W0', 'ST0', 'W1', 'ST1']


def pkt_words(fb, at, h):
    """Return (total words incl. header, description) or (None, why)."""
    t = h & 7
    if t == 0:
        cmd = (h >> 3) & 7
        if cmd == 0:
            return 1, 'NOP'
        if cmd == 3:
            return 1, f'JMP {((h >> 4) & 0xfffffc):#x}'
        if cmd in (1, 2):
            return 1, ('JSR', 'RET')[cmd - 1]
        return None, f'packet 0 command {cmd}'
    if t == 1:
        n = h >> 16
        addr = (h & 0x7ff8) >> 1
        return 1 + n, f'PKT1 reg {addr & 0x3ff:#05x} chip {(addr >> 10) & 0xf:x} n={n} inc={(h >> 15) & 1}'
    if t == 2:
        m = h >> 3
        return 1 + bin(m).count('1'), f'PKT2 2D mask {m:#x}'
    if t == 3:
        pad = (h >> 29) & 7
        nv = (h >> 6) & 0xf
        mask = (h >> 10) & 0xff
        pc = bool(h & PKT3_PC)
        per = 2
        if mask & 1:
            per += 1 if pc else 3
        if (mask & 2) and not pc:
            per += 1
        for bit, w in ((2, 1), (3, 1), (4, 1), (5, 2), (6, 1), (7, 2)):
            if mask & (1 << bit):
                per += w
        names = '+'.join(n for i, n in enumerate(SETUP) if mask & (1 << i)) or '-'
        cmd = (h >> 3) & 7
        smode = (h >> 22) & 0xf
        return 1 + nv * per + pad, (f'PKT3 cmd {cmd} verts {nv} x {per}w [{names}{" PC" if pc else ""}] '
                                    f'smode {smode:#x} pad {pad}')
    if t == 4:
        pad = (h >> 29) & 7
        m = (h >> 15) & 0x3fff
        addr = (h & 0x7ff8) >> 1
        return 1 + bin(m).count('1') + pad, (f'PKT4 reg {addr & 0x3ff:#05x} chip {(addr >> 10) & 0xf:x} '
                                             f'mask {m:#06x} pad {pad}')
    if t == 5:
        n = (h >> 3) & 0x7ffff
        n = n or 1
        space = h >> 30
        if space not in (2, 3):
            return None, f'packet 5 space {space}'
        addr = struct.unpack_from('<I', fb, (at + 4) & (len(fb) - 1))[0] & 0xffffff
        return 2 + n, f'PKT5 {("fb", "tex")[space - 2]} addr {addr:#x} words {n}'
    return None, f'packet type {t}'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('fbmem')
    ap.add_argument('--start', type=lambda s: int(s, 0), required=True)
    ap.add_argument('--size', type=lambda s: int(s, 0), default=0x40000)
    ap.add_argument('--stop', type=lambda s: int(s, 0), help="86Box's read pointer at the fault")
    ap.add_argument('--tail', type=int, default=40)
    ap.add_argument('--max', type=int, default=2_000_000)
    a = ap.parse_args()
    fb = open(a.fbmem, 'rb').read()
    mask = len(fb) - 1
    word = lambda off: struct.unpack_from('<I', fb, off & mask)[0]
    stop_hdr = None if a.stop is None else (a.stop - 4) & mask

    at, seen, wraps = a.start, [], 0
    for _ in range(a.max):
        h = word(at)
        n, desc = pkt_words(fb, at, h)
        if at == stop_hdr:
            print(f'reached the fault header at {at:#x}: {h:08x} ({desc})')
            break
        if n is None:
            print(f'REJECTED at {at:#x}: header {h:08x} - {desc}')
            break
        seen.append((at, h, n, desc))
        if (h & 0x3f) == 0x18:   # packet 0 JMP
            at = (h >> 4) & 0xfffffc
            wraps += 1
            continue
        nxt = at + 4 * n
        if stop_hdr is not None and at < stop_hdr < nxt:
            seen.append((None, None, None, f'the fault header {stop_hdr:#x} lies INSIDE this packet'))
            print(f'the fault offset {stop_hdr:#x} falls inside the packet at {at:#x}')
            break
        at = nxt
    print(f'{len(seen)} packet(s) walked, {wraps} jump(s)')
    for at_, h, n, desc in seen[-a.tail:]:
        if at_ is None:
            print('   ', desc)
            continue
        body = ' '.join(f'{word(at_ + 4 * i):08x}' for i in range(1, min(n, 13)))
        print(f'  {at_:#08x} {h:08x} {n:4d}w  {desc}\n           {body}{" ..." if n > 13 else ""}')
    if stop_hdr is not None:
        lo = stop_hdr - 4 * 24
        print(f'words around the fault header ({stop_hdr:#x}):')
        for o in range(lo, stop_hdr + 4 * 12, 4 * 6):
            print(f'  {o:#08x}: ' + ' '.join(f'{word(o + 4 * i):08x}' for i in range(6)))


if __name__ == '__main__':
    main()
