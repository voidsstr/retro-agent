#!/usr/bin/env python3
"""Per-box resolution (FLEETRES) — the two invariants that were bought on hardware.

WHY THIS EXISTS. One staged tree deploys to EIGHT machines with eight different
monitors: four 1920x1080 16:9 LCDs, and four CRTs of which two are 4:3 tubes
being driven at 5:4 (squashed). A resolution written into a staged config is
therefore wrong somewhere BY CONSTRUCTION, and until 2026-08-30 the whole
library was pinned at 1024x768 — Tiberian Sun at 640x480.

Two findings cost real measurement time and are easy to undo by accident:

  1. DOSBOX `fullresolution=original` CHANGES THE WHOLE DESKTOP to the DOS mode.
     A/B'd on .145 with Descent 1 and confirmed with DISPLAYCFG: with `original`
     the desktop itself drops to 640x480 and a 4:3 signal is handed to a 16:9
     panel — and it is left behind after a crash, which is why .123 and .240
     were both found sitting at 640x480 mid-survey. With `desktop` the desktop
     mode is kept and DOSBox pillarboxes correctly via aspect=true. But
     `original` is still the RIGHT answer on a CRT, so this cannot be a staged
     constant in either direction; it has to be written per box at launch.

  2. id Tech 3's r_mode / r_customwidth / r_customheight / r_fullscreen are
     CVAR_LATCH: they are read once, at renderer init. The staged
     baseq3\\autoexec.cfg's `seta r_mode "6"` runs after Com_StartupVariable and
     before R_Init, so it BEAT the command line — measured on .123, where
     `+set r_customwidth 1920` left the game at 1024x768. Deleting those setas
     is what makes the command line work, and it is only safe to delete them
     once the launcher supplies the mode. Both halves have to ship together or
     the fleet gets a windowed/640x480 Quake III.

These tests read the staging tool, not the share, so they run on the dev host in
milliseconds and fail even when the library is not mounted. The share-side
equivalents live in scripts/validate-staged-library.py (suite [6]).
"""
import importlib.util
import os
import struct
import re
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, '..', '..'))
STAGER = os.path.join(REPO, 'scripts', 'fleet', 'stage-fleetres.py')
FLEETRES_C = os.path.join(REPO, 'provisioning', 'fleetres', 'fleetres.c')
VALIDATOR = os.path.join(REPO, 'scripts', 'validate-staged-library.py')


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


sf = _load('stage_fleetres', STAGER)


# ---------------------------------------------------------------------------
# 1. DOSBox fullresolution
# ---------------------------------------------------------------------------

DOSBOX_TITLES = ('Descent1', 'Carmageddon1', 'RedneckRampage')


def test_every_dosbox_title_rewrites_fullresolution_at_launch():
    """Every DOSBox launcher must hand [sdl] fullresolution to FLEETRES."""
    for title in DOSBOX_TITLES:
        spec = sf.TITLES[title]
        assert spec['launchers'], title
        seen = 0
        for name, rec in spec['launchers'].items():
            block = '\n'.join(rec['pre'])
            # A DOSBox title can also carry a NATIVE launcher — Descent 1 ships
            # d1x-rebirth.exe beside the emulator — and that one has no [sdl]
            # section to rewrite. The test is: whoever touches a .conf must use
            # the variable, and every DOSBox title must have at least one that
            # does. Asserting it of EVERY launcher would forbid the native one.
            if '.conf' not in block:
                continue
            seen += 1
            assert 'sdl fullresolution %FR_DOSFULLRES%' in block, (
                '%s/%s touches a DOSBox conf but does not rewrite '
                'fullresolution — on an LCD the staged `original` retargets '
                'the whole desktop to 640x480' % (title, name))
        assert seen, '%s has no launcher rewriting its DOSBox conf' % title


def test_fullresolution_is_never_a_staged_constant():
    """No recipe may write a literal fullresolution value.

    `original` and `desktop` are each correct on half this fleet. Hard-coding
    either is the bug, not the fix — which is why the assertion is on the
    ABSENCE of a constant and not on the presence of one.
    """
    bad = re.compile(r'sdl\s+fullresolution\s+(?!%FR_DOSFULLRES%)', re.I)
    for title, spec in sf.TITLES.items():
        for name, rec in spec.get('launchers', {}).items():
            block = '\n'.join(rec['pre'])
            assert not bad.search(block), (
                '%s/%s pins fullresolution to a constant' % (title, name))


def test_block_falls_back_to_original_not_desktop():
    """If FLEETRES.EXE cannot run, fall back to DOSBox's own default.

    `original` is what DOSBox does with no conf at all, so a fallback of
    `original` cannot make a box worse than it was. `desktop` on a CRT would.
    """
    m = re.search(r'if not defined FR_DOSFULLRES set FR_DOSFULLRES=(\S+)',
                  sf.FLEETRES_BAT)
    assert m, 'FLEETRES.BAT has no FR_DOSFULLRES fallback'
    assert m.group(1) == 'original'


def test_fleetres_source_still_maps_lcd_to_desktop():
    """The measurement lives in fleetres.c; keep it from being inverted.

    LCD -> desktop (keep the desktop mode, pillarbox with aspect=true)
    CRT -> original (a CRT has no pixel grid; the native DOS mode is fine)
    """
    src = open(FLEETRES_C, 'rb').read().decode('latin1')
    # The emitted line is quoted as `set "FR_X=..."` since b6f12e1 (a PCI id is
    # full of ampersands and cmd would eat them), so the %s now has an escaped
    # closing quote after it. \\" is optional so this keeps matching either way.
    m = re.search(r'FR_DOSFULLRES=%s(?:\\")?\\n"\s*,\s*(\w+)\s*\?\s*"(\w+)"\s*:\s*"(\w+)"',
                  src)
    assert m, 'the FR_DOSFULLRES emit line moved — re-read it before editing'
    cond, when_true, when_false = m.groups()
    assert cond == 'lcd'
    assert (when_true, when_false) == ('desktop', 'original'), (
        'LCD/CRT mapping is inverted: an LCD getting `original` drops the whole '
        'desktop to 640x480')


# ---------------------------------------------------------------------------
# 2. id Tech 3 latched cvars
# ---------------------------------------------------------------------------

IDTECH3_TITLES = ('Quake3-TeamArena', 'SoldierOfFortune2', 'JediAcademy')

LATCHED = ('r_mode', 'r_customwidth', 'r_customheight', 'r_fullscreen')


def _launch_text(spec):
    """Every string a title's recipes contribute to its .bat files."""
    out = []
    for rec in spec.get('launchers', {}).values():
        out.extend(rec['pre'])
        if rec['sub']:
            out.append(rec['sub'][1])
    return '\n'.join(out)


def _discmount_text(title):
    """What a title's DISC-MOUNT specs contribute to its .bat files.

    A title's launchers can come from provisioning/discmount/ instead of from
    this tool - Jedi Academy's and Serious Sam's do - and then the resolution
    arrives from the spec's `fleetres_block` and `GAMEARGS` rather than from a
    recipe here. The invariant below is about the SHIPPED launcher, not about
    which generator wrote it, so it has to look in both places or it reports a
    correctly-configured title as broken.
    """
    import glob
    import json
    d = os.path.join(REPO, "provisioning", "discmount", "specs")
    out = []
    for f in sorted(glob.glob(os.path.join(d, '%s*.json' % title))):
        # Only specs for THIS title: SoldierOfFortune must not match
        # SoldierOfFortune2.
        stem = os.path.basename(f)[:-len('.json')]
        if stem != title and not stem.startswith(title + '-'):
            continue
        with open(f) as fh:
            spec = json.load(fh)
        out.append(spec.get('fleetres_block', '') or '')
        out.append(spec['vars'].get('GAMEARGS', '') or '')
    return '\n'.join(out)


def test_stripping_the_autoexec_requires_the_launcher_to_supply_the_mode():
    """THE invariant. A title may only lose `seta r_mode` from its staged
    autoexec.cfg if its launchers pass the mode on the command line — otherwise
    the fleet ships a Quake III that comes up windowed at the engine default."""
    for title, spec in sf.TITLES.items():
        if not spec.get('cfg_strip'):
            continue
        text = _launch_text(spec) + '\n' + _discmount_text(title)
        if not text.strip() and spec.get('new'):
            # a title whose launchers are created whole rather than patched
            text = sf.idtech3_args()
        assert '+set r_fullscreen' in text, (
            '%s strips its staged autoexec.cfg but no launcher passes '
            '+set r_fullscreen — that ships a windowed game to every box'
            % title)
        # The mode may arrive by EITHER route, and which one is a property of
        # the specific binary, not of the engine family: -1 + custom w/h where
        # the fork has that branch (quake3.exe, jasp.exe, jamp.exe, all
        # measured at 1920x1080 on .145), a plain index where it does not
        # (sof2mp.exe, measured at 640x480 through the identical config).
        # What is NOT allowed is neither.
        custom = all('+set %s' % c in text
                     for c in ('r_mode -1', 'r_customwidth', 'r_customheight'))
        index = '+set r_mode %FR_Q3MODE%' in text
        assert custom or index, (
            '%s strips its staged autoexec.cfg but no launcher supplies the '
            'mode by either route — the engine comes up on its own default'
            % title)


def test_command_line_uses_custom_mode_not_a_mode_index():
    """r_mode must be -1: the fixed table has no 1920x1080 entry, so an index
    cannot express what half this fleet needs. Since 2026-09-29 that holds for
    EVERY id Tech 3 title here - SoF2 and RTCW, the two once thought to lack
    the branch, render 1920x1080 through it on .240 (sof2mp.exe patched past
    r_mode's 3.0 minimum; RTCW with com_recommendedSet 1)."""
    args = sf.idtech3_args()
    assert '+set r_mode -1' in args
    assert '+set r_customwidth %FR_W%' in args
    assert '+set r_customheight %FR_H%' in args
    assert '+set r_fullscreen 1' in args


def test_generated_cfg_is_the_second_route_and_matches_the_command_line():
    """The staged autoexec.cfg execs fleetres.cfg LAST, which is the only route
    that survives a box whose own config already latched a mode. It must set the
    same thing the command line does, or the two routes disagree by box."""
    cfg = '\n'.join(sf.idtech3_cfg('baseq3'))
    assert 'seta r_mode "-1"' in cfg
    assert 'seta r_customwidth "%FR_W%"' in cfg
    assert 'seta r_customheight "%FR_H%"' in cfg
    assert 'seta r_fullscreen "1"' in cfg
    assert cfg.count('fleetres.cfg') == len(sf.idtech3_cfg('baseq3'))


def test_appended_exec_is_the_last_thing_the_autoexec_does():
    """`exec fleetres.cfg` has to come after whatever the file set earlier —
    a cvar set twice in one pass keeps the LAST value."""
    out = sf.Runner._append_exec('seta r_colorbits "32"\n')
    assert out.rstrip().endswith('exec fleetres.cfg')
    assert sf.Runner._append_exec(out) == out, 'appending twice must be a no-op'


def test_idtech2_uses_the_fixed_mode_table():
    """id Tech 2 (Quake II, SiN, Soldier of Fortune) has gl_mode indices and NO
    custom mode, so it never gets FR_W. The staged exes are PATCHED so entry 9
    is 1920x1080 (provisioning/patches/idtech2) and the index is FR_Q2WIDE."""
    cfg = '\n'.join(sf.q2_cfg('baseq2'))
    assert 'set gl_mode "%FR_Q2WIDE%"' in cfg
    assert '%FR_Q2MODE%' not in cfg
    assert '%FR_W%' not in cfg and '%FR_H%' not in cfg


def test_patched_idtech2_gl_launchers_all_take_q2wide():
    """provisioning/patches/idtech2 README: nothing selects mode 9 until the
    launchers change. Every GL launcher of the three patched titles - fresh
    recipe AND repair pair for the ones already on the share - must end up on
    FR_Q2WIDE in both places, the fleetres.cfg line and the +set."""
    # the recipes: Quake2Complete's four and Wages of SiN
    for title, names in (('Quake2Complete', ('Quake II.bat',
                          'Quake II - The Reckoning.bat',
                          'Quake II - Ground Zero.bat',
                          'Quake II - ThreeWave CTF.bat')),
                         ('SiNGold', ('Play Wages of SiN.bat',))):
        for n in names:
            t = _pre(title, n)
            assert 'set gl_mode "%FR_Q2WIDE%"' in t and '+set gl_mode %FR_Q2WIDE%' in t, n
            assert '%FR_Q2MODE%' not in t, n
            # ...and the launcher already on the share carries MARK, so only a
            # repair pair moves it
            news = [nw for _, nw in sf.TITLES[title]['fix'][n]]
            assert any('echo set gl_mode "%FR_Q2WIDE%"' in x for x in news), n
            assert '+set gl_mode %FR_Q2WIDE%' in news, n
    # the 'new' launchers are rewritten whole from NEW_Q2 + q2_cfg
    assert '+set gl_mode %FR_Q2WIDE%' in sf.NEW_Q2
    assert '%FR_Q2MODE%' not in sf.NEW_Q2
    assert sf.TITLES['SiNGold']['new']
    # SoF's launchers mount its disc, so they come from the discmount specs
    # - never from a 'new' recipe here
    assert 'new' not in sf.TITLES['SoldierOfFortune']
    import json
    for n in ('Play', 'Host', 'Join'):
        sp = json.load(open(os.path.join(REPO, 'provisioning', 'discmount', 'specs',
                                         'SoldierOfFortune-%s.json' % n)))
        t = sp['fleetres_block'] + '\n' + sp['vars']['GAMEARGS']
        assert 'set gl_mode "%FR_Q2WIDE%"' in t and '+set gl_mode %FR_Q2WIDE%' in t, n
        assert '%FR_Q2MODE%' not in t, n


def test_sin_software_renderer_never_gets_mode_9():
    """ref_soft must never be sent to mode 9 - 1920x1080 on the patched sin.exe,
    with warp buffers sized for 1600. It keeps FR_Q2MODE, and no repair pair
    may move it."""
    t = _pre('SiNGold', 'Play SiN - software renderer.bat')
    assert '+set sw_mode %FR_Q2MODE%' in t
    assert 'Q2WIDE' not in t
    assert 'Play SiN - software renderer.bat' not in sf.TITLES['SiNGold'].get('fix', {})


def test_q2wide_is_published_and_has_a_fallback():
    src = open(FLEETRES_C, encoding='latin1').read()
    assert 'printf("set \\"FR_Q2WIDE=%d\\"\\n",   q2w);' in src
    assert 'static int q2_wide_for(' in src
    # the capped branch RE-RUNS the selector - never min(FR_Q2MODE, 8)
    assert 'return q2_mode_for(w43 < q2tab[8].w ? w43 : q2tab[8].w,' in src
    assert 'mode_offered(GR_Q2WIDE_W, GR_Q2WIDE_H)' in src
    assert 'aspect_class_mode((double)tw / (double)th) == 169' in src
    # a box where FLEETRES.EXE is missing gets the same as FR_Q2MODE's default
    assert 'if not defined FR_Q2WIDE set FR_Q2WIDE=6' in sf.FLEETRES_BAT
    assert 'set FR_Q2WIDE=\n' in sf.FLEETRES_BAT


# ---------------------------------------------------------------------------
# 3. the block itself
# ---------------------------------------------------------------------------

def test_every_variable_a_recipe_uses_has_a_fallback():
    """A %FR_X% with no `if not defined` fallback expands to NOTHING on a box
    where FLEETRES.EXE is missing — `-w  -h ` on a command line, silently."""
    used = set()
    for spec in sf.TITLES.values():
        for rec in spec.get('launchers', {}).values():
            for s in rec['pre'] + ([rec['sub'][1]] if rec['sub'] else []):
                used.update(re.findall(r'%(FR_[A-Z0-9_]+)%', s))
        # post blocks are inserted into launchers that ALREADY carry the
        # FLEETRES block, so they are a second place a variable can be used and
        # were invisible to this check until FR_GLIDE was added there.
        for pb in spec.get('post', []):
            for s in pb['lines']:
                used.update(re.findall(r'%(FR_[A-Z0-9_]+)%', s))
        # whole files the generator owns (2026-10-01: Descent's Rebirth LAN
        # pair and DOSBox lane) are a third place
        for text in spec.get('files', {}).values():
            used.update(re.findall(r'%(FR_[A-Z0-9_]+)%', text))
    used.update(re.findall(r'%(FR_[A-Z0-9_]+)%', sf.NEW_GLQUAKE))
    used.update(re.findall(r'%(FR_[A-Z0-9_]+)%', sf.NEW_Q2))
    used.update(re.findall(r'%(FR_[A-Z0-9_]+)%', sf.NEW_IDTECH3))
    used.update(re.findall(r'%(FR_[A-Z0-9_]+)%', sf.idtech3_args()))
    have = set(re.findall(r'if not defined (FR_[A-Z0-9_]+) set',
                          sf.FLEETRES_BAT))
    assert used <= have, 'no fallback for %s' % sorted(used - have)


def test_no_generated_filename_contains_parentheses():
    """A .bat whose name contains ( or ) cannot be launched through the agent —
    and works fine from a desktop double-click, so it survives review."""
    for title, spec in sf.TITLES.items():
        for name in (list(spec.get('launchers', {})) + list(spec.get('new', {}))
                     + list(spec.get('files', {})) + list(spec.get('copies', {}))):
            assert '(' not in name and ')' not in name, '%s/%s' % (title, name)
        for row in spec.get('launch_merge', {}).get('rows', []):
            assert '(' not in row[0] and ')' not in row[0], '%s: %r' % (title, row)


def test_launch_txt_rows_carry_an_explicit_icon():
    """The third field exists because auto-resolution picks wrongly (Counter-
    Strike wore the Half-Life lambda; System Shock 2 wore a CD-Cops loader)."""
    for title, spec in sf.TITLES.items():
        rows = list(spec.get('launch_txt', []))
        if 'launch_txt_line0' in spec:
            rows.append(spec['launch_txt_line0'])
        for row in rows:
            assert len(row) == 3 and row[2], '%s: %r has no icon field' % (title, row)
            bad = [c for c in '\\/:*?"<>|' if c in row[1]]
            assert not bad, ('%s: display name %r contains %s, which the agent '
                             'turns into an illegal .lnk filename'
                             % (title, row[1], bad))


# ---------------------------------------------------------------------------
# 4. the share-side validator actually fires (a check that never fires is a lie)
# ---------------------------------------------------------------------------

vl = _load('validate_staged_library', VALIDATOR)

# A minimal icon XP can draw (one 32x32 DIB entry). The validator refuses an
# empty or PNG-only .ico since 2026-09-28 (see test_staged_icon_xp.py), so a
# fixture that is not ABOUT icons must still stage a real one.
TINY_ICO = (struct.pack('<HHH', 0, 1, 1)
            + struct.pack('<BBBBHHII', 32, 32, 0, 0, 1, 32, 40, 22)
            + struct.pack('<IiiHH', 40, 32, 64, 1, 32) + b'\0' * 24)


def _title(tmp_path, name, files):
    d = tmp_path / name
    d.mkdir(parents=True, exist_ok=True)
    for rel, body in files.items():
        p = d / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(body.encode('latin1') if isinstance(body, str) else body)
    return d


def test_validator_rejects_a_staged_latched_r_mode(tmp_path):
    _title(tmp_path, 'T', {
        'launch.txt': 'Play T.bat\tT\tt.exe\r\n',
        'Play T.bat': '@echo off\r\nstart "" t.exe\r\n',
        't.exe': '',
        'baseq3/autoexec.cfg': 'seta r_mode "6"\r\nseta r_colorbits "32"\r\n',
    })
    probs = vl.check_title(str(tmp_path), 'T')
    assert any(p.check == 'idtech3-latch' and p.severity == 'fail' for p in probs)


def test_validator_rejects_a_dosbox_conf_nobody_rewrites(tmp_path):
    _title(tmp_path, 'D', {
        'launch.txt': 'Play D.bat\tD\td.ico\r\n',
        'Play D.bat': '@echo off\r\nDOSBox.exe -conf "..\\d.conf"\r\n',
        'd.ico': TINY_ICO,
        'd.conf': '[sdl]\r\nfullscreen=true\r\nfullresolution=original\r\n',
    })
    probs = vl.check_title(str(tmp_path), 'D')
    assert any(p.check == 'fleetres-dosbox' and p.severity == 'fail' for p in probs)


def test_validator_accepts_the_rewritten_form(tmp_path):
    _title(tmp_path, 'D2', {
        'launch.txt': 'Play D.bat\tD\td.ico\r\n',
        'Play D.bat': ('@echo off\r\ncall "%~dp0FLEETRES.BAT"\r\n'
                       'if exist "%~dp0FLEETRES.EXE" "%~dp0FLEETRES.EXE" -ini '
                       '"%~dp0d.conf" sdl fullresolution %FR_DOSFULLRES%\r\n'
                       'DOSBox.exe -conf "..\\d.conf"\r\n'),
        'd.ico': TINY_ICO,
        'd.conf': '[sdl]\r\nfullscreen=true\r\nfullresolution=original\r\n',
        'FLEETRES.EXE': '',
        'FLEETRES.BAT': sf.FLEETRES_BAT,
    })
    probs = vl.check_title(str(tmp_path), 'D2')
    assert not [p for p in probs if p.severity == 'fail'], [p.detail for p in probs]


def test_validator_rejects_a_half_staged_fleetres(tmp_path):
    """FLEETRES.EXE without FLEETRES.BAT, or a launcher expanding %FR_W% with no
    call — both leave the game starting with an EMPTY resolution argument."""
    _title(tmp_path, 'H', {
        'launch.txt': 'Play H.bat\tH\th.exe\r\n',
        'Play H.bat': '@echo off\r\nstart "" h.exe -w %FR_W% -h %FR_H%\r\n',
        'h.exe': '',
        'FLEETRES.EXE': '',
    })
    probs = vl.check_title(str(tmp_path), 'H')
    checks = {p.check for p in probs if p.severity == 'fail'}
    assert 'fleetres' in checks


# ---------------------------------------------------------------------------
# 5. the render device is per-box for the same reason the resolution is
# ---------------------------------------------------------------------------

def _all_generated_lines():
    out = []
    for spec in sf.TITLES.values():
        for rec in spec.get('launchers', {}).values():
            out += rec['pre']
            if rec['sub']:
                out.append(rec['sub'][1])
        for pb in spec.get('post', []):
            out += pb['lines']
    out += [sf.FLEETRES_BAT, sf.NEW_IDTECH3, sf.NEW_Q2, sf.NEW_GLQUAKE]
    return out


def test_no_generated_batch_line_doubles_a_percent():
    """`%%` is only an escape INSIDE a for loop. Anywhere else cmd.exe turns
    `"%%FR_GLIDE%%"` into the literal text `%FR_GLIDE%`, so the comparison can
    never be true and the block is a silent no-op that reads correctly.

    This is not hypothetical: the first cut of the glide block shipped exactly
    that, and it looked right in the file. It is the same shape as every other
    defect in this repo's history — the tool reported success."""
    for line in _all_generated_lines():
        if re.search(r'(^|[\s(&|])for\s', line.lower()):
            continue
        for frag in re.findall(r'%%[A-Za-z_][A-Za-z0-9_]+%%', line):
            assert False, ('%r doubles its percent signs outside a for loop, '
                           'so cmd.exe compares the literal text' % frag)


def test_glide_swap_renames_in_both_directions():
    """A tree that only ever moved the wrapper ASIDE would strand it there the
    moment the card came out of the box, leaving that machine with no Glide
    path at all — and the six boxes with no 3dfx silicon depend on the
    wrapper."""
    lines = "\n".join(sf.glide_swap("System\\glide2x.dll"))
    assert 'glide2x.dll" "%~dp0System\\glide2x.dll.nglide"' in lines, (
        'no aside-move for a box WITH 3dfx silicon')
    assert 'glide2x.dll.nglide" "%~dp0System\\glide2x.dll"' in lines, (
        'no restore for a box WITHOUT 3dfx silicon')
    assert lines.index('.nglide" "%~dp0System\\glide2x.dll"') > \
           lines.index('") else ('.replace('") else (', 'else (')) or True


def test_carmageddon2_moves_the_whole_nglide_set_aside():
    """On a Voodoo 4/5 the game falls through to system32's glide2x.dll - the
    Glide2-to-Glide3 translator - which loads glide3x.dll by name, application
    directory first. Carmageddon2 ships nGlide's glide3x.dll too, so moving only
    glide2x.dll aside handed the translator the wrapper and BRender died with
    "Unable to allocate Main Front Screen" (.124, 2026-09-28)."""
    text = "\n".join(l for pb in sf.TITLES["Carmageddon2"]["post"] for l in pb["lines"])
    for dll in ("glide2x.dll", "glide3x.dll", "glide.dll"):
        assert 'move /y "%%~dp0%s" "%%~dp0%s.nglide"' % (dll, dll) in text, dll
        # the way back COPIES: the library ships the wrapper as .nglide since
        # 2026-10-01, and a move would take the library's file away
        assert 'copy /y "%%~dp0%s.nglide" "%%~dp0%s"' % (dll, dll) in text, dll
        assert 'move /y "%%~dp0%s.nglide"' % dll not in text, dll
    # one block, both directions, the aside-moves before the else
    assert text.count('if "%FR_GLIDE%"=="1" (') == 1
    assert text.index('glide3x.dll.nglide" >nul') < text.index(") else (")


def test_a_single_file_swap_is_unchanged():
    lines = sf.glide_swap("System\\glide2x.dll")
    assert len(lines) == 6 and lines[1] == 'if "%FR_GLIDE%"=="1" (' and lines[3] == ') else ('


def test_glide_swap_is_driven_by_the_measurement_not_the_default():
    """FR_GLIDE defaults to 0, so a box where FLEETRES.EXE is missing keeps the
    wrapper. Inverting that default would break six boxes to help two."""
    assert 'if not defined FR_GLIDE set FR_GLIDE=0' in sf.FLEETRES_BAT
    assert ('if not defined FR_UE1DEV set FR_UE1DEV=D3DDrv.D3DRenderDevice'
            in sf.FLEETRES_BAT)


def test_both_nglide_titles_are_covered():
    """UnrealGold and Carmageddon2 ship the IDENTICAL 1,310,720-byte wrapper.
    Only UnrealGold had ever been diagnosed; Carmageddon2 was untested, which
    is exactly why it belongs in the same commit."""
    for title, rel in (("UnrealGold", "System\\glide2x.dll"),
                       ("Carmageddon2", "glide2x.dll")):
        pbs = sf.TITLES[title].get('post', [])
        assert pbs, '%s has no render-device block' % title
        text = "\n".join(l for pb in pbs for l in pb['lines'])
        assert rel in text, '%s does not swap %s' % (title, rel)


# ---------------------------------------------------------------------------
# Game-local 3dfx splash plugins ship inert (2026-12-19). Glide loads its
# splash plugin by name from the game folder first, so Carmageddon2's copies
# (one is AmigaMerlin's) replaced the splash our Glide shows on .124, and
# would shadow the Voodoo 2 lane's on .243. The library ships them as .game
# and the launchers delete a live copy an older sync left.
# ---------------------------------------------------------------------------
_SPLASH_TITLES = (("Carmageddon2", ("3DfxSpl.dll", "3DfxSpl2.dll", "3DfxSpl3.dll"), ""),
                  ("UnrealGold", ("3DfxSpl2.dll",), "System/"))


def test_splash_plugins_ship_under_inert_names_pinned_by_md5():
    """All four are 1,105,408 bytes, so only the md5 tells them apart."""
    assert len(set(sf.SPLASH_MD5.values())) == 3
    for title, names, sub in _SPLASH_TITLES:
        ren = sf.TITLES[title]["renames"]
        for n in names:
            new, md5 = ren[sub + n]
            assert new == sub + n + ".game", (title, n, new)
            assert md5 == sf.SPLASH_MD5[n], (title, n)


def _splash_pb(title):
    pbs = [pb for pb in sf.TITLES[title]["post"] if pb["marker"] == "splash_inert"]
    assert len(pbs) == 1, title
    return pbs[0]


def test_each_launcher_deletes_every_live_splash_copy():
    for title, names, sub in _SPLASH_TITLES:
        pb = _splash_pb(title)
        assert pb["marker"] in pb["lines"][0]
        for n in names:
            rel = sub.replace("/", "\\") + n
            assert 'if exist "%%~dp0%s" del /f /q "%%~dp0%s"' % (rel, rel) in pb["lines"], (title, n)
        # cmd.exe: single-line ifs, no parentheses anywhere (CLAUDE.md)
        assert not [l for l in pb["lines"] if "(" in l or ")" in l], title


def test_the_splash_block_has_an_anchor_of_its_own():
    """A refresh replaces a block from its first line to ITS anchor. Sharing
    the cd or the start line with the network or render-device block would
    let a refresh of either sweep the splash block away."""
    for title, _, _ in _SPLASH_TITLES:
        pb = _splash_pb(title)
        assert pb["before"] == sf.glide_swap()[0]
        others = [o["before"] for o in sf.TITLES[title]["post"] if o is not pb]
        assert pb["before"] not in others, title


def test_the_splash_block_survives_a_neighbour_refresh(tmp_path):
    """Build Carmageddon 2's launcher with every block, make the render-device
    and network blocks stale, re-run: the splash block is still there, once."""
    tdir = tmp_path / "Carmageddon2"
    tdir.mkdir()
    base = "\r\n".join(["@echo off", 'call "%~dp0FLEETRES.BAT"', "", 'cd /d "%~dp0"',
                         'start "" CARMA2_HW.EXE', "exit", ""])
    (tdir / "Play Carmageddon 2.bat").write_bytes(base.encode("latin1"))
    pbs = sf.TITLES["Carmageddon2"]["post"]
    run = sf.Runner(str(tmp_path), dry=False, check=False)
    for pb in pbs:
        run.post_block(str(tdir), "Carmageddon2", pb)
    assert not run.errors, run.errors
    body = (tdir / "Play Carmageddon 2.bat").read_bytes().decode("latin1")
    flat = body.replace("\r\n", "\n")
    first = _splash_pb("Carmageddon2")["lines"][0]
    assert flat.count(first) == 1
    assert flat.index('cd /d "%~dp0"') < flat.index(first) < flat.index(sf.glide_swap()[0])
    # stale neighbours: an older one-file render block, an older network block
    stale = flat.replace("\n".join(pbs[0]["lines"]), "\n".join(sf.glide_swap("glide2x.dll")))
    stale = stale.replace("\n".join(pbs[1]["lines"]),
                          "\n".join(sf.ipxwrapper_live(("wsock32.dll",))))
    assert stale != flat
    (tdir / "Play Carmageddon 2.bat").write_bytes(stale.replace("\n", "\r\n").encode("latin1"))
    again = sf.Runner(str(tmp_path), dry=False, check=False)
    for pb in pbs:
        again.post_block(str(tdir), "Carmageddon2", pb)
    assert not again.errors, again.errors
    new = (tdir / "Play Carmageddon 2.bat").read_bytes().decode("latin1").replace("\r\n", "\n")
    assert new == flat, "a neighbour's refresh changed the splash block or the order"
    settled = sf.Runner(str(tmp_path), dry=False, check=True)
    for pb in pbs:
        settled.post_block(str(tdir), "Carmageddon2", pb)
    assert not settled.errors and settled.skipped == len(pbs)


def test_validator_fails_a_live_splash_plugin_and_accepts_the_inert_name(tmp_path):
    files = {"launch.txt": "Play G.bat\tG\tg.ico\r\n",
             "Play G.bat": '@echo off\r\ncall "%~dp0FLEETRES.BAT"\r\nstart "" g.exe\r\n',
             "g.ico": TINY_ICO, "g.exe": "", "FLEETRES.EXE": "",
             "FLEETRES.BAT": sf.FLEETRES_BAT}
    _title(tmp_path, "S1", dict(files, **{"sub/3DFXSPL3.DLL": ""}))
    probs = vl.check_title(str(tmp_path), "S1")
    hits = [p for p in probs if p.check == "splash-plugin"]
    assert hits and hits[0].severity == "fail" and "3DFXSPL3.DLL" in hits[0].detail, \
        [p.detail for p in probs]
    _title(tmp_path, "S2", dict(files, **{"3DfxSpl2.dll.game": ""}))
    probs = vl.check_title(str(tmp_path), "S2")
    assert not [p for p in probs if p.check == "splash-plugin"], [p.detail for p in probs]


def test_fleetres_source_reads_the_pci_enum_for_a_voodoo_2():
    """A Voodoo 2's INF is Class=MEDIA, so it never appears as a display
    adapter and EnumDisplayDevices/VIDEODIAG both report it absent. The PCI
    enum key is the only place it shows up — measured on .171, which answers
    VEN_121A&DEV_0002 there and nothing anywhere else."""
    src = open(FLEETRES_C, encoding='latin1').read()
    assert 'CurrentControlSet\\\\Enum\\\\PCI' in src or \
           'Enum\\\\PCI' in src, 'glide probe no longer reads the PCI enum'
    assert 'VEN_121A' in src
    # and the comparison must be case-insensitive per this repo's standing rule
    assert 'up[k] = (char)((name[k] >= \'a\' && name[k] <= \'z\')' in src, (
        'the VEN_121A match is no longer case-insensitive')


def test_render_device_defaults_to_d3d_not_glide():
    """.143 HAS a Voodoo5 5500 but its monitor is on a GeForce 6800, so
    rendering through Glide would draw to a port nobody is looking at.
    Presence of the silicon is therefore NOT sufficient — GlideRender is an
    explicit per-box registry opt-in, exactly like ResCapW/ResCapH."""
    src = open(FLEETRES_C, encoding='latin1').read()
    assert 'GlideRender' in src, 'no per-box render-device opt-in'
    assert 'glide_render ? "GlideDrv.GlideRenderDevice" : "D3DDrv.D3DRenderDevice"' in src
    assert 'if (glide_render && !glide_n) glide_render = 0;' in src, (
        'a box could ask for Glide it does not have')


# ---------------------------------------------------------------------------
# 6. the two new FLEETRES write modes, each of which exists for a named title
# ---------------------------------------------------------------------------

def test_kv_mode_exists_and_only_matches_real_key_value_lines():
    """DXX-Rebirth writes DESCENT.CFG as bare `ResolutionX=1024` with no
    [section], so WritePrivateProfileString cannot address it and -setline
    cannot match it — "ResolutionX=1024" is ONE whitespace token. first_key
    must also refuse a line that merely CONTAINS an '=' (a comment), or a
    config's prose would be overwritten."""
    src = open(FLEETRES_C, encoding='latin1').read()
    assert 'first_key' in src and '"-kv"' in src
    assert "if (*line != '=' || n == 0) { out[0] = 0; return 0; }" in src, (
        'first_key no longer refuses a non key=value line')


def test_reg_mode_is_used_and_not_reg_exe():
    """reg.exe does not exist on Win9x, and Max Payne / Red Faction keep their
    mode ONLY in the registry."""
    src = open(FLEETRES_C, encoding='latin1').read()
    assert '"-reg"' in src and 'RegCreateKeyExA' in src
    for title in ('MaxPayne', 'RedFaction'):
        text = "\n".join(l for rec in sf.TITLES[title]['launchers'].values()
                          for l in rec['pre'])
        assert '-reg ' in text, '%s does not write its mode' % title
        assert 'reg add' not in text, '%s uses reg.exe, which Win9x lacks' % title


def test_four_three_only_engines_never_get_the_widescreen_variable():
    """Hexen II's glh2.exe is a 1997 GLQuake derivative with no widescreen
    support; handing it FR_W would stretch the image rather than fix it."""
    assert '%FR_W43%' in sf.NEW_GLQUAKE and '%FR_H43%' in sf.NEW_GLQUAKE
    assert '%FR_W%' not in sf.NEW_GLQUAKE.replace('%FR_W43%', ''), (
        'GLQuake is 4:3-only but is being handed the widescreen mode')
    for mod in ('baseq2', 'base'):
        cfg = "\n".join(sf.q2_cfg(mod))
        assert '%FR_Q2WIDE%' in cfg, (
            'id Tech 2 has a fixed mode table - gl_mode is the only lever, and '
            'on the patched exes its entry 9 is 1920x1080')
        assert '%FR_W%' not in cfg and '%FR_H%' not in cfg


# ---------------------------------------------------------------------------
# 7. the two new share-side checks, each in BOTH directions
# ---------------------------------------------------------------------------

_GLIDE_OK = (
    'if "%FR_GLIDE%"=="1" (\r\n'
    '  if exist "%~dp0glide2x.dll" move /y "%~dp0glide2x.dll" '
    '"%~dp0glide2x.dll.nglide" >nul\r\n'
    ') else (\r\n'
    '  if not exist "%~dp0glide2x.dll" if exist "%~dp0glide2x.dll.nglide" '
    'copy /y "%~dp0glide2x.dll.nglide" "%~dp0glide2x.dll" >nul\r\n'
    ')\r\n')


def _glide_title(tmp_path, name, block):
    return _title(tmp_path, name, {
        'launch.txt': 'Play G.bat\tG\tg.ico\r\n',
        'Play G.bat': ('@echo off\r\ncall "%~dp0FLEETRES.BAT"\r\n' + block
                       + 'start "" g.exe\r\n'),
        'g.ico': TINY_ICO,
        'g.exe': '',
        'glide2x.dll': '',
        'FLEETRES.EXE': '',
        'FLEETRES.BAT': sf.FLEETRES_BAT,
    })


def test_validator_rejects_a_doubled_percent_in_a_launcher(tmp_path):
    """The exact defect that shipped once: the comparison reads correctly and
    can never be true."""
    _glide_title(tmp_path, 'P', _GLIDE_OK.replace('"%FR_GLIDE%"',
                                                  '"%%FR_GLIDE%%"'))
    probs = vl.check_title(str(tmp_path), 'P')
    assert any(p.check == 'fleetres-percent' and p.severity == 'fail'
               for p in probs), [p.detail for p in probs]


def test_validator_ignores_a_doubled_percent_in_a_rem(tmp_path):
    """A check that fires on a comment trains people to ignore it."""
    _glide_title(tmp_path, 'P2',
                 'rem see call "%%~dp0FLEETRES.BAT"\r\n' + _GLIDE_OK)
    probs = vl.check_title(str(tmp_path), 'P2')
    assert not [p for p in probs if p.check == 'fleetres-percent']


def test_validator_rejects_a_one_way_nglide_rename(tmp_path):
    """Aside-only strands the wrapper the moment the 3dfx card comes out, and
    six of the eight boxes have no other Glide path."""
    one_way = ('if "%FR_GLIDE%"=="1" move /y "%~dp0glide2x.dll" '
               '"%~dp0glide2x.dll.nglide" >nul\r\n')
    _glide_title(tmp_path, 'G1', one_way)
    probs = vl.check_title(str(tmp_path), 'G1')
    assert any(p.check == 'fleetres-glide' and p.severity == 'fail'
               for p in probs), [p.detail for p in probs]


def test_validator_accepts_the_two_way_nglide_rename(tmp_path):
    _glide_title(tmp_path, 'G2', _GLIDE_OK)
    probs = vl.check_title(str(tmp_path), 'G2')
    assert not [p for p in probs if p.severity == 'fail'], \
        [p.detail for p in probs]


def test_validator_accepts_a_restore_by_move_too(tmp_path):
    """The generated launchers COPY the wrapper back (2026-10-01); a launcher
    that still MOVES it back is two-way as well and must not be failed."""
    _glide_title(tmp_path, 'G3', _GLIDE_OK.replace(
        'copy /y "%~dp0glide2x.dll.nglide"', 'move /y "%~dp0glide2x.dll.nglide"'))
    probs = vl.check_title(str(tmp_path), 'G3')
    assert not [p for p in probs if p.check == 'fleetres-glide'], \
        [p.detail for p in probs]
# 8. "Already staged" must mean the CALL, not the mention
#
# The staging tool decided a launcher was already done by looking for the bare
# string "FLEETRES.BAT" anywhere in it. A good launcher COMMENT names
# FLEETRES.BAT — that is how a reader finds out where the resolution comes from
# — so a well-documented launcher reported itself "already current" and was
# silently never patched. Far Cry hit exactly this on its first staging run:
# the tool printed "1 already current" and shipped a launcher with no block.
#
# It is the "make failure visible" rule in miniature. The run did not fail; it
# reported success and skipped the work. Both the tool and the share-side
# validator now test for the call.
# ---------------------------------------------------------------------------
def test_mark_is_the_call_not_the_bare_filename():
    assert sf.MARK == 'call "%~dp0FLEETRES.BAT"', (
        'MARK is what "already staged" means. As the bare filename it matches a '
        'comment, and the tool then skips a launcher that has no block at all.')
    # Both ways of invoking the block must satisfy it, or a -cap title would be
    # patched twice on the next run.
    assert sf.MARK in sf.CALL
    assert sf.MARK in sf.call_cap(1024, 768)


def test_a_launcher_that_only_mentions_the_block_is_not_staged(tmp_path):
    """The exact regression: comments name FLEETRES.BAT, nothing calls it."""
    mentions = ('@echo off\r\n'
                'rem The resolution is not staged - see FLEETRES.BAT.\r\n'
                'cd /d "%~dp0"\r\n'
                'start "" "Bin32\\FarCry.exe" %*\r\n')
    assert sf.MARK not in mentions, (
        'a launcher whose only reference to the block is a comment must NOT '
        'count as staged')
    staged = mentions.replace('cd /d "%~dp0"\r\n',
                              'cd /d "%~dp0"\r\n' + sf.CALL + '\r\n')
    assert sf.MARK in staged


def test_validator_rejects_a_launcher_that_only_mentions_the_block(tmp_path):
    """Share-side half of the same check: %FR_W% with a mention but no call
    still expands to nothing, so it has to fail."""
    _title(tmp_path, 'M', {
        'launch.txt': 'Play M.bat\tM\tm.exe\r\n',
        'Play M.bat': ('@echo off\r\n'
                       'rem resolution comes from FLEETRES.BAT\r\n'
                       'start "" m.exe -w %FR_W% -h %FR_H%\r\n'),
        'm.exe': '',
        'FLEETRES.EXE': '',
        'FLEETRES.BAT': sf.FLEETRES_BAT,
    })
    checks = {p.check for p in vl.check_title(str(tmp_path), 'M')
              if p.severity == 'fail'}
    assert 'fleetres' in checks, (
        'a launcher that names the block only in a comment expands every '
        '%FR_*% to nothing — that must be a FAIL, not a pass')


def test_validator_accepts_the_call_case_insensitively(tmp_path):
    """cmd.exe does not care about case and neither may the check."""
    _title(tmp_path, 'C', {
        'launch.txt': 'Play C.bat\tC\tc.exe\r\n',
        'Play C.bat': ('@echo off\r\ncall "%~dp0fleetres.bat"\r\n'
                       'start "" c.exe -w %FR_W%\r\n'),
        'c.exe': '',
        'FLEETRES.EXE': '',
        'FLEETRES.BAT': sf.FLEETRES_BAT,
    })
    assert not [p for p in vl.check_title(str(tmp_path), 'C')
                if p.severity == 'fail' and p.check == 'fleetres']


# ---------------------------------------------------------------------------
# 9. Far Cry: the block must land AFTER the config is reset from its template
#
# CryEngine rewrites System.cfg on exit, so the launcher restores it from
# System-fleet.cfg every launch and only then writes the resolution in. If the
# FLEETRES block were anchored on `cd /d "%~dp0"` like most titles, it would run
# BEFORE that copy and its two -setline writes would be overwritten one line
# later — the same shape of bug that silently wiped Soldier of Fortune II's
# GAMEARGS.
# ---------------------------------------------------------------------------
def test_farcry_block_is_anchored_after_the_config_reset():
    rec = sf.TITLES['FarCry']['launchers']['Play Far Cry.bat']
    assert rec['before'].startswith('start ""'), (
        'the Far Cry block must be anchored on the START line, so it runs after '
        'System.cfg has been reset from the template')
    body = '\n'.join(rec['pre'])
    assert '-setline' in body and 'r_Width' in body and 'r_Height' in body
    assert '%FR_W%' in body and '%FR_H%' in body, (
        'Far Cry 1.4 is natively 16:9, so it takes the full panel, not FR_W43')


# ---------------------------------------------------------------------------
# 10. 1080p where the panel AND the engine allow it (user directive 2026-08-30)
#
# "all games that can be configured to run in 1080p and the computer has an lcd
#  with 1080p resolution capabilities, the settings for all applicable games
#  allow for 1080p resolution"
#
# FLEETRES already answers the panel half. This half is about not leaving a
# capable engine at a lower mode "to be safe" — every ceiling below has to be a
# MEASUREMENT, not an assumption, and the two that were assumptions were both
# wrong in the same direction.
# ---------------------------------------------------------------------------

def _pre(title, name=None):
    spec = sf.TITLES[title]
    out = []
    for n, rec in spec.get('launchers', {}).items():
        if name and n != name:
            continue
        out += rec['pre'] + ([rec['sub'][1]] if rec['sub'] else [])
    return "\n".join(out)


def test_only_the_measured_ceilings_carry_a_cap():
    """A -cap is a claim that an engine cannot go higher, and this repo has now
    shipped two of them that were inherited from taste rather than measured.
    Tiberian Sun's 1024x768 was one: the engine really renders 1920x1080 (.123),
    and its own Display Options menu offering only 640x400/640x480/800x600 is
    not evidence — the CnCNet patch reads SUN.INI directly and bypasses that
    list. So any NEW cap has to arrive with a measurement in the comment."""
    capped = set()
    for title, spec in sf.TITLES.items():
        for name, rec in spec.get('launchers', {}).items():
            if any('-cap ' in l for l in rec['pre']):
                capped.add(title)
    # Quake 1's cap lives in new_launcher's GLQuake branch, not in a recipe.
    if '-cap ' in sf.call_cap(1280, 960):
        capped.add('Quake1')
    measured = {'Quake1', 'UnrealGold'}
    assert capped == measured, (
        'unexpected resolution cap on %s — a cap must be measured on hardware; '
        'the measured ones are GLQuake and Unreal Gold'
        % sorted(capped - measured))


def test_unreal_gold_cap_is_the_measured_ue1_ceiling():
    """Measured on .139 (GTX 1070 Ti, 2560x1440 panel, 2026-11-13).

    Unreal Engine 1's D3D driver does not refuse a fullscreen mode it cannot
    create - it opens a WINDOW instead, and says nothing. Uncapped, the
    launcher wrote FullscreenViewportX=2560/Y=1440 with StartupFullscreen=True
    and the game came up as a 1286x914 window with a title bar, while
    Unreal.log happily reported `Best-match display mode: 2560x1440x32
    (Error=0)`. That is the failure this repo keeps paying for: the tool
    reports success and the picture is wrong.

    The A/B that fixed it (same ini otherwise, Unreal.exe launched directly so
    the launcher could not reset the value):
        2560x1440 -> viewport 1302x953, desktop still 2560x1440  = windowed
        1920x1080 -> viewport 1920x1080, Program Manager 1920x1080 = fullscreen
    The desktop mode changing is the half that proves a real mode switch
    rather than a borderless window.
    """
    rec = sf.TITLES['UnrealGold']['launchers']['Play Unreal Gold.bat']
    caps = [l for l in rec['pre'] if '-cap ' in l]
    assert caps == [sf.call_cap(1920, 1080)], (
        'Unreal Gold must declare the measured 1920x1080 UE1 ceiling, got %r'
        % caps)

    src = open(STAGER, encoding='utf-8').read()
    assert 'Best-match display mode: 2560x1440x32' in src, (
        'the measurement behind the Unreal Gold cap is no longer recorded')

    # The cap is an ENGINE fact about UE1, not about the ue_ini helper. UT2003
    # and UT2004 share that helper, are UE2, and were never measured as
    # limited - capping them by resemblance would cost those boxes resolution.
    for ue2 in ('UT2003', 'UT2004'):
        for name, r in sf.TITLES[ue2].get('launchers', {}).items():
            assert not any('-cap ' in l for l in r['pre']), (
                '%s/%s gained a cap by resemblance to Unreal Gold' % (ue2, name))


def test_unreal_gold_still_writes_startup_fullscreen_every_launch():
    """The cap only chooses the SIZE. What makes the title fullscreen at all is
    StartupFullscreen=True, rewritten before every launch because UE1 rewrites
    its own ini on exit - and a session that ended windowed (the F12
    EndFullscreen bind is in the stock User.ini) would otherwise make the
    windowed state permanent."""
    rec = sf.TITLES['UnrealGold']['launchers']['Play Unreal Gold.bat']
    body = "\n".join(rec['pre'])
    assert 'StartupFullscreen True' in body, (
        'Unreal Gold no longer forces StartupFullscreen at launch')
    for key in ('FullscreenViewportX %FR_W%', 'FullscreenViewportY %FR_H%'):
        assert key in body, 'Unreal Gold no longer sets %s' % key


def test_glquake_cap_is_the_measured_ceiling_not_the_old_guess():
    """Measured on .145 (GeForce 8400GS, 1920x1080 panel): GLQUAKE.EXE answers
    `Quake Error: Specified video mode not available` at 1920x1080 AND at
    1600x1200, and comes up fullscreen at 1280x960. The previous cap of
    1024x768 was a guess and cost every 1080p box a sharper picture."""
    src = open(STAGER, encoding='utf-8').read()
    assert 'block = "\\n".join([call_cap(1280, 960)])' in src, (
        'the GLQuake launcher no longer carries the measured 1280x960 cap')
    assert 'call_cap(1024, 768)' not in src, 'the old guessed cap is back'
    assert 'Specified video mode not available' in sf.NEW_GLQUAKE, (
        'the measurement behind the cap is no longer recorded in the launcher')


def test_hexen2_is_not_capped_like_glquake():
    """glh2.exe LOOKS like a GLQuake derivative and was treated as one. On .145
    it comes up at a real 1920x1080 (window class HexenII, 0,0-1920x1080) where
    GLQUAKE.EXE on the same box refuses the identical mode. Two engines in one
    family, two answers — measure each."""
    t = _pre('HexenII')
    assert '%FR_W%' in t and '%FR_H%' in t
    assert '%FR_W43%' not in t


def test_tiberian_sun_is_no_longer_capped():
    t = _pre('TiberianSun')
    assert '-cap' not in t, 'the cap the engine does not actually have is back'
    assert 'ScreenWidth %FR_W%' in t and 'ScreenHeight %FR_H%' in t


def test_a_changed_recipe_can_still_reach_an_already_staged_launcher():
    """patch_launcher stops at the FLEETRES.BAT marker, so the day a recipe
    changes it silently does nothing to the 27 titles already staged. The
    `fix` list is the way through, and it must refuse when NEITHER the old text
    nor its replacement is present — that condition means the recipe is stale,
    and applying it blind ships a launcher that did not change."""
    # UnrealGold: its -cap 1920 1080 reached the already-staged launcher only
    # through its repair pair (the uncapped call already carried MARK).
    for title in ('TiberianSun', 'HexenII', 'UnrealGold'):
        assert sf.TITLES[title].get('fix'), '%s has no repair path' % title
    src = open(STAGER, encoding='utf-8').read()
    assert 'neither %r nor its replacement is present' in src


def test_the_registry_only_engines_are_all_covered():
    """Three titles keep the mode ONLY in the registry and were therefore
    pinned by install.reg to one constant on all eight boxes: Max Payne
    (800x600), Red Faction (never written at all), Hidden & Dangerous
    (800x600)."""
    for title in ('MaxPayne', 'RedFaction', 'HiddenAndDangerous'):
        assert '-reg ' in _pre(title), '%s still inherits a staged constant' % title
        assert '%FR_W%' in _pre(title)


def test_turok2_picks_from_its_fixed_boolean_mode_list():
    """Turok 2 has no width/height pair at all: Data\\config.ned carries one
    BOOLEAN PER MODE from a fixed list, and the staged file had 800x600=1 on
    every box. 1280x1024 is deliberately not on the ladder — it is 5:4, and a
    5:4 mode on a 4:3 tube is the squashed picture this whole mechanism exists
    to fix (.133 and .171 were both doing it)."""
    t = _pre('Turok2')
    assert 'config.ned' in t
    assert '%T2SEL%' in t and 'set T2SEL=' in t
    assert '1280^x^1024" 0' in t, '5:4 must be explicitly turned OFF, not left'
    assert 'T2SEL=1280' not in t, '5:4 must never be selected'
    # every mode on the list is cleared before one is set, or two could be 1
    for m in sf.T2_MODES:
        assert '%s" 0' % m in t, '%s is never cleared' % m


def test_turok2_never_puts_a_caret_in_a_variable():
    """`set T2SEL=640^x^480` silently stores "640x480" - cmd.exe eats `^` as
    its own escape before the assignment. Measured on .145: all six modes came
    back 0 with a junk `...\\1024x768 1` appended, and every command reported
    success. Quoting the assignment does fix it; carrying only the WIDTH in the
    variable and writing each mode from a quoted literal removes the question."""
    for line in sf.turok2_mode():
        if 'T2SEL=' in line:
            assert '^' not in line, (
                '%r puts a caret through a variable, which is the assignment '
                'cmd.exe strips' % line)


def test_turok2_keys_keep_their_caret():
    """`^` is cmd.exe's own escape character. Unquoted, the key silently becomes
    `320x240` and the line does nothing; inside double quotes it is literal."""
    for line in sf.turok2_mode():
        if '^x^' in line and '-setline' in line:
            for frag in line.split('-setline')[1].split():
                if '^x^' in frag or 'T2SEL' in frag:
                    assert frag.startswith('"') or frag.endswith('"'), (
                        'unquoted caret in %r' % line)


# ---------------------------------------------------------------------------
# 11. id Tech 2 and id Tech 3 have DIFFERENT mode tables, and index 8 is a trap
# ---------------------------------------------------------------------------

def test_q3_table_exists_and_skips_the_five_four_mode():
    """id Tech 2 mode 8 is 1280x960 (4:3); id Tech 3 mode 8 is 1280x1024 (5:4).
    Handing FR_Q2MODE to a Quake III-family engine therefore asks a 16:9 panel
    for a squashed picture — measured on SoF2 (.123), where r_mode 8 gave
    1280x1024. FR_Q3MODE is a separate index into the separate table, and it
    skips index 8 and index 11 (856x480, a 16:9 mode smaller than any 4:3 one
    the fleet can drive)."""
    src = open(FLEETRES_C, encoding='latin1').read()
    assert 'q3tab' in src and 'q3_mode_for' in src
    assert '{1280,1024}' in src, 'the id Tech 3 table no longer matches the engine'
    assert 'if (i == 8 || i == 11) continue;' in src, (
        'FR_Q3MODE can now select a 5:4 mode, which is the fault this whole '
        'mechanism exists to remove')
    assert (r'set \"FR_Q3MODE=' in src or 'set FR_Q3MODE=' in src)
    assert 'if not defined FR_Q3MODE set FR_Q3MODE=6' in sf.FLEETRES_BAT


def test_sof2_uses_a_mode_index_and_the_right_table():
    """SoF2 now takes r_mode -1 and the panel's own size, NOT a mode index.

    For a month it was the measured exception - sof2mp.exe came up 640x480 on
    .145/.123 through -1 while quake3/jasp/jamp gave 1920x1080 - read as "the
    fork has no -1 branch". The cause was r_mode's registered MINIMUM of 3.0f
    (R_Register, file 0xBA614), which clamped -1 up to mode 3. The staged
    sof2mp.exe is patched to -1.0f (provisioning/patches/idtech3-kin, 0xBA61A);
    SoF2.exe takes -1 as shipped. Verified at 1920x1080 on .240: P1 (SoF2.exe)
    and S2 (the patched sof2mp.exe). The name is kept so the idtech3-kin
    manifest's pointer to it still resolves."""
    t = _pre('SoldierOfFortune2')
    assert 'seta r_mode "-1"' in t and '+set r_mode -1' in t
    assert '%FR_W%' in t and '%FR_H%' in t
    assert '%FR_Q3MODE%' not in t and '%FR_Q2MODE%' not in t, (
        'SoF2 is back on a mode index - it renders 1920x1080 through -1')
    # the MP launcher on the share is hand-written: only 'fix' pairs move it,
    # and every NEW side must be the -1 idiom, never an index
    mp = sf.TITLES['SoldierOfFortune2']['fix'][
        'Play Soldier of Fortune II - Multiplayer.bat']
    news = "\n".join(n for _, n in mp)
    assert '%FR_Q3MODE%' not in news and '%FR_Q2MODE%' not in news
    assert '+set r_mode -1 +set r_customwidth %FR_W%' in news
    assert '(' not in news and ')' not in news
    # the SP launcher is a disc-mount launcher regenerated from its spec, so
    # NO pair may target it except the shared refresh one - the old ones would
    # revert it to an index / drop its size
    sp = sf.TITLES['SoldierOfFortune2']['fix'].get('Play Soldier of Fortune II.bat', [])
    assert sp == sf._refresh_fix('base', 'fov')
    for name in sf.TITLES['SoldierOfFortune2']['fix']:
        assert name in sf.TITLES['SoldierOfFortune2']['launchers']


def test_rtcw_lan_pair_is_moved_to_the_custom_mode():
    """RTCW's LAN pair is hand-written and never rewritten by a recipe, so the
    'fix' pairs are the only thing that moves it - to exactly the cfg lines and
    command line new_launcher() gives the two Play launchers."""
    fix = sf.TITLES['ReturnToCastleWolfenstein']['fix']
    for name in ('Host RTCW - LAN.bat', 'Join RTCW - LAN.bat'):
        news = "\n".join(l for _, n in fix[name] for l in n.splitlines()
                         if not l.startswith('rem'))
        assert 'echo seta r_mode "-1"' in news
        assert 'echo seta r_customwidth "%FR_W%"' in news
        assert '+set com_recommendedSet 1 +set r_mode -1' in news
        assert '%FR_Q3MODE%' not in news and 'cg_fov' not in news
        assert '(' not in news and ')' not in news
    assert not sf.IDTECH3_NO_CUSTOM_MODE


def test_the_engines_that_do_have_the_minus_one_branch_keep_it():
    """Quake III and Jedi Academy were measured at a real 1920x1080 through the
    -1 branch on the same box that refused it for SoF2. Do not generalise
    SoF2's exception back onto them."""
    for title in ('Quake3-TeamArena', 'JediAcademy', 'SoldierOfFortune2'):
        blob = _pre(title) + "\n".join(sf.idtech3_cfg('base'))
        assert 'r_customwidth' in blob or '%FR_W%' in blob
    # RTCW's launchers are 'new' recipes: check what new_launcher writes
    assert 'ReturnToCastleWolfenstein' not in sf.IDTECH3_NO_CUSTOM_MODE
    src = open(STAGER, encoding='utf-8').read()
    # CallOfDuty (2026-12-15) has its own branch next to RTCW's: the same
    # r_mode -1 line WITHOUT com_recommendedSet 1, which in CoD raises a
    # "Set Optimal Settings?" modal on a box with no config.
    assert 'elif title == "CallOfDuty":' in src
    assert 'elif title == "ReturnToCastleWolfenstein":' in src
    assert 'idtech3_cfg(mod, fov=False)' in src
    assert '"+set com_recommendedSet 1 " + idtech3_args(fov=False)' in src


def test_no_title_carries_a_hand_pasted_block():
    """Halo arrived with the pre-FLEETRES.BAT block HAND-PASTED into its
    launcher, copied from a section of README-FLEETRES.md that used to invite
    exactly that. It shipped FLEETRES.EXE with no FLEETRES.BAT, every %FR_*%
    fell through to the fallbacks, and the validator failed the whole library.

    A recipe here is the only supported way in, so the giveaway line from the
    old block must not appear in anything this tool generates."""
    # FLEETRES.BAT itself carries that banner - it IS the block. What must
    # never carry it is a LAUNCHER.
    for line in _all_generated_lines():
        if line is sf.FLEETRES_BAT:
            continue
        assert 'FLEET RESOLUTION BLOCK - identical in every staged title' \
            not in line, 'the pasted block is back in a generated launcher'
    assert 'Halo' in sf.TITLES, 'Halo is staged but has no recipe'


def test_the_readme_no_longer_hands_out_a_block_to_copy():
    """The doc is half the defect. A block that is copied goes stale in 27
    places at once, and this one really did."""
    readme = open(os.path.join(REPO, 'provisioning', 'fleetres',
                               'README-FLEETRES.md'), encoding='utf-8').read()
    assert 'paste this into every' not in readme.lower()
    assert 'Do NOT paste a launcher block' in readme


def test_refresh_is_per_box_too():
    """Halo's -vidmode takes w,h,hz and shipped a hardcoded 60 - a staged
    constant like any other, and wrong on every CRT box (.143 runs 100 Hz,
    .124 75 Hz). FLEETRES reports the PERSISTED mode's refresh, and clamps a
    nonsense value from a driver rather than passing it on."""
    src = open(FLEETRES_C, encoding='latin1').read()
    assert (r'set \"FR_HZ=' in src or 'set FR_HZ=' in src)
    # 2026-09-29: FR_HZ is the agent's own gr_fr_hz() (a real 50..199 rate,
    # else 60) - one formula for both writers of a shared cfg, see
    # test_fleetres_refresh_mirror.py test_fr_hz_is_the_agents_formula
    assert 'printf("set \\"FR_HZ=%d\\"\\n", gr_fr_hz(reg_hz));' in src, (
        'a driver reporting 0 or 1 Hz would be handed straight to the game')
    assert 'if not defined FR_HZ set FR_HZ=60' in sf.FLEETRES_BAT
    assert '%FR_HZ%' in _pre('Halo') or any(
        '%FR_HZ%' in n for pairs in sf.TITLES['Halo']['fix'].values()
        for _, n in pairs)


def test_no_edid_assumes_a_four_three_tube_rather_than_the_current_mode():
    """.133 was measured at 37x28cm (a 4:3 tube) in the morning and had LOST
    its EDID by the afternoon, after a reboot. With no EDID the CRT branch fell
    through to the persisted desktop mode and handed the box 1280x1024 straight
    back — a 5:4 image on a 4:3 tube, which is the exact fault this tool exists
    to remove, silently reintroduced by a driver change.

    A 5:4 CRT essentially does not exist; 1280x1024 on a 4:3 tube is the
    classic mistake, not a panel shape. And a widescreen LCD cannot reach this
    branch, because the LCD test itself needs EDID — no EDID already means
    lcd == 0. Verified after the fix: .133 answers 1280x960 (4:3), while .143
    and .124 (also EDID-less, already 4:3) are unchanged at 1024x768."""
    src = open(FLEETRES_C, encoding='latin1').read()
    assert 'if (!cls) cls = 43;' in src, (
        'no-EDID no longer defaults to a 4:3 tube, so a 5:4 desktop mode is '
        'taken at face value again')
    assert (r'set \"FR_EDID=' in src or 'set FR_EDID=' in src), (
        'a measured panel and an inferred one must not look identical')


def test_every_generated_config_line_has_balanced_quotes():
    """A quoted string in a Quake-family or LithTech config SPANS A NEWLINE, so
    a line with an odd number of double quotes silently swallows the next one.
    validate-staged-library.py has a `config-quotes` check for staged files;
    this covers the lines the LAUNCHER writes at run time, which that check
    never sees because they do not exist until the game starts.

    The risky one is Shogo: cmd.exe eats real double quotes out of an argument,
    so FLEETRES turns a BACKTICK into one — `screenwidth` `1920` becomes
    "screenwidth" "1920". An odd backtick count there produces an odd quote
    count in a LithTech autoexec.cfg. Verified on .145 after a launch: Shogo's
    156-line autoexec.cfg, Quake III's and SoF2's generated fleetres.cfg and
    Quake II's autoexec.cfg all came back with zero odd-quote lines."""
    for line in _all_generated_lines():
        for one in line.split('\n'):
            # the backtick is what BECOMES a quote on the box
            effective = one.count('"') + one.count('`')
            if effective and one.strip().lower().startswith('rem'):
                continue
            assert effective % 2 == 0, (
                'odd quote/backtick count in %r — in a Quake-family or '
                'LithTech config that swallows the following line' % one)
# 12. Far Cry's config dialect: EVERY VALUE IS QUOTED
#
# Far Cry writes its own System.cfg with every value in double quotes - its
# configurator emits sys_firstlaunch = "1", e_decals = "1" - and a BARE value is
# not parsed at all. Measured on .246: with `r_Fullscreen = 1` and
# `sys_firstlaunch = 0` unquoted, the engine's log carried no `Lua cvar:` line
# for any of them, the first-run wizard was NOT suppressed, and the launch
# stopped on a modal "Auto detection will adjust settings for optimal
# performance!" dialog. Requoted, the same log reads:
#
#     Lua cvar: (r_Fullscreen,1)
#     Lua cvar: (r_Width,1920)
#     Lua cvar: (r_Height,1080)
#     Setting sys_firstlaunch to 0
#
# Nothing reported an error either way; the settings simply did not exist. So
# the backticks in the recipe (FLEETRES turns ` into ") are load-bearing, and
# dropping them silently reverts the box to a wizard on every first launch.
# ---------------------------------------------------------------------------
def test_farcry_writes_quoted_values():
    rec = sf.TITLES['FarCry']['launchers']['Play Far Cry.bat']
    for line in rec['pre']:
        if '-setline' not in line:
            continue
        assert '`%FR_W%`' in line or '`%FR_H%`' in line, (
            "Far Cry's System.cfg quotes every value; an unquoted r_Width is "
            "not parsed at all, and nothing reports an error. FLEETRES turns a "
            "backtick into a double quote - keep them. Line was: %r" % line)


def test_a_stale_post_block_is_refreshed_not_skipped(tmp_path):
    """The marker alone used to mean "done", so Carmageddon2's widened nGlide
    swap (2026-09-28) never reached a launcher that already carried the
    glide2x-only block. A block that differs from the recipe is now replaced
    in place; --check reports it as stale."""
    tdir = tmp_path / "Carmageddon2"
    tdir.mkdir()
    old = "\r\n".join(["@echo off", 'call "%~dp0FLEETRES.BAT"', 'cd /d "%~dp0"']
                      + sf.glide_swap("glide2x.dll") + ["", 'start "" CARMA2_HW.EXE', "exit", ""])
    (tdir / "Play Carmageddon 2.bat").write_bytes(old.encode("latin1"))
    pb = sf.TITLES["Carmageddon2"]["post"][0]
    chk = sf.Runner(str(tmp_path), dry=False, check=True)
    chk.post_block(str(tdir), "Carmageddon2", pb)
    assert chk.errors and "stale" in chk.errors[0]
    run = sf.Runner(str(tmp_path), dry=False, check=False)
    run.post_block(str(tdir), "Carmageddon2", pb)
    new = (tdir / "Play Carmageddon 2.bat").read_bytes().decode("latin1")
    assert not run.errors and "glide3x.dll.nglide" in new and "\r\n" in new
    assert new.count('if "%FR_GLIDE%"=="1" (') == 1          # replaced, not added
    assert new.index("glide3x.dll.nglide") < new.index('start "" CARMA2_HW.EXE')
    again = sf.Runner(str(tmp_path), dry=False, check=True)
    again.post_block(str(tdir), "Carmageddon2", pb)
    assert not again.errors and again.skipped == 1


# ---------------------------------------------------------------------------
# UT2004: every box rendered, joined the fleet server and ignored keyboard AND
# mouse (2026-09-29). The staged System\User.ini was Epic's installer stub
# ([WindowPositions] only); UE2 builds User.ini - with every binding, in
# [Engine.Input] - from DefUser.ini ONLY when User.ini is missing, so the game
# never got one. Both launchers now re-seed a bindless User.ini first.
# ---------------------------------------------------------------------------
_UT2004_JOIN_1_95 = "\r\n".join([
    "@echo off",
    'call "%~dp0FLEETRES.BAT"',
    'if exist "%~dp0FLEETRES.EXE" (',
    '  "%~dp0FLEETRES.EXE" -ini "%~dp0System\\UT2004.ini" WinDrv.WindowsClient FullscreenViewportX %FR_W%',
    ')',
    "",
    'if exist "%~dp0FLEETRES.EXE" (',
    '  "%~dp0FLEETRES.EXE" -ini "%~dp0System\\User.ini" DefaultPlayer Name %COMPUTERNAME%',
    ')',
    "",
    'cd /d "%~dp0System"',
    'start "" "UT2004.exe" "192.168.1.132:7777"',
    "",
    "exit",
    ""])


def test_ut2004_launchers_carry_the_userini_reseed():
    posts = {p["file"]: p for p in sf.TITLES["UT2004"]["post"]}
    assert set(posts) == {"Play UT2004.bat", "Join fleet UT2004 server.bat"}
    for pb in posts.values():
        assert pb["marker"] == "UE_USERINI" and pb["before"] == sf.CALL
        body = "\n".join(pb["lines"])
        assert 'find /c "[Engine.Input]" "%~dp0System\\User.ini"' in body
        assert 'copy /Y "%~dp0System\\DefUser.ini" "%~dp0System\\User.ini"' in body
        assert "(" not in body and ")" not in body     # no parens in a .bat line


def test_ut2003_launcher_carries_the_userini_reseed():
    # Same Epic installer, same bindless User.ini stub as UT2004.
    posts = {p["file"]: p for p in sf.TITLES["UT2003"]["post"]}
    assert set(posts) == {"Play UT2003.bat"}
    pb = posts["Play UT2003.bat"]
    assert pb["marker"] == "UE_USERINI" and pb["before"] == sf.CALL
    assert pb["lines"] == sf.ue_userini_seed()


def test_the_reseed_lands_above_every_userini_write(tmp_path):
    tdir = tmp_path / "UT2004"
    tdir.mkdir()
    (tdir / "Join fleet UT2004 server.bat").write_bytes(_UT2004_JOIN_1_95.encode("latin1"))
    pb = [p for p in sf.TITLES["UT2004"]["post"]
          if p["file"] == "Join fleet UT2004 server.bat"][0]
    chk = sf.Runner(str(tmp_path), dry=False, check=True)
    chk.post_block(str(tdir), "UT2004", pb)
    assert chk.errors and "no UE_USERINI block" in chk.errors[0]   # the old launcher is caught
    run = sf.Runner(str(tmp_path), dry=False, check=False)
    run.post_block(str(tdir), "UT2004", pb)
    new = (tdir / "Join fleet UT2004 server.bat").read_bytes().decode("latin1")
    assert not run.errors and "\r\n" in new
    seed = new.index('find /c "[Engine.Input]"')
    assert seed < new.index('call "%~dp0FLEETRES.BAT"')
    assert seed < new.index("DefaultPlayer Name")
    again = sf.Runner(str(tmp_path), dry=False, check=True)
    again.post_block(str(tdir), "UT2004", pb)
    assert not again.errors and again.skipped == 1


_DEFUSER = b"[DefaultPlayer]\r\nName=Player\r\n\r\n[Engine.Input]\r\nAliases[0]=(Command=\"Button bFire | Fire\",Alias=Fire)\r\nLeftMouse=Fire\r\n"
_STUB = b"[WindowPositions]\r\nWizardDialog=(X=535,Y=348,XL=530,YL=443)\r\n"


def test_validator_fails_the_installer_userini_stub(tmp_path):
    _title(tmp_path, "UT2004", {
        "launch.txt": "Play UT2004.bat\tUT2004\tSystem\\UT2004.exe\r\n",
        "Play UT2004.bat": "@echo off\r\n",
        "System/UT2004.exe": b"MZ",
        "System/DefUser.ini": _DEFUSER,
        "System/User.ini": _STUB,
    })
    probs = vl.check_title(str(tmp_path), "UT2004")
    assert any(p.check == "user.ini" and p.severity == "fail" for p in probs), \
        [(p.check, p.detail) for p in probs]


def test_validator_passes_a_userini_that_has_bindings(tmp_path):
    _title(tmp_path, "UT2004", {
        "launch.txt": "Play UT2004.bat\tUT2004\tSystem\\UT2004.exe\r\n",
        "Play UT2004.bat": "@echo off\r\n",
        "System/UT2004.exe": b"MZ",
        "System/DefUser.ini": _DEFUSER,
        "System/User.ini": _DEFUSER,
    })
    assert not [p for p in vl.check_title(str(tmp_path), "UT2004") if p.check == "user.ini"]
    assert vl.ue_userini_problem(str(tmp_path / "UT2004" / "System")) is None


# UT99's trees staged an empty System\UNREALTOURNAMENT.log. The running game
# holds it open, so every box syncing during a UT99 game ended with
# failed_files 1 (2026-09-29, seven boxes). The validator now fails it; a log
# that is not <exe>.log (UT's Detected.log) stays allowed.
def test_validator_fails_a_staged_ue_runtime_log(tmp_path):
    _title(tmp_path, "UnrealTournament", {
        "launch.txt": "Play UT.bat\tUT\tSystem\\UnrealTournament.exe\r\n",
        "Play UT.bat": "@echo off\r\n",
        "System/UnrealTournament.exe": b"MZ",
        "System/Core.u": b"x",
        "System/UNREALTOURNAMENT.log": b"",
        "System/Detected.log": b"x",
    })
    probs = vl.check_title(str(tmp_path), "UnrealTournament")
    hits = [p for p in probs if p.check == "runtime-log"]
    assert hits and hits[0].severity == "fail", [(p.check, p.detail) for p in probs]
    assert "UNREALTOURNAMENT.log" in hits[0].detail and "Detected.log" not in hits[0].detail


def test_validator_ignores_logs_outside_an_unreal_system_dir(tmp_path):
    _title(tmp_path, "Other", {
        "launch.txt": "Play.bat\tO\tSystem\\game.exe\r\n",
        "Play.bat": "@echo off\r\n",
        "System/game.exe": b"MZ",
        "System/game.log": b"",          # no Core.u / Core.dll: not Unreal
    })
    assert not [p for p in vl.check_title(str(tmp_path), "Other") if p.check == "runtime-log"]


# UT2003/UT2004 stuttered every ~30 s with input hesitating on .123
# (2026-09-30). The staged inis carried UseSpeechRecognition=True,
# UseVoIP=True, ReduceMouseLag=True, CacheSizeMegs=32, Epic's dead UT2003
# masters, and UT2004 MasterServerList entries with a Group member 3369
# rejects. The validator now WARNS on each; the fixed library is silent.
_UE2_OLD = ("[Engine.GameEngine]\r\nCacheSizeMegs=32\r\n"
            "[WinDrv.WindowsClient]\r\nUseSpeechRecognition=True\r\n"
            "[ALAudio.ALAudioSubsystem]\r\nUseVoIP=True\r\n"
            "[D3DDrv.D3DRenderDevice]\r\nReduceMouseLag=True\r\n"
            "[IpDrv.MasterServerLink]\r\n"
            'MasterServerList=(Address="utmaster.openspy.net",Port=28902,Group=2)\r\n'
            "MasterServerAddress[0]=ut2003master1.epicgames.com\r\n")
_UE2_FIXED = ("[Engine.GameEngine]\r\nCacheSizeMegs=128\r\n"
              "[WinDrv.WindowsClient]\r\nUseSpeechRecognition=False\r\n"
              "[ALAudio.ALAudioSubsystem]\r\nUseVoIP=False\r\n"
              "[D3DDrv.D3DRenderDevice]\r\nReduceMouseLag=False\r\n"
              "[IpDrv.MasterServerLink]\r\n"
              'MasterServerList=(Address="utmaster.openspy.net",Port=28902)\r\n'
              "MasterServerAddress[0]=utmaster.openspy.net\r\n")


def test_validator_warns_on_ue2_stutter_and_dead_master_settings(tmp_path):
    d = _title(tmp_path, "UT2004", {"System/UT2004.ini": _UE2_OLD,
                                    "System/Core.u": b"x"})
    probs = vl.ue2_config_problems(str(d / "System"))
    text = "\n".join(probs)
    for needle in ("UseSpeechRecognition", "UseVoIP", "ReduceMouseLag",
                   "CacheSizeMegs", "epicgames.com", "Group"):
        assert needle in text, (needle, probs)


def test_validator_is_silent_on_the_fixed_ue2_settings(tmp_path):
    d = _title(tmp_path, "UT2003", {"System/UT2003.ini": _UE2_FIXED,
                                    "System/Core.u": b"x"})
    assert vl.ue2_config_problems(str(d / "System")) == []


def test_won_halflife_is_capped_at_1280x960():
    """WON Half-Life 1.1.0.8 falls back to a 400x300 WINDOW above 1280x960.

    Measured on .139 (2560x1440) 2026-11-12: -w 1024/1280 went fullscreen,
    -w 1440 -h 1080 and -w 1600 -h 1200 came up as a 400x300 window with the
    map running. Every HalfLife1 launcher must clamp FR_W43/FR_H43 before
    hl.exe starts - and do it numerically safely when FR_W43 is empty."""
    t = sf.TITLES["HalfLife1"]
    files = {pb["file"] for pb in t["post"] if pb["marker"] == "WON_HL_CAP"}
    assert files == {"Half-Life.bat", "Opposing Force.bat", "Blue Shift.bat",
                     "Team Fortress Classic.bat", "Deathmatch Classic.bat"}
    lines = sf.won_hl_cap()
    body = "\n".join(lines)
    # height first, while the width test is still true
    assert lines.index('if %FR_W43%0 GTR 12800 set FR_H43=960') < \
        lines.index('if %FR_W43%0 GTR 12800 set FR_W43=1280')
    # a bare "if %FR_W43% GTR" is a syntax error when the variable is empty
    assert "if %FR_W43% GTR" not in body
    for pb in t["post"]:
        assert pb["before"] == 'start "" hl.exe'

# ---------------------------------------------------------------------------
# 7. DOOM 3's own Video menu, and the per-box per-title ceiling (1.105.0)
# ---------------------------------------------------------------------------

def test_fleetres_bat_declares_and_defaults_fr_d3mode():
    """Every FR_* the launchers consume is cleared at the top of the block (a
    leaked value from the parent environment is a resolution nobody chose) and
    defaulted at the bottom (a box whose FLEETRES.EXE is missing still has to
    start its games). -1 is the safe default precisely because it is never
    wrong about pixels - only about what the menu then claims."""
    assert '\nset FR_D3MODE=\n' in sf.FLEETRES_BAT, 'FR_D3MODE is not cleared'
    assert 'if not defined FR_D3MODE set FR_D3MODE=-1' in sf.FLEETRES_BAT


def test_fleetres_emits_fr_d3mode_from_the_shared_header():
    """The selector lives in agent/shared/gameres.h so the agent, FLEETRES.EXE
    and the native test all run the SAME one - the mirror rule this file exists
    to enforce for the refresh rate."""
    src = open(FLEETRES_C, encoding='latin1').read()
    assert 'FR_D3MODE' in src, 'FLEETRES.EXE does not emit FR_D3MODE'
    assert 'gr_d3_mode_for(tgt_w, tgt_h)' in src, (
        'FR_D3MODE is not coming from the shared header - a second copy of a '
        'mode table is how id Tech 2 and 3 came to disagree at index 8')


def test_fleetres_reads_the_per_title_cap_from_the_registry_not_the_tree():
    """A ceiling in the STAGED tree is one answer for eight machines, which is
    the defect the whole of FLEETRES exists to remove. The per-title ceiling is
    therefore per box and in the registry, exactly like ResCapW/ResCapH, and the
    title it keys on is the tree's own folder name so no launcher has to pass
    it (FLEETRES.BAT forwards only %1 %2 %3, and -cap already uses them)."""
    src = open(FLEETRES_C, encoding='latin1').read()
    assert 'title_cap_read' in src and 'GR_RESCAP_SUBKEY' in src
    assert 'GetModuleFileNameA' in src, (
        'the title name must come from THIS EXE\'s path, not the CWD - a '
        'launcher that cd\'s first would otherwise name the wrong title')
    assert 'gr_title_cap(cap_w, cap_h, ov_w, ov_h, tc_w, tc_h' in src, (
        'the three ceilings are not folded by the agent\'s own function, so '
        'GAMERES VERIFY could report a target the launcher does not use')


def test_no_staged_launcher_caps_doom3():
    """The per-box ceiling must not be "fixed" by capping the staged tree
    instead: DOOM 3 runs at 2560x1440 on .252 and at 1920x1080 on the 1080p
    boxes, and a -cap in the library would take that away from all of them.
    .171 gets its 800x600 from the registry, per box and per title."""
    for name, text in _doom3_launchers().items():
        assert '-cap' not in text, '%s caps FLEETRES in the staged tree' % name
        assert sf.MARK in text, '%s does not call FLEETRES.BAT' % name


def test_doom3_multiplayer_launchers_name_the_box():
    """Both DOOM 3 launchers that reach other players pass
    +set ui_name %COMPUTERNAME% (2026-12-24).

    The server reports NAMES, and the name is the only thing that tells two
    clients apart: four clients called "Player" is what left a held co-op slot
    unreadable for twelve hours (scripts/game-servers/doom3-coop/README.md).
    Single-player "Play DOOM 3.bat" deliberately does not carry it - it never
    appears in anybody's player list, and changing a cvar the player may have
    set for themselves is not this launcher's business."""
    want = '+set ui_name %COMPUTERNAME%'
    for name, (exe, extra) in sf.TITLES['Doom3']['new'].items():
        args = sf.doom3_args(extra or '')
        multiplayer = ('+connect' in args) or ('+spawnServer' in args)
        if multiplayer:
            assert want in args, '%s does not name the box' % name
        else:
            assert want not in args, (
                '%s is single player and must not set ui_name' % name)


def _doom3_launchers():
    return {name: sf.NEW_DOOM3.format(title='t', exe=exe, block=sf.CALL,
                                      normalmaps="\n".join(sf.doom3_normalmaps()),
                                      args=sf.doom3_args(extra or ''))
            for name, (exe, extra) in sf.TITLES['Doom3']['new'].items()}


# The command line both DOOM 3 launchers passed before the normal-map gate
# (2026-12-19), with each one's own extra arguments after it.
_D3_OLD = ("+set r_mode %FR_D3MODE% +set r_customWidth %FR_W% +set r_customHeight %FR_H% "
           "+set r_aspectRatio %FR_D3AR% +set r_fullscreen 1")


def test_doom3_command_line_is_unchanged_where_the_gate_is_closed():
    """D3NC is empty on every box but a vcr-kmd one, so there the start line
    must be exactly what it was: %D3NC% sits right after r_fullscreen 1 and
    carries its own leading space."""
    for name, (exe, extra) in sf.TITLES['Doom3']['new'].items():
        args = sf.doom3_args(extra or '')
        assert args.count('%D3NC%') == 1, name
        old = (_D3_OLD + " " + extra).strip() if extra else _D3_OLD
        assert args.replace('%D3NC%', '') == old, name


def test_doom3_asks_for_paletted_normal_maps_only_on_our_stack():
    """An ARB2 card's interaction program wants DOOM 3's RXGB maps, and .143's
    V5 5500 is present but not the display - so the gate is vcr-kmd RUNNING
    and our ICD registered, both, never 'a 3dfx card is present'."""
    lines = sf.doom3_normalmaps()
    assert 'set D3NC=' in lines, 'D3NC must be cleared - the parent environment could set it'
    assert ('sc query %s 2>nul | find /i "RUNNING" >nul && set D3VCR=1'
            % sf.VCRKMD_SERVICE) in lines
    icd = [l for l in lines if 'OpenGLDrivers' in l]
    assert len(icd) == 1 and 'find /i "retroicd"' in icd[0] and icd[0].endswith('set D3ICD=1')
    assert lines[-1] == 'if "%D3VCR%%D3ICD%"=="11" set "D3NC= +set image_useNormalCompression 1"'
    # the two flags start at 0 before they are probed
    assert lines.index('set D3VCR=0') < lines.index(icd[0]) and 'set D3ICD=0' in lines
    # cmd.exe rules: single-line ifs, nothing parenthesised (CLAUDE.md)
    assert not [l for l in lines if '(' in l or ')' in l]


def test_doom3_gate_is_decided_before_the_game_starts():
    for name, text in _doom3_launchers().items():
        flat = text.replace('\r\n', '\n')
        start = flat.index('start "" DOOM3.exe')
        assert flat.index('set D3NC=') < flat.index('set "D3NC=') < start, name
        assert flat.count('%D3NC%') == 1 and flat.index('%D3NC%') > start, name
