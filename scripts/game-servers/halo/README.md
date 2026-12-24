# Halo PC RETAIL dedicated server (`halo-server`, UDP 2306)

Added 2026-12-24. `haloded.exe` 1.0.10 - Gearbox/Microsoft's own dedicated
server - under Wine in Docker, exactly like the two Halo Custom Edition
servers beside it.

    systemctl --user status halo-server
    python3 scripts/game-servers/gameservers.py | grep -i halo

Join from a box: `halo.exe -connect 192.168.1.132:2306` (the staged `Halo`
tree's launcher). `haloce.exe` clients use 2302 (co-op) or 2304 (MP) instead.

## Why it exists: a retail client cannot join a Custom Edition server

Both pre-existing Halo servers here are **Custom Edition**. A **retail** Halo
client pointed at one is refused with

    Connection rejected: Your client is newer than the server.

- the two builds speak different network protocol versions, and retail's is
  the newer one, even though both binaries report `01.00.10.0621`. So the
  staged `Halo` title - the retail one - had nothing on this LAN to play on,
  and that is what this server fixes. (The message lives in `maps/ui.map`, not
  in any binary; see the "ONE SIMULTANEOUS PLAYER PER CD KEY" section of
  `CLAUDE.md` for the rest of Halo's join-failure vocabulary.)

## `haloded.exe` WAS on the share

`docs/staged-title-server-matrix.md` and the `game-servers` skill both said
*"`haloded.exe` is not on the share"* and both were wrong: it sits at
`Files/tmp/halo-build/_patch/haloded.exe` (2,342,912 B). Both were corrected in
the same change as this README. The retail `Halo` **maps** came from the
staged library (`Games-Library/Halo/MAPS`, 32 `.map` files, 1.4 GB); the 38
gametype variants in `data/savegames/` were copied from the Custom Edition MP
server, whose gametypes are the stock ones.

## It prints NOTHING - judge it by the query, never by the log

`haloded.exe` is a console app that allocates its own console. Under Wine with
no terminal attached it emits nothing at all: `server.log` stays empty, no
window appears, and a root capture of an Xvfb inside the container is black.
That looks exactly like a server that failed to start, and it is not.

The post-condition is the **GameSpy 2 answer on the game port**, which is the
same probe the Custom Edition servers use:

    python3 scripts/game-servers/gameservers.py        # row "Halo (retail)"

A fresh start answers `null` for the first ~30-60 s - the map has not finished
loading - which is why the row carries `slow_start_sec: 120`. Give it two
minutes before calling it down.

## 2306, because every Halo server also binds 2303

**Whatever its `-port`, a Halo server also binds UDP 2303**, with no switch to
move it and nothing in any log to say so. Three binders coexist happily, which
is what made 2306 the free choice:

| server | ports |
|---|---|
| `haloce-coop-server` | 2302 + **2303** |
| `haloce-mp-server` | 2304 + **2303** |
| `halo-server` (this one) | 2306 + **2303** |

Do not put a Halo server on 2303 itself: it comes up, loads its map, and then
answers no query at all while nothing logs a bind failure.

## No bots, and one player per CD key

Halo has **no server-side bot system of any kind** - not retail, not Custom
Edition, not through SAPP. The only Halo AI that survives the network layer is
the campaign AI, which is what `haloce-coop-server` serves.

Halo also allows **one concurrent player per CD key**, and reports the second
machine as the misleading `Your CD Key is invalid`. N machines in one game need
N distinct keys; seven are vaulted (`fleet-gamekey-halo-pc`, `-3` ... `-8`;
`-2` is tagged REJECTED deliberately). `scripts/halo/audit_keys.py` reports
which key each box PLAYS on, as a fingerprint, never a key.

## Proven on hardware (2026-12-24)

`.197` (ADMIN-PC, Windows 7), from its staged tree:

    EXEC cmd /c cd /d "C:\Games\Halo" ^&^& start "" halo.exe -connect 192.168.1.132:2306

The server's player count went 0 -> 1 and the map cycle advanced
deathisland -> bloodgulch with the client on it. The frame
(`docs/evidence/halo-retail/197-joined-halo-server-2306.png`) shows the game in
3D on Blood Gulch with the scoreboard up and the overlay reading
**`Server IP Address - 192.168.1.132:2306`** - which is the evidence, not the
player count: a count can be a bot or a stale slot, an address in the frame
cannot.

`-connect` is also how this is tested with nobody at the keyboard: Halo's menu
ignores synthetic keyboard input AND absolute clicks, so the shell cannot be
driven by the agent at all.

## Files

| | |
|---|---|
| unit | `scripts/game-servers/units/halo-server.service` (live copy `~/.config/systemd/user/`) |
| run script | `scripts/game-servers/halo/run-halo-server.sh` -> `~/halo-server/_run/` |
| server config | `scripts/game-servers/halo/init.txt` -> `~/halo-server/data/init.txt` |
| game tree | `~/halo-server/game/` (haloded.exe, msvcr71.dll, strings.dll, `maps/`) |

The unit carries the same container-name reclaim-and-wait guard every docker
game server here now has (see the comment in the unit, and
`tests/python/test_gameservers.py`).
