"""A UE1 ini the game saved as UTF-16 is merged as UTF-16, never as latin-1.

Found on .124, 2026-12-20, when H8's first Unreal Gold cell sat at the game's
first-run "Video Configuration" wizard. The favourites agent had written
internet server names with latin-1 characters ("\xff Tom's \xff Sniper
Deathmatch") into Unreal.ini. The game's next save was UTF-16LE with a BOM.
The agent read that file back as latin-1, and str.splitlines() broke each
0D 00 0A 00 in two. It joined the pieces with CR LF, appended its own section
in ASCII, and wrote the result back. The game then read a BOM'd file that
parsed to nothing, so FirstRun was gone. Proven by the fingerprint the agent
staged for FAVAPPLY: 21458:57fa17a2 is exactly the clean UTF-16 save
reconstructed from the damaged file (scripts/gameindex/cfgtext.py).

Fixes pinned here:
* scripts/gameindex/cfgtext.py decodes by BOM, encodes back the same way, and
  names a file that is already damaged (`mixed`).
* sync.read_existing_coded reads that way; the push writes the merge back in
  the file's own codec and REFUSES a mixed file.
* favorites: a UE1 favourites label is ASCII only, so our labels are never
  what turns the ini into UTF-16. An existing non-ASCII label is rewritten
  once.
"""
import asyncio
import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO / "scripts" / "gameindex"))
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import cfgtext     # noqa: E402
import db          # noqa: E402
import favorites   # noqa: E402
import sync        # noqa: E402
from test_patch_favourites import FakeBox, notes, push, srow  # noqa: E402

UG_DIR = r"C:\Games\UnrealGold\System"
UG_INI = UG_DIR + r"\Unreal.ini"

# What Unreal Gold 226 saves, in the shape it saves it (CR LF, the favourites
# list terminated by one empty entry), with the latin-1 server names that made
# it save as Unicode.
GAME_SAVE = ("[URL]\r\nProtocol=unreal\r\nMap=Index.unr\r\n\r\n"
             "[FirstRun]\r\nFirstRun=226\r\n\r\n"
             "[Engine.Engine]\r\nGameRenderDevice=GlideDrv.GlideRenderDevice\r\n\r\n"
             "[UBrowser.UBrowserFavoritesFact]\r\nFavoriteCount=2\r\n"
             "Favorites[0]=\xff Tom's \xff Sniper Deathmatch\\192.255.71.185\\11010\\False\r\n"
             "Favorites[1]=<\xdcdU C\xd9hn\\138.197.83.120\\7778\\False\r\n"
             "Favorites[2]=\r\n\r\n"
             "[WinDrv.WindowsClient]\r\nFullscreenViewportX=1280\r\n")


def utf16(text):
    return b"\xff\xfe" + text.encode("utf-16-le")


def old_merge(raw):
    """The pre-fix path, byte for byte: latin-1, splitlines, CR LF re-join."""
    text = raw.decode("latin-1")
    return ("\n".join(text.splitlines()) + "\n").replace("\n", "\r\n") \
        .encode("latin-1", "replace")


# --- cfgtext ------------------------------------------------------------------

def test_every_codec_round_trips_exact_bytes():
    ansi = bytes(range(256))
    assert cfgtext.encode(*cfgtext.decode(ansi)) == ansi
    assert cfgtext.decode(ansi)[1] == cfgtext.ANSI
    u16 = utf16(GAME_SAVE) + "\ud800".encode("utf-16-le", "surrogatepass")
    text, codec = cfgtext.decode(u16)
    assert codec == cfgtext.UTF16LE and "FirstRun=226" in text
    assert cfgtext.encode(text, codec) == u16
    u8 = b"\xef\xbb\xbf[A]\r\nk=\xc3\xa9\xff\r\n"
    assert cfgtext.encode(*cfgtext.decode(u8)) == u8


def test_the_old_merge_produced_the_damage_seen_on_124_and_mixed_names_it():
    raw = utf16(GAME_SAVE)
    assert cfgtext.mixed(*cfgtext.decode(raw)) is None, "a clean save is clean"
    broken = old_merge(raw)
    # the exact byte pattern of .124's Unreal.ini: every CR LF split in two
    assert b"\r\n\x00\r\n\x00" in broken and b"\r\x00\n\x00" not in broken
    why = cfgtext.mixed(*cfgtext.decode(broken))
    assert why and "not CR LF pairs" in why
    # ...and the old path DID treat it as ANSI text it could merge into
    assert old_merge(broken)[:2] == b"\xff\xfe"
    # a UTF-16 file that lost its BOM is named too
    assert "no byte-order mark" in cfgtext.mixed(*cfgtext.decode(raw[2:]))
    assert cfgtext.mixed(*cfgtext.decode(raw[:-1])).startswith("a UTF-16 file")


# --- favourites: the merge itself ---------------------------------------------

def unreal_row(addr, name):
    host, port = addr.split(":")
    return {"addr": addr, "hostname": name, "query_port": int(port) + 1,
            "players": 2, "maxplayers": 16, "ping_ms": 30, "gamename": "unreal"}


SERVERS = [unreal_row("192.168.1.132:7807", "NSC Retro Fleet Arena (Unreal Gold)"),
           unreal_row("192.255.71.185:11009", "\xff Tom's \xff Sniper Deathmatch")]


def test_a_merge_into_a_utf16_save_replaces_the_games_own_section():
    text, codec = cfgtext.decode(utf16(GAME_SAVE))
    merged, _ = favorites.render("unreal", SERVERS, text, key="unreal")
    out = cfgtext.encode(merged.replace("\n", "\r\n"), codec)
    back, back_codec = cfgtext.decode(out)
    assert back_codec == cfgtext.UTF16LE and cfgtext.mixed(back, back_codec) is None
    assert back.count("[UBrowser.UBrowserFavoritesFact]") == 1, "replaced, not appended"
    assert "FirstRun=226" in back and "FullscreenViewportX=1280" in back
    assert "FavoriteCount=2" in back
    # the old path appended a second, ASCII section the game never reads
    old = old_merge(utf16(GAME_SAVE)).decode("latin-1")
    assert favorites.render("unreal", SERVERS, old, key="unreal")[0].count(
        "[UBrowser.UBrowserFavoritesFact]") == 1
    assert "[\x00U\x00B\x00r\x00o\x00w\x00s\x00e\x00r\x00" in old, \
        "the old read could not see the game's own section at all"


def test_unreal_labels_are_ascii_so_ours_never_turn_the_ini_to_utf16():
    merged, _ = favorites.render("unreal", SERVERS, "[FirstRun]\nFirstRun=226\n", key="unreal")
    block = merged[merged.index("[UBrowser.UBrowserFavoritesFact]"):]
    assert all(ord(ch) < 0x80 for ch in block), block
    assert "y Tom's y Sniper Deathmatch\\192.255.71.185\\11010\\False" in block
    # the shared label rule still keeps latin-1 for the engines that do not convert
    assert favorites.clean_label("\xff x") == "\xff x"
    assert favorites.clean_label("\xff x", ascii_only=True) == "y x"
    assert favorites.clean_label("J\xd7mr \xbd", ascii_only=True) == "J mr 1 2"


def test_a_non_ascii_label_already_on_a_box_is_rewritten_once_then_settles():
    on_box = ("[FirstRun]\r\nFirstRun=226\r\n\r\n[UBrowser.UBrowserFavoritesFact]\r\n"
              "FavoriteCount=1\r\nFavorites[0]=\xff Tom's \xff Sniper Deathmatch"
              "\\192.255.71.185\\11010\\False\r\nFavorites[1]=\r\n")
    one = [SERVERS[1]]
    merged, _ = favorites.render("unreal", one, on_box, key="unreal")
    assert not favorites.same_favourites("unreal", on_box, merged), \
        "the latin-1 label must be replaced, not left for the game to convert the file"
    again, _ = favorites.render("unreal", one, merged, key="unreal")
    assert favorites.same_favourites("unreal", merged, again)


# --- sync: the whole push against a box --------------------------------------

@pytest.fixture()
def con(tmp_path):
    c = db.connect(str(tmp_path / "t.db"))
    yield c
    c.close()


def _ug_box(con, data):
    db.upsert_servers(con, "unreal", [
        srow("192.168.1.132:7807", "unreal", "NSC Retro Fleet Arena (Unreal Gold)",
             0, 1, "local", query_port=7808),
        srow("192.255.71.185:11009", "unreal", "\xff Tom's \xff Sniper Deathmatch",
             query_port=11010)])
    db.replace_games(con, "10.9.9.9", [{"key": "unreal", "dir": UG_DIR,
                                        "engine": "unreal",
                                        "exe": UG_DIR + r"\Unreal.exe"}])
    return FakeBox(files={UG_INI: data}, dirs=[UG_DIR])


def test_the_push_writes_a_utf16_ini_back_as_utf16(con, monkeypatch):
    box = _ug_box(con, utf16(GAME_SAVE))
    res = push(con, box, monkeypatch)
    wrote = [n for n in notes(res) if n.startswith("wrote") and "Unreal.ini" in n]
    assert wrote and wrote[0].endswith(", UTF-16LE)"), notes(res)
    got = box.get(UG_INI)
    text, codec = cfgtext.decode(got)
    assert codec == cfgtext.UTF16LE and cfgtext.mixed(text, codec) is None
    assert b"\r\n\x00\r\n\x00" not in got
    assert "FirstRun=226" in text and text.count("[UBrowser.UBrowserFavoritesFact]") == 1
    # the repair copy FAVAPPLY puts back is the same UTF-16 bytes
    staged = [v for k, (_, v) in box.files.items() if k.endswith(".fav")]
    assert staged == [got]
    # and the next pass is quiet
    box.sent.clear()
    res2 = push(con, box, monkeypatch)
    assert any(n.startswith("unchanged") and "Unreal.ini" in n for n in notes(res2)), notes(res2)
    assert box.get(UG_INI) == got


def test_a_damaged_ini_is_refused_loudly_and_never_written(con, monkeypatch):
    broken = old_merge(utf16(GAME_SAVE))
    box = _ug_box(con, broken)
    res = push(con, box, monkeypatch)
    msg = [n for n in notes(res) if "Unreal.ini" in n]
    assert msg and "mixed encoding" in msg[0] and "refusing to write" in msg[0], notes(res)
    assert box.get(UG_INI) == broken
    assert not [c for c in box.uploads() if c.endswith("Unreal.ini")]


def test_an_ansi_ini_is_still_written_as_the_same_bytes_it_was(con, monkeypatch):
    ansi = GAME_SAVE.encode("latin-1")
    box = _ug_box(con, ansi)
    push(con, box, monkeypatch)
    got = box.get(UG_INI)
    assert got[:2] != b"\xff\xfe" and b"FirstRun=226\r\n" in got
    assert all(b < 0x80 for b in got[got.index(b"[UBrowser.UBrowserFavoritesFact]"):])
    # every line that is not ours is byte-identical, latin-1 included
    for line in (b"[URL]", b"Map=Index.unr", b"FullscreenViewportX=1280"):
        assert line in got
