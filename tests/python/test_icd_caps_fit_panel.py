"""The ICD's capability table must fit the 3dfx Control Panel's marker list, with
room to spare (clean-room lane; ICD 0.1.93+, panel 2.3.0+).

REVIEW FINDING (2026-12-16, major, reuse track): the panel collects an ICD's
capability markers (fork fxcaps.h: "RETROGL_CAPS 1", "RETROGL_CAP:<VAR>=<value>",
"RETROGL_DEFAULT:<VAR>=<value>") into a list of CTL_CAPS_MAX bytes
(scripts/3dfx/3dfxctl/ctl_logic.h). Panel 2.3.0 - the one on the share - holds
1536 and keeps NO markers when they do not all fit ("an overflow keeps none -
fail-closed"): every gated choice then disappears from the panel (DOT3 draw/skip/
0, Force texture compression, the emulation scope, ...) and nothing says why.
Measured with the panel's own collector: ICD 0.1.93 r10 = 38 markers / 1259 B,
retro3dfx-094-reuse = 42 / 1395 (its four RETROGL_TNL_REUSE markers); merged with
the palette (c1395e9, +4) and cube (21ecaae, +1) tracks = 47 / 1561 - OVER; the
compactfix branch + palette + cube = 43 / 1425. No test tied fxcaps.h to the list.
Panel 2.4.0+ (branch worktree-panel24, not yet on the share) holds 8192 and keeps
what fit on an overflow, reported - until it is published, 2.3.0's limit is the
one a release must fit.

So, with the TRUE collector (this checkout's ctl_logic.h, compiled) over the TRUE
table (the fork's fxcaps.h, compiled: rgl_caps[] written out as whole
NUL-terminated strings, as the linker lays literals out):
  (a) the clone checkout's table - at a landing, the MERGED table - is collected
      whole and fits the panel's list with HEADROOM bytes to spare. A landing
      that merges more markers than the checkout's panel holds FAILS here;
  (b) each committed ICD build carries exactly the table of the fork commit it
      was built from (no marker twice, none missing, nothing else collected), so
      (a)'s model of the image is the real image's;
  (c) the check itself: a table one byte over the budget fails it, one at the
      budget passes.
Skips loudly without a fork clone or a host C compiler.
"""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
LOGIC = ROOT / "scripts" / "3dfx" / "3dfxctl" / "ctl_logic.h"
CLONES = (ROOT / "voodoo-cleanroom/build/retro3dfx-gl",
          Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-gl"))
CAPS = "src/mesa/drivers/glide/fxcaps.h"
EVID = ROOT / "voodoo-cleanroom" / "vcr-kmd" / "evidence"
# committed builds and the fork commit each was built from
BUILT = (
    (EVID / "perf_1215/doom3_093/opengl32_retail_v0.1.93_r10.dll",          # def82204
     "26d6ee5e56c7de8751d1dc381f30994799c43564"),
    (EVID / "tnlreuse_1216/opengl32_retail_v0.1.94_tnlreuse_dfce8fe3.dll",
     "6caafb4dffaaebfe8fea3f3e0e29d831915ca89e"),
    (EVID / "tnlreuse_1216/opengl32_retail_v0.1.94_compactfix_b7ee55df.dll",
     "56d102b5b80d12d3a6746a94f77d042745f69439"),
)
# Two more markers of the usual length (~32 bytes with the NUL): a table leaving
# less is one switch away from an overflow that would empty the whole panel list.
HEADROOM = 64

SCAN_C = r"""
#include <stdio.h>
#include <stdlib.h>
#include "ctl_logic.h"
/* argv[1] = an image (a DLL, or a table written by table.c). Prints the panel's
 * list size, what the panel's own call returns, how many markers there are and
 * the bytes a list needs to hold them all, then every marker. */
int main(int argc, char **argv)
{
    static char big[1 << 20], panel[CTL_CAPS_MAX];
    FILE *f;
    long len;
    char *img;
    const char *p;
    unsigned need = 1;              /* the list's closing NUL */
    int n_panel, n_all;
    if (argc < 2 || !(f = fopen(argv[1], "rb")))
        return 2;
    fseek(f, 0, SEEK_END);
    len = ftell(f);
    fseek(f, 0, SEEK_SET);
    img = malloc(len ? len : 1);
    if (!img || fread(img, 1, len, f) != (size_t) len)
        return 3;
    fclose(f);
    n_panel = ctl_caps_collect(img, (unsigned long) len, panel, CTL_CAPS_MAX);
    n_all = ctl_caps_collect(img, (unsigned long) len, big, sizeof big);
    for (p = big; *p; p += strlen(p) + 1)
        need += (unsigned) strlen(p) + 1;
    printf("max %d\npanel %d\nall %d\nneed %u\n", CTL_CAPS_MAX, n_panel, n_all, need);
    for (p = big; *p; p += strlen(p) + 1)
        printf("m %s\n", p);
    return 0;
}
"""

TABLE_C = r"""
#include <stdio.h>
#include <string.h>
#include "fxcaps.h"
/* rgl_caps[] as the linker lays the literals out: whole NUL-terminated strings */
int main(int argc, char **argv)
{
    FILE *f;
    int i;
    if (argc < 2 || !(f = fopen(argv[1], "wb")))
        return 2;
    fputc(0, f);
    for (i = 0; rgl_caps[i]; i++)
        fwrite(rgl_caps[i], 1, strlen(rgl_caps[i]) + 1, f);
    fclose(f);
    printf("%d\n", i);
    return 0;
}
"""


def _cc():
    cc = os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc") or shutil.which("clang")
    if not cc:
        pytest.skip("no host C compiler - the panel-fit checks did NOT run")
    return cc


def _clone():
    c = next((p for p in CLONES if (p / CAPS).is_file()), None)
    if c is None:
        pytest.skip("no retro3dfx-gl clone carrying fxcaps.h (ICD 0.1.93+) under "
                    "voodoo-cleanroom/build/ - the panel-fit checks did NOT run")
    return c


@pytest.fixture(scope="module")
def scanner(tmp_path_factory):
    cc, d = _cc(), tmp_path_factory.mktemp("capsfit")
    (d / "scan.c").write_text(SCAN_C)
    r = subprocess.run([cc, "-O1", "-w", "-I", str(LOGIC.parent), str(d / "scan.c"),
                        "-o", str(d / "scan")], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, f"the panel's collector did not build:\n{r.stderr[-2000:]}"
    return d


def _scan(scanner, image):
    r = subprocess.run([str(scanner / "scan"), str(image)], capture_output=True, text=True,
                       timeout=120)
    assert r.returncode == 0, r.stderr
    out = {"markers": []}
    for ln in r.stdout.splitlines():
        k, v = ln.split(" ", 1)
        if k == "m":
            out["markers"].append(v)
        else:
            out[k] = int(v)
    return out


def _table(scanner, caps_text, tag):
    """Compile one fxcaps.h (the TRUE text) and write its table as an image;
    returns (image path, entries in rgl_caps)."""
    d = scanner / tag
    d.mkdir(exist_ok=True)
    (d / "fxcaps.h").write_bytes(caps_text)
    (d / "table.c").write_text(TABLE_C)
    r = subprocess.run([_cc(), "-O0", "-w", "-I", str(d), str(d / "table.c"), "-o",
                        str(d / "table")], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, f"fxcaps.h ({tag}) did not compile:\n{r.stderr[-2000:]}"
    r = subprocess.run([str(d / "table"), str(d / "table.bin")], capture_output=True, text=True,
                       timeout=60)
    assert r.returncode == 0, r.stderr
    return d / "table.bin", int(r.stdout)


def _check_fits(s, entries, what):
    assert s["all"] == entries, \
        f"{what}: the panel collects {s['all']} of the table's {entries} entries - a marker " \
        "it refuses is one no panel row can see"
    budget = s["max"] - HEADROOM
    assert s["need"] <= budget, (
        f"{what}: {entries} markers need {s['need']} bytes of the 3dfx Control Panel's "
        f"{s['max']}-byte list (CTL_CAPS_MAX, scripts/3dfx/3dfxctl/ctl_logic.h), more than "
        f"{budget} ({HEADROOM} kept free). Panel 2.3.0 keeps NO marker when the list "
        "overflows - every gated choice disappears from the panel. Land a panel with a "
        "larger list first (2.4.0+: 8192, keeps what fit and says so) and publish it, or "
        "declare fewer markers.")
    assert s["panel"] == entries, f"{what}: the panel's own call returned {s['panel']}"


def test_the_checkout_table_fits_the_panel_with_room_to_spare(scanner):
    clone = _clone()
    image, entries = _table(scanner, (clone / CAPS).read_bytes(), "checkout")
    s = _scan(scanner, image)
    _check_fits(s, entries, f"the ICD table of {clone}")


def test_each_committed_build_carries_exactly_its_table(scanner):
    """(b): the image model of (a) is the real one - each DLL carries exactly the
    markers of the fork commit it was built from, each once."""
    clone = next((p for p in CLONES if (p / ".git").exists()), None)
    if clone is None:
        pytest.skip("no retro3dfx-gl clone - the built-image checks did NOT run")
    checked = 0
    for dll, rev in BUILT:
        assert dll.is_file(), f"{dll} is committed with this test - it is gone"
        r = subprocess.run(["git", "-C", str(clone), "show", f"{rev}:{CAPS}"],
                           capture_output=True, timeout=60)
        if r.returncode:
            continue
        image, entries = _table(scanner, r.stdout, rev[:7])
        want = _scan(scanner, image)
        got = _scan(scanner, dll)
        assert got["markers"] == want["markers"], \
            f"{dll.name}: the markers in the image are not its table's ({rev[:7]})"
        assert got["all"] == entries == want["all"], f"{dll.name}: a marker twice or missing"
        assert got["need"] == want["need"]
        checked += 1
    if not checked:
        pytest.skip("the clone's history holds none of the built commits - did NOT run")


def test_the_check_fails_one_byte_over_the_budget(scanner):
    """(c): build tables of exactly the budget and one byte more from real-looking
    markers and run the same check."""
    s0 = _scan(scanner, _table(scanner, b'static const char *const rgl_caps[] = '
                               b'{ "RETROGL_CAPS 1", 0 };\n', "probe")[0])
    budget = s0["max"] - HEADROOM
    for over in (0, 1):
        # "RETROGL_CAPS 1" + markers of the usual size, the last one sized so the
        # list needs exactly budget + over bytes (each marker + its NUL, + 1 for
        # the list's closing NUL)
        need, ms = 1 + len("RETROGL_CAPS 1") + 1, []
        while budget + over - need > 64:
            ms.append("RETROGL_CAP:RETROGL_FIT%07d=1" % len(ms))
            need += len(ms[-1]) + 1
        last = budget + over - need - 1                     # the last marker's characters
        head = "RETROGL_CAP:RETROGL_FITLAST="
        assert len(head) < last <= 96
        ms.append(head + "x" * (last - len(head)))
        text = ("static const char *const rgl_caps[] = {\n \"RETROGL_CAPS 1\",\n"
                + "".join(' "%s",\n' % m for m in ms) + " 0\n};\n").encode()
        image, entries = _table(scanner, text, "budget%d" % over)
        s = _scan(scanner, image)
        assert s["need"] == budget + over, (s["need"], budget + over)
        if over:
            with pytest.raises(AssertionError, match="more than"):
                _check_fits(s, entries, "a table one byte over the budget")
        else:
            _check_fits(s, entries, "a table exactly at the budget")
