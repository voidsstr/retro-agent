"""Mutation runs for design steps S0a/S0b/S0c (nvxref, nvref, nvspec_model).
Every mutant is applied to a COPY of the files in a mirror tree in the
scratchpad; the worktree is only read.

    python3 mutate.py [--log PATH] [--old-tests DIR] [MUTANT_ID ...]

--old-tests DIR takes the three test files (test_nvxref.py,
test_nvspec_model.py, test_nvref.c) from DIR instead of the worktree, with the
worktree's sources: the run that shows a mutant survived the tests as they were
before a fix. The R/Y/Z mutants are the adversarial review's (2026-12-22),
added with the tests that kill them; the review's own logs showed R3, R11,
R12, R20, Y6, Z1 and Z17-Z19 surviving."""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import time

SRC = '/home/voidsstr/development/retro-agent/.claude/worktrees/q2once'
MIR = '/tmp/claude-1000/s/853737761776/scratchpad/mut/repo'
OUT = '/tmp/claude-1000/s/853737761776/scratchpad/mut/mutation.log'
TEST_FILES = ('tests/python/test_nvxref.py', 'tests/python/test_nvspec_model.py',
              'tests/native/test_nvref.c')
OLD_TESTS = None
FILES = ['tests/pytest.ini', 'tests/python/test_nvxref.py',
         'tests/python/test_nvspec_model.py', 'tests/native/nvref.h',
         'tests/native/test_nvref.c', 'tests/native/munit.h',
         'voodoo-cleanroom/tools/nvxref.py', 'voodoo-cleanroom/tools/nvspec_model.py',
         'voodoo-cleanroom/tools/fixtures/nv10_retail_calls.json']
PRISTINE = {}


def mirror():
    if os.path.isdir(MIR):
        shutil.rmtree(MIR)
    for rel in FILES:
        dst = os.path.join(MIR, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        root = OLD_TESTS if (OLD_TESTS and rel in TEST_FILES) else SRC
        shutil.copyfile(os.path.join(root, rel), dst)
        with open(dst) as fh:
            PRISTINE[rel] = fh.read()
    os.makedirs(os.path.join(MIR, 'tests', 'native', 'stubs'), exist_ok=True)


def run_pytest(test):
    cmd = [sys.executable, '-m', 'pytest', '-p', 'no:cacheprovider',
           '-c', os.path.join(MIR, 'tests', 'pytest.ini'),
           '--rootdir', os.path.join(MIR, 'tests'), os.path.join(MIR, 'tests', 'python', test)]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=600,
                       cwd=os.path.join(MIR, 'tests'))
    out = p.stdout + p.stderr
    failed = sorted(set(re.findall(r'(?:FAILED|ERROR) \S*?::(\w+)', out)))
    m = re.search(r'(\d+) passed', out)
    f = re.search(r'(\d+) failed', out)
    e = re.search(r'(\d+) error', out)
    summary = '%s passed, %s failed, %s errors' % (m.group(1) if m else 0,
                                                    f.group(1) if f else 0,
                                                    e.group(1) if e else 0)
    if p.returncode != 0 and not failed:
        failed = ['<collection/import: rc %d>' % p.returncode]
    return failed, summary, out


UBSAN = ['-fsanitize=undefined,float-cast-overflow', '-fno-sanitize-recover=all']


def run_c(sanitize=False):
    """The C suite as run_all.sh builds it; with sanitize=True the same build
    under UBSan with float-cast-overflow, which aborts at the first undefined
    conversion. Line-buffered (stdbuf) so the [ ok ] lines printed before an
    abort survive and the abort is charged to the test that was running."""
    exe = os.path.join(MIR, 'test_nvref_ub' if sanitize else 'test_nvref')
    if os.path.exists(exe):
        os.remove(exe)
    cc = subprocess.run(['gcc', '-std=c11', '-O0', '-g', '-Wall'] + (UBSAN if sanitize else []) +
                        ['-I', os.path.join(MIR, 'tests', 'native'),
                         '-I', os.path.join(MIR, 'tests', 'native', 'stubs'),
                         os.path.join(MIR, 'tests', 'native', 'test_nvref.c'), '-lm',
                         '-o', exe], capture_output=True, text=True)
    if cc.returncode != 0:
        return ['<does not compile>'], 'compile error', cc.stderr
    warn = 'warnings: %d' % cc.stderr.count('warning:')
    try:
        p = subprocess.run(['stdbuf', '-oL', exe], capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return ['<timeout>'], 'timeout', ''
    out = p.stdout + p.stderr
    failed = sorted(set(re.findall(r'\[FAIL\] (\w+)', out)))
    m = re.search(r'(\d+)/(\d+) tests passed', out)
    ub = re.search(r'runtime error: (.*)', out)
    summary = ('%s/%s passed, rc %d, %s' % (m.group(1), m.group(2), p.returncode, warn)
               if m else 'rc %d (abort%s), %s' % (p.returncode,
                                                  ': UBSan "%s"' % ub.group(1) if ub else '',
                                                  warn))
    if p.returncode != 0 and not failed:
        order = re.findall(r'^\s*RUN\((\w+)\);', PRISTINE[TESTC], re.M)
        done = re.findall(r'\[(?: ok |FAIL)\] (\w+)', out)
        nxt = order[len(done)] if len(done) < len(order) else None
        failed = [nxt] if nxt else ['<crash rc %d>' % p.returncode]
    return failed, summary, out


SUITES = {'nvxref': lambda: run_pytest('test_nvxref.py'),
          'nvspec': lambda: run_pytest('test_nvspec_model.py'),
          'nvref': run_c,
          'nvref_ub': lambda: run_c(sanitize=True)}

NVXREF = 'voodoo-cleanroom/tools/nvxref.py'
FIXTURE = 'voodoo-cleanroom/tools/fixtures/nv10_retail_calls.json'
NVREF = 'tests/native/nvref.h'
TESTC = 'tests/native/test_nvref.c'
SPEC = 'voodoo-cleanroom/tools/nvspec_model.py'

SEQ_GENERAL = '''static inline void nvr_general(const nvr_state *s, int st, float r[NVR_NREG][4])
{
   int po, k, c;
   for (po = FIRST; po != END; po += STEP) {      /* MUTANT: portion by portion */
      float v[4][3], res[3][3], ab[3], cd[3];
      float sel = r[NVR_R_SPARE0][3];
      const nvr_output_t *o = &s->out[st][po];
      unsigned dst[3];
      for (k = 0; k < 4; k++)
         nvr_fetch(&s->in[st][po][k], po, r, v[k]);
      for (c = 0; c < 3; c++) {
         ab[c] = o->ab_dot ? nvr_dot3(v[0], v[1]) : v[0][c] * v[1][c];
         cd[c] = o->cd_dot ? nvr_dot3(v[2], v[3]) : v[2][c] * v[3][c];
      }
      for (c = 0; c < 3; c++) {
         float sm;
         if (!o->mux)
            sm = ab[c] + cd[c];
         else if (nvr_isnan(sel))
            sm = NAN;
         else
            sm = sel >= 0.5f ? cd[c] : ab[c];
         res[0][c] = nvr_out_op(ab[c], o);
         res[1][c] = nvr_out_op(cd[c], o);
         res[2][c] = nvr_out_op(sm, o);
      }
      dst[0] = o->ab; dst[1] = o->cd; dst[2] = o->sum;
      for (k = 0; k < 3; k++) {
         int ri;
         if (dst[k] == NVR_DISCARD)
            continue;
         ri = nvr_reg_index(dst[k]);
         if (po == 0)
            for (c = 0; c < 3; c++)
               r[ri][c] = res[k][c];
         else
            r[ri][3] = res[k][0];
      }
   }
}

'''


def seq_general(order):
    first, end, step = ('0', '2', '1') if order == 'rgb' else ('1', '-1', '-1')
    code = SEQ_GENERAL.replace('FIRST', first).replace('END', end).replace('STEP', step)

    def apply(text):
        a = text.index('static inline void nvr_general(')
        b = text.index('/* a final-combiner RGB variable')
        return text[:a] + code + text[b:]
    return apply


def drop_alternatives(text):
    a = text.index('   {"alternatives": [\n')
    first = text.index('    {"fn"', a)
    first_end = text.index('\n', first)
    b = text.index('   ]},\n', a) + len('   ]},\n')
    line = text[first:first_end].rstrip(',')
    return text[:a] + ' ' + line.strip().join(['  ', ',\n']) + text[b:]


MUTANTS = [
    # --- S0a nvxref (tool and fixture) -------------------------------------
    ('X1', 'nvxref', NVXREF, 'the backward walk ignores jump-target predecessors',
     '        if not linear:\n            return self.pred.get(a, [])',
     '        if False:\n            return self.pred.get(a, [])'),
    ('X2', 'nvxref', NVXREF, 'arguments returned last-pushed first',
     '    return sorted(results, key=repr)[0]\n',
     '    return tuple(reversed(sorted(results, key=repr)[0]))\n'),
    ('X3', 'nvxref', NVXREF, 'pointer rule without "call first": first mov [X], eax',
     '(resolver is not None or buggy_first_store)', 'True'),
    ('X4', 'nvxref', FIXTURE, "fixture: P4 stage 0 output without x2 / -1/2",
     '"GL_SCALE_BY_TWO_NV", "GL_BIAS_BY_NEGATIVE_ONE_HALF_NV", "GL_TRUE"',
     '"GL_NONE", "GL_NONE", "GL_TRUE"'),
    ('X5', 'nvxref', FIXTURE, "fixture: P4's stage-1 RGB output dropped",
     '   {"fn": "CombinerOutputNV", "args": ["GL_COMBINER1_NV", "GL_RGB", '
     '"GL_PRIMARY_COLOR_NV", "GL_DISCARD_NV", "GL_DISCARD_NV", "GL_NONE", "GL_NONE", '
     '"GL_FALSE", "GL_FALSE", "GL_FALSE"]},\n', ''),
    ('X6', 'nvxref', FIXTURE, 'fixture: the three B alternatives merged into one call',
     drop_alternatives, None),
    ('X7', 'nvxref', NVXREF, 'no function region: the walk follows the tail jump',
     '        self.limit = min(later) if later else dec.end',
     '        self.limit = dec.end'),
    ('X8', 'nvxref', FIXTURE, "fixture: P3/P5's loop flag dropped",
     ', "loop": true}', '}'),
    ('X9', 'nvxref', FIXTURE, 'fixture: an address in place of <ptr>',
     '["GL_CONSTANT_COLOR0_NV", "<ptr>"]', '["GL_CONSTANT_COLOR0_NV", "0x138ae7c"]'),
    ('X10', 'nvxref', NVXREF, 'an unknown enum value is written as hex, not refused',
     "            if name is None:\n                raise NvxrefError('%s: %#x is not a %s "
     "enum' % (fn, v, kind))",
     "            if name is None:\n                name = '%#x' % v"),
    ('X11', 'nvxref', NVXREF, 'calls inside the loop are not marked',
     '                loops.add(a)', '                pass'),
    ('X12', 'nvxref', TESTC, "test_nvref.c: P2's G transcribed with ALPHA, not BLUE",
     'FinalCombinerInputNV(GL_VARIABLE_G_NV, GL_SPARE0_NV, GL_UNSIGNED_IDENTITY_NV, GL_BLUE)',
     'FinalCombinerInputNV(GL_VARIABLE_G_NV, GL_SPARE0_NV, GL_UNSIGNED_IDENTITY_NV, GL_ALPHA)'),
    ('X12c', 'nvref', TESTC, "the same mutant, seen by the C test",
     'FinalCombinerInputNV(GL_VARIABLE_G_NV, GL_SPARE0_NV, GL_UNSIGNED_IDENTITY_NV, GL_BLUE)',
     'FinalCombinerInputNV(GL_VARIABLE_G_NV, GL_SPARE0_NV, GL_UNSIGNED_IDENTITY_NV, GL_ALPHA)'),
    # --- S0b nvref.h ------------------------------------------------------------
    ('N1', 'nvref', NVREF, 'bias after scale',
     'return nvr_clampf((x + b) * nvr_scale_of(o->scale), -1.0f, 1.0f);',
     'return nvr_clampf(x * nvr_scale_of(o->scale) + b, -1.0f, 1.0f);'),
    ('N2', 'nvref', NVREF, 'mux sense reversed (pre 2000-08-11)',
     'sm = sel >= 0.5f ? cd[c] : ab[c];', 'sm = sel >= 0.5f ? ab[c] : cd[c];'),
    ('N3', 'nvref', NVREF, 'AB dot not replicated: component products',
     'ab[c] = o->ab_dot ? nvr_dot3(v[po][0], v[po][1]) : v[po][0][c] * v[po][1][c];',
     'ab[c] = v[po][0][c] * v[po][1][c];'),
    ('N4', 'nvref', NVREF, 'UNSIGNED_IDENTITY without the clamp at 0',
     'case NVR_UNSIGNED_IDENTITY: return nvr_max0(e);',
     'case NVR_UNSIGNED_IDENTITY: return e;'),
    ('N5', 'nvref', NVREF, 'FOG alpha 0 with fog off (2000-04-04 history reading)',
     'r[NVR_R_FOG][3] = f->fog_enabled ? f->fog_factor : 1.0f;',
     'r[NVR_R_FOG][3] = f->fog_enabled ? f->fog_factor : 0.0f;'),
    ('N6', 'nvref', NVREF, 'initial B = TEXTURE#, UNSIGNED_IDENTITY (pre 2000-10-31)',
     'nvr_input_t b = { NVR_ZERO, NVR_UNSIGNED_INVERT, use };',
     'nvr_input_t b = { NVR_TEXTURE0 + st, NVR_UNSIGNED_IDENTITY, use };'),
    ('N7', 'nvref', NVREF, 'final RGB without min(., 1)',
     'out[c] = (nvr_isnan(x) || x <= 1.0f) ? x : 1.0f;', 'out[c] = x;'),
    ('N8', 'nvref', NVREF, 'COLOR_SUM_CLAMP ignored (never clamps)',
     '         if (s->color_sum_clamp)\n', '         if (0)\n'),
    ('N9', 'nvref', NVREF, 'ngc = MAX rejected (the Errors-section reading)',
     'return (n < 1 || n > NVR_MAX_GENERAL)', 'return (n < 1 || n >= NVR_MAX_GENERAL)'),
    ('N10', 'nvref', NVREF, 'portions run one after the other, RGB first (alpha reads '
     "RGB's writes)", seq_general('rgb'), None),
    ('N11', 'nvref', NVREF, 'BLUE usage ignored on the alpha portion',
     'v[0] = nvr_map(in->mapping, in->usage == NVR_BLUE ? r[ri][2] : r[ri][3]);',
     'v[0] = nvr_map(in->mapping, r[ri][3]);'),
    ('N12', 'nvref', NVREF, "portions one after the other, alpha first (the mux reads the "
     "stage's own SPARE0.a)", seq_general('alpha'), None),
    ('N13', 'nvref', NVREF, 'undefined registers read as 0, not NaN',
     '         r[i][c] = NAN;', '         r[i][c] = 0.0f;'),
    ('N14', 'nvref', NVREF, 'CombinerInputNV stores before its semantic check',
     '   if (e != NVR_NO_ERROR)\n      return e;\n   v.input = input;\n   v.mapping = mapping;\n'
     '   v.usage = usage;\n   s->in[stage - NVR_COMBINER0][portion == NVR_ALPHA][variable - '
     'NVR_VARIABLE_A] = v;\n',
     '   v.input = input;\n   v.mapping = mapping;\n   v.usage = usage;\n'
     '   if (stage >= NVR_COMBINER0 && stage < NVR_COMBINER0 + NVR_MAX_GENERAL &&\n'
     '       variable >= NVR_VARIABLE_A && variable <= NVR_VARIABLE_A + 3)\n'
     '      s->in[stage - NVR_COMBINER0][portion == NVR_ALPHA][variable - NVR_VARIABLE_A] = v;\n'
     '   if (e != NVR_NO_ERROR)\n      return e;\n'),
    ('N15', 'nvref', NVREF, 'E_TIMES_F from the unmapped registers',
     '      ef[c] = E[c] * F[c];',
     '      ef[c] = r[nvr_reg_index(s->fin[4].input)][c] * '
     'r[nvr_reg_index(s->fin[5].input)][c];'),
    ('N16', 'nvref', NVREF, 'nvr_eval evaluates a state the spec rejects',
     '   if (nvr_state_check(s) != NVR_NO_ERROR)\n      return -1;',
     '   if (0)\n      return -1;'),
    ('N17', 'nvref', NVREF, 'Table .2: an ALPHA texel replicated to RGB',
     'out[0] = out[1] = out[2] = 0.0f; out[3] = t[3]; return 0;',
     'out[0] = out[1] = out[2] = out[3] = t[3]; return 0;'),
    ('N18', 'nvref', NVREF, 'constant colours not clamped to [0, 1]',
     '= nvr_clampf(p[i], 0.0f, 1.0f);', '= p[i];'),
    ('N19', 'nvref', NVREF, "final G's BLUE usage ignored",
     'out[3] = nvr_map(G->mapping, G->usage == NVR_BLUE ? r[ri][2] : r[ri][3]);',
     'out[3] = nvr_map(G->mapping, r[ri][3]);'),
    ('N20', 'nvref', NVREF, 'dot product with a sum refused (pre-2003 error)',
     '   if (portion == NVR_ALPHA && (ab_dot || cd_dot))\n      return NVR_INVALID_VALUE;\n',
     '   if (portion == NVR_ALPHA && (ab_dot || cd_dot))\n      return NVR_INVALID_VALUE;\n'
     '   if ((ab_dot || cd_dot) && sum != NVR_DISCARD)\n      return NVR_INVALID_OPERATION;\n'),
    ('N21', 'nvref', NVREF, 'every stage runs, whatever NUM_GENERAL_COMBINERS says',
     '   for (st = 0; st < s->num_general; st++)\n      nvr_general(s, st, r);',
     '   for (st = 0; st < NVR_MAX_GENERAL; st++)\n      nvr_general(s, st, r);'),
    ('N22', 'nvref', NVREF, 'fog usage error checked on the portion (pre 2000-06-08)',
     '   if (usage == NVR_ALPHA && input == NVR_FOG)',
     '   if ((usage == NVR_ALPHA || portion == NVR_ALPHA) && input == NVR_FOG)'),
    # --- S0c nvspec_model.py ----------------------------------------------------
    ('S1', 'nvspec', SPEC, 'f with the bias after the scale',
     '    p = np.clip(2.0 * x - 1.0, -1.0, 1.0)', '    p = np.clip(2.0 * x - 0.5, -1.0, 1.0)'),
    ('S2', 'nvspec', SPEC, 'the f = 1/2 crossing solved with sqrt 2',
     '    x = (2.0 + math.sqrt(3.0)) / 4.0', '    x = (2.0 + math.sqrt(2.0)) / 4.0'),
    ('S3', 'nvspec', SPEC, 'no x4 rule: G clipped at 2 up to 75 degrees',
     '    if theta0 <= 75.0:\n        return 75.0, 4', '    if theta0 <= 75.0:\n        return 75.0, 2'),
    ('S4', 'nvspec', SPEC, 'R_c without the 3-degree margin',
     '    return math.tan(math.radians(min(c + 3.0, 80.0)))',
     '    return math.tan(math.radians(min(c, 80.0)))'),
    ('S5', 'nvspec', SPEC, 'bilinear without the half-texel offset',
     '    x = (np.asarray(u) + R) / (2.0 * R) * n - 0.5\n    y = (np.asarray(v) + R) / (2.0 * R) * n - 0.5',
     '    x = (np.asarray(u) + R) / (2.0 * R) * n\n    y = (np.asarray(v) + R) / (2.0 * R) * n'),
    ('S6', 'nvspec', SPEC, 'ratio expanded without repeating its top bits',
     '    return (v6 << 2) | (v6 >> 4)', '    return v6 << 2'),
    ('S7', 'nvspec', SPEC, 'ratio truncated to 5 bits',
     ').astype(np.int64) >> 2', ').astype(np.int64) >> 3 << 1'),
    ('S8', 'nvspec', SPEC, 'tilt law median 10 degrees', 'MEDIAN_TILT = 19.6', 'MEDIAN_TILT = 10.0'),
    ('S9', 'nvspec', SPEC, 'effective table rounded, not truncated (pooled)',
     "                    ways['effective'] = np.floor(sample_dir(etab, eR, H) + 1e-9) / 255.0",
     "                    ways['effective'] = np.round(sample_dir(etab, eR, H)) / 255.0"),
    ('S10', 'nvspec', SPEC, 'normals not stored as 8-bit texels',
     '    return expand(texel(n))', '    return n'),
    ('S11', 'nvspec', SPEC, 'F > 0.1 tested on the 0-1 scale (dense)',
     '        lit = want > 25.5', '        lit = want > 0.1'),
    ('S12', 'nvspec', SPEC, 'no zero outer ring',
     '    tab[0, :] = tab[-1, :] = tab[:, 0] = tab[:, -1] = 0\n', ''),
    ('S13', 'nvspec', SPEC, '4096 normals per set',
     "def make_normals(seed=SEEDS['normals'], count=256,",
     "def make_normals(seed=SEEDS['normals'], count=4096,"),
    ('S14', 'nvspec', SPEC, 'no G = 1 fallback for the flat normal (single lobe)',
     '    G = f(N @ h0) / denom if denom >= 1.0 / 16.0 else np.ones(len(N))',
     '    G = f(N @ h0) / max(denom, 1e-6)'),
    ('S15', 'nvspec', SPEC, 'served band not widened by the 10-degree spread',
     "    return (max(0.0, lo - 10.0) if lo else 0.0), (hi + 10.0 if c != LOBES[-1] else hi)",
     '    return lo, hi'),
    ('S16', 'nvspec', SPEC, 'GeForce2 F rounded, not truncated',
     '    return np.floor(F * 255.0 + 1e-9) / 255.0', '    return np.round(F * 255.0) / 255.0'),
    # --- the adversarial review (2026-12-22): its surviving mutants, and the
    # --- neighbours of each fix ------------------------------------------------
    ('R3', 'nvref', NVREF, 'ALPHA usage ignored on the RGB portion (review)',
     '         v[c] = nvr_map(in->mapping, in->usage == NVR_RGB ? r[ri][c] : r[ri][3]);',
     '         v[c] = nvr_map(in->mapping, r[ri][c]);'),
    ('R11', 'nvref', NVREF, 'ab == sum not refused (review)',
     '(ab != NVR_DISCARD && (ab == cd || ab == sum))', '(ab != NVR_DISCARD && (ab == cd))'),
    ('R12', 'nvref', NVREF, 'ngc from a float truncated, not rounded (review)',
     '      n = (int) floorf(p[0] + 0.5f);', '      n = (int) p[0];'),
    ('R12g', 'nvref_ub', NVREF, 'the range check before the conversion removed: the code '
     'before the review (NaN cast to int); UBSan build',
     '      if (!(p[0] >= 0.5f && p[0] < (float) NVR_MAX_GENERAL + 0.5f))\n'
     '         return NVR_INVALID_VALUE;\n', ''),
    ('R12g-plain', 'nvref', NVREF, 'the same, plain build: its NaN case is invisible here '
     '(x86-64 cvttss2si gives INT_MIN, refused by accident), but 0x1.fffffep-2 is not: '
     'floorf(x + 0.5f) rounds it up to 1, accepted',
     '      if (!(p[0] >= 0.5f && p[0] < (float) NVR_MAX_GENERAL + 0.5f))\n'
     '         return NVR_INVALID_VALUE;\n', ''),
    ('R12n', 'nvref_ub', NVREF, 'the range check written so NaN passes it; UBSan build',
     '      if (!(p[0] >= 0.5f && p[0] < (float) NVR_MAX_GENERAL + 0.5f))',
     '      if (p[0] < 0.5f || p[0] >= (float) NVR_MAX_GENERAL + 0.5f)'),
    ('R12n-plain', 'nvref', NVREF, 'the same, plain build: EXPECTED TO SURVIVE (only NaN gets '
     'through, and (int) NaN is INT_MIN on x86-64, refused by accident; R12n is its UBSan run)',
     '      if (!(p[0] >= 0.5f && p[0] < (float) NVR_MAX_GENERAL + 0.5f))',
     '      if (p[0] < 0.5f || p[0] >= (float) NVR_MAX_GENERAL + 0.5f)'),
    ('R12u', 'nvref_ub', NVREF, 'the range check without its upper bound (1e30 and +inf '
     'reach the conversion); UBSan build',
     '      if (!(p[0] >= 0.5f && p[0] < (float) NVR_MAX_GENERAL + 0.5f))',
     '      if (!(p[0] >= 0.5f))'),
    ('R20', 'nvref', NVREF, 'UNSIGNED_INVERT without its clamp at 1 (review)',
     '   case NVR_UNSIGNED_INVERT:   return 1.0f - nvr_clampf(e, 0.0f, 1.0f);',
     '   case NVR_UNSIGNED_INVERT:   return 1.0f - nvr_max0(e);'),
    ('Y6', 'nvxref', NVXREF, 'a loop member need not reach the back edge (review)',
     'if tgt <= a <= src and a in body and src in cfg.forward_reach(a):',
     'if tgt <= a <= src and a in body:'),
    ('Z1', 'nvspec', SPEC, 'ratio product rounded, not truncated (review)',
     '    out = np.floor(table_val * e8 * shift / 255.0 + 1e-9)',
     '    out = np.round(table_val * e8 * shift / 255.0)'),
    ('Z1c', 'nvspec', SPEC, 'ratio product not clamped at 255',
     '    return np.minimum(out, 255.0) / 255.0', '    return out / 255.0'),
    ('Z17', 'nvspec', SPEC, 'the 60-degree lobe at 64x64 (review)',
     'CHOSEN_SIZE = {31.4: 64, 45.0: 64, 60.0: 128, 75.0: 128}',
     'CHOSEN_SIZE = {31.4: 64, 45.0: 64, 60.0: 64, 75.0: 128}'),
    ('Z18', 'nvspec', SPEC, 'the 75-degree lobe at 64x64 (review)',
     'CHOSEN_SIZE = {31.4: 64, 45.0: 64, 60.0: 128, 75.0: 128}',
     'CHOSEN_SIZE = {31.4: 64, 45.0: 64, 60.0: 128, 75.0: 64}'),
    ('Z19', 'nvspec', SPEC, 'every lobe at 64x64, the first draft (review)',
     'CHOSEN_SIZE = {31.4: 64, 45.0: 64, 60.0: 128, 75.0: 128}',
     'CHOSEN_SIZE = {31.4: 64, 45.0: 64, 60.0: 64, 75.0: 64}'),
    ('Z22', 'nvspec', SPEC, "the pipeline's tables ignore their size (always 64x64)",
     '        n = self.sizes.get(c, 128) if n is None else n',
     '        n = 64 if n is None else n'),
    ('ZINJ', 'nvspec', SPEC, "VALUE INJECTION, not a code slip: the design's 0.66 put in "
     'for G-clipped-at-2 at 70/2 (the pre-review bound ended at 0.66)',
     '        out.append(row)\n    return out\n',
     "        if kind == 'wide' and cell == (70, 2):\n"
     "            row['energy_clip2'] = 0.66\n"
     '        out.append(row)\n    return out\n'),
]


def apply(rel, old, new):
    text = PRISTINE[rel]
    if callable(old):
        mutated = old(text)
    else:
        n = text.count(old)
        if n != 1:
            raise SystemExit('mutant target found %d times in %s: %r' % (n, rel, old[:80]))
        mutated = text.replace(old, new)
    assert mutated != text
    with open(os.path.join(MIR, rel), 'w') as fh:
        fh.write(mutated)


def restore(rel):
    with open(os.path.join(MIR, rel), 'w') as fh:
        fh.write(PRISTINE[rel])


def main():
    global OUT, OLD_TESTS
    args = sys.argv[1:]
    while args and args[0].startswith('--'):
        opt = args.pop(0)
        if opt == '--log':
            OUT = args.pop(0)
        elif opt == '--old-tests':
            OLD_TESTS = args.pop(0)
        else:
            raise SystemExit('unknown option %s' % opt)
    only = set(args)
    unknown = only - {m[0] for m in MUTANTS}
    if unknown:
        raise SystemExit('unknown mutant(s): %s' % ', '.join(sorted(unknown)))
    mirror()
    log = []
    log.append('mutation runs, %s, mirror %s' % (time.strftime('%Y-%m-%d %H:%M'), MIR))
    for rel in FILES:
        with open(os.path.join(MIR, rel), 'rb') as fh:
            log.append('  input %s %s%s' % (hashlib.md5(fh.read()).hexdigest(), rel,
                                            '  (OLD TEST, from %s)' % OLD_TESTS
                                            if OLD_TESTS and rel in TEST_FILES else ''))
    base = {}
    for name, fn in SUITES.items():
        failed, summary, out = fn()
        base[name] = failed
        log.append('BASELINE %-7s %s%s' % (name, summary, '' if not failed else
                                           '  FAILING: %s' % failed))
        if failed:
            print('\n'.join(log))
            print(out[-3000:])
            raise SystemExit('baseline not green')
    killed_by = {}
    survivors = []
    for mid, suite, rel, desc, old, new in MUTANTS:
        if only and mid not in only:
            continue
        apply(rel, old, new)
        try:
            failed, summary, out = SUITES[suite]()
        finally:
            restore(rel)
        verdict = 'KILLED' if failed else 'SURVIVED'
        if not failed:
            survivors.append(mid)
        for t in failed:
            killed_by.setdefault((suite, t), []).append(mid)
        log.append('%-5s %-6s %-8s %s | %s | %s%s' % (
            mid, suite, verdict, rel.split('/')[-1], desc, summary,
            '' if not failed else ' | failing: ' + ', '.join(failed)))
        print(log[-1], flush=True)
    log.append('')
    log.append('per test: the mutants that kill it%s' % (' (this subset)' if only else ''))
    tests = {}
    for suite, fn in (('nvxref', 'test_nvxref.py'), ('nvspec', 'test_nvspec_model.py')):
        src = PRISTINE['tests/python/' + fn]
        tests[suite] = re.findall(r'^def (test_\w+)', src, re.M)
    tests['nvref'] = re.findall(r'^\s*RUN\((\w+)\);', PRISTINE[TESTC], re.M)
    unkilled = []
    for suite, names in tests.items():
        for t in names:
            ks = killed_by.get((suite, t), []) + (killed_by.get(('nvref_ub', t), [])
                                                   if suite == 'nvref' else [])
            if not ks:
                unkilled.append('%s::%s' % (suite, t))
            log.append('  %-7s %-58s %s' % (suite, t, ', '.join(ks) or 'NONE'))
    log.append('')
    log.append('mutants: %d, killed %d, survived %d (%s)' % (
        len([m for m in MUTANTS if not only or m[0] in only]),
        len([m for m in MUTANTS if not only or m[0] in only]) - len(survivors),
        len(survivors), ', '.join(survivors) or 'none'))
    if only:
        log.append('subset run (%d mutants named): which tests no mutant kills is judged by '
                   'the full run only' % len(only))
    else:
        log.append('tests killed by no mutant: %s' % (', '.join(unkilled) or 'none'))
    with open(OUT, 'w') as fh:
        fh.write('\n'.join(log) + '\n')
    print('\n'.join(log[-(len(log) - len(log) + 60):]))


if __name__ == '__main__':
    main()
