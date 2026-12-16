#!/usr/bin/env python3
"""Jedi Knight DF2 / Mysteries of the Sith - staged by scripts/fleet/stage-fleetres.py.

WHY THIS EXISTS. "Jedi Knight plays in a weird window" (.124, 2026-12-05) had
two causes in the staged trees, both proven on hardware:

  1. install.reg never set `viewSize`, so the game used its default 5 - a
     shrunken, bordered 3D view with the HUD in the corners. The slider's
     maximum, as a clean Quit saves it, is 0A 00 00 00.
  2. The mode is `displayMode`, an INDEX into the game's own sorted DirectDraw
     list, and .124 held 41 = 1280x1024x16 (5:4 on a 4:3 CRT). JKMODE.EXE
     (provisioning/patches/jk-helper) writes the index of this box's FLEETRES
     mode; on .124 it wrote 36 and the game ran fullscreen 1024x768x16@100.

launch.txt pointed straight at JK.EXE / JKM.EXE, so nothing could run either
fix. These tests pin what the generator stages: the launchers (byte-equal to
the reference apply.py writes), the payload set (FLEETRES + the md5-pinned
JKMODE.EXE committed in the repo, which build.sh reproduces), the launch.txt
row and its icon, the viewSize line (every existing install.reg byte kept), no
parentheses anywhere, and --check against a fake library. Nothing here touches
the share or a box.
"""
import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, '..', '..'))
STAGER = os.path.join(REPO, 'scripts', 'fleet', 'stage-fleetres.py')
JKDIR = os.path.join(REPO, 'provisioning', 'patches', 'jk-helper')
JKMODE = os.path.join(JKDIR, 'JKMODE.EXE')
JKMODE_MD5 = 'ee50a1b453e1f72dd27dbd1a9c712e9b'


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


sf = _load('stage_fleetres_jk', STAGER)
jk = _load('jk_helper_apply_stage', os.path.join(JKDIR, 'apply.py'))

TITLES = {
    'JediKnightDF2': dict(
        bat='Play Jedi Knight.bat', exe='JK.EXE', game='df2',
        display='Jedi Knight - Dark Forces II',
        key=r'HKEY_LOCAL_MACHINE\SOFTWARE\LucasArts Entertainment Company\JediKnight\v1.0'),
    'JediKnightMotS': dict(
        bat='Play Mysteries of the Sith.bat', exe='JKM.EXE', game='mots',
        display='Jedi Knight - Mysteries of the Sith',
        key=r'HKEY_LOCAL_MACHINE\SOFTWARE\LucasArts Entertainment Company LLC'
            r'\Mysteries of the Sith\v1.0'),
}

# The staged trees as they were on 2026-12-05 (read from the share) - the
# fake library starts from exactly these bytes.
INSTALL_REG = {
    'JediKnightDF2': (
        'REGEDIT4\r\n\r\n'
        '; Jedi Knight: Dark Forces II - required to launch.\r\n'
        '; JK.EXE opens "<CD Path>\\jk_.cd" as its disc-presence check and refuses to\r\n'
        '; start without it (GUI_INSERTCD). The marker file ships in the tree as\r\n'
        '; Resource\\JK_.CD, so CD Path points at that directory rather than at a drive.\r\n'
        '; InstallType="Full" is the literal the binary carries for a hard-disk install.\r\n'
        '; Merge AFTER the game is copied to C:\\Games\\JediKnightDF2.\r\n'
        '\r\n'
        '[HKEY_LOCAL_MACHINE\\SOFTWARE\\LucasArts Entertainment Company\\JediKnight\\v1.0]\r\n'
        '"CD Path"="C:\\\\Games\\\\JediKnightDF2\\\\Resource"\r\n'
        '"InstallType"="Full"\r\n'),
    'JediKnightMotS': (
        'REGEDIT4\r\n\r\n'
        '; Jedi Knight: Mysteries of the Sith - required to launch.\r\n'
        '; Same disc check as Dark Forces II ("<CD Path>\\jk_.cd", marker ships as\r\n'
        '; Resource\\JK_.CD), but note the TRAILING BACKSLASH on CD Path: JKM.EXE builds\r\n'
        '; resource paths with the format "%sGAMEDATA\\RESOURCE\\%s", which has no\r\n'
        '; separator of its own, so a value without the trailing slash produces a\r\n'
        '; malformed path.\r\n'
        '; Merge AFTER the game is copied to C:\\Games\\JediKnightMotS.\r\n'
        '\r\n'
        '[HKEY_LOCAL_MACHINE\\SOFTWARE\\LucasArts Entertainment Company LLC\\Mysteries of the Sith\\v1.0]\r\n'
        '"CD Path"="C:\\\\Games\\\\JediKnightMotS\\\\Resource\\\\"\r\n'
        '"InstallType"="Full"\r\n'
        '"InstallData"="C:\\\\Games\\\\JediKnightMotS"\r\n'),
}
VIEWSIZE = '"viewSize"=hex:0a,00,00,00'


def _crlf(t):
    return t.replace('\r\n', '\n').replace('\n', '\r\n')


# ---------------------------------------------------------------- the recipe
@pytest.mark.parametrize('title', sorted(TITLES))
def test_launcher_is_the_reference_apply_py_writes(title):
    t = TITLES[title]
    text = sf.TITLES[title]['files'][t['bat']]
    assert _crlf(text) == jk.launcher_text(title)


@pytest.mark.parametrize('title', sorted(TITLES))
def test_launcher_content(title):
    t = TITLES[title]
    lines = sf.TITLES[title]['files'][t['bat']].split('\n')
    live = [l for l in lines if l.strip() and not l.lower().startswith('rem')]
    assert live == [
        '@echo off',
        'cd /d "%~dp0"',
        'call "%~dp0FLEETRES.BAT"',
        'if exist "%%~dp0JKMODE.EXE" "%%~dp0JKMODE.EXE" %s %%FR_W%% %%FR_H%% '
        '> "%%~dp0JKMODE.LOG" 2>&1' % t['game'],
        'start "" %s' % t['exe'],
        'exit',
    ]
    # cd before FLEETRES, FLEETRES before JKMODE, JKMODE before the game
    order = [live.index(x) for x in live[1:5]]
    assert order == sorted(order)
    # no -cap: JKMODE's own refusal is the measured limit
    assert '-cap' not in sf.TITLES[title]['files'][t['bat']]


@pytest.mark.parametrize('title', sorted(TITLES))
def test_payload_list(title):
    spec = sf.TITLES[title]
    assert spec.get('payload', True) is True          # FLEETRES.EXE + .BAT
    assert spec['copies'] == {'JKMODE.EXE': {
        'repo': 'provisioning/patches/jk-helper/JKMODE.EXE', 'md5': JKMODE_MD5}}
    assert set(spec['files']) == {TITLES[title]['bat']}
    assert 'new' not in spec                          # not an id Tech 3 recipe


@pytest.mark.parametrize('title', sorted(TITLES))
def test_launch_txt_row_keeps_the_games_icon(title):
    t = TITLES[title]
    row = sf.TITLES[title]['launch_txt_line0']
    assert row == (t['bat'], t['display'], t['exe'])
    assert '\t'.join(row) == jk.launch_txt_line(title)


# The XP launcher keeps the CPU floor its title used to carry: stage-win9x.py
# lowered the TITLE floor so the Voodoo 2 P166 (.243) gets the tree (2026-12-15),
# and this rule is set whole here, so the number lives here too.
XP_LAUNCHER_FLOOR = {'JediKnightDF2': 166, 'JediKnightMotS': 200}


@pytest.mark.parametrize('title', sorted(TITLES))
def test_requires_rule_is_nt_only(title):
    req = sf.TITLES[title]['requires']
    assert req['set'] == {TITLES[title]['bat']: {'min_os': 'win2k',
                                                 'min_cpu_mhz': XP_LAUNCHER_FLOOR[title]}}
    assert req['version'] >= 4                         # the verdict cache key moves


@pytest.mark.parametrize('title', sorted(TITLES))
def test_viewsize_value(title):
    (v,) = sf.TITLES[title]['reg_values']['install.reg']
    assert v['section'] == '[%s]' % TITLES[title]['key']
    assert v['value'] == VIEWSIZE
    assert all(c.startswith(';') for c in v['comment'])


@pytest.mark.parametrize('title', sorted(TITLES))
def test_no_parentheses_anywhere(title):
    spec = sf.TITLES[title]
    t = TITLES[title]
    for s in [t['bat'], spec['files'][t['bat']]] + list(spec['launch_txt_line0']):
        assert '(' not in s and ')' not in s, s
    for v in spec['reg_values']['install.reg']:
        for s in v['comment'] + [v['value']]:
            assert '(' not in s and ')' not in s, s


# ------------------------------------------------------------- JKMODE.EXE
def test_committed_jkmode_is_the_pinned_build():
    with open(JKMODE, 'rb') as fh:
        data = fh.read()
    assert hashlib.md5(data).hexdigest() == JKMODE_MD5
    assert sf.JKMODE_SRC['md5'] == JKMODE_MD5


def test_build_sh_reproduces_the_committed_jkmode(tmp_path):
    cc = os.environ.get('CC', 'i686-w64-mingw32-gcc')
    if not shutil.which(cc):
        pytest.skip('SKIPPED LOUDLY: %s not installed - the committed JKMODE.EXE '
                    'was not rebuilt from jkmode.c' % cc)
    subprocess.run(['bash', os.path.join(JKDIR, 'build.sh'), str(tmp_path)],
                   check=True, capture_output=True)
    with open(tmp_path / 'JKMODE.EXE', 'rb') as fh:
        assert hashlib.md5(fh.read()).hexdigest() == JKMODE_MD5, (
            'jkmode.c/jklogic.h changed: rebuild, recommit '
            'provisioning/patches/jk-helper/JKMODE.EXE and update JKMODE_SRC')


# ------------------------------------------------------ against a fake library
def _fake_lib(tmp_path):
    lib = tmp_path / 'lib'
    for title, t in TITLES.items():
        d = lib / title
        d.mkdir(parents=True)
        (d / t['exe']).write_bytes(b'MZ fake')
        (d / 'launch.txt').write_bytes(
            ('%s\t%s\t%s\r\n' % (t['exe'], t['display'], t['exe'])).encode())
        (d / 'install.reg').write_bytes(INSTALL_REG[title].encode('latin1'))
        (d / 'requires.json').write_bytes(
            b'{\n  "requirements_version": 2,\n  "title": "%s",\n  "notes": "x"\n}\n'
            % title.encode())
    return lib


def _run(lib, check):
    r = sf.Runner(str(lib), dry=False, check=check)
    with r.writer:
        r.run(only=set(TITLES))
    return r


def test_check_reports_unstaged_then_current(tmp_path):
    lib = _fake_lib(tmp_path)
    before = {p: p.read_bytes() for p in lib.rglob('*') if p.is_file()}

    chk = _run(lib, check=True)
    assert not chk.changed
    for title, t in TITLES.items():
        errs = [e for e in chk.errors if e.startswith(title)]
        for what in ('FLEETRES.EXE', 'FLEETRES.BAT', 'JKMODE.EXE', t['bat'],
                     'install.reg', 'requires.json', 'launch.txt'):
            assert any(what in e for e in errs), (title, what, errs)
    # --check changed nothing
    assert {p: p.read_bytes() for p in lib.rglob('*') if p.is_file()} == before

    run = _run(lib, check=False)
    assert not run.errors, run.errors
    assert len(run.changed) == 14

    again = _run(lib, check=True)
    assert not again.errors and not again.changed
    assert again.skipped == 14

    for title, t in TITLES.items():
        d = lib / title
        assert (d / 'JKMODE.EXE').read_bytes() == open(JKMODE, 'rb').read()
        assert (d / 'FLEETRES.EXE').read_bytes() == open(
            os.path.join(sf.PAYLOAD, 'FLEETRES.EXE'), 'rb').read()
        assert (d / t['bat']).read_bytes().decode('latin1') == jk.launcher_text(title)
        assert (d / 'launch.txt').read_bytes() == (
            '%s\t%s\t%s\r\n' % (t['bat'], t['display'], t['exe'])).encode()

        reg = (d / 'install.reg').read_bytes().decode('latin1')
        old = INSTALL_REG[title]
        # every original byte kept, the new lines appended at the section's end
        assert reg.startswith(old)
        added = reg[len(old):]
        assert added.endswith(VIEWSIZE + '\r\n')
        assert '\n' not in added.replace('\r\n', '')
        assert sum(l.startswith('"viewSize"=') for l in reg.split('\r\n')) == 1

    # a stale recipe value is replaced in place, not duplicated
    p = lib / 'JediKnightDF2' / 'install.reg'
    p.write_bytes(p.read_bytes().replace(b'hex:0a,00,00,00', b'hex:05,00,00,00'))
    stale = _run(lib, check=True)
    assert any('install.reg' in e for e in stale.errors)
    _run(lib, check=False)
    assert p.read_bytes().count(b'\n"viewSize"=') == 1
    assert b'hex:0a,00,00,00' in p.read_bytes()
    assert not _run(lib, check=True).errors


def test_a_missing_section_fails_instead_of_inventing_a_key(tmp_path):
    lib = _fake_lib(tmp_path)
    p = lib / 'JediKnightMotS' / 'install.reg'
    p.write_bytes(p.read_bytes().replace(b' LLC', b''))   # the DF2-style key name
    r = _run(lib, check=False)
    assert any('JediKnightMotS/install.reg' in e and 'found 0 times' in e
               for e in r.errors), r.errors
    assert b'viewSize' not in p.read_bytes()
