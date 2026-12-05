"""An id-engine startup cfg must fit the engine's 8 KB command buffer.

Measured on .243 2026-12-05: SiN Gold's base/autoexec.cfg had grown to 10,043
bytes of mostly comments. Cbuf_AddText drops a file that does not fit - the
WHOLE file, one console line `Cbuf_AddText: overflow` - so none of it ran on
any box, including its `exec fleetres.cfg`: the Voodoo launcher's texture,
sound (s_loadas8bit 0) and resolution settings never applied. Trimmed to
~1.2 KB (notes moved to README-AUTOEXEC.txt) the log reads `execing
autoexec.cfg` -> `execing fleetres.cfg`. The validator now FAILS a startup
cfg over 7168 bytes (config-too-big).
"""
import importlib.util
import os

import pytest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
spec = importlib.util.spec_from_file_location(
    "vsl", os.path.join(REPO, "scripts", "validate-staged-library.py"))
vsl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vsl)
SIN = "/mnt/retro-share/Files/Games-Library/SiNGold"


def _title(tmp_path, cfg_bytes, name="autoexec.cfg"):
    (tmp_path / "sin.exe").write_bytes(b"MZ")
    (tmp_path / "base").mkdir()
    (tmp_path / "base" / name).write_bytes(cfg_bytes)
    return str(tmp_path)


def _checks(tdir):
    return [(sev, chk) for sev, chk, _ in vsl.id_engine_cfg_problems(tdir)]


def test_a_10k_autoexec_fails(tmp_path):
    body = b"// " + b"x" * 76 + b"\r\n"
    t = _title(tmp_path, body * 125 + b"exec fleetres.cfg\r\n")   # ~10 KB, like SiN's
    assert ("fail", "config-too-big") in _checks(t)


def test_a_small_autoexec_passes(tmp_path):
    t = _title(tmp_path, b'set vid_ref "gl"\r\nexec fleetres.cfg\r\n')
    assert ("fail", "config-too-big") not in _checks(t)


def test_a_big_data_cfg_is_not_a_startup_cfg(tmp_path):
    # RtCW's translation.cfg / Steam dxsupport.cfg are data, never exec'd
    t = _title(tmp_path, b"x" * 20000, name="translation.cfg")
    assert ("fail", "config-too-big") not in _checks(t)


def test_the_limit_sits_below_the_buffer():
    assert vsl.CBUF_BYTES == 8192 and vsl.CBUF_SAFE < vsl.CBUF_BYTES


@pytest.mark.parametrize("mod", ["base", "ctf", "2015"])
def test_shipped_sin_autoexecs_fit(mod):
    p = os.path.join(SIN, mod, "autoexec.cfg")
    if not os.path.isfile(p):
        pytest.skip("share not mounted - SiN autoexec size NOT checked")
    data = open(p, "rb").read()
    assert len(data) <= vsl.CBUF_SAFE, (p, len(data))
    assert b"exec fleetres.cfg" in data
