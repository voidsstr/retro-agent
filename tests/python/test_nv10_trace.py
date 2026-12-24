"""DOOM 3 NV10 design, step S0e (clean-room lane, 2026-12-23): the live fixture.

DOOM 3 1.3 ran demo1 under Wine (retro-wine-gl:bookworm, no network) on our ICD
0.1.107-nv10 (S2's DLL, md5 16d935a0...) over the recording fake glide3x, with
RETROGL_NV10=flat, RETROGL_NV10_TRACE, r_renderer nv10 and
image_useNormalCompression 1. Its trace (4,211,136,771 bytes, capped at 4000 MB:
681 of demo1's 2148 frames) passed voodoo-cleanroom/tools/nv10_trace_check.py,
every check, against the run's totals line (4,332,147 draws under combiners,
unknown 0, soft 0). voodoo-cleanroom/tools/nv10_trace_reduce.py cut
voodoo-cleanroom/tools/fixtures/nv10_live_demo1.trace out of it: 7 windows,
297,481 bytes, game data scrubbed. Design:
voodoo-cleanroom/docs/research/doom3-v5/impl-nv10-design.md, section 2 (the
programs as GL state) and section 7 (S0e). Evidence and logs:
voodoo-cleanroom/vcr-kmd/evidence/perf_1222/icdnv10s2/logs/s0e/.

What is pinned:
  * the fixture passes every check, with the counts the live run gave: the
    programs equal S0a's fixture passes, S2's kind for every draw (unknown 0,
    soft 0), design section 2's state, the primary colour at every P2 the depth
    fill's black, and the passes the run never drew (A, P3/P5 modulate and
    inverse) named;
  * the fixture holds no game data (planes, matrices, constants and current
    values scrubbed, no key), and the reducer covered every feature it chose by;
  * every check fails on a perturbed copy: a call, a kind, the translucent
    list's stencil and depth function, P1's T, P2's colour, P3/P5's texgen, P4's
    array, a list mixing functions or holding a draw with combiners off, a
    shadow after a translucent or global list or before its light's clear, a
    sequence gap in a full trace, a GL error, a missing or wrong N line, a
    wrong chg flag, the totals (capped, complete and must-be-zero), a blend
    light's T and a fog light's depth (synthetic: the run drew neither);
  * design section 2 one rule at a time (S0e review F1): every state rule fails,
    with its own message and nothing else in the state check, when one field of
    one S record changes - on the fixture for P1, P2, P3/P5 ignore and P4, and on
    a synthetic window for A and P3/P5 modulate and inverse (the run drew none of
    them); A's CONSTANT_COLOR0; a one-sided shadow; a draw outside Enable/Disable;
    P2's black with a zero red; the blend and fog lights' unit-0 texgen;
  * what the checker names by the state it judges (review F2, F3): a draw with
    combiners off and a light's texgen that is neither light fails lightlike; a
    translucent list drawn with EQUAL reads as a light's list (the limit the
    evidence README states); cull and a list's stencil reference, masks and
    operations are not judged;
  * the harness runs only on a tree its own copy step made for that workdir
    (review F5); the S0e tools say they are our own MIT code (F6); the evidence
    README says what is judged and where the scratch lived (F3, F4), and the
    evidence folder holds what its MD5SUMS say.

Stage-2 integration (2026-12-23): S3's DLL (md5 65630394..., fork 7e8a6e2) draws
P1, P2, A and P3/P5 with programs of their own, so its trace records the acts
p1, p2 or p2v, a or av, p35 - which S0e's checker failed ('act=p1 under
combiners', x257665 on the final DLL's live run). What is pinned now:
  * a program act passes only on its own kind, in its own d3 state (fxdrv.h),
    rm in any state; S1's zero and drop keep their states (5, 2);
  * the totals line names its stage: S2's with a program act in the trace
    fails; S3's needs the "nv10 programs" line after it, compared with the
    trace like the totals (equal when complete, at most when capped); any
    other stage fails; the line adds up (kinds, variants, reasons, acts plus
    programs);
  * the final DLL's live run, cut to tools/fixtures/nv10_live_demo1_s3.trace
    (6 windows; its 1000 MB trace ends before the shadow_between and split
    features, which it names), passes every check: falloff p1, bump_l p2 and
    p2v, color p35, spec zero;
  * the reducer keeps S3's programs line, and refuses an unknown feature name.
Each test asserts the right value and the old (buggy, or design-literal) one.

Stage 4 (2026-12-23): S4's DLL (md5 2f1a1a9c..., fork 97ad2f9) draws P4 in the flat mode
with the true lobe (fxnvspec.h): its trace records act p4 in d3 state 10 for spec draws, and
its totals line names stage S4, followed by the programs line and an "nv10 p4" line. What is
pinned (the S2 fixture given S4's acts, _s4):
  * p4 passes only on kind spec, in state 10, and only in the flat mode (the header's); in an
    S4 run in the flat mode a spec draw the lobe takes (why s2, alpha only) drawn by S1's rule
    fails, while S3, and S4's other modes, still draw it that way;
  * the S4 totals line needs both lines after it, the p4 line counts P4's draws like the
    programs line counts the others' (equal when complete, at most when capped), and adds up
    with them; p4 under an S3 line, or a p4 line after an S3 line, fails; S5 is unknown;
  * last_lines finds the p4 line, last_totals is unchanged, and the reducer keeps the p4 line;
  * S4's DLL's live run (DOOM 3 demo1 under Wine, logs/d3/ of perf_1223/icdnv10s4), cut to
    tools/fixtures/nv10_live_demo1_s4.trace: every spec draw p4, every check passes, and the
    whole run's lines add up (nothing drawn with source alpha 0, the p4 line = spec).

DOOM 3 1.3.1 (2026-12-23): the library's DOOM3.exe moved from 1.3 to 1.3.1 (a748a8b3) and no
copy of 1.3 is left. What is pinned:
  * the harness takes either build, by md5, and names the version in tree_md5.txt, in its
    copy and check output and in run.txt; it refuses any other exe before it writes anything,
    and refuses a copy whose exe changed while it was copied; the two builds are the two in
    tools/nvxref.py KNOWN_EXES;
  * 1.3 still works with no 1.3 exe on the host: a harness whose 1.3 row names a stand-in's
    md5 copies and checks that stand-in as DOOM 3 1.3 (and the same for 1.3.1's row);
  * the live proof (perf_1223/icdnv10d3131): its folder holds what its MD5SUMS say and no game
    file, DLL or trace; its tree, its two runs of S4's reviewed DLL (26623b36) and its nvxref
    check name 1.3.1, and both runs pass the checker.
"""

import csv
import hashlib
import importlib.util
import json
import os
import re
import subprocess

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, '..', '..'))
TOOLS = os.path.join(REPO, 'voodoo-cleanroom', 'tools')
TRACE = os.path.join(TOOLS, 'fixtures', 'nv10_live_demo1.trace')
TRACE_S3 = os.path.join(TOOLS, 'fixtures', 'nv10_live_demo1_s3.trace')    # integration
TRACE_S4 = os.path.join(TOOLS, 'fixtures', 'nv10_live_demo1_s4.trace')    # S4 (2026-12-23)


def _load(name, fn):
    spec = importlib.util.spec_from_file_location(name, os.path.join(TOOLS, fn))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


C = _load('nv10_trace_check_under_test', 'nv10_trace_check.py')
R = _load('nv10_trace_reduce_under_test', 'nv10_trace_reduce.py')

SHADOW_S = ('blend=on,ONE,ZERO,ONE,ZERO,FUNC_ADD mask=---- depth=on,LEQUAL,0 '
            'stencil=on,ALWAYS,1,0xff,0xff,KEEP,INCR_WRAP,KEEP '
            'stencil.back=on,ALWAYS,0,0xff,0xff,KEEP,DECR_WRAP,KEEP twoside=1 '
            'alpha=off,GREATER,0.25 cull=off,FRONT u0=off,MODULATE u1=off,MODULATE tc0=off '
            'tc1=off col=off cur.col=0,0,0,1 cur.tc0=0,0.5,0,1 cur.tc1=0,0,0,1')
NV0_D = ('n=9999999 nv=0 kind=- var=- why=- act=hw key=- raw=- soft=- look=- miss=- fb=0x0 '
         'd3=0 mask=%s serial=9999999 prims=1 count=36 verts=8')
BLEND_LIGHT_S = ('blend=on,DST_COLOR,ZERO,DST_COLOR,ZERO,FUNC_ADD mask=rgba depth=on,EQUAL,0 '
                 'stencil=off,ALWAYS,128,0xff,0xff,KEEP,KEEP,KEEP twoside=0 '
                 'alpha=off,GREATER,0.25 cull=on,FRONT u0=2d,MODULATE u0.s=obj:- u0.t=obj:- '
                 'u0.q=obj:- u1=2d,MODULATE u1.s=obj:- tc0=off tc1=off col=off '
                 'cur.col=1,1,1,1 cur.tc0=0,0.5,0,1 cur.tc1=0,0,0,1')
FOG_LIGHT_S = ('blend=on,SRC_ALPHA,ONE_MINUS_SRC_ALPHA,SRC_ALPHA,ONE_MINUS_SRC_ALPHA,FUNC_ADD '
               'mask=rgba depth=on,EQUAL,0 stencil=off,ALWAYS,128,0xff,0xff,KEEP,KEEP,KEEP '
               'twoside=0 alpha=off,GREATER,0.25 cull=on,FRONT u0=2d,MODULATE u0.s=obj:- '
               'u0.t=obj:- u1=2d,MODULATE tc0=off tc1=off col=off cur.col=1,1,1,1 '
               'cur.tc0=0,0.5,0,1 cur.tc1=0,0,0,1')


# ---- helpers -------------------------------------------------------------------------------

def _lines(path=TRACE):
    with open(path, 'r', newline='') as f:
        text = f.read()
    assert text.endswith('\n') and '\r' not in text
    return text.split('\n')[:-1]


def _at(lines, seq):
    """the index of the record with this sequence number"""
    hits = [i for i, x in enumerate(lines)
            if not x.startswith('#') and x.split(' ', 2)[1] == str(seq)]
    assert len(hits) == 1, (seq, hits)
    return hits[0]


def _sub(lines, seq, old, new):
    i = _at(lines, seq)
    assert lines[i].count(old) == 1, (seq, old, lines[i][:120])
    out = list(lines)
    out[i] = lines[i].replace(old, new)
    return out


def _insert_after(lines, seq, recs):
    i = _at(lines, seq)
    return lines[:i + 1] + recs + lines[i + 1:]


def _check(tmp_path, lines, name='perturbed.trace', totals=True):
    p = tmp_path / name
    p.write_text('\n'.join(lines) + '\n')
    return C.check(str(p), totals=str(p) if totals else None)


def _fails(r, check, text):
    assert not r['pass']
    assert check in r['failed'], (check, r['failed'], r['checks'])
    ex = r['checks'][check]['examples']
    assert any(text in e for e in ex), (text, ex)


def _only(r, check, text, n=1):
    """the check failed n times, each time for this reason"""
    _fails(r, check, text)
    c = r['checks'][check]
    assert c['failures'] == n and all(text in e for e in c['examples']), (text, c)


def _retok(body, key, value):
    """an S record's body with one field set (value), added after its unit's fields (a
    texgen coordinate or a matrix), or removed (None); the other fields unchanged"""
    toks = body.split(' ')
    keys = [t.partition('=')[0] for t in toks]
    if value is None:
        assert key in keys, key
        toks = [t for t, k in zip(toks, keys) if k != key]
    elif key in keys:
        j = keys.index(key)
        assert toks[j] != key + '=' + value, (key, value)
        toks[j] = key + '=' + value
    else:
        unit = key.split('.')[0]
        j = max(n for n, k in enumerate(keys) if k.split('.')[0] == unit)
        toks.insert(j + 1, key + '=' + value)
    out = ' '.join(toks)
    C.parse_state(out)
    return out


def _tok(lines, seq, key, value):
    i = _at(lines, seq)
    tag, sq, body = lines[i].split(' ', 2)
    assert tag == 'S', lines[i][:40]
    out = list(lines)
    out[i] = ' '.join((tag, sq, _retok(body, key, value)))
    return out


@pytest.fixture(scope='module')
def base():
    return C.check(TRACE, totals=TRACE)


# ---- the fixture as it is ------------------------------------------------------------------

def test_fixture_passes_every_check(base):
    r = base
    assert r['pass'] and r['failed'] == []
    assert [c for c in C.CHECKS if r['checks'][c]['failures']] == []
    assert r['reduced'] and r['windows'] == 7 and r['tail'] == 'capped'
    assert r['header'] == {'exe': 'DOOM3.exe', 'mode': 'flat', 'cap_mb': 4000}
    assert r['records'] == {'X': 15, 'C': 792, 'S': 144, 'N': 84, 'K': 5, 'D': 198, 'T': 1}
    # the programs: S0a's passes, each with S2's kind
    assert r['programs_drawn'] == {'P1 -': 17, 'P2 -': 17, 'P3/P5 ignore': 31, 'P4 -': 17}
    assert r['programs_set_without_draw'] == {'P3/P5 ignore': 1}     # design 2.4: skipped
    assert r['kinds'] == {'falloff': 17, 'bump_l': 17, 'color': 31, 'spec': 17}
    assert r['color_variants'] == {'ignore': 31}
    assert r['why'] == {'s2': 82} and r['soft'] == 0 and r['unclassified'] == 0
    assert r['act'] == {'zero': 51, 'drop': 31}
    assert 'unknown' not in r['kinds'] and 'sw' not in r['act']
    # the passes the run never drew: the old expectation was that demo1 draws them all
    assert r['never_seen'] == ['A', 'P3/P5 modulate', 'P3/P5 inverse']
    assert r['never_seen'] != []
    # design 2.2-2.5 state, by kind; the depth fill's black at every P2
    assert r['state_checked'] == {'falloff': 17, 'bump_l': 17, 'color': 31, 'spec': 17}
    assert r['p2_primary_colour'] == {'0,0,0,1': 17}
    assert '1,1,1,1' not in r['p2_primary_colour']
    # the lists: the local and global lists, an unshadowed light's, the translucent list
    assert r['lists'] == {'list ALWAYS': 1, 'list GEQUAL': 4, 'translucent ALWAYS': 2}
    assert r['list_draws'] == {'list': 70, 'translucent': 12}
    assert r['nv0_kinds'] == {'shadow': 11}
    # an error raised by a call the trace does not record is counted, not judged
    assert r['pending_error_calls'] == 52 and r['first_pending_error_seq'] == 2740575
    assert r['checks']['errors']['failures'] == 0
    # the replay: N lines compared with the calls, chg judged
    assert r['replay']['n_lines'] == 84 and r['replay']['compared'] == 1241
    assert r['replay']['chg_judged'] == 758 and r['replay'].get('resets', 0) == 0
    # the whole run's totals line, from the fixture's comment
    assert r['totals']['draws'] == 4332147 and r['totals']['falloff'] == 912669
    assert r['totals']['amb'] == 0 and r['totals']['act_sw'] == 0
    assert r['totals']['unknown_programs'] == 'none'
    assert 'capped trace' in r['totals_note']


@pytest.mark.parametrize('path', [TRACE, TRACE_S3, TRACE_S4], ids=['s2', 's3', 's4'])
def test_fixture_holds_no_game_data(path):
    lines = _lines(path)
    tags = set()
    for x in lines:
        if x.startswith('#'):
            continue
        tag, seq, body = x.split(' ', 2)
        tags.add(tag)
        if tag == 'S':
            s = C.parse_state(body)
            for k, v in s.items():
                if len(k) == 4 and k[0] == 'u' and k[2] == '.':
                    assert v in ('obj:-', 'eye:-', 'sph', 'refl', 'nrm'), (seq, k, v)
                elif k in ('u0.mat', 'u1.mat'):
                    assert v == '-', (seq, k)
                elif k in ('cur.col', 'cur.tc0', 'cur.tc1'):
                    assert v == '-' or v in R.KEEP_CURRENT, (seq, k, v)
        elif tag == 'N':
            t = body.split(' ')
            assert t[2] == 'c0=-' and t[3] == 'c1=-', seq
        elif tag == 'C' and body.split(' ')[0] in C.VECTOR_SETTERS:
            assert body.split(' ')[2] in ('-', 'NULL'), seq
    assert tags == {'X', 'C', 'S', 'N', 'K', 'D', 'T'}
    text = '\n'.join(lines).lower()
    for word in ('doomkey', 'cdkey', 'cd key', 'base/', 'base\\', '.pk4', 'textures/'):
        assert word not in text, word
    # the scrub, on records as the game wrote them (the old values)
    s = R.scrub('S 5 u0.s=obj:0.5,0,0,0.25 u0.t=eye:0,1,0,0 u1.s=refl u0.mat=1,0,0,0,0,1,0,0,'
                '0,0,1,0,0,0,0,1 cur.col=0.25,0.5,1,1 cur.tc0=0,0.5,0,1 cur.tc1=0.3,0,0,1')
    assert s == ('S 5 u0.s=obj:- u0.t=eye:- u1.s=refl u0.mat=- cur.col=- cur.tc0=0,0.5,0,1 '
                 'cur.tc1=-')
    assert '0.25' not in s and 'obj:0.5' not in s
    assert R.scrub('N 6 num=1 clamp=1 c0=0.5,0.115,0.8925,1 c1=0,0,0,1 s0rgb=x') == \
        'N 6 num=1 clamp=1 c0=- c1=- s0rgb=x'
    assert R.scrub('C 7 CombinerParameterfvNV GL_CONSTANT_COLOR0_NV 0.5,0.115,0.8925,1 '
                   'err=GL_NO_ERROR chg=1') == \
        'C 7 CombinerParameterfvNV GL_CONSTANT_COLOR0_NV - err=GL_NO_ERROR chg=1'
    assert R.scrub('C 8 CombinerParameterfvNV GL_CONSTANT_COLOR0_NV NULL err=GL_INVALID_VALUE '
                   'chg=0').endswith(' NULL err=GL_INVALID_VALUE chg=0')
    assert R.scrub('C 9 CombinerParameteriNV GL_NUM_GENERAL_COMBINERS_NV 2 err=GL_NO_ERROR '
                   'chg=1').endswith(' 2 err=GL_NO_ERROR chg=1')


def test_fixture_covers_every_reducer_feature(base):
    lines = _lines()
    feats = [x for x in lines if x.startswith('# features: ')]
    assert feats == ['# features: ' + ', '.join(R.FEATURES)]
    # the reducer's first cut (2026-12-23) missed these: its windows were whole segments only
    for f in ('translucent', 'undrawn', 'u0mat', 'split'):
        assert f in R.FEATURES
    # the same facts, read off the fixture by the checker or by hand
    assert base['views'] == 1 and base['stencil_clears'] == 3
    assert base['lists']['list GEQUAL'] == 4 and base['lists']['translucent ALWAYS'] == 2
    assert base['programs_set_without_draw'] == {'P3/P5 ignore': 1}
    st = base['array_strides']
    assert st['spec tc1 stride 0 bytes 16'] == 10 and st['spec tc1 stride 16 bytes 16'] == 7
    assert st['bump_l tc0 stride 8 bytes 8'] == 7 and st['bump_l tc0 stride 60 bytes 60'] == 10
    assert list(base['nv0_texgen']) == ['- | cube | r:refl s:refl t:refl | off |  | on,ONE,ONE '
                                        '| on,LEQUAL,0']
    recs = [x for x in lines if not x.startswith('#')]
    assert any(x.startswith('K ') and x.endswith(' Clear 0x4000') for x in recs)
    assert any(' err=? ' in x for x in recs) and any(' err=GL_NO_ERROR ' in x for x in recs)
    assert any(' u0.mat=-' in x for x in recs) and any(' u1.mat=-' in x for x in recs)
    split = 0
    prev = None
    for x in recs:
        if x.startswith('D '):
            d = C.parse_draw(x.split(' ', 2)[2])
            if prev is not None and d['nv'] == '1' and prev == ('1', d['serial']):
                split += 1
            prev = (d['nv'], d['serial'])
    assert split >= 1


def test_per_draw_reports_s2s_kind_for_every_draw(tmp_path, base):
    out = tmp_path / 'per_draw.tsv'
    r = C.check(TRACE, per_draw=str(out))
    with open(out, newline='') as f:
        rows = list(csv.DictReader(f, delimiter='\t'))
    assert len(rows) == base['records']['D'] == 198
    nv1 = [x for x in rows if x['nv'] == '1']
    assert len(nv1) == r['draws_nv1'] == 82
    for x in nv1:
        assert C.KIND_OF_PASS[x['program']] == x['kind'], x
        assert x['why'] == 's2' and x['act'] in ('zero', 'drop'), x
        assert x['list_or_named'] in ('list', 'translucent'), x
    assert sorted(set(x['kind'] for x in nv1)) == ['bump_l', 'color', 'falloff', 'spec']
    assert not any(x['kind'] in ('unknown', '-') for x in nv1)
    nv0 = [x for x in rows if x['nv'] == '0']
    assert all(x['program'] == '-' and x['kind'] == '-' for x in nv0)
    assert sum(1 for x in nv0 if x['list_or_named'] == 'shadow') == 11


def test_cli_exit_status(tmp_path, capsys):
    js = tmp_path / 'r.json'
    assert C.main([TRACE, '--totals', TRACE, '--json', str(js)]) == 0
    assert 'RESULT: PASS' in capsys.readouterr().out
    assert json.loads(js.read_text())['pass'] is True
    bad = _sub(_lines(), 14238330, 'kind=falloff', 'kind=spec')
    p = tmp_path / 'bad.trace'
    p.write_text('\n'.join(bad) + '\n')
    assert C.main([str(p), '--totals', str(p)]) == 1
    assert 'RESULT: FAIL (kinds)' in capsys.readouterr().out
    q = tmp_path / 'v2.trace'
    q.write_text('\n'.join([_lines()[0].replace('trace v1', 'trace v2')] + _lines()[1:]) + '\n')
    assert C.main([str(q)]) == 2
    assert 'no format v1 header' in capsys.readouterr().err


# ---- each check fails on a perturbed copy --------------------------------------------------

def test_programs_fail_on_a_changed_call(tmp_path, base):
    assert base['checks']['programs']['failures'] == 0
    # P2's A input is unit 1 (the normalisation cube map), expanded: design 2.3
    lines = _sub(_lines(), 14238332, 'GL_VARIABLE_A_NV GL_TEXTURE1_ARB',
                 'GL_VARIABLE_A_NV GL_TEXTURE0_ARB')
    r = _check(tmp_path, lines)
    _fails(r, 'programs', 'a program equal to no fixture pass')
    _fails(r, 'programs', 'a draw under combiners with no fixture program in force')


@pytest.mark.parametrize('old,new,text', [
    ('kind=falloff', 'kind=spec', 'S2 says spec, the calls set P1 (falloff)'),
    ('kind=falloff', 'kind=unknown', 'kind unknown, key f0e4df95'),
    ('kind=falloff', 'kind=-', 'unclassified'),
    ('why=s2', 'why=form', 'why=form, not s2'),
    ('soft=0', 'soft=1', 'soft=1'),
    ('act=zero', 'act=sw', 'act=sw under combiners'),
    ('act=zero', 'act=?', 'act=? under combiners'),
])
def test_kinds_fail_on_a_wrong_draw_record(tmp_path, base, old, new, text):
    assert base['checks']['kinds']['failures'] == 0
    r = _check(tmp_path, _sub(_lines(), 14238330, old, new))
    _fails(r, 'kinds', text)


def test_state_translucent_list_stencil_is_always(tmp_path, base):
    # design 2.1: the translucent list ignores the light's shadows
    assert base['lists']['translucent ALWAYS'] == 2 and 'translucent GEQUAL' not in base['lists']
    lines = _sub(_lines(), 16279352, 'stencil=on,ALWAYS,128,', 'stencil=on,GEQUAL,128,')
    r = _check(tmp_path, lines)
    _fails(r, 'state', 'translucent list with stencil GEQUAL, not ALWAYS')


def test_state_translucent_depth_is_lequal_not_the_designs_less(tmp_path, base):
    # design 2.1/2.2 say LESS (DOOM 3's GL_State bit); the live run draws GL_LEQUAL
    assert C.TRANSLUCENT_DEPTH == 'LEQUAL' and C.LIST_DEPTH == 'EQUAL'
    assert base['list_draws']['translucent'] == 12
    lines = _sub(_lines(), 16279352, 'depth=on,LEQUAL,0', 'depth=on,LESS,0')
    r = _check(tmp_path, lines)
    _fails(r, 'state', 'depth function LESS (a list draws EQUAL, the translucent list LEQUAL)')


def test_state_p1_reads_t_of_one_half(tmp_path, base):
    # design 2.2: P1 reads the falloff texture at T = 0.5, set as the current coordinate
    assert base['state_checked']['falloff'] == 17
    lines = _sub(_lines(), 14238328, 'cur.tc0=0,0.5,0,1', 'cur.tc0=0,0,0,1')
    r = _check(tmp_path, lines)
    _fails(r, 'state', 'P1 unit 0 current T 0, not 0.5')
    lines = _sub(_lines(), 14238328, 'cur.tc0=0,0.5,0,1', 'cur.tc0=-')
    _fails(_check(tmp_path, lines), 'state', 'P1 unit 0 current T scrubbed')


def test_p2colour_is_the_depth_fills_black(tmp_path, base):
    assert base['p2_primary_colour'] == {'0,0,0,1': 17}
    lines = _sub(_lines(), 14238336, 'cur.col=0,0,0,1', 'cur.col=1,1,1,1')
    r = _check(tmp_path, lines)
    _fails(r, 'p2colour', "primary colour 1,1,1,1 at P2, not the depth fill's black 0,0,0,1")
    assert r['p2_primary_colour']['1,1,1,1'] >= 1
    # the whole value is the depth fill's, alpha included: 0,0,0,0 differs in alpha alone
    # (the review's mutant B4 judged the red alone and passed it)
    lines = _sub(_lines(), 14238336, 'cur.col=0,0,0,1', 'cur.col=0,0,0,0')
    r = _check(tmp_path, lines)
    _only(r, 'p2colour', "primary colour 0,0,0,0 at P2, not the depth fill's black 0,0,0,1")


def test_state_p3p5_unit1_texgen_strq(tmp_path, base):
    # design 2.4: the light's projection on unit 1 is texgen S, T, Q object-linear
    assert base['state_checked']['color'] == 31
    lines = _sub(_lines(), 14238383, ' u1.q=obj:-', '')
    r = _check(tmp_path, lines)
    _fails(r, 'state', "P3/P5 unit 1 texgen [('s', 'obj'), ('t', 'obj')], not S, T, Q")


def test_state_p4_unit1_array_is_16_bytes_whatever_its_gl_stride(tmp_path, base):
    # the live run: GL stride 0 (packed) and 16 alike, 16 bytes per element both times
    st = base['array_strides']
    assert st['spec tc1 stride 0 bytes 16'] == 10 and st['spec tc1 stride 16 bytes 16'] == 7
    lines = _sub(_lines(), 2740623, 'tc1=on,4,FLOAT,16,16', 'tc1=on,4,FLOAT,16,12')
    r = _check(tmp_path, lines)
    _fails(r, 'state', 'P4 unit 1 array on,4,FLOAT,16,12, not 4 floats tightly packed')


def test_lists_fail_on_one_list_with_two_functions(tmp_path, base):
    assert base['checks']['lists']['failures'] == 0
    lines = _sub(_lines(), 14238336, 'depth=on,EQUAL,0', 'depth=on,LEQUAL,0')
    r = _check(tmp_path, lines)
    _fails(r, 'lists', 'one list with two depth or stencil functions: list/GEQUAL then '
                       'translucent/GEQUAL')


def test_lists_fail_on_a_draw_with_combiners_off_inside_a_list(tmp_path, base):
    assert base['draws_nv1'] == 82
    lines = _sub(_lines(), 14238330, ' nv=1 ', ' nv=0 ')
    r = _check(tmp_path, lines)
    _fails(r, 'lists', 'a draw with combiners off inside Enable/Disable')


def test_lists_fail_on_a_shadow_after_the_translucent_list(tmp_path, base):
    # the same shadow draws before the light's lists pass (11 in the fixture)
    assert base['nv0_kinds'] == {'shadow': 11}
    lines = _insert_after(_lines(), 16279445, ['S 16279446 ' + SHADOW_S,
                                               'D 16279447 ' + NV0_D % '----'])
    r = _check(tmp_path, lines)
    _fails(r, 'lists', 'a shadow draw after a translucent list, with no stencil clear between')


def test_lists_fail_on_a_shadow_after_the_global_list(tmp_path, base):
    # window 4 holds shadow draws BETWEEN its two lists, which pass
    assert base['lists']['list GEQUAL'] == 4
    lines = _insert_after(_lines(), 14238456, ['S 14238457 ' + SHADOW_S,
                                               'D 14238458 ' + NV0_D % '----'])
    r = _check(tmp_path, lines)
    _fails(r, 'lists', "a shadow draw after the light's global list")


def test_lists_fail_on_a_shadow_before_its_lights_clear(tmp_path, base):
    assert base['views'] == 1
    lines = _insert_after(_lines(), 15702445, ['S 15702446 ' + SHADOW_S,
                                               'D 15702447 ' + NV0_D % '----'])
    r = _check(tmp_path, lines)
    _fails(r, 'lists', 'a shadow draw with no stencil clear for its light')


def test_format_sequence_numbers(tmp_path, base):
    assert base['checks']['format']['failures'] == 0
    # without the "# reduced:" line the windows' gaps are format errors
    lines = [x for x in _lines() if not x.startswith('# reduced:')]
    r = _check(tmp_path, lines)
    _fails(r, 'format', 'sequence number after 17')
    assert r['checks']['format']['failures'] >= 7 and not r['reduced']
    # a reduced fixture's numbers may skip but never fall back
    lines = _sub(_lines(), 2740585, 'D 2740585 ', 'D 2740584 ')
    _fails(_check(tmp_path, lines), 'format', 'sequence number after 2740584')
    # nothing after the T line
    lines = _lines() + ['K 16831573 Clear 0x500']
    _fails(_check(tmp_path, lines), 'format', 'a record after the T line')


def test_format_scrubbed_values_only_in_a_reduced_fixture(tmp_path):
    hdr = _lines()[0]
    ok = [hdr, 'X 0 install context 0 advertised 1', 'X 1 context 0', 'S 2 ' + SHADOW_S,
          'X 3 destroy context 0']
    r = _check(tmp_path, ok, totals=False)
    assert r['pass'] and r['tail'] == 'complete'
    bad = list(ok)
    bad[3] = bad[3].replace('cur.tc0=0,0.5,0,1', 'cur.tc0=-')
    _fails(_check(tmp_path, bad, totals=False), 'format',
           'a scrubbed cur.tc0 outside a reduced fixture')
    assert _check(tmp_path, [hdr, '# reduced: test'] + bad[1:], totals=False)['pass']
    # a combiner constant: the same rule (the lone call is no program: only format is read)
    call = 'C 2 CombinerParameterfvNV GL_CONSTANT_COLOR0_NV %s err=GL_NO_ERROR chg=1'
    r = _check(tmp_path, ok[:3] + [call % '0.5,0.1,0.9,1'] + ok[4:], totals=False)
    assert 'format' not in r['failed']
    r = _check(tmp_path, ok[:3] + [call % '-'] + ok[4:], totals=False)
    _fails(r, 'format', 'a scrubbed GL_CONSTANT_COLOR0_NV value outside a reduced fixture')
    with pytest.raises(C.TraceUnusable):
        _check(tmp_path, [hdr.replace('trace v1', 'trace v2')] + ok[1:], totals=False)


def test_errors_fail_on_a_gl_error_not_on_a_pending_one(tmp_path, base):
    assert base['pending_error_calls'] == 52 and base['checks']['errors']['failures'] == 0
    lines = _sub(_lines(), 14238332, 'err=GL_NO_ERROR', 'err=GL_INVALID_ENUM')
    r = _check(tmp_path, lines)
    _fails(r, 'errors', 'CombinerInputNV GL_COMBINER0_NV GL_RGB GL_VARIABLE_A_NV GL_TEXTURE1_ARB '
                        'GL_EXPAND_NORMAL_NV GL_RGB left GL_INVALID_ENUM')
    # a call that leaves an error changes nothing, so its chg=1 is a replay finding too
    _fails(r, 'replay', 'CombinerInputNV GL_COMBINER0_NV GL_RGB: chg=1, but the call left')
    lines = _sub(_lines(), 14238332, 'err=GL_NO_ERROR', 'err=?')
    r = _check(tmp_path, lines)
    assert r['checks']['errors']['failures'] == 0 and r['pending_error_calls'] == 53


def test_replay_fails_on_a_missing_n_line(tmp_path, base):
    assert base['replay']['compared'] == 1241
    lines = _lines()
    del lines[_at(lines, 14238337)]          # P2's N in window 4
    r = _check(tmp_path, lines)
    _fails(r, 'replay', 'a draw under combiners after')
    _fails(r, 'replay', 'with no N line since the one saying')


def test_replay_fails_on_a_wrong_n_field(tmp_path, base):
    lines = _sub(_lines(), 14238337, 's0rgb=GL_TEXTURE1_ARB/GL_EXPAND_NORMAL_NV/GL_RGB;',
                 's0rgb=GL_TEXTURE0_ARB/GL_EXPAND_NORMAL_NV/GL_RGB;')
    r = _check(tmp_path, lines)
    _fails(r, 'replay', 'N says')
    _fails(r, 'replay', 'the traced calls set')


@pytest.mark.parametrize('seq,old,new,text', [
    (14238386, 'chg=1', 'chg=0', 'Disable GL_REGISTER_COMBINERS_NV: chg=0, but the call changed'),
    (14238321, 'chg=0', 'chg=1', 'CombinerParameteriNV GL_NUM_GENERAL_COMBINERS_NV 1: chg=1, '
                                 'but the call left'),
])
def test_replay_fails_on_a_wrong_chg_flag(tmp_path, base, seq, old, new, text):
    assert base['replay']['chg_judged'] == 758 and base['checks']['replay']['failures'] == 0
    r = _check(tmp_path, _sub(_lines(), seq, old, new))
    _fails(r, 'replay', text)


def test_lists_fail_on_a_draw_outside_enable_disable(tmp_path, base):
    # window 1's list without its Enable: five draws under combiners, then a lone Disable
    assert base['checks']['lists']['failures'] == 0
    lines = _lines()
    i = _at(lines, 2740575)
    assert lines[i].startswith('C 2740575 Enable GL_REGISTER_COMBINERS_NV ')
    del lines[i]
    r = _check(tmp_path, lines)
    # the five draws, then the lone Disable (an example only where more than five are kept)
    ex = r['checks']['lists']['examples']
    assert ex[:5] == ['seq %d: a draw under combiners outside Enable/Disable' % s
                      for s in (2740585, 2740593, 2740608, 2740625, 2740640)]
    assert ex[5:] in ([], ['seq 2740641: Disable outside a list'])
    assert r['failed'] == ['lists'] and r['checks']['lists']['failures'] == 6


def test_lists_a_one_sided_shadow_is_a_shadow_too(tmp_path, base):
    # with no two-sided stencil a shadow volume is drawn one side at a time, INCR or DECR on
    # depth fail (design 2.8); the review's mutant B2 knew only the two-sided kind
    one = (SHADOW_S.replace('stencil=on,ALWAYS,1,0xff,0xff,KEEP,INCR_WRAP,KEEP stencil.back=on,'
                            'ALWAYS,0,0xff,0xff,KEEP,DECR_WRAP,KEEP twoside=1',
                            'stencil=on,ALWAYS,1,0xff,0xff,KEEP,INCR,KEEP twoside=0'))
    assert 'twoside=0' in one and 'stencil.back' not in one
    lines = _insert_after(_lines(), 16279445, ['S 16279446 ' + one,
                                               'D 16279447 ' + NV0_D % '----'])
    r = _check(tmp_path, lines)
    _only(r, 'lists', 'a shadow draw after a translucent list, with no stencil clear between')
    assert r['nv0_kinds'] == {'shadow': 12}
    # a draw writing no colour whose stencil keeps everything is no shadow (the depth fill's)
    keep = one.replace('KEEP,INCR,KEEP', 'KEEP,KEEP,KEEP')
    lines = _insert_after(_lines(), 16279445, ['S 16279446 ' + keep,
                                               'D 16279447 ' + NV0_D % '----'])
    r = _check(tmp_path, lines)
    assert r['pass'] and r['nv0_kinds'] == base['nv0_kinds'] == {'shadow': 11}


# ---- design section 2, one rule at a time (S0e review F1) ----------------------------------
#
# The review's mutants left most state rules unpinned (38 of its 41 survived the first test
# set). Each row changes ONE field of one S record and expects that rule's message, once, and
# nothing else from the state check. The fixture rows use window 4's first list: the windows
# before it have already checked, and cached, the clean state of every pass (the checker
# caches each verdict by its state signature), so a field the signature left out would read
# as clean there and the row would fail. The run never drew A or P3/P5 modulate or inverse:
# those rows use a synthetic window after the last one, a clean draw and then the changed
# one, for the same reason.

W4 = {'P1': 14238328, 'P2': 14238336, 'P3/P5': 14238351, 'P4': 14238368}

STATE_ROWS = [
    # what every pass shares (on P1)
    ('P1', 'depth', 'off,EQUAL,0', 'depth test off'),
    ('P1', 'depth', 'on,EQUAL,1', 'depth writes on'),
    ('P1', 'depth', 'on,GEQUAL,0',
     'depth function GEQUAL (a list draws EQUAL, the translucent list LEQUAL)'),
    ('P1', 'stencil', 'off,GEQUAL,128,0xff,0xff,KEEP,KEEP,KEEP', 'stencil test off'),
    ('P1', 'twoside', '1', 'two-sided stencil under combiners'),
    ('P1', 'alpha', 'on,GREATER,0.5', 'alpha test on'),
    # P1, design 2.2
    ('P1', 'blend', 'on,DST_ALPHA,ONE,DST_ALPHA,ONE,FUNC_ADD',
     'P1 blend on,DST_ALPHA,ONE,DST_ALPHA,ONE,FUNC_ADD, not off (ONE, ZERO)'),
    ('P1', 'blend', 'on,ONE,ZERO,ONE,ONE,FUNC_ADD',
     'P1 blend on,ONE,ZERO,ONE,ONE,FUNC_ADD, not off (ONE, ZERO)'),
    ('P1', 'blend', 'on,ONE,ZERO,ONE,ZERO,FUNC_SUBTRACT',
     'P1 blend on,ONE,ZERO,ONE,ZERO,FUNC_SUBTRACT, not off (ONE, ZERO)'),
    ('P1', 'mask', 'rgba', 'P1 colour mask rgba, not ---a'),
    ('P1', 'u0', 'cube,MODULATE', 'P1 unit 0 cube, not 2d'),
    ('P1', 'u0.s', None, 'P1 unit 0 texgen [], not S object-linear only'),
    ('P1', 'u0.s', 'eye:-', "P1 unit 0 texgen [('s', 'eye')], not S object-linear only"),
    ('P1', 'u0.t', 'obj:-',
     "P1 unit 0 texgen [('s', 'obj'), ('t', 'obj')], not S object-linear only"),
    ('P1', 'u0.mat', '-', 'P1 unit 0 texture matrix'),
    ('P1', 'cur.tc0', '0,0,0,1', 'P1 unit 0 current T 0, not 0.5'),
    ('P1', 'cur.tc0', '-', 'P1 unit 0 current T scrubbed'),
    ('P1', 'u1', '2d,MODULATE', 'P1 unit 1 2d, not off'),
    ('P1', 'tc0', 'on,2,FLOAT,60,60', 'P1 arrays tc0=on,2,FLOAT,60,60 tc1=off col=off, not off'),
    ('P1', 'tc1', 'on,3,FLOAT,12,12', 'P1 arrays tc0=off tc1=on,3,FLOAT,12,12 col=off, not off'),
    ('P1', 'col', 'on,4,UNSIGNED_BYTE,60,60',
     'P1 arrays tc0=off tc1=off col=on,4,UNSIGNED_BYTE,60,60, not off'),
    # P2, design 2.3
    ('P2', 'blend', 'on,DST_ALPHA,ONE,DST_ALPHA,ONE,FUNC_ADD',
     'P2 blend on,DST_ALPHA,ONE,DST_ALPHA,ONE,FUNC_ADD, not DST_ALPHA, ZERO'),
    ('P2', 'blend', 'off,DST_ALPHA,ZERO,DST_ALPHA,ZERO,FUNC_ADD',
     'P2 blend off,DST_ALPHA,ZERO,DST_ALPHA,ZERO,FUNC_ADD, not DST_ALPHA, ZERO'),
    ('P2', 'blend', 'on,DST_ALPHA,ZERO,ONE,ZERO,FUNC_ADD',
     'P2 blend on,DST_ALPHA,ZERO,ONE,ZERO,FUNC_ADD, not DST_ALPHA, ZERO'),
    ('P2', 'blend', 'on,DST_ALPHA,ZERO,DST_ALPHA,ZERO,FUNC_REVERSE_SUBTRACT',
     'P2 blend on,DST_ALPHA,ZERO,DST_ALPHA,ZERO,FUNC_REVERSE_SUBTRACT, not DST_ALPHA, ZERO'),
    ('P2', 'mask', 'rgb-', 'P2 colour mask rgb-, not ---a'),
    ('P2', 'u0', 'cube,MODULATE', 'P2 unit 0 cube texgen [], not 2d without texgen'),
    ('P2', 'u0.s', 'obj:-', "P2 unit 0 2d texgen ['s'], not 2d without texgen"),
    ('P2', 'tc0', 'off', 'P2: unit 0 st array off, not on,2,FLOAT'),
    ('P2', 'tc0', 'on,3,FLOAT,60,60', 'P2: unit 0 st array on,3,FLOAT,60,60, not on,2,FLOAT'),
    ('P2', 'tc0', 'on,2,SHORT,60,60', 'P2: unit 0 st array on,2,SHORT,60,60, not on,2,FLOAT'),
    ('P2', 'u1', '2d,MODULATE', 'P2 unit 1 2d texgen [], not the cube without texgen or matrix'),
    ('P2', 'u1.s', 'refl', "P2 unit 1 cube texgen ['s'], not the cube without texgen or matrix"),
    ('P2', 'u1.mat', '-',
     'P2 unit 1 cube texgen [] matrix, not the cube without texgen or matrix'),
    ('P2', 'tc1', 'off', 'P2 unit 1 array off, not 3 floats at 12 bytes'),
    ('P2', 'tc1', 'on,4,FLOAT,16,16', 'P2 unit 1 array on,4,FLOAT,16,16, not 3 floats at 12 bytes'),
    ('P2', 'tc1', 'on,3,SHORT,6,6', 'P2 unit 1 array on,3,SHORT,6,6, not 3 floats at 12 bytes'),
    ('P2', 'tc1', 'on,3,FLOAT,16,16', 'P2 unit 1 array on,3,FLOAT,16,16, not 3 floats at 12 bytes'),
    ('P2', 'tc1', 'on,4,FLOAT,12,12', 'P2 unit 1 array on,4,FLOAT,12,12, not 3 floats at 12 bytes'),
    ('P2', 'tc1', 'on,3,SHORT,12,12', 'P2 unit 1 array on,3,SHORT,12,12, not 3 floats at 12 bytes'),
    ('P2', 'col', 'on,4,UNSIGNED_BYTE,60,60', 'P2 colour array on'),
    # P3/P5, design 2.4 and 2.6 (the ignore variant: the only one the run drew)
    ('P3/P5', 'blend', 'on,DST_ALPHA,ZERO,DST_ALPHA,ZERO,FUNC_ADD',
     'P3/P5 blend on,DST_ALPHA,ZERO,DST_ALPHA,ZERO,FUNC_ADD, not DST_ALPHA, ONE'),
    ('P3/P5', 'mask', '---a', 'P3/P5 colour mask ---a, not rgb-'),
    ('P3/P5', 'u0', 'cube,MODULATE', 'P3/P5 unit 0 cube texgen [], not 2d without texgen'),
    ('P3/P5', 'u0.s', 'obj:-', "P3/P5 unit 0 2d texgen ['s'], not 2d without texgen"),
    ('P3/P5', 'tc0', 'off', 'P3/P5: unit 0 st array off, not on,2,FLOAT'),
    ('P3/P5', 'u1', 'cube,MODULATE', 'P3/P5 unit 1 cube, not 2d'),
    ('P3/P5', 'u1.s', 'eye:-', "P3/P5 unit 1 texgen [('q', 'obj'), ('s', 'eye'), ('t', 'obj')], "
                               "not S, T, Q object-linear"),
    ('P3/P5', 'u1.r', 'obj:-', "P3/P5 unit 1 texgen [('q', 'obj'), ('r', 'obj'), ('s', 'obj'), "
                               "('t', 'obj')], not S, T, Q object-linear"),
    ('P3/P5', 'tc1', 'on,2,FLOAT,60,60', 'P3/P5 unit 1 array on'),
    ('P3/P5', 'col', 'on,4,UNSIGNED_BYTE,60,60', 'P3/P5 ignore: colour array on'),
    # P4, design 2.5
    ('P4', 'blend', 'on,DST_ALPHA,ONE,DST_ALPHA,ONE,FUNC_ADD',
     'P4 blend on,DST_ALPHA,ONE,DST_ALPHA,ONE,FUNC_ADD, not DST_ALPHA, SRC_ALPHA'),
    ('P4', 'mask', 'rgb-', 'P4 colour mask rgb-, not ---a'),
    ('P4', 'u0', 'cube,MODULATE', 'P4 unit 0 cube texgen [], not 2d without texgen'),
    ('P4', 'u0.s', 'obj:-', "P4 unit 0 2d texgen ['s'], not 2d without texgen"),
    ('P4', 'tc0', 'off', 'P4: unit 0 st array off, not on,2,FLOAT'),
    ('P4', 'u1', '2d,MODULATE', 'P4 unit 1 2d texgen [], not the cube without texgen or matrix'),
    ('P4', 'u1.s', 'refl', "P4 unit 1 cube texgen ['s'], not the cube without texgen or matrix"),
    ('P4', 'u1.mat', '-',
     'P4 unit 1 cube texgen [] matrix, not the cube without texgen or matrix'),
    ('P4', 'tc1', 'off', 'P4 unit 1 array off, not 4 floats tightly packed (16 bytes)'),
    ('P4', 'tc1', 'on,3,FLOAT,0,12',
     'P4 unit 1 array on,3,FLOAT,0,12, not 4 floats tightly packed (16 bytes)'),
    ('P4', 'tc1', 'on,4,SHORT,0,8',
     'P4 unit 1 array on,4,SHORT,0,8, not 4 floats tightly packed (16 bytes)'),
    ('P4', 'tc1', 'on,3,FLOAT,0,16',
     'P4 unit 1 array on,3,FLOAT,0,16, not 4 floats tightly packed (16 bytes)'),
    ('P4', 'tc1', 'on,4,SHORT,0,16',
     'P4 unit 1 array on,4,SHORT,0,16, not 4 floats tightly packed (16 bytes)'),
    ('P4', 'tc1', 'on,4,FLOAT,20,20',
     'P4 unit 1 array on,4,FLOAT,20,20, not 4 floats tightly packed (16 bytes)'),
]


@pytest.mark.parametrize('pas,key,value,text', STATE_ROWS,
                         ids=['%s:%s=%s' % r[:3] for r in STATE_ROWS])
def test_state_one_rule_at_a_time(tmp_path, base, pas, key, value, text):
    assert base['checks']['state']['failures'] == 0          # the run's state: every rule holds
    assert C.KIND_OF_PASS[pas] in base['state_checked']
    r = _check(tmp_path, _tok(_lines(), W4[pas], key, value))
    _only(r, 'state', text)


@pytest.mark.parametrize('pas,key,value', [
    ('P1', 'blend', 'off,ONE,ZERO,ONE,ZERO,FUNC_ADD'),        # design 2.2's own words: blend off
    ('P1', 'blend', 'off,DST_ALPHA,ONE,DST_ALPHA,ONE,FUNC_SUBTRACT'),   # off: factors unread
    # not judged (review F3): cull (section 2 sets none) and a list's stencil reference, masks
    # and operations (the function is: the lists check, and the translucent list's rule)
    ('P1', 'cull', 'off,FRONT'),
    ('P1', 'cull', 'on,BACK'),
    ('P4', 'cull', 'off,BACK'),
    ('P1', 'stencil', 'on,GEQUAL,1,0x0f,0x00,KEEP,INCR,KEEP'),
])
def test_state_what_a_rule_does_not_read_passes(tmp_path, base, pas, key, value):
    assert base['pass']
    r = _check(tmp_path, _tok(_lines(), W4[pas], key, value))
    assert r['pass'], (r['failed'], [r['checks'][c]['examples'] for c in r['failed']])
    assert r['state_checked'] == base['state_checked']


SYN = 16500000          # a synthetic window's records: after window 7, before the T line
AMB_S = ('blend=on,ONE,ZERO,ONE,ZERO,FUNC_ADD mask=---a depth=on,EQUAL,0 '
         'stencil=on,GEQUAL,128,0xff,0xff,KEEP,KEEP,KEEP twoside=0 alpha=off,GREATER,0.5 '
         'cull=on,FRONT u0=2d,MODULATE u1=2d,MODULATE u1.s=obj:- tc0=on,2,FLOAT,60,60 tc1=off '
         'col=off cur.col=0,0,0,1 cur.tc0=0,0.5,0,1 cur.tc1=0,0,0,1')      # design 2.7
SYN_D = ('n=%d nv=1 kind=%s var=%s why=s2 act=%s key=5ca1ab1e raw=0x0 soft=0 look=1 miss=0 '
         'fb=0x0 d3=%d mask=%s serial=%d prims=1 count=36 verts=8')   # d3: the act's state
B_OF = {'modulate': ('GL_PRIMARY_COLOR_NV', 'GL_UNSIGNED_IDENTITY_NV'),
        'inverse': ('GL_PRIMARY_COLOR_NV', 'GL_UNSIGNED_INVERT_NV'),
        'ignore': ('GL_ZERO', 'GL_UNSIGNED_INVERT_NV')}
AMB_C0 = ','.join('%g' % x for x in C.AMB_C0)


def _program(label, b=None, c0=AMB_C0):
    """S0a's pass as the trace's C records' bodies (without err and chg): the alternative
    whose B input is b, CONSTANT_COLOR0's value c0, any other vector scrubbed"""
    (p,) = [x for x in C.load_fixture() if x.label == label]
    out = []
    for alts in p.steps:
        (call,) = [a for a in alts if len(alts) == 1 or (a[4], a[5]) == b]
        if call[0] in C.VECTOR_SETTERS:
            call = call[:2] + (c0 if call[1] == 'GL_CONSTANT_COLOR0_NV' else '-',)
        out.append(' '.join(call))
    return out


def _synthetic(calls, states, kind, var, act):
    """the fixture with one more window before its T line: Enable, the calls, one draw under
    each state in turn, Disable (no N record: after a window line the replay compares none)"""
    lines = _lines()
    assert lines[-1].startswith('T ') and int(lines[-1].split(' ')[1]) > SYN + 1000
    assert int(lines[-2].split(' ')[1]) < SYN
    recs = ['# window: synthetic, a pass the run never drew (test_nv10_trace.py)']
    seq = SYN
    for c in ['Enable GL_REGISTER_COMBINERS_NV'] + calls:
        recs.append('C %d %s err=GL_NO_ERROR chg=1' % (seq, c))
        seq += 1
    for s in states:
        recs += ['S %d %s' % (seq, s),
                 'D %d %s' % (seq + 1, SYN_D % (seq + 1, kind, var, act, C.D3_OF_ACT[act],
                                                C.parse_state(s)['mask'], seq + 1))]
        seq += 2
    recs.append('C %d Disable GL_REGISTER_COMBINERS_NV err=GL_NO_ERROR chg=1' % seq)
    return lines[:-1] + recs + lines[-1:]


def _live(pas):
    """window 4's S record of this pass (its body), and its draw's kind, var and act"""
    lines = _lines()
    s = lines[_at(lines, W4[pas])].split(' ', 2)[2]
    d = lines[_at(lines, W4[pas] + 2)]
    assert d.startswith('D %d ' % (W4[pas] + 2)), d[:40]
    d = dict(t.split('=', 1) for t in d.split(' ')[2:])
    return s, d['kind'], d['var'], d['act']


@pytest.mark.parametrize('pas,key,value,text', STATE_ROWS,
                         ids=['%s:%s=%s' % r[:3] for r in STATE_ROWS])
def test_state_signature_holds_every_field_a_rule_reads(tmp_path, pas, key, value, text):
    # The checker judges each distinct state once and reuses the verdict for a state with the
    # same signature (the fields SIG_KEYS names), so a field a rule reads but the signature
    # leaves out reads as the clean verdict whenever the clean state was judged first. Window 4's
    # P2 and P4 states are the run's first, so the rows above cannot see that; here the live
    # state is drawn first and the changed one second, in one synthetic window.
    s, kind, var, act = _live(pas)
    assert C.KIND_OF_PASS[pas] == kind and (var == 'ignore') == (pas == 'P3/P5')
    calls = _program(pas, b=B_OF[var] if pas == 'P3/P5' else None)
    r = _check(tmp_path, _synthetic(calls, [s, s], kind, var, act), totals=False)
    assert r['pass'] and r['state_checked'][kind] == base_checked(kind) + 2
    r = _check(tmp_path, _synthetic(calls, [s, _retok(s, key, value)], kind, var, act),
               totals=False)
    _only(r, 'state', text)


def base_checked(kind):
    return _BASE_CHECKED.setdefault('r', C.check(TRACE, totals=TRACE))['state_checked'][kind]


_BASE_CHECKED = {}


def _amb(states, c0=AMB_C0):
    return _synthetic(_program('A', c0=c0), states, 'amb', '-', 'zero')


def test_state_a_synthetic_window_passes(tmp_path, base):
    # the run drew no A (its totals: amb 0), so the totals line cannot be judged here
    assert 'A' in base['never_seen'] and 'amb' not in base['state_checked']
    assert base['totals']['amb'] == 0
    r = _check(tmp_path, _amb([AMB_S, AMB_S]), totals=False)
    assert r['pass'], (r['failed'], [r['checks'][c]['examples'] for c in r['failed']])
    assert r['programs_drawn']['A -'] == 2 and r['state_checked']['amb'] == 2
    assert r['kinds']['amb'] == 2 and 'A' not in r['never_seen'] and r['windows'] == 8
    # design 2.7 says blend off: the live passes write ONE, ZERO instead, and both pass
    r = _check(tmp_path, _amb([AMB_S.replace('blend=on,', 'blend=off,')]), totals=False)
    assert r['pass']


AMB_ROWS = [
    ('blend', 'on,DST_ALPHA,ONE,DST_ALPHA,ONE,FUNC_ADD',
     'A blend on,DST_ALPHA,ONE,DST_ALPHA,ONE,FUNC_ADD, not off (ONE, ZERO)'),
    ('mask', 'rgba', 'A colour mask rgba, not ---a'),
    ('u0', 'cube,MODULATE', 'A unit 0 cube texgen [], not 2d without texgen'),
    ('u0.s', 'obj:-', "A unit 0 2d texgen ['s'], not 2d without texgen"),
    ('tc0', 'off', 'A: unit 0 st array off, not on,2,FLOAT'),
    ('u1', 'cube,MODULATE', 'A unit 1 cube, not 2d'),
    ('u1.s', None, 'A unit 1 texgen [], not S object-linear only'),
    ('u1.t', 'obj:-', "A unit 1 texgen [('s', 'obj'), ('t', 'obj')], not S object-linear only"),
    ('cur.tc1', '0,0.5,0,1', 'A unit 1 current T 0.5, not 0'),
    ('cur.tc1', '-', 'A unit 1 current T scrubbed'),
]


@pytest.mark.parametrize('key,value,text', AMB_ROWS, ids=['A:%s=%s' % r[:2] for r in AMB_ROWS])
def test_state_a_one_rule_at_a_time(tmp_path, key, value, text):
    r = _check(tmp_path, _amb([AMB_S, _retok(AMB_S, key, value)]), totals=False)
    _only(r, 'state', text)
    assert r['state_checked']['amb'] == 2


@pytest.mark.parametrize('var', ['modulate', 'inverse'])
def test_state_p3p5_vertex_colour_variants(tmp_path, base, var):
    # design 2.4: modulate and inverse read the vertex colour, an array of 4 unsigned bytes;
    # the run drew neither (ignore only, which must have no colour array)
    assert base['never_seen'] == ['A', 'P3/P5 modulate', 'P3/P5 inverse']
    assert base['color_variants'] == {'ignore': 31}
    live = _lines()[_at(_lines(), W4['P3/P5'])].split(' ', 2)[2]
    col = _retok(live, 'col', 'on,4,UNSIGNED_BYTE,60,60')
    calls = _program('P3/P5', b=B_OF[var])
    r = _check(tmp_path, _synthetic(calls, [col, col], 'color', var, 'drop'), totals=False)
    assert r['pass'], (r['failed'], [r['checks'][c]['examples'] for c in r['failed']])
    assert r['programs_drawn']['P3/P5 %s' % var] == 2 and r['color_variants'][var] == 2
    for value in ('off', 'on,3,UNSIGNED_BYTE,60,60', 'on,4,FLOAT,60,60'):
        bad = _retok(col, 'col', value)
        r = _check(tmp_path, _synthetic(calls, [col, bad], 'color', var, 'drop'), totals=False)
        _only(r, 'state', 'P3/P5 %s: colour array %s, not on,4,UNSIGNED_BYTE' % (var, value))
    # the ignore variant's rule on the same draw is the opposite one
    calls = _program('P3/P5', b=B_OF['ignore'])
    r = _check(tmp_path, _synthetic(calls, [live, col], 'color', 'ignore', 'drop'), totals=False)
    _only(r, 'state', 'P3/P5 ignore: colour array on')
    # S2 naming the other variant is a kinds finding: the calls set this one
    other = 'inverse' if var == 'modulate' else 'modulate'
    r = _check(tmp_path, _synthetic(_program('P3/P5', b=B_OF[var]), [col], 'color', other,
                                    'drop'), totals=False)
    _only(r, 'kinds', 'S2 says color/%s, the calls set P3/P5 (color/%s)' % (other, var))


def test_programs_a_constant_color0_is_the_ambient_vector(tmp_path):
    # design 2.7: A's CONSTANT_COLOR0 is (0.5, 0.115, 0.8925, 1)
    assert AMB_C0 == '0.5,0.115,0.8925,1'
    assert _check(tmp_path, _amb([AMB_S]), totals=False)['pass']
    r = _check(tmp_path, _amb([AMB_S], c0='1,1,1,1'), totals=False)
    _only(r, 'programs', 'A: CONSTANT_COLOR0 1,1,1,1, not 0.5,0.115,0.8925,1')
    r = _check(tmp_path, _amb([AMB_S], c0='0.5,0.115,0.8925,0'), totals=False)
    _only(r, 'programs', 'A: CONSTANT_COLOR0 0.5,0.115,0.8925,0, not 0.5,0.115,0.8925,1')
    # scrubbed, as in every reduced window: not judged
    assert _check(tmp_path, _amb([AMB_S], c0='-'), totals=False)['pass']


# ---- the totals line -----------------------------------------------------------------------

def _totals_line(r, stage='S2', **over):
    k = dict(draws=r['draws_nv1'], falloff=r['kinds'].get('falloff', 0),
             bump_l=r['kinds'].get('bump_l', 0), spec=r['kinds'].get('spec', 0),
             amb=r['kinds'].get('amb', 0), color=r['kinds'].get('color', 0),
             modulate=r['color_variants'].get('modulate', 0),
             inverse=r['color_variants'].get('inverse', 0),
             ignore=r['color_variants'].get('ignore', 0), unknown=r['kinds'].get('unknown', 0),
             s2=r['why'].get('s2', 0), zero=r['act'].get('zero', 0),
             drop=r['act'].get('drop', 0), rm=r['act'].get('rm', 0), sw=r['act'].get('sw', 0),
             q=r['act'].get('?', 0), unclassified=r['unclassified'], soft=r['soft'])
    k.update(over, stage=stage)
    return ('# run totals: nv10 totals: RETROGL_NV10=flat (%(stage)s: synthetic) - %(draws)d '
            'draw(s) under combiners: falloff %(falloff)d, bump_l %(bump_l)d, spec %(spec)d, '
            'amb %(amb)d, '
            'color %(color)d (modulate %(modulate)d, inverse %(inverse)d, ignore %(ignore)d), '
            'unknown %(unknown)d; why: s2 %(s2)d, form 0, unit0 0, unit1 0, soft 0; drawn with '
            'source alpha 0 %(zero)d, dropped %(drop)d, feedback/select %(rm)d, to software '
            '%(sw)d (must be 0), other %(q)d (must be 0), unclassified %(unclassified)d; unknown '
            'programs (first 8): none; classifier: 0 lookup(s), 0 miss(es); soft %(soft)d '
            '(synthetic)' % k)


def test_totals_capped_trace_may_only_be_below(tmp_path, base):
    assert base['totals']['falloff'] == 912669
    lines = [x.replace('falloff 912669,', 'falloff 10,') if x.startswith('# run totals') else x
             for x in _lines()]
    r = _check(tmp_path, lines)
    _fails(r, 'totals', 'falloff: the trace 17, above the totals line 10')
    # the old rule for a complete trace (equal) would fail this: a capped trace's totals line
    # also counts what the trace did not record
    r = _check(tmp_path, _lines() + [_totals_line(base, bump_l=18, draws=83, s2=83, zero=52)])
    assert r['pass'] and r['totals']['bump_l'] == 18


def test_totals_complete_trace_must_equal(tmp_path, base):
    lines = _lines()
    assert lines[-1].startswith('T ')
    done = lines[:-1] + ['X 16831572 destroy context 0']
    r = _check(tmp_path, done + [_totals_line(base)])
    assert r['pass'] and r['tail'] == 'complete'
    assert 'complete trace: every count equals the totals line' in r['totals_note']
    r = _check(tmp_path, done + [_totals_line(base, bump_l=18)])
    _fails(r, 'totals', 'bump_l: the trace 17, the totals line 18')


@pytest.mark.parametrize('old,new,text', [
    ('to software 0 (must be 0)', 'to software 3 (must be 0)', 'totals: act_sw 3 over the whole '
                                                               'run, must be 0'),
    ('other 0 (must be 0)', 'other 2 (must be 0)', 'totals: act_q 2 over the whole run'),
    ('unknown programs (first 8): none;', 'unknown programs (first 8): 0x1234abcd;',
     'totals: unknown programs 0x1234abcd'),
    ('), unknown 0;', '), unknown 5;', 'totals: unknown 5 over the whole run'),
    ('unclassified 0; unknown programs', 'unclassified 4; unknown programs',
     'totals: unclassified 4 over the whole run'),
    ('; soft 0 (draws', '; soft 1 (draws', 'totals: soft 1 over the whole run'),
    ('form 0, unit0 0', 'form 6, unit0 0', 'totals: why_form 6 over the whole run'),
])
def test_totals_must_be_zero_over_the_whole_run(tmp_path, base, old, new, text):
    assert base['checks']['totals']['failures'] == 0
    out = []
    for x in _lines():
        if x.startswith('# run totals'):
            assert x.count(old) == 1, old
            x = x.replace(old, new)
        out.append(x)
    _fails(_check(tmp_path, out), 'totals', text)


# ---- S3 (integration, 2026-12-23): the programs, by kind, and the stage's lines -------------
#
# S3's DLL draws P1, P2, A and P3/P5 with programs of their own (fxnvhw.h): a draw's act is p1,
# p2 or p2v, a or av, p35, in d3 state 6, 1 or 3, 7 or 8, 9 (fxdrv.h), and its totals line
# names stage S3 and is followed by an "nv10 programs" line. The S2 fixture's draws given S3's
# acts (_s3) is what the final DLL's live run recorded (logs/integ/run71_check.txt).

S3_TOTALS = ("(S3: P1, P2, A and P3/P5 drawn by programs of their own - the next line; P4 and "
             "unknown programs by S1's rule)")
S2_TOTALS = "(S2: classified, drawn by S1's rule - no program on the card yet)"
S3_ACT = {'falloff': ('zero', 5, 'p1', 6), 'bump_l': ('zero', 5, 'p2', 1),
          'color': ('drop', 2, 'p35', 9)}
P2V_SEQ = 14238338          # window 4's P2 draw: the per-vertex DOT3 program (p2v, d3 3)


def _programs_line(p1=912669, a=0, av=0, p35=1706792, p2=912668, p2v=1, tag='# run programs'):
    return ('%s: nv10 programs: drawn p1 %d, a %d, a unpaletted %d, p3/p5 %d, p2 %d, p2 per '
            'vertex %d; texture setups p1 0, a 0, a unpaletted 0, p3/p5 0, p2 0; (synthetic)'
            % (tag, p1, a, av, p35, p2, p2v))


def _s3(lines, programs=True, stage=S3_TOTALS):
    """the fixture as S3's DLL records it: P1, P2 and P3/P5 drawn by their programs (one P2 per
    vertex), P4 still S1's zero; the totals line S3's, S1's acts only P4's, and the programs line
    after it"""
    out = []
    for x in lines:
        if x.startswith('D ') and ' nv=1 ' in x:
            d = C.parse_draw(x.split(' ', 2)[2])
            if d['kind'] in S3_ACT:
                old_act, old_d3, act, d3 = S3_ACT[d['kind']]
                if x.split(' ')[1] == str(P2V_SEQ):
                    act, d3 = 'p2v', 3
                x = x.replace(' act=%s ' % old_act, ' act=%s ' % act).replace(
                    ' d3=%d ' % old_d3, ' d3=%d ' % d3)
        elif x.startswith('# run totals'):
            assert x.count(S2_TOTALS) == 1 and x.count('alpha 0 2625355, dropped 1706792,') == 1
            x = x.replace(S2_TOTALS, stage).replace('alpha 0 2625355, dropped 1706792,',
                                                    'alpha 0 800017, dropped 0,')
            out.append(x)
            if programs:
                out.append(_programs_line())
            continue
        out.append(x)
    return out


def test_s3_programs_pass_by_their_kind(tmp_path, base):
    r = _check(tmp_path, _s3(_lines()))
    assert r['pass'], (r['failed'], [r['checks'][c]['examples'] for c in r['failed']])
    # the new value: each kind drawn by its own program, P4 by S1's rule
    assert r['act'] == {'p1': 17, 'p2': 16, 'p2v': 1, 'p35': 31, 'zero': 17}
    assert r['act_by_kind'] == {'bump_l p2': 16, 'bump_l p2v': 1, 'color p35': 31,
                                'falloff p1': 17, 'spec zero': 17}
    assert r['stage'] == 'S3' and r['programs_line'] == {
        'p1': 912669, 'a': 0, 'av': 0, 'p35': 1706792, 'p2': 912668, 'p2v': 1}
    # the old value: S2's DLL, S1's rule for every kind (and the S2 checker failed the S3 acts:
    # 'act=p1 under combiners', x257665 on the final DLL's live run)
    assert base['act'] == {'zero': 51, 'drop': 31} and base['stage'] == 'S2'
    assert base['act_by_kind'] == {'bump_l zero': 17, 'color drop': 31, 'falloff zero': 17,
                                   'spec zero': 17}
    assert base['programs_line'] is None
    # the same draws: only the acts changed
    for k in ('kinds', 'color_variants', 'why', 'programs_drawn', 'state_checked', 'lists'):
        assert r[k] == base[k], k


@pytest.mark.parametrize('seq,old,new,text', [
    (14238370, 'act=zero key', 'act=p1 key', 'act=p1 (the falloff program) for kind spec'),
    (14238330, 'act=p1 key', 'act=p35 key', 'act=p35 (the color program) for kind falloff'),
    (14238353, 'act=p35 key', 'act=av key', 'act=av (the amb program) for kind color'),
    (14238338, 'act=p2v key', 'act=a key', 'act=a (the amb program) for kind bump_l'),
])
def test_s3_kinds_fail_on_a_program_of_another_kind(tmp_path, seq, old, new, text):
    lines = _s3(_lines())
    r = _check(tmp_path, lines, totals=False)
    assert r['pass']
    i = _at(lines, seq)
    d3 = C.D3_OF_ACT[new.split('=')[1].split(' ')[0]]
    x = lines[i].replace(old, new)
    x = x.split(' d3=')[0] + ' d3=%d ' % d3 + x.split(' d3=')[1].split(' ', 1)[1]
    r = _check(tmp_path, lines[:i] + [x] + lines[i + 1:], totals=False)
    _only(r, 'kinds', text)


@pytest.mark.parametrize('s3,seq,old,new,text', [
    (False, 14238330, 'd3=5 ', 'd3=6 ', 'act=zero with d3=6, not 5'),
    (False, 14238353, 'd3=2 ', 'd3=9 ', 'act=drop with d3=9, not 2'),
    (True, 14238330, 'd3=6 ', 'd3=5 ', 'act=p1 with d3=5, not 6'),
    (True, 14238338, 'd3=3 ', 'd3=1 ', 'act=p2v with d3=1, not 3'),
    (True, 14238408, 'd3=1 ', 'd3=3 ', 'act=p2 with d3=3, not 1'),
    (True, 14238353, 'd3=9 ', 'd3=2 ', 'act=p35 with d3=2, not 9'),
])
def test_kinds_fail_on_an_act_in_another_state(tmp_path, s3, seq, old, new, text):
    lines = _s3(_lines()) if s3 else _lines()
    r = _check(tmp_path, _sub(lines, seq, old, new), totals=False)
    _only(r, 'kinds', text)


def test_kinds_rm_is_judged_in_any_state(tmp_path, base):
    # feedback or select: the render-mode fallback decides, whatever the d3 state (fxnvdraw.c
    # nvd_act); the old value of every other act's state still applies to it
    for d3 in (0, 6):               # S2 recorded 0; S3's P1 state is set before the mode
        lines = _sub(_lines(), 14238330, 'act=zero key', 'act=rm key')
        lines = _sub(lines, 14238330, 'fb=0x0 d3=5', 'fb=0x10 d3=%d' % d3)
        r = _check(tmp_path, lines, totals=False)
        assert r['pass'] and r['act'] == {'zero': 50, 'drop': 31, 'rm': 1}
    assert 'rm' not in C.D3_OF_ACT and C.D3_OF_ACT['zero'] == 5


def test_totals_s2_line_with_program_acts_fails(tmp_path):
    lines = _s3(_lines(), programs=False, stage=S2_TOTALS)
    r = _check(tmp_path, lines)
    _fails(r, 'totals', "act=p1 in 17 draw(s) of the trace, and the totals line is S2's, which "
                        "draws no program")
    _fails(r, 'totals', "act=p35 in 31 draw(s)")
    assert r['checks']['kinds']['failures'] == 0 and r['stage'] == 'S2'
    # an S2 line with a programs line after it is a log from two DLLs
    r = _check(tmp_path, _lines()[:4] + [_programs_line(0, 0, 0, 0, 0, 0)] + _lines()[4:])
    _only(r, 'totals', 'an "nv10 programs" line after an S2 totals line')


def test_totals_s3_line_needs_its_programs_line(tmp_path):
    r = _check(tmp_path, _s3(_lines(), programs=False))
    _fails(r, 'totals', 'an S3 totals line with no "nv10 programs" line after it')
    _fails(r, 'totals', "the totals line: S1's acts 800017 + unclassified 0 + programs 0, not "
                        "its 4332147 draws")
    assert r['checks']['totals']['failures'] == 2 and r['programs_line'] is None
    # a programs line BEFORE the last totals line is an earlier destroy's, not this one's
    lines = _s3(_lines())
    i = [n for n, x in enumerate(lines) if x.startswith('# run totals')][0]
    moved = lines[:i] + [lines[i + 1], lines[i]] + lines[i + 2:]
    r = _check(tmp_path, moved)
    _fails(r, 'totals', 'an S3 totals line with no "nv10 programs" line after it')
    # one that does not parse
    r = _check(tmp_path, lines[:i + 1] + ['# run programs: nv10 programs: drawn p1 x'] +
               lines[i + 2:])
    _fails(r, 'totals', 'the "nv10 programs" line does not parse')


def test_totals_programs_capped_below_complete_equal(tmp_path):
    lines = _s3(_lines())
    i = [n for n, x in enumerate(lines) if x.startswith('# run programs')][0]
    # capped: the trace's 17 P1 draws may not exceed the line (the old rule: no line at all)
    low = lines[:i] + [_programs_line(p1=10, p35=1706792 + 912659)] + lines[i + 1:]
    r = _check(tmp_path, low)
    _only(r, 'totals', 'drawn p1: the trace 17, above the programs line 10')
    # complete: equal, program by program
    done = [x for x in lines[:-1] if not x.startswith('# run')] + [
        'X 16831572 destroy context 0']
    tot = _totals_line(_check(tmp_path, _s3(_lines()), totals=False), stage='S3', zero=17,
                       drop=0)
    r = _check(tmp_path, done + [tot, _programs_line(17, 0, 0, 31, 16, 1)])
    assert r['pass'] and r['tail'] == 'complete' and r['programs_line']['p35'] == 31
    r = _check(tmp_path, done + [tot, _programs_line(17, 0, 0, 30, 16, 2)])
    _fails(r, 'totals', 'drawn p35: the trace 31, the programs line 30')
    _fails(r, 'totals', 'drawn p2v: the trace 1, the programs line 2')
    assert r['checks']['totals']['failures'] == 2


@pytest.mark.parametrize('stage,text', [
    # S4 is known since the S4 stage (2026-12-23): S3's checker said "S2, S3 only" of it, and
    # S4's says this of the next stage
    ('(S5: the ratio lobe too)', 'the totals line names stage S5: this checker knows the acts '
                                 'of S2, S3, S4 only'),
    ('(classified)', 'the totals line names stage none'),
])
def test_totals_unknown_stage_fails(tmp_path, stage, text):
    r = _check(tmp_path, _s3(_lines(), stage=stage))
    _fails(r, 'totals', text)
    assert r['stage'] != 'S3'


@pytest.mark.parametrize('old,new,text', [
    ('falloff 912669, bump_l', 'falloff 912670, bump_l',
     'the totals line: kinds 4332148 + unclassified 0, not its 4332147 draws'),
    ('ignore 1706792)', 'ignore 1706791)', 'the totals line: variants 1706791, not its color '
                                           '1706792'),
    ('why: s2 4332147,', 'why: s2 4332146,', 'the totals line: reasons 4332146 + unclassified '
                                             '0, not its 4332147 draws'),
    ('dropped 1706792,', 'dropped 1706793,', "the totals line: S1's acts 4332148 + unclassified "
                                             "0 + programs 0, not its 4332147 draws"),
])
def test_totals_line_adds_up(tmp_path, base, old, new, text):
    # the old value: the run's line adds up, kind by kind, reason by reason and act by act
    t = base['totals']
    assert t['falloff'] + t['bump_l'] + t['spec'] + t['amb'] + t['color'] + t['unknown'] == \
        t['draws'] == t['why_s2'] == t['act_zero'] + t['act_drop'] == 4332147
    out = []
    for x in _lines():
        if x.startswith('# run totals'):
            assert x.count(old) == 1, old
            x = x.replace(old, new)
        out.append(x)
    _fails(_check(tmp_path, out), 'totals', text)


def test_report_names_the_stage_and_the_acts_by_kind(tmp_path, capsys):
    p = tmp_path / 's3.trace'
    p.write_text('\n'.join(_s3(_lines())) + '\n')
    assert C.main([str(p), '--totals', str(p)]) == 0
    out = capsys.readouterr().out
    assert 'acts by kind: bump_l p2 x16, bump_l p2v x1, color p35 x31, falloff p1 x17, spec ' \
           'zero x17\n' in out
    assert 'totals line stage: S3; programs line: drawn p1 912669, a 0, av 0, p35 1706792, ' \
           'p2 912668, p2v 1\n' in out
    assert C.main([TRACE, '--totals', TRACE]) == 0
    out = capsys.readouterr().out
    assert 'acts by kind: bump_l zero x17, color drop x31, falloff zero x17, spec zero x17\n' in out
    assert 'totals line stage: S2\n' in out


def test_s3_live_fixture_passes_every_check():
    # the final DLL (65630394, fork 7e8a6e2) under DOOM 3's demo1, cut by the reducer from its
    # 1000 MB trace (logs/integ/): every draw its program's, P4 S1's zero, every check passes
    r = C.check(TRACE_S3, totals=TRACE_S3)
    assert r['pass'], (r['failed'], [r['checks'][c]['examples'] for c in r['failed']])
    assert r['reduced'] and r['windows'] == 6 and r['tail'] == 'capped'
    assert r['header'] == {'exe': 'DOOM3.exe', 'mode': 'flat', 'cap_mb': 1000}
    assert r['records'] == {'X': 15, 'C': 808, 'S': 173, 'N': 87, 'K': 5, 'D': 278, 'T': 1}
    assert r['programs_drawn'] == {'P1 -': 19, 'P2 -': 19, 'P3/P5 ignore': 31, 'P4 -': 13}
    assert r['kinds'] == {'falloff': 19, 'bump_l': 19, 'color': 31, 'spec': 13}
    assert r['why'] == {'s2': 82} and r['soft'] == 0 and r['unclassified'] == 0
    # the new value: S3's programs; the old (S2's DLL, the S2 fixture): zero and drop only
    assert r['act'] == {'p1': 19, 'p2': 13, 'p2v': 6, 'p35': 31, 'zero': 13}
    assert r['act_by_kind'] == {'bump_l p2': 13, 'bump_l p2v': 6, 'color p35': 31,
                                'falloff p1': 19, 'spec zero': 13}
    s2 = C.check(TRACE, totals=TRACE)
    assert s2['act'] == {'zero': 51, 'drop': 31} and s2['stage'] == 'S2'
    # the whole run's lines: S3's, and its programs line after it
    assert r['stage'] == 'S3'
    assert r['programs_line'] == {'p1': 912387, 'a': 0, 'av': 0, 'p35': 1706233, 'p2': 804986,
                                  'p2v': 107401}
    t = r['totals']
    assert t['draws'] == 4330746 and t['falloff'] == t['bump_l'] == 912387
    assert t['spec'] == t['act_zero'] == 799739 and t['act_drop'] == 0
    assert t['color'] == t['ignore'] == 1706233 and t['amb'] == 0 and t['unknown'] == 0
    assert t['act_zero'] + sum(r['programs_line'].values()) == t['draws']
    # S2's run (S0e's): 2625355 drawn with source alpha 0 and 1706792 dropped
    assert s2['totals']['act_zero'] == 2625355 and s2['totals']['act_drop'] == 1706792
    assert r['never_seen'] == ['A', 'P3/P5 modulate', 'P3/P5 inverse']
    assert r['p2_primary_colour'] == {'0,0,0,1': 19}
    assert r['state_checked'] == {'falloff': 19, 'bump_l': 19, 'color': 31, 'spec': 13}


def test_s3_fixture_names_the_features_its_trace_ends_before():
    # a 1000 MB trace ends at view 131 of demo1; S0e's 4000 MB one reached the shadow draws
    # between two lists and the split draw (view 527): the S2 fixture keeps covering them
    lines = _lines(TRACE_S3)
    feats = [x for x in lines if x.startswith('# features')]
    gone = ('shadow_between', 'split')
    assert feats == ['# features: ' + ', '.join(f for f in R.FEATURES if f not in gone),
                     '# features not covered (the trace ends before them; --allow-missing): '
                     'shadow_between, split']
    assert [x for x in _lines() if x.startswith('# features')] == [
        '# features: ' + ', '.join(R.FEATURES)]
    progs = [x for x in lines if x.startswith('# run programs')]
    assert len(progs) == 1 and ': nv10 programs: drawn p1 912387, ' in progs[0]
    assert not any(x.startswith('# run programs') for x in _lines())


def test_last_totals_takes_the_programs_line_after_the_last_totals_line(tmp_path):
    p = tmp_path / 'retrogl.log'
    p.write_text('nv10 programs: early\nnv10 totals: one\nx\nnv10 programs: one\n'
                 'nv10 programs: later\n')
    assert C.last_totals(str(p)) == ('nv10 totals: one', 'nv10 programs: one')
    p.write_text('nv10 totals: one\nnv10 programs: one\nnv10 totals: two\n')
    assert C.last_totals(str(p)) == ('nv10 totals: two', None)
    p.write_text('nv10 programs: alone\n')
    assert C.last_totals(str(p)) == (None, None)


def test_reducer_refuses_an_unknown_allowed_feature(tmp_path, capsys):
    log = tmp_path / 'retrogl.log'
    log.write_text('nv10 totals: none\n')
    out = tmp_path / 'f.trace'
    assert R.main([TRACE, '--totals', str(log), '--out', str(out), '--allow-missing',
                   'split,shadows']) == 1
    assert '--allow-missing: not a feature: shadows' in capsys.readouterr().err
    assert not out.exists()


# ---- the blend and fog lights (design 2.8): the run drew neither, so these are synthetic ----

def test_blend_light_unit1_t_is_zero(tmp_path, base):
    assert base['nv0_kinds'] == {'shadow': 11} and base['blend_light_unit1_t'] == {}
    lines = _lines()
    i = _at(lines, 14462857)
    good = list(lines)
    good[i] = 'S 14462857 ' + BLEND_LIGHT_S
    r = _check(tmp_path, good)
    assert r['pass'] and r['nv0_kinds']['blend_light'] == 1
    assert r['blend_light_unit1_t'] == {'0,0,0,1': 1}
    bad = list(good)
    bad[i] = bad[i].replace('cur.tc1=0,0,0,1', 'cur.tc1=0,0.5,0,1')
    _fails(_check(tmp_path, bad), 'blendlight', 'blend light unit 1 current T 0.5, not 0')
    bad[i] = good[i].replace('depth=on,EQUAL,0', 'depth=on,LEQUAL,0')
    _fails(_check(tmp_path, bad), 'blendlight', 'blend light depth function LEQUAL, not EQUAL')
    bad[i] = good[i].replace(' u1.s=obj:-', ' u1.s=obj:- u1.t=obj:-')
    _fails(_check(tmp_path, bad), 'blendlight', 'blend light unit 1 texgen')
    # unit 0's projection: S, T, Q object-linear and nothing else (review mutant A31)
    bad[i] = good[i].replace(' u0.s=obj:-', ' u0.s=eye:-')
    _only(_check(tmp_path, bad), 'blendlight', "blend light unit 0 texgen [('q', 'obj'), "
                                               "('s', 'eye'), ('t', 'obj')], not S, T, Q")
    bad[i] = good[i].replace(' u0.q=obj:-', ' u0.r=obj:- u0.q=obj:-')
    _only(_check(tmp_path, bad), 'blendlight', "blend light unit 0 texgen [('q', 'obj'), "
                                               "('r', 'obj'), ('s', 'obj'), ('t', 'obj')], not")


def test_fog_light_depth_equal_or_the_caps(tmp_path, base):
    assert base['fog_light_depth'] == {}
    lines = _lines()
    i = _at(lines, 14462857)
    good = list(lines)
    good[i] = 'S 14462857 ' + FOG_LIGHT_S
    r = _check(tmp_path, good)
    assert r['pass'] and r['fog_light_depth'] == {'EQUAL': 1}
    caps = list(good)
    caps[i] = good[i].replace('depth=on,EQUAL,0', 'depth=on,LEQUAL,0')
    r = _check(tmp_path, caps)
    assert r['pass'] and r['fog_light_depth'] == {'LEQUAL': 1}
    bad = list(good)
    bad[i] = good[i].replace('depth=on,EQUAL,0', 'depth=on,ALWAYS,0')
    _fails(_check(tmp_path, bad), 'foglight', 'fog light depth function ALWAYS, not EQUAL')
    # unit 0's fog image: texgen S and T and nothing else (review mutant A32)
    bad[i] = good[i].replace(' u0.t=obj:-', ' u0.t=obj:- u0.r=obj:-')
    _only(_check(tmp_path, bad), 'foglight', "fog light unit 0 texgen [('r', 'obj'), "
                                             "('s', 'obj'), ('t', 'obj')], not S, T")


# ---- what names a light, and what is not judged (S0e review F2, F3) ------------------------
#
# A blend light and a fog light are named by the very state their rules judge (unit 1's
# texgen S, unit 0's Q, the fog blend). A light that lost part of it used to be named nothing
# and pass. Since the review, a draw with combiners off that writes colour with object- or
# eye-linear texgen and is neither light fails "lightlike". The run had none: its only such
# texgen is the reflection cube map's (refl), which stays unnamed.

LIGHTLIKE = [
    ('a blend light whose unit 1 lost texgen S (its T then 0.5)',
     BLEND_LIGHT_S.replace(' u1.s=obj:-', '').replace('cur.tc1=0,0,0,1', 'cur.tc1=0,0.5,0,1'),
     'unit 0 2d texgen q:obj s:obj t:obj, unit 1 2d texgen -, blend on,DST_COLOR,ZERO, '
     'depth on,EQUAL,0'),
    ('a blend light whose unit 0 lost texgen Q',
     BLEND_LIGHT_S.replace(' u0.q=obj:-', ''),
     'unit 0 2d texgen s:obj t:obj, unit 1 2d texgen s:obj, blend on,DST_COLOR,ZERO'),
    ('a blend light whose unit 0 lost all its texgen',
     BLEND_LIGHT_S.replace(' u0.s=obj:- u0.t=obj:- u0.q=obj:-', ''),
     'unit 0 2d texgen -, unit 1 2d texgen s:obj, blend on,DST_COLOR,ZERO'),
    ('a fog light with a texgen Q on unit 0',
     FOG_LIGHT_S.replace(' u0.t=obj:-', ' u0.t=obj:- u0.q=obj:-'),
     'unit 0 2d texgen q:obj s:obj t:obj, unit 1 2d texgen -, '
     'blend on,SRC_ALPHA,ONE_MINUS_SRC_ALPHA'),
    ('a fog light that lost its blend',
     FOG_LIGHT_S.replace('SRC_ALPHA,ONE_MINUS_SRC_ALPHA,SRC_ALPHA,ONE_MINUS_SRC_ALPHA',
                         'ONE,ONE,ONE,ONE'),
     'unit 0 2d texgen s:obj t:obj, unit 1 2d texgen -, blend on,ONE,ONE'),
    ('eye-linear texgen, blended ONE, ONE',
     FOG_LIGHT_S.replace('SRC_ALPHA,ONE_MINUS_SRC_ALPHA,SRC_ALPHA,ONE_MINUS_SRC_ALPHA',
                         'ONE,ONE,ONE,ONE').replace('obj:-', 'eye:-'),
     'unit 0 2d texgen s:eye t:eye, unit 1 2d texgen -, blend on,ONE,ONE'),
]


@pytest.mark.parametrize('what,state,text', LIGHTLIKE, ids=[x[0] for x in LIGHTLIKE])
def test_lightlike_reports_a_light_that_lost_the_state_naming_it(tmp_path, base, what, state,
                                                                 text):
    assert base['nv0_kinds'] == {'shadow': 11} and base['checks']['lightlike']['failures'] == 0
    lines = _lines()
    i = _at(lines, 14462857)
    bad = list(lines)
    bad[i] = 'S 14462857 ' + state
    r = _check(tmp_path, bad)
    # the old checker named it nothing and passed: nv0_kinds {'shadow': 11}, no failure
    assert r['nv0_kinds'] == {'shadow': 11, 'light_candidate': 1} != base['nv0_kinds']
    _only(r, 'lightlike', 'combiners off, colour mask rgba, ' + text)
    assert r['failed'] == ['lightlike']


def test_lightlike_leaves_the_runs_reflections_and_shadows_alone(tmp_path, base):
    # the cube map's reflection texgen is no light's; a shadow's colour mask is ----
    assert list(base['nv0_texgen']) == ['- | cube | r:refl s:refl t:refl | off |  | on,ONE,ONE '
                                        '| on,LEQUAL,0']
    assert 'refl' not in C.LINEAR_TEXGEN and C.LINEAR_TEXGEN == ('obj', 'eye')
    lines = _lines()
    i = _at(lines, 14462857)
    s = list(lines)
    s[i] = 'S 14462857 ' + FOG_LIGHT_S.replace('obj:-', 'sph').replace(
        'SRC_ALPHA,ONE_MINUS_SRC_ALPHA,SRC_ALPHA,ONE_MINUS_SRC_ALPHA', 'ONE,ONE,ONE,ONE')
    r = _check(tmp_path, s)
    assert r['pass'] and r['nv0_kinds'] == {'shadow': 11}
    # (window 5 starts here, so the checker knows no segment to judge a shadow's place by)
    s[i] = 'S 14462857 ' + SHADOW_S.replace(' u0=off,MODULATE', ' u0=2d,MODULATE u0.s=obj:-')
    r = _check(tmp_path, s)
    assert r['pass'] and r['nv0_kinds'] == {'shadow': 12}
    # a draw that writes no colour is never a light, texgen or not (a depth-only draw)
    s[i] = 'S 14462857 ' + FOG_LIGHT_S.replace('mask=rgba', 'mask=----')
    assert 'mask=----' in s[i] and 'u0.s=obj:-' in s[i]
    r = _check(tmp_path, s)
    assert r['pass'] and r['nv0_kinds'] == {'shadow': 11}


def test_lists_known_limit_a_translucent_list_drawn_equal_is_a_lights_list(tmp_path, base):
    # review F2: a list is named by its depth function alone, so view 664's translucent list
    # drawn with EQUAL is counted as a light's list under stencil ALWAYS and passes. The
    # evidence README states it: stencil ALWAYS holds in every list drawn with LEQUAL.
    assert base['lists'] == {'list ALWAYS': 1, 'list GEQUAL': 4, 'translucent ALWAYS': 2}
    lines = _lines()
    win = max(i for i, x in enumerate(lines) if x.startswith('# window'))
    n = 0
    for i in range(win, len(lines)):
        x = lines[i]
        if x.startswith('S ') and 'depth=on,LEQUAL,0' in x and 'mask=----' not in x \
                and 'u0=off' not in x:
            lines[i] = x.replace('depth=on,LEQUAL,0', 'depth=on,EQUAL,0')
            n += 1
    assert n >= 2
    r = _check(tmp_path, lines)
    assert r['pass']
    assert r['lists'] == {'list ALWAYS': 2, 'list GEQUAL': 4, 'translucent ALWAYS': 1}


# ---- the reducer ---------------------------------------------------------------------------

def _mini_trace(tmp_path, with_call):
    """a tiny full trace: a program call after the last N makes the next segments unusable"""
    lines = _lines()
    n = lines[_at(lines, 14238311)].split(' ', 2)[2]          # a real N body (scrubbed)
    recs = [lines[0], 'X 0 install context 0 advertised 1', 'X 1 context 0',
            'S 2 ' + SHADOW_S.replace('mask=----', 'mask=rgba'), 'N 3 ' + n]
    if with_call:
        recs.append('C 4 CombinerParameteriNV GL_NUM_GENERAL_COMBINERS_NV 1 err=GL_NO_ERROR '
                    'chg=0')
    else:
        recs.append('K 4 Clear 0x4000')
    recs += ['K 5 Clear 0x400', 'S 6 ' + SHADOW_S, 'D 7 ' + NV0_D % '----',
             'K 8 Clear 0x500', 'S 9 ' + SHADOW_S.replace('mask=----', 'mask=rgba'),
             'D 10 ' + NV0_D % 'rgba', 'K 11 Clear 0x400', 'D 12 ' + NV0_D % 'rgba',
             'T 13 truncated: RETROGL_NV10_TRACE_MB=1 reached, nothing after this line is traced']
    p = tmp_path / ('mini_%d.trace' % with_call)
    p.write_text('\n'.join(recs) + '\n')
    return str(p)


def test_reducer_gap_rule_and_refusal(tmp_path):
    head, segs, last, md5, size = R.survey(_mini_trace(tmp_path, False))
    assert [(s.kind, s.seq, s.gap) for s in segs] == [('light', 5, False), ('view', 8, False)]
    assert len(R.candidates(segs)) >= 2
    head, segs, last, md5, size = R.survey(_mini_trace(tmp_path, True))
    assert [(s.kind, s.seq, s.gap) for s in segs] == [('light', 5, True), ('view', 8, True)]
    assert R.candidates(segs) == []
    # features missing: rejected, nothing written
    log = tmp_path / 'retrogl.log'
    log.write_text('nv10 totals: none\n')
    out = tmp_path / 'out.trace'
    assert R.main([_mini_trace(tmp_path, False), '--totals', str(log), '--out', str(out)]) == 1
    assert not out.exists() and not os.path.exists(str(out) + '.tmp')


def test_reducer_writes_s3s_programs_line(tmp_path):
    # S3: the checker needs the programs line beside an S3 totals line, so the reducer copies
    # it into the fixture; the old reducer kept the totals line alone, and its fixture failed
    tot = _totals_line({'draws_nv1': 0, 'kinds': {}, 'color_variants': {}, 'why': {}, 'act': {},
                        'unclassified': 0, 'soft': 0}, stage='S3')
    tot = tot.replace('# run totals: ', 'rgl: ')
    prog = _programs_line(0, 0, 0, 0, 0, 0, tag='rgl')
    log = tmp_path / 'retrogl.log'
    log.write_text('%s\n%s\n' % (tot, prog))
    out = tmp_path / 'out.trace'
    every = ','.join(R.FEATURES)
    assert R.main([_mini_trace(tmp_path, False), '--totals', str(log), '--out', str(out),
                   '--allow-missing', every]) == 0
    lines = out.read_text().split('\n')
    i = [n for n, x in enumerate(lines) if x.startswith('# run totals')]
    assert len(i) == 1 and lines[i[0] + 1] == (
        "# run programs (the line after it in the run's retrogl.log): " + prog)
    r = C.check(str(out), totals=str(out))
    assert r['pass'] and r['stage'] == 'S3' and r['programs_line']['p1'] == 0
    # the features the mini trace lacks, allowed and named (the old reducer refused it)
    rest = [f for f in R.FEATURES if f not in ('view', 'light')]
    assert [x for x in lines if x.startswith('# features')] == [
        '# features: view, light',
        '# features not covered (the trace ends before them; --allow-missing): '
        + ', '.join(rest)]
    # without it, the S3 totals line alone: rejected, nothing written
    log.write_text('%s\n' % tot)
    out.unlink()
    assert R.main([_mini_trace(tmp_path, False), '--totals', str(log), '--out', str(out),
                   '--allow-missing', every]) == 1
    assert not out.exists() and not os.path.exists(str(out) + '.tmp')


# ---- the harness: a run changes only a tree its own copy step made (S0e review F5) ---------
#
# A run copies the ICD and the recorder into the tree (the mesa arm deletes them) and mounts
# the tree read-write into a root container. The old guard refused only /mnt and /run/user, so
# any other tree it was given was changed. These run the harness's refusals only: none of
# them reaches Docker, Wine or the recorder's build.

HARNESS = os.path.join(TOOLS, 'nv10s0e_d3wine.sh')
STAGED_EXE = '/mnt/retro-share/Files/Games-Library/Doom3/DOOM3.exe'
# the DOOM3.exe builds the harness takes (= test_doom3_staging's two official md5s)
D3_EXES = {'7cd77c22b38c223ef1047083e374875a': '1.3',     # the library's until 2026-12-23
           'aeb70394c2fb93a8d16b727c66fcaf38': '1.3.1'}   # the library's since (a748a8b3)
STAND_IN_KEY = b'a stand-in, not a key\n'
NOT_KNOWN = 'is not a DOOM 3 exe this harness knows (md5 %s;'


def _harness(*args, script=HARNESS, env=None):
    p = subprocess.run(['bash', script] + [str(a) for a in args], capture_output=True,
                       text=True, timeout=300, env=env)
    return p.returncode, p.stdout + p.stderr


def _md5(data):
    return hashlib.md5(data).hexdigest()


def _harness_rows(text):
    return dict(re.findall(r'^ +([0-9a-f]{32})\) echo ([0-9.]+);;$', text, re.M))


def _harness_taking(tmp_path, version, stand_in):
    """a copy of the harness whose row for that version names the stand-in exe's md5 (the
    other row as it is): what a run on a kept 1.3 tree meets, with no 1.3 exe on the host"""
    with open(HARNESS) as f:
        text = f.read()
    row = [m for m, v in _harness_rows(text).items() if v == version]
    assert len(row) == 1, version
    new = text.replace('    %s) echo %s;;' % (row[0], version),
                       '    %s) echo %s;;' % (_md5(stand_in), version))
    assert new.count(_md5(stand_in)) == 1 and _harness_rows(new)[_md5(stand_in)] == version
    d = tmp_path / ('harness_' + version) / 'tools'
    d.mkdir(parents=True)
    script = d / 'nv10s0e_d3wine.sh'
    script.write_text(new)
    return str(script)


def _tree(root, exe=b'MZ not DOOM 3\n'):
    """a stand-in game tree: the names a copy takes, none of the game's files and no key"""
    root = str(root)
    os.makedirs(os.path.join(root, 'base'))
    for name, data in (('DOOM3.exe', exe), ('version.inf', b'v\n'),
                       ('base/doomkey', STAND_IN_KEY), ('base/pak000.pk4', b'PK stand-in\n')):
        with open(os.path.join(root, name), 'wb') as f:
            f.write(data)
    return root


def _files(root):
    out = {}
    for d, _, fs in os.walk(root):
        for name in fs:
            p = os.path.join(d, name)
            with open(p, 'rb') as f:
                out[os.path.relpath(p, root)] = f.read()
    return out


def test_harness_refuses_a_tree_its_copy_step_did_not_make(tmp_path):
    work = tmp_path / 'work'
    real = os.path.realpath(str(work))
    inside = _tree(work / 'd3')
    outside = _tree(tmp_path / 'elsewhere')
    icd = tmp_path / 'icd.dll'
    icd.write_bytes(b'MZ not an ICD\n')
    # the old guard refused only these two places, so both trees passed it
    assert not any(t.startswith(('/mnt/', '/run/user/')) for t in (inside, outside))
    before = {t: _files(t) for t in (inside, outside)}
    for args in ((icd, outside, work, 7), ('check', outside, work)):
        rc, out = _harness(*args)
        assert rc == 2 and 'is not inside the workdir %s' % real in out, out
    os.symlink(outside, str(work / 'link'))                 # a link into the workdir
    rc, out = _harness(icd, work / 'link', work, 7)
    assert rc == 2 and 'is not inside the workdir' in out, out
    rc, out = _harness(icd, inside, work, 7)
    assert rc == 2 and 'has no NV10S0E_TREE marker' in out, out
    marker = os.path.join(inside, 'NV10S0E_TREE')
    with open(marker, 'w') as f:                            # another workdir's copy
        f.write('nv10s0e copy for workdir %s\n' % os.path.realpath(str(tmp_path)))
    rc, out = _harness(icd, inside, work, 7)
    assert rc == 2 and 'was not written for the workdir %s' % real in out, out
    with open(marker, 'w') as f:
        f.write('nv10s0e copy for workdir %s\n' % real)
    # past the place and the marker: refused at the exe's md5, still before anything is written
    for args in ((icd, inside, work, 7), ('check', inside, work)):
        rc, out = _harness(*args)
        assert rc == 2 and NOT_KNOWN % _md5(b'MZ not DOOM 3\n') in out, out
    os.remove(marker)
    assert {t: _files(t) for t in (inside, outside)} == before
    assert sorted(os.listdir(str(work))) == ['d3', 'link']   # no run7/, no rec/


def test_harness_copy_refuses_before_it_writes(tmp_path):
    src = _tree(tmp_path / 'src')                   # its exe is neither 1.3 nor 1.3.1
    rc, out = _harness('copy', tmp_path / 'w1', src)
    assert rc == 2 and NOT_KNOWN % _md5(b'MZ not DOOM 3\n') in out, out
    for m, v in D3_EXES.items():                    # the refusal names what it takes
        assert "%s's %s" % (v, m) in out, out
    assert os.listdir(str(tmp_path / 'w1')) == []
    mine = tmp_path / 'w2' / 'd3'
    mine.mkdir(parents=True)
    (mine / 'mine').write_text('another copy\n')
    rc, out = _harness('copy', tmp_path / 'w2', src)
    assert rc == 2 and '%s exists' % os.path.realpath(str(mine)) in out, out
    assert os.listdir(str(mine)) == ['mine']


def test_harness_copy_makes_the_tree_a_run_accepts(tmp_path):
    if not os.path.isfile(STAGED_EXE):
        pytest.skip('%s is not readable here (share not mounted): the copy step is NOT '
                    'checked' % STAGED_EXE)
    with open(STAGED_EXE, 'rb') as f:
        exe = f.read()
    md5 = _md5(exe)
    assert md5 in D3_EXES, 'the library holds a DOOM3.exe the harness does not take'
    ver = D3_EXES[md5]
    src = _tree(tmp_path / 'src', exe)          # the staged exe; stand-ins for the rest
    work = tmp_path / 'work'
    rc, out = _harness('copy', work, src)
    assert rc == 0 and 'copied 4 files' in out, out
    assert out.rstrip().endswith("DOOM3.exe is DOOM 3 %s's" % ver), out
    d3 = str(work / 'd3')
    got = _files(d3)
    marker = got.pop('NV10S0E_TREE').decode().splitlines()
    assert got == _files(src)
    assert marker[0] == 'nv10s0e copy for workdir %s' % os.path.realpath(str(work))
    sums = (work / 'tree_md5.txt').read_text()
    assert '%s   DOOM3.exe (equal to the source; DOOM 3 %s)\n' % (md5, ver) in sums
    assert '%s   DOOM3.exe (equal to the source)\n' % md5 not in sums   # old: no version
    assert '(not recorded)                     base/doomkey (equal to the source)' in sums
    assert hashlib.md5(STAND_IN_KEY).hexdigest() not in sums
    rc, out = _harness('check', d3, work)
    assert rc == 0 and 'is a checked copy for the workdir' in out, out
    assert out.rstrip().endswith('(DOOM 3 %s)' % ver), out
    rc, out = _harness('copy', work, src)                   # never over a copy
    assert rc == 2 and 'exists' in out, out
    if os.geteuid() == 0:
        return                                              # root reads a mode-0 file
    pak = os.path.join(src, 'base', 'pak000.pk4')
    os.chmod(pak, 0)
    try:
        rc, out = _harness('copy', tmp_path / 'w3', src)
    finally:
        os.chmod(pak, 0o644)
    assert rc == 1 and 'COPY FAILED: base/pak000.pk4 could not be copied' in out, out
    assert os.listdir(str(tmp_path / 'w3')) == []           # the partial copy is gone


def test_harness_knows_the_two_builds_nvxref_knows():
    with open(HARNESS) as f:
        text = f.read()
    assert _harness_rows(text) == D3_EXES
    N = _load('nvxref_for_the_harness', 'nvxref.py')
    assert {m: k['version'] for m, k in N.KNOWN_EXES.items()} == D3_EXES
    # the header's EXES table names both builds, and the run log names the version
    for m, v in D3_EXES.items():
        assert re.search(r'^#\s+%s\s+%s\s' % (re.escape(v), m), text, re.M), v
    assert 'echo "DOOM3.exe $(md5sum < "$TREE/DOOM3.exe" | cut -c1-32) (DOOM 3 $VER)"' in text
    # old value: one md5 (1.3's), pinned in a variable the copy and check compared against
    assert 'EXE_MD5=' not in text and 'staged 1.3 exe' not in text


def test_harness_takes_either_build_and_records_which(tmp_path):
    for ver in sorted(set(D3_EXES.values())):
        stand_in = b'MZ a stand-in for DOOM 3 %s\n' % ver.encode()
        script = _harness_taking(tmp_path, ver, stand_in)
        src = _tree(tmp_path / ('src_' + ver), stand_in)
        # old value: the harness as committed refuses the stand-in (its md5 is no build's)
        rc, out = _harness('copy', tmp_path / ('plain_' + ver), src)
        assert rc == 2 and NOT_KNOWN % _md5(stand_in) in out, out
        work = tmp_path / ('work_' + ver)
        rc, out = _harness('copy', work, src, script=script)
        assert rc == 0 and out.rstrip().endswith("DOOM3.exe is DOOM 3 %s's" % ver), out
        sums = (work / 'tree_md5.txt').read_text()
        assert '%s   DOOM3.exe (equal to the source; DOOM 3 %s)\n' % (_md5(stand_in), ver) \
            in sums
        rc, out = _harness('check', work / 'd3', work, script=script)
        assert rc == 0 and out.rstrip().endswith('(DOOM 3 %s)' % ver), out
        # the other build's row still takes only its own md5: a third exe is refused
        other = _tree(tmp_path / ('third_' + ver), b'MZ a third exe\n')
        rc, out = _harness('copy', tmp_path / ('w3_' + ver), other, script=script)
        assert rc == 2 and NOT_KNOWN % _md5(b'MZ a third exe\n') in out, out
        assert os.listdir(str(tmp_path / ('w3_' + ver))) == []


def test_harness_refuses_an_exe_that_changes_while_it_is_copied(tmp_path):
    stand_in = b'MZ a stand-in for DOOM 3 1.3\n'
    script = _harness_taking(tmp_path, '1.3', stand_in)
    src = _tree(tmp_path / 'src', stand_in)
    shim = tmp_path / 'bin'
    shim.mkdir()
    (shim / 'cp').write_text('#!/bin/sh\n'      # a cp that changes DOOM3.exe as it copies it
                             'case "$1" in */DOOM3.exe) printf x >> "$1";; esac\n'
                             'exec /bin/cp "$@"\n')
    os.chmod(str(shim / 'cp'), 0o755)
    env = dict(os.environ, PATH='%s:%s' % (shim, os.environ.get('PATH', '/usr/bin:/bin')))
    work = tmp_path / 'work'
    rc, out = _harness('copy', work, src, script=script, env=env)
    assert rc == 1, out
    assert "COPY FAILED: DOOM3.exe changed while it was copied (it is not DOOM 3 1.3's now)" \
        in out, out
    assert os.listdir(str(work)) == []                      # the partial copy is gone
    # the source and its copy were equal (both changed), so the md5 compare alone passed it
    with open(os.path.join(src, 'DOOM3.exe'), 'rb') as f:
        assert f.read() == stand_in + b'x'


# ---- provenance and the evidence (S0e review F3, F4, F6) -----------------------------------

S0E = os.path.join(REPO, 'voodoo-cleanroom', 'vcr-kmd', 'evidence', 'perf_1222', 'icdnv10s2',
                   'logs', 's0e')


def test_s0e_tools_say_they_are_our_own_mit_code():
    # review F6: the checker and the reducer carried no provenance line (the harness did)
    for fn in ('nv10_trace_check.py', 'nv10_trace_reduce.py', 'nv10s0e_d3wine.sh'):
        with open(os.path.join(TOOLS, fn)) as f:
            text = f.read()
        assert 'Our own code (MIT, as the ICD).' in text, fn
        assert 'GPL' not in text and 'General Public' not in text, fn
    for mod in (C, R):
        assert mod.__doc__.rstrip().endswith('Our own code (MIT, as the ICD).')


def test_s0e_readme_says_what_is_judged_and_where_the_scratch_lived():
    p = os.path.join(S0E, 'README.md')
    if not os.path.isfile(p):
        pytest.skip('%s absent: NOT checked' % p)
    with open(p) as f:
        flat = ' '.join(f.read().split())
    # review F3: the README listed cull among the judged fields, and nothing reads it
    assert 'stencil, cull, units' not in flat
    assert 'cull' in C.S_KEYS and not any('cull' in keys for keys in C.SIG_KEYS.values())
    assert 'Not judged: the cull state' in flat
    # review F2: a list is named by its depth function, a light by the state its rules judge
    assert 'stencil is `ALWAYS` in every one,' not in flat
    assert 'in every list drawn with `LEQUAL`' in flat and 'lightlike' in flat
    # review F4: the game copy, key file included, and the traces sat outside the scratch folder
    assert 'They were copied to a local folder after a free-space check' not in flat
    for where in ('/home/voidsstr/.cache/nv10s2-s0e/d3', '/home/voidsstr/.cache/nv10s2-s0e/work',
                  '/tmp/claude-1000/s/853737761776/scratchpad/nv10s2/s0e'):
        assert where in flat, where
    assert 'the key file `base/doomkey`' in flat


def test_s0e_evidence_folder_holds_what_its_md5sums_say():
    sums = os.path.join(S0E, 'MD5SUMS')
    if not os.path.isfile(sums):
        pytest.skip('%s absent: NOT checked' % sums)
    names = []
    with open(sums) as f:
        for line in f.read().splitlines():
            md5, name = line.split(None, 1)
            name = name.strip()
            names.append(name)
            with open(os.path.join(S0E, name), 'rb') as g:
                assert hashlib.md5(g.read()).hexdigest() == md5, name
    assert len(names) == len(set(names)) and 'README.md' in names and 'mutation.log' in names
    assert sorted(names) == sorted(set(os.listdir(S0E)) - {'MD5SUMS'})


# the live proof on DOOM 3 1.3.1 (2026-12-23): S4's reviewed DLL 26623b36 under this harness
D3131 = os.path.join(REPO, 'voodoo-cleanroom', 'vcr-kmd', 'evidence', 'perf_1223',
                     'icdnv10d3131')


def test_d3131_evidence_folder_holds_what_its_md5sums_say():
    sums = os.path.join(D3131, 'MD5SUMS')
    if not os.path.isfile(sums):
        pytest.skip('%s absent: NOT checked' % sums)
    names = []
    with open(sums) as f:
        for line in f.read().splitlines():
            if not line.strip() or line.startswith('#'):
                continue
            md5, name = line.split(None, 1)
            name = name.strip()
            names.append(name)
            with open(os.path.join(D3131, name), 'rb') as g:
                assert hashlib.md5(g.read()).hexdigest() == md5, name
    have = sorted(os.path.relpath(os.path.join(d, n), D3131)
                  for d, dirs, fs in os.walk(D3131)
                  if '__pycache__' not in d.split(os.sep) for n in fs)
    assert len(names) == len(set(names)) and 'README.md' in names
    assert sorted(names) == sorted(set(have) - {'MD5SUMS'})
    # nothing of the game, the DLLs or the raw traces was kept
    for name in have:
        assert not name.lower().endswith(('.dll', '.exe', '.trace', '.tga', '.dmp', '.pk4')), name
        assert 'doomkey' not in os.path.basename(name).lower(), name


def test_d3131_evidence_records_the_build_each_step_ran_on():
    log = os.path.join(D3131, 'logs')
    if not os.path.isdir(log):
        pytest.skip('%s absent: NOT checked' % log)
    with open(os.path.join(log, 'copy', 'tree_md5.txt')) as f:
        tree = f.read()
    assert ('aeb70394c2fb93a8d16b727c66fcaf38   DOOM3.exe (equal to the source; DOOM 3 1.3.1)'
            in tree.splitlines())
    for run in ('run131', 'run132'):
        with open(os.path.join(log, 'd3', run + '_run.txt')) as f:
            text = f.read()
        assert 'DOOM3.exe aeb70394c2fb93a8d16b727c66fcaf38 (DOOM 3 1.3.1)' in text.splitlines()
        assert 'opengl32.dll in the tree 26623b36a70aae11c9b9b8530ebeac0d' in text.splitlines()
        assert 'doom3: exited rc=0 after' in text
        with open(os.path.join(log, 'd3', run + '_check.txt')) as f:
            assert 'RESULT: PASS' in f.read().splitlines(), run
        with open(os.path.join(log, 'd3', run + '_check.json')) as f:
            d = json.load(f)
        assert d['pass'] is True and d['failed'] == [] and d['stage'] == 'S4', run
    with open(os.path.join(log, 'nvxref', 'check_131.txt')) as f:
        text = f.read()
    assert '  build: DOOM 3 1.3.1 (KNOWN_EXES' in text
    assert 'fixture matches: ' in text and 'this exe is DOOM 3 1.3.1' in text


# ---- S4 (2026-12-23): P4 with the flat mode's lobe -----------------------------------------
#
# S4's DLL (md5 2f1a1a9c..., fork 97ad2f9) draws P4 in the flat mode with a program of its own
# (fxnvspec.h): a spec draw's act is p4 in d3 state 10 (FXD3S_NV_SPEC), its totals line names
# stage S4 and is followed by the programs line and an "nv10 p4" line. _s4 is the S2 fixture as
# that DLL records it (S3's acts, and p4 for every spec draw).

S4_TOTALS = ("(S4: P1, P2, A, P3/P5 and, in the flat mode, P4 drawn by programs of their own - "
             "the next two lines; unknown programs, and P4 in the other modes, by S1's rule)")
SPEC_N = 800017            # the S2 fixture's run: 4332147 draws - the programs line's 3532130
SPEC_SEQ = 14238370        # a spec draw of the S2 fixture (window 4)


def _p4_line(p4=SPEC_N, tag='# run p4'):
    return ("%s: nv10 p4: drawn %d (the flat mode's true lobe); texture setups %d; lobe tables "
            "made 1; lobe downloads into TMU0 1 (the first, and each after an eviction); setups "
            "that left it outside TMU0 0 (must be 0); render starts %d, of those at the table's "
            "zero corner (source alpha 0): unit 1 not the normalisation cube 0, fewer than 3 "
            "coordinates 0, no table 0; render starts with no TMU0 scale 0 (synthetic)"
            % (tag, p4, p4, p4))


def _s4(lines, p4line=True, programs=True, stage=S4_TOTALS, mode='flat', spec=('p4', 10)):
    """S3's records (_s3) with every spec draw P4's lobe (act p4, d3 10), the totals line S4's
    (nothing drawn with source alpha 0 any more), the programs line and the p4 line after it;
    mode replaces the flat mode in the header and the totals line"""
    out = []
    for x in _s3(lines, programs=programs, stage=stage):
        if x.startswith('D ') and ' nv=1 ' in x and ' kind=spec ' in x:
            assert ' act=zero ' in x and ' d3=5 ' in x
            x = x.replace(' act=zero ', ' act=%s ' % spec[0]).replace(' d3=5 ', ' d3=%d ' % spec[1])
        elif x.startswith('# run totals'):
            assert x.count('alpha 0 800017, dropped 0,') == 1
            if spec[0] == 'p4':
                x = x.replace('alpha 0 800017, dropped 0,', 'alpha 0 0, dropped 0,')
            x = x.replace('RETROGL_NV10=flat ', 'RETROGL_NV10=%s ' % mode)
        elif x.startswith('# retrogl nv10 trace v1'):
            x = x.replace(', RETROGL_NV10=flat,', ', RETROGL_NV10=%s,' % mode)
        out.append(x)
        if x.startswith('# run programs') and p4line:
            out.append(_p4_line(SPEC_N if spec[0] == 'p4' else 0))
    if p4line and not programs:
        i = [n for n, x in enumerate(out) if x.startswith('# run totals')][0]
        out.insert(i + 1, _p4_line(SPEC_N if spec[0] == 'p4' else 0))
    return out


def test_s4_p4_passes_on_spec_in_the_flat_mode(tmp_path):
    r = _check(tmp_path, _s4(_lines()))
    assert r['pass'], (r['failed'], [r['checks'][c]['examples'] for c in r['failed']])
    # the new value: P4 by its lobe, every other kind by S3's program
    assert r['act'] == {'p1': 17, 'p2': 16, 'p2v': 1, 'p35': 31, 'p4': 17}
    assert r['act_by_kind'] == {'bump_l p2': 16, 'bump_l p2v': 1, 'color p35': 31,
                                'falloff p1': 17, 'spec p4': 17}
    assert r['stage'] == 'S4' and r['p4_line'] == SPEC_N
    assert r['totals']['act_zero'] == 0 and r['totals']['spec'] == SPEC_N
    # the old value: S3's DLL drew the same draws by S1's zero, and its line has no p4 line
    s3 = _check(tmp_path, _s3(_lines()))
    assert s3['pass'] and s3['act_by_kind']['spec zero'] == 17 and s3['p4_line'] is None
    assert s3['stage'] == 'S3' and s3['totals']['act_zero'] == SPEC_N
    for k in ('kinds', 'why', 'programs_drawn', 'state_checked', 'lists'):
        assert r[k] == s3[k], k
    # the tables S4 added
    assert C.PROGRAM_ACTS['p4'] == 'spec' and C.D3_OF_ACT['p4'] == 10 and C.P4_MODE == 'flat'
    assert C.STAGE_ACTS['S4'] == C.STAGE_ACTS['S3'] + ('p4',) and 'p4' not in C.STAGE_ACTS['S3']


@pytest.mark.parametrize('old,new,text', [
    (' kind=spec ', ' kind=falloff ', 'act=p4 (the spec program) for kind falloff'),
    (' d3=10 ', ' d3=5 ', 'act=p4 with d3=5, not 10'),
])
def test_s4_kinds_p4_only_on_spec_in_its_state(tmp_path, old, new, text):
    lines = _s4(_lines())
    r = _check(tmp_path, _sub(lines, SPEC_SEQ, old, new), totals=False)
    assert text in ' '.join(r['checks']['kinds']['examples']), r['checks']['kinds']
    # the old value: the same draw as S4 records it passes
    assert _check(tmp_path, lines, totals=False)['pass']


def test_s4_p4_only_in_the_flat_mode(tmp_path):
    # ratio, fold and nospec keep S1's rule for P4 in S4 (fxnvdraw.c fxnvHwState): a p4 act
    # there is a DLL that drew the lobe in the wrong mode
    r = _check(tmp_path, _s4(_lines(), mode='ratio'), totals=False)
    _only(r, 'kinds', 'act=p4 in the ratio mode: S4 draws P4 with its lobe in the flat mode '
                      'only', n=17)
    # the old value: the flat mode's p4
    assert _check(tmp_path, _s4(_lines()), totals=False)['pass']
    # and in ratio, P4 by S1's zero passes under an S4 line
    r = _check(tmp_path, _s4(_lines(), mode='ratio', spec=('zero', 5)))
    assert r['pass'] and r['act_by_kind']['spec zero'] == 17 and r['stage'] == 'S4'


def test_s4_flat_spec_by_s1s_rule_fails(tmp_path):
    # S4's flat mode draws every spec draw the lobe takes (why s2, alpha only) with it: one
    # left to S1's zero is a draw the lobe never reached
    lines = _s4(_lines())
    one = _sub(_sub(lines, SPEC_SEQ, ' act=p4 ', ' act=zero '), SPEC_SEQ, ' d3=10 ', ' d3=5 ')
    p4 = [n for n, x in enumerate(one) if x.startswith('# run p4')][0]
    one[p4] = _p4_line(SPEC_N - 1)
    one = [x.replace('alpha 0 0, dropped 0,', 'alpha 0 1, dropped 0,')
           if x.startswith('# run totals') else x for x in one]
    r = _check(tmp_path, one)
    _only(r, 'kinds', "a spec draw (why s2, alpha only) drawn by S1's rule under an S4 totals "
                      "line in the flat mode: S4 draws it with the lobe (p4)")
    assert r['checks']['totals']['failures'] == 0
    # the old value: under S3's line every spec draw is S1's zero, and passes
    assert _check(tmp_path, _s3(_lines()))['pass']
    # a spec draw that writes colour is S1's drop in every stage, and state fails its mask,
    # not this rule
    assert C.check(TRACE, totals=None)['act_by_kind']['spec zero'] == 17


def test_totals_s4_line_needs_its_p4_line(tmp_path):
    r = _check(tmp_path, _s4(_lines(), p4line=False))
    _fails(r, 'totals', 'an S4 totals line with no "nv10 p4" line after it')
    _fails(r, 'totals', "the totals line: S1's acts 0 + unclassified 0 + programs 3532130, not "
                        "its 4332147 draws")
    assert r['checks']['totals']['failures'] == 2 and r['p4_line'] is None
    # and its programs line
    r = _check(tmp_path, _s4(_lines(), programs=False))
    _fails(r, 'totals', 'an S4 totals line with no "nv10 programs" line after it')
    # a p4 line BEFORE the last totals line is an earlier destroy's
    lines = _s4(_lines())
    i = [n for n, x in enumerate(lines) if x.startswith('# run totals')][0]
    assert lines[i + 2].startswith('# run p4')
    moved = lines[:i] + [lines[i + 2]] + lines[i:i + 2] + lines[i + 3:]
    r = _check(tmp_path, moved)
    _fails(r, 'totals', 'an S4 totals line with no "nv10 p4" line after it')
    # one that does not parse
    r = _check(tmp_path, lines[:i + 2] + ['# run p4: nv10 p4: drawn x'] + lines[i + 3:])
    _fails(r, 'totals', 'the "nv10 p4" line does not parse')
    # the old value: S3's line has no p4 line, and one after it is a log from two DLLs
    assert _check(tmp_path, _s3(_lines()))['pass']
    s3 = _s3(_lines())
    j = [n for n, x in enumerate(s3) if x.startswith('# run programs')][0]
    r = _check(tmp_path, s3[:j + 1] + [_p4_line(0)] + s3[j + 1:])
    _only(r, 'totals', 'an "nv10 p4" line after an S3 totals line')
    # p4 in the trace under S3's line: S3 draws no lobe
    r = _check(tmp_path, _s4(_lines(), stage=S3_TOTALS, p4line=False))
    _fails(r, 'totals', "act=p4 in 17 draw(s) of the trace, and the totals line is S3's, which "
                        "draws no program of that kind")


def test_totals_p4_capped_below_complete_equal(tmp_path):
    lines = _s4(_lines())
    i = [n for n, x in enumerate(lines) if x.startswith('# run p4')][0]
    # capped: the trace's 17 P4 draws may not exceed the line
    low = list(lines)
    low[i] = _p4_line(10)
    low = [x.replace('alpha 0 0, dropped 0,', 'alpha 0 %d, dropped 0,' % (SPEC_N - 10))
           if x.startswith('# run totals') else x for x in low]
    r = _check(tmp_path, low)
    _only(r, 'totals', 'drawn p4: the trace 17, above the p4 line 10')
    # complete: equal
    done = [x for x in lines[:-1] if not x.startswith('# run')] + [
        'X 16831572 destroy context 0']
    tot = _totals_line(_check(tmp_path, _s4(_lines()), totals=False), stage='S4', zero=0,
                       drop=0)
    prog = _programs_line(17, 0, 0, 31, 16, 1)
    r = _check(tmp_path, done + [tot, prog, _p4_line(17)])
    assert r['pass'] and r['tail'] == 'complete' and r['p4_line'] == 17
    r = _check(tmp_path, done + [tot, prog, _p4_line(16)])
    _fails(r, 'totals', 'drawn p4: the trace 17, the p4 line 16')
    _fails(r, 'totals', "the totals line: S1's acts 0 + unclassified 0 + programs 81, not its 82 "
                        "draws")
    assert r['checks']['totals']['failures'] == 2
    # the old value (S3's line over the same trace): its p4 acts are a stage that draws no lobe
    r = _check(tmp_path, done + [tot.replace('(S4: ', '(S3: '), prog])
    _fails(r, 'totals', "act=p4 in 17 draw(s) of the trace, and the totals line is S3's")


def test_last_lines_takes_the_p4_line_after_the_last_totals_line(tmp_path):
    p = tmp_path / 'retrogl.log'
    p.write_text('nv10 p4: early\nnv10 totals: one\nnv10 programs: one\nnv10 p4: one\n'
                 'nv10 p4: later\n')
    assert C.last_lines(str(p)) == ('nv10 totals: one', 'nv10 programs: one', 'nv10 p4: one')
    # last_totals, the old two lines, unchanged
    assert C.last_totals(str(p)) == ('nv10 totals: one', 'nv10 programs: one')
    p.write_text('nv10 totals: one\nnv10 programs: one\nnv10 p4: one\nnv10 totals: two\n')
    assert C.last_lines(str(p)) == ('nv10 totals: two', None, None)


def test_report_names_the_p4_line(tmp_path, capsys):
    p = tmp_path / 's4.trace'
    p.write_text('\n'.join(_s4(_lines())) + '\n')
    assert C.main([str(p), '--totals', str(p)]) == 0
    out = capsys.readouterr().out
    assert 'acts by kind: bump_l p2 x16, bump_l p2v x1, color p35 x31, falloff p1 x17, spec ' \
           'p4 x17\n' in out
    assert 'totals line stage: S4; programs line: drawn p1 912669, a 0, av 0, p35 1706792, ' \
           'p2 912668, p2v 1; p4 line: drawn %d\n' % SPEC_N in out
    # the old report (S3): no p4 line
    p.write_text('\n'.join(_s3(_lines())) + '\n')
    assert C.main([str(p), '--totals', str(p)]) == 0
    assert 'p2 912668, p2v 1\n' in capsys.readouterr().out


def test_reducer_writes_s4s_p4_line(tmp_path):
    # S4: the checker needs the p4 line beside an S4 totals line, so the reducer copies it
    # after the programs line; the old reducer dropped it, and its fixture failed
    tot = _totals_line({'draws_nv1': 0, 'kinds': {}, 'color_variants': {}, 'why': {}, 'act': {},
                        'unclassified': 0, 'soft': 0}, stage='S4')
    tot = tot.replace('# run totals: ', 'rgl: ')
    prog = _programs_line(0, 0, 0, 0, 0, 0, tag='rgl')
    p4 = _p4_line(0, tag='rgl')
    log = tmp_path / 'retrogl.log'
    log.write_text('%s\n%s\n%s\n' % (tot, prog, p4))
    out = tmp_path / 'out.trace'
    every = ','.join(R.FEATURES)
    assert R.main([_mini_trace(tmp_path, False), '--totals', str(log), '--out', str(out),
                   '--allow-missing', every]) == 0
    lines = out.read_text().split('\n')
    i = [n for n, x in enumerate(lines) if x.startswith('# run totals')]
    assert len(i) == 1 and lines[i[0] + 2] == (
        "# run p4 (the line after the programs line in the run's retrogl.log): " + p4)
    r = C.check(str(out), totals=str(out))
    assert r['pass'] and r['stage'] == 'S4' and r['p4_line'] == 0
    # without it: rejected, nothing written
    log.write_text('%s\n%s\n' % (tot, prog))
    out.unlink()
    assert R.main([_mini_trace(tmp_path, False), '--totals', str(log), '--out', str(out),
                   '--allow-missing', every]) == 1
    assert not out.exists() and not os.path.exists(str(out) + '.tmp')


def test_s4_live_fixture_passes_every_check():
    # S4's DLL (2f1a1a9c, fork 97ad2f9) under DOOM 3's demo1, cut by the reducer from its 1000 MB
    # trace (perf_1223/icdnv10s4/logs/d3/): every spec draw P4's lobe, every check passes
    r = C.check(TRACE_S4, totals=TRACE_S4)
    assert r['pass'], (r['failed'], [r['checks'][c]['examples'] for c in r['failed']])
    assert r['reduced'] and r['windows'] == 6 and r['tail'] == 'capped'
    assert r['header'] == {'exe': 'DOOM3.exe', 'mode': 'flat', 'cap_mb': 1000}
    assert r['records'] == {'X': 15, 'C': 808, 'S': 173, 'N': 87, 'K': 5, 'D': 278, 'T': 1}
    assert r['programs_drawn'] == {'P1 -': 19, 'P2 -': 19, 'P3/P5 ignore': 31, 'P4 -': 13}
    assert r['kinds'] == {'falloff': 19, 'bump_l': 19, 'color': 31, 'spec': 13}
    assert r['why'] == {'s2': 82} and r['soft'] == 0 and r['unclassified'] == 0
    # the new value: P4 by the lobe; the old (S3's DLL, the S3 fixture): P4 by S1's zero
    assert r['act'] == {'p1': 19, 'p2': 13, 'p2v': 6, 'p35': 31, 'p4': 13}
    assert r['act_by_kind'] == {'bump_l p2': 13, 'bump_l p2v': 6, 'color p35': 31,
                                'falloff p1': 19, 'spec p4': 13}
    s3 = C.check(TRACE_S3, totals=TRACE_S3)
    assert s3['act_by_kind']['spec zero'] == 13 and 'spec p4' not in s3['act_by_kind']
    assert s3['stage'] == 'S3' and s3['p4_line'] is None
    # the whole run's lines: S4's, its programs line and its p4 line after it
    assert r['stage'] == 'S4' and r['p4_line'] == 799808
    assert r['programs_line'] == {'p1': 912459, 'a': 0, 'av': 0, 'p35': 1706371, 'p2': 805055,
                                  'p2v': 107404}
    t = r['totals']
    assert t['draws'] == 4331097 and t['falloff'] == t['bump_l'] == 912459
    assert t['spec'] == r['p4_line'] == 799808 and t['act_zero'] == t['act_drop'] == 0
    assert t['color'] == t['ignore'] == 1706371 and t['amb'] == 0 and t['unknown'] == 0
    assert t['act_zero'] + sum(r['programs_line'].values()) + r['p4_line'] == t['draws']
    # S3's run: every spec draw drawn with source alpha 0
    assert s3['totals']['act_zero'] == s3['totals']['spec'] == 799739
    assert r['never_seen'] == ['A', 'P3/P5 modulate', 'P3/P5 inverse']
    assert r['p2_primary_colour'] == {'0,0,0,1': 19}
    assert r['state_checked'] == {'falloff': 19, 'bump_l': 19, 'color': 31, 'spec': 13}


def test_s4_fixture_keeps_the_p4_line():
    lines = _lines(TRACE_S4)
    i = [n for n, x in enumerate(lines) if x.startswith('# run totals')]
    assert len(i) == 1 and lines[i[0] + 1].startswith('# run programs (the line after it')
    assert lines[i[0] + 2].startswith("# run p4 (the line after the programs line in the run's "
                                      "retrogl.log): nv10 p4: drawn 799808 (the flat mode's "
                                      "true lobe); ")
    assert ' S4: ' not in lines[i[0]] and '(S4: P1, P2, A, P3/P5 and, in the flat mode, P4 ' \
        'drawn by programs of their own' in lines[i[0]]
    # the old fixture (S3's) has none
    assert not any(x.startswith('# run p4') for x in _lines(TRACE_S3))
    gone = ('shadow_between', 'split')
    assert [x for x in lines if x.startswith('# features')] == [
        '# features: ' + ', '.join(f for f in R.FEATURES if f not in gone),
        '# features not covered (the trace ends before them; --allow-missing): '
        'shadow_between, split']
