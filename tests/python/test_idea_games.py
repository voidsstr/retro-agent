"""Game mods from the idea builder (scripts/retro_idea_games.py): what a mod may
hold, the server config the builder writes around the model's, the port a
lineage keeps, and the copy to the library and the retro PCs."""
import asyncio
import json
import struct
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
import retro_idea_games as games  # noqa: E402


@pytest.fixture
def ws(tmp_path):
    root = tmp_path / "idea-7-donuts"
    (root / "mod" / "players" / "male").mkdir(parents=True)
    (root / "mod" / "players" / "male" / "homer.pcx").write_bytes(b"\x0a\xff\xfe" + b"x" * 200)
    (root / "mod" / "idea.cfg").write_text('set fraglimit 10\nset rcon_password "pwn"\nsetmaster evil.example\n'
                                           'set zb_path "@@MODDIR@@/zb"\nexec other.cfg\nset a 1; set public 1\n')
    (root / "mod" / "join.bat").write_text('quake2.exe +set game @@MODDIR@@ +connect @@SERVER@@\r\n')
    return root


BUILT = {"mod/players/male/homer.pcx": "sha"}


def test_read_game_accepts_assets_and_configs(ws):
    gd = games.read_game({"name": "quake2", "mod": "mod", "server": True, "clients": True, "server_cfg": "idea.cfg",
                          "map": "q2dm3", "launcher": "join.bat", "launcher_name": "Join (Donuts): LAN"}, ws, BUILT)
    assert gd["server"] and gd["clients"] and gd["map"] == "q2dm3"
    assert gd["server_cfg"] == "idea.cfg" and gd["launcher"] == "join.bat"
    assert "(" not in gd["launcher_name"] and ":" not in gd["launcher_name"]


@pytest.mark.parametrize("raw,why", [
    ({"name": "doom9", "mod": "mod"}, "unknown game"),
    ({"name": "quake2", "mod": "../x"}, "inside the workspace"),
    ({"name": "quake2", "mod": "/etc"}, "relative"),
    ({"name": "quake2", "mod": "mod", "map": "q2dm1; quit"}, "plain map"),
    ({"name": "quake2", "mod": "mod", "server_cfg": "../../x.cfg"}, "inside the mod"),
])
def test_read_game_refuses(ws, raw, why):
    with pytest.raises(ValueError, match=why):
        games.read_game(raw, ws, BUILT)


def test_game_code_and_unbuilt_binaries_are_refused(ws):
    (ws / "mod" / "game.so").write_bytes(b"\x7fELF")
    with pytest.raises(ValueError, match="game code"):
        games.read_game({"name": "quake2", "mod": "mod"}, ws, BUILT)
    (ws / "mod" / "game.so").unlink()
    with pytest.raises(ValueError, match="does not make"):
        games.read_game({"name": "quake2", "mod": "mod"}, ws, {})


def test_server_cfg_strips_takeover_lines_and_forces_private():
    g = games.GAMES["quake2"]
    text = games.server_cfg(g, 'Idea 7: "x"', 'set fraglimit 10\nset rcon_password "pwn"\nsetmaster evil\n'
                            '+set public 1\nexec x.cfg\nmap evil\nset a 1; set public 1\nquit\n', "q2dm3")
    body = [ln for ln in text.splitlines() if not ln.startswith("//")]
    assert "set fraglimit 10" in body
    assert not any("pwn" in ln or "evil" in ln or ln.startswith("exec") or ln == "quit" for ln in body)
    assert "set public 1" not in body and body[-1] == "map q2dm3"
    assert body[-3:] == ["set public 0", 'set rcon_password ""', "map q2dm3"]


def test_lineage_keeps_its_port_and_new_ones_skip_used(tmp_path, monkeypatch):
    monkeypatch.setattr(games, "STATE_FILE", tmp_path / "s.json")
    g = games.GAMES["quake2"]
    games._save_state({"quake2:idea-3-a": {"port": 27911}})
    assert games.allocate_port("idea-3-a", "quake2", g, lambda p: False)[0] == 27911
    assert games.allocate_port("idea-9-b", "quake2", g, lambda p: p != 27912)[0] == 27913
    with pytest.raises(RuntimeError):
        games.allocate_port("idea-9-b", "quake2", g, lambda p: False)


def test_deploy_server_installs_mod_unit_and_probes(ws, tmp_path, monkeypatch):
    sdir = tmp_path / "q2"
    sdir.mkdir()
    g = json.loads(json.dumps(games.GAMES))
    g["quake2"]["server"]["dir"] = str(sdir)
    monkeypatch.setattr(games, "GAMES", g)
    monkeypatch.setattr(games, "STATE_FILE", tmp_path / "s.json")
    monkeypatch.setattr(games, "UNIT_DIR", tmp_path / "units")
    calls = []
    gd = games.read_game({"name": "quake2", "mod": "mod", "server": True, "server_cfg": "idea.cfg"}, ws, BUILT)
    ok, line, port = games.deploy_server(ws, gd, "idea-7-donuts", 7, "Donuts", systemctl=lambda *a: calls.append(a) or (0, ""),
                                         probe=lambda n, p: True, port_free=lambda p: True, wait_s=1)
    assert ok and port == 27911 and "27911" in line
    cfg = (sdir / "idea7" / "idea-server.cfg").read_text()
    assert 'set zb_path "idea7/zb"' in cfg and "pwn" not in cfg and "set public 0" in cfg
    unit = (tmp_path / "units" / "retro-idea-quake2-7.service").read_text()
    assert "+set game idea7" in unit and "+set port 27911" in unit
    assert ("restart", "retro-idea-quake2-7") in calls
    # An update redeploys in place, on the same port.
    (ws / "mod" / "idea.cfg").write_text("set fraglimit 5\n")
    def fighting(n, p):  # the server is up and its bots start fragging
        (sdir / "idea7" / "server.log").write_text("Homer was blasted by Marge\nBart ate Lisa's rocket\nmap q2dm1\n")
        return {"players": 0}
    ok, line2, port2 = games.deploy_server(ws, gd, "idea-7-donuts", 7, "Donuts", systemctl=lambda *a: (0, ""),
                                           probe=fighting, port_free=lambda p: False, wait_s=1)
    assert "bots are fighting (2 kills" in line2
    assert ok and port2 == 27911 and "fraglimit 5" in (sdir / "idea7" / "idea-server.cfg").read_text()


class FakeConn:
    def __init__(self, has):
        self.has, self.sent = has, []

    async def send_command(self, cmd, binary_payload=None, timeout=0):
        self.sent.append((cmd, binary_payload))
        if cmd == "GAMESYNC STATUS":
            return 0, json.dumps({"dest": r"E:\Games"}).encode()
        if cmd.startswith("DIRLIST "):
            names = [{"name": "Quake2Complete", "is_dir": True}] if self.has and cmd.endswith(r"E:\Games") else []
            return 0, json.dumps(names).encode()
        return 0, b""

    async def close(self):
        pass


def test_deploy_clients_stages_then_uploads_to_boxes_with_the_title(ws):
    gd = games.read_game({"name": "quake2", "mod": "mod", "clients": True, "launcher": "join.bat",
                          "launcher_name": "Join Donut Deathmatch - LAN"}, ws, BUILT)
    put = []
    conns = {"10.0.0.1": FakeConn(True), "10.0.0.2": FakeConn(False)}

    async def discover():
        return list(conns)

    async def connect(ip):
        return conns[ip]

    lines = games.deploy_clients(ws, gd, 7, "Donuts", 27911, share_put=lambda l, d: put.append(d) or True,
                                 discover=discover, connect=connect, vet=lambda d, t: [])
    assert "Files/Games-Library/Quake2Complete/Join Donut Deathmatch - LAN.bat" in put
    assert "Files/Games-Library/Quake2Complete/idea7/players/male/homer.pcx" in put
    up = [(c, p) for c, p in conns["10.0.0.1"].sent if c.startswith("UPLOAD ")]
    bat = dict(up)[r"UPLOAD E:\Games\Quake2Complete\Join Donut Deathmatch - LAN.bat"]
    assert b"+set game idea7 +connect 192.168.1.132:27911" in bat
    assert r"MKDIR E:\Games\Quake2Complete\idea7\players\male" in [c for c, _ in conns["10.0.0.1"].sent]
    assert not any(c.startswith("UPLOAD") for c, _ in conns["10.0.0.2"].sent)
    assert "1 retro PC" in lines[-1] and "do not have Quake2Complete" in lines[-1]


def test_copied_game_files_found_in_a_pak(ws, tmp_path, monkeypatch):
    base = tmp_path / "baseq2"
    base.mkdir()
    orig = b"O" * 300
    name = b"players/male/grunt.pcx".ljust(56, b"\0")
    body = orig
    table = name + struct.pack("<ii", 12, len(body))
    (base / "pak0.pak").write_bytes(b"PACK" + struct.pack("<ii", 12 + len(body), 64) + body + table)
    g = {"quake2": dict(games.GAMES["quake2"], refs={"baseq2": str(base)})}
    (ws / "mod" / "players" / "male" / "grunt.pcx").write_bytes(orig)
    bad = games.copied_game_files(ws, "mod", ["quake2"], games=g, cache_dir=tmp_path / "c")
    assert bad == ["mod/players/male/grunt.pcx"]
    assert games.copied_game_files(ws, "mod", ["quake2"], games=g, cache_dir=tmp_path / "c") == bad  # cached


def test_sandbox_binds_are_read_only(tmp_path):
    g = {"quake2": dict(games.GAMES["quake2"], refs={"baseq2": str(tmp_path)})}
    args = games.sandbox_binds(["quake2", "nope"], games=g)
    assert ["--ro-bind", str(tmp_path), "/ref/quake2/baseq2"] == args[-3:]
    assert "--bind" not in args


@pytest.mark.parametrize("path,content,why", [
    ("zb/3ZBConfig.cfg", b"[simpsons]\nHomer\t male\t homer\t \x00\x07\x05\n", "control byte"),
    ("zb/3ZBConfig.cfg", b"[simpsons]\nHomer\t\\male\t\\homer\n", "two backslashes"),
    ("join.bat", b"set /a N=%%RANDOM%% %% 8\r\n", "literal text %RANDOM%"),
])
def test_mistakes_the_game_would_silently_ignore_are_refused(ws, path, content, why):
    p = ws / "mod" / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(content)
    with pytest.raises(ValueError, match=why):
        games.read_game({"name": "quake2", "mod": "mod"}, ws, BUILT)


def test_a_good_bot_list_and_launcher_pass(ws):
    (ws / "mod" / "zb").mkdir()
    (ws / "mod" / "zb" / "3ZBConfig.cfg").write_text(
        "; bots\n[simpsons]\n# comment\n\\\\Homer\t\\male\t\\homer\t\t\\0\\7\\5\\5\\7\\1\\7\t\\090\\090\\08\\05\t\\1\\1\\1\\1\\0\t\\R\\1\n")
    (ws / "mod" / "join.bat").write_text("set /a N=%RANDOM% %% 8\r\nif \"%N%\"==\"1\" set SKIN=male/bart\r\n")
    assert games.read_game({"name": "quake2", "mod": "mod"}, ws, BUILT)["mod"] == "mod"


def test_the_mod_folder_is_not_shipped_twice(ws):
    sys.path.insert(0, str(REPO / "scripts"))
    import retro_idea_ship as ship
    (ws / "DEPLOY.json").write_text(json.dumps({"clients": ["mod/join.bat"], "host": "mod",
                                                "game": {"name": "quake2", "mod": "mod", "clients": True}}))
    d = ship.read_deploy(ws, built=BUILT)
    assert d["clients"] == [] and d["host"] is None and d["game"]["mod"] == "mod"


def test_a_mod_the_library_check_would_fail_is_not_staged(ws):
    gd = games.read_game({"name": "quake2", "mod": "mod", "clients": True}, ws, BUILT)
    put = []
    lines = games.deploy_clients(ws, gd, 7, "Donuts", 27911, share_put=lambda l, d: put.append(d) or True,
                                 discover=lambda: pytest.fail("no box is touched"), connect=None,
                                 vet=lambda d, t: ["fleetres-percent: bad"])
    assert put == [] and "NOT copied" in lines[0] and "fleetres-percent" in lines[0]


class P:
    def __init__(self, level, check, detail):
        self.severity, self.check, self.detail = level, check, detail


def test_library_problems_reports_only_what_the_new_files_add(tmp_path):
    lib = tmp_path / "lib"
    (lib / "Q2").mkdir(parents=True)
    (lib / "Q2" / "old.bat").write_text("x")
    new = tmp_path / "new"
    new.mkdir()
    (new / "Join.bat").write_text("%%RANDOM%%")

    def check(library, title):
        base = Path(library) / title
        out = [P("fail", "old", "already broken")]
        for f in base.iterdir():
            if f.suffix == ".bat" and "%%" in f.read_text():
                out.append(P("fail", "fleetres-percent", f.name))
        return out
    assert games.library_problems(new, "Q2", library=lib, check=check) == ["fleetres-percent: Join.bat"]
    assert (lib / "Q2" / "old.bat").read_text() == "x" and not (lib / "Q2" / "Join.bat").exists()


def _md2(frames, xyz=3, tris=1, glcmds=11):
    framesize = 40 + 4 * xyz
    ofs_st, ofs_tris = 68, 68 + 4 * 3
    ofs_frames = ofs_tris + 12 * tris
    ofs_gl = ofs_frames + frames * framesize
    end = ofs_gl + 4 * glcmds
    head = struct.pack("<4s16i", b"IDP2", 8, 64, 64, framesize, 0, xyz, 3, tris, glcmds, frames,
                       68, ofs_st, ofs_tris, ofs_frames, ofs_gl, end)
    return head + b"\0" * (end - 68)


def _pcx(w, h, pixels):
    head = struct.pack("<BBBB4h2h48sBBhh58s", 10, 5, 1, 8, 0, 0, w - 1, h - 1, 72, 72, b"\0" * 48, 0, 1, w, 1,
                       b"\0" * 58)
    body = b"".join(bytes([0xC1, p]) if p >= 0xC0 else bytes([p]) for p in pixels)
    return head + body + b"\x0c" + bytes(768)


def test_a_replacement_model_needs_the_frames_the_game_plays(tmp_path):
    base = tmp_path / "baseq2"
    base.mkdir()
    orig = _md2(55)
    name = b"models/weapons/v_rocket/tris.md2".ljust(56, b"\0")
    (base / "pak0.pak").write_bytes(b"PACK" + struct.pack("<ii", 12 + len(orig), 64) + orig
                                    + name + struct.pack("<ii", 12, len(orig)))
    g = {"quake2": dict(games.GAMES["quake2"], refs={"baseq2": str(base)})}
    mod = tmp_path / "mod" / "models" / "weapons" / "v_rocket"
    mod.mkdir(parents=True)
    (mod / "tris.md2").write_bytes(_md2(10))
    assert "exactly 55 frames" in games.asset_problems(tmp_path / "mod", "quake2", g)[0]
    (mod / "tris.md2").write_bytes(_md2(55))
    assert games.asset_problems(tmp_path / "mod", "quake2", g) == []
    (mod / "tris.md2").write_bytes(_md2(55, glcmds=0))
    assert "invisible" in games.asset_problems(tmp_path / "mod", "quake2", g)[0]
    (mod / "tris.md2").write_bytes(_md2(55)[:-20])
    assert "run past the end" in games.asset_problems(tmp_path / "mod", "quake2", g)[0]


def test_characters_must_look_different_and_not_be_one_flat_colour(tmp_path):
    d = tmp_path / "mod" / "players" / "male"
    d.mkdir(parents=True)
    shaded = [(x * 7 + y) % 200 for y in range(20) for x in range(20)]
    (d / "homer.pcx").write_bytes(_pcx(20, 20, shaded))
    (d / "bart.pcx").write_bytes(_pcx(20, 20, shaded))
    assert "look the same" in games.asset_problems(tmp_path / "mod", "quake2", {"quake2": {"refs": {}}})[0]
    (d / "bart.pcx").write_bytes(_pcx(20, 20, [(p + 50) % 200 for p in shaded]))
    assert games.asset_problems(tmp_path / "mod", "quake2", {"quake2": {"refs": {}}}) == []
    (d / "bart.pcx").write_bytes(_pcx(20, 20, [5] * 400))
    assert "one colour" in games.asset_problems(tmp_path / "mod", "quake2", {"quake2": {"refs": {}}})[0]


def test_a_launcher_named_from_the_workspace_is_accepted(ws):
    gd = games.read_game({"name": "quake2", "mod": "mod", "launcher": "mod/join.bat", "server_cfg": "mod/idea.cfg"},
                         ws, BUILT)
    assert gd["launcher"] == "join.bat" and gd["server_cfg"] == "idea.cfg"


def test_an_update_that_renames_the_launcher_removes_the_old_one(ws, tmp_path, monkeypatch):
    monkeypatch.setattr(games, "STATE_FILE", tmp_path / "s.json")
    games._save_state({"quake2:idea-7-donuts": {"port": 27911, "launcher": "Old Name - LAN.bat"}})
    gd = games.read_game({"name": "quake2", "mod": "mod", "clients": True, "launcher_name": "New Name - LAN"}, ws, BUILT)
    removed, conns = [], {"10.0.0.1": FakeConn(True)}

    async def discover():
        return list(conns)

    async def connect(ip):
        return conns[ip]
    lines = games.deploy_clients(ws, gd, 7, "Donuts", 27911, share_put=lambda l, d: True, discover=discover,
                                 connect=connect, vet=lambda d, t: [], lineage="idea-7-donuts",
                                 share_rm=lambda d: removed.append(d) or True)
    assert removed == ["Files/Games-Library/Quake2Complete/Old Name - LAN.bat"]
    assert r"DELETE E:\Games\Quake2Complete\Old Name - LAN.bat" in [c for c, _ in conns["10.0.0.1"].sent]
    assert any("earlier launcher" in x for x in lines)
    st = json.loads((tmp_path / "s.json").read_text())["quake2:idea-7-donuts"]
    assert st == {"port": 27911, "launcher": "New Name - LAN.bat"}
    # The same name again removes nothing.
    conns["10.0.0.1"] = FakeConn(True)
    games.deploy_clients(ws, gd, 7, "Donuts", 27911, share_put=lambda l, d: True, discover=discover, connect=connect,
                         vet=lambda d, t: [], lineage="idea-7-donuts", share_rm=lambda d: removed.append(d) or True)
    assert len(removed) == 1 and not any(c.startswith("DELETE") for c, _ in conns["10.0.0.1"].sent)
