<!-- GENERATED FILE - DO NOT EDIT BY HAND -->
# Fleet hardware inventory

**This file is generated. Do not hand-edit it** - every change is overwritten
the next time `scripts/fleet/inventory.py` runs. Each machine publishes its own
record (`agent/src/hwpublish.c`, on every agent startup) to
`\\192.168.1.122\files\Files\Utility\Retro Automation\fleet-inventory\<host>.json`,
and this document is nothing but those records rendered.

To correct something here, fix the machine or the probe, not the file. Per-box
prose that a probe cannot discover - the traps, the dual-boot layouts, "this
box answers slowly" - lives in `scripts/fleet/fleet-roster.txt` and in
CLAUDE.md's *Known Machines* section, which deliberately holds **no** measured
field.

Regenerate with:

```bash
python3 scripts/fleet/inventory.py
```

*Rendered 2026-12-19 09:25 from records in `/mnt/retro-share/Files/Utility/Retro Automation/fleet-inventory`.*

> **Every field here is a SNAPSHOT, stamped per box.** A box republishes on
> every agent startup, so the fleet's records refresh themselves whenever the
> machines are restarted - but between restarts this file says what each box
> *said*, not what it *is*. Read the Measured column before quoting anything,
> and if a figure matters right now, restart that box's agent and regenerate.
>
> **A stale or missing record is not an outage.** The fleet is powered on
> demand - the retro machines are deliberately kept off - so at any moment
> several boxes legitimately carry old data. `stale` means *re-measure before
> trusting this*; `never seen` means that box has never published at all.
> Staleness is judged by when the record landed on this host, not by the retro
> box's own clock, which on hardware this old is frequently years out.


## Summary

Every row is **what that box said about itself at the time in the Measured column** - not what it is now. A machine re-publishes on every agent startup, so the way to refresh any of this is to restart the box's agent and re-run the renderer.

| IP | Hostname | State | Measured | Agent | CPU | RAM | Display GPU | OS |
|----|----------|-------|----------|-------|-----|-----|-------------|----|
| 192.168.1.123 | NSC-B20C188E96D | current | 3 days ago | 1.103.1 | AMD Athlon(tm) 64 Processor 4000+, 2403 MHz | 2047 MB | ATI Radeon HD 3850 AGP (`1002:9515`), 512 MB, sm3.0 | Windows XP |
| 192.168.1.124 | NSC-C543575F526 | current | 27 min ago | 1.105.1 | AMD Athlon(tm) XP 2400+, 2004 MHz | 255 MB | vcr-kmd Voodoo 5 6000 (open driver) (`121A:0009`), 64 MB, fixed | Windows XP |
| 192.168.1.133 | P3-DUAL | **stale** | 25 days ago | 1.101.0 | GenuineIntel, 701 MHz x2 | 255 MB | NVIDIA GeForce4 Ti 4600 (`10DE:0250`), 128 MB, sm1.x | Windows XP |
| 192.168.1.143 | 1GHZ | **stale** | 25 days ago | 1.101.0 | AMD Athlon(tm) Processor, 1000 MHz | 511 MB | NVIDIA GeForce 6800 (`10DE:0041`), 128 MB, sm3.0 | Windows XP |
| 192.168.1.145 | DELL2-PC | current | 2 min ago | 1.105.1 | Intel(R) Core(TM) i5-2400 CPU @ 3.10GHz, 3093 MHz x4 | 8164 MB | NVIDIA GeForce GTX 1650 (`10DE:1F82`), 4095 MB, sm3.0 | Windows 7 |
| 192.168.1.171 | NSC-5B996B81319 | current | 3 h ago | 1.104.2 | Intel(R) Pentium(R) 4 CPU 2.80GHz, 2793 MHz | 509 MB | NVIDIA GeForce FX 5500 (`10DE:0326`), 256 MB, sm2.0 | Windows XP |
| 192.168.1.240 | USER-41EA3B3330 | current | 3 days ago | 1.104.1 | AMD Athlon(tm) 64 Processor 3300+, 2403 MHz | 1022 MB | Radeon X1950 Pro (`1002:7280`), 512 MB, sm3.0 | Windows XP |
| 192.168.1.197 | ADMIN-PC | **stale** | 36 days ago | 1.98.0 | Pentium(R) Dual-Core  CPU      E5300  @ 2.60GHz, 2621 MHz x2 | 3071 MB | Standard VGA Graphics Adapter (`10DE:1F82`), 16 MB, sm3.0 | Windows 7 |
| 192.168.1.243 | N5R5L9 | current | 26 min ago | 1.105.1 | GenuineIntel, 165 MHz | 127 MB | Cirrus Logic 5436 PCI (`1013:00AC`), none | Windows 98 |
| 192.168.1.110 | NSC-5C5396FAF9D | current | 3 days ago | 1.104.1 | Intel(R) Pentium(R) 4 CPU 2.80GHz, 2792 MHz | 1150 MB | NVIDIA GeForce 7800 GS (`10DE:00F5`), 256 MB, sm3.0 | Windows XP |
| 192.168.1.184 | NSC-CABE14B7486 | current | 1 min ago | 1.105.1 | GenuineIntel, 845 MHz | 511 MB | NVIDIA GeForce2 GTS/GeForce2 Pro (`10DE:0150`), 32 MB, tnl | Windows XP |
| 192.168.1.186 | PENTIUM-D-PC | current | 16 min ago | 1.105.1 | Pentium(R) Dual-Core  CPU      E5300  @ 2.60GHz, 2621 MHz x2 | 3071 MB | NVIDIA GeForce GTX 1650 (`10DE:1F82`), 4095 MB, sm3.0 | Windows 7 |

---

## 192.168.1.123 - NSC-B20C188E96D

**As this box reported itself at 2026-12-15 18:43** (3 days ago). Every value below is that snapshot; restart its agent to take a fresh one.

> Prone to being left at 640x480 by a game that exits without restoring - the Display mode row shows both, and the PERSISTED one is what the box is configured to be.

| field | value |
|-------|-------|
| CPU | AMD Athlon(tm) 64 Processor 4000+, 2403 MHz |
| CPU id | family 15 model 39 stepping 1, vendor `AuthenticAMD` |
| Instruction set | fpu, mmx, cmov, 3dnow, sse, sse2, sse3 |
| RAM | 2047 MB |
| Display GPU | ATI Radeon HD 3850 AGP (`1002:9515`), 512 MB, sm3.0 |
| GPU driver | 8.970.100.0 (4-24-2013) |
| Display mode | 1280x1024 (registry) |
| OS | Windows XP Service Pack 3 (5.1.2600) |
| DirectX | 4.09.00.0904 |
| Disks | C: 179/238 GB free |
| Agent | 1.103.1 (the version that WROTE this record, at 2026-12-15 18:43) |
| Profile hash | `d91c7ebb69976b34` |

**No 3dfx silicon.** `Enum\PCI` carries no `VEN_121A` key, and a physically fitted card enumerates there even with no driver bound - so this is the decisive read, not merely "undriven".

Network: 192.168.1.123 - MAC 00-13-D4-A4-A4-13

---

## 192.168.1.124 - NSC-C543575F526

**As this box reported itself at 2026-12-19 08:58** (27 min ago). Every value below is that snapshot; restart its agent to take a fresh one.

> Re-imaged: XP is on C: now and the console account is "Administrator" (read back 2026-09-28 with AutoAdminLogon=1, ForceAutoLogon=1; the old dual-boot/"voidsstr" note described the previous install). vcr-kmd Diag D3D32=1 and D3DBigTex=7 are ARMED by operator decision for the LAN party - Halo runs only with them (a gamegate override in scripts/gamegate/overrides.txt), Rainbow Six fails with them. NO SSE2 - see the Instruction set row: UT99 469e is refused here, and a 436 client cannot join the fleet 469e server, so this box has no route to UT99 multiplayer at all.

| field | value |
|-------|-------|
| CPU | AMD Athlon(tm) XP 2400+, 2004 MHz |
| CPU id | family 6 model 8 stepping 1, vendor `AuthenticAMD` |
| Instruction set | fpu, mmx, cmov, 3dnow, sse |
| RAM | 255 MB |
| Display GPU | vcr-kmd Voodoo 5 6000 (open driver) (`121A:0009`), 64 MB, fixed |
| GPU driver | 0.1.0.0 (9-25-2026) |
| Display mode | 1024x768 (registry) |
| OS | Windows XP Service Pack 3 (5.1.2600) |
| DirectX | 4.09.00.0904 |
| Disks | C: 243/298 GB free |
| Agent | 1.105.1 (the version that WROTE this record, at 2026-12-19 08:58) |
| Profile hash | `ee277ab842acd71b` |

**3dfx silicon: 1 card.** From the PCI enumerator (`Enum\PCI`, `VEN_121A`), which is the only source a `Class=MEDIA` Voodoo 2 cannot hide from - it appears in no display-class scan at all.

- `VEN_121A&DEV_0009&SUBSYS_0001121A&REV_01` - vcr-kmd Voodoo 5 6000 (open driver) (1 instance)

Network: 192.168.1.124 - MAC 00-D0-B7-40-96-A9

---

## 192.168.1.133 - P3-DUAL

**stale, last seen 25 days ago (2026-11-23 17:57).** Older than the 14-day threshold, so re-measure before trusting it - this is normal for a box that has been powered off.

> Dual-socket. The Voodoo5 6000 is PHYSICALLY GONE - Enum\PCI carries no VEN_121A key at all. NO SSE2, so UT99 469e and Halo are refused and there is no route to UT99 multiplayer here.

| field | value |
|-------|-------|
| CPU | GenuineIntel, 701 MHz x2 |
| CPU id | family 6 model 8 stepping 1, vendor `GenuineIntel` |
| Instruction set | fpu, mmx, cmov, sse |
| RAM | 255 MB |
| Display GPU | NVIDIA GeForce4 Ti 4600 (`10DE:0250`), 128 MB, sm1.x |
| GPU driver | 6.14.10.9371 (10-22-2006) |
| Display mode | 1280x1024 (registry) |
| OS | Windows XP Service Pack 3 (5.1.2600) |
| DirectX | 4.09.00.0904 |
| Disks | C: 871/932 GB free |
| Agent | 1.101.0 (the version that WROTE this record, at 2026-11-23 17:57) |
| Profile hash | `b65fa1fee4df292c` |

**No 3dfx silicon.** `Enum\PCI` carries no `VEN_121A` key, and a physically fitted card enumerates there even with no driver bound - so this is the decisive read, not merely "undriven".

Network: 192.168.1.133 - MAC 00-0C-41-E8-4F-CE

---

## 192.168.1.143 - 1GHZ

**stale, last seen 25 days ago (2026-11-23 21:53).** Older than the 14-day threshold, so re-measure before trusting it - this is normal for a box that has been powered off.

> Athlon K7: family 6 model 2 is an AMD, NOT a Pentium III, and it has NO SSE. The Voodoo5 5500 is the SECOND adapter, behind the card driving the panel. NO SSE2, so UT99 469e and Halo are refused and there is no route to UT99 multiplayer here.

| field | value |
|-------|-------|
| CPU | AMD Athlon(tm) Processor, 1000 MHz |
| CPU id | family 6 model 2 stepping 2, vendor `AuthenticAMD` |
| Instruction set | fpu, mmx, cmov, 3dnow |
| RAM | 511 MB |
| Display GPU | NVIDIA GeForce 6800 (`10DE:0041`), 128 MB, sm3.0 |
| GPU driver | 7.1.8.9 (4-1-2005) |
| Display mode | persisted **1280x1024 (registry)**, currently 1280x960x32 |
| OS | Windows XP Service Pack 3 (5.1.2600) |
| DirectX | 4.09.00.0904 |
| Disks | C: 130/224 GB free |
| Agent | 1.101.0 (the version that WROTE this record, at 2026-11-23 21:53) |
| Profile hash | `65a2b927575eaa82` |

**Video adapters on this box** - the one attached to the desktop is the one games run on; the others are fitted, or are stale class keys for cards that are not:

| instance | adapter | PCI | driver | attached to desktop |
|----------|---------|-----|--------|---------------------|
| 0000 | NVIDIA GeForce 6800 | `10DE:0041` | 7.1.8.9 | **yes** |
| 0001 | AMIGAMERLIN 3.1-R11 For Voodoo 5 5500 AGP | `121A:0009` | 5.1.2605.5 | no |

**3dfx silicon: 1 card.** From the PCI enumerator (`Enum\PCI`, `VEN_121A`), which is the only source a `Class=MEDIA` Voodoo 2 cannot hide from - it appears in no display-class scan at all.

- `VEN_121A&DEV_0009&SUBSYS_0002121A&REV_01` - AMIGAMERLIN 3.1-R11 For Voodoo 5 5500 AGP (1 instance)

Network: 192.168.1.143 - MAC 00-08-A1-03-52-C4

---

## 192.168.1.145 - DELL2-PC

**As this box reported itself at 2026-12-19 09:23** (2 min ago). Every value below is that snapshot; restart its agent to take a fresh one.

> Windows 7 SP1 x64 on a Dell OptiPlex 390 (i5-2400); console account dell2 (it had a BLANK password and no RetroAgent Run key until 2026-11-23, so the agent never restarted after a reboot). GPU swapped TWICE on 2026-12-19: XFX RX 560D -> Radeon HD 5670 -> MSI GeForce GTX 1650 (TU117, 10DE:1F82, SUBSYS_8D921462 - the same card that was in .186/.197), now on NVIDIA 472.12 (30.0.14.7212) at problem 0, 1920x1080@59 on the HP 2511. 472.12 is the newest NVIDIA package CHECKED to be Microsoft-WHCP-signed, which is what Win7 x64 requires; 474.30 is DigiCert-only and gives Code 52 (fleetbook 113). The PCIe Gen1 lock that card needed in .186's ASUS P5QL is NOT needed here - this H61 board started it at problem 0 on the first restart. Catalyst 15.201.1001 for the HD 5670 is on the share (Files\Utility\Drivers\AMD-Catalyst-15.201.1001-win7-x64) and is installed on this box as oem13.inf, bound to nothing. Two hard freezes in Halo on 2026-11-13 (Kernel-Power 41, BugcheckCode 0, no dump, no TDR) - NOT yet retested on the new card. Stale GeForce 8400GS and RX 560 class keys remain. The agent is 32-bit: use C:\Windows\Sysnative\ for reg/pnputil/wevtutil, and SetupAPI driver installs fail 0xE0000235 IN_WOW64 (so DRVUPDATE cannot work here - use Sysnative pnputil or the vendor exe). (The older 'DELL' box on this IP, account voidsstr, had a dual Intel HD + discrete adapter whose DISPLAYCFG get read the inactive Intel HD.)

| field | value |
|-------|-------|
| CPU | Intel(R) Core(TM) i5-2400 CPU @ 3.10GHz, 3093 MHz x4 |
| CPU id | family 6 model 42 stepping 7, vendor `GenuineIntel` |
| Instruction set | fpu, mmx, cmov, sse, sse2, sse3, ssse3, sse4.1 |
| RAM | 8164 MB |
| Display GPU | NVIDIA GeForce GTX 1650 (`10DE:1F82`), 4095 MB, sm3.0 |
| GPU driver | 30.0.14.7212 (9-13-2021) |
| Display mode | 1920x1080 (registry) |
| OS | Windows 7 Service Pack 1 (6.1.7601) |
| DirectX | 4.09.00.0904 |
| Disks | C: 77/224 GB free |
| Agent | 1.105.1 (the version that WROTE this record, at 2026-12-19 09:23) |
| Profile hash | `1f69ae4e7657dd5b` |

**Video adapters on this box** - the one attached to the desktop is the one games run on; the others are fitted, or are stale class keys for cards that are not:

| instance | adapter | PCI | driver | attached to desktop |
|----------|---------|-----|--------|---------------------|
| 0000 | NVIDIA GeForce 8400GS | `10DE:10C3` | 21.21.13.4201 | no |
| 0001 | AMD Radeon(TM) RX 560 Series | `1002:67EF` | 27.20.20913.2000 | no |
| 0002 | Standard VGA Graphics Adapter | `0000:0000` | 6.1.7600.16385 | no |
| 0003 | NVIDIA GeForce GTX 1650 | `10DE:1F82` | 30.0.14.7212 | **yes** |

**No 3dfx silicon.** `Enum\PCI` carries no `VEN_121A` key, and a physically fitted card enumerates there even with no driver bound - so this is the decisive read, not merely "undriven".

Network: 192.168.1.145 - MAC D4-BE-D9-B9-BF-93

---

## 192.168.1.171 - NSC-5B996B81319

**As this box reported itself at 2026-12-19 05:30** (3 h ago). Every value below is that snapshot; restart its agent to take a fresh one.

> ANSWERS SLOWLY - use >=8s TCP timeouts or sweeps miss it entirely. Its Voodoo 2 moved to .243 in 2026-09; if a Voodoo is refitted here, it is Class=MEDIA and appears in no display-class scan - see the accelerators list below.

| field | value |
|-------|-------|
| CPU | Intel(R) Pentium(R) 4 CPU 2.80GHz, 2793 MHz |
| CPU id | family 15 model 4 stepping 1, vendor `GenuineIntel` |
| Instruction set | fpu, mmx, cmov, sse, sse2, sse3 |
| RAM | 509 MB |
| Display GPU | NVIDIA GeForce FX 5500 (`10DE:0326`), 256 MB, sm2.0 |
| GPU driver | 6.14.11.7519 (5-16-2008) |
| Display mode | 1280x1024 (registry) |
| OS | Windows XP Service Pack 3 (5.1.2600) |
| DirectX | 4.09.00.0904 |
| Disks | C: 24/93 GB free |
| Agent | 1.104.2 (the version that WROTE this record, at 2026-12-19 05:30) |
| Profile hash | `1ae6cfb3e6bad997` |

**Video adapters on this box** - the one attached to the desktop is the one games run on; the others are fitted, or are stale class keys for cards that are not:

| instance | adapter | PCI | driver | attached to desktop |
|----------|---------|-----|--------|---------------------|
| 0000 | Intel(R) 82865G Graphics Controller | `8086:2572` | 6.14.10.4396 | no |
| 0001 | NVIDIA GeForce FX 5500 | `10DE:0326` | 6.14.11.7519 | **yes** |

**No 3dfx silicon.** `Enum\PCI` carries no `VEN_121A` key, and a physically fitted card enumerates there even with no driver bound - so this is the decisive read, not merely "undriven".

Network: 192.168.1.171 - MAC 00-13-20-7B-2D-45

---

## 192.168.1.240 - USER-41EA3B3330

**As this box reported itself at 2026-12-15 22:22** (3 days ago). Every value below is that snapshot; restart its agent to take a fresh one.

> The disk-constrained box - check its free space here before staging anything large. Also prone to a game leaving the desktop at 640x480.

| field | value |
|-------|-------|
| CPU | AMD Athlon(tm) 64 Processor 3300+, 2403 MHz |
| CPU id | family 15 model 12 stepping 0, vendor `AuthenticAMD` |
| Instruction set | fpu, mmx, cmov, 3dnow, sse, sse2 |
| RAM | 1022 MB |
| Display GPU | Radeon X1950 Pro (`1002:7280`), 512 MB, sm3.0 |
| GPU driver | 8.593.100.0 (2-10-2010) |
| Display mode | 1920x1080 (registry) |
| OS | Windows XP Service Pack 3 (5.1.2600) |
| DirectX | 4.09.00.0904 |
| Disks | C: 6/74 GB free |
| Agent | 1.104.1 (the version that WROTE this record, at 2026-12-15 22:22) |
| Profile hash | `dd8a8e0805de3eb8` |

**Video adapters on this box** - the one attached to the desktop is the one games run on; the others are fitted, or are stale class keys for cards that are not:

| instance | adapter | PCI | driver | attached to desktop |
|----------|---------|-----|--------|---------------------|
| 0000 | RADEON 9800 XT | `1002:4E4A` | 8.593.100.0 | no |
| 0001 | RADEON 9800 XT - Secondary | `1002:4E6A` | 8.593.100.0 | no |
| 0002 | RADEON X800 Series | `1002:4A4B` | 8.593.100.0 | no |
| 0003 | RADEON X800 Series Secondary | `1002:4A6B` | 8.593.100.0 | no |
| 0004 | Radeon X1600 Series | `1002:71C0` | 8.593.100.0 | no |
| 0005 | Radeon X1600 Series Secondary | `1002:71E0` | 8.593.100.0 | no |
| 0006 | Radeon X1950 Pro | `1002:7280` | 8.593.100.0 | **yes** |
| 0007 | Radeon X1950 Pro Secondary | `1002:72A0` | 8.593.100.0 | no |

**No 3dfx silicon.** `Enum\PCI` carries no `VEN_121A` key, and a physically fitted card enumerates there even with no driver bound - so this is the decisive read, not merely "undriven".

Network: 192.168.1.240 - MAC 00-11-2F-E4-77-F5

> **Clock skew:** this box's own clock reads 2026-12-15 19:21:47, 181 minutes behind the time the record landed here. Staleness above is judged by this host's clock, not the box's.

---

## 192.168.1.197 - ADMIN-PC

**stale, last seen 36 days ago (2026-11-12 10:58).** Older than the 14-day threshold, so re-measure before trusting it - this is normal for a box that has been powered off.

> The only Windows 7 machine on the fleet. DHCP has moved it twice: .246 until the 2026-09-26 re-cabling, .195 until the 2026-09-29 switch-loop outage, .197 since (read back 2026-10-03). Its 2026-09 "crashes" were display timeouts (TDR: 0x117 live dumps in C:\Windows\LiveKernelReports\WATCHDOG) ended by someone holding the power button - no bugcheck, no BSOD; why the GPU hung is NOT proven. Read docs/case-studies/2026-09-win7-admin-pc-freezes.md before diagnosing the next one.

| field | value |
|-------|-------|
| CPU | Pentium(R) Dual-Core  CPU      E5300  @ 2.60GHz, 2621 MHz x2 |
| CPU id | family 6 model 23 stepping 10, vendor `GenuineIntel` |
| Instruction set | fpu, mmx, cmov, sse, sse2, sse3, ssse3 |
| RAM | 3071 MB |
| Display GPU | Standard VGA Graphics Adapter (`10DE:1F82`), 16 MB, sm3.0 |
| GPU driver | ? (?) |
| Display mode | 1920x1080 (registry) |
| OS | Windows 7  (6.1.7600) |
| DirectX | 4.09.00.0904 |
| Disks | C: 164/233 GB free, D: 0/37 GB free |
| Agent | 1.98.0 (the version that WROTE this record, at 2026-11-12 10:58) |
| Profile hash | `8fe1838e2c779bda` |

**Video adapters on this box** - the one attached to the desktop is the one games run on; the others are fitted, or are stale class keys for cards that are not:

| instance | adapter | PCI | driver | attached to desktop |
|----------|---------|-----|--------|---------------------|
| 0000 | Standard VGA Graphics Adapter | `0000:0000` | 6.1.7600.16385 | no |

**No 3dfx silicon.** `Enum\PCI` carries no `VEN_121A` key, and a physically fitted card enumerates there even with no driver bound - so this is the decisive read, not merely "undriven".

Network: 192.168.1.186 - MAC E0-CB-4E-26-EC-A0

---

## 192.168.1.243 - N5R5L9

**As this box reported itself at 2026-12-19 08:59** (26 min ago). Every value below is that snapshot; restart its agent to take a fresh one.

> Win98 SE: the agent is single-threaded, so read files with DOWNLOAD, never EXEC; RESTART strands it before agent 1.85.0. No file sharing - a dead agent needs a person. Its Voodoo 2 is Class=MEDIA and the BIOS leaves it unconfigured; the agent's PCIRESCAN brings it up at logon (PciRescueBoot records what the boot needed). A Compaq Deskpro 2000 (BIOS 04/25/97): setup is F10 at boot and only works with Compaq's system partition or the Computer Setup diskette. Its 80 GB Seagate (secondary master) runs natively under Windows as D: and E: (GamesDir E:\GAMES) since 2026-09-29; CMOS 1Bh=00 is held by the cmosmbr MBR stage - see scripts/fleet/win9x/README.md. Real DOS (the boot menu, and the restart of a real-DOS title) sees only C: - 449 MB free on 2026-09-30, the nine real-DOS titles take 363 MB there - and has NO MOUSE: the mouse is USB and the 1997 BIOS has no USB legacy support (CuteMouse: device not found); a PS/2 mouse in the mouse port would give real DOS one. Monitor: DELL E773c (Plug and Play Monitor, Class\Monitor SilentInstall=1). Desktop depth is a USER DECISION (2026-10-01): 800x600 at 16-bit, because the Cirrus GD5436 has 1 MB and 1024x768 at 16-bit needs 1.5 MB - 1024x768 fits only at 256 colours; do not "restore" it. The agent reads no EDID here, so the refresh is left at the driver default. At 800x600 the icon grid is 60x62 (scripts/fleet/win9x iconspc9x) so every desktop icon fits; and because the panel size (= the desktop mode, no EDID) is hashed, the mode change gave the box a new gate profile - its overrides follow it with an @follows line in scripts/gamegate/overrides.txt.

| field | value |
|-------|-------|
| CPU | GenuineIntel, 165 MHz |
| CPU id | family 5 model 2 stepping 12, vendor `GenuineIntel` |
| Instruction set | fpu |
| RAM | 127 MB |
| Display GPU | Cirrus Logic 5436 PCI (`1013:00AC`), none |
| GPU driver | ? ( 4-23-1999) |
| Display mode | 800x600 (registry) |
| OS | Windows 98  A  (4.10.2222) |
| DirectX | 4.07.00.0700 |
| Disks | C: 0/1 GB free, D: 4/4 GB free, E: 61/71 GB free |
| Agent | 1.105.1 (the version that WROTE this record, at 2026-12-19 08:59) |
| Profile hash | `b9a3b8c66827032c` |

**3dfx silicon: 1 card.** From the PCI enumerator (`Enum\PCI`, `VEN_121A`), which is the only source a `Class=MEDIA` Voodoo 2 cannot hide from - it appears in no display-class scan at all.

- `VEN_121A&DEV_0002&SUBSYS_00000000&REV_02` - Voodoo2 3D Accelerator (1 instance)

Network: 192.168.1.243 - MAC 00-A0-24-B9-E9-FB

---

## 192.168.1.110 - NSC-5C5396FAF9D

**As this box reported itself at 2026-12-15 23:04** (3 days ago). Every value below is that snapshot; restart its agent to take a fresh one.

> Dell Dimension 4600. Its dead CMOS battery stamped the XP install in 2004 and spent the whole activation grace (see CLAUDE.md, "A dead CMOS battery during SETUP"); activated offline since. DAEMON Tools installed 2026-09-30.

| field | value |
|-------|-------|
| CPU | Intel(R) Pentium(R) 4 CPU 2.80GHz, 2792 MHz |
| CPU id | family 15 model 2 stepping 9, vendor `GenuineIntel` |
| Instruction set | fpu, mmx, cmov, sse, sse2 |
| RAM | 1150 MB |
| Display GPU | NVIDIA GeForce 7800 GS (`10DE:00F5`), 256 MB, sm3.0 |
| GPU driver | 6.14.10.9371 (10-22-2006) |
| Display mode | persisted **1280x1024 (registry)**, currently 1280x960x32 |
| OS | Windows XP Service Pack 3 (5.1.2600) |
| DirectX | 4.09.00.0904 |
| Disks | C: 216/279 GB free |
| Agent | 1.104.1 (the version that WROTE this record, at 2026-12-15 23:04) |
| Profile hash | `a61ab57079a06c1f` |

**Video adapters on this box** - the one attached to the desktop is the one games run on; the others are fitted, or are stale class keys for cards that are not:

| instance | adapter | PCI | driver | attached to desktop |
|----------|---------|-----|--------|---------------------|
| 0000 | NVIDIA GeForce 7800 GS | `10DE:00F5` | 6.14.10.9371 | **yes** |
| 0002 | RADEON 9500 PRO / 9700 | `1002:4E45` | 8.593.100.0 | no |
| 0003 | RADEON 9500 PRO / 9700 - Secondary | `1002:4E65` | 8.593.100.0 | no |

**No 3dfx silicon.** `Enum\PCI` carries no `VEN_121A` key, and a physically fitted card enumerates there even with no driver bound - so this is the decisive read, not merely "undriven".

Network: 192.168.1.110 - MAC 00-0C-F1-D7-98-4A

---

## 192.168.1.184 - NSC-CABE14B7486

**As this box reported itself at 2026-12-19 09:24** (1 min ago). Every value below is that snapshot; restart its agent to take a fresh one.

| field | value |
|-------|-------|
| CPU | GenuineIntel, 845 MHz |
| CPU id | family 6 model 8 stepping 3, vendor `GenuineIntel` |
| Instruction set | fpu, mmx, cmov, sse |
| RAM | 511 MB |
| Display GPU | NVIDIA GeForce2 GTS/GeForce2 Pro (`10DE:0150`), 32 MB, tnl |
| GPU driver | 7.1.8.9 (4-1-2005) |
| Display mode | 1280x1024 (registry) |
| OS | Windows XP Service Pack 3 (5.1.2600) |
| DirectX | 4.09.00.0904 |
| Disks | C: 85/139 GB free |
| Agent | 1.105.1 (the version that WROTE this record, at 2026-12-19 09:24) |
| Profile hash | `78bf37246c26bcfd` |

**No 3dfx silicon.** `Enum\PCI` carries no `VEN_121A` key, and a physically fitted card enumerates there even with no driver bound - so this is the decisive read, not merely "undriven".

Network: 192.168.1.184 - MAC 08-00-09-EB-D1-A5

---

## 192.168.1.186 - NSC-684BA8CF5ED

**As this box reported itself at 2026-12-19 09:09** (16 min ago). Every value below is that snapshot; restart its agent to take a fresh one.

> C: is only 38 GB and nearly full; a 238 GB D: was fitted 2026-10-01 and GamesDir=D:\Games. XP activated offline 2026-09-29 (it was in grace with the clock at 2002).

| field | value |
|-------|-------|
| CPU | Pentium(R) Dual-Core  CPU      E5300  @ 2.60GHz, 2621 MHz x2 |
| CPU id | family 6 model 23 stepping 10, vendor `GenuineIntel` |
| Instruction set | fpu, mmx, cmov, sse, sse2, sse3, ssse3 |
| RAM | 3071 MB |
| Display GPU | NVIDIA GeForce GTX 1650 (`10DE:1F82`), 4095 MB, sm3.0 |
| GPU driver | 30.0.14.7212 (9-13-2021) |
| Display mode | 1920x1080 (registry) |
| OS | Windows 7 Service Pack 1 (6.1.7601) |
| DirectX | 4.09.00.0904 |
| Disks | C: 134/233 GB free, D: 33/37 GB free |
| Agent | 1.105.1 (the version that WROTE this record, at 2026-12-19 09:09) |
| Profile hash | `2d5fac1a73cc3d98` |

**No 3dfx silicon.** `Enum\PCI` carries no `VEN_121A` key, and a physically fitted card enumerates there even with no driver bound - so this is the decisive read, not merely "undriven".

Network: 192.168.1.186 - MAC E0-CB-4E-26-EC-A0

---

## Records with no roster entry

These machines published a record but are not in `scripts/fleet/fleet-roster.txt`. That is information, not an error - a new box has appeared. Add it to the roster so it can ever be reported missing.

- `DELL.json` - DELL, 192.168.1.145, last seen 2026-10-14 08:30
- `DESKTOP-CH9EU7O.json` - DESKTOP-CH9EU7O, 192.168.1.139, last seen 2026-11-15 15:40
- `LIAM.json` - LIAM, 192.168.1.252, last seen 2026-12-05 15:45
- `NSC-684BA8CF5ED.json` - NSC-684BA8CF5ED, 192.168.1.186, last seen 2026-10-03 08:32
- `NSC-6FE8BDE7351.json` - NSC-6FE8BDE7351, 192.168.1.186, last seen 2026-09-02 22:07
- `NSC-9871C0E9964.json` - NSC-9871C0E9964, 192.168.1.124, last seen 2026-09-01 10:56
- `NSC-AB862B3CF23.json` - NSC-AB862B3CF23, 192.168.1.185, last seen 2026-09-01 20:51
- `NSC-AF6CF7A80BC.json` - NSC-AF6CF7A80BC, 192.168.1.191, last seen 2026-09-13 11:24
- `NSC-C575328353D.json` - NSC-C575328353D, 192.168.4.138, last seen 2026-12-17 09:55
- `NSC-C8239401915.json` - NSC-C8239401915, 192.168.1.186, last seen 2026-10-15 07:24
- `SPARK.json` - SPARK, 100.71.114.4, 192.168.1.217, last seen 2026-12-05 10:21
- `W98BUILD.json` - W98BUILD, 10.0.2.15, last seen 2026-12-16 10:45
- `WHITEBEAST.json` - WHITEBEAST, 192.168.1.249, 172.19.176.1, 10.100.0.249, 100.97.41.32, last seen 2026-10-06 06:44
- `XPBUILD.json` - XPBUILD, 10.0.2.15, last seen 2026-12-16 17:40

