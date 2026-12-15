"""gameindex — the host half of the game/server favourites pipeline.

Covers the three places this can go quietly wrong:

  * the "only refresh if there are changes" contract, which is the whole point
    of the design and is invisible when it breaks -- a broken hash comparison
    just means every box gets rewritten every five minutes,
  * the favourites renderer, which must MERGE rather than overwrite (someone's
    r_mode/com_maxfps settings live in the same file) and must blank unused
    slots (a stale address otherwise haunts the in-game list forever), and
  * the status-reply parser, which had exactly this bug: it read the wrong
    line and reported "0 alive of 400" for servers that all answered.
"""
import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO / "scripts" / "gameindex"))

import db          # noqa: E402
import favorites   # noqa: E402
import masters     # noqa: E402


@pytest.fixture()
def con(tmp_path):
    c = db.connect(str(tmp_path / "t.db"))
    yield c
    c.close()


def srv(addr, players=4, ping=50, local=0, name=""):
    return {"addr": addr, "hostname": name or f"srv {addr}", "map": "q3dm6",
            "players": players, "maxplayers": 16, "ping_ms": ping,
            "gamename": "baseq3", "passworded": 0, "is_local": local,
            "source": "test"}


# --- the status parser that was silently dropping every Q3 server ------------

def test_q3_style_reply_is_parsed_from_the_right_line():
    # Real shape: header line, THEN the infostring, THEN player lines.
    data = (b"\xff\xff\xff\xffstatusResponse\n"
            b"\\mapname\\pro-q3dm6\\sv_hostname\\Test\\sv_maxclients\\16\n"
            b'5 42 "alpha"\n7 13 "bravo"\n')
    info, players = masters._split_status(data)
    assert info["mapname"] == "pro-q3dm6"
    assert info["sv_hostname"] == "Test"
    assert players == 2, "player LINES are counted, not a cvar"


def test_qw_style_reply_with_infostring_on_the_first_line_still_works():
    data = b"\xff\xff\xff\xffn\\hostname\\QW\\map\\dm4\\maxclients\\16\n1 2 \"x\"\n"
    info, players = masters._split_status(data)
    assert info["hostname"] == "QW" and info["map"] == "dm4"
    assert players == 1


def test_a_reply_with_no_infostring_is_not_mistaken_for_a_live_server():
    assert masters._split_status(b"\xff\xff\xff\xffgarbage\n") == ({}, 0)
    assert masters._split_status(b"") == ({}, 0)


def test_unsupported_engines_say_so_instead_of_returning_empty():
    # Tribes 2, not Unreal: Unreal gained a curated seed list (see below), so
    # it is no longer an example of an engine we cannot look at. The rule it
    # is testing is unchanged.
    rows, note = masters.discover("t2")
    assert rows == []
    assert "unsupported" in note, (
        "'we never looked' must not be reported the same as 'none found'")


def test_a_seeded_engine_never_claims_a_master_answered():
    # GameSpy is dead, so the Unreal list is a hand-kept set of addresses that
    # are probed like any other. That is a real discovery path, but the note
    # must say where the addresses came from - "17 alive of 18 listed" would
    # imply a master we do not have.
    spec = masters.ENGINES["unreal"]
    # Since 2026-12-15 the list is the seeds PLUS what the 333networks browser
    # lists, so the note has to name both rather than claiming either.
    assert spec["supported"] and spec.get("seeded")
    assert "seeded" in spec["where"] and "333networks" in spec["where"]
    assert spec["list"](), "the seed list must not be empty"


def test_an_engine_with_a_probe_but_no_list_says_which_it_is_missing():
    # GoldSrc has a working A2S probe (it verifies our own servers) and no
    # reachable master. Those are different halves and the note must not
    # suggest the probe is what is missing.
    rows, note = masters.discover("goldsrc")
    assert rows == [] and "unsupported" in note
    assert masters.ENGINES["goldsrc"]["probe"] is not None


# --- favourites rendering ----------------------------------------------------

def test_q3_render_writes_seta_server_slots():
    text, h = favorites.render("q3", [srv("1.2.3.4:27960"), srv("5.6.7.8:27961")])
    assert 'seta server1 "1.2.3.4:27960"' in text
    assert 'seta server2 "5.6.7.8:27961"' in text
    assert len(h) == 16


def test_unused_slots_are_blanked():
    text, _ = favorites.render("q3", [srv("1.2.3.4:27960")])
    assert 'seta server16 ""' in text, (
        "a stale address in an unwritten slot stays in the favourites list "
        "forever otherwise")


def test_existing_settings_are_preserved_and_our_block_replaced():
    existing = ('seta r_mode "4"\n'
                'seta com_maxfps "125"\n'
                f'{favorites.BEGIN}\n'
                'seta server1 "9.9.9.9:27960"\n'
                f'{favorites.END}\n')
    text, _ = favorites.render("q3", [srv("1.2.3.4:27960")], existing)
    assert 'seta r_mode "4"' in text, "someone tuned that; do not eat it"
    assert 'seta com_maxfps "125"' in text
    assert "9.9.9.9" not in text, "the old managed block must be replaced"
    assert text.count(favorites.BEGIN) == 1, "blocks must not accumulate"


def test_loose_seta_server_lines_outside_our_block_are_also_cleared():
    existing = 'seta server3 "6.6.6.6:27960"\nseta r_gamma "1"\n'
    text, _ = favorites.render("q3", [srv("1.2.3.4:27960")], existing)
    assert "6.6.6.6" not in text
    assert 'seta r_gamma "1"' in text


def test_rendering_is_stable_so_an_unchanged_list_produces_an_unchanged_hash():
    servers = [srv("1.2.3.4:27960"), srv("5.6.7.8:27961")]
    a = favorites.render("q3", servers)[1]
    b = favorites.render("q3", servers)[1]
    assert a == b, "an unstable hash would rewrite every box every cycle"


def test_a_different_server_list_changes_the_hash():
    a = favorites.render("q3", [srv("1.2.3.4:27960")])[1]
    b = favorites.render("q3", [srv("9.9.9.9:27960")])[1]
    assert a != b


def test_q2_uses_the_address_book_cvars():
    text, _ = favorites.render("q2", [srv("1.2.3.4:27910")])
    assert 'set adr0 "1.2.3.4:27910"' in text


def test_engine_without_a_writer_reports_why():
    # QuakeWorld, not GoldSrc: GoldSrc gained a writer once the format was
    # read out of the staged tree's own revSrvBrowser.dll.
    text, why = favorites.render("qw", [srv("1.2.3.4:27500")])
    assert text is None and "favourites store" in why


def test_target_path_lands_in_the_engine_subdir():
    p = favorites.target_path("q3", "C:\\Program Files\\Quake III Arena")
    assert p == "C:\\Program Files\\Quake III Arena\\baseq3\\autoexec.cfg"
    assert favorites.target_path("q3", "C:\\Quake3\\") == \
        "C:\\Quake3\\baseq3\\autoexec.cfg", "a trailing slash must not double up"


# --- the change-detection contract -------------------------------------------

def test_machine_hash_change_is_what_signals_a_reindex(con):
    assert db.record_machine(con, "10.0.0.1", index_hash="aaaa") is True
    assert db.record_machine(con, "10.0.0.1", index_hash="aaaa") is False, \
        "same hash must NOT report a change, or every pass re-pulls every box"
    assert db.record_machine(con, "10.0.0.1", index_hash="bbbb") is True


def test_applied_hash_round_trips(con):
    assert db.applied_hash(con, "10.0.0.1", "quake3", "C:\\Q3") is None
    db.record_applied(con, "10.0.0.1", "quake3", "C:\\Q3", "deadbeef")
    assert db.applied_hash(con, "10.0.0.1", "quake3", "C:\\Q3") == "deadbeef"


def test_replace_games_removes_what_is_no_longer_installed(con):
    db.replace_games(con, "10.0.0.1", [
        {"key": "quake3", "dir": "C:\\Q3", "engine": "q3"},
        {"key": "quake2", "dir": "C:\\Q2", "engine": "q2"}])
    assert len(db.games_for(con, ip="10.0.0.1")) == 2
    db.replace_games(con, "10.0.0.1", [
        {"key": "quake3", "dir": "C:\\Q3", "engine": "q3"}])
    rows = db.games_for(con, ip="10.0.0.1")
    assert len(rows) == 1 and rows[0]["game_key"] == "quake3", \
        "an uninstalled game must disappear, not linger"


# --- server selection --------------------------------------------------------

def test_local_servers_are_pinned_above_busier_internet_ones(con):
    db.upsert_servers(con, "q3", [
        srv("8.8.8.8:27960", players=30, ping=10),
        srv("192.168.1.132:27961", players=0, ping=1, local=1),
    ])
    best = db.best_servers(con, "q3")
    assert best[0]["addr"] == "192.168.1.132:27961", \
        "ours goes first even when empty - it is the one that is always joinable"


def test_one_host_cannot_eat_every_slot(con):
    # A big host runs eight ports of the same server; without the dedupe it
    # fills all 16 favourites with itself.
    db.upsert_servers(con, "q3", [srv(f"4.4.4.4:2796{i}", players=20 - i)
                                  for i in range(8)] +
                                 [srv("5.5.5.5:27960", players=5)])
    best = db.best_servers(con, "q3")
    hosts = [r["addr"].rsplit(":", 1)[0] for r in best]
    assert len(hosts) == len(set(hosts)), "must be deduped by host IP"
    assert "5.5.5.5" in hosts


def test_empty_internet_servers_are_not_offered(con):
    db.upsert_servers(con, "q3", [srv("8.8.8.8:27960", players=0)])
    assert db.best_servers(con, "q3") == [], \
        "the request was servers WITH players on them"


# ==========================================================================
# The four servers the fleet gained on 2026-08-31, and the NetQuake probe
# --------------------------------------------------------------------------

import struct as _struct

sys.path.insert(0, str(REPO / "scripts" / "gameindex"))
import sync as _sync   # noqa: E402


def _nq_reply(hostname, level, cur, mx, kind=0x83):
    body = (bytes([kind]) + b"0.0.0.0:26000\x00" + hostname.encode() + b"\x00"
            + level.encode() + b"\x00" + bytes([cur, mx, 3]))
    return _struct.pack(">I", 0x80000000 | (len(body) + 4)) + body


def test_nq_probe_sends_the_control_packet(monkeypatch):
    """A NetQuake server ignores `getstatus` and `status` in silence. Sending
    either would mark the fleet's own quake1-server down on every pass while
    it is perfectly healthy -- and it is pinned into favourites regardless,
    which is precisely how a permanent false alarm becomes background noise."""
    seen = {}

    def fake(host, port, payload, timeout=None, reads=None):
        seen["payload"] = payload
        return _nq_reply("NSC Retro Fleet Arena (Quake)", "e1m1", 2, 16), 3.0

    monkeypatch.setattr(masters, "_udp", fake)
    row = masters._nq_probe("192.168.1.132:26000")
    assert seen["payload"][4] == 0x02                 # CCREQ_SERVER_INFO
    assert b"getstatus" not in seen["payload"]
    assert seen["payload"][5:11] == b"QUAKE\x00"
    assert row["hostname"] == "NSC Retro Fleet Arena (Quake)"
    assert row["map"] == "e1m1"
    assert row["players"] == 2 and row["maxplayers"] == 16
    assert row["gamename"] == "netquake"


def test_nq_probe_is_wired_even_though_discovery_is_not():
    """`supported: False` is about the MASTER, not about our own server. If the
    probe goes back to None the sync pass pins quake1-server with an invented
    row and reports it down forever."""
    spec = masters.ENGINES["nq"]
    assert spec["probe"] is masters._nq_probe
    assert spec["list"] is None          # no NetQuake master exists
    assert spec["supported"] is False
    assert "master" in spec["why"]


def test_nq_probe_rejects_a_wrong_reply_type(monkeypatch):
    monkeypatch.setattr(masters, "_udp",
                        lambda *a, **k: (_nq_reply("x", "y", 0, 8, kind=0x81), 1.0))
    assert masters._nq_probe("192.168.1.132:26000") is None


def test_the_new_local_servers_are_declared():
    """A server that runs but is not in LOCAL_SERVERS is never pinned into any
    box's favourites and never appears in `sync.py --status`."""
    by_port = {s["port"]: s for s in _sync.LOCAL_SERVERS}
    for port, engine, gamename in ((26000, "nq", "netquake"),
                                   (27962, "q3", "missionpack"),
                                   (29070, "q3", "base"),
                                   (20100, "q3", "sof2mp")):
        assert port in by_port, port
        assert by_port[port]["engine"] == engine
        assert by_port[port]["gamename"] == gamename
        assert masters.ENGINES[engine]["probe"] is not None, engine


def test_every_local_server_has_a_probe():
    """Otherwise probe_local_servers() records it as `down` on every pass."""
    for spec in _sync.LOCAL_SERVERS:
        engine = spec["engine"]
        assert engine in masters.ENGINES, engine
        assert masters.ENGINES[engine]["probe"] is not None, engine


def test_team_arena_is_not_offered_to_a_baseq3_client():
    """All fourteen servers sit on one IP. `gamename` is the only thing that
    keeps a Quake III box from being handed the Team Arena address, which
    connects and is then rejected."""
    q3a = next(s for s in _sync.LOCAL_SERVERS if s["port"] == 27961)
    ta = next(s for s in _sync.LOCAL_SERVERS if s["port"] == 27962)
    assert q3a["gamename"] == "baseq3"
    assert ta["gamename"] == "missionpack"
    assert "baseq3" in favorites.TITLES["quake3"]["accepts"]
    assert "missionpack" not in favorites.TITLES["quake3"]["accepts"]


def test_unwritable_reasons_do_not_deny_a_server_that_now_exists():
    """These strings are read by a human deciding what to do next, so a reason
    that is factually stale ('no fleet server') is worse than no reason."""
    for key in ("sof2", "jka", "quake"):
        why = favorites.UNWRITABLE[key]
        assert "no fleet" not in why.lower(), key
        assert "192.168.1.132" in why, key
