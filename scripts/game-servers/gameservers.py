#!/usr/bin/env python3
"""gameservers.py — what every fleet game server is doing, right now.

`healthcheck.py` answers "is it up" for a human at a terminal. This module
answers the same question for a *machine*, and answers three more the login
wall needs: how many people are on it, what map, and how long the server took
to reply.

Two facts are gathered per server and they are deliberately kept apart:

  * the **unit** state, from systemd — did the process die?
  * the **probe** result, from the game's own query protocol — is it answering?

A server can be `active` and mute (wedged, or mid map-change), and it can be
`inactive` for the honest reason that it was never installed on this host. A
watchdog that cannot tell those apart either restarts healthy servers or
ignores dead ones, so both are reported and neither is inferred from the other.

Each engine needs its OWN query packet. Probing them all with Quake's
`getstatus` reports Q2, UT and Tribes 2 as down when they are fine -- the
mistake this module exists to stop anyone making again.

    python3 gameservers.py            # table, like healthcheck.py
    python3 gameservers.py --json     # the blob the dashboard collector reads
"""

import json
import os
import re
import re
import socket
import struct
import subprocess
import sys
import time

# The host the servers run on. They are Linux dedicated servers on the dev box
# (192.168.1.132); whitebeast carries the Windows-only ones.
HOST = os.environ.get("RETRO_GAMESERVER_HOST", "192.168.1.132")

DEFAULT_TIMEOUT = 2.0

# systemd --user is where these units live, so a root caller has to reach into
# the owning user's manager rather than its own.
UNIT_USER = os.environ.get("RETRO_GAMESERVER_USER", "voidsstr")


# --------------------------------------------------------------------------
# query protocols — one per engine family
# --------------------------------------------------------------------------

def _ask(port, payload, timeout=DEFAULT_TIMEOUT, host=None):
    """Send one UDP query, return (reply_bytes, rtt_ms) or (None, None)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    started = time.monotonic()
    try:
        sock.sendto(payload, (host or HOST, port))
        data = sock.recv(65535)
        return data, round((time.monotonic() - started) * 1000, 1)
    except Exception:
        return None, None
    finally:
        sock.close()


def _infostring(text):
    """`\\key\\value\\key\\value` → dict. Empty keys dropped."""
    parts = text.split("\\")
    out = {}
    for i in range(1, len(parts) - 1, 2):
        if parts[i]:
            out[parts[i]] = parts[i + 1]
    return out


def probe_a2s(port, timeout=DEFAULT_TIMEOUT, host=None):
    """GoldSrc / Source A2S_INFO — CS 1.6, The Specialists, any HLDS mod.

    Modern HLDS answers the Source-style `I` reply, and since the 2020
    anti-reflection change it may first answer `A` with a four-byte challenge
    that has to be echoed back. Reply layout after the header byte and the
    protocol byte is four NUL-terminated strings (name, map, folder, game),
    then appid:u16, players:u8, maxplayers:u8, bots:u8 -- which is where the
    player count this panel exists to show actually lives.
    """
    query = b"\xff\xff\xff\xffTSource Engine Query\x00"
    data, rtt = _ask(port, query, timeout, host)
    if data and data[4:5] == b"A":
        data, rtt = _ask(port, query + data[5:9], timeout, host)
    if not data or data[4:5] != b"I":
        return None
    body = data[6:]  # skip \xff\xff\xff\xff, 'I', protocol byte
    fields = body.split(b"\x00", 4)
    if len(fields) < 5:
        return None
    name, mapname, _folder, _game, rest = fields
    out = {
        "name": name.decode("latin-1", "replace"),
        "map": mapname.decode("latin-1", "replace"),
        "rtt_ms": rtt,
    }
    if len(rest) >= 5:
        out["players"] = rest[2]
        out["max_players"] = rest[3]
        out["bots"] = rest[4]
    return out


_PLAYER_RE = re.compile(r'^\s*(-?\d+)\s+(-?\d+)\s+"(.*)"\s*$')

# QuakeWorld (mvdsv) player lines are NOT `<score> <ping> "<name>"`:
#     <userid> <frags> <minutes> <ping> "<name>" "<skin>" <top> <bottom>
# (sv_main.c SVC_Status), so _PLAYER_RE never matched one and every QW player
# - bot or not - counted as a human. KTX's frogbots cannot be told apart by
# ping either: mvdsv reports a bot's ping as its *skill (SV_CalcPing), a
# perfectly ordinary LAN number. Their NAMES can: KTX's generic, enemy and
# team name lists all start with "/ ", ": " or "> " (bot_botimp.c
# BotNameGeneric/Enemy/Friendly), and the fleet server sets no custom names.
_QW_PLAYER_RE = re.compile(r'^\s*\d+\s+(-?\d+|S)\s+\d+\s+(-?\d+)\s+"(.*?)"')
KTX_BOT_NAME_PREFIXES = ("/ ", ": ", "> ")


def _qw_is_bot(line):
    m = _QW_PLAYER_RE.match(line)
    return bool(m) and m.group(3).startswith(KTX_BOT_NAME_PREFIXES)


def _quake_family(port, payload, host_key, map_key, timeout, host, info_line=1,
                  is_bot=None):
    r"""Shared shape for Q3/Q2/QW: an infostring, then one line per player.

    `info_line` is not a nicety. Q3 and Q2 answer `<header>\n\key\value...`,
    so the infostring is line 1 -- reading line 0 yields the header and an
    empty dict, which is how an earlier version reported healthy servers as
    empty. QuakeWorld's mvdsv puts its `n` header and the infostring on the
    SAME line, so there line 0 is right and line 1 is a stray NUL.

    Player lines are `<score> <ping> "<name>"`, and **ping 0 means a bot** --
    the only way to tell a bot-filled arena from a busy one on an engine that,
    unlike GoldSrc, has no bot count of its own.

    **Ping 999 means a client that is not in the game YET.** id Tech 3's
    SV_CalcPings gives 999 to any client that is not CS_ACTIVE, and SVC_Status
    lists every client from CS_CONNECTED on - so a client still loading the map
    is listed, at 999, until its first usercmd after the load (OpenJK
    codemp/server/sv_main.cpp, the same in Q3 1.32). `loading` counts those;
    they are humans, just not playing yet. QuakeWorld lines never match here.
    """
    data, rtt = _ask(port, payload, timeout, host)
    if not data:
        return None
    lines = data[4:].decode("latin-1", "replace").split("\n")
    info = _infostring(lines[info_line]) if len(lines) > info_line else {}
    players = bots = loading = 0
    for line in lines[info_line + 1:]:
        line = line.strip().strip("\x00").strip()
        if not line:
            continue
        players += 1
        if is_bot is not None:
            if is_bot(line):
                bots += 1
            continue
        match = _PLAYER_RE.match(line)
        if match and int(match.group(2)) == 0:
            bots += 1
        elif match and int(match.group(2)) == 999:
            loading += 1
    out = {
        "name": info.get(host_key, "?"),
        "map": info.get(map_key, "?"),
        "players": players,
        "bots": bots,
        "loading": loading,
        "rtt_ms": rtt,
    }
    for key in ("sv_maxclients", "maxclients"):
        if key in info:
            try:
                out["max_players"] = int(info[key])
            except ValueError:
                pass
            break
    return out


def probe_q3(port, timeout=DEFAULT_TIMEOUT, host=None):
    """Quake III engine — Q3A, OpenArena, ET, JK2/JKA, SoF2, MOHAA."""
    return _quake_family(port, b"\xff\xff\xff\xffgetstatus\n",
                         "sv_hostname", "mapname", timeout, host)


def probe_q2(port, timeout=DEFAULT_TIMEOUT, host=None):
    """Quake 2 speaks `status`, NOT `getstatus`."""
    return _quake_family(port, b"\xff\xff\xff\xffstatus\n",
                         "hostname", "mapname", timeout, host)


def probe_qw(port, timeout=DEFAULT_TIMEOUT, host=None):
    """QuakeWorld (mvdsv): map key is `map`, and the infostring is on line 0.
    Player lines have their own layout and KTX bots are known by name
    (_qw_is_bot)."""
    return _quake_family(port, b"\xff\xff\xff\xffstatus\n",
                         "hostname", "map", timeout, host, info_line=0,
                         is_bot=_qw_is_bot)


def _ue_game_int(port, prop, timeout=DEFAULT_TIMEOUT, host=None):
    r"""One integer property of the running GameInfo, via the UE1/UE2 GameSpy
    `\game_property\<name>\` query. None when it is not answered, absent or
    not a number (Deus Ex answers NumBots with an empty value)."""
    data, _ = _ask(port, ("\\game_property\\%s\\" % prop).encode(), timeout, host)
    if not data:
        return None
    value = _infostring(data.decode("latin-1", "replace")).get(prop)
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _ue_bot_counts(out, port, timeout=DEFAULT_TIMEOUT, host=None):
    r"""Replace the advertised count with GameInfo's own NumPlayers + NumBots.

    `numplayers` means a different thing on each Unreal engine, and none of
    them is "people + bots": UT99's and Unreal 226's are humans only (bots are
    invisible to it), and UT2004's is padded up to MinPlayers - it read 3 on a
    server with nobody and nothing on it (game_property NumPlayers 0, NumBots
    0), which the wall turned into three humans. The GameInfo's own counters
    are the truth on all three. Unreal 226 answers NumPlayers with an empty
    value, and there the reply's `numplayers` (humans only on UE1) stands in.
    When NumBots cannot be read the reply's numbers are left as they were.
    """
    bots = _ue_game_int(port, "NumBots", timeout, host)
    if bots is None:
        return out
    humans = _ue_game_int(port, "NumPlayers", timeout, host)
    if humans is None:
        humans = out.get("players")
    if humans is None:
        return out
    out["players"] = humans + bots
    out["bots"] = bots
    return out


def probe_ut(port, timeout=DEFAULT_TIMEOUT, host=None):
    """UT99 / UT2004 GameSpy query — note the QUERY port is game port + 1.

    This one hands us the player count directly, so nothing is counted by
    hand: `numplayers` already excludes spectators the way the browser does.
    """
    data, rtt = _ask(port, b"\\status\\", timeout, host)
    if not data:
        return None
    info = _infostring(data.decode("latin-1", "replace"))
    out = {
        "name": info.get("hostname", "?"),
        "map": info.get("maptitle") or info.get("mapname", "?"),
        "rtt_ms": rtt,
    }
    for src, dst in (("numplayers", "players"), ("maxplayers", "max_players")):
        if src in info:
            try:
                out[dst] = int(info[src])
            except ValueError:
                pass
    return _ue_bot_counts(out, port, timeout, host)


def _ue1_info(port, timeout=DEFAULT_TIMEOUT, host=None):
    r"""Unreal engine 1 `\info\` — NOT the UT family's `\status\`.

    UT99 and UT2004 answer `\status\` with hostname, maptitle and numplayers.
    Unreal 226/227 and Deus Ex answer that SAME packet with the *basic* block
    first — `\gamename\unreal\gamever\226\mingamever\224\location\0` — and
    227k sends nothing else, so a probe that reads one `\status\` datagram
    reports a perfectly healthy server as `? | map=? | 0 players`: the exact
    class of mistake this module exists to stop. `\info\` carries hostname,
    map, the counts AND `gamever`, in one datagram.

    `version` is the reply's own `gamever`, reported as seen: which clients can
    join a UE1 server is decided by that number, and a probe that dropped it is
    how a 227k server passed for the fleet's Unreal Gold server while no staged
    client could join it.

    Unreal's DeathMatchGame runs no bots unless bMultiPlayerBots is set. The
    fleet's server sets it (InitialBots=3, 2026-10-01), and `numplayers`
    counts PlayerPawns only, so the bots come from GameInfo's NumBots
    (_ue_bot_counts). Deus Ex leaves NumBots empty: it has no bots.
    """
    data, rtt = _ask(port, b"\\info\\", timeout, host)
    if not data:
        return None
    info = _infostring(data.decode("latin-1", "replace"))
    if "hostname" not in info:
        return None
    out = {"name": info["hostname"],
           "map": info.get("mapname", "?"),
           "version": info.get("gamever") or None,
           "rtt_ms": rtt}
    for src, dst in (("numplayers", "players"), ("maxplayers", "max_players")):
        if src in info:
            try:
                out[dst] = int(info[src])
            except ValueError:
                pass
    return _ue_bot_counts(out, port, timeout, host)


def probe_unreal227(port, timeout=DEFAULT_TIMEOUT, host=None):
    r"""Any UE1 server that answers `\info\` — today, Deus Ex.

    The name is historical: it was written for the OldUnreal 227k Unreal Gold
    server, which the fleet no longer runs (see probe_unreal226). It judges
    only "is it answering", and reports the `gamever` it saw.
    """
    return _ue1_info(port, timeout, host)


# The staged UnrealGold tree is retail Unreal Gold patched to 226 Final
# (Games-Library/_patches/README.txt). Its client joins ONLY a server of the
# same package generation: measured on .124 on 2026-09-28, a 226 client
# connecting to the OldUnreal 227k server logged
#     Warning: Failed to load 'UnrealI': Package 'UnrealI' version mismatch
# although that server advertised `mingamever\224`. mingamever is only the
# version-NUMBER floor; the package GENERATION check runs regardless. So the
# question is "is it 226", not "is it at least 224".
UNREAL_GOLD_CLIENT_GAMEVER = 226


def unreal_gold_join_problem(gamever):
    """None if the staged Unreal Gold client can join a server reporting
    `gamever`, else one line saying why not. A version we cannot read is a
    problem too: "we could not tell" must never render as "joinable"."""
    if not gamever:
        return ("reply carries no gamever - cannot tell whether the staged "
                f"{UNREAL_GOLD_CLIENT_GAMEVER} client can join")
    m = re.match(r"\s*(\d+)", gamever)
    if not m:
        return f"gamever {gamever!r} is not a version number"
    if int(m.group(1)) != UNREAL_GOLD_CLIENT_GAMEVER:
        return (f"gamever {gamever}: the staged {UNREAL_GOLD_CLIENT_GAMEVER} "
                "client cannot join it (different package generation - "
                "'Package UnrealI version mismatch')")
    return None


def probe_unreal226(port, timeout=DEFAULT_TIMEOUT, host=None):
    r"""The fleet's Unreal Gold server — `\info\`, AND a `gamever` the staged
    226 client can actually join.

    Answering is not enough here, because the failure this probe exists for
    answered perfectly: the 227k server replied to every query with a name, a
    map and 0/12 players, the wall showed it green, and no fleet box could get
    in. So a reply whose `gamever` is not 226 comes back carrying a `problem`,
    which collect() reports as NOT up — and which the watchdog leaves alone,
    because restarting the wrong server version cannot make it the right one.
    """
    out = _ue1_info(port, timeout, host)
    if not out:
        return None
    problem = unreal_gold_join_problem(out.get("version"))
    if problem:
        out["problem"] = problem
    return out


# --- Unreal Engine 2 native browser query (UT2003) --------------------------
#
# The UE2 browser's own query, to game port + 1: <0x80 0 0 0><type>, where
# type 0 = server info, 1 = rules, 2 = players. Every reply opens with an
# int32 NET VERSION -- 121 from UT2003 2225, 128 from UT2004 3369 (measured
# 2026-09-29 and again 2026-10-01 on this host) -- and a UE2 client joins only
# a server of its own build. So "it answered" is not enough: a UT2004 reply on
# the UT2003 port would answer perfectly and admit no UT2003 client.
UE2_QUERY = b"\x80\x00\x00\x00"
UT2003_NETVER = 121
UT2003_CLIENT_BUILD = "2225"


def _ue2_fstring(data, i):
    """UE2 FString: a signed length byte (negative = UTF-16), NUL-terminated."""
    n = data[i]
    i += 1
    if n >= 128:
        n -= 256
    if n < 0:
        end = i - 2 * n
        return data[i:end].decode("utf-16-le", "replace").rstrip("\x00"), end
    return data[i:i + n].decode("latin-1", "replace").rstrip("\x00"), i + n


def _ue2_ask(port, qtype, timeout, host):
    """One query; every datagram that comes back (a list can span several)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    started = time.monotonic()
    out, rtt = [], None
    try:
        sock.sendto(UE2_QUERY + bytes([qtype]), (host or HOST, port))
        while True:
            data = sock.recv(65535)
            if rtt is None:
                rtt = round((time.monotonic() - started) * 1000, 1)
            out.append(data)
            sock.settimeout(0.3)          # the rest of a split reply, if any
    except Exception:
        pass
    finally:
        sock.close()
    return out, rtt


def parse_ue2_info(data):
    """Type-0 reply -> dict, or None if it is not one."""
    try:
        netver = struct.unpack("<i", data[:4])[0]
        if data[4] != 0:
            return None
        i = 9                                   # netver, type, ServerID
        _ip, i = _ue2_fstring(data, i)
        gport, _qport = struct.unpack("<ii", data[i:i + 8])
        i += 8
        name, i = _ue2_fstring(data, i)
        mapname, i = _ue2_fstring(data, i)
        gametype, i = _ue2_fstring(data, i)
        players, maxp = struct.unpack("<ii", data[i:i + 8])
    except (struct.error, IndexError):
        return None
    return {"netver": netver, "port": gport, "name": name, "map": mapname,
            "gametype": gametype, "players": players, "max_players": maxp}


def parse_ue2_rules(data):
    """Type-1 reply -> {key: value}. Pairs of FStrings after the 5-byte head."""
    out = {}
    i = 5
    try:
        while i < len(data):
            k, i = _ue2_fstring(data, i)
            v, i = _ue2_fstring(data, i)
            out[k.lower()] = v
    except IndexError:
        pass
    return out


def parse_ue2_players(data):
    """Type-2 reply -> [name, ...]. Each entry: int32 id, FString name,
    int32 ping, int32 score, int32 stats id.

    MEASURED (2026-10-01): with six bots and no human on the server, a type-2
    query gets NO reply at all, while type 0 counts 6 -- so bots are not
    listed. NOT YET MEASURED: a list with a human in it (no UT2003 client could
    join that day). The entry layout is the UE2 browser's, unconfirmed against
    a live 2225 reply; until it is, a human count from here is best-effort."""
    names = []
    i = 5
    try:
        while i + 4 <= len(data):
            i += 4
            name, i = _ue2_fstring(data, i)
            i += 12
            if i > len(data):
                break
            names.append(name)
    except IndexError:
        pass
    return names


def ut2003_join_problem(netver, build):
    """None if the staged UT2003 2225 client can join, else why not. A value
    we could not read is a problem too: "could not tell" is never "joinable"."""
    if netver != UT2003_NETVER:
        what = "UT2004" if netver == 128 else "not UT2003"
        return (f"net version {netver} ({what}): the staged UT2003 client "
                f"(net version {UT2003_NETVER}) cannot join it")
    if build != UT2003_CLIENT_BUILD:
        return (f"ServerVersion {build or '?'}: the staged UT2003 client is "
                f"build {UT2003_CLIENT_BUILD}")
    return None


def probe_ut2003(port, timeout=DEFAULT_TIMEOUT, host=None):
    r"""The fleet's UT2003 server -- UE2 native query on game port + 1.

    Not GameSpy `\status\`: that responder (game + 10) exists only when the
    server uplinks to GameSpy, and this one is a LAN server that does not.
    The native query is also what the client's browser and LAN tab speak.

    `players` in the info reply COUNTS BOTS (six bots on an empty server
    read 6/12). That is this module's convention too (`players` is everyone,
    `bots` the subset -- collect() derives humans as the difference), so the
    probe asks for the player list as well, where bots do not appear, and
    reports bots = info count - listed players.
    """
    infos, rtt = _ue2_ask(port, 0, timeout, host)
    info = parse_ue2_info(infos[0]) if infos else None
    if not info:
        return None
    rules_raw, _ = _ue2_ask(port, 1, timeout, host)
    rules = {}
    for d in rules_raw:
        rules.update(parse_ue2_rules(d))
    plist_raw, _ = _ue2_ask(port, 2, min(timeout, 1.0), host)
    humans = sum(len(parse_ue2_players(d)) for d in plist_raw)
    total = max(0, info["players"])
    out = {"name": info["name"], "map": info["map"], "rtt_ms": rtt,
           "players": total, "bots": max(0, total - humans),
           "max_players": info["max_players"],
           "version": rules.get("serverversion") or None}
    problem = ut2003_join_problem(info["netver"], out["version"])
    if problem:
        out["problem"] = problem
    return out


def probe_idtech4(port, timeout=DEFAULT_TIMEOUT, host=None):
    r"""DOOM 3 -- id Tech 4 connectionless `getInfo`.

    id Tech 4 answers NEITHER `getstatus` NOR `\status\`. Its out-of-band
    messages are `short 0xFFFF`, a NUL-terminated command, then a long, so
    every probe in this module except this one reports a healthy DOOM 3 server
    as down.

    The reply is `\xff\xff` + "infoResponse\0" + the echoed CHALLENGE (4 bytes)
    + the PROTOCOL (4 bytes) + NUL-separated key/value pairs. Those eight raw
    bytes contain NULs, so the pairs start at offset 23 -- splitting from zero
    puts every value against the wrong key. The challenge is checked so a
    stray datagram cannot be read as an answer.

    DOOM 3 multiplayer has no bots, so the count is always human.

    THE PLAYER LIST IS PARSED, and that is not a nicety. Without it both DOOM 3
    rows showed `-` for players, so a client the server never released was
    invisible: on 2026-12-24 the co-op server had been advertising `client 0,
    ping 0, name "Player"` for twelve hours after that session ended -- one of
    four slots gone, with `si_idleServer 1` next to it, and nothing on the
    board or in the watchdog could see it.

    The dict is terminated by an empty key AND an empty value (two NULs), not
    one, and the player list follows it: per client a byte clientNum, a short
    ping, an int rate and a NUL-terminated name, ending at clientNum == 32
    (MAX_ASYNC_CLIENTS), then the four-byte OS mask. Reading one NUL as the
    terminator lands the cursor inside the first client's ping and the name
    comes out as rubbish.
    """
    challenge = int.from_bytes(os.urandom(4), "little", signed=True)
    query = struct.pack("<H", 0xFFFF) + b"getInfo\x00" + struct.pack("<i", challenge)
    data, rtt = _ask(port, query, timeout, host)
    if not data or not data.startswith(b"\xff\xffinfoResponse\x00"):
        return None
    if len(data) < 23 or struct.unpack("<i", data[15:19])[0] != challenge:
        return None
    kv, i = _idtech4_dict(data, 23)
    if "si_name" not in kv:
        return None
    out = {"name": kv["si_name"], "map": kv.get("si_map", "?"), "rtt_ms": rtt}
    try:
        out["max_players"] = int(kv.get("si_maxPlayers", "0"))
    except ValueError:
        pass
    players = _idtech4_players(data, i)
    if players is not None:
        out["players"] = len(players)
        out["bots"] = 0             # DOOM 3 has no bots
        out["player_list"] = players
        idle = kv.get("si_idleServer", "")
        stuck = [p for p in players if p["ping"] == 0]
        if idle == "1" and stuck:
            # Reported, NOT restarted: the watchdog leaves a `problem` row
            # alone, which is right here -- it must never bounce a server
            # somebody is playing on. Freeing the slot is a restart of the
            # unit; see scripts/game-servers/doom3-coop/README.md.
            out["problem"] = (
                "%d of %s client slot(s) held by a client the server never "
                "released (%s, ping 0) while si_idleServer=1"
                % (len(stuck), kv.get("si_maxPlayers", "?"),
                   ", ".join(p["name"] or "?" for p in stuck)))
    return out


def _idtech4_dict(data, i):
    """id Tech 4 key/value dict -> (dict, offset just past its terminator).

    Terminated by an empty key AND an empty value, i.e. two NULs. Returns the
    offset of the player list that follows.
    """
    kv = {}
    while i < len(data):
        e = data.find(b"\x00", i)
        if e < 0:
            return kv, len(data)
        k = data[i:e].decode("latin-1", "replace")
        i = e + 1
        e = data.find(b"\x00", i)
        if e < 0:
            return kv, len(data)
        v = data[i:e].decode("latin-1", "replace")
        i = e + 1
        if not k:
            return kv, i            # empty key + its empty value: dict ends
        kv[k] = v
    return kv, i


_IDTECH4_END_OF_PLAYERS = 32        # MAX_ASYNC_CLIENTS


def _idtech4_players(data, i):
    """The player list after the dict: clientNum, ping, rate, name per client.

    None when the list is absent or malformed - which must NOT read as zero
    players, or a probe that stopped understanding the reply would quietly
    report every server as empty.
    """
    players = []
    while i < len(data):
        cn = data[i]
        if cn == _IDTECH4_END_OF_PLAYERS:
            return players
        if i + 7 > len(data):
            return None
        ping, rate = struct.unpack_from("<HI", data, i + 1)
        e = data.find(b"\x00", i + 7)
        if e < 0:
            return None
        players.append({"num": cn, "ping": ping, "rate": rate,
                        "name": data[i + 7:e].decode("latin-1", "replace")})
        i = e + 1
        if len(players) > _IDTECH4_END_OF_PLAYERS:
            return None
    return None


# Torque request -> expected response type. Tribes 2 answers a ping (0x0E) with
# 0x10 and an info request (0x12) with 0x14, echoing the four key bytes back.
_T2_PING = 0x0E
_T2_PING_REPLY = 0x10


def probe_t2(port, timeout=4.0, host=None):
    """Tribes 2 speaks the Torque binary query. Liveness only, and that is not
    laziness: under TribesNext the info response body is **encrypted**, so the
    player count and map simply are not readable from off the box. (Verified
    by hand: 0x12 returns a well-formed 0x14 whose payload is ciphertext.)

    What we can do is make the liveness answer trustworthy. The reply echoes
    the request's four key bytes, so a random key proves the packet is an
    answer to OUR query rather than any UDP traffic that happened to arrive —
    which is all "did some bytes come back" ever established.
    """
    key = os.urandom(4)
    data, rtt = _ask(port, bytes([_T2_PING, 0]) + key, timeout, host)
    if not data or len(data) < 6:
        return None
    if data[0] != _T2_PING_REPLY or data[2:6] != key:
        return None
    return {"name": "Tribes 2", "map": None, "rtt_ms": rtt}


# NetQuake / Hexen II speak neither `getstatus` nor `status`: they answer the
# Quake CONTROL protocol on the game port, and ignore the other two in silence.
# That silence is the whole hazard -- probed the Quake III way, a perfectly
# healthy Quake 1 or Hexen II host reads as DOWN.
_NQ_CTL_FLAG = 0x80000000
_NQ_CCREQ_SERVER_INFO = 0x02
_NQ_CCREP_SERVER_INFO = 0x83
_NQ_NET_PROTOCOL_VERSION = 3


def probe_nq(port, timeout=DEFAULT_TIMEOUT, host=None, game=b"QUAKE"):
    r"""NetQuake control query — Quake 1 (26000) and Hexen II (26900).

    Request:  [0x80 | len : u32 big-endian][0x02]["QUAKE"\0][protocol byte]
    Reply:    [0x80 | len][0x83][address\0][hostname\0][level\0][cur][max][proto]

    `game` is NOT decoration: a Hexen II host answers only to b"HEXENII" and
    drops b"QUAKE" without a word, so the wrong string here is indistinguishable
    from a dead box.

    The reply carries the server's own player count, so nothing is counted by
    hand and there is no ping-0 bot heuristic to get wrong -- neither engine
    has bots.
    """
    body = bytes([_NQ_CCREQ_SERVER_INFO]) + game + b"\x00" + bytes([_NQ_NET_PROTOCOL_VERSION])
    packet = struct.pack(">I", _NQ_CTL_FLAG | (len(body) + 4)) + body
    data, rtt = _ask(port, packet, timeout, host)
    if not data or len(data) < 6 or data[4] != _NQ_CCREP_SERVER_INFO:
        return None
    rest = data[5:]
    fields = rest.split(b"\x00", 3)
    if len(fields) < 4:
        return None
    _address, name, level, tail = fields
    out = {
        "name": name.decode("latin-1", "replace"),
        "map": level.decode("latin-1", "replace"),
        "bots": 0,
        "rtt_ms": rtt,
    }
    if len(tail) >= 2:
        out["players"] = tail[0]
        out["max_players"] = tail[1]
    return out


def probe_hexen2(port, timeout=DEFAULT_TIMEOUT, host=None):
    """Hexen II: the same control protocol, with the game string it answers to."""
    return probe_nq(port, timeout, host, game=b"HEXENII")


def probe_sof2(port, timeout=DEFAULT_TIMEOUT, host=None):
    r"""Soldier of Fortune II — Quake III `getstatus`, with one difference that
    matters: its player lines carry THREE numbers before the name, not two
    (`0 5 0 "B240"`), so the shared `<score> <ping> "<name>"` bot heuristic does
    not apply and must not be allowed to guess. SoF2 multiplayer ships no bots
    at all, so the honest answer is a hard zero rather than a parse.
    """
    out = probe_q3(port, timeout, host)
    if out is not None:
        out["bots"] = 0
    return out

# --------------------------------------------------------------------------
# The two Wine-hosted servers (Descent 3, Far Cry).  Both are Windows binaries
# run on this host under Wine in a container - see ~/descent3-server/_run and
# ~/farcry-server/_run - because neither game ever shipped a Linux server.
# --------------------------------------------------------------------------

def probe_d3(port, timeout=DEFAULT_TIMEOUT, host=None):
    """Descent 3 - TCP connect to the game port.

    D3 answers no text query we know, but it LISTENS on TCP 2092 as well as
    UDP, and only while a mission is actually loaded: the dedicated server
    binds the socket after `Mission '<x>.mn3' loaded successfully`.  So an
    accepted TCP connection separates "hosting" from "process alive but not
    serving", which is the distinction this module exists for.
    """
    sock = socket.socket()
    sock.settimeout(timeout)
    started = time.monotonic()
    try:
        sock.connect((host or HOST, port))
        return {"name": "Descent 3", "map": None,
                "rtt_ms": round((time.monotonic() - started) * 1000, 1)}
    except Exception:
        return None
    finally:
        sock.close()


def probe_udp_bound(port, timeout=DEFAULT_TIMEOUT, host=None, label="Far Cry"):
    """LOCAL-ONLY liveness: is anything bound to this UDP port on this host?

    Far Cry's LAN discovery packet is proprietary and undocumented, and the
    server answers nothing we can spell - `\\status\\` and a bare NUL both time
    out (measured 2026-08-31).  Rather than invent a probe that can only ever
    say "no reply", this checks the post-condition that actually distinguishes
    the failure we hit: FarCry_WinSV.exe binds UDP 49001 **only once a map is
    loaded**, so an unbound port is exactly the "console is up, nothing is
    hosting" state, and a bound one is a real server.

    It is honest about its limit: it can only be run ON the server host, so it
    returns None (reported as no reply) from anywhere else rather than
    pretending to know.

    `label` is the name to report, because this is now shared: Halo 2 is in
    the same position (2026-12-24).  Its server answers NOTHING on any port -
    GameSpy 1 and 2, a Q3 getinfo and a bare NUL were all sent to 2000, 2001,
    2002 and 23056 and every one timed out - because Halo 2 discovery is its
    own broadcast and Project Cartographer lists servers through its master
    API, not a query packet.  So a bound 23056 is the post-condition there too.
    It cannot report a player count, which is `None` and renders as "-", never
    as 0: claiming 0 players is a claim, and this probe has no way to make it.
    """
    if host not in (None, HOST, "127.0.0.1", "localhost"):
        return None
    try:
        out = subprocess.run(["ss", "-lnuH"], capture_output=True, text=True,
                             timeout=timeout).stdout
    except Exception:
        return None
    if re.search(r"[:\s]%d\s" % port, out):
        return {"name": label, "map": None, "rtt_ms": None}
    return None


def probe_halo2(port, timeout=DEFAULT_TIMEOUT, host=None):
    """Halo 2 Vista + Project Cartographer: see probe_udp_bound's note."""
    return probe_udp_bound(port, timeout, host, label="Halo 2 Vista")


# --------------------------------------------------------------------------
# Carmageddon 2 - a peer-hosted IPX game, tunnelled by IPXWrapper (UDP 54792)
# --------------------------------------------------------------------------

C2_STATE = os.environ.get("RETRO_C2_STATE",
                          os.path.expanduser("~voidsstr/carmageddon2-server/_run/state.json"))
# The LAN address IPXWrapper speaks from. NOT `HOST`: the watchdog runs with
# RETRO_GAMESERVER_HOST=127.0.0.1, and 127.0.0.1 has no NIC to broadcast on
# and is never the source of the reply - the first watchdog pass read this
# server as mute and restarted a healthy lobby (2026-10-01 11:44).
C2_HOST_IP = os.environ.get("RETRO_C2_HOST_IP", "192.168.1.132")
C2_IPX_SOCKET = 0x2FFE      # the IPX socket Carma2 binds (IPXWrapper log: /12286)


_LOOPBACK = ("127.0.0.1", "localhost")


def _lan_bind_ip():
    """The address a LAN-only server (srcds) binds: the same rule as
    scripts/game-servers/css/run-css-server.sh - the fleet IP when this host
    holds it, else the source address of the route to the gateway."""
    try:
        out = subprocess.run(["ip", "-4", "-o", "addr", "show"],
                             capture_output=True, text=True, timeout=3).stdout
        held = {f.split("/")[0] for line in out.splitlines()
                for f in line.split()[3:4]}
        if C2_HOST_IP in held:
            return C2_HOST_IP
        out = subprocess.run(["ip", "-4", "route", "get", "192.168.1.1"],
                             capture_output=True, text=True, timeout=3).stdout
        parts = out.split()
        if "src" in parts:
            return parts[parts.index("src") + 1]
    except Exception:
        pass
    return None


def _iface_of(ip):
    """(interface, broadcast address) of the NIC that carries `ip`, or None."""
    try:
        out = subprocess.run(["ip", "-o", "-4", "addr", "show"], capture_output=True,
                             text=True, timeout=3).stdout
    except Exception:
        return None
    for line in out.splitlines():
        f = line.split()
        if len(f) >= 4 and f[3].split("/")[0] == ip:
            brd = f[f.index("brd") + 1] if "brd" in f else None
            return f[1], brd
    return None


def carma2_query_packet(node=b"\x02\x00\x00\x00\x00\x01"):
    """An IPXWrapper datagram carrying Carmageddon 2's "who is hosting?".

    IPXWrapper 0.4.0 frames each IPX packet as ptype, dest net/node/socket,
    src net/node/socket, a 16-bit data length, then the data - all big-endian
    (src/ipxwrapper.h `struct ipx_packet`). The data is the game's own join
    broadcast, read out of Carma2_SW.exe: sprintf("XXXX%s%0.1d", "CAR2MSG", 1).
    A host answers with ...CAR2MSG2 - and ONLY while it is hosting: the reply
    is gated on the game's net mode (0x685e60 == 2), so an answer means a
    lobby a fleet box can join, not merely a live process.
    """
    data = b"XXXXCAR2MSG1\x00"
    return struct.pack(">B4s6sH4s6sHH", 0, b"\0\0\0\1", b"\xff" * 6, C2_IPX_SOCKET,
                       b"\0\0\0\1", node, C2_IPX_SOCKET, len(data)) + data


def probe_carma2(port, timeout=DEFAULT_TIMEOUT, host=None):
    """Carmageddon 2 LAN host: the game's own discovery handshake.

    There is no query port - discovery is an IPX BROADCAST, tunnelled by
    IPXWrapper as UDP to the subnet broadcast address on 54792 - and the host
    instance's socket is pinned to the wired NIC with SO_BINDTODEVICE (see
    scripts/game-servers/carmageddon2/bindiface.c). A unicast to our own
    address arrives on `lo` and is dropped by that pin, so the probe does what
    a fleet box does: broadcasts out of the same NIC and waits for the
    CAR2MSG2 reply. Only a reply FROM this host counts; a fleet box that
    happens to be hosting answers too and is ignored.

    LOCAL-ONLY, like probe_udp_bound: from anywhere else it returns None.
    The lobby's player count comes from the driver's own state.json, which
    reads the frame - the protocol reply carries no count.
    """
    if host not in (None, HOST, C2_HOST_IP, "127.0.0.1", "localhost"):
        return None
    nic = _iface_of(C2_HOST_IP)
    if not nic or not nic[1]:
        return None
    iface, brd = nic
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    started = time.monotonic()
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, iface.encode() + b"\0")
        sock.bind(("", 0))
        sock.sendto(carma2_query_packet(), (brd, port))
        deadline = started + timeout
        while time.monotonic() < deadline:
            sock.settimeout(max(0.05, deadline - time.monotonic()))
            data, addr = sock.recvfrom(2048)
            if addr[0] == C2_HOST_IP and data[27:39] == b"XXXXCAR2MSG2":
                out = {"name": "Carmageddon 2 LAN host", "map": None,
                       "rtt_ms": round((time.monotonic() - started) * 1000, 1)}
                try:
                    st = json.load(open(C2_STATE))
                    if time.time() - st.get("updated", 0) < 60:
                        out["map"] = st.get("state")
                        if st.get("state") == "lobby" and st.get("players"):
                            out["players"] = max(0, st["players"] - 1)   # not the host's own car
                except Exception:
                    pass
                return out
    except Exception:
        return None
    finally:
        sock.close()
    return None


def probe_halo(port, timeout=DEFAULT_TIMEOUT, host=None):
    """Halo PC / Halo CE: GameSpy 2 query on the GAME port (2302).

    \xFE\xFD\x00 + a 4-byte id + \xFF\xFF\xFF asks for the server, player
    and team blocks; the reply echoes the id and then NUL-separated key/value
    pairs, ending at an empty key. Halo has no bots: the campaign AI on the
    Coop Evolved maps is not a player, so `numplayers` is people.
    """
    data, rtt = _ask(port, b"\xfe\xfd\x00\x52\x45\x54\x52\xff\xff\xff",
                     timeout, host)
    if not data or len(data) < 6 or data[0:1] != b"\x00":
        return None
    f = data[5:].split(b"\x00")
    kv = {}
    for i in range(0, len(f) - 1, 2):
        if not f[i]:
            break
        kv[f[i].decode("latin-1")] = f[i + 1].decode("latin-1", "replace")
    if "hostname" not in kv:
        return None
    out = {"name": kv["hostname"], "map": kv.get("mapname", "?"), "rtt_ms": rtt,
           "version": kv.get("gamever")}
    for src, dst in (("numplayers", "players"), ("maxplayers", "max_players")):
        try:
            out[dst] = int(kv[src])
        except (KeyError, ValueError):
            pass
    if "players" in out:
        out["humans"], out["bots"] = out["players"], 0
    return out


PROBES = {
    "a2s": probe_a2s,
    "q3": probe_q3,
    "q2": probe_q2,
    "qw": probe_qw,
    "ut": probe_ut,
    "unreal227": probe_unreal227,
    "unreal226": probe_unreal226,
    "ut2003": probe_ut2003,
    "idtech4": probe_idtech4,
    "t2": probe_t2,
    "nq": probe_nq,
    "hexen2": probe_hexen2,
    "sof2": probe_sof2,

    "d3": probe_d3,
    "udp_bound": probe_udp_bound,
    "carma2": probe_carma2,
    "halo": probe_halo,
    "halo2": probe_halo2,
}


# --------------------------------------------------------------------------
# the server table
# --------------------------------------------------------------------------
#
# `port` is the QUERY port, which is not always the port players connect to:
# UT's is game+1, and the CS 1.6 units are queried on 27018/27019 while old
# clients browse the a2s proxies on 27015/27016. `join` is what a person types.

SERVERS = [
    {"unit": "cs16-server",        "label": "CS 1.6",          "engine": "goldsrc",
     "probe": "a2s", "port": 27018, "join": 27015},
    {"unit": "cs16-noblood",       "label": "CS 1.6 no-blood", "engine": "goldsrc",
     "probe": "a2s", "port": 27019, "join": 27016},
    # The Specialists: query 27022, join 27017 (a2s-proxy-ts) since 2026-11-23.
    # ReHLDS answered the LAN browser with a challenge the fleet's old GoldSrc
    # clients never echo, so TS was invisible in their LAN tab.
    {"unit": "specialists-server", "label": "Specialists",     "engine": "goldsrc",
     "probe": "a2s", "port": 27022, "join": 27017},
    # Counter-Strike: Source, added 2026-09-01. srcds from Steam app 232330,
    # fetched with SteamCMD +login anonymous - a DEDICATED SERVER needs no CS:S
    # licence, which is why this exists while every copy of CS:S on the share is
    # RevEmu-cracked and unstageable. 27025 because 27015-27021 are taken by the
    # CS 1.6 / HLDM servers and their A2S proxies. Same `a2s` probe as GoldSrc -
    # srcds answers the `A` challenge first, which probe_a2s already echoes back.
    # NO FLEET BOX CAN JOIN THIS: a CS:S client needs Steam, and Valve dropped
    # XP/Vista in 2019 and Win7/8.1 in 2024. It is for a modern client on the LAN.
    {"unit": "css-server",         "label": "CS: Source",      "engine": "source",
     "probe": "a2s", "port": 27025, "join": 27025, "slow_start_sec": 120,
     # srcds binds ONLY the LAN address (run-css-server.sh -ip), never 0.0.0.0,
     # so the watchdog's loopback probe (RETRO_GAMESERVER_HOST=127.0.0.1) never
     # got an answer and restarted a healthy server ~96x/day (11-07..11-30).
     "bind": "lan"},
    # Half-Life Deathmatch. The QUERY port is 27021 and the JOIN port is
    # 27020 (the proxy), same split as the CS units. NOTE the staged
    # HalfLife1 tree CANNOT reach this - it is the WON build, protocol 45,
    # and this is protocol 48. The client that can is the CounterStrike16
    # tree's engine: hl.exe -game valve +connect 192.168.1.132:27020
    {"unit": "hldm-server",        "label": "Half-Life DM",   "engine": "goldsrc",
     "probe": "a2s", "port": 27021, "join": 27020},
    {"unit": "quake3-server",      "label": "Quake III",       "engine": "q3",
     "probe": "q3",  "port": 27961, "join": 27961},
    {"unit": "openarena-server",   "label": "OpenArena",       "engine": "q3",
     "probe": "q3",  "port": 27960, "join": 27960},
    # fs_game missionpack. A baseq3 client cannot join this and a missionpack
    # client cannot join 27961, so it is a separate server and not a map.
    {"unit": "q3ta-server",        "label": "Q3 Team Arena",   "engine": "q3",
     "probe": "q3",  "port": 27962, "join": 27962},
    {"unit": "jka-server",         "label": "Jedi Academy",    "engine": "q3",
     "probe": "q3",  "port": 29070, "join": 29070},
    {"unit": "sof2-server",        "label": "SoF II",          "engine": "q3",
     "probe": "sof2", "port": 20100, "join": 20100},
    # RTCW, added 2026-09-01. ioRTCW 1.51c speaks com_protocol 61 AND
    # com_legacyprotocol 60; 60 is retail 1.41, which is what the staged tree
    # ships, and the getinfo reply advertises 60, so the retail LAN browser
    # lists it. 27963 is not arbitrary: the Q3 engine's LAN scan broadcasts to
    # 27960-27963 ONLY, so a server outside that window never self-announces.
    # RTCW MP shipped no bots - and SINCE 2026-11-13 this server has them
    # anyway, from Omni-Bot 0.93 (the mod `omnibot`, its own waypoint
    # navigation and its own qagame). The q3 probe's ping-0 rule counts them,
    # and the bots' names carry a ^4[BOT]^7 prefix.
    {"unit": "rtcw-server",        "label": "RTCW",            "engine": "q3",
     "probe": "q3",  "port": 27963, "join": 27963},
    # Call of Duty 2 1.0, Wine in Docker. REGISTERED 2026-12-24, long after it
    # was built: the unit was `active` and `disabled`, and absent from this
    # table - so it answered players while being invisible on the board AND
    # would not have come back after a reboot. That is the exact failure this
    # file's header warns about; an unregistered running server is worse than a
    # missing one, because the board reads complete. Plain Q3 getstatus
    # (protocol 115, `sv_hostname`/`mapname`), so the stock q3 probe reads it.
    # No bots: CoD2 1.0 has no bot system.
    {"unit": "cod2-server",        "label": "Call of Duty 2",  "engine": "cod2",
     "probe": "q3", "port": 28960, "join": 28960},
    {"unit": "quake2-server",      "label": "Quake 2",         "engine": "q2",
     "probe": "q2",  "port": 27910, "join": 27910},
    # NetQuake, not QuakeWorld. GLQUAKE.EXE cannot join 27502 and mvdsv cannot
    # serve it -- two protocols, so two servers, and the staged Quake 1 tree is
    # a NetQuake client.
    {"unit": "quake1-server",      "label": "Quake (NetQuake)", "engine": "nq",
     "probe": "nq",  "port": 26000, "join": 26000},
    {"unit": "quakeworld-server",  "label": "QuakeWorld",      "engine": "qw",
     "probe": "qw",  "port": 27502, "join": 27502},
    {"unit": "ut99-server",        "label": "UT99",            "engine": "unreal",
     "probe": "ut",  "port": 7798,  "join": 7797},
    {"unit": "ut2004-server",      "label": "UT2004",          "engine": "ut2k4",
     "probe": "ut",  "port": 7787,  "join": 7777},
    # UT2003 2225: the staged tree's own System\UCC.exe under Wine in Docker
    # (scripts/game-servers/ut2003/), added 2026-10-01. 7757 because a UE2
    # server holds game, game+1 and game+10, and UT2004 already has
    # 7777/7778/7787. Probed with the UE2 NATIVE query on game+1 (no GameSpy
    # responder: it does not uplink), which also reports the net version --
    # 121 is UT2003, 128 is UT2004, and only 121 admits the staged client.
    {"unit": "ut2003-server",      "label": "UT2003",          "engine": "ut2k3",
     "probe": "ut2003", "port": 7758, "join": 7757, "slow_start_sec": 120},
    # Unreal Gold 226: the staged tree's OWN System\UCC.exe under Wine in
    # Docker (scripts/game-servers/unrealgold/), since 2026-09-28. It replaced
    # an OldUnreal 227k Linux server that this row once claimed "the staged
    # 227k client joins" -- there is no 227k client: the staged tree is 226
    # Final, and a 226 client refuses 227 packages ("Package 'UnrealI' version
    # mismatch", measured on .124) even though 227k advertises mingamever 224.
    # So the probe checks the reply's gamever, not just that it answered.
    # 7807/7808 because 7777 is UT2004 and 7797 is UT99.
    {"unit": "unrealgold-server",  "label": "Unreal Gold",     "engine": "unreal",
     "probe": "unreal226", "port": 7808, "join": 7807, "slow_start_sec": 120},
    # Deus Ex. Same `\info\` probe as Unreal Gold and the same +1 query port
    # (7790 -> 7791); probing 7776/7777 times out and reads as "no server".
    {"unit": "deusex-server",      "label": "Deus Ex",         "engine": "unreal",
     "probe": "unreal227", "port": 7791, "join": 7790, "slow_start_sec": 120},
    # DOOM 3. Windows DOOM3DED.exe under Wine, because dhewm3 is not network
    # compatible with retail 1.3/1.3.1 and the fleet's staged client IS retail
    # (1.3.1 since 2026-12-23, protocol 1.41 as 1.3).
    {"unit": "doom3-server",       "label": "DOOM 3",          "engine": "idtech4",
     "probe": "idtech4", "port": 27666, "join": 27666, "slow_start_sec": 120},
    # DOOM 3 co-op: the same 1.3.1 DOOM3DED.exe with fs_game opencoop
    # (OpenCoop 2.0 Alpha + unofficial patch 2.3a), campaign mode oc_doom3,
    # on 27667 beside the deathmatch server. scripts/game-servers/doom3-coop/
    {"unit": "doom3-coop-server",  "label": "DOOM 3 Co-op",    "engine": "idtech4",
     "probe": "idtech4", "port": 27667, "join": 27667, "slow_start_sec": 120},
    # Serious Sam speaks GameSpy on game port + 1 and names the level
    # `mapname`, which probe_ut already falls back to. TSE is on 25610 rather
    # than 25601 because Serious Engine opens the port AND port+1.
    {"unit": "ssam-tfe-server",    "label": "Serious Sam TFE",  "engine": "serioussam",
     "probe": "ut",  "port": 25601, "join": 25600, "slow_start_sec": 120},
    {"unit": "ssam-tse-server",    "label": "Serious Sam TSE",  "engine": "serioussam",
     "probe": "ut",  "port": 25611, "join": 25610, "slow_start_sec": 120},
    # Shogo. ShogoSrv 2.2 speaks GameSpy on the GAME PORT ITSELF, not port + 1
    # like the UT family and Serious Sam -- probing 27889 times out.
    # 180s, and it is not padding: ShogoSrv's four-page wizard has to be
    # driven with xdotool on every start (see scripts/game-servers/shogo/),
    # which takes about 70 seconds before the port is even bound.
    {"unit": "shogo-server",       "label": "Shogo",           "engine": "lithtech",
     "probe": "ut",  "port": 27888, "join": 27888, "slow_start_sec": 180},
    # Carmageddon 2 has NO dedicated server: multiplayer is peer-hosted, so
    # this is the game itself (Carma2_SW.exe, software renderer) under Wine in
    # Docker, driven into HOST -> the "LOADING STATUS" lobby by host.py on
    # every start, and tunnelled over UDP 54792 by the tree's own IPXWrapper.
    # The probe is the game's own join broadcast (CAR2MSG1 -> CAR2MSG2); see
    # scripts/game-servers/carmageddon2/. Clients find it by broadcast, so
    # "join" is the IPXWrapper port, not something anyone types.
    {"unit": "carmageddon2-server", "label": "Carmageddon 2",  "engine": "ipxwrapper",
     "probe": "carma2", "port": 54792, "join": 54792, "slow_start_sec": 180},
    # Halo Custom Edition 1.0.10 + Coop Evolved (2026-11-13): SAPP's
    # haloceded.exe under Wine in Docker, with the Mimic + Coop Evolved Lua
    # scripts that sync the campaign AI. GameSpy 2 on the game port.
    # scripts/game-servers/haloce/.
    {"unit": "haloce-coop-server", "label": "Halo CE Co-op",  "engine": "halo",
     "probe": "halo", "port": 2302, "join": 2302, "slow_start_sec": 120},
    # The same haloceded.exe build on the 19 STOCK multiplayer maps
    # (2026-12-15), from its own tree and Wine prefix.  Its port is 2304, not
    # 2303, because every haloceded.exe ALSO binds UDP 2303, whatever its
    # -port is, and has no switch to move it (its only switches are -port
    # -cpu -checkfpu -exec -path).  Measured 2026-12-16 with `ss -lun
    # --cgroup`, which names the container that opened each socket: the
    # co-op server holds 2302 + 2303, this one 2304 + 2303, and nothing
    # holds 2305.  Started on -port 2303 it came up, loaded the map and then
    # answered no query at all, and nothing logged a bind failure - it looked
    # exactly like a server that had failed to start.  So no Halo server may
    # use -port 2303; the two live servers share 2303 and each answers on its
    # own game port.  scripts/game-servers/haloce-mp/.
    {"unit": "haloce-mp-server",   "label": "Halo CE MP",     "engine": "halo",
     "probe": "halo", "port": 2304, "join": 2304, "slow_start_sec": 120},
    # Halo PC RETAIL, added 2026-12-24: Gearbox/Microsoft's own haloded.exe
    # 1.0.10 under Wine in Docker (scripts/game-servers/halo/). It exists
    # because a RETAIL client cannot join either Custom Edition server above -
    # it is refused with "Connection rejected: Your client is newer than the
    # server", the two builds speaking different network protocol versions -
    # so the staged `Halo` title had nothing on this LAN to play on.
    # 2306, because 2302+2303 (co-op), 2304+2303 (MP) and now 2306+2303 are
    # taken: EVERY Halo server also binds 2303 whatever its -port, and the
    # three of them share it. Join: halo.exe -connect 192.168.1.132:2306.
    # No bots - Halo has no server-side bot system of any kind.
    {"unit": "halo-server",        "label": "Halo (retail)",  "engine": "halo",
     "probe": "halo", "port": 2306, "join": 2306, "slow_start_sec": 120},
    # Halo 2 VISTA, added 2026-12-24: Microsoft's own h2server.exe at the
    # October 2007 update build (1.00.00.11122) plus Project Cartographer's
    # xlive.dll, under Wine in Docker. The retail 11081 server the disc ships
    # CANNOT be used - Cartographer reads the host's version resource and
    # exits on anything but 11122 - and without Cartographer, Games for
    # Windows - LIVE never initialises under Wine, which h2server reports as
    # the misleading "Another instance of the game or the server is already
    # running."  Queried by port binding only: it answers no query packet at
    # all (scripts/game-servers/halo2/README.md).  No bots and no co-op -
    # Halo 2 Vista is multiplayer only.  Port 23056 is Halo 2's own; it also
    # holds Cartographer's base_port 2000 and the nine after it.
    {"unit": "halo2-server",       "label": "Halo 2 Vista",   "engine": "halo2",
     "probe": "halo2", "port": 23056, "join": 23056, "slow_start_sec": 240},
    # Battlefield 1942 v1.61 (2026-12-19): EA's own BF1942_w32ded.exe from the
    # staged tree under Wine in Docker. Game traffic is UDP 14567; the GameSpy
    # `\status\` reply comes from the LAN browse port 22000, so that is what
    # is probed. It needs a pty (script(1)) or it stops at a "couldn't change
    # console flags" dialog with both ports bound and nothing answering.
    # scripts/game-servers/bf1942/.
    {"unit": "bf1942-server",      "label": "Battlefield 1942", "engine": "bf1942",
     "probe": "ut",  "port": 22000, "join": 14567, "slow_start_sec": 120},
    # Docker, not systemd: Tribes 2 needs a 2001 userland. See docker_states().
    {"unit": "tribes2-server",     "label": "Tribes 2",        "engine": "t2",
     "probe": "t2",  "port": 28000, "join": 28000, "manager": "docker"},
    # Wine in Docker, not systemd-only: these two are Windows dedicated servers
    # with no Linux build, run on this host inside retro-wine:bookworm. The
    # UNIT is still systemd --user, so `manager` stays default; only the probe
    # is unusual.
    {"unit": "descent3-server",    "label": "Descent 3",       "engine": "d3",
     "probe": "d3",  "port": 2092,  "join": 2092},
    {"unit": "farcry-server",      "label": "Far Cry",         "engine": "farcry",
     "probe": "udp_bound", "port": 49001, "join": 49001},
]

# The a2s proxies are what make the CS servers visible in a 2003 LAN browser.
# They are not game servers, so they get their own short list rather than
# padding the fleet's up/total with things nobody joins directly.
PROXIES = [
    {"unit": "a2s-proxy-cs16",        "label": "a2s 27015", "port": 27015},
    {"unit": "a2s-proxy-cs16-public", "label": "a2s 27016", "port": 27016},
    {"unit": "a2s-proxy-hldm",        "label": "a2s 27020", "port": 27020},
    {"unit": "a2s-proxy-ts",          "label": "a2s 27017", "port": 27017},
]


# --------------------------------------------------------------------------
# systemd --user, from wherever we happen to be running
# --------------------------------------------------------------------------

def _user_systemctl_prefix():
    """Argv prefix that reaches the game servers' `systemd --user` manager.

    The watchdog runs as the owning user, so a bare `systemctl --user` works.
    The dashboard collector runs as root, where `--user` means root's own
    manager -- which has none of these units and would report every server
    "not installed". Root therefore goes in through the user's runtime dir.
    """
    try:
        import pwd
        uid = pwd.getpwnam(UNIT_USER).pw_uid
    except Exception:
        uid = None
    if os.geteuid() != 0 or uid is None or uid == os.geteuid():
        return ["systemctl", "--user"]
    return [
        "setpriv", "--reuid", str(uid), "--regid", str(uid), "--clear-groups",
        "env", f"XDG_RUNTIME_DIR=/run/user/{uid}",
        "systemctl", "--user",
    ]


_UNIT_PROPS = ("ActiveState", "SubState", "LoadState", "Result",
               "NRestarts", "ExecMainStartTimestampMonotonic")


def unit_states(units, timeout=8):
    """One `systemctl show` for every unit, because a subprocess per server is
    ten forks every cycle for data that arrives in a single call."""
    out = {u: {"state": "unknown"} for u in units}
    if not units:
        return out
    cmd = _user_systemctl_prefix() + ["show", "--no-pager",
                                      "-p", ",".join(_UNIT_PROPS)]
    cmd += [f"{u}.service" for u in units]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except Exception:
        return out
    blocks = [b for b in res.stdout.split("\n\n") if b.strip()]
    now_mono = _monotonic_usec()
    for unit, block in zip(units, blocks):
        props = {}
        for line in block.splitlines():
            if "=" in line:
                key, val = line.split("=", 1)
                props[key] = val
        # LoadState=not-found is "we never installed this", which must not read
        # as a crashed server -- see the module docstring.
        if props.get("LoadState") == "not-found":
            rec = {"state": "absent"}
        else:
            rec = {
                "state": props.get("ActiveState") or "unknown",
                "sub": props.get("SubState") or None,
                "result": props.get("Result") or None,
            }
            try:
                rec["restarts"] = int(props.get("NRestarts") or 0)
            except ValueError:
                pass
            try:
                started = int(props.get("ExecMainStartTimestampMonotonic") or 0)
                if started and now_mono:
                    rec["uptime_sec"] = max(0, (now_mono - started) // 1_000_000)
            except ValueError:
                pass
        out[unit] = rec
    return out


def _monotonic_usec():
    try:
        with open("/proc/uptime") as fh:
            return int(float(fh.read().split()[0]) * 1_000_000)
    except Exception:
        return 0


# --------------------------------------------------------------------------
# docker — the fleet's second process manager
# --------------------------------------------------------------------------
#
# Tribes 2 runs in a container, not a systemd unit, because it needs a 2001
# userland. Looking it up with `systemctl show` returns `not-found`, which this
# module reports as "never installed here" -- so a running game server was
# being left off the wall entirely, and an outage on it would have been
# invisible. A server's manager is therefore declared, not assumed.

_DOCKER_STATE = {
    "running": "active",
    "restarting": "activating",
    "paused": "inactive",
    "created": "inactive",
    "exited": "failed",
    "dead": "failed",
}


def docker_states(names, timeout=8):
    """`docker inspect` for a batch of containers, in systemd's vocabulary."""
    out = {n: {"state": "unknown"} for n in names}
    if not names:
        return out
    fmt = "{{.Name}}\t{{.State.Status}}\t{{.State.StartedAt}}\t{{.RestartCount}}"
    try:
        res = subprocess.run(["docker", "inspect", "--format", fmt] + list(names),
                             capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        # No docker at all. That is not "the container is missing" -- it is
        # "we could not look", and the two must not render the same.
        return {n: {"state": "unknown", "error": "docker not installed"}
                for n in names}
    except Exception:
        return out

    seen = set()
    for line in res.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) < 4:
            continue
        name = parts[0].lstrip("/")
        seen.add(name)
        rec = {"state": _DOCKER_STATE.get(parts[1], "unknown"), "sub": parts[1]}
        try:
            rec["restarts"] = int(parts[3])
        except ValueError:
            pass
        started = _parse_docker_time(parts[2])
        if started:
            rec["uptime_sec"] = max(0, int(time.time() - started))
        out[name] = rec

    # `docker inspect` fails per-name on stderr; anything it did not describe
    # and did not error on is genuinely absent.
    for name in names:
        if name not in seen and out[name]["state"] == "unknown":
            out[name] = {"state": "absent"}
    return out


def _parse_docker_time(text):
    """RFC3339 with nanoseconds, which datetime cannot parse before 3.11."""
    try:
        import datetime
        cleaned = re.sub(r"\.(\d{6})\d*", r".\1", (text or "").strip())
        cleaned = cleaned.replace("Z", "+00:00")
        return datetime.datetime.fromisoformat(cleaned).timestamp()
    except Exception:
        return None


def restart_container(name, timeout=60):
    try:
        res = subprocess.run(["docker", "restart", name],
                             capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, "restart timed out"
    except Exception as exc:
        return False, str(exc)
    if res.returncode == 0:
        return True, "restarted"
    return False, (res.stderr or res.stdout or "").strip()[:200] or "restart failed"


def restart_unit(unit, timeout=30):
    """Restart one game server. Returns (ok, message)."""
    cmd = _user_systemctl_prefix() + ["restart", f"{unit}.service"]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, "restart timed out"
    except Exception as exc:
        return False, str(exc)
    if res.returncode == 0:
        return True, "restarted"
    return False, (res.stderr or res.stdout or "").strip()[:200] or "restart failed"


def restart(spec):
    """Restart one server through whichever manager owns it."""
    if spec.get("manager") == "docker":
        return restart_container(spec["unit"])
    return restart_unit(spec["unit"])


def _all_states(specs):
    """Unit states for a mixed list, one call per manager rather than per row."""
    states = {}
    systemd = [s["unit"] for s in specs if s.get("manager", "systemd") == "systemd"]
    docker = [s["unit"] for s in specs if s.get("manager") == "docker"]
    if systemd:
        states.update(unit_states(systemd))
    if docker:
        states.update(docker_states(docker))
    return states


# --------------------------------------------------------------------------
# assembly
# --------------------------------------------------------------------------

def collect(servers=None, proxies=None, timeout=DEFAULT_TIMEOUT, host=None):
    """Probe every server and read every unit state. No side effects."""
    servers = SERVERS if servers is None else servers
    proxies = PROXIES if proxies is None else proxies

    states = _all_states(list(servers) + list(proxies))

    rows = []
    for spec in servers:
        unit = states.get(spec["unit"], {})
        rec = {
            "unit": spec["unit"],
            "label": spec["label"],
            "engine": spec["engine"],
            "manager": spec.get("manager", "systemd"),
            "port": spec.get("join", spec["port"]),
            "query_port": spec["port"],
            "unit_state": unit.get("state", "unknown"),
            "unit_sub": unit.get("sub"),
            "restarts": unit.get("restarts"),
            "uptime_sec": unit.get("uptime_sec"),
            # How long this server legitimately takes to start ANSWERING, as
            # opposed to being `active`. A Wine-in-docker server has to boot a
            # wineprefix, load a level and open its socket, and Shogo has a
            # four-page wizard driven with xdotool first. Without this the
            # watchdog reads a normal cold start as a wedge and restarts a
            # server that was about to come up -- which then takes just as
            # long again.
            "slow_start_sec": spec.get("slow_start_sec", 0),
            "up": False,
            "players": None,
            "max_players": None,
            "bots": None,
            "map": None,
            "name": None,
            "ping_ms": None,
            # What the server says it IS (a UE1 `gamever`), when the probe can
            # read one -- and, if the answer rules out the fleet's clients,
            # why. An answering server with a `problem` is not up: the fleet
            # cannot use it. See probe_unreal226.
            "version": None,
            "problem": None,
        }
        # Not installed is not a fault, and probing a port nothing listens on
        # just spends the timeout.
        # `absent` = never installed here. `unknown` = we could not ask the
        # manager (no docker binary, daemon down). Neither is a game-server
        # fault, and neither may be counted as one.
        if unit.get("state") in ("absent", "unknown"):
            rec["installed"] = False
            rec["unavailable"] = unit.get("error") or (
                "manager unreachable" if unit.get("state") == "unknown" else None)
            rows.append(rec)
            continue
        rec["installed"] = True
        probe_host = host
        if spec.get("bind") == "lan" and (host or HOST) in _LOOPBACK:
            probe_host = _lan_bind_ip() or host
        try:
            info = PROBES[spec["probe"]](spec["port"], timeout, probe_host)
        except Exception:
            info = None
        if info:
            rec.update({
                "up": not info.get("problem"),
                "version": info.get("version"),
                "problem": info.get("problem"),
                "name": info.get("name"),
                "map": info.get("map"),
                "players": info.get("players"),
                "max_players": info.get("max_players"),
                "bots": info.get("bots"),
                "ping_ms": info.get("rtt_ms"),
            })
        rows.append(rec)

    prox = []
    for spec in proxies:
        unit = states.get(spec["unit"], {})
        info = None
        if unit.get("state") != "absent":
            try:
                info = probe_a2s(spec["port"], timeout, host)
            except Exception:
                info = None
        prox.append({
            "unit": spec["unit"],
            "label": spec["label"],
            "port": spec["port"],
            "unit_state": unit.get("state", "unknown"),
            "installed": unit.get("state") != "absent",
            "up": bool(info),
        })

    installed = [r for r in rows if r.get("installed")]
    return {
        "ts": time.time(),
        "host": host or HOST,
        "servers": rows,
        "proxies": prox,
        "up": sum(1 for r in installed if r["up"]),
        "total": len(installed),
        "players": sum(r["players"] or 0 for r in installed),
        "bots": sum(r["bots"] or 0 for r in installed),
        # Humans, as far as we can tell them apart: GoldSrc reports bots inside
        # `players`, so subtracting them is the only honest "someone is here".
        "humans": sum(max(0, (r["players"] or 0) - (r["bots"] or 0))
                      for r in installed),
        "down": [r["unit"] for r in installed if not r["up"]],
    }


def main():
    as_json = "--json" in sys.argv
    snap = collect()
    if as_json:
        json.dump(snap, sys.stdout, indent=2)
        sys.stdout.write("\n")
        return 0
    print(f"Fleet game servers on {snap['host']}   "
          f"{snap['up']}/{snap['total']} up · {snap['players']} players "
          f"({snap['humans']} human)\n")
    for r in snap["servers"]:
        if not r.get("installed"):
            print(f"  --  {r['label']:<18} not installed")
            continue
        mark = "OK " if r["up"] else ("BAD " if r.get("problem") else "DOWN")
        players = "-" if r["players"] is None else \
            f"{r['players']}/{r['max_players'] or '?'}"
        ping = "-" if r["ping_ms"] is None else f"{r['ping_ms']}ms"
        ver = f"  [gamever {r['version']}]" if r.get("version") else ""
        print(f"  {mark} {r['label']:<18} {r['unit_state']:<10} "
              f"{players:>6} {ping:>8}  {r['map'] or ''}{ver}")
        if r.get("problem"):
            print(f"       {'':<18} ^ answering, but {r['problem']}")
    for p in snap["proxies"]:
        if p["installed"]:
            print(f"  {'OK ' if p['up'] else 'DOWN'} {p['label']:<18} {p['unit_state']}")
    return 0 if not snap["down"] else 1


if __name__ == "__main__":
    sys.exit(main())
