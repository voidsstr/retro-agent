"""scripts/fleet/stage-new-title.py - a NEW library title appears WHOLE or not at all.

retro-autodeploy answers a new top-level library directory with GAMESYNC RESET +
START on every box within ~90 s, and GAMESYNC never deletes - so a title must
never be visible half-uploaded. The tool uploads to _incoming/<Title> (a
support dir the agent skips), verifies the whole tree, and promotes it with one
rename. First used 2026-10-01 for WCProphecy (49 files, 1,792,595,623 bytes,
verified before and after the rename).
"""
import importlib.util
import os

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
spec = importlib.util.spec_from_file_location(
    'stage_new_title', os.path.join(REPO, 'scripts', 'fleet', 'stage-new-title.py'))
snt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(snt)


@pytest.mark.parametrize('name,ok', [('WCProphecy', True), ('DOS-ScreamerRally', True),
                                     ('Flight-WC.v2', True), ('_incoming', False), ('', False),
                                     ('a/b', False), ('has space', False), ('..', False)])
def test_title_names(name, ok):
    assert bool(snt.NAME.match(name)) is ok


def test_verify_tree_catches_missing_changed_and_extra(tmp_path):
    local = tmp_path / 'local'
    share = tmp_path / 'share'
    (local / 'SUB').mkdir(parents=True)
    (share / 'SUB').mkdir(parents=True)
    for root in (local, share):
        (root / 'A.TXT').write_bytes(b'one')
        (root / 'SUB' / 'B.BIN').write_bytes(b'two')
    files = snt.local_files(str(local))
    assert snt.verify_tree(str(share), files, lambda m: None) == []
    (share / 'SUB' / 'B.BIN').write_bytes(b'TWO')               # same size, other bytes
    assert any(b.startswith('differs') for b in snt.verify_tree(str(share), files, lambda m: None))
    (share / 'SUB' / 'B.BIN').write_bytes(b'two')
    (share / 'EXTRA').write_bytes(b'x')                           # a file the tree does not have
    assert any('file count' in b for b in snt.verify_tree(str(share), files, lambda m: None))
    os.remove(share / 'EXTRA')
    os.remove(share / 'A.TXT')
    assert any(b.startswith('missing') for b in snt.verify_tree(str(share), files, lambda m: None))


def test_refuses_an_existing_title(tmp_path, monkeypatch):
    lib = tmp_path / 'Files' / 'Games-Library' / 'Quake1'
    lib.mkdir(parents=True)
    tree = tmp_path / 'tree'
    tree.mkdir()
    (tree / 'x').write_bytes(b'1')
    monkeypatch.setattr(snt, 'MNT', str(tmp_path))
    with pytest.raises(SystemExit) as e:
        snt.main([str(tree), 'QUAKE1', '--dry-run'])               # case-insensitive
    assert 'already exists' in str(e.value)


class _Run:
    def __init__(self, rc=0, out='putting file A.TXT\n', err=''):
        self.calls, self.rc, self.out, self.err = [], rc, out, err

    def __call__(self, argv, **kw):
        self.calls.append((argv, kw))
        r = type('R', (), {})()
        r.returncode, r.stdout, r.stderr = self.rc, self.out, self.err
        return r


def test_bulk_put_is_one_smb1_session_into_incoming(tmp_path, monkeypatch):
    """2026-12-15: NeedForSpeed3's 991 files took 40 min one put at a time over
    smbclient's default 2.0.2; the DOS stager's one NT1 mput takes seconds."""
    (tmp_path / '_incoming').mkdir()
    run, logs, smb = _Run(), [], []
    monkeypatch.setattr(snt, 'BULK_SETTLE_S', 0)
    monkeypatch.setattr(snt.sharewrite, 'smb', lambda auth, c: smb.append(c) or (0, ''))
    snt.bulk_put('AUTH', '/x/tree', 'Files/Games-Library/_incoming/NFS3', 3,
                 str(tmp_path / '_incoming' / 'NFS3'), logs.append, run=run)
    assert smb == ['mkdir "Files/Games-Library/_incoming/NFS3"']     # made first
    (argv, kw), = run.calls
    assert argv[:4] == ['smbclient', snt.sharewrite.SERVER, '-A', 'AUTH']
    assert argv[argv.index('-m') + 1] == 'NT1'
    # the session STARTS in the title's incoming folder: a -D that fails ends
    # smbclient before any command (rc=1), where a failed cd inside -c would
    # leave the mput running in _incoming or the share root
    assert argv[argv.index('-D') + 1] == 'Files/Games-Library/_incoming/NFS3'
    assert argv[argv.index('-c') + 1] == 'prompt OFF; recurse ON; mput *'
    assert kw['cwd'] == '/x/tree'                                    # no lcd to fail
    assert 'rc=0' in logs[0] and '0 error line(s)' in logs[0]


def test_bulk_put_needs_the_incoming_folder(tmp_path, monkeypatch):
    run, logs = _Run(), []
    monkeypatch.setattr(snt.sharewrite, 'smb', lambda *a: pytest.fail('must not touch the share'))
    snt.bulk_put('AUTH', '/x/tree', 'Files/Games-Library/_incoming/NFS3', 3,
                 str(tmp_path / '_incoming' / 'NFS3'), logs.append, run=run)
    assert run.calls == [] and 'skipped' in logs[0]


def test_a_short_bulk_put_is_repaired_file_by_file_before_the_rename(tmp_path, monkeypatch):
    """The bulk put is never trusted: whatever it did not land is put again,
    one verified put per file, and only a whole tree is renamed into place."""
    lib = tmp_path / 'Files' / 'Games-Library'
    (lib / '_incoming').mkdir(parents=True)
    tree = tmp_path / 'tree'
    (tree / 'SUB').mkdir(parents=True)
    (tree / 'A.TXT').write_bytes(b'one')
    (tree / 'SUB' / 'B.BIN').write_bytes(b'two')
    monkeypatch.setattr(snt, 'MNT', str(tmp_path))
    order, puts = [], []

    class Auth:
        def __enter__(self):
            return 'AUTH'

        def __exit__(self, *a):
            return False

    def bulk(auth, tr, inc_rel, n, inc_mnt, log):
        order.append('bulk')
        os.makedirs(inc_mnt)
        with open(os.path.join(inc_mnt, 'A.TXT'), 'wb') as f:   # B.BIN never lands
            f.write(b'one')

    def put(p, dest, auth, log=None):
        order.append('put ' + dest.rsplit('/', 1)[-1])
        q = tmp_path.joinpath(*dest.split('/'))
        q.parent.mkdir(parents=True, exist_ok=True)
        q.write_bytes(open(p, 'rb').read())
        return 0

    def smb(auth, cmd):
        order.append('rename')
        src, dst = [x.strip('"') for x in cmd.split(' ', 1)[1].split('" "')]
        os.rename(tmp_path.joinpath(*src.split('/')), tmp_path.joinpath(*dst.split('/')))
        return 0, ''

    monkeypatch.setattr(snt.sharewrite, 'Auth', Auth)
    monkeypatch.setattr(snt.sharewrite, 'put', put)
    monkeypatch.setattr(snt.sharewrite, 'smb', smb)
    monkeypatch.setattr(snt, 'bulk_put', bulk)
    assert snt.main([str(tree), 'NewTitle']) == 0
    assert order == ['bulk', 'put B.BIN', 'rename']
    assert (lib / 'NewTitle' / 'SUB' / 'B.BIN').read_bytes() == b'two'
    assert not (lib / '_incoming' / 'NewTitle').exists()


def test_hold_uploads_and_verifies_but_never_renames(tmp_path, monkeypatch):
    """--hold (2026-12-15, Call of Duty): the tree goes to _incoming/<Title> and is
    verified, but the one rename that makes it live is NOT sent - so a box can be
    tested against _incoming by hand before retro-autodeploy sees the title."""
    import contextlib
    import shutil
    (tmp_path / 'Files' / 'Games-Library').mkdir(parents=True)
    tree = tmp_path / 'tree'
    (tree / 'main').mkdir(parents=True)
    (tree / 'game.exe').write_bytes(b'MZ')
    (tree / 'main' / 'pak0.pk3').write_bytes(b'PK')
    monkeypatch.setattr(snt, 'MNT', str(tmp_path))
    monkeypatch.setattr(snt.sharewrite, 'Auth', lambda: contextlib.nullcontext(None))

    def put(src, rel, auth, log=None):
        dst = tmp_path.joinpath(*rel.split('/'))
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        return 0
    smb_calls = []
    monkeypatch.setattr(snt, 'bulk_put', lambda *a, **k: None)
    monkeypatch.setattr(snt.sharewrite, 'put', put)
    monkeypatch.setattr(snt.sharewrite, 'smb', lambda auth, cmd: smb_calls.append(cmd) or (0, ''))
    assert snt.main([str(tree), 'NewTitle', '--hold']) == 0
    inc = tmp_path / 'Files' / 'Games-Library' / '_incoming' / 'NewTitle'
    assert (inc / 'main' / 'pak0.pk3').read_bytes() == b'PK'
    assert not (tmp_path / 'Files' / 'Games-Library' / 'NewTitle').exists()
    assert smb_calls == []                                        # no rename, nothing promoted
