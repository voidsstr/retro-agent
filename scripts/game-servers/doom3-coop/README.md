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
