#!/usr/bin/env bash
# Write the network boot menus (see "The boot menu" in README.md):
#   menu/menu.ipxe   Legacy BIOS mode, reached through ubuntu/undionly.kpxe
#   grub/grub.cfg    UEFI mode, reached through ubuntu/bootx64.efi
#
#   bash scripts/pxe/make-boot-menu.sh            # needs make-ubuntu-source.sh run once
#
# An image that is not staged is left out of the menu. With no key pressed, both menus
# start the PC's own disk: the menu also shows when a half-installed PC reboots.
set -euo pipefail
ROOT=${PXE_ROOT:-/srv/retro-pxe}; TFTP=$ROOT/tftp
SERVER=${SERVER_IP:-192.168.1.132}; PORT=${HTTP_PORT:-8069}; H=http://$SERVER:$PORT
MEDIA=${MEDIA:-/mnt/retro-share/Files/Utility/Boot Media}; WAIT=${MENU_SECONDS:-60}
mkdir -p "$TFTP/menu" "$TFTP/grub"

stage() {   # stage ISO-GLOB ISO-DIR DEST PROBE-FILE
  [ -f "$TFTP/$3/$4" ] && return 0
  local iso; iso=$(ls "$MEDIA"/$1 2>/dev/null | sort -V | tail -1); [ -n "$iso" ] || return 0
  echo "== staging $(basename "$iso")"; mkdir -p "$TFTP/$3"
  xorriso -osirrox on -indev "$iso" -extract "/$2" "$TFTP/$3/$2" >/dev/null 2>&1
  chmod -R u+w,a+rX "$TFTP/$3"
}
stage 'systemrescue-*.iso' sysresccd sysrescue sysresccd/boot/x86_64/vmlinuz
stage 'clonezilla-live-*.iso' live clonezilla live/vmlinuz
have() { [ -f "$TFTP/$1" ]; }

ubuntu=$(cd "$TFTP/ubuntu" && ls ubuntu-*-desktop-amd64.iso | sort -V | tail -1)
rel=$(sed -E 's/^ubuntu-([0-9.]+)-.*/\1/' <<<"$ubuntu")
# The ISO is saved in the initramfs, which may use half the RAM by default: too little
# below 16 GB (a 14 GB VM stopped at 95%, 2026-12-28).
U="ip=dhcp url=$H/ubuntu/$ubuntu cloud-config-url=/dev/null initramfs_options=size=90%"
# Low memory: read the unpacked image from the NAS instead of holding it in RAM
# (stage-ubuntu-share.py). casper has no option for the mount options; the kernel hands an
# unknown NAME=value to init as an environment variable, and casper reads NFSOPTS from it.
# vers=2.0 because the NAS refuses anything newer. fsck.mode=skip: no 6 GB re-read at boot.
NAS=${NAS:-192.168.1.122}; LOW=Files/OS/ubuntu-$rel-PXE
UL="ip=dhcp netboot=cifs nfsroot=//$NAS/files/$LOW NFSOPTS=-oguest,vers=2.0,ro fsck.mode=skip cloud-config-url=/dev/null"
lowmem() { [ -f "$TFTP/ubuntu/.share-$rel.verified" ]; }
SR="archisobasedir=sysresccd archiso_http_srv=$H/sysrescue/ ip=dhcp iomem=relaxed"
CZ="boot=live union=overlay username=user config components quiet noswap edd=on fetch=$H/clonezilla/live/filesystem.squashfs"

ipxe=$TFTP/menu/menu.ipxe.tmp; grub=$TFTP/grub/grub.cfg.tmp
{
cat <<G
#!ipxe
# Written by retro-agent/scripts/pxe/make-boot-menu.sh - edit there.
:menu
set x64 0
cpuid --ext 29 && set x64 1 ||
menu Network boot - \${manufacturer} \${product} - \${net0/mac}
item disk          This PC's own disk (starts by itself if you do nothing)
item --gap --      Linux
iseq \${x64} 1 && item ubuntu Ubuntu $rel Desktop - try or install (asks before touching the disk) ||
iseq \${x64} 1 && item ubuntusafe Ubuntu $rel Desktop - safe graphics (if the screen goes black) ||
G
lowmem && echo "iseq \${x64} 1 && item ubuntulow Ubuntu $rel Desktop - low memory (under 10 GB of RAM) ||"
if have sysrescue/sysresccd/boot/x86_64/vmlinuz || have clonezilla/live/vmlinuz; then echo 'item --gap --      Tools'; fi
have sysrescue/sysresccd/boot/x86_64/vmlinuz && echo 'iseq ${x64} 1 && item sysrescue SystemRescue - repair, partition, recover files ||'
have clonezilla/live/vmlinuz && echo 'iseq ${x64} 1 && item clonezilla Clonezilla - copy or restore whole disks ||'
have clonezilla/live/mt86+x64.mbr && echo 'iseq ${x64} 1 && item memtest Memory test (Memtest86+) - finds bad RAM, runs until you stop it ||'
if have win7/boot.ipxe || have startrom.n12; then echo 'item --gap --      Windows'; fi
have win7/boot.ipxe && echo 'item win7 Windows 7 Setup'
have startrom.n12 && echo 'item xp Windows XP - ERASES THE WHOLE DISK (asks once, then restarts)'
cat <<G
item --gap --      Other
item shell         iPXE command line
item reboot        Restart
choose --default disk --timeout $((WAIT*1000)) pick || goto menu
goto \${pick}

:disk
echo Starting this PC's own disk...
sanboot --no-describe --drive 0x80 ||
echo Nothing on the first disk could be started.
prompt --timeout 5000 ||
goto menu
:ubuntusafe
set extra nomodeset
:ubuntu
kernel $H/ubuntu/vmlinuz initrd=initrd $U \${extra} --- || goto fail
initrd --name initrd $H/ubuntu/initrd || goto fail
boot || goto fail
:ubuntulow
kernel $H/ubuntu/vmlinuz initrd=initrd $UL --- || goto fail
initrd --name initrd $H/ubuntu/initrd || goto fail
boot || goto fail
:sysrescue
kernel $H/sysrescue/sysresccd/boot/x86_64/vmlinuz initrd=initrd $SR || goto fail
initrd --name initrd $H/sysrescue/sysresccd/boot/x86_64/sysresccd.img || goto fail
boot || goto fail
:clonezilla
kernel $H/clonezilla/live/vmlinuz initrd=initrd $CZ || goto fail
initrd --name initrd $H/clonezilla/live/initrd.img || goto fail
boot || goto fail
:memtest
kernel $H/clonezilla/live/mt86+x64.mbr || goto fail
boot || goto fail
:win7
chain $H/win7/boot.ipxe || goto fail
:xp
menu Windows XP: this ERASES THE WHOLE DISK of \${manufacturer} \${product}
item no  No, go back
item yes Yes, erase the disk and install Windows XP with no more questions
choose --default no --timeout 30000 sure || goto menu
iseq \${sure} yes || goto menu
# Not chained: XP Setup only works from the PC's own boot ROM (ChosenInstalls).
chain $H/choose/xp || goto fail
:reboot
reboot
:shell
shell
goto menu
:fail
imgfree
set extra
prompt That did not start. Press any key for the menu. ||
goto menu
G
} > "$ipxe"

entry() {   # entry TITLE KERNEL INITRD ARGS
  printf 'menuentry "%s" {\n    set gfxpayload=keep\n    echo "Loading, this can take a minute..."\n    linux %s %s\n    initrd %s\n}\n' "$1" "$2" "$4" "$3"
}
{
cat <<G
# Written by retro-agent/scripts/pxe/make-boot-menu.sh - edit there.
set timeout=$WAIT
set default=0
set root=(http,$SERVER:$PORT)
menuentry "This PC's own disk (starts by itself if you do nothing)" {
    # Back to the firmware, which goes on to its next boot entry. Do not chainload the
    # disk's loader: shim started that way cannot open its own disk (OVMF, 2026-12-28).
    echo "Going back to this PC's firmware. If it tries more network boots first, wait."
    exit 1
}
G
entry "Ubuntu $rel Desktop - try or install (asks before touching the disk)" /ubuntu/vmlinuz /ubuntu/initrd "$U ---"
entry "Ubuntu $rel Desktop - safe graphics (if the screen goes black)" /ubuntu/vmlinuz /ubuntu/initrd "nomodeset $U ---"
lowmem && entry "Ubuntu $rel Desktop - low memory (under 10 GB of RAM)" /ubuntu/vmlinuz /ubuntu/initrd "$UL ---"
# These two kernels are not signed with a key Ubuntu's shim trusts.
have sysrescue/sysresccd/boot/x86_64/vmlinuz && entry "SystemRescue (needs Secure Boot off)" \
  /sysrescue/sysresccd/boot/x86_64/vmlinuz /sysrescue/sysresccd/boot/x86_64/sysresccd.img "$SR"
have clonezilla/live/vmlinuz && entry "Clonezilla (needs Secure Boot off)" /clonezilla/live/vmlinuz /clonezilla/live/initrd.img "$CZ"
have clonezilla/live/mt86+x64.efi && printf 'menuentry "Memory test (Memtest86+, needs Secure Boot off)" {\n    chainloader /clonezilla/live/mt86+x64.efi\n}\n'
echo 'menuentry "UEFI firmware settings" { fwsetup }'
echo 'menuentry "Restart" { reboot }'
} > "$grub"
mv "$ipxe" "$TFTP/menu/menu.ipxe"; mv "$grub" "$TFTP/grub/grub.cfg"
chmod a+r "$TFTP/menu/menu.ipxe" "$TFTP/grub/grub.cfg"
if command -v grub-script-check >/dev/null; then grub-script-check "$TFTP/grub/grub.cfg"; fi
echo "== menus written"; grep -cE '^menuentry' "$TFTP/grub/grub.cfg"; grep -oE 'item [a-z0-9]+' "$TFTP/menu/menu.ipxe" | sort -u
