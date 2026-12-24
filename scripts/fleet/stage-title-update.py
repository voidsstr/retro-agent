#!/usr/bin/env python3
"""Overlay an update onto an ALREADY STAGED title in the share's Games-Library.

WHY THIS EXISTS. `stage-new-title.py` publishes a title that is not there yet:
it uploads to `_incoming/<Title>` and makes it appear whole with one rename, so
autodeploy never sees a half-uploaded game. That is the wrong shape for
PATCHING a title that is already staged and already deployed - there is nothing
to rename into place, and the files that do not change must not be touched (a
rewrite only moves their write time, and then every box recopies them).

So this does the other job: merge a local overlay tree into
`Files/Games-Library/<Title>/`, leaving every file the overlay does not name
exactly as it was.

It keeps the two properties the share has taught this project to insist on:

  * ONE SMB1 session for the bulk put. This NAS writes ~60 MB/s over SMB1 and
    ~28 over the 2.0.2 dialect smbclient negotiates by default, and a fresh
    smbclient per file cost NeedForSpeed3's 991 files 40 minutes (CLAUDE.md).
  * NOTHING is trusted from that put. Every file in the overlay is read back
    through /mnt - a DIFFERENT mount from the one that wrote it - and compared
    by size AND md5. Whatever did not land is put again one at a time through
    `sharewrite.py`, which verifies each on its own, and then the whole overlay
    is verified once more. A short or failed bulk put costs time, never
    correctness.

It refuses to CREATE a title: `<Title>` must already exist on the share. One
mistyped name in `sharewrite.py put` is a new top-level directory, and a new
top-level directory makes `retro-autodeploy` resync every box that answers
(CLAUDE.md, "A library write can resync the whole fleet").

    python3 scripts/fleet/stage-title-update.py <local overlay tree> <Title>
    python3 scripts/fleet/stage-title-update.py <tree> <Title> --dry-run

Exit 0 only when every file in the overlay is byte-identical on the share.
Bumping `_deploy_generation.txt` is deliberately NOT done here - that is a
fleet-wide resync and is the caller's decision.
"""
import argparse
import hashlib
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sharewrite  # noqa: E402

LIBRARY = 'Files/Games-Library'
# /mnt is CIFS with an attribute cache: a directory smbclient has just filled
# can list short for seconds. Let the count settle before the per-file pass, or
# it puts again what is already there.
BULK_SETTLE_S = 60


def md5_file(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def local_files(root):
    out = []
    for d, _, fs in os.walk(root):
        for f in fs:
            p = os.path.join(d, f)
            out.append((os.path.relpath(p, root).replace(os.sep, '/'), p))
    return sorted(out)


def verify(mnt_root, files, log):
    """size + md5 of every overlay file against the share. Returns the bad list."""
    bad = []
    for rel, p in files:
        q = os.path.join(mnt_root, *rel.split('/'))
        if not os.path.isfile(q):
            bad.append((rel, p, 'missing'))
        elif os.path.getsize(q) != os.path.getsize(p) or md5_file(q) != md5_file(p):
            bad.append((rel, p, 'differs'))
    log('verify %s: %d overlay file(s), %d problem(s)' % (mnt_root, len(files), len(bad)))
    return bad


def bulk_put(auth, tree, dest_rel, log, run=subprocess.run):
    """ONE SMB1 session mputs the overlay into the title folder, merging.

    `-D` is used rather than a `cd` inside `-c`: a cd that fails inside -c
    leaves smbclient where it was and the mput carries on into the wrong
    directory, while a failed -D ends the session before any command runs."""
    t0 = time.time()
    r = run(['smbclient', sharewrite.SERVER, '-A', auth, '-m', 'NT1',
             '--option=client min protocol=NT1', '-D', dest_rel,
             '-c', 'prompt OFF; recurse ON; mput *'],
            cwd=tree, capture_output=True, text=True)
    out = [l for l in ((r.stdout or '') + (r.stderr or '')).splitlines()
           if 'password' not in l.lower()]
    errs = [l for l in out if 'NT_STATUS' in l and 'OBJECT_NAME_COLLISION' not in l]
    log('bulk put (SMB1): rc=%d in %.0fs, %d error line(s)%s' % (
        r.returncode, time.time() - t0, len(errs),
        (': ' + '; '.join(errs[:3])) if errs else ''))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('tree', help='local overlay tree - its contents merge into the title')
    ap.add_argument('title', help='the staged title it updates; must already exist')
    ap.add_argument('--dry-run', action='store_true', help='say what would be put, write nothing')
    a = ap.parse_args(argv)

    def log(m):
        print(m, flush=True)

    tree = os.path.abspath(a.tree)
    if not os.path.isdir(tree):
        log('ERROR: %s is not a directory' % tree)
        return 2
    title = a.title.strip('/\\')
    if '/' in title or '\\' in title or title in ('', '.', '..'):
        log('ERROR: title must be one folder name, not a path: %r' % a.title)
        return 2

    mnt_root = os.path.join(sharewrite.MNT, *LIBRARY.split('/'), title)
    if not os.path.isdir(mnt_root):
        log('ERROR: %s is not a staged title. This tool UPDATES an existing title; '
            'use stage-new-title.py to publish a new one.' % mnt_root)
        return 2

    files = local_files(tree)
    if not files:
        log('ERROR: overlay tree is empty')
        return 2
    nbytes = sum(os.path.getsize(p) for _, p in files)
    log('overlay: %d file(s), %d bytes -> %s/%s' % (len(files), nbytes, LIBRARY, title))

    if a.dry_run:
        for rel, p in files:
            q = os.path.join(mnt_root, *rel.split('/'))
            state = 'new' if not os.path.isfile(q) else (
                'same' if os.path.getsize(q) == os.path.getsize(p)
                and md5_file(q) == md5_file(p) else 'changed')
            log('  %-7s %s' % (state, rel))
        return 0

    dest_rel = '%s/%s' % (LIBRARY, title)
    with sharewrite.Auth() as auth:
        bulk_put(auth, tree, dest_rel, log)
        deadline = time.time() + BULK_SETTLE_S
        while time.time() < deadline and verify_quiet(mnt_root, files):
            time.sleep(3)
        bad = verify(mnt_root, files, log)
        for rel, p, why in bad:
            log('  re-putting (%s): %s' % (why, rel))
            rc = sharewrite.put(p, '%s/%s' % (dest_rel, rel), auth, log=log)
            if rc != 0:
                log('PUBLISH FAILED: %s could not be written' % rel)
                return 1
    bad = verify(mnt_root, files, log)
    if bad:
        log('PUBLISH FAILED: %d file(s) still wrong: %s'
            % (len(bad), ', '.join(r for r, _, _ in bad[:5])))
        return 1
    log('OK - every overlay file is byte-identical on the share')
    return 0


def verify_quiet(mnt_root, files):
    """True while any overlay file is still missing (the CIFS cache settling)."""
    for rel, _ in files:
        if not os.path.isfile(os.path.join(mnt_root, *rel.split('/'))):
            return True
    return False


if __name__ == '__main__':
    sys.exit(main())
