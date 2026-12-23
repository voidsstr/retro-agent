#!/usr/bin/env python3
"""integration track: mutation check of the S3 additions to nv10_trace_check.py and
nv10_trace_reduce.py, run against a scratch mirror (the shared tree is never mutated)"""
import os, re, shutil, subprocess, sys, time

REPO = '/home/voidsstr/development/retro-agent/.claude/worktrees/q2once'
MUT = os.path.dirname(os.path.abspath(__file__))
TREE = os.path.join(MUT, 'tree')
FILES = ['tests/python/test_nv10_trace.py', 'tests/pytest.ini',
         'voodoo-cleanroom/tools/nv10_trace_check.py', 'voodoo-cleanroom/tools/nv10_trace_reduce.py',
         'voodoo-cleanroom/tools/nv10s0e_d3wine.sh',
         'voodoo-cleanroom/tools/fixtures/nv10_live_demo1.trace',
         'voodoo-cleanroom/tools/fixtures/nv10_live_demo1_s3.trace',
         'voodoo-cleanroom/tools/fixtures/nv10_retail_calls.json']
CHK = 'voodoo-cleanroom/tools/nv10_trace_check.py'
RED = 'voodoo-cleanroom/tools/nv10_trace_reduce.py'

MUTANTS = [
 ('K1 a program act passes for any kind', CHK,
  "            if PROGRAM_ACTS[act] != kind:\n", "            if False:\n"),
 ('K2 no d3 rule', CHK,
  "        if act in D3_OF_ACT and d['d3'] != str(D3_OF_ACT[act]):\n", "        if False:\n"),
 ("K3 S0e's old act rule (a program act fails)", CHK,
  "        if act in PROGRAM_ACTS:\n            # S3: a program is drawn",
  "        if False:\n            # S3: a program is drawn"),
 ('K4 rm judged by its d3 (as NONE)', CHK,
  "D3_OF_ACT = {'drop': 2,", "D3_OF_ACT = {'rm': 0, 'drop': 2,"),
 ('K5 p2v in P2\'s state', CHK, "'p2': 1, 'p2v': 3}", "'p2': 1, 'p2v': 1}"),
 ('K6 av names the color program', CHK, "'av': 'amb'", "'av': 'color'"),
 ('K7 zero in the drop state', CHK, "D3_OF_ACT = {'drop': 2, 'zero': 5,", "D3_OF_ACT = {'drop': 2, 'zero': 2,"),
 ('T1 no stage gate (S2 line, program acts)', CHK,
  "                if act in PROGRAM_ACTS and act not in STAGE_ACTS[self.stage]:\n",
  "                if False:\n"),
 ('T2 a line naming no stage read as S2', CHK,
  "        self.stage = sm.group(1) if sm else None\n", "        self.stage = sm.group(1) if sm else 'S2'\n"),
 ('T3 an S3 line needs no programs line', CHK,
  "                self.p.add('totals', '-', 'an S3 totals line with no \"nv10 programs\" line '\n"
  "                           'after it')\n", "                pass\n"),
 ('T4 programs line kept across a later totals line', CHK,
  "                last = raw.decode('latin-1').strip()\n                prog = None\n",
  "                last = raw.decode('latin-1').strip()\n"),
 ('T5 a programs line before any totals line counts', CHK,
  "            elif b'nv10 programs:' in raw and last is not None and prog is None:\n",
  "            elif b'nv10 programs:' in raw and prog is None:\n"),
 ('T6 programs compared only in a capped trace', CHK,
  "            for k, v, w, line in pairs:\n                if v != w:\n",
  "            for k, v, w, line in pairs[:len(mine)]:\n                if v != w:\n"),
 ('T7 programs line never compared with the trace', CHK,
  "        if self.programs is not None:\n            pairs += ", "        if False:\n            pairs += "),
 ('T8 kinds identity dropped', CHK,
  "        if nkinds + t['unclassified'] != t['draws']:\n", "        if False:\n"),
 ('T9 variants identity dropped', CHK, "        if nvars != t['color']:\n", "        if False:\n"),
 ('T10 reasons identity dropped', CHK,
  "        if nwhy + t['unclassified'] != t['draws']:\n", "        if False:\n"),
 ('T11 acts identity dropped', CHK,
  "        if nact + t['unclassified'] + nprog != t['draws']:\n", "        if False:\n"),
 ('T12 programs left out of the acts identity', CHK,
  "        nprog = sum(self.programs.values()) if self.programs else 0\n", "        nprog = 0\n"),
 ('T13 S2 line with a programs line accepted', CHK,
  "        elif self.stage == 'S2' and prog is not None:\n", "        elif False:\n"),
 ('P1 programs line regex: p2 and p2v swapped', CHK,
  "(?P<p2>\\d+), p2 per vertex (?P<p2v>\\d+); ')", "(?P<p2v>\\d+), p2 per vertex (?P<p2>\\d+); ')"),
 ('O1 the report leaves out the acts by kind', CHK,
  "    w('acts by kind: %s\\n'", "    (lambda *a: None)('acts by kind: %s\\n'"),
 ('R1 reducer drops the programs line', RED,
  "        if programs_line is not None:      # S3: the line after it (nv10_trace_check.py)\n",
  "        if False:\n"),
 ('R2 reducer accepts any --allow-missing name', RED,
  "    if any(f not in FEATURES for f in allowed):\n", "    if False:\n"),
 ('R3 reducer ignores --allow-missing', RED,
  "    missing = [f for f in missing if f not in allowed]\n", "    missing = missing\n"),
 ('R4 reducer names no uncovered feature', RED,
  "        if uncovered:          # only with --allow-missing", "        if False:          # only with --allow-missing"),
]


def setup():
    if os.path.isdir(TREE):
        shutil.rmtree(TREE)
    for f in FILES:
        d = os.path.join(TREE, os.path.dirname(f))
        os.makedirs(d, exist_ok=True)
        shutil.copy2(os.path.join(REPO, f), os.path.join(TREE, f))


def restore():
    for f in (CHK, RED):
        shutil.copy2(os.path.join(REPO, f), os.path.join(TREE, f))


def run():
    p = subprocess.run([sys.executable, '-m', 'pytest', 'tests/python/test_nv10_trace.py',
                        '-p', 'no:cacheprovider', '-c', 'tests/pytest.ini',
                        '--rootdir', TREE], cwd=TREE, capture_output=True, text=True, timeout=900)
    out = p.stdout + p.stderr
    m = re.search(r'(\d+) failed', out)
    n = re.search(r'(\d+) passed', out)
    failed = [l.split('::', 1)[1].split(' ')[0] for l in out.splitlines() if l.startswith('FAILED ')]
    errs = [l for l in out.splitlines() if l.startswith('ERROR ')]
    return (int(m.group(1)) if m else 0), (int(n.group(1)) if n else 0), failed, errs, p.returncode


def main():
    setup()
    log = []
    t0 = time.time()
    f, n, failed, errs, rc = run()
    log.append('baseline (unmutated): %d passed, %d failed, rc %d' % (n, f, rc))
    ok = f == 0 and rc == 0 and not errs
    killed = 0
    for name, fn, old, new in MUTANTS:
        restore()
        path = os.path.join(TREE, fn)
        s = open(path).read()
        c = s.count(old)
        if c != 1:
            log.append('%s: MUTATION NOT APPLIED (%d matches)' % (name, c))
            ok = False
            continue
        open(path, 'w').write(s.replace(old, new))
        f, n, failed, errs, rc = run()
        k = f > 0 or rc != 0 or errs
        killed += bool(k)
        log.append('%s [%s]: %s - %d failed, %d passed; %s' % (
            name, os.path.basename(fn), 'KILLED' if k else 'SURVIVED', f, n,
            ', '.join(failed[:4]) + (' ...' if len(failed) > 4 else '') if failed else
            ('; '.join(errs[:2]) or 'no failing test')))
        if not k:
            ok = False
    restore()
    f, n, failed, errs, rc = run()
    log.append('restored: %d passed, %d failed, rc %d' % (n, f, rc))
    log.append('%d mutant(s), %d killed, %.0f s' % (len(MUTANTS), killed, time.time() - t0))
    print('\n'.join(log))
    return 0 if ok and f == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
