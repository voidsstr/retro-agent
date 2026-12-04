"""lan_check.py - a key meant for the GAME must not land in its map load.

Jedi Academy opens its Player Configuration menu on joining, and lan_check
closes it with ESC before its F10 shots and F9 quit. The ESC went at a fixed
55 s; on 12-04 (a slower CPU, a heavier config) it reached jamp.exe during the
map load, where ESC is CL_Disconnect_f: 'ERROR: Disconnected from server', the
server lost the player, and the soak FAILed in the harness (notes.json
gl_jka_soak). The ESC now waits for the SERVER's word that the client is in:
id Tech 3 reports ping 999 for a client that is not CS_ACTIVE yet.

These pin the scheduler (due_keys), the server read (server_active_humans) and
JKA's keys.
"""
import importlib.util
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
PATH = REPO / "scripts" / "benchmarks" / "lan_check.py"


@pytest.fixture(scope="module")
def lc():
    if not PATH.exists():
        pytest.skip(f"{PATH} not present")
    spec = importlib.util.spec_from_file_location("lan_check", PATH)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["lan_check"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_plain_keys_go_at_their_time_in_order(lc):
    keys = [(60, "F10"), (100, "F10"), (300, "F9")]
    due, left = lc.due_keys(keys, 59, None)
    assert due == [] and left == keys
    due, left = lc.due_keys(keys, 101, None)
    assert due == [("F10", None), ("F10", None)] and left == [(300, "F9")]


def test_the_1204_failure_a_gated_esc_waits_out_the_map_load(lc):
    """58 s in, the client still loading (the server has it at ping 999, so
    active_at is None): the old schedule sent ESC here."""
    keys = [(30, "ESC", "active"), (108, "F10"), (300, "F9")]
    due, left = lc.due_keys(keys, 58, None)
    assert due == [], "an ESC in the load disconnects the client"
    assert left == keys


def test_a_gated_key_goes_settle_seconds_after_the_client_is_in(lc):
    keys = [(30, "ESC", "active"), (108, "F10"), (300, "F9")]
    # the server first had the client active at 70 s
    assert lc.due_keys(keys, 72, 70)[0] == [], "inside the settle time"
    due, left = lc.due_keys(keys, 75, 70)
    assert due == [("ESC", None)]
    # every later key moves by the same 45 s, so the spacing holds
    assert left == [(153, "F10"), (345, "F9")]


def test_a_gated_key_that_never_opens_is_given_up_and_the_rest_still_go(lc):
    keys = [(30, "ESC", "active"), (108, "F10")]
    due, left = lc.due_keys(keys, 30 + lc.GATE_MAX, None)
    assert due == [] and left == keys
    due, left = lc.due_keys(keys, 31 + lc.GATE_MAX, None)
    assert due[0][0] == "ESC" and "never" in due[0][1]
    assert due[1:] == [("F10", None)] and left == []


def test_jka_gates_its_escape_and_keeps_its_shots_and_quit(lc):
    keys = lc.JediAcademyMP().host_keys("soak", 300, 4)
    assert keys[0][1:] == ("ESC", "active")
    assert [k for _, k, *g in keys[1:]] == ["F10"] * 4 + ["F9"]
    assert all(not g for _, _, *g in keys[1:])
    assert lc.JediAcademyMP().host_keys("timedemo", 300, 4) == []


def test_active_humans_leave_out_bots_and_clients_still_loading(lc, monkeypatch):
    class GS:
        reply = None

        def probe_q3(self, port, timeout, host):
            return self.reply
    gs = GS()
    monkeypatch.setattr(lc, "_load_gameservers", lambda: gs)
    jka = lc.JediAcademyMP()
    gs.reply = {"players": 4, "bots": 3, "loading": 1}
    assert lc.server_active_humans(jka, "192.168.1.132") == 0
    gs.reply = {"players": 4, "bots": 3, "loading": 0}
    assert lc.server_active_humans(jka, "192.168.1.132") == 1
    gs.reply = None
    assert lc.server_active_humans(jka, "192.168.1.132") is None
    assert lc.server_active_humans(jka, None) is None
