#!/usr/bin/env python3
"""nv10_trace_check.py - DOOM 3 NV10 plan, step S0e (clean-room lane, 2026-12-23).

Checks a RETROGL_NV10_TRACE file (format v1, vcr-kmd/evidence/perf_1222/icdnv10s2/README.md)
written while DOOM 3 1.3 ran on our ICD, against S0a's retail fixture
(tools/fixtures/nv10_retail_calls.json) and design section 2
(docs/research/doom3-v5/impl-nv10-design.md; S0e is section 7's row).

    python3 nv10_trace_check.py TRACE [--totals RETROGL_LOG] [--json OUT]
                                      [--per-draw OUT] [--fixture JSON]

Exit status: 0 every check passed, 1 a check failed, 2 the input is not a usable trace.

The checks, each named in the report (CHECKS block):

  programs     The combiner calls between two boundaries (a draw, Enable/Disable of
               GL_REGISTER_COMBINERS_NV, a context record) split where a program starts
               (CombinerParameteriNV GL_NUM_GENERAL_COMBINERS_NV n, the first call of every
               fixture pass). Each piece must equal one fixture pass: its calls in order, one
               of the alternatives where the fixture has them, then any number of the pass's
               loop calls. A piece with no program start may hold only loop calls of the
               program in force. Pieces that end without a draw are counted, not failed (P3/P5
               sets its program, then skips a light stage whose colour is zero: design 2.4).
  kinds        Every draw under combiners carries S2's kind of the program in force: P1
               falloff, P2 bump_l, P3/P5 color with the variant its B input names
               (PRIMARY_COLOR id modulate, PRIMARY_COLOR inv inverse, ZERO inv ignore), P4
               spec, A amb. Its why must be s2; unknown, soft, unclassified, act=sw and act=?
               must all be 0. Its act is S1's rule (zero, drop; rm for feedback or select)
               or, from S3 on (fxnvhw.h), the program of its own kind: p1 a falloff, a or av
               an amb, p35 a color, p2 or p2v a bump_l, and from S4 on (fxnvspec.h) p4 a spec
               (PROGRAM_ACTS); a program of another kind fails, and so does any other act. Its
               d3 is the state that act is drawn in (D3_OF_ACT; rm: any, the render mode
               decides). p4 is drawn in the flat mode only (P4_MODE: the header's mode); with
               an S4 totals line in the flat mode, a spec draw S4 draws with its lobe (why s2,
               alpha only) drawn by S1's zero or drop fails.
  state        Each draw under combiners has its pass's GL state from design 2.2-2.7: blend,
               colour mask, depth (test on, writes off, EQUAL in a list, the translucent
               function below in the translucent list), stencil (test on, one-sided; ALWAYS
               in the translucent list), texture targets, texgen, texture matrices, arrays,
               and the current texture coordinate the pass reads (P1: unit 0's T = 0.5; A:
               unit 1's T = 0). The alpha test is off: no GL_State in section 2 sets an
               ATEST bit (measured: off in every traced interaction).
  lists        Combiners are on only around interaction lists: no draw under combiners
               outside Enable/Disable, none without them inside. One list = one depth
               function and one stencil function. Per light (design 2.1): a light with
               shadows starts with a stencil-only clear (K 0x400); in its segment the lists
               under the light's stencil function number at most two (local, global), no
               shadow draw follows the second, and after a translucent list or a list under
               stencil ALWAYS (another, unshadowed light) neither a shadow draw nor a list
               under the stencil function comes before the next clear.
  p2colour     The primary colour at every P2 (the colour array is off there, so it is the
               current colour) is recorded; expected: the depth fill's black, 0,0,0,1.
  blendlight   A draw with combiners off, unit 1 2D with texgen S and unit 0 with texgen S, T,
               Q is a blend light (design 2.8): unit 1 texgen S only, object-linear, its T
               (current coordinate) 0, unit 0 texgen S, T, Q object-linear, depth EQUAL.
  foglight     A draw with combiners off, blend SRC_ALPHA, ONE_MINUS_SRC_ALPHA and unit 0
               texgen S and T without Q is a fog light (design 2.8): unit 0 texgen exactly S,
               T; depth EQUAL, or the translucent function for the frustum caps.
  lightlike    A draw with combiners off that writes colour with object- or eye-linear texgen
               on unit 0 or unit 1 (the texgen the blend and fog lights use) and is neither a
               blend light nor a fog light by the two rules above: a light that lost part of the
               state that names it (unit 1's texgen S, unit 0's Q, the fog blend), which
               blendlight and foglight never see, or a pass design 2.8 does not name. Either way
               a person has to look at it. The traced runs have none: their only combiners-off
               texgen is the reflection cube map's (refl).
  errors       No combiner call left a GL error. err=? (an error raised earlier by a call the
               trace does not record was still pending) cannot be judged; it is counted, with
               its first record.
  format       The header is format v1; every record parses; sequence numbers rise by one (a
               reduced fixture may skip); the tail is complete (an X destroy), capped (a T
               line, last) or cut (the process was killed: the records after the last flush
               are reported, not judged).
  totals       With --totals: the last "nv10 totals" line's must-be-zero counts (unknown, soft,
               to software, other, unclassified, unknown programs) are 0 over the WHOLE run,
               including what a capped trace did not record; the trace's own counts equal the
               totals when the trace is complete, and do not exceed them when it is capped.
               The line names its stage: S2 (no program: a program act in the trace fails),
               S3, whose "nv10 programs" line, the one right after it, counts the draws each
               program drew - compared with the trace the same way - or S4, which has that
               line and an "nv10 p4" line after it, counting P4's draws with the lobe (p4 in
               an S2 or S3 trace fails, as does a p4 line after their totals). Any other
               stage, or none, fails: this checker knows the actions of those three. The line
               must add up: the kinds plus unclassified, the reasons plus unclassified, and
               S1's actions plus unclassified (and, from S3 on, the programs; in S4 P4's) are
               its draws; the variants are its color.

THE TRANSLUCENT LIST'S DEPTH FUNCTION.  Design 2.1 and 2.2 call it LESS: that is the name
of DOOM 3's GL_State bit. The live trace (S0e, 2026-12-23) has glDepthFunc(GL_LEQUAL) for
every draw of every translucent list, the same function as the depth fill's, and not one
draw anywhere in the traced frames uses GL_LESS. The checker therefore pins LEQUAL
(TRANSLUCENT_DEPTH); a list drawn with GL_LESS fails, as the design's literal reading.

WHAT NAMES A LIST OR A LIGHT, AND WHAT IS NOT JUDGED.  The checker names things by their GL
state, so a fault in the very state that names a thing reads as another thing:
  * A list is named by its depth function alone: EQUAL is a light's list, TRANSLUCENT_DEPTH the
    translucent list. A translucent list drawn with EQUAL is therefore counted as a list under
    stencil ALWAYS, an unshadowed light's, and nothing fails. "Stencil ALWAYS in the translucent
    list" holds for every list drawn with TRANSLUCENT_DEPTH, not for a translucent list the game
    drew with another function: the GL state cannot tell those apart.
  * A blend light is named by unit 1 2D with texgen S and unit 0 texgen S, T, Q; a fog light by
    its blend and unit 0 texgen S, T without Q. A light that lost part of that state is reported
    by lightlike, not judged by blendlight or foglight.
  * Not judged: the cull state (section 2 sets none) and a list's stencil reference, masks and
    operations (only the stencil test, one-sidedness and the function are).

A reduced fixture (nv10_trace_reduce.py) carries a "# reduced:" line after the header:
sequence numbers may only rise there (they skip between windows), values scrubbed to "-" are
accepted where no check reads them, and each "# window" line starts a window: the bracket,
the pending calls, the light's segment and the replayed combiner state are forgotten (the S
and N in force stay; the reducer writes them again). The fixture carries its run's totals
line as a comment, so --totals FIXTURE compares it like a capped trace.

Nothing here runs on silicon: the trace comes from DOOM 3 under Wine on our ICD over the
recording fake glide3x.

Our own code (MIT, as the ICD).
"""

import argparse
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURE = os.path.join(HERE, 'fixtures', 'nv10_retail_calls.json')

TRANSLUCENT_DEPTH = 'LEQUAL'      # design 2.1/2.2 "LESS": DOOM 3's GL_State bit, measured LEQUAL
LIST_DEPTH = 'EQUAL'              # design 2.2: the local and global lists
KIND_OF_PASS = {'P1': 'falloff', 'P2': 'bump_l', 'P3/P5': 'color', 'P4': 'spec', 'A': 'amb'}
PASS_OF_KIND = {v: k for k, v in KIND_OF_PASS.items()}
NUM_PNAME = 'GL_NUM_GENERAL_COMBINERS_NV'
# P3/P5's B input (design 2.4): which vertex-colour variant each alternative is
VARIANT_OF_B = {('GL_PRIMARY_COLOR_NV', 'GL_UNSIGNED_IDENTITY_NV'): 'modulate',
                ('GL_PRIMARY_COLOR_NV', 'GL_UNSIGNED_INVERT_NV'): 'inverse',
                ('GL_ZERO', 'GL_UNSIGNED_INVERT_NV'): 'ignore'}
AMB_C0 = (0.5, 0.115, 0.8925, 1.0)     # design 2.7: the ambient light vector
PROGRAM_CALLS = ('CombinerParameterfvNV', 'CombinerParameterivNV', 'CombinerParameterfNV',
                 'CombinerParameteriNV', 'CombinerInputNV', 'CombinerOutputNV',
                 'FinalCombinerInputNV')
VECTOR_SETTERS = ('CombinerParameterfvNV', 'CombinerParameterivNV')
S_KEYS = ('blend', 'mask', 'depth', 'stencil', 'twoside', 'alpha', 'cull', 'u0', 'u1', 'tc0',
          'tc1', 'col', 'cur.col', 'cur.tc0', 'cur.tc1')
D_KEYS = ('n', 'nv', 'kind', 'var', 'why', 'act', 'key', 'raw', 'soft', 'look', 'miss', 'fb',
          'd3', 'mask', 'serial', 'prims', 'count', 'verts')
HEADER = re.compile(r'^# retrogl nv10 trace v1 - exe (.+), RETROGL_NV10=(\S+), at most (\d+) '
                    r'MB \(icdnv10s2/README\.md\)$')
TOTALS = re.compile(
    r'nv10 totals: RETROGL_NV10=(?P<mode>\S+) .*? - (?P<draws>\d+) draw\(s\) under combiners: '
    r'falloff (?P<falloff>\d+), bump_l (?P<bump_l>\d+), spec (?P<spec>\d+), amb (?P<amb>\d+), '
    r'color (?P<color>\d+) \(modulate (?P<modulate>\d+), inverse (?P<inverse>\d+), '
    r'ignore (?P<ignore>\d+)\), unknown (?P<unknown>\d+); why: s2 (?P<why_s2>\d+), '
    r'form (?P<why_form>\d+), unit0 (?P<why_unit0>\d+), unit1 (?P<why_unit1>\d+), '
    r'soft (?P<why_soft>\d+); drawn with source alpha 0 (?P<act_zero>\d+), dropped '
    r'(?P<act_drop>\d+), feedback/select (?P<act_rm>\d+), to software (?P<act_sw>\d+) '
    r'\(must be 0\), other (?P<act_q>\d+) \(must be 0\), unclassified (?P<unclassified>\d+); '
    r'unknown programs \(first 8\): (?P<unknown_programs>.*?); classifier: (?P<lookups>\d+) '
    r'lookup\(s\), (?P<misses>\d+) miss\(es\); soft (?P<soft>\d+) \(')
# the stage that wrote the totals line: "(S2: classified, drawn by S1's rule ...)", "(S3: P1,
# P2, A and P3/P5 drawn by programs of their own ...)"
STAGE = re.compile(r'nv10 totals: RETROGL_NV10=\S+ \((S\d+)[:)]')
# S3's second line (fxnvdraw.c fxnvDestroy), right after the totals line: what each program drew
PROGRAMS = re.compile(
    r'nv10 programs: drawn p1 (?P<p1>\d+), a (?P<a>\d+), a unpaletted (?P<av>\d+), p3/p5 '
    r'(?P<p35>\d+), p2 (?P<p2>\d+), p2 per vertex (?P<p2v>\d+); ')
# S4's third line (fxnvdraw.c fxnvDestroy), right after the programs line: P4's draws with the
# flat mode's lobe (fxnvspec.h)
P4LINE = re.compile(r"nv10 p4: drawn (?P<p4>\d+) \(the flat mode's true lobe\); ")
# S3 (fxnvhw.h fxnvh_state): the program each act names, by S2's kind (A: av when unit 0 is
# unpaletted, P2: p2v in the per-vertex DOT3 mode); S4 (fxnvspec.h fxnvs_state): p4, P4 with
# the lobe; S1's rule and the render mode are open to every kind
PROGRAM_ACTS = {'p1': 'falloff', 'a': 'amb', 'av': 'amb', 'p35': 'color', 'p2': 'bump_l',
                'p2v': 'bump_l', 'p4': 'spec'}
PROGRAM_NAMES = ('p1', 'a', 'av', 'p35', 'p2', 'p2v')     # the programs line's order (S3's)
S1_ACTS = ('zero', 'drop', 'rm')
# fxdrv.h FXD3S_*: the state each act is drawn in (fxnvdraw.c nvd_act); rm is the render-mode
# fallback, whatever the state
D3_OF_ACT = {'drop': 2, 'zero': 5, 'p1': 6, 'a': 7, 'av': 8, 'p35': 9, 'p2': 1, 'p2v': 3,
             'p4': 10}
# the stages whose totals line this checker reads, and the acts each may record
STAGE_ACTS = {'S2': S1_ACTS, 'S3': S1_ACTS + PROGRAM_NAMES,
              'S4': S1_ACTS + PROGRAM_NAMES + ('p4',)}
# S4 draws P4 with its lobe in this mode only (fxnvdraw.c fxnvHwState; the trace header's mode)
P4_MODE = 'flat'
MAX_EXAMPLES = 5


class TraceUnusable(Exception):
    """the input is not a trace this checker can read (exit 2)"""


# ---- the fixture --------------------------------------------------------------------------

class Pass:
    def __init__(self, label, steps, loops):
        self.label = label
        self.kind = KIND_OF_PASS[label]
        self.steps = steps          # [tuple of alternative call tuples]
        self.loops = loops          # frozenset of loop call tuples

    def variant(self, alt_call):
        if alt_call is None:
            return '-'
        return VARIANT_OF_B[(alt_call[4], alt_call[5])]


def _fixture_call(c):
    return (c['fn'],) + tuple(str(a) for a in c['args'])


def load_fixture(path=FIXTURE):
    with open(path) as f:
        data = json.load(f)
    if data.get('schema') != 'nvxref/1':
        raise ValueError('fixture %s: schema %r, not nvxref/1' % (path, data.get('schema')))
    passes = []
    for p in data['passes']:
        label = p['label']
        if label not in KIND_OF_PASS:
            raise ValueError('fixture pass %r: no S2 kind for it' % label)
        steps, loops, seen_loop = [], set(), False
        for c in p['calls']:
            if c.get('loop'):
                seen_loop = True
                loops.add(_fixture_call(c))
                continue
            if seen_loop:
                raise ValueError('fixture pass %s: a loop call before a program call - the '
                                 'matcher assumes loop calls come last' % label)
            if 'alternatives' in c:
                alts = tuple(_fixture_call(a) for a in c['alternatives'])
                for a in alts:
                    if label != 'P3/P5' or (a[4], a[5]) not in VARIANT_OF_B:
                        raise ValueError('fixture pass %s: alternative %r has no variant name'
                                         % (label, a))
                steps.append(alts)
            else:
                steps.append((_fixture_call(c),))
        if steps[0] != (('CombinerParameteriNV', NUM_PNAME, steps[0][0][2]),):
            raise ValueError('fixture pass %s does not start with %s' % (label, NUM_PNAME))
        passes.append(Pass(label, steps, frozenset(loops)))
    return passes


# ---- the run's totals ---------------------------------------------------------------------

def last_lines(path):
    """the last "nv10 totals" line of a retrogl.log (or of a reduced fixture's comments), and
    the first "nv10 programs" and "nv10 p4" lines after it - S3 writes the programs line right
    after each totals line, S4 the p4 line after that, at every context destroy (fxnvdraw.c
    fxnvDestroy); one before the last totals line is an earlier destroy's -> (totals line,
    programs line, p4 line), each None when absent"""
    last = prog = p4 = None
    with open(path, 'rb') as f:
        for raw in f:
            if b'nv10 totals:' in raw:
                last = raw.decode('latin-1').strip()
                prog = p4 = None
            elif b'nv10 programs:' in raw and last is not None and prog is None:
                prog = raw.decode('latin-1').strip()
            elif b'nv10 p4:' in raw and last is not None and p4 is None:
                p4 = raw.decode('latin-1').strip()
    return last, prog, p4


def last_totals(path):
    """(the last totals line, the programs line after it): last_lines without S4's p4 line"""
    return last_lines(path)[:2]


# ---- the record parsers -------------------------------------------------------------------

def parse_state(body):
    d = {}
    for tok in body.split(' '):
        k, sep, v = tok.partition('=')
        if not sep or k in d:
            raise ValueError('S token %r' % tok[:60])
        d[k] = v
    for k in S_KEYS:
        if k not in d:
            raise ValueError('S record without %s' % k)
    return d


def parse_draw(body):
    toks = body.split(' ')
    if len(toks) != len(D_KEYS):
        raise ValueError('D record with %d fields' % len(toks))
    d = {}
    for k, tok in zip(D_KEYS, toks):
        kk, sep, v = tok.partition('=')
        if kk != k or not sep:
            raise ValueError('D field %r where %s= belongs' % (tok[:40], k))
        d[k] = v
    if d['nv'] not in ('0', '1'):
        raise ValueError('D nv=%s' % d['nv'])
    return d


def parse_call(body):
    """-> (fn, call tuple for matching, values or None, err, chg); a vector setter's values
    are matched as the fixture's <ptr>"""
    toks = body.split(' ')
    if len(toks) < 3 or not toks[-2].startswith('err=') or toks[-1] not in ('chg=0', 'chg=1'):
        raise ValueError('C record %r' % body[:80])
    err = toks[-2][4:]
    args = toks[1:-2]
    fn = toks[0]
    if '->' in args:
        args = args[:args.index('->')]
    values = None
    if fn in VECTOR_SETTERS and len(args) == 2 and args[1] != 'NULL':
        values = args[1]
        args = [args[0], '<ptr>']
    call = (fn,) + tuple(args)
    return fn, call, values, err, toks[-1] == 'chg=1', combiner_effect(call, values)


# ---- the replay: the combiner state the traced calls leave, against N and chg -------------

STAGE_OF = {'GL_COMBINER0_NV': 0, 'GL_COMBINER1_NV': 1}
PORTION_OF = {'GL_RGB': 'rgb', 'GL_ALPHA': 'a'}
VAR_OF = dict(('GL_VARIABLE_%s_NV' % v, i) for i, v in enumerate('ABCDEFG'))
NTOK = ('num', 'clamp', 'c0', 'c1', 's0rgb', 's0a', 's1rgb', 's1a', 'fin')
RESET = 'reset'        # an effect the model cannot follow: everything becomes unknown
MISSING = object()


def clamp01(v):
    """a constant as the ICD stores it: clamped to [0, 1], a NaN as 0 (icdnv10s2/README.md)"""
    try:
        x = float(v)
    except ValueError:
        return 0.0
    if x != x:
        return 0.0
    return min(max(x, 0.0), 1.0)


def combiner_effect(call, values):
    """-> {model key: value, or None when the call's value was scrubbed}, {} for a call that
    changes nothing (a getter), or RESET"""
    fn = call[0]
    if fn in ('Enable', 'Disable'):
        return {'enabled': 1 if fn == 'Enable' else 0}
    if fn == 'CombinerInputNV' and len(call) == 7:
        return {('s', STAGE_OF[call[1]], PORTION_OF[call[2]], VAR_OF[call[3]]): call[4:7]}
    if fn == 'CombinerOutputNV' and len(call) == 11:
        return {('o', STAGE_OF[call[1]], PORTION_OF[call[2]]): call[3:11]}
    if fn == 'FinalCombinerInputNV' and len(call) == 5:
        return {('f', VAR_OF[call[1]]): call[2:5]}
    if fn in ('CombinerParameteriNV', 'CombinerParameterfNV') and len(call) == 3:
        v = values if values is not None else call[2]
        if call[1] == NUM_PNAME:
            return {'num': int(float(v))}
        if call[1] == 'GL_COLOR_SUM_CLAMP_NV':
            return {'clamp': 0 if v in ('GL_FALSE', '0') or v == '0.0' else 1}
        return RESET
    if fn in VECTOR_SETTERS and len(call) == 3:
        if call[1] in ('GL_CONSTANT_COLOR0_NV', 'GL_CONSTANT_COLOR1_NV'):
            key = 'c' + call[1][17]
            if fn == 'CombinerParameterfvNV' and values not in (None, '-'):
                c = tuple(clamp01(x) for x in values.split(','))
                return {key: c} if len(c) == 4 else RESET
            return {key: None}
        if call[1] in (NUM_PNAME, 'GL_COLOR_SUM_CLAMP_NV') and values not in (None, '-'):
            return combiner_effect((call[0][:-1], call[1], values), None)
        return RESET
    if fn in PROGRAM_CALLS or fn == 'PopAttrib':
        return RESET
    return {}


def ntok_index(k):
    if k[0] in ('s', 'o'):
        return 4 + 2 * k[1] + (0 if k[2] == 'rgb' else 1)
    if k[0] == 'f':
        return 8
    return {'num': 0, 'clamp': 1, 'c0': 2, 'c1': 3}.get(k)


def parse_ntok(i, tok):
    """one token of an N record -> {model key: value or None (scrubbed)}"""
    name, sep, v = tok.partition('=')
    if name != NTOK[i] or not sep:
        raise ValueError('N token %r where %s= belongs' % (tok[:30], NTOK[i]))
    if i < 2:
        return {NTOK[i]: int(v)}
    if i < 4:
        if v == '-':
            return {NTOK[i]: None}
        c = tuple(float(x) for x in v.split(','))
        if len(c) != 4:
            raise ValueError('N %s with %d values' % (NTOK[i], len(c)))
        return {NTOK[i]: c}
    parts = v.split(';')
    if i < 8:
        st, por = (i - 4) // 2, ('rgb', 'a')[(i - 4) % 2]
        if len(parts) != 5:
            raise ValueError('N %s with %d parts' % (NTOK[i], len(parts)))
        out = {('s', st, por, j): tuple(parts[j].split('/')) for j in range(4)}
        out[('o', st, por)] = tuple(parts[4].split(','))
    else:
        if len(parts) != 7:
            raise ValueError('N fin with %d parts' % len(parts))
        out = {('f', j): tuple(parts[j].split('/')) for j in range(7)}
    for k, val in out.items():
        if len(val) != (8 if k[0] == 'o' else 3):
            raise ValueError('N %s: %r' % (NTOK[i], '/'.join(val)[:40]))
    return out


def key_name(k):
    if isinstance(k, str):
        return k
    if k[0] == 's':
        return 's%d%s.%s' % (k[1], k[2], 'ABCD'[k[3]])
    if k[0] == 'o':
        return 's%d%s.out' % (k[1], k[2])
    return 'fin.%s' % 'ABCDEFG'[k[1]]


def show(v):
    if v is None:
        return '-'
    if isinstance(v, tuple):
        return ('/' if len(v) == 3 else ',').join(('%g' % x) if isinstance(x, float) else str(x)
                                                  for x in v)
    return str(v)


def floats(v):
    """'a,b,c,d' -> tuple of floats; '-' (scrubbed) -> None"""
    if v == '-':
        return None
    return tuple(float(x) for x in v.split(','))


def texgen(s, unit):
    """{'s': 'obj', ...} for the unit's enabled texgen coordinates"""
    g = {}
    for c in 'strq':
        v = s.get('%s.%s' % (unit, c))
        if v is not None:
            g[c] = v.split(':', 1)[0]
    return g


def array(v):
    """'off' -> None; 'on,size,type,stride,strideB' -> (size, type, stride, strideB)"""
    if v == 'off':
        return None
    p = v.split(',')
    return (int(p[1]), p[2], int(p[3]), int(p[4]))


# ---- design section 2, per pass -----------------------------------------------------------

def _blend(s):
    p = s['blend'].split(',')
    return p[0], tuple(p[1:5]), p[5]


def _blend_is(s, src, dst):
    on, f, eq = _blend(s)
    return on == 'on' and f == (src, dst, src, dst) and eq == 'FUNC_ADD'


def _blend_replace(s):
    on, f, eq = _blend(s)
    return on == 'off' or (f == ('ONE', 'ZERO', 'ONE', 'ZERO') and eq == 'FUNC_ADD')


def _cur(s, key, i, want):
    """the current attribute's component i equals want; None when scrubbed"""
    v = floats(s[key])
    if v is None:
        return None
    return v[i] == want


def list_kind(s):
    """'list' (EQUAL), 'translucent' (TRANSLUCENT_DEPTH) or None (anything else)"""
    f = s['depth'].split(',')[1]
    if f == LIST_DEPTH:
        return 'list'
    if f == TRANSLUCENT_DEPTH:
        return 'translucent'
    return None


def check_interaction_state(kind, var, s):
    """design 2.2-2.7 for one draw under combiners -> [problem]"""
    pr = []
    depth = s['depth'].split(',')
    sten = s['stencil'].split(',')
    if depth[0] != 'on':
        pr.append('depth test off')
    if depth[2] != '0':
        pr.append('depth writes on')
    lk = list_kind(s)
    if lk is None:
        pr.append('depth function %s (a list draws %s, the translucent list %s)'
                  % (depth[1], LIST_DEPTH, TRANSLUCENT_DEPTH))
    if sten[0] != 'on':
        pr.append('stencil test off')
    if lk == 'translucent' and sten[1] != 'ALWAYS':
        pr.append('translucent list with stencil %s, not ALWAYS' % sten[1])
    if s['twoside'] != '0':
        pr.append('two-sided stencil under combiners')
    if s['alpha'].split(',')[0] != 'off':
        pr.append('alpha test on')
    g0, g1 = texgen(s, 'u0'), texgen(s, 'u1')
    t0, t1 = s['u0'].split(',')[0], s['u1'].split(',')[0]
    tc0, tc1, col = array(s['tc0']), array(s['tc1']), array(s['col'])

    def st_array(where):
        if tc0 is None or tc0[0] != 2 or tc0[1] != 'FLOAT':
            pr.append('%s: unit 0 st array %s, not on,2,FLOAT' % (where, s['tc0']))

    if kind == 'falloff':                                   # design 2.2
        if not _blend_replace(s):
            pr.append('P1 blend %s, not off (ONE, ZERO)' % s['blend'])
        if s['mask'] != '---a':
            pr.append('P1 colour mask %s, not ---a' % s['mask'])
        if t0 != '2d':
            pr.append('P1 unit 0 %s, not 2d' % t0)
        if g0 != {'s': 'obj'}:
            pr.append('P1 unit 0 texgen %s, not S object-linear only' % sorted(g0.items()))
        if 'u0.mat' in s:
            pr.append('P1 unit 0 texture matrix')
        t = _cur(s, 'cur.tc0', 1, 0.5)
        if t is None:
            pr.append('P1 unit 0 current T scrubbed')
        elif not t:
            pr.append('P1 unit 0 current T %s, not 0.5' % s['cur.tc0'].split(',')[1])
        if t1 != 'off':
            pr.append('P1 unit 1 %s, not off' % t1)
        if tc0 is not None or tc1 is not None or col is not None:
            pr.append('P1 arrays tc0=%s tc1=%s col=%s, not off' % (s['tc0'], s['tc1'], s['col']))
    elif kind == 'bump_l':                                  # design 2.3
        if not _blend_is(s, 'DST_ALPHA', 'ZERO'):
            pr.append('P2 blend %s, not DST_ALPHA, ZERO' % s['blend'])
        if s['mask'] != '---a':
            pr.append('P2 colour mask %s, not ---a' % s['mask'])
        if t0 != '2d' or g0:
            pr.append('P2 unit 0 %s texgen %s, not 2d without texgen' % (t0, sorted(g0)))
        st_array('P2')
        if t1 != 'cube' or g1 or 'u1.mat' in s:
            pr.append('P2 unit 1 %s texgen %s%s, not the cube without texgen or matrix'
                      % (t1, sorted(g1), ' matrix' if 'u1.mat' in s else ''))
        if tc1 is None or tc1[0] != 3 or tc1[1] != 'FLOAT' or tc1[3] != 12:
            pr.append('P2 unit 1 array %s, not 3 floats at 12 bytes' % s['tc1'])
        if col is not None:
            pr.append('P2 colour array on')
    elif kind == 'color':                                   # design 2.4 (P5: 2.6)
        if not _blend_is(s, 'DST_ALPHA', 'ONE'):
            pr.append('P3/P5 blend %s, not DST_ALPHA, ONE' % s['blend'])
        if s['mask'] != 'rgb-':
            pr.append('P3/P5 colour mask %s, not rgb-' % s['mask'])
        if t0 != '2d' or g0:
            pr.append('P3/P5 unit 0 %s texgen %s, not 2d without texgen' % (t0, sorted(g0)))
        st_array('P3/P5')
        if t1 != '2d':
            pr.append('P3/P5 unit 1 %s, not 2d' % t1)
        if g1 != {'s': 'obj', 't': 'obj', 'q': 'obj'}:
            pr.append('P3/P5 unit 1 texgen %s, not S, T, Q object-linear' % sorted(g1.items()))
        if tc1 is not None:
            pr.append('P3/P5 unit 1 array on')
        if var in ('modulate', 'inverse'):
            if col is None or col[0] != 4 or col[1] != 'UNSIGNED_BYTE':
                pr.append('P3/P5 %s: colour array %s, not on,4,UNSIGNED_BYTE' % (var, s['col']))
        elif col is not None:
            pr.append('P3/P5 %s: colour array on' % var)
    elif kind == 'spec':                                    # design 2.5
        if not _blend_is(s, 'DST_ALPHA', 'SRC_ALPHA'):
            pr.append('P4 blend %s, not DST_ALPHA, SRC_ALPHA' % s['blend'])
        if s['mask'] != '---a':
            pr.append('P4 colour mask %s, not ---a' % s['mask'])
        if t0 != '2d' or g0:
            pr.append('P4 unit 0 %s texgen %s, not 2d without texgen' % (t0, sorted(g0)))
        st_array('P4')
        if t1 != 'cube' or g1 or 'u1.mat' in s:
            pr.append('P4 unit 1 %s texgen %s%s, not the cube without texgen or matrix'
                      % (t1, sorted(g1), ' matrix' if 'u1.mat' in s else ''))
        if tc1 is None or tc1[0] != 4 or tc1[1] != 'FLOAT' or tc1[3] != 16:
            pr.append('P4 unit 1 array %s, not 4 floats tightly packed (16 bytes)' % s['tc1'])
    elif kind == 'amb':                                     # design 2.7
        if not _blend_replace(s):
            pr.append('A blend %s, not off (ONE, ZERO)' % s['blend'])
        if s['mask'] != '---a':
            pr.append('A colour mask %s, not ---a' % s['mask'])
        if t0 != '2d' or g0:
            pr.append('A unit 0 %s texgen %s, not 2d without texgen' % (t0, sorted(g0)))
        st_array('A')
        if t1 != '2d':
            pr.append('A unit 1 %s, not 2d' % t1)
        if g1 != {'s': 'obj'}:
            pr.append('A unit 1 texgen %s, not S object-linear only' % sorted(g1.items()))
        t = _cur(s, 'cur.tc1', 1, 0.0)
        if t is None:
            pr.append('A unit 1 current T scrubbed')
        elif not t:
            pr.append('A unit 1 current T %s, not 0' % s['cur.tc1'].split(',')[1])
    else:
        pr.append('no section 2 table for kind %s' % kind)
    return pr


SIG_KEYS = {
    'falloff': ('blend', 'mask', 'depth', 'stencil', 'twoside', 'alpha', 'u0', 'u0.s', 'u0.t',
                'u0.r', 'u0.q', 'u0.mat', 'u1', 'tc0', 'tc1', 'col', 'cur.tc0'),
    'bump_l': ('blend', 'mask', 'depth', 'stencil', 'twoside', 'alpha', 'u0', 'u0.s', 'u0.t',
               'u0.r', 'u0.q', 'u1', 'u1.s', 'u1.t', 'u1.r', 'u1.q', 'u1.mat', 'tc0', 'tc1',
               'col'),
    'color': ('blend', 'mask', 'depth', 'stencil', 'twoside', 'alpha', 'u0', 'u0.s', 'u0.t',
              'u0.r', 'u0.q', 'u1', 'u1.s', 'u1.t', 'u1.r', 'u1.q', 'tc0', 'tc1', 'col'),
    'spec': ('blend', 'mask', 'depth', 'stencil', 'twoside', 'alpha', 'u0', 'u0.s', 'u0.t',
             'u0.r', 'u0.q', 'u1', 'u1.s', 'u1.t', 'u1.r', 'u1.q', 'u1.mat', 'tc0', 'tc1'),
    'amb': ('blend', 'mask', 'depth', 'stencil', 'twoside', 'alpha', 'u0', 'u0.s', 'u0.t',
            'u0.r', 'u0.q', 'u1', 'u1.s', 'u1.t', 'u1.r', 'u1.q', 'tc0', 'cur.tc1'),
}


def _gen_mode_only(v):
    return v.split(':', 1)[0] if v is not None else None


def state_signature(kind, var, s):
    """the fields check_interaction_state reads (texgen planes reduced to their mode), so
    equal signatures give equal verdicts"""
    keys = SIG_KEYS.get(kind)
    if keys is None:
        return (kind, var)
    out = [kind, var]
    for k in keys:
        v = s.get(k)
        if v is not None and len(k) == 4 and k[2] == '.':     # u0.s etc: the mode only
            v = _gen_mode_only(v)
        elif k in ('u0.mat', 'u1.mat'):
            v = v is not None
        out.append(v)
    return tuple(out)


LINEAR_TEXGEN = ('obj', 'eye')    # the texgen modes of the blend and fog lights' planes


def classify_nv0(s):
    """a draw with combiners off: 'shadow', 'blend_light', 'fog_light', 'light_candidate' (it
    writes colour with object- or eye-linear texgen on a unit and is neither light) or None"""
    if s['mask'] == '----':
        sten = s['stencil'].split(',')
        if sten[0] == 'on' and (s['twoside'] == '1' or sten[5:8] != ['KEEP', 'KEEP', 'KEEP']):
            return 'shadow'
        return None
    g0, g1 = texgen(s, 'u0'), texgen(s, 'u1')
    t1 = s['u1'].split(',')[0]
    if t1 == '2d' and 's' in g1 and {'s', 't', 'q'} <= set(g0):
        return 'blend_light'
    on, f, _ = _blend(s)
    if (on == 'on' and f[:2] == ('SRC_ALPHA', 'ONE_MINUS_SRC_ALPHA') and {'s', 't'} <= set(g0)
            and 'q' not in g0):
        return 'fog_light'
    if any(m in LINEAR_TEXGEN for m in list(g0.values()) + list(g1.values())):
        return 'light_candidate'
    return None


def _gen_text(g):
    return ' '.join('%s:%s' % kv for kv in sorted(g.items())) or '-'


def check_nv0_state(what, s):
    pr = []
    g0, g1 = texgen(s, 'u0'), texgen(s, 'u1')
    f = s['depth'].split(',')[1]
    if what == 'blend_light':                               # design 2.8
        if g1 != {'s': 'obj'}:
            pr.append('blend light unit 1 texgen %s, not S object-linear only'
                      % sorted(g1.items()))
        t = _cur(s, 'cur.tc1', 1, 0.0)
        if t is None:
            pr.append('blend light unit 1 current T scrubbed')
        elif not t:
            pr.append('blend light unit 1 current T %s, not 0' % s['cur.tc1'].split(',')[1])
        if g0 != {'s': 'obj', 't': 'obj', 'q': 'obj'}:
            pr.append('blend light unit 0 texgen %s, not S, T, Q object-linear'
                      % sorted(g0.items()))
        if f != LIST_DEPTH:
            pr.append('blend light depth function %s, not %s' % (f, LIST_DEPTH))
    elif what == 'fog_light':                               # design 2.8
        if set(g0) != {'s', 't'}:
            pr.append('fog light unit 0 texgen %s, not S, T' % sorted(g0.items()))
        if f not in (LIST_DEPTH, TRANSLUCENT_DEPTH):
            pr.append('fog light depth function %s, not %s (caps: %s)'
                      % (f, LIST_DEPTH, TRANSLUCENT_DEPTH))
    return pr


# ---- the checker --------------------------------------------------------------------------

class Problems:
    """named checks, each with a count and its first examples"""

    def __init__(self):
        self.count = collections.Counter()
        self.examples = collections.defaultdict(list)

    def add(self, check, seq, text):
        self.count[check] += 1
        ex = self.examples[check]
        if len(ex) < MAX_EXAMPLES:
            ex.append('seq %s: %s' % (seq, text))


CHECKS = ('format', 'errors', 'programs', 'replay', 'kinds', 'state', 'lists', 'p2colour',
          'blendlight', 'foglight', 'lightlike', 'totals')


class Ctx:
    def __init__(self, num):
        self.num = num
        self.S = None               # parsed state in force
        self.Sraw = None
        self.N = None
        self.inside = False
        self.bracket = None
        self.pending = []           # (seq, call tuple, values)
        self.active = None          # (Pass, alt call) in force
        self.segment = 'unknown'    # 'view', 'light' (after a stencil clear) or 'unknown'
        self.reset_segment()
        self.rc = {'enabled': 0}    # the replayed combiner state: key -> value (GL: disabled)
        self.rc_touched = set()     # keys the calls set since the last N
        self.rc_ntoks = None        # the last N record's tokens

    def window(self):
        """a reduced fixture's window starts: what came before it was left out. The S and N
        in force stay: the reducer writes them again after the window line when they lie
        between two windows"""
        self.inside = False
        self.bracket = None
        self.pending = []
        self.active = None
        self.segment = 'unknown'
        self.reset_segment()
        self.rc = {}
        self.rc_touched = set()
        self.rc_ntoks = None

    def reset_segment(self):
        self.sten_lists = 0         # lists under a stencil function other than ALWAYS
        self.after_translucent = False
        self.after_always = False


class Checker:
    def __init__(self, passes):
        self.passes = passes
        self.p = Problems()
        self.reduced = False
        self.header = None
        self.records = collections.Counter()
        self.tail = 'cut'
        self.tail_note = ''
        self.calls = collections.Counter()
        self.pending_errors = 0
        self.first_pending_error = None
        self.prog_drawn = collections.Counter()      # (label, variant) -> draws
        self.prog_set = collections.Counter()        # (label, variant) -> pieces
        self.prog_undrawn = collections.Counter()    # (label, variant) -> pieces with no draw
        self.loop_calls = 0
        self.kinds = collections.Counter()
        self.vars = collections.Counter()
        self.whys = collections.Counter()
        self.acts = collections.Counter()
        self.act_kind = collections.Counter()        # (kind, act) -> draws
        self.nv1 = 0
        self.nv0 = 0
        self.soft = 0
        self.unclassified = 0
        self.unknown_keys = collections.Counter()
        self.state_checked = collections.Counter()
        self.lists = collections.Counter()           # (list kind, stencil function) -> lists
        self.list_draws = collections.Counter()      # list kind -> draws
        self.p2colour = collections.Counter()
        self.nv0_kinds = collections.Counter()
        self.blend_t = collections.Counter()
        self.fog_depth = collections.Counter()
        self.nv0_texgen = collections.Counter()
        self.tc_strides = collections.Counter()      # (kind, array, GL stride, byte stride)
        self.views = 0
        self.stencil_clears = 0
        self.segments_checked = 0
        self.ctxs = {}
        self.cur = None
        self.sig_cache = {}
        self.call_cache = {}
        self.ntok_cache = {}
        self.replay = collections.Counter()
        self.windows = 0
        self.last_seq = None
        self.per_draw = None
        self.totals = None
        self.totals_note = ''
        self.stage = None                            # the totals line's: 'S2', 'S3', ...
        self.programs = None                         # S3's programs line, parsed
        self.p4line = None                           # S4's p4 line: P4's draws with the lobe
        self.spec_by_s1 = []                         # spec draws S4 draws with the lobe, by S1

    # -- program pieces --
    def match_piece(self, calls):
        """calls: [call tuple] starting with the NUM call -> (Pass, alt call, loops) or None"""
        found = []
        for p in self.passes:
            n = len(p.steps)
            if len(calls) < n:
                continue
            alt, ok = None, True
            for i in range(n):
                c = calls[i]
                if c not in p.steps[i]:
                    ok = False
                    break
                if len(p.steps[i]) > 1:
                    alt = c
            if ok and all(c in p.loops for c in calls[n:]):
                found.append((p, alt, len(calls) - n))
        if len(found) != 1:
            return None
        return found[0]

    def settle(self, ctx, seq, drawn):
        """match ctx.pending; set ctx.active; -> True when the pieces all matched"""
        pend = ctx.pending
        if not pend:
            return True
        ctx.pending = []
        starts = [i for i, (_, c, _) in enumerate(pend)
                  if c[0] == 'CombinerParameteriNV' and c[1] == NUM_PNAME]
        ok = True
        head = pend[:starts[0]] if starts else pend
        if head:
            if ctx.active is None or not all(c in ctx.active[0].loops for _, c, _ in head):
                self.p.add('programs', head[0][0], 'calls %s with no program start, and not '
                           'loop calls of the program in force (%s)'
                           % ([' '.join(c) for _, c, _ in head][:4],
                              ctx.active[0].label if ctx.active else 'none'))
                ok = False
                ctx.active = None
            else:
                self.loop_calls += len(head)
        for j, i in enumerate(starts):
            end = starts[j + 1] if j + 1 < len(starts) else len(pend)
            piece = pend[i:end]
            m = self.match_piece([c for _, c, _ in piece])
            if m is None:
                self.p.add('programs', piece[0][0], 'a program equal to no fixture pass: %s'
                           % ' | '.join(' '.join(c[:4]) for _, c, _ in piece))
                ok = False
                ctx.active = None
                continue
            p, alt, nloop = m
            key = (p.label, p.variant(alt))
            self.prog_set[key] += 1
            self.loop_calls += nloop
            if j + 1 < len(starts) or not drawn:
                self.prog_undrawn[key] += 1
            ctx.active = (p, alt)
            if p.label == 'A':
                for _, c, v in piece:
                    if c[1] == 'GL_CONSTANT_COLOR0_NV' and v is not None and v != '-':
                        got = floats(v)
                        if any(abs(a - b) > 1e-6 for a, b in zip(got, AMB_C0)):
                            self.p.add('programs', piece[0][0], 'A: CONSTANT_COLOR0 %s, not %s'
                                       % (v, ','.join('%g' % x for x in AMB_C0)))
        return ok

    # -- lists and lights --
    def close_bracket(self, ctx, seq):
        b = ctx.bracket
        ctx.inside = False
        ctx.bracket = None
        if b is None or b['kind'] is None:
            self.lists[('empty', '-')] += 1
            return
        self.lists[(b['kind'], b['stencil'])] += 1
        if b['kind'] == 'translucent':
            ctx.after_translucent = True
        elif b['stencil'] == 'ALWAYS':
            ctx.after_always = True
        else:
            if ctx.segment == 'view':
                self.p.add('lists', b['seq'], 'a list under stencil %s with no stencil clear '
                           'for its light' % b['stencil'])
            if ctx.after_translucent or ctx.after_always:
                self.p.add('lists', b['seq'], 'a list under stencil %s after %s, with no '
                           'stencil clear between' % (b['stencil'], 'a translucent list'
                                                      if ctx.after_translucent else
                                                      'a list under stencil ALWAYS'))
            ctx.sten_lists += 1
            if ctx.sten_lists > 2:
                self.p.add('lists', b['seq'], 'a third list under the light\'s stencil '
                           'function (local, global only)')

    def shadow(self, ctx, seq):
        if ctx.segment == 'unknown':
            return
        if ctx.segment == 'view':
            self.p.add('lists', seq, 'a shadow draw with no stencil clear for its light')
        elif ctx.after_translucent or ctx.after_always:
            self.p.add('lists', seq, 'a shadow draw after %s, with no stencil clear between'
                       % ('a translucent list' if ctx.after_translucent
                          else 'a list under stencil ALWAYS'))
        elif ctx.sten_lists >= 2:
            self.p.add('lists', seq, 'a shadow draw after the light\'s global list')

    # -- records --
    def on_X(self, seq, body):
        t = body.split(' ')
        if body.startswith('install context ') and len(t) == 5 and t[3] == 'advertised':
            c = int(t[2])
            if c in self.ctxs:
                self.finish_ctx(self.ctxs[c], seq, 'reinstalled')
            self.ctxs[c] = Ctx(c)
            self.cur = self.ctxs[c]
        elif body.startswith('context ') and len(t) == 2:
            c = int(t[1])
            if c not in self.ctxs:
                self.ctxs[c] = Ctx(c)
            self.cur = self.ctxs[c]
            self.cur.S = None
            self.cur.Sraw = None
            self.cur.N = None
        elif body.startswith('destroy context ') and len(t) == 3:
            c = int(t[2])
            if c in self.ctxs:
                self.finish_ctx(self.ctxs.pop(c), seq, 'destroyed')
            if self.cur is not None and self.cur.num == c:
                self.cur = None
        else:
            raise ValueError('X record %r' % body[:60])

    def finish_ctx(self, ctx, seq, why):
        self.settle(ctx, seq, drawn=False)
        if ctx.inside:
            self.p.add('lists', seq, 'combiners still enabled when the context was %s' % why)

    def ctx(self, seq):
        if self.cur is None:
            raise ValueError('a record with no context in force')
        return self.cur

    def on_C(self, seq, body):
        hit = self.call_cache.get(body)
        if hit is None:
            hit = parse_call(body)
            if hit[2] is None and len(self.call_cache) < 100000:
                self.call_cache[body] = hit
        fn, call, values, err, chg, eff = hit
        self.calls[fn] += 1
        if values == '-' and not self.reduced:
            raise ValueError('a scrubbed %s value outside a reduced fixture' % call[1])
        if err == '?':
            self.pending_errors += 1
            if self.first_pending_error is None:
                self.first_pending_error = seq
        elif err != 'GL_NO_ERROR':
            self.p.add('errors', seq, '%s left %s' % (' '.join(call), err))
        ctx = self.ctx(seq)
        self.replay_call(ctx, seq, call, err, chg, eff)
        if fn in ('Enable', 'Disable'):
            if call[1:] != ('GL_REGISTER_COMBINERS_NV',):
                raise ValueError('C %s %r' % (fn, call[1:]))
            if fn == 'Enable':
                self.settle(ctx, seq, drawn=False)
                if ctx.inside:
                    self.p.add('lists', seq, 'Enable inside a list')
                ctx.inside = True
                ctx.bracket = {'seq': seq, 'kind': None, 'stencil': None}
            else:
                self.settle(ctx, seq, drawn=False)
                if not ctx.inside:
                    self.p.add('lists', seq, 'Disable outside a list')
                self.close_bracket(ctx, seq)
        elif fn in PROGRAM_CALLS:
            ctx.pending.append((seq, call, values))
        elif fn == 'PopAttrib':
            self.p.add('programs', seq, 'PopAttrib changed the combiner state (no fixture call)')
        # IsEnabled and the getters change nothing: counted only

    def on_K(self, seq, body):
        t = body.split(' ')
        if len(t) != 2 or t[0] != 'Clear' or not t[1].startswith('0x'):
            raise ValueError('K record %r' % body[:40])
        mask = int(t[1], 16)
        ctx = self.ctx(seq)
        if mask & 0x100:
            self.views += 1
            ctx.segment = 'view'
            ctx.reset_segment()
        elif mask & 0x400:
            self.stencil_clears += 1
            if ctx.segment != 'unknown':
                self.segments_checked += 1
            ctx.segment = 'light'
            ctx.reset_segment()
        if ctx.inside and mask & 0x500:
            self.p.add('lists', seq, 'a depth or stencil clear inside a list')

    def on_S(self, seq, body):
        ctx = self.ctx(seq)
        ctx.S = parse_state(body)
        ctx.Sraw = body
        if not self.reduced:
            for k in ('u0.mat', 'u1.mat', 'cur.col', 'cur.tc0', 'cur.tc1'):
                if ctx.S.get(k) == '-':
                    raise ValueError('a scrubbed %s outside a reduced fixture' % k)

    def on_N(self, seq, body):
        ctx = self.ctx(seq)
        ctx.N = body
        toks = body.split(' ')
        if len(toks) != len(NTOK):
            raise ValueError('N record with %d fields' % len(toks))
        prev = ctx.rc_ntoks
        look = set(ntok_index(k) for k in ctx.rc_touched)
        self.replay['n_lines'] += 1
        for i, tok in enumerate(toks):
            if prev is not None and prev[i] == tok and i not in look:
                continue
            for k, v in self.ntok(i, tok).items():
                if v is None:
                    continue
                old = ctx.rc.get(k, MISSING)
                if old is MISSING:
                    ctx.rc[k] = v
                    self.replay['seeded'] += 1
                else:
                    self.replay['compared'] += 1
                    if old != v:
                        self.p.add('replay', seq, 'N says %s=%s, the traced calls set %s'
                                   % (key_name(k), show(v), show(old)))
                        ctx.rc[k] = v
        ctx.rc_ntoks = toks
        ctx.rc_touched = set()

    def ntok(self, i, tok):
        f = self.ntok_cache.get(tok)
        if f is None:
            f = parse_ntok(i, tok)
            if len(self.ntok_cache) > 200000:
                self.ntok_cache.clear()
            self.ntok_cache[tok] = f
        return f

    def replay_call(self, ctx, seq, call, err, chg, eff):
        """apply one traced call to the model; judge its chg flag where the model knows the
        state it touched"""
        if eff == RESET:
            ctx.rc = {}
            ctx.rc_ntoks = None
            self.replay['resets'] += 1
            return
        known, changed = True, False
        for k, v in eff.items():
            old = ctx.rc.get(k, MISSING)
            if v is None or old is MISSING:
                known = False
            elif old != v:
                changed = True
        if err not in ('GL_NO_ERROR', '?'):
            changed = False             # a call that leaves an error changes nothing
            known = True
        else:
            for k, v in eff.items():
                if v is None:
                    ctx.rc.pop(k, None)
                else:
                    ctx.rc[k] = v
                if k != 'enabled':
                    ctx.rc_touched.add(k)
        if changed or known:
            self.replay['chg_judged'] += 1
            if chg != changed:
                self.p.add('replay', seq, '%s: chg=%d, but the call %s the state the model knew'
                           % (' '.join(call[:3]), chg, 'changed' if changed else 'left'))
        else:
            self.replay['chg_unjudged'] += 1

    def replay_draw(self, ctx, seq):
        """the N line in force must hold what the calls set: a state that moved since it and
        no new N before the draw is an N the trace left out"""
        if not ctx.rc_touched or ctx.rc_ntoks is None:
            return
        for k in ctx.rc_touched:
            i = ntok_index(k)
            nv = self.ntok(i, ctx.rc_ntoks[i]).get(k)
            mv = ctx.rc.get(k, MISSING)
            if nv is None or mv is MISSING:
                continue
            self.replay['draw_compared'] += 1
            if nv != mv:
                self.p.add('replay', seq, 'a draw under combiners after %s changed to %s, with no '
                           'N line since the one saying %s' % (key_name(k), show(mv), show(nv)))
        ctx.rc_touched = set()

    def on_D(self, seq, body):
        ctx = self.ctx(seq)
        d = parse_draw(body)
        s = ctx.S
        if s is None:
            raise ValueError('a draw with no S record in force')
        nv = d['nv'] == '1'
        if nv:
            self.draw_nv1(ctx, seq, d, s)
        else:
            self.draw_nv0(ctx, seq, d, s)

    def draw_nv1(self, ctx, seq, d, s):
        self.nv1 += 1
        if ctx.N is None:
            raise ValueError('a draw under combiners with no N record in force')
        self.settle(ctx, seq, drawn=True)
        self.replay_draw(ctx, seq)
        kind, var, why, act = d['kind'], d['var'], d['why'], d['act']
        self.kinds[kind] += 1
        if kind == 'color':
            self.vars[var] += 1
        self.whys[why] += 1
        self.acts[act] += 1
        if d['soft'] == '1':
            self.soft += 1
            self.p.add('kinds', seq, 'soft=1 (a software-fallback bit under combiners)')
        if kind == '-':
            self.unclassified += 1
            self.p.add('kinds', seq, 'unclassified (no matcher memory)')
        elif kind == 'unknown':
            self.unknown_keys[d['key']] += 1
            self.p.add('kinds', seq, 'kind unknown, key %s why %s' % (d['key'], why))
        if why != 's2' and kind != '-':
            self.p.add('kinds', seq, 'why=%s, not s2 (kind %s)' % (why, kind))
        self.act_kind[(kind, act)] += 1
        if act in PROGRAM_ACTS:
            # S3: a program is drawn for the kind S2 named, never for another
            if PROGRAM_ACTS[act] != kind:
                self.p.add('kinds', seq, 'act=%s (the %s program) for kind %s'
                           % (act, PROGRAM_ACTS[act], kind))
        elif act not in S1_ACTS:
            self.p.add('kinds', seq, 'act=%s under combiners' % act)
        if act in D3_OF_ACT and d['d3'] != str(D3_OF_ACT[act]):
            self.p.add('kinds', seq, 'act=%s with d3=%s, not %d'
                       % (act, d['d3'], D3_OF_ACT[act]))
        # S4: P4 with its lobe in the flat mode only; a spec draw the lobe would take (why s2,
        # alpha only) drawn by S1's rule is judged against the totals line's stage and mode
        mode = self.header['mode'] if self.header else None
        if act == 'p4' and mode != P4_MODE:
            self.p.add('kinds', seq, 'act=p4 in the %s mode: S4 draws P4 with its lobe in the '
                       '%s mode only' % (mode, P4_MODE))
        if kind == 'spec' and act in ('zero', 'drop') and why == 's2' and d['mask'] == '---a':
            self.spec_by_s1.append(seq)
        # the program in force
        prog = ctx.active
        want_kind = want_var = None
        if prog is None:
            self.p.add('programs', seq, 'a draw under combiners with no fixture program in force')
        else:
            p, alt = prog
            want_kind, want_var = p.kind, p.variant(alt)
            self.prog_drawn[(p.label, want_var)] += 1
            if kind != want_kind or (want_kind == 'color' and var != want_var):
                self.p.add('kinds', seq, 'S2 says %s%s, the calls set %s (%s%s), key %s'
                           % (kind, '/' + var if var != '-' else '', p.label, want_kind,
                              '/' + want_var if want_var != '-' else '', d['key']))
        # the state: by the program the game set; by S2's kind when no program is known
        skind = want_kind or (kind if kind in SIG_KEYS else None)
        svar = want_var if want_kind else var
        if skind is not None:
            sig = state_signature(skind, svar, s)
            pr = self.sig_cache.get(sig)
            if pr is None:
                pr = check_interaction_state(skind, svar, s)
                self.sig_cache[sig] = pr
            self.state_checked[skind] += 1
            for t in pr:
                self.p.add('state', seq, t)
            for arr in ('tc0', 'tc1'):
                a = array(s[arr])
                if a is not None:
                    self.tc_strides[(skind, arr, a[2], a[3])] += 1
            if skind == 'bump_l':
                self.p2colour[s['cur.col']] += 1
                if s['cur.col'] != '0,0,0,1':
                    self.p.add('p2colour', seq, 'primary colour %s at P2, not the depth '
                               'fill\'s black 0,0,0,1' % s['cur.col'])
        # the list
        if not ctx.inside:
            self.p.add('lists', seq, 'a draw under combiners outside Enable/Disable')
        else:
            b = ctx.bracket
            lk = list_kind(s)
            sten = s['stencil'].split(',')[1]
            if b['kind'] is None:
                b['kind'], b['stencil'] = lk, sten
            elif b['kind'] != lk or b['stencil'] != sten:
                self.p.add('lists', seq, 'one list with two depth or stencil functions: %s/%s '
                           'then %s/%s' % (b['kind'], b['stencil'], lk, sten))
            self.list_draws[lk] += 1
        if self.per_draw is not None:
            self.per_draw.write('%s\t%s\t1\t%s\t%s\t%s\t%s\t%s\t%s\n' % (
                seq, d['n'], prog[0].label if prog else '-', kind, var, why, act,
                list_kind(s) or '-'))

    def draw_nv0(self, ctx, seq, d, s):
        self.nv0 += 1
        self.settle(ctx, seq, drawn=False)
        if ctx.inside:
            self.p.add('lists', seq, 'a draw with combiners off inside Enable/Disable')
        what = classify_nv0(s)
        if what is not None:
            self.nv0_kinds[what] += 1
        if what == 'shadow':
            self.shadow(ctx, seq)
        elif what == 'light_candidate':
            self.p.add('lightlike', seq, 'combiners off, colour mask %s, unit 0 %s texgen %s, '
                       'unit 1 %s texgen %s, blend %s, depth %s: linear texgen like a light\'s, '
                       'but neither a blend light nor a fog light (a light that lost part of its '
                       'state, or a pass design 2.8 does not name)'
                       % (s['mask'], s['u0'].split(',')[0], _gen_text(texgen(s, 'u0')),
                          s['u1'].split(',')[0], _gen_text(texgen(s, 'u1')),
                          ','.join(s['blend'].split(',')[:3]), s['depth']))
        elif what is not None:
            for t in check_nv0_state(what, s):
                self.p.add('blendlight' if what == 'blend_light' else 'foglight', seq, t)
            if what == 'blend_light':
                self.blend_t[s['cur.tc1']] += 1
            else:
                self.fog_depth[s['depth'].split(',')[1]] += 1
        g0, g1 = texgen(s, 'u0'), texgen(s, 'u1')
        if g0 or g1:
            self.nv0_texgen[(what or '-', s['u0'].split(',')[0],
                             ''.join('%s:%s ' % kv for kv in sorted(g0.items())).strip(),
                             s['u1'].split(',')[0],
                             ''.join('%s:%s ' % kv for kv in sorted(g1.items())).strip(),
                             ','.join(s['blend'].split(',')[:3]), s['depth'])] += 1
        if self.per_draw is not None:
            self.per_draw.write('%s\t%s\t0\t-\t-\t-\t-\t%s\t%s\n' % (seq, d['n'], d['act'],
                                                                     what or '-'))

    # -- the file --
    def run(self, path):
        with open(path, 'rb') as f:
            first = f.readline()
            if not first:
                raise TraceUnusable('empty file')
            h = HEADER.match(first.decode('latin-1').rstrip('\r\n'))
            if h is None:
                raise TraceUnusable('no format v1 header: %r' % first[:100])
            self.header = {'exe': h.group(1), 'mode': h.group(2), 'cap_mb': int(h.group(3))}
            last_kind = None
            last_body = ''
            for raw in f:
                if not raw.endswith(b'\n'):
                    self.tail_note = 'the last line has no line end (%d bytes, not judged)' % len(raw)
                    break
                line = raw.decode('latin-1').rstrip('\r\n')
                if line.startswith('#'):
                    if line.startswith('# reduced:'):
                        self.reduced = True
                    elif line.startswith('# window') and self.reduced:
                        self.windows += 1
                        for c in self.ctxs.values():
                            c.window()
                    continue
                tag, sp, rest = line.partition(' ')
                seq_s, sp2, body = rest.partition(' ')
                try:
                    seq = int(seq_s)
                except ValueError:
                    raise TraceUnusable('a record without a sequence number: %r' % line[:80])
                if self.last_seq is not None:
                    if self.reduced:
                        if seq <= self.last_seq:
                            self.p.add('format', seq, 'sequence number after %d' % self.last_seq)
                    elif seq != self.last_seq + 1:
                        self.p.add('format', seq, 'sequence number after %d' % self.last_seq)
                self.last_seq = seq
                if last_kind == 'T':
                    self.p.add('format', seq, 'a record after the T line')
                self.records[tag] += 1
                last_kind = tag
                try:
                    if tag == 'C':
                        self.on_C(seq, body)
                    elif tag == 'D':
                        self.on_D(seq, body)
                    elif tag == 'S':
                        self.on_S(seq, body)
                    elif tag == 'N':
                        self.on_N(seq, body)
                    elif tag == 'K':
                        self.on_K(seq, body)
                    elif tag == 'X':
                        self.on_X(seq, body)
                    elif tag == 'T':
                        if not body.startswith('truncated: RETROGL_NV10_TRACE_MB='):
                            raise ValueError('T record %r' % body[:60])
                    else:
                        raise ValueError('record type %r' % tag)
                except ValueError as e:
                    self.p.add('format', seq, str(e))
                last_body = body
        if last_kind == 'T':
            self.tail = 'capped'
        elif last_kind == 'X' and last_body.startswith('destroy context'):
            self.tail = 'complete'
        else:
            self.tail = 'cut'
        if self.tail == 'complete':
            for c in list(self.ctxs.values()):
                self.finish_ctx(c, self.last_seq, 'left at the end')
        # a cut or capped tail: pending calls and an open list are not judged

    # -- the totals line --
    def read_totals(self, path):
        last, prog, p4 = last_lines(path)
        if last is None:
            self.p.add('totals', '-', 'no "nv10 totals" line in %s' % path)
            return
        m = TOTALS.search(last)
        if m is None:
            self.p.add('totals', '-', 'the "nv10 totals" line does not parse: %r' % last[:120])
            return
        t = {k: (v if k in ('mode', 'unknown_programs') else int(v))
             for k, v in m.groupdict().items()}
        self.totals = t
        for k in ('unknown', 'act_sw', 'act_q', 'unclassified', 'soft', 'why_form',
                  'why_unit0', 'why_unit1', 'why_soft'):
            if t[k] != 0:
                self.p.add('totals', '-', 'totals: %s %d over the whole run, must be 0' % (k, t[k]))
        if t['unknown_programs'] != 'none':
            self.p.add('totals', '-', 'totals: unknown programs %s' % t['unknown_programs'])
        # the stage that wrote the line, and the acts it may record
        sm = STAGE.search(last)
        self.stage = sm.group(1) if sm else None
        if self.stage not in STAGE_ACTS:
            self.p.add('totals', '-', 'the totals line names stage %s: this checker knows the '
                       'acts of %s only' % (self.stage or 'none', ', '.join(sorted(STAGE_ACTS))))
        else:
            for act in sorted(self.acts):
                if act in PROGRAM_ACTS and act not in STAGE_ACTS[self.stage]:
                    self.p.add('totals', '-', 'act=%s in %d draw(s) of the trace, and the totals '
                               'line is %s\'s, which draws no program of that kind'
                               % (act, self.acts[act], self.stage))
        if self.stage in ('S3', 'S4'):
            if prog is None:
                self.p.add('totals', '-', 'an %s totals line with no "nv10 programs" line '
                           'after it' % self.stage)
            else:
                pm = PROGRAMS.search(prog)
                if pm is None:
                    self.p.add('totals', '-', 'the "nv10 programs" line does not parse: %r'
                               % prog[:120])
                else:
                    self.programs = {k: int(v) for k, v in pm.groupdict().items()}
        elif self.stage == 'S2' and prog is not None:
            self.p.add('totals', '-', 'an "nv10 programs" line after an S2 totals line')
        if self.stage == 'S4':
            if p4 is None:
                self.p.add('totals', '-', 'an S4 totals line with no "nv10 p4" line after it')
            else:
                pm = P4LINE.search(p4)
                if pm is None:
                    self.p.add('totals', '-', 'the "nv10 p4" line does not parse: %r' % p4[:120])
                else:
                    self.p4line = int(pm.group('p4'))
            # the flat mode draws every spec draw the lobe takes with it (fxnvspec.h
            # fxnvs_state: the kind spec, why s2, alpha only, the combine extension - which
            # the extension is advertised on alone)
            if t['mode'] == P4_MODE:
                for seq in self.spec_by_s1:
                    self.p.add('kinds', seq, 'a spec draw (why s2, alpha only) drawn by S1\'s '
                               'rule under an S4 totals line in the flat mode: S4 draws it with '
                               'the lobe (p4)')
        elif self.stage in ('S2', 'S3') and p4 is not None:
            self.p.add('totals', '-', 'an "nv10 p4" line after an %s totals line' % self.stage)
        # the line adds up (fxnvdraw.c nvd_count: one kind, one reason and one act per draw
        # the matcher saw; unclassified is a draw it did not)
        nkinds = sum(t[k] for k in ('falloff', 'bump_l', 'spec', 'amb', 'color', 'unknown'))
        if nkinds + t['unclassified'] != t['draws']:
            self.p.add('totals', '-', 'the totals line: kinds %d + unclassified %d, not its %d '
                       'draws' % (nkinds, t['unclassified'], t['draws']))
        nvars = t['modulate'] + t['inverse'] + t['ignore']
        if nvars != t['color']:
            self.p.add('totals', '-', 'the totals line: variants %d, not its color %d'
                       % (nvars, t['color']))
        nwhy = sum(t[k] for k in ('why_s2', 'why_form', 'why_unit0', 'why_unit1', 'why_soft'))
        if nwhy + t['unclassified'] != t['draws']:
            self.p.add('totals', '-', 'the totals line: reasons %d + unclassified %d, not its %d '
                       'draws' % (nwhy, t['unclassified'], t['draws']))
        nact = sum(t[k] for k in ('act_zero', 'act_drop', 'act_rm', 'act_sw', 'act_q'))
        nprog = (sum(self.programs.values()) if self.programs else 0) + (self.p4line or 0)
        if nact + t['unclassified'] + nprog != t['draws']:
            self.p.add('totals', '-', 'the totals line: S1\'s acts %d + unclassified %d + '
                       'programs %d, not its %d draws'
                       % (nact, t['unclassified'], nprog, t['draws']))
        mine = {'draws': self.nv1, 'falloff': self.kinds['falloff'],
                'bump_l': self.kinds['bump_l'], 'spec': self.kinds['spec'],
                'amb': self.kinds['amb'], 'color': self.kinds['color'],
                'modulate': self.vars['modulate'], 'inverse': self.vars['inverse'],
                'ignore': self.vars['ignore'], 'unknown': self.kinds['unknown'],
                'why_s2': self.whys['s2'], 'why_form': self.whys['form'],
                'why_unit0': self.whys['unit0'], 'why_unit1': self.whys['unit1'],
                'why_soft': self.whys['soft'], 'act_zero': self.acts['zero'],
                'act_drop': self.acts['drop'], 'act_rm': self.acts['rm'],
                'act_sw': self.acts['sw'], 'act_q': self.acts['?'],
                'unclassified': self.unclassified, 'soft': self.soft}
        self.totals_trace = mine
        pairs = [(k, v, t[k], 'the totals line') for k, v in mine.items()]
        if self.programs is not None:
            pairs += [('drawn %s' % k, self.acts[k], self.programs[k], 'the programs line')
                      for k in PROGRAM_NAMES]
        if self.p4line is not None:
            pairs.append(('drawn p4', self.acts['p4'], self.p4line, 'the p4 line'))
        if self.reduced:
            self.totals_note = 'a reduced fixture: '
        if self.tail == 'complete':
            self.totals_note += 'complete trace: every count equals the totals line'
            for k, v, w, line in pairs:
                if v != w:
                    self.p.add('totals', '-', '%s: the trace %d, %s %d' % (k, v, line, w))
        else:
            self.totals_note += ('%s trace: each count may only be below the totals line (the '
                                 'rest was not recorded)' % self.tail)
            for k, v, w, line in pairs:
                if v > w:
                    self.p.add('totals', '-', '%s: the trace %d, above %s %d' % (k, v, line, w))

    # -- the report --
    def result(self):
        failed = [c for c in CHECKS if self.p.count[c]]
        return {
            'pass': not failed,
            'failed': failed,
            'header': self.header,
            'reduced': self.reduced,
            'windows': self.windows,
            'replay': dict(self.replay),
            'tail': self.tail,
            'tail_note': self.tail_note,
            'records': dict(self.records),
            'views': self.views,
            'stencil_clears': self.stencil_clears,
            'calls': dict(self.calls),
            'pending_error_calls': self.pending_errors,
            'first_pending_error_seq': self.first_pending_error,
            'programs_drawn': {'%s %s' % k: v for k, v in sorted(self.prog_drawn.items())},
            'programs_set': {'%s %s' % k: v for k, v in sorted(self.prog_set.items())},
            'programs_set_without_draw': {'%s %s' % k: v
                                          for k, v in sorted(self.prog_undrawn.items())},
            'loop_calls': self.loop_calls,
            'never_seen': self.never_seen(),
            'draws_nv1': self.nv1,
            'draws_nv0': self.nv0,
            'kinds': dict(self.kinds),
            'color_variants': dict(self.vars),
            'why': dict(self.whys),
            'act': dict(self.acts),
            'act_by_kind': {'%s %s' % k: v for k, v in sorted(self.act_kind.items())},
            'soft': self.soft,
            'unclassified': self.unclassified,
            'unknown_keys': dict(self.unknown_keys),
            'state_checked': dict(self.state_checked),
            'lists': {'%s %s' % k: v for k, v in sorted(self.lists.items())},
            'list_draws': {str(k): v for k, v in self.list_draws.items()},
            'light_segments_checked': self.segments_checked,
            'p2_primary_colour': dict(self.p2colour),
            'nv0_kinds': dict(self.nv0_kinds),
            'blend_light_unit1_t': dict(self.blend_t),
            'fog_light_depth': dict(self.fog_depth),
            'nv0_texgen': {' | '.join(k): v for k, v in self.nv0_texgen.most_common()},
            'array_strides': {'%s %s stride %d bytes %d' % k: v
                              for k, v in sorted(self.tc_strides.items())},
            'totals': self.totals,
            'totals_note': self.totals_note,
            'stage': self.stage,
            'programs_line': self.programs,
            'p4_line': self.p4line,
            'checks': {c: {'failures': self.p.count[c], 'examples': self.p.examples[c]}
                       for c in CHECKS},
        }

    def never_seen(self):
        out = []
        for p in self.passes:
            alts = [s for s in p.steps if len(s) > 1]
            variants = [p.variant(a) for a in alts[0]] if alts else ['-']
            for v in variants:
                if self.prog_drawn[(p.label, v)] == 0:
                    out.append('%s %s' % (p.label, v) if v != '-' else p.label)
        return out


def report(r, out):
    w = out.write
    h = r['header']
    w('nv10_trace_check (S0e): exe %s, RETROGL_NV10=%s, cap %d MB%s\n'
      % (h['exe'], h['mode'], h['cap_mb'], ', a REDUCED fixture' if r['reduced'] else ''))
    w('tail: %s%s%s\n' % (r['tail'], ('; ' + r['tail_note']) if r['tail_note'] else '',
                          ('; %d window(s)' % r['windows']) if r['reduced'] else ''))
    w('records: %s\n' % ', '.join('%s %d' % kv for kv in sorted(r['records'].items())))
    w('views (clears with the depth bit) %d, stencil-only clears (shadowed lights) %d, light '
      'segments checked %d\n' % (r['views'], r['stencil_clears'], r['light_segments_checked']))
    w('combiner calls: %s; with an earlier error pending (err=?): %d%s\n'
      % (', '.join('%s %d' % kv for kv in sorted(r['calls'].items())),
         r['pending_error_calls'], (', first at seq %d' % r['first_pending_error_seq'])
         if r['first_pending_error_seq'] is not None else ''))
    rp = r['replay']
    w('replay: %d N line(s), %d field(s) compared and %d seeded from them; chg judged on %d '
      'call(s), %d not judgeable (the state was unknown); %d model reset(s); %d field(s) '
      'compared at draws\n' % (rp.get('n_lines', 0), rp.get('compared', 0), rp.get('seeded', 0),
                               rp.get('chg_judged', 0), rp.get('chg_unjudged', 0),
                               rp.get('resets', 0), rp.get('draw_compared', 0)))
    w('programs drawn (fixture pass, P3/P5 variant): %s\n'
      % (', '.join('%s x%d' % kv for kv in r['programs_drawn'].items()) or 'none'))
    w('programs set: %s; set without a draw: %s; loop calls %d\n'
      % (', '.join('%s x%d' % kv for kv in r['programs_set'].items()) or 'none',
         ', '.join('%s x%d' % kv for kv in r['programs_set_without_draw'].items()) or 'none',
         r['loop_calls']))
    w('fixture programs never drawn: %s\n' % (', '.join(r['never_seen']) or 'none'))
    w('draws under combiners %d (combiners off %d): kinds %s; color %s; why %s; act %s; soft %d; '
      'unclassified %d\n' % (r['draws_nv1'], r['draws_nv0'],
                             ', '.join('%s %d' % kv for kv in sorted(r['kinds'].items())),
                             ', '.join('%s %d' % kv for kv in sorted(r['color_variants'].items())),
                             ', '.join('%s %d' % kv for kv in sorted(r['why'].items())),
                             ', '.join('%s %d' % kv for kv in sorted(r['act'].items())),
                             r['soft'], r['unclassified']))
    w('acts by kind: %s\n' % (', '.join('%s x%d' % kv for kv in r['act_by_kind'].items())
                              or 'no draw under combiners'))
    w('state checked (design section 2): %s\n'
      % ', '.join('%s %d' % kv for kv in sorted(r['state_checked'].items())))
    w('lists (Enable..Disable, by depth kind and stencil function): %s; draws %s\n'
      % (', '.join('%s x%d' % kv for kv in r['lists'].items()),
         ', '.join('%s %d' % kv for kv in sorted(r['list_draws'].items()))))
    w('P2 primary colour: %s\n' % (', '.join('%s x%d' % kv
                                             for kv in r['p2_primary_colour'].items()) or 'no P2'))
    w('combiners off: %s; blend lights, unit-1 current: %s; fog lights, depth: %s\n'
      % (', '.join('%s %d' % kv for kv in sorted(r['nv0_kinds'].items())) or 'nothing named',
         ', '.join('%s x%d' % kv for kv in r['blend_light_unit1_t'].items()) or 'none',
         ', '.join('%s x%d' % kv for kv in r['fog_light_depth'].items()) or 'none'))
    w('combiners off with texgen (named | u0 | texgen | u1 | texgen | blend | depth):\n')
    for k, v in r['nv0_texgen'].items():
        w('  %8d  %s\n' % (v, k))
    w('array strides (pass, array, GL stride, byte stride):\n')
    for k, v in r['array_strides'].items():
        w('  %8d  %s\n' % (v, k))
    if r['totals'] is not None:
        t = r['totals']
        w('totals line (whole run): draws %d: falloff %d, bump_l %d, spec %d, amb %d, color %d '
          '(modulate %d, inverse %d, ignore %d), unknown %d; soft %d, to software %d, other %d, '
          'unclassified %d, unknown programs %s - %s\n'
          % (t['draws'], t['falloff'], t['bump_l'], t['spec'], t['amb'], t['color'],
             t['modulate'], t['inverse'], t['ignore'], t['unknown'], t['soft'], t['act_sw'],
             t['act_q'], t['unclassified'], t['unknown_programs'], r['totals_note']))
        pl = r['programs_line']
        w('totals line stage: %s%s%s\n'
          % (r['stage'] or 'none named', '' if pl is None else '; programs line: drawn '
             + ', '.join('%s %d' % (k, pl[k]) for k in PROGRAM_NAMES),
             '' if r['p4_line'] is None else '; p4 line: drawn %d' % r['p4_line']))
    w('CHECKS:\n')
    for c in CHECKS:
        ck = r['checks'][c]
        if c == 'totals' and r['totals'] is None and not ck['failures']:
            w('  %-11s not run (no --totals)\n' % c)
            continue
        w('  %-11s %s%s\n' % (c, 'FAIL x%d' % ck['failures'] if ck['failures'] else 'pass',
                              ''.join('\n      ' + e for e in ck['examples'])))
    w('RESULT: %s\n' % ('PASS' if r['pass'] else 'FAIL (%s)' % ', '.join(r['failed'])))


def check(path, totals=None, fixture=FIXTURE, per_draw=None):
    c = Checker(load_fixture(fixture))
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
    ap.add_argument('--fixture', default=FIXTURE)
    ap.add_argument('--json', help='write the result as JSON here')
    ap.add_argument('--per-draw', help='write one TSV line per draw here')
    a = ap.parse_args(argv)
    try:
        r = check(a.trace, a.totals, a.fixture, a.per_draw)
    except TraceUnusable as e:
        sys.stderr.write('nv10_trace_check: not a usable trace: %s\n' % e)
        return 2
    report(r, sys.stdout)
    if a.json:
        with open(a.json, 'w') as f:
            json.dump(r, f, indent=1, sort_keys=True)
    return 0 if r['pass'] else 1


if __name__ == '__main__':
    sys.exit(main())
