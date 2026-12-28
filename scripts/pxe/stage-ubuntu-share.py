#!/usr/bin/env python3
"""Unpack the Ubuntu Desktop ISO onto the NAS, for PCs with too little RAM to hold it.

    python3 scripts/pxe/stage-ubuntu-share.py [ISO]     # then: bash scripts/pxe/make-boot-menu.sh

The menu's normal Ubuntu entry downloads the whole 6.1 GB ISO into RAM. The low-memory
entry instead mounts Files/OS/ubuntu-<release>-PXE as guest over SMB (casper, netboot=cifs)
and reads from it while running. Use the ISO the served kernel came from: the kernel and
the modules in the squashfs must match. Leave nothing out: without EFI/ the installer
stops with "Something went wrong" (snapd looks for the shim there). Every file is checked against the ISO's md5sum.txt,
read back through /mnt/retro-share.
"""
import glob
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir, 'fleet'))
import sharewrite                                             # noqa: E402

MNT = '/mnt/retro-share'
TFTP = '/srv/retro-pxe/tftp/ubuntu'


def upload(iso, dest):
    with tempfile.TemporaryDirectory(dir='/srv/retro-pxe') as tmp:
        print(f'unpacking {iso}', flush=True)
        subprocess.run(['xorriso', '-osirrox', 'on', '-indev', iso, '-extract', '/', tmp],
                       check=True, capture_output=True)
        subprocess.run(['chmod', '-R', 'u+w', tmp], check=True)
        for base, dirs, files in os.walk(tmp):          # SMB has no symlinks
            for name in dirs + files:
                if os.path.islink(os.path.join(base, name)):
                    os.unlink(os.path.join(base, name))
        print(f'uploading to {dest} (about 5 minutes)', flush=True)
        back = dest.replace('/', '\\')
        with sharewrite.Auth() as auth:
            # No check=True: mkdir "fails" when a stopped upload is resumed. verify() decides.
            subprocess.run(['smbclient', sharewrite.SERVER, '-A', auth, '-t', '600', '-c',
                            f'mkdir "{back}"; cd "{back}"; lcd "{tmp}"; '
                            'recurse ON; prompt OFF; mput *; mput .disk'],
                           capture_output=True, text=True)


def verify(dest):
    """Names of wrong or missing files; None when there is no copy at all."""
    want = {}
    try:
        with open(f'{MNT}/{dest}/md5sum.txt', encoding='utf-8') as fh:
            for line in fh:
                digest, name = line.split(None, 1)
                name = name.strip()[2:]
                want[name] = digest
    except OSError:
        return None
    print(f'checking {len(want)} files', flush=True)

    def good(name):
        path = f'{MNT}/{dest}/{name}'
        return os.path.isfile(path) and sharewrite.md5_of(path) == want[name]
    bad = [n for n in want if not good(n)]
    print(f'{len(want) - len(bad)} good, {len(bad)} bad {bad[:5] or ""}', flush=True)
    return bad if want else None


def main():
    isos = sys.argv[1:2] or sorted(glob.glob(f'{TFTP}/ubuntu-*-desktop-amd64.iso'))
    if not isos:
        sys.exit('no ISO: run make-ubuntu-source.sh first')
    iso = isos[-1]
    rel = re.search(r'ubuntu-([\d.]+)-desktop', os.path.basename(iso)).group(1)
    dest = f'Files/OS/ubuntu-{rel}-PXE'
    # make-boot-menu.sh offers the entry only while this marker exists.
    marker = f'{TFTP}/.share-{rel}.verified'
    if os.path.exists(marker):
        os.unlink(marker)
    if verify(dest) != []:
        upload(iso, dest)
        if verify(dest) != []:
            return 1
    open(marker, 'w').close()
    print('verified; now run: bash scripts/pxe/make-boot-menu.sh')
    return 0


if __name__ == '__main__':
    sys.exit(main())
