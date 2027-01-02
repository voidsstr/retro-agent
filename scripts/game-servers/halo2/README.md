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

## The CLIENT is done too (2026-12-24)

The staged `Halo2` title now carries Microsoft's **1.00.00.11122** build and
Project Cartographer, so a fleet box can join this server. Verified fullscreen
1280x1024 on `.197` (Windows 7): the overlay reads *Project Cartographer
(v0.7.0.3)* / *Anti-cheat is enabled* and the **ONLINE ACCOUNTS** menu offers
Play Offline / Create Account / Add Account. Each player makes a free
Cartographer account in that menu; it is **not** one of the vaulted product
keys.

Three things that cost real time, all of them written up in the title's own
`README-FLEET.txt`:

- **Microsoft's official client updater CANNOT update a staged tree.** Run
  twice under Wine and twice on `.197` with `GameInstallDir` pointed at a copy
  of the tree, it displayed *"Halo 2 for Windows Vista update has been
  applied."* every time and left `halo2.exe` **byte-identical**. Its payload is
  an MSI patch plus an RTPatch delta and it wants a game registered by its own
  TnP installer; a GAMESYNC-copied tree is a file copy. Read the version back -
  do not believe the dialog. (`RTPatchApply32` driven directly is no way round
  it either: the syntax is `PATCH [options] [<update dir>] [<patch file>]`,
  the directory needs its trailing backslash, and it still stops at *Error
  Opening Patch File*.)
- **The 1.1 binaries came from the nosTEAM repack already on the share**, where
  everything dated 2007-08-29 is Microsoft's update and everything dated 2016
  is that repack's crack. Only the 2007 files were taken, and all twelve PE
  files were verified: `halo2.exe`'s Authenticode SHA-1 is listed in the
  Microsoft-signed `halo2.exe.cat`, and every file's embedded
  Microsoft-rooted signature matches its own computed hash. They are
  Microsoft's unmodified binaries.
- **Cartographer is Vista+ only, so its `xlive.dll` must not be staged under
  its active name.** It statically imports `dwmapi.dll` and the Vista-only
  kernel32 SRW-lock / condition-variable calls, and a game-local DLL shadows
  the one in `system32` - staging it active would kill the game at load on
  every XP box, before `main`, with nothing on screen. It ships as
  `xlive.dll.cartographer` and `Play Halo 2.bat` puts it in place on Vista+
  only, and deletes a stale one on XP. It also needs `d3dx9_43.dll`, the JUNE
  2010 DirectX runtime - a different file from the `d3dx9_31.dll` the game
  itself wants.

`.252`'s *"LIVE Gaming on Windows failed to initialize"* was the same GFWL
problem wearing the client's face, and this is its answer.

Halo 2 Vista has **no campaign co-op and no bots** either way - it is
multiplayer only, so neither is a gap this server could have filled. For Halo
AI, `haloce-coop-server` (campaign co-op via Mimic) is the one.

## Where the pieces live

| piece | share path |
|---|---|
| Microsoft's Oct-2007 dedicated-server update | `Files/Utility/Drivers/../_patches` - see `Games-Library/_patches/Halo2/` |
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
