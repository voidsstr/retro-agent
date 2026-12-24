# halo2 - the Halo 2 Vista dedicated server (`halo2-server`, UDP 23056)

**Status 2026-12-24: RUNNING.** This file used to say BLOCKED; it was, and the
one thing that unblocked it is recorded below, because the blocker's error
message points away from the real cause.

    systemctl --user status halo2-server
    python3 scripts/game-servers/gameservers.py | grep -i "Halo 2"

| | |
|---|---|
| unit | `scripts/game-servers/units/halo2-server.service` (live copy `~/.config/systemd/user/`) |
| run script | `scripts/game-servers/halo2/run-halo2-server.sh` -> `~/halo2-server/_run/` |
| playlist | `scripts/game-servers/halo2/fleet.hpl` -> `~/halo2-server/game/fleet.hpl` |
| Cartographer config | `~/halo2-server/game/h2serverconfig1.ini` (the `1` is `-instance:1`) |
| game tree | `~/halo2-server/game/` - h2server.exe **11122**, Cartographer `xlive.dll`, `mods/`, 25 maps |

## What was actually wrong: the BUILD NUMBER

Two things had to be true at once, and each hides the other.

**1. Games for Windows - LIVE does not initialise under Wine.** The stock
`h2server.exe` reports that as

    Another instance of the game or the server is already running.

which is a lie - there is no mutex. The text is string resource 236, reached
from exactly one branch, the one whose log line is `kablam: XLiveInitialize
failed with error 0x%08x`. **Project Cartographer** replaces `xlive.dll` with
its own implementation and fixes this: the server then logs *"Signing in
dedicated server locally."* - **no Cartographer account and no internet are
needed for a LAN server.**

**2. Cartographer refuses the RETAIL server binary.** Its `xlive.dll` reads the
host process's version resource (`\StringFileInfo\040904b0\OriginalFilename`
and `ProductVersion`) and prints

    Project Cartographer loaded into unsupported game version, will now exit!

on anything but **`1.00.00.11122`**. The disc's dedicated server is
`1.00.00.11081`. That is the whole blocker, and it is invisible from outside:
with the Cartographer DLL and the retail exe the process exits **1 with no
output at all** - no banner, no message, nothing - which reads exactly like a
DLL that failed to load. The accepted names (`Halo2.exe`, `h2server.exe`,
`treelistview.exe`, `tool.exe`, `guerilla.exe`) and the one accepted version
string are both plainly visible in the DLL's UTF-16 strings; one `strings -el`
would have saved the whole hunt.

**11122 is Microsoft's own October 2007 update**, signed by *Microsoft LIVE
Gaming on Windows* -> *Microsoft Root Authority*. Cartographer ships no patched
binaries at all (its `update1.ini` manifest lists `xlive.dll`, mod maps, DLC
maps, sounds and plugins - no game exe), so the patch has to come from
Microsoft's own retired download. The server half is archived as
**"Halo 2 Dedicated Server Oct-2007-updated Files"**
(`halomaps.org/h2v/detail.cfm?fid=2236`, 3,172,680 B,
sha256 `3ec3da50...41af`) and holds `H2Server.exe`, `H2Admin.exe`,
`h2server.exe.cat`, `h2server.exe.cfg` and `mss32.dll`. Both are published on
the share - see "Where the pieces live".

## It answers NO query packet - liveness is the port binding

GameSpy 1 (`\status\`), GameSpy 2, a Quake III `getinfo` and a bare NUL were
each sent to 2000, 2001, 2002 and 23056 and **every one timed out.** Halo 2's
LAN discovery is its own broadcast and Cartographer browses through its master
API, so there is no query to answer. `gameservers.py` therefore uses the
`halo2` probe - `probe_udp_bound`, the same honest local-only check Far Cry
uses - and reports **no player count at all**: `-`, never `0`. Claiming zero
players would be a claim this probe cannot make.

Ports: Halo 2's own **UDP 23056**, plus Cartographer's `base_port` **2000 and
the nine after it**. Nothing else on this host is in 2000-2009.

## The remaining half: the CLIENT

The server is up; **no fleet box can join it yet.** The staged `Halo2` title's
`halo2.exe` is also `1.00.00.11081`, and a client needs the same two things:

1. the October 2007 client update (halo2.exe -> 11122). Cartographer's
   `cartographer_manual_update.zip` ships `Update.exe`, whose own README says
   *"This updates halo2.exe to version 1.00.00.11122"*; the standalone
   Microsoft client update is `halomaps.org/h2v/detail.cfm?fid=2232`.
2. Cartographer's `xlive.dll` + `mods/` + `xinput9_1_0.dll` beside `halo2.exe`.

That is a change to the staged library, so it follows the staged-game fix loop
in CLAUDE.md (fix the library, purge, redeploy, verify, then push to every
box), not a hand-edit on one machine. **Until it is done, this server has
nothing to serve** - which is also why the Halo 2 client on `.252` is stuck at
"LIVE Gaming on Windows failed to initialize": GFWL is the same problem wearing
the client's face, and Cartographer is the same answer.

Halo 2 Vista has **no campaign co-op and no bots** either way - it is
multiplayer only, so neither is a gap this server could have filled. For Halo
AI, `haloce-coop-server` (campaign co-op via Mimic) is the one.

## Where the pieces live

| piece | share path |
|---|---|
| Microsoft's Oct-2007 dedicated-server update | `Utility/Drivers/../_patches` - see `Games-Library/_patches/Halo2/` |
| Cartographer manual update bundle | `Games-Library/_patches/Halo2/` |

The maps are the 23 multiplayer + `shared`/`mainmenu` maps from
`Games-Library/Halo2/maps/`, plus Cartographer's `derelict` and `highplains`.

## Reading its logs

It writes nothing to stdout. The logs are per instance:

    ~/halo2-server/game/logs/H2Server/instance1/h2onscreendebug.log   # Cartographer
    ~/halo2-server/game/logs/H2Server/instance1/h2mod.log             # H2MOD
    ~/halo2-server/game/reports/1/networking_debug.txt                # the engine

`h2mod.log`'s `c_map_manager::map_repository_load - failed to read custom map
data cache!` is Cartographer's CUSTOM-map cache and is not fatal - the stock
maps load and the server reaches its lobby with it present.

## The playlist

`fleet.hpl` names maps by their **display** name, which is not the `.map`
filename for three of them - `Ivory Tower` is `cyclotron`, `Sanctuary` is
`deltatap`, `Relic` is `dune`. Both tables are in `h2server.exe` itself
(`strings -a` for the display names, `scenarios\multi\...` for the files); a
name the server cannot resolve is reported in `reports/1/debug.txt`. Read it
rather than guessing the mapping.
