#!/usr/bin/env python3
"""nv10_trace_reduce.py - DOOM 3 NV10 plan, step S0e (clean-room lane, 2026-12-23).

Cuts a small text fixture out of a full RETROGL_NV10_TRACE file (format v1) for
tests/python/test_nv10_trace.py:

    python3 nv10_trace_reduce.py TRACE --totals RETROGL_LOG --out FIXTURE [--budget BYTES]

It keeps:
- the trace's head: its header and the context records before the first draw;
- windows of three shapes, chosen to cover every feature in FEATURES within the byte budget
  (greedy set cover: the most new features per byte first), none overlapping:
  - a light segment from its clear with the stencil or depth bit (K 0x400 or 0x500), whole or
    up to the end of one of its lists: the light's state machine is checked from its start.
    The features about the order of lists (two_stencil, shadow_between, translucent) come
    only from these;
  - one interaction list, Enable to Disable;
  - a segment's tail, after its last list;
  Every window starts and ends outside a list;
- before each window that does not follow the last one, a "# window" line and the S and N
  records in force there (with their own sequence numbers);
- the last record, the T line of a capped trace;
- the run's totals line (from retrogl.log) as a comment, so the fixture checks itself:
  nv10_trace_check.py FIXTURE --totals FIXTURE; from S3 on, the "nv10 programs" line after
  it as a second comment (the checker requires it beside an S3 totals line), and from S4 on
  the "nv10 p4" line after that as a third (beside an S4 totals line).

Sequence numbers are the original ones, so they skip between windows; the "# reduced:" line
tells nv10_trace_check.py so.

Scrubbed to "-" (they are numbers from the game's data, not state):
- texgen planes (u<n>.<c>=obj:- and eye:-) and texture matrices (u<n>.mat=-);
- the combiner constants in N records (c0=-, c1=-) and in CombinerParameterfvNV calls;
- the current colour and texture coordinates, except the constants KEEP_CURRENT (the depth
  fill's black at P2, P1's T of 0.5, the defaults).
Nothing else is changed. The fixture holds no texture, model, map, sound or key.

Every feature must be covered, or this exits 1; --allow-missing names features a capped
trace ends before (the fixture lists them on a "# features not covered" line).

A window is used only when no combiner call lies between the last N before it and its first
record (that call's effect would be lost with the records skipped), and the result must pass
nv10_trace_check.py, or this exits 1 and writes nothing.

Our own code (MIT, as the ICD).
"""

import argparse
import collections
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nv10_trace_check as chk  # noqa: E402

KEEP_CURRENT = ('0,0,0,1', '0,0.5,0,1', '1,1,1,1', '0,0,0,0')
FEATURES = (
    'view',             # a segment from a depth+stencil clear: the depth fill
    'light',            # a segment from a stencil-only clear: a shadowed light
    'two_stencil',      # two lists under the light's stencil function (local, global)
    'shadow_between',   # shadow draws between those two lists
    'translucent',      # a translucent list (depth LEQUAL, stencil ALWAYS)
    'undrawn',          # a program set with no draw (P3/P5 skipped, P4 next)
    'spec_tc1_0',       # P4's unit-1 array at GL stride 0
    'spec_tc1_16',      # P4's unit-1 array at GL stride 16
    'tc0_8',            # a packed st array (8 bytes)
    'tc0_60',           # the vertex-struct st array (60 bytes)
    'u0mat',            # a unit-0 texture matrix under combiners
    'u1mat',            # a unit-1 texture matrix under combiners
    'split',            # one draw traced as two D records (Mesa's 3000-index lock)
    'refl',             # a draw with combiners off and reflection texgen
    'no_err',           # combiner calls with no error pending
    'pending_err',      # combiner calls with an earlier error pending (err=?)
    'colour_clear',     # a colour-only clear (K 0x4000)
)


def scrub_s(body):
    out = []
    for tok in body.split(' '):
        k, _, v = tok.partition('=')
        if len(k) == 4 and k[0] == 'u' and k[2] == '.' and k[3] in 'strq':
            if v.startswith('obj:') or v.startswith('eye:'):
                v = v[:4] + '-'
        elif k in ('u0.mat', 'u1.mat'):
            v = '-'
        elif k in ('cur.col', 'cur.tc0', 'cur.tc1') and v not in KEEP_CURRENT:
            v = '-'
        out.append('%s=%s' % (k, v))
    return ' '.join(out)


def scrub_n(body):
    return ' '.join(('c0=-' if t.startswith('c0=') else 'c1=-' if t.startswith('c1=') else t)
                    for t in body.split(' '))


def scrub_c(body):
    t = body.split(' ')
    if t[0] in chk.VECTOR_SETTERS and len(t) == 5 and t[2] != 'NULL':
        t[2] = '-'
    return ' '.join(t)


def scrub(line):
    tag, _, rest = line.partition(' ')
    seq, _, body = rest.partition(' ')
    if tag == 'S':
        body = scrub_s(body)
    elif tag == 'N':
        body = scrub_n(body)
    elif tag == 'C':
        body = scrub_c(body)
    return '%s %s %s' % (tag, seq, body)


ORDER_FEATS = ('view', 'light', 'two_stencil', 'shadow_between', 'translucent')


class Segment:
    def __init__(self, kind, off, seq, view, last_s, last_n, gap):
        self.kind = kind
        self.off = off
        self.end = None
        self.seq = seq
        self.last_seq = seq
        self.view = view
        self.last_s = last_s        # (seq, line) of the S in force at the start
        self.last_n = last_n
        self.gap = gap              # combiner calls since the last N: unusable as a window
        self.first = {kind: off}    # feature -> offset of the record that first shows it
        self.events = []            # (offset, 's' for a run of shadow draws or a list's code)
        self.ends = []              # (offset after a Disable, its seq): where a prefix may end
        self.parts = []             # Part: its lists, and its tail after the last one
        self.nv1 = 0

    def mark(self, f, off):
        if f not in self.first:
            self.first[f] = off

    def feats_upto(self, e):
        return set(f for f, o in self.first.items() if o < e)

    def ev_upto(self, e):
        return ' '.join(c for o, c in self.events if o < e) or '-'

    def lists_done(self, off):
        """after a Disable: the features the order of the lists so far shows"""
        ev = [c for o, c in self.events]
        lists = [c for c in ev if c != 's']
        if lists.count('LG') >= 2:
            self.mark('two_stencil', off)
            i = ev.index('LG')
            if 's' in ev[i + 1:ev.index('LG', i + 1)]:
                self.mark('shadow_between', off)
        if 'TA' in lists:
            self.mark('translucent', off)


class Part:
    """one list (Enable..Disable) or a segment's tail (after its last list)"""
    def __init__(self, what, off, seq, last_s, last_n, gap, view):
        self.what = what
        self.off = off
        self.seq = seq
        self.end = None
        self.last_seq = seq
        self.last_s = last_s
        self.last_n = last_n
        self.gap = gap
        self.view = view
        self.feats = set()


def survey(path):
    """-> (head lines, [Segment], last line, md5, size)"""
    segs, head = [], []
    md5 = hashlib.md5()
    cur = None
    part = None
    in_head = True
    last_s = last_n = None
    gap = False
    inside = False
    bracket = None
    s_body = ''
    prev_d = None
    nums_since_draw = 0
    views = 0
    scache = {}
    last_line = None

    def mark(f, off):
        cur.mark(f, off)
        if part is not None:
            part.feats.add(f)

    with open(path, 'rb') as f:
        header = f.readline()
        md5.update(header)
        off = len(header)
        for raw in f:
            md5.update(raw)
            n = len(raw)
            line = raw.decode('latin-1').rstrip('\r\n')
            tag = line[:1]
            sp = line.find(' ', 2)
            seq = int(line[2:sp])
            body = line[sp + 1:]
            last_line = line
            if in_head:
                if tag in ('X', 'C'):
                    head.append(line)
                    off += n
                    continue
                in_head = False
            if tag == 'K':
                mask = int(body.split(' ')[1], 16)
                if mask & 0x500:
                    if cur is not None:
                        cur.end = off
                        if part is not None and part.what == 'tail':
                            part.end = off
                            cur.parts.append(part)
                        segs.append(cur)
                    part = None
                    if mask & 0x100:
                        views += 1
                    cur = Segment('view' if mask & 0x100 else 'light', off, seq, views,
                                  last_s, last_n, gap)
                elif mask & 0x4000 and cur is not None:
                    mark('colour_clear', off)
            elif tag == 'S':
                last_s = (seq, line)
                s_body = body
            elif tag == 'N':
                last_n = (seq, line)
                gap = False
            elif tag == 'C':
                fn = body.split(' ', 1)[0]
                if fn == 'Enable' and cur is not None:
                    part = Part('list', off, seq, last_s, last_n, gap, cur.view)
                if fn in chk.PROGRAM_CALLS or fn == 'PopAttrib':
                    gap = True
                if fn == 'CombinerParameteriNV' and chk.NUM_PNAME in body:
                    if nums_since_draw and cur is not None and inside:
                        mark('undrawn', off)
                    nums_since_draw += 1
                if cur is not None:
                    mark('pending_err' if ' err=? ' in body else 'no_err', off)
                if fn == 'Enable':
                    inside = True
                    bracket = None
                elif fn == 'Disable':
                    inside = False
                    if cur is not None:
                        if bracket is not None:
                            cur.events.append((off, bracket))
                            cur.lists_done(off)
                        cur.ends.append((off + n, seq))
                        if part is not None and part.what == 'list':
                            part.end = off + n
                            part.last_seq = seq
                            cur.parts.append(part)
                        part = Part('tail', off + n, seq + 1, last_s, last_n, gap, cur.view)
            elif tag == 'D' and cur is not None:
                nums_since_draw = 0
                nv1 = ' nv=1 ' in body
                serial = body.split(' serial=')[1].split(' ', 1)[0]
                if nv1:
                    cur.nv1 += 1
                    s = scache.get(s_body)
                    if s is None:
                        if len(scache) > 50000:
                            scache.clear()
                        s = scache[s_body] = chk.parse_state(s_body)
                    lk = chk.list_kind(s)
                    sten = s['stencil'].split(',')[1]
                    code = ('T' if lk == 'translucent' else 'L' if lk == 'list' else '?') + \
                        ('A' if sten == 'ALWAYS' else 'G' if sten == 'GEQUAL' else '?')
                    if bracket is None:
                        bracket = code
                    kind = body.split(' kind=')[1].split(' ', 1)[0]
                    if kind == 'spec':
                        if s['tc1'] == 'on,4,FLOAT,0,16':
                            mark('spec_tc1_0', off)
                        elif s['tc1'] == 'on,4,FLOAT,16,16':
                            mark('spec_tc1_16', off)
                    if s['tc0'] == 'on,2,FLOAT,8,8':
                        mark('tc0_8', off)
                    elif s['tc0'] == 'on,2,FLOAT,60,60':
                        mark('tc0_60', off)
                    if 'u0.mat' in s:
                        mark('u0mat', off)
                    if 'u1.mat' in s:
                        mark('u1mat', off)
                    if prev_d == (True, serial):
                        mark('split', off)
                else:
                    if s_body.find(' mask=---- ') >= 0 and ' stencil=on,' in s_body:
                        if not cur.events or cur.events[-1][1] != 's':
                            cur.events.append((off, 's'))
                    elif '=refl' in s_body:
                        mark('refl', off)
                prev_d = (nv1, serial)
            if cur is not None:
                cur.last_seq = seq
                if part is not None and part.what == 'tail':
                    part.last_seq = seq
            off += n
    # the segment still open at the end is cut (a capped or killed trace): never a window
    return head, segs, last_line, md5.hexdigest(), off


class Win:
    def __init__(self, what, seg, off, end, seq, last_seq, last_s, last_n, feats):
        self.what = what            # 'segment' (from its clear), 'list' or 'tail'
        self.seg = seg
        self.off = off
        self.end = end
        self.seq = seq
        self.last_seq = last_seq
        self.last_s = last_s
        self.last_n = last_n
        self.feats = feats

    def label(self):
        sg = self.seg
        if self.what == 'segment':
            return '%s segment of view %d from its clear%s, lists %s' % (
                sg.kind, sg.view, '' if self.end == sg.end else ' up to the end of a list',
                sg.ev_upto(self.end))
        return '%s of a %s segment of view %d' % ('one list' if self.what == 'list'
                                                    else 'the tail after the last list',
                                                    sg.kind, sg.view)


def candidates(segs):
    out = []
    for sg in segs:
        if not sg.gap:
            for e, eseq in sg.ends + [(sg.end, sg.last_seq)]:
                out.append(Win('segment', sg, sg.off, e, sg.seq, eseq, sg.last_s, sg.last_n,
                               sg.feats_upto(e)))
        for p in sg.parts:
            if p.gap or p.end is None or not p.feats or p.end <= p.off:
                continue
            out.append(Win(p.what, sg, p.off, p.end, p.seq, p.last_seq, p.last_s, p.last_n,
                           p.feats - set(ORDER_FEATS)))
    return out


def choose(segs, budget):
    """greedy set cover: the window with the most new features per byte, never overlapping a
    window already chosen, within the budget"""
    cands = candidates(segs)
    chosen = []
    used = 0
    covered = set()
    while True:
        best = None
        for w in cands:
            new = len((w.feats & set(FEATURES)) - covered)
            if not new:
                continue
            size = w.end - w.off
            if used + size > budget:
                continue
            if any(w.off < c.end and c.off < w.end for c in chosen):
                continue
            score = size / float(new)
            if best is None or score < best[0]:
                best = (score, w)
        if best is None:
            break
        w = best[1]
        chosen.append(w)
        used += w.end - w.off
        covered |= w.feats & set(FEATURES)
    return sorted(chosen, key=lambda w: w.off), covered, used


def write(path, out, head, wins, last_line, md5, size, totals_line, covered, programs_line=None,
          p4_line=None):
    lines = []
    with open(path, 'rb') as f:
        header = f.readline().decode('latin-1').rstrip('\r\n')
        lines.append(header)
        lines.append('# reduced: nv10_trace_reduce.py (S0e) from a %d-byte trace, md5 %s; %d '
                     'window(s) (light segments from their clear, single lists, segment tails), '
                     'original sequence numbers; texgen planes, texture matrices, combiner constants and '
                     'current values other than %s scrubbed to -'
                     % (size, md5, len(wins), '/'.join(KEEP_CURRENT)))
        lines.append('# features: %s' % ', '.join(f for f in FEATURES if f in covered))
        uncovered = [f for f in FEATURES if f not in covered]
        if uncovered:          # only with --allow-missing: a trace that ends before them
            lines.append('# features not covered (the trace ends before them; '
                         '--allow-missing): %s' % ', '.join(uncovered))
        lines.append('# run totals (the last line of the run\'s retrogl.log): %s' % totals_line)
        if programs_line is not None:      # S3: the line after it (nv10_trace_check.py)
            lines.append('# run programs (the line after it in the run\'s retrogl.log): %s'
                         % programs_line)
        if p4_line is not None:            # S4: the line after the programs line
            lines.append('# run p4 (the line after the programs line in the run\'s '
                         'retrogl.log): %s' % p4_line)
        lines.extend(scrub(x) for x in head)
        last_emitted = int(head[-1].split(' ')[1]) if head else -1
        prev_end = None
        for w in wins:
            if w.off != prev_end:
                lines.append('# window: seq %d-%d, %s' % (w.seq, w.last_seq, w.label()))
                for rec in sorted(r for r in (w.last_s, w.last_n) if r is not None):
                    if rec[0] > last_emitted:
                        lines.append(scrub(rec[1]))
            f.seek(w.off)
            data = f.read(w.end - w.off).decode('latin-1')
            for x in data.split('\n'):
                x = x.rstrip('\r')
                if x:
                    lines.append(scrub(x))
            last_emitted = w.last_seq
            prev_end = w.end
        if last_line.startswith('T '):
            lines.append(last_line)
    text = '\n'.join(lines) + '\n'
    with open(out, 'w', newline='\n') as f:
        f.write(text)
    return len(text)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('trace')
    ap.add_argument('--totals', required=True, help="the run's retrogl.log")
    ap.add_argument('--out', required=True)
    ap.add_argument('--budget', type=int, default=320000, help='bytes of windows, at most')
    ap.add_argument('--allow-missing', default='',
                    help='features (comma-separated) a capped trace may end before; the '
                         'fixture names them')
    a = ap.parse_args(argv)
    allowed = [f for f in a.allow_missing.split(',') if f]
    if any(f not in FEATURES for f in allowed):
        sys.stderr.write('--allow-missing: not a feature: %s\n'
                         % ', '.join(f for f in allowed if f not in FEATURES))
        return 1
    totals_line, programs_line, p4_line = chk.last_lines(a.totals)
    if totals_line is None:
        sys.stderr.write('no "nv10 totals" line in %s\n' % a.totals)
        return 1
    head, segs, last_line, md5, size = survey(a.trace)
    wins, covered, used = choose(segs, a.budget)
    missing = [f for f in FEATURES if f not in covered]
    print('%d segment(s) surveyed, %d window(s) chosen (%d bytes before scrubbing); features '
          'not covered: %s' % (len(segs), len(wins), used, ', '.join(missing) or 'none'))
    for w in wins:
        print('  seq %d-%d, %d bytes: %s; %s' % (w.seq, w.last_seq, w.end - w.off, w.label(),
                                                ', '.join(f for f in FEATURES if f in w.feats)))
    tmp = a.out + '.tmp'
    n = write(a.trace, tmp, head, wins, last_line, md5, size, totals_line, covered,
              programs_line, p4_line)
    r = chk.check(tmp, totals=tmp)
    missing = [f for f in missing if f not in allowed]
    if missing or not r['pass']:
        sys.stderr.write('REDUCED FIXTURE REJECTED: %s\n'
                         % ('features not covered: %s' % ', '.join(missing) if missing else
                            'the checker fails it: %s' % ', '.join(r['failed'])))
        chk.report(r, sys.stderr)
        os.unlink(tmp)
        return 1
    os.replace(tmp, a.out)
    print('wrote %s: %d bytes; the checker passes it (%d draws under combiners, %d windows)'
          % (a.out, n, r['draws_nv1'], r['windows']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
