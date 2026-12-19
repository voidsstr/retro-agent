# Game servers — they run on the DEV HOST (192.168.1.132)

> ### 2026-08-24: the game servers moved OFF whitebeast, back onto the dev host
>
> **All fleet game servers are hosted on the Linux dev host `192.168.1.132`**, as
> `systemctl --user` units (user lingering is on, so they start at boot without a
> login). **whitebeast (192.168.1.82) hosts nothing** — its `C:\gameservers`
> trees are still on disk but no process is running, and it has **no autostart**
> for them (no Run key, no scheduled task, no Startup shortcut), so they do not
> come back on their own.
>
> Everything whitebeast used to serve now runs here: CS 1.6 vanilla, CS 1.6
> no-blood, and UT99. The whitebeast section below is kept as **history** — do
> not use it as the current layout.


## Watchdog + status (`gameservers_watch.py`)

`healthcheck.py` answers "is it up" for a human at a terminal. **`gameservers.py`
answers the same question for a machine** — up/down, players, bots, map, query
RTT and systemd unit state — and **`gameservers_watch.py`** runs it on a loop as
a service that both publishes that status and restarts what has died.

```bash
python3 scripts/game-servers/gameservers.py             # table, like healthcheck.py
python3 scripts/game-servers/gameservers.py --json      # machine-readable
python3 scripts/game-servers/gameservers_watch.py --once --stdout   # safe: never restarts

cp scripts/game-servers/retro-gameservers-watch.service ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now retro-gameservers-watch
```

The status blob lands in `$XDG_RUNTIME_DIR/retro-gameservers/status.json`, which
the login-screen dashboard collector reads (`dashboard/README.md`). Per-user
tmpfs, readable by root, and **not** `/tmp` — the GDM greeter that ultimately
displays it runs as a systemd `DynamicUser` and cannot see `/tmp` at all.

### Two process managers, declared not assumed

Twenty-eight servers are `systemd --user` units; **Tribes 2 is a docker
container** (it needs a 2001 userland). Asking systemd about `tribes2-server` returns
`not-found`, which this module reports as "never installed here" — so a
running game server was being dropped off the board entirely, and an outage on
it would have been invisible. Each row therefore declares its `manager`, state
is fetched with one call per manager, and restarts dispatch accordingly
(`systemctl restart` vs `docker restart`).

The three-way distinction is what makes it safe:

| what we found | means | counted? | restarted? |
|---|---|---|---|
| `active` / `failed` / `inactive` | the manager answered | yes | per policy |
| `absent` | never installed on this host | no | never |
| `unknown` | we could not ask (no docker binary, daemon down) | no | never |

`unknown` existing separately matters: restarting on the strength of a failed
*lookup* is how a watchdog starts bouncing healthy services because docker was
briefly busy.

### Two facts, deliberately kept apart

Per server the watchdog records the **unit** state from systemd *and* the
**probe** result from the game's own query protocol. A server can be `active`
and mute (wedged, or mid map-change), and it can be `inactive` for the honest
reason that it was never installed here. A watchdog that cannot tell those
apart either restarts healthy servers or ignores dead ones.

### Restart policy

- `failed`/`inactive` → restart immediately (systemd already knows it is gone).
- `active` but mute for **3 consecutive cycles** → restart. One silent cycle is
  a map change; restarting on it would kick everyone off a healthy server.
- **5-minute cooldown** per unit, **4 restarts per hour** maximum. A server
  broken for a reason a restart cannot fix (missing pak, bad cfg) is left with
  "needs a human" rather than flapped forever.
- Never installed → never touched, and not counted in up/total.
- `--no-restart` (or `RETRO_GAMESERVERS_NO_RESTART=1`) watches without acting;
  `--once --stdout` never restarts, so it is safe to run from a terminal.

Every decision, **including every decision not to act**, is logged with its
reason. A silent skip and a successful restart must never look the same.

### Bots are not players

Since 2026-10-01 most servers here carry bots (fleet rule: 3, "Hard",
backfilling - the per-server table is in the `game-servers` skill and the
configs are pinned by `tests/python/test_server_bots.py`). A Quake III server
at `bot_minplayers 3` reports three players forever, so every probe has to say
which of its players are bots, and each engine needs its own tell:

| engine | the tell |
|---|---|
| GoldSrc / Source (YaPB, jk_botti, CS:S bots) | A2S carries a `bots` byte |
| Quake III family (Q3, Team Arena, OpenArena, JKA) | **ping 0** in the player line |
| QuakeWorld (KTX frogbots) | the player line is `userid frags minutes ping "name" ...` and a bot's ping is its `*skill` - an ordinary number. KTX's bot names start with `/ `, `: ` or `> `, and that is the tell |
| Unreal (UT99, UT2004, Unreal Gold) | `\game_property\NumBots\` (and `NumPlayers`). UT99/226 `numplayers` excludes bots; **UT2004's is padded up to MinPlayers** and read 3 on an empty server |
| Quake 2 (3zb2), Quake 1 (FrikBot X) | the bots are game entities, not network clients: the query never lists them, so its count is already human (the server log / rcon show them) |
| Tribes 2 | nothing is readable (TribesNext encrypts the info reply) - `-`, never `0` |
| Halo CE (both servers) | **there are no bots to count.** No bot system exists for a Halo PC/CE dedicated server; GameSpy 2's `numplayers` is already human. The AI the co-op server serves is the game's own CAMPAIGN AI, synced by Mimic, and it is not a player |

### Reply layouts (all verified against the live servers)

| engine | query | where the numbers are |
|---|---|---|
| GoldSrc (CS 1.6, TS) | `TSource Engine Query` | after 4 NUL-terminated strings + u16 appid: `players`, `maxplayers`, `bots`. May first answer `A` + a 4-byte challenge that **must** be echoed back |
| Quake III | `getstatus` | infostring on **line 1** (line 0 is `statusResponse`); one line per player |
| Quake 2 | `status` (not `getstatus`) | infostring on **line 1** (line 0 is `print`) |
| QuakeWorld (mvdsv) | `status` | infostring on **line 0** — the `n` header is glued to the first key. The reply ends `\n\x00`, and `str.strip()` does not remove a NUL, so a naive line count reports one phantom player |
| NetQuake / Hexen II | the Quake **control protocol** on the game port: `[0x80\|len:u32BE][0x02]["QUAKE"\0][3]` → `[0x83][addr\0][hostname\0][level\0][cur][max][proto]` | the server gives its own count, so there is no ping-0 bot heuristic to get wrong. **It answers neither `getstatus` nor `status`** and drops both in silence, so the wrong packet reports a live host as dead. Hexen II answers only to the game string `HEXENII`. Tool: `nqquery.py <ip> <port> [QUAKE\|HEXENII]` |
| Soldier of Fortune II | `getstatus` | infostring as Quake III, but the **player lines carry THREE numbers** before the name (`0 5 0 "B240"`), so the shared `<score> <ping> "<name>"` bot rule reads the wrong field. SoF2 MP has no bots at all, so `probe_sof2` returns a hard zero rather than a parse |
| UT99 / UT2004 | `\status\` on **game port + 1** | `numplayers` / `maxplayers` given directly - but see "Bots are not players": the probe replaces them with GameInfo's `NumPlayers` + `NumBots` |
| UT2003 (2225) | UE2 **native** query `80 00 00 00 <type>` on **game port + 1** (7758) | reply opens with an int32 **net version: 121 = UT2003, 128 = UT2004**; the type-0 count **includes bots**; no GameSpy `\status\` (the server does not uplink). See [`ut2003/`](ut2003/README.md) |
| Tribes 2 | Torque binary `0x0E` → `0x10` | **liveness only, and not by choice** — under TribesNext the info response body is encrypted (`0x12` returns a well-formed `0x14` full of ciphertext). The reply *does* echo the request's four key bytes, so we send a random key and check it comes back: that proves the packet answers *our* query rather than being any UDP traffic that happened to arrive |

Tests: `tests/python/test_gameservers.py` (parsers against captured bytes, and
every bound of the restart policy).

## What runs here (verify with `healthcheck.py`)

| Server | Unit | Port (UDP) | Install root |
|---|---|---|---|
| CS 1.6 vanilla | `cs16-server` | **27018** (browser via proxy **27015**) | `~/hlds-cs16` |
| CS 1.6 no blood | `cs16-noblood` | **27019** (browser via proxy **27016**) | `~/hlds-cs16-noblood` |
| The Specialists | `specialists-server` | **27017** (proxy; server 27022) | `~/hlds-ts` |
| Quake III Arena | `quake3-server` | **27961** | `~/q3a-server` |
| Quake III: Team Arena | `q3ta-server` | **27962** | `~/q3ta-server` (ioq3ded, `fs_game missionpack`) |
| Jedi Academy (MP) | `jka-server` | **29070** | `~/jka-server` (OpenJK `openjkded`, built from source) |
| Soldier of Fortune II Gold | `sof2-server` | **20100** | `~/sof2-server` (Raven's own `sof2ded` + `libcxa.so.1`) |
| OpenArena | `openarena-server` | **27960** | `~/q3-server` |
| Quake 2 | `quake2-server` | **27910** | `~/q2-server` |
| Quake 1 (**NetQuake**) | `quake1-server` | **26000** | `~/quake1-server` (DarkPlaces, `sv_protocolname QUAKE`) |
| QuakeWorld | `quakeworld-server` | **27502** | `~/qw-server` |
| UT99 (469e) | `ut99-server` | **7797** (query 7798) | `~/ut99-server` |
| UT2004 | `ut2004-server` | **7777** (query 7787) | `~/ut2004-server` |
| UT2003 **2225** | `ut2003-server` | **7757** (native query 7758, LAN 10777 shared with UT2004) | `~/ut2003-server` - the staged tree's own `UCC.exe` under Wine; see [`ut2003/`](ut2003/README.md) |
| Unreal Gold **226** | `unrealgold-server` | **7807** (query 7808, beacon 7775) | `~/unrealgold-server` — the staged tree's own `UCC.exe` under Wine; see [`unrealgold/`](unrealgold/README.md) |
| Tribes 2 | `tribes2-server` (docker) | **28000** | `retro-agent-private/.../tribes2-docker` |
| Halo Custom Edition — campaign co-op | `haloce-coop-server` | **2302** (binds 2303 too) | `~/haloce-server` — SAPP 10.3.2 `haloceded.exe` under Wine + Coop Evolved/Mimic; see [`haloce/`](haloce/README.md) |
| Halo Custom Edition — multiplayer | `haloce-mp-server` | **2304** (also binds 2303, shared with co-op) | `~/haloce-mp-server` — the same build cycling only the eight LARGE maps (Death Island and the other vehicle maps); see [`haloce-mp/`](haloce-mp/README.md) |
| Battlefield 1942 v1.61 | `bf1942-server` | **14567** (GameSpy query on 22000) | `~/bf1942-server` - EA's `BF1942_w32ded.exe` under Wine; see [`bf1942/`](bf1942/README.md). Fleet clients cannot join yet: SafeDisc 2.80 |

### Deus Ex and Unreal Gold 226 — once fleet-box-only, now Wine on this host

> **Superseded.** This section was written on 2026-08-31, when this host had
> no Wine and both servers could only run on a fleet box. Both now run here
> under Wine in docker: `deusex-server` (2026-09-01) and, since
> **2026-09-28**, `unrealgold-server` as **Unreal 226** — the staged tree's
> own `System\UCC.exe` ([`unrealgold/`](unrealgold/README.md)). The box-hosted
> launchers below still work and are still the LAN fallback.

| Game | Box-hosted fallback | Ports (UDP) | Launcher |
|---|---|---|---|
| Deus Ex | any fleet box | **7790** (query 7791) | `Games-Library/DeusEx/Host Deus Ex Multiplayer.bat` |
| Unreal Gold 226 | any fleet box | **7777** (query 7778, LAN beacon 7775) | `Games-Library/UnrealGold/Host Unreal Gold LAN.bat` |

**The 227k trap, which cost this server twice.** The OldUnreal 227k Linux
server (`ucc-bin-amd64` over the staged Unreal Gold data) runs here happily,
and a retail **226 client cannot join it**. It was recorded as such on
2026-08-31, installed as `unrealgold-server` anyway on 2026-09-01 with a
comment claiming "the staged 227k client joins it" (there is no staged 227k
client), and re-measured failing on `.124` on 2026-09-28 before it was
replaced. A server nobody can join is worse than no server, because it
reports itself healthy — which is why `probe_unreal226` now checks `gamever`
and not merely that the server answered. The server advertises
`\mingamever\224`, which reads as "224 and up are welcome" and is only the
version-NUMBER floor; the package GENERATION check still runs and the client
aborts with

```
DevNet: PendingLevel received: CHALLENGE VER=226 RVER=227 ...
DevNet: ... USES ... PKG="UnrealI" FLAGS=0 SIZE=23850693 GEN=6
Warning: Failed to load 'UnrealI': Package 'UnrealI' version mismatch
```

`FLAGS=0` means it is not downloadable either. **This is the opposite of the
UT99 result** — a retail 436 client really does join our 469e server — so do not
carry one over to the other. Staging 227k clients would fix it and would cost
`.124`, `.133` and `.143` the game outright: the 227k Windows build is SSE2
(~15,500 SSE2 instructions in `Engine.dll` alone).

Both box-hosted servers were verified two-box on 2026-08-31 (server on `.143`,
client on `.246`): Unreal Gold's own console printed `Join succeeded! Player1`,
and Deus Ex's GameSpy reply on 7791 carried `numplayers\1 ... player_0\Player`.

Note the fleet-box Unreal Gold server uses **7777**, the same number as this
host's UT2004 server — different machines, so they do not collide, but do not
read a 7777 in a capture as necessarily being UT2004.

**Tribes 2 must be built with the legacy builder**: `docker build --network=host
-t nsc-tribes2-tribesnext:latest .` then `docker compose up -d --no-build`. Under
buildkit its apt step hangs indefinitely with zero bytes fetched — see that
directory's README.

`bash`-free one-shot health check of every server, each with the query packet its
own engine actually answers:

```bash
python3 scripts/game-servers/healthcheck.py     # exit 0 = all up
```

**Probe each engine with its own query — a single protocol gives false "down".**
Quake 2 answers `status`, not `getstatus`; UT answers GameSpy `\status\` on
**game port + 1**; Tribes 2 answers only the Torque binary query
(`0E 00 00 00 00 00`). `healthcheck.py` encodes all of this.

**And read the socket table for the ports a server does not declare.** Every
Halo CE server also binds UDP **2303**, whatever its `-port` — no config file,
no log line, and `haloceded.exe` has no switch to move it — so
`haloce-mp-server` is on 2304, not 2303: on 2303 it started, loaded
`bloodgulch` and answered no query at all. No bind error was logged anywhere —
it is indistinguishable from a server that failed to start, and three wrong
hypotheses were chased before the socket table explained it. Against the co-op
server alone, `ss -lun` showed 2302 + 2303, which reads as "`-port` + 1". With
both running, `ss -lun --cgroup` (it names the container that opened each
socket) shows co-op on 2302 + 2303, MP on 2304 + 2303 and nothing on 2305
(measured 2026-12-16): the two servers share 2303.

### Four servers added 2026-08-31 — and why each one is its own server

None of these is "another map on an existing server", which is the tempting
shortcut and is wrong in all four cases.

- **`quake1-server` :26000 — NetQuake, and QuakeWorld is not a substitute.**
  The staged `Quake1` tree ships `GLQUAKE.EXE` / `WINQUAKE.EXE`, which are
  **NetQuake** clients: they cannot join `quakeworld-server` on 27502 at all,
  and mvdsv cannot serve them. "Quake 1 already has a server" was true and
  useless. DarkPlaces in `sv_protocolname QUAKE` mode serves the retail
  clients; the data is the library's own `ID1/PAK0.PAK` + `PAK1.PAK`.
  *Verified 2026-08-31: `.123` and `.240` both joined and saw each other in
  the frag list; the server reported 2 clients, 0 bots.*

- **`q3ta-server` :27962 — Team Arena is a different `fs_game`, not a map.**
  A `baseq3` client cannot join a `missionpack` server or vice versa. The
  missionpack `.pk3`s ship **no QVM** (only the Windows DLLs), so the Linux
  game module comes from Debian's `/usr/lib/ioquake3/missionpack/qagame.so`.
  *Verified: both boxes fragging each other on `mpteam1`.*

- **`jka-server` :29070 — OpenJK `openjkded`, built here.**
  `-DBuildMPDed=ON -DBuildMPGame=ON` and, importantly, **`-DUseInternalZlib=OFF`**:
  the bundled zlib is K&R-era and does not compile under gcc 15. Protocol 26,
  which is what retail `jamp.exe` 1.01 speaks, so no client change is needed.
  *The server answers; the CLIENT is blocked by a CD check — see the title's
  `README-FLEET.txt` in the staged library.*

- **`sof2-server` :20100 — Raven's own 32-bit `sof2ded`.**
  Needs `libc6:i386` (present) and ships its own **`libcxa.so.1`** (the Intel
  C++ 2002 runtime, packaged nowhere), which is why the unit sets
  `LD_LIBRARY_PATH` to the server directory. The engine reports itself as
  `SOF2MP V1.02a` while the game QVM loaded from the library's
  `update103.pk3` is `gamedate: Nov 12 2002` — that mismatch is normal and is
  what a Gold 1.03 server looks like.
  *Verified: `.123` and `.240` in `mp_shop` together, both `ClientConnect`
  lines in the server log.*

**Nothing was added for Hexen II, SiN or Soldier of Fortune 1, and that is a
finding rather than an omission.** uhexen2's `h2ded` refuses to run on the
staged retail 1.03 data ("You must patch your installation with Raven's 1.11
update"); Ritual never shipped a Linux SiN server; and Loki's SoF 1 port
topped out at 1.06a with no standalone `sofded` ever existing. All three are
hosted box-to-box instead, and all three of those paths are verified.

### The CS servers sit behind an A2S proxy — that is deliberate

Modern HLDS answers the browser query with an anti-reflection challenge that old
CS 1.6 clients (the fleet's "BCS Romania" build) never echo back, so the server
shows as *Not Responding* in the LAN tab. `a2s_oldquery_proxy.py` takes the
canonical port and does the challenge dance on the client's behalf:
**27015 → 27018** (vanilla) and **27016 → 27019** (no blood), plus
**27020 → 27021** (HLDM) and, since 2026-11-23, **27017 → 27022** (The
Specialists, `a2s-proxy-ts`). TS was invisible in the fleet's LAN tab: its ReHLDS
answered the broadcast with the challenge. Players all arrive from 127.0.0.1
through the proxy, so `ts/server.cfg` sets `sv_rehlds_maxclients_from_single_ip 32`.
The units are in `units/a2s-proxy-ts.service` and
`units/specialists-server.service.d/30-behind-a2s-proxy.conf`.

> The proxy must target the address HLDS actually **bound**. Both CS units run
> `-ip 192.168.1.132` (never `0.0.0.0`) on this multi-homed host, so a proxy
> pointed at `127.0.0.1` comes up fine and then never answers. The shipped
> `a2s-proxy-cs16-public.service` had exactly that bug and was fixed 2026-08-24.

### Gotcha: 2007-era Half-Life mod `.so` files need their exec-stack flag cleared

`specialists-server` crash-looped with:

```
LoadLibrary failed on ts/dlls/ts_i386.so: cannot enable executable stack
  as shared object requires: Invalid argument
Host_Error: Couldn't get DLL API from ts_i386.so!
```

`ts_i386.so` (built 2007) has **no `PT_GNU_STACK` program header at all**, so the
kernel assumes it wants an executable stack — and current kernels refuse to grant
one at `dlopen` time. It is not a corrupt install and not a Steam problem. Fix,
once, per `.so`:

```bash
patchelf --clear-execstack ~/hlds-ts/ts/dlls/ts_i386.so    # adds PT_GNU_STACK RW
patchelf --clear-execstack ~/hlds-ts/ts/dlls/ts_i686.so
```

Originals are kept beside them as `*.so.orig`. Expect the same failure on any
other pre-2008 HL mod game DLL.

### Gotcha: the fleet's TS client drops itself on ReHLDS unless its engine is patched (2026-11-23)

The Specialists 3.0 is staged as `ts\` inside the `CounterStrike16` tree
(installed in the XP build VM and captured from there). On the first join it
showed `Your .dll [cl_dlls\client.dll] differs from the server's.`, and the
server logged `Client sent 'drop'`, although the client's and the server's
`client.dll` are byte-identical.

- **Client side.** That tree's engine (No-Steam build 4554) checks the
  client-dll MD5 for every mod except valve, cstrike, cstrike_beta, czero,
  tfc, dod, ricochet and dmc.
- **Server side.** ReHLDS never hashes `client.dll`: strace shows no open of
  it, even with a client connecting.

**Do not "fix" it on the server.** Removing or renaming the server's copy
changes nothing. The fix is one byte in the staged `hw.dll`/`sw.dll`:
[`provisioning/patches/goldsrc4554/`](../../provisioning/patches/goldsrc4554/README.md).
The CS servers are anniversary HLDS and CS is exempt from the check anyway,
which is why only TS ever hit this.

### Not installed on this host

`rtcw-server` and `mohaa-server` appear in the game-servers skill's table but
have **never existed here** — no install directory, no install script, and no
retail game data staged. Treat those rows as a wish list, not as something that
regressed.

They are deliberately **absent from `gameservers.py`'s table** rather than
listed-and-absent: a row that can never come up would sit permanently on the
status wall looking like an outage, and "we never built this" is not a fault
report. Add them there on the day they are actually installed.

---

## Publishing to the internet so public players can find the servers

**Status as of 2026-08-25: zero servers are publicly visible.** Every server is
healthy on the LAN and every master uplink is configured correctly — the gateway
simply is not forwarding inbound UDP, so the masters cannot probe us back and
therefore will not list us. Check any time with:

```bash
python3 scripts/game-servers/publish_status.py     # exit 0 = at least one listed
```

That asks each game's real master whether our public IP is in its list — a
different question from `healthcheck.py`, which only proves the server is up on
the LAN.

### Cloudflare Tunnel CANNOT publish these servers — do not try again

**cloudflared does not carry UDP, and every one of these servers is UDP-only.**
Its ingress types are `http`, `https`, `tcp`, `ssh`, `rdp`, `smb`, `unix` and
`http_status` — there is no `udp` service type. Cloudflare's UDP story is
WARP-to-Tunnel private networking, which requires the **WARP client on the
player's machine**; a stranger running a stock Quake 3 or CS 1.6 binary has no
way to reach a tunnel. Cloudflare Spectrum does UDP only on **Enterprise**.

The cloudflared credential on this host belongs to an unrelated HTTP tunnel and
has **nothing to do with the game servers.** It is almost certainly the
"cloudflare tunnel we configured" being remembered — there has never been a
game-server tunnel, and there cannot be a useful one.

### What actually works: UDP port-forwards on the gateway

The gateway is an **AT&T BGW at 192.168.1.254**; its admin UI needs the **Access
Code printed on the router label**. **UPnP is disabled** on it (verified by SSDP
M-SEARCH — no IGD responds), so the forwards cannot be added programmatically;
someone has to enter them in `Firewall → NAT/Gaming → Custom Services`.

Forward **UDP** from the WAN to **192.168.1.132** (the wired NIC, `enp129s0`):

| Port(s) | Server | Needed for |
|---|---|---|
| 7777, 7778, 7787 | UT2004 | game, browser, GameSpy query |
| 7797, 7798 | UT99 | game, query |
| 27910 | Quake 2 | game + master probe |
| 27960 | OpenArena | game + master probe |
| **27961** | **Quake III Arena** | game + master probe |
| **27502** | **QuakeWorld** | game + master probe |
| **28000** | **Tribes 2** | game + master probe |

> The last three were **missing from the old forward table** — Q3A, QuakeWorld
> and Tribes 2 were never forwarded, so they could never have listed even when
> the rest worked.

CS 1.6 (27015–27019) and The Specialists (27017) are deliberately **not** in the
list — see below.

**MAC-binding trap (this has bitten before):** BGW NAT rules bind by **MAC, not
IP**. Pick the *wired* MAC. If the host ever shows twice in the device list,
the Wi-Fi entry creates asymmetric routing — inbound to the Wi-Fi IP, replies out
the wired IP with a different NAT source port — and masters silently drop the
listing. Rules can also spontaneously re-bind to an unrelated device when DHCP
state shifts; if listings vanish, re-check `/cgi-bin/apphosting.ha`.

### Where each server publishes itself (already configured, verified 2026-08-25)

| Server | Masters / listing | Configured |
|---|---|---|
| Quake III Arena | `dpmaster.deathmask.net`, `master.ioquake3.org`, `master3.idsoftware.com` | ✅ 4 masters + `dedicated 2` |
| OpenArena | `dpmaster.deathmask.net`, `master.ioquake3.org` | ✅ + `dedicated 2` |
| Quake 2 | `master.quakeservers.net`, `master.q2servers.com` | ✅ + `public 1` |
| QuakeWorld | `master.quakeworld.nu`, `master.quakeservers.net`, `qwmaster.ocrana.de` | ✅ `setmaster` |
| UT99 | `master.333networks.com`, `master.oldunreal.com`, `master.errorist.eu`, … | ✅ `DoUplink=True` |
| UT2004 | `ut2004master.333networks.com`, `utmaster.openspy.net` | ✅ + `ServerBehindNAT=True`, MasterServerMirror |
| Tribes 2 | `master.tribesnext.com` (outbound HTTP heartbeat) | ✅ |

Nothing here needs changing. These community masters are what the public server
browsers and the tracker websites (333networks, deathmask.net, quakeservers.net,
tribesnext) scrape, so a correct forward is the *only* missing piece.

### CS 1.6 and The Specialists are LAN-only on purpose

Both run `sv_lan 1`, which disables Steam authentication — that is precisely what
lets the fleet's non-Steam **"BCS Romania"** clients join. Going public means
`sv_lan 0` **plus a Steam Game Server Login Token (GSLT)**, and that **breaks
every non-Steam client on the retro fleet**. It is a real either/or, not an
oversight. Decide deliberately before changing it; if you do want a public CS
server, run it as a *third* instance on its own port rather than converting one
the fleet depends on.

### If the router genuinely cannot be used

A UDP relay (a cheap VPS running WireGuard + `iptables` DNAT, or a service like
playit.gg) makes the servers *connectable by address*, but public **master
listing usually still breaks**: the master records the source IP of the heartbeat
(your real WAN IP) and probes that, not the relay. So a relay is a fallback for
"friends connect by address", not a substitute for a port-forward if the goal is
strangers discovering you in a server browser.


# History — the whitebeast (F:/C:) era

*Everything below describes the old whitebeast layout and is retained only so the
2026-08 notes stay readable. It is NOT the current setup.*

`whitebeast` (**192.168.1.82**, Windows 11) has taken over from the old box that
ran the game servers. This directory holds the configs, mods and notes for what
runs there.

> **Servers run natively on Windows, never in WSL.** WSL2 here is in **NAT**
> mode (`172.19.188.220/20`), so anything bound inside WSL is unreachable from
> the 192.168.1.0/24 fleet, and `netsh portproxy` cannot help because it is
> **TCP-only** while GoldSrc is UDP. Windows has the LAN address; the servers
> belong there.

## What runs (2026-08-20 rebuild — F: died, everything on C: now)

The F: volume no longer exists; both CS trees were rebuilt from SteamCMD at
`C:\gameservers\` and a UT99 dedicated server was added (469e, from the
share's `Unreal Tournament (Installed)` tree + OldUnreal 469e patch).

| Server | Port | Install root | Config in this repo |
|---|---|---|---|
| CS 1.6 vanilla | UDP **27018** | `C:\gameservers\cs16-vanilla` | [`cs16-vanilla/cfg/server.cfg`](cs16-vanilla/cfg/server.cfg) |
| CS 1.6 no blood | UDP **27017** | `C:\gameservers\cs16-noblood` | [`cs16-noblood/`](cs16-noblood/) |
| UT99 (469e) | UDP **7777** game / 7778 query / 8777 LAN beacon | `C:\gameservers\ut99` | ini configured in place |

**Why 27018 and not 27016**: launching hlds via WSL interop or schtasks on
this box produces *unkillable zombie processes* (`taskkill /F` reports "no
running instance", children die, parent survives) that pin their UDP port
until reboot. 27015/27016/27019 are pinned by such corpses as of 2026-08-20.
We standardized on 27018/27017 permanently — do not move back after a reboot,
the fleet's favorites now point here.

**The only safe launch contexts**: (a) an elevated interactive PowerShell run
by the logged-in user — i.e. `start-game-servers.ps1`; (b) `EXEC cmd /c start
"" /min /D <dir> ...` through the Windows retro_agent (it executes in the
interactive session). Both verified working 2026-08-20.

**noblood tree must be its own SteamCMD install** (or validate-passed): a
file-copy of the vanilla tree carries its Steam identity and the second
instance dies with `FATAL ERROR ... Unable to initialize Steam`. After ANY
`app_update`/validate, re-point `liblist.gam` `gamedll` at metamod (the
validate reverts it silently) — see cs16-noblood/README.md.

Run everything with **`start-game-servers.ps1`** in this directory (elevated,
idempotent, verifies via A2S/\status\ loopback queries).

## What ran historically (F: era)


| Server | Port | Install root | Config in this repo |
|---|---|---|---|
| CS 1.6 vanilla | UDP **27016** | `F:\gameservers\cs16-vanilla` | [`cs16-vanilla/cfg/server.cfg`](cs16-vanilla/cfg/server.cfg) |
| CS 1.6 no blood | UDP **27017** | `F:\gameservers\cs16-noblood` | [`cs16-noblood/`](cs16-noblood/) |

Both are stock HLDS (SteamCMD app 90) with `sv_lan 1`. Two **separate install
trees**, not one tree with two game dirs — that keeps `logs/`, `banned.cfg`,
`liblist.gam` and the AMXX config independent, and it is the only sane way to
have one instance Metamod-hooked and the other not. Disk is cheap on F:.

Both instances must run with **`-game cstrike`**. A different game directory
would make stock clients think it is a mod they do not have; the no-blood
variant is a *server-side* change precisely so the client stays vanilla.

## Starting them

```powershell
Start-Process -FilePath 'F:\gameservers\cs16-vanilla\hlds.exe' `
  -WorkingDirectory 'F:\gameservers\cs16-vanilla' `
  -ArgumentList '-console','-game','cstrike','-port','27016','-maxplayers','16','+map','de_dust2' `
  -WindowStyle Minimized

Start-Process -FilePath 'F:\gameservers\cs16-noblood\hlds.exe' `
  -WorkingDirectory 'F:\gameservers\cs16-noblood' `
  -ArgumentList '-console','-game','cstrike','-port','27017','-maxplayers','16','+map','de_dust2' `
  -WindowStyle Minimized
```

### Do NOT redirect hlds.exe's stdout

`hlds.exe -console` needs a real console. Launching it from a `.bat` that does
`hlds.exe ... > log.txt 2>&1` makes it abort into a **"Microsoft Visual C++
Runtime Library"** dialog at `BreakpadMiniDumpSystemInit` and hang there
forever. This cost a long debugging detour and looks exactly like a corrupt
install. Launch it with a console (as above) and read the server's own logs in
`cstrike\logs\` instead.

Worse, each hung instance **keeps its UDP port bound after the process has
exited** (`HasExited=True` but still `OwningProcess` on the endpoint, because
the parent `cmd.exe` holds a handle). That is why the vanilla server is on
**27016 and not the usual 27015** — 27015 is pinned by such a corpse and will
free on the next reboot of whitebeast. Both ports are inside the 27015-27020
range the CS LAN browser scans, so discovery still works.

## LAN visibility — REQUIRES a firewall rule (not yet applied)

Verified from a fleet box: with no rule, every port is `NO RESPONSE` from the
LAN even though the servers answer fine on `127.0.0.1`. whitebeast's LAN
adapter is **Wi-Fi, classified Public**, so Windows Firewall drops unsolicited
inbound UDP.

Run this **elevated** on whitebeast (scoped to the local subnet, so it is not a
blanket hole):

```bat
netsh advfirewall firewall add rule name="CS 1.6 LAN servers (UDP)" ^
  dir=in action=allow protocol=UDP localport=27015-27020 ^
  remoteip=LocalSubnet profile=any
```

Then re-verify from a fleet box (see below). Reclassifying Wi-Fi as Private
(`Set-NetConnectionProfile -InterfaceAlias 'Wi-Fi' -NetworkCategory Private`)
also works but is a much broader change — prefer the scoped rule.

## Verifying

From whitebeast (always works, proves the server itself is healthy):

```powershell
# A2S_INFO; expect the hostname, de_dust2, cstrike
.\a2s.ps1 -ip 127.0.0.1 -port 27016
```

From a fleet box — this is the test that actually matters, because it exercises
the firewall and the LAN path. Drive it through the retro agent:

```
EXEC powershell -NoProfile -ExecutionPolicy Bypass -File C:\lantest.ps1
```

From a retro PC's CS 1.6 client, if the LAN tab is empty, try the explicit
connect first — it separates "not discoverable" from "not reachable":

```
connect 192.168.1.82:27016
connect 192.168.1.82:27017
```

## Client compatibility

`sv_lan 1` is load-bearing, not a nicety: it disables Steam authentication,
which is the only reason the fleet's **non-Steam BCS 1.6** clients can connect.
It also keeps these servers off the public master list, which is what we want
for a LAN box.

---

## Wine-hosted servers: Descent 3 and Far Cry (added 2026-08-31)

Two of the fleet's servers are **Windows binaries with no Linux build**, so they
run on the dev host under **Wine inside a container** — the same shape as the
Tribes 2 server, which is a container because it needs a userland this host does
not have. Neither game ever shipped a Linux dedicated server, and this host has
no Wine (installing one needs root, which needs the user's password), so the
container is the whole reason these exist at all rather than costing a fleet box.

| unit | game | port | image |
|---|---|---|---|
| `descent3-server` | Descent 3 (`main.exe -dedicated Dedicated.cfg`) | TCP+UDP **2092** | `retro-wine:bookworm` |
| `farcry-server` | Far Cry 1.4 (`Bin32\FarCry_WinSV.exe`) | UDP **49001** | `retro-wine:bookworm` |
| `unrealgold-server` (2026-09-28) | Unreal Gold 226 (`System\UCC.exe server`) | UDP **7807** (query 7808, beacon 7775) | `retro-wine:bookworm` — no Xvfb (console program), runs as the tree's owner; [`unrealgold/`](unrealgold/README.md) |
| `ut2003-server` (2026-10-01) | UT2003 2225 (`System\UCC.exe server`) | UDP **7757** (native query 7758, LAN 10777) | `retro-wine:bookworm` — same shape as Unreal Gold; [`ut2003/`](ut2003/README.md) |

Trees: `~/descent3-server` (494 MB — movies, Mercenary and the editor excluded)
and `~/farcry-server` (3.6 GB). Launch scripts live in each tree's `_run/`.
Both units are `enabled`, so they return after a reboot given `linger`.

### Three traps, each of which reported success while doing nothing

**1. `wine <game>.exe` returns as soon as wineserver owns the process.**
It does not wait for the game. A unit whose `ExecStart` was just
`xvfb-run wine main.exe` therefore "succeeded" in about a second, `xvfb-run`
tore its X server down, the game died with it — and `systemctl` still read
`active (running)`, because the *docker client* was alive. Both entry scripts
background the game and then block on **`wineserver -w`**.

**2. `xdotool type --window <id>` loses modifier state under Wine.**
Far Cry's dedicated server has no `+command` argument; its console is a Win32
edit control that has to be typed into. Aimed at the window directly, every
underscore arrived as a hyphen and every capital as lower case — the console
echoed `start-server mp-monkeybay` and `g-gametype ffa` and answered
`Unknown command` four times, while the container went on looking healthy.
Focus the window and let xdotool drive the real X input pipeline (**no
`--window`**) so proper Shift-downs are sent.

**3. `xvfb-run` as the container's own CMD silently never runs its argument.**
`docker run … xvfb-run -a /game/_run/entry.sh` left `xvfb-run` as PID 1 with
Xvfb up and the script never executed — no wine, no `WINEPREFIX`. Wrapping it
(`bash -c "exec xvfb-run -a …"`, plus `--init`) fixes it. The symptom is
identical to a game that crashed, so check for the wine process, not the
container.

### "To run a dedicated server you should save a server-profile in the game" is HALF TRUE

That banner is why Far Cry was recorded for a year as *needs a human once*: a
person had to create a server in the game and the saved profile be copied back
into `Profiles/server/`. The same banner lists the two commands the console
takes:

```
SProfile_run <profilename>   .. run a saved profile
start_server <map>           .. start a different map (set g_gametype first)
```

**`start_server` needs no profile at all.** Measured 2026-08-31: typing
`g_gametype FFA` then `start_server mp_monkeybay` took the server from *no
ports bound* to `Precaching level ... done` with UDP 49001 open. The profile is
a convenience, not a prerequisite.

### Descent 3 capacity, and the query it DOES answer (2026-11-11)

- **`MaxPlayers=12` is now in `~/descent3-server/Dedicated.cfg`** (CRLF line,
  appended; the original is kept beside it as `Dedicated.cfg.pre-12slots`).
  Without the key the default is 8, and the dedicated server's own observer
  slot (`-Server-`) takes one of them, so only **7 fleet boxes** fitted. The
  file exists only in the server tree, not in this repo: re-apply the line if
  the tree is ever rebuilt.
- **`main.exe` 1.4 answers GameSpy on UDP 20142.** `\status\` returns
  hostname, map, `numplayers`/`maxplayers` and `player_N` callsigns. Drop
  `-Server-`, which is the server's own slot and counts in `numplayers`. So
  "D3 answers no text query we know" below is out of date for rosters.
  `scripts/fleet/lanparty.py` reads it (`query: ["gamespy", 20142]`,
  `roster_ignore: ["-Server-"]`). The TCP-2092 liveness probe is still right
  for health.

### Probing them

`gameservers.py` carries a probe for each, and neither is a fabricated query:

- **Descent 3** — a **TCP connect to 2092**. D3 answers no text query we know,
  but it binds that socket only after `Mission '<x>.mn3' loaded successfully`,
  so an accepted connection separates *hosting* from *process alive but idle*.
- **Far Cry** — `udp_bound`, a **local** check that something holds UDP 49001.
  Far Cry's LAN discovery packet is proprietary; `\status\` and a bare NUL both
  time out. Rather than ship a probe that can only ever say "down", this checks
  the post-condition that actually distinguishes the failure we hit — the
  server binds 49001 **only once a map is loaded**. It returns nothing when
  asked about a remote host rather than pretending to know.


## `hldm-server` — Half-Life Deathmatch (added 2026-08-31)

A new systemd server: **`hldm-server`** on UDP **27021** with
**`a2s-proxy-hldm`** on **27020** in front of it (the port players use), same
split as the CS 1.6 units. Install, config and the two unit files live in
[`hldm/`](hldm/); `healthcheck.py` and `gameservers.py` both carry it.

**The staged `HalfLife1` tree cannot join it — that is not a bug, it is a
protocol wall.** That tree is the WON build (**protocol 45**) and every GoldSrc
server on this host is **protocol 48**; measured 2026-08-31 the client is
refused outright, and the final WON patch is only protocol 47. The client that
CAN join is the **`CounterStrike16`** tree's Steam-era engine, which already
ships a `valve\` mod directory with no maps and downloads them on connect. That
tree now has a `Play Half-Life Deathmatch.bat` shortcut for exactly this.

Verified with two fleet boxes in the server at once (`.171` and `.124`,
`players: 2 active (12 max)`, ping 11 and 8, both rendering crossfire). HLDM has
no bots, so its player count is always people.

Do not read the players' address column as the client's address: they arrive
through the proxy, so the server shows `192.168.1.132` with a per-client source
port. Query/connect **27021** directly if you need the real addresses.

## Do all the servers still have bots? `botcheck.py`

```bash
python3 scripts/game-servers/botcheck.py           # full report
python3 scripts/game-servers/botcheck.py --quiet   # only problems
```

"The server has bots" was true of each server on the day it was installed and
nothing re-checked it. This does, and it keeps four states apart that a single
"bots: 0" would flatten into one:

| | |
|---|---|
| `ok` | bots are in the server right now |
| `join` | no bots now, **by design** - QuakeWorld, UT99, UT2004 and Tribes 2 only fill when a human arrives. Not a fault. |
| `?` | could not be asked. **Not the same as "no bots"** |
| `FAIL` | it should have bots and does not -> exit 1 |

It checks **durability**, not just the moment:

* **linger first.** Without `loginctl enable-linger` no `--user` unit starts
  until somebody logs in, and every unit still reads `enabled` - so the host
  comes back from a reboot with every server dead and nothing saying why.
* **the setting must be in a FILE the server reads at start.** A bot count
  applied live over rcon survives a map change and dies at the next restart.
  Bots up + setting not persisted is reported as **FAIL**, not OK.
* **it asks each engine the question it can answer.** Four engines here do not
  report bots the usual way: 3zb2's Quake 2 bots are game entities that never
  appear in `status`, FrikBot's are invisible to the server-info query, the
  Unreal family reports bots and humans in one number, and the GoldSrc A2S
  proxies make a real player look local. Counting "players" would be wrong on
  all four.

Most of its tests in `tests/python/test_server_bots.py` assert the NEGATIVE
path, because a checker that can only say OK is the failure this repo keeps
paying for.
