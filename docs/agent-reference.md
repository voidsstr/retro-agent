# Retro Agent - reference

*Moved here from the top-level [README](../README.md) on 2026-12-16, when the README became a showcase page. The text is carried over from the README, with its links adjusted to this folder; notes marked **Since this was written** or **Correction** were added on that date and say what the code has since changed, with a link to where.*

The [README](../README.md) is the overview of the agent and the fleet. This
page is the reference behind it:

- [Overview](#overview)
- [Architecture](#architecture)
- [Protocol](#protocol)
- [Command Reference](#command-reference) and
  [commands added since](#commands-added-since-these-tables-were-written)
- [Getting Started](#getting-started) and [Agent Flags](#agent-flags)
- [Purpose & Scope](#purpose--scope) and [Security](#security)
- [Auto-Update](#auto-update) and [Releasing New Versions](#releasing-new-versions)
- [Win98 Known Issues](#win98-known-issues)
- [Project Structure](#project-structure)
- [Contributing](#contributing) and [License](#license), as the README stated them

Worked examples of driving the agent from a language model are in
[agent-cookbook.md](agent-cookbook.md).

## Overview

Until 2026-12-16 the README was titled **Retro Agent — AI-Powered Remote Management for Retro PCs**, under the line:

**Give your Pentium II a smarter assistant than most developers had in 2003.**

A ~200KB C binary that runs on Windows 98 SE, 2000, and XP (plus Linux). It exposes system info, file IO, registry, process control, UI automation, and hardware diagnostics over a simple TCP protocol — designed from the ground up to be operated by LLMs.

Connect from Python, pipe it to Claude or GPT, and suddenly your vintage hardware has a state-of-the-art AI that can diagnose why your Sound Blaster isn't working, install NVIDIA drivers via GUI automation, or configure your Voodoo 5500 for optimal Glide performance.

The built-in **Retro Chat** client takes it further: type a prompt directly on the retro PC's console, and the **Retro Chat brain** — a standalone Claude agent on your modern dev box — processes it with the *full Claude toolbox*, then streams the response back to your 16-color Win98 terminal. The brain runs as an auto‑starting service and needs no Claude Code session open; see [`scripts/README-chat-brain.md`](../scripts/README-chat-brain.md).

> [!NOTE]
> **Since this was written:** the agent also runs on Windows 7, and on Windows
> 10/11 it answers and observes but applies nothing to the host unless told to
> (agent 1.82.0+, [`agent/src/hostpolicy.h`](../agent/src/hostpolicy.h)). The chat
> brain's default backend is now a local model with an automatic fallback to
> Claude; a prompt answered by the local model gets the fleet tools only - see
> "Backends" in [`scripts/README-chat-brain.md`](../scripts/README-chat-brain.md).

Three things are built on top of the agent, each documented below:

| | What it is |
|---|---|
| [**Retro Chat**](retro-chat.md#retro-chat--ai-on-a-25-year-old-os) | A Claude agent answering on the retro PC's own console, with live status and streamed output |
| [**Retro DOS**](retro-dos.md#retro-dos--a-game-manager-and-the-agentchat-running-on-real-dos) | A 16-bit game manager (browse ~3,000 titles, install over the LAN, play) and the agent+chat as a single real-mode exe |
| [**Fleet AI**](fleet-ai.md#fleet-ai--training-and-inference-on-vintage-hardware-contributors-welcome) | A dependency-free ML engine: int8 CNN inference, on-device training, distributed data-parallel runs across period hardware |
| [**Unattended imaging**](unattended-imaging.md#unattended-xp-imaging--bare-metal-to-a-playable-machine) | PXE-installs XP on bare metal and provisions the machine with staged games, patches, wallpaper and utilities — no operator |

## Architecture

```
                    TCP :9898               UDP :9899
  ┌──────────┐    <------------->    ┌─────────────────┐
  |  Client   |    commands/         |   retro_agent    |
  | (Python)  |    responses         |  (C, ~200KB)     |---> broadcasts
  └──────────┘                       └─────────────────┘    discovery
                                            |
                                     Win98/XP/2K/Linux
```

**Agent** (`agent/`): Cross-compiled C binary for Windows (MinGW-w64, i586 target). Runs as console app or NT service. ~200KB, no runtime dependencies beyond system DLLs.

**Linux Agent** (`agent-linux/`): Native C binary for x86_64 and ARM. Subset of Windows commands adapted for POSIX.

**Python Client** (`client/`): Async TCP client library. Handles framing, authentication, command dispatch, and LAN discovery.

## Protocol

Length-prefixed binary frames over TCP:

```
Send:    [uint32 LE length][payload bytes]
Receive: [uint32 LE length][status_byte][data bytes]

Status bytes:
  0x00 = text response (ASCII)
  0x01 = binary response (screenshots, file downloads)
  0xFF = error (ASCII error message)
```

Authentication: first frame must be `AUTH <secret>`. Set the secret with `-s <secret>` when starting the agent.

Discovery: agents broadcast `RETRO|hostname|ip|port|os|cpu|ram_mb|os_family` on UDP 9899 every 30 seconds.

> [!NOTE]
> The frame layout and the ports are defined once, in
> [`agent/shared/frameproto.h`](../agent/shared/frameproto.h), which the DOS agent
> (`DOSCHAT.EXE`) shares. Besides TCP 9898 the agent listens on TCP 9897, a second
> port for direct script access.

## Command Reference

### System Info
| Command | Description | Response |
|---------|-------------|----------|
| `PING` | Health check | `PONG` |
| `SYSINFO` | CPU, memory, OS, drives, uptime | JSON |
| `VIDEODIAG` | Video card, driver, PCI IDs, resolution, DirectX | JSON |
| `AUDIOINFO` | Audio device enumeration | JSON |
| `SMARTINFO` | S.M.A.R.T. disk health | JSON |
| `DISPLAYCFG get` | Display resolution, color depth, refresh rate | JSON |
| `DISPLAYCFG set <w> <h> <bpp> [hz]` | Change display mode | JSON |
| `PCISCAN` | PCI device enumeration with vendor/device IDs | JSON |

### Execution
| Command | Description | Response |
|---------|-------------|----------|
| `EXEC <cmd>` | Run hidden, capture stdout/stderr, block (60s timeout) | text |
| `LAUNCH <cmd>` | Run visible, return immediately | JSON `{pid, command}` |

**Important:** Use `EXEC` for CLI commands that produce text output. Use `LAUNCH` for GUI apps (installers, games, etc.). Using `EXEC` for a GUI app runs it invisibly and blocks the agent.

### Process Control
| Command | Description |
|---------|-------------|
| `PROCLIST` | JSON list of running processes |
| `PROCKILL <pid>` | Terminate process by PID |
| `QUIT` | Stop agent gracefully (for updates) |
| `SHUTDOWN` | Power off machine |
| `REBOOT` | Restart machine |

### File Operations
| Command | Description |
|---------|-------------|
| `DIRLIST <path>` | JSON directory listing (name, size, modified, attributes) |
| `UPLOAD <path>` | Upload file (two-frame: command + binary payload) |
| `DOWNLOAD <path>` | Download file (binary response) |
| `MKDIR <path>` | Create directory (recursive) |
| `DELETE <path>` | Delete file |
| `FILECOPY <src>\|<dst>` | Copy file (pipe-delimited src and dst) |

### UI Automation (Windows)
| Command | Description |
|---------|-------------|
| `SCREENSHOT <quality>` | Capture screen as raw 24-bit BMP. 0=full, 1=half, 2=quarter |
| `UICLICK <x> <y> [button]` | Click at coordinates (left/right/middle) |
| `UIDRAG <x1> <y1> <x2> <y2>` | Drag from one point to another |
| `UIKEY <keyname>` | Send keystroke (e.g. `TAB`, `ENTER`, `ALT SPACE`) |
| `WINLIST` | JSON list of visible windows (hwnd, title, class, rect) |
| `MONITOR <ms> <ticks> [proc]` | v1.15+: stream one status frame per tick (foreground title, window count, watched-process alive, display mode) over one connection — real-time benchmark supervision without reconnect-polling. Client: `RetroConnection.monitor_stream()`. Ends with `END ticks=N`. |

### Registry (Windows)
| Command | Description |
|---------|-------------|
| `REGREAD <root> <path>` | Read value or enumerate keys |
| `REGWRITE <root> <path> <value> <type>` | Write value (REG_SZ, REG_DWORD, etc.) |
| `REGDELETE <root> <path>` | Delete value or key |

> [!WARNING]
> **Correction (2026-12-16).** `REGWRITE` takes five arguments,
> `REGWRITE <root> <path> <name> <type> <data>`: the value name is its own
> argument and the data comes last ([`agent/src/registry.c`](../agent/src/registry.c)).
> Folding the name into the path makes the agent create a subkey of that name and
> still answer `OK`, so read the value back. `REGDELETE <root> <path>` deletes a
> **key**, recursively; it cannot delete a single value - on NT use
> `EXEC reg delete "<key>" /v <name> /f`, on Windows 9x a `REGEDIT4` `.reg` file
> with `"<name>"=-` under `[<key>]`.

### Network (Windows)
| Command | Description |
|---------|-------------|
| `NETMAP <unc> [drive] [user] [pass]` | Map network share |
| `NETUNMAP <drive>` | Disconnect mapped drive |

### Hardware & Diagnostics (Windows)
| Command | Description |
|---------|-------------|
| `DRVSNAPSHOT` | Capture driver configuration state |
| `SYSFIX [check\|apply]` | Check/apply Win98 system fixes (vcache, swap, DMA, autologon) |
| `LICSTATUS` | Report Windows activation/license status (read-only; like `slmgr /xpr`) |

### Chat Proxy (Claude Code interface)
| Command | Direction | Purpose |
|---------|-----------|---------|
| `PROMPT_PUSH <text>` | client -> agent | Submit a user prompt |
| `PROMPT_WAIT [timeout_ms]` | daemon -> agent | Long-poll for next prompt |
| `LOG_APPEND <text>` | daemon -> agent | Stream response text to the log buffer |
| `LOG_WAIT <offset> [timeout_ms]` | client -> agent | Long-poll for new response content |
| `STATUS_SET <text>` | daemon -> agent | Set the subagent activity indicator |
| `STATUS_WAIT <seq> [timeout_ms]` | client -> agent | Long-poll for status changes |
| `LOG_CLEAR` | any | Reset prompt, log, and status |
| `PROXY_GET` / `PROXY_SET <host>` | any | Read/write the owning dev box IP |

### DOS staging & lifecycle
| Command | Description |
|---------|-------------|
| `DOSSTAGE [force]` | Stage `DOSGAME`/`DOSCHAT` from the share to `C:` (Windows 9x/ME only; refuses below 6 MB free, and `force` does not override that). Runs automatically at startup on DOS-capable boxes. |
| `RESTART` | Relaunch the agent via a detached batch, then stop. **Use this instead of `QUIT`** for a remote restart — nothing supervises the agent on Win9x. |
| `QUIT` | Stop the agent (no relaunch). |

### Fleet AI (agent v1.9.0+)
The agent proxies these to a supervised `retro-infer.exe --serve` engine on
`127.0.0.1:9896` (crash-isolated). See the
[Fleet AI docs](../retro-infer/README.md#documentation).

| Command | Description | Response |
|---------|-------------|----------|
| `AI_HELLO` | Advertise ML capability: CPU/GPU backends, kernels, ISA, resident models, `ready`, and a host-GPU **`driver_flag`** | JSON |
| `MODEL_LOAD <name>` | Push a `.rim` model (two-frame, like UPLOAD) and make it resident | text |
| `MODEL_LIST` / `MODEL_UNLOAD <name>` | Enumerate / evict resident models | JSON / text |
| `INFER_RUN <name>` | Run inference (two-frame: input bytes → fp32 logits) | binary |
| `TENSOR PUT/GET/DEL <slot>` | Typed tensor store (activations, gradients) | binary/text |
| `AI_RAW` / `AI_RAWP <cmd>` | Pass any engine verb through (NT\*/GB\* training, etc.) | passthrough |
| `AI_RESTART` | Hard-restart the engine (hung GPU backend recovery) | text |

### Linux-Only
| Command | Description |
|---------|-------------|
| `PKGINSTALL <name>` | Install package (auto-detects apt/yum/pacman) |
| `PKGLIST` | List installed packages |
| `SVCINSTALL` | Manage systemd services |

### Commands added since these tables were written

*Added 2026-12-16.* The complete, current list is the command table in
[`agent/src/handlers.c`](../agent/src/handlers.c); these are the commands the
tables above do not show.

| Command | What it does |
|---------|--------------|
| `EXECW <seconds> <cmd>` | `EXEC` with a caller-chosen timeout (up to 15 minutes); kills the process tree on timeout |
| `SCREENDIFF [FULL]` | only the 64×64 screen tiles that changed since the previous frame |
| `CLICKSHOT <x> <y> [right\|dbl] [settle_ms]` | click, settle, and return the changed tiles in one round trip |
| `HWPROFILE` | the machine's hardware fingerprint as JSON: CPUID, real clock, real RAM, instruction-set bits, the **active** display adapter, OS, DirectX, free disk, and a reboot-stable `profile_hash` |
| `HWPUBLISH [force]` | publish that record to the share now, and report the path and byte count written |
| `GAMESYNC [START\|STATUS\|RESET\|ABORT\|LIBRARY]` | deploy the staged game library; `STATUS` reports `titles_gated`, `titles_skipped`, `failed_files` and `files_written` |
| `GAMERES [APPLY\|VERIFY] [title]` | the monitor and the resolution each staged game gets on this box; `APPLY` sets them, `VERIFY` checks every installed title (read-only) |
| `GAMEINDEX [SCAN\|HASH]` | the cached index of installed games |
| `FAVAPPLY [dir]` | put this box's staged game-server favourites into the game's own config |
| `ICONARRANGE [auto\|bay]` | apply the desktop icon layout and return the state it produced |
| `DRIVERS [STATUS\|PLAN\|UPDATE ...]` | every device's driver state; on XP, install missing drivers from the share's driver store (never a 3dfx driver) |
| `DRVUPDATE <hardware-id> [inf-path]` | force-install one device's driver (a 3dfx device also needs `ALLOW3DFX`) |
| `AUTOLOGIN enable\|disable\|status` | configure Windows auto-login |
| `SERVICE install\|remove\|status` | run the agent as an NT service |
| `WPASAVE <dir>` / `WPALOAD <dir>` | save or restore an activated XP box's own activation |
| `AUTOMAP ADD\|REMOVE\|LIST\|RUN` | drive mappings stored in the registry and replayed at startup |
| `PCIRESCAN [force]` | Windows 9x: re-enumerate the PCI bus when a device with a driver has no devnode |
| `POSTSKIP [apply]` | Windows 9x on the Compaq Deskpro 2000 ROM: keep the CMOS "skip F1" bit set |
| `MONPOWER [apply]` | the monitor, standby and hibernate timeouts, held at never |
| `QBINDS [apply] [title]` | the fleet's Quake key layout |
| `IPXSETUP [status\|apply]` | install IPX/SPX: on XP through INetCfg with no reboot, on Windows 98 SE from a registry template after one reboot |
| `PROMPT_POP`, `LOG_READ`, `STATUS_GET` | the chat bus's non-blocking reads |
| `LOG_APPEND2 <id> <text>` | the idempotent append (`OK dup` on a resend) |
| `AI_ENABLE` / `AI_DISABLE` | switch the opt-in Fleet AI engine on or off |

## Getting Started

### 1. Build the Agent

Requires `i686-w64-mingw32-gcc` (MinGW-w64 cross-compiler):

```bash
cd agent && make clean && make
# Output: retro_agent.exe (~200KB)
```

For Linux targets:
```bash
cd agent-linux && make clean && make
# ARM cross-compile: make arm
```

### 2. Deploy to Retro PCs

Copy the binary and run it:

```cmd
:: On the retro PC
copy \\your-server\share\retro_agent.exe C:\RETRO_AGENT\retro_agent.exe
C:\RETRO_AGENT\retro_agent.exe -s your-secret-here
```

Or use the provided installer batch:
```cmd
:: Edit install_agent.bat first to set your share path and secret
\\your-server\share\install_agent.bat
```

The installer copies the agent + chat client, registers both for autostart, and configures auto-update.

### 3. Connect from Python

```python
import asyncio
from client.retro_protocol import RetroConnection

async def main():
    conn = RetroConnection('10.0.0.50', 9898)  # your agent's IP
    await conn.connect('your-secret-here', timeout=15.0)

    # Get system info
    status, data = await conn.send_command('SYSINFO')
    print(data.decode('ascii'))

    # Run a command
    text = await conn.command_text('EXEC dir C:\\WINDOWS')
    print(text)

    # Take a screenshot
    bmp_data = await conn.command_binary('SCREENSHOT 0')

    await conn.close()

asyncio.run(main())
```

### 4. Set Up the Chat Client (Optional)

On the retro PC, launch the chat client:
```cmd
C:\RETRO_AGENT\retro_chat.exe
```

On your dev box, start the daemon:
```bash
python3 agent/tools/retro_chat_daemon.py &
```

Then run a Claude Code background subagent to process prompts from `/tmp/retro-chat/inbox` and write responses to `/tmp/retro-chat/outbox`. The daemon handles all network IO.

> [!NOTE]
> **Since this was written:** the daemon and the chat brain run as `systemd --user`
> services - `bash scripts/install-chat-services.sh` installs and starts both - and
> the brain ([`scripts/retro_chat_brain.py`](../scripts/retro_chat_brain.py))
> replaces the Claude Code background subagent. See
> [`scripts/README-chat-brain.md`](../scripts/README-chat-brain.md).

### Agent Flags

| Flag | Description |
|------|-------------|
| `-s <secret>` | Authentication secret (**always set this** — don't use the default) |
| `-p <port>` | TCP port (default: 9898) |
| `-l <logfile>` | Enable file logging |
| `-m` | Force multiplex mode (required for Win98) |
| `-t` | Force threaded mode (NT only) |

> [!WARNING]
> **Correction (2026-12-16).** The current agent
> ([`agent/src/main.c`](../agent/src/main.c)) parses `-s <secret>`, `-l <logfile>`,
> `-m` (multiplex), `-1` (the old single-client mode) and `-fav [dir]` (put the
> staged game-server favourites back into a game's config, then exit). `-p` and
> `-t` are not recognised: the ports are fixed (TCP 9898 and 9897, UDP 9899),
> threaded mode is the default on NT, and Windows 9x is switched to multiplex
> mode automatically. Logging to a file is on by default; `-l` chooses the path.

## Purpose & Scope

**What this is:** a remote systems-management and diagnostics agent for a
homelab of the maintainer's **own** vintage PCs on an **isolated LAN**. It is the
retro-hardware equivalent of the tools every IT department runs — think an
open-source cousin of an RMM agent, PsExec/PDQ, VNC, or Ansible for machines too
old to run any of them. The whole point of the project is to operate 25-year-old
Windows boxes that can't be managed any modern way, and to let an LLM diagnose
and fix them (drivers, boot errors, hardware faults) instead of walking to each
machine.

**Why it has broad capabilities:** remote administration inherently needs to run
commands, move files, read hardware/registry state, and see the screen — that is
the job, not a side effect. The same capability set describes every legitimate
management agent. What distinguishes this from malware is **how it is built and
operated**, and the project is deliberate about that:

- **Consent & ownership.** It runs only on machines the operator owns and
  installs it on. There is no self-propagation, no spreading, no exploitation of
  a vulnerability to gain access — installation is a deliberate copy + run by the
  owner.
- **No stealth.** It is not hidden or disguised: it runs under its own name,
  logs to a file (`-l`), announces itself on the LAN via UDP discovery, and its
  full source is in this repo. It does not hide processes, evade AV, tamper with
  security controls, or persist covertly. (The optional `AUTH_ENC` XOR layer is
  documented as *transport scrambling on a trusted LAN, not a security
  boundary* — see `agent/src/crypto.c`; tunnel over TLS/SSH for anything beyond
  the LAN.)
- **Authenticated & authorization-gated.** Every connection authenticates with a
  shared secret. The autonomous chat brain adds a **fleet-safety guardrail**
  (`scripts/retro_brain_tools.py`): destructive/irreversible commands (REBOOT,
  SHUTDOWN, DELETE, REGDELETE, PROCKILL, disk-wiping EXEC) are refused unless
  explicitly confirmed, and the brain may only confirm when the user asked.
- **Auditable & defensive.** A built-in [`security-posture`](../.claude/skills/security-posture/SKILL.md)
  skill runs an authorized self-assessment of the fleet (secret strength, network
  exposure, update integrity) and proposes hardening — the project actively tests
  its own posture.

**Do not** deploy this on machines you don't own/administer, on untrusted or
internet-exposed networks, or without a strong secret. Used that way it would be
misuse — the same as any admin tool.

## Security

- **Always set a custom secret** with `-s <secret>`. The default is intentionally weak and meant only for initial testing; the `security-posture` skill flags any agent still accepting it.
- The agent listens on **all interfaces**. Restrict access via firewall rules or run on an isolated LAN — do not expose port 9898/9899 to the internet.
- The agent can execute commands, read/write files, and modify the registry. **Only deploy on machines you own and trust the connecting client to fully control.**
- Auto-update pulls binaries from an SMB share — **write-restrict that share to trusted admins** (a writable share means fleet-wide code execution).
- SMB share credentials in the provisioning scripts are placeholders. Edit them for your environment before deploying.
- The chat proxy (`PROMPT_PUSH`, `LOG_APPEND`, etc.) has no additional authentication beyond the agent secret. Anyone who can connect to the agent can read and write chat messages.

## Auto-Update

The agent checks for newer binaries on a configurable network share ~15 seconds after startup:

1. Compares local binary size vs. share copy
2. If different: downloads new binary to temp location, writes a restart batch, and exits
3. The batch waits for the old process to die, swaps the binary, and relaunches

The chat client (`retro_chat.exe`) is also auto-updated by the agent — it kills the running chat process, copies the new binary, and relaunches.

Configure the update paths in the registry:
```
HKLM\Software\RetroAgent\UpdatePath     = \\your-server\share\retro_agent.exe
HKLM\Software\RetroAgent\ChatUpdatePath = \\your-server\share\retro_chat.exe
```

Or use the installer, which sets these automatically.

> [!WARNING]
> **Correction (2026-12-16).** The agent now decides by **version**, not size
> ([`agent/src/autoupdate.c`](../agent/src/autoupdate.c)): it reads
> `retro_agent.exe.ver` beside the binary on the share, pulls a newer version
> (each remote version is tried once, recorded in `LastUpdateVer`), refuses to go
> backwards, and compares sizes only when no `.ver` is published. On Windows 9x
> the running exe stays locked, so the new build is staged as
> `retro_agent_new.exe` and installed at the next logon.

## Releasing New Versions

```bash
# Agent
cd agent
make release                  # patch bump
make release BUMP=minor       # minor bump
make release BUMP=major       # major bump

# Chat client
cd agent/tools
make release                  # patch bump
make release BUMP=minor       # minor bump
```

Each release tags the build, compiles, and uploads both a versioned binary (for rollback) and a "latest" pointer (for auto-update).

> **Always publish a new build to the share.** The agents only pick up a new
> `retro_chat.exe` / `retro_agent.exe` from the share's "latest" pointer — a build
> that stays on your dev box reaches no machine. If you can't run `make release`
> with share creds, push the binary to the share's latest pointer **and** the
> versioned folder via an online agent's `copy /Y` (the fleet has the share mapped
> with write access). *(The chat **brain/daemon** are server-side Python and don't
> ship to the fleet — restart their systemd services instead.)*

**Note:** Edit `SMB_CREDS` and `SMB_BASE` in the Makefiles to match your network share.

> [!NOTE]
> `make release` publishes the versioned archive, then the latest pointer, then the
> `.ver` sidecar **last** ([`agent/Makefile`](../agent/Makefile)). Keep that order
> whichever way you publish: while the sidecar still names the old version every
> box declines to pull, so no box can fetch a binary whose version disagrees
> with it.

## Win98 Known Issues

### vcache / MaxFileCache (Critical)

Windows 98 with >512MB RAM requires `MaxFileCache=262144` in `[vcache]` section of `C:\WINDOWS\SYSTEM.INI`. Without this, the disk cache exhausts VxD address space, causing "Windows Protection Error" on boot. The agent's `SYSFIX apply` command fixes this automatically.

### Ghost PCI Entries

Removed hardware leaves registry entries under `HKLM\Enum\PCI` that claim resources and block PnP detection of new cards. Use `PCISCAN` to identify ghosts, then delete via uploaded `.reg` files.

### Win98 RST Crash

Abrupt TCP disconnects (RST packets) can crash Win98's Winsock implementation. Always close connections gracefully. If running the agent behind Docker or a reverse proxy, ensure clean TCP FIN shutdown.

### EXEC and Paths with Spaces

On Win98, `EXEC` wraps commands with `COMMAND.COM /C` which breaks on paths with spaces, even when quoted. Use 8.3 short names (`C:\PROGRA~1` instead of `C:\Program Files`) or the `DIRLIST` command (which handles spaces correctly).

## Project Structure

```
retro-agent/
+-- agent/                  # Windows agent (C, MinGW cross-compiled)
|   +-- Makefile
|   +-- src/                # C source files
|   +-- shared/             # code shared with the DOS build (frameproto,
|   |                       #   chatcore, chattext) - change here, not a copy
|   +-- doschat/            # DOSCHAT.EXE: agent + chat in one real-mode exe
|   +-- tools/              # retro_chat client (C) + daemon (Python)
|   +-- lib/
|       +-- libmsvcrt.a     # Patched import lib (Win98 compatible)
+-- agent-linux/            # Linux agent (C, native)
|   +-- Makefile
|   +-- src/
+-- client/                 # Python async client library
|   +-- retro_protocol.py   # TCP protocol client (RetroConnection)
|   +-- retro_discovery.py  # UDP LAN discovery
+-- voodoo-cleanroom/              # Open-source 3dfx Voodoo driver stack (see below)
+-- benchmarks/             # Driver benchmark results (JSON per run + conventions)
+-- provisioning/           # Installation scripts and registry templates
|   +-- win98/
+-- scripts/                # Chat brain/daemon, XP activation, benchmark tooling
|   +-- dosgames/           # DOSGAME.EXE + share survey, catalog, tiles, HTTP bridge
+-- retro-infer/            # Dependency-free ML engine for the fleet (Fleet AI)
+-- tests/                  # Regression suite: run_all.sh (Python + native C)
+-- .claude/skills/         # Claude Code skills for fleet operations (see below)
+-- docs/
    +-- images/             # Screenshots for this README
    +-- case-studies/       # Real-world diagnostic walkthroughs
```

> [!NOTE]
> **Since this was written:** the chat daemon is not part of this repository (it
> runs as the `retro-chat-daemon` user service; `scripts/` holds the brain and the
> service units), and the tree has grown - among others `dashboard/` (the dev
> host's login-screen status wall), `tools/` (the `.rim` model tooling and
> `drvupd`), and `scripts/` folders for the PXE server (`pxe/`), the capability
> gate (`gamegate/`), the game servers (`game-servers/`) and fleet tools
> (`fleet/`). The 3dfx driver stack is described in
> [`voodoo-cleanroom/README.md`](../voodoo-cleanroom/README.md).

## Contributing

The agent is designed to be extended with new commands. Each command is a C function that receives a socket and arguments, dispatched via the command table in `handlers.c`. Add your handler, register it in the table, and rebuild.

The chat proxy protocol is intentionally simple (JSON files in directories) so you can plug in any LLM backend — not just Claude. Write a script that reads from `inbox/`, calls your model, and writes to `outbox/`. The daemon handles the network transport.

> [!NOTE]
> **Since this was written:** each row of the command table in
> [`agent/src/handlers.c`](../agent/src/handlers.c) also says whether the command
> reconfigures the host (`reconfigures_host`); the agent refuses those on a
> Windows 10/11 PC it does not manage, and
> [`tests/python/test_hostpolicy.py`](../tests/python/test_hostpolicy.py) pins
> the set. The brain lists its model backends - Claude through the Agent SDK,
> Ollama, or an OpenAI-compatible server - in a `backends.json`
> ([`scripts/README-chat-brain.md`](../scripts/README-chat-brain.md)). The
> README's current rules for a change are under
> [Building and contributing](../README.md#building-and-contributing).

## License

The code in this repository is **open source based**:

- **This repository** (agent, chat client, Python client library, scripts,
  retro3dfx build system): **MIT** — see [`LICENSE`](../LICENSE).
- **retro3dfx driver forks** preserve their upstream open licenses: Glide is
  under the **3dfx Glide Source Code General Public License** (3dfx's genuine
  2000 open release), MesaFX under the **MIT/Mesa license**. Provenance:
  [`voodoo-cleanroom/FORKS.md`](../voodoo-cleanroom/FORKS.md).
- `vcr-disp/` (the clean-room display-driver track) is original,
  MIT-licensed code.

> [!NOTE]
> **Since this was written:** `vcr-disp` was superseded by `vcr-kmd` on
> 2026-09-25 ([`voodoo-cleanroom/vcr-disp/README.md`](../voodoo-cleanroom/vcr-disp/README.md)).
> The current licence and trademark notice, component by component, is the
> README's [Licence and trademarks](../README.md#licence-and-trademarks).
