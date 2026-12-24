# DOOM 3 co-op server (OpenCoop) - `doom3-coop-server`, UDP 27667

The whole original DOOM 3 campaign for up to 4 players on the LAN, always on.
Players join it with **`Play DOOM 3 - Co-op.bat`** in the staged tree, which
starts the game with `+set fs_game opencoop +connect 192.168.1.132:27667`. The
game in progress keeps going: a player who joins drops into the current map.

## What it is

- **Engine:** the official id **1.3.1** `DOOM3DED.exe` under Wine in Docker,
  the same image and layout as `../doom3/`. OpenCoop's game DLL calls the 1.3.1
  engine interface, so 1.3 cannot load it. That is also why the staged
  `Games-Library/Doom3` tree and the deathmatch server moved to 1.3.1 on
  2026-12-23. The network protocol is still 1.41, so a box that has not
  re-synced yet can still join the deathmatch server.
- **Mod:** OpenCoop 2.0 Alpha (`opencoop2.0alpha.exe`, ModDB file 7191,
  sha256 `728aad42...`) with the community **unofficial patch 2.3a** on top
  (`opencoop_uopv23a.zip`, ModDB file 211344, sha256 `94e2d671...`). The
  patch's `oc_game00.pk4` replaces 2.0's. Its `gamex86.dll` is VS2003-built
  (linker 7.10) and targets Windows 4.0, with KERNEL32/ADVAPI32 imports only,
  so it runs on XP.
- **Not used from the patch:** its `Steam_Doom3Fix` exes (third-party
  4 GB-patched binaries), and its `autoexec.cfg`. That file forces 1080p, 4x
  MSAA, `com_videoRam 2048` and uncompressed textures, which would cripple the
  fleet's older cards.
- **Config:** `fleet_coop_server.cfg`. It sets a LAN server, `oc_doom3` (the
  original campaign), `game/mars_city1`, and `g_skill 2`. The mod moves the
  server to the next map at each exit, and back to Mars City after the last
  boss.

## Install / rebuild

`~/doom3-server` must already be 1.3.1. Its `base/*.pk4` files are
hard-linked, not copied.

```bash
OC20=<extracted opencoop2.0alpha.exe>/opencoop \
UOP=<extracted opencoop_uopv23a.zip>/Patchfile \
  scripts/game-servers/doom3-coop/install.sh
systemctl --user enable --now doom3-coop-server
python3 scripts/game-servers/gameservers.py | grep -i doom
```

ModDB refuses plain HTTP clients (Cloudflare). The two downloads were fetched
with Playwright driving real Chrome under `xvfb-run`.

## Bots

None. In co-op the campaign's own monsters are the opposition.

## A slot the server never releases (seen 2026-12-24)

**The co-op server can keep advertising a client that has gone**, and it
answers every query perfectly while it does — so liveness alone calls it
healthy. On 2026-12-24 it had been reporting `client 0, ping 0, name "Player"`
for twelve hours after the test session of the night before: one of four slots
gone, next to `si_idleServer 1`, with the campaign parked. The console shows
how it differs from a normal leave — `client 1 Timed out` is logged for the
client that left properly, and nothing at all for the one still held.

`gameservers.py` parses the player list, so the board now says it:

```
BAD DOOM 3 Co-op  ... 1 of 4 client slot(s) held by a client the server
                      never released (Player, ping 0) while si_idleServer=1
```

**The remedy is a restart of the unit** — the watchdog deliberately does not do
it for you (a `problem` row is never bounced, so it can never stamp on a game
in progress):

```bash
systemctl --user restart doom3-coop-server
python3 scripts/game-servers/gameservers.py | grep -i doom
```

**Expect the first restart to fail, and let it retry.** `docker run --rm --name`
cannot reuse a name that still exists, and a stop that timed out leaves the
container behind — on 2026-12-23 that took this unit down, and on 2026-12-24 the
leftover sat in Docker's `Dead` state where `docker rm -f` answers *"removal of
container is already in progress"*. Worse, `Restart=always` then raced that
removal and kept it from completing: three failed starts in 40 s, and the name
freed within a second of the loop being stopped. Both units therefore reclaim
the name before starting and **wait** for it (`ExecStartPre`), rather than
firing one `rm -f` and charging ahead.

## Every client reports the box it is on

The staged `Play DOOM 3 - Co-op.bat` (and `Host DOOM 3 - LAN.bat`) pass
**`+set ui_name %COMPUTERNAME%`**, so the server's player list names the
machine - `NSC-5C5396FAF9D`, not a fourth client called `Player`. The name is
what the list reports and the only thing that distinguishes two clients, and
four of them called `Player` is exactly what made a held slot unreadable
above. `ui_name` is `CVAR_ARCHIVE`, so a `+set` survives the `DoomConfig.cfg`
exec the same way `r_mode` does (id Tech 4 re-applies startup variables after
the config - the opposite of id Tech 3).

**The name appears only once the client finishes connecting.** Measured
2026-12-24 on .110 and .171: both sat in the list as `Player, ping 0` while
they loaded the map - about 40 s on .110 and 100 s on the slower .171 - and
then switched to their hostnames. A probe taken during the load is not
evidence that the name did not take.

## Proving a box really joins

```bash
python3 scripts/fleet/doom3_coop_join.py 192.168.1.110 192.168.1.171
python3 scripts/fleet/doom3_coop_join.py --leave 192.168.1.110 192.168.1.171
```

It launches the staged co-op shortcut on each box, waits for the SERVER's own
player list to carry that box's hostname, and screenshots each machine into
`docs/evidence/doom3-coop/`. The server's list is the verdict: a `DOOM3.exe`
stopped on an error dialog is indistinguishable from a connected client in
`PROCLIST`, and "the launcher returned" says nothing at all.

Verified 2026-12-24: .110 (XP, 1280x960) and .171 (XP, 800x600 - its per-title
`ResCap`) both in `game/mars_city1` at once, each under its own hostname, and
both slots freed when they left.
