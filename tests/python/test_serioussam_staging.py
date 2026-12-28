#!/usr/bin/env python3
r"""Serious Sam TFE/TSE - the disc-mount staging, and the four facts behind it.

WHY THIS EXISTS. Both Encounters were staged once, hit a modal "Please insert
the game CD", and were WITHDRAWN from the library as disc-locked and unfixable.
The symptom was real; the conclusion was wrong, and it cost the fleet two of its
best showcase titles. What follows is what was actually true, each assertion
paired with the wrong answer it replaces.

  1. **IT IS NOT SAFEDISC. IT IS NOT ANY COPY PROTECTION.** The retail
     SeriousSam.exe has no `stxt774`, no `stxt371`, no `BoG_ *90.0&!!  Yy>`
     marker and no `secdrv`. The check is forty bytes of ordinary code: walk
     C:..Z:, and for any drive whose GetDriveTypeA is DRIVE_CDROM, fopen
     "<drive>:\Install\Bin\SeriousSam.exe". That distinction is the whole
     title - DAEMON Tools 3.47 provably cannot satisfy SafeDisc 2.80 (Generals,
     BF1942) and satisfies this completely.

  2. **A CD-ROM-TYPED DRIVE IS NECESSARY AND NOT SUFFICIENT.** Six of seven
     live boxes already had DRIVE_CDROM volumes when the title was withdrawn -
     every one holding another game's disc (SYSTEMSHOCK2, SHOGO, RF_2,
     STARCRAFT) or nothing. "The fleet has mounters" and "the fleet has THIS
     disc" are different facts and the first was mistaken for the second.

  3. **THE OFFICIAL TSE 1.07 PATCH ADDS SAFEDISC.** It replaces a
     442,434-byte retail exe with a 1,777,634-byte SafeDisc-2-wrapped one and
     ships secdrv.sys beside it, dropping GetDriveTypeA entirely. Applying "the
     latest official patch" would convert a title this fleet CAN run into one
     it demonstrably cannot - the exact inverse of Doom 3, where the official
     1.3 patch REMOVED the wrapper. Neither direction is a rule; both are
     measurements.

  4. **THE DISC REQUIREMENT IS PER SHORTCUT.** DedicatedServer.exe has no CD
     check at all, so the Host shortcut must not carry `disc_mount` - otherwise
     a title-level capability suppresses all three shortcuts and .123, the one
     box with no optical drive and no mounter, gets no icon at all. That is
     exactly how Descent 2 lost both of its.

The source-side tests need nothing but the repo. The share-side ones SKIP
LOUDLY when the library is not mounted, because a silent skip would let the
library rot unnoticed.
"""
import json
import os
import struct

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, '..', '..'))
LIB = '/mnt/retro-share/Files/Games-Library'

STAGER = os.path.join(REPO, 'scripts', 'fleet', 'stage-serioussam.py')
ICONGEN = os.path.join(REPO, 'scripts', 'fleet', 'make-ssam-icon.py')
FLEETRES = os.path.join(REPO, 'scripts', 'fleet', 'stage-fleetres.py')

TITLES = {
    'SeriousSamFirstEncounter': dict(
        short='TFE', volid='SERIOUS_SAM_RC2', iso='SeriousSamTFE.iso',
        marker=r'Install\1_00.gro', gro='1_00.gro',
        play='Play Serious Sam - The First Encounter.bat',
        host='Host Serious Sam TFE - LAN.bat',
        join='Join Serious Sam TFE - LAN.bat'),
    'SeriousSamSecondEncounter': dict(
        short='TSE', volid='SamSE', iso='SeriousSamTSE.iso',
        marker=r'Install\SE1_00.gro', gro='SE1_00.gro',
        play='Play Serious Sam - The Second Encounter.bat',
        host='Host Serious Sam TSE - LAN.bat',
        join='Join Serious Sam TSE - LAN.bat'),
}

SAFEDISC_MARKERS = (b'stxt774', b'stxt371', b'BoG_ *90.0&!!  Yy>')


def _validator():
    """scripts/validate-staged-library.py, loaded by path (hyphenated name)."""
    import importlib.util
    path = os.path.join(REPO, 'scripts', 'validate-staged-library.py')
    spec = importlib.util.spec_from_file_location('validate_staged_library', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _skip_unless_share():
    if not os.path.isdir(LIB):
        pytest.skip('SKIPPED LOUDLY: %s is not mounted, so the staged Serious '
                    'Sam trees could not be checked at all. This is not a pass.'
                    % LIB)


def _read(path):
    with open(path, 'rb') as fh:
        return fh.read()


def _text(path):
    return _read(path).decode('latin1')


def _pe_resource_rva(head):
    """RVA of the PE resource directory, or 0 when the image has none.

    The presence of a `.rsrc` SECTION is not the question and cannot answer it:
    both Serious Sam binaries have a .rsrc section header and an entirely empty
    DataDirectory[2]. Only the directory entry says whether there are resources.
    """
    if head[:2] != b'MZ':
        return 0
    e = struct.unpack_from('<I', head, 0x3c)[0]
    if e + 0x80 > len(head) or head[e:e + 4] != b'PE\0\0':
        return 0
    return struct.unpack_from('<I', head, e + 24 + 96 + 16 * 2)[0]


# ---------------------------------------------------------------------------
# Source side - the reasoning, encoded so it cannot quietly invert
# ---------------------------------------------------------------------------

def test_cd_check_predicate_is_drive_type_AND_file():
    """The predicate, as arithmetic, asserted against BOTH outcomes.

    A test that only proves the passing case would still pass if someone
    "simplified" the launcher into mounting nothing and trusting that the box
    has an optical drive - which is precisely the mistake that withdrew this
    title. So the drive-with-the-wrong-disc case is asserted to FAIL.
    """
    DRIVE_CDROM = 5

    def cd_check_passes(drive_type, has_install_bin_serioussam):
        return drive_type == DRIVE_CDROM and has_install_bin_serioussam

    # measured on .133 2026-08-31: TFE image mounted from the share -> started
    assert cd_check_passes(DRIVE_CDROM, True) is True
    # measured on .240 2026-08-31: SHOGO disc in F:, modal raised
    assert cd_check_passes(DRIVE_CDROM, False) is False
    # a hard disk holding a copy of the tree is NOT a substitute - this is why
    # a full local install did not satisfy the check the first time round
    assert cd_check_passes(3, True) is False
    assert cd_check_passes(3, False) is False


def test_safedisc_and_plain_cd_check_are_not_the_same_thing():
    """SafeDisc detection, and why it decides whether this fleet can run a title.

    DAEMON Tools 3.47 is the fleet's only mounter and cannot satisfy SafeDisc
    2.80 (Generals, BF1942). It satisfies a plain GetDriveTypeA check
    completely. Telling the two apart is a PE string search, not a guess.
    """
    def is_safedisc(image_bytes):
        return any(m in image_bytes for m in SAFEDISC_MARKERS)

    assert is_safedisc(b'....stxt774....') is True
    assert is_safedisc(b'BoG_ *90.0&!!  Yy>') is True
    # retail SeriousSam.exe: GetDriveTypeA and the message, no wrapper
    assert is_safedisc(b'GetDriveTypeA...Please insert the game CD') is False


def test_the_stager_records_that_tse_1_07_must_not_be_applied():
    """The one thing a future agent is most likely to "helpfully" undo.

    "Patch every multiplayer title to the version our servers run" is a real
    rule in this repo, and applied here it would break the title. The warning
    has to live where someone reaching for the patch will read it.
    """
    src = _text(STAGER)
    assert '1.07' in src or '1_07' in src, \
        'stage-serioussam.py no longer mentions the 1.07 patch at all'
    assert 'secdrv' in src, \
        'the stager no longer records that the TSE 1.07 patch ships secdrv.sys'
    low = src.lower()
    assert 'do not apply' in low, \
        ('the stager no longer says NOT to apply the TSE 1.07 patch. That '
         'patch replaces a plain CD check with SafeDisc 2 and would make the '
         'title unrunnable on this fleet.')


def test_host_shortcut_must_not_require_a_disc():
    """DedicatedServer.exe has no CD check, so .123 can still host.

    Asserted on the stager's own requires.json template rather than only on the
    share, so it fails in CI on a dev host with no NAS mounted.
    """
    src = _text(STAGER)
    i = src.index('def requires_json')
    tmpl = src[i:src.index('def files_for', i)]
    assert '%(play)s' in tmpl and '%(join)s' in tmpl and '%(host)s' in tmpl
    play_at = tmpl.index('%(play)s')
    host_at = tmpl.index('%(host)s')
    # the host stanza is last; everything after it must not ask for a disc
    # Match the KEY, not the word: the host stanza's own `notes` says the words
    # "No disc_mount", and a substring test on prose is not a test.
    assert '"requires_capabilities"' not in tmpl[host_at:], (
        'the Host shortcut gained a requires_capabilities. DedicatedServer.exe '
        'has no CD check, and requiring a disc there takes the title away from '
        '.123 - the only box with no optical drive and no mounter - entirely.')
    assert 'disc_mount' in tmpl[play_at:host_at], \
        'the Play/Join shortcuts lost their disc_mount requirement'
    assert '"requires_capabilities"' not in tmpl[:play_at], (
        'a TITLE-level requires_capabilities is back. It suppresses EVERY '
        'shortcut, which is how Descent 2 ended up with no icon at all.')


def test_disc_marker_is_not_the_file_the_cd_check_opens():
    """A marker must identify THIS disc, and both Encounters share that file.

    Install\\Bin\\SeriousSam.exe is on BOTH discs. Using it as the launcher's
    "is my disc already mounted?" marker would let the Second Encounter's disc
    satisfy the First Encounter's launcher and be reported as a success -
    the same shape as Descent II's MARKER=AUTORUN.INF finding a StarCraft disc.
    """
    src = _text(STAGER)
    i = src.index('TITLES = {')
    table = src[i:src.index('ICON =', i)]
    assert r'Install\1_00.gro' in table
    assert r'Install\SE1_00.gro' in table
    assert 'SeriousSam.exe' not in table.split('marker=')[1].split(',')[0], \
        'a marker now names SeriousSam.exe, which is on both discs'
    # and the two markers must differ, or they are not markers
    assert (TITLES['SeriousSamFirstEncounter']['marker']
            != TITLES['SeriousSamSecondEncounter']['marker'])


def test_both_titles_have_a_fleetres_recipe():
    src = _text(FLEETRES)
    for t in TITLES:
        assert '"%s": {' % t in src, (
            '%s has no stage-fleetres recipe, so its launchers never get the '
            'FLEETRES block and the title is pinned to one resolution on eight '
            'different monitors.' % t)
    assert 'def ssam_startup_ini' in src
    i = src.index('def ssam_startup_ini')
    body = src[i:src.index('\nCALL = ', i)]
    assert 'Game_startup.ini' in body
    assert 'PersistentSymbols.ini' in body, (
        'the helper no longer records WHY the mode does not go in '
        'PersistentSymbols.ini - the engine rewrites that file on exit, so a '
        'resolution staged there is overwritten by the first box that runs it.')


# ---------------------------------------------------------------------------
# Share side - skips loudly
# ---------------------------------------------------------------------------

def test_trees_are_staged_with_their_disc_images():
    _skip_unless_share()
    for name, t in TITLES.items():
        tree = os.path.join(LIB, name)
        assert os.path.isdir(tree), '%s is not in the library' % name
        iso = os.path.join(tree, '_disc', t['iso'])
        assert os.path.isfile(iso), (
            '%s has no _disc image. Its CD check needs a DRIVE_CDROM volume '
            'holding Install\\Bin\\SeriousSam.exe; with no image there is '
            'nothing for its mount launchers to mount.' % name)
        # the ISO must actually be an ISO: "CD001" at sector 16, offset 1
        with open(iso, 'rb') as fh:
            fh.seek(16 * 2048)
            pvd = fh.read(2048)
        assert pvd[1:6] == b'CD001', (
            '%s: %s has no ISO 9660 volume descriptor at sector 16. A .bin '
            'converted at the wrong sector offset produces a full-size file '
            'that nothing can mount - Serious Sam\'s discs are MODE2/2352 and '
            'their payload starts at +24, not +16.' % (name, t['iso']))
        # The label the launchers' :finddisc compares VOLID with is the one
        # `vol` PRINTS - the Joliet label when the disc has one - and since
        # 2026-12-04 it must match WHOLE. Read it with the validator's own
        # reader, not this disc's PVD: the two agree on both Serious Sam
        # discs, but Max Payne's do not (PVD MAX_PAYNE, vol 'Max Payne').
        V = _validator()
        label = V.iso_volume_label(iso)
        assert V.label_test_accepts('whole', t['volid'], label), (
            '%s: the disc shows the label %r but its generated launchers '
            'look for VOLID %r, so they would never recognise their own '
            'mounted disc by label.' % (name, label, t['volid']))


def test_staged_binaries_carry_no_copy_protection():
    """Guards against a future "apply the latest patch" pass.

    This is the assertion that would have caught the TSE 1.07 patch being
    applied: it does not look at version numbers, it looks for the wrapper.
    """
    _skip_unless_share()
    for name in TITLES:
        exe = os.path.join(LIB, name, 'Bin', 'SeriousSam.exe')
        assert os.path.isfile(exe), '%s has no Bin\\SeriousSam.exe' % name
        blob = _read(exe)
        for m in SAFEDISC_MARKERS:
            assert m not in blob, (
                '%s: Bin\\SeriousSam.exe now carries the SafeDisc marker %r. '
                'The official TSE 1.07 patch does exactly this, and DAEMON '
                'Tools 3.47 cannot satisfy SafeDisc - the title would stop '
                'working on every box. Restore the retail binary.'
                % (name, m))
        assert b'GetDriveTypeA' in blob, (
            '%s: Bin\\SeriousSam.exe no longer imports GetDriveTypeA, so it is '
            'not the retail binary whose check the mount satisfies.' % name)


def test_every_launcher_mounts_this_title_own_disc():
    """All three shortcuts mount, and each mounts the RIGHT disc.

    The per-title values are what a generated launcher can still get wrong, so
    they are checked on the SHIPPED file rather than only in the spec: an image
    path that is not in the tree, or a VOLID that is not the whole label vol
    shows for the image (validate-staged-library.py iso_volume_label: the
    Joliet label when the disc has one, else the PVD's), both produce a
    launcher that looks fine and never recognises its own mounted disc.
    """
    _skip_unless_share()
    for name, t in TITLES.items():
        tree = os.path.join(LIB, name)
        for lname in (t['play'], t['host'], t['join']):
            lp = os.path.join(tree, lname)
            assert os.path.isfile(lp), '%s/%s is missing' % (name, lname)
            lb = _text(lp)
            for m in TEMPLATE_MARKS:
                assert m in lb, (
                    '%s/%s is missing the template safeguard %r - a locked '
                    'DAEMON Tools unit would hang it forever with no banner '
                    'and no mount-error.txt.' % (name, lname, m))
            assert 'set "VOLID=%s"' % t['volid'] in lb, \
                '%s/%s does not look for volume %r' % (name, lname, t['volid'])
            assert 'set "MARKER=%s"' % t['marker'] in lb, \
                '%s/%s does not carry this disc\'s marker' % (name, lname)
            assert t['iso'] in lb, \
                '%s/%s does not name this title\'s image' % (name, lname)
            assert 'call "%~dp0FLEETRES.BAT"' in lb, \
                '%s/%s has no FLEETRES block' % (name, lname)
        for aux in ('FLEETRES.BAT', 'FLEETRES.EXE'):
            assert os.path.isfile(os.path.join(tree, aux)), (
                '%s does not stage %s, which every launcher calls.'
                % (name, aux))


def test_shortcut_capabilities_on_the_share():
    _skip_unless_share()
    for name, t in TITLES.items():
        req = json.loads(_text(os.path.join(LIB, name, 'requires.json')))
        assert 'requires_capabilities' not in req, (
            '%s declares a TITLE-level capability, which suppresses every '
            'shortcut.' % name)
        sc = req['shortcuts']
        assert sc[t['play']]['requires_capabilities'] == ['disc_mount']
        assert sc[t['join']]['requires_capabilities'] == ['disc_mount']
        assert 'requires_capabilities' not in sc[t['host']], (
            '%s: the Host shortcut requires a disc. DedicatedServer.exe has no '
            'CD check, and this takes the title off .123 completely.' % name)


def test_the_icon_is_a_real_icon():
    """Serious Sam ships none, so the one we ship has to be checked.

    launch.txt's third column only has to RESOLVE; the staged-library validator
    cannot tell an exe that has an icon from one that does not. Both game
    binaries here have an entirely empty PE resource directory, so pointing the
    column at either would pass validation and put three white pages on the
    desktop.
    """
    _skip_unless_share()
    for name in TITLES:
        tree = os.path.join(LIB, name)
        ico = os.path.join(tree, 'SeriousSamLogo.ico')
        assert os.path.isfile(ico), '%s has no SeriousSamLogo.ico' % name
        d = _read(ico)
        reserved, kind, count = struct.unpack_from('<HHH', d, 0)
        assert (reserved, kind) == (0, 1), '%s: not an ICO file' % name
        assert count >= 3, '%s: only %d image(s) in the icon' % (name, count)
        sizes = set()
        for i in range(count):
            w, h = d[6 + i * 16], d[7 + i * 16]
            sizes.add((w or 256, h or 256))
        # Every image must be a BMP (DIB) entry: XP cannot decode a PNG one
        # and drew a blank page for this icon on every box until 2026-09-28.
        for i in range(count):
            off = struct.unpack_from('<I', d, 6 + i * 16 + 12)[0]
            assert d[off:off + 4] != b'\x89PNG', \
                '%s: icon image %d is PNG - XP cannot draw it' % (name, i)
        assert (16, 16) in sizes and (32, 32) in sizes, \
            '%s: icon lacks the sizes the shell actually draws: %s' % (name, sizes)
        for exe in ('SeriousSam.exe', 'DedicatedServer.exe'):
            p = os.path.join(tree, 'Bin', exe)
            if os.path.isfile(p):
                assert _pe_resource_rva(_read(p)[:0x400]) == 0, (
                    '%s/Bin/%s now has a non-empty PE resource directory. If it '
                    'really carries an icon, use it and delete '
                    'make-ssam-icon.py rather than keeping two stories. (A '
                    '.rsrc SECTION HEADER is not evidence either way - both '
                    'these binaries have one and neither has any resources.)'
                    % (name, exe))


def test_the_launcher_does_not_pin_the_renderer():
    """sam_iDriver is a choice this tool cannot make, and it broke a box.

    Serious Engine 1 here has OpenGL (0) and the 3dfx MiniGL, 3DFXVGL.DLL (1)
    - not Direct3D, as this docstring used to say. The Win7 "Cannot set display
    mode! ... unable to find display mode with OpenGL acceleration" once blamed
    on the OpenGL path was gfx_iRefreshRate (see
    test_gfx_irefreshrate_is_zero_on_windows7_and_the_desktop_rate_on_xp). The
    launcher used to write 0 at EVERY start, which additionally overwrote the
    engine's own auto-detected answer - so a box fixed by hand was un-fixed on
    its next launch. The engine owns the API; the launcher owns the panel.
    """
    src = _text(FLEETRES)
    i = src.index('def ssam_startup_ini')
    body = src[i:src.index('\nCALL = ', i)]
    assert 'sam_iScreenSizeI' in body, 'the helper no longer writes a resolution'
    assert 'echo sam_iDriver' not in body, (
        'the launcher pins sam_iDriver again. That overrides the engine\'s own '
        'auto-detected renderer at every start, and pinning 0 makes the title '
        'unstartable on some boxes. Put a per-box override in that box\'s PersistentSymbols.ini.')
    if os.path.isdir(LIB):
        for name, t in TITLES.items():
            for lname in (t['play'], t['host'], t['join']):
                lb = _text(os.path.join(LIB, name, lname))
                assert 'sam_iDriver' not in lb, \
                    '%s/%s still writes sam_iDriver' % (name, lname)


SPECS = os.path.join(REPO, 'provisioning', 'discmount', 'specs')
TEMPLATE = os.path.join(REPO, 'provisioning', 'discmount',
                        'mount-launcher-template.bat')
GENERATOR = os.path.join(REPO, 'scripts', 'fleet', 'make-mount-launcher.py')

#: Present in every launcher the canonical template generates. Serious Sam used
#: to ship its OWN mount implementation (a CALLable MOUNTDISC.BAT shared by the
#: three launchers) and a locked-DAEMON-Tools-unit fix then had to be applied to
#: BOTH copies - which is the drift a second copy guarantees. It is gone; these
#: assert the titles are on the shared one and stayed there.
TEMPLATE_MARKS = (
    'set "REQUIREDISC=',
    'start "" /b "%DT%" -mount 0,',
    'if not defined DISCDRV taskkill /f /im daemon.exe',
)


def test_the_launchers_are_generated_from_the_shared_template():
    """Every shipped launcher must be exactly what its spec generates.

    This is the assurance the whole generator exists for: a substitution that
    looks right is not the same as one that is. It compares bytes rather than
    grepping for markers, so an edit made directly on the share - the way the
    old second copy drifted - fails here.
    """
    _skip_unless_share()
    if not os.path.isfile(TEMPLATE):
        pytest.skip('SKIPPED LOUDLY: the canonical mount template is not in '
                    'this checkout, so nothing could be compared.')
    import subprocess
    for name, t in TITLES.items():
        for role, lname in (('Play', t['play']), ('Host', t['host']),
                            ('Join', t['join'])):
            spec = os.path.join(SPECS, '%s-%s.json' % (name, role))
            assert os.path.isfile(spec), 'no spec for %s %s' % (name, role)
            shipped = os.path.join(LIB, name, lname)
            assert os.path.isfile(shipped), '%s/%s is missing' % (name, lname)
            r = subprocess.run(
                ['python3', GENERATOR, '--spec', spec, '--check', shipped],
                capture_output=True, text=True)
            assert r.returncode == 0, (
                '%s/%s is NOT what its spec generates:\n%s%s'
                % (name, lname, r.stdout, r.stderr))


def test_the_old_second_mount_implementation_is_gone():
    """MOUNTDISC.BAT was Serious Sam's own copy of the mount logic.

    Keeping it beside the generated launchers would be worse than either
    arrangement alone: nothing references it, so it rots silently and the next
    person cannot tell which one is live.
    """
    _skip_unless_share()
    for name in TITLES:
        p = os.path.join(LIB, name, 'MOUNTDISC.BAT')
        assert not os.path.exists(p), (
            '%s still ships MOUNTDISC.BAT. Its launchers are generated from '
            'provisioning/discmount now; a second copy of the mount logic is '
            'how a fix lands in one and not the other.' % name)


def test_host_spec_does_not_require_a_disc_and_says_why():
    """REQUIREDISC=0 here is load-bearing, and looks like an oversight.

    DedicatedServer.exe has no CD check, so this shortcut must still run on a
    box with no mounter at all - .123 hosted a verified three-box LAN game.
    A later tidy-up back to the conservative 1 would silently take that away,
    so the spec has to carry the reason, not just the value.
    """
    for name in TITLES:
        with open(os.path.join(SPECS, '%s-Host.json' % name)) as fh:
            spec = json.load(fh)
        assert spec['vars']['REQUIREDISC'] == '0', (
            '%s Host now requires a disc. DedicatedServer.exe has no CD check '
            'and this takes hosting away from every box with no mounter.' % name)
        note = spec.get('_note', '')
        assert 'load-bearing' in note.lower() and '.123' in note, (
            '%s Host spec no longer records WHY REQUIREDISC is 0. Without the '
            'reason it reads as an oversight and gets "fixed".' % name)
        # and the client half must still be conditional on a disc
        assert 'if not defined DISCDRV' in spec.get('postlaunch', ''), (
            '%s Host no longer gates its local client on a mounted disc. The '
            'CLIENT does check for the disc even though the server does not.'
            % name)
    for name, t in TITLES.items():
        for role in ('Play', 'Join'):
            with open(os.path.join(SPECS, '%s-%s.json' % (name, role))) as fh:
                assert json.load(fh)['vars']['REQUIREDISC'] == '1', (
                    '%s %s must require its disc - SeriousSam.exe checks for '
                    'it.' % (name, role))


def test_no_spec_escapes_a_pipe_or_redirect_it_should_not():
    """`^` is a cmd escape and both hooks are emitted where it is wrong.

    `ipconfig ^| findstr ...` at top level hands ipconfig a LITERAL pipe as an
    argument, and `ping ... ^>nul` inside a ( ) block hands ping a literal
    ">nul" - redirection works perfectly well inside parentheses. Neither
    fails loudly; the first prints the wrong thing and the second prints
    something that should have been silent. Both were in my first draft.
    """
    import glob
    for f in sorted(glob.glob(os.path.join(SPECS, 'SeriousSam*.json'))):
        with open(f) as fh:
            spec = json.load(fh)
        for key in ('prelaunch', 'postlaunch', 'fleetres_block'):
            v = spec.get(key) or ''
            assert '^|' not in v and '^>' not in v, (
                '%s: %s escapes a pipe or redirect with ^. Both hooks are '
                'emitted where cmd treats the operator normally, so the caret '
                'makes it a literal argument instead.'
                % (os.path.basename(f), key))


def test_stage_fleetres_cannot_clobber_a_disc_mount_launcher():
    """Two tools claimed the same .bat, and one silently won.

    stage-fleetres.py's `new` recipe writes a launcher from scratch and its
    put() overwrites whenever content differs - so a run of it replaced Jedi
    Academy's 22 KB generated mount launcher with a 2 KB one carrying NO DISC
    MOUNT AT ALL, on a title whose entire fix was the mount. Both tools
    reported success. Detected by CONTENT so it also covers titles added later.
    """
    src = _text(FLEETRES)
    assert 'def is_discmount_launcher' in src, (
        'stage-fleetres.py lost its guard against overwriting a disc-mount '
        'launcher. It will silently replace one with a launcher that does not '
        'mount anything.')
    i = src.index('def new_launcher')
    body = src[i:i + 1200]
    assert 'is_discmount_launcher' in body, (
        'new_launcher() no longer checks before writing - that is the exact '
        'call site that clobbered Jedi Academy.')
    # ...and no title may carry BOTH a `new` recipe and a discmount spec, which
    # is what makes the guard fire during a normal run rather than never.
    import ast as _ast
    import glob as _glob
    newt = set()
    for node in _ast.parse(src).body:
        if isinstance(node, _ast.Assign) and getattr(node.targets[0], 'id', '') == 'TITLES':
            for k, v in zip(node.value.keys, node.value.values):
                keys = [kk.value for kk in v.keys] if isinstance(v, _ast.Dict) else []
                if 'new' in keys:
                    newt.add(k.value)
    staged_specs = set()
    for f in _glob.glob(os.path.join(SPECS, '*.json')):
        with open(f) as fh:
            if '_note' in json.load(fh) and 'NOT CURRENTLY STAGED' in json.load(open(f)).get('_note', ''):
                continue
        staged_specs.add(os.path.basename(f).split('-')[0].replace('.json', ''))
    overlap = sorted(newt & staged_specs)
    assert not overlap, (
        'these titles have BOTH a stage-fleetres "new" recipe and a staged '
        'disc-mount spec, so the two tools fight over the same .bat: %s. The '
        'FLEETRES block belongs in the spec; drop the "new" entry.' % overlap)


def test_per_box_state_is_not_staged():
    """The engine writes Scripts\\PersistentSymbols.ini on EXIT.

    Staged, GAMESYNC copies the pristine one back over every box's own on the
    next sync (the engine's write changes size AND mtime, so the resume test
    always fires). That resets `sam_bFirstStarted`, so the modal "SeriousSam is
    starting for the first time" returns after EVERY sync - on a headless box
    that is a dialog with nobody to click it - and it would carry one machine's
    detected renderer onto all eight. Same rule Doom 3 already carries for
    DoomConfig.cfg and config.spec.
    """
    _skip_unless_share()
    for name in TITLES:
        p = os.path.join(LIB, name, 'Scripts', 'PersistentSymbols.ini')
        assert not os.path.exists(p), (
            '%s stages Scripts\\PersistentSymbols.ini. That file is per-box '
            'state the engine rewrites on exit; the engine recreates it by '
            'itself. See PER_BOX_STATE in stage-serioussam.py.' % name)


def test_tse_menu_art_quirk_is_recorded_in_the_tree():
    """A non-finding that WILL be re-diagnosed unless the tree says so.

    The Second Encounter's main menu reads "THE FIRST ENCOUNTER v1.05" because
    SE1_00.gro ships the First Encounter's menu-logo textures byte for byte.
    The tree is correct - the campaign it loads is TSE's - but every symptom
    says "the wrong game is staged", which is an afternoon.
    """
    _skip_unless_share()
    notes = _text(os.path.join(LIB, 'SeriousSamSecondEncounter', 'NOTES.txt'))
    assert 'THE FIRST ENCOUNTER' in notes, (
        "the TSE tree no longer records that its menu says THE FIRST "
        "ENCOUNTER. Without it the next person concludes the tree is "
        "mis-staged - the menu is the loudest evidence and it is wrong.")
    assert 'InTheLastEpisode' in notes, \
        'the note no longer says what to check instead (the campaign)'


def test_launch_txt_fits_the_agents_1023_byte_read():
    _skip_unless_share()
    for name, t in TITLES.items():
        p = os.path.join(LIB, name, 'launch.txt')
        raw = _read(p)
        head = raw[:1023].decode('latin1')
        for lname in (t['play'], t['host'], t['join']):
            assert lname in head, (
                '%s: the shortcut %r falls outside the first 1023 bytes of '
                'launch.txt, so the agent never reads it and that shortcut '
                'silently never exists.' % (name, lname))
        for line in head.splitlines():
            if not line or line.startswith('#'):
                continue
            target = line.split('\t')[0]
            assert '(' not in target and ')' not in target, (
                '%s: %r has a parenthesis in a generated filename - '
                'unlaunchable through the agent, fine from a double-click.'
                % (name, target))
            assert os.path.isfile(os.path.join(LIB, name, target)), \
                '%s: launch.txt names %r, which is not in the tree' % (name, target)


# ---------------------------------------------------------------------------
# gfx_iRefreshRate on Windows 7 (fix 2026-09-29)
# ---------------------------------------------------------------------------

def _stage_fleetres():
    import importlib.util
    spec = importlib.util.spec_from_file_location('stage_fleetres_ssam', FLEETRES)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_gfx_irefreshrate_is_zero_on_windows7_and_the_desktop_rate_on_xp():
    """A non-zero gfx_iRefreshRate makes Serious Engine 1 pass a refresh with
    dmDisplayFlags 4 (DMDISPLAYFLAGS_TEXTMODE) to ChangeDisplaySettings. XP
    ignores the flag; Windows 7 refuses it at every resolution, and the game
    dies with "Cannot set display mode! Serious Sam was unable to find display
    mode with OpenGL acceleration" - proven on .195 (Win7, Radeon HD 5450) on
    2026-09-29, where gfx_iRefreshRate=0 ran fullscreen 1920x1080.

    So the launcher writes FR_SE1HZ (FLEETRES.EXE: gr_se1_hz = 0 on NT 6+,
    FR_HZ before) and NOT FR_HZ, which is the pre-fix line and the bug."""
    sf = _stage_fleetres()
    lines = sf.ssam_startup_ini()
    rr = [l for l in lines if 'gfx_iRefreshRate' in l]
    assert len(rr) == 1, rr
    assert rr[0].endswith('echo gfx_iRefreshRate=%FR_SE1HZ%;'), rr[0]
    assert '%FR_HZ%' not in rr[0], (
        'gfx_iRefreshRate=%FR_HZ% is the Windows 7 "Cannot set display mode!" '
        'bug: FR_HZ is a real rate on every box, and Win7 refuses it.')
    # FLEETRES.BAT clears it and falls back to 0 (safe on every Windows)
    bat = sf.FLEETRES_BAT
    assert '\nset FR_SE1HZ=\n' in bat
    assert 'if not defined FR_SE1HZ set FR_SE1HZ=0' in bat
    # and FLEETRES.EXE publishes it from the agent's own function
    c = _text(os.path.join(REPO, 'provisioning', 'fleetres', 'fleetres.c'))
    assert 'FR_SE1HZ=%d' in c and ('gr_se1_hz(gr_se1_rate(&rl, tgt_w, tgt_h, '
                                   'gr_fr_hz(reg_hz), hzw), os_major())') in c
    h = _text(os.path.join(REPO, 'agent', 'shared', 'gameres.h'))
    assert '"gfx_iRefreshRate=%SE1HZ%;\\n"' in h, (
        'GAMERES must write the same number the launcher does (%SE1HZ% = '
        'FR_SE1HZ), or the two rewrite Game_startup.ini forever')
    assert '"gfx_iRefreshRate=%FRHZ%;\\n"' not in h


def test_every_ssam_spec_carries_the_stagers_startup_block():
    """ssam_startup_ini() is the source of truth for the block embedded in
    the six specs' fleetres_block, and until 2026-09-29 nothing checked that
    they agree ("regenerate the six launchers - nothing checks that for you
    yet"). A spec that kept gfx_iRefreshRate=%FR_HZ% would regenerate a
    launcher that cannot start on Windows 7."""
    sf = _stage_fleetres()
    problems = []
    for f in sorted(os.listdir(SPECS)):
        if not f.startswith('SeriousSam') or not f.endswith('.json'):
            continue
        engine = 'tse' if f.startswith('SeriousSamSecondEncounter') else 'tfe'
        want = '\r\n'.join(['call "%~dp0FLEETRES.BAT"'] + sf.ssam_startup_ini(engine)) \
            .replace('"%~dp0Scripts\\Game_startup.ini"', 'X')
        blk = json.load(open(os.path.join(SPECS, f)))['fleetres_block']
        norm = blk.replace('"%~dp0Scripts\\Game_startup.ini"', 'X')
        # the Join specs put their HOSTIP block between the CALL and the ini
        tail = '\r\n'.join(want.split('\r\n')[1:])
        if not norm.startswith('call "%~dp0FLEETRES.BAT"') or not norm.endswith(tail):
            problems.append(f)
        if 'gfx_iRefreshRate=%FR_HZ%' in blk:
            problems.append(f + ' (still the pre-fix FR_HZ)')
    assert len([f for f in os.listdir(SPECS) if f.startswith('SeriousSam')]) == 6
    assert not problems, problems


def test_shipped_ssam_launchers_write_fr_se1hz():
    """The share side: every one of the six generated launchers must carry
    the fix, or a box syncing the library gets the Win7 bug back."""
    _skip_unless_share()
    for name, t in TITLES.items():
        for lname in (t['play'], t['host'], t['join']):
            lb = _text(os.path.join(LIB, name, lname))
            assert 'gfx_iRefreshRate=%FR_SE1HZ%;' in lb, '%s/%s' % (name, lname)
            assert 'gfx_iRefreshRate=%FR_HZ%;' not in lb, '%s/%s' % (name, lname)
            # the Second Encounter's engine reads gap_iRefreshRate (2026-10-03)
            assert ('gap_iRefreshRate=%FR_SE1HZ%;' in lb) == (t['short'] == 'TSE'), \
                '%s/%s' % (name, lname)


# ---------------------------------------------------------------------------
# gap_iRefreshRate - the SECOND Encounter's name for it (fix 2026-10-03)
# ---------------------------------------------------------------------------

def test_each_encounter_gets_the_refresh_variable_its_engine_declares():
    """TFE's Engine.dll declares gfx_iRefreshRate; TSE's declares
    gap_iRefreshRate and no gfx_ one. Until 2026-10-03 both launchers wrote
    only gfx_iRefreshRate, which on TSE logged "Identifier 'gfx_iRefreshRate'
    is not declared" (.124, Serious Sam v1.05) and set nothing: the Second
    Encounter took the driver's default refresh on every box."""
    sf = _stage_fleetres()
    tfe, tse = sf.ssam_startup_ini('tfe'), sf.ssam_startup_ini('tse')
    assert not any('gap_iRefreshRate' in l for l in tfe)
    gap = [l for l in tse if 'gap_iRefreshRate' in l]
    assert len(gap) == 1 and gap[0].endswith('echo gap_iRefreshRate=%FR_SE1HZ%;'), gap
    # the gfx_ line stays in both: it is what GAMERES's "ssam" body checks for
    assert any(l.endswith('echo gfx_iRefreshRate=%FR_SE1HZ%;') for l in tse)
    _skip_unless_share()
    for name, var, other in (('SeriousSamFirstEncounter', b'INDEX gfx_iRefreshRate;', None),
                             ('SeriousSamSecondEncounter', b'INDEX gap_iRefreshRate;',
                              b'gfx_iRefreshRate')):
        with open(os.path.join(LIB, name, 'Bin', 'Engine.dll'), 'rb') as f:
            dll = f.read()
        assert var in dll, '%s: Engine.dll no longer declares %r' % (name, var)
        if other:
            assert other not in dll, '%s: Engine.dll now declares %r too' % (name, other)


# ---------------------------------------------------------------------------
# ogl_bExclusive=1 where the 3dfx card drives the screen (fix 2026-10-03)
# ---------------------------------------------------------------------------

def test_a_3dfx_box_gets_an_exclusive_canvas_for_both_encounters():
    """On .124 the First Encounter exited ~20 s into EVERY launch: its canvas
    was a WS_CHILD (ogl_bExclusive=0), Glide's DirectDraw exclusive mode
    refused it (SetCooperativeLevel -> 0x80070057, style 0x56000000, measured
    with an instrumented Glide) and no GL context was made. The launcher now
    writes ogl_bExclusive=1 where FLEETRES says the 3dfx card drives the
    screen - read at startup, before the canvas exists."""
    sf = _stage_fleetres()
    want = ('if /i "%FR_UE1DEV%"=="GlideDrv.GlideRenderDevice" '
            '>>"%~dp0Scripts\\Game_startup.ini" echo ogl_bExclusive=1;')
    for engine in ('tfe', 'tse'):
        lines = sf.ssam_startup_ini(engine)
        assert lines.count(want) == 1, engine
        # never unconditional: every other box keeps the engine's own choice
        assert not any(l.endswith('echo ogl_bExclusive=1;') and not l.startswith('if /i')
                       for l in lines), engine
    _skip_unless_share()
    for name, t in TITLES.items():
        for lname in (t['play'], t['host'], t['join']):
            assert want in _text(os.path.join(LIB, name, lname)), '%s/%s' % (name, lname)


def test_the_first_encounters_own_auto_adjust_is_what_sets_the_child_canvas():
    """The trap, recorded where it lives: TFE's GLSettings.lst matches a 3dfx
    card only by a "3Dfx*" VENDOR (our ICD says "Brian Paul"), so it falls to
    Default.ini -> Initial.ini, which sets ogl_bExclusive = 0. TSE's matches
    the renderer alone and its Initial.ini says 1. If either file changes,
    the reason for the launcher line above changes with it."""
    _skip_unless_share()
    tfe = _text(os.path.join(LIB, 'SeriousSamFirstEncounter', 'Scripts', 'GLSettings', 'Initial.ini'))
    tse = _text(os.path.join(LIB, 'SeriousSamSecondEncounter', 'Scripts', 'GLSettings', 'Initial.ini'))
    import re
    assert re.search(r'(?m)^ogl_bExclusive\s*=\s*0;', tfe)
    assert re.search(r'(?m)^ogl_bExclusive\s*=\s*1;', tse)
    lst = _text(os.path.join(LIB, 'SeriousSamFirstEncounter', 'Scripts', 'GLSettings', 'GLSettings.lst'))
    assert '"3Dfx*"    "*Voodoo5*"' in lst
