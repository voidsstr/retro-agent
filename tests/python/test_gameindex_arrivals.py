"""The favourites agent writes a box when it COMES UP, not at the next pass.

User, 2026-12-19: "make sure that sync always works and syncs at least when
the computer boots and every 15 min after that." The full pass runs every five
minutes, but a box that booted just after one waited up to five minutes plus a
pass before its games had any favourites. Between passes the daemon now sweeps
for arrivals (`ArrivalWatch`) and writes each new box at once from the server
table the last pass built (`run_once(refresh=False)`).

The negative paths are the point: a booting box is the one most likely to be
BUSY (autodeploy starts a GAMESYNC) or still building its first game index, so
"we ran a pass for it" must not count as "it was written". It stays due and is
retried every tick until a pass leaves it fully written.

Run: pytest tests/python/test_gameindex_arrivals.py
"""

import asyncio
import importlib.util
import sys
from pathlib import Path

import pytest

_GI = Path(__file__).resolve().parent.parent.parent / "scripts" / "gameindex"
sys.path.insert(0, str(_GI))
sys.path.insert(0, str(_GI.parent.parent))


def _load(name):
    spec = importlib.util.spec_from_file_location(name, _GI / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


sync = _load("sync")
status = _load("status")

A, B = "192.168.1.110", "192.168.1.243"


def _report(**kw):
    r = status.new_report()
    r.update(kw)
    return r


# --- ArrivalWatch -------------------------------------------------------------

def test_a_box_that_appears_is_due():
    w = sync.ArrivalWatch()
    w.full_pass([A], [A])
    assert w.saw([A, B], 1.0) == [B]
    assert set(w.due) == {B}


def test_a_box_already_up_is_not_due_again():
    w = sync.ArrivalWatch()
    w.full_pass([A], [A])
    w.saw([A], 1.0)
    assert w.saw([A], 2.0) == []
    assert not w.due


def test_a_reboot_makes_the_box_due_again():
    # Down at one sweep, up at the next: that is a reboot, and the box gets
    # written again (GAMESYNC at boot may have put the library's file back).
    w = sync.ArrivalWatch()
    w.full_pass([A], [A])
    w.saw([], 1.0)
    assert w.saw([A], 2.0) == [A]
    assert A in w.due


def test_due_until_written_not_until_tried():
    w = sync.ArrivalWatch()
    w.full_pass([], [])
    w.saw([B], 1.0)
    # an arrival pass ran but the box was BUSY: nothing calls written()
    w.saw([B], 2.0)
    assert B in w.due
    w.written(B)
    assert B not in w.due


def test_a_box_that_goes_away_unwritten_is_dropped():
    w = sync.ArrivalWatch()
    w.saw([B], 1.0)
    w.saw([], 2.0)
    assert not w.due


def test_full_pass_clears_only_what_it_wrote():
    w = sync.ArrivalWatch()
    w.saw([A, B], 1.0)
    w.full_pass([A, B], [A])           # B was BUSY in the full pass too
    assert set(w.due) == {B}


# --- arrival_done: "ran" is not "written" -------------------------------------

def test_clean_arrival_pass_is_done():
    r = _report(machines=[{"ip": A, "note": "unchanged (hash 1)"}])
    r["writes"]["wrote"] = 3
    assert sync.arrival_done(r)


def test_busy_is_not_done():
    r = _report(machines=[{"ip": B, "note": "unchanged (hash 1)"}])
    r["writes"]["busy"] = 1
    assert not sync.arrival_done(r)


def test_still_indexing_is_not_done():
    r = _report(machines=[{"ip": B, "note": "agent index still pending"}])
    assert not sync.arrival_done(r)


def test_unreachable_is_not_done():
    r = _report(machines=[{"ip": B, "note": "ERROR TimeoutError: x"}],
                errors=[f"{B}: ERROR TimeoutError: x"])
    assert not sync.arrival_done(r)


def test_done_ips_excludes_busy_and_errored_boxes():
    r = _report(agents=[A, B, "192.168.1.123"],
                machines=[{"ip": A, "note": "unchanged"},
                          {"ip": B, "note": "unchanged"},
                          {"ip": "192.168.1.123", "note": "ERROR x"}],
                busy=[f"{B}/*: BUSY: GAMESYNC is copying on this box"])
    assert sync._done_ips(r) == [A]


# --- run_once(refresh=False) reuses the server table ---------------------------

def test_arrival_pass_does_not_requery_masters(monkeypatch, tmp_path):
    calls = []
    real_connect = sync.db.connect
    monkeypatch.setattr(sync.db, "connect",
                        lambda *a, **k: real_connect(str(tmp_path / "x.db")))
    monkeypatch.setattr(sync, "refresh_servers",
                        lambda *a, **k: calls.append("masters") or {})
    monkeypatch.setattr(sync, "probe_local_servers",
                        lambda *a, **k: calls.append("local") or (0, []))

    async def fake_refresh(con, ip, force=False):
        return (False, None, "unchanged (hash 1)")

    async def fake_push(con, ip, dry_run=False):
        return [("quake3", "q3", "unchanged: x")]

    monkeypatch.setattr(sync, "refresh_machine", fake_refresh)
    monkeypatch.setattr(sync, "push_favorites", fake_push)
    r = asyncio.run(sync.run_once(only_ip=A, refresh=False))
    assert calls == []
    assert r["writes"]["unchanged"] == 1
    assert sync.arrival_done(r)

