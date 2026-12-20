"""A benchmark round can keep retro-autodeploy off its box - and only for as long as it says.

2026-12-19, .124: autodeploy answered three new library titles with GAMESYNC RESET +
START on the Voodoo 5 6000 at 20:45, in the middle of a DOOM 3 benchmark round whose
own clean reboot had just brought the box back. Two cells ran during the sync and
nothing on either row said so. scripts/fleet/deployhold.py writes a hold that
autodeploy honours; v56k_aa_round writes one before its reboot, refreshes it before
each cell and releases it on every exit. A hold EXPIRES by itself, so a crashed round
cannot keep a box from its games.
"""
import asyncio
import importlib.util
import json
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "fleet"))
import deployhold as dh  # noqa: E402


def test_a_hold_is_written_whole_and_read_back(tmp_path):
    rec = dh.hold("192.168.1.124", 30, by="t pid 1", why="round", hold_dir=str(tmp_path), now=1000.0)
    assert rec["until"] == 1000.0 + 1800.0
    got, why = dh.read("192.168.1.124", str(tmp_path), now=1001.0)
    assert got == json.loads((tmp_path / "192.168.1.124.json").read_text()) and why == ""
    assert not list(tmp_path.glob("*.tmp"))            # written by rename, never half a file


def test_an_expired_hold_holds_nothing_and_says_whose_it_was(tmp_path):
    dh.hold("192.168.1.124", 1, by="round pid 7", hold_dir=str(tmp_path), now=1000.0)
    got, why = dh.read("192.168.1.124", str(tmp_path), now=1000.0 + 61)
    assert got is None and "expired" in why and "round pid 7" in why


def test_a_hold_names_one_box_and_a_garbled_one_holds_nothing(tmp_path):
    dh.hold("192.168.1.124", 30, by="x", hold_dir=str(tmp_path))
    assert dh.read("192.168.1.143", str(tmp_path)) == (None, "no hold")
    (tmp_path / "192.168.1.9.json").write_text("{not json")
    got, why = dh.read("192.168.1.9", str(tmp_path))
    assert got is None and "unreadable" in why
    (tmp_path / "192.168.1.8.json").write_text(json.dumps({"ip": "192.168.1.124", "until": 9e12}))
    got, why = dh.read("192.168.1.8", str(tmp_path))     # a copied file naming another box
    assert got is None and "malformed" in why


def test_a_hold_cannot_be_endless_or_a_path(tmp_path):
    for bad in (0, -5, dh.MAX_MINUTES + 1):
        with pytest.raises(ValueError):
            dh.hold("192.168.1.124", bad, by="x", hold_dir=str(tmp_path))
    for bad in ("../x", "a/b", "..", ""):
        with pytest.raises(ValueError):
            dh.hold(bad, 5, by="x", hold_dir=str(tmp_path))


def test_one_job_never_lifts_another_jobs_hold(tmp_path):
    dh.hold("192.168.1.124", 30, by="round pid 1", hold_dir=str(tmp_path))
    assert dh.release("192.168.1.124", str(tmp_path), by="round pid 2") is False
    assert dh.read("192.168.1.124", str(tmp_path))[0] is not None
    assert dh.release("192.168.1.124", str(tmp_path), by="round pid 1") is True
    assert dh.read("192.168.1.124", str(tmp_path)) == (None, "no hold")
    assert dh.release("192.168.1.124", str(tmp_path)) is False     # nothing left to remove


# --- autodeploy honours it --------------------------------------------------------------

def _load_autodeploy():
    spec = importlib.util.spec_from_file_location("autodeploy_hold_t", REPO / "scripts" / "fleet" / "autodeploy.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_autodeploy_leaves_a_held_box_alone_and_syncs_it_once_the_hold_goes(tmp_path, monkeypatch, capsys):
    ad = _load_autodeploy()
    calls = []
    good = {"state": "done", "failed_files": 0, "titles_done": 1, "titles_gated": 0,
            "titles_skipped": 0, "titles_total": 1}

    async def sweep(ips, expected=(), timeout=8.0):
        return {"192.168.1.124": "OK V5 Win5.1"} if "192.168.1.124" in ips else {}

    async def identify(ip, timeout=8.0):
        calls.append(("HWPROFILE", ip))
        return {"hostname": "V5", "host_policy": {"modern": False, "managed": True}}

    async def gamesync_status(ip, timeout=8.0):
        calls.append(("STATUS", ip))
        return True, {"state": "done"}, ""

    async def sync(ip, timeout=20.0, wait=True):
        calls.append(("SYNC", ip))
        return dict(good), {"t0": time.monotonic(), "saw": False, "library": ad.LIBRARY_UNC}

    for name, fn in (("sweep", sweep), ("identify", identify), ("gamesync_status", gamesync_status), ("sync", sync)):
        monkeypatch.setattr(ad, name, fn)
    holds = tmp_path / "holds"
    dh.hold("192.168.1.124", 30, by="v56k_aa_round.py pid 9", why="benchmark round cfg 5", hold_dir=str(holds))
    a = ad.parse_args(["--state", str(tmp_path / "state.json"), "--hold-dir", str(holds),
                       "--boxes", "192.168.1.124", "--no-discover"])
    w = ad.Watch(roster={})
    asyncio.run(ad.pass_once(a, w, ["T1"], "0", {}))
    assert calls == [], calls                  # not even HWPROFILE or a STATUS while it is held
    out = capsys.readouterr().out
    assert "v56k_aa_round.py pid 9 holds 192.168.1.124 until" in out and "benchmark round cfg 5" in out
    dh.release("192.168.1.124", str(holds))
    asyncio.run(ad.pass_once(a, w, ["T1"], "0", {}))
    assert ("SYNC", "192.168.1.124") in calls
