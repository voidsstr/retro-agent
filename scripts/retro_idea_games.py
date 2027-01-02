#!/usr/bin/env python3
"""retro_idea_games.py - game mods that span the host and the retro PCs.

The idea builder's model may build a MOD for a game the fleet plays: assets
(skins, models, maps, sounds) and configs, generated from source by the plan's
build command. This module is the trusted code that ships one. The model
never runs any of it; it only says what it wants in DEPLOY.json:

    "game": {"name": "quake2",              one of GAMES below
             "mod": "mod",                  workspace folder = the mod folder's contents
             "server": true,                run it on the host as a LAN mod server
             "clients": true,               put it in the game's folder on every retro PC
             "server_cfg": "idea.cfg",      optional, inside the mod folder
             "map": "q2dm1",                optional first map
             "launcher": "join.bat",        optional, inside the mod folder
             "launcher_name": "Join Simpsons Deathmatch - LAN"}

What it does with it, for a game whose entry has the parts:
  server  - copies the mod folder to <server dir>/<moddir>/ and runs a SEPARATE
            dedicated server for it (a systemd --user unit retro-idea-<game>-<id>)
            on a port from the game's reserved range, never the fleet's main
            server. The builder writes the server config itself: the model's cfg
            is included with the lines that could expose or take over the server
            removed (rcon, masters, public, port, ip, quit). public stays 0. The
            server must answer its own query protocol, or the deploy says so.
  clients - stages the folder into the game's title in the library
            (Games-Library/<title>/<moddir>/, every write verified) plus the
            join launcher at the title's root, and uploads the same files into
            <GamesDir>\\<title>\\ on every retro PC online now that has the
            title. Nothing is run on a box.

Rules enforced here, whatever the review says:
  * assets and configs only: no game code (.so/.dll/.exe) goes into a mod,
    because a server would load it natively, outside any sandbox;
  * every binary asset was rebuilt by the builder from source (`built`);
  * no file may be a byte-for-byte copy of a file of the game itself;
  * text files may use @@SERVER@@ (host:port), @@HOST@@, @@PORT@@ and
    @@MODDIR@@; they are filled in at deploy time.

An UPDATE of an earlier idea deploys under that idea's lineage (same moddir,
same port, same unit), so a mod can be improved by later ideas.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
DOCS_DIR = HERE / "idea_refs"
HOST_IP = "192.168.1.132"
STATE_FILE = Path.home() / ".retro-fleet" / "idea-game-servers.json"
UNIT_DIR = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd" / "user"

GAMES = {
    "quake2": {
        "name": "Quake II",
        "docs": "quake2.md",
        # read-only in the sandbox at /ref/quake2/<key>
        # (the server has no player models: those come from the client title on the share)
        "refs": {"baseq2": "~/q2-server/baseq2", "3zb2": "~/q2-server/3zb2",
                 "players": "/mnt/retro-share/Files/Games-Library/Quake2Complete/baseq2/players"},
        # Paths (inside the mod folder) a file must have to replace something in the game.
        "overrides": [r"players/(male|female|cyborg|crakhor)/[a-z0-9_]+(_i)?\.pcx",
                      r"players/(male|female|cyborg|crakhor)/[a-z0-9_]+\.(md2|wav)",
                      r"models/weapons/[vg]_[a-z0-9]+/(tris\.md2|skin\.pcx)",
                      r"models/items/[a-z0-9_]+/[a-z0-9_]+/(tris\.md2|skin\.pcx)",
                      r"sound/[a-z0-9_/]+\.wav", r"pics/[a-z0-9_]+\.pcx", r"maps/[a-z0-9_]+\.bsp",
                      r"textures/[a-z0-9_/]+\.wal", r"env/[a-z0-9_]+\.(pcx|tga)", r"zb/[A-Za-z0-9_]+\.(cfg|lst|LST)"],
        "override_help": ("players/male/<skin>.pcx + players/male/<skin>_i.pcx (skins; also female, cyborg), "
                          "models/weapons/v_<w>/tris.md2 + skin.pcx (held weapons) and g_<w>/ (pickups) for w in "
                          "blast shotg shotg2 machn chain launch rocket hyperb rail bfg handgr, sound/..., pics/..., "
                          "zb/3ZBConfig.cfg (bots), <name>.cfg, <name>.bat"),
        "mod_exts": [".pak", ".pcx", ".md2", ".sp2", ".wal", ".tga", ".wav", ".bsp", ".cfg", ".txt", ".lst", ".ent",
                     ".md", ".bat"],
        "server": {
            "dir": "~/q2-server",
            "exec": ["/usr/bin/stdbuf", "-oL", "-eL", "{dir}/quake2", "-datadir", "{dir}", "+set", "dedicated", "1", "+set", "game", "{moddir}",
                     "+set", "port", "{port}", "+exec", "idea-server.cfg"],
            "ports": [27911, 27919],
            "probe": "q2",
            "default_map": "q2dm1",
            "cfg_head": ['set hostname "{hostname}"', "set public 0", 'set rcon_password ""', "set maxclients 12",
                         "set deathmatch 1", "set coop 0", "set dmflags 272", "set fraglimit 25", "set timelimit 15",
                         'set zb_path "3zb2"', 'set botlist "fleet"', "set autospawn 0", 'set maplist "q2dmx"'],
            "cfg_forbid": ["rcon_password", "rcon_address", "setmaster", "public", "port", "ip", "quit", "killserver",
                           "map", "gamemap", "exec", "heartbeat", "download", "allow_download"],
        },
        "client": {
            "title": "Quake2Complete",
            "default_launcher": ('@echo off\r\nrem Joins the idea server. Written by the idea builder.\r\n'
                                 'cd /d "%~dp0"\r\nstart "" quake2.exe +set game @@MODDIR@@ +connect @@SERVER@@\r\nexit\r\n'),
        },
    },
}
TEXT_EXTS = {".cfg", ".txt", ".lst", ".ent", ".md", ".bat", ".ini"}
CODE_EXTS = {".so", ".dll", ".exe", ".com", ".dylib", ".sys", ".vxd", ".scr"}
MAX_MOD_BYTES = 60_000_000


def _is_binary(p):
    """Same rule as the builder's: not UTF-8 text means binary, and a binary must be rebuilt from source."""
    try:
        p.read_bytes()[:400_000].decode("utf-8")
        return False
    except UnicodeDecodeError:
        return True


def _x(p):
    return Path(os.path.expanduser(p))


def known(games=None):
    return games or GAMES


def describe(games=None):
    """For the system prompt: one line per game."""
    out = []
    for key, g in known(games).items():
        parts = []
        if g.get("server"):
            parts.append("a LAN mod server on the host")
        if g.get("client"):
            parts.append(f"the {g['client']['title']} folder on every retro PC")
        refs = ", ".join(f"/ref/{key}/{k}" for k in g.get("refs", {}))
        out.append(f'- "{key}" ({g["name"]}): deploys to {" and ".join(parts)}; game data read-only at {refs}; '
                   f"notes at /ref/docs/{g.get('docs', '')}. A mod file only changes the game at the game's own "
                   f"path inside the mod folder: {g.get('override_help', '')}")
    return "\n".join(out)


def sandbox_binds(names, games=None):
    """bwrap arguments that mount each named game's data read-only under /ref."""
    args = []
    if DOCS_DIR.is_dir():
        args += ["--ro-bind", str(DOCS_DIR), "/ref/docs"]
    for name in names or []:
        g = known(games).get(name)
        if not g:
            continue
        for key, src in g.get("refs", {}).items():
            p = _x(src)
            if p.exists():
                args += ["--ro-bind", str(p), f"/ref/{name}/{key}"]
    return args


def notes(names, games=None, limit=8000):
    """The format notes of the named games, for the build prompt."""
    out = []
    for name in names or []:
        g = known(games).get(name)
        p = DOCS_DIR / (g or {}).get("docs", "")
        if g and p.is_file():
            out.append(f"GAME NOTES ({name}, also at /ref/docs/{p.name}):\n{p.read_text()[:limit]}")
    return "\n\n".join(out)


def misplaced_assets(paths, names, games=None):
    """Planned asset files that would replace nothing in the game: [(path, help)]."""
    bad = []
    for name in names or []:
        g = known(games).get(name)
        if not g or not g.get("overrides"):
            continue
        pats = [re.compile(r"[^/]+/" + o) for o in g["overrides"]]
        assets = {".pcx", ".md2", ".wav", ".sp2", ".wal", ".tga", ".bsp", ".pak"}
        for p in paths:
            if Path(p).suffix.lower() in assets and not any(x.fullmatch(p) for x in pats) \
                    and not (Path(p).suffix.lower() == ".pak" and re.fullmatch(r"[^/]+/pak[0-9]\.pak", p)):
                bad.append((p, g.get("override_help", "")))
    return bad


# ── validation ─────────────────────────────────────────────────────────────
def moddir_for(root_id):
    return f"idea{int(root_id)}"


def _clean_name(s):
    s = re.sub(r"[()\\/:*?\"<>|]", "-", str(s or "")).strip(" .-")
    return re.sub(r"\s+", " ", s)[:60]


def read_game(raw, root, built, games=None):
    """DEPLOY.json's "game" -> a clean dict, or ValueError."""
    if not raw:
        return None
    if not isinstance(raw, dict):
        raise ValueError("DEPLOY.json game must be an object")
    name = str(raw.get("name") or "")
    g = known(games).get(name)
    if not g:
        raise ValueError(f"DEPLOY.json game: unknown game {name!r} (known: {', '.join(known(games))})")
    root = Path(root).resolve()
    rel = str(raw.get("mod") or "").strip()
    if not rel or rel.startswith(("/", "~")) or "\\" in rel:
        raise ValueError("DEPLOY.json game.mod must be a relative folder")
    mod = (root / rel).resolve()
    if mod == root or root not in mod.parents or not mod.is_dir():
        raise ValueError(f"DEPLOY.json game.mod: {rel} must be a folder inside the workspace")
    exts = set(g["mod_exts"])
    total = 0
    for f in mod.rglob("*"):
        r = f.relative_to(root)
        if f.is_symlink():
            raise ValueError(f"DEPLOY.json game.mod: {r} is a link")
        if not f.is_file():
            continue
        sfx = f.suffix.lower()
        if sfx in CODE_EXTS:
            raise ValueError(f"DEPLOY.json game.mod: {r} is game code; mods here are assets and configs only")
        if sfx not in exts:
            raise ValueError(f"DEPLOY.json game.mod: {r} is not a kind of file a {g['name']} mod holds "
                             f"({', '.join(sorted(exts))})")
        if re.search(r"[()]", str(r)):
            raise ValueError(f"DEPLOY.json game.mod: {r} has a parenthesis")
        if _is_binary(f) and str(r) not in built:
            raise ValueError(f"DEPLOY.json game.mod: {r} is a binary the plan's build command does not make")
        total += f.stat().st_size
    if total > MAX_MOD_BYTES:
        raise ValueError("DEPLOY.json game.mod: the mod is too big")
    problems = lint_mod(mod, name) + asset_problems(mod, name, games)
    if problems:
        raise ValueError("the mod's files are wrong (fix the script that makes them, run the build again; "
                         "DEPLOY.json is fine): " + "; ".join(problems[:4]))
    out = {"name": name, "mod": str(mod.relative_to(root)), "server": bool(raw.get("server")) and bool(g.get("server")),
           "clients": bool(raw.get("clients")) and bool(g.get("client")), "server_cfg": None, "map": None,
           "launcher": None, "launcher_name": _clean_name(raw.get("launcher_name")) or None}
    for key, sfx in (("server_cfg", ".cfg"), ("launcher", ".bat")):
        v = raw.get(key)
        if v and str(v).replace("\\", "/").startswith(rel.rstrip("/") + "/"):
            v = str(v).replace("\\", "/")[len(rel.rstrip("/")) + 1:]  # given from the workspace, not the mod folder
        if v:
            q = (mod / str(v)).resolve()
            if mod not in q.parents or not q.is_file() or q.suffix.lower() != sfx:
                raise ValueError(f"DEPLOY.json game.{key}: {v} must be a {sfx} file inside the mod folder")
            out[key] = str(q.relative_to(mod))
    m = raw.get("map")
    if m:
        if not re.fullmatch(r"[a-z0-9_]{1,32}", str(m)):
            raise ValueError("DEPLOY.json game.map must be a plain map name like q2dm1")
        out["map"] = str(m)
    return out


CONTROL_RE = re.compile(rb"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
BAT_DOUBLED_RE = re.compile(r"%%(RANDOM|TIME|DATE|CD|ERRORLEVEL|[A-Z_][A-Z0-9_]*)%%", re.I)


def lint_mod(mod, game):
    """Mistakes a game would silently ignore, found before anything ships. -> [problem]."""
    out = []
    for f in sorted(Path(mod).rglob("*")):
        if not f.is_file() or f.suffix.lower() not in TEXT_EXTS:
            continue
        rel = f.relative_to(mod)
        data = f.read_bytes()
        m = CONTROL_RE.search(data)
        if m:
            out.append(f"{rel} has a control byte 0x{m.group()[0]:02x} at offset {m.start()} (a text file written "
                       f"from a Python string with \\0, \\7 ... escapes? write it with write_file, or use a raw "
                       f"string r'...')")
            continue
        text = data.decode("utf-8", "replace")
        if f.suffix.lower() == ".bat":
            m = BAT_DOUBLED_RE.search(text)
            if m:
                out.append(f"{rel}: %%{m.group(1)}%% is the literal text %{m.group(1)}% in a .bat file; write "
                           f"%{m.group(1)}% (double the % only for the modulo operator in set /a)")
        if game == "quake2" and rel.parts[-1].lower() == "3zbconfig.cfg":
            section = False
            for n, ln in enumerate(text.splitlines(), 1):
                s = ln.strip()
                if s.startswith("["):
                    section = True
                elif section and s and not s.startswith(("#", ";", "//")) and not s.startswith("\\\\"):
                    out.append(f"{rel} line {n}: a bot line starts with two backslashes and a name, then "
                               f"tab-separated \\model \\skin ... fields, like the [fleet] lines in "
                               f"/ref/quake2/3zb2/3ZBConfig.cfg")
                    break
    return out


def _pcx_pixels(data):
    """(width, height, bytes) of an 8-bit PCX, or None."""
    if len(data) < 129 or data[0] != 10 or data[3] != 8:
        return None
    x0, y0, x1, y1 = struct.unpack("<4h", data[4:12])
    w, h = x1 - x0 + 1, y1 - y0 + 1
    bpl = struct.unpack("<h", data[66:68])[0]
    if w <= 0 or h <= 0 or bpl < w or w * h > 4_000_000:
        return None
    out, i, need = bytearray(), 128, bpl * h
    while len(out) < need and i < len(data):
        c = data[i]
        i += 1
        if c >= 0xC0 and i < len(data):
            out += bytes([data[i]]) * (c & 0x3F)
            i += 1
        else:
            out.append(c)
    if len(out) < need:
        return None
    rows = b"".join(bytes(out[r * bpl:r * bpl + w]) for r in range(h))
    return w, h, rows


def _originals(name, games=None):
    """{path: bytes} of the game's own files that a mod replaces (loose files and PAK entries)."""
    g = known(games).get(name) or {}
    out = {}
    for key, src in g.get("refs", {}).items():
        base = _x(src)
        if not base.exists():
            continue
        for f in base.rglob("*.pak"):
            for n, b in _pak_entries(f):
                out.setdefault(n.lower(), b)
        if key == "players":
            for f in base.rglob("*.md2"):
                out.setdefault(("players/" + str(f.relative_to(base))).lower(), f)
    return out


def asset_problems(mod, name, games=None):
    """Assets the game would load wrong. -> [problem]."""
    out = []
    mod = Path(mod)
    if name != "quake2":
        return out
    md2s = sorted(mod.rglob("*.md2"))
    orig = _originals(name, games) if md2s else {}
    for f in md2s:
        rel = str(f.relative_to(mod)).replace("\\", "/")
        data = f.read_bytes()
        if len(data) < 68 or data[:4] != b"IDP2":
            out.append(f"{rel} is not an MD2 model (it must start with IDP2)")
            continue
        h = struct.unpack("<4s16i", data[:68])
        # (ident, version, skinw, skinh, framesize, skins, xyz, st, tris, glcmds, frames,
        #  ofs_skins, ofs_st, ofs_tris, ofs_frames, ofs_glcmds, ofs_end)
        wrong = []
        if h[1] != 8:
            wrong.append(f"version is {h[1]}, must be 8")
        if h[9] <= 0:
            wrong.append("num_glcmds is 0: the GL renderers draw from the glcmds, so it would be invisible")
        if h[4] != 40 + 4 * h[6]:
            wrong.append(f"framesize is {h[4]}, must be 40 + 4 * num_xyz = {40 + 4 * h[6]}")
        for what, off, size in (("frames", h[14], h[10] * h[4]), ("glcmds", h[15], 4 * h[9]),
                                ("triangles", h[13], 12 * h[8]), ("st", h[12], 4 * h[7])):
            if off < 68 or off + size > len(data):
                wrong.append(f"the {what} (offset {off}, {size} bytes) run past the end of the {len(data)}-byte file")
        if wrong:
            out.append(f"{rel}: " + "; ".join(wrong[:3]))
            continue
        o = orig.get(rel.lower())
        if o is not None:
            ob = o if isinstance(o, bytes) else o.read_bytes()
            want = struct.unpack("<4s16i", ob[:68])[10]
            if h[10] != want:
                out.append(f"{rel} has {h[10]} frame(s) but the game plays frames 0-{want - 1} of the model it "
                           f"replaces: give it exactly {want} frames (the same donut in each is fine)")
    skins = {}
    for f in sorted(mod.glob("players/*/*.pcx")):
        if f.stem.endswith("_i"):
            continue
        px = _pcx_pixels(f.read_bytes())
        if px:
            skins[str(f.relative_to(mod))] = px
    names = list(skins)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            (wa, ha, pa), (wb, hb, pb) = skins[a], skins[b]
            if (wa, ha) == (wb, hb):
                diff = sum(1 for x, y in zip(pa, pb) if x != y) / max(1, len(pa))
                if diff < 0.05:
                    out.append(f"{a} and {b} look the same ({diff:.0%} of pixels differ): each character needs "
                               f"its own colours (skin, shirt, trousers or dress, hair)")
                    return out
    for k, (w, h, p) in skins.items():
        top = max(p.count(v) for v in set(p)) / max(1, len(p))
        if top > 0.6:
            out.append(f"{k} is {top:.0%} one colour: recolour the original by regions (face, shirt, legs) and "
                       f"keep its shading, or the player is a flat blob")
            break
    return out


# ── unmodified game files ──────────────────────────────────────────────────
def _pak_entries(p):
    """(name, bytes) for every entry of a Quake/Quake II PAK."""
    with open(p, "rb") as fh:
        head = fh.read(12)
        if len(head) < 12 or head[:4] != b"PACK":
            return
        off, size = struct.unpack("<ii", head[4:12])
        fh.seek(off)
        table = fh.read(size)
        for i in range(0, len(table) - 63, 64):
            name = table[i:i + 56].split(b"\0", 1)[0].decode("latin-1")
            eo, es = struct.unpack("<ii", table[i + 56:i + 64])
            fh.seek(eo)
            yield name, fh.read(es)


def game_hashes(names, games=None, cache_dir=None):
    """sha256 of every file of the named games (loose files and PAK entries), cached by mtime."""
    out = set()
    for name in names or []:
        g = known(games).get(name)
        if not g:
            continue
        for src in g.get("refs", {}).values():
            base = _x(src)
            if not base.exists():
                continue
            for f in base.rglob("*"):
                if not f.is_file() or f.is_symlink():
                    continue
                key = f"{f}:{f.stat().st_mtime_ns}:{f.stat().st_size}"
                cached = None
                cpath = None
                if cache_dir:
                    cpath = Path(cache_dir) / (hashlib.sha1(key.encode()).hexdigest() + ".json")
                    if cpath.is_file():
                        cached = json.loads(cpath.read_text())
                if cached is None:
                    cached = []
                    if f.suffix.lower() == ".pak":
                        cached += [hashlib.sha256(b).hexdigest() for _, b in _pak_entries(f) if len(b) >= 64]
                    elif f.stat().st_size < 50_000_000:
                        cached.append(hashlib.sha256(f.read_bytes()).hexdigest())
                    if cpath:
                        cpath.parent.mkdir(parents=True, exist_ok=True)
                        cpath.write_text(json.dumps(cached))
                out.update(cached)
    return out


def copied_game_files(root, rel_mod, names, games=None, cache_dir=None):
    """Files in the mod folder that are byte-identical to a file of the game. -> [rel]."""
    hashes = game_hashes(names, games, cache_dir)
    if not hashes:
        return []
    mod = Path(root) / rel_mod
    bad = []
    for f in sorted(mod.rglob("*")):
        if f.is_file() and f.stat().st_size >= 64 and hashlib.sha256(f.read_bytes()).hexdigest() in hashes:
            bad.append(str(f.relative_to(root)))
    return bad


# ── deploy ─────────────────────────────────────────────────────────────────
def render(src_dir, dst_dir, subs):
    """Copies the mod folder, filling the @@...@@ placeholders in its text files."""
    dst_dir.mkdir(parents=True, exist_ok=True)
    for f in sorted(Path(src_dir).rglob("*")):
        if f.is_symlink():
            continue
        t = dst_dir / f.relative_to(src_dir)
        if f.is_dir():
            t.mkdir(parents=True, exist_ok=True)
            continue
        t.parent.mkdir(parents=True, exist_ok=True)
        data = f.read_bytes()
        if f.suffix.lower() in TEXT_EXTS:
            for k, v in subs.items():
                data = data.replace(k.encode(), v.encode())
        t.write_bytes(data)


def _forbidden(line, words):
    w = line.strip().lstrip("+").split()
    if not w:
        return False
    first = w[0].lower()
    if first in ("set", "seta", "sets", "setu") and len(w) > 1:
        first = w[1].lower()
    return first in words


def _cmd_name(line):
    """The command a removed line ran, never its value (it could be a password)."""
    w = line.strip().lstrip("+").split()
    if w and w[0].lower() in ("set", "seta", "sets", "setu") and len(w) > 1:
        return f"{w[0]} {re.sub(r'[^A-Za-z0-9_]', '', w[1])}"
    return re.sub(r"[^A-Za-z0-9_]", "", w[0]) if w else ""


def server_cfg(g, hostname, model_cfg_text, first_map):
    s = g["server"]
    lines = ["// Written by the retro idea builder. The mod's own settings are below,",
             "// with the lines that could expose or take over the server removed."]
    lines += [x.format(hostname=hostname.replace('"', "'")) for x in s["cfg_head"]]
    if model_cfg_text:
        lines.append("// --- the mod's config ---")
        for ln in model_cfg_text.splitlines():
            if ";" in ln:  # one command per line: a ; would smuggle a second one past the filter
                ln = ln.split("//", 1)[0]
                if ";" in ln:
                    lines.append("// removed a line with more than one command")
                    continue
            if _forbidden(ln, set(s["cfg_forbid"])):
                lines.append("// removed: " + _cmd_name(ln))
            else:
                lines.append(ln.rstrip())
    lines += ["// --- enforced by the builder ---", "set public 0", 'set rcon_password ""',
              f"map {first_map or s['default_map']}", ""]
    return "\n".join(lines)


def _state():
    try:
        return json.loads(STATE_FILE.read_text())
    except (OSError, ValueError):
        return {}


def _save_state(st):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=1))
    os.replace(tmp, STATE_FILE)


def _udp_free(port):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.bind(("0.0.0.0", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def allocate_port(lineage, game, g, port_free=_udp_free):
    """The lineage keeps its port; a new one gets the first free port of the game's range."""
    st = _state()
    key = f"{game}:{lineage}"
    if (st.get(key) or {}).get("port"):
        return st[key]["port"], st
    used = {v.get("port") for v in st.values()}
    lo, hi = g["server"]["ports"]
    for port in range(lo, hi + 1):
        if port not in used and port_free(port):
            return port, st
    raise RuntimeError(f"no free port left in {lo}-{hi} for a {g['name']} idea server")


def _systemctl(*args):
    r = subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True, timeout=60)
    return r.returncode, (r.stdout + r.stderr).strip()


KILL_RE = re.compile(r" (was |ate |blew |almost dodged |tried to |saw the pretty lights|killed )")


def _kills(log):
    try:
        return sum(1 for ln in Path(log).read_text(errors="replace").splitlines()[-2000:] if KILL_RE.search(ln))
    except OSError:
        return 0


def _probe(game, port):
    sys.path.insert(0, str(REPO / "scripts" / "game-servers"))
    import gameservers  # noqa: WPS433
    fn = gameservers.PROBES.get(known()[game]["server"]["probe"]) if hasattr(gameservers, "PROBES") else None
    fn = fn or getattr(gameservers, f"probe_{known()[game]['server']['probe']}")
    try:
        r = fn(port)
    except Exception:  # noqa: BLE001
        return False
    if not r or (isinstance(r, dict) and r.get("up", True) is False):
        return False
    return r


def deploy_server(ws_root, gd, lineage, root_id, title, games=None, systemctl=_systemctl, probe=_probe,
                  port_free=_udp_free, wait_s=30):
    g = known(games)[gd["name"]]
    s = g["server"]
    moddir = moddir_for(root_id)
    port, st = allocate_port(lineage, gd["name"], g, port_free)
    sdir = _x(s["dir"])
    subs = {"@@SERVER@@": f"{HOST_IP}:{port}", "@@HOST@@": HOST_IP, "@@PORT@@": str(port), "@@MODDIR@@": moddir}
    new = sdir / f".{moddir}.new"
    if new.exists():
        shutil.rmtree(new)
    render(Path(ws_root) / gd["mod"], new, subs)
    model_cfg = (new / gd["server_cfg"]).read_text(errors="replace") if gd.get("server_cfg") else ""
    (new / "idea-server.cfg").write_text(server_cfg(g, f"NSC Idea {root_id}: {title}"[:60], model_cfg, gd.get("map")))
    dst = sdir / moddir
    old = sdir / f".{moddir}.old"
    if old.exists():
        shutil.rmtree(old)
    if dst.exists():
        dst.rename(old)
    new.rename(dst)
    if old.exists():
        shutil.rmtree(old)
    unit = f"retro-idea-{gd['name']}-{int(root_id)}"
    argv = [a.format(dir=str(sdir), moddir=moddir, port=port) for a in s["exec"]]
    UNIT_DIR.mkdir(parents=True, exist_ok=True)
    (UNIT_DIR / f"{unit}.service").write_text(
        f"# Written by the retro idea builder for idea {root_id} (lineage {lineage}). A LAN mod server;\n"
        f"# remove with: systemctl --user disable --now {unit}\n"
        f"[Unit]\nDescription=Idea {root_id} {g['name']} mod server - {title[:60]}\nAfter=network-online.target\n\n"
        f"[Service]\nType=simple\nWorkingDirectory={sdir}\nExecStart={' '.join(argv)}\n"
        f"Restart=on-failure\nRestartSec=15\nNice=5\nNoNewPrivileges=yes\n"
        f"StandardOutput=append:{dst}/server.log\nStandardError=append:{dst}/server.log\n\n"
        f"[Install]\nWantedBy=default.target\n")
    systemctl("daemon-reload")
    systemctl("enable", unit)
    rc, out = systemctl("restart", unit)
    st.setdefault(f"{gd['name']}:{lineage}", {}).update(
        {"port": port, "unit": unit, "moddir": moddir, "idea": int(root_id),
         "updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
    _save_state(st)
    if rc != 0:
        return False, f"The mod server unit {unit} did not start: {out[:200]}", port
    deadline = time.monotonic() + wait_s
    while time.monotonic() < deadline:
        r = probe(gd["name"], port)
        if r:
            # 3ZB bots are not real clients, so a status query never lists them: their kills in the log show them.
            time.sleep(min(20, max(0, deadline - time.monotonic())))
            kills = _kills(dst / "server.log")
            return True, (f"Mod server running on the host: {HOST_IP}:{port} ({unit}, not public)"
                          + (f"; its bots are fighting ({kills} kills in the first seconds)" if kills else "")), port
        time.sleep(2)
    return False, f"The mod server {unit} started but does not answer on {HOST_IP}:{port} yet", port


def _probe_roots(status_text):
    roots = [r"C:\Games", r"D:\Games"]
    try:
        dest = (json.loads(status_text) or {}).get("dest") or ""
    except (ValueError, TypeError, AttributeError):
        dest = ""
    if isinstance(dest, str) and re.match(r"^[A-Za-z]:\\[^\\]", dest) \
            and dest.rstrip("\\").lower() not in [r.lower() for r in roots]:
        roots.append(dest.rstrip("\\"))
    return roots


async def _to_boxes(files, title, discover, connect, remove=()):
    """files: [(relative windows path under the title, bytes)]; remove: [relative windows paths the
    builder itself put there before, now replaced]. -> (done, failed, missing)."""
    done, failed, missing = [], [], []
    for ip in await discover():
        try:
            conn = await connect(ip)
        except Exception:  # noqa: BLE001
            failed.append(ip)
            continue
        try:
            st, data = await conn.send_command("GAMESYNC STATUS", timeout=30)
            base = None
            for root in _probe_roots(data.decode("ascii", "replace") if st == 0 else ""):
                st, data = await conn.send_command(f"DIRLIST {root}", timeout=30)
                if st != 0:
                    continue
                try:
                    entries = json.loads(data.decode("ascii", "replace"))
                except ValueError:
                    continue
                entries = entries if isinstance(entries, list) else entries.get("entries", [])
                if any(e.get("is_dir") and str(e.get("name", "")).lower() == title.lower() for e in entries):
                    base = f"{root}\\{title}"
                    break
            if not base:
                missing.append(ip)
                continue
            dirs = set()
            for rel, _ in files:
                parts = rel.split("\\")[:-1]
                for i in range(1, len(parts) + 1):
                    dirs.add(base + "\\" + "\\".join(parts[:i]))
            for d in sorted(dirs, key=len):
                await conn.send_command(f"MKDIR {d}", timeout=30)
            good = True
            for rel, payload in files:
                st, _ = await conn.send_command(f"UPLOAD {base}\\{rel}", binary_payload=payload, timeout=180)
                if st == 0xFF:
                    good = False
                    break
            for rel in remove if good else ():
                await conn.send_command(f"DELETE {base}\\{rel}", timeout=30)  # a missing file is fine
            (done if good else failed).append(ip)
        except Exception:  # noqa: BLE001 - one dead box never stops the others
            failed.append(ip)
        finally:
            try:
                await conn.close()
            except Exception:  # noqa: BLE001
                pass
    return done, failed, missing


def launcher_name(gd, root_id):
    return gd.get("launcher_name") or f"Join Idea {int(root_id)} - LAN"


LIBRARY = Path("/mnt/retro-share/Files/Games-Library")


def _validator():
    import importlib.util  # noqa: WPS433
    spec = importlib.util.spec_from_file_location("validate_staged_library", REPO / "scripts" / "validate-staged-library.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def library_problems(new_dir, title, library=LIBRARY, check=None):
    """What the fleet's library check (scripts/validate-staged-library.py) would newly FAIL on, were
    new_dir's files added to the title: a temporary overlay of the live title (links to its entries)
    plus the new files, checked the same way as the live title. -> [detail]."""
    import tempfile  # noqa: WPS433
    check = check or _validator().check_title
    live = Path(library) / title
    if not live.is_dir():
        return [f"the library has no {title} title"]
    before = {(p.check, p.detail) for p in check(str(library), title) if p.severity == "fail"}
    with tempfile.TemporaryDirectory(prefix="idea-libcheck-") as tmp:
        over = Path(tmp) / title
        over.mkdir()
        mine = {p.name.lower() for p in Path(new_dir).iterdir()}
        for e in live.iterdir():
            if e.name.lower() not in mine:
                (over / e.name).symlink_to(e, target_is_directory=e.is_dir())
        for e in Path(new_dir).iterdir():
            (over / e.name).symlink_to(e.resolve(), target_is_directory=e.is_dir())
        after = [p for p in check(tmp, title) if p.severity == "fail"]
    return [f"{p.check}: {p.detail}" for p in after if (p.check, p.detail) not in before]


def deploy_clients(ws_root, gd, root_id, title, port, games=None, share_put=None, discover=None, connect=None,
                   vet=None, lineage=None, share_rm=None):
    """Stages the mod + launcher into the game's title on the share, then onto every online box."""
    g = known(games)[gd["name"]]
    c = g["client"]
    moddir = moddir_for(root_id)
    server = f"{HOST_IP}:{port}" if port else HOST_IP
    subs = {"@@SERVER@@": server, "@@HOST@@": HOST_IP, "@@PORT@@": str(port or ""), "@@MODDIR@@": moddir}
    tmp = Path(ws_root).parent / f".{Path(ws_root).name}.client"
    if tmp.exists():
        shutil.rmtree(tmp)
    render(Path(ws_root) / gd["mod"], tmp / moddir, subs)
    name = launcher_name(gd, root_id)
    launcher = (tmp / moddir / gd["launcher"]).read_bytes() if gd.get("launcher") else None
    if launcher is None:
        launcher = c["default_launcher"].replace("@@MODDIR@@", moddir).replace("@@SERVER@@", server).encode()
    (tmp / f"{name}.bat").write_bytes(launcher)
    files = [str(f.relative_to(tmp)) for f in sorted(tmp.rglob("*")) if f.is_file()]
    try:
        bad = (vet or library_problems)(tmp, c["title"])
    except Exception as e:  # noqa: BLE001 - a check that cannot run never lets files through
        bad = [f"the library check could not run ({type(e).__name__}: {e})"]
    if bad:
        shutil.rmtree(tmp, ignore_errors=True)
        return [f"Mod NOT copied to the retro PCs: the fleet's library check would fail the {c['title']} title "
                f"with it - " + "; ".join(bad[:3])]
    if share_put is None:
        def share_put(local, dest):
            r = subprocess.run([sys.executable, str(REPO / "scripts" / "fleet" / "sharewrite.py"), "put", str(local), dest],
                               capture_output=True, text=True, timeout=300)
            return r.returncode == 0
    lines = []
    staged = 0
    for rel in files:
        if not share_put(tmp / rel, f"Files/Games-Library/{c['title']}/{rel}"):
            lines.append(f"Staging on the share FAILED at {rel} (the first failed write ends the run)")
            break
        staged += 1
    else:
        lines.append(f"{staged} file(s) staged in the library: Games-Library\\{c['title']}\\{moddir}\\ and "
                     f"\"{name}.bat\" (boxes that are off get them at their next full GAMESYNC)")
    if discover is None or connect is None:
        sys.path.insert(0, str(REPO))
        from client.retro_discovery import discover_retro_pcs  # noqa: WPS433
        from client.retro_protocol import RetroConnection  # noqa: WPS433

        async def discover():
            found = await discover_retro_pcs(timeout=4.0)
            return sorted({getattr(p, "ip", str(p)) for p in found or []})

        async def connect(ip):
            conn = RetroConnection(ip, 9898)
            await conn.connect("retro-agent-secret", timeout=10)
            return conn
    # An update that renamed the launcher: the lineage's old launcher (the builder's own file) goes.
    key = f"{gd['name']}:{lineage}" if lineage else None
    st = _state() if key else {}
    old = (st.get(key) or {}).get("launcher") if key else None
    stale = [old] if old and old.lower() != f"{name}.bat".lower() and staged == len(files) else []
    if stale:
        if share_rm is None:
            def share_rm(dest):
                r = subprocess.run([sys.executable, str(REPO / "scripts" / "fleet" / "sharewrite.py"), "rm", dest],
                                   capture_output=True, text=True, timeout=300)
                return r.returncode == 0
        gone = share_rm(f"Files/Games-Library/{c['title']}/{old}")
        lines.append(f"The earlier launcher \"{old}\" {'was removed' if gone else 'could NOT be removed'} from the library")
    if key and staged == len(files):
        st = _state()
        st.setdefault(key, {})["launcher"] = f"{name}.bat"
        _save_state(st)
    payload = [(rel.replace("/", "\\"), (tmp / rel).read_bytes()) for rel in files]
    done, failed, missing = asyncio.run(_to_boxes(payload, c["title"], discover, connect, remove=stale))
    lines.append(f"Copied into {c['title']} on {len(done)} retro PC(s) online now ({', '.join(done) or 'none'})"
                 + (f"; failed on {', '.join(failed)}" if failed else "")
                 + (f"; {len(missing)} online PC(s) do not have {c['title']}" if missing else "")
                 + f". To play: run \"{name}\" in the game's folder.")
    shutil.rmtree(tmp, ignore_errors=True)
    return lines
