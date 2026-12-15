"""
benchmark_runner.py: every title path is `{root}` + a fixed suffix, and the
root is the first candidate in `roots` whose exists_check is really on the box.

Two defects this locks in (found 2026-11-23 on .240, a GAMESYNC-provisioned
Radeon 9800 XT box, while answering "run the benchmark" from its chat):

1. Every title read MISSING on a provisioned box: the manifest's paths were
   the old dedicated bench box's (C:\\Quake III Arena\\Quake3, C:\\UnrealTournament)
   while GAMESYNC puts every title under C:\\Games\\<Title>.
2. `alt_exists_check` was accepted as proof that UT was installed, and the run
   then launched from the PRIMARY workdir regardless - so a box with UT at
   C:\\UT passed the install check and every run failed to start, with the
   summary blaming the game ("no-result-file").

Driven through amain() against a fake agent that simulates the box's files,
so the preflight, the config UPLOAD, the LAUNCH line and the result DOWNLOAD
are all checked - no hardware.
"""

import argparse
import asyncio
import importlib.util
import json
import re
import sys
import types
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
RUNNER = REPO / "scripts" / "benchmarks" / "benchmark_runner.py"
MANIFEST = REPO / "scripts" / "benchmarks" / "benchmarks.json"
TAG = "geforce4-ti4600_{t}_1024x768_16bit_off"


@pytest.fixture()
def runner(monkeypatch, tmp_path):
    if not RUNNER.exists():
        pytest.skip(f"{RUNNER} not present")
    spec = importlib.util.spec_from_file_location("benchmark_runner_t", RUNNER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    async def nosleep(t, result=None):
        return result

    monkeypatch.setattr(mod, "asyncio", types.SimpleNamespace(sleep=nosleep))
    monkeypatch.setattr(mod, "RESULTS", tmp_path)
    monkeypatch.setattr(mod, "log", lambda msg: None)
    return mod


def make_box(mod, files, produce=None):
    """A fake RetroConnection class for a box holding `files`."""
    present = {f.lower() for f in files}
    produce = {k.lower(): v for k, v in (produce or {}).items()}
    calls = []

    class FakeConn:
        hostname, os_version = "FAKEBOX", "Win5.1"

        def __init__(self, host, port):
            pass

        async def connect(self, secret, timeout=15.0):
            return "OK FAKEBOX Win5.1"

        async def close(self):
            pass

        async def command_text(self, cmd, timeout=None):
            m = re.fullmatch(r'EXEC cmd /c if exist "(.*)" \(echo FOUND\) else \(echo MISSING\)', cmd)
            if m:
                return "FOUND" if m.group(1).lower() in present else "MISSING"
            calls.append(cmd)
            return "[]" if cmd == "PROCLIST" else ""

        async def send_command(self, cmd, binary_payload=None, timeout=None):
            calls.append(cmd)
            return 0, b"OK"

        async def command_binary(self, cmd, timeout=None):
            calls.append(cmd)
            launched = [c for c in calls if c.startswith("LAUNCH ")]
            exe_ok = any(re.search(r'start "bench" "([^"]+)"', c).group(1).lower() in present
                         for c in launched)
            text = produce.get(cmd[len("DOWNLOAD "):].lower())
            if text is None or not exe_ok:
                raise mod.RetroProtocolError("no such file")
            return text.encode()

    return FakeConn, calls


def run(mod, monkeypatch, files, titles, produce=None, manifest=MANIFEST, dry=False):
    conn_cls, calls = make_box(mod, files, produce)
    monkeypatch.setattr(mod, "RetroConnection", conn_cls)
    args = argparse.Namespace(host="10.9.9.9", card="geforce4-ti4600", titles=titles,
                              resolutions="1024x768", depth="16", fsaa="off",
                              renderdevice=None, manifest=str(manifest), dry_run=dry)
    rc = asyncio.run(mod.amain(args))
    return rc, calls


def test_every_title_is_rooted_and_alt_exists_check_is_gone():
    titles = json.loads(MANIFEST.read_text())["titles"]
    for tid, t in titles.items():
        assert t.get("roots"), f"{tid}: no roots"
        assert "alt_exists_check" not in t, f"{tid}: alt_exists_check is back"
        for key in ("workdir", "exists_check", "launch"):
            assert t[key].startswith("{root}"), f"{tid}.{key} = {t[key]!r}"
        if t.get("config"):
            assert t["config"]["target"].startswith("{root}"), tid


def test_ut_at_the_alternate_path_launches_from_that_path(runner, monkeypatch):
    """The alt_exists_check bug: detected at C:\\UT, launched from C:\\UnrealTournament."""
    rc, calls = run(runner, monkeypatch, [r"C:\UT\System\UnrealTournament.exe"], "ut",
                    produce={r"C:\UT\System\Benchmark\benchmark.log": "Average 55.5 fps"})
    assert rc == 0
    assert r"UPLOAD C:\UT\System\bench.ini" in calls
    launch = [c for c in calls if c.startswith("LAUNCH ")]
    assert launch == [r'LAUNCH cmd /c cd /d "C:\UT\System" && start "bench" '
                      r'"C:\UT\System\UnrealTournament.exe" DM-Morpheus.unr?quickstart=true '
                      r'-benchmark -seconds=30 -ini=bench.ini -userini=benchuser.ini -nosound']
    assert r"DOWNLOAD C:\UT\System\Benchmark\benchmark.log" in calls
    # the old bug's signature: anything aimed at the primary path that is not there
    assert not any("C:\\UnrealTournament" in c for c in calls), calls


def test_a_gamesync_box_is_found_under_c_games(runner, monkeypatch):
    files = [r"C:\Games\Quake3-TeamArena\quake3.exe",
             r"C:\Games\UnrealTournament\System\UnrealTournament.exe",
             r"C:\Games\DeusEx\SYSTEM\DEUSEX.EXE",
             r"C:\Games\SeriousSamFirstEncounter\Bin\SeriousSam.exe"]
    q3log = rf"C:\Games\Quake3-TeamArena\baseq3\bench_{TAG.format(t='quake3')}.log"
    rc, calls = run(runner, monkeypatch, files, "quake3,ut,deusex,serioussam,giants",
                    produce={q3log: "1260 frames 10.5 seconds 120.0 fps"})
    assert rc == 0
    launches = [c for c in calls if c.startswith("LAUNCH ")]
    assert len(launches) == 4          # giants is not installed: never launched
    assert r'cd /d "C:\Games\Quake3-TeamArena" && start "bench" "C:\Games\Quake3-TeamArena\quake3.exe"' in launches[0]
    assert r'cd /d "C:\Games\UnrealTournament\System"' in launches[1]
    assert r'cd /d "C:\Games\DeusEx\System"' in launches[2]
    assert r'"C:\Games\SeriousSamFirstEncounter\Bin\SeriousSam.exe"' in launches[3]
    assert r"UPLOAD C:\Games\SeriousSamFirstEncounter\Scripts\bench.ini" in calls
    assert f"DOWNLOAD {q3log}" in calls
    assert not any("{root}" in c for c in calls), "an unresolved {root} reached the agent"


def test_the_dedicated_bench_box_layout_is_unchanged(runner, monkeypatch):
    log = rf"C:\Quake III Arena\Quake3\baseq3\bench_{TAG.format(t='quake3')}.log"
    rc, calls = run(runner, monkeypatch, [r"C:\Quake III Arena\Quake3\quake3.exe"], "quake3",
                    produce={log: "1260 frames 10.5 seconds 120.0 fps"})
    assert rc == 0
    assert [c for c in calls if c.startswith("LAUNCH ")] == [
        r'LAUNCH cmd /c cd /d "C:\Quake III Arena\Quake3" && start "bench" '
        r'"C:\Quake III Arena\Quake3\quake3.exe" +set fs_game baseq3 +set logfile 2 +exec bench.cfg']


def test_a_root_inside_the_launch_arguments_is_resolved(runner, monkeypatch):
    res = rf"C:\Games\3DMark2001\result_{TAG.format(t='3dmark2001')}.txt"
    rc, calls = run(runner, monkeypatch, [r"C:\Games\3DMark2001\3DMark2001.exe"], "3dmark2001",
                    produce={res: "6,543 3DMarks"})
    assert rc == 0
    launch = [c for c in calls if c.startswith("LAUNCH ")][0]
    assert launch.endswith(f"-batch -resultfile={res}")


def test_nothing_installed_refuses_and_launches_nothing(runner, monkeypatch):
    rc, calls = run(runner, monkeypatch, [], "all")
    assert rc == 4
    assert not any(c.startswith(("LAUNCH ", "UPLOAD ")) for c in calls)


def test_an_old_style_title_still_needs_its_exe(runner, monkeypatch, tmp_path):
    """A title written with literal paths and no `roots` must still be checked:
    reporting it installed unchecked is the alt_exists_check failure again."""
    man = json.loads(MANIFEST.read_text())
    q3 = dict(man["titles"]["quake3"])
    q3.pop("roots")
    for key in ("workdir", "exists_check", "result_file", "launch"):
        q3[key] = q3[key].replace("{root}", r"C:\Quake III Arena\Quake3")
    q3["config"] = dict(q3["config"], target=q3["config"]["target"].replace(
        "{root}", r"C:\Quake III Arena\Quake3"))
    man["titles"] = {"oldstyle": q3}
    p = tmp_path / "old.json"
    p.write_text(json.dumps(man))
    rc, calls = run(runner, monkeypatch, [], "oldstyle", manifest=p)
    assert rc == 4, "an absent old-style title was reported installed"
    assert not any(c.startswith("LAUNCH ") for c in calls)


def test_ut_prefers_the_436_tree_every_box_can_run(runner, monkeypatch):
    """Both UT trees on one box: the 436 tree must win. GAMESYNC never deletes, so
    the non-SSE2 boxes that were copied the OldUnreal 469e tree before the gate
    still hold it (.133 and .143 - compat DB: deployed, exits 0xC000001D/E before
    rendering, and the WER-held process LINGERS in PROCLIST, which a process-
    presence wait reads as 'still running'). 436 runs on every box and is the
    tree every other bench tool here uses (v56k_bench, utbench_sweep)."""
    files = [r"C:\Games\UnrealTournament\System\UnrealTournament.exe",
             r"C:\Games\UnrealTournament436\System\UnrealTournament.exe"]
    rc, calls = run(runner, monkeypatch, files, "ut",
                    produce={r"C:\Games\UnrealTournament436\System\Benchmark\benchmark.log": "Average 50 fps"})
    launch = [c for c in calls if c.startswith("LAUNCH ")]
    assert r'cd /d "C:\Games\UnrealTournament436\System"' in launch[0], launch


def test_each_row_records_the_root_that_produced_it(runner, monkeypatch, tmp_path):
    """A 'ut' row can be OldUnreal 469e on one box and retail 436 on another;
    numbers belong to the build that produced them, so meta.json says which
    install ran. (results.csv keeps its columns; the row dict carries it.)"""
    files = [r"C:\Games\UnrealTournament\System\UnrealTournament.exe",
             r"C:\Games\UnrealTournament436\System\UnrealTournament.exe"]
    run(runner, monkeypatch, files, "ut",
        produce={r"C:\Games\UnrealTournament436\System\Benchmark\benchmark.log": "Average 50 fps"})
    metas = list(tmp_path.rglob("meta.json"))
    assert len(metas) == 1, metas
    rows = json.loads(metas[0].read_text())["rows"]
    assert rows and all(r.get("root") == r"C:\Games\UnrealTournament436" for r in rows), rows


# --------------------------------------------------------------------------- #
# Quake III: the template's compression line, and the player's q3config.cfg
# (2026-12-15). On the Voodoo 5 6000 box q3config.cfg is v56k_tune.py's tuned
# file - compressed textures, the user's choice - and quake3.exe saves every
# ARCHIVE cvar bench.cfg sets into it on its first frame.
# --------------------------------------------------------------------------- #

TEMPLATE = REPO / "scripts" / "benchmarks" / "templates" / "quake3_bench.cfg"
LIB = Path("/mnt/retro-share/Files/Games-Library")


def _template_sets():
    return re.findall(r'(?im)^\s*seta?\s+(\S+)\s+"?([^"\r\n]*)"?', TEMPLATE.read_text())


def test_the_quake3_template_sets_quake3s_own_compression_cvar():
    """The template said `r_ext_compress_textures` - Jedi Academy's name;
    quake3.exe has none - so the suite's Quake III rows took whatever the
    player's q3config.cfg asked for: compressed (about +6% on the V5 6000)
    after a desktop launcher, uncompressed after a V5 bench run."""
    sets = dict(_template_sets())
    assert sets.get("r_ext_compressed_textures") == "0"
    assert "r_ext_compress_textures" not in sets
    # no template of this suite sets Raven's name - none runs a Raven engine
    for t in TEMPLATE.parent.iterdir():
        assert not re.search(r"(?im)^\s*seta?\s+r_ext_compress_textures\b", t.read_text(errors="replace")), t.name
    text = TEMPLATE.read_text()
    assert text.index("r_ext_compressed_textures") < text.index("vid_restart"), "latched: before vid_restart"


def test_every_cvar_the_quake3_template_sets_is_quake3s():
    """A name quake3.exe does not register is a line that does nothing. (cg_*
    belong to the cgame module, in pak0.pk3's QVM, not the exe.)"""
    exe = LIB / "Quake3-TeamArena" / "quake3.exe"
    if not exe.is_file():
        pytest.skip(f"SKIPPED LOUDLY: {exe} not reachable - the template's cvar names were NOT "
                    f"checked against quake3.exe")
    data = exe.read_bytes().lower()
    names = [n for n, _ in _template_sets() if not n.lower().startswith("cg_")]
    assert "r_ext_compressed_textures" in names and len(names) >= 12
    for name in names:
        assert re.search(rb"(?<![a-z0-9_])" + re.escape(name.lower().encode()) + rb"\x00", data), \
            f"quake3.exe has no {name}"


def store_box(mod, files, on_launch=None, unreadable=(), noanswer=(), undeletable=()):
    """A fake agent over a file table, for the restore path: DOWNLOAD and
    UPLOAD read and write it, `if exist` and `del` act on it, and LAUNCH runs
    `on_launch(files)` - the game writing its config."""
    calls = []

    class FakeConn:
        hostname, os_version = "FAKEBOX", "Win5.1"

        def __init__(self, host, port):
            pass

        async def connect(self, secret, timeout=15.0):
            return "OK FAKEBOX Win5.1"

        async def close(self):
            pass

        async def command_text(self, cmd, timeout=None):
            calls.append(cmd)
            m = re.fullmatch(r'EXEC cmd /c if exist "(.*)" \(echo FOUND\) else \(echo MISSING\)', cmd)
            if m:
                if m.group(1) in noanswer:
                    return "__ERR__ timed out"
                return "FOUND" if m.group(1).lower() in {f.lower() for f in files} else "MISSING"
            m = re.fullmatch(r'EXEC cmd /c del /f /q "(.*)"', cmd)
            if m:
                if m.group(1) not in undeletable:
                    files.pop(m.group(1), None)
                return ""
            if cmd.startswith("LAUNCH ") and on_launch:
                on_launch(files)
            return "[]" if cmd == "PROCLIST" else ""

        async def send_command(self, cmd, binary_payload=None, timeout=None):
            calls.append(cmd)
            if cmd.startswith("UPLOAD ") and binary_payload is not None:
                files[cmd[len("UPLOAD "):]] = binary_payload
            return 0, b"OK"

        async def command_binary(self, cmd, timeout=None):
            calls.append(cmd)
            path = cmd[len("DOWNLOAD "):]
            if path in unreadable or path not in files:
                raise mod.RetroProtocolError("no such file")
            return files[path]

    return FakeConn, calls


def _run_store(mod, monkeypatch, files, **kw):
    conn_cls, calls = store_box(mod, files, **kw)
    monkeypatch.setattr(mod, "RetroConnection", conn_cls)
    args = argparse.Namespace(host="10.9.9.9", card="voodoo5-6000", titles="quake3",
                              resolutions="1024x768", depth="16", fsaa="off",
                              renderdevice=None, manifest=str(MANIFEST), dry_run=False)
    return asyncio.run(mod.amain(args)), calls


Q3 = r"C:\Games\Quake3-TeamArena"
OWN = b'seta r_ext_compressed_textures "1"\r\nseta r_mode "4"\r\nseta r_colorbits "32"\r\n'


def test_the_players_q3config_is_put_back_after_a_run(runner, monkeypatch, tmp_path):
    """bench.cfg's seta lines (r_mode -1, r_colorbits 16, compression 0 ...)
    land in q3config.cfg; the runner keeps the player's file before the run
    and puts it back after it, read back - whatever the run's outcome."""
    q3cfg = rf"{Q3}\baseq3\q3config.cfg"
    result = rf"{Q3}\baseq3\bench_voodoo5-6000_quake3_1024x768_16bit_off.log"

    def game(files):
        files[q3cfg] = b'seta r_ext_compressed_textures "0"\r\nseta r_mode "-1"\r\nseta r_colorbits "16"\r\n'
        files[result] = b"1260 frames 10.5 seconds 120.0 fps"

    files = {rf"{Q3}\quake3.exe": b"MZ", q3cfg: OWN}
    rc, calls = _run_store(runner, monkeypatch, files, on_launch=game)
    assert rc == 0 and files[q3cfg] == OWN
    first = calls.index(f"DOWNLOAD {q3cfg}")
    assert first < next(i for i, c in enumerate(calls) if c.startswith("LAUNCH ")), "kept before the run"
    assert calls.count(f"UPLOAD {q3cfg}") == 1 and calls[-1] == f"DOWNLOAD {q3cfg}", "put back, read back"
    # a run that failed to launch still gives the file back (the finally)
    files = {rf"{Q3}\quake3.exe": b"MZ", q3cfg: OWN}

    def nolaunch(files):
        files[q3cfg] = b"half-written by a run that died"
        raise runner.RetroProtocolError("CreateProcess failed")

    rc, calls = _run_store(runner, monkeypatch, files, on_launch=nolaunch)
    assert files[q3cfg] == OWN
    # a config the run created is removed again - and one that will not go is
    # said on the row, never taken for done
    files = {rf"{Q3}\quake3.exe": b"MZ"}
    rc, calls = _run_store(runner, monkeypatch, files, on_launch=game)
    assert q3cfg not in files
    files = {rf"{Q3}\quake3.exe": b"MZ"}
    monkeypatch.setattr(runner, "RESULTS", tmp_path / "locked")
    rc, calls = _run_store(runner, monkeypatch, files, on_launch=game, undeletable={q3cfg})
    rows = json.loads(next((tmp_path / "locked").rglob("meta.json")).read_text())["rows"]
    assert "NOT PUT BACK" in rows[0]["status"] and "could not be removed" in rows[0]["status"]


def test_a_players_config_that_cannot_be_read_stops_the_run(runner, monkeypatch, tmp_path):
    """'Not there' would be a guess, and putting a guess back deletes the
    player's file: a config that is there but unreadable - or one whose
    existence the agent did not answer (path_exists reads that as 'missing')
    - means no run."""
    q3cfg = rf"{Q3}\baseq3\q3config.cfg"
    for kw in ({"unreadable": {q3cfg}}, {"unreadable": {q3cfg}, "noanswer": {q3cfg}}):
        files = {rf"{Q3}\quake3.exe": b"MZ", q3cfg: OWN}
        monkeypatch.setattr(runner, "RESULTS", tmp_path / str(len(kw)))
        rc, calls = _run_store(runner, monkeypatch, files, **kw)
        assert not [c for c in calls if c.startswith(("LAUNCH ", "UPLOAD "))], kw
        rows = json.loads(next((tmp_path / str(len(kw))).rglob("meta.json")).read_text())["rows"]
        assert rows[0]["status"].startswith("restore-keep-failed") and files[q3cfg] == OWN, kw
