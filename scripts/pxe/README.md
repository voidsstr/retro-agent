# Retro fleet PXE server (proxyDHCP + TFTP)

Network-boot installer host for the fleet. Serves a **Windows XP SP3
network install** (RIS-style: `startrom.n12` -> `ntldr`/setupldr -> `winnt.sif` ->
SMB source), so a machine with no optical drive can be installed over the LAN.

**Every PC first gets a boot menu**: own disk, Ubuntu, rescue tools, Windows 7, Windows XP
(see "The boot menu" below). The XP install wipes the disk without asking, so a PC gets it
only when it is picked there or released with `--release <mac>`.

```
target PC  --DHCP DISCOVER(PXEClient)-->  router DHCP  (gives the IP)
                                     \->  .132         (gives next-server + boot file)
target PC  --TFTP-->  startrom.n12, ntldr, ntdetect.com, winnt.sif
target PC  --TFTP-->  \Files\OS\XPSP3-PXE\i386\txtsetup.sif       (see below)
target PC  --SMB1-->  \\192.168.1.122\files\Files\OS\XPSP3-PXE   (the CD contents)
```

## Every failure mode, symptom-first

[`docs/pxe-failure-catalogue.md`](../../docs/pxe-failure-catalogue.md) is the reference:
the five stages of an install, how to read this server's log, and every failure hit on real
hardware with its root cause and fix - PXE-E77, "txtsetup.sif is corrupt", the four distinct
causes of STOP 0x7B, driver installs that fail with code 39 / error 1078 / error 1168,
`ERROR_NOT_ENOUGH_QUOTA`, and the NTFS dirty bit.

Start there when something breaks. The short version of its diagnostic order:

1. read the screen
2. `--list-holds`  (most "the server is broken" reports are the hold working)
3. `ping 192.168.1.122`  (a dead NAS looks like corrupt media)
4. `setupapi.log` on the target, for anything driver-shaped
5. pull the disk and read the SYSTEM hive, for anything boot-shaped

## Check it before you walk to the machine

```bash
sudo python3 scripts/pxe/pxe_selftest.py      # or --tftp-only, no root needed
```

It performs the same two exchanges a boot ROM does and checks the fields that
decide whether the target boots. Worth running first every time, because **every
failure in this path is silent from the client end** - the machine prints
"DHCP." then "TFTP." and stops, naming nothing. Last full run: 13/13.

## Where it runs

**It runs on the Linux fleet host, 192.168.1.132.** The 2026-08-24 cutover
paused whitebeast, and this is the one tool that installs an OS on a machine
whose optical drive is dead, so it moved with everything else.

- service: **`retro-pxe.service`** - a SYSTEM unit, and it has to be: 67, 69 and
  4011 are privileged ports and a `--user` manager cannot bind them. It still
  does not run as root. `CAP_NET_BIND_SERVICE` is the only capability granted,
  `NoNewPrivileges=true`, and `ProtectSystem=strict` leaves `/srv/retro-pxe` as
  the single writable path.
- runtime dir: `/srv/retro-pxe/` (TFTP root + log). The boot binaries come off
  the XP CD and are deliberately **not** in git - `/srv` also keeps them out of
  the repo tree.
- log: `/srv/retro-pxe/pxe_server.log` - every OFFER and every TFTP GET.
- payload: `bash scripts/pxe/make-xp-source.sh`
- firewall: nothing to do here (ufw inactive, INPUT ACCEPT). On the Windows host
  it needed `setup-firewall.ps1`.

`server_ip` defaults to **`auto`** and is resolved at startup, rather than
hardcoded. A stale fleet address has caught this setup before and it fails
silently: the client is handed a next-server it cannot reach and just waits.

### The Windows host is still supported

`install-task.ps1`, `setup-firewall.ps1` and `make-xp-source.ps1` still work,
and the defaults follow the platform (`C:\development\pxe` there,
`/srv/retro-pxe` here), so the same `pxe_config.json` is correct on both. Do not
run BOTH at once on the same LAN - see "Failing over to another host" below;
since 2026-09-25 the server detects a second responder and the Windows copy
yields to it.

## proxyDHCP, not DHCP

`pxe_server.py` never hands out IP addresses. It answers only packets carrying
vendor class `PXEClient`, with `yiaddr = 0.0.0.0`, `siaddr = <this host>`, the
boot file name, and PXE option 43 (discovery control 0x07). The LAN's real DHCP
server keeps doing addressing, so this is safe to leave running.

## The product key lives in Key Vault, not in this repo

The XP media is RETAIL (`I386\SETUPP.INI` reads `Pid=76487000`; the trailing
`000` is the retail channel), so an unattended install needs a product key and
`FullUnattended` stops dead without one.

The key is in **`nsc-secrets-kv`** as **`fleet-winxp-pro-sp3-product-key`** -
the same vault and the same `fleet-*` naming `install/recover-credentials.sh`
uses for everything else, so a host rebuild recovers it with the rest.

```bash
PRODUCT_KEY="$(az keyvault secret show --vault-name nsc-secrets-kv \
    --name fleet-winxp-pro-sp3-product-key --query value -o tsv)" \
    WIPE=1 bash scripts/pxe/make-xp-source.sh
```

Never write the key into `pxe_config.json`, the template, or a commit. It is
passed in at build time and lands only in the generated `winnt.sif`.

**And know what that means: `winnt.sif` is served over TFTP with no
authentication.** Anyone on the fleet LAN can fetch it and read the key. That is
an accepted trade on an isolated LAN, but it is a real exposure and it is the
reason the key is not baked into the payload permanently - rebuild without
`PRODUCT_KEY` when you are done imaging and the file goes back to
`ProvideDefault` with no key in it.

### Failing over to another host

Everything needed is either in git or in Key Vault, so a rebuild is:

1. `git clone` this repo; the PXE server, builder, unit and self-test come with it.
2. Mount the NAS at `/mnt/retro-share` (the fstab entry uses
   `credentials=/etc/cifs-retro-share.creds`, `vers=2.0`, `nofail`,
   `x-systemd.automount`).
3. `apt-get install cabextract` - the boot files are CABs, not SZDD.
4. Pull the key from the vault and run `make-xp-source.sh` as above.
5. `sudo cp scripts/pxe/retro-pxe.service /etc/systemd/system/ && sudo systemctl enable --now retro-pxe`
6. `sudo python3 scripts/pxe/pxe_selftest.py` - 13/13 before you trust it.

Nothing is pinned to this machine: `server_ip` is `auto`, and the TFTP payload
is rebuilt from the NAS rather than copied. The one thing NOT recoverable from
the vault is the XP media itself, which lives on the NAS at
`Files/OS/XPSP3-PXE`.

**Do not run two PXE hosts on one LAN, and this is now checked, not just
said.** Two proxyDHCP servers answering one DISCOVER is a race. Worse, whenever
this one HOLDS a machine the other one simply boots it. On 2026-09-25 a stale
copy still scheduled on whitebeast (`RetroPXE` task) turned three finished XP
installs on a Dell into "txtsetup.sif is corrupt or missing, status 21".
`pxe_server.py` now probes the /24 for another responder at startup and every
10 minutes (`rogue_check_seconds`) and logs a banner when one appears. A copy
with no `/proc/net/arp`, i.e. the Windows failover host, refuses to start beside
another server unless `"allow_second_server": true`. Check by hand with
`python3 scripts/pxe/pxe_rogue.py`; exit 1 names the other server.

The Windows copy also used to be unable to arm a hold at all: `mac_for_ip()`
only read Linux's `/proc/net/arp`, so it re-offered a boot file on every reboot.
It now falls back to `arp -a`.

## Rebuilding the XP payload

On the Linux host:

```bash
bash scripts/pxe/make-xp-source.sh
```

It reads the already-expanded CD tree on the NAS, so no ISO mounting is needed.
Two traps it encodes:

- the compressed files are **CABs** (`MSCF` magic), not the SZDD that "expand"
  implies - `cabextract` is the tool and `msexpand` fails on them.
- `SETUPLDR.EX_` must land as the literal name **`ntldr`**. That is the name
  startrom asks TFTP for, and what it wants there is setup's loader, not an
  installed system's ntldr. Copy it under its own name and the boot dies with
  no useful message.

It generates `winnt.sif` inline from the same two parameters the PowerShell
sibling takes, so `winnt.sif.template` stays a reference copy of the result
rather than an input only one builder reads.

On the Windows host:

```powershell
powershell -ExecutionPolicy Bypass -File make-xp-source.ps1     # elevated
```
It mounts the XP ISO, expands `STARTROM.N1_` -> `startrom.n12` and
`SETUPLDR.EX_` -> **`ntldr`** (that name matters: startrom asks TFTP for
`ntldr`), copies `NTDETECT.COM`, writes `winnt.sif`, and robocopies the whole CD
to the NAS.

## setupldr does not switch to SMB when you expect

Loading `ntldr` is not the end of the TFTP phase. setupldr then wants
`txtsetup.sif`, and it fetches that over **TFTP as well** - taking the path out
of `winnt.sif` and dropping the UNC prefix. So a `winnt.sif` naming
`\\192.168.1.122\files\Files\OS\XPSP3-PXE` makes it ask TFTP for
`\Files\OS\XPSP3-PXE\i386\txtsetup.sif`, relative to the TFTP root.

If that path is not there the boot stops at **"txtsetup.sif is corrupt or
missing"**, which reads like a bad copy of the CD and is nothing of the sort.

`make-xp-source.sh` therefore symlinks the share tree into the TFTP root
(`/srv/retro-pxe/tftp/Files -> /mnt/retro-share/Files`). A symlink is enough:
the resolver rejects `..` but does not resolve symlinks against the root, and
its case-insensitive walk handles `i386` -> `I386` and `txtsetup.sif` ->
`TXTSETUP.SIF`.

## The install is unattended on a BLANK disk, and only on a blank disk

`AutoPartition = 1` installs to the first partition with enough room **that does
not already contain an installation of Windows**. On a blank disk that is the
free space and the install is hands-off. On a disk that already carries XP there
is no eligible partition, so text-mode setup falls back to the interactive
partition list - a `FullUnattended` answer file stopping on the one page it was
written to skip.

`Repartition` is the key that clears the disk, and it belongs in
**`[RemoteInstall]`**, not `[Unattended]`. In `[Unattended]` it parses without
complaint and is ignored, so it reads like it is working.

**It is NOT inert once placed correctly** - an earlier version of this file
claimed it needed the RIS Client Installation Wizard, which we do not implement.
That was wrong: `setupdd.sys` parses `UseWholeDisk`, `Repartition` and
`RemoteInstall` as an adjacent string triple, so text-mode setup reads them
directly.

```
[RemoteInstall]
    Repartition = Yes
    UseWholeDisk = Yes
```

**The default is destructive.** Omit the section, or the key, and a RIS install
deletes every partition anyway - so `WIPE=0` has to write `No` explicitly.
Leaving it out is not the cautious choice, it is the dangerous one.
`make-xp-source.sh` writes the section either way for that reason.

## Blocking a machine permanently

The timed hold ALWAYS expires (6 h), and these boxes boot from the network first - so an
expired hold means a finished install gets silently reimaged. That cost a completed install
on 2026-09-02.

For a machine whose install must be preserved indefinitely, add its MAC to `never_offer` in
`pxe_config.json` and restart the service:

```json
"never_offer": ["e0:cb:4e:26:ec:a0"]
```

`held()` checks that list before any time-based logic, and `--list-holds` prints a
PERMANENTLY BLOCKED section so it is visible rather than mysterious.

**Do not fake this with a future timestamp in `pxe_state.json`.** With
`retry_grace_seconds` at 0 a negative age still satisfies `age < grace`, so the machine
lands in the retry branch and is RE-OFFERED - the opposite of blocking it.

## A ROM that does not fall through on silence: `localboot_macs`

A held machine normally gets no reply, and its ROM moves on to the next boot device. The
Intel Boot Agent on the Dell Dimension 4600 (`00:0c:f1:d7:98:4a`) does not: it sat on
"DHCP" until someone pressed F12 (2026-09-26). List such a MAC in `localboot_macs`:

```json
"localboot_macs": ["00:0c:f1:d7:98:4a"]
```

While it is held (timed hold or `never_offer`), it is answered with a PXE boot menu whose
single item is type 0, "boot from local disk", and whose prompt timeout is 0. No boot file
is offered. When it is not held, it gets the normal boot file, so `--release` still
reinstalls it. Restart the service after editing. Test: `tests/test_pxe_localboot.py`.
Verified on the Dell on 2026-09-26: a held reboot went straight to its disk with no key pressed.

## nForce2 boards need the boot disk OFF the onboard IDE

`inject-massstorage.py` binds the nForce2 IDE controller to NVIDIA's driver:

```
PCI\VEN_10DE&DEV_0065 = "nvatabus"      # and _0085, _008E
```

**Stock XP does not do this** - `txtsetup.sif.preinject` has zero occurrences of
`DEV_0065`, and retail falls through to `PCI\CC_0101 = "pciide"`. An EPoX
EP-8RDA imaged this way installs perfectly and then fails to boot - **STOP
0x0000007B INACCESSIBLE_BOOT_DEVICE** on the runs with a native IDE disk, and an
MBR-stage "Error loading operating system" on one earlier run behind a
SATA-to-IDE adapter.

The fix that worked: a **Promise Ultra 66** PCI IDE card (`VEN_105A&DEV_4D38`)
with the boot disk on it and the onboard IDE disabled in BIOS. Promise support
is MOSTLY stock: `ultra = ultra.sys,4` and the `&CC_0180` hardware id are in
`txtsetup.sif.preinject`, though our injector added a bare `DEV_4D38` id and a
second, non-stock `ultra.sys` binary alongside the stock one.

**The log cannot tell you whether the card is in use.** `[SCSI.Load]` is fetched
unconditionally - every miniport, every run - so `ultra.sy_` and `nvatabus.sys`
both appear whatever hardware is fitted (`ultra.sy_`: 106 fetches, nine machines,
every failing run included). Confirm the controller on the machine instead: the
Promise option ROM lists attached drives at POST, and text-mode setup names
"Promise Technology Inc. Ultra IDE Controller".

Full write-up, including what is proven versus merely consistent and how to fix
this without a Promise card: [case study 003](../../docs/case-studies/003-epox-nforce2-xp-pxe-0x7b.md).

## A booted machine may not answer ping

The slim profile (`OemPreinstall = No`) never runs `cmdlines.txt`, so
`retroagent.reg` never merges, so the XP firewall stays on and blocks ICMP. A
successful install looks dead to `ping`. Check TCP 9898 or the ARP table
instead.

## Two log lines that are NOT faults

- `MISS BOOTFONT.BIN` - only used for East-Asian boot locales. English XP does
  not need it.
- `no ACK for OACK, aborting startrom.n12` - the Intel Boot Agent asks first
  with `tsize`, does not acknowledge that OACK, then immediately retries with
  `blksize` and succeeds. It costs one round trip and nothing else.

## The SMB1 trap

XP's text-mode setup speaks **SMB1 only**, and Windows 11 no longer ships an
SMB1 *server* - whitebeast therefore cannot host the install source itself. The
NAS (`MEDIASERVER`, 192.168.1.122) does, and it allows **null-session** access,
which is what setupldr needs since it has no credentials to offer. Verified from
an XP box with `net use \\MEDIASERVER\files /user:"" ""`.

## Booting a target machine

1. In the target's BIOS enable the onboard LAN option ROM / "Boot from network",
   or hit the one-time boot menu (usually F12) and pick the NIC.
2. It should show `DHCP.../ TFTP.` then "Windows Setup" in blue - that is
   setupldr running from `ntldr`.
3. Text-mode setup partitions/formats and copies from the NAS. When it reboots,
   set the boot order back to the hard disk (or just do not press F12 again).

Watch `pxe_server.log` while it boots - every DHCP OFFER and TFTP GET is logged,
so a failure tells you exactly how far it got.

**A run of 133 GETs ending at `mrxsmb.sy_` is text-mode setup SUCCEEDING**, not
dying. That is the end of the TFTP phase; setup then works over SMB for about
ten minutes and reboots to continue into GUI setup. The machine coming back to
PXE ~10 minutes later is that reboot, and the boot hold refusing it is the hold
doing its job - `--release` there re-images a box that had just finished. See
`e60f121`.

## Windows 7 for ONE machine: `bootfile_by_mac` (2026-10-15)

The default install is still XP. A MAC listed in `pxe_config.json`
`bootfile_by_mac` gets **Windows 7 Professional** instead - **64-bit when the
CPU has long mode, 32-bit otherwise**, decided by iPXE at boot:

```
ROM --proxyDHCP--> win7/undionly.kpxe (TFTP)  iPXE v2.0.0, script baked in
iPXE ------------> win7/boot.ipxe     (TFTP)  cpuid --ext 29 -> x64 | x86
wimboot + win7/<arch>/bootmgr,BCD,boot.sdi,boot.wim  --HTTP :8069-->  Setup's WinPE
X:\fleet\install.cmd: drvload Realtek, net use \\192.168.1.122\files (guest)
setup.exe from Files\OS\Win7PRO-<x64|x86>-PXE  (install.wim stays on the NAS)
```

| arch | media (NAS `Files/OS/`) | WinPE NIC driver (Microsoft Update Catalog, sha256-pinned) |
|---|---|---|
| x64 | `en_windows_7_professional_with_sp1_x64_dvd_u_676939.iso` (SHA-1 `0bcfc540...2b58`, MSDN) | rt64win7 7.100.0422.2016, RTL8168 REV_01-09 |
| x86 | `en_windows_7_professional_x86_dvd_x15-65804.iso` | rt86win7 7.072.0410.2013, RTL8168 REV_02-09 |

```json
"bootfile_by_mac": {"d4:be:d9:b9:bf:93": "win7/undionly.kpxe"}
```

then `sudo systemctl restart retro-pxe` and check the chain AS that machine:

```bash
sudo python3 scripts/pxe/pxe_selftest.py --mac d4:be:d9:b9:bf:93   # 34 checks
```

- **List the MAC BEFORE the machine boots.** An unlisted machine gets XP, which
  is unattended and repartitions. Two machines asked for Windows 7 got XP that way
  (`.186` on 2026-10-14, reinstalled; `.145` on 10-15, stopped by a host crash).
- **Setup is interactive.** No product key in any served file; pick the
  edition (Professional), the disk and enter (or skip) the key at the machine.
  The one unattend file (`win7-unattend.xml`, `setup.exe /unattend:`) holds a
  single offlineServicing `DriverPaths` = `X:\fleet\drivers`, so the Realtek
  driver lands in the INSTALLED Windows too; it answers no page.
- **Afterwards take the MAC out of `bootfile_by_mac`** (and add it to
  `never_offer` if it boots from the network first). The hold covers the 6 h
  after the loader download; after that a network-first box lands in Setup
  again - harmless (Setup changes nothing until someone clicks), but it will not
  reach its own disk.
- **The hold arms on every servable boot file**, per-MAC ones included
  (`servable_bootfiles()`); before, only `cfg['bootfile']` armed it.

Build (`/srv/retro-pxe/win7-stage/<arch>`, both arches; x64 is skipped and every
machine gets x86 when its ISO is absent):

```bash
bash scripts/pxe/make-win7-source.sh            # build + stage win7/
bash scripts/pxe/make-win7-source.sh --upload   # also push the DVDs to the NAS
```

Traps, all measured in QEMU guests booted through the real server (and the
first one on real hardware):

- **Windows 7's inbox RTL8168 driver (`netrtx32`/`netrtx64`, 7.2.1127.2008)
  stops at REV_03.** It IS in Setup's WinPE driver store, so a REV_01-03 card
  (`.186`, RTL8111C REV_02) binds by itself, but `.145` (Dell, RTL8111E,
  REV_06) stopped at "No network" on 2026-10-15. Realtek's catalog drivers
  above cover both targets.
- **Never drvload over the inbox driver.** Both are service `RTL8167` with the
  same file name, so on `.186` drvload had to overwrite a LOADED `Rt64win7.sys`
  and failed - "Loading network drivers" and an error (2026-10-15). The
  launcher waits up to 30 s for an `Enum\PCI` instance whose `Service` is
  `RTL8167` (WinPE 3.0 has no `sc.exe`) and only drvloads when none appears.
- **A driver drvload'ed in WinPE stays in WinPE.** `.145` finished Setup and
  booted Windows 7 with no network (2026-10-15) - hence the unattend above.
  For a box already installed: the same driver is in
  `win7-stage/<arch>/rtk/`; `pnputil -i -a rt64win7.inf` on the box.
  **Stage every file the INF's `[SourceDisksFiles]` names** - without
  `RtNicProp*.dll`/`RTNUninst*.dll` drvload fails `0x80070002`; the build
  checks that list.
- **Nothing in the launcher may block.** `wpeinit` never returned on `.186`
  (ASUS P5QL, ICH10): "Starting the network..." forever. wpeinit and
  `wpeutil InitializeNetwork` now run with `start /min`, and a ping loop to the
  NAS (3 min, re-kicking the network every 30 s) decides; on failure it prints
  `ipconfig /all` and the PCI ids.
- **WinPE 3.0's `winpeshl.exe` drops the arguments on a `[LaunchApps]` line**,
  so the launcher starts from cmd's own `AutoRun` value (SOFTWARE hive via
  `hivexsh`) behind a `FLEETRAN` guard.
- **`boot.wim` over this TFTP is unreliable** (three transfers logged DONE,
  one accepted by iPXE), hence the HTTP thread (`HTTPServer`, GET/HEAD, no
  listings, rooted at the TFTP root).
- One wimboot (`wimboot.i386`) serves both: a BIOS bootmgr is 32-bit and loads
  the 64-bit winload itself.

## The boot menu (2026-12-28)

Every PC that network-boots gets a menu, and with no key pressed for 60 seconds it starts
its **own disk**:

| Entry | Legacy BIOS | UEFI |
|---|---|---|
| This PC's own disk (default) | yes | yes |
| Ubuntu 26.04 Desktop: normal, safe graphics, low memory | yes | yes, Secure Boot can stay on |
| SystemRescue, Clonezilla, memory test | yes | Secure Boot must be off |
| Windows 7 Setup | yes | no |
| **Windows XP: wipes the disk** | yes, asks once | no |

```
Legacy: ubuntu/undionly.kpxe (iPXE, TFTP) -> menu/menu.ipxe -> payloads   HTTP :8069
UEFI:   ubuntu/bootx64.efi (signed shim) -> grubx64.efi -> grub/grub.cfg -> payloads
```

- **XP is never the default.** `unattended_bootfile` repartitions the disk without asking, so a
  PC gets it only if XP was picked in its menu (valid 30 minutes) or it was named in
  `--release <mac>` (24 hours). It is used once: the download clears it. Until 2026-12-28 it was
  the default for every Legacy PC, and it took a brand-new one.
- **Why XP restarts the PC first:** SETUPLDR reads its answer-file name from the boot ROM's own
  DHCP reply. Chained from iPXE it asks for a garbage name and stops at "INF file is corrupt or
  missing". So the menu calls `/choose/xp` and restarts; network-boot again and XP starts.
- **Held PCs** (6 h after an XP install) still get no menu. `pxe_server.py --menu <mac>` drops
  the hold and any chosen install, so the next network boot shows the menu.
- **Build:** `bash scripts/pxe/make-ubuntu-source.sh [ISO]` checks the Ubuntu ISO against its
  signed checksums, then builds the loaders and the menus. `make-boot-menu.sh` alone rewrites
  the menus, in a second. Ubuntu comes from `Files/OS`, SystemRescue and Clonezilla from
  `Files/Utility/Boot Media`; an image that is not staged is left out of the menu.
- **RAM:** the normal Ubuntu entries hold the 6.1 GB ISO in RAM. 10 GB works, because of
  `initramfs_options=size=90%`; with 8 GB the download stops with "No space left on device".
- **Low memory entry** (an 8 GB VM installs with it, 2026-12-28): mounts `Files/OS/ubuntu-<release>-PXE` from the NAS as guest and reads from
  it while running, so the NAS must stay up during the install. Build it once per ISO with
  `python3 scripts/pxe/stage-ubuntu-share.py`, then `make-boot-menu.sh`; the entry only appears
  when that folder exists. Its kernel must come from the same ISO.
- **The Ubuntu installer stops with `rsync: [sender] read errors ... Input/output error (5)`:** that
  is not the target disk. The sender reads the ISO held in RAM. If the server's copy still matches
  `ubuntu/.iso.sha256`, run the memory test on that PC (first seen 2026-12-28).
- `MISS ubuntu/revocations.efi` and `MISS /grub/x86_64-efi/*.lst` in the log are normal.
- Checked by `tests/test_pxe_boot_menu.py`.

## Changes load by themselves (2026-12-28)

The unit runs this checkout. The server compares its code and config with what is on disk every
15 seconds and restarts itself in place, so no `sudo systemctl restart` is needed. Code counts
once it is **committed** in the main checkout; `pxe_config.json` counts as soon as it is saved.
It waits for 60 seconds without a transfer, and refuses a version that does not start
(`reload:` lines in `pxe_server.log`). Menu files are read on every boot. A change to the unit
file itself still needs sudo.

## `OemPreinstall = No` installs a machine that does nothing

This is the most expensive silent failure in the whole path, because the
install *succeeds*. Setup finishes, the box reboots, it auto-logs-on - and then
sits on an empty desktop forever.

`$OEM$` reaches the target by two different routes and only one of them is
gated on `OemPreinstall`:

| what | when | needs `OemPreinstall = Yes` |
|---|---|---|
| `$OEM$\cmdlines.txt` -> `regedit /s retroagent.reg` | GUI setup, T-12 | no |
| `$OEM$\$1\*` -> `C:\` (agent, `C:\D`, wallpapers) | text-mode copy | **yes** |
| `$OEM$\$Progs`, `$OEM$\$$` | text-mode copy | **yes** |

> Note (2026-09-29, on landing): "A booted machine may not answer ping" above
> says the slim profile never runs `cmdlines.txt` at all. The disk measured on
> 2026-09-01 did carry the Run key, so which holds for a given build is
> unproven. Either way the agent binary and `C:\D` are absent, which is the
> failure this section is about.

So with `No`, the registry merge still lands and the machine looks perfectly
configured from the registry's point of view:

```
HKLM\...\Run\RetroAgent = C:\RETRO_AGENT\retro_agent.exe     <- never written
DevicePath               = %SystemRoot%\inf;C:\D\C001;...     <- never written
```

Nothing reports this. The agent is simply absent, and every device XP has no
in-box driver for raises a Found New Hardware wizard because `DevicePath`
points at 493 directories that do not exist.

**How to tell, on a finished box:** `C:\WINDOWS\setupapi.log`. A correctly
imaged machine has several `Found ... in C:\D\` lines. A machine with this
hole has **zero**. Measured: the disk provisioned on 2026-09-01 had 0; `.124`
had 6.

`pxe_selftest.py` now checks this against the sif the server actually serves,
so it fails loudly instead:

```
unattend (whether the installed machine will actually work)
  FAIL  OemPreinstall = No - text-mode setup will NOT copy $OEM$\$1 ...
  FAIL  OemPnPDriversPath absent - ...
```

## Finishing a disk offline: `foolproof-disk.py`

The other way out is to stop asking text-mode setup to push 2.4 GB over SMB1
and apply the payload to the disk directly, from Linux, at USB speed:

```bash
sudo mount -t ntfs-3g /dev/sdX1 /mnt/xpdisk
python3 scripts/pxe/foolproof-disk.py --root /mnt/xpdisk --check   # never writes
python3 scripts/pxe/foolproof-disk.py --root /mnt/xpdisk           # all stages
```

Four stages, each runnable alone with `--stage`:

- **payload** - `$OEM$\$1`, `$Progs` and `$$` copied to the disk. Every file is
  verified by SHA-256 **read back off the target**, not by the copy's exit
  status; a dropped write that leaves a short file has bitten this project
  before.
- **storage** - makes the disk boot in *any* box. Expands the in-box IDE
  miniports (`intelide`, `viaide`, `aliide`, `cmdide`, `toside`) off the media,
  sets every one whose `.sys` is now present to boot-start, and adds the
  `CriticalDeviceDatabase` entries - generic channel entries plus the vendor
  PCI ids parsed out of the media's own `mshdc.inf`, so the list cannot rot the
  way a hand-copied MergeIDE list does. Never sets a service boot-start without
  its file: that is a dead boot, not a fallback.
- **agent** - copies the *published* `retro_agent.exe` / `retro_chat.exe` (what
  the fleet auto-updates to) over the image's staged copy, and rewrites
  `newimage.flag` to describe the disk that exists. Without it the box still
  works - it self-updates 15s in and restarts - but that is one more thing that
  has to go right unattended.
- **harden** - no dialog can sit in front of the desktop waiting for a human:
  Found New Hardware wizard silent (`DontPromptForWindowsUpdate`), error
  reporting off, Automatic Updates off, `ErrorMode=2` for hard-error popups,
  auto-reboot on STOP, screensaver off in **both** Default User and
  `HKU\.DEFAULT`, and a one-shot `C:\RETRO_AGENT\foolproof.cmd` from RunOnce
  for the power policy (`powercfg` owns a binary blob not worth editing
  offline).

It is idempotent - a re-run recopies nothing that already matches.

### What it does not fix

**The HAL.** XP picks one at install time and the disk carries it. A disk
installed on an ACPI uniprocessor machine has `halaacpi.dll`, which boots on
any ACPI box (using one CPU on a multiprocessor one) but **not** on a machine
with no ACPI at all. Swapping a HAL offline is fragile enough to be a worse
risk than the one it removes, so it is left alone and stated instead.

**`rdisk(0)`.** `boot.ini` names the disk by controller order. Move the disk in
as anything other than the first hard disk and it will not boot until that line
is corrected.

## Files

| file | what |
|---|---|
| `pxe_server.py` | the server: proxyDHCP (67 + 4011) + TFTP (69), stdlib only |
| `pxe_selftest.py` | proves the server would boot a machine, from the host |
| `retro-pxe.service` | systemd system unit for the Linux fleet host |
| `make-xp-source.sh` | builds the XP payload on Linux |
| `pxe_config.json` | server IP, TFTP root, boot file, log path |
| `make-xp-source.ps1` | builds the XP payload from the ISO |
| `install-task.ps1` | registers the `RetroPXE` startup task |
| `setup-firewall.ps1` | inbound UDP rules |
| `winnt.sif.template` | reference copy of the generated `winnt.sif` |
| `foolproof-disk.py` | finishes a PXE-installed disk offline, from Linux |

Tests: `tests/python/test_pxe_server.py` (packet building, TFTP path safety).
