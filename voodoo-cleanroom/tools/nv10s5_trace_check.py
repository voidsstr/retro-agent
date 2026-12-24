#!/usr/bin/env python3
"""nv10s5_trace_check.py - DOOM 3 NV10 plan, stage S5 (clean-room lane, ICD 0.1.107-nv10s5).

tools/nv10_trace_check.py (S0e's checker with S4's acts, md5 eca44bf9a2c57a9a5d1b0fd5ac33e4d5:
imported from beside this file, never changed) for a RETROGL_NV10_TRACE written in the ratio mode
(RETROGL_NV10=ratio, fork retro3dfx-gl branch retro3dfx-0108-nv10s5, fxnvratio.h): P4 is drawn
by its call's decision (the ratio, the effective lobe, _flat's lobe: act p4, d3 10), and a P4 the
F = 0 cull drops - and the P5 of the same call while the skip is armed - is not drawn at all
(act cull, d3 2: FXD3S_SKIP with FXD3_WHY_NV_CULL; fxnvdraw.c nvd_act).

    python3 -I nv10s5_trace_check.py TRACE [--totals RETROGL_LOG] [--json OUT]
                                           [--per-draw OUT] [--fixture JSON]

Exit status: 0 every check passed, 1 a check failed, 2 the input is not a usable trace.

Everything nv10_trace_check.py checks, with three changes to what it accepts:
  * act=cull is drawn in FXD3S_SKIP (d3 2), and is none of the programs' acts: the kinds check
    accepts it there as one of S1's rule's acts, and s5acts judges where it may appear;
  * p4 is drawn in the ratio mode as in the flat mode (the checker's P4_MODE is the trace's mode
    when that is ratio), and a spec draw P4 would take (why s2, alpha only) drawn by S1's rule
    fails in the ratio mode as in the flat mode (worded for the ratio mode: S4's DLL in the
    ratio mode, the old value, fails on every P4 so);
  * the totals line adds up with the culled runs: S1's acts + unclassified + programs + the ratio
    line's run count = its draws. The cull count is in the ratio line only (fxnvdraw.c
    nvd_count's nvd_cull), so S4's sum without it fails a ratio run that culled anything.
And three checks of its own:
  s5acts   act=cull only in a ratio trace, under combiners, for a spec draw (why s2, alpha only:
           a culled P4) or a color draw (a P5 skipped); never for another kind.
  s5skip   the P5 partner skip (fxnvratio.h fxnvr_skip_arm / _color / _after; fxnvdraw.c
           fxnvr_run and nvr_Clear), per context: a color draw is culled only while the skip is
           armed - a spec cull since the last run that wrote alpha (drawn: not d3 2 unless it fell
           back to software; not in feedback or select; alpha in its mask; not itself a culled
           P4 or a skipped P5) and since the last clear with a colour bit under an alpha mask -
           and only with the run count of one of the spec culls just before it, or at most the
           largest of them (the skip's key holds the GL call's count, a D record its run's: a P5
           call the TNL module cuts into runs where it did not cut its P4 skips each part;
           counted as "parts"). After a reduced fixture's window line the state is unknown until
           the next spec cull or alpha writer: a color cull there is counted, not judged.
  s5ratio  the "nv10 ratio" line after the last totals line (fxnvdraw.c fxnvDestroy): there in a
           ratio run and nowhere else; it parses; the ratio setups with the textures on the wrong
           TMUs and with a bump map not P_8 are 0; culled runs + P5 runs skipped = the run count
           in brackets = both cull counts; the effective lobe's classes add up to its reasons;
           the trace's spec and color culls equal its culled runs and P5 skips (complete trace)
           or do not exceed them (capped).

What this cannot see: whether a culled P4 had F = 0 at every pixel (the trace has no H or
normals: tests/native/test_icd_nv10_ratio.c and tools/nv10s5_wine.sh judge that against nvref),
or the picture. Nothing here runs on silicon.

Our own code (MIT, as the ICD).
"""

import argparse
import collections
import importlib.util
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location('nv10_trace_check',
                                               os.path.join(HERE, 'nv10_trace_check.py'))
base = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(base)

# ---- what the ratio mode adds to S4's acts ------------------------------------------------
CULL_D3 = 2                       # fxdrv.h FXD3S_SKIP (d3why FXD3_WHY_NV_CULL)
base.S1_ACTS = base.S1_ACTS + ('cull',)
base.D3_OF_ACT = dict(base.D3_OF_ACT, cull=CULL_D3)
RATIO_MODE = 'ratio'
S5_CHECKS = ('s5acts', 's5skip', 's5ratio')
base.CHECKS = base.CHECKS + S5_CHECKS
COLOUR_BIT = 0x4000               # GL_COLOR_BUFFER_BIT in a K record's glClear mask
SUM_PREFIX = "the totals line: S1's acts "
# S4's checker words its spec_by_s1 failure for the flat mode; the same rule in a ratio run
FLAT_S1 = ("a spec draw (why s2, alpha only) drawn by S1's rule under an S4 totals line in the "
           "flat mode: S4 draws it with the lobe (p4)")
RATIO_S1 = ("a spec draw (why s2, alpha only) drawn by S1's rule in a ratio run: S5 draws it by "
            "its call's decision (p4) or culls it (cull)")

# the ratio line (fxnvdraw.c fxnvDestroy, after the p4 line); tools/nv10s5_check.py reads it
# with the same expression
RATIO = re.compile(
    r"nv10 ratio: .*? the ratio x2 by lobe \(31\.4/45/60/75 degrees\) (\d+)/(\d+)/(\d+)/(\d+), "
    r"x4 \(75 degrees\) (\d+); the effective lobe by class \(10/20/30/40 degrees\) "
    r"(\d+)/(\d+)/(\d+)/(\d+), of those incoherent (\d+), H0 beyond 75 degrees (\d+), "
    r"unpaletted (\d+), one TMU (\d+); _flat's true lobe (\d+); the zero corner (\d+); no table "
    r"(\d+)\. Not drawn: culled calls (\d+), culled runs (\d+), P5 runs skipped (\d+) \((\d+) "
    r"run\(s\) in all, the cull counts (\d+) and (\d+)\); skips ended by an alpha writer (\d+); "
    r"colour runs while armed with no recorded call (\d+) \(drawn\)\. Decisions from the call "
    r"(\d+) \(indices (\d+), vertices (\d+)\), with a zero, Inf or NaN H (\d+), spanning too much "
    r"(\d+); from the texture alone (\d+); later runs of a decided call (\d+)\. G tables sent "
    r"(\d+), kept (\d+); class tables made (\d+); texture scans (\d+); ratio setups with the "
    r"textures on the wrong TMUs (\d+) \(must be 0\), with a bump map not P_8 (\d+); P4 setups "
    r"outside a draw (\d+)$")
KEYS = ("l0 l1 l2 l3 x4 e0 e1 e2 e3 incoh far unpal one flat zero notab cullcall cullrun skip "
        "runs nvdcull fxcull disarm nokey calls idx vtx badh big tex reuse gsent gkept cls scans "
        "place notp8 outrun").split()


def _num(x):
    try:
        return int(x)
    except ValueError:
        return None


def _numkey(x):
    n = _num(x)
    return (n is None, n if n is not None else 0, x)


def ratio_line(path):
    """the first "nv10 ratio" line after the last "nv10 totals" line of a retrogl.log (or a
    reduced fixture's comments), as nv10_trace_check.last_lines takes the programs and p4 lines;
    None when absent"""
    last = rat = None
    with open(path, 'rb') as f:
        for raw in f:
            if b'nv10 totals:' in raw:
                last, rat = raw, None
            elif b'nv10 ratio:' in raw and last is not None and rat is None:
                rat = raw.decode('latin-1').strip()
                if rat.startswith('#'):
                    rat = rat.split('nv10 ratio:', 1)[1]
                    rat = 'nv10 ratio:' + rat
    return rat


class S5Ctx(base.Ctx):
    """a context, with the partner skip's state as the trace shows it"""

    def __init__(self, num):
        super().__init__(num)
        self.s5 = 'off'             # 'on' (armed), 'off', 'unknown' (after a window line)
        self.s5counts = set()       # the run counts of the spec culls that armed it
        self.s5open = False         # the last record was a spec cull: the next one joins it

    def window(self):
        super().window()
        self.s5 = 'unknown'
        self.s5counts = set()
        self.s5open = False


base.Ctx = S5Ctx


class S5Checker(base.Checker):
    def __init__(self, passes):
        super().__init__(passes)
        self.s5 = collections.Counter()
        self.ratio = None           # the ratio line, parsed: KEYS -> int
        self.ratio_text = None
        self.s4_sum_note = None

    def mode(self):
        return self.header['mode'] if self.header else None

    # P4 in the ratio mode: S4's check reads its P4_MODE at the draw
    def draw_nv1(self, ctx, seq, d, s):
        old = base.P4_MODE
        if self.mode() == RATIO_MODE:
            base.P4_MODE = RATIO_MODE
        try:
            super().draw_nv1(ctx, seq, d, s)
        finally:
            base.P4_MODE = old

    def on_D(self, seq, body):
        super().on_D(seq, body)
        ctx = self.cur
        d = base.parse_draw(body)
        act, kind = d['act'], d['kind']
        if act == 'cull':
            if self.mode() != RATIO_MODE:
                self.p.add('s5acts', seq, 'act=cull in a %s trace: only the ratio mode culls'
                           % self.mode())
            if d['nv'] != '1':
                self.p.add('s5acts', seq, 'act=cull with combiners off')
            if kind == 'spec':
                if d['why'] != 's2' or d['mask'] != '---a':
                    self.p.add('s5acts', seq, 'a culled spec draw with why %s, mask %s (P4: s2, '
                               '---a)' % (d['why'], d['mask']))
                self.s5['spec_culls'] += 1
                if not ctx.s5open:
                    ctx.s5counts = set()
                    ctx.s5open = True
                    if ctx.s5 == 'on':
                        self.s5['rearmed'] += 1
                ctx.s5counts.add(d['count'])
                ctx.s5 = 'on'
                return
            ctx.s5open = False
            if kind == 'color':
                self.s5['color_culls'] += 1
                if ctx.s5 == 'unknown':
                    self.s5['color_culls_unjudged'] += 1
                elif ctx.s5 != 'on':
                    self.p.add('s5skip', seq, 'a color draw culled (P5 skipped) with no culled P4 '
                               'arming the skip (a run that wrote alpha, or a colour clear, '
                               'came between)')
                elif d['count'] in ctx.s5counts:
                    self.s5['color_culls_judged'] += 1
                elif _num(d['count']) is not None and _num(d['count']) <= max(
                        _num(x) or 0 for x in ctx.s5counts):
                    # a run of a P5 call the TNL module cut into runs where it did not cut its
                    # P4: the key holds the call's count, a run's D record its own part of it
                    self.s5['color_culls_judged'] += 1
                    self.s5['color_culls_part'] += 1
                else:
                    self.p.add('s5skip', seq, 'a color draw culled with count %s, above every '
                               'culled P4 run that armed the skip (%s): not a run of that call' % (
                                   d['count'], ', '.join(sorted(ctx.s5counts, key=_numkey))))
                return
            self.p.add('s5acts', seq, 'act=cull for kind %s (only spec and color)' % kind)
            return
        ctx.s5open = False
        # fxnvr_skip_after: a run that writes alpha ends the sequence (fxnvdraw.c fxnvr_run:
        # drawn, GL_RENDER, ColorMask[ACOMP])
        if act == 'rm':
            return
        drawn = not (d['d3'] == str(CULL_D3) and act != 'sw')
        if drawn and d['mask'][3:4] == 'a' and ctx.s5 != 'off':
            if ctx.s5 == 'on':
                self.s5['ended_by_alpha_writer'] += 1
            ctx.s5 = 'off'

    def on_K(self, seq, body):
        super().on_K(seq, body)
        ctx = self.cur
        mask = int(body.split(' ')[1], 16)
        ctx.s5open = False
        if mask & COLOUR_BIT and ctx.s5 != 'off':
            # nvr_Clear: a clear with a colour buffer bit under an alpha mask ends the skip. The
            # mask is the last S record's (the trace writes S at draws)
            if ctx.S is None:
                ctx.s5 = 'unknown'
            elif ctx.S['mask'][3:4] == 'a':
                if ctx.s5 == 'on':
                    self.s5['ended_by_clear'] += 1
                ctx.s5 = 'off'
            else:
                self.s5['colour_clears_without_alpha_while_armed'] += 1

    def read_totals(self, path):
        self.ratio_text = ratio_line(path)
        if self.ratio_text is not None:
            m = RATIO.search(self.ratio_text)
            if m is None:
                self.p.add('s5ratio', '-', 'the "nv10 ratio" line does not parse: %r'
                           % self.ratio_text[:120])
            else:
                self.ratio = dict(zip(KEYS, (int(x) for x in m.groups())))
        # S4's checker, with the sum held back: it has no culled runs
        real = self.p.add
        held = []

        def add(check, seq, text):
            if check == 'totals' and text.startswith(SUM_PREFIX):
                held.append(text)
                return
            if check == 'kinds' and text == FLAT_S1 and base.P4_MODE == RATIO_MODE:
                text = RATIO_S1
            real(check, seq, text)
        self.p.add = add
        old = base.P4_MODE
        try:
            with open(path, 'rb') as f:
                tm = None
                for raw in f:
                    if b'nv10 totals:' in raw:
                        tm = raw
            mm = re.search(rb'nv10 totals: RETROGL_NV10=(\S+)', tm) if tm else None
            if mm and mm.group(1).decode('latin-1') == RATIO_MODE:
                base.P4_MODE = RATIO_MODE
            super().read_totals(path)
        finally:
            base.P4_MODE = old
            del self.p.add
        t = self.totals
        if t is None:
            for text in held:
                real('totals', '-', text)
            return
        q = self.ratio
        if t['mode'] == RATIO_MODE and self.ratio_text is None:
            real('s5ratio', '-', 'a ratio run with no "nv10 ratio" line after its totals line')
        if t['mode'] != RATIO_MODE and self.ratio_text is not None:
            real('s5ratio', '-', 'a "nv10 ratio" line after a %s totals line' % t['mode'])
        ncull = q['nvdcull'] if q else 0
        nact = sum(t[k] for k in ('act_zero', 'act_drop', 'act_rm', 'act_sw', 'act_q'))
        nprog = (sum(self.programs.values()) if self.programs else 0) + (self.p4line or 0)
        if held:
            self.s4_sum_note = held[0]
        if nact + t['unclassified'] + nprog + ncull != t['draws']:
            real('totals', '-', "the totals line: S1's acts %d + unclassified %d + programs %d + "
                 "culled runs %d (the ratio line), not its %d draws"
                 % (nact, t['unclassified'], nprog, ncull, t['draws']))
        if q is None:
            if self.acts['cull']:
                real('s5ratio', '-', 'act=cull in %d draw(s) of the trace and no ratio line'
                     % self.acts['cull'])
            return
        if q['place'] or q['notp8']:
            real('s5ratio', '-', 'ratio setups with the textures on the wrong TMUs %d, with a '
                 'bump map not P_8 %d (must be 0)' % (q['place'], q['notp8']))
        if not (q['runs'] == q['cullrun'] + q['skip'] == q['nvdcull'] == q['fxcull']):
            real('s5ratio', '-', 'culled runs %d + P5 runs skipped %d, the run count %d, the cull '
                 'counts %d and %d: not all equal' % (q['cullrun'], q['skip'], q['runs'],
                                                      q['nvdcull'], q['fxcull']))
        if sum(q[k] for k in ('e0', 'e1', 'e2', 'e3')) != sum(q[k] for k in ('incoh', 'far',
                                                                             'unpal', 'one')):
            real('s5ratio', '-', 'the effective lobe by class %d/%d/%d/%d does not add up to its '
                 'reasons %d/%d/%d/%d' % tuple(q[k] for k in ('e0', 'e1', 'e2', 'e3', 'incoh',
                                                              'far', 'unpal', 'one')))
        pairs = (('spec culls', self.s5['spec_culls'], q['cullrun'], 'culled runs'),
                 ('color culls', self.s5['color_culls'], q['skip'], 'P5 runs skipped'),
                 ('act=cull', self.acts['cull'], q['nvdcull'], 'the cull count'))
        for name, v, w, what in pairs:
            if self.tail == 'complete' and v != w:
                real('s5ratio', '-', '%s: the trace %d, the ratio line\'s %s %d' % (name, v, what, w))
            elif v > w:
                real('s5ratio', '-', '%s: the trace %d, above the ratio line\'s %s %d'
                     % (name, v, what, w))

    def result(self):
        r = super().result()
        r['s5'] = {'counts': dict(self.s5), 'ratio_line': self.ratio,
                   's4_sum_without_cull': self.s4_sum_note}
        return r


def report(r, out):
    buf = io.StringIO()
    base.report(r, buf)
    text = buf.getvalue()
    s5 = r['s5']
    c = s5['counts']
    q = s5['ratio_line']
    lines = ['S5 (ratio mode): culled spec draws %d, culled color draws %d (judged %d, of those '
             'parts of a cut call %d; after a window not judged %d); skips ended by an alpha '
             'writer %d, by a colour clear %d; colour clears with no alpha mask while armed %d; '
             're-armed by another culled P4 %d\n'
             % (c.get('spec_culls', 0), c.get('color_culls', 0), c.get('color_culls_judged', 0),
                c.get('color_culls_part', 0), c.get('color_culls_unjudged', 0),
                c.get('ended_by_alpha_writer', 0),
                c.get('ended_by_clear', 0), c.get('colour_clears_without_alpha_while_armed', 0),
                c.get('rearmed', 0))]
    if q is not None:
        lines.append(
            'ratio line: x2 by lobe %d/%d/%d/%d, x4 %d; effective by class %d/%d/%d/%d (incoherent '
            '%d, beyond 75 %d, unpaletted %d, one TMU %d); _flat %d; zero corner %d; no table %d; '
            'culled calls %d, runs %d, P5 skipped %d (%d in all, cull counts %d and %d); skips '
            'ended %d; colour runs armed with no call %d; decisions from the call %d (indices %d, '
            'vertices %d), bad H %d, spanning too much %d, from the texture %d, reused %d; G sent '
            '%d kept %d; class tables %d; scans %d; wrong TMUs %d, not P_8 %d, setups outside a '
            'draw %d\n' % tuple(q[k] for k in KEYS))
    elif r['header'] and r['header']['mode'] == RATIO_MODE:
        lines.append('ratio line: none (no --totals, or none in it)\n')
    if s5['s4_sum_without_cull']:
        lines.append('the sum S4\'s checker makes (without the culled runs): %s\n'
                     % s5['s4_sum_without_cull'])
    head = 'nv10s5_trace_check (S5): nv10_trace_check.py\'s checks, the ratio mode\'s acts\n'
    k = text.find('CHECKS:\n')
    out.write(head + (text[:k] + ''.join(lines) + text[k:] if k >= 0 else text + ''.join(lines)))


def check(path, totals=None, fixture=base.FIXTURE, per_draw=None):
    c = S5Checker(base.load_fixture(fixture))
    if per_draw is not None:
        c.per_draw = open(per_draw, 'w')
        c.per_draw.write('seq\tn\tnv\tprogram\tkind\tvar\twhy\tact\tlist_or_named\n')
    try:
        c.run(path)
    finally:
        if c.per_draw is not None:
            c.per_draw.close()
    if totals is not None:
        c.read_totals(totals)
    return c.result()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('trace')
    ap.add_argument('--totals', help='a copy of C:\\retrogl.log from the same run')
    ap.add_argument('--fixture', default=base.FIXTURE)
    ap.add_argument('--json', help='write the result as JSON here')
    ap.add_argument('--per-draw', help='write one TSV line per draw here')
    a = ap.parse_args(argv)
    try:
        r = check(a.trace, a.totals, a.fixture, a.per_draw)
    except base.TraceUnusable as e:
        sys.stderr.write('nv10s5_trace_check: not a usable trace: %s\n' % e)
        return 2
    report(r, sys.stdout)
    if a.json:
        with open(a.json, 'w') as f:
            json.dump(r, f, indent=1, sort_keys=True)
    return 0 if r['pass'] else 1


if __name__ == '__main__':
    sys.exit(main())
