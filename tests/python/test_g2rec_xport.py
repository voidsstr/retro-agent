"""g2rec's fake transport (_fxV2XGetTransport@4, voodoo-cleanroom/voodoo2/tools/g2rec/g2rec_xport.h;
WP8 step C of voodoo-cleanroom/docs/v2-minigl-plan.md, clean-room lane, 2026-12-22).

- tests/native/test_g2rec_xport.c, compiled on the host over a stand-in for the recorder's runtime:
  the decoded packet lines and every "!!! XPORT" check (run_all.sh runs it too; here it is built
  with -Werror and its summary line is read).
- The fake's 768 layouts (paramIndex x cull mode -> paramMask, cullStripHdr, vertexBytes) against
  the fork's packet oracle, fork_pktref_seq, built from the fork checkout and RUN AS A BLACK BOX
  (its output is data; no fork source is read). SKIPS LOUDLY without the fork checkout.
"""
import os
import re
import shutil
import subprocess

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
NATIVE = os.path.join(ROOT, "tests", "native", "test_g2rec_xport.c")
HEADER = os.path.join(ROOT, "voodoo-cleanroom", "voodoo2", "tools", "g2rec", "g2rec_xport.h")
FORK = os.path.join(ROOT, "voodoo-cleanroom", "build", "v2fork-xport")
PKTREF = os.path.join("glide2x", "cvg", "glide", "pktref", "build.sh")
CULLS = ("disable", "negative", "positive")
LINE = re.compile(r"^layout paramIndex=0x([0-9a-f]{2}) cull=(\d) paramMask=0x([0-9a-f]{8}) "
                  r"cullStripHdr=0x([0-9a-f]{8}) .*?vertexBytes=(\d+)")


@pytest.fixture(scope="module")
def native(tmp_path_factory):
    cc = shutil.which("cc") or shutil.which("gcc")
    if not cc:
        pytest.skip("!!! test_g2rec_xport.c NOT built: no host C compiler")
    out = str(tmp_path_factory.mktemp("xport") / "test_g2rec_xport")
    r = subprocess.run([cc, "-std=c11", "-O0", "-Wall", "-Werror", "-I" + os.path.dirname(NATIVE),
                        "-I" + os.path.join(os.path.dirname(NATIVE), "stubs"), NATIVE, "-lm", "-o", out],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return out


def test_the_native_checks_pass(native):
    r = subprocess.run([native], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout[-3000:]
    m = re.search(r"test_g2rec_xport: (\d+) passed, 0 failed", r.stdout)
    assert m and int(m.group(1)) >= 50, r.stdout[-2000:]


def layouts_of(text):
    rows = {}
    for line in text.splitlines():
        m = LINE.match(line)
        if m:
            rows[(int(m.group(1), 16), int(m.group(2)))] = (int(m.group(3), 16), int(m.group(4), 16),
                                                              int(m.group(5)))
    return rows


def test_every_layout_is_the_oracles(native, tmp_path):
    if not os.path.isfile(os.path.join(FORK, PKTREF)):
        pytest.skip("!!! the fake's 768 layouts NOT compared with the fork's packet oracle: no fork "
                    "checkout at %s (voodoo-cleanroom/build/v2fork-xport, branch voodoo2-g3-xport)" % FORK)
    out = str(tmp_path / "pktref")
    b = subprocess.run(["sh", PKTREF, "check", out], cwd=FORK, capture_output=True, text=True, timeout=600)
    seq = os.path.join(out, "fork_pktref_seq")
    if b.returncode != 0 or not os.path.isfile(seq):
        pytest.fail("the fork's packet oracle did not build: %s" % (b.stdout + b.stderr)[-2000:])
    inp = "".join("state paramIndex=0x%02x cull=%s\n" % (pi, CULLS[c]) for pi in range(256) for c in range(3))
    o = subprocess.run([seq], input=inp, capture_output=True, text=True, timeout=120)
    oracle = layouts_of(o.stdout)
    assert len(oracle) == 768, "the oracle printed %d layouts: %s" % (len(oracle), o.stdout[-500:])
    d = subprocess.run([native, "layouts"], capture_output=True, text=True, timeout=60)
    fake = layouts_of(d.stdout)
    assert len(fake) == 768
    bad = [(k, fake[k], oracle[k]) for k in sorted(oracle) if fake.get(k) != oracle[k]]
    assert not bad, "%d of 768 layouts differ, the first: paramIndex 0x%02x cull %d fake %s oracle %s" % (
        len(bad), bad[0][0][0], bad[0][0][1], [hex(x) for x in bad[0][1]], [hex(x) for x in bad[0][2]])


def test_proxy_mode_forwards_and_says_so():
    """Proxy mode forwards the export to G2NEXT.DLL's (looked up, never imported, so 3dfx's
    glide2x still loads) and logs that the MiniGL's triangles are not in the log."""
    s = open(HEADER).read()
    proxy = s[s.index("#ifndef G2REC_FAKE"):s.index("#else")]
    assert 'GetProcAddress(h, "_fxV2XGetTransport@4")' in proxy
    assert 'GetModuleHandleA("G2NEXT.DLL")' in proxy
    assert "forwarded to G2NEXT.DLL" in proxy and "NOT in this log" in proxy
    assert "mglx stays on step B" in proxy
