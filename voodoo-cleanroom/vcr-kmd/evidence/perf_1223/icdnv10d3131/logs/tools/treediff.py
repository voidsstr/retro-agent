"""treediff.py OLD NEW: two harness tree_md5 lists (S0e's game_tree_md5.txt
and a copy's tree_md5.txt): the files that are the same, changed, added or
gone. The key file's line carries no md5 and is skipped. Reads the files
only. Our own code (MIT, as the ICD)."""
import re
import sys

LINE = re.compile(r'^([0-9a-f]{32})\s+(\S+)')


def read(path):
    out = {}
    with open(path) as f:
        for ln in f:
            m = LINE.match(ln)
            if m:
                out[m.group(2)] = m.group(1)
    return out


def main(old, new):
    a, b = read(old), read(new)
    same = sorted(k for k in a if b.get(k) == a[k])
    print('same (%d): %s' % (len(same), ', '.join(same)))
    for k in sorted(k for k in a if k in b and b[k] != a[k]):
        print('changed: %s %s -> %s' % (k, a[k][:8], b[k][:8]))
    for k in sorted(set(b) - set(a)):
        print('added:   %s %s' % (k, b[k][:8]))
    for k in sorted(set(a) - set(b)):
        print('gone:    %s %s' % (k, a[k][:8]))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
