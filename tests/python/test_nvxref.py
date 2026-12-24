"""DOOM 3 NV10 design, step S0a (clean-room lane, 2026-12-22): the retail
fixture of DOOM 3 1.3's GL_NV_register_combiners calls.

voodoo-cleanroom/tools/nvxref.py reads the retail Doom3.exe IN PLACE on the
share (never a copy) and writes voodoo-cleanroom/tools/fixtures/
nv10_retail_calls.json, enum arguments only. Design:
voodoo-cleanroom/docs/research/doom3-v5/impl-nv10-design.md, section 2 (the
programs as GL state), section 7 (S0a) and Appendix B (the method).

What is pinned:
  * the fixture holds enum arguments only (no addresses, no code bytes);
  * the fixture equals the call lists of design section 2, pass by pass, under
    the reading convention stated at SECTION2 below;
  * the share's exe, analysed now, holds the fixture's calls, and the
    addresses the analysis finds equal its build's KNOWN_EXES entry (skips
    LOUDLY when the share is not mounted, or pefile / capstone are missing);
  * the two builds (2026-12-23): the library moved from 1.3 to 1.3.1 and no
    copy of 1.3 is left. KNOWN_EXES holds both; its 1.3 entry is Appendix B's
    (and the S0a listing's), its 1.3.1 entry is the Appendix B addendum's.
    The fixture stays 1.3's file and the check compares the calls alone; an
    md5 no entry has is refused before the PE is parsed, a claim of one build
    on another build's file is refused, and a build whose addresses are not
    its entry's is refused;
  * the three method rules that a scratch script got wrong or could get wrong,
    on synthetic code and on the real exe: the call-first pointer rule, the
    predecessor walk through P3/P5's shared pushes, and the function region
    that stops at a tail jump;
  * a call is a loop member only if the loop's back edge is reachable from
    it, so a call on a break path is not one (synthetic only: the retail exe
    has no such call; added after the adversarial review of 2026-12-22, its
    mutant Y6).
Each test asserts the right value and the old (buggy) one.
"""

import importlib.util
import json
import os
import re
import struct

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, '..', '..'))
TOOL = os.path.join(REPO, 'voodoo-cleanroom', 'tools', 'nvxref.py')
FIXTURE = os.path.join(REPO, 'voodoo-cleanroom', 'tools', 'fixtures',
                       'nv10_retail_calls.json')
SHARE_LIB = '/mnt/retro-share/Files/Games-Library'
EXE = SHARE_LIB + '/Doom3/DOOM3.exe'
OFFICIAL_1_3_MD5 = '7cd77c22b38c223ef1047083e374875a'   # = test_doom3_staging's
OFFICIAL_1_3_1_MD5 = 'aeb70394c2fb93a8d16b727c66fcaf38'   # = test_doom3_staging's


def _tool():
    spec = importlib.util.spec_from_file_location('nvxref_under_test', TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


N = _tool()


def _need_capstone():
    try:
        import capstone  # noqa: F401
    except ImportError:
        pytest.skip('SKIPPED LOUDLY: capstone is not importable - the nvxref '
                    'method rules were NOT checked')


def _need_share():
    _need_capstone()
    try:
        import pefile  # noqa: F401
    except ImportError:
        pytest.skip('SKIPPED LOUDLY: pefile is not importable - the retail exe '
                    'was NOT re-read and the fixture NOT re-derived')
    if not os.path.isdir(SHARE_LIB):
        pytest.skip('SKIPPED LOUDLY: %s not mounted - the retail exe was NOT '
                    're-read and the fixture NOT re-derived' % SHARE_LIB)
    if not os.path.isfile(EXE):
        pytest.skip('SKIPPED LOUDLY: %s is missing - DOOM 3 is not staged here; '
                    'the fixture was NOT re-derived' % EXE)


def _fixture():
    with open(FIXTURE) as f:
        return json.load(f)


# --- design section 2, transcribed ------------------------------------------
#
# Reading convention (section 2 is prose and states only what matters):
#   * an input with no mapping named is UNSIGNED_IDENTITY ("id");
#   * an input with no component named takes its portion's own: RGB on the RGB
#     portion and on final A-F, ALPHA on the alpha portion and on final G;
#   * an output with no scale or bias named is NONE / NONE, a flag not named is
#     FALSE, an output register not named is DISCARD;
#   * "Final A-D = ZERO" is four FinalCombinerInputNV calls.

def _g(x):
    return x if x.startswith('GL_') else 'GL_' + x


_REG = {'ZERO': 'GL_ZERO', 'C0': 'GL_CONSTANT_COLOR0_NV', 'C1': 'GL_CONSTANT_COLOR1_NV',
        'PRIMARY': 'GL_PRIMARY_COLOR_NV', 'SPARE0': 'GL_SPARE0_NV', 'SPARE1': 'GL_SPARE1_NV',
        'TEX0': 'GL_TEXTURE0_ARB', 'TEX1': 'GL_TEXTURE1_ARB', 'DISCARD': 'GL_DISCARD_NV'}
_MAP = {'id': 'GL_UNSIGNED_IDENTITY_NV', 'inv': 'GL_UNSIGNED_INVERT_NV',
        'exp': 'GL_EXPAND_NORMAL_NV'}


def NGC(n):
    return ('CombinerParameteriNV', ('GL_NUM_GENERAL_COMBINERS_NV', n))


def CONST(i):
    return ('CombinerParameterfvNV', ('GL_CONSTANT_COLOR%d_NV' % i, '<ptr>'))


def IN(stage, portion, var, reg, mapping='id', usage=None):
    usage = usage or portion
    return ('CombinerInputNV', ('GL_COMBINER%d_NV' % stage, _g(portion),
                                'GL_VARIABLE_%s_NV' % var, _REG[reg], _MAP[mapping],
                                _g(usage)))


def OUT(stage, portion, ab='DISCARD', cd='DISCARD', sum_='DISCARD', scale='NONE',
        bias='NONE', dot=False):
    sc = {'NONE': 'GL_NONE', 'x2': 'GL_SCALE_BY_TWO_NV'}[scale]
    bi = {'NONE': 'GL_NONE', '-1/2': 'GL_BIAS_BY_NEGATIVE_ONE_HALF_NV'}[bias]
    return ('CombinerOutputNV', ('GL_COMBINER%d_NV' % stage, _g(portion), _REG[ab],
                                 _REG[cd], _REG[sum_], sc, bi,
                                 'GL_TRUE' if dot else 'GL_FALSE', 'GL_FALSE', 'GL_FALSE'))


def FIN(var, reg, mapping='id', usage=None):
    usage = usage or ('ALPHA' if var == 'G' else 'RGB')
    return ('FinalCombinerInputNV', ('GL_VARIABLE_%s_NV' % var, _REG[reg], _MAP[mapping],
                                     _g(usage)))


def _zero_abcd():
    return [FIN(v, 'ZERO') for v in 'ABCD']


# label: (calls, alternative groups, calls made once per light stage (in a loop))
SECTION2 = {
    # 2.7 A: 2 combiners; C0 = the ambient vector; stage 0 RGB: A = C0 exp,
    # B = TEX0 exp, AB to PRIMARY as a dot; stage 1 alpha: A = PRIMARY id blue,
    # B = TEX1 id alpha, AB to PRIMARY; final A-D = ZERO, G = PRIMARY alpha
    'A': ([NGC(2), CONST(0),
           IN(0, 'RGB', 'A', 'C0', 'exp'), IN(0, 'RGB', 'B', 'TEX0', 'exp'),
           OUT(0, 'RGB', ab='PRIMARY', dot=True),
           IN(1, 'ALPHA', 'A', 'PRIMARY', 'id', 'BLUE'),
           IN(1, 'ALPHA', 'B', 'TEX1', 'id', 'ALPHA'),
           OUT(1, 'ALPHA', ab='PRIMARY')] + _zero_abcd() + [FIN('G', 'PRIMARY')],
          [], []),
    # 2.2 P1: 1 combiner; stage 0 alpha writes nothing; final A-D = ZERO,
    # G = TEX0 id alpha
    'P1': ([NGC(1), OUT(0, 'ALPHA')] + _zero_abcd() + [FIN('G', 'TEX0')], [], []),
    # 2.3 P2: 1 combiner; stage 0 RGB: A = TEX1 exp, B = TEX0 exp, AB to SPARE0
    # as a dot; final G = SPARE0 id BLUE (final A-D keep P1's ZEROs)
    'P2': ([NGC(1), IN(0, 'RGB', 'A', 'TEX1', 'exp'), IN(0, 'RGB', 'B', 'TEX0', 'exp'),
            OUT(0, 'RGB', ab='SPARE0', dot=True), FIN('G', 'SPARE0', 'id', 'BLUE')],
           [], []),
    # 2.5 P4: 2 combiners; stage 0 RGB: A = TEX1 exp, B = TEX0 exp, AB to
    # PRIMARY as a dot, x2, bias -1/2; stage 0 alpha all DISCARD; stage 1 RGB AB
    # to PRIMARY (inputs never set: dead); stage 1 alpha: A = B = PRIMARY id
    # blue, AB to PRIMARY, x2, bias -1/2; final A-C = ZERO, D = PRIMARY RGB,
    # G = PRIMARY alpha
    'P4': ([NGC(2), IN(0, 'RGB', 'A', 'TEX1', 'exp'), IN(0, 'RGB', 'B', 'TEX0', 'exp'),
            OUT(0, 'RGB', ab='PRIMARY', scale='x2', bias='-1/2', dot=True),
            OUT(0, 'ALPHA'), OUT(1, 'RGB', ab='PRIMARY'),
            IN(1, 'ALPHA', 'A', 'PRIMARY', 'id', 'BLUE'),
            IN(1, 'ALPHA', 'B', 'PRIMARY', 'id', 'BLUE'),
            OUT(1, 'ALPHA', ab='PRIMARY', scale='x2', bias='-1/2'),
            FIN('A', 'ZERO'), FIN('B', 'ZERO'), FIN('C', 'ZERO'), FIN('D', 'PRIMARY'),
            FIN('G', 'PRIMARY')],
           [], []),
    # 2.4 P3 (P5 is the same code): 1 combiner; stage 0 RGB: A = TEX0 id;
    # B = PRIMARY id | PRIMARY inv | ZERO inv; C = TEX1 id; D = C1 id; AB to
    # SPARE0, CD to SPARE1; final A = SPARE1, B = SPARE0, C = D = ZERO,
    # G = ZERO; C1 set for each light stage
    'P3/P5': ([NGC(1), IN(0, 'RGB', 'A', 'TEX0'), IN(0, 'RGB', 'C', 'TEX1'),
               IN(0, 'RGB', 'D', 'C1'), OUT(0, 'RGB', ab='SPARE0', cd='SPARE1'),
               FIN('A', 'SPARE1'), FIN('B', 'SPARE0'), FIN('C', 'ZERO'), FIN('D', 'ZERO'),
               FIN('G', 'ZERO')],
              [[IN(0, 'RGB', 'B', 'PRIMARY', 'id'), IN(0, 'RGB', 'B', 'PRIMARY', 'inv'),
                IN(0, 'RGB', 'B', 'ZERO', 'inv')]],
              [CONST(1)]),
}
ORDER = ['A', 'P1', 'P2', 'P4', 'P3/P5']   # Appendix B: code order


def _canon(c):
    return (c['fn'], tuple(c['args']))


def _split(fx_pass):
    """(plain calls, alternative groups, loop calls) of a fixture pass."""
    plain, alts, loops = [], [], []
    for c in fx_pass['calls']:
        if 'alternatives' in c:
            alts.append(sorted(_canon(a) for a in c['alternatives']))
            continue
        (loops if c.get('loop') else plain).append(_canon(c))
    return sorted(plain), sorted(alts), sorted(loops)


def _expected(label):
    calls, alts, loops = SECTION2[label]
    return sorted(calls), sorted(sorted(g) for g in alts), sorted(loops)


# --- the fixture -------------------------------------------------------------

def _enum_only_problems(fx):
    """Every argument must be a GL enum name the tool knows, a small integer or
    the pointer marker; the exe block names the build. Returns the problems."""
    known = set()
    for table in N.ENUMS.values():
        known.update(table.values())
    bad = []
    for p in fx['passes']:
        for c in p['calls']:
            for call in c.get('alternatives', [c]):
                for a in call['args']:
                    if isinstance(a, bool) or not (
                            a in known or a == '<ptr>'
                            or (isinstance(a, int) and 0 <= a <= 8)):
                        bad.append((p['label'], call['fn'], a))
    if set(fx) != {'schema', 'what', 'exe', 'list', 'passes'}:
        bad.append(('keys', sorted(fx)))
    return bad


def test_fixture_holds_enum_arguments_only():
    fx = _fixture()
    assert fx['schema'] == 'nvxref/1'
    # the fixture stays the file S0a read from 1.3 (its md5 is recorded in
    # perf_1222/icdnv10/s0abc/MD5SUMS); its exe block is 1.3's table entry
    assert fx['exe'] == {'file': 'DOOM3.exe', 'md5': OFFICIAL_1_3_MD5, 'size': 5832704}
    k = N.KNOWN_EXES[fx['exe']['md5']]
    assert (k['version'], k['file'], k['size']) == ('1.3', 'DOOM3.exe', 5832704)
    assert fx['what'].startswith('GL_NV_register_combiners calls of DOOM 3 1.3 (NV10')
    assert _enum_only_problems(fx) == []
    # old value: the scratch listing printed addresses with the calls; a
    # fixture carrying one (A's constant pointer, 0x138ae7c) must be refused
    bad = json.loads(json.dumps(fx))
    bad['passes'][0]['calls'][1]['args'][1] = '0x138ae7c'
    assert _enum_only_problems(bad) == [('A', 'CombinerParameterfvNV', '0x138ae7c')]


def test_fixture_equals_design_section2():
    fx = _fixture()
    assert [p['label'] for p in fx['passes']] == ORDER
    for p in fx['passes']:
        assert _split(p) == _expected(p['label']), p['label']
    assert fx['list'] == {'enable': 'GL_REGISTER_COMBINERS_NV',
                          'loop_calls': 'the interaction function',
                          'disable': 'GL_REGISTER_COMBINERS_NV'}
    # old values: the readings that are easy to get wrong do NOT match
    by = {p['label']: p for p in fx['passes']}
    p2 = _split(by['P2'])[0]
    assert FIN('G', 'SPARE0', 'id', 'BLUE') in p2
    assert FIN('G', 'SPARE0') not in p2                       # G's default ALPHA
    p4 = _split(by['P4'])[0]
    assert OUT(1, 'RGB', ab='PRIMARY') in p4                  # the dead output is issued
    assert OUT(0, 'RGB', ab='PRIMARY', scale='x2', bias='-1/2', dot=True) in p4
    assert OUT(0, 'RGB', ab='PRIMARY', dot=True) not in p4    # no x2 / -1/2
    alts = _split(by['P3/P5'])[1]
    assert len(alts) == 1 and len(alts[0]) == 3               # not 2: ZERO inv too
    assert _split(by['P3/P5'])[2] == [CONST(1)]               # C1 in the loop
    assert CONST(1) not in _split(by['P3/P5'])[0]


# --- the live exe --------------------------------------------------------------

APPENDIX_B_POINTERS = {
    'CombinerParameterfvNV': 0x138b3c0, 'CombinerParameterivNV': 0x138b3bc,
    'CombinerParameterfNV': 0x138b3b8, 'CombinerParameteriNV': 0x138b3b4,
    'CombinerInputNV': 0x138b3b0, 'CombinerOutputNV': 0x138b3ac,
    'FinalCombinerInputNV': 0x138b3a8,
}
APPENDIX_B_RANGES = {'A': (0x4be72c, 0x4be894), 'P1': (0x4be93a, 0x4be9d9),
                     'P2': (0x4bea7b, 0x4beb06), 'P4': (0x4bec68, 0x4bee21),
                     'P3/P5': (0x4bef61, 0x4bf1da)}
# the rest of Appendix B (the anchor, the list function, C1's call), and what
# only the S0a listing has (perf_1222/icdnv10/s0abc/nvxref_listing.log): the
# resolver, the function's end and tail call, A's constant, P3/P5's B inputs
APPENDIX_B_REST = {'anchor': (0x765230, 0x4be4a2), 'list': (0x4bf2d7, 0x4be440, 0x4bf2fe),
                   'loop_calls': (0x4bf1da,)}
S0A_LISTING_1_3 = {'resolver': 0x50bcf0,
                   'function': (0x4be440, 0x4bf2cc, ((0x4bf2bf, 0x4cde20),)),
                   'const0': (0x4be73c, 0x138ae7c),
                   'alternatives': ((0x4befb1, 0x4befe2, 0x4bf006),)}
# design Appendix B, the 1.3.1 addendum (measured 2026-12-23), transcribed
ADDENDUM_1_3_1 = {
    'pointers': {'CombinerParameterfvNV': 0x138c340, 'CombinerParameterivNV': 0x138c33c,
                 'CombinerParameterfNV': 0x138c338, 'CombinerParameteriNV': 0x138c334,
                 'CombinerInputNV': 0x138c330, 'CombinerOutputNV': 0x138c32c,
                 'FinalCombinerInputNV': 0x138c328},
    'resolver': 0x50cad0,
    'anchor': (0x766390, 0x4be6a2),
    'list': (0x4bf4d7, 0x4be640, 0x4bf4fe),
    'function': (0x4be640, 0x4bf4cc, ((0x4bf4bf, 0x4ce020),)),
    'passes': {'A': (0x4be92c, 0x4bea94), 'P1': (0x4beb3a, 0x4bebd9),
               'P2': (0x4bec7b, 0x4bed06), 'P4': (0x4bee68, 0x4bf021),
               'P3/P5': (0x4bf161, 0x4bf3da)},
    'const0': (0x4be93c, 0x138bdfc),
    'alternatives': ((0x4bf1b1, 0x4bf1e2, 0x4bf206),),
    'loop_calls': (0x4bf3da,),
}
# a CFG with no function region follows the tail jump into the next function:
# (its last instruction's end, instructions) per build - the old values below
LOOSE_CFG = {OFFICIAL_1_3_MD5: (0x4cde59, 947), OFFICIAL_1_3_1_MD5: (0x4ce059, 947)}


def test_known_exes_are_appendix_b_and_its_addendum():
    assert {m: (k['version'], k['size']) for m, k in N.KNOWN_EXES.items()} == {
        OFFICIAL_1_3_MD5: ('1.3', 5832704), OFFICIAL_1_3_1_MD5: ('1.3.1', 5836800)}
    a13 = N.KNOWN_EXES[OFFICIAL_1_3_MD5]['addresses']
    assert a13 == dict(pointers=APPENDIX_B_POINTERS, passes=APPENDIX_B_RANGES,
                       **APPENDIX_B_REST, **S0A_LISTING_1_3)
    a131 = N.KNOWN_EXES[OFFICIAL_1_3_1_MD5]['addresses']
    assert a131 == ADDENDUM_1_3_1
    # every address moved: a 1.3.1 entry that kept one of 1.3's would be wrong
    assert sorted(a13) == sorted(a131)
    assert [k for k in a13 if a13[k] == a131[k]] == []
    assert set(a13['pointers'].values()).isdisjoint(a131['pointers'].values())
    # the passes are the same five, in the same order, in both builds
    assert list(a13['passes']) == list(a131['passes']) == list(N.PASS_LABELS)


@pytest.fixture(scope='module')
def live():
    _need_share()
    return N.analyse(EXE)


def _table(live):
    k = N.KNOWN_EXES.get(live['md5'])
    assert k is not None, 'the library holds a DOOM3.exe no KNOWN_EXES entry has'
    return k


def test_live_exe_is_a_known_build_with_its_own_addresses(live):
    k = _table(live)
    assert (live['version'], live['size']) == (k['version'], k['size'])
    assert N.found_addresses(live) == k['addresses']
    # A's constant is a static global; P3/P5's C1 is computed per light stage
    a_fv = [c for c in live['calls'] if c[1] == 'CombinerParameterfvNV']
    assert (a_fv[0][0], a_fv[0][3][1]) == (k['addresses']['const0'][0],
                                           'imm %#x' % k['addresses']['const0'][1])
    assert a_fv[1][3][1].startswith('reg edx')
    if live['md5'] != OFFICIAL_1_3_MD5:
        # old value: this build does not have 1.3's addresses (Appendix B's)
        assert N.found_addresses(live) != N.KNOWN_EXES[OFFICIAL_1_3_MD5]['addresses']
        assert {kk: v[0] for kk, v in live['pointers'].items()} != APPENDIX_B_POINTERS


def test_live_exe_holds_the_fixture_calls_whatever_its_build(live):
    with open(FIXTURE) as f:
        text = f.read()
    assert N.check_fixture(live, text) == ''
    assert N.fixture_text(live, as_exe=OFFICIAL_1_3_MD5) == text
    assert N.main([EXE, '--check', FIXTURE]) == 0
    if live['md5'] != OFFICIAL_1_3_MD5:
        # old value: a plain text compare (the old --check) calls a build with
        # the same calls a mismatch, on the provenance lines alone
        mine = N.fixture_text(live).split('\n')
        old = text.split('\n')
        assert len(mine) == len(old)
        assert [i for i, (x, y) in enumerate(zip(mine, old)) if x != y] == [2, 3]
        assert mine[2] == ' "what": %s,' % json.dumps(N._what(live['version']))
        assert mine[3] == (' "exe": {"file": "DOOM3.exe", "md5": "%s", "size": %d},'
                           % (live['md5'], live['size']))
    # one call changed is caught, and so is a fixture that names no known build
    bad = text.replace('"GL_UNSIGNED_INVERT_NV"', '"GL_UNSIGNED_IDENTITY_NV"', 1)
    assert bad != text and 'differs from the analysis' in N.check_fixture(live, bad)
    unknown = text.replace(OFFICIAL_1_3_MD5, '0' * 32)
    assert 'does not know' in N.check_fixture(live, unknown)
    size = text.replace('"size": 5832704', '"size": 5836800')
    assert size != text and 'is not DOOM 3 1.3' in N.check_fixture(live, size)


def test_live_a_claim_of_another_build_is_refused(live, monkeypatch):
    other = [m for m in N.KNOWN_EXES if m != live['md5']]
    assert len(other) == 1
    # the file is one build; asked for the other build's md5, the tool refuses
    with pytest.raises(N.NvxrefError, match='not the expected %s \\(DOOM 3 %s\\); the '
                       'file is DOOM 3 %s' % (other[0], re.escape(N.KNOWN_EXES[other[0]]['version']),
                                              re.escape(live['version']))):
        N.analyse(EXE, expect_md5=other[0])
    # a table that gave this build the other build's addresses is refused, key
    # by key (the old value: no table, so any function with these calls passed)
    k = dict(N.KNOWN_EXES[live['md5']])
    k['addresses'] = N.KNOWN_EXES[other[0]]['addresses']
    monkeypatch.setitem(N.KNOWN_EXES, live['md5'], k)
    with pytest.raises(N.NvxrefError, match='found other addresses') as e:
        N.analyse(EXE)
    for key in ('pointers', 'resolver', 'anchor', 'list', 'function', 'passes', 'const0',
                'alternatives', 'loop_calls'):
        assert '%s found ' % key in str(e.value), key
    # --any-md5 takes the file but still checks a known build against its entry
    with pytest.raises(N.NvxrefError, match='found other addresses'):
        N.analyse(EXE, expect_md5=None)


def test_live_buggy_pointer_rule_still_shifts_on_this_build(live):
    want = _table(live)['addresses']['pointers']
    exe = N.Exe(EXE)
    try:
        dec = N.Decoder(exe.code, exe.text_va)
        right = N.find_pointer_globals(dec, live['name_va'])
        buggy = N.find_pointer_globals(dec, live['name_va'], buggy_first_store=True)
    finally:
        exe.close()
    assert {kk: v[0] for kk, v in right.items()} == want
    # old value: the rule without "call first" shifts the pointers by one
    order = [ours for _, ours, _ in N.ENTRY_POINTS]
    for prev, cur in zip(order, order[1:]):
        assert buggy[cur][0] == want[prev], cur
    assert {kk: v[0] for kk, v in buggy.items()} != want


def test_live_shared_pushes_need_the_predecessor_walk(live):
    adr = _table(live)['addresses']
    entry, _, ((_, tail),) = adr['function']
    (b1, b2, b3), = adr['alternatives']
    exe = N.Exe(EXE)
    try:
        dec = N.Decoder(exe.code, exe.text_va)
        cfg = N.Cfg(dec, entry, N.call_targets(exe.code, exe.text_va))
        kinds = N.KINDS['CombinerInputNV']
        right = {a: tuple(v for v, _ in N.recover_args(cfg, a, kinds)) for a in (b1, b2, b3)}
        assert right[b1] == (0x8550, 0x1907, 0x8524, 0x852c, 0x8536, 0x1907)
        assert right[b2] == (0x8550, 0x1907, 0x8524, 0x852c, 0x8537, 0x1907)
        assert right[b3] == (0x8550, 0x1907, 0x8524, 0x0000, 0x8537, 0x1907)
        # old value: the walk in address order gets the first variant (its
        # pushes are all in line) and cannot recover the other two
        assert tuple(v for v, _ in N.recover_args(cfg, b1, kinds, linear=True)) == right[b1]
        for a in (b2, b3):
            with pytest.raises(N.NvxrefError, match='walked into'):
                N.recover_args(cfg, a, kinds, linear=True)
        # old value: a CFG with no function region follows the tail jump into
        # the next function (the first draft read 947 instructions on 1.3)
        loose = N.Cfg(dec, entry, set())
        assert loose.tail_calls == [] and tail in loose.insns
        assert (loose.hi_end, len(loose.insns)) == LOOSE_CFG[live['md5']]
        assert len(cfg.insns) == 933 and tail not in cfg.insns
    finally:
        exe.close()


# --- the md5 first: no share needed -------------------------------------------

def test_an_unknown_md5_is_refused_before_the_pe_is_parsed(tmp_path, capsys):
    f = tmp_path / 'DOOM3.exe'
    f.write_bytes(b'MZ not a DOOM 3 exe\n')
    with pytest.raises(N.NvxrefError, match='not a DOOM3.exe this tool knows') as e:
        N.analyse(str(f))
    msg = str(e.value)
    assert 'refusing before the PE is parsed' in msg
    assert OFFICIAL_1_3_MD5 in msg and OFFICIAL_1_3_1_MD5 in msg
    assert 'DOOM 3 1.3 ' in msg and 'DOOM 3 1.3.1 ' in msg
    with pytest.raises(N.NvxrefError, match='not the expected %s \\(DOOM 3 1.3\\); refusing'
                       % OFFICIAL_1_3_MD5):
        N.analyse(str(f), expect_md5=OFFICIAL_1_3_MD5)
    assert N.main([str(f)]) == 2
    assert 'nvxref: REFUSED: ' in capsys.readouterr().err
    # old value: with no md5 rule (--any-md5) the same file reaches the PE
    # parse, which is what refuses it then
    pytest.importorskip('pefile', reason='SKIPPED LOUDLY: pefile is not importable - the '
                        'PE-parse half of this test was NOT run')
    with pytest.raises(N.NvxrefError, match='is not a PE file'):
        N.analyse(str(f), expect_md5=None)
    assert N.main([str(f), '--any-md5']) == 2


# --- synthetic code: the method rules without the share ------------------------

class Asm:
    """A few x86 encodings, enough for the shapes the retail code has."""

    def __init__(self, base):
        self.base, self.items = base, []

    def raw(self, b):
        self.items.append(('raw', b))

    def label(self, name):
        self.items.append(('label', name))

    def org(self, addr):
        self.items.append(('org', addr))

    def push(self, v):
        self.raw(b'\x68' + struct.pack('<I', v))

    def push0(self):
        self.raw(b'\x6a\x00')

    def call_mem(self, g):
        self.raw(b'\xff\x15' + struct.pack('<I', g))

    def rel(self, op, target):
        self.items.append(('rel', op, target))

    def assemble(self):
        def walk(labels, emit):
            out, addr = bytearray(), self.base
            for it in self.items:
                if it[0] == 'label':
                    labels[it[1]] = addr
                elif it[0] == 'org':
                    pad = it[1] - addr
                    assert pad >= 0
                    out += b'\xcc' * pad
                    addr = it[1]
                elif it[0] == 'raw':
                    out += it[1]
                    addr += len(it[1])
                else:
                    _, op, tgt = it
                    size = len(op) + 4
                    t = tgt if isinstance(tgt, int) else labels.get(tgt, addr)
                    out += op + struct.pack('<i', t - (addr + size))
                    addr += size
            return bytes(out), labels
        labels = {}
        walk(labels, False)
        code, labels = walk(labels, True)
        return code, labels


G_I, G_FV, G_IN = 0x9000, 0x9004, 0x9008     # pointer globals of the fake


def _p35_like():
    """A pass shaped like P3/P5: NUM_GENERAL, input A, a three-way switch that
    shares the usage push (all three) and the mapping push (the last two), then
    a loop that sets C1 from a stack pointer, then a tail jump past the next
    function, whose own combiner call must not be read."""
    a = Asm(0x1000)
    a.rel(b'\xe8', 'next')                         # makes 'next' a call target
    a.label('start')
    a.raw(b'\x6a\x02')                             # push 2
    a.push(0x854E)
    a.label('ngc')
    a.call_mem(G_I)
    for v in (0x1907, 0x8536, 0x84C0, 0x8523, 0x1907, 0x8550):
        a.push(v)                                  # usage first (last argument)
    a.label('in_a')
    a.call_mem(G_IN)
    a.raw(b'\x83\xf8\x01')                         # cmp eax, 1
    a.push(0x1907)                                 # shared usage
    a.rel(b'\x0f\x85', 'l2')                       # jne l2
    for v in (0x8536, 0x852C, 0x8524, 0x1907, 0x8550):
        a.push(v)
    a.label('alt1')
    a.call_mem(G_IN)
    a.rel(b'\xe9', 'join')
    a.label('l2')
    a.raw(b'\x83\xf8\x02')                         # cmp eax, 2
    a.push(0x8537)                                 # shared mapping
    a.rel(b'\x0f\x85', 'l3')
    for v in (0x852C, 0x8524, 0x1907, 0x8550):
        a.push(v)
    a.label('alt2')
    a.call_mem(G_IN)
    a.rel(b'\xe9', 'join')
    a.label('l3')
    a.push0()                                      # input GL_ZERO
    for v in (0x8524, 0x1907, 0x8550):
        a.push(v)
    a.label('alt3')
    a.call_mem(G_IN)
    a.label('join')
    a.raw(b'\x31\xf6')                             # xor esi, esi
    a.label('loop')
    a.raw(b'\x8d\x54\x24\x10')                     # lea edx, [esp+0x10]
    a.raw(b'\x52')                                 # push edx
    a.push(0x852B)
    a.label('fv')
    a.call_mem(G_FV)
    a.raw(b'\x46')                                 # inc esi
    a.raw(b'\x83\xfe\x03')                         # cmp esi, 3
    a.rel(b'\x0f\x8c', 'loop')                     # jl loop
    a.label('tail')
    a.rel(b'\xe9', 'other')                        # tail jump
    a.org(0x1400)
    a.label('next')
    a.raw(b'\xc3')
    a.org(0x1800)
    a.label('other')                               # only ever jumped to
    a.raw(b'\x6a\x01')
    a.push(0x854E)
    a.call_mem(G_I)
    a.raw(b'\xc3')
    return a.assemble()


def _p35_cfg(region=True):
    code, labels = _p35_like()
    dec = N.Decoder(code, 0x1000)
    tg = N.call_targets(code, 0x1000) if region else set()
    return N.Cfg(dec, 0x1000, tg), labels


def test_synthetic_shared_pushes():
    _need_capstone()
    cfg, L = _p35_cfg()
    k = N.KINDS['CombinerInputNV']
    got = {n: tuple(v for v, _ in N.recover_args(cfg, L[n], k))
           for n in ('in_a', 'alt1', 'alt2', 'alt3')}
    assert got == {
        'in_a': (0x8550, 0x1907, 0x8523, 0x84C0, 0x8536, 0x1907),
        'alt1': (0x8550, 0x1907, 0x8524, 0x852C, 0x8536, 0x1907),
        'alt2': (0x8550, 0x1907, 0x8524, 0x852C, 0x8537, 0x1907),
        'alt3': (0x8550, 0x1907, 0x8524, 0x0000, 0x8537, 0x1907)}
    assert N.name_args('CombinerInputNV', got['alt3']) == [
        'GL_COMBINER0_NV', 'GL_RGB', 'GL_VARIABLE_B_NV', 'GL_ZERO',
        'GL_UNSIGNED_INVERT_NV', 'GL_RGB']
    fv = N.recover_args(cfg, L['fv'], N.KINDS['CombinerParameterfvNV'])
    assert fv[0] == (0x852B, 'imm') and fv[1][0] is None
    assert fv[1][1].startswith('reg edx (lea edx')
    # old value: in address order, alternatives 2 and 3 run into the previous
    # alternative's call; the first is in line and still comes out right
    assert tuple(v for v, _ in N.recover_args(cfg, L['alt1'], k, linear=True)) == got['alt1']
    for n in ('alt2', 'alt3'):
        with pytest.raises(N.NvxrefError, match='walked into'):
            N.recover_args(cfg, L[n], k, linear=True)


def test_synthetic_alternatives_loop_and_region():
    _need_capstone()
    cfg, L = _p35_cfg()
    g2fn = {G_I: 'CombinerParameteriNV', G_FV: 'CombinerParameterfvNV',
            G_IN: 'CombinerInputNV'}
    calls = []
    for a in sorted(cfg.insns):
        g = cfg.dec.is_call_through(cfg.insns[a], g2fn)
        if g is not None:
            args = N.recover_args(cfg, a, N.KINDS[g2fn[g]])
            calls.append((a, g2fn[g], tuple(v for v, _ in args), ()))
    assert [c[0] for c in calls] == [L[n] for n in ('ngc', 'in_a', 'alt1', 'alt2',
                                                    'alt3', 'fv')]
    entries, loops = N.group_pass(cfg, calls, L['ngc'])
    assert [[c[0] for c in e] for e in entries] == [
        [L['ngc']], [L['in_a']], [L['alt1'], L['alt2'], L['alt3']], [L['fv']]]
    assert loops == {L['fv']}
    assert cfg.tail_calls == [(L['tail'], L['other'])]
    assert L['other'] not in cfg.insns
    # old value: with no region the walk follows the tail jump and reads the
    # next function's NUM_GENERAL_COMBINERS call as part of this one
    loose, _ = _p35_cfg(region=False)
    assert loose.tail_calls == [] and L['other'] in loose.insns
    assert len([a for a in loose.insns if loose.dec.is_call_through(loose.insns[a], g2fn)]) \
        == len(calls) + 1


def _loop_with_break():
    """A loop whose body holds the fv call, with a call on a break path that
    lies between the loop header and the back edge in address order but
    leaves the loop: it runs at most once and must not be marked as a loop
    member."""
    a = Asm(0x5000)
    a.raw(b'\x6a\x02')                             # push 2
    a.push(0x854E)
    a.label('ngc')
    a.call_mem(G_I)
    a.raw(b'\x31\xf6')                             # xor esi, esi
    a.label('loop')                                # the back edge's target
    a.raw(b'\x83\xf8\x01')                         # cmp eax, 1
    a.rel(b'\x0f\x85', 'body')                     # jne body
    a.raw(b'\x6a\x01')                             # push 1
    a.push(0x854E)
    a.label('brk')                                 # the break path's call
    a.call_mem(G_I)
    a.rel(b'\xe9', 'done')                         # jmp done: past the back edge
    a.label('body')
    a.raw(b'\x8d\x54\x24\x10')                     # lea edx, [esp+0x10]
    a.raw(b'\x52')                                 # push edx
    a.push(0x852B)
    a.label('fv')
    a.call_mem(G_FV)
    a.raw(b'\x46')                                 # inc esi
    a.raw(b'\x83\xfe\x03')                         # cmp esi, 3
    a.label('back')
    a.rel(b'\x0f\x8c', 'loop')                     # jl loop: the back edge
    a.label('done')
    a.raw(b'\xc3')
    return a.assemble()


def test_synthetic_loop_member_must_reach_the_back_edge():
    """group_pass marks a call as a loop member only if the loop's back edge
    is reachable from it (the review's mutant Y6 dropped that condition and no
    test noticed: on the retail exe no call sits on a break path)."""
    _need_capstone()
    code, L = _loop_with_break()
    cfg = N.Cfg(N.Decoder(code, 0x5000), 0x5000, set())
    g2fn = {G_I: 'CombinerParameteriNV', G_FV: 'CombinerParameterfvNV'}
    calls = []
    for a in sorted(cfg.insns):
        g = cfg.dec.is_call_through(cfg.insns[a], g2fn)
        if g is not None:
            args = N.recover_args(cfg, a, N.KINDS[g2fn[g]])
            calls.append((a, g2fn[g], tuple(v for v, _ in args), ()))
    assert [c[0] for c in calls] == [L['ngc'], L['brk'], L['fv']]
    assert calls[1][2] == (0x854E, 1)
    assert cfg.back_edges == [(L['back'], L['loop'])]
    entries, loops = N.group_pass(cfg, calls, L['ngc'])
    assert loops == {L['fv']}
    # the break call and the loop body exclude each other: one alternative group
    assert [[c[0] for c in e] for e in entries] == [[L['ngc']], [L['brk'], L['fv']]]
    # old value: membership by the address range and the header's forward reach
    # alone takes the break call in as well
    src, tgt = cfg.back_edges[0]
    body = cfg.forward_reach(tgt)
    old = {a for a, _, _, _ in calls if tgt <= a <= src and a in body}
    assert old == {L['brk'], L['fv']} != loops


def test_synthetic_pointer_rule_needs_call_first():
    _need_capstone()
    a = Asm(0x2000)
    names = {'x': 0x7000, 'y': 0x7010, 'z': 0x7020}
    globs = {'x': 0x8000, 'y': 0x8004, 'z': 0x8008}
    a.push(names['x'])
    a.rel(b'\xe8', 'resolve')
    a.push(names['y'])
    a.raw(b'\xa3' + struct.pack('<I', globs['x']))   # mov [gx], eax
    a.rel(b'\xe8', 'resolve')
    a.push(names['z'])
    a.raw(b'\xa3' + struct.pack('<I', globs['y']))
    a.rel(b'\xe8', 'resolve')
    a.raw(b'\xa3' + struct.pack('<I', globs['z']))
    a.raw(b'\xc3')
    a.org(0x2100)
    a.label('resolve')
    a.raw(b'\x31\xc0\xc2\x04\x00')                   # xor eax, eax; ret 4
    code, L = a.assemble()
    dec = N.Decoder(code, 0x2000)
    right = N.find_pointer_globals(dec, names)
    assert {k: v[0] for k, v in right.items()} == globs
    assert {v[1] for v in right.values()} == {L['resolve']}
    # old value: "the first store after the push" shifts the mapping by one
    buggy = N.find_pointer_globals(dec, names, buggy_first_store=True)
    assert {k: v[0] for k, v in buggy.items()} == {'x': 0x8000, 'y': 0x8000, 'z': 0x8004}


def test_synthetic_refusals():
    _need_capstone()
    # a value argument pushed from a register loaded from memory is refused,
    # where the same push into a pointer slot is recorded as a pointer
    a = Asm(0x3000)
    a.raw(b'\x8b\x15' + struct.pack('<I', 0x9100))   # mov edx, [0x9100]
    a.raw(b'\x52')                                   # push edx
    a.push(0x854E)
    a.label('c')
    a.call_mem(G_I)
    a.raw(b'\xc3')
    code, L = a.assemble()
    cfg = N.Cfg(N.Decoder(code, 0x3000), 0x3000, set())
    with pytest.raises(N.NvxrefError, match='not a constant'):
        N.recover_args(cfg, L['c'], ('pname', 'int'))
    got = N.recover_args(cfg, L['c'], ('pname', 'ptr'))
    assert got[1][0] is None and 'mov edx' in got[1][1]
    # an enum the tables do not know stops the tool instead of reaching the
    # fixture as a number
    with pytest.raises(N.NvxrefError, match='not a mapping enum'):
        N.name_args('FinalCombinerInputNV', (0x8529, 0x852E, 0x1234, 0x1906))
    assert N.name_args('FinalCombinerInputNV', (0x8529, 0x852E, 0x8536, 0x1905)) == [
        'GL_VARIABLE_G_NV', 'GL_SPARE0_NV', 'GL_UNSIGNED_IDENTITY_NV', 'GL_BLUE']


# --- the C transcription in tests/native/test_nvref.c ---------------------------

NVREF_C = os.path.join(REPO, 'tests', 'native', 'test_nvref.c')


def _c_passes(text):
    """{label: [(fn, args)]} from test_nvref.c's PASS_<label> tables."""
    import re
    begin = text.index('/* fixture passes A, P1, P2, P4')
    end = text.index('/* fixture passes (end) */')
    out = {}
    for m in re.finditer(r'static const call_t PASS_(\w+)\[\] = \{(.*?)\n\};',
                         text[begin:end], re.S):
        calls = []
        for fn, args in re.findall(r'(\w+NV)\(([^()]*)\)', m.group(2)):
            vals = []
            for a in (x.strip() for x in args.split(',')):
                vals.append('<ptr>' if a == 'PTR' else int(a) if a.isdigit() else a)
            calls.append((fn, tuple(vals)))
        out[m.group(1)] = calls
    return out


def _fixture_plain(fx, label):
    p = [p for p in fx['passes'] if p['label'] == label][0]
    assert all('alternatives' not in c and not c.get('loop') for c in p['calls'])
    return [_canon(c) for c in p['calls']]


def test_nvref_c_transcribes_the_fixture():
    with open(NVREF_C) as f:
        text = f.read()
    got = _c_passes(text)
    fx = _fixture()
    assert sorted(got) == ['A', 'P1', 'P2', 'P4']
    for label in got:
        assert got[label] == _fixture_plain(fx, label), label   # same calls, same order
    # old value: a transcription with P4's two stage-1 alpha inputs swapped for
    # the RGB portion's would not match
    bad = text.replace('CombinerInputNV(GL_COMBINER1_NV, GL_ALPHA, GL_VARIABLE_B_NV, '
                       'GL_PRIMARY_COLOR_NV', 'CombinerInputNV(GL_COMBINER1_NV, GL_RGB, '
                       'GL_VARIABLE_B_NV, GL_PRIMARY_COLOR_NV', 1)
    assert bad != text
    assert _c_passes(bad)['P4'] != _fixture_plain(fx, 'P4')
