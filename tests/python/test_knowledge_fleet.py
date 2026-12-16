"""knowledge/sources/fleet.py + common.py: the fleet and host sources
(scripts/knowledge/DESIGN.md §6.0, §6.2), against fixture data. What must
hold: sources are read, never written; deletes happen only after a complete
listing and within the deletion floor; the newest record per address is the
current box and older ones are labelled superseded; the primer names cards
from PCI ids (never the driver's name) and is byte-stable; no key, key file
or secret-named variable reaches the index.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import sys
import time

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "..", "scripts"))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

from knowledge import config as kconfig  # noqa: E402
from knowledge import ctx as kctx  # noqa: E402
from knowledge.sources import common, fleet  # noqa: E402

GH_TOKEN = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"


@pytest.fixture(autouse=True)
def _isolated_env(tmp_path, monkeypatch):
    monkeypatch.setenv("RETRO_KNOWLEDGE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_SOCK", str(tmp_path / "run" / "knowledge.sock"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_STATUS", str(tmp_path / "run" / "status.json"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_CONFIG", str(tmp_path / "no-override.json"))
    monkeypatch.setenv("RETRO_CHAT_ROOT", str(tmp_path / "chat"))


def mkctx(tmp_path, share=True, **fleet_over):
    cfg = kconfig.load_config(tmp_path / "no-override.json")
    f = cfg["sources"]["fleet"]
    f.update({"fleetbook_db": str(tmp_path / "fleetbook.db"), "inventory_dir": str(tmp_path / "inv"),
              "library_dir": str(tmp_path / "lib"), "roster_file": str(tmp_path / "roster.txt"),
              "tasks_dir": str(tmp_path / "tasks"), "backends_file": str(tmp_path / "backends.json")})
    f.update(fleet_over)
    cfg["sources"]["opnotes"] = [{"name": "proj", "dir": str(tmp_path / "notes"), "visibility": "all",
                                  "deny": ["MEMORY"]}]
    cfg["sources"]["hostfiles"] = [{"name": "vm", "dir": str(tmp_path / "vm"), "depth": 2,
                                    "ext": [".sh", ".md", ".txt"], "visibility": "all"}]
    return kctx.Ctx.make_for_tests(tmp_path / "home", cfg,
                                   share_check=(lambda: (True, "ok")) if share else (lambda: (False, "not-mounted")))


def sha(p):
    return hashlib.sha1(open(p, "rb").read()).hexdigest()


# ---------------------------------------------------------------- fleetbook

def fleetbook(tmp_path, n=10):
    db = tmp_path / "fleetbook.db"
    con = sqlite3.connect(db)
    con.executescript("""
      CREATE TABLE recipes (id INTEGER PRIMARY KEY, slug TEXT UNIQUE NOT NULL, title TEXT NOT NULL,
        problem TEXT NOT NULL, symptoms TEXT DEFAULT '', recipe TEXT NOT NULL, tags TEXT DEFAULT '',
        source TEXT DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
        times_used INTEGER DEFAULT 0, last_used_at TEXT);
      CREATE TABLE changes (id INTEGER PRIMARY KEY, ts TEXT NOT NULL, host TEXT NOT NULL,
        summary TEXT NOT NULL, detail TEXT DEFAULT '', recipe_id INTEGER);""")
    for i in range(n):
        con.execute("INSERT INTO recipes (slug, title, problem, symptoms, recipe, tags, created_at, updated_at)"
                    " VALUES (?,?,?,?,?,?,?,?)", (f"fix-{i}", f"Fix number {i}", f"problem {i} vcache",
                                                  "", f"step {i}: SYSFIX apply", "win98", "2026-12-01 10:00:00",
                                                  "2026-12-02 10:00:00"))
    con.execute("INSERT INTO changes (ts, host, summary, detail, recipe_id) VALUES"
                " ('2026-12-03 11:00:00', '192.168.1.124', 'Deployed vcr-kmd 0.1.9', 'reboot ok', 1)")
    con.commit()
    con.close()
    return db


def test_fleetbook_recipes_and_changes_are_indexed_read_only(tmp_path):
    db = fleetbook(tmp_path)
    before = sha(db)
    ctx = mkctx(tmp_path)
    out = fleet.run_fleetbook(ctx)
    assert out["upserted"] == 11 and out["errors"] == []
    r = ctx.index.doc("fleetbook:recipe:fix-3", unfiltered=True)
    assert r["title"] == "Fleetbook recipe: Fix number 3" and r["wclass"] == "fleetbook" and r["inject"] == 1
    assert "step 3: SYSFIX apply" in r["text"] and r["ts"] == pytest.approx(time.mktime(time.strptime(
        "2026-12-02 10:00:00", "%Y-%m-%d %H:%M:%S")))
    c = ctx.index.doc("fleetbook:change:1", unfiltered=True)
    assert c["key"] == "192.168.1.124" and "Recipe applied: fleetbook:recipe:fix-0" in c["text"]
    assert sha(db) == before and not (tmp_path / "fleetbook.db-wal").exists()
    again = fleet.run_fleetbook(ctx)
    assert again["upserted"] == 0 and again["skipped"] == 11


def test_a_deleted_recipe_goes_but_a_mass_disappearance_is_refused(tmp_path):
    db = fleetbook(tmp_path)
    ctx = mkctx(tmp_path)
    fleet.run_fleetbook(ctx)
    con = sqlite3.connect(db)
    con.execute("DELETE FROM recipes WHERE slug = 'fix-9'")
    con.commit()
    assert fleet.run_fleetbook(ctx)["deleted"] == 1
    assert ctx.index.doc("fleetbook:recipe:fix-9", unfiltered=True) is None
    con.execute("DELETE FROM recipes WHERE slug IN ('fix-1','fix-2','fix-3','fix-4','fix-5')")
    con.commit()
    con.close()
    out = fleet.run_fleetbook(ctx)
    assert out["deleted"] == 0 and "fleetbook:deletion-floor" in out["errors"] and out["refused_deletes"] == 5
    assert ctx.index.doc("fleetbook:recipe:fix-2", unfiltered=True) is not None


def test_an_unreadable_fleetbook_deletes_nothing(tmp_path):
    fleetbook(tmp_path)
    ctx = mkctx(tmp_path)
    fleet.run_fleetbook(ctx)
    os.rename(tmp_path / "fleetbook.db", tmp_path / "moved.db")
    out = fleet.run_fleetbook(ctx)
    assert out["errors"] == ["fleetbook:OperationalError"] and out["deleted"] == 0
    assert len(ctx.index.refs("fleetbook:")) == 11


def test_an_empty_listing_never_deletes(tmp_path):
    fleetbook(tmp_path)
    ctx = mkctx(tmp_path)
    fleet.run_fleetbook(ctx)
    out = common.new_out()
    common.Sync(ctx, "fleetbook:", out).close(complete=True)
    assert out["errors"] == ["fleetbook:empty-listing"] and len(ctx.index.refs("fleetbook:")) == 11


# ---------------------------------------------------------------- inventory

def record(host, ips, *, ven="0x10DE", dev="0x0150", vram=32, name="NVIDIA GeForce2 GTS", reported="2026-12-01 10:00:00",
           brand="AMD Athlon(tm) XP 2400+", mhz=2004, acc=None, os_product="Windows XP", modern=False):
    return {"hostname": host, "agent_version": "1.104.1", "reported_at": reported, "profile_hash": "ab" * 8,
            "cpu": {"vendor": "AuthenticAMD", "brand": brand, "mhz": mhz, "count": 1, "features": ["fpu", "mmx"]},
            "ram_mb": 255,
            "gpu": {"name": name, "pci_ven": ven, "pci_dev": dev, "vram_mb": vram, "driver_version": "7.1.8.9"},
            "os": {"product": os_product, "version": "5.1.2600", "service_pack": "Service Pack 3", "level": "winxp"},
            "host_policy": {"modern": modern, "managed": not modern, "games_only": False},
            "accelerators": acc or [], "display": {"width": 1024, "height": 768, "bpp": 32},
            "disk": [{"root": "C:\\", "free_mb": 1000, "total_mb": 2000}],
            "network": {"interfaces": [{"description": "nic", "mac": "00-11", "ipv4": ips}]}}


def inventory(tmp_path, recs):
    d = tmp_path / "inv"
    d.mkdir(exist_ok=True)
    for stem, rec, age_days in recs:
        p = d / f"{stem}.json"
        p.write_text(json.dumps(rec))
        t = time.time() - age_days * 86400
        os.utime(p, (t, t))
    (d / "fleet-inventory.md").write_text("generated, not a record")


def fleet_fixture(tmp_path):
    inventory(tmp_path, [
        ("DELL", record("DELL", ["192.168.1.186"], reported="2002-01-02 03:18:03"), 30),
        ("DELL2-PC", record("DELL2-PC", ["192.168.1.186"], name="JUNK DRIVER NAME 9.9", reported="2015-08-30 06:00:00"), 1),
        ("V2BOX", record("V2BOX", ["192.168.1.243"], ven="0x1013", dev="0x00AC", vram=0, brand="Pentium",
                         mhz=166, acc=[{"pci_ven": "0x121A", "pci_dev": "0x0002", "description": "Voodoo2", "count": 1}]), 2),
        ("BIGBOX", record("BIGBOX", ["172.19.176.1", "192.168.1.249", "100.97.41.32"], dev="0x2702", vram=4095,
                          os_product="Windows 8", modern=True), 3),
        ("W98BUILD", record("W98BUILD", ["10.0.2.15"]), 0),
        ("STALE", record("STALE", ["192.168.1.171"]), 90),
    ])
    (tmp_path / "roster.txt").write_text(
        "# comment\n192.168.1.186\tDELL2-PC\tThe office box. It answers slowly; use 8 s timeouts.\n"
        "192.168.1.243\tV2BOX\tWin98 SE with the Voodoo 2 - read files with DOWNLOAD, never EXEC.\n")


def test_the_newest_record_per_address_is_current_and_older_ones_are_superseded(tmp_path):
    fleet_fixture(tmp_path)
    ctx = mkctx(tmp_path)
    out = fleet.run_inventory(ctx)
    assert out["upserted"] == 6 and out["errors"] == []
    new = ctx.index.doc("inventory:DELL2-PC", unfiltered=True)
    old = ctx.index.doc("inventory:DELL", unfiltered=True)
    assert new["title"] == "192.168.1.186 DELL2-PC" and new["key"] == "192.168.1.186" and new["inject"] == 1
    assert old["title"] == "DELL (old record, superseded by DELL2-PC at 192.168.1.186)"
    assert old["wclass"] == "superseded" and old["inject"] == 0
    assert new["ts"] == pytest.approx(time.time() - 86400, abs=5)      # the file's time, never reported_at
    assert "Operator's roster note for 192.168.1.186" in new["text"] and new["meta"]["role"] == "The office box"
    vm = ctx.index.doc("inventory:W98BUILD", unfiltered=True)
    assert vm["corpus"] == "inventory-vm" and vm["key"] == "W98BUILD" and vm["inject"] == 0
    big = ctx.index.doc("inventory:BIGBOX", unfiltered=True)
    assert big["key"] == "192.168.1.249" and big["meta"]["os"] == "Windows 10/11"
    assert ctx.index.doc("inventory:fleet-inventory", unfiltered=True) is None


def test_no_share_means_no_read_and_no_delete(tmp_path):
    fleet_fixture(tmp_path)
    ctx = mkctx(tmp_path)
    fleet.run_inventory(ctx)
    down = mkctx(tmp_path, share=False)
    out = fleet.run_inventory(down)
    assert out["errors"] == ["inventory:share-not-mounted"] and out["deleted"] == 0
    assert len(down.index.refs("inventory:")) == 6


def test_the_primer_names_cards_from_pci_ids_and_is_byte_stable(tmp_path):
    fleet_fixture(tmp_path)
    ctx = mkctx(tmp_path)
    fleet.run_inventory(ctx)
    p1 = fleet.build_primer(ctx)
    assert p1 == fleet.build_primer(ctx)
    lines = p1.splitlines()
    assert lines[1].startswith("192.168.1.186 DELL2-PC: Windows XP SP3, AMD Athlon XP 2400+ 2 GHz, NVIDIA GeForce2 GTS 32 MB")
    assert lines[1].endswith(" - The office box")
    assert lines[2].startswith("192.168.1.243 V2BOX: Windows XP SP3, Pentium 170 MHz, Cirrus Logic GD5436 + 3dfx Voodoo2")
    assert lines[3].startswith("192.168.1.249 BIGBOX: Windows 10/11, ") and "GeForce RTX 4080 SUPER 4+ GB" in lines[3]
    assert "JUNK DRIVER NAME" not in p1
    assert "Also seen (older or build-VM records): DELL, STALE, W98BUILD" in p1   # 90 days old: not current
    out = fleet.run_primer(ctx)
    assert out["written"] == 1 and kconfig.primer_path(ctx.home).read_text() == p1
    assert fleet.run_primer(ctx)["written"] == 0


def test_cpu_clocks_that_wobble_give_the_same_primer_line():
    a = fleet.cpu_short({"cpu": {"brand": "Pentium", "mhz": 166}})
    b = fleet.cpu_short({"cpu": {"brand": "Pentium", "mhz": 167}})
    assert a == b == "Pentium 170 MHz"
    assert fleet.cpu_short({"cpu": {"brand": "Intel(R) Pentium(R) 4 CPU 3.00GHz", "mhz": 2993}}) == "Intel Pentium 4 3.00GHz"


# ------------------------------------------------------------------ library

def library(tmp_path):
    lib = tmp_path / "lib"
    for t, launch, req in (("Quake2", "quake2.exe\tQuake II\tquake2.exe\n# comment\n", {"min_cpu_mhz": 200,
                            "notes": "id Tech 2. " * 30}),
                           ("Descent1", "Play Descent.bat\tDescent\tdescent.ico\tDOS Games\n", None),
                           ("Thief2", "thief.exe\tThief II\tthief.ico\n", {"min_ram_mb": 64})):
        (lib / t).mkdir(parents=True)
        (lib / t / "launch.txt").write_text(launch)
        if req is not None:
            (lib / t / "requires.json").write_text(json.dumps(req))
    (lib / "_desktop").mkdir()
    (lib / "_patches").mkdir()
    (lib / "_patches" / "README.txt").write_text("# Patches\nDeus Ex 1.112fm applied.\n")
    return lib


def test_library_titles_and_patch_records(tmp_path):
    lib = library(tmp_path)
    ctx = mkctx(tmp_path)
    out = fleet.run_library(ctx)
    assert out["upserted"] == 4 and out["errors"] == []
    q = ctx.index.doc("library:Quake2", unfiltered=True)
    assert q["title"] == "Staged game Quake2: Quake II" and "- Quake II -> quake2.exe (icon quake2.exe)" in q["text"]
    assert "min_cpu_mhz: 200" in q["text"]
    d = ctx.index.doc("library:Descent1", unfiltered=True)
    assert "[folder DOS Games]" in d["text"] and "fail-open" in d["text"]
    assert ctx.index.doc("library:_patches:README.txt", unfiltered=True) is not None
    assert ctx.index.doc("library:_desktop", unfiltered=True) is None
    assert fleet.run_library(ctx)["upserted"] == 0
    (lib / "Thief2" / "launch.txt").write_text("thief.exe\tThief II - The Metal Age\tthief.ico\n")
    assert fleet.run_library(ctx)["upserted"] == 1
    import shutil
    shutil.rmtree(lib / "Thief2")
    assert fleet.run_library(ctx)["deleted"] == 1


# ------------------------------------------------------------------- compat

def test_compat_one_doc_per_title_with_measured_rows_only(tmp_path):
    db = fleetbook(tmp_path)
    con = sqlite3.connect(db)
    con.executescript("""
      CREATE TABLE compat_title (title TEXT PRIMARY KEY, display_name TEXT, engine TEXT, parent TEXT, kind TEXT,
                                 mp_design TEXT, in_library INTEGER, note TEXT, updated_at TEXT);
      CREATE TABLE v_compat_matrix (ip TEXT, hostname TEXT, title TEXT, deploy TEXT, gate TEXT, deploy_limiting TEXT,
        deploy_have TEXT, deploy_need TEXT, deploy_reason TEXT, runs TEXT, renderer TEXT, width INTEGER,
        height INTEGER, refresh_hz INTEGER, fullscreen TEXT, mp TEXT, mp_partner TEXT, mp_transport TEXT,
        mp_blocker TEXT, mp_remedy TEXT, measured_at TEXT, evidence TEXT);""")
    con.execute("INSERT INTO compat_title VALUES ('Halo','Halo: Combat Evolved','Blam','','title','lan',1,'one key per player','')")
    con.execute("INSERT INTO v_compat_matrix VALUES ('192.168.1.124','NSC-C5','Halo','gated','refused','cpu.sse2','none',"
                "'sse2','no SSE2','untested','unknown',NULL,NULL,NULL,'unknown','unknown','','unknown','','',"
                "'2026-12-01 10:00:00',0)")
    con.execute("INSERT INTO v_compat_matrix VALUES ('192.168.1.145','DELL2-PC','Halo','done','','','','','',"
                "'verified','d3d9',2560,1440,60,'yes','verified','192.168.1.123','udp','','',"
                "'2026-12-02 10:00:00',2)")
    con.execute("INSERT INTO v_compat_matrix VALUES ('192.168.1.171','NSC-5B','Halo','untested','','','','','',"
                "'untested','unknown',NULL,NULL,NULL,'unknown','unknown','','unknown','','','',0)")
    con.commit()
    con.close()
    ctx = mkctx(tmp_path)
    out = fleet.run_compat(ctx)
    assert out["upserted"] == 1
    d = ctx.index.doc("compat:Halo", unfiltered=True)
    assert d["title"] == "Fleet compatibility of Halo: Combat Evolved" and d["trusted"] == 1
    assert "192.168.1.124 NSC-C5: deploy gated; gate refused; limited by cpu.sse2" in d["text"]
    assert "renderer d3d9 2560x1440@60" in d["text"] and "Untested on: 192.168.1.171" in d["text"]
    assert "Halo: engine Blam; multiplayer design lan; in the library." in d["text"]
    assert "evidence items" not in d["text"].split("192.168.1.145")[0]       # a zero count is not evidence


# --------------------------------------------------------------------- host

DUTIES = {"groups": [{"group": "fleet services (systemd --user)", "rows": [
    {"unit": "retro-chat-brain", "name": "retro-chat-brain", "why": "the brain", "manager": "systemd --user",
     "active": "active", "enabled": "enabled", "state": "ok"}]}],
    "linger": {"user": "u", "linger": "yes", "state": "ok"},
    "probes": [{"probe": "game servers answer their own query protocol", "detail": "31/32 responding", "state": "down"}],
    "faults": 1}


def test_host_docs_and_no_secret_ever_reaches_them(tmp_path, monkeypatch):
    ctx = mkctx(tmp_path)
    (tmp_path / "backends.json").write_text(json.dumps({"default": "spark", "fallback": "claude", "backends": [
        {"id": "spark", "kind": "openai", "url": "http://192.168.1.217:9931", "key_file": "~/k.key",
         "api_key": "inline-SECRET-value-x9"}], "openai": {"max_tokens": 4096, "token": "abc-secret-zz"}}))
    monkeypatch.setattr(fleet, "read_duties", lambda cfg: DUTIES)
    monkeypatch.setattr(fleet, "read_facts", lambda: ("# Dev host facts: h\nRAM: 64 GB.", {"ips": ["192.168.1.132"]}))

    def fake_run(cmd, timeout):
        if cmd[:3] == ["systemctl", "--user", "cat"]:
            return 0, ("[Service]\nExecStart=/usr/bin/python3 brain.py\nEnvironment=LANPARTY_BRAIN_BRIDGE_TOKEN=tok-"
                       + "Zx9" * 8 + "\nEnvironment=RETRO_BRAIN_PROMPT_TIMEOUT=7200\n"
                       "ExecStart=/usr/bin/retro --session " + "q7Xk2Lm9Pz4Rt8Vw3Yb6Nc1Hd5Jf0GsAe8Tu3Wi" + "\n")
        return 0, "retro-chat-brain.service loaded active running\n"
    monkeypatch.setattr(fleet, "_run", fake_run)
    out = fleet.run_host(ctx)
    assert out["upserted"] == 4 and out["errors"] == []
    duties = ctx.index.doc("host:duties", unfiltered=True)
    assert "1 fault(s)" in duties["text"] and duties["meta"]["game_servers"] == 32 and duties["ts"] is None
    units = ctx.index.doc("host:units", unfiltered=True)["text"]
    assert "Zx9Zx9" not in units and "Environment=<a secret-named variable, dropped>" in units
    assert "Environment=RETRO_BRAIN_PROMPT_TIMEOUT=7200" in units           # a setting is not a secret
    assert "q7Xk2Lm9Pz4Rt8Vw3Yb6Nc1Hd5Jf0GsAe8Tu3Wi" not in units and "ExecStart=/usr/bin/retro --session" in units
    backends = ctx.index.doc("host:backends", unfiltered=True)["text"]
    assert "http://192.168.1.217:9931" in backends
    for s in ("inline-SECRET", "abc-secret", "k.key", "key_file", "api_key"):
        assert s not in backends
    assert fleet.run_host(ctx)["upserted"] == 0                  # unchanged host: nothing rewritten

    def boom(cfg):
        raise RuntimeError("rc2")
    monkeypatch.setattr(fleet, "read_duties", boom)
    out = fleet.run_host(ctx)
    assert out["errors"] == ["host:duties-RuntimeError"]
    assert ctx.index.doc("host:duties", unfiltered=True) is not None   # the previous read stays


def test_render_duties_counts_the_game_servers():
    text, meta = fleet.render_duties(DUTIES)
    assert meta == {"faults": 1, "services": ["retro-chat-brain"], "game_servers": 32}
    assert "- game servers answer their own query protocol: down - 31/32 responding" in text


def test_read_facts_reports_whether_the_gpu_is_on_the_bus(tmp_path):
    root = tmp_path / "sysroot"
    (root / "proc").mkdir(parents=True)
    (root / "proc" / "cpuinfo").write_text("processor\t: 0\nmodel name\t: AMD Ryzen 9\nprocessor\t: 1\n")
    (root / "proc" / "meminfo").write_text("MemTotal:       65536000 kB\n")
    (root / "proc" / "mounts").write_text("")
    dev = root / "sys" / "bus" / "pci" / "devices" / "0000:01:00.0"
    dev.mkdir(parents=True)
    (dev / "class").write_text("0x030000\n")
    (dev / "vendor").write_text("0x10de\n")
    (dev / "device").write_text("0x2b85\n")
    (dev / "config").write_bytes(bytes.fromhex("de10852b07041000"))
    text, meta = fleet.read_facts(str(root))
    assert "NVIDIA GeForce RTX 5090 at 0000:01:00.0." in text and "NVIDIA kernel driver: not loaded." in text
    assert meta["gpus_off_bus"] == []
    # Fallen off the bus: the cached ids still name the card, the live config read is all FF.
    (dev / "config").write_bytes(b"\xff" * 8)
    text, meta = fleet.read_facts(str(root))
    assert "NVIDIA GeForce RTX 5090 at 0000:01:00.0 - OFF THE BUS" in text and meta["gpus_off_bus"] == ["0000:01:00.0"]
    (dev / "config").unlink()
    assert "(liveness could not be read)" in fleet.read_facts(str(root))[0]
    for f in ("class", "vendor", "device"):
        (dev / f).unlink()
    dev.rmdir()
    assert "Display adapters enumerated on the PCI bus: NONE." in fleet.read_facts(str(root))[0]


# ----------------------------------------------------------- opnotes, files

def test_opnotes_are_trusted_and_the_index_note_is_denied(tmp_path):
    n = tmp_path / "notes"
    n.mkdir()
    (n / "MEMORY.md").write_text("- [a](a.md) index\n")
    (n / "pace-modes.md").write_text("---\nname: pace-modes\ndescription: Pace monitor mode switches\n---\n\nNever rapid-fire.\n")
    (n / "other.md").write_text("plain note\n")
    ctx = mkctx(tmp_path)
    out = fleet.run_opnotes(ctx)
    assert out["upserted"] == 2
    d = ctx.index.doc("opnote:proj:pace-modes", unfiltered=True)
    assert d["title"] == "Operator note (proj): Pace monitor mode switches" and d["trusted"] == 1
    assert "Never rapid-fire." in d["text"] and "description:" not in d["text"]
    assert ctx.index.doc("opnote:proj:MEMORY", unfiltered=True) is None
    (n / "other.md").unlink()
    assert fleet.run_opnotes(ctx)["deleted"] == 1


def test_hostfiles_respect_depth_extensions_vendor_dirs_and_never_read(tmp_path):
    vm = tmp_path / "vm"
    (vm / "a" / "b" / "c").mkdir(parents=True)
    (vm / "node_modules").mkdir()
    (vm / "run.sh").write_text("#!/bin/sh\nqemu-system-i386 -m 256\n")
    (vm / "a" / "notes.md").write_text("# notes\n")
    (vm / "a" / "b" / "deep.sh").write_text("echo too deep\n")
    (vm / "node_modules" / "x.md").write_text("vendored\n")
    (vm / "disk.qcow2").write_bytes(b"\0" * 100)
    (vm / "secret-notes.txt").write_text("hunter2\n")
    ctx = mkctx(tmp_path)
    fleet.run_hostfiles(ctx)
    assert sorted(ctx.index.refs("hostfile:")) == ["hostfile:vm:a/notes.md", "hostfile:vm:run.sh"]
    assert fleet.run_hostfiles(ctx)["upserted"] == 0


def test_tasks_are_history_never_injected_and_redacted(tmp_path):
    d = tmp_path / "tasks" / "192.168.1.243" / "done"
    d.mkdir(parents=True)
    (d / "t1.json").write_text(json.dumps({
        "id": "001790864131738-355692-desktop", "label": "desktop 800x600x16", "cmds": ["DISPLAYCFG set 800 600 16",
                                                                                     "REGREAD HKLM X"],
        "created": time.time() - 100, "finished": time.time() - 50, "attempts": 0,
        "results": [{"cmd": "DISPLAYCFG set 800 600 16", "ok": True, "output": "ok " + GH_TOKEN + " " + "x" * 900}]}))
    ctx = mkctx(tmp_path)
    assert fleet.run_tasks(ctx)["upserted"] == 1
    [ref] = ctx.index.refs("task:")
    t = ctx.index.doc(ref, unfiltered=True)
    assert t["inject"] == 0 and t["key"] == "192.168.1.243" and t["wclass"] == "task"
    assert GH_TOKEN not in t["text"] and "- REGREAD HKLM X -> not run" in t["text"]
    assert "x" * 700 not in t["text"]
    assert fleet.run_tasks(ctx)["upserted"] == 0


def test_passes_are_listed_in_dependency_order(tmp_path):
    names = [p.name for p in fleet.passes(kconfig.load_config(tmp_path / "x.json"))]
    assert names.index("inventory") < names.index("primer") and names.index("host") < names.index("primer")


def test_a_task_the_queue_pruned_stays_as_history(tmp_path):
    d = tmp_path / "tasks" / "192.168.1.124" / "failed"
    d.mkdir(parents=True)
    for i in range(5):
        (d / f"t{i}.json").write_text(json.dumps({"id": f"task-{i}", "label": "QUIT", "cmds": ["RESTART"],
                                                   "created": time.time(), "attempts": 3, "results": []}))
    ctx = mkctx(tmp_path)
    fleet.run_tasks(ctx)
    (d / "t0.json").unlink()                      # one of five: inside the deletion floor, so only the rule holds it
    out = fleet.run_tasks(ctx)
    assert out["deleted"] == 0 and len(ctx.index.refs("task:")) == 5


def test_a_pass_that_is_stopped_part_way_deletes_nothing(tmp_path):
    lib = library(tmp_path)
    ctx = mkctx(tmp_path)
    fleet.run_library(ctx)
    import shutil
    shutil.rmtree(lib / "Thief2")
    ctx.stop.set()
    out = fleet.run_library(ctx)
    assert out["deleted"] == 0 and ctx.index.doc("library:Thief2", unfiltered=True) is not None


def test_trust_follows_who_controls_the_text(tmp_path, monkeypatch):
    """DESIGN §1.1: operator-controlled sources are trusted; fleetbook (sessions
    write it on chat users' request) and task results are chat-derived."""
    fleetbook(tmp_path)
    fleet_fixture(tmp_path)
    library(tmp_path)
    n = tmp_path / "notes"
    n.mkdir()
    (n / "a.md").write_text("note\n")
    (tmp_path / "vm").mkdir()
    (tmp_path / "vm" / "run.sh").write_text("echo\n")
    d = tmp_path / "tasks" / "192.168.1.243" / "done"
    d.mkdir(parents=True)
    (d / "t.json").write_text(json.dumps({"id": "t", "cmds": ["PING"], "results": []}))
    (tmp_path / "backends.json").write_text(json.dumps({"backends": []}))
    monkeypatch.setattr(fleet, "read_duties", lambda cfg: DUTIES)
    monkeypatch.setattr(fleet, "read_facts", lambda: ("facts", {}))
    monkeypatch.setattr(fleet, "_run", lambda cmd, timeout: (0, "unit"))
    ctx = mkctx(tmp_path)
    for run in (fleet.run_fleetbook, fleet.run_inventory, fleet.run_library, fleet.run_host, fleet.run_opnotes,
                fleet.run_hostfiles, fleet.run_tasks):
        run(ctx)
    want = {"fleetbook:": 0, "task:": 0, "inventory:": 1, "library:": 1, "host:": 1, "opnote:": 1, "hostfile:": 1}
    for prefix, trusted in want.items():
        refs = ctx.index.refs(prefix)
        assert refs, prefix
        assert {ctx.index.doc(r, unfiltered=True, parts=())["trusted"] for r in refs} == {trusted}, prefix
