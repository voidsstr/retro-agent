# haloce-mp-server - Halo Custom Edition multiplayer (the LARGE maps only)

The second Halo server on this host. It runs the **same** SAPP 10.3.2
`haloceded.exe` build as `haloce-coop-server` next door, from its own tree and
its own Wine prefix. The two share one port, UDP 2303, which every
`haloceded.exe` binds (next section):

| unit | UDP | what it serves |
|---|---|---|
| `haloce-coop-server` | 2302 (+2303) | the campaign, co-op, AI synced by Mimic |
| `haloce-mp-server`   | 2304 (+2303, shared) | CTF / team slayer on the eight large maps |

Host layout `~/haloce-mp-server/{game,data,_run}`, mirroring the co-op server.
`game/` is the engine + SAPP copied from that tree, plus `maps/` holding the
four shared caches (`bitmaps`, `sounds`, `loc`, `ui`) and the **19 stock
multiplayer maps** (all 19 stay on disk; the cycle plays eight of them) taken from the staged library
(`Games-Library/HaloCE/maps/`) - the `*_coop_evolved` maps are deliberately
absent here. `data/` is the server profile.

Query: GameSpy 2 on the game port, so `probe_halo(2304)`.

**Status 2026-12-16: it answers, and no fleet client has joined it yet.** The
query answers on 2304 (`Retro Fleet Halo`, `bloodgulch`, 0/16), but no fleet
box is on record joining this server, so it is not LAN-proven. Do that before
calling it working: two boxes, screenshots of both, as for every fleet server.

## ⚠️ Every `haloceded.exe` also binds UDP 2303, whatever its `-port`

This cost an hour on 2026-12-15 and is invisible from anything the server says.
Started on **2303**, the server came up, bound its sockets, read `load.txt`,
loaded `bloodgulch` and then **answered no query at all** - 2303 is a port
every Halo server holds for itself, and the co-op server on 2302 already held
it. Nothing logged a bind failure; it looked exactly like a server that had
failed to start, and the first three hypotheses (wrong gametype variant names,
a fresh Wine prefix, a bad map set) were all wrong.

With only the co-op server running, the socket table read as "`-port` + 1":

```bash
ss -lun | grep -E ':230[0-9]'      # with ONLY the co-op server running
# 0.0.0.0:2302  <- its game port
# 0.0.0.0:2303  <- and one more, which is not in any config file
```

That was the wrong reading, and the second server shows it. With both running
(2026-12-16), `ss --cgroup` names the container that opened each socket:

```bash
ss -lun --cgroup | grep -E ':230[0-9]'
# 0.0.0.0:2302  co-op container   <- its game port
# 0.0.0.0:2303  co-op container
# 0.0.0.0:2303  MP container      <- NOT 2305
# 0.0.0.0:2304  MP container      <- its game port
```

The second port is a fixed **2303**, not `-port + 1`, and `haloceded.exe` has
no switch to move it (its only switches are `-port -cpu -checkfpu -exec
-path`). So **no Halo server may use `-port 2303`**, and every Halo server on
this host shares 2303 (2302 and 2304 are the two measured). The roster's port
test (`tests/python/test_gameservers.py`) encodes this.

## Gametype variants live in `data/savegames/<name>/blam.lst`

`sv_mapcycle_add <map> <gametype>` resolves the gametype against a **saved
variant in the server's own profile**, not against a built-in name - a server
with no variant installed silently adds nothing to the cycle. The stock
variants ship inside Halo CE's default *playlist*
(`data/saved/playlists/default_playlist/NN/blam.lst`, 38 of them: Slayer, Team
Slayer, CTF, Classic CTF, King, Oddball, Assault, ...), so each one is
installed by copying its `blam.lst` to `data/savegames/<its name>/blam.lst`.
Copy it **verbatim** and name the directory exactly what the file calls itself
(the name is the first 40 bytes, UTF-16LE): the first attempt rewrote that
field to get space-free directory names and the server rejected every one.

## There are NO BOTS, and that is not an omission

**No bot system exists for a Halo PC / Custom Edition dedicated server.** SAPP -
the server extension this host runs, and the only one with a scripting engine -
has no bot API, and no Lua in its distribution or in the community archives
adds one; `GuiltySpark` was a client-side trainer and is long archived. The
only AI that survives Halo's network layer is the **campaign AI**, which the
Mimic Lua synchronises to clients - that is exactly what the co-op server on
2302 serves, and it is the honest answer to "Halo with AI opponents on the
fleet". A multiplayer map with bots in it would have to be a custom map
*containing* AI, driven by Mimic; none is staged.

## Operating it

```bash
systemctl --user status haloce-mp-server
python3 scripts/game-servers/healthcheck.py | grep -i halo
```

**The cycle is the LARGE maps only (user, 2026-12-19: "the multiplayer one
only uses death island and the other large maps")**: Death Island, Blood Gulch,
Sidewinder, Infinity, Ice Fields, Danger Canyon, Timberland and Gephyrophobia -
the vehicle maps - alternating Classic CTF and Team Slayer. Verified
2026-12-19: the GameSpy probe on 2304 reported `map=icefields` after the
restart. The small arena maps (Chill Out, Prisoner, Wizard, Hang 'Em High,
Rat Race, Longest, Battle Creek, Damnation, Derelict, Boarding Action,
Chiron TL34) are out of the cycle on purpose.

Map cycle, name, rcon password: `load.txt` (copied to
`~/haloce-mp-server/data/load.txt`). SAPP settings: `sapp-init.txt` ->
`~/haloce-mp-server/data/sapp/init.txt`. Neither Mimic nor Coop Evolved is
loaded here - they belong to the campaign server.
