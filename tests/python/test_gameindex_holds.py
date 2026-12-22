"""The favourites agent leaves a HELD box alone (scripts/fleet/deployhold.py).

Measured 2026-12-22 during the Half-Life campaign on .243
(voodoo-cleanroom/voodoo2/results/hl1222/host_contacts.json): `deployhold` kept only
retro-autodeploy off the box, and this agent reached it inside 10 to 20 of the 28 timed demos -
a five-minute pass that probes the box, asks GAMEINDEX HASH and reads its favourites files, and
between passes an arrival sweep that connects to every address on the /24 every 30 s. A timed
run must not be poked, and a benchmark that is rewriting a game's config (the V5 bench does, for
UT99's ini) must not get favourites merged into it under its feet.

So a held box now gets nothing: not the sweep's TCP connect, not an index probe, not a read or a
write. The negative paths are the point - an expired, malformed or unreadable hold holds nothing
(deployhold.read decides), so a crashed job cannot keep a box from its favourites for ever.

Run: pytest tests/python/test_gameindex_holds.py
"""

import asyncio
import importlib.util
import json
import re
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

HELD, FREE = "192.168.1.243", "192.168.1.110"


@pytest.fixture
def holds(tmp_path, monkeypatch):
    d = tmp_path / "holds"
    d.mkdir()
    monkeypatch.setattr(sync, "HOLD_DIR", str(d))
    return d


def _hold(d, ip, minutes=30, why="timed demo"):
    return sync.deployhold.hold(ip, minutes, "test", why, hold_dir=str(d))


# --- held_boxes: what counts as a hold ------------------------------------------

def test_a_live_hold_is_found(holds):
    _hold(holds, HELD)
    got = sync.held_boxes()
    assert list(got) == [HELD]
    assert got[HELD]["why"] == "timed demo"


def test_no_hold_dir_means_nothing_held(tmp_path, monkeypatch):
    monkeypatch.setattr(sync, "HOLD_DIR", str(tmp_path / "absent"))
    assert sync.held_boxes() == {}


def test_an_expired_hold_holds_nothing(holds):
    rec = _hold(holds, HELD, minutes=1)
    assert sync.held_boxes(now=rec["until"] + 1) == {}
    assert list(sync.held_boxes(now=rec["until"] - 1)) == [HELD]


def test_a_malformed_or_unreadable_hold_holds_nothing(holds):
    (holds / f"{HELD}.json").write_text("{not json")
    (holds / f"{FREE}.json").write_text(json.dumps({"ip": "10.0.0.1", "until": 9e12}))
    (holds / "README.txt").write_text("not a hold")
    assert sync.held_boxes() == {}


# --- the sweep never connects to a held box --------------------------------------

def test_live_agents_does_not_connect_to_an_excluded_box(monkeypatch):
    tried = []

    class FakeSock:
        def settimeout(self, t):
            pass

        def connect(self, addr):
            tried.append(addr[0])
            if addr[0] not in (HELD, FREE):
                raise OSError("refused")

        def close(self):
            pass

    monkeypatch.setattr(sync.socket, "socket", lambda *a, **k: FakeSock())
    up = sync.live_agents(exclude={HELD: {}})
    assert up == [FREE]
    assert HELD not in tried
    assert len(tried) == 252          # .2-.254 less the one held box
    # and the old behaviour (no exclude) still reaches both
    tried.clear()
    assert sync.live_agents() == [FREE, HELD]
    assert HELD in tried


def test_every_sweep_in_the_agent_passes_the_holds():
    """A new call site that sweeps without `exclude=` would poke held boxes again."""
    src = (_GI / "sync.py").read_text()
    calls = [m.group(0) for m in re.finditer(r"live_agents\([^)]*\)", src)
             if not src[max(0, m.start() - 4):m.start()].endswith("def ")]
    assert calls, "no live_agents call found"
    for c in calls:
        assert "exclude=" in c, f"a sweep without the holds: {c}"


# --- a pass skips a held box entirely ---------------------------------------------

@pytest.fixture
def fake_pass(monkeypatch, tmp_path):
    seen = {"refresh": [], "push": [], "sweep_exclude": None}
    real_connect = sync.db.connect
    monkeypatch.setattr(sync.db, "connect",
                        lambda *a, **k: real_connect(str(tmp_path / "x.db")))
    monkeypatch.setattr(sync, "refresh_servers", lambda *a, **k: {})
    monkeypatch.setattr(sync, "probe_local_servers", lambda *a, **k: (0, []))

    async def fake_refresh(con, ip, force=False):
        seen["refresh"].append(ip)
        return (False, None, "unchanged (hash 1)")

    async def fake_push(con, ip, dry_run=False):
        seen["push"].append(ip)
        return [("quake3", "q3", "unchanged: x")]

    def fake_sweep(exclude=()):
        seen["sweep_exclude"] = set(exclude)
        return [ip for ip in (FREE, HELD) if ip not in set(exclude)]

    monkeypatch.setattr(sync, "refresh_machine", fake_refresh)
    monkeypatch.setattr(sync, "push_favorites", fake_push)
    monkeypatch.setattr(sync, "live_agents", fake_sweep)
    return seen


def test_an_arrival_pass_for_a_held_box_touches_nothing(holds, fake_pass):
    _hold(holds, HELD)
    r = asyncio.run(sync.run_once(only_ip=HELD, refresh=False))
    assert fake_pass["refresh"] == [] and fake_pass["push"] == []
    assert r["agents"] == []
    assert [h["ip"] for h in r["held"]] == [HELD]
    assert r["held"][0]["why"] == "timed demo"


def test_a_full_pass_sweeps_around_the_held_box(holds, fake_pass):
    _hold(holds, HELD)
    r = asyncio.run(sync.run_once(refresh=False))
    assert fake_pass["sweep_exclude"] == {HELD}
    assert fake_pass["refresh"] == [FREE]
    assert HELD not in fake_pass["push"]
    assert r["agents"] == [FREE]


def test_with_no_hold_the_box_is_written_as_before(holds, fake_pass):
    r = asyncio.run(sync.run_once(only_ip=HELD, refresh=False))
    assert fake_pass["refresh"] == [HELD] and fake_pass["push"] == [HELD]
    assert r["held"] == []
    assert sync.arrival_done(r)


def test_a_released_hold_lets_the_box_back_in(holds, fake_pass):
    _hold(holds, HELD)
    asyncio.run(sync.run_once(only_ip=HELD, refresh=False))
    assert fake_pass["push"] == []
    sync.deployhold.release(HELD, hold_dir=str(holds))
    asyncio.run(sync.run_once(only_ip=HELD, refresh=False))
    assert fake_pass["push"] == [HELD]


def test_a_box_whose_hold_ends_counts_as_arriving():
    """Held boxes drop out of the sweep, so the first sweep after the hold ends sees the box as
    new and writes it at once - not at the next five-minute pass."""
    w = sync.ArrivalWatch()
    w.full_pass([FREE, HELD], [FREE, HELD])
    assert w.saw([FREE], 1.0) == []           # held: not swept, not due
    assert HELD not in w.due
    assert w.saw([FREE, HELD], 2.0) == [HELD]  # released: arrives
    assert HELD in w.due
