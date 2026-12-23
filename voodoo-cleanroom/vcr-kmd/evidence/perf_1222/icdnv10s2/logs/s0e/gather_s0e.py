"""Copy S0e's run logs into this folder, run the final checker on the three traces (check_run*),
and write the digests of what is too big (or holds game data) to keep: the three traces (md5,
size, records per tag, a scrubbed head and tail), run 3's per-draw table (counts) and the game
copy's md5 list (without the key file's line).
2026-12-23, clean-room lane. Run once, before the local game copy and the traces are deleted.

    python3 -I gather_s0e.py"""
import collections
import hashlib
import importlib.util
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, *(['..'] * 7)))
WORK = '/home/voidsstr/.cache/nv10s2-s0e/work'
SCR = '/tmp/claude-1000/s/853737761776/scratchpad/nv10s2/s0e'

spec = importlib.util.spec_from_file_location(
    'nv10_trace_reduce', os.path.join(REPO, 'voodoo-cleanroom/tools/nv10_trace_reduce.py'))
R = importlib.util.module_from_spec(spec)
sys.path.insert(0, os.path.join(REPO, 'voodoo-cleanroom/tools'))
spec.loader.exec_module(R)

COPY = []
for r in ('run1', 'run2', 'run3', 'run4'):
    for f in ('run.txt', 'qconsole.log', 'retrogl.log', 'wine.out', 'run.sh', 'bt_all.txt',
              'bt_main.txt', 'hang_bt.txt'):
        if os.path.exists(os.path.join(WORK, r, f)):
            COPY.append((os.path.join(WORK, r, f), '%s_%s' % (r, f.replace('.', '_', f.count('.') - 1))))
    COPY.append((os.path.join(SCR, '%s.log' % r), '%s_harness.txt' % r))
COPY += [(os.path.join(WORK, 'rec', 'gen.txt'), 'recorder_gen.txt'),
         (os.path.join(SCR, 'reduce_final.txt'), 'reduce.txt')]

# the checker's reports, made here with the final checker (one run each)
CHECKER = os.path.join(REPO, 'voodoo-cleanroom/tools/nv10_trace_check.py')
CHECKS = [
    ('check_run1.txt', [WORK + '/run1/nv10.trace']),
    ('check_run1_totals.txt', [WORK + '/run1/nv10.trace', '--totals', WORK + '/run1/retrogl.log']),
    ('check_run3.txt', [WORK + '/run3/nv10.trace', '--totals', WORK + '/run3/retrogl.log',
                        '--json', os.path.join(HERE, 'check_run3.json'),
                        '--per-draw', WORK + '/run3/per_draw.tsv']),
    ('check_run4.txt', [WORK + '/run4/nv10.trace', '--totals', WORK + '/run4/retrogl.log']),
]


def run_checks():
    import subprocess
    import time
    with open(CHECKER, 'rb') as f:
        cmd5 = hashlib.md5(f.read()).hexdigest()
    for name, args in CHECKS:
        t0 = time.time()
        p = subprocess.run([sys.executable, '-I', CHECKER] + args, capture_output=True, text=True)
        with open(os.path.join(HERE, name), 'w') as out:
            out.write('$ python3 -I voodoo-cleanroom/tools/nv10_trace_check.py %s\n'
                      '  (checker md5 %s)\n' % (' '.join(args), cmd5))
            out.write(p.stdout + p.stderr)
            out.write('exit status %d, %.1f s\n' % (p.returncode, time.time() - t0))
        print('%s: exit %d' % (name, p.returncode))


def md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 22), b''):
            h.update(b)
    return h.hexdigest()


def trace_digest(path, out):
    size = os.path.getsize(path)
    tags = collections.Counter()
    head, tail = [], collections.deque(maxlen=5)
    n = 0
    with open(path, 'rb') as f:
        for raw in f:
            n += 1
            line = raw.decode('latin-1').rstrip('\r\n')
            tags[line[:1] if line[:1] == '#' else line.split(' ', 1)[0]] += 1
            if len(head) < 40:
                head.append(line)
            tail.append(line)
    out.write('%s\n  md5 %s, %d bytes, %d lines, CRLF\n  records: %s\n' % (
        path, md5(path), size, n, ', '.join('%s %d' % kv for kv in sorted(tags.items()))))
    out.write('  first 40 lines, scrubbed (nv10_trace_reduce.scrub: texgen planes, texture '
              'matrices, current values not in its keep list, constant colours and vector '
              'values to -):\n')
    for line in head:
        out.write('    ' + R.scrub(line) + '\n')
    out.write('  last 5 lines, scrubbed:\n')
    for line in tail:
        out.write('    ' + R.scrub(line) + '\n')
    out.write('\n')


def per_draw_digest(path, out):
    c = collections.Counter()
    rows = 0
    with open(path) as f:
        head = f.readline().rstrip('\n').split('\t')
        for line in f:
            t = dict(zip(head, line.rstrip('\n').split('\t')))
            rows += 1
            c[(t['nv'], t['program'], t['kind'], t['var'], t['why'], t['act'])] += 1
    out.write('%s\n  md5 %s, %d bytes, %d draw records (columns: %s)\n' % (
        path, md5(path), os.path.getsize(path), rows, ' '.join(head)))
    out.write('  %-3s %-24s %-8s %-8s %-5s %-5s %s\n' % ('nv', 'program', 'kind', 'var', 'why',
                                                     'act', 'records'))
    for k, v in sorted(c.items(), key=lambda kv: (-kv[1], kv[0])):
        out.write('  %-3s %-24s %-8s %-8s %-5s %-5s %d\n' % (k + (v,)))
    out.write('\n')


def main():
    for src, name in COPY:
        shutil.copyfile(src, os.path.join(HERE, name))
        print('copied %s -> %s' % (src, name))
    run_checks()
    with open(os.path.join(HERE, 'game_tree_md5.txt'), 'w') as out:
        out.write('The local copy of the DOOM 3 1.3 tree the runs used, against the share '
                  '(both lists made by md5sum before the runs; equal file for file). The key '
                  'file base/doomkey is in both lists and equal; its hash is not recorded here.\n')
        loc = open(os.path.join(SCR, 'local.md5')).read().splitlines()
        shr = dict((l.split()[1], l.split()[0]) for l in open(os.path.join(SCR, 'share.md5')))
        for l in loc:
            h, p = l.split()[0], l.split()[1]
            if p.lower().endswith('doomkey'):
                out.write('%-34s %s (share: %s)\n' % ('(not recorded)', p,
                                                      'equal' if shr.get(p) == h else 'DIFFERENT'))
                continue
            out.write('%s  %s (share: %s)\n' % (h, p, 'equal' if shr.get(p) == h else 'DIFFERENT'))
    with open(os.path.join(HERE, 'trace_digests.txt'), 'w') as out:
        out.write('The full traces are not kept (run 3: 4.2 GB). Their digests:\n\n')
        for r in ('run1', 'run3', 'run4'):
            trace_digest(os.path.join(WORK, r, 'nv10.trace'), out)
        per_draw_digest(os.path.join(WORK, 'run3', 'per_draw.tsv'), out)
    print('wrote game_tree_md5.txt, trace_digests.txt')


if __name__ == '__main__':
    main()
