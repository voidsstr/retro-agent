#!/usr/bin/env python3
"""Every PC gets the boot menu; the disk-wiping XP install only when chosen.

Read from the SHIPPED pxe_config.json, because the mistake that matters is a
config edit: startrom.n12 as the default wipes any PC that network-boots (it
took the user's new PC on 2026-12-28). Also pins that the menu does not arm the
boot hold while XP does, that a choice is used once, and the automatic reload.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PXE = os.path.join(HERE, os.pardir, 'scripts', 'pxe')
spec = importlib.util.spec_from_file_location('pxe_server', os.path.join(PXE, 'pxe_server.py'))
pxe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pxe)
pxe.LOGFILE = None
UBUNTU, XP = 'ubuntu/bootx64.efi', 'startrom.n12'
MENU, MAC = 'ubuntu/undionly.kpxe', '02:00:00:00:00:01'


class Req:
    def __init__(self, arch, mac='02:00:00:00:00:01'):
        self.mac, self.arch = mac, arch


def choice_checks(cfg, tmp):
    path = os.path.join(tmp, 'chosen.json')
    hold = pxe.BootHold(os.path.join(tmp, 'state.json'), 21600, 900, ['02:00:00:00:00:bb'])
    cfg = {**cfg, '_chosen': pxe.ChosenInstalls(path), '_hold': hold, 'tftp_root': tmp}
    pick, web = pxe.ProxyDHCP(cfg, 67).bootfile, pxe.HTTPServer(cfg)
    out = []
    pxe.mac_for_ip = lambda ip: MAC
    hold.arm(MAC)
    script = web.choose_xp('192.0.2.1') or ''
    out.append(('choosing XP answers with an iPXE script that restarts',
                script.startswith('#!ipxe') and 'reboot' in script))
    out.append(('  and that PC gets XP next', pick(Req(0)) == XP and not hold.held(MAC)))
    out.append(('  but not in UEFI mode', pick(Req(7)) == UBUNTU))
    out.append(('  and no other PC does', pick(Req(0, '02:00:00:00:00:02')) == MENU))
    pxe.ChosenInstalls(path).clear(MAC)          # another process, same file
    out.append(('a used choice goes back to the menu', pick(Req(0)) == MENU))
    cfg['_chosen'].choose(MAC, -1)
    out.append(('an expired choice is ignored', pick(Req(0)) == MENU))
    pxe.mac_for_ip = lambda ip: '02:00:00:00:00:bb'
    out.append(('a never_offer PC cannot choose XP', web.choose_xp('192.0.2.1') is None))
    pxe.mac_for_ip = lambda ip: None
    out.append(('an unknown PC cannot either', web.choose_xp('192.0.2.1') is None))
    return out


def reload_checks(tmp):
    repo = os.path.join(tmp, 'repo')
    os.mkdir(repo)
    for name in ('pxe_server.py', 'binl.py', 'pxe_rogue.py', 'pxe_config.json'):
        shutil.copy(os.path.join(PXE, name), repo)

    def git(*args):
        subprocess.run(['git', '-C', repo, '-c', 'user.name=t', '-c', 'user.email=t@localhost',
                        '-c', 'core.hooksPath=/dev/null', *args], check=True, capture_output=True)
    git('init', '-q')
    git('add', '.')
    git('commit', '-qm', 'a')
    conf, code = os.path.join(repo, 'pxe_config.json'), os.path.join(repo, 'pxe_server.py')
    fresh = lambda: pxe.SelfReload(conf, here=repo)
    append = lambda path, text: open(path, 'a').write(text)
    r = fresh()
    out = [('no change, no reload', not r.ready())]
    append(conf, '\n')
    out.append(('a config change reloads', r.ready()))
    r = fresh()
    append(conf, '}')
    out.append(('a broken config is refused', not r.ready() and r.refused is not None))
    git('checkout', '-q', '--', '.')
    r = fresh()
    append(code, '# x\n')
    out.append(('uncommitted code waits', not r.ready() and r.refused is None))
    git('commit', '-qam', 'b')
    out.append(('committed code reloads', r.ready()))
    append(code, 'syntax error here\n')
    git('commit', '-qam', 'c')
    out.append(('committed code that cannot start is refused', not r.ready()))
    with pxe.busy():
        out.append(('a running transfer blocks a reload', pxe.busy.idle_for() == 0))
    return out


def main():
    with open(os.path.join(PXE, 'pxe_config.json'), encoding='ascii') as fh:
        cfg = json.load(fh)
    pick = pxe.ProxyDHCP(cfg, 67).bootfile
    arming = pxe.servable_bootfiles(cfg)
    checks = [
        ('UEFI x64 (arch 7) gets Ubuntu', pick(Req(7)) == UBUNTU),
        ('UEFI x64 (arch 9) gets Ubuntu', pick(Req(9)) == UBUNTU),
        ('BIOS (arch 0) gets the menu, not XP', pick(Req(0)) == MENU),
        ('the menu does not arm the hold', MENU not in arming),
        ('XP download arms the hold', XP in arming),
        ('Ubuntu download does not arm the hold', UBUNTU not in arming),
        ('without the exemption it would arm',
         UBUNTU in pxe.servable_bootfiles({**cfg, 'no_hold_bootfiles': []})),
        ('a per-MAC override still wins on UEFI',
         pxe.ProxyDHCP({**cfg, 'bootfile_by_mac': {'02:00:00:00:00:01': 'x'}}, 67).bootfile(Req(7)) == 'x'),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        checks += choice_checks(cfg, tmp) + reload_checks(tmp)
    for name, ok in checks:
        print(('  PASS  ' if ok else '  FAIL  ') + name)
    return 0 if all(ok for _, ok in checks) else 1


def test_ubuntu_uefi():
    assert main() == 0


if __name__ == '__main__':
    sys.exit(main())
