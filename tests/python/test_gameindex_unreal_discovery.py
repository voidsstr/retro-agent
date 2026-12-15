"""The Unreal family's internet discovery after OpenSpy's master vanished
(2026-12-15).

`utmaster.openspy.net` stopped resolving - NXDOMAIN at 1.1.1.1 and 8.8.8.8,
while openspy.net itself resolves - so every pass listed 0 UT2004 servers and
every box's UT2004 favourites held the fleet server alone. Nothing said so:
"the master returned no addresses" and "the master no longer exists" read the
same from one host.

Two sources replace it, both measured on 2026-12-15:
  * UT2004: master.333networks.com:28902 answers the SAME Epic TCP master
    protocol - 614 servers listed, 513 alive;
  * UT99 / Unreal Gold / Deus Ex: the 333networks browser pages
    (/s/<gamename>, `;p=N`), 489 addresses, 478 alive - the hand-kept seeds
    stay in the list because a curated address is kept while it is empty and a
    discovered one is not.

UT2003 deliberately has neither: 333networks does not track it.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "scripts"))
from gameindex import favorites, masters  # noqa: E402


def test_a_dead_master_falls_through_to_the_next_one():
    calls = []

    def fake(engine, host=None, port=None, timeout=15.0):
        calls.append(host)
        return ["1.2.3.4:7777"] if host == "master.333networks.com" else []

    real = masters._ut2_master_list
    try:
        masters._ut2_master_list = fake
        assert masters._ut2_master_list_any("ut2k4") == ["1.2.3.4:7777"]
    finally:
        masters._ut2_master_list = real
    assert calls[0] == "utmaster.openspy.net", "OpenSpy is still asked first"
    assert "master.333networks.com" in calls


def test_every_master_dead_is_an_empty_list_not_an_exception():
    real = masters._ut2_master_list
    try:
        masters._ut2_master_list = lambda *a, **k: []
        assert masters._ut2_master_list_any("ut2k3") == []
    finally:
        masters._ut2_master_list = real


PAGE1 = ('<a href="/ut/131.255.229.170:7777">x</a>'
         '<a href="/ut/24.202.188.149:7777">y</a>'
         '<a href="/ut/notanaddress">z</a>')
PAGE2 = '<a href="/ut/81.15.179.188:7777">a</a>'


def _serve(pages):
    """Stand in for urllib: hand back one canned page per request, in order."""
    import io
    import urllib.request
    seen = []

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=0):
        seen.append(req.full_url)
        i = min(len(seen) - 1, len(pages) - 1)
        return Resp(pages[i].encode())

    real = urllib.request.urlopen
    urllib.request.urlopen = fake_urlopen
    return real, seen


def test_the_browser_pages_yield_addresses_and_nothing_else():
    import urllib.request
    real, seen = _serve([PAGE1, PAGE2])
    try:
        out = masters._333_list("ut", pages=4)
    finally:
        urllib.request.urlopen = real
    assert out == ["131.255.229.170:7777", "24.202.188.149:7777",
                   "81.15.179.188:7777"]
    # Page 3 repeated page 2, which yields nothing new, so paging stopped
    # there instead of walking to the limit.
    assert len(seen) == 3, seen


def test_a_repeated_page_does_not_loop_to_the_page_limit():
    import urllib.request
    real, seen = _serve([PAGE1])
    try:
        masters._333_list("ut", pages=8)
    finally:
        urllib.request.urlopen = real
    assert len(seen) == 2


def test_the_seeds_stay_at_the_front_of_the_unreal_list():
    real = masters._333_list
    try:
        masters._333_list = lambda game, **k: ["9.9.9.9:7777"]
        out = masters._unreal_list()
    finally:
        masters._333_list = real
    assert out[:len(masters.UNREAL_SEEDS)] == list(masters.UNREAL_SEEDS)
    assert out.count("9.9.9.9:7777") == 1, "one row per address, three games"


def test_the_engine_1_probe_takes_all_three_games_and_no_others():
    seen = {}

    def fake(addr, want_gamename=None, query_port=0):
        seen["want"] = want_gamename
        return {"gamename": seen["reply"], "addr": addr}

    real = masters._gamespy_probe
    try:
        masters._gamespy_probe = fake
        for g in ("ut", "unreal", "deusex"):
            seen["reply"] = g
            assert masters._unreal_probe("1.2.3.4:7777") is not None, g
        for g in ("mohaa", "serioussam", ""):
            seen["reply"] = g
            assert masters._unreal_probe("1.2.3.4:7777") is None, g
    finally:
        masters._gamespy_probe = real
    assert seen["want"] is None, "the probe no longer filters to UT99 alone"


def test_unreal_gold_can_never_be_handed_a_ut99_server():
    """The `unreal` bucket holds three games; without strict_accepts a
    DISCOVERED (non-curated) UT99 row reaches Unreal Gold and Deus Ex, whose
    clients cannot join it. That is why all four UE titles are strict."""
    for key in ("ut99", "unreal", "ut2004", "ut2003"):
        spec = favorites.TITLES[key]
        assert spec.get("strict_accepts"), key
        assert spec["accepts"], key
