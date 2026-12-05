"""A disc-mount launcher must recognise ITS OWN disc by label - and no other.

WHY THIS EXISTS
---------------
Every disc-mount launcher starts with :finddisc: "is my disc already in a
drive?". If yes it skips its own mount, and launchers never unmount. Its first
test reads `vol` (" Volume in drive D is <label>") against the title's VOLID.

1. That test was a SUBSTRING `find /i "%VOLID%"`, and Soldier of Fortune's
   VOLID 'SOF' is inside Soldier of Fortune II's label 'sofii_1' - spotted
   from the two images' labels during the .124 stability campaign
   (2026-12-04). Launchers never unmount, so once SoF II had mounted its disc
   every SoF launcher (Play/Host/Join) would take that disc for its own and
   skip its mount, and SoF looks for its own CD. Since then the template runs
   `findstr /i /l /e /c:" %VOLID%"`: the line must END with a space and VOLID,
   so VOLID must be the disc's whole label.
2. The label `vol` prints is the JOLIET one when a disc has a Joliet
   descriptor. Max Payne's image says MAX_PAYNE in its ISO9660 PVD and
   'Max Payne' in Joliet; `vol` prints "Max Payne". That was known before:
   a .124 hardware test on 2026-08-30 corrected VOLID from MAX_PAYNE to
   'Max Payne' and wrote it into the title's README-FLEET.txt. The next day
   the validator, which read only the PVD, called 'Max Payne' wrong and it
   was reverted to MAX_PAYNE - which can never match - so the title survived
   on its MARKER. The 2026-11-11 readiness review flagged it again, and the
   build VM re-confirmed it on 2026-12-04. A validator overrode a measurement.

Both were MEASURED on XP in the build VM (XPBUILD, 2026-12-04): the template's
own :finddisc, old and new, run by cmd.exe against real mounted images. With
sofii_1 in D: the old test took VOLID SOF and the new one refused it; sofii_1,
SOFII_1 and the marker fallback still found it; 'sofii' and 'ofii_1' did not.
JKA's disc printed JEDIACAD_1 (the spec said JEDIACAD, a substring); Max
Payne's printed 'Max Payne'. With Max Payne's image mounted, the template's
line took VOLIDs 'Payne' and 'is Max Payne' - a tail that starts after a
space passes /e - and refused 'ayne', 'x Payne', 'Max' and MAX_PAYNE
(C:\rvtmp\taillab\tail.bat, the same day). These tests pin the validator's
model of that behaviour (scripts/validate-staged-library.py
label_test_accepts, iso_volume_labels, check_disc_label_collisions) and the
template line itself.
"""
import ast
import importlib.util
import inspect
import json
import os
import subprocess
import sys

import pytest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
VALIDATOR = os.path.join(REPO, 'scripts', 'validate-staged-library.py')
TEMPLATE = os.path.join(REPO, 'provisioning', 'discmount', 'mount-launcher-template.bat')
SPECS = os.path.join(REPO, 'provisioning', 'discmount', 'specs')
GEN = os.path.join(REPO, 'scripts', 'fleet', 'make-mount-launcher.py')
LIBRARY = '/mnt/retro-share/Files/Games-Library'

_spec = importlib.util.spec_from_file_location('validate_staged_library_labels', VALIDATOR)
V = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(V)

NEW_LINE = '        vol %%D: 2>nul | findstr /i /l /e /c:" %VOLID%" >nul && set "DISCDRV=%%D"'
OLD_LINE = '        vol %%D: 2>nul | find /i "%VOLID%" >nul && set "DISCDRV=%%D"'


# --------------------------------------------------------------------------
# 1. The rule, against what XP's cmd.exe did in the build VM
# --------------------------------------------------------------------------

@pytest.mark.parametrize('volid,label,whole,substring', [
    # the bug: SoF's VOLID inside SoF II's label
    ('SOF', 'sofii_1', False, True),
    # its own disc still matches, in any case
    ('sofii_1', 'sofii_1', True, True),
    ('SOFII_1', 'sofii_1', True, True),
    ('SOF', 'SOF', True, True),
    # a prefix or a suffix of the label is not the label
    ('sofii', 'sofii_1', False, True),
    ('ofii_1', 'sofii_1', False, True),
    # JKA: the game's search string is not the disc's label
    ('JEDIACAD', 'JEDIACAD_1', False, True),
    ('JEDIACAD_1', 'JEDIACAD_1', True, True),
    # Max Payne: the Joliet label vol prints, against the PVD's
    ('Max Payne', 'Max Payne', True, True),
    ('max payne', 'Max Payne', True, True),
    ('MAX_PAYNE', 'Max Payne', False, False),
    # the one way "whole" is NOT equality: /e /c:" VOLID" also passes a tail
    # of the label that starts after a space. Measured with Max Payne mounted:
    ('Payne', 'Max Payne', True, True),
    ('is Max Payne', 'Max Payne', True, True),
    ('ayne', 'Max Payne', False, True),
    ('x Payne', 'Max Payne', False, True),
    ('Max', 'Max Payne', False, True),
    # a disc with no label: vol prints "has no label." - no VOLID names it
    ('SOF', '', False, False),
    # nothing matches an unreadable label
    ('SOF', None, False, False),
])
def test_label_rule_matches_what_xp_did(volid, label, whole, substring):
    assert V.label_test_accepts('whole', volid, label) is whole
    assert V.label_test_accepts('substring', volid, label) is substring


def test_template_runs_the_whole_label_test():
    with open(TEMPLATE, 'rb') as fh:
        t = fh.read().decode('latin-1')
    i = t.index('\r\n:finddisc\r\n')
    body = t[i:t.index('\r\n:anydisc\r\n', i)]
    assert NEW_LINE + '\r\n' in body, ':finddisc must match the WHOLE label'
    assert 'find /i "%VOLID%"' not in body, \
        'the substring label test let SoF take SoF II\'s disc (2026-12-04)'
    assert V.finddisc_rule(t) == 'whole'
    assert V.finddisc_rule(OLD_LINE) == 'substring'
    assert V.finddisc_rule('@echo off\r\n') is None


@pytest.mark.parametrize('comment', ['rem ', 'REM ', '@rem ', ':: ', 'rem.'])
def test_a_commented_test_line_is_not_the_test_that_runs(comment):
    """A rem'd-out or rolled-back line must not decide which test runs: a
    launcher running the substring test that also carried the new line in a
    comment read as 'whole', and the SoF collision went unreported."""
    text = _launcher('SOF', r'_disc\disc.iso', OLD_LINE).replace(
        ':finddisc\r\n', ':finddisc\r\n%s%s\r\n' % (comment, NEW_LINE.strip()))
    assert NEW_LINE.strip() in text
    assert V.finddisc_rule(text) == 'substring'
    text = _launcher('SOF', r'_disc\disc.iso', NEW_LINE).replace(
        ':finddisc\r\n', ':finddisc\r\n%s%s\r\n' % (comment, OLD_LINE.strip()))
    assert V.finddisc_rule(text) == 'whole'


def test_both_tests_live_resolves_to_substring():
    """Ambiguity resolves in the direction that warns and fails: a second
    :finddisc block (cmd runs whichever its call reaches first) or both lines
    in one block reads as the substring test."""
    two_blocks = (_launcher('SOF', r'_disc\disc.iso', NEW_LINE)
                  + ':finddisc\r\n' + OLD_LINE + '\r\ngoto :eof\r\n')
    assert V.finddisc_rule(two_blocks) == 'substring'
    both = _launcher('SOF', r'_disc\disc.iso', NEW_LINE + '\r\n' + OLD_LINE)
    assert V.finddisc_rule(both) == 'substring'


def test_a_test_line_outside_finddisc_does_not_count():
    """Only the :finddisc block is the label test. The same text elsewhere -
    a different label's loop - is not what decides "is my disc here?"."""
    text = (_launcher('SOF', r'_disc\disc.iso', NEW_LINE)
            + ':other\r\n' + OLD_LINE + '\r\ngoto :eof\r\n')
    assert V.finddisc_rule(text) == 'whole'


# --------------------------------------------------------------------------
# 2. The label the validator reads is the one Windows shows
# --------------------------------------------------------------------------

# Max Payne's real Joliet volume id, bytes 40-71 of its SVD, read from the
# share's MaxPayne.bin: 'Max Payne', a UCS-2 NUL, five UCS-2 spaces, a NUL.
MAX_PAYNE_JOLIET_RAW = bytes.fromhex(
    '004d006100780020005000610079006e00650000002000200020002000200000')


def _ucs2(label, pad):
    """A 32-byte Joliet volume id: UCS-2BE `label`, padded the way real
    mastering tools pad it - 'space' (BF1942, MOHAA, System Shock 2) or
    'nul' (JKA, Red Faction, SoF, SoF II, both Serious Sams)."""
    raw = label.encode('utf-16-be')
    fill = (' ' if pad == 'space' else '\0').encode('utf-16-be')
    return (raw + fill * 16)[:32]


def _vd(vtype, label='', joliet=False, pad='space', escape=b'%/E', raw=None,
        pvd_pad=b' ', version=1, volset=''):
    b = bytearray(2048)
    b[0] = vtype
    b[1:6] = b'CD001'
    b[6] = version
    if vtype in (1, 2):
        if raw is not None:
            b[40:72] = raw
        elif joliet:
            b[40:72] = _ucs2(label, pad)
        else:
            b[40:72] = label.encode('latin-1').ljust(32, pvd_pad)
        if joliet:
            b[88:91] = escape
        if volset:
            b[190:190 + len(volset)] = volset.encode('latin-1')
    return bytes(b)


def make_image(path, pvd, joliet=None, sector=2048, offset=0, nsec=20,
               svds=None, pvd_pad=b' ', volset=''):
    """A disc image: 16 empty sectors, the PVD, then `svds` (default: one
    space-padded %/E Joliet SVD when `joliet` is given), the terminator."""
    sectors = [bytes(2048)] * 16 + [_vd(1, pvd, pvd_pad=pvd_pad, volset=volset)]
    if svds is None:
        svds = [_vd(2, joliet, joliet=True)] if joliet is not None else []
    sectors += svds
    sectors.append(_vd(255))
    sectors += [bytes(2048)] * (nsec - len(sectors))
    with open(path, 'wb') as fh:
        for s in sectors:
            if sector == 2048:
                fh.write(s)
            else:
                head = bytearray(offset)
                if offset >= 16:
                    head[15] = 1                  # mode 1
                fh.write(bytes(head) + s + bytes(sector - offset - 2048))


@pytest.mark.parametrize('sector,offset', [(2048, 0), (2352, 16), (2448, 16)])
def test_reader_returns_joliet_when_the_image_has_one(tmp_path, sector, offset):
    p = str(tmp_path / 'mp.img')
    make_image(p, 'MAX_PAYNE', 'Max Payne', sector, offset)
    assert V.iso_volume_labels(p) == ('MAX_PAYNE', 'Max Payne')
    assert V.iso_volume_label(p) == 'Max Payne'
    q = str(tmp_path / 'd2.img')
    make_image(q, 'DESCENT_II', None, sector, offset)
    assert V.iso_volume_labels(q) == ('DESCENT_II', None)
    assert V.iso_volume_label(q) == 'DESCENT_II'


@pytest.mark.parametrize('pad', ['space', 'nul'])
@pytest.mark.parametrize('escape', [b'%/@', b'%/C', b'%/E'])
def test_reader_takes_every_joliet_level_and_strips_its_padding(tmp_path, pad, escape):
    """Seven of the library's ten Joliet labels end in UCS-2 NULs, and four
    of its discs use the %/@ escape. A reader that strips only spaces, or
    knows only %/E, passes every space-padded %/E fixture and gets the real
    discs wrong - so the fixtures are built the way the real discs are."""
    p = str(tmp_path / 'j.iso')
    make_image(p, 'SOFII_1', svds=[_vd(2, 'sofii_1', joliet=True, pad=pad, escape=escape)])
    assert V.iso_volume_labels(p) == ('SOFII_1', 'sofii_1')
    assert V.iso_volume_label(p) == 'sofii_1'


def test_reader_reads_max_paynes_real_joliet_bytes(tmp_path):
    p = str(tmp_path / 'mp.iso')
    make_image(p, 'MAX_PAYNE', svds=[_vd(2, joliet=True, raw=MAX_PAYNE_JOLIET_RAW)])
    assert V.iso_volume_labels(p) == ('MAX_PAYNE', 'Max Payne')
    assert V.label_test_accepts('whole', 'Max Payne', V.iso_volume_label(p))


def test_reader_ignores_a_supplementary_descriptor_that_is_not_joliet(tmp_path):
    """A type-2 descriptor is Joliet only with a UCS-2 escape (and version
    1): any other SVD is not what Windows mounts through, so its label is
    not the one vol shows."""
    p = str(tmp_path / 'svd.iso')
    make_image(p, 'PVD_LABEL', svds=[_vd(2, 'OTHER_SVD', escape=b'\0\0\0')])
    assert V.iso_volume_labels(p) == ('PVD_LABEL', None)
    assert V.iso_volume_label(p) == 'PVD_LABEL'
    q = str(tmp_path / 'v2.iso')
    make_image(q, 'PVD_LABEL', svds=[_vd(2, 'ENHANCED', joliet=True, version=2)])
    assert V.iso_volume_labels(q) == ('PVD_LABEL', None)
    # the FIRST Joliet descriptor is the one (CdFindActiveVolDescriptor breaks
    # at its first match): two Joliet SVDs with different labels, behind a
    # non-Joliet SVD that must be walked past
    r = str(tmp_path / 'two.iso')
    make_image(r, 'PVD_LABEL', svds=[_vd(2, 'OTHER_SVD', escape=b'\0\0\0'),
                                     _vd(2, 'First Joliet', joliet=True, pad='nul'),
                                     _vd(2, 'Second Joliet', joliet=True, pad='nul',
                                         escape=b'%/@')])
    assert V.iso_volume_labels(r) == ('PVD_LABEL', 'First Joliet')


@pytest.mark.parametrize('jescape', [b'%/E', b'%/@'])
def test_a_descriptor_that_is_not_version_1_ends_the_scan(tmp_path, jescape):
    """Both CDFS loops BREAK at a descriptor whose version is not 1
    (fsctrl.c CdFindPrimaryVd / CdFindActiveVolDescriptor). genisoimage
    -iso-level 4 writes an ISO 9660:1999 Enhanced Volume Descriptor (type 2,
    version 2) AHEAD of the Joliet SVD, so Windows never reaches the Joliet
    label and shows the PVD's - a reader that skips the EVD and keeps
    scanning FAILs the right VOLID there and passes the wrong one. The v2.iso
    case above has nothing after its version-2 descriptor, so it cannot tell
    skipping from stopping; this one can."""
    p = str(tmp_path / 'evd.iso')
    make_image(p, 'GAMEDISC', svds=[_vd(2, 'GAMEDISC', version=2),
                                    _vd(2, 'Game Disc', joliet=True, pad='nul',
                                        escape=jescape)])
    assert V.iso_volume_labels(p) == ('GAMEDISC', None)
    assert V.iso_volume_label(p) == 'GAMEDISC'
    # ...and the Joliet label still counts when the EVD comes AFTER it
    q = str(tmp_path / 'evd_after.iso')
    make_image(q, 'GAMEDISC', svds=[_vd(2, 'Game Disc', joliet=True, pad='nul',
                                        escape=jescape),
                                    _vd(2, 'GAMEDISC', version=2)])
    assert V.iso_volume_labels(q) == ('GAMEDISC', 'Game Disc')


def test_reader_strips_nuls_from_a_pvd_label_too(tmp_path):
    """CDFS strips trailing NULs and spaces from either descriptor. Every PVD
    in the library is space-padded today; a NUL-padded one must not turn a
    right VOLID into a failure."""
    p = str(tmp_path / 'nul.iso')
    make_image(p, 'SOF', pvd_pad=b'\0')
    assert V.iso_volume_labels(p) == ('SOF', None)
    assert V.label_test_accepts('whole', 'SOF', V.iso_volume_label(p))


@pytest.mark.parametrize('pad', ['space', 'nul'])
def test_a_blank_joliet_label_is_blank_not_the_pvds(tmp_path, pad):
    """Windows mounts through the Joliet descriptor whether or not its label
    is blank, and then prints "has no label." - it does not fall back to the
    PVD's label. A blank Joliet label is "", never None."""
    p = str(tmp_path / 'blank.iso')
    make_image(p, 'GAME', svds=[_vd(2, '', joliet=True, pad=pad)])
    assert V.iso_volume_labels(p) == ('GAME', '')
    assert V.iso_volume_label(p) == ''
    assert not V.label_test_accepts('whole', 'GAME', V.iso_volume_label(p))


def test_reader_says_none_for_a_file_with_no_volume_descriptor(tmp_path):
    p = tmp_path / 'junk.iso'
    p.write_bytes(bytes(2048 * 20))
    assert V.iso_volume_labels(str(p)) is None
    assert V.iso_volume_label(str(p)) is None
    assert V.iso_disc_identity(str(p)) is None


def test_disc_identity_tells_copies_from_different_discs(tmp_path):
    a, b, c, d = (str(tmp_path / n) for n in ('a.iso', 'b.iso', 'c.bin', 'd.iso'))
    make_image(a, 'GAMEDISC')
    make_image(b, 'GAMEDISC')
    make_image(c, 'GAMEDISC', sector=2352, offset=16)    # same disc, raw container
    make_image(d, 'GAMEDISC', volset='SECOND PRESSING')
    assert V.iso_disc_identity(a) == V.iso_disc_identity(b) == V.iso_disc_identity(c)
    assert V.iso_disc_identity(a) != V.iso_disc_identity(d)


# --------------------------------------------------------------------------
# 3. The validator catches both defects on a library built to show them
# --------------------------------------------------------------------------

def _launcher(volid, image, line):
    return ('@echo off\r\n'
            'set "IMAGE=%%~dp0%s"\r\n'
            'set "VOLID=%s"\r\n'
            'set "MARKER=NOFILE.XXX"\r\n'
            ':finddisc\r\n'
            'set "DISCDRV="\r\n'
            'for %%%%D in (D E F) do (\r\n'
            '    if not defined DISCDRV (\r\n'
            '%s\r\n'
            '    )\r\n'
            ')\r\n'
            'goto :eof\r\n' % (image, volid, line))


def _title(lib, name, volid, label, line, joliet=None, svds=None, volset='',
           image=r'_disc\disc.iso', subdir=None):
    r"""A title with one mount launcher (Play.bat, or <subdir>\Play.bat) whose
    IMAGE is %~dp0<image>, and the disc at <title>\_disc\disc.iso."""
    tdir = lib / name
    (tdir / '_disc').mkdir(parents=True)
    make_image(str(tdir / '_disc' / 'disc.iso'), label, joliet, svds=svds, volset=volset)
    bdir = tdir / subdir if subdir else tdir
    bdir.mkdir(parents=True, exist_ok=True)
    (bdir / 'Play.bat').write_bytes(_launcher(volid, image, line).encode('latin-1'))
    (tdir / 'launch.txt').write_text('%sPlay.bat\t%s\tPlay.bat\r\n'
                                     % (subdir + '\\' if subdir else '', name))
    return tdir


@pytest.mark.parametrize('line,collides', [(OLD_LINE, True), (NEW_LINE, False)])
def test_collision_pass_fails_sof_taking_sof2s_disc(tmp_path, line, collides):
    _title(tmp_path, 'SoF', 'SOF', 'SOF', line)
    _title(tmp_path, 'SoF2', 'sofii_1', 'sofii_1', line)
    got = V.check_disc_label_collisions(str(tmp_path), ['SoF', 'SoF2'])
    if collides:
        assert [p.title for p in got] == ['SoF'], [p.detail for p in got]
        assert 'sofii_1' in got[0].detail and got[0].severity == 'fail'
        # the cure for a substring launcher is regenerating it, not a VOLID
        # edit - 'SOF' already IS its disc's whole label
        assert 'SUBSTRING' in got[0].detail
        assert 'mount-launcher-template.bat' in got[0].detail
        assert 'Set VOLID' not in got[0].detail
    else:
        assert got == []


def test_collision_pass_judges_other_discs_by_their_joliet_label(tmp_path):
    """The other disc's PVD says B_DISC and its Joliet label says 'Max Payne':
    Windows shows 'Max Payne', so Max Payne's launcher would take that disc.
    Judging other discs by the PVD would find no collision at all."""
    _title(tmp_path, 'MaxPayne', 'Max Payne', 'MAX_PAYNE', NEW_LINE, joliet='Max Payne')
    _title(tmp_path, 'Other', 'Max Payne', 'B_DISC', NEW_LINE,
           svds=[_vd(2, 'Max Payne', joliet=True, pad='nul', escape=b'%/@')])
    got = V.check_disc_label_collisions(str(tmp_path), ['MaxPayne', 'Other'])
    assert sorted(p.title for p in got) == ['MaxPayne', 'Other'], [p.detail for p in got]
    mine = [p for p in got if p.title == 'MaxPayne'][0]
    assert "Other's disc, labelled 'Max Payne'" in mine.detail
    # two different discs that SHOW the same label: no VOLID separates them
    assert 'no VOLID taken from its own label can tell the two discs apart' in mine.detail
    assert 'MARKER' in mine.detail and 'Set VOLID' not in mine.detail


def test_collision_pass_catches_a_volid_that_is_a_tail_of_another_label(tmp_path):
    """'Payne' passes " Volume in drive D is Max Payne" (measured, see the
    table above) - the one way the whole-label test is wider than equality.
    Where the VOLID is wrong for its own disc too, the cure is its own whole
    label; where its own disc's label IS that tail, no VOLID taken from its
    own label can help, and the message says the MARKER is what can."""
    fixable, inherent = tmp_path / 'fixable', tmp_path / 'inherent'
    for lib in (fixable, inherent):
        _title(lib, 'MaxPayne', 'Max Payne', 'MAX_PAYNE', NEW_LINE, joliet='Max Payne')
    _title(fixable, 'Payne2', 'Payne', 'PAYNE_2', NEW_LINE)
    got = V.check_disc_label_collisions(str(fixable), ['MaxPayne', 'Payne2'])
    assert [p.title for p in got] == ['Payne2'], [p.detail for p in got]
    assert "MaxPayne's disc, labelled 'Max Payne'" in got[0].detail
    assert "Set VOLID to its own disc's WHOLE label ('PAYNE_2')" in got[0].detail
    _title(inherent, 'Payne', 'Payne', 'Payne', NEW_LINE)
    got = V.check_disc_label_collisions(str(inherent), ['MaxPayne', 'Payne'])
    assert [p.title for p in got] == ['Payne'], [p.detail for p in got]
    assert "MaxPayne's disc, labelled 'Max Payne'" in got[0].detail
    # 'Payne' is its own WHOLE label: every VOLID drawn from it - the label,
    # or a tail after a space - passes on 'Max Payne' too
    assert 'no VOLID taken from its own label can tell the two discs apart' in got[0].detail
    assert 'Set VOLID' not in got[0].detail


# The collision message's remedy, case by case: (rule, VOLID, own label, the
# other disc's label) -> what the message must say and must not say. Every
# case is a real collision (the launcher's test accepts the other label).
CURE_CASES = [
    # SoF on the old test: 'SOF' is already its whole label - regenerate only
    ('substring', 'SOF', 'SOF', 'sofii_1',
     ['the cure is the whole-label test, not another VOLID'],
     ['Set VOLID', 'set VOLID', 'will not cure']),
    # a substring launcher beside a DIFFERENT disc showing its own label:
    # regenerating leaves the same FAIL, so it must not be offered as the cure
    ('substring', 'GAMEDISC', 'GAMEDISC', 'GAMEDISC',
     ['will not cure', 'MARKER'],
     ['the cure is the whole-label test', 'set VOLID']),
    # a substring launcher whose VOLID is a tail of the other label while its
    # own label is not: regenerate AND fix the VOLID
    ('substring', 'Payne', 'PAYNE_2', 'Max Payne',
     ['would still take that disc', 'mount-launcher-template.bat',
      "AND set VOLID to its own disc's WHOLE label ('PAYNE_2')"],
     ['will not cure', 'not another VOLID']),
    # ...and where its own label IS that tail, nothing a VOLID can do helps
    ('substring', 'Payne', 'Payne', 'Max Payne',
     ['will not cure', 'MARKER', 'no VOLID taken from its own label'],
     ['set VOLID', 'Set VOLID', 'not another VOLID']),
    # whole-label launchers
    ('whole', 'Payne', 'PAYNE_2', 'Max Payne',
     ["Set VOLID to its own disc's WHOLE label ('PAYNE_2')"],
     ['MARKER', 'SUBSTRING']),
    ('whole', 'Max Payne', 'Max Payne', 'Max Payne',
     ['no VOLID taken from its own label can tell the two discs apart', 'MARKER'],
     ['Set VOLID', 'SUBSTRING']),
    # its own disc shows NO label: only a marker-only launcher can find it
    ('whole', 'GAME', '', 'GAME',
     ['shows NO label', 'MARKER alone'],
     ['Set VOLID', 'SUBSTRING']),
    ('substring', 'GAME', '', 'GAME',
     ['will not cure', 'shows NO label', 'MARKER alone'],
     ['set VOLID']),
    # ...while a blank own label does not stop regenerating from curing a
    # collision the whole-label test would refuse (check_title FAILs the
    # blank label itself)
    ('substring', 'GAME', '', 'GAMES_2',
     ['not another VOLID'],
     ['will not cure', 'MARKER']),
    # its own label could not be read: the VOLID advice says it is unchecked
    ('whole', 'Payne', None, 'Max Payne',
     ['Set VOLID', 'unchecked'],
     ['MARKER']),
]


@pytest.mark.parametrize('rule,volid,own,other,says,never', CURE_CASES)
def test_collision_cure_names_only_a_remedy_that_works(rule, volid, own, other, says, never):
    """The remedy is checked before it is named. A cure that leaves the same
    FAIL in place - 'regenerate' for a substring launcher whose VOLID the
    whole-label test still takes, 'no VOLID can tell them apart' where one
    can - sends the operator round the loop again."""
    assert V.label_test_accepts(rule, volid, other), 'not a collision: a bad case'
    cure = V.collision_cure(rule, volid, own, other)
    for s in says:
        assert s in cure, (s, cure)
    for s in never:
        assert s not in cure, (s, cure)


def test_every_remedy_named_would_refuse_that_disc():
    """Over a grid of labels and VOLIDs, apply what the message says and
    check the collision is really gone: 'regenerate' alone means the
    whole-label test refuses the other disc with the SAME VOLID; 'set VOLID
    to its own disc's WHOLE label' means that label is refused there; and
    'MARKER' is named only where no VOLID drawn from the launcher's own
    label - the whole label or a tail after a space - would be."""
    labels = ['SOF', 'sofii_1', 'Max Payne', 'Payne', 'PAYNE_2', 'GAMEDISC', 'JEDIACAD_1', '']
    volids = ['SOF', 'sofii', 'Payne', 'Max Payne', 'GAMEDISC', 'JEDIACAD', 'is Max Payne']
    branches = set()
    for rule in ('substring', 'whole'):
        for volid in volids:
            for own in labels:
                for other in labels:
                    if not V.label_test_accepts(rule, volid, other):
                        continue
                    cure = V.collision_cure(rule, volid, own, other)
                    tails = [own.split(' ', i)[-1] for i in range(own.count(' ') + 1)] \
                        if own else []
                    if 'MARKER' in cure:
                        branches.add((rule, 'marker'))
                        assert not any(not V.label_test_accepts('whole', t, other)
                                       for t in tails), (rule, volid, own, other, cure)
                    elif 'not another VOLID' in cure:
                        branches.add((rule, 'regenerate'))
                        assert not V.label_test_accepts('whole', volid, other), cure
                    else:
                        branches.add((rule, 'own whole label'))
                        assert "WHOLE label (%r)" % own in cure, cure
                        assert not V.label_test_accepts('whole', own, other), cure
    # every remedy is reached; a whole-label launcher is never told to regenerate
    assert branches == {('substring', 'marker'), ('substring', 'regenerate'),
                        ('substring', 'own whole label'), ('whole', 'marker'),
                        ('whole', 'own whole label')}, branches


def test_two_copies_of_one_disc_are_not_the_wrong_disc(tmp_path):
    """Two titles staging the SAME disc (one image's volume descriptors) are
    not each other's "wrong disc"; a different disc with the same label is."""
    _title(tmp_path, 'GameA', 'GAMEDISC', 'GAMEDISC', NEW_LINE)
    _title(tmp_path, 'GameA-MP', 'GAMEDISC', 'GAMEDISC', NEW_LINE)
    assert V.check_disc_label_collisions(str(tmp_path), ['GameA', 'GameA-MP']) == []
    _title(tmp_path, 'GameB', 'GAMEDISC', 'GAMEDISC', NEW_LINE, volset='ANOTHER DISC')
    got = V.check_disc_label_collisions(str(tmp_path), ['GameA', 'GameA-MP', 'GameB'])
    assert sorted(p.title for p in got) == ['GameA', 'GameA-MP', 'GameB', 'GameB'], \
        [p.detail for p in got]
    assert all("GameB's disc" in p.detail for p in got if p.title != 'GameB')


def test_a_titles_own_second_disc_is_still_the_wrong_disc(tmp_path):
    """CD1 and CD2 of ONE title are different discs: a CD1 launcher whose
    test takes CD2's label starts the game against CD2. Skipping every disc
    of the launcher's own title - rather than only its own image - would
    hide exactly this."""
    t = tmp_path / 'Game'
    (t / '_disc').mkdir(parents=True)
    make_image(str(t / '_disc' / 'cd1.iso'), 'GAME')
    make_image(str(t / '_disc' / 'cd2.iso'), 'GAME_CD2')
    (t / 'Play CD1.bat').write_bytes(
        _launcher('GAME', r'_disc\cd1.iso', OLD_LINE).encode('latin-1'))
    (t / 'Play CD2.bat').write_bytes(
        _launcher('GAME_CD2', r'_disc\cd2.iso', NEW_LINE).encode('latin-1'))
    got = V.check_disc_label_collisions(str(tmp_path), ['Game'])
    assert [(p.title, p.detail.split(':')[0]) for p in got] == [('Game', 'Play CD1.bat')], \
        [p.detail for p in got]
    assert "Game's disc, labelled 'GAME_CD2'" in got[0].detail
    # on the whole-label test the two discs are told apart
    (t / 'Play CD1.bat').write_bytes(
        _launcher('GAME', r'_disc\cd1.iso', NEW_LINE).encode('latin-1'))
    assert V.check_disc_label_collisions(str(tmp_path), ['Game']) == []


# findstr without /l /e /c: - a SUBSTRING test this check does not recognise
UNKNOWN_LINE = '        vol %%D: 2>nul | findstr /i "%VOLID%" >nul && set "DISCDRV=%%D"'


def test_a_label_test_the_check_cannot_model_is_warned(tmp_path):
    """check_title()'s WARN is the ONLY report such a launcher gets: the
    collision pass cannot model the test and passes it over. This launcher
    really does take SoF II's disc (findstr without /c: matches any of its
    words anywhere in the line), so deleting the WARN would leave that
    reported nowhere."""
    _title(tmp_path, 'SoF', 'SOF', 'SOF', UNKNOWN_LINE)
    _title(tmp_path, 'SoF2', 'sofii_1', 'sofii_1', NEW_LINE)
    text = (tmp_path / 'SoF' / 'Play.bat').read_bytes().decode('latin-1')
    assert V.finddisc_rule(text) is None
    got = _disc_problems(tmp_path, 'SoF')
    assert [p.severity for p in got] == ['warn'], [p.detail for p in got]
    assert 'neither label test' in got[0].detail
    assert "another title's disc" in got[0].detail
    assert V.check_disc_label_collisions(str(tmp_path), ['SoF', 'SoF2']) == []


def _disc_problems(lib, title):
    return [p for p in V.check_title(str(lib), title) if p.check == 'disc-mount']


def test_own_label_check_reads_the_label_windows_shows(tmp_path):
    _title(tmp_path, 'MaxPayne', 'MAX_PAYNE', 'MAX_PAYNE', NEW_LINE, joliet='Max Payne')
    got = _disc_problems(tmp_path, 'MaxPayne')
    assert [p.severity for p in got] == ['fail'], [p.detail for p in got]
    assert "'Max Payne'" in got[0].detail and 'MAX_PAYNE' in got[0].detail
    _title(tmp_path, 'MaxPayne2', 'Max Payne', 'MAX_PAYNE', NEW_LINE, joliet='Max Payne')
    assert _disc_problems(tmp_path, 'MaxPayne2') == []
    # the real bytes: NUL-padded Joliet, as the share's MaxPayne.bin has them
    _title(tmp_path, 'MaxPayne3', 'Max Payne', 'MAX_PAYNE', NEW_LINE,
           svds=[_vd(2, joliet=True, raw=MAX_PAYNE_JOLIET_RAW)])
    assert _disc_problems(tmp_path, 'MaxPayne3') == []


def test_own_label_check_reads_the_pvd_label_behind_an_evd(tmp_path):
    """check_title() on a disc whose Enhanced Volume Descriptor sits ahead of
    its Joliet SVD: Windows shows the PVD's label there, so that is the
    VOLID that passes, and the Joliet label it never reaches FAILs."""
    svds = [_vd(2, 'GAMEDISC', version=2), _vd(2, 'Game Disc', joliet=True, pad='nul')]
    _title(tmp_path, 'EvdRight', 'GAMEDISC', 'GAMEDISC', NEW_LINE, svds=svds)
    assert _disc_problems(tmp_path, 'EvdRight') == []
    _title(tmp_path, 'EvdWrong', 'Game Disc', 'GAMEDISC', NEW_LINE, svds=svds)
    got = _disc_problems(tmp_path, 'EvdWrong')
    assert [p.severity for p in got] == ['fail'], [p.detail for p in got]
    assert "never matches its own disc, which Windows shows as 'GAMEDISC'" in got[0].detail


def test_own_label_check_fails_a_substring_volid_under_the_whole_rule(tmp_path):
    _title(tmp_path, 'JKA', 'JEDIACAD', 'JEDIACAD_1', NEW_LINE, joliet='JEDIACAD_1')
    got = _disc_problems(tmp_path, 'JKA')
    assert [p.severity for p in got] == ['fail']
    assert 'MARKER' in got[0].detail and 'MOUNT FAILED' in got[0].detail
    _title(tmp_path, 'JKA2', 'JEDIACAD_1', 'JEDIACAD_1', NEW_LINE, joliet='JEDIACAD_1')
    assert _disc_problems(tmp_path, 'JKA2') == []


def test_own_label_check_fails_a_disc_that_shows_no_label(tmp_path):
    _title(tmp_path, 'Blank', 'GAME', 'GAME', NEW_LINE, svds=[_vd(2, '', joliet=True)])
    got = _disc_problems(tmp_path, 'Blank')
    assert [p.severity for p in got] == ['fail'], [p.detail for p in got]
    assert 'NO label' in got[0].detail and "PVD says 'GAME'" in got[0].detail


def test_a_launcher_still_on_the_substring_test_is_warned(tmp_path):
    _title(tmp_path, 'BW', 'BROODWAR', 'BROODWAR', OLD_LINE)
    got = _disc_problems(tmp_path, 'BW')
    assert [p.severity for p in got] == ['warn'], [p.detail for p in got]
    assert 'SUBSTRING' in got[0].detail


def test_a_missing_image_says_what_the_launcher_will_say(tmp_path):
    t = _title(tmp_path, 'Gone', 'GONE', 'GONE', NEW_LINE)
    os.remove(str(t / '_disc' / 'disc.iso'))
    got = _disc_problems(tmp_path, 'Gone')
    assert [p.severity for p in got] == ['fail'], [p.detail for p in got]
    assert 'The disc image is missing from the game folder' in got[0].detail
    assert 'no drive appeared' not in got[0].detail


def test_a_launcher_one_level_down_may_mount_its_parents_disc(tmp_path):
    r"""Title\Expansion\Play.bat with IMAGE=%~dp0..\_disc\disc.iso resolves
    INSIDE its title on a box. find_ci_path() cannot take `..`, which made
    this a false 'not in the tree' FAIL and hid it from the collision pass."""
    _title(tmp_path, 'Parent', 'PARENT', 'PARENT', NEW_LINE,
           image=r'..\_disc\disc.iso', subdir='Expansion')
    assert _disc_problems(tmp_path, 'Parent') == []
    _title(tmp_path, 'Clash', 'PARENT', 'PARENT', NEW_LINE, volset='NOT THE SAME DISC')
    got = V.check_disc_label_collisions(str(tmp_path), ['Clash', 'Parent'])
    assert ('Parent', 'Expansion\\Play.bat') in [(p.title, p.detail.split(':')[0]) for p in got]


@pytest.mark.parametrize('image', [r'..\..\Other\_disc\disc.iso', r'..\_disc\disc.iso'])
def test_an_image_path_that_climbs_out_of_the_title_fails(tmp_path, image):
    """GAMESYNC copies each title on its own: a path that leaves the title
    names another title's tree on a box, or nothing."""
    _title(tmp_path, 'Other', 'OTHER', 'OTHER', NEW_LINE)
    # one level down, ..\..\ leaves the title; at the top level, ..\ does
    sub = 'Expansion' if image.startswith('..\\..') else None
    _title(tmp_path, 'Climber', 'OTHER', 'OTHER', NEW_LINE, image=image, subdir=sub)
    got = _disc_problems(tmp_path, 'Climber')
    assert [p.severity for p in got] == ['fail'], [p.detail for p in got]
    assert 'climbs out of the title' in got[0].detail
    assert V.check_disc_label_collisions(str(tmp_path), ['Climber', 'Other']) == []


def _sub_title(lib):
    r"""StarCraft's shape: a top-level launcher, and Brood War's one level down
    with its OWN _disc\ beside it (its %~dp0 is BroodWar\). Plus .bat files
    that must NOT be taken for launchers: a launcher-shaped one in the
    title's own _disc\ (one level down, but a `_` payload directory), one
    two levels deep, and a plain FLEETRES.BAT beside the real launcher."""
    t = _title(lib, 'StarCraft', 'STARCRAFT', 'STARCRAFT', NEW_LINE)
    (t / '_disc' / 'stray.bat').write_bytes(
        _launcher('SOF', r'disc.iso', OLD_LINE).encode('latin-1'))
    (t / 'FLEETRES.BAT').write_bytes(b'@echo off\r\nset "FR_W=1024"\r\n')
    bw = t / 'BroodWar'
    (bw / '_disc').mkdir(parents=True)
    make_image(str(bw / '_disc' / 'bw.iso'), 'BROODWAR')
    (bw / 'Play Brood War.bat').write_bytes(
        _launcher('BROODWAR', r'_disc\bw.iso', OLD_LINE).encode('latin-1'))
    (bw / '_disc' / 'x.bat').write_bytes(
        _launcher('SOF', r'bw.iso', OLD_LINE).encode('latin-1'))
    (bw / 'deep').mkdir()
    (bw / 'deep' / 'y.bat').write_bytes(
        _launcher('SOF', r'..\_disc\bw.iso', OLD_LINE).encode('latin-1'))
    return t


def test_a_launcher_one_level_down_is_checked_from_its_own_directory(tmp_path):
    t = _sub_title(tmp_path)
    names = [n for n, _, _ in V._mount_launchers(str(t))]
    assert names == ['Play.bat', 'BroodWar\\Play Brood War.bat'], names
    got = _disc_problems(tmp_path, 'StarCraft')
    # its image resolves from BroodWar\ (no "not in the tree"), its label
    # matches, and only the old substring test is reported
    assert [(p.severity, p.detail.split(':')[0]) for p in got] == \
        [('warn', 'BroodWar\\Play Brood War.bat')], [p.detail for p in got]


def test_the_collision_pass_sees_a_launcher_one_level_down(tmp_path):
    _sub_title(tmp_path)
    _title(tmp_path, 'BroodWarPlus', 'X', 'BROODWAR_PLUS_EDITION', NEW_LINE)
    got = V.check_disc_label_collisions(str(tmp_path), ['BroodWarPlus', 'StarCraft'])
    assert [(p.title, p.detail.split(':')[0]) for p in got] == \
        [('StarCraft', 'BroodWar\\Play Brood War.bat')], [p.detail for p in got]
    assert 'BROODWAR_PLUS_EDITION' in got[0].detail


# --------------------------------------------------------------------------
# 4. The collision pass is wired into the run that gates the library
# --------------------------------------------------------------------------

def test_main_runs_the_collision_pass():
    """Every test above calls check_disc_label_collisions directly. Once the
    library has no collision, deleting its call from main() would leave them
    all green - and the SoF/SoF II guard gone."""
    assert 'check_disc_label_collisions(' in inspect.getsource(V.main)


def test_the_validator_run_fails_a_library_with_a_collision(tmp_path):
    """End to end, as suite [6] runs it: --json over a library holding SoF
    on the old substring test beside SoF II must exit 1 with the collision.
    TMPDIR points the run's lock file into tmp_path, so it never queues
    behind - or blocks - a real run over the share."""
    lib = tmp_path / 'lib'
    _title(lib, 'SoF', 'SOF', 'SOF', OLD_LINE)
    _title(lib, 'SoF2', 'sofii_1', 'sofii_1', NEW_LINE)
    env = dict(os.environ, TMPDIR=str(tmp_path))
    r = subprocess.run([sys.executable, VALIDATOR, '--library', str(lib), '--json',
                        '--no-wait'], capture_output=True, text=True, env=env, timeout=120)
    if r.returncode == 75:
        pytest.skip('LOUD SKIP: another validator run holds the lock')
    assert r.returncode == 1, r.stdout[-2000:] + r.stderr[-2000:]
    probs = json.loads(r.stdout)['problems']
    hits = [p for p in probs if p['title'] == 'SoF' and p['check'] == 'disc-mount'
            and p['severity'] == 'fail' and 'sofii_1' in p['detail']]
    assert hits, probs


# --------------------------------------------------------------------------
# 5. Every shipped launcher's VOLID is its image's whole label (reads the SHARE)
# --------------------------------------------------------------------------

def _generator_tables():
    """LAUNCHERS and UNSHIPPED from scripts/fleet/make-mount-launcher.py, the
    one place the spec -> launcher pairing is written (read with ast, so
    scripts/fleet never lands on this process's sys.path)."""
    with open(GEN) as f:
        tree = ast.parse(f.read())
    out = {}
    for node in tree.body:
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
                and node.targets[0].id in ('LAUNCHERS', 'UNSHIPPED')):
            out[node.targets[0].id] = ast.literal_eval(node.value)
    return out['LAUNCHERS'], out['UNSHIPPED']


def test_every_spec_volid_is_the_label_its_image_shows():
    """Each LAUNCHERS spec's image is found where its launcher sits in the
    library - no guessing which title it belongs to - and every spec is
    either checked or named in UNSHIPPED. An image that does not resolve is
    a failure here, not a quiet skip."""
    launchers, unshipped = _generator_tables()
    specs = sorted(f for f in os.listdir(SPECS) if f.endswith('.json'))
    assert sorted([s for s, _ in launchers] + list(unshipped)) == specs
    if not os.path.isdir(LIBRARY):
        pytest.skip('LOUD SKIP: %s is not mounted - the specs\' VOLIDs were NOT '
                    'checked against their images' % LIBRARY)
    bad = []
    for spec_name, rel in launchers:
        with open(os.path.join(SPECS, spec_name)) as fh:
            v = json.load(fh)['vars']
        tdir = os.path.join(LIBRARY, rel.split('/')[0])
        bdir = os.path.dirname(os.path.join(LIBRARY, *rel.split('/')))
        img, escapes = V._image_in_title(tdir, bdir, v['IMAGE'].replace('%~dp0', ''))
        if img is None or escapes:
            bad.append('%s: its image %s does not resolve in %s' % (spec_name, v['IMAGE'], rel))
            continue
        if img.lower().endswith('.cue'):
            img = V.find_ci(os.path.dirname(img), V._cue_binary(V.read_text(img)))
        label = V.iso_volume_label(img)
        if not V.label_test_accepts('whole', v['VOLID'], label):
            bad.append('%s: VOLID %r, image shows %r' % (spec_name, v['VOLID'], label))
    assert not bad, bad
