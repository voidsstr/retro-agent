"""lan_check.py --env K=V: a per-run environment override written into that run's
launcher batch only (used 2026-12-05 to measure .124 past its machine-wide vsync,
FX_GLIDE_SWAPINTERVAL=0). Pins: the option parses, it is optional (callers that
build their own Namespace without it keep working - two tests broke when it was
first added), and the source puts the set lines into the batch and the row."""
import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "..", "scripts", "benchmarks", "lan_check.py")


def text():
    return open(SRC, encoding="utf-8").read()


def test_env_option_is_declared_and_repeatable():
    s = text()
    assert re.search(r'add_argument\("--env", action="append"', s)


def test_missing_env_attribute_is_tolerated():
    s = text()
    assert 'getattr(args, "env", None)' in s
    assert "args.env or" not in s   # the first version, which broke callers


def test_set_lines_go_into_the_batch_and_the_row():
    s = text()
    assert 'extra_env = [f"set {kv}" for kv in env_kv]' in s
    assert '+ extra_env +' in s
    assert 'rec["extra_env"] = list(env_kv)' in s


def test_rtcw_soak_shots_are_read_from_the_servers_mod_dir():
    """RtCW follows the server's fs_game (omnibot) - the 12-05 soak's shots
    were in omnibot\\screenshots while the harness looked in main\\."""
    s = text()
    assert 'serve_mod = "omnibot"' in s
    assert r'p["shots"] = rf"{self.root}\{self.serve_mod}\screenshots"' in s


def test_cvar_option_is_strict_optional_and_q3_only():
    """lan_check.py --cvar NAME=VAL (2026-12-15, the texture-compression quality shots):
    +set right after the exe, recorded in the row, refused (not ignored) for a title
    without takes_cvars, and optional for callers that build their own Namespace."""
    s = text()
    assert re.search(r'add_argument\("--cvar", action="append"', s)
    assert 'parse_cvars(getattr(args, "cvar", None))' in s
    assert 'rec["cvars"] = dict(cvars)' in s
    assert "takes_cvars = True" in s and 'getattr(t, "takes_cvars", False)' in s
    import importlib.util, pytest
    spec = importlib.util.spec_from_file_location("lan_check_cvar", SRC)
    m = importlib.util.module_from_spec(spec)
    sys.argv = ["lan_check.py"]
    spec.loader.exec_module(m)
    assert m.parse_cvars(["r_ext_compressed_textures=1"]) == {"r_ext_compressed_textures": "1"}
    assert m.parse_cvars(None) == {}
    for bad in ("x", "a b=1", "x=1 2", 'x="1"'):
        with pytest.raises(SystemExit):
            m.parse_cvars([bad])
