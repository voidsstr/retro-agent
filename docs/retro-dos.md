# The DOS lane and LAN multiplayer - in depth

*Moved here from the top-level [README](../README.md) on 2026-12-16, when the README became a showcase page. The text is carried over from the README, with its links adjusted to this folder; notes marked **Since this was written** or **Correction** were added on that date and say what the code has since changed, with a link to where.*

The current record of LAN play, with the evidence for each title, is
[lan-multiplayer-status.md](lan-multiplayer-status.md).

## Retro DOS — a game manager and the agent/chat, running on real DOS

The fleet isn't only Windows. Win98 boxes boot DOS 7.1 underneath, some machines
run real MS-DOS, and DOSBox is a first-class target — so there is a **DOS lane**
with two 16-bit real-mode programs and the host-side tooling that feeds them.

### LAN multiplayer, proven on two machines

A staged game that renders is only half the promise. **These machines exist to
be played on together**, so a title is not finished until two boxes are in the
same game — and the bar is deliberately awkward: **screenshots of both machines**
showing the host hosting, the joiner listing the host's game, and both players
in it. A Network menu is not proof. Neither is a `netstat` line.

Nine titles currently meet it — Counter-Strike 1.6, Half-Life, Quake II,
Quake III, UT99, UT2004, Red Alert 2, Yuri's Revenge, and **Descent 1 over an
IPX-over-UDP tunnel inside DOSBox**.

> [!NOTE]
> **Since this was written** the list has grown: 30 titles are verified with both
> ends screenshotted, and on 2026-10-13 ten machines played in one game of each of
> seven titles. See [lan-multiplayer-status.md](lan-multiplayer-status.md).

Two things make this harder than it sounds, and both are now handled in the
staged trees rather than per box:

**IPX is not routable on a modern LAN.** Titles that only speak it get
IPXWrapper beside the exe (tunnelling IPX over UDP, no driver, no protocol
install); DOSBox titles get `ipx=true` **plus** an `ipxnet` tunnel, because the
flag alone only enables the emulated adapter and connects nothing. Check first
whether a TCP/IP-native engine already exists — Descent 2 ships DXX-Rebirth,
which speaks UDP/IP and removes the problem instead of wrapping it.

> [!NOTE]
> **Since agent 1.97.0** the agent also installs real IPX/SPX on XP and Windows 98
> SE (`IPXSETUP`), and a Windows 98 box in real DOS can join the DOSBox boxes' IPX
> games through DALI ([`provisioning/dali/README.md`](../provisioning/dali/README.md)).

**A byte-identical tree cannot carry a per-installation identity.** Red Alert 2
LAN was impossible on *every* box pair because Westwood reads a per-installation
serial from `HKLM\SOFTWARE\Westwood\<game>\Serial`, and `install.reg` — which
is copied identically to every machine — had none. Every box read the same
absent value, so the second machine to join was always refused with *"There is
already a player with your serial#"*. Such a value has to be **generated on the
box at first launch**, so it lives in the launcher, derived from the volume
serial the filesystem assigned at format time. That is a general rule: content
can be copied, identity cannot.

Two measurement traps worth stealing, because both silently fake a pass:
**a player line with ping 0 is a bot** (the Quake III server runs
`bot_minplayers 4`), and **A2S reported `players=0` while two real clients were
playing**, since they arrive via a proxy. Use the server log or rcon — and
better, prove causality: kill one client and watch the other box's scoreboard
drop from 2 players to 1.

### `DOSGAME.EXE` — browse, install and play, from DOS

A TUI that turns a DOS box into something like a console games menu:

- **Finds what you already have.** It scans several roots (`C:\GAMES;C:\` by
  default — real machines keep games at the drive root) and classifies each
  folder by what it actually needs: **play** (a runnable entry, preferring one
  named after its folder and accepting `.BAT`/`.COM`), **run setup** (only a
  self-extractor like `DEICE.EXE` beside packed data — the classic Apogee/id
  shareware layout), or **unpack + setup** (only a `.ZIP`). One keypress takes
  an untouched download all the way to playable.
- **Installs from the LAN.** Tab switches to a catalogue of **~3,000 DOS titles**
  from the file share. Start typing to filter; Enter downloads the archive,
  extracts it, and runs its installer when the archive is an installer type
  (which most are). The game then appears on the Installed tab.
- **Shows gameplay previews.** F3 displays a 320x200 256-colour tile of the game
  in VGA mode 13h, auto-rendered by booting each game in DOSBox and screenshotting it.
- **Gives games all of conventional memory.** The menu writes `RUN.BAT` and exits
  with code 42; `DOSGAME.BAT` runs it and loops back, so the menu isn't resident
  while a game plays.

### `DOSCHAT.EXE` — the agent *and* the chat in one real-mode exe

One 88 KB program that is both halves of the retro chat system: it serves the
same framed TCP protocol on port 9898 and broadcasts discovery on 9899, so
`retro_chat_daemon.py` claims a DOS box exactly like a Windows one — and it
renders the chat UI in the same process (there is no loopback socket on DOS, so
the UI talks straight to the shared chat state).

**Code is shared with the Windows build rather than duplicated** — see
`agent/shared/`:

| Module | Also used by | What it is |
|---|---|---|
| `frameproto.h` | Windows agent (`src/protocol.h`) | ports, frame limits, response status bytes |
| `chatcore.[ch]` | Windows agent (`src/chatproxy.c`) | prompt slot, log ring, status sequence |
| `chattext.h` | Windows chat (`tools/retro_chat.c`) | control-byte sanitize + word wrap |

The Windows agent keeps only its NT-specific parts (critical section, the events
behind the long polls). `tests/native/test_chatcore.c` compiles the shared engine
natively and `tests/python/test_doschat_shared.py` asserts the sharing can't
silently regress.

### Installing it on a machine

The share carries a ready bundle at `…\Retro Automation\dos-setup\`: run
**`SETUPDOS.BAT`** from Windows and it copies ~870 KB into place. Then reboot
into MS-DOS mode and type:

```
PLAY          the network comes up and the game menu opens
CHAT          the DOS agent + chat
```

On Windows 9x/ME the agent also **stages these automatically at startup**
(`agent/src/dosstage.c`, v1.19.0+), pulling them from the share into
`C:\DOSGAME` and `C:\DOSCHAT` so the DOS side is ready without anyone copying
files. It is a no-op on the NT family, which has no DOS to boot into.

Registry knobs under `HKLM\Software\RetroAgent`:

| Value | Meaning |
|---|---|
| `DosStage` (DWORD) | `0` disables staging; absent/1 = on for DOS-capable boxes |
| `DosStageTiles` (DWORD) | `1` opts into the ~11 MB preview-tile payload (off by default) |
| `DosStagePath` (SZ) | override the source share |
| `DosStaged` (SZ) | timestamp of the last successful stage |

Staging is **skipped entirely below 6 MB free RAM**, and `DOSSTAGE force` does
not override that: on a 31 MB Pentium-1 the tile stream killed the agent
outright, and a cosmetic feature must never cost a box its agent.

### Networking in real DOS

`PLAY.BAT` auto-detects the network card, trying each packet driver **on its own
interrupt** — a Crynwr driver that fails to find its card still disturbs the
vector it was handed, and a later driver on that vector comes up half-broken
with DHCP timing out for no visible reason. Clean-detecting drivers (3C509,
NE2000) go first, because the ancient 3C50x drivers probe hard enough to claim a
card that isn't theirs. Whichever wins, its interrupt is written into `MTCP.CFG`
for DHCP and HTGET. No card found is never fatal — installed games still play.

Downloads go over **HTTP**, not SMB: the share's archives have long filenames
that DOS mangles to 8.3, so `serve_dosgames.py` (a systemd user unit on port
8181) bridges the share and the DOS client URL-encodes the name.

### Host-side tooling (`scripts/dosgames/`)

| File | Purpose |
|---|---|
| `dosgame.c` → `DOSGAME.EXE` | the menu (Open Watcom, 16-bit large model) |
| `survey_share.py` | reads every share archive's zip directory (no downloads) and classifies install patterns |
| `gen_catalog.py` | survey JSON → `GAMES.CAT` |
| `serve_dosgames.py` | HTTP bridge for catalog, archives and tiles |
| `gen_tiles.py` | boots each game in DOSBox-X and saves a `.PRV` preview tile |
| `dosbox_run.sh` | headless DOS test loop (DOSBox-X under Wine on a private Xvfb) |

A survey of all **3,795** archives on the share is what the install scripting is
built on: `INSTALL.EXE` / `SETUP.EXE` / `INSTALL.BAT` at the archive root covers
96% of the ones that need an installer, and 2,893 archives are flat-root.

### Traps worth knowing before touching a DOS build

- Open Watcom's `wpp` on Linux is **case-sensitive for quoted includes and
  silently skips misses** — you get a blizzard of bogus "incorrectly spelled type
  name" errors. The mTCP tree needs lowercase symlinks.
- In the 16-bit large model a **>64 KB static array silently wraps the data
  segment** — no warning, just corrupted entries past a point.
- mTCP's socket table is **one `malloc` capped at 64 KB**, so raising
  `TCP_SOCKET_RING_SIZE` halves the usable socket count and `initStack` then
  fails with a misleading "packet driver?" message.
- Every mTCP object bakes in the app `.cfg`, so the Makefile must declare
  `$(TCPOBJS): <app>.cfg` or a stale library fails for no visible reason.
- DOSBox-X's `AUTOTYPE` delivers `enter`/`tab`/plain characters but not
  `esc`/function keys — automate tests with timeouts and file assertions.

Full detail: [`scripts/dosgames/README.md`](../scripts/dosgames/README.md) and
[`agent/doschat/README.md`](../agent/doschat/README.md).
