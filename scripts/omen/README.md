# retro-omen-fan: the root fan service for the dev host

The dev host (192.168.1.132) is an HP OMEN 45L, DMI board **8D2C**. Its six case
fans can be read and driven only as root: the EC window through `/dev/mem`, and
the BIOS WMI call through `/proc/acpi/call` (the out-of-tree `acpi_call` module).
The fleet brain runs as an ordinary user, so it must never touch either.

`omen_fan_service.py` is a small stdlib-only daemon that does, as root, from a
**root-owned copy in `/opt/retro-omen-fan/`**. It offers a status read and a
bounded "auto / max" switch on a Unix socket, and nothing else. The brain's
`omen_status` / `omen_set_fan` tools (`scripts/retro_brain_omen.py`) are its
client.

| file | what |
|---|---|
| `omen_fan_service.py` | the service (also `--check`, `--release`, and a tiny `--status` / `--set` client) |
| `retro-omen-fan.service` | the systemd SYSTEM unit (runs the `/opt` copy) |
| `install-omen-fan-service.sh` | install / upgrade / `--uninstall` / `--dry-run` |
| `tests/python/test_omen_fan_service.py` | the tests (fakes only: no EC, WMI, sysfs or modprobe) |

## The socket protocol

`/run/retro-omen-fan/omen.sock`: owner root, group = the brain user's group
(`RETRO_OMEN_FAN_GROUP`, default `voidsstr`), mode 0660. One JSON object per line
each way; several requests per connection are fine; a request is at most 4096
bytes.

```
{"op":"status"}
{"op":"set","mode":"max","minutes":30,"requested_by":"web admin Perry","reason":"long render"}
{"op":"set","mode":"auto","requested_by":"web admin Perry","reason":"done"}
```

* `minutes` 1-240, only with `max`, default 30. `requested_by` is required, 1-80
  characters; `reason` is optional, at most 200. Neither may hold control
  characters or line breaks, because both go to the journal.
* **Any other field is refused** (`bad_field`). There is no way to send a command
  id, a byte or a register: the service can produce exactly two WMI sequences.

A `set` returns the status (below) **after** the change was applied and read back
(this can take up to ~10 s). Errors are `{"error": <code>, "detail": <text>}`:

| error | meaning |
|---|---|
| `omenfan_tui_running` | an omenfan TUI is in control (`detail`: `pid N on pts/7`); nothing was sent |
| `unsupported_board` | not board 8D2C: no fan control here |
| `busy` | another change is being applied/verified; ask again in a few seconds |
| `wmi_unavailable` | `acpi_call` could not be loaded (detail says why) |
| `wmi_failed` | a WMI call failed; any half-applied MAX is undone (AUTO is owed and retried) |
| `stopping` | the service is shutting down |
| `bad_request` / `unknown_op` / `bad_field` / `request_too_large` | a malformed request |
| `internal` | a bug; MAX (if held) was handed back to BIOS auto - see the journal |

Status:

```json
{"board": "8D2C",
 "ec": {"temps": {"cpu": 52, "board": 40, "vrm": 44, "dimm1": 41, "dimm2": 42, "dimm3": 41, "dimm4": 42},
        "fans": [{"name": "Rear 1", "rpm": 1180, "duty": 20}, "... Rear 2, Front 1-3, Fan 6"],
        "heartbeat": 117, "ok": true, "error": null, "note": "..."},
 "control": {"mode": "auto|max", "requested_by": "...", "reason": "...",
             "since": "2026-11-30T12:12:17-05:00", "lease_expires": null, "lease_remaining_s": null,
             "verified": {"ok": true, "detail": "duty [...] -> [...]; rpm [...] -> [...]; ..."},
             "tui_running": false, "tui": null, "last_error": null,
             "available": true, "auto_owed": false, "firmware_fan_max": false, "acpi_call_loaded": true},
 "service": {"version": "1.0.0", "uptime_s": 7380, "pid": 4242}}
```

* `verified.ok` is `true` or `false` only when there was a read-back, and `null`
  when no change has been made since start (or while one is being verified).
* `firmware_fan_max` is the firmware's own fan-max flag, read through the in-tree
  hp-wmi driver (`/sys/class/hwmon/*/pwm1_enable`: 0 = on, 2 = off), or `null`.
* `auto_owed`: an AUTO the service still has to deliver (it retries every 2 s).
* On another board there is a top-level `"unsupported": "..."`, `ec.ok` is false
  and the EC is never read.

## What it does to the fans

| | WMI (`\_SB.WMID.WMAA` via acpi_call) | when |
|---|---|---|
| **MAX** | `0x10` keepalive, `0x2E` with six `0xE0` bytes, `0x27` = 1 | on `set max`, then **re-sent every 2 s** while held |
| **AUTO** | `0x27` = 0, then `0x2E` `00 00` | once; then hands-off: no keepalive, nothing |

Both are omenfan's own sequences (`omenfan/fan.py:141-152` and `:284-292`; commit
`187e762`: one `0x00` inside a six-byte `0x2E` makes the 8D2C firmware drop the
whole command). The service never writes the EC.

**MAX is a lease** and always ends in AUTO:
* at lease expiry (1-240 minutes);
* on SIGTERM, SIGINT or SIGHUP, at process exit (`atexit`), and on any unhandled
  error (control loop, request handler, any thread);
* when an omenfan TUI starts (one AUTO, then the TUI is in control);
* when three MAX re-sends in a row fail;
* after a crash or SIGKILL: systemd restarts the service (`Restart=always`, a
  30 s watchdog on the hold loop) and **start-up sends AUTO before serving
  anything**.

If an AUTO cannot be sent it stays owed and is retried every 2 s. The service
never goes back to re-sending MAX.

**Never while an omenfan TUI is in control.** Any `omenfan.pyz`, `omenfan-wrapper`,
`python3 -m omenfan`, `python3 .../omenfan` (the `~/.local/bin` symlink),
`/bin/sh /usr/local/bin/omenfan` or `sudo omenfan` process counts, unless it was
started with `--monitor-only`. Only the PROGRAM a process runs is matched - argv[0],
the script or `-m` module of a python interpreter, the script of a sh/bash, or the
command a launcher (sudo, doas, pkexec, run0) starts - and only when its
**effective uid is root** (read from `/proc/<pid>/status`): a non-root omenfan cannot
open `/proc/acpi/call` or `/dev/mem`, so it is monitor-only by construction. Until
the 2026-11-30 review a name anywhere in argv counted, whoever owned the process, so
`vim omenfan-wrapper`, `make build` (`python3 -m zipapp ... -o omenfan.pyz`) or any
account's `exec -a omenfan.pyz sleep infinity` vetoed fan control and ended a MAX
lease within seconds. While one runs, `set` is refused and the start-up AUTO waits
for it to quit. A process scan that fails counts as a TUI.

**acpi_call** (out of tree, unsigned; loading it taints the kernel) is
`modprobe`d only by the first `set` that may need it, never at start-up. When it is
not loaded at start, no WMI fan state of this service can be in force (it never
unloads the module), so the start-up AUTO is skipped and that is logged - and a
`set auto` in that state sends nothing either when the EC read shows nothing to
undo (firmware fan-max not on, not every duty at the MAX level): it answers with
that read-back as `verified` ("nothing to undo, nothing sent"). An unreadable EC, a
fan-max that reads on, or every duty at MAX still loads the module and sends AUTO.

All WMI calls go through one lock: acpi_call has a single unlocked result buffer.

### Verification (read back, never assumed)

After every change the EC is polled every 0.5 s for up to 10 s:
* **MAX** is confirmed when all six live duty bytes (`0x130-0x135`) read at least
  95, and the total RPM rose (unless the fans were already at MAX).
* **AUTO** is confirmed when the firmware's fan-max flag does not read on and at
  least one channel is below the MAX level.

The `detail` records the duty and RPM before and after, the fan-max flag, whether
the EC heartbeat moved, and any non-zero BIOS return code.

### Not yet measured on the hardware

These come from the omenfan research and remain open. The service reports what it
sees rather than assuming:
* the duty value MAX produces (assumed 100 per commit 187e762; the threshold is 95);
* whether `0x2E 00 00` returns every channel, Fan 6 included, to the BIOS after a
  six-byte payload;
* whether the firmware ever expires `0x2E` / `0x27` by itself;
* what the temperature addresses mean on 8D2C (`0x100` CPU, `0x102` board, `0x104` VRM,
  `0x106-0x10C` DIMMs are omenfan's generic desktop map), and whether `0x0FF` is a
  live heartbeat. `0x133` is Front 2's duty here, so no perf mode is reported.

**The first real `set max` / `set auto` is therefore a measurement.** Read
`verified.detail` (and the journal line) and record the numbers in the findings log
(`retro-3dfx/FINDINGS.md`) and in this section. The service refuses to act while
the omenfan TUI runs, so the owner has to quit it first.

## Install, check, remove

```bash
# look first (no root, changes nothing):
bash scripts/omen/install-omen-fan-service.sh --dry-run
# install / upgrade (safe to re-run: unchanged files are left alone, and a running
# service is NOT restarted unless a file changed - a restart ends a MAX hold):
sudo bash scripts/omen/install-omen-fan-service.sh [--group voidsstr] [--expect-sha256 <sha of omen_fan_service.py>]

systemctl status retro-omen-fan
journalctl -u retro-omen-fan -f                      # every set: who, why, the read-back
python3 /opt/retro-omen-fan/omen_fan_service.py --status                # as a member of the group
python3 /opt/retro-omen-fan/omen_fan_service.py --set max --minutes 5 --reason "test"
sudo python3 -I -S -B /opt/retro-omen-fan/omen_fan_service.py --check   # read-only, sends nothing

sudo bash scripts/omen/install-omen-fan-service.sh --uninstall
```

The installer prints every action it takes. `--uninstall` first asks the running
service for AUTO. If the service is not running, it sends AUTO once through the
installed copy (`--release`, which never loads acpi_call and never acts while a TUI
runs). It then stops, disables and removes the unit, `/opt/retro-omen-fan` and
`/etc/retro-omen-fan`. acpi_call stays loaded until the next boot.

## Safety model

* **Root never runs user-writable code.** The unit runs
  `/usr/bin/python3 -I -S -B /opt/retro-omen-fan/omen_fan_service.py`: isolated,
  with no site-packages and no `.pyc` writes. As root the service refuses to start
  if its own file, any directory above it, or the interpreter is not root-owned, is
  group/world-writable, or is a symlink. That check catches MISTAKES, such as a unit
  pointed back at the checkout. It cannot stop a deliberately edited file, because
  Python has already run the module by the time it checks. Defending against an
  edited file is the installer's job: it copies, and `--expect-sha256` pins. Nothing
  is imported from the omen-fan-control checkout: the few EC/WMI pieces are vendored,
  each with an `omenfan/<file>.py:<line>` citation.
* **The installer copies, it does not point.** Each file goes to a root-owned 0600
  temp file. It is checked there (the service marker, a syntax parse, the unit's
  single `ExecStart` line, and the optional `--expect-sha256` pin), and only then
  made 0644 and moved into place. The only Python it runs as root is the `/opt`
  copy. **The installer itself lives in the user-writable checkout, so review it
  (and `git diff`) before you `sudo` it.** `--expect-sha256` pins the exact service
  file you reviewed.
* **Hardening** (`systemd-analyze security`: 2.7 OK). The only capabilities are
  `CAP_SYS_RAWIO`, `CAP_SYS_MODULE` and `CAP_CHOWN`. It sees `/dev/mem` read-only
  and no other device, has `ProtectSystem=strict`, `ProtectHome=yes`, a private
  network, `AF_UNIX` only, and a `@system-service @module` syscall filter. It does
  NOT set `ProtectKernelTunables` (which would make `/proc/acpi/call` read-only),
  `ProtectKernelModules` (modprobe), `PrivateDevices` (`/dev/mem`), or
  `ProtectProc` (the TUI scan).
* **Who can use the socket:** every member of its group. On this host the
  `voidsstr` group also lists `ollama`. To narrow it, create a group with only
  the brain user and install with `--group <it>`.
* Admin gating (only site admins may change fans) is the brain's and the site's
  job; this service only bounds what can be asked.
