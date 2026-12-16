# halo2 - the official Halo 2 Vista dedicated server, and why it is NOT running

**Status 2026-12-15: BLOCKED, no unit, no host duty.** The server binary runs
under Wine and refuses to start, and the blocker is the same one that already
stops the Halo 2 *client* on `.252` (Windows 10): **Games for Windows - LIVE
does not initialise.** This file records what was established so the next
session does not pay for it twice.

## What exists

The retail disc (`Files/Games/Windows XP/Halo 2 PC/Halo2.iso` on the share)
carries the **official Microsoft dedicated server** under `Dedicated Server/`
as an MSI plus `Data1.cab`. Expanded, that is:

* `h2server.exe` (11,056,504 B, `11081.07.04.30.0934.main`) - console LAN/LIVE
  server, documented switches `-lan`, `-live`, `-createservice`, `-deleteservice`
* `h2admin.exe` - the admin console
* `h2server.exe.cfg` - the LIVE title id / LAN key / title version
* `example.hpl` - a playlist: `[custom variant]` blocks, then `[match]` blocks
  of `variant=` + `map=` across all 22 MP maps. Reloaded live with
  `play <path>.hpl`.

The server's own readme states the requirement plainly: **Windows Vista or
Windows Server 2003**. `-lan` is documented as needing no LIVE account.

A tree ready to run sits at `~/halo2-server/game/`: the server files above plus
GFWL's real `xlive.dll` and `xlivefnt.dll` (from the disc's own
`redists/XLiveRedist1.0.6027.msi`), `msidcrl40.dll`, `PPCRLConfig.dll` and the
VC80 CRTs. Without them the exe does not even load (`Library xlive.dll not
found`, exit 53). The maps are already staged -
`Games-Library/Halo2/maps/` holds all 22 MP maps.

## The blocker, and the lie in the error message

With those DLLs present the binary loads and prints:

```
Halo 2 Dedicated Server [ 11081.07.04.30.0934.main 11081]
(C) Copyright 2006 Microsoft Corp.

Another instance of the game or the server is already running.
```

and exits **0**. That message is wrong, and chasing it is the trap. It persists
with a brand-new Wine prefix, in a fresh container, with no other Halo process
anywhere, and with the prefix reporting Vista.

Disassembly settles what it really means. The text is string resource **236**
(`0xEC`), and the only code that selects it is a jump table at `0x40ca94`
indexed by a startup failure code; `0xEC` is reached from exactly one branch,
the one at `0x40c8c5` which is entered when the call at `0x40c8ae` returns
negative - and the log line printed immediately before it is

```
kablam: XLiveInitialize failed with error 0x%08x
```

So **"another instance is already running" IS "XLiveInitialize failed"**. There
is no mutex involved (a `+sync` trace shows no mutant created or found), and
the neighbouring strings (235 `Failed to initialize the command input console`,
237 `Another application is using the server's network port (UDP:23056)`) are
siblings in the same failure table, not separate checks.

## What was tried

| | result |
|---|---|
| GFWL DLLs beside the exe | the exe loads; XLiveInitialize still fails |
| `XLiveRedist1.0.6027.msi` via `wine msiexec /qn` | runs, installs **nothing** (no `xlive.dll` anywhere in the prefix), exits 67, log stops at `ProcessComponents` |
| fresh Wine prefix, fresh container | identical message - so it is not stale state |
| prefix set to Vista | identical message |

## Where it could go next, if anyone wants it

GFWL is the whole problem and it is not a Wine-supported component. The route
the Halo 2 community actually uses is **Project Cartographer**, which replaces
`xlive.dll` with its own reimplementation; that is an external dependency and a
decision for the operator, not something to pull in unasked. Note the payoff is
limited either way: **the Halo 2 client on `.252` is stuck at "LIVE Gaming on
Windows failed to initialize"** with GFWL 1.0.6027 installed (see CLAUDE.md), so
even a working server would currently have no client to serve. Fixing GFWL is
one problem with two faces, and the client is the half worth fixing first.

Halo 2 Vista has **no campaign co-op and no bots** - it is multiplayer only, so
neither is a gap this server could have filled.

## Halo 1 is the one that works

`scripts/game-servers/haloce/` (campaign co-op, AI via Mimic) and
`scripts/game-servers/haloce-mp/` (the 19 stock multiplayer maps). Both are
live units on this host.
