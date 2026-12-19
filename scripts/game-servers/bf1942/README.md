# bf1942-server - Battlefield 1942 v1.61 LAN dedicated server

Added 2026-12-19. EA's own `BF1942_w32ded.exe` (1.61b, md5
`1f75eb8b55ab5bb4d6782dd6f3be2e45`) from the staged tree
`Games-Library/BF1942`, run under Wine in `retro-wine:bookworm`.

| port | what |
|---|---|
| UDP 14567 | game traffic (`game.serverPort`) - what a client joins |
| UDP 22000 | GameSpy LAN browse - puts the server in a client's LAN tab, and answers `\status\` (the health probe) |

## Layout on the host

    ~/bf1942-server/game/     the staged tree, minus _disc, Movies and Music (962 MB)
    ~/bf1942-server/_run/     run-bf1942-server.sh (this directory's copy)
    ~/bf1942-server/server.log

`ServerSettings.con` and `maplist.con` here are copied over
`game/Mods/bf1942/Settings/`. The library's originals are kept beside them as
`*.library`. They set the server name and a 14-map conquest rotation. `game.serverInternet 0` is
load-bearing: it selects the LAN backend AND the branch that admits a
player without a CD-key challenge.

Rebuild: `rsync -a --exclude=_disc --exclude=Movies --exclude=Music
/mnt/retro-share/Files/Games-Library/BF1942/ ~/bf1942-server/game/`, copy
the two `.con` files, copy the run script to `_run/`, install
`../units/bf1942-server.service` (+ the shared `10-wait-docker.conf` drop-in)
and `systemctl --user enable --now bf1942-server`.

## The trap

Without a terminal the server shows a Wine message box, **"couldn't change
console flags"** (Abort/Retry/Ignore), and waits there. Both UDP ports
are already bound when it does, so `ss` says it is up, and nothing answers.
The run script gives it a pty with `script -qfec ... /dev/null`. Found by
photographing the Xvfb screen (`xwd` with the `xvfb-run` Xauthority).

## No fleet box can join yet

The server needs no disc, but the **client** does. `Mods\bf1942\Mod.dll` is
SafeDisc **2.80.010**, and DAEMON Tools 3.47 (the fleet's mounter) emulates
SafeDisc only up to 2.5x. This was measured on .124 on 2026-08-30. The
`README-FLEET.txt` in the staged tree has the full record. The way forward
is the pressed retail disc in a real drive, or a mounter that covers 2.80.
Never a no-CD patch, which was stripped out of this tree on purpose. Bots:
none. A stock BF1942 server has AI only in co-op mode.
