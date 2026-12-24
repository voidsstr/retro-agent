"""Tests for the game-server probe library and the watchdog's restart policy.

Two things are worth pinning down here, and neither is the string formatting.

**The wire parsers**, against captured bytes from the real servers on .132.
Each engine family needs its own query packet and its own reply layout, and
every one of these fixtures encodes a mistake that produced a wrong number on
the dashboard: the Q3/Q2 infostring being on line 1 while QuakeWorld's is on
line 0, GoldSrc hiding its player count behind four NUL-terminated strings,
and bots being indistinguishable from people on any engine that does not
count them separately (ping 0 is the tell).

**The restart policy**, which is the part that can do damage. A watchdog that
restarts on the first silent probe stamps on map changes; one with no cap
flaps a permanently-broken server forever. Both bounds are asserted.

Run: pytest tests/python/test_gameservers.py
"""

import importlib.util
import os
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
_GS_DIR = os.path.join(_HERE, "..", "..", "scripts", "game-servers")


def _load(name):
    path = os.path.join(_GS_DIR, f"{name}.py")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


gameservers = _load("gameservers")
watch = _load("gameservers_watch")


# --- captured from the live servers on 192.168.1.132, 2026-08-28 ------------

CS16 = (b"\xff\xff\xff\xffI0NSC Retro Fleet Arena (CS 1.6)\x00cs_militia\x00"
        b"cstrike\x00Counter-Strike\x00F\x00\x03\x10\x01dl\x00\x00"
        b"1.1.2.7/Stdio\x00")

Q3 = (b"\xff\xff\xff\xffstatusResponse\n"
      b"\\sv_hostname\\NSC Retro Fleet Arena (Q3A)\\sv_maxclients\\16"
      b"\\mapname\\q3dm7\n"
      b'21 0 "Doom"\n11 48 "somebody"\n23 0 "Keel"\n')

Q2 = (b"\xff\xff\xff\xffprint\n"
      b"\\hostname\\NSC Retro Fleet Arena (Q2)\\mapname\\q2dm1\\maxclients\\12\n")

QW = (b"\xff\xff\xff\xffn\\*version\\MVDSV 1.11"
      b"\\hostname\\NSC Retro Fleet Arena (QuakeWorld)\\maxclients\\16"
      b"\\map\\start\\status\\Standby\n\x00")

UT = (b"\\gamename\\ut\\hostname\\NSC Retro Fleet Arena (UT99)"
      b"\\maptitle\\Deck #16 ][\\numplayers\\3\\maxplayers\\10\\final\\")


@pytest.fixture
def canned(monkeypatch):
    """Replace the UDP round trip with a captured reply."""
    def install(payload):
        monkeypatch.setattr(gameservers, "_ask",
                            lambda *a, **k: (payload, 7.5))
    return install


# --- GoldSrc / A2S ----------------------------------------------------------

def test_a2s_reads_name_and_map(canned):
    canned(CS16)
    info = gameservers.probe_a2s(27018)
    assert info["name"] == "NSC Retro Fleet Arena (CS 1.6)"
    assert info["map"] == "cs_militia"


def test_a2s_reads_the_player_counts_behind_the_strings(canned):
    """players/maxplayers/bots sit after four NUL-terminated strings and a
    u16 appid. Reading them at the wrong offset yields plausible-looking
    nonsense rather than an error, so pin the exact values."""
    canned(CS16)
    info = gameservers.probe_a2s(27018)
    assert info["players"] == 3
    assert info["max_players"] == 16
    assert info["bots"] == 1


def test_a2s_answers_the_anti_reflection_challenge(monkeypatch):
    """Since 2020 HLDS may answer `A` + a 4-byte challenge that must be echoed
    back. Not doing so reports every GoldSrc server as down."""
    calls = []

    def fake(port, payload, timeout=None, host=None):
        calls.append(payload)
        if len(calls) == 1:
            return b"\xff\xff\xff\xffA\x01\x02\x03\x04", 1.0
        return CS16, 2.0

    monkeypatch.setattr(gameservers, "_ask", fake)
    info = gameservers.probe_a2s(27018)
    assert info is not None
    assert calls[1].endswith(b"\x01\x02\x03\x04")


def test_a2s_rejects_a_reply_that_is_not_an_info_response(canned):
    canned(b"\xff\xff\xff\xffZjunk")
    assert gameservers.probe_a2s(27018) is None


# --- Quake family -----------------------------------------------------------

def test_q3_infostring_is_on_line_1_not_line_0(canned):
    """Line 0 is `statusResponse`. Parsing it gives an empty dict, which once
    reported every healthy server as unnamed with 0 max players."""
    canned(Q3)
    info = gameservers.probe_q3(27961)
    assert info["name"] == "NSC Retro Fleet Arena (Q3A)"
    assert info["map"] == "q3dm7"
    assert info["max_players"] == 16


def test_q3_counts_players_and_separates_bots_by_ping_zero(canned):
    canned(Q3)
    info = gameservers.probe_q3(27961)
    assert info["players"] == 3
    assert info["bots"] == 2      # the two rows with ping 0


def test_q3_counts_a_client_still_loading_as_loading_not_as_a_bot(canned):
    """id Tech 3 lists a client from CS_CONNECTED on but reports ping 999
    until it is CS_ACTIVE (SV_CalcPings), i.e. while it loads the map. That
    is how lan_check knows a JKA client is in the game before it presses ESC:
    an ESC during the load disconnects it (12-04)."""
    canned(b"\xff\xff\xff\xffstatusResponse\n"
           b"\\sv_hostname\\JKA\\mapname\\mp/ffa1\\sv_maxclients\\16\n"
           b'0 999 "Player"\n'
           b'3 0 "Kyle"\n'
           b'1 0 "Jan"\n')
    info = gameservers.probe_q3(29070)
    assert info["players"] == 3
    assert info["bots"] == 2
    assert info["loading"] == 1
    canned(b"\xff\xff\xff\xffstatusResponse\n"
           b"\\sv_hostname\\JKA\\mapname\\mp/ffa1\\sv_maxclients\\16\n"
           b'0 12 "Player"\n'
           b'3 0 "Kyle"\n')
    info = gameservers.probe_q3(29070)
    assert (info["players"], info["bots"], info["loading"]) == (2, 1, 0)


def test_q2_uses_its_own_keys(canned):
    canned(Q2)
    info = gameservers.probe_q2(27910)
    assert info["name"] == "NSC Retro Fleet Arena (Q2)"
    assert info["map"] == "q2dm1"
    assert info["max_players"] == 12
    assert info["players"] == 0


def test_qw_infostring_is_on_line_0(canned):
    """mvdsv puts its `n` header and the infostring on the SAME line, unlike
    Q3/Q2. Using the Q3 offset here loses the map and the max-player count."""
    canned(QW)
    info = gameservers.probe_qw(27502)
    assert info["name"] == "NSC Retro Fleet Arena (QuakeWorld)"
    assert info["map"] == "start"
    assert info["max_players"] == 16


def test_qw_trailing_nul_is_not_counted_as_a_player(canned):
    """The reply ends `\\n\\x00`. `str.strip()` does not remove a NUL, so a
    naive line count reports one phantom player on an empty server."""
    canned(QW)
    assert gameservers.probe_qw(27502)["players"] == 0


def test_unreachable_server_probes_as_none(monkeypatch):
    monkeypatch.setattr(gameservers, "_ask", lambda *a, **k: (None, None))
    for probe in (gameservers.probe_q3, gameservers.probe_q2,
                  gameservers.probe_qw, gameservers.probe_ut,
                  gameservers.probe_a2s, gameservers.probe_t2):
        assert probe(1234) is None


# --- Unreal -----------------------------------------------------------------

def test_ut_takes_the_counts_the_server_gives(canned):
    canned(UT)
    info = gameservers.probe_ut(7798)
    assert info["players"] == 3
    assert info["max_players"] == 10
    assert info["map"] == "Deck #16 ]["


# --- infostring edge cases --------------------------------------------------

def test_infostring_discards_the_leading_segment():
    """Pairing starts at index 1, and that is load-bearing in both directions:
    a Q3 infostring begins with a bare `\\` (so segment 0 is empty), while
    QuakeWorld's begins with its `n` header glued to the first key. Starting
    at 0 would read `n` as a key and shift every pair after it."""
    assert gameservers._infostring("\\a\\1\\b\\2") == {"a": "1", "b": "2"}
    assert gameservers._infostring("n\\a\\1\\b\\2") == {"a": "1", "b": "2"}


def test_infostring_keeps_empty_values():
    """An empty value is normal (`\\g_needpass\\\\mapname\\q3dm7`) and must not
    desynchronise the pairs that follow it."""
    assert gameservers._infostring("\\a\\\\b\\2") == {"a": "", "b": "2"}


def test_infostring_tolerates_a_dangling_key():
    assert gameservers._infostring("\\a\\1\\b") == {"a": "1"}


def test_infostring_of_junk_is_empty_not_an_exception():
    assert gameservers._infostring("no separators here") == {}


# --- aggregation ------------------------------------------------------------

def _collected(monkeypatch, rows, states):
    monkeypatch.setattr(gameservers, "unit_states", lambda units, *a: states)
    monkeypatch.setattr(gameservers, "PROBES",
                        {k: (lambda p, t=None, h=None, _r=rows, _k=k: _r.get(_k))
                         for k in gameservers.PROBES})
    return gameservers.collect(
        servers=[
            {"unit": "quake3-server", "label": "Q3", "engine": "q3",
             "probe": "q3", "port": 27961},
            {"unit": "cs16-server", "label": "CS", "engine": "goldsrc",
             "probe": "a2s", "port": 27018},
            {"unit": "tribes2-server", "label": "T2", "engine": "t2",
             "probe": "t2", "port": 28000},
        ],
        proxies=[])


def test_an_uninstalled_server_is_not_counted_as_down(monkeypatch):
    """`LoadState=not-found` means nobody ever installed it here. Counting it
    as down would leave the wall permanently red on a host that is fine."""
    snap = _collected(
        monkeypatch,
        {"q3": {"players": 4, "bots": 4, "max_players": 16, "rtt_ms": 1},
         "a2s": {"players": 2, "bots": 0, "max_players": 16, "rtt_ms": 9}},
        {"quake3-server": {"state": "active"},
         "cs16-server": {"state": "active"},
         "tribes2-server": {"state": "absent"}})
    assert snap["total"] == 2
    assert snap["up"] == 2
    assert snap["down"] == []
    assert [r["unit"] for r in snap["servers"] if not r["installed"]] \
        == ["tribes2-server"]


def test_humans_excludes_known_bots(monkeypatch):
    snap = _collected(
        monkeypatch,
        {"q3": {"players": 4, "bots": 4, "max_players": 16, "rtt_ms": 1},
         "a2s": {"players": 2, "bots": 0, "max_players": 16, "rtt_ms": 9}},
        {"quake3-server": {"state": "active"},
         "cs16-server": {"state": "active"},
         "tribes2-server": {"state": "absent"}})
    assert snap["players"] == 6
    assert snap["bots"] == 4
    assert snap["humans"] == 2


def test_a_mute_server_is_reported_down_with_its_unit_state(monkeypatch):
    snap = _collected(
        monkeypatch,
        {"a2s": {"players": 0, "bots": 0, "max_players": 16, "rtt_ms": 9}},
        {"quake3-server": {"state": "active"},
         "cs16-server": {"state": "active"},
         "tribes2-server": {"state": "absent"}})
    q3row = next(r for r in snap["servers"] if r["unit"] == "quake3-server")
    assert q3row["up"] is False
    assert q3row["unit_state"] == "active"     # systemd is happy; the game is not
    assert snap["down"] == ["quake3-server"]


# --- the restart policy -----------------------------------------------------

def _row(unit="cs16-server", **kw):
    row = {"unit": unit, "installed": True, "up": True, "unit_state": "active"}
    row.update(kw)
    return row


def test_a_healthy_server_is_left_alone():
    w = watch.Watch()
    assert w.decide(_row(), 1000.0) == (False, None)


def test_one_silent_probe_is_a_map_change_not_a_wedge():
    """Restarting on the first mute cycle would kick everyone off a server
    that was mid map-change. Three cycles is the threshold."""
    w = watch.Watch()
    row = _row(up=False)
    for i in range(watch.PROBE_FAIL_LIMIT):
        w.mute_streak[row["unit"]] = i
        should, why = w.decide(row, 1000.0)
        assert should is False
        assert "waiting" in why


def test_a_persistently_mute_but_active_unit_is_restarted():
    w = watch.Watch()
    row = _row(up=False)
    w.mute_streak[row["unit"]] = watch.PROBE_FAIL_LIMIT
    should, why = w.decide(row, 1000.0)
    assert should is True
    assert "mute" in why


def test_a_failed_unit_is_restarted_immediately():
    """systemd already knows the process is gone; no point waiting out three
    probe cycles for a server that is not running at all."""
    w = watch.Watch()
    should, why = w.decide(_row(up=False, unit_state="failed"), 1000.0)
    assert should is True
    assert "failed" in why


def test_a_restart_is_not_repeated_inside_the_cooldown():
    w = watch.Watch()
    row = _row(up=False, unit_state="failed")
    w.last_restart[row["unit"]] = 1000.0
    should, why = w.decide(row, 1000.0 + watch.COOLDOWN_SEC / 2)
    assert should is False
    assert "cooling down" in why


def test_the_cooldown_expires():
    w = watch.Watch()
    row = _row(up=False, unit_state="failed")
    w.last_restart[row["unit"]] = 1000.0
    should, _ = w.decide(row, 1000.0 + watch.COOLDOWN_SEC + 1)
    assert should is True


def test_a_server_that_cannot_start_is_not_flapped_forever():
    """After MAX_PER_HOUR attempts the watchdog stops and says a human is
    needed, rather than restarting a server with a missing pak file every
    five minutes for a week."""
    w = watch.Watch()
    row = _row(up=False, unit_state="failed")
    now = 100000.0
    w.restart_log[row["unit"]] = [now - 60 * i for i in range(watch.MAX_PER_HOUR)]
    should, why = w.decide(row, now)
    assert should is False
    assert "needs a human" in why


def test_the_hourly_cap_only_counts_the_last_hour():
    w = watch.Watch()
    row = _row(up=False, unit_state="failed")
    now = 100000.0
    w.restart_log[row["unit"]] = [now - 3600 - 60 * i
                                  for i in range(watch.MAX_PER_HOUR * 2)]
    should, _ = w.decide(row, now)
    assert should is True


def test_an_uninstalled_unit_is_never_restarted():
    w = watch.Watch()
    should, why = w.decide(_row(up=False, installed=False, unit_state="absent"),
                           1000.0)
    assert should is False
    assert why == "not installed"


def test_restarts_can_be_switched_off_entirely():
    w = watch.Watch(restart=False)
    should, why = w.decide(_row(up=False, unit_state="failed"), 1000.0)
    assert should is False
    assert why == "restarts disabled"


def test_a_recovered_server_forgets_its_mute_streak():
    """Otherwise a server that goes quiet twice a day for a map change is
    eventually restarted for no reason."""
    w = watch.Watch()
    w.mute_streak["cs16-server"] = 2
    w.decide(_row(), 1000.0)
    assert w.mute_streak["cs16-server"] == 0


# --- docker, the fleet's second process manager -----------------------------
#
# Tribes 2 runs in a container because it needs a 2001 userland. Asking
# systemd about it returns `not-found`, which this module reports as "never
# installed here" -- so a running game server was dropped off the wall
# entirely and an outage on it would have been invisible.


class _Res:
    def __init__(self, stdout="", stderr="", returncode=0):
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode


def test_docker_state_maps_running_to_active(monkeypatch):
    monkeypatch.setattr(gameservers.subprocess, "run", lambda *a, **k: _Res(
        "/tribes2-server\trunning\t2026-08-28T10:00:00.123456789Z\t2\n"))
    out = gameservers.docker_states(["tribes2-server"])
    assert out["tribes2-server"]["state"] == "active"
    assert out["tribes2-server"]["restarts"] == 2
    assert out["tribes2-server"]["uptime_sec"] > 0


def test_docker_exited_container_is_failed(monkeypatch):
    monkeypatch.setattr(gameservers.subprocess, "run", lambda *a, **k: _Res(
        "/tribes2-server\texited\t2026-08-28T10:00:00Z\t0\n"))
    assert gameservers.docker_states(["tribes2-server"])["tribes2-server"]["state"] \
        == "failed"


def test_docker_container_that_does_not_exist_is_absent(monkeypatch):
    monkeypatch.setattr(gameservers.subprocess, "run",
                        lambda *a, **k: _Res("", "No such object", 1))
    assert gameservers.docker_states(["gone"])["gone"] == {"state": "absent"}


def test_no_docker_binary_is_unknown_not_absent(monkeypatch):
    """'docker is not installed' and 'the container is missing' are different
    facts. Reporting the first as the second would quietly drop a real server
    off the board on any host without docker."""
    def missing(*a, **k):
        raise FileNotFoundError("docker")
    monkeypatch.setattr(gameservers.subprocess, "run", missing)
    out = gameservers.docker_states(["tribes2-server"])
    assert out["tribes2-server"]["state"] == "unknown"
    assert "docker not installed" in out["tribes2-server"]["error"]


def test_docker_nanosecond_timestamps_parse():
    """Docker emits RFC3339 with 9 fractional digits, which fromisoformat
    rejected before 3.11 — and a crash here would take the whole sweep down."""
    assert gameservers._parse_docker_time("2026-08-28T10:00:00.123456789Z") > 0
    assert gameservers._parse_docker_time("2026-08-28T10:00:00Z") > 0
    assert gameservers._parse_docker_time("nonsense") is None
    assert gameservers._parse_docker_time("") is None


def test_states_are_fetched_once_per_manager(monkeypatch):
    """One call per manager, not one per server — the sweep runs every 20s."""
    calls = {"systemd": 0, "docker": 0}
    monkeypatch.setattr(gameservers, "unit_states",
                        lambda u, *a: (calls.__setitem__("systemd", calls["systemd"] + 1),
                                       {n: {"state": "active"} for n in u})[1])
    monkeypatch.setattr(gameservers, "docker_states",
                        lambda n, *a: (calls.__setitem__("docker", calls["docker"] + 1),
                                       {c: {"state": "active"} for c in n})[1])
    gameservers._all_states([
        {"unit": "a"}, {"unit": "b"},
        {"unit": "c", "manager": "docker"}, {"unit": "d", "manager": "docker"},
    ])
    assert calls == {"systemd": 1, "docker": 1}


def test_a_manager_we_cannot_reach_is_not_counted_as_a_down_server(monkeypatch):
    monkeypatch.setattr(gameservers, "unit_states", lambda u, *a: {})
    monkeypatch.setattr(gameservers, "docker_states", lambda n, *a: {
        "tribes2-server": {"state": "unknown", "error": "docker not installed"}})
    monkeypatch.setattr(gameservers, "PROBES", {"t2": lambda *a, **k: None})
    snap = gameservers.collect(
        servers=[{"unit": "tribes2-server", "label": "T2", "engine": "t2",
                  "probe": "t2", "port": 28000, "manager": "docker"}],
        proxies=[])
    row = snap["servers"][0]
    assert row["installed"] is False
    assert row["unavailable"] == "docker not installed"
    assert snap["total"] == 0 and snap["down"] == []


def test_restart_dispatches_to_the_owning_manager(monkeypatch):
    seen = []
    monkeypatch.setattr(gameservers, "restart_unit",
                        lambda u, **k: (seen.append(("systemd", u)), (True, "ok"))[1])
    monkeypatch.setattr(gameservers, "restart_container",
                        lambda n, **k: (seen.append(("docker", n)), (True, "ok"))[1])
    gameservers.restart({"unit": "cs16-server"})
    gameservers.restart({"unit": "tribes2-server", "manager": "docker"})
    assert seen == [("systemd", "cs16-server"), ("docker", "tribes2-server")]


# --- the Tribes 2 probe -----------------------------------------------------

def test_t2_requires_the_reply_to_echo_our_key(monkeypatch):
    """Any UDP noise arriving at the socket would otherwise read as 'alive'.
    Tribes 2 answers 0x0E with 0x10 and echoes the four key bytes back."""
    sent = {}

    def fake(port, payload, timeout=None, host=None):
        sent["payload"] = payload
        return bytes([0x10, 0]) + payload[2:6], 0.9

    monkeypatch.setattr(gameservers, "_ask", fake)
    info = gameservers.probe_t2(28000)
    assert info is not None
    assert info["rtt_ms"] == 0.9
    assert sent["payload"][0] == 0x0E


def test_t2_rejects_a_reply_with_the_wrong_key(monkeypatch):
    monkeypatch.setattr(gameservers, "_ask",
                        lambda *a, **k: (bytes([0x10, 0, 9, 9, 9, 9]), 1.0))
    assert gameservers.probe_t2(28000) is None


def test_t2_rejects_a_reply_of_the_wrong_type(monkeypatch):
    def fake(port, payload, timeout=None, host=None):
        return bytes([0x99, 0]) + payload[2:6], 1.0
    monkeypatch.setattr(gameservers, "_ask", fake)
    assert gameservers.probe_t2(28000) is None


def test_t2_reports_no_player_count_rather_than_zero(monkeypatch):
    """TribesNext encrypts the info response, so the count is unknowable from
    off the box. Reporting 0 would assert an empty server we cannot see into."""
    def fake(port, payload, timeout=None, host=None):
        return bytes([0x10, 0]) + payload[2:6], 1.0
    monkeypatch.setattr(gameservers, "_ask", fake)
    info = gameservers.probe_t2(28000)
    assert "players" not in info
    assert info["map"] is None


# ==========================================================================
# NetQuake / Hexen II control protocol, and SoF2's three-number player line
# --------------------------------------------------------------------------
# Added 2026-08-31 with the four servers this fleet gained that day
# (quake1-server :26000, q3ta-server :27962, jka-server :29070,
#  sof2-server :20100).
#
# The failure these pin down is the project's signature shape -- a probe that
# reports a healthy thing as broken, and says nothing about why. Quake 1 and
# Hexen II answer NEITHER `getstatus` NOR `status`: they speak the Quake
# control protocol on the game port and drop the other two in silence, so a
# single-getstatus sweep calls a live host dead. And a Hexen II host answers
# only to the game string "HEXENII" -- send "QUAKE" and it is, again,
# indistinguishable from an unplugged machine.
# ==========================================================================

import struct as _struct


def _nq_reply(address, hostname, level, cur, mx, proto=3, kind=0x83):
    body = (bytes([kind]) + address.encode() + b"\x00" + hostname.encode() + b"\x00"
            + level.encode() + b"\x00" + bytes([cur, mx, proto]))
    return _struct.pack(">I", 0x80000000 | (len(body) + 4)) + body


NQ_QUAKE = _nq_reply("0.0.0.0:26000", "NSC Retro Fleet Arena (Quake)", "e1m1", 2, 16)
NQ_HEXEN2 = _nq_reply("192.168.1.123:26900", "NSC Retro Fleet Hexen II", "demo1", 2, 8, proto=5)

# Captured from sof2-server on 2026-08-31 with .123 and .240 both in mp_shop.
# Note the player lines: THREE numbers before the name, not two.
SOF2 = (b"\xff\xff\xff\xffstatusResponse\n"
        b"\\game_version\\sof2mp-1.02\\g_gametype\\dm\\protocol\\2004"
        b"\\mapname\\mp_shop\\sv_hostname\\NSC Retro Fleet Arena (SoF2)"
        b"\\sv_maxclients\\12\n"
        b'0 0 0 "B123"\n0 5 0 "B240"\n')


def test_nq_request_is_the_control_packet_not_getstatus(monkeypatch):
    """The bytes on the wire are the thing under test: a getstatus here would
    be answered by nothing, and the caller could not tell that from a dead
    server."""
    seen = {}

    def fake(port, payload, timeout=None, host=None):
        seen["payload"] = payload
        return NQ_QUAKE, 1.0

    monkeypatch.setattr(gameservers, "_ask", fake)
    gameservers.probe_nq(26000)
    payload = seen["payload"]
    assert payload[:4] == _struct.pack(">I", 0x80000000 | len(payload))
    assert payload[4] == 0x02                      # CCREQ_SERVER_INFO
    assert payload[5:11] == b"QUAKE\x00"
    assert payload[11] == 3                        # NET_PROTOCOL_VERSION
    assert b"getstatus" not in payload and b"status" not in payload


def test_nq_reads_the_servers_own_player_count(canned):
    canned(NQ_QUAKE)
    info = gameservers.probe_nq(26000)
    assert info["name"] == "NSC Retro Fleet Arena (Quake)"
    assert info["map"] == "e1m1"
    assert info["players"] == 2
    assert info["max_players"] == 16
    # NetQuake has no bots, and the count comes from the server rather than
    # from a ping-0 heuristic, so this is a fact and not a guess.
    assert info["bots"] == 0


def test_hexen2_sends_its_own_game_string(monkeypatch):
    """A Hexen II host ignores b"QUAKE". Sending the wrong string is how a
    live host reads as dead, so the string is asserted, not the parse."""
    seen = {}

    def fake(port, payload, timeout=None, host=None):
        seen["p"] = payload
        return NQ_HEXEN2, 2.0

    monkeypatch.setattr(gameservers, "_ask", fake)
    info = gameservers.probe_hexen2(26900)
    assert b"HEXENII\x00" in seen["p"]
    assert b"QUAKE\x00" not in seen["p"]
    assert info["name"] == "NSC Retro Fleet Hexen II"
    assert info["map"] == "demo1"
    assert info["players"] == 2 and info["max_players"] == 8


def test_nq_rejects_a_reply_that_is_not_a_server_info(canned):
    canned(_nq_reply("x", "y", "z", 0, 8, kind=0x81))   # CCREP_ACCEPT
    assert gameservers.probe_nq(26000) is None


def test_nq_unreachable_is_none_not_an_exception(monkeypatch):
    monkeypatch.setattr(gameservers, "_ask", lambda *a, **k: (None, None))
    assert gameservers.probe_nq(26000) is None
    assert gameservers.probe_hexen2(26900) is None


def test_sof2_counts_both_players_despite_the_third_number(canned):
    canned(SOF2)
    info = gameservers.probe_sof2(20100)
    assert info["name"] == "NSC Retro Fleet Arena (SoF2)"
    assert info["map"] == "mp_shop"
    assert info["players"] == 2


def test_sof2_never_claims_a_bot(canned):
    """SoF2 multiplayer ships no bots at all, and its player line carries an
    EXTRA number, so the shared `<score> <ping> "<name>"` ping-0 rule would be
    reading the wrong field. `0 0 0 "B123"` is a real person on .123 -- calling
    it a bot would hide exactly the two-machine LAN result this server exists
    to make possible."""
    canned(SOF2)
    assert gameservers.probe_sof2(20100)["bots"] == 0


def test_the_new_servers_are_in_the_table():
    """A server that is running but absent from SERVERS is a server the
    watchdog never restarts and the wall never shows."""
    by_unit = {s["unit"]: s for s in gameservers.SERVERS}
    for unit, port, probe in (("quake1-server", 26000, "nq"),
                              ("q3ta-server", 27962, "q3"),
                              ("jka-server", 29070, "q3"),
                              ("sof2-server", 20100, "sof2")):
        assert unit in by_unit, unit
        assert by_unit[unit]["port"] == port
        assert by_unit[unit]["probe"] == probe
        assert by_unit[unit]["probe"] in gameservers.PROBES


def test_quake1_is_not_probed_as_quakeworld():
    """Both are 'Quake', they are different protocols, and they are different
    servers on different ports. Probing 26000 the QuakeWorld way returns
    nothing at all."""
    q1 = next(s for s in gameservers.SERVERS if s["unit"] == "quake1-server")
    qw = next(s for s in gameservers.SERVERS if s["unit"] == "quakeworld-server")
    assert q1["probe"] == "nq" and qw["probe"] == "qw"
    assert q1["port"] != qw["port"]


# ---------------------------------------------------------------------------
# The servers added 2026-09-01, and the three parsers they needed.
#
# Every fixture below is a REAL reply captured from the live server on .132,
# and every one of them encodes a probe that would otherwise report a healthy
# server as dead or nameless.
# ---------------------------------------------------------------------------

# Unreal 227 answering `\info\`. Note what it does NOT contain: this is the
# reply the UT probe never sees, because `\status\` returns only the basic
# block on this engine.
UNREAL227_INFO = (
    b"\\hostname\\NSC Retro Fleet Arena (Unreal Gold)\\shortname\\NSC Unreal"
    b"\\hostport\\7807\\mapname\\Deck #16\\gametype\\DeathMatch"
    b"\\GameClass\\UnrealShare.DeathMatchGame\\numplayers\\0\\maxplayers\\12"
    b"\\gamemode\\openplaying\\gamever\\227k\\gamesubver\\11\\mingamever\\224"
    b"\\LANServer\\True\\final\\\\queryid\\2.1"
)

# The SAME server answering `\status\` -- the whole reply, nothing elided.
UNREAL227_STATUS = (
    b"\\gamename\\unreal\\gamever\\227k\\gamesubver\\11\\mingamever\\224"
    b"\\location\\0\\queryid\\5.1"
)


def test_unreal227_reads_the_info_reply(canned):
    canned(UNREAL227_INFO)
    r = gameservers.probe_unreal227(7808)
    assert r["name"] == "NSC Retro Fleet Arena (Unreal Gold)"
    assert r["map"] == "Deck #16"
    assert r["max_players"] == 12
    assert r["players"] == 0


def test_the_UT_probe_on_an_unreal227_status_reply_is_nameless(canned):
    """Why probe_unreal227 exists at all.

    Unreal 227 answers `\\status\\` with only the basic block -- no hostname,
    no map, no count -- so reusing probe_ut renders a server that is up and
    hosting as `? | map=?` with zero players. That is not a smaller answer, it
    is a wrong one, and it is what a "just use the UT probe" shortcut buys.
    """
    canned(UNREAL227_STATUS)
    ut = gameservers.probe_ut(7808)
    assert ut["name"] == "?" and ut["map"] == "?"
    assert "players" not in ut

    # And the correct probe refuses the same bytes rather than inventing a row.
    assert gameservers.probe_unreal227(7808) is None


# Serious Sam speaks GameSpy on game port + 1 but names the level `mapname`,
# where the UT family uses `maptitle`.
SERIOUSSAM_STATUS = (
    b"\\gamename\\serioussam\\gamever\\Build10000.1\\location\\USA"
    b"\\hostname\\NSC Retro Fleet Arena (Serious Sam TFE)\\hostport\\25600"
    b"\\mapname\\Desert Temple\\gametype\\Fragmatch\\numplayers\\0"
    b"\\maxplayers\\8\\gamemode\\paused\\difficulty\\Normal"
)


def test_serioussam_map_comes_from_mapname_not_maptitle(canned):
    canned(SERIOUSSAM_STATUS)
    r = gameservers.probe_ut(25601)
    assert r["name"] == "NSC Retro Fleet Arena (Serious Sam TFE)"
    assert r["map"] == "Desert Temple", "mapname must be the fallback for maptitle"
    assert r["max_players"] == 8


def _d3_reply(challenge, name=b"NSC Retro Fleet Arena (DOOM 3)",
              mapname=b"game/mp/d3dm1", players=(), idle=b"0"):
    r"""Build an id Tech 4 infoResponse the way the engine really lays it out.

    `\xff\xff` + "infoResponse\0" + the echoed CHALLENGE (4 bytes) + the
    PROTOCOL (4 bytes) + NUL-separated key/value pairs. Those eight raw bytes
    contain NULs of their own, which is the entire trap: the pairs start at
    offset 23, and a parser that splits from byte 0 lands one field out of
    phase and reads every value against the wrong key.
    """
    import struct
    body = b""
    for k, v in ((b"si_name", name), (b"si_map", mapname),
                 (b"si_maxPlayers", b"4"), (b"si_idleServer", idle),
                 (b"gamename", b"baseDOOM-1")):
        body += k + b"\x00" + v + b"\x00"
    body += b"\x00\x00"                  # empty key AND empty value: dict ends
    for num, ping, rate, pname in (players or ()):
        body += (bytes([num]) + struct.pack("<H", ping) + struct.pack("<I", rate)
                 + pname + b"\x00")
    body += bytes([32]) + b"\xff\xff\xff\xff"   # MAX_ASYNC_CLIENTS, then OS mask
    return (b"\xff\xffinfoResponse\x00" + struct.pack("<i", challenge)
            + struct.pack("<I", 0x00010028) + body)


# The co-op server's REAL reply, captured off 192.168.1.132:27667 on 2026-12-24
# while it was holding the stuck slot. Everything after "baseDOOM-1" is the
# whole point: 00 (ends the string), 00 00 (the dict's empty key AND empty
# value), then clientNum 00, ping 0000, rate 00003e80, "Player", then 0x20.
_D3_COOP_GHOST_CAPTURE = bytes.fromhex(
    "ffff696e666f526573706f6e736500"            # \xff\xff "infoResponse\0"
    "0000000000290001"                          # challenge 0, protocol 1.41
) + (
    b"si_idleServer\x001\x00"
    b"net_serverDedicated\x002\x00"
    b"fs_game\x00opencoop\x00"
    b"si_maxPlayers\x004\x00"
    b"si_map\x00game/mars_city1\x00"
    b"si_gameType\x00oc_doom3\x00"
    b"si_name\x00NSC Retro Fleet Co-op (DOOM 3)\x00"
    b"gamename\x00baseDOOM-1\x00"
) + bytes.fromhex("0000" "00" "0000" "803e0000") + b"Player\x00" + bytes.fromhex("20ffffffff")


def test_idtech4_pairs_start_at_offset_23(monkeypatch):
    sent = {}

    def fake_ask(port, payload, timeout=None, host=None):
        import struct
        sent["challenge"] = struct.unpack("<i", payload[-4:])[0]
        return _d3_reply(sent["challenge"]), 0.5

    monkeypatch.setattr(gameservers, "_ask", fake_ask)
    r = gameservers.probe_idtech4(27666)
    assert r["name"] == "NSC Retro Fleet Arena (DOOM 3)"
    assert r["map"] == "game/mp/d3dm1"
    assert r["max_players"] == 4


def test_idtech4_rejects_a_reply_to_someone_elses_challenge(monkeypatch):
    """The challenge is echoed, so a stray datagram is provably not our answer."""
    def fake_ask(port, payload, timeout=None, host=None):
        return _d3_reply(0x7FFFFFFF), 0.5      # not the challenge we sent

    monkeypatch.setattr(gameservers, "_ask", fake_ask)
    assert gameservers.probe_idtech4(27666) is None


def _d3_capture_for(payload):
    """The real capture with OUR challenge pasted in.

    The probe rejects a reply whose echoed challenge is not the one it sent --
    which is correct and is why the capture cannot be replayed verbatim.
    """
    import struct
    i = len(b"\xff\xffinfoResponse\x00")
    return (_D3_COOP_GHOST_CAPTURE[:i] + payload[-4:]
            + _D3_COOP_GHOST_CAPTURE[i + 4:])


def test_idtech4_reads_the_player_list_from_the_real_capture(monkeypatch):
    """The stuck co-op slot, from the bytes the server actually sent.

    Both DOOM 3 rows reported `-` players because the list was never parsed, so
    a client the server never released was invisible: on 2026-12-24 the co-op
    server had been advertising this entry for twelve hours after the session
    ended -- one of four slots gone -- and neither the board nor the watchdog
    could see it.
    """
    monkeypatch.setattr(gameservers, "_ask",
                        lambda port, payload, *a, **k: (_d3_capture_for(payload), 0.4))
    r = gameservers.probe_idtech4(27667)
    assert r["name"] == "NSC Retro Fleet Co-op (DOOM 3)"
    assert r["map"] == "game/mars_city1"
    assert r["players"] == 1
    assert r["bots"] == 0                      # DOOM 3 has no bots
    assert r["player_list"] == [
        {"num": 0, "ping": 0, "rate": 16000, "name": "Player"}]


def test_idtech4_flags_a_slot_held_while_the_server_calls_itself_idle(monkeypatch):
    """ping 0 next to si_idleServer=1 is the tell, and it must be SAID.

    The server answers every query perfectly in this state, so liveness alone
    reports it healthy for as long as the slot stays held.
    """
    monkeypatch.setattr(gameservers, "_ask",
                        lambda port, payload, *a, **k: (_d3_capture_for(payload), 0.4))
    problem = gameservers.probe_idtech4(27667).get("problem", "")
    assert "never released" in problem and "Player" in problem
    assert "1 of 4" in problem


def test_idtech4_an_empty_server_is_zero_players_and_no_problem(monkeypatch):
    def fake_ask(port, payload, timeout=None, host=None):
        import struct
        return _d3_reply(struct.unpack("<i", payload[-4:])[0]), 0.5

    monkeypatch.setattr(gameservers, "_ask", fake_ask)
    r = gameservers.probe_idtech4(27666)
    assert r["players"] == 0 and r["player_list"] == []
    assert "problem" not in r


def test_idtech4_a_playing_client_is_not_flagged(monkeypatch):
    """A real player has a ping and the server is not idle -- nothing to report.

    Without this the fix would flag every busy server, which is the failure
    mode that trains people to ignore the field.
    """
    def fake_ask(port, payload, timeout=None, host=None):
        import struct
        return _d3_reply(struct.unpack("<i", payload[-4:])[0],
                         players=((0, 34, 16000, b"Mike"),), idle=b"0"), 0.5

    monkeypatch.setattr(gameservers, "_ask", fake_ask)
    r = gameservers.probe_idtech4(27666)
    assert r["players"] == 1 and "problem" not in r


def test_idtech4_a_truncated_player_list_is_not_zero_players(monkeypatch):
    """A list we stopped understanding must read as UNKNOWN, never as empty.

    Reporting 0 would make a probe that lost the format claim every server is
    deserted -- the reassuring answer, and the wrong one.
    """
    def fake_ask(port, payload, timeout=None, host=None):
        import struct
        full = _d3_reply(struct.unpack("<i", payload[-4:])[0],
                         players=((0, 34, 16000, b"Mike"),))
        return full[:-8], 0.5                  # cut inside the player entry

    monkeypatch.setattr(gameservers, "_ask", fake_ask)
    r = gameservers.probe_idtech4(27666)
    assert r is not None and "players" not in r


def test_idtech4_ignores_a_quake3_style_reply(monkeypatch):
    monkeypatch.setattr(gameservers, "_ask",
                        lambda *a, **k: (b"\xff\xff\xff\xffstatusResponse\n\\a\\b", 1.0))
    assert gameservers.probe_idtech4(27666) is None


def test_healthcheck_and_gameservers_cover_the_same_servers():
    """The two tools must not disagree about what this host runs.

    They did: `healthcheck.py` -- documented as the one-shot check of EVERY
    server -- listed eighteen while `gameservers.py` knew twenty, so
    `descent3-server` and `farcry-server` were live and unchecked, and an
    outage on either would have been invisible to the check people actually
    run. A server added to one and not the other is the same bug again.
    """
    import re
    src = open(os.path.join(_GS_DIR, "healthcheck.py")).read()
    checked = set(re.findall(r'^\s*\("([a-z0-9\-]+)",', src, re.M))
    declared = {s["unit"] for s in gameservers.SERVERS}
    missing = declared - checked
    assert not missing, (
        "these servers are declared in gameservers.py and NOT checked by "
        "healthcheck.py: %s" % sorted(missing))


def test_a_slow_starting_server_is_not_mistaken_for_a_wedged_one():
    """Three mute cycles is 60s. Some of these servers take longer to BOOT.

    The Wine-in-docker servers legitimately answer nothing for a while after
    `active`: Serious Sam loads a level out of a .gro, Deus Ex boots a UE1
    package set, and Shogo's four-page wizard is driven with xdotool before
    its socket is even bound (~70s). Restarting there does not fix anything --
    it starts the same slow boot over, and on a host reboot it would do that
    to several servers at once, which is a watchdog stamping on healthy
    services.
    """
    w = watch.Watch()
    row = _row(unit="shogo-server", up=False, slow_start_sec=180,
               uptime_sec=65)
    w.mute_streak["shogo-server"] = watch.PROBE_FAIL_LIMIT * 5
    should, why = w.decide(row, 1000.0)
    assert should is False, "a server 65s into a 180s start is not wedged"
    assert "still starting" in why


def test_the_grace_expires_and_a_genuinely_wedged_slow_server_is_restarted():
    """The counterpart: the grace must not become a permanent excuse."""
    w = watch.Watch()
    row = _row(unit="shogo-server", up=False, slow_start_sec=180,
               uptime_sec=400)
    w.mute_streak["shogo-server"] = watch.PROBE_FAIL_LIMIT
    should, why = w.decide(row, 1000.0)
    assert should is True, why
    assert "mute" in why


def test_a_server_with_no_declared_slow_start_keeps_the_old_behaviour():
    w = watch.Watch()
    row = _row(up=False, uptime_sec=5)          # no slow_start_sec
    w.mute_streak[row["unit"]] = watch.PROBE_FAIL_LIMIT
    should, _why = w.decide(row, 1000.0)
    assert should is True


def test_every_wine_in_docker_server_declares_a_slow_start():
    """These are the rows the grace exists for; a new one must not forget it."""
    slow = {s["unit"]: s.get("slow_start_sec", 0) for s in gameservers.SERVERS}
    for unit in ("doom3-server", "deusex-server", "ssam-tfe-server",
                 "ssam-tse-server", "shogo-server", "unrealgold-server"):
        assert slow.get(unit, 0) >= 120, (
            "%s runs a Windows server under Wine in docker and needs a "
            "start-up grace, or the watchdog restarts it mid-boot" % unit)
    assert slow["shogo-server"] >= 180, (
        "Shogo's wizard alone takes ~70s before the port is bound")


# ---------------------------------------------------------------------------
# Unreal Gold 226 (2026-09-28). The fleet's Unreal Gold server was OldUnreal
# 227k, which answered every query perfectly while no staged client could
# join it: the staged tree is 226 Final, and a 226 client connecting to it on
# .124 logged "Package 'UnrealI' version mismatch". It was replaced by the
# staged tree's own UCC.exe under Wine, and the probe now checks gamever.
# ---------------------------------------------------------------------------

# Captured from the live 226 server (unrealgold-server, :7808), 2026-09-28.
UNREAL226_INFO = (
    b"\\hostname\\NSC Retro Fleet Arena (Unreal Gold)\\shortname\\NSC Unreal"
    b"\\hostport\\7807\\mapname\\DMDeck16\\gametype\\DeathMatch"
    b"\\numplayers\\0\\maxplayers\\12\\gamemode\\openplaying"
    b"\\gamever\\226\\mingamever\\224\\final\\\\queryid\\18.1"
)


def test_unreal226_accepts_the_staged_clients_version(canned):
    canned(UNREAL226_INFO)
    r = gameservers.probe_unreal226(7808)
    assert r["name"] == "NSC Retro Fleet Arena (Unreal Gold)"
    assert r["map"] == "DMDeck16"
    assert r["version"] == "226"
    assert (r["players"], r["max_players"]) == (0, 12)
    assert "problem" not in r


def test_unreal226_flags_the_227k_server_that_answered_perfectly(canned):
    """The regression this probe exists for. The 227k reply has a name, a map
    and a player count -- every field the old probe asked for -- and not one
    staged client could join. It must come back saying WHAT it saw and why
    that rules it out, not as a healthy row and not as a silent None."""
    canned(UNREAL227_INFO)
    r = gameservers.probe_unreal226(7808)
    assert r is not None, "it answered; say what it said"
    assert r["version"] == "227k"
    assert r["name"] == "NSC Retro Fleet Arena (Unreal Gold)"
    assert "227k" in r["problem"] and "226" in r["problem"]


def test_the_generic_ue1_probe_reports_gamever_without_judging_it(canned):
    """Deus Ex rides probe_unreal227; its gamever (1100) is not a fault."""
    canned(UNREAL227_INFO)
    r = gameservers.probe_unreal227(7808)
    assert r["version"] == "227k"
    assert "problem" not in r


@pytest.mark.parametrize("gamever,ok", [
    ("226", True),
    ("226b", True),          # a lettered 226 is still the 226 generation
    ("227k", False),         # OldUnreal: the version that stranded the fleet
    ("227", False),
    ("225", False),          # mingamever-style "at least 224" is NOT the rule
    ("224", False),
    ("", False),             # could not tell != joinable
    (None, False),
    ("final", False),
])
def test_unreal_gold_join_rule(gamever, ok):
    assert (gameservers.unreal_gold_join_problem(gamever) is None) is ok


def _unrealgold_snapshot(monkeypatch, reply):
    monkeypatch.setattr(gameservers, "unit_states",
                        lambda units, *a: {"unrealgold-server": {"state": "active"}})
    monkeypatch.setattr(gameservers, "_ask", lambda *a, **k: (reply, 3.0))
    return gameservers.collect(servers=[
        {"unit": "unrealgold-server", "label": "Unreal Gold", "engine": "unreal",
         "probe": "unreal226", "port": 7808, "join": 7807}], proxies=[])


def test_a_wrong_version_server_is_not_up_and_says_why(monkeypatch):
    snap = _unrealgold_snapshot(monkeypatch, UNREAL227_INFO)
    row = snap["servers"][0]
    assert row["up"] is False
    assert row["version"] == "227k"
    assert row["problem"] and "cannot join" in row["problem"]
    assert row["name"] == "NSC Retro Fleet Arena (Unreal Gold)"   # still says what it saw
    assert snap["down"] == ["unrealgold-server"]


def test_a_right_version_server_is_up_with_its_version(monkeypatch):
    snap = _unrealgold_snapshot(monkeypatch, UNREAL226_INFO)
    row = snap["servers"][0]
    assert row["up"] is True and row["problem"] is None
    assert row["version"] == "226"
    assert snap["down"] == []


def test_the_watchdog_does_not_bounce_a_wrong_version_server():
    """A restart brings back the same binary with the same gamever. Restarting
    it every cooldown would bury the finding under 'restarted' forever."""
    w = watch.Watch()
    row = _row(unit="unrealgold-server", up=False,
               problem="gamever 227k: the staged 226 client cannot join it")
    w.mute_streak["unrealgold-server"] = watch.PROBE_FAIL_LIMIT * 10
    should, why = w.decide(row, 100000.0)
    assert should is False
    assert "227k" in why and "needs a human" in why


def test_a_dead_unit_is_still_restarted_whatever_its_last_answer_was():
    """The version rule must not shelter a server that has actually died."""
    w = watch.Watch()
    row = _row(unit="unrealgold-server", up=False, unit_state="failed",
               problem="gamever 227k: the staged 226 client cannot join it")
    should, why = w.decide(row, 100000.0)
    assert should is True and "failed" in why


def test_the_unreal_gold_row_checks_the_version():
    row = next(s for s in gameservers.SERVERS if s["unit"] == "unrealgold-server")
    assert row["probe"] == "unreal226"
    assert row["probe"] in gameservers.PROBES
    # Same ports the 227k server had: every client's favourites point there.
    assert (row["port"], row["join"]) == (7808, 7807)
    deus = next(s for s in gameservers.SERVERS if s["unit"] == "deusex-server")
    assert deus["probe"] == "unreal227", "Deus Ex is not a 226 client"


# --- bots on the Unreal engines and QuakeWorld (2026-10-01) -----------------

def _ue_replies(info, props):
    """An _ask stand-in: the info/status reply, then per-property answers."""
    def ask(port, payload, *a, **k):
        text = payload.decode("latin-1")
        if text.startswith("\\game_property\\"):
            name = text.split("\\")[2]
            if name not in props:
                return None, None
            return (f"\\{name}\\{props[name]}\\final\\\\queryid\\1.1").encode(), 5.0
        return info, 5.0
    return ask


UT2004_STATUS = (b"\\gamename\\ut2004\\hostname\\NSC Retro Fleet Arena"
                 b"\\maptitle\\Rankin\\numplayers\\3\\maxplayers\\12\\final\\")


def test_ut2004_padded_numplayers_is_not_three_humans(monkeypatch):
    """UT2004 pads `numplayers` up to MinPlayers: it read 3 with nobody and
    nothing on the server, and the wall showed three humans. GameInfo's own
    NumPlayers/NumBots are the truth (measured 2026-10-01: 0 and 0)."""
    monkeypatch.setattr(gameservers, "_ask",
                        _ue_replies(UT2004_STATUS, {"NumPlayers": "0", "NumBots": "0"}))
    info = gameservers.probe_ut(7787)
    assert info["players"] == 0 and info["bots"] == 0


def test_ut99_bots_are_added_to_its_human_only_count(monkeypatch):
    monkeypatch.setattr(gameservers, "_ask",
                        _ue_replies(UT, {"NumPlayers": "1", "NumBots": "2"}))
    info = gameservers.probe_ut(7798)
    assert info["players"] == 3 and info["bots"] == 2


def test_unreal226_blank_numplayers_falls_back_to_the_reply(monkeypatch):
    """Unreal 226 answers NumPlayers with an empty value but NumBots with the
    real number; its `numplayers` is humans only, so humans + bots."""
    monkeypatch.setattr(gameservers, "_ask",
                        _ue_replies(UNREAL227_INFO, {"NumPlayers": "", "NumBots": "3"}))
    info = gameservers._ue1_info(7808)
    assert info["players"] == 3 and info["bots"] == 3


def test_an_unanswered_game_property_leaves_the_reply_alone(canned):
    """The canned fixture answers every packet with the status reply, which
    has no NumBots: the probe must keep its old numbers, not invent zeros."""
    canned(UT)
    info = gameservers.probe_ut(7798)
    assert info["players"] == 3 and "bots" not in info


QW_WITH_KTX_BOTS = (
    b"\xff\xff\xff\xffn\\hostname\\NSC Retro Fleet Arena (QuakeWorld)"
    b"\\maxclients\\16\\map\\dm4\n"
    b'12 5 3 18 "somebody" "" 4 4\n'
    b'13 7 2 15 "/ bro" "base" 0 0\n'
    b'14 2 2 15 "/ tincan" "base" 0 0\n'
    b'15 9 2 15 ": Thresh" "base" 0 0\n\x00')


def test_qw_ktx_bots_are_known_by_name_not_ping(canned):
    """mvdsv lines are `userid frags minutes ping "name" "skin" top bottom`,
    which the Q3 `score ping "name"` rule never matched, and a frogbot's ping
    is its *skill (15 here) - a normal LAN number. KTX's bot names all start
    with "/ ", ": " or "> "."""
    canned(QW_WITH_KTX_BOTS)
    info = gameservers.probe_qw(27502)
    assert info["players"] == 4
    assert info["bots"] == 3


# ---------------------------------------------------------------------------
# The roster's ports must not overlap - including the ports an engine takes
# WITHOUT declaring them (2026-12-15, mechanism corrected 2026-12-16).
#
# Every Halo CE server (haloceded.exe) also binds UDP 2303, whatever its
# -port, and the binary has no switch to move it (its only switches are -port
# -cpu -checkfpu -exec -path).  That is in no config file and no log line: the
# Halo CE multiplayer server, started on 2303, came up, read its config,
# loaded `bloodgulch` and then answered no query at all.  No bind error
# anywhere - it is indistinguishable from a server that failed to start, and
# three wrong hypotheses were chased first.  It is on 2304.
#
# It was first read as "Halo binds -port AND -port + 1", from `ss -lun`
# against the co-op server alone: 2302 + 2303 fits both readings.  The second
# server settled it.  Measured 2026-12-16 with `ss -lun --cgroup`, which names
# the container that opened each socket: co-op holds 2302 + 2303, MP holds
# 2304 + 2303, and nothing holds 2305.  So the two live servers SHARE 2303,
# each as its own undeclared extra port, and that is the one allowance below.
# A row whose game or join port IS 2303 is still a clash.
#
# The same shape is already all over this roster (UT answers GameSpy on
# game port + 1; Serious Sam and Shogo have their own arrangements), so the
# test is the general one: no two SERVERS may claim the same port, once each
# row's extra ports are declared here.  PROXIES are deliberately excluded -
# an A2S proxy exists to front the server it shares a join port with, so every
# one of them collides by design.
# ---------------------------------------------------------------------------

# unit -> every ADDITIONAL udp/tcp port that unit binds beyond its "port" field.
# A row absent from this map is assumed to bind only the port it declares; add
# to it when you learn otherwise, with the measurement in the comment.
_EXTRA_PORTS = {
    # Measured 2026-12-16 with both servers running: `ss -lun --cgroup` puts
    # 2302 + 2303 in the co-op container and 2304 + 2303 in the MP container
    # (/proc/net/udp inodes 415580173/415580174 and 416368979/416368980);
    # nothing is on 2305.
    "haloce-coop-server": [2303],
    "haloce-mp-server": [2303],
    # 2026-12-24, same method, with the RETAIL server added: halosrv
    # (a55d4df17a08) holds 0.0.0.0:2306 and 0.0.0.0:2303, so three servers
    # share 2303 and it is still nobody's game port.  haloded.exe does this
    # too, not just haloceded.exe.
    "halo-server": [2303],
}

# port -> (units allowed to share it, why).  The ONLY ports two SERVERS may
# both claim, and only as an _EXTRA_PORTS entry: a unit that declares one of
# these as its game or join port still clashes (that was the bug).
_SHARED_EXTRA_PORTS = {
    2303: ({"haloce-coop-server", "haloce-mp-server", "halo-server"},
           "every Halo server binds UDP 2303 itself, whatever its -port"),
}


def _claimed_ports(gs):
    """port -> {unit: set of how it claims it: 'port', 'join' or 'extra'}."""
    claims = {}
    for row in gs.SERVERS:
        unit = row["unit"]
        how = [(row["port"], "port")]
        if row.get("join") is not None:
            how.append((row["join"], "join"))
        how += [(p, "extra") for p in _EXTRA_PORTS.get(unit, [])]
        for port, kind in how:
            claims.setdefault(port, {}).setdefault(unit, set()).add(kind)
    return claims


def _clashes(claims):
    out = {}
    for port, by_unit in claims.items():
        if len(by_unit) < 2:
            continue
        allowed, _why = _SHARED_EXTRA_PORTS.get(port, (set(), ""))
        if set(by_unit) <= allowed and all(k == {"extra"} for k in by_unit.values()):
            continue
        out[port] = {u: sorted(k) for u, k in sorted(by_unit.items())}
    return out


def test_no_two_game_servers_claim_the_same_port():
    clashes = _clashes(_claimed_ports(gameservers))
    assert not clashes, "ports claimed by more than one unit: %r" % (clashes,)


def test_the_shared_halo_port_does_not_hide_a_server_on_2303():
    """The allowance covers 2303 only as each server's own extra port.  The
    bug this block exists for - the MP server's game port ON 2303 - must still
    be a clash, or the allowance has swallowed the test."""
    class Roster:
        SERVERS = [dict(r) for r in gameservers.SERVERS]
    for row in Roster.SERVERS:
        if row["unit"] == "haloce-mp-server":
            row["port"] = row["join"] = 2303
    clashes = _clashes(_claimed_ports(Roster))
    assert 2303 in clashes
    assert clashes[2303]["haloce-mp-server"] == ["extra", "join", "port"]
    assert clashes[2303]["haloce-coop-server"] == ["extra"]


def test_halo_mp_is_two_ports_clear_of_the_coop_server():
    """The specific regression: no Halo server may sit on 2303, the port every
    Halo server binds for itself - so the MP server is two ports clear of the
    co-op server's 2302, on 2304, and the retail server clear of both on 2306.
    (Measured on haloceded.exe and on haloded.exe alike.)"""
    by_unit = {r["unit"]: r for r in gameservers.SERVERS}
    assert by_unit["haloce-coop-server"]["port"] == 2302
    assert by_unit["haloce-mp-server"]["port"] == 2304
    assert by_unit["halo-server"]["port"] == 2306
    halo = [r for r in gameservers.SERVERS if r.get("engine") == "halo"]
    assert {r["unit"] for r in halo} >= {
        "haloce-coop-server", "haloce-mp-server", "halo-server"}
    for row in halo:
        assert 2303 not in (row["port"], row.get("join")), (
            "%s is on 2303, which every haloceded.exe binds for itself" % row["unit"])
        assert 2303 in _EXTRA_PORTS.get(row["unit"], []), (
            "%s: declare the 2303 every Halo server binds, in _EXTRA_PORTS and "
            "_SHARED_EXTRA_PORTS, so the clash test can see it" % row["unit"])


# ---------------------------------------------------------------------------
# Every docker unit must be able to RESTART (2026-12-24)
#
# `docker run --rm --name X` exits 125, "container name is already in use",
# whenever X still exists, and a stop that timed out leaves it behind. That is
# not a theoretical risk: it took doom3-server down on 2026-12-23, and on
# 2026-12-24 the leftover sat in docker's Dead state where `rm -f` answers
# "removal already in progress" while Restart=always raced that removal and
# kept it from completing. The guard is therefore TWO ExecStartPre lines - a
# reclaim AND a wait - and a unit that has only the first one is the version
# that was measured to be insufficient.
#
# This is a unit-FILE test, so it also catches the next server somebody adds.
# ---------------------------------------------------------------------------

_UNITS_DIR = os.path.join(_GS_DIR, "units")


def _docker_units():
    out = []
    for name in sorted(os.listdir(_UNITS_DIR)):
        if not name.endswith(".service"):
            continue
        text = open(os.path.join(_UNITS_DIR, name)).read()
        if "docker run" in text or "docker stop" in text:
            out.append((name, text))
    return out


def test_there_are_docker_units_to_check():
    """A test that silently checks nothing passes forever."""
    assert len(_docker_units()) >= 10


@pytest.mark.parametrize("name,text", _docker_units(), ids=lambda v: v if isinstance(v, str) and v.endswith(".service") else "")
def test_a_docker_unit_reclaims_its_container_name_and_waits(name, text):
    import re
    m = re.search(r"^ExecStop=.*docker stop(?: -t \d+)? (\S+)\s*$", text, re.M)
    assert m, "%s: no `docker stop <name>` line, so the container name is unknown" % name
    container = m.group(1)

    pre = re.findall(r"^ExecStartPre=(.*)$", text, re.M)
    assert any("docker rm -f %s" % container in p for p in pre), (
        "%s does not reclaim the container name %s before starting - a leftover "
        "container makes `docker run --rm --name` exit 125 and the unit never "
        "comes back" % (name, container))
    assert any("docker inspect %s" % container in p for p in pre), (
        "%s reclaims %s but does not WAIT for the name: one `docker rm -f` is "
        "not enough, the removal can be in progress while the next `docker "
        "run` still fails" % (name, container))

    assert "TimeoutStopSec=" in text, (
        "%s has no TimeoutStopSec - the game under Wine does not exit on "
        "SIGTERM and `docker stop -t 10` needs room to finish inside systemd's "
        "stop timeout, or the container is SIGKILLed and left behind" % name)


# ---------------------------------------------------------------------------
# A unit file with no row on the board (2026-12-24)
#
# `cod2-server` was found `active` and `disabled`, answering a Q3 getstatus on
# UDP 28960, with no row in SERVERS at all. Both halves are faults and they
# compound: nothing on the status wall showed it, so its absence after a reboot
# would have looked like nothing at all. This file's own header says a server
# the board cannot see is worse than a missing one, because the board reads
# complete - so the general guard is that a unit file must either be on the
# board or be explicitly excused, by name, with a reason.
#
# Add to the excuse list ONLY something that is not a game server, and say why.
# An excuse for a thing that IS one renders a real outage as silence.
# ---------------------------------------------------------------------------

_UNITS_NOT_ON_THE_BOARD = {
    # not a game server
    "retro-autodeploy": "the library-sync service, not a game server",
    # a2s translation proxy; gameservers.py tracks the proxies separately,
    # in its own PROXIES table, not as a server row.
    "a2s-proxy-ts": "an a2s browser proxy - gameservers.py has a PROXIES table",
    # A deliberate rollback artefact. Its own Description says "ROLLBACK ONLY,
    # keep disabled" and it would fight unrealgold-server for the same port.
    "unrealgold227-server": "a disabled rollback unit for unrealgold-server",
}


def _repo_unit_files():
    return {n[:-len(".service")] for n in os.listdir(_UNITS_DIR)
            if n.endswith(".service")}


def test_every_unit_file_is_on_the_board_or_explicitly_excused():
    on_board = {r["unit"] for r in gameservers.SERVERS}
    orphans = _repo_unit_files() - on_board - set(_UNITS_NOT_ON_THE_BOARD)
    assert not orphans, (
        "unit file(s) with no row in gameservers.SERVERS, so a running server "
        "is invisible on the status wall and its absence after a reboot looks "
        "like nothing: %s. Add a row, or an entry to _UNITS_NOT_ON_THE_BOARD "
        "with the reason it is not a game server." % sorted(orphans))


def test_the_excuse_list_does_not_excuse_a_registered_server():
    """An excuse must never shadow a real row - that is how a server ends up
    both listed and excused, and the next person deletes the wrong one."""
    on_board = {r["unit"] for r in gameservers.SERVERS}
    both = on_board & set(_UNITS_NOT_ON_THE_BOARD)
    assert not both, "excused AND on the board: %s" % sorted(both)


def test_the_excuse_list_names_only_units_that_exist():
    """A stale excuse is dead weight that outlives the thing it excused."""
    stale = set(_UNITS_NOT_ON_THE_BOARD) - _repo_unit_files()
    assert not stale, (
        "excuse(s) for unit file(s) that no longer exist: %s" % sorted(stale))
