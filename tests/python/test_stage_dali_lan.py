"""scripts/dosgames/stage_dali_lan.py - the Win9x box's real-DOS LAN launchers.

Proven 2026-10-01: the Win98 build VM in real DOS joined .123's DOSBox Descent
game through DALI. These tests pin what made that work and the traps around it.
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'dosgames'))

import stage_dali_lan as s  # noqa: E402
from stage_win9x_dos import RD_HOOK  # noqa: E402



def bats(title):
    t = s.TITLES[title]
    return {t['bat']: s.windows_bat(t), 'RDLAN.BAT': s.rdlan_bat(t)}


@pytest.mark.parametrize('title', sorted(s.TITLES))
def test_command_com_dialect(title):
    for name, data in bats(title).items():
        assert re.fullmatch(r'[A-Z0-9_]{1,8}\.BAT', name), name
        assert data.endswith(b'\r\n') and b'\n' not in data.replace(b'\r\n', b''), name
        for line in data.decode('ascii').split('\r\n'):
            assert len(line) <= 126, (name, line)
            assert '%~' not in line and 'cd /d' not in line.lower(), (name, line)
            assert 'start ""' not in line, (name, line)
            assert '(' not in line and ')' not in line, (name, line)
            if line.lower().startswith('rem'):
                assert not re.search(r'[<>|]', line), (name, line)


@pytest.mark.parametrize('title', sorted(s.TITLES))
def test_desktop_launcher_ends_with_cls_and_restarts_with_force(title):
    t = s.TITLES[title]
    lines = s.windows_bat(t).decode('ascii').split('\r\n')
    assert lines[-2] == 'cls'                      # a Win9x DOS box closes only when empty
    assert 'rundll32.exe shell32.dll,SHExitWindowsEx 6' in lines
    assert 'echo call C:\\GAMES\\%s\\RDLAN.BAT> C:\\RUNDOS\\NEXT.BAT' % t['dir'] in lines


@pytest.mark.parametrize('title', sorted(s.TITLES))
def test_real_dos_copy_is_never_the_source_tree(title):
    """The VM's GamesDir is C:\\Games: C:\\GAMES\\<title> would BE the source and
    xcopy refuses a self-copy - the real-DOS folder must be another name."""
    t = s.TITLES[title]
    assert t['dir'].upper() != title.upper()
    assert re.fullmatch(r'[A-Z0-9_]{1,8}', t['dir'])


def test_packet_drivers_each_get_their_own_vector():
    vecs = [v for _, v, _ in s.PKT_CANDIDATES]
    assert len(vecs) == len(set(vecs))             # PLAY.BAT's hard-won rule
    assert s.PKT_CANDIDATES[0][0] == '3C509.COM'    # .243's EtherLink III first
    # the VM's measured PCI card BEFORE any ISA guess: NE2000 at 0x300 loads on
    # a phantom in 86Box and DHCP then fails (measured 2026-10-01)
    assert s.PKT_CANDIDATES[1] == ('NE2000.COM', '0x61', '10 0xE000')
    guesses = [i for i, c in enumerate(s.PKT_CANDIDATES) if c[2].endswith(('0x300', '0x280'))]
    assert guesses and min(guesses) > 1


@pytest.mark.parametrize('title', sorted(s.TITLES))
def test_every_path_with_a_packet_driver_reboots(title):
    """A Crynwr packet driver cannot unload: once one loaded, the batch must
    end in WBOOT (never fall through into Windows). Only 'no card' may."""
    txt = s.rdlan_bat(s.TITLES[title]).decode('ascii')
    after_pkt = txt[txt.index(':pkt'):]
    assert 'goto done' not in after_pkt
    assert txt.index('DALI /u') < txt.index(':boot') < txt.index('WBOOT') < txt.index(':done')
    assert txt.index('IPXCHK > nul') < txt.index(':play')
    assert 'DALI %HOSTIP% 213' in txt
    # ASKIP writes HOSTIP.BAT itself: DOS line input ECHOES to stdout, so a
    # redirect captured the keystrokes into the batch (VM, 2026-10-01)
    ask = [l for l in txt.split('\r\n') if l.startswith('ASKIP ')]
    assert ask == ['ASKIP C:\\GAMES\\LANHOST.TXT C:\\RUNDOS\\HOSTIP.BAT'], ask


def test_rundos_hook_is_the_shared_one():
    assert s.title_files.__module__ == 'stage_dali_lan'
    t = sorted(s.TITLES)[0]
    assert s.title_files(t)['RDHOOK.TXT'] == RD_HOOK.encode('ascii')


def test_kit_matches_its_pinned_md5s():
    kit = s.KIT
    pinned = {}
    for line in open(os.path.join(kit, 'MD5SUMS.txt')):
        md5, name = line.split()
        pinned[name] = md5
    for f in s.KIT_FILES:
        data = open(os.path.join(kit, f), 'rb').read()
        assert hashlib.md5(data).hexdigest() == pinned[f], f


def test_launch_row_is_legal():
    for title in s.TITLES:
        row = s.launch_row(title)
        target, label, icon = row.split('\t')
        assert not re.search(r'[\\/:*?"<>|()]', label), label
        assert len(row.encode('ascii')) < 1023


def test_dos4gw_is_capped_before_each_descent_starts():
    """Descent 1 and 2 are bound to DOS/4GW 1.97, which GPFs at start on a
    128 MB box (.243; the P1 reset twice, the build VM at 128 MB showed
    'DOS/4GW Professional error (2001): exception 0Dh'). DOS16M=:32M fixed it
    in the VM (2026-10-01). It must be set before the game line, in both."""
    for name, t in s.TITLES.items():
        lines = [l.strip() for l in s.rdlan_bat(t).decode('ascii').replace('\r\n', '\n').split('\n')]
        assert 'set DOS16M=:32M' in lines, name
        assert lines.index('set DOS16M=:32M') < lines.index(t['game']), name


def test_wboot_flushes_dos_buffers_before_it_resets():
    """WBOOT ran straight after a program exited and warm-reset the P1 before
    DOS wrote its BUFFERS back: a check's output file vanished and a deleted
    batch came back (.243, 2026-10-04). Descent saves the pilot at quit, right
    before WBOOT. It must flush (INT 21h AH=0Dh) and settle before outp(0x64)."""
    src = open(os.path.join(REPO, 'scripts', 'dosgames', 'dali', 'wboot.c')).read()
    main = src[src.index('int main(void)'):]
    assert main.index('flush_and_settle();') < main.index('outp(0x64, 0xFE);')
    body = src[src.index('static void flush_and_settle(void)'):src.index('int main(void)')]
    assert 'r.h.ah = 0x0D;' in body and 'intdos(&r, &r);' in body
    assert 'volatile unsigned long far *tick' in body       # or the wait is optimised away


def test_sbchk_reports_the_sb16s_irq_and_dma():
    """SBCHK also prints the IRQ/DMA the SB16 is really using (mixer 80h/81h):
    on .243's ISA PnP SB16 that is whatever the BIOS or Windows assigned, and a
    game's own config (BLASTER, DESCENT.CFG) must match it. Only a DSP 4.x card
    has those registers. Exercised in DOSBox 0.74: sb16 I5 D1 H5 printed
    '80h=02h 81h=22h -> IRQ 5, DMA 1 5', I7 D3 H7 and I10 D0 H6 likewise;
    sbpro2 (3.02), sb2 (2.01) and no card printed no mixer line."""
    dali = os.path.join(REPO, 'scripts', 'dosgames', 'dali')
    src = open(os.path.join(dali, 'sbchk.c')).read()
    # Creative's SB16 mixer: 80h bits 0-3 = IRQ 2/5/7/10; 81h bit n = DMA n, bits 2 and 4 reserved
    assert 'irqs[4] = {2, 5, 7, 10};' in src
    assert 'dmas[8] = {0, 1, -1, 3, -1, 5, 6, 7};' in src
    main = src[src.index('int main(void)'):]
    assert main.index('if (dsp && (ver >> 8) >= 4)') < main.index('sb16_irq_dma(0x220);')
    # the shipped .COM is the build of this source, not the pre-mixer one
    assert b'SBCHK: mixer 80h=%02Xh 81h=%02Xh' in open(os.path.join(dali, 'SBCHK.COM'), 'rb').read()


WATCOM = os.environ.get('WATCOM', os.path.expanduser('~/development/toolchain-dos/watcom'))
WCL = os.path.join(WATCOM, 'binl64', 'wcl')


@pytest.mark.skipif(not os.path.exists(WCL), reason='Open Watcom not installed (toolchain-dos/watcom)')
def test_the_committed_sbchk_com_is_its_source(tmp_path):
    """SBCHK.COM is what `wcl -bt=com -mt -os` makes of sbchk.c, byte for byte -
    so a source edit cannot ship with a stale binary, or the reverse."""
    dali = os.path.join(REPO, 'scripts', 'dosgames', 'dali')
    shutil.copy(os.path.join(dali, 'sbchk.c'), str(tmp_path / 'sbchk.c'))
    env = dict(os.environ, WATCOM=WATCOM, INCLUDE=os.path.join(WATCOM, 'h'),
               PATH=os.path.join(WATCOM, 'binl64') + os.pathsep + os.environ.get('PATH', ''))
    subprocess.run([WCL, '-q', '-bt=com', '-mt', '-os', '-fe=SBCHK.COM', 'sbchk.c'],
                   cwd=str(tmp_path), env=env, check=True, capture_output=True)
    assert (tmp_path / 'SBCHK.COM').read_bytes() == open(os.path.join(dali, 'SBCHK.COM'), 'rb').read()


@pytest.mark.skipif(not shutil.which('dosbox'), reason='dosbox not installed')
@pytest.mark.parametrize('sb,want_el,want_mixer', [
    ('sbtype=sb16\nirq=5\ndma=1\nhdma=5', '0', 'SBCHK: mixer 80h=02h 81h=22h -> IRQ 5, DMA 1 5'),
    ('sbtype=sb16\nirq=10\ndma=0\nhdma=6', '0', 'SBCHK: mixer 80h=08h 81h=41h -> IRQ 10, DMA 0 6'),
    ('sbtype=sbpro2\nirq=7\ndma=1', '0', None),        # DSP 3.02 has no 80h/81h: no line
    ('sbtype=none', '1', None),
], ids=['sb16-I5-D1-H5', 'sb16-I10-D0-H6', 'sbpro2', 'no-card'])
def test_sbchk_in_dosbox(tmp_path, sb, want_el, want_mixer):
    c = tmp_path / 'c'
    c.mkdir()
    shutil.copy(os.path.join(REPO, 'scripts', 'dosgames', 'dali', 'SBCHK.COM'), str(c / 'SBCHK.COM'))
    # one file per outcome: COMMAND.COM opens an IF's redirect even when it is false
    (c / 'T.BAT').write_bytes(b'@echo off\r\nSBCHK > OUT.TXT\r\nif errorlevel 1 echo y > E1.TXT\r\n'
                              b'if not errorlevel 1 echo y > E0.TXT\r\n')
    conf = tmp_path / 'd.conf'
    conf.write_text('[sdl]\noutput=surface\n[dosbox]\nmemsize=16\n[cpu]\ncycles=max\n[mixer]\n'
                    'nosound=true\n[sblaster]\nsbbase=220\n%s\n[autoexec]\nMOUNT C "%s"\nC:\n'
                    'call T.BAT\nexit\n' % (sb, c))
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', HOME=str(tmp_path))
    subprocess.run(['timeout', '-s', 'KILL', '60', 'dosbox', '-conf', str(conf), '-userconf-skip'],
                   env=env, capture_output=True)
    out = (c / 'OUT.TXT').read_bytes().decode('ascii').replace('\r\n', '\n')
    el = '1' if (c / 'E1.TXT').exists() and (c / 'E1.TXT').stat().st_size else \
         '0' if (c / 'E0.TXT').exists() and (c / 'E0.TXT').stat().st_size else '?'
    assert el == want_el, out
    assert [l for l in out.split('\n') if 'mixer' in l] == ([want_mixer] if want_mixer else []), out
