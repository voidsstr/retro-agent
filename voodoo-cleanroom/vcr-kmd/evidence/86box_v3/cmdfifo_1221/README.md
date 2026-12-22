# G47 `Diag\D3DCmdFifo` on the 86Box Voodoo3 bed (2026-12-22) - NOT RUN: the bed's XP is locked by activation

Lane: clean-room `vcr-kmd`. Branch `worktree-d3d-cmdfifo` at `fb96ba8b`. Design: `evidence/d3dplan_1112/designs/G47.md` §7
step 1 (the bed with `D3DCmdFifo` = 3). Only the bed was touched: nothing went to a fleet box or to the NAS.

**Result: the A/B did not start.** The guest stops before logon at Windows XP's activation prompt. The agent never
runs there, so nothing could be installed or measured. The baseline, the armed runs, the counters and the soak are
all **untested**.

## The build that was to go on

Every file is in `out/` (gitignored) and none was uploaded.

| file | size | md5 |
|---|---|---|
| `vcrdd.dll` | 149,705 B | `f52bb9907a179d39dff3b00b3812c147` |
| `vcrmp.sys` | 138,035 B | `a5465ad28f9c992c8c6bf3330e2ca436` |
| `vcrctl.exe` | 340,636 B | `83e20334f7695cfb517f840f894ec427` |
| `d3dprobe.exe` | 518,976 B | `678e9315f6a4699c9fe51baf95e1a47e` |

## What was run (times EST)

| time | what | result |
|---|---|---|
| 14:25 | `vcr86box` inactive, no `/tmp/.X11-unix/X21`, nothing on :19920. Started as the README says: `systemd-run --user --unit=vcr86box tools/86box/run-86box.sh` | the unit ran (own Xvfb :21) |
| ~14:27 | `86box-shot.py` | the guest was already at "Windows Product Activation - This copy of Windows must be activated with Microsoft before you can log on. Do you want to activate Windows now?". **`boot_activation_lockout.png`** is the same screen, captured again at 14:30 |
| after boot, and 14:33 | `PING` to 127.0.0.1:19920 | `ConnectionResetError`. SLiRP accepts the connection, but nothing listens in the guest, because no session means the `RetroAgent` Run key never fires |
| 14:30 | 86Box Action menu > ACPI shutdown (`86box_action_menu.png`, the popup captured with `xwd -id`) | no effect within 45 s while the prompt was up |
| 14:31-14:32 | Tab, then Return on **No** (`86box-key.py`; XTEST keys reach the guest's dialog: the focus moved to No) | 20 s later the prompt is up again with the focus back on Yes, its default, so it is a new copy of the dialog (`after_no_prompt_again.png`). Most likely AutoAdminLogon retried the logon; the screen in between was not captured |
| 14:33 | `systemctl --user stop vcr86box` | stopped at 14:33:57. Xvfb :21 is gone and :19920 is closed. The Win98 VMs (:19930, :19931) and the Win7 VM (:19940) were not touched |

**What the guest was never asked:** there were no registry reads or writes, no uploads and no installs, so
`D3DCmdFifo` was never written.
- **The disk before today.** `xp.img` was last written on 2026-09-28, the bed's last session (`3f09038b`).
- **The driver bound now** could not be read. The last one recorded on the bed is the 2026-09-27/28 vcr-kmd
  (`int_20260927/`, `misc_20260927/`).
- **If that vcr-kmd is still bound**, its own boot bookkeeping ran this boot: `BootAttempts` up, then cleared by
  the 60 s stable-boot timer, `GoodBoots` and the phase history. The guest ran about 8 minutes before the stop (a
  power cut to it), so no boot attempt should be left pending. That is inferred, not read.

## Why

- **The bed's copy of XP is not activated now.** The README's "The disk image" section says what the copy is: the XP
  build VM's install, flattened. The bed's files date from 2026-09-26.
  - Whether that install was activated at the time cannot be read from here.
  - It also moved to very different emulated hardware, which XP's activation treats as a new machine, so it would
    have needed activating again anyway. That is inferred from how activation works, not read.
  - The build VM itself needed activating again on 2026-11-23, after its grace ran out (CLAUDE.md), and the copy did
    not take part in that.
- **86Box sets the guest's clock from the host.** `vm/86box.cfg` has no `time_sync` key, and 86Box's default is
  "enabled, local time" (`config.c`).
- **When it ran out.** The bed's last session was 2026-09-28 (`3f09038b`). Whatever grace the copy was in ran out
  between then and 2026-12-22.
- **What the guest does now.** It can no longer log on, so it never starts the agent.

## What unblocks it - the operator's decision, not an agent's

CLAUDE.md ("CHECK ACTIVATION BEFORE YOU REBOOT A BOX") says activation is the operator's call, and fleetbook recipe
85 makes it a step taken with the operator's OK. None of these was attempted.

1. **Activate the bed's XP at this prompt.** This is the build VM's 2026-11-23 path. The 86Box tools replace QEMU's
   `sendkey`:
   - choose **Yes**, then the telephone option;
   - read the Installation ID with `86box-shot.py`;
   - generate the Confirmation ID with the private `xp-activation` skill (`xpcid`);
   - type it with `86box-key.py text:...`.
2. **Set the guest's clock back.** Put `time_sync = disabled` under `[General]` in `~/retro-vm/86box/vm/86box.cfg`,
   and set an earlier date in the BIOS setup.
   - Edit the file only while the emulator is stopped: 86Box rewrites it when it exits.
   - The date has to be set by hand. `nvr/p3bf.nvr` was saved again at 14:26:04 this boot, and its RTC bytes read
     2026-12-22 14:26:03.
   - This rolls the clock back to sidestep activation rather than performing it, so it is the operator's call too.
   - It only helps if whatever grace the copy last ran in is still open at that date.
3. **A fresh XP install for the bed.** This gives a new 30-day grace and costs hours.

## Once it is unblocked, the plan is unchanged

1. Install: `deploy_box.py install 127.0.0.1 --port 19920 --hwid 'PCI\VEN_121A&DEV_0005' --rollback-dir ""
   --reboot-cmd tools/86box/restart-guest.sh --log-level 2`.
2. Baseline with the switch absent: `d3dprobe_run.py 127.0.0.1 --port 19920 render`, both windowed and `--full` at
   640x480 and 800x600, 16 bpp. Then `--tests fifolap,fifosync --expect-fifo off`.
3. Arm: `D3DCmdFifo` = 3 (bit 1 arms a Banshee/Voodoo3, bit 0 is the VSA-100 bit and is harmless here).
   - Restart with `restart-guest.sh`.
   - Read 515/9 and 515/1 from the ring.
   - Run the same set with `--expect-fifo on`.
4. Diagnosis bits, only on a mismatch: paranoid 0x08 and bisect 0x10.
5. Soak with `fifolap`, then `gdilab` and `86box-shot.py`.
6. Before stopping the bed: `reg delete ... /v D3DCmdFifo /f` and read the value back.

The 2026-09-27 baseline (`int_20260927/README.md`) says the HAL itself runs on this bed:

| d3dprobe render | 2026-09-27 |
|---|---|
| windowed | 42/0 |
| fullscreen 640x480x16 | 40/0 |
| fullscreen 800x600x16 | 40/0 |

Paths that the Voodoo3 cannot exercise even then:
- the tiled-render-target `trt` disarm (`D3DFeat` bit 0, VSA-100 only);
- the `D3DSafe` bit 1 baseline (VSA-100 only);
- SLI.

## A static note on the emulator (read, not run)

`~/retro-vm/86box/vid_voodoo_banshee.c`, about lines 2220-2270, is the source kept next to the AppImage. Whether it
matches the AppImage's own build was not checked. It handles a write inside the command FIFO like this:
- **In-order write** (`amax + 4`): the ring grows.
- **A write at the ring base with no holes pending**: the pointers restart there. That is how a JMP wrap back to the
  base is modelled.
- **Any other write**: it is counted as a hole until the gap fills.

Every `fatal()` check in that path (a write outside amin/amax, a reset with holes outstanding) sits in `#if 0`. A stray
write is therefore absorbed into the hole count and does not stop the emulator. So a transport bug would show up on
the bed as a stalled or wrong stream, for the bounded waits to catch. It would not show up as an emulator crash.

The emulated CPU writes in program order. The bed cannot reproduce write-combining reorder, so silicon stays the test
for the P6FENCE paths.
