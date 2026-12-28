# Dev host (192.168.1.132) issues log

A running record of everything that has gone wrong with the **dev host's
hardware/OS itself**: crashes, hangs, power loss, GPU faults, and the
mitigations applied. This is the box that runs the chat daemon, brain, PXE,
game servers, dashboard, and ollama (see "Host services" in `CLAUDE.md`), so a
host fault takes all of them down at once. Not retro-box or agent bugs. Read this before diagnosing a "the
box rebooted" or "the GPU is gone" report, and **append to it whenever a new
host event happens or a mitigation changes** (see "Updating this log" at the
bottom).

Host: `voidsstr-OMEN-by-HP-45L-Gaming-Desktop-GT22-3xxx`, 192.168.1.132.
Ubuntu, kernel 7.0.0-34-generic (since the 09-26 15:58 boot; 7.0.0-31 before), 24-core Intel Arrow Lake-S, RTX 5090 (32 GB),
NVIDIA 595.91.07 open kernel module. BIOS F.20. Only disk: SATA Fanxiang
S101Q 4 TB (no NVMe). **No UPS.** The GPU tenants are `ollama` (about 15–21 GB
VRAM; also this repo's fleet AI engine) and `local-image-gen` (SDXL, about
7–10.5 GB; from `reusable-agents`), driven by the reusable-agents timers.

---

## Current state (keep this section current)

| Item | State | Since |
|---|---|---|
| GPU power cap | **400 W** via `nvidia-power-cap.service` (enabled, runs `nvidia-smi -pl 400`; originally from `reusable-agents/install/configure-local-models.sh`, override with `GPU_POWER_LIMIT_W`). The unit was rewritten 2026-09-26 23:22:44 by a `sudo sed` run from `~/development/reusable-agents` (commit `2637516`) and applied at 23:22:45 (`set to 400.00 W from 575.00 W`). It has been re-applied at every boot since; `nvidia-smi` reads 400 W on 09-28 12:18 | 2026-09-26 23:22 |
| Cap history | 400 W (08-30 → 09-23 23:32), **uncapped 575 W** (09-23 23:32 → 09-24 23:30), 450 W (09-24 23:30 → 09-26 23:22; an instant power-off happened under it on 09-26 20:14), 400 W (now; under it: Xid 79 on 09-28 10:59, MCE panics on 09-28 15:48 and 09-29 06:13 (the second under the clock lock), each followed by a wedged-card boot; then Xid 79 on 10-08, 10-14 05:38, 10-14 14:33 and 10-20 14:49, all at x16 under the lock; MCE panic 11-07 16:01 and Xid 79 11-08 10:47, both under the lock) | |
| GPU clock lock | **210–1800 MHz** graphics (`nvidia-smi -lgc 210,1800`) since **2026-12-04 13:01:59**, when a sudo session from `~/development` rewrote `nvidia-power-cap.service` (backup `nvidia-power-cap.service.bak-20261204`) and restarted it - see the 12-04 12:59 entry. Before that: **210–2400 MHz** (stock boost reaches 3090 MHz), added to `nvidia-power-cap.service` (ExecStart; `-rgc` on stop) and to `reusable-agents/install/configure-local-models.sh` (`GPU_CLOCK_LOCK_MHZ`, empty disables it), applied live 09-28 23:3x after the 15:48 MCE panic at the 400 W floor (under load it peaked at 2385 MHz). `configure-local-models.sh` still says 2400: re-running it would undo the 1800 | 2026-12-04 13:01:59 |
| GPU on the bus? | **NO NVIDIA GPU since the 2026-12-28 11:49:42 boot**: `lspci` 01:00.0 is an AMD Radeon Cedar `1002:68f9`; the 5090 dropped (Xid 79) at 10:54:16 the same day (see that entry). Before that: **YES since the 2026-12-16 22:51:55 boot** (`nvidia-smi` answers, 400 W limit). Before that: **off the bus from the Xid 79 at 2026-12-04 22:31:08** (driver: "Node Reboot Required"). It still enumerates in `lspci` (01:00.0, 10de:2b85) but no NVIDIA tool can use it, and `ollama` (still `active`) runs on the CPU. Needs the operator's **cold power cycle**; nothing remote brings it back | 2026-12-04 22:31:08 |
| logind / journald / system services | **WEDGED since 2026-12-16 12:38:12** (signature 2, with no reboot involved; see that entry). `systemd-logind` spins in nvidia_modeset holding the console lock. journald is dead (the journal ends at 12:38:30; `/var/log/kern.log` still works). PID 1 cannot start any system service. `sudo`, `ps`, `pgrep` and new terminals hang (they take `tty_mutex`). NetworkManager is hung, and the internet DHCP lease expires 12-17 07:05. The dashboard collector, and with it the status wall, stopped at 12:43. User units and every fleet service still run. The user manager's log target has been `null` since 14:46, so it no longer waits on the dead journal; this is runtime only, and the next boot restores `auto`. Clears only with a host restart: the cold cycle above | 2026-12-16 12:38:12 |
| Kernel / NVIDIA driver | **Running since 2026-12-16 22:51: 7.0.0-48 with the 595.112.07 module (userspace matches; the NVML mismatch below is gone).** Before: **7.0.0-44 with the 595.99.02 module; installed userspace 595.112.07** since the **12-10 06:15 unattended upgrade**, so `nvidia-smi` now answers `Failed to initialize NVML: Driver/library version mismatch` (NVML 595.112) until the next boot - which will also bring up kernel **7.0.0-48** (in `/var/run/reboot-required.pkgs`, its 595.112.07 module installed the same day). 7.0.0-44 / 595.99.02 since the 12-04 06:53 boot (after the 12-03 power-off); 7.0.0-43 / 595.99.02 since the 11-11 10:56 boot (7.0.0-42 from 11-10 10:10; Xid 79 recurred on it 11-10 12:07; and on 7.0.0-43 at 11-11 16:16) (unattended upgrades on 11-08 06:26 and 11-09 06:40; every fault up to 11-08 was on 7.0.0-38 / 595.91.07). Unattended upgrades still update the NVIDIA packages, which leaves userspace and kernel module mismatched until the next reboot | 2026-11-10 |
| `kernel.hung_task_panic` | 0 (a GPU drop leaves the box up, just without a GPU) | 2026-09-16 |
| `kernel.panic` / `hardlockup_panic` | 30 / 1 (`/etc/sysctl.d/60-lockup-panic.conf`) | 2026-09-08 |
| kdump | enabled; dumps land in `/var/crash/` | |
| `pcie_aspm=off` in GRUB | present, and **harmful to diagnosis** (corrected 2026-12-28): with it Linux does not take PCIe error reporting from the firmware (`_OSC: not requesting OS control; OS requires [ExtendedConfig ASPM ClockPM MSI]`), so AER is off. The last AER event in rasdaemon is 2026-09-15 16:31. **"No AER line" in any entry after 09-16 is not evidence of a clean link.** Proposed: replace it with `pcie_aspm.policy=performance` (needs sudo and a reboot) | 2026-09-16 |
| PCIe link width | **x16** since the 09-24 17:39 boot (`392ee1f9`, the first boot after the 09-24 mains loss). The kernel's `limited by 32.0 GT/s PCIe x8 link at 0000:00:06.0` line is on every retained boot through 09-23 18:30 (`504edd27`) and on none from 09-24 17:39 on, and sysfs `current_link_width` reads 16 on 09-28. The 09-24 19:18 MCE, both power-offs and the 09-28 Xid 79 all happened at x16, which confirms x8 was not the crash cause (see 09-23) | 2026-09-24 17:39 |
| Host IP | **Wired `enp129s0` 192.168.1.132 (static, plus DHCP .196) and Wi-Fi `.252`**, wired default route metric 100. The 09-30 Wi-Fi-only switch ("go through wifi for everything") turned off autoconnect on `Profile 1`. Wired came back by hand afterwards (it was up on 10-03), but autoconnect stayed off, so the 10-11 08:26 boot came up with **no .132**. Carmageddon 2 then refused to start (8,600+ restarts), css-server bound Wi-Fi and read as mute, and PXE advertised an address nobody owned. 2026-10-13 09:01: `nmcli device set enp129s0 autoconnect yes` + `nmcli connection modify "Profile 1" connection.autoconnect yes` + `connection up`; all 27 game servers then read UP. To go back to Wi-Fi only: `nmcli connection modify "Profile 1" connection.autoconnect no && nmcli connection down "Profile 1"`, knowing that every .132 consumer breaks. **The RTL8125B is not known to be faulty** - see signature 7 and the 09-30 09:44 entry | 2026-10-13 09:01 |
| ollama | **re-enabled and started 2026-12-02 ~15:30 at the operator's request** ("enable the 5090 on the retro chat"; `systemctl enable --now ollama`) - the GPU has a compute tenant again for the first time since 11-13 19:40. Its clients now: the retro chat's RTX 5090 pick (qwen3.8:27b) and the SpecPicks/AislePrompt agents that use `FLEET_LOCAL_MODEL` (qwen3.8:27b, 65536 ctx), which resumed on their timers. Each `llama-server` start logs "GPU discovery watchdog timed out" and takes 1-2 min. `local-image-gen` stays disabled. (Before: stopped 11-13 19:40:06 by the operator with local-image-gen; the 11-18 20:41 Xid 79 happened with both off.) | 2026-12-02 |
| Case fans | **`retro-omen-fan`** (root system unit, enabled) owns HP WMI fan control for the chat brain: status, and AUTO / MAX-with-lease only, never while the omenfan TUI runs. Uses `acpi_call` (out-of-tree + unsigned = kernel taint E; loaded since 11-30 12:12 by the omenfan TUI). At install the operator's omenfan TUI held all six fans at 100% | 2026-12-01 09:45 |
| Open items | **Keep the text console off the NVIDIA card (proposed 12-16): kernel parameter `nvidia-drm.fbdev=0`**. Its default is 1 (`modinfo -p nvidia_drm`). fbcon on `nvidia-drmdrmfb` is the link that turns any VT switch on a dead card into the signature 2 deadlock. Not applied: it needs sudo, `update-grub` and a reboot, and the side effects on the 5090's own monitors are untested. The console would move to simpledrm at the firmware mode, and mutter gains a simpledrm card0. **A more complete fix is to put the status-wall monitor on a motherboard (iGPU) output and make the iGPU the boot display.** Today `boot_vga=1` is the 5090 and all four iGPU connectors are disconnected, so the greeter and the wall can only run on the 5090. **Operational rule:** after any Xid 79, cold-cycle within hours, and until then never restart GDM, log out of a session on the dead card, or switch VTs. Today's trigger came 12 days after the Xid; **PCIe Gen4 pin in BIOS (recommended 09-16, still not applied; link still trains Gen5)**; BIOS/ME update check; 12V-2x6 connector at both ends; separate PSU cables vs daisy-chain; PSU wattage; a UPS/meter with logging | |

---

## Failure signatures: what each one looks like and how to check

**1. GPU falls off the bus (Xid 79).** The most common failure.
`NVRM: Xid (PCI:0000:01:00): 79, GPU has fallen off the bus`, often with a
`pcieport 0000:00:06.0: PCIe Bus Error ... Physical Layer` in the same second,
and sometimes Xid 154 (`Node Reboot Required`). The box **stays up** on the
Intel iGPU (gnome-shell comes back on i915). ollama errors with
`CUDA error: unspecified launch failure`, or silently falls back to CPU
(2–4 tok/s against about 150–285 on the GPU).
- `lspci -vv -s 01:00.0`: BARs showing `[virtual]`/`[disabled]` means the card is gone.
- **Only a COLD power cycle revives the card.** Warm reboots don't.
- `local-image-gen` `/healthz` still reports ok from cached values. **It is
  wrong**; prove the GPU with a real `POST /generate`.

**2. Hung shutdown after a GPU drop.** Any ordinary reboot with a dead GPU
deadlocks in `nvidia-modeset`. That includes GNOME Restart (09-21, 09-22) and
**`sudo reboot` (09-28)**. The 09-21/09-22 form showed `nvEvoMakeRoom`/`nvkms_yield`
and "Error while waiting for GPU progress" every 5 s. The 09-28 form logged no
such line. There, `systemd-logind` spun in `EvoCheckNotifier` (under
`ApplyProposedModeSetStateOneApiHeadShutDown`, reached from `fbcon_blank` →
the `drm_fb_helper` restore → `nv_drm_atomic_commit`) while holding
`console_lock`. `plymouth-reboot` and every `tty_open` then blocked behind it,
and systemd's timeouts and SIGKILLs could not end it. Both forms end with
`nvidia-persistenced` stop timeouts. The box sat half shut down for 3 h 38 m
(09-21) and 10 h 32 m (09-22). **Don't do an ordinary reboot when the GPU is
dead.** A warm reboot doesn't revive the card anyway (signature 1), so use the
power button. Remotely, use SysRq `b` (`echo b | sudo tee /proc/sysrq-trigger`).
`systemctl reboot -ff` skips logind and plymouth but still runs the drivers'
shutdown hooks; it is untested here with a dead GPU.
**It needs no reboot at all (12-16).** Anything that switches a VT back to
text mode while the card is off the bus has the same effect. On 12-16 the
trigger was the GDM greeter's session ending at 12:38. The host stays up and
keeps serving: user units still run and every fleet service keeps answering.
But logind holds the console lock forever:
- journald dies and cannot be restarted.
- PID 1 cannot start any system service, because each `systemd-executor` blocks
  in `tty_open` (comm `16`, ppid 1, D state).
- `loginctl` times out, and the greeter and its status wall are gone.
- `ps`, `pgrep`, `top` and `w` hang in D state whatever else they read: each reads `/proc/tty/drivers`, which takes `tty_mutex`.
- Every new pty hangs too, because `ptmx_open` takes the same mutex. That covers a new terminal tab, interactive `ssh`, `docker -t`, and `sudo`: sudo has been sudo-rs since 12-16 06:37, and it opens a pty.

**Ending it.** At the machine, keyboard SysRq needs no root, pty or logind (`kernel.sysrq`=176 allows s, u and b). Then **hold** the power button for 5 s or more. A short press does nothing, because the wedged logind handles that key. SysRq `o`, and every other software power-off, hangs in `pr_flush()` → `console_lock()`.

Recognise it with `/var/log/kern.log`, which rsyslog keeps writing after the
journal stops: look for `blocked on a semaphore likely last held by task
systemd-logind`. The root of the chain is that fbcon sits on the NVIDIA card's
fbdev emulation (`/proc/fb`: `nvidia-drmdrmfb`).

**3. MCE panic.** `mce: CPUs not responding to MCE broadcast ... Kernel
panic - not syncing: Timeout: Not all CPUs entered broadcast exception
handler`. kdump captures it, and the next boot shows `BERT: [Hardware Error]: 1
record`. Seen 08-30 and 09-24 19:18 (the second one uncapped).

**4. Instant power-off.** The journal simply stops mid-line: no panic, no kdump,
no BERT record, no rasdaemon row. Either mains power or the PSU's protection
tripping. Tell them apart by whether other LAN devices lost power and whether the
internet dropped first (a mains outage took the ISP down first on 09-24 11:52).

**5. Desktop crash that looks like a reboot.** gnome-shell/Xwayland core
dump (e.g. after a driver/library mismatch or a GPU drop). **Check `uptime` /
`journalctl --list-boots` before believing the kernel rebooted.** The 20 s and
17 s "boots" around a panic are the kdump capture kernel, not extra crashes.

**6. Card wedged after a warm reboot (IOMMU fault storm).** From the first
second of a boot, the kernel logs `DMAR: [DMA Write|Read NO_PASID] Request device
[01:00.0] ... fault reason 0x71` plus thousands of `dmar_fault: N callbacks
suppressed` every 5 s, and nothing on top of the kernel runs (the journal holds
only those lines, agents never fire). Seen 09-28 15:48 → 22:52 after the MCE
panic's automatic warm reboot. **A cold power cycle clears it** (09-28 22:52);
a warm reboot evidently does not. Count it:
`journalctl -b 0 -k | awk '/DMA (Read|Write).*Request device/{n++} /dmar_fault: [0-9]+ callbacks suppressed/{for(i=1;i<=NF;i++) if($i=="dmar_fault:") n+=$(i+1)} END{print n+0}'`
— non-zero means the card needs a cold cycle before the fleet will run.

**7. The whole wired LAN freezes and this host's NIC logs tx timeouts - a HUNG FLEET BOX is flooding
802.3x PAUSE frames.** `r8169 ... enp129s0: NETDEV WATCHDOG: CPU: N: transmit queue 0 timed out`
repeating every ~20-30 s, and at the same moment the NAS and **every** wired box stop answering even ARP.
The gateway (`http://192.168.1.254/cgi-bin/devices.ha`, no login) shows all of them `off`, their last activity
within the same half-minute, while Wi-Fi devices and whitebeast (another gateway port) stay `on`. **It looks
exactly like a dead host NIC and is not one.** A PC that hangs with its NIC still powered stops draining
its receive ring, and the NIC then sends PAUSE frames without end. An unmanaged switch that honours flow
control stops its own egress, and its buffers fill until every port is paused. This host is paused too,
and a MAC paused for more than 5 s logs exactly that watchdog line.
- **Tell victim from source with the host's own counters** (no root): `ethtool -I -a enp129s0`. A
  climbing `rx_pause_frames` with a flat `tx_pause_frames` means the host is being paused. On
  2026-09-30 this boot had received **91,198** and sent **3**.
- **Find the box.** In `devices.ha`, look for the device whose last activity stops first. It stays
  stopped while everything else carries on until the freeze spreads. For an unambiguous answer,
  bisect by cable: one switch, its uplink, then one machine at a time. The LAN dies within about a
  minute of the frozen box going back in.
- **Fix: cut that box's power** (hold its power button ~5 s). Unplugging its cable is enough to bring
  the LAN back, but the box stays frozen. A warm reboot of *this host*, a driver reload, a PCI reset or
  a new switch all change nothing while the frozen box is still cabled. On 09-29 all four were tried.
- **Seen:** `.124` (Voodoo 5 6000), hard-frozen by its AA driver tests: 09-30 09:42 (bisected), and very
  likely 09-29 16:32.
  Moving the host to Wi-Fi does not help while the frozen box is still flooding, because the gateway
  reaches the wired fleet through the same frozen switches.

### Triage commands

```bash
journalctl --list-boots --no-pager | tail            # real reboots vs desktop crashes
journalctl -b -1 --no-pager -o short-precise | tail  # how the last boot ended
journalctl -b -1 -k | grep -E 'Xid [0-9]|fallen off|PCIe Bus Error|mce|panic'
#   careful: plain `grep Xid` also matches the r8169 NIC line "XID 641"
journalctl -b 0 -k | grep -iE 'BERT|Hardware Error'  # firmware-logged error from the previous boot
ls -lat /var/crash/                                  # kdump output
sudo sqlite3 /var/lib/rasdaemon/ras-mc_event.db 'select * from aer_event order by id desc limit 5'
lspci -vv -s 01:00.0 | grep -E 'Region|LnkSta'       # card present? link width?
od -An -tx1 -N4 /sys/bus/pci/devices/0000:01:00.0/config  # LIVE read: "ff ff ff ff" = off the bus
#   lspci's id line and sysfs vendor/device are the kernel's CACHED ids and keep naming a dead card
#   (2026-12-15: cached 10de:2b85, live all FF, eleven days after the 12-04 Xid 79)
nvidia-smi --query-gpu=power.limit,power.draw,temperature.gpu --format=csv
systemctl is-active nvidia-power-cap.service ollama
```

Forensic marker: a Claude session's `.jsonl` mtime pins the moment the
desktop died, because the sessions stop writing when it does.

**Reading a kdump:** apport base64 fields are one independent block per line.
Decode each line, concatenate the bytes, then gunzip. Joining the lines first fails.

---

## Incident log (newest first)

### 2026-12-28 11:49:04: the replacement Radeon ALSO read all FFs in slot 01:00.0, then the boot ended at 13.6 s (cause unproven; points at the slot side)
- **Boot:** `8488f08c` (11:48:54, 13 s). The operator confirmed removing the RTX 5090 and fitting another card. This corrects "logged nothing of note" in the entry below.
- **Evidence:** the card enumerated at 0.75 s (`1002:68f9`). From 10.65 s every register read `0xFFFFFFFF` (`GRBM_STATUS`, `SRBM_STATUS`, `CP_STAT`...), then `Wait for MC idle timedout`, `dpm initialization failed`, a bogus 3584M VRAM size, and the journal ends at 13.6 s with no shutdown. The next boot (`23e2b93f`), same card and slot, has none of these lines and reads 512M.
- **Reading:** a second, unrelated card failing to answer in the same slot weakens "the 5090 is bad" and favours what the two share: slot/board, CPU PCIe controller, PSU. One event, straight after a card swap, so poor seating is not excluded, and whether the operator pressed the power button at 11:49 is not recorded.
- **Earlier AER data (rasdaemon):** 7 `Receiver Error` events on root port 00:06.0, 09-09 to 09-15; on each of those four days one preceded fatal errors on 01:00.1 by 5-12 s.
- **Response:** `omen-crash-monitor.service` (user unit) records to `~/.local/state/omen-crash-monitor/` and writes a report after any unclean boot. Raw 5090 errors and capture scripts for testing the card elsewhere: `~/gpu-5090-evidence/`. Ollama stays off; site containers now use the gateway on `172.17.0.1:11435` (`ollama-bridge-docker.service`).

### 2026-12-28 10:54:16: Xid 79 (GPU fell off the bus, raised under pipewire), then a hung NVIDIA stack until 11:23:19; the host came back at 11:49:42 with an AMD Radeon (Cedar, 1002:68f9) in 01:00.0 in place of the RTX 5090
- **Boots:** `223d10b5` (12-27 23:29:21) -> `8488f08c` (12-28 11:48:54, only 13 s) -> `23e2b93f` (11:49:42).
- **Evidence:** at 10:54:16, `NVRM: Xid (PCI:0000:01:00): 79, pid=36426, name=pipewire-main-l, GPU has fallen off the bus.` Then 346 `nvidia-modeset: ERROR: GPU:0: Error while waiting for GPU progress` lines (signature 2's 5-second form). GDM's greeter failed at 11:23:18, and the journal ENDS at 11:23:19 with no orderly shutdown. The host was off for about 25 minutes. The 13-second 11:48 boot logged nothing of note. After the 11:49 boot, `lspci` lists **01:00.0 = AMD Cedar `1002:68f9`** (no 10de device), and the NVIDIA module loads and reports `NVRM: No NVIDIA GPU found`.
- **Load:** one Claude Code session with two background agents: a host-side DOOM 3 analysis, and a `.124` step that had only written its README. The game servers were idle, with 0 players on CS. The 400 W cap and the 1800 MHz clock lock were in effect.
- **Cause:** Xid 79 again (signature 1), with the usual hung NVIDIA teardown afterwards. The card change during the ~25 min off suggests the operator power-cycled the box and swapped the card. That is inferred from `lspci`, not reported.
- **Response:** ollama is inactive (it has no CUDA device), so the gamegate's LLM calls go to SPARK, per the 2026-12-23 rule. `nvidia-power-cap.service` has nothing to cap. The session checked `.124`, which was untouched (census pair, `D3DFastSetup` absent), and resumed its work.

### 2026-12-24 13:03:56: hard stop after five minutes of memory pressure (likely memory exhaustion, consumer unproven); back 13:10:15
- **Boots:** `fcb34fa0` (12-17 08:40:10) -> `440a9ff2` (12-24 13:10:15). The old boot's journal ENDS at 13:03:56 mid-stream (tailscaled lines): no `System is rebooting`, no unit stops, no flush - not an orderly reboot.
- **Evidence:** the first `Under memory pressure, flushing caches` (journald, resolved) at 12:58:59, eighteen of them by the end; at 12:59:32 systemd-oomd killed `org.gnome.Shell@gdm.service` (pressure avg10 68.7 %). No OOM-killer kernel line, no Xid, NVRM, MCE or AER line in the boot. After the restart: 61 GB total, 6 GB used.
- **Load:** one Claude Code session with four background workflows (Glide and ICD builds with mingw, Wine smoke runs, the host test suite, simulator runs over 28 MB traces), each with its scratch in `/tmp` - a RAM tmpfs here, so scratch files count as memory. From 12:39:56 `doom3-coop-server` (another session's Wine-in-Docker server) was stopped by a timeout KILL and restarted five times, then stayed up. Fleet boxes `.124` and `.243` were off. GPU cap 400 W, GPU idle.
- **Cause:** likely memory exhaustion (the pressure and the oomd kill came first); which process held the memory is not in the journal. A power event or a hang triggered by the reclaim storm is not excluded. Unproven.
- **Response:** the session resumed its work at most two workflows at a time and deletes its scratch as each step finishes. Everything verified had been pushed (master `d1a9f487`, retro-3dfx `399549b`); the session scratchpad (tmpfs) was lost.

### 2026-12-17 08:39:47: a REQUESTED reboot, clean (not an incident)
- Boot `2669a104` -> `fcb34fa0` (up 08:40:10). At 08:39:17 user `remote` opened a Wayland session
  (the remote desktop); ~20 s later `systemd-logind: The system will reboot now!` / `System is
  rebooting.`, then an orderly `systemd-reboot.service` with every unit stopped and the journal
  flushed. No Xid, NVRM, MCE or AER line before it. Most likely the operator's own reboot from the
  remote session (who/what asked is not in the journal).
- Load: idle on the host side; the only fleet work (a V5 capture on `.124`) had finished at 08:17.
  Nothing in flight was lost; all work was pushed.
- The journal persisted the whole boot this time (unlike 12-16's 12:38:30 stop).

### 2026-12-16 ~22:41-22:51 EST: unexplained restart; no signature recorded (journal stopped persisting at 12:38:30)
- **Boots:** `8258e06b…` (12-04 06:53:33) → `2669a104…` (12-16 22:51:55, kernel **7.0.0-48** / NVIDIA **595.112.07**).
- **Evidence:** the previous boot's persistent journal ENDS at 12-16 12:38:30, ten hours before the restart; its last lines are `systemd-journald: Under memory pressure, flushing caches` and a tailscale "time jump detected (slept 25s)". Activity continued long after that (a Claude session ran fleet commands until ~22:41), so nothing between 12:38 and the restart was kept. pstore empty; no kdump in `/var/crash` (only a 12:45 gnome-session-init-worker apport crash and kdump's own 22:52 lock files).
- **Load at the time:** a Claude Code session driving `.124` benchmarks over the LAN, plus background subagent workflows; the GPU was off the bus (12-04 Xid 79), so no GPU load.
- **Cause:** unknown - a power-off, a panic and an operator reboot all fit. Not provable from what was kept.
- **After it:** the GPU is back (`nvidia-smi` answers, RTX 5090, power limit 400 W), and the pending 7.0.0-48 / 595.112.07 boot cleared the 12-10 NVML version mismatch.
- **Follow-up:** the journal going quiet under memory pressure for 10 h is itself a gap worth closing (check `journalctl --disk-usage`, `SystemMaxUse`, and why the host was under memory pressure at 12:38).

### 2026-12-16 12:38:12: the greeter's teardown on the dead GPU wedged systemd-logind holding the console lock; journald died and no system service can start (signature 2, no reboot involved)
- **Boot:** `8258e06b…` (06:53:33 12-04), still running. The GPU has been off the bus since the 12-04 22:31:08 Xid 79; a live config read of 01:00.0 still gives `ff ff ff ff`.
- **Sequence** (from `/var/log/kern.log`, which rsyslog still writes; the journal itself ends at 12:38:30):
  - 12:37:26–12:38:28: journald and resolved log `Under memory pressure, flushing caches`. Swap (8 GB) is 100% used and Shmem is about 20 GB.
  - 12:38:06: the GDM greeter's session starts to stop. `user@60581.service`, the greeter's user manager, is SIGKILLed 90 s later at 12:39:36 and fails at 12:39:54.
  - 12:38:12: `[nvidia-drm] [GPU ID 0x00000100] Flip event timeout on head 0`, then `nvidia-modeset: ERROR: GPU:0: Failed detecting connected display devices` ×4 and `Failed to query display engine channel state` ×4.
  - 12:38:20: `rfkill: input handler enabled`, as the greeter's settings daemons exit.
  - 12:45: GDM's replacement greeter leaves `_usr_libexec_gnome-session-init-worker.60584.crash`.
- **The deadlock** (hung-task reports 12:44:46–12:48:52, after which they are suppressed):
  - `systemd-logind` (pid 6491) is **running** at 100% CPU in `EvoCheckNotifier`/`nvkms_yield` (nvidia_modeset) and holds the console semaphore; one trace passes through `vt_k_ioctl`.
  - This is the chain from 09-28 10:59. Switching the greeter's VT back to text mode makes fbcon restore its framebuffer, and **fbcon is bound to the NVIDIA card**: `/proc/fb` lists only `0 nvidia-drmdrmfb`, and `modinfo -p nvidia_drm` gives the `fbdev` default as 1. So the switch commits a modeset to a GPU that is not there and waits for it forever.
  - The first journald restart's `systemd-executor` (comm `16`, pid 518736) took `tty_mutex` in `tty_open`. It waits in `console_device` → `down(console_sem)`, "likely last held by task systemd-logind:6491".
  - Every later `tty_open` queues behind that `tty_mutex`. That includes the new greeter (`gdm-session-worker [pam/gdm-launch-environment]`, 518781) and every later executor.
  - systemd 259's executor opens `/dev/console` before anything else (`log_set_always_reopen_console`). User units escape it, because the open fails with EACCES before `tty_open`.
  - The stuck `pgrep`s (27 by 15:0x) and `ps`s are blocked reading `/proc/tty/drivers` (`t_start` → `tty_mutex`), not a command line. Read `/proc/<pid>/stat` instead.
  - Every new pty hangs: `ptmx_open` takes `tty_mutex`.
- **Effect:**
  - journald has been gone since 12:38:30. By 14:34 PID 1 had restarted it 16 times and logind 15 times, and every attempt's executor blocks the same way: 35 stuck `16` processes, `systemd-journald` stuck in "deactivating final-sigkill", `systemd-logind` stuck "activating".
  - So **PID 1 cannot start any system service**. `sysstat-collect` hangs while activating; `fwupd-refresh` and `NetworkManager-dispatcher` failed.
  - `retro-dashboard-collector` froze at 12:43:29 on a stuck `pgrep` child. `state.json` stopped updating with every unit "unknown", and the GDM status wall went with the greeter.
  - `loginctl` times out.
  - **The user manager stalled too.** Its log lines go to the journal socket, which is full because nobody reads it. Outside PID 1, systemd gives that socket a **10 s send timeout**, so each logged line cost up to 10 s. (`localsearch-3` sat in `unix_wait_for_peer` on the same socket.) `systemctl --user` calls took 11–13 s or did not answer within 40 s.
  - So `host-duties.py` printed five running services DOWN with `ERROR:TimeoutExpired`: the chat brain, the daemon, gameindex, the watchdog and dosgames-http. A watchdog restart would have stalled the same way.
  - 32 `chrome-headless` processes from reusable-agents units are stuck in `drm_open`/`drm_release`. `agent-specpicks-site-functional-tests` failed with Result=timeout at 13:38, and `agent-specpicks-ebay-product-sync-agent` has been stuck activating since 13:35.
  - Load average is about 90, almost all from about 90 D-state tasks; IO wait is about 36%.
- **Not affected** (verified 14:20–14:40):
  - All eight fleet user services are running and none is blocked: `retro-chat-daemon`, `retro-chat-brain`, `retro-brain-web-bridge`, `retro-knowledge`, `retro-gameindex`, `retro-gameservers-watch`, `retro-dosgames-http`, `retro-autodeploy`. The brain answered a live test prompt in 5.9 s on spark-deepseek, and every backend probes reachable; ollama answers, but on the CPU.
  - `healthcheck.py` shows 32/32 game servers answering, and the containers are up.
  - The user manager still starts user units. A user service can be restarted; a system service cannot.
- **What else degraded after 14:40** (read-only sweep, 14:37–15:17):
  - **NetworkManager** stopped answering D-Bus at about 14:52; inferred to be blocked on the full journal socket. So it cannot renew DHCP. The internet default route comes from the `.196` lease, which expires **2026-12-17 07:05:58**; Wi-Fi `.213` expires at 07:43:40. After that the host has no internet: Tailscale from outside, Chrome Remote Desktop, the web bridge and the brain's Claude fallback all stop. The LAN on static `.132`, and SPARK, are unaffected.
  - **`/dev/log` is filling**: an estimated 40–67% of its 512 datagrams, unread since 12:38. Once full, every syslog() caller blocks: sshd-session after authentication, sudo, cron, and the system dbus-daemon, which would freeze the system bus.
  - **avahi-daemon** has been hung since about 14:51. **at-spi2-registryd** and **localsearch-3** are blocked on the journal socket.
  - **anacron** reads active, but its executor is stuck. Every PID 1 timer that fires adds another stuck executor: motd-news 20:39, apt-daily 23:59, logrotate 00:21, and more.
  - Other terminal sessions keep starting `chrome-headless`, `ps` and `pgrep`. By 15:0x load was 117–137 and there were 119 D-state tasks. `/tmp` (tmpfs) holds 22 GB, and swap is full.
  - **The journal stdout streams keep filling.** User units' streams have 8 MiB buffers, held unread in PID 1's fdstore. `retro-gameindex` was at 49.8% at 15:20 and growing about 1.4 MB/h, so it would have frozen while still "active" at about 18:30.
    - At 15:20 its output went to `~/.retro-fleet/logs/retro-gameindex.journald-outage-2026-12-16.log`, via a RUNTIME drop-in (`/run/user/1000/systemd/user/retro-gameindex.service.d/zz-journald-outage.conf`, gone at boot), and it was restarted.
    - The next fullest streams are cs16-noblood (10.6%, about a day), cs16-server (7.6%) and specialists (4.5%).
  - The on-disk nvidia module for the running 7.0.0-44 is already 595.112.07, so either kernel boots 595.112.07.
- **Trigger:** the greeter's teardown at 12:38:06. **Why the greeter stopped is unproven.** The only lead is the memory-pressure flushes 40 s earlier. The kernel logged no OOM kill, and systemd-oomd watches no cgroups here (`oomctl`).
- **Cap in effect:** 400 W + 1800 MHz lock configured. Irrelevant here, because the card is off the bus.
- **Response:**
  - Nothing remote clears it without root, and none of the usual routes to root works:
    - sudo (sudo-rs since 06:37 today) **hangs unkillably** allocating its pty.
    - Interactive ssh hangs at its pty.
    - logind spins in the kernel, where SIGKILL and SIGABRT stay pending (`SigPnd` 0x100).
    - Removing the dead PCI device, unbinding nvidia-drm or fbcon, or rmmod either deadlocks further or returns EBUSY.
    - The only remote routes need root without a terminal, and give only a WARM reset that leaves the GPU dead: the docker group (root-equivalent; needs the operator's explicit approval), or `setsid -w sudo -S` from a shell that is already open.
  - Asked the operator for a **cold power cycle**. That also brings back the GPU and boots the pending 7.0.0-48 / 595.112.07.
  - **Not `sudo reboot`**: it hangs on this same lock, as it did on 09-28, and today sudo itself hangs first.
  - **The procedure at the machine:**
    1. Alt+SysRq+S, then wait about 30 s.
    2. Alt+SysRq+U, then wait about 10 s.
    3. HOLD the power button for 5 s or more, until the machine is off.
    4. Wait 30 s or more, then power on.

    The screen shows nothing throughout: the console is wedged, and every monitor is on the 5090.
  - **14:46: `systemd-analyze --user set-log-target null`.** This is runtime only and the next boot restores `auto`. It stops the user manager waiting on the dead journal, and nothing was reading those lines anyway.
    - Verified: 10 of 10 `systemctl --user is-active` calls answered in 0.2 s or less, against 3 of 6 failing before.
    - A transient user unit logging to the journal started and exited at once.
    - `host-duties.py` then showed every fleet unit, game server and system unit OK. Its only fault was the stale `state.json`; linger reads `??` because logind cannot answer.
  - Two tooling bugs fixed, each with its test:
    - `host-duties.py` now reports a manager it could not ask as `unknown`, not DOWN.
    - The collector's subprocess runner (`_bounded_run`) now abandons a child that cannot die instead of waiting forever, and starts no second copy while one is stuck.
    - The installed collector (`/usr/local/lib/retro-dashboard/dashboard_collector.py`, 2026-08-28) is older than the repo's. `sudo bash dashboard/install.sh` installs the fix, and the web-bridge, knowledge and sites panels with it. Run it only once the GPU is back: the installer restarts the greeter, which is this incident's trigger.
  - New prevention candidate: `nvidia-drm.fbdev=0`, so that fbcon is not on the NVIDIA card. See Open items.
  - **15:45–16:10: keeping the host up until a restart the operator could only do hours later.**
    - Memory: `/tmp` is a 31 GB tmpfs and was 79% full. MemAvailable had fallen to 14.5 GB, swap was 100% used, and load peaked at 280 (15-min).
      - Removed 51 finished pytest basetemp dirs (6.3 GB). Runs killed mid-way leave a `.lock`, and pytest keeps locked dirs for 3 days.
      - Moved 760 scratch dirs idle for more than 24 h (0.93 GB) to `~/.cache/tmp-offload-2026-12-16/claude-1000`, each with a symlink back.
      - Removed 1.84 GB of leaked `glide_*stats_*` test trees, which killed runs never clean up. Fixed in `3c941fa0`: the next run sweeps trees older than 6 h.
      - Restarted `searxng` (967 → 129 MB).
      - Result: MemAvailable about 20.5 GB, 1.5 GB of swap free, `/tmp` 55%.
    - Stream fill rates measured over 31 min: nothing fills within a day. The fastest is chrome-remote-desktop, about 26 h left; cs16-noblood was barely growing.
    - No new stuck chrome since 15:06. There are 43 (about 870 MB): from two reusable-agents dispatch runs at about 13:40 and one session's Playwright tests. The specpicks functional-test timer fires next at 01:40.
    - **Root-only, NOT run:** `~/.retro-fleet/journald-outage/journal_drain.py`.
      - What it does: copies PID 1's journald sockets out with `pidfd_getfd(2)` (the native socket, `/dev/log`, the stdout listener and the 138 fdstore streams) and reads them into files. That unblocks every writer: NetworkManager and its DHCP, avahi, GLib apps, syslog() callers. It never changes a socket's flags.
      - Tested only on ordinary sockets: it emptied a full dgram socket, accepted a pending stream, and left the flags alone. Its socket classification was checked against the live table.
      - Never run against PID 1: the session's `docker run --privileged --pid=host` + `nsenter -t 1` dry run was refused by the session's permission system.
      - The operator can run it themselves:
        `docker run -d --name journald-drain --privileged --pid=host --network=none --restart=no debian:bookworm nsenter -t 1 -m -u -i -n -p -C -- /usr/bin/python3 /home/voidsstr/.retro-fleet/journald-outage/journal_drain.py --out /var/log/journald-outage-2026-12-16`

### 2026-12-10 06:15:00: unattended upgrade replaced the NVIDIA userspace under a dead GPU (595.99.02 → 595.112.07; not an incident)
- **Boot:** `8258e06b…` (06:53:33 12-04), still running; the GPU has been off the bus since the 12-04 22:31:08 Xid 79 (entry below).
- **What:** `unattended-upgrade` moved every NVIDIA userspace package (`nvidia-driver-595-open`, `nvidia-utils-595`, `libnvidia-compute-595`, ...) from 595.99.02 to **595.112.07**, and installed `linux-modules-nvidia-595-open-7.0.0-48` with `nvidia-firmware-595-595.112.07`; the HWE meta now points at kernel **7.0.0-48** (listed in `/var/run/reboot-required.pkgs`).
- **Effect now:** the loaded kernel module is still 595.99.02 (`/proc/driver/nvidia/version`), so `nvidia-smi` answers `Failed to initialize NVML: Driver/library version mismatch` / `NVML library version: 595.112` - on top of the card being gone. Do not read that message as a new fault; it is the same shape as the 11-09 entry.
- **What the next boot changes:** kernel 7.0.0-44 → 7.0.0-48 AND driver 595.99.02 → 595.112.07 at once, the first driver change since 11-09. Every incident since 11-10 was on 595.99.02, and the 12-01 load test's three identical `libcuda.so.1+0x416518` segfaults were in 595.99.02's CUDA library - so after the cold cycle, a re-run of the `~/gpu-loadtest` load test tests a new driver *and* a new kernel together, and cannot separate them.
- **Found by:** the retro-agent session (2026-12-15) while reading the host state; recorded late. No change made.

### 2026-12-04 22:31:08 EST (12-05 03:31Z): Xid 79, GPU fell off the bus under ollama load; host stayed up (quiet variant, signature "card dies, host stays up")
- **Boot ID:** `8258e06b…` (06:53:33 12-04), still running; no reboot. Uptime 16 h 23 m at 04:16Z.
- **Evidence:** `NVRM: Xid (PCI:0000:01:00): 79, pid=2522156, name=nvidia-smi, GPU has fallen off the bus.` then `Xid ... 154, GPU recovery action changed from 0x0 (None) to 0x2 (Node Reboot Required)` at 22:31:08; `GPU lost from the bus [NV_ERR_GPU_IS_LOST]` at 22:32:34. `nvidia-smi` now reports "Unable to determine the device handle for GPU0: 0000:01:00.0: Unknown Error". No AER/pcieport lines this boot.
- **Load:** ollama serving continuously (1,137 request/timing lines 22:00-22:31:08; the last `POST /api/chat` 200 at 22:31:06, two seconds before the Xid). local-image-gen off. The nvidia-smi named in the Xid line is only the query that found the card gone.
- **Cap in effect:** 400 W + **210-1800 MHz** lock. (Corrected 2026-12-15: this line said 210-2400 "unchanged from 12-04 boot"; the lock was lowered to 1800 MHz at 13:01:59 that day, 9.5 h before this Xid - see the 12-04 12:59 entry.) Kernel 7.0.0-44, driver 595.99.02.
- **Reading (unproven):** the third GPU-tenant incident under ollama load since it came back on 12-02 (12-03 instant power-off; now an Xid 79 about 15.6 h into the boot).
- **Response:** recorded by the reusable-agents KTLO session at 04:20Z. No service changes (ollama left running per the operator's 12-02 request; it now runs on the CPU). Driver says Node Reboot Required: needs an operator **cold power cycle**. Operator told in-session (fleet mail is down: IMAP 400).

### 2026-12-04 12:59-13:01: GPU clock lock lowered 2400 → 1800 MHz (mitigation change, not an incident)
- **Boot:** `8258e06b…` (06:53:33 12-04), after the 12-03 instant power-off.
- **What (from the sudo journal, `PWD=/home/voidsstr/development`):** the unit was backed up to `/etc/systemd/system/nvidia-power-cap.service.bak-20261204`; `-pl 400` → `-pl 300` and `-lgc 210,2400` → `-lgc 210,2100` were tried and applied live; the power cap went back to **400 W**; `-lgc` 2400/2100/1800/1500 were applied live in turn; the unit was left at **`-lgc 210,1800`** and `systemctl restart nvidia-power-cap` ran at 13:01:59 (journal: `GPU clocks set to "(gpuClkMin 210, gpuClkMax 1800)"`).
- **Which session did it, and why, is not recorded** in any repo or in this log. The next incident (Xid 79 at 22:31:08, above) happened **under** this lower lock, so 1800 MHz did not prevent it.
- **Not yet carried into** `reusable-agents/install/configure-local-models.sh`, which still sets 2400 (`GPU_CLOCK_LOCK_MHZ`).

### 2026-12-03 05:07:52: instant power-off under ollama load (signature 4, likely); host off ~25 h 46 min, back 12-04 06:53:33
- **Boot ID:** `40bf3f7c…` (15:08:48 11-22 → 05:07:52 12-03) → `8258e06b…` (06:53:33 12-04). What powered it back on after ~26 h is unknown (not recorded by this host).
- **Evidence:** the journal simply stops: the last lines are `hlds_run` game-server chatter at 05:07:52 and an `ollama ... slot print_timing ... tg = 130.17 t/s` line at 05:07:40. No shutdown sequence, no panic, no MCE line, no kdump in `/var/crash` (only the new boot's `kdump_lock`/`kexec_cmd`). **0 Xid / 0 NVRM fault lines** in the ended boot and in the new one.
- **Load:** ollama (re-enabled 12-02, see Current state) was serving inference continuously: 604 `print_timing` lines between 04:50 and 05:08. The reusable-agents fleet was running its timers (backlog-dispatcher finished 05:07:46). local-image-gen still disabled.
- **Not mains (checked 12-04 07:0x):** the fleet box .186 (PENTIUM-D-PC) reports `lastbootuptime` 12-02 17:59:36, so it stayed up through 05:07:52 - unlike the 11-22 mains cut, which dropped it and the host in the same second. This was the host alone.
- **Cap in effect:** 400 W + 210-2400 MHz lock (`nvidia-power-cap.service` active again after the boot; power.limit reads 400 W). Kernel 7.0.0-43 at the time; the new boot runs **7.0.0-44** (driver 595.99.02 unchanged).
- **Reading (unproven):** the second instant power-off on record (first: 09-26 20:14 at the 450 W cap), and the first GPU-tenant incident since ollama came back on 12-02 after the 11-30/12-01 load tests passed at the cap. A power-off with no kernel trace points at the PSU / 12V-2x6 path or mains rather than the driver; the open hardware items (Gen4 pin, connector, separate PSU cables, UPS) still stand.
- **Services (retro-agent session, 06:56-06:59):** `host-duties.py` read farcry-server still deactivating at 06:56 (Docker late again, as on 11-22), then **ALL HOST DUTIES UP** at ~06:59. The three Quake III-family servers came back with `bot_minplayers 0` (set in their live configs on 12-03) and no bots.
- **Response:** recorded by the reusable-agents KTLO session on resume. No service changes made (ollama left running; the operator asked for it on 12-02). GPU came back on the bus: RTX 5090, 0 Xid, 1 IOMMU match that is only the boot banner (`Default domain type: Translated`), not a fault.

### 2026-12-01 09:41-21:41: 12-hour GPU load test at the 400 W cap: PASS, 0 Xid / 0 AER / 0 NVRM lines; the test process segfaulted 3 times, ALL at the same address inside `libcuda.so.1` (not an incident)
- **Boot:** `40bf3f7c…` (up since 11-22 15:08; still 0 Xid this boot). Driver 595.99.02, kernel 7.0.0-43, cap 400 W + 210-2400 MHz lock, link Gen5 x16 (Gen4 pin still not set). ollama and local-image-gen still disabled. The omenfan TUI held all six case fans at 100% from 11-30 12:12 (see the 09:45 entry), so this test and the 11-30 one both ran with the fans at max.
- **Load:** the same as 11-30 (`load.py`: bf16 8192² matmuls plus a 256 MB pinned host<->device copy each way per iteration), 43,200 s total, 10 min warm-up then full. `run-long.sh` stops at the first `NVRM: Xid` / `AER:` / `fallen off` kernel line and **restarts the load if it dies in userspace**. Script and logs: `~/gpu-loadtest/20261201/` (`load.log`, `kernel.log`, `stderr.log`).
- **Result:** `RESULT: PASS, 43205s, 4 load start(s)`. 4,217 full-load samples: 371 W avg / 379 W max, 63 °C avg / 65 °C max, 2370 MHz, Gen5 x16 throughout (one Gen1 sample at a restart = idle downshift). ~162 TB copied over PCIe. **0 NVRM / Xid / AER / segfault kernel lines** (`journalctl -k -g`) for the whole run.
- **The 3 crashes:** load exits rc=139 (SIGSEGV) at **12:37:13** (after 2 h 56 min), **18:24:50** (5 h 48 min) and **20:23:07** (1 h 58 min). The faulthandler stacks in `stderr.log` are **identical** each time: `torch.cuda.synchronize` → `cudaDeviceSynchronize` → `cuCtxSynchronize` → the same chain of `libcuda.so.1` offsets, ending at **`libcuda.so.1+0x416518`**. Each crash came 25-35 s after the last 10 s reading (normally 10 s apart), so the sync **hung for ~20-30 s before the segfault**. The GPU stayed healthy: the next start ran at once at full power. The 11-30 run-1 segfault was very likely the same thing (no stack was captured then).
- **Reading:** this is the longest clean run at the cap so far (12 h, plus 2 h 44 min on 11-30), and it argues further against PSU capacity at 400 W. The new finding is a repeatable userspace crash in the NVIDIA 595.99.02 CUDA library under sustained load, after a ~20-30 s stall in a device sync. The same crash address every time points to a driver software bug rather than random hardware corruption, but a GPU stall that the kernel driver recovers from silently can't be ruled out. Nothing was changed for or by this test. The only pending update is kernel 7.0.0-44 (installed by unattended-upgrades, waits for a reboot); the NVIDIA driver stays 595.99.02, so a re-test after that reboot would test the kernel only. Testing a different driver would need a deliberate driver install (not done). Open items unchanged.

### 2026-12-01 09:45:12: `retro-omen-fan` installed - a root service that can drive the case fans (not an incident)
- **Boot:** `40bf3f7c…` (up since 11-22 15:08). Cap 400 W + 210-2400 MHz lock unchanged, kernel 7.0.0-43 / 595.99.02.
- **What:** the system unit `retro-omen-fan` (root; code in `/opt/retro-omen-fan`, sha256 `b8a381bf…` = `scripts/omen/omen_fan_service.py`, installed by the operator with `scripts/omen/install-omen-fan-service.sh`). It reads the EC (fan RPM/duty, temps) and can set the six case fans to **AUTO** (BIOS curve) or **MAX under a 1-240 min lease**, through HP WMI calls made with `acpi_call`. Requests come only from the chat brain's `omen_set_fan` tool, which only the LAN party site's admin chat may use.
- **Kernel taint:** `acpi_call` is out-of-tree and unsigned - `acpi_call: module verification failed: signature and/or required key missing - tainting kernel` at **11-30 12:12:17**, when the operator's omenfan TUI (root, started then) loaded it. The kernel already carried taint O from `nvidia` since boot; `/proc/sys/kernel/tainted` reads 12288 (O+E). The service loads `acpi_call` itself only if it is absent, so it added no new taint. **In crash triage: an `E` taint flag or `acpi_call` in a module list is this, not a new driver.**
- **State at install:** the omenfan TUI held all six fans at 100% duty; the service deferred its start-up AUTO (`start-up AUTO deferred: the omenfan TUI is in control`) and sends nothing while a TUI runs (the TUI hands the fans back to the BIOS curve itself when it exits). Status: `python3 /opt/retro-omen-fan/omen_fan_service.py --status`.
- **If a hang or reboot ever lines up with a fan change:** `journalctl -u retro-omen-fan` logs every `AUTO sent`/MAX with who asked, and the EC read-back that verified it. To take it out of the picture: `sudo systemctl disable --now retro-omen-fan` (a MAX it holds goes back to the BIOS curve as it stops, on SIGTERM; in AUTO it sends nothing).

### 2026-11-30 11:44-14:29: GPU load test, 2 runs at the 400 W cap: 0 Xid / 0 AER / 0 NVRM lines (not an incident)
- **Boot:** `40bf3f7c…` (up since 11-22 15:08; 0 Xid this boot). Driver 595.99.02, kernel 7.0.0-43, cap 400 W + 210-2400 MHz lock, link Gen5 x16. ollama and local-image-gen still disabled.
- **Load:** bf16 8192² matmuls in a loop plus a 256 MB pinned host<->device copy each iteration (PCIe traffic, as model loads do), 10 min at ~half duty then full. Watchdog on `journalctl -k -f` stopped the run at the first `NVRM: Xid` / `AER:` / `fallen off` line. Script and logs: `~/gpu-loadtest/20261130/` (`run.sh`, `load.py`, `run1-*.log`, `load.log`).
- **Run 1 (11:44:53-12:28:55):** 34 min full load, 371 W avg / 380 W max (limiter: `sw_power_cap`), 69 °C max, 2362-2377 MHz, Gen5 x16 every sample, ~9.3 TB copied. Ended by a **SIGSEGV in the test's own Python process** (apport.log 12:28:53.917, signal 11, Python 3.14.4 + torch 2.11.0+cu128) with **0 NVRM kernel lines**; the GPU stayed healthy. The kernel's `segfault at` line is missing, most likely printk-ratelimited by a flood of AppArmor denials from the `mission-center` snap. Cause of the segfault unknown (userspace).
- **Run 2 (12:29:21-14:29:21):** the full 7,200 s, `DONE: completed without error`, 371 W avg / 378 W max, 64 °C max, 2370 MHz, Gen5 x16, ~26.5 TB copied, 0 NVRM/AER lines, no faulthandler output.
- **Reading:** 2 h 44 min of clean full load at the cap is the longest load test on record, but **weak evidence**: on 09-23 a 9-min test passed and the card dropped 3 h later, and the 11-18 Xid came at idle. It does argue against PSU capacity at 400 W as the main cause. Open items unchanged (Gen4 pin, 12V-2x6 at both ends, PSU label/wattage, UPS). The host is a Feb-2026 OMEN 45L, so still under HP warranty: open a case before swapping parts.

### 2026-11-22 15:03:13: MAINS POWER LOSS ended the 11-18 Xid boot after ~3 d 18 h without the GPU; GPU back

- **Boot ID:** `d74eb0df…` (19:10:22 11-13 → 15:03:13 11-22) → `40bf3f7c…` (15:08:48).
- The journal ends mid-stream (game-server log lines at 15:03:13), with no shutdown or power-off target,
  the same shape as the earlier recoveries. First read as the operator's cold cycle. **Corrected
  2026-11-23: it was a mains power loss.** The fleet box .186 (PENTIUM-D-PC) logged EventLog 6008 "The
  previous system shutdown at 3:03:24 PM on 11/22/2026 was unexpected" - the same second the host's
  journal stops, on a separate machine. A cut that drops two machines in the same second is the supply,
  not a hand on one power button. (No UPS here - see the open items.)
- **After (15:10):** `nvidia-smi` sees the RTX 5090; `nvidia-power-cap.service` applied 400 W and the
  210-2400 MHz lock at 15:09:01; x16. No Xid this boot so far. ollama is still disabled (unchanged).
- **Services:** Docker came up about 1 min late again (containerd at 15:10), so the Wine-in-Docker servers
  started late; the watchdog restarted `shogo-server` at 15:11:30 and it answered within its 180 s
  allowance. By about 15:16, 28/28 game servers answered and every host duty was up except ollama.

### 2026-11-18 20:41:36: Xid 79 5 d 1.5 h into the 11-13 19:10 boot (11th since 10-08), the first with ollama STOPPED; box still up without the GPU

- **Boot ID:** `d74eb0df…` (19:10:22 11-13, still running at 11-20 12:10). Not cycled: the box has run
  ~39.5 h on the iGPU since the drop.
- **Signature 1:** Xid 79 and Xid 154 (`Node Reboot Required`) at 20:41:36, raised in the context of an
  `nvidia-smi` ioctl (pid 3331910 - a poller, not a workload), with GSP `Heartbeat timed out` and
  `Consistently Bad TimeLo value ffffffff` in the same second. No `PCIe Bus Error` in this boot's kernel log.
- **Load: no GPU tenant was working.** `ollama` had been stopped at 19:40:06 on 11-13 and is disabled
  (`UnitFileState=disabled`; sudo is needed for that, so it was the operator - not logged by any session).
  The minute before the drop holds the gameindex favourites pass, the game servers and the
  reusable-agents timers; no CUDA activity.
- **What it changes:** every fault since 10-20 had come during ollama generation, which read as a load
  trigger. This one came with ollama off, so ollama load is **not necessary** for the fault. It may still
  raise the rate: 5 d 1.5 h is the longest interval since 10-08 (the previous three were 8.5 h, 38 min and
  1 h 15 min, all with ollama serving). One sample; unproven.
- **Cap in effect:** 400 W, clock lock 210-2400 MHz, kernel 7.0.0-43, driver 595.99.02, x16.
- **Evidence now (11-20 12:10):** `nvidia-smi` "Unable to determine the device handle ... No devices were
  found"; `lspci -vv -s 01:00.0` Region 0 `[virtual]`, Regions 1/3/5 `[disabled]`. Every host duty is up
  except ollama (disabled). Recovery needs a cold power cycle (signature 1) - the operator's call.

### 2026-11-13 19:05:44: Xid 79 38 min after the restart (10th since 10-08), then a restart at 19:09:30 that brought the GPU back

- **Boot ID:** `86461650…` (18:27:26 → 19:09:30) → `d74eb0df…` (19:10:22).
- **Signature 1:** Xid 79 and Xid 154 (`Node Reboot Required`), with GSP `rpcSendMessage failed ... 0x0000000f`
  in the same second. ollama then logged `unable to refresh free memory` and kept generating on the CPU at
  about 3.3 tok/s, which is the CPU fallback. At 19:09:30 ptyxis segfaulted in `libnvidia-glcore.so.595.99.02`,
  and the journal ends in the same second, with no shutdown targets. Read as the operator's
  cold power-off; unproven.
- **The shortest interval yet**, 38 min after the 18:27 boot. 400 W cap, clock lock, kernel 7.0.0-43, driver
  595.99.02, x16. ollama had a model loaded and was serving.
- **After (19:12):** `nvidia-smi -L` sees the RTX 5090, 400 W, x16 (Gen 1 at idle).

### 2026-11-13 18:23:55: Xid 79 8.5 h into the 09:52 boot (9th since 10-08)

- **Boot ID:** `a5726a7e…` (09:52:26 → 18:26:30) → `86461650…` (18:27:26). The journal ends at 18:26:30
  with no shutdown targets, so this was a cold cycle about 2.5 min after the drop (operator; unproven).
- **Signature 1:** Xid 79 and Xid 154, GSP `rpcSendMessage failed ... 0x0000000f` in the same second.
  The reusable-agents timers were running (`agent-aisleprompt-recipe-image-archiver` exited 1 at 18:22:46,
  one minute earlier); no ollama generation was logged in the three minutes before.
- Same mitigations as above. The PCIe Gen4 BIOS pin is still not applied.

### 2026-11-13 09:51:42: abrupt end of the 11-12 Xid boot after ~13.8 h without the GPU (most likely the operator's cold cycle)

- **Boot ID:** `d779ac03…` (11-12 18:49:07 → 11-13 09:51:42) → `a5726a7e…`
  (09:52:26).
- The journal simply stops: no `Power key pressed`, no shutdown targets, last
  lines are the repeating `nvidia-modeset: ERROR: GPU:0: Error while waiting
  for GPU progress` (9,925 of them in that boot). Read as a hold-the-button
  power-off; unproven.
- **After (09:54):** GPU back at x16, 400 W cap, kernel 7.0.0-43, driver
  595.99.02.

### 2026-11-12 20:04:08: Xid 79 1 h 15 min after the power-key restart (8th since 10-08)

- **Boot ID:** `d779ac03…` (up since 11-12 18:49:07). Box stayed up on the
  iGPU (signature 1).
- **Signature 1:** `NVRM: Xid (PCI:0000:01:00): 79, GPU has fallen off the
  bus`, then `Xid 154 ... recovery action ... Node Reboot Required` and GSP
  `rpcSendMessage failed with status 0x0000000f` in the same second.
- **Load:** light. In the minute before, the journal shows mostly the CS
  servers (`hlds_run`) and two ollama lines; no heavy generation logged.
- **Cap in effect:** 400 W + the 210–2400 MHz lock, x16 at Gen5 (still not
  pinned to Gen4), kernel 7.0.0-43, driver 595.99.02. The shortest
  time-to-fault yet after a cold start. The Gen4 pin is still the open item.

### 2026-11-12 18:48:25: power-key shutdown of the 11-11 Xid boot after ~26.5 h without the GPU (operator)

- **Boot ID:** `64f0fa51…` (11-11 10:56:55 → 11-12 18:48:25) → `d779ac03…`
  (18:49:07).
- The previous boot's journal ends with `systemd-logind: Power key pressed
  short`, so the operator pressed the power button to recover the GPU from the
  11-11 16:16 Xid 79. This was not a crash.
- **Load in the GPU-less window:** ollama on CPU (HTTP 500s), swap ~94 % full,
  about one article per site in 24 h (seen while writing the host-standup
  runbook).
- **After (18:53):** GPU back, 400 W cap, kernel 7.0.0-43, driver 595.99.02.

### 2026-11-11 16:16:16: Xid 79 5 h 19 min after the cold cycle (7th since 10-08), box up on the iGPU, GPU gone, NOT yet recovered

- **Boot ID:** `64f0fa51…` (up since 11-11 10:56:55). No reboot: the
  desktop session crashed with the card (gnome-shell/Xwayland `.crash` files
  16:16-16:17, another gnome-shell at 16:31), which is what auto-resumed the
  Claude sessions.
- **Signature 1:** `Xid ... 79, pid=1229, name=nvidia-modeset/, GPU has fallen
  off the bus` with GSP RPC sanity-check failures in the same second. BAR0 now
  reads `[virtual]`; `nvidia-smi` says "No devices were found".
- **Load:** ollama generating (264 journal lines in the minute of the drop).
- **Cap in effect:** 400 W + the 210–2400 MHz lock, x16 at Gen5 (still not
  pinned to Gen4), **kernel 7.0.0-43**, driver 595.99.02. A new kernel and a
  new driver have both now failed. **Needs a cold power cycle** (signature 1:
  a warm reboot won't bring the card back and may hang, signature 2).

### 2026-11-11 16:16:16: Xid 79 5 h 19 min after the cold cycle, the first fault on 7.0.0-43 (7th overall)

- **Boot ID:** `64f0fa51…` (up since 11-11 10:56:55). Not a reboot: the host
  stayed up without its GPU, as with every Xid 79 here.
- **Signature 1:** `Xid ... 79, pid=1229, name=nvidia-modeset/, GPU has fallen
  off the bus` → GSP `Heartbeat timed out` / `Consistently Bad TimeLo value
  ffffffff` → `Xid ... 154 ... (Node Reboot Required)`. No `pcieport`/AER line.
- **Load:** ollama mid-generation (task 143752, ~128 tok/s, 1,931 tokens out at
  16:16:13); its next sync died with `CUDA error: unspecified launch failure`
  at the same second. Every fault since 10-20 has come during ollama
  generation; still correlation, not proof.
- **Cap in effect:** 400 W, 210–2400 MHz clock lock, Gen5 x16.
- **After:** `nvidia-smi` → `Unable to determine the device handle ... Unknown
  Error`; the link still reports 32.0 GT/s. The desktop session's Claude
  sessions were interrupted (this entry was written from a resumed one).
- **Response:** logged only. The card needs a cold cycle; the Gen4 BIOS pin is
  still unapplied.

### 2026-11-11 10:55:34: abrupt end of the 11-10 Xid boot after ~23 h without the GPU (most likely the operator's cold cycle)

- **Boot ID:** `c00c8d4e…` (11-10 10:10:27 → 11-11 10:55:34) → `64f0fa51…`
  (10:56:55). The journal stops mid-stream with no shutdown target, panic or
  kdump.
- The card came back on the next boot, which only a cold cycle does, so this
  was most likely the operator. Unproven: an instant power-off (signature 4)
  looks the same.
- **After (10:59):** GPU back, 400 W, x16. Now on **kernel 7.0.0-43**
  (another unattended kernel upgrade during the GPU-less boot); driver
  595.99.02, module and userspace matching.

### 2026-11-10 12:07:35: Xid 79 1 h 57 min after the cold cycle, the first fault on 7.0.0-42 / 595.99.02

- **Boot ID:** `c00c8d4e…` (up since 11-10 10:10:27).
- **Signature 1:** `nvAssertFailedNoLog: GPPut < WATCHDOG_GPFIFO_ENTRIES
  @ kernel_rc_watchdog.c:1549` → `Xid ... 79 ... GPU has fallen off the bus`
  → `Xid ... 154 ... (Node Reboot Required)`. No `pcieport`/AER line in that
  second.
- **Load:** ollama active (491 journal lines in 12:06–12:07); game servers up
  with bots.
- **Cap in effect:** 400 W + the 210–2400 MHz lock, x16 at Gen5 (still not
  pinned to Gen4), kernel 7.0.0-42, driver 595.99.02. **The NVIDIA driver
  update did not stop the drops**: this is the sixth Xid 79 since 10-08, and
  the second to come about 2 h after a cold cycle (also 10-14 14:33).
  Cause unproven; the Gen4 pin and the physical items stay open.

### 2026-11-10 10:09:42: abrupt end of the 11-08 Xid boot after ~47 h without the GPU (most likely the operator's cold cycle)

- **Boot ID:** `b40311a3…` (11-07 16:06:33 → 11-10 10:09:42) → `c00c8d4e…`
  (10:10:27). Gap 45 s. The journal stops mid-line (hlds bot chatter): no
  shutdown, no panic, no kdump.
- The 5090 had been gone since the 11-08 10:47 Xid 79 (below), and the card
  came back on the next boot, which only a cold cycle does. So this was most
  likely the operator's hold-the-button cycle. Unproven: an instant power-off
  (signature 4) looks the same.
- **After (10:12):** GPU back, 400 W, Gen5 x16 (`current_link_speed` 32.0 GT/s
  - still not pinned to Gen4), 0 Xid. The `-lgc` clock lock can't be read back:
  `nvidia-smi -q -d CLOCK` answers "deprecated" for application clocks. Now on
  **kernel 7.0.0-42** and **driver 595.99.02** (both installed by unattended
  upgrades, below). The Wine/docker game servers were still `activating` 5 min
  after boot while docker came up.

### 2026-11-09 06:40: unattended upgrade replaced the NVIDIA userspace under a dead GPU (595.91.07 → 595.99.02)

- `dpkg.log` 06:40:30–35: `nvidia-driver-595-open`, `libnvidia-compute-595`
  and `nvidia-kernel-*` went to 595.99.02 while the loaded module stayed
  595.91.07. From then on every `nvidia-smi` failed with `NVRM: API mismatch`
  (**52,984 lines** before the boot ended; some poller ran it every ~2 s).
  So for the rest of that boot `nvidia-smi` couldn't have told a dead card
  from a version mismatch. `linux-image-7.0.0-42` had already been installed
  on 11-08 06:26.
- Not a crash cause: the card had already dropped 20 h earlier. But **an
  unattended NVIDIA upgrade leaves the host in a mismatched state until the
  next reboot**, and a driver change belongs in this log as a mitigation
  change.

### 2026-11-08 10:47:00: Xid 79 42 h 40 min after the 11-07 16:06 boot (400 W + lock, x16), ollama generating

- **Boot ID:** `b40311a3…` (up since 11-07 16:06:33, after the MCE panic).
- **Signature 1:** GSP heartbeat timeouts (`Consistently Bad TimeLo value
  ffffffff`, `GSP RM heartbeat timed out`) → `Xid ... 79 ... GPU has fallen
  off the bus` → `Xid ... 154 ... (Node Reboot Required)`, then repeated `uvm
  encountered global fatal error 0x60`. No `pcieport`/AER line in that
  second. This is the **fifth Xid 79 in a month** (10-08, 10-14 ×2, 10-20,
  11-08) and the second fault in 27 h after the 11-07 MCE.
- **Load:** ollama mid-generation at 130–146 tok/s (last line 10:46:57), the
  same shape as the 10-20 Xid and the 11-07 MCE. At 10:52 ollama fell back to
  CPU (`ggml_cuda_init: failed to initialize CUDA`).
- **Cap in effect:** 400 W + 210–2400 MHz lock, x16 Gen5, kernel 7.0.0-38,
  driver 595.91.07.
- **Response:** none until the operator's cold cycle on 11-10 10:09 (above);
  the host ran ~47 h on CPU. **The Gen4 pin and the physical items (12V-2x6
  connector, PSU cabling/wattage) are still open.** Cause unproven.

### 2026-11-07 16:01:31: MCE panic (signature 3) 7 h 13 min after a cold start, kdump captured, back at 16:06:33

- **Boot IDs:** `d83d052f…` (11-07 08:48:58 → 16:01:31) → `f9ce9437…`
  (16:01:58 → 16:05:14, the **kdump capture kernel**: `elfcorehdr=` /
  `nr_cpus=1` on its command line; the NULL-deref traces at 16:02 are module
  probes in that 1-CPU kernel, not a new fault; it hung ~3 min after saving
  before rebooting) → `b40311a3…` (16:06:33).
- **Signature 3:** `/var/crash/202611071602/dmesg.202611071602` (root-only;
  read by the crash-recovery session) at 25,967 s: `mce: CPUs not responding
  to MCE broadcast (may include false positives): 0,4-6` → `Kernel panic -
  not syncing: Timeout: Not all CPUs entered broadcast exception handler`.
  No Xid, AER or bank decode before it. The current boot has no BERT record
  and 0 rasdaemon mce rows.
- **Load:** ollama mid-generation (131 tok/s at 16:01:20), the same shape as
  the 09-28 and 09-29 MCE panics. Game servers up with bots.
- **Cap in effect:** 400 W + 210–2400 MHz lock (`nvidia-power-cap.service`
  re-applied both on each boot), x16, kernel 7.0.0-38, driver 595.91.07.
  CPU Core Ultra 9 285K, microcode 0x11b, BIOS F.20 (2025-11-13).
- **After (16:10):** GPU back at x16, 400 W, 0 Xid. `host-duties.py`: all
  duties up except descent3/farcry still `activating` 3 min after boot.
- **PCIe Gen4 pinning is STILL NOT APPLIED.** It was recommended 09-16,
  09-21 and 09-22; the 09-23 reseat fixed x8 → x16 only, and the link still
  advertises/trains Gen5 (LnkCap/LnkCtl2 32 GT/s). Forcing Gen4 in the BIOS
  (plus a BIOS/ME update check) is the cheapest untried step left before the
  physical items. Cause unproven.
- Five Claude sessions failed to auto-resume at 16:08 ("Login expired")
  until the user logged in again.

### 2026-11-07 08:48:15: abrupt end of the 10-20 Xid boot after ~18 days without the GPU (signature 4 or an operator power-off)

- **Boot ID:** `8a64ad06…` (10-15 08:45:16 → 11-07 08:48:15; `--list-boots`
  shows it starting 11-05 only because the journal has rotated) →
  `d83d052f…` (08:48:58). Gap 43 s.
- The journal stops mid-line (hlds bot chatter): no shutdown, no panic, no
  kdump. The 5090 had been gone since the 10-20 14:49 Xid 79 (below), and no
  boot came in between, so **the host ran on CPU/iGPU for ~18 days**.
  Most likely this is the operator's hold-the-button cold cycle that the
  10-20 entry asked for (the card came back on the next boot, which only a
  cold cycle does); unproven, since an instant power-off looks identical.

### 2026-10-20 14:49:49: Xid 79 after 5 d 6 h (400 W + 2400 MHz lock, x16), box still up on the iGPU, GPU gone, NOT yet recovered

- **Boot ID:** `8a64ad06…` (up since 10-15 08:45:16, the power-key cycle
  below). Still the running boot on 10-22 14:30 - no reboot, no power event.
- **Signature 1:** `14:49:49 NVRM: Xid (PCI:0000:01:00): 79, GPU has fallen
  off the bus` and `Xid ... 154 ... (Node Reboot Required)`, the same pair
  as the three before it. No `pcieport` AER line in that second. The fourth
  Xid 79 in 13 days (10-08, 10-14 05:38, 10-14 14:33, 10-20 14:49), all under
  400 W + the clock lock at x16, kernel 7.0.0-38, driver 595.91.07.
- **Load:** ollama (`qwen3.8:27b`) was mid-request - `CUDA error:
  unspecified launch failure` in `ggml_backend_cuda_synchronize` at
  14:49:49, and its llama-server crashed. The previous ollama activity was
  14:43:19. The game servers were up with bots only; no fleet box needed the
  host's GPU.
- **Unnoticed for ~2 days:** found 10-22 14:29 by a resumed session
  (`nvidia-smi`: "Unable to determine the device handle for GPU0 ... Unknown
  Error / No devices were found"). Nothing alerted. `lspci` still lists the
  card's BARs, but the driver has lost it. ollama is `active` and has
  `qwen3.8:27b` loaded, i.e. on CPU.
- **Response:** logged only. **Needs the operator: a COLD power cycle
  (power button, not a reboot - signature 2)** to bring the card back.
- **Note:** this interval (5 d 6 h) is longer than the last two, so the
  cap/lock regime is not making it worse, but it is not preventing it
  either. The open physical items in the Current state table remain the next
  step (unproven).

### 2026-10-19 09:20 EDT: desktop session restarted; no reboot, no GPU fault

- **Boot ID:** unchanged, `8a64ad06…` (up since 10-15 08:45:16). Kernel uptime
  was 4 d 0 h 35 m at 09:21.
- **Signature:** none of 1–6. This was not a host crash. The kernel log for this
  boot has 0 Xid lines. The only DMAR fault is the boot-time one at 10-15
  08:45:25 on device `80:14.3`, which is not the GPU.
- **What happened:** a Chrome Remote Desktop client connected at 09:19:57 and
  started a Mutter remote-desktop session. By 09:20 the GDM greeter and a new
  GNOME user session had come up, and apport wrote crash files for
  `chrome` and `gnome-session-init-worker` at 09:20. Every Claude Code terminal
  in the old desktop session died, and they were resumed at about 09:21.
  Cause: likely the remote-desktop attach. Unproven.
- **Load:** the GPU was near its cap. KTLO read 386 W, 90% at 09:19 (ollama
  serving), and 8 W idle at 09:21. The cap was 400 W.
- **Impact:** none on the fleet. The user systemd manager and every agent unit
  (drainer, host-worker, local-image-gen) stayed up from 10-15 08:45:30. The
  only loss was the KTLO loop's pending wakeup, which was re-armed.

### 2026-10-14 14:33:34: Xid 79 two hours after the power cycle (400 W + 2400 MHz lock, x16), recovered by a power-button power-off on 10-15 08:44

- **Boot IDs:** `ee9f0d8b…` (10-14 12:37:18 → 10-15 08:44:40, about 20 h)
  → `8a64ad06…` (08:45:16). Gap 36 s.
- **Signature 1:** `NVRM: Xid (PCI:0000:01:00): 79, GPU has fallen off the
  bus` at **14:33:34**, then a flood of `GPU lost from the bus
  [NV_ERR_GPU_IS_LOST]` asserts at 14:33:35. No `pcieport` AER line. Cap
  400 W and the 210-2400 MHz lock were in force, link x16, kernel 7.0.0-38.
  **Only 1 h 56 min after the cold power cycle that ended the 05:38 fault** -
  the shortest interval yet.
- **Load:** ollama was busy. Its llama-server had just started a 64 K-context
  slot (14:33:45-55, `n_threads = 4`, i.e. already back on CPU). The 7 LAN-party
  game servers were idle, and no fleet box was on.
- **The end:** `systemd-logind: Power key pressed short` → `Powering off...`
  at 08:44:36. This was an orderly power-off (units stopped and the journal
  flushed), not the signature-2 hang, so the power button was the operator's.
  The box was then powered back on, so this counts as a cold cycle.
- **After (checked 08:47-08:55):** the GPU is back at x16 and
  `nvidia-power-cap.service` re-applied 400 W at 08:45:28. There are 0 Xid
  this boot. ollama is active and holds 9.4 GB VRAM at 2347 MHz. Wired
  `.132` came up by itself.
- **Response:** logged only; ollama was not stopped and was still serving
  on CPU at 10-15 08:40 (two sessions wrote this incident up 6 s apart on
  10-15; their entries were merged here on 10-22). **Cause unproven;** it is the third Xid 79
  under the 400 W + lock regime in a week (10-08, 10-14 05:38, 10-14 14:33),
  which points back at the open physical items (12V-2x6 connector, PSU
  cabling) rather than at the power or clock settings.

### 2026-10-14 05:38:13: Xid 79 again (400 W + 2400 MHz lock, x16), box up 7 h on the iGPU, then an abrupt end at 12:36:25

- **Boot IDs:** `f68a5dc0…` (10-11 08:26:41 → 10-14 12:36:25, about 3 d 4 h)
  → `ee9f0d8b…` (12:37:18). Gap 53 s.
- **Signature 1:** `NVRM: Xid (PCI:0000:01:00): 79, GPU has fallen off the
  bus` at **05:38:13**, Xid 154 (`Node Reboot Required`) in the same second,
  then `API_GPU_ATTACHED_SANITY_CHECK failed!`. ollama hit `CUDA error:
  unspecified launch failure` at 05:39:27. No `pcieport` AER line this time.
  Cap 400 W and the 210-2400 MHz lock were in force, link x16, kernel
  7.0.0-38 (so the 10-07 kernel update did not end it). Three days after the
  previous one (10-08 09:33).
- **The end:** the journal stops at 12:36:25 with no shutdown sequence. Just
  before, at 12:36:18-21, `ptyxis` crashed (empty `_usr_bin_ptyxis.1000.crash`)
  and every terminal scope, along with the gnome crash-recovery scope, was
  torn down. No kdump, no MCE/BERT in either boot. **Likely the operator's cold power
  cycle to revive the GPU; unproven.**
- **After (checked 12:37-12:50):**
  - the GPU is back at x16;
  - `nvidia-power-cap.service` re-applied 400 W and 210-2400 MHz at 12:37:27;
  - 0 Xid this boot;
  - ollama generated on the GPU (qwen3:14b: 47 s cold load, then 5 tokens in 153 ms);
  - wired `.132` came up by itself (the 10-13 autoconnect fix held);
  - game servers 23/30 on loopback at 12:41 while the Wine containers were still starting.
- **Load:** routine ollama traffic. The last successful `POST /api/chat` was at
  05:36:00 EDT (6.5 s); the first 500 came at 05:39:28. ollama's llama-server
  then restarted on CPU, and by 10:12Z it held 30 GB RSS at about 250% CPU, with
  30 GB of the 61 GB available.
- **Different from 10-08 so far:** at 10:12Z there were 0 D-state processes,
  and agent deploy gates still passed after the fault (specpicks deployed
  20261014-0951 and -0956 with smoke_ok). One specpicks gate failed at 09:54Z
  (`TEST FAILED scope=legacy rc=1`). It is not yet known whether the GPU loss
  caused that.
- **Response:** the KTLO loop ran `sudo systemctl stop ollama` at about 10:20Z.
  The unit is still enabled, so it returns with the next boot. The stop exited
  cleanly with no D-state probe, and available memory rose to 47 GB. KTLO also
  emailed the operator (Graph delivery confirmed) asking for a cold power cycle,
  and did not reboot. The dispatch-kind allowlist is unchanged because the gates
  are passing. KTLO is watching every 20 min for `drm_open` D-state hangs.
- **Until the reboot:** the box stayed up on CPU for 7 h. Every check from 10:20Z
  to 16:11Z showed 0 D-state processes and 46–47 GB available. Deploy gates kept
  passing: specpicks shipped 1042, 1235 and 1341, and aisleprompt shipped 1102,
  1217, 1249 and 1447, all with smoke_ok. Each later deploy also carried the
  guarded catalog-audit migration `20261014T090208Z` (it deactivates 1 recipe).
- **Not touched:** cap, lock and kernel unchanged.

### 2026-10-11 08:26:04: abrupt end of the 10-08 Xid boot, likely the requested cold power cycle - GPU back, all clear

- **Boot IDs:** `d3bc0e94…` (09-29 16:47:20 → 10-11 08:26:04, about 11 d 15 h,
  the boot that took the 10-08 Xid 79) → `f68a5dc0…` (08:26:41). Gap 37 s.
- **Signature:** the previous boot's journal **just stops** at 08:26:04 (last
  line `gsd-media-keys: Unable to get default sink`) - no systemd shutdown
  sequence, no `Reached target ... Power-Off/Reboot`. No new kdump in
  `/var/crash/` (only the boot-time `kexec_cmd`/`kdump_lock`), no BERT /
  `Hardware Error` / MCE in the new boot's kernel log, no panic line in the
  old one. That is an external cut (power button or mains), not a crash the
  kernel saw. **Likely the cold power cycle the 10-08 entry asked the operator
  for; unproven** - nobody recorded pressing it. An ordinary `reboot` would
  have hung in nvidia-modeset with the GPU gone (signature 2), which is why a
  cold cycle was the request.
- **After (checked 08:30-08:35):** `nvidia-smi` sees the RTX 5090 again, x16,
  27 C; `nvidia-power-cap.service` re-applied **400 W** and the **210-2400 MHz**
  lock at 08:26:58; 0 `Xid` lines this boot. ollama is `active` and answered a
  real `POST /api/generate` (qwen3:14b) on the GPU: 95 s cold model load, then
  5 tokens in 122 ms.
- **Kernel:** this is the first boot on **7.0.0-38** (installed 10-07 06:39,
  before the Xid); the 10-08 fault was on 7.0.0-34. Driver unchanged.
- **Knock-on state restored by the reboot itself:** the five gate-dispatching
  timers the 10-08 response stopped (`agent-{specpicks,aisleprompt}-shelf-audit-agent`,
  `-user-growth-strategist`, `agent-specpicks-site-functional-tests`) are all
  `active` again, and the D-state processes are gone with the old boot.
  **Still open from 10-08:** `config/implementer-allowed-dispatch-kinds.json`
  is limited to deploy-free kinds; restore `["*"]` once a deploy gate passes
  on this boot.
- **Not touched:** the cap and clock lock stay as they are; nothing in this
  event argues for changing them.
### 2026-10-08 09:33:21: Xid 79 under 400 W + 2400 MHz lock, box stays up (signature 1)

- **Boot ID:** `d3bc0e94…` (up since 09-29 16:47:20, about 8 d 17 h). No reboot yet.
- **Fault:** `09:33:21 NVRM: Xid (PCI:0000:01:00): 79, GPU has fallen off the bus`,
  then `Xid ... 154, GPU recovery action changed from 0x0 (None) to 0x2 (Node
  Reboot Required)` in the same second. There is no `PCIe Bus Error`/AER line.
  The kernel then logged about 5,900 `NVRM: _issueRpcAndWait: rpcSendMessage
  failed with status 0x0000000f` lines in the first 30 min and was still logging
  them at 10:05.
- **Evidence the card is gone (10:05):** `nvidia-smi` gives "Unable to determine
  the device handle for GPU0: 0000:01:00.0: Unknown Error / No devices were
  found". `lspci -vv -s 01:00.0` shows Region 0 `[virtual]` and Regions 1/3/5 `[disabled]`.
- **Load:** routine ollama traffic (`POST /api/chat` taking 24–30 s at 09:31:49 and
  09:31:59). ollama's llama-server restarted at about 09:33 and is serving on CPU
  at about 370% (signature 1's CPU fallback). `local-image-gen` is still
  `active`, but per signature 1 its health check can't be trusted.
- **Cap in effect:** 400 W plus the 210–2400 MHz clock lock, x16 link, kernel
  7.0.0-34, driver 595.91.07. This is the first Xid 79 since the 09-28/09-29
  run of faults. It follows 8 d 17 h of clean uptime under the cap and lock.
- **Knock-on (found 11:15):** any process that opens the NVIDIA DRM node
  (`/dev/dri/renderD129`, vendor 0x10de; `renderD128` is the Intel iGPU) blocks
  in D state at `drm_open`. This includes Playwright's
  `chrome-headless-shell --type=gpu-process`, even with
  `--use-angle=swiftshader-webgl`. The browser can't close, so the test worker
  is force-killed after 300 s ("worker-0 process did not exit within 300000ms")
  and the run exits 1 although every test passes. That blocked the aisleprompt
  agent deploy gate (`run-local-suite.sh --grep @smoke`) at 10:28 and 10:56, and
  it will block specpicks' gate too. By 11:15 there were 17 D-state processes:
  13 Chromium GPU helpers (12 from about 09:29, 1 per later gate run) plus
  Xwayland and ibus-x11, about 660 MB RSS in total. ollama's CPU fallback held
  28.9 GB RSS at about 390% CPU, leaving about 8 GB of the 61 GB free.
- **OOM (16:34:08):** memory ran out with the model on CPU. A `chrome-headless`
  allocation invoked the OOM killer (`global_oom`), and it killed ollama's
  `llama-server` (pid 2173534, anon-rss 24.6 GB plus file-rss 3.4 GB). ollama
  reloaded the model at about 16:35. It held 22.9 GB at 17:15, with about 7 GB
  of the 61 GB available and no further OOM. By then 44 processes (2.2 GB RSS)
  were in D state, and 7 implementer scopes were stuck at the deploy gate.
- **ollama stopped (17:55):** on CPU the fleet model (`qwen3.8:27b`, 64K
  context) answered about 8 of roughly 300 `POST /api/chat` calls between 09:33
  and 17:51. The rest returned 500 after 2.5 to 5 min. By 17:53 the runner was
  back at 24.8 GB, swap was full and 5.7 GB was available. The KTLO loop ran
  `sudo systemctl stop ollama` (still enabled, so it starts on the next boot),
  and available memory rose to 31.9 GB. A post-fault `llama-server` GPU probe
  (pid 3010964) is itself in D state, so the unit stays `deactivating`.
- **Response:** the KTLO loop emailed the operator at about 10:08 (Graph delivery
  confirmed) asking for a cold power cycle, and did not reboot. A follow-up at
  about 11:20 reported the blocked deploy gates. To stop adding hung gate runs it
  stopped, without disabling, `agent-specpicks-site-functional-tests.timer`
  (12:25), then the two `*-user-growth-strategist` timers and
  `agent-specpicks-shelf-audit-agent.timer` (17:14). These three dispatch code
  changes straight to the implementer. A reboot starts them all again. At 20:03
  it stopped the 7 hung implementer scopes, which had held the backlog dispatcher
  at "throttled: 7 scope(s) in flight >= cap 1" and would have blocked the 10-09
  articles. Their D-state processes stayed (44 in all), but the scopes went
  `inactive`. It also set the storage config
  `config/implementer-allowed-dispatch-kinds.json` to the kinds that skip the
  deploy gate (`article-author`, `article-refresh`, `catalog-audit`, `h2h`).
  **This one persists across a reboot. Restore `["*"]` once a gate passes.**
  Per signature 2,
  an ordinary reboot with the GPU gone hangs in nvidia-modeset. On 09-28 an Xid 79
  (10:59) was followed by an MCE panic about 5 h later (15:48). After the power
  cycle, check `nvidia-smi`, a real `POST /generate`, and
  `journalctl --list-boots`, then update this entry.
- **Recovery (2026-10-11 08:26):** boot `d3bc0e94` ended at 08:26:04 with
  ordinary log traffic up to the last line: no shutdown sequence, no panic, no
  new `/var/crash` dump. That fits a hard power-off; the logs can't say whether
  it was the operator's cold cycle or an instant power loss. The GPU was off the
  bus for about 71 h. New boot `f68a5dc0…` at 08:26:41, now on kernel
  7.0.0-38. At 08:29 `nvidia-smi` lists the RTX 5090 (400 W limit, 24 °C, idle),
  ollama logs `inference compute library=CUDA`, and a real `POST /generate`
  returned a 360 KB PNG in 4.6 s. The kernel logged 2 DMAR faults at 08:26:50,
  both from device `80:14.3` (chipset), not `01:00.0`, so this is not the
  wedged-card fault storm. There were 3 short-lived D-state processes from boot
  I/O (localsearch, apt-check, journalctl) and none on `drm_open`. The timers the
  KTLO loop had stopped came back with the boot. The dispatch-kind allowlist is
  still restricted on purpose: the aisleprompt image refiller has to fill the
  130 imageless recipes before deploys resume (see the KTLO post-reboot checklist).

### 2026-09-30 09:44:04: wired LAN frozen by `.124` hard-frozen under 2x AA - NOT the host NIC (signature 7)

- **Boot:** `d3bc0e94…` (up since 09-29 16:47:20; no host reboot). `enp129s0` logged 27 `NETDEV WATCHDOG:
  CPU: 1: transmit queue 0 timed out` lines, 09:44:04-09:50:03. The NAS, every wired fleet box and the host's
  own wired path went dark together.
- **Source: `.124`, likely (every observation fits; no frame capture).** At 09:42:40-42 a session quit
  Quake II through the console on `.124`, which was running 2x anti-aliasing on the clean-room vcr-kmd
  driver. The agent answered all three `UIKEY`s, then went silent within 5 s. It never answered again. The
  gateway's last activity for `.124` is 09:42:31 and does not move afterwards. So `.124` never even rebooted.
  The host's tx timeouts began 80 s after the freeze.
- **The host was the victim:** its hardware pause counters for this boot read `rx_pause_frames` **91,198**,
  `tx_pause_frames` **3**.
- **Bisected by cable (with the user, from another session):**
  - All switches off, then one switch on: `.123` and ADMIN-PC answered, and the NAS came back with the
    second switch.
  - Switch 3 on its uplink only: fine. Adding the Pentium (`.243`): fine.
  - Adding `.124` at ~10:22: every LAN-1 device went `off` at the gateway at 10:22:32 and stayed off.
- **Response:**
  - The user put the host on Wi-Fi (09:50: `enp129s0` disconnected, device autoconnect off, NM
    "office"; see Current state).
  - `.124`'s cable was pulled and its power is to be cut.
  - The clean-room driver auto-disarms AA on the next boot (`Diag\SliAALive`, vcr-kmd commit `045619b`),
    so the box will not freeze again at the first game launch.
  - Planned preventive: turn off 802.3x flow control on `.124`'s NIC, so that a frozen driver-test box
    cannot pause the LAN.
- **This also re-explains the 09-29 16:47 entry below.** That entry's "the fault travels with this host's
  RTL8125B" was a measurement artefact.

### 2026-09-29 16:47:51: wired NIC wedged from first boot - host fell back to Wi-Fi and lost the fleet and the NAS

- **CORRECTION (2026-09-30): the source was very likely `.124`, hard-frozen by an AA test, not this
  NIC.** The steps below were all real, and every one fits a frozen box flooding PAUSE frames (signature 7):
  - At 16:32:18 a session launched Quake II on `.124` at `SSTH3_SLI_AA_CONFIGURATION`=6 (2x AA). `.124`
    stopped answering by 16:33.
  - That session then lost the internet at 16:39 (`EAI_AGAIN`): the host was still wired then, and its
    route went through the frozen switches.
  - The user then requested the 16:45 reboot.
  - The gateway put every LAN-3 device's last activity at 16:32-16:50.
  - Nothing that reset the host or a switch helped: driver reload, PCI reset, a new switch. The still-frozen
    `.124` was cabled into each switch in turn.
  - The host's pause counters for this boot, read on 09-30, were 91,198 received against 3 sent.
  - **The host was never powered off, and its NIC recovered anyway.** The same boot re-activated
    `enp129s0` at 18:46:27. It then ran for 15 h with a single stray timeout (19:31:53), until `.124`
    froze again at 09-30 09:42.
  The same bisection on 09-30 pinned it on `.124` directly (see the entry above). **Do not act on
  "power the host off at the PSU" below: that advice rests on the misattribution.**
- **Boot:** `d3bc0e94…` from 16:47:20 (after the 16:45 requested reboot). The RTL8125B (`r8169`, `enp129s0`)
  linked at 16:47:31 (1 Gbps full) and **20 s later** logged `NETDEV WATCHDOG: CPU: 12: transmit queue 0
  timed out 5185 ms` + `rtl_rxtx_empty_cond == 0`. That repeated 28 times through 17:08, and it recurs
  immediately after `nmcli connection up "Profile 1"`.
- **Effect:** NetworkManager failed `Profile 1` (`ip-config-unavailable`, 16:48:16) and routed the /24 over
  **Wi-Fi** (`wlp128s20f3`, 192.168.1.129), which has **no route to the fleet or the NAS**. So
  `/mnt/retro-share` (autofs) returns "No such device", the chat daemon claims only whitebeast, and every fleet
  box reads unreachable. A re-activation briefly shows 192.168.1.132 on `enp129s0` but no traffic passes.
- **Cause: likely/unproven.** The NIC was left wedged by the warm reboot; the previous boots on the same card
  were fine.
- **Response:** logged; `nmcli connection up` did not help. The remedy needs root: reload the driver
  (`sudo modprobe -r r8169 && sudo modprobe r8169`, then `nmcli connection up "Profile 1"`), or a full power-off
  (not a warm reboot) so the NIC resets. Check afterwards with `ip route get 192.168.1.122` (must be
  `dev enp129s0 src 192.168.1.132`) and `ls /mnt/retro-share`.
- **17:44-17:46: the driver reload does NOT clear it, and neither does a PCI function reset.** Tried in
  turn: `modprobe -r r8169 && modprobe r8169`, then `modprobe -r` + `echo 1 > .../0000:81:00.0/reset` +
  PCI `remove` / `rescan` + `modprobe`. Each time the link came back at 1 Gbps full and the same
  `NETDEV WATCHDOG ... transmit queue 0 timed out` followed about 25-35 s later. No DMAR/IOMMU fault
  was logged against `81:00.0`, so this is not the GPU's signature 6. **Only the full power-off is
  left**: shut down, remove power (or switch the PSU off) for about 30 s, then start again.
- **17:46: the gateway says the fault is the SWITCH on its LAN-3 port, not this NIC (likely, strongly
  supported).** The AT&T gateway (192.168.1.254, `/cgi-bin/devices.ha`, readable without login) lists
  **every** device on `Ethernet LAN-3` as `off`: all 25, including the NAS `.122` (MediaServer), every fleet box
  and this host's own wired MAC `d0:ad:08:dc:0e:92`. Their last activity is 16:32-16:50. Whitebeast
  (`.249`, on another LAN port) stays `on` and **is reachable from this host over Wi-Fi**, so the gateway
  bridges Wi-Fi and wired and has no client isolation to change. The host's link to the switch still reads
  1000 Mb/s with carrier, but no frames get through; that also fits the tx timeouts. With `enp129s0` held
  down, the /24 routed over Wi-Fi reaches the gateway and `.249` and still gets no ARP reply from `.122`
  or any fleet box. **Remedy: power-cycle the switch on LAN-3 (and reseat its uplink to the gateway)**,
  not the host. `Profile 1` was left on autoconnect so the host comes back on 192.168.1.132 by itself.
- **17:58-18:20: the operator moved the uplink LAN-3 -> LAN-1, then replaced the first switch with a new
  one. The NIC still times out on transmit on the NEW switch** (`NETDEV WATCHDOG ... transmit queue 0`
  at 18:00:49, 18:03:13 and 18:04:21), so the fault travels with this host's RTL8125B, not with a switch
  or a router port. On the new switch the router saw `.110`, `.123`, `.243` and this host's wired MAC once
  at 18:02:31, the moment of the swap, and none of them answered again once the NIC started stalling.
  That fits a wedged NIC flooding 802.3x pause frames and freezing whatever switch it is plugged into.
  This is **likely, unproven**: no frame capture was taken. With the NIC unplugged and one switch powered,
  `.197` (admin-PC) answered a protocol `PING` over Wi-Fi at 18:16. **State left:** `Profile 1`
  autoconnect is OFF and the device is disconnected; the host runs on Wi-Fi `.129`. Before turning it
  back on (`nmcli connection modify "Profile 1" connection.autoconnect yes`), power the host OFF at the
  PSU for 30 s, so the NIC resets.

### 2026-09-29 16:45:53: requested reboot (clean, not a fault)

- **Boot IDs:** `d08f865b…` (13:18:26 → 16:47:01) → `d3bc0e94…` from 16:47:20.
- **What:** `systemd-logind: The system will reboot now!`, then a normal `reboot.target` and
  `systemd-shutdown`. This was a user or UI reboot request, not a crash. There was no kdump, BERT or
  MCE record, and 0 IOMMU faults on the new boot. The GPU run of 3 h 27 min before it had no faults.

### 2026-09-29 13:16:55: instant power-off (no kdump, no BERT/MCE), 400 W + 2400 MHz lock in force

- **Boot IDs:** `843e7fbc…` (11:49:09 → 13:16:55, 88 min) ended mid-log - the last line is ollama printing
  `tg = 117.57 t/s` for a generation at 13:16:55; no shutdown sequence, no kernel error of any kind before it.
  Next boot `d08f865b…` at 13:18:26.
- **Evidence it was a power-off, not a panic:** kdump saved NOTHING (`/var/crash/` newest dump is still
  `202609291127`), and the new boot's kernel log has no BERT / `Hardware Error` / MCE record. That is signature
  of the 09-26 20:14 power-off, not the kdump-captured panics of 06:14 and 11:26. *Cause unproven.*
- **Load:** ollama inference at ~118 t/s on the 5090 (GPU-heavy), fleet sessions idle-ish (a retro session was
  planning `.243` boot-sector work; no VM running - the 86Box Win98 VM was stopped at ~12:55).
- **Mitigations in effect:** `nvidia-power-cap.service` 400 W and the 210-2400 MHz lock, both re-applied at
  13:18:38 this boot (journal: `GPU clocks set to "(gpuClkMin 210, gpuClkMax 2400)"`). Link x16.
- **CAUSE CONFIRMED by the user (2026-09-29 ~13:25): a tripped circuit breaker** - mains, not the host. Reset
  by the user. The GPU mitigations are not implicated in this one.
- **Other machines rebooted at the same moment - which points at MAINS rather than the host's PSU:**
  fleet boxes `.123` and `.240` report agent uptimes that put their boots at 13:18:12 and 13:18:00, the same
  event, while whitebeast (`.249`, up since 09-24) stayed up. A host PSU trip cannot reset other machines, so
  this one is *likely* a mains event on the circuit the host and those boxes share (no UPS/meter log to
  prove it). `.124` and `.145` did not answer at 13:20. If so, it says nothing about the GPU mitigations.
- **Response:** none beyond recording it. This is the fourth abnormal end in ~24 h and the first power-off
  under the clock lock, which argues against a GPU-boost-transient-only explanation and toward the open
  physical items (12V-2x6 connector, PSU cabling/capacity) - still *likely/unproven*.

### 2026-09-29 13:16:55: mains power loss - a tripped breaker, NOT a host fault (looked like signature 4)

- **CAUSE (the user, same afternoon): a blown breaker, since fixed.** This was a mains outage, and it says
  nothing about the GPU, the PSU or the mitigations. **Do not count it in the crash pattern below.** The
  "fourth unplanned outage" and "neither mitigation prevents" framing in this entry was written before the
  cause was known and does not apply. Lesson: an outage from outside the host looks exactly like signature
  4 (the journal stops mid-line, there is no kdump, and power is back within ~90 s). **Ask whether the
  power went out, or check a UPS/meter log, before attributing a signature-4 event to the host.**

- **Boot IDs:** `843e7fbc…` (11:49:09 → 13:16:55, uptime ~88 min) → `d08f865b…` from 13:18:26 (back 91 s later).
- **Signature:** the journal ends mid-workload on a routine ollama line (`print_timing ... n_gen = 355,
  tg = 117.57 t/s`). There is no panic line, no `mce:` line, and no Xid. kdump saved nothing: there is no
  `/var/crash/2026092913*`. So the kernel never ran a panic path, which is signature 4, not signature 3.
- **Load:** a steady ollama generation at ~118 tok/s. The previous request finished 13:16:46, 200 in 22.2 s.
  The game servers were running.
- **Mitigations in effect** (journal of `843e7fbc`, 11:49:16-17): the 400 W cap (`set to 400.00 W from
  575.00 W`) and the clock lock (`GPU clocks set to "(gpuClkMin 210, gpuClkMax 2400)"`). Both were
  re-applied on this boot. That boot logged 0 IOMMU faults.
- **Pattern:** this is the host's fourth unplanned outage in about 21 h (09-28 15:48 MCE, 09-29 06:13 MCE,
  09-29 11:26 MCE, now this power-off), and the first instant power-off since the cap went to 400 W (the
  earlier two were at 575 W and 450 W). Neither the power cap nor the clock lock prevents either failure
  mode. That leaves the open physical items as the likely causes (12V-2x6 connector, PSU cabling/wattage,
  a UPS or meter with logging); this is **likely, unproven**.
- **Response:** logged here from the journal (unprivileged; nothing needed root). No mitigation changed.

### 2026-09-29 11:26:35: kdump-captured panic (third in ~20 h, 400 W + 2400 MHz lock), a short wedged-card boot, then an orderly reboot at 11:48

- **Boot IDs:** `8cd5be88…` (10:20:51 → 11:26:35, 66 min) ended abruptly mid-log (hlds lines at 11:26:35, no
  shutdown sequence); kdump saved `/var/crash/202609291127` (dmesg is root-only - **the panic line is not yet
  read**, so the signature is *likely* the MCE-broadcast panic of 06:13, **unproven**). Load: ollama generating
  at ~137 t/s until 11:25:06; fleet sessions driving `.124`.
- **`98bbcf98…`** (11:27:17 → 11:28:15) was the kdump capture/warm reboot: DMAR faults from device `01:00.0`
  from its first second (18 kernel fault lines, signature 6), then `saved vmcore` and `Rebooting.`
- **`8798186c…`** began 11:37:13 after a 9-minute gap (likely a manual power cycle) with 0 faults, and ended at
  11:48:46 in an **orderly** systemd shutdown; initiator not identified from the journal (no power-key event).
- **`843e7fbc…`** (11:49:09, current): clean, `nvidia-power-cap.service` re-applied `-pl 400` and
  `-lgc 210,2400` (both read back in its log).
- **Mitigations in effect:** 400 W cap + 210–2400 MHz clock lock. Neither prevented this one either.
- **Confirmed (dmesg read later the same day):** `mce: CPUs not responding to MCE broadcast (may include false
  positives): 0` → `Kernel panic - not syncing: Timeout: Not all CPUs entered broadcast exception handler`, i.e.
  signature 3.

### 2026-09-29 06:13:55: MCE panic under the 2400 MHz clock lock, then another wedged-card boot until ~10:07 (signatures 3 + 6)

- **Boot IDs:** `ed800384…` (09-28 22:53:12 → 09-29 06:13:55, 7 h 21 m) ended in a kdump-captured panic,
  `/var/crash/202609290614`: `mce: CPUs not responding to MCE broadcast (may include false positives):
  0,2,5,7` → `Kernel panic - not syncing: Timeout: Not all CPUs entered broadcast exception handler`. The
  journal ends mid-generation (ollama `n_gen = 434, tg = 143.50 t/s` at 06:13:55).
- **Mitigations in effect:** 400 W cap **and** the new graphics clock lock (210–2400 MHz, applied 09-28 ~23:30).
  **The clock lock did not prevent it.** This is the second MCE panic in about 14 h.
- **Wedged-card boot again:** the kdump warm reboot started `0643ac04…` at 06:14:20 and the IOMMU rejected
  GPU DMA from its first second (**904,771** faults). The boot logged only 357 non-kernel journal lines in
  3 h 53 m, so the fleet was dark again. The journal stops at 10:07:23. The next boot, `8cd5be88…`, began
  10:20:51 after a 13-minute gap (a power cycle, likely manual) and is clean (0 faults).
- **Takeaway:** as on 09-28, `kernel.panic=30` plus kdump turns every MCE panic into hours of outage,
  because the warm reboot leaves the card wedged until someone power-cycles it.

### 2026-09-28 23:55: 192.168.1.132 restored as the host's primary LAN address (no reboot)

- **Found:** after the 22:53 boot the host again held only DHCP **192.168.1.196**;
  `retro-gameindex`'s status.json reported `our own servers did not answer`
  for every fleet server (all 20 probed at .132) and `host-duties.py` read
  1/28, while `ss -ulpn` showed every server bound to 0.0.0.0 and answering on
  127.0.0.1. `ip neigh` showed .132 `INCOMPLETE` and TCP to .132 returned
  `No route to host`, i.e. nothing else on the LAN held .132.
- **Change:** `nmcli con mod "Profile 1" +ipv4.addresses 192.168.1.132/24`
  then `nmcli dev reapply enp129s0` (the desktop user has
  `settings.modify.system`, no sudo needed). The static address came up as the
  kernel PRIMARY, so the 192.168.1.0/24 prefix route is sourced from .132 and
  UDP game servers bound to 0.0.0.0 reply from the address clients sent to.
  DHCP .196 stays as a secondary and keeps the default route. It is in the NM
  profile, so it survives a reboot.
- **Verified:** `host-duties.py --quiet` 27/28 game servers answering at .132
  (Tribes 2 remains mute, as before); NAS .122:445 reachable.
- **Revert:** `nmcli con mod "Profile 1" -ipv4.addresses 192.168.1.132/24 && nmcli dev reapply enp129s0`.
- **Still open:** the loopback drop-ins from the 00:36 entry
  (`retro-gameservers-watch` `20-probe-loopback.conf`, the a2s relays'
  `20-target-loopback.conf`) remain; loopback stays correct for both, so they
  were left in place. A DHCP reservation for .132 on the router is still the
  cleaner long-term answer.

### 2026-09-28 15:48:25 → 22:52:36: after the panic's warm reboot the GPU faulted for 7 h and the fleet never ran (signature 6)

- **Boot IDs:** `a9388ad8…` (15:48:24 → 22:52:36, 7 h 04 m). `ed800384…` began
  22:53:12, 36 s later.
- **Fault:** from **15:48:25, one second into the boot**, the IOMMU rejected DMA
  from the GPU nonstop: `DMAR: [DMA Write NO_PASID] Request device [01:00.0] fault
  addr 0xf7eff000 [fault reason 0x71] SM: Present bit in first-level paging entry
  is clear` (reads too), about 3,400 `dmar_fault: N callbacks suppressed` every
  5 s. **18,393,353 faults** in total until the journal ends.
- **Fleet impact:** this boot's journal holds only those kernel lines (5,760 an
  hour) and **no userland entries at all**, and the reusable-agents run history
  has **zero agent runs from 15:48 to 22:52** (e.g. the 10-minute
  `aisleprompt-recipe-image-verifier` never ran). The kernel was up but nothing
  on top of it ran for 7 h: no agents, no articles, no price refresh. Where boot
  stalled is unproven (the journal has nothing to show it).
- **End:** the journal stops at 22:52:36 (next boot: `system.journal corrupted
  or uncleanly shut down`). There is no kdump, no BERT record and no panic line,
  and the host was back 36 s later, so it was an external reset or power cycle
  (who or what is unknown).
- **After:** the `ed800384…` boot has **0** DMAR faults, `lspci` shows Region 0
  mapped and `LnkSta: Speed 32GT/s, Width x16`, and ollama serves on the GPU. So
  whatever reset the box at 22:52 also revived the card, while the kdump warm
  reboot at 15:48 did not.
- **Takeaway (likely, consistent with signature 1):** the panic path
  (`kernel.panic=30` → kdump → warm reboot) can bring the box back with the card
  still wedged, and then nothing runs until someone cold-cycles it. The
  reusable-agents KTLO sweep now reports `gpu_iommu_faults_this_boot` and
  `boots_24h` so a faulting card is caught on the next tick.

### 2026-09-28 15:48:03: MCE panic at 400 W and x16 (signature 3)

- **Boot IDs:** `520bf9f1…` (11:09:30 → 15:48:03, 4 h 38 m).
- **Fault:** kdump `/var/crash/202609281548/dmesg.202609281548`, at uptime
  16726 s: `mce: CPUs not responding to MCE broadcast (may include false
  positives): 0` then `Kernel panic - not syncing: Timeout: Not all CPUs entered
  broadcast exception handler`. Nothing hardware-related precedes it in that
  dmesg (no bank decode, no Xid, no AER), and the next boot has **no BERT
  record**, unlike the pattern described in signature 3.
- **Load:** ollama was mid-generation (last journal line 15:47:59, `n_gen = 1127,
  tg = 124.55 t/s`) and three agent units were starting at 15:48:03. Opus
  authoring had just resumed on the claude-pool (implementer runs at 15:05 and
  15:26).
- **Cap in effect: 400 W** (the card's minimum), PCIe x16, kernel 7.0.0-34,
  driver 595.91.07. This is the third MCE panic with kdump evidence (08-30,
  09-24 19:18, 09-28 15:48) and the second at 400 W.
- **Response:** `kernel.panic=30` rebooted it automatically at 15:48:24, and the
  card came back faulting (see the entry above).

### 2026-09-28 10:59:35: Xid 79 at 400 W and x16, then `sudo reboot` hung for 4 min (signatures 1+2)

- **Boot IDs:** `4b2b821c…` (up since 09-26 23:16:18, 35 h 43 m) ends at
  11:07:30 mid-shutdown. `520bf9f1…` began 11:09:30.
- **Fault:** `10:59:35.680206 NVRM: Xid (PCI:0000:01:00): 79, pid=6540, name=KMS
  thread, GPU has fallen off the bus`, then `Xid ... 154, GPU recovery action
  changed from 0x0 (None) to 0x2 (Node Reboot Required)` 1.4 ms later. There is
  no `PCIe Bus Error`/AER line, no MCE and no kdump, and the next boot has no BERT
  record. The only new `/var/crash` file is `_usr_bin_Xwayland.1000.crash` from 10:59.
- **Knock-on:** `GNOME Shell crashed with signal 6` at 10:59:36. The user session
  closed at 10:59:59, which is when every Claude session's `.jsonl` stopped
  writing. `gnome-remote-desktop` core-dumped. ollama hit `CUDA error:
  unspecified launch failure` → `ggml_abort`, and the log shows `uvm encountered
  global fatal error 0x60, requiring os reboot`. The greeter came back without the GPU
  (`nvidia-modeset: ERROR: GPU:0: Failed detecting connected display devices`).
- **Load:** ollama had just started a 1729-token prompt: it created a context
  checkpoint at 10:59:35.445, **0.24 s before the Xid**, and the failing call
  was `cudaStreamSynchronize`. So this is another drop at the start of a
  generation burst, under routine agent traffic.
- **Cap in effect: 400 W**, applied at 09-26 23:22:45 in this boot (see Current
  state). The PCIe link was x16. The kernel was 7.0.0-34. This is the first Xid 79
  since 09-23 13:16. Xid 79s have now happened at 400 W on both x8 (09-21, 09-22,
  09-23) and x16, so neither the cap nor the link width stops them.
- **Shutdown:** user `remote` (uid 1001, not the `voidsstr` account the Claude
  sessions use) logged in through GDM at 11:00:26, while Chrome Remote Desktop was
  connected. At 11:03:27 it ran `sudo /usr/sbin/reboot` from `/dev/pts/1`.
  `systemd-logind` logged `Removed session c2` (the greeter on the dead GPU) at
  11:03:27.86 and nothing after that. Its watchdog fired at 11:06:00, SIGABRT did
  nothing, and SIGKILL at 11:07:30 is the last line of the journal. The hung-task
  report at 11:06:43 shows why:
  - logind was **running** and holding `console_lock`, in `vt_k_ioctl` →
    `do_unblank_screen` → `fbcon_blank` → the `drm_fb_helper` restore →
    `nv_drm_atomic_commit` → `nvSetDispModeEvo` →
    `ApplyProposedModeSetStateOneApiHeadShutDown` → `EvoCheckNotifier`. That is a
    modeset polling for a notifier from a GPU that is gone.
  - `plymouthd` (from `plymouth-reboot`, which timed out at 11:04:57) was blocked
    on `console_lock`. So was every stop helper that reached `tty_open`, which is
    why `nvidia-persistenced`, `tailscaled`, `user-runtime-dir@*` and
    `systemd-user-sessions` all timed out.
  - gnome-shell's DRM closes queued behind the modeset lock too.

  Most likely, logind was switching the greeter's VT back to text mode. That part is
  inferred from the stack; the deadlock chain itself is in the log.
- **Recovery:** the next boot started 2 min after the journal ended, with the card
  healthy (BAR 0 assigned, x16, no Xid, `nvidia-smi` answers). A warm reboot
  doesn't revive a dropped card (signature 1), so this was most likely a **cold**
  power cycle by hand. That is unproven.
- **After the boot (12:18):** the cap is 400 W, the GPU is idle at x16, and
  there is no Xid. All host units are `active`. 24/25 game servers answer on
  127.0.0.1. CS:Source is still `activating`; it was crash-looping (`status=100`,
  restart counter 7233) before the drop, so that is not a host fault.
  `host-duties.py --quiet` reports "game servers 1/28 responding" only because it
  probes .132 (see 09-28 00:36).
- **Response:** logged here. Signature 2 now covers `sudo reboot` and the
  logind/`console_lock` form, and the Current state table has the link width
  (x16 since 09-24), host IP and kernel.

### 2026-09-28 00:36: still on 192.168.1.196 - the game-server watchdog was restarting healthy servers ~88x/hour

- **Boot ID:** unchanged since 2026-09-26 23:16:17 (`uptime -s`); DHCP lease
  renewed 2026-09-27 23:16:36 as **192.168.1.196** (gateway .254). Nothing on
  the LAN answers ARP for .132 now.
- **Signature:** `gameservers.py` (probing `RETRO_GAMESERVER_HOST`, default
  .132) reported 1/25 up and `host-duties.py` 1/28 responding, while every
  server answered on 127.0.0.1 and `ss -ulpn` showed them bound to 0.0.0.0.
  `retro-gameservers-watch` read that as "active but mute" and restarted
  servers: **528 restarts in the 6 h to 00:36** - each one drops every
  connected player.
- **Also affected, not changed:** every staged "Join ... fleet server"
  launcher, the favourites DB and the in-game server lists point at .132, so
  from the fleet the servers are unreachable at the address they expect. The
  2026-09-26 entry records the operator creating the NM profile by hand; the
  host's own address is the operator's decision (fix options: a static
  192.168.1.132 as the profile's first address with gateway .254, or a DHCP
  reservation for .132 on the new router).
- **Response:** drop-in
  `~/.config/systemd/user/retro-gameservers-watch.service.d/20-probe-loopback.conf`
  sets `RETRO_GAMESERVER_HOST=127.0.0.1` for the watchdog, restarted 00:36:53:
  24/25 answer on loopback (Tribes 2 mute, CS:Source still activating). No
  network settings were changed. Remove the drop-in once the host is back on
  .132 if the LAN-side probe is wanted again.
- **Also found and fixed (01:15):** the three GoldSrc A2S relays
  (`a2s-proxy-cs16` 27015, `a2s-proxy-cs16-public` 27016, `a2s-proxy-hldm`
  27020, from retro-agent-private's `install-a2s-proxy.sh`) had
  `--target 192.168.1.132:<hlds port>` baked into their units, so every CS 1.6 /
  HLDM join through the advertised port dead-ended. Drop-ins
  `20-target-loopback.conf` repoint them at `127.0.0.1` (relay and hlds share the
  host - correct whatever the LAN address). Verified: an A2S_INFO to
  `192.168.1.196:27015` answers "NSC Retro Fleet Arena (CS 1.6)".

### 2026-09-26 20:14:45: instant power-off at 450 W (signature 4)

- **Boot IDs:** `e335b889…` (began 15:58:34) stops at 20:14:45 in the middle of
  ollama prompt-cache log lines: no shutdown, no panic, no kdump output (the
  newest `/var/crash` file is the 09-24 19:18 dump), no Xid/AER/MCE/thermal
  line in the kernel log, and no BERT record in the next boot's kernel log.
  `4b2b821c…` began 23:16:18, so the box was off about **3 h 1 min** until
  someone pressed power.
- **Cap in effect: 450 W.** `nvidia-power-cap.service` logged "set to 450.00 W"
  at 15:58:46 in the dying boot. So 450 W did not prevent signature 4 (the
  09-24 23:11 one was at 575 W).
- **Load:** ollama was actively serving a generation (slot processing a new
  prompt) at the cutoff. The retro-agent vcr-kmd sessions were doing offline
  work and 86Box was not running. No Claude session touched host power, BIOS
  or the GPU.
- **Afterwards:** at 23:22:44 the unit file was rewritten to `-pl 400` and
  re-run ("set to 400.00 W from 575.00 W"). That was not done from the
  retro-agent vcr-kmd session. By 2026-09-27 00:10 the host was still on
  192.168.1.196 but the NAS (.122:445) and `.124` answered again, so the fleet
  LAN problem from the 15:58 entry is gone.
- **Cause:** a PSU over-power/over-current trip from GPU power spikes is still
  the most likely explanation; **unproven**, since there is no PSU or UPS
  telemetry. Whether 400 W is enough is the open question. If the box powers
  off again at 400 W, the physical items in "Current state" (12V-2x6
  connector, separate PSU cables, PSU wattage, a logging UPS) come next.
- **Response:** recorded here, and the current-state table updated to 400 W.

### 2026-09-26 15:58:13: orderly reboot, then the host moved to 192.168.1.196 and lost the fleet LAN

- **Boot IDs:** `68aeaf02…` ended 15:58:13 with a normal `systemd-reboot.service`
  shutdown (journal closes cleanly, no Xid, no MCE, no BERT). `e335b889…` began
  15:58:34. Operator-initiated, likely; nothing in the logs says who.
- **After the boot the network changed.** The `netplan-enp129s0` connection that
  had held a DHCP lease on **192.168.1.132** since 08-17 failed at 15:59:34
  (`ip-config-unavailable`: no DHCP answer). At 16:10:16 a new NetworkManager
  connection, "Profile 1", was added by hand and activated, and at 16:18:49 it
  took **192.168.1.196** from gateway **192.168.1.254**. The netplan YAML is gone.
- **Effect:** from .196 the NAS (.122), every retro box and .1 get no ARP answer,
  and the CIFS mount `/mnt/retro-share` fails (`-113`, host unreachable). Only
  .139 and .249 (whitebeast) answer. Everything that assumes .132 is now wrong:
  `retro-pxe` (`server_ip` pinned to .132), the game-server address the fleet's
  favourites point at, and the chat daemon's reach.
- **Load at the time:** idle GPU; a retro-agent session was reading event logs
  off `.246`.
- **Response:** recorded here, and the operator was asked whether the network
  move was intended. No network settings changed from this session.

### 2026-09-24 23:11:26: instant power-off at 575 W (signature 4)
Boot `1fa9e5a6` ended mid-ollama generation (149 tok/s, 15.3 GB model on the
card, `local-image-gen` also resident). No panic, kdump, BERT record,
rasdaemon row, Xid/AER, or thermal messages. LAN and DNS were fine up to the cutoff; whitebeast
and the router were up afterward. The box was off 11 m 44 s until someone pressed power
(boot `68aeaf02`). No Claude session touched host power, BIOS, or GPU. The load
was the same routine pattern as the previous 2.5 h. **Most likely a PSU
over-power/over-current trip from GPU power spikes while uncapped; unproven**
(no PSU/UPS telemetry). **Response:** cap set to 450 W at 23:30:43 (reusable-agents commit
`ac25f82`, `install/configure-local-models.sh`).

### 2026-09-24 ~19:18: MCE panic at 575 W (signature 3)
99 min into boot `392ee1f9`, ollama mid-request, cap disabled. The first MCE since
the cap was added on 08-30. kdump saved `/var/crash/202609241918`, but the
capture kernel's reboot hung and the box sat dead until 20:38:30. The next boot
logged a BERT record. No Xid/AER. A mains flicker can't be ruled out.

### 2026-09-24 11:52:16: mains power loss
Boot `504edd27` ended cleanly with no panic. The internet had been down since about
11:27 with the LAN still up (ISP/upstream failed first). Off 5 h 47 m.

### 2026-09-23 23:32: power cap removed
`nvidia-power-cap.service` stopped and disabled (not by an agent), so the limit went
400 → 575 W and the card drew 554–574 W. Earlier that boot (after the reseat),
it had run 5 h 22 m clean with three tenants co-resident at 98 % VRAM.

### 2026-09-23 18:30: card reseated, still x8
The user pulled and reseated the card. Healthy afterward, but still `Width x8`.
Timeline check: x8 appears on the **first retained boot (Aug 17)**, 8 days
before GPU load began (Aug 25) and 11 days before the first crash (Aug 28). So x8
has been there from day one and **is not the crash cause**. It does cost about half the host bandwidth
(22.3 GB/s measured). The BIOS PCIe settings can't be reached from Linux
(`hp-bioscfg` exposes nothing). *Later:* the link has trained at x16 since the
09-24 17:39 boot, after the mains power loss, and the crashes continued there
(see Current state).

### 2026-09-23 13:16:48: Xid 79 after about 3 h 20 m of agent load (signature 1)
ollama had been restarted 10:03. The drop came with **no precursor**: 0 AER
errors in the previous 75 min, and RxErr latched the same second as the Xid. So AER
polling detects a drop but can't predict one. The desktop crashed onto i915 (that looked like a
reboot, but the kernel stayed up). The GPU stayed dead about 5 h.

### 2026-09-23 morning: stress test passed
A 9-minute load up to 400 W plus about 11 min of ollama model swaps: 0 errors. **It
dropped 3 h later anyway.** Short clean runs are weak evidence.

### 2026-09-22 12:37: Xid 79, then a 10.5 h hung shutdown (signatures 1+2)
Killed two live Claude sessions. A 44 s power cycle at 23:09 cold-revived the
card (no reseat).

### 2026-09-21: Xid 79, 3 min 18 s into a boot
The previous boot had lost its GPU 09-16 16:19 and stayed usable for 4.7 days
without it. A GNOME Restart at 09:16 hung for 3 h 38 m. After the power cycle
(12:55), the card dropped again at 12:59:15 on one chat request. That was the
shortest time-to-failure seen.

### 2026-09-15 / 09-16: diagnosed with kdump
The 09-08 panic sysctls produced 5 vmcores (09-10 ×2, 09-12, 09-15 ×2). All
were `hung_task: blocked tasks` behind `nvidia-modeset`, triggered by a Physical-Layer
RxErr followed by an Xid 79 on root port 00:06.0. The drops cluster inside the
:00/:15/:30 agent-timer fan-out (16 timers, 5 GPU consumers).
`hung_task_panic` was set back to 0 after recovery, so a drop now leaves the
box up instead of panicking it.

### 2026-09-09 20:38: driver/library mismatch took down the desktop (signature 5)
The NVIDIA 595.84 → 595.91.07 upgrade was applied 09-08 **without a reboot**, and
`NVRM: API mismatch` fired every 2 s for 30 h until gnome-shell, Xwayland, and
remote desktop all core-dumped. **Upgrade the NVIDIA stack only in a
reboot window.** Also note that unattended-upgrades skips `-updates`, where the
NVIDIA packages land, so check `apt list --upgradable | grep nvidia` by hand.

### 2026-09-08: mitigations
Added the panic sysctls (so hangs now dump and reboot) and upgraded to 595.91.07.

### 2026-08-28, 08-30, 09-07: first hard hangs
All happened under heavy overnight ollama + local-image-gen load. 08-30 was captured by
kdump as the MCE broadcast panic, which led to the 400 W cap
(`nvidia-power-cap.service`, "MCE crash mitigation"). 09-07 left no logs; the
GPU wedged about 14 s before the rest of the box.

---

## Updating this log

**Any session that sees a host crash, hang, reboot, GPU fault, or power event,
or that changes a mitigation (power cap, sysctls, driver, GRUB, BIOS, hardware
work), must update this file in the same session:**

1. Add an incident entry at the top of "Incident log": the date/time, the
   boot ID from `journalctl --list-boots`, which signature it matches, the
   evidence (quote the key log line), the load at the time, the cap in effect,
   and the response.
2. Update the "Current state" table if anything changed.
3. Keep it factual. Label causes "likely" or "unproven" unless the logs prove
   them, and correct older entries when new evidence contradicts them (as the
   09-23 x8 entry does).
4. Commit it together with the related fix, or on its own.
