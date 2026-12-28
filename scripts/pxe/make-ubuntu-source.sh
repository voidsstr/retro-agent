#!/usr/bin/env bash
# Build the Ubuntu Desktop network boot for modern PCs (see "Ubuntu for UEFI machines" in README.md).
#
#   bash scripts/pxe/make-ubuntu-source.sh [ISO]
#
# Boot chain, every EFI binary signed, so Secure Boot can stay on:
#   shim (ubuntu/bootx64.efi) -> ubuntu/grubx64.efi -> grub/grub.cfg          TFTP
#   -> ubuntu/vmlinuz + initrd -> casper downloads the ISO into RAM -> desktop  HTTP :8069
# Legacy BIOS mode:
#   iPXE (ubuntu/undionly.kpxe, embedded script) -> menu/menu.ipxe -> same kernel, HTTP
# Nothing touches a disk until someone clicks through the installer.
set -euo pipefail
ISO=${1:-/mnt/retro-share/Files/OS/ubuntu-26.04-desktop-amd64.iso}
ROOT=${PXE_ROOT:-/srv/retro-pxe}; TFTP=$ROOT/tftp; STAGE=$ROOT/ubuntu-stage
SERVER=${SERVER_IP:-192.168.1.132}; PORT=${HTTP_PORT:-8069}
NETBOOT_REL=${NETBOOT_REL:-26.04.1}         # release whose signed shim/GRUB we take
KEYRING=/usr/share/keyrings/ubuntu-archive-keyring.gpg
name=$(basename "$ISO"); rel=$(sed -E 's/^ubuntu-([0-9.]+)-.*/\1/' <<<"$name")
mkdir -p "$STAGE" "$TFTP/ubuntu" "$TFTP/grub"

signed_sums() {   # signed_sums RELEASE -> path of a SHA256SUMS whose signature we checked
  local f="$STAGE/SHA256SUMS-$1"
  curl -sfL "https://releases.ubuntu.com/$1/SHA256SUMS" -o "$f"
  curl -sfL "https://releases.ubuntu.com/$1/SHA256SUMS.gpg" -o "$f.gpg"
  gpgv --keyring "$KEYRING" "$f.gpg" "$f" 2>/dev/null || { echo "BAD SIGNATURE on $f" >&2; return 1; }
  echo "$f"
}

echo "== ISO: $ISO"
sums=$(signed_sums "$rel"); want=$(awk -v n="*$name" '$2==n{print $1}' "$sums")
[ -n "$want" ] || { echo "$name is not in Ubuntu's checksum list" >&2; exit 1; }
if [ "$(cat "$TFTP/ubuntu/.iso.sha256" 2>/dev/null)" != "$want" ] || [ ! -f "$TFTP/ubuntu/$name" ]; then
  [ -f "$TFTP/ubuntu/$name" ] || cp "$ISO" "$TFTP/ubuntu/$name"
  echo "$want  $TFTP/ubuntu/$name" | sha256sum -c - || { rm -f "$TFTP/ubuntu/$name"; exit 1; }
  echo "$want" > "$TFTP/ubuntu/.iso.sha256"
fi

echo "== kernel + initrd (must come from the same ISO)"
rm -rf "$STAGE/casper"; mkdir -p "$STAGE/casper"
xorriso -osirrox on -indev "$TFTP/ubuntu/$name" -extract /casper/vmlinuz "$STAGE/casper/vmlinuz" \
        -extract /casper/initrd "$STAGE/casper/initrd" 2>/dev/null
install -m 0644 "$STAGE/casper/vmlinuz" "$STAGE/casper/initrd" "$TFTP/ubuntu/"

echo "== signed shim + GRUB"
tgz=ubuntu-$NETBOOT_REL-netboot-amd64.tar.gz
[ -f "$STAGE/$tgz" ] || curl -sfL "https://releases.ubuntu.com/$NETBOOT_REL/$tgz" -o "$STAGE/$tgz"
rm -rf "$STAGE/netboot"; mkdir -p "$STAGE/netboot"; tar xzf "$STAGE/$tgz" -C "$STAGE/netboot"
for f in bootx64.efi grubx64.efi; do
  if command -v sbverify >/dev/null; then sbverify --list "$STAGE/netboot/amd64/$f" | grep -q 'subject:' ||
    { echo "$f is not signed" >&2; exit 1; }; fi
  install -m 0644 "$STAGE/netboot/amd64/$f" "$TFTP/ubuntu/$f"
done

echo "== iPXE for Legacy BIOS mode"
B=$STAGE/ipxe-build; TAG=${IPXE_TAG:-v2.0.0}
cat > "$STAGE/embed.ipxe" <<G
#!ipxe
:retry
dhcp || goto retry
chain http://$SERVER:$PORT/menu/menu.ipxe || shell
G
if [ ! -d "$B" ]; then
  if [ -d "$ROOT/win7-stage/build/ipxe" ]; then git clone -q "$ROOT/win7-stage/build/ipxe" "$B"
  else git clone -q https://github.com/ipxe/ipxe.git "$B"; fi
fi
( cd "$B" && git checkout -q "$TAG" && cd src &&
  make -j"$(nproc)" bin/undionly.kpxe EMBED="$STAGE/embed.ipxe" > "$STAGE/ipxe-make.log" 2>&1 ) ||
  { tail -20 "$STAGE/ipxe-make.log" >&2; exit 1; }
install -m 0644 "$B/src/bin/undionly.kpxe" "$TFTP/ubuntu/undionly.kpxe"
rm -f "$TFTP/ubuntu/boot.ipxe"
chmod -R a+rX "$TFTP/ubuntu" "$TFTP/grub"
bash "$(dirname "$0")/make-boot-menu.sh"
echo "== done"; ls -la "$TFTP/ubuntu" "$TFTP/grub"
