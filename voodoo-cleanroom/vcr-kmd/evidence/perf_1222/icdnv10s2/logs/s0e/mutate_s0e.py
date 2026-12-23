"""Mutation runs for DOOM 3 NV10 step S0e (nv10_trace_check.py, nv10_trace_reduce.py,
nv10s0e_d3wine.sh, tests/python/test_nv10_trace.py and this evidence folder), 2026-12-23,
clean-room lane. Our own code (MIT, as the ICD).

Every mutant is applied to a COPY of the files in a mirror tree in the scratchpad; the worktree
is only read. The mirror holds no tools/glide3rec_gen.py, so a harness mutant that lets a run
through stops at the recorder's build, before gcc or Docker.

    python3 mutate_s0e.py [--log PATH] [--check-targets] [MUTANT_ID ...]

A mutant is KILLED when at least one test fails. The log ends with, for every test, the mutants
that kill it: each test must be killed by at least one.

Round 1 (mutation_round1.log) ran C1-C49, K1-K2 and R1-R10 on S0e as first finished. Round 2
(mutation.log) runs them again on the fixed files, with the review's own mutants (A1-A37, B1-B4,
from its rmut.py: 38 of the 41 survived the tests the review saw, review_reverify.log) and new
ones for the review's findings: F1 state rules (S, BL, AR, AU, V, AC, DF), F2 lightlike and list
naming (L, LK), F3 what is not judged (CU), F5 the harness (H), F6 the licence line (LI) and the
evidence README and MD5SUMS (D, M)."""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import time

SRC = '/home/voidsstr/development/retro-agent/.claude/worktrees/q2once'
MIR = '/tmp/claude-1000/s/853737761776/scratchpad/nv10s2/s0e/mut/repo'
OUT = os.path.join(SRC, 'voodoo-cleanroom/vcr-kmd/evidence/perf_1222/icdnv10s2/logs/s0e/'
                        'mutation.log')
TEST = 'tests/python/test_nv10_trace.py'
CHK = 'voodoo-cleanroom/tools/nv10_trace_check.py'
RED = 'voodoo-cleanroom/tools/nv10_trace_reduce.py'
SH = 'voodoo-cleanroom/tools/nv10s0e_d3wine.sh'
EVI = 'voodoo-cleanroom/vcr-kmd/evidence/perf_1222/icdnv10s2/logs/s0e'
README = EVI + '/README.md'
SUMS = EVI + '/MD5SUMS'
CODE = ['tests/pytest.ini', TEST, CHK, RED, SH,
        'voodoo-cleanroom/tools/fixtures/nv10_retail_calls.json',
        'voodoo-cleanroom/tools/fixtures/nv10_live_demo1.trace']
FILES = CODE + sorted(EVI + '/' + f for f in os.listdir(os.path.join(SRC, EVI))
                      if os.path.isfile(os.path.join(SRC, EVI, f)))
PRISTINE = {}


def mirror():
    if os.path.isdir(MIR):
        shutil.rmtree(MIR)
    for rel in FILES:
        dst = os.path.join(MIR, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(os.path.join(SRC, rel), dst)
        with open(dst, newline='') as fh:
            PRISTINE[rel] = fh.read()


def run_pytest():
    """one pytest run in the mirror, with NO bytecode cache: a mutant and the file it replaces
    can have the same size and the same mtime second (a run takes under a second), and Python
    then loads the previous run's stale .pyc - the first run of this script charged mutants
    with their predecessors' kills that way (C48 with C47's, every R mutant with C49's)"""
    for root, dirs, _ in os.walk(MIR):
        for d in list(dirs):
            if d == '__pycache__':
                shutil.rmtree(os.path.join(root, d))
                dirs.remove(d)
    cmd = [sys.executable, '-B', '-m', 'pytest', '-p', 'no:cacheprovider',
           '-c', os.path.join(MIR, 'tests', 'pytest.ini'),
           '--rootdir', os.path.join(MIR, 'tests'), os.path.join(MIR, TEST)]
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=600,
                       cwd=os.path.join(MIR, 'tests'), env=env)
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


def target(rel, old, new):
    """old and new as text; a callable old computes both from the mirrored file (README
    passages and MD5SUMS lines, whose exact bytes change whenever the evidence does)"""
    if callable(old):
        return old(PRISTINE[rel])
    return old, new


def apply(rel, old, new):
    text = PRISTINE[rel]
    old, new = target(rel, old, new)
    n = text.count(old)
    if n != 1:
        raise SystemExit('mutant target found %d times in %s: %r' % (n, rel, old[:80]))
    mutated = text.replace(old, new)
    assert mutated != text
    with open(os.path.join(MIR, rel), 'w', newline='') as fh:
        fh.write(mutated)


def restore(rel):
    with open(os.path.join(MIR, rel), 'w', newline='') as fh:
        fh.write(PRISTINE[rel])


MUTANTS = [
    # --- the checker: design section 2's state ---------------------------------------------
    ('C1', CHK, "the translucent list's depth function is the design's literal LESS",
     "TRANSLUCENT_DEPTH = 'LEQUAL'", "TRANSLUCENT_DEPTH = 'LESS'"),
    ('C2', CHK, 'the translucent list may use any stencil function',
     "    if lk == 'translucent' and sten[1] != 'ALWAYS':", "    if False:"),
    ('C3', CHK, "P1's current coordinate read at S (component 0), not T",
     "t = _cur(s, 'cur.tc0', 1, 0.5)", "t = _cur(s, 'cur.tc0', 0, 0.0)"),
    ('C4', CHK, "P2's primary colour recorded but not judged",
     "                if s['cur.col'] != '0,0,0,1':", "                if False:"),
    ('C5', CHK, "P3/P5's unit 1 texgen: S and T are enough",
     "        if g1 != {'s': 'obj', 't': 'obj', 'q': 'obj'}:\n            pr.append('P3/P5 unit 1",
     "        if not {'s', 't'} <= set(g1):\n            pr.append('P3/P5 unit 1"),
    ('C6', CHK, "P4's unit-1 array judged by its GL stride (0 or 16), not its bytes",
     "tc1[3] != 16:\n            pr.append('P4 unit 1 array",
     "tc1[2] not in (0, 16):\n            pr.append('P4 unit 1 array"),
    ('C7', CHK, 'P2 colour recorded for P4 draws, not P2',
     "            if skind == 'bump_l':", "            if skind == 'spec':"),
    # --- the checker: lists and lights ------------------------------------------------------
    ('C8', CHK, 'one list may mix depth or stencil functions',
     "            elif b['kind'] != lk or b['stencil'] != sten:", "            elif False:"),
    ('C9', CHK, 'a draw with combiners off inside a list is accepted',
     "        if ctx.inside:\n            self.p.add('lists', seq, 'a draw with combiners off",
     "        if False:\n            self.p.add('lists', seq, 'a draw with combiners off"),
    ('C10', CHK, 'a translucent list does not end the light',
     "        if b['kind'] == 'translucent':\n            ctx.after_translucent = True",
     "        if b['kind'] == 'translucent':\n            pass"),
    ('C11', CHK, 'a shadow is allowed after the global list (a third list is the limit)',
     "        elif ctx.sten_lists >= 2:", "        elif ctx.sten_lists > 2:"),
    ('C12', CHK, "a shadow in the view's segment (before its light's clear) is accepted",
     "        if ctx.segment == 'view':\n            self.p.add('lists', seq, 'a shadow draw with",
     "        if False:\n            self.p.add('lists', seq, 'a shadow draw with"),
    ('C13', CHK, "a '# window' line does not reset the contexts",
     "elif line.startswith('# window') and self.reduced:",
     "elif line.startswith('# windowX') and self.reduced:"),
    ('C14', CHK, 'a window keeps the replayed combiner state of the last one',
     "        self.rc = {}\n        self.rc_touched = set()\n        self.rc_ntoks = None\n\n"
     "    def reset_segment",
     "        self.rc_touched = set()\n        self.rc_ntoks = None\n\n    def reset_segment"),
    # --- the checker: format ----------------------------------------------------------------
    ('C15', CHK, 'a full trace may skip sequence numbers',
     "            elif seq != self.last_seq + 1:", "            elif False:"),
    ('C16', CHK, "a reduced fixture's numbers may repeat",
     "                        if seq <= self.last_seq:", "                        if seq < self.last_seq:"),
    ('C17', CHK, 'records after the T line are accepted',
     "                if last_kind == 'T':\n                    self.p.add('format', seq, 'a record",
     "                if False:\n                    self.p.add('format', seq, 'a record"),
    ('C18', CHK, 'any format version is accepted',
     "r'^# retrogl nv10 trace v1 - exe", "r'^# retrogl nv10 trace v\\d - exe"),
    ('C19', CHK, 'a scrubbed vector value is accepted outside a reduced fixture',
     "        if values == '-' and not self.reduced:",
     "        if values == '-' and self.reduced is None:"),
    ('C20', CHK, 'a scrubbed S value is accepted outside a reduced fixture',
     "        if not self.reduced:\n            for k in ('u0.mat',",
     "        if False:\n            for k in ('u0.mat',"),
    # --- the checker: errors, replay ----------------------------------------------------------
    ('C21', CHK, 'a GL error left by a combiner call is not a failure',
     "        elif err != 'GL_NO_ERROR':\n            self.p.add('errors'",
     "        elif False:\n            self.p.add('errors'"),
    ('C22', CHK, 'a pending error (err=?) is judged as an error',
     "        if err == '?':\n            self.pending_errors += 1",
     "        if err == '?' and False:\n            self.pending_errors += 1"),
    ('C23', CHK, 'a call that left an error is applied to the model',
     "        if err not in ('GL_NO_ERROR', '?'):\n            changed = False",
     "        if err not in ('GL_NO_ERROR', '?', 'GL_INVALID_ENUM'):\n            changed = False"),
    ('C24', CHK, 'no draw-time check of the N line in force',
     "        if not ctx.rc_touched or ctx.rc_ntoks is None:\n            return",
     "        if True:\n            return"),
    ('C25', CHK, 'an N field is never compared with the calls',
     "                    if old != v:\n                        self.p.add('replay', seq, 'N says",
     "                    if False:\n                        self.p.add('replay', seq, 'N says"),
    ('C26', CHK, 'chg is never judged', "            if chg != changed:", "            if False:"),
    # --- the checker: kinds and programs ----------------------------------------------------
    ('C27', CHK, "S2's kind is not compared with the program the calls set",
     "            if kind != want_kind or (want_kind == 'color' and var != want_var):",
     "            if False:"),
    ('C28', CHK, 'soft=1 is not seen', "        if d['soft'] == '1':", "        if d['soft'] == '2':"),
    ('C29', CHK, 'act=sw and act=? are accepted under combiners',
     "        if act in ('sw', '?') or act not in ('zero', 'drop', 'rm'):",
     "        if act not in ('zero', 'drop', 'rm', 'sw', '?'):"),
    ('C30', CHK, 'why is not judged', "        if why != 's2' and kind != '-':", "        if False:"),
    ('C31', CHK, 'kind=unknown is not flagged by name',
     "        elif kind == 'unknown':", "        elif kind == 'unknownX':"),
    ('C32', CHK, 'an unclassified draw is not counted',
     "        if kind == '-':\n            self.unclassified += 1",
     "        if kind == '--':\n            self.unclassified += 1"),
    ('C33', CHK, "a program call matched by function, stage, portion and variable only",
     "                if c not in p.steps[i]:",
     "                if c[:4] not in [s[:4] for s in p.steps[i]]:"),
    ('C34', CHK, "P3/P5's ZERO-inverted B input named modulate",
     "('GL_ZERO', 'GL_UNSIGNED_INVERT_NV'): 'ignore'}",
     "('GL_ZERO', 'GL_UNSIGNED_INVERT_NV'): 'modulate'}"),
    ('C35', CHK, 'the passes never drawn are not listed',
     "                    out.append('%s %s' % (p.label, v) if v != '-' else p.label)\n"
     "        return out", "                    out.append('%s %s' % (p.label, v) if v != '-' "
     "else p.label)\n        return []"),
    # --- the checker: blend and fog lights --------------------------------------------------
    ('C36', CHK, "a blend light's unit-1 T is not judged",
     "        elif not t:\n            pr.append('blend light unit 1 current T",
     "        elif False:\n            pr.append('blend light unit 1 current T"),
    ('C37', CHK, 'a fog light may use depth ALWAYS',
     "        if f not in (LIST_DEPTH, TRANSLUCENT_DEPTH):\n            pr.append('fog light depth",
     "        if f not in (LIST_DEPTH, TRANSLUCENT_DEPTH, 'ALWAYS'):\n"
     "            pr.append('fog light depth"),
    ('C38', CHK, 'a blend light is never recognised', "        return 'blend_light'",
     "        return None"),
    ('C39', CHK, "a blend light's unit-1 texgen is not judged",
     "        if g1 != {'s': 'obj'}:\n            pr.append('blend light unit 1 texgen",
     "        if 's' not in g1:\n            pr.append('blend light unit 1 texgen"),
    ('C40', CHK, "a blend light's depth function is not judged",
     "        if f != LIST_DEPTH:\n            pr.append('blend light depth",
     "        if False:\n            pr.append('blend light depth"),
    # --- the checker: totals ----------------------------------------------------------------
    ('C41', CHK, 'the must-be-zero totals are not judged',
     "            if t[k] != 0:\n                self.p.add('totals', '-', 'totals: %s %d over",
     "            if False:\n                self.p.add('totals', '-', 'totals: %s %d over"),
    ('C42', CHK, "a capped trace's counts are not compared",
     "                if v > t[k]:", "                if False:"),
    ('C43', CHK, 'a complete trace compared like a capped one',
     "                if v != t[k]:", "                if v > t[k]:"),
    ('C44', CHK, 'unknown programs in the totals are not judged',
     "        if t['unknown_programs'] != 'none':", "        if False:"),
    ('C45', CHK, 'the first totals line is read, not the last',
     "                    last = raw.decode('latin-1').strip()",
     "                    last = last or raw.decode('latin-1').strip()"),
    ('C46', CHK, 'why_form is not among the must-be-zero counts',
     "        for k in ('unknown', 'act_sw', 'act_q', 'unclassified', 'soft', 'why_form',",
     "        for k in ('unknown', 'act_sw', 'act_q', 'unclassified', 'soft',"),
    # --- the checker: outputs ---------------------------------------------------------------
    ('C47', CHK, 'per-draw output: draws with combiners off are not written',
     "        if self.per_draw is not None:\n            self.per_draw.write('%s\\t%s\\t0\\t",
     "        if False:\n            self.per_draw.write('%s\\t%s\\t0\\t"),
    ('C48', CHK, 'the exit status is 0 whatever the result',
     "    return 0 if r['pass'] else 1", "    return 0"),
    ('C49', CHK, 'an unusable trace exits 1, like a failed check',
     "        return 2\n    report(r, sys.stdout)", "        return 1\n    report(r, sys.stdout)"),
    # --- controls: equivalent by construction, they must SURVIVE ---------------------------
    ('K1', CHK, 'CONTROL: a comment reworded', "# design 2.2: the local and global lists",
     "# design 2.2: the local and the global lists"),
    ('K2', CHK, 'CONTROL: six examples kept per check, not five', "MAX_EXAMPLES = 5\n",
     "MAX_EXAMPLES = 6\n"),
    # --- the reducer ------------------------------------------------------------------------
    ('R1', RED, 'texgen planes kept', "                v = v[:4] + '-'", "                v = v"),
    ('R2', RED, 'cur.tc1 never scrubbed',
     "        elif k in ('cur.col', 'cur.tc0', 'cur.tc1') and v not in KEEP_CURRENT:",
     "        elif k in ('cur.col', 'cur.tc0') and v not in KEEP_CURRENT:"),
    ('R3', RED, 'texture matrices kept', "        elif k in ('u0.mat', 'u1.mat'):\n            v = '-'",
     "        elif k in ('u0.mat', 'u1.mat'):\n            pass"),
    ('R4', RED, "N's c1 kept",
     "('c0=-' if t.startswith('c0=') else 'c1=-' if t.startswith('c1=') else t)",
     "('c0=-' if t.startswith('c0=') else t)"),
    ('R5', RED, 'a NULL vector pointer scrubbed too',
     "len(t) == 5 and t[2] != 'NULL':", "len(t) == 5:"),
    ('R6', RED, "P1's T of 0.5 not kept",
     "KEEP_CURRENT = ('0,0,0,1', '0,0.5,0,1', '1,1,1,1', '0,0,0,0')",
     "KEEP_CURRENT = ('0,0,0,1', '1,1,1,1', '0,0,0,0')"),
    ('R7', RED, "the feature 'split' not sought",
     "    'split',            # one draw traced as two D records (Mesa's 3000-index lock)\n", ""),
    ('R8', RED, 'the gap rule off: a segment after an unrecorded combiner call is a window',
     "        if not sg.gap:\n            for e, eseq in sg.ends",
     "        if True:\n            for e, eseq in sg.ends"),
    ('R9', RED, 'program calls do not open a gap',
     "                if fn in chk.PROGRAM_CALLS or fn == 'PopAttrib':\n                    gap = True",
     "                if fn == 'PopAttrib':\n                    gap = True"),
    ('R10', RED, 'a fixture with features missing is written anyway',
     "    if missing or not r['pass']:", "    if False:"),
]


def _between(start, end, new):
    """a README passage from the line starting `start` through the line holding `end`"""
    def f(text):
        i = text.index(start)
        j = text.index(end, i)
        j = text.index('\n', j) + 1
        return text[i:j], new
    return f


def _sums_line(name, change):
    def f(text):
        (line,) = [x for x in text.splitlines(True) if x.rstrip('\n').endswith('  ' + name)]
        return line, change(line)
    return f


# the review's own mutants (its rmut.py, targets unchanged): 38 of these 41 survived the tests
# the review saw (review_reverify.log)
REVIEW = [
    ('A1', CHK, 'P2 unit-1 array byte stride 12 not judged',
     "tc1[1] != 'FLOAT' or tc1[3] != 12:", "tc1[1] != 'FLOAT':"),
    ('A2', CHK, 'P2 colour array on accepted',
     "        if col is not None:\n            pr.append('P2 colour array on')",
     "        if False:\n            pr.append('P2 colour array on')"),
    ('A3', CHK, 'P1 unit-0 matrix accepted',
     "        if 'u0.mat' in s:\n            pr.append('P1 unit 0 texture matrix')",
     "        if False:\n            pr.append('P1 unit 0 texture matrix')"),
    ('A4', CHK, 'depth writes on accepted',
     "    if depth[2] != '0':\n        pr.append('depth writes on')",
     "    if False:\n        pr.append('depth writes on')"),
    ('A5', CHK, 'alpha test on accepted',
     "    if s['alpha'].split(',')[0] != 'off':\n        pr.append('alpha test on')",
     "    if False:\n        pr.append('alpha test on')"),
    ('A6', CHK, 'two-sided stencil under combiners accepted',
     "    if s['twoside'] != '0':\n        pr.append('two-sided",
     "    if False:\n        pr.append('two-sided"),
    ('A7', CHK, 'stencil test off accepted',
     "    if sten[0] != 'on':\n        pr.append('stencil test off')",
     "    if False:\n        pr.append('stencil test off')"),
    ('A8', CHK, 'P3/P5 colour mask not judged', "        if s['mask'] != 'rgb-':", "        if False:"),
    ('A9', CHK, 'P1 colour mask not judged',
     "        if s['mask'] != '---a':\n            pr.append('P1 colour mask",
     "        if False:\n            pr.append('P1 colour mask"),
    ('A10', CHK, 'P1 unit 1 may be on',
     "        if t1 != 'off':\n            pr.append('P1 unit 1",
     "        if False:\n            pr.append('P1 unit 1"),
    ('A11', CHK, 'P1 arrays may be on',
     "        if tc0 is not None or tc1 is not None or col is not None:", "        if False:"),
    ('A12', CHK, 'P4 blend not judged',
     "        if not _blend_is(s, 'DST_ALPHA', 'SRC_ALPHA'):", "        if False:"),
    ('A13', CHK, 'st array never judged',
     "    def st_array(where):\n        if tc0 is None",
     "    def st_array(where):\n        return\n        if tc0 is None"),
    ('A14', CHK, 'P3/P5 unit 1 array on accepted',
     "        if tc1 is not None:\n            pr.append('P3/P5 unit 1 array on')",
     "        if False:\n            pr.append('P3/P5 unit 1 array on')"),
    ('A15', CHK, 'P3/P5 ignore with colour array on accepted',
     "        elif col is not None:\n            pr.append('P3/P5 %s: colour array on' % var)",
     "        elif False:\n            pr.append('P3/P5 %s: colour array on' % var)"),
    ('A16', CHK, 'P4 unit 1 not judged',
     "        if t1 != 'cube' or g1 or 'u1.mat' in s:\n            pr.append('P4 unit 1",
     "        if False:\n            pr.append('P4 unit 1"),
    ('A17', CHK, 'P2 unit 1 not judged',
     "        if t1 != 'cube' or g1 or 'u1.mat' in s:\n            pr.append('P2 unit 1",
     "        if False:\n            pr.append('P2 unit 1"),
    ('A18', CHK, 'A unit-1 T never judged',
     "        t = _cur(s, 'cur.tc1', 1, 0.0)\n        if t is None:\n            pr.append('A unit 1",
     "        t = True\n        if t is None:\n            pr.append('A unit 1"),
    ('A19', CHK, 'A blend not judged',
     "        if not _blend_replace(s):\n            pr.append('A blend",
     "        if False:\n            pr.append('A blend"),
    ('A20', CHK, 'A unit-1 texgen not judged',
     "        if g1 != {'s': 'obj'}:\n            pr.append('A unit 1 texgen",
     "        if False:\n            pr.append('A unit 1 texgen"),
    ('A21', CHK, 'modulate/inverse colour array not judged',
     "            if col is None or col[0] != 4 or col[1] != 'UNSIGNED_BYTE':", "            if False:"),
    ('A22', CHK, 'P1 blend not judged',
     "        if not _blend_replace(s):\n            pr.append('P1 blend",
     "        if False:\n            pr.append('P1 blend"),
    ('A23', CHK, 'P2 blend not judged',
     "        if not _blend_is(s, 'DST_ALPHA', 'ZERO'):", "        if False:"),
    ('A24', CHK, 'P3/P5 blend not judged',
     "        if not _blend_is(s, 'DST_ALPHA', 'ONE'):", "        if False:"),
    ('A25', CHK, 'P4 unit 0 not judged',
     "        if t0 != '2d' or g0:\n            pr.append('P4 unit 0",
     "        if False:\n            pr.append('P4 unit 0"),
    ('A26', CHK, 'P2 unit 0 not judged',
     "        if t0 != '2d' or g0:\n            pr.append('P2 unit 0",
     "        if False:\n            pr.append('P2 unit 0"),
    ('A27', CHK, 'P3/P5 unit 0 not judged',
     "        if t0 != '2d' or g0:\n            pr.append('P3/P5 unit 0",
     "        if False:\n            pr.append('P3/P5 unit 0"),
    ('A28', CHK, 'depth test off accepted',
     "    if depth[0] != 'on':\n        pr.append('depth test off')",
     "    if False:\n        pr.append('depth test off')"),
    ('A29', CHK, 'P4 mask not judged',
     "        if s['mask'] != '---a':\n            pr.append('P4 colour mask",
     "        if False:\n            pr.append('P4 colour mask"),
    ('A30', CHK, 'P2 mask not judged',
     "        if s['mask'] != '---a':\n            pr.append('P2 colour mask",
     "        if False:\n            pr.append('P2 colour mask"),
    ('A31', CHK, 'blend light unit-0 texgen not judged',
     "        if g0 != {'s': 'obj', 't': 'obj', 'q': 'obj'}:\n            pr.append('blend light unit 0",
     "        if False:\n            pr.append('blend light unit 0"),
    ('A32', CHK, 'fog light unit-0 texgen not judged', "        if set(g0) != {'s', 't'}:",
     "        if False:"),
    ('A33', CHK, 'state signature cache keyed by kind only',
     "            sig = state_signature(skind, svar, s)", "            sig = (skind, svar)"),
    ('B1', CHK, '_blend_replace accepts anything',
     "    return on == 'off' or (f == ('ONE', 'ZERO', 'ONE', 'ZERO') and eq == 'FUNC_ADD')",
     "    return True"),
    ('B2', CHK, 'shadow recognised only by two-sided stencil',
     "        if sten[0] == 'on' and (s['twoside'] == '1' or sten[5:8] != ['KEEP', 'KEEP', 'KEEP']):",
     "        if sten[0] == 'on' and s['twoside'] == '1':"),
    ('B3', CHK, 'state checked by S2 kind instead of the program the calls set',
     "        skind = want_kind or (kind if kind in SIG_KEYS else None)\n"
     "        svar = want_var if want_kind else var",
     "        skind = kind if kind in SIG_KEYS else None\n        svar = var"),
    ('B4', CHK, 'p2colour judged only when red is non-zero',
     "                if s['cur.col'] != '0,0,0,1':",
     "                if not s['cur.col'].startswith('0,'):"),
    ('A34', CHK, 'draw outside Enable/Disable accepted',
     "        if not ctx.inside:\n            self.p.add('lists', seq, 'a draw under combiners outside",
     "        if False:\n            self.p.add('lists', seq, 'a draw under combiners outside"),
    ('A35', CHK, 'no program in force accepted',
     "            self.p.add('programs', seq, 'a draw under combiners with no fixture program in force')",
     "            pass"),
    ('A36', CHK, 'P1 texgen not judged',
     "        if g0 != {'s': 'obj'}:\n            pr.append('P1 unit 0 texgen",
     "        if False:\n            pr.append('P1 unit 0 texgen"),
    ('A37', CHK, 'P3/P5 unit 1 target not judged',
     "        if t1 != '2d':\n            pr.append('P3/P5 unit 1",
     "        if False:\n            pr.append('P3/P5 unit 1"),
]

ROUND2 = [
    # --- F1: the state signature leaves a field out, so a changed field reads as cached clean ---
    ('S1', CHK, 'P1 signature without the colour mask',
     "    'falloff': ('blend', 'mask', 'depth',", "    'falloff': ('blend', 'depth',"),
    ('S2', CHK, 'P3/P5 signature without the colour array',
     "'u1.r', 'u1.q', 'tc0', 'tc1', 'col'),\n    'spec'", "'u1.r', 'u1.q', 'tc0', 'tc1'),\n    'spec'"),
    ('S3', CHK, "A signature without unit 1's current coordinate",
     "'u1.q', 'tc0', 'cur.tc1'),\n}", "'u1.q', 'tc0'),\n}"),
    ('S4', CHK, "P4 signature without unit 1's matrix",
     "'u1.r', 'u1.q', 'u1.mat', 'tc0', 'tc1'),\n    'amb'", "'u1.r', 'u1.q', 'tc0', 'tc1'),\n    'amb'"),
    ('S5', CHK, "P2 signature without unit 1's matrix",
     "'u1.q', 'u1.mat', 'tc0', 'tc1',\n               'col'),", "'u1.q', 'tc0', 'tc1',\n               'col'),"),
    ('S6', CHK, "P1 signature without unit 0's current coordinate",
     "'u0.mat', 'u1', 'tc0', 'tc1', 'col', 'cur.tc0'),", "'u0.mat', 'u1', 'tc0', 'tc1', 'col'),"),
    ('S7', CHK, "P1 signature without unit 0's matrix",
     "'u0.r', 'u0.q', 'u0.mat', 'u1', 'tc0'", "'u0.r', 'u0.q', 'u1', 'tc0'"),
    ('S8', CHK, "P2 signature without unit 1's array",
     "'u1.mat', 'tc0', 'tc1',\n               'col'),", "'u1.mat', 'tc0',\n               'col'),"),
    ('S9', CHK, "P3/P5 signature without unit 1's texgen R",
     "'u1.t', 'u1.r', 'u1.q', 'tc0', 'tc1', 'col'),", "'u1.t', 'u1.q', 'tc0', 'tc1', 'col'),"),
    ('S10', CHK, 'P4 signature without the blend',
     "    'spec': ('blend', 'mask',", "    'spec': ('mask',"),
    # --- F1: the blend rules --------------------------------------------------------------------
    ('BL1', CHK, '_blend_is: any equation',
     "    return on == 'on' and f == (src, dst, src, dst) and eq == 'FUNC_ADD'",
     "    return on == 'on' and f == (src, dst, src, dst)"),
    ('BL2', CHK, '_blend_is: the colour factors only',
     "f == (src, dst, src, dst) and eq", "f[:2] == (src, dst) and eq"),
    ('BL3', CHK, '_blend_is: blending may be off',
     "    return on == 'on' and f == (src, dst, src, dst)", "    return f == (src, dst, src, dst)"),
    ('BL4', CHK, '_blend_replace: blend off is not enough (the design says off)',
     "    return on == 'off' or (f ==", "    return (f =="),
    ('BL5', CHK, '_blend_replace: any equation',
     "f == ('ONE', 'ZERO', 'ONE', 'ZERO') and eq == 'FUNC_ADD')", "f == ('ONE', 'ZERO', 'ONE', 'ZERO'))"),
    ('BL6', CHK, '_blend_replace: the colour factors only',
     "(f == ('ONE', 'ZERO', 'ONE', 'ZERO') and", "(f[:2] == ('ONE', 'ZERO') and"),
    # --- F1: the arrays ---------------------------------------------------------------------
    ('AR1', CHK, 'st array: any type', "tc0 is None or tc0[0] != 2 or tc0[1] != 'FLOAT'",
     "tc0 is None or tc0[0] != 2"),
    ('AR2', CHK, 'st array: any size', "tc0 is None or tc0[0] != 2 or tc0[1] != 'FLOAT'",
     "tc0 is None or tc0[1] != 'FLOAT'"),
    ('AR3', CHK, "P2 unit-1 array: any size",
     "tc1 is None or tc1[0] != 3 or tc1[1] != 'FLOAT' or tc1[3] != 12",
     "tc1 is None or tc1[1] != 'FLOAT' or tc1[3] != 12"),
    ('AR4', CHK, "P2 unit-1 array: any type",
     "tc1 is None or tc1[0] != 3 or tc1[1] != 'FLOAT' or tc1[3] != 12",
     "tc1 is None or tc1[0] != 3 or tc1[3] != 12"),
    ('AR5', CHK, "P4 unit-1 array: any size",
     "tc1 is None or tc1[0] != 4 or tc1[1] != 'FLOAT' or tc1[3] != 16",
     "tc1 is None or tc1[1] != 'FLOAT' or tc1[3] != 16"),
    ('AR6', CHK, "P4 unit-1 array: any type",
     "tc1 is None or tc1[0] != 4 or tc1[1] != 'FLOAT' or tc1[3] != 16",
     "tc1 is None or tc1[0] != 4 or tc1[3] != 16"),
    ('AR7', CHK, "P4 unit-1 array: any stride",
     "tc1 is None or tc1[0] != 4 or tc1[1] != 'FLOAT' or tc1[3] != 16",
     "tc1 is None or tc1[0] != 4 or tc1[1] != 'FLOAT'"),
    ('AR8', CHK, 'modulate/inverse colour array: any size',
     "col is None or col[0] != 4 or col[1] != 'UNSIGNED_BYTE'",
     "col is None or col[1] != 'UNSIGNED_BYTE'"),
    ('AR9', CHK, 'modulate/inverse colour array: any type',
     "col is None or col[0] != 4 or col[1] != 'UNSIGNED_BYTE'", "col is None or col[0] != 4"),
    ('AR10', CHK, 'P1: a colour array accepted',
     "        if tc0 is not None or tc1 is not None or col is not None:",
     "        if tc0 is not None or tc1 is not None:"),
    ('AR11', CHK, "P1: unit 1's array accepted",
     "        if tc0 is not None or tc1 is not None or col is not None:",
     "        if tc0 is not None or col is not None:"),
    ('AR12', CHK, "P3/P5's unit 1 texgen: S, T, Q among others is enough",
     "        if g1 != {'s': 'obj', 't': 'obj', 'q': 'obj'}:\n            pr.append('P3/P5 unit 1",
     "        if not {'s', 't', 'q'} <= set(g1):\n            pr.append('P3/P5 unit 1"),
    # --- F1: A and P1 rules the run never reached -------------------------------------------
    ('AU1', CHK, 'A unit 0 not judged',
     "        if t0 != '2d' or g0:\n            pr.append('A unit 0",
     "        if False:\n            pr.append('A unit 0"),
    ('AU2', CHK, 'A colour mask not judged',
     "        if s['mask'] != '---a':\n            pr.append('A colour mask",
     "        if False:\n            pr.append('A colour mask"),
    ('AU3', CHK, "A unit 1's target not judged",
     "        if t1 != '2d':\n            pr.append('A unit 1 %s, not 2d'",
     "        if False:\n            pr.append('A unit 1 %s, not 2d'"),
    ('AU4', CHK, "P1 unit 0's target not judged",
     "        if t0 != '2d':\n            pr.append('P1 unit 0 %s, not 2d'",
     "        if False:\n            pr.append('P1 unit 0 %s, not 2d'"),
    ('AU5', CHK, "A's st array not judged", "        st_array('A')\n", ""),
    ('AU6', CHK, "P1's scrubbed current T accepted",
     "        if t is None:\n            pr.append('P1 unit 0 current T scrubbed')",
     "        if t is None:\n            pass"),
    ('AU7', CHK, "A's scrubbed current T accepted",
     "        if t is None:\n            pr.append('A unit 1 current T scrubbed')",
     "        if t is None:\n            pass"),
    ('AU8', CHK, "P1's unit 0 texgen: S among others is enough",
     "        if g0 != {'s': 'obj'}:\n            pr.append('P1 unit 0 texgen",
     "        if 's' not in g0:\n            pr.append('P1 unit 0 texgen"),
    ('AU9', CHK, "A's unit 1 texgen: S among others is enough",
     "        if g1 != {'s': 'obj'}:\n            pr.append('A unit 1 texgen",
     "        if 's' not in g1:\n            pr.append('A unit 1 texgen"),
    ('DF1', CHK, 'any depth function accepted under combiners',
     "    if lk is None:\n        pr.append('depth function", "    if False:\n        pr.append('depth function"),
    ('V1', CHK, "P3/P5's PRIMARY_COLOR identity B named inverse",
     "('GL_PRIMARY_COLOR_NV', 'GL_UNSIGNED_IDENTITY_NV'): 'modulate',",
     "('GL_PRIMARY_COLOR_NV', 'GL_UNSIGNED_IDENTITY_NV'): 'inverse',"),
    ('AC1', CHK, "A's ambient vector with alpha 0", "AMB_C0 = (0.5, 0.115, 0.8925, 1.0)",
     "AMB_C0 = (0.5, 0.115, 0.8925, 0.0)"),
    ('AC2', CHK, "A's CONSTANT_COLOR0 never compared",
     "if any(abs(a - b) > 1e-6 for a, b in zip(got, AMB_C0)):", "if False:"),
    ('AC3', CHK, "the ambient vector compared on P1's program, not A's",
     "            if p.label == 'A':\n                for _, c, v in piece:",
     "            if p.label == 'P1':\n                for _, c, v in piece:"),
    # --- F2: lightlike and the list naming --------------------------------------------------
    ('L1', CHK, 'no light candidate',
     "    if any(m in LINEAR_TEXGEN for m in list(g0.values()) + list(g1.values())):\n"
     "        return 'light_candidate'",
     "    if False:\n        return 'light_candidate'"),
    ('L2', CHK, "the reflection cube map's texgen taken for a light's",
     "LINEAR_TEXGEN = ('obj', 'eye')", "LINEAR_TEXGEN = ('obj', 'eye', 'refl')"),
    ('L3', CHK, 'eye-linear texgen not a light candidate',
     "LINEAR_TEXGEN = ('obj', 'eye')", "LINEAR_TEXGEN = ('obj',)"),
    ('L4', CHK, 'a light candidate counted, not reported',
     "            self.p.add('lightlike', seq,", "            (lambda *a: None)('lightlike', seq,"),
    ('L5', CHK, "unit 1's texgen not looked at",
     "list(g0.values()) + list(g1.values())", "list(g0.values())"),
    ('L6', CHK, 'lightlike not among the checks',
     "'blendlight', 'foglight', 'lightlike', 'totals')", "'blendlight', 'foglight', 'totals')"),
    ('L7', CHK, 'a draw writing no colour, not a shadow, may be a light',
     "            return 'shadow'\n        return None\n    g0, g1", "            return 'shadow'\n    g0, g1"),
    ('L8', CHK, 'a light candidate reported as a blend light',
     "            self.p.add('lightlike', seq,", "            self.p.add('blendlight', seq,"),
    ('LK1', CHK, 'the translucent list named a light list',
     "    if f == LIST_DEPTH:\n        return 'list'",
     "    if f in (LIST_DEPTH, TRANSLUCENT_DEPTH):\n        return 'list'"),
    # --- F3: what is not judged stays unjudged -----------------------------------------------
    ('CU1', CHK, 'the cull state judged (with the alpha test)',
     "    if s['alpha'].split(',')[0] != 'off':\n        pr.append('alpha test on')",
     "    if s['alpha'].split(',')[0] != 'off' or s['cull'] != 'on,FRONT':\n"
     "        pr.append('alpha test on')"),
    ('CU2', CHK, "a list's stencil operations judged",
     "    if sten[0] != 'on':\n        pr.append('stencil test off')",
     "    if sten[0] != 'on' or sten[5:8] != ['KEEP', 'KEEP', 'KEEP']:\n"
     "        pr.append('stencil test off')"),
    ('CU3', CHK, "the cull state in A's signature", "'u1.q', 'tc0', 'cur.tc1'),\n}",
     "'u1.q', 'tc0', 'cur.tc1', 'cull'),\n}"),
    # --- F5: the harness runs only on its own copy -------------------------------------------
    ('H1', SH, 'a run accepts a tree outside the workdir',
     '  case "$TREE" in "$WORK"/?*) ;; *)', '  case "$TREE" in /*) ;; *)'),
    ('H2', SH, 'no marker needed', '  [ -f "$TREE/$MARKER" ] || {', '  true || {'),
    ('H3', SH, "any workdir's marker accepted",
     '  [ "$(head -n 1 "$TREE/$MARKER")" = "nv10s0e copy for workdir $WORK" ] || {', '  true || {'),
    ('H4', SH, "the tree's symlinks not resolved",
     '  TREE="$(cd "$TREE" && pwd -P)"', '  TREE="$(cd "$TREE" && pwd)"'),
    ('H5', SH, 'copy writes over an existing copy',
     '  if [ -e "$DST" ] || [ -L "$DST" ]; then', '  if false; then'),
    ('H6', SH, 'a failed copy is left behind',
     'failcopy() { rm -rf "$DST" "$WORK/tree_md5.txt"; echo', 'failcopy() { echo'),
    ('H7', SH, "the key file's hash written down",
     '    if [ "$f" = base/doomkey ]; then', '    if false; then'),
    ('H8', SH, 'a run does not check its tree',
     'exit 2;; esac\ncheck_tree\nOUT=', 'exit 2;; esac\nOUT='),
    ('H9', SH, "copy takes any DOOM3.exe",
     '  [ "$(md5sum < "$SRC/DOOM3.exe" | cut -c1-32)" = $EXE_MD5 ] || {', '  true || {'),
    ('H10', SH, "copy's marker names no workdir",
     '    echo "nv10s0e copy for workdir $WORK"', '    echo "nv10s0e copy of $WORK"'),
    ('H11', SH, "a run takes any DOOM3.exe in its tree",
     '  [ "$(md5sum < "$TREE/DOOM3.exe" | cut -c1-32)" = $EXE_MD5 ] || {', '  true || {'),
    # --- F6: the licence line ---------------------------------------------------------------
    ('LI1', CHK, "the checker's licence line removed", "\nOur own code (MIT, as the ICD).\n", "\n"),
    ('LI2', RED, "the reducer's licence line removed", "\nOur own code (MIT, as the ICD).\n", "\n"),
    ('LI3', SH, "the harness's licence line removed", "# Our own code (MIT, as the ICD).\n", ""),
    # --- F2, F3, F4: the evidence README as the review found it, one passage at a time --------
    ('D1', README, "F3: the README claims cull is judged again",
     _between("  their pass's state:\n", "(review F3).",
              "  their pass's state: blend, masks, depth, stencil, cull, units, texgen and arrays.\n"),
     None),
    ('D2', README, "F2: the README's 'stencil ALWAYS in every one' again",
     _between("  - **The translucent list's depth function is", "drawn_equal_is_a_lights_list`).",
              "  - **The translucent list's stencil is `ALWAYS` in every one, but its depth function "
              "is `LEQUAL`, not\n    `LESS`** (deviation 1 below).\n"), None),
    ('D3', README, 'F4: where the game copy lived not stated',
     _between("### Where the game copy and the traces lived (review F4)", "way.", ""), None),
    # --- the folder's MD5SUMS ---------------------------------------------------------------
    ('M1', SUMS, 'MD5SUMS without the README', _sums_line('README.md', lambda x: ''), None),
    ('M2', SUMS, 'MD5SUMS with a wrong hash',
     _sums_line('check_run5.txt', lambda x: ('0' if x[0] != '0' else '1') + x[1:]), None),
]
MUTANTS += REVIEW + ROUND2


def main():
    global OUT
    args = sys.argv[1:]
    check_only = False
    while args and args[0].startswith('--'):
        opt = args.pop(0)
        if opt == '--log':
            OUT = args.pop(0)
        elif opt == '--check-targets':
            check_only = True
        else:
            raise SystemExit('unknown option %s' % opt)
    only = set(args)
    unknown = only - {m[0] for m in MUTANTS}
    if unknown:
        raise SystemExit('unknown mutant(s): %s' % ', '.join(sorted(unknown)))
    mirror()
    ids = [m[0] for m in MUTANTS]
    if len(ids) != len(set(ids)):
        raise SystemExit('duplicate mutant ids')
    for mid, rel, desc, old, new in MUTANTS:
        o, n = target(rel, old, new)
        if PRISTINE[rel].count(o) != 1 or o == n:
            raise SystemExit('%s: target found %d times in %s' % (mid, PRISTINE[rel].count(o), rel))
    if check_only:
        print('%d mutants, every target found exactly once' % len(MUTANTS))
        return
    log = ['mutation runs (S0e, round 2: after the review), %s, mirror %s'
           % (time.strftime('%Y-%m-%d %H:%M'), MIR)]
    for rel in CODE:
        with open(os.path.join(MIR, rel), 'rb') as fh:
            log.append('  input %s %s' % (hashlib.md5(fh.read()).hexdigest(), rel))
    with open(os.path.join(MIR, SUMS), 'rb') as fh:
        log.append('  input %s %s (the evidence folder: %d files besides it, as it lists them)'
                   % (hashlib.md5(fh.read()).hexdigest(), SUMS, len(FILES) - len(CODE) - 1))
    failed, summary, out = run_pytest()
    log.append('BASELINE %s%s' % (summary, '' if not failed else '  FAILING: %s' % failed))
    if failed:
        print('\n'.join(log))
        print(out[-3000:])
        raise SystemExit('baseline not green')
    killed_by = {}
    survivors = []
    for mid, rel, desc, old, new in MUTANTS:
        if only and mid not in only:
            continue
        apply(rel, old, new)
        try:
            failed, summary, out = run_pytest()
        finally:
            restore(rel)
        verdict = 'KILLED' if failed else 'SURVIVED'
        if not failed:
            survivors.append(mid)
        for t in failed:
            killed_by.setdefault(t, []).append(mid)
        log.append('%-4s %-8s %s | %s | %s%s' % (
            mid, verdict, rel.split('/')[-1], desc, summary,
            '' if not failed else ' | failing: ' + ', '.join(failed)))
        print(log[-1], flush=True)
    log.append('')
    log.append('per test: the mutants that kill it%s' % (' (this subset)' if only else ''))
    tests = re.findall(r'^def (test_\w+)', PRISTINE[TEST], re.M)
    unkilled = []
    for t in tests:
        ks = killed_by.get(t, [])
        if not ks:
            unkilled.append(t)
        log.append('  %-66s %s' % (t, ', '.join(ks) or 'NONE'))
    n = len([m for m in MUTANTS if not only or m[0] in only])
    log.append('')
    controls = [m[0] for m in MUTANTS if m[0].startswith('K') and (not only or m[0] in only)]
    log.append('mutants: %d, killed %d, survived %d (%s); controls (equivalent, must survive): '
               '%s - %s' % (n, n - len(survivors), len(survivors),
                            ', '.join(survivors) or 'none', ', '.join(controls) or 'none',
                            'all survived' if set(controls) <= set(survivors) else
                            'A CONTROL WAS KILLED: the run is not trustworthy'))
    real = [m for m in survivors if not m.startswith('K')]
    log.append('real mutants surviving: %s' % (', '.join(real) or 'none'))
    rev = [m[0] for m in REVIEW if not only or m[0] in only]
    log.append("the review's own mutants (A1-A37, B1-B4): %d run, %d killed (before the fixes: 3 of "
               "41, review_reverify.log)" % (len(rev), len([m for m in rev if m not in survivors])))
    if only:
        log.append('subset run (%d mutants named): which tests no mutant kills is judged by the '
                   'full run only' % len(only))
    else:
        log.append('tests killed by no mutant: %s' % (', '.join(unkilled) or 'none'))
    with open(OUT, 'w') as fh:
        fh.write('\n'.join(log) + '\n')
    print('\n'.join(log[-(len(tests) + 6):]))


if __name__ == '__main__':
    main()
