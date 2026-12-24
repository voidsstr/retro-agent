# Every staged title → does this host run a dedicated server for it?

**One row per staged title in `Games-Library/` (51 so far - see below), and a
verdict with a reason.** Three verdicts, never two, because they call for different things
(and, since 2026-12-15, a fourth for one row):

* **SERVER** — `192.168.1.132` runs a dedicated server for it, and the row says
  which unit and which port.
* **PEER BY DESIGN / NO MULTIPLAYER** — a dedicated server does not exist for
  this game, on any platform, or the game has no multiplayer at all.
  **Inventing one would produce a unit that reports itself healthy while
  nobody can join it.** For these the two-box proof IS the deliverable and it
  is recorded in [`lan-multiplayer-status.md`](lan-multiplayer-status.md).
* **NEEDS A DECISION** — a server binary exists and runs, but something outside
  the server stops the fleet's clients reaching it. Listed with the exact
  blocker rather than built.
* **BLOCKED** — a server binary exists and will not run on this host; the row
  names the failure (`Halo2`, row 14b).

Measured 2026-09-01. `UT2003` (staged 2026-09-29) was added as row 42a with its server on 2026-10-01, and `HaloCE` and `Halo2` as rows 14a/14b on 2026-12-15. **129 staged titles still have no row, `RainbowSix` among them**:
the library held 180 title folders on 2026-12-16 against the 51 rows here - said here rather than left to be
discovered, because a table that claims one row per title and has fewer is the
failure this document exists to avoid. Check the servers with
`python3 scripts/game-servers/healthcheck.py` — it sends **the right query
packet per engine**, which a single `getstatus` sweep does not.

---

## The 51 staged titles with a row

| # | Staged title | Verdict | Unit / port | Note |
|---|---|---|---|---|
| 1 | AliensVsPredator | peer by design | — | Rebellion shipped no dedicated server for AvP 1999; LAN is DirectPlay peer. Exclusive-fullscreen D3D also makes its screenshots black |
| 2 | BF1942 | **SERVER** (client blocked) | `bf1942-server` :14567 (query 22000) | Added 2026-12-19 at the user's request: `BF1942_w32ded.exe` 1.61 under Wine, LAN mode, no disc, no CD key, 14 stock conquest maps. **The CLIENT is still blocked fleet-wide** by SafeDisc 2.80.010 in `Mods\bf1942\Mod.dll`, which DAEMON Tools 3.47 does not emulate (measured on .124, 2026-08-30) - so the server works and no fleet box can join it yet. Fix needs the pressed disc in a real drive or a mounter that covers SafeDisc 2.80; never a no-CD patch |
| 3 | Carmageddon1 | peer by design | — | DOS/IPX; tunnel proven both ends, the front end needs one click |
| 4 | Carmageddon2 | **SERVER** (a hosting client) | `carmageddon2-server` UDP **54792** (IPXWrapper) | NEW 2026-10-01. Still no dedicated server on any platform - so the GAME hosts: `Carma2_SW.exe` under Wine in docker, driven into NETWORK GAME → HOST by `host.py`, listed as `FLEET HOST` in JOIN A GAME. Probe = the game's own `CAR2MSG1/2` handshake. See `scripts/game-servers/carmageddon2/README.md` |
| 5 | CounterStrike16 | **SERVER** | `cs16-server` :27015 (query 27018) · `cs16-noblood` :27016 (query 27019) | plus the A2S proxies that make them visible in a 2003 LAN browser |
| 6 | Daggerfall | no multiplayer | — | The Elder Scrolls II is single-player only; GOG's DOSBox conf sets `ipx=false` and there is nothing to host. Verified fullscreen on `.133` and `.143` 2026-09-01 |
| 7 | Descent1 | peer by design | — | DOSBox IPX tunnel; one player Hosts |
| 8 | Descent2 | peer by design | — | D2X-Rebirth is UDP/IP native and still peer-hosted — there is no dedicated build |
| 9 | Descent3 | **SERVER** | `descent3-server` :2092 | `main.exe -dedicated` under Wine in Docker |
| 10 | DeusEx | **SERVER** | `deusex-server` :7790 (query **7791**) | NEW 2026-09-01. `DEUSEX.EXE <map>?game=DeusEx.DeusExMPGame -server` under Wine |
| 11 | Doom3 | **SERVER ×2** | `doom3-server` :27666 · `doom3-coop-server` :27667 | NEW 2026-09-01. `DOOM3DED.exe` under Wine. **2026-12-23: tree and both servers on the official 1.3.1 update** (protocol 1.41, unchanged from 1.3). Co-op = **OpenCoop 2.0 Alpha + unofficial patch 2.3a** (`fs_game opencoop`, `si_gameType oc_doom3`, the whole campaign from `game/mars_city1`, 4 players), joined by `Play DOOM 3 - Co-op.bat`. Original campaign only - Resurrection of Evil is not staged. `scripts/game-servers/doom3-coop/` |
| 12 | FarCry | **SERVER** | `farcry-server` :49001 | `FarCry_WinSV.exe` under Wine, driven by xdotool |
| 13 | HalfLife1 | **needs a decision** | (`hldm-server` :27020 exists) | The staged tree is the **WON build, protocol 45/46**; every fleet GoldSrc server is protocol 48, so this tree cannot join them. The client that can is the `CounterStrike16` tree's engine |
| 14 | Halo | **`halo-server` :2306** | retail `haloded.exe` 1.0.10, Wine in Docker | Added 2026-12-24. `haloded.exe` **is** on the share (`Files/tmp/halo-build/_patch/`) - the old "not on the share" line here was wrong. It exists because a RETAIL client cannot join either Custom Edition server ("your client is newer than the server"). Still **one simultaneous player per CD key** (seven vaulted). `scripts/game-servers/halo/README.md` |
| 14a | HaloCE | **SERVER ×2** | `haloce-coop-server` :2302, `haloce-mp-server` :2304 | SAPP 10.3.2 `haloceded.exe` under Wine. Co-op = Coop Evolved + Mimic (campaign AI synced to clients); MP = the eight LARGE maps only (Death Island, Blood Gulch, Sidewinder, Infinity, Ice Fields, Danger Canyon, Timberland, Gephyrophobia; user 2026-12-19), added 2026-12-15. **A retail `Halo` client cannot join a Custom Edition server** — that is why row 14 still stands. **No bots**: no bot system exists for a Halo PC/CE server |
| 14b | Halo2 | **`halo2-server` :23056** | `h2server.exe` **11122** + Project Cartographer, Wine in Docker | **Running since 2026-12-24** - this row said *blocked* until then. Cartographer's `xlive.dll` replaces GFWL (which never initialises under Wine; `h2server` reported that as *"Another instance of the game or the server is already running."*) and the server then signs in LOCALLY, no account. **It refuses the retail 11081 exe** - it reads ProductVersion and exits on anything but `1.00.00.11122`, printing nothing at all - so Microsoft's Oct-2007 server update is applied. Answers NO query packet: liveness is the port binding, and the player count is `-`, never 0. Multiplayer only: no co-op, no bots. **The CLIENT is done too (2026-12-24)**: the staged `Halo2` tree is now Microsoft's 11122 build and carries Cartographer, verified fullscreen on `.197` at the ONLINE ACCOUNTS menu - so a fleet box can join. Microsoft's own client updater CANNOT patch a staged tree: it reports success and leaves `halo2.exe` byte-identical. `scripts/game-servers/halo2/README.md` |
| 15 | HexenII | peer by design | — | `h2ded` (uhexen2) refuses the staged retail 1.03 data: "You must patch your installation with Raven's 1.11 update". Hosted box-to-box |
| 16 | HiddenAndDangerous | peer by design | — | No dedicated server binary; the client stops at profile creation |
| 17 | JediAcademy | **SERVER** | `jka-server` :29070 | OpenJK `openjkded`, protocol 26 = retail `jamp.exe` 1.01 |
| 18 | JediKnightDF2 | peer by design | — | Its own staged README: "THERE IS NO DEDICATED SERVER, ON ANY PLATFORM" |
| 19 | JediKnightMotS | peer by design | — | Same Sith engine, same answer |
| 20 | MasterOfOrionII | peer by design | — | DOSBox IPX; MULTI PLAYER is a peer session |
| 21 | MaxPayne | **no multiplayer** | — | Max Payne 1 shipped none |
| 22 | Postal | peer by design | — | The 1997 game's LAN is peer-hosted from inside the client (`POSTAL.INI` `[Multiplayer]` Port 61663) and GOG's SDL2 rebuild ships no dedicated binary. **Moot on most of this fleet anyway**: `Postal.exe` is a /arch:SSE2 build and the pre-SSE2 boxes are gated off it — see the title's `requires.json` |
| 23 | Quake1 | **SERVER** | `quake1-server` :26000 (NetQuake) | `quakeworld-server` :27502 is a DIFFERENT protocol and the staged NetQuake client cannot join it |
| 24 | Quake2Complete | **SERVER** | `quake2-server` :27910 | Yamagi; note the live config is `~/.yq2/baseq2/server.cfg` |
| 25 | Quake3-TeamArena | **SERVER** | `quake3-server` :27961 · `q3ta-server` :27962 | different `fs_game`, so genuinely two servers. `openarena-server` :27960 is a third game |
| 26 | RedAlert2 | peer by design | — | Westwood peer, UDP broadcast; proven `.246` + `.143` |
| 27 | RedFaction | **needs a decision** | — | `rf.exe -dedicated dm` works (verified on `.171`, UDP 7755) but **no client can list or join it**: the THQ Game Tracker is dead and "Add Server → Refresh" leaves the list empty. `-trackerip` is an untested lead |
| 28 | RedneckRampage | peer by design | — | Build engine over an IPX tunnel |
| 29 | **ReturnToCastleWolfenstein** | **SERVER** | `rtcw-server` **:27963** | NEW 2026-09-01, ioRTCW 1.51c. **Proven two-box.** See `scripts/game-servers/rtcw/README.md` |
| 30 | SeriousSamFirstEncounter | **SERVER** | `ssam-tfe-server` :25600 (query 25601) | NEW 2026-09-01. `DedicatedServer.exe` under Wine — it has **no CD check**, only `SeriousSam.exe` does |
| 31 | SeriousSamSecondEncounter | **SERVER** | `ssam-tse-server` :25610 (query 25611) | NEW 2026-09-01. Different game from TFE (`serioussamse`), so a second server, not a second map |
| 32 | ShadowWarrior | peer by design | — | Build engine; SETUP.EXE drives the gather |
| 33 | Shogo | **SERVER** | `shogo-server` :27888 | NEW 2026-09-01. `ShogoSrv.exe` v2.2 — a stand-alone server that shipped in the retail tree and had never been run here |
| 34 | SiNGold | peer by design | — | Ritual never shipped a Linux SiN dedicated server. `ds_deathmatch.bat` hosts from a box |
| 35 | SoldierOfFortune | peer by design | — | Loki's Linux port topped out at 1.06a and a standalone `sofded` never existed |
| 36 | SoldierOfFortune2 | **SERVER** | `sof2-server` :20100 | Raven's own 32-bit `sof2ded`; the unit sets `LD_LIBRARY_PATH` for the bundled `libcxa.so.1` |
| 37 | StarCraft | peer by design | — | UDP broadcast LAN |
| 38 | SystemShock2 | peer by design | — | Co-op joins by typed address; no dedicated build |
| 39 | Thief2 | **no multiplayer** | — | |
| 40 | ThiefGold | **no multiplayer** | — | |
| 41 | TiberianSun | peer by design | — | IPX over IPXWrapper |
| 42 | Turok2 | peer by design | — | GameManager peer session; the host is listed in the joiner's browser but the join fails — an open client-side item, not a missing server |
| 42a | UT2003 | **SERVER** | `ut2003-server` :7757 (native query **7758**, LAN 10777 shared with UT2004) | **Added 2026-10-01**: the staged tree's own `System\UCC.exe` (2225) under Wine in docker ([`scripts/game-servers/ut2003/`](../scripts/game-servers/ut2003/README.md)). 7757, not 7787: a UE2 server holds game, +1 and +10, and UT2004 owns 7777/7778/7787. The probe checks net version **121** + `ServerVersion 2225`. Both UE2 servers answer a client's LAN broadcast on 10777. **No fleet client has joined yet** - the only box online with UT2003 that day was `.124`, reserved for other work |
| 43 | UT2004 | **SERVER** | `ut2004-server` :7777 (query **7787**) | not 7778 — guessing +1 makes our own live server read as down |
| 44 | UnrealGold | **SERVER** | `unrealgold-server` :7807 (query 7808, beacon 7775) | **Unreal 226 since 2026-09-28**: the staged tree's own `System\UCC.exe` under Wine in docker ([`scripts/game-servers/unrealgold/`](../scripts/game-servers/unrealgold/README.md)). It REPLACED the OldUnreal 227k `ucc-bin-amd64` server installed 2026-09-01, which the staged **226 Final** client cannot join (`Package 'UnrealI' version mismatch`, measured on `.124` 2026-09-28) although it advertised `mingamever 224`. The probe now checks `gamever` = 226 |
| 45 | UnrealTournament | **SERVER** | `ut99-server` :7797 (query 7798) | OldUnreal 469e |
| 46 | UnrealTournament436 | **SERVER (the same one)** | `ut99-server` :7797 | The pre-SSE2 436 client joins the 469e server: `HELLO REVISION=0 MINVER=400 VER=436 / Join succeeded`, verified on `.143`. **No second server needed** |
| 47 | WarcraftII | peer by design | — | IPXWrapper; its 8-bit DirectDraw surface is uncapturable by GDI, which is a screenshot problem, not a server one |
| 48 | WarcraftOrcsAndHumans | peer by design | — | Its own DOSBox, IPX |

## Servers this host runs that no staged title needs

Kept because they are played from other trees or from a mod directory:
`openarena-server` :27960 · `specialists-server` :27017 (joined from the `CounterStrike16` tree's `ts\` since 2026-11-23) ·
`hldm-server` :27020 (joined from the `CounterStrike16` tree's engine) ·
`quakeworld-server` :27502 · `tribes2-server` :28000 (docker).

## Bots on each server (2026-10-01)

Fleet rule: **3 bots, "Hard", backfilling** (an empty server shows 3, each human
replaces one) wherever the engine allows it. Mechanisms, scales and install
scripts: the `game-servers` skill's Bots section; the committed configs are
pinned by `tests/python/test_server_bots.py`.

| server | bots | how |
|---|---|---|
| `cs16-server`, `cs16-noblood` | **8, fill** (operator, 2026-11-14) | YaPB 4.4.957, `yb_difficulty 1` (Easy), no shooting through walls; block in `cs16-yapb/fleet-block.cfg` |
| `css-server` | 3, fill | Valve bots, `bot_difficulty 2` |
| `hldm-server` | 3, fill | **jk_botti 1.62** on metamod-p (new), `botskill 2` |
| `quake3-server`, `q3ta-server`, `openarena-server` | **none** (operator, 2026-11-24) | id bots enabled but `bot_minplayers 0`; `addbot` by hand still works |
| `jka-server` | 3, fill | id bots, `bot_minplayers 3`, `g_spSkill 4` |
| `quake2-server` | 3, fixed | **3zb2** (new), aim/combat/reaction 7 of 9 - **verified joined** from a Yamagi client 2026-10-01, scoreboard listed the three bots (`.claude/evidence-server-bots/`) |
| `quake1-server` | 3, fill | **FrikBot X** compiled into `fbx/progs.dat` (new), skill 2 |
| `quakeworld-server` | fill to 3 while a human is on | KTX frogbots enabled (new), `k_fb_skill 15`, start map `dm4` |
| `ut99-server`, `ut2004-server` | fill to 3 while a human is on | built-in, Adept |
| `unrealgold-server` | 3, fixed | `InitialBots=3`, Hard |
| `tribes2-server` | 3, fixed | Classic AI, difficulty 0.75 |
| `rtcw-server` | 8, fixed | **Omni-Bot 0.93** (new 2026-11-13), difficulty 1 of 1..6 (easiest), moveskill 1, aim profile de-aimbotted (`def_bot.gm.fleet`). The engine CANNOT do this: no bot definitions and no `mp_*.aas` in any pak. Omni-Bot brings its own navigation and its own qagame, run as the mod `omnibot` |
| `specialists-server`, `sof2-server`, `deusex-server`, `doom3-server`, `doom3-coop-server` (the campaign's own monsters), `shogo-server`, `descent3-server`, `farcry-server`, `ssam-tfe-server`, `ssam-tse-server` | **none possible** | evidence per server in the skill (e.g. TS 3.0's Linux dll answers `addbot` with `Bots only in listen servers.`; Deus Ex's own source: `No support done for this one`) |

## Counting it honestly

| | |
|---|---|
| staged titles with a row here | 51 |
| staged titles in `Games-Library/` | **180** title folders on 2026-12-16 — 129 have no row yet, `RainbowSix` among them (`HaloCE` and `Halo2` gained rows 14a/14b on 2026-12-15) |
| titles with a dedicated server on this host | **23** on 2026-12-24 (`UnrealTournament436` shares UT99's; `HaloCE` has two; `Halo` and `Halo2` gained theirs that day) |
| titles that cannot have one — peer by design or no multiplayer | **25** — Daggerfall (single-player) and Postal (peer, and gated off the pre-SSE2 boxes) added 2026-09-01 |
| titles needing a decision (server possible, something else blocks it) | **2** on 2026-12-24 — HalfLife1, RedFaction (BF1942 now has a server; its client is the blocker. `Halo` left this list when `halo-server` was built) |
| titles whose server binary will not run here (blocked) | **0** on 2026-12-24 — Halo2 was the last one and now runs (row 14b), and its CLIENT plays online since the same day |

Servers running on `192.168.1.132`: **29** game servers plus 4 A2S proxies.

---

## What is actually PROVEN for each of the seven new servers

The proof standard this project uses is two machines with screenshots of both.
Not every new server reaches it yet, and the difference is stated per row
rather than averaged away — "the server answers its own query protocol" and
"a fleet box played on it" are different claims.

| Server | Answers its own query protocol | Reached from a fleet box | Two-box game |
|---|---|---|---|
| `rtcw-server` :27963 | yes | **yes** — `.123` + `.240` | **YES.** Both in the player list with live pings, Axis and Allied taken, **each box's chat showed the other's message**, both survived the `vstr` rotation `mp_beach` → `mp_village` |
| `doom3-server` :27666 | yes | **yes** — `.123` + `.240` | **YES.** Both named in the server's `infoResponse` player block, both screenshots show live play on `game/mp/d3dm1` at the same match clock with two entries on the scoreboard |
| `unrealgold-server` :7807 | yes — **226 since 2026-09-28**: `\info\` on 7808 reports `gamever\226`, hostname, `DMDeck16`, 0/12 | **not yet re-tested on the 226 server.** On the 227k server it was "partial" and in fact a failure: the log's `Pre: 'Player' 192.168.1.123` was a login the client then abandoned, and on `.124` (2026-09-28) the client logged `Failed to load 'UnrealI': Package 'UnrealI' version mismatch` — the package-generation wall, not a launch-URL problem as first read. (Separately, a launch URL passed on the command line loses its port; join with the console `open <host>:7807`.) | no |
| `deusex-server` :7790 | yes (`\info\`: hostname, map, `gamemode\openplaying`, 0/16) | not attempted | no |
| `ssam-tfe-server` :25600 | yes | **yes** — `.240` joined from the staged tree and played | **partly.** The server went `0 players / paused` → `1 player / openplaying`, reported `player_0 Serious Sam` at ping 38, and `.240`'s screenshot shows live fullscreen play on DesertTemple. One client, not two — but on a DEDICATED server that is the claim that matters |
| `ssam-tse-server` :25610 | yes (`\status\` on 25611) | not attempted — same engine and the same client prerequisite as TFE | no |
| `shogo-server` :27888 | yes (`\status\` on the game port: hostname, `MCA_12FLOZ`, `gamemode\openplaying`, 0/16) | not attempted | no |

**A listening socket is not a working server** — Red Faction's dedicated server
binds UDP 7755 and *then* prints its refusal, so `netstat` shows a healthy
socket on a dead one. Every row above says "answers its own query protocol"
rather than "the port is open", and each was checked with the packet that
engine actually speaks.

### The two client-side items this leaves

* **Unreal Gold** — find the launch form that keeps the port. The staged
  `UnrealTournament436` tree solved the same class of problem and recorded that
  `unreal://` in a **.bat run on the box** worked where the agent's `start`
  did not; that has been tried here and the port is still dropped, so the next
  variable to change is the client's own Multiplayer → Open Location box.
* **Deus Ex, both Serious Sams, Shogo** — none has a favourites file the
  fleet agent can write, so each is joined by typing the address.

**Serious Sam's client also needs its CONNECTION SETTINGS chosen once per
box** before it will join anything — a first-run modal and then a full-screen
page offering `LAN gaming`. Until it is answered, `+connect <ip>` goes nowhere
and the process just sits there, which reads exactly like a broken server. It
is drivable remotely (a click only HIGHLIGHTS the row; the page's own footer
says `Enter - load this`) — the working sequence is in
`scripts/game-servers/serioussam/README.md`. Where that choice persists has
not been found, so it is currently per-box rather than a library fix.
