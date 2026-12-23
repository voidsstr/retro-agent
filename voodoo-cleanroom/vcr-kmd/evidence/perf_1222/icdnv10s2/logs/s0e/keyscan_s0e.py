"""stronger key scan: every 8-character window of every run in the key file that is not an English
word, searched in each file with dashes, spaces and case removed. Prints counts only.

    python3 -I keyscan_s0e.py [--key <copy of base/doomkey>] FILE|DIR ...

The key file is read from the local game copy, which is deleted afterwards: runs 1-4's at the
default path below (S0e, before the review), run 5's in its workdir (the review fix, --key).
2026-12-23, clean-room lane. Our own code (MIT, as the ICD)."""
import os, re, sys
KEY = '/home/voidsstr/.cache/nv10s2-s0e/d3/base/doomkey'
args = sys.argv[1:]
if args[:1] == ['--key']:
    KEY, args = args[1], args[2:]
key = open(KEY, 'rb').read()
words = set()
for p in ('/usr/share/dict/words', '/usr/share/dict/american-english'):
    try:
        words |= set(x.strip().lower() for x in open(p))
    except OSError:
        pass
runs = [m.group(0).decode() for m in re.finditer(rb'[A-Za-z0-9-]{6,}', key)]
norm = lambda s: re.sub(r'[-\s]', '', s).upper()
wins = set()
used = 0
for r in runs:
    if r.lower() in words:
        continue
    used += 1
    n = norm(r)
    for i in range(0, max(1, len(n) - 7)):
        w = n[i:i + 8]
        if len(w) == 8:
            wins.add(w)
print('runs used %d of %d (English words skipped), windows %d' % (used, len(runs), len(wins)))
files = []
for a in args:
    if os.path.isdir(a):
        files += [os.path.join(r, f) for r, _, fs in os.walk(a) for f in fs]
    else:
        files.append(a)
bad = 0
for p in files:
    t = norm(open(p, 'rb').read().decode('latin-1'))
    h = sum(t.count(w) for w in wins)
    if h:
        bad += 1
        print('HIT %s: %d' % (p, h))
print('files %d, with a hit %d' % (len(files), bad))
