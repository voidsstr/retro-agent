"""Nothing derived from the display is written unless the display is the box's
monitor; no refresh "raise" is a relabel (agent 1.104.2).

THE DEFECTS (DELL2-PC, .145, Windows 7 x64, AMD RX 560, HP 2511, 2026-12-15)
---------------------------------------------------------------------------
1. **The 59 -> 60 Hz relabel.** At 2026-11-23 18:30:52 GAMERES "raised" the
   persisted desktop from 59 to 60 Hz. 59 is Windows' legacy name for 59.94 Hz,
   so the only change was the label: the GraphicsDrivers\\Configuration record
   went from VSyncFreq 60000/1001 to 60/1 at the SAME 148.352 MHz clock. Every
   normal boot after it (3 of 3) hung at a black screen before logon; restoring
   the record from Last Known Good gave 2 good boots of 2.
2. **Measuring the wrong machine.** Started in Safe Mode to get past that, the
   agent read "NO EDID - assuming a 4:3 tube" and rewrote 65 game values to
   800x600; autodeploy then ran two full GAMESYNCs there (4,323 files, 28 more
   resolution values, one more title gated on a gpu 0000:0000 profile), and
   hwpublish published that profile to the fleet inventory.

THE FIX
-------
* ``agent/shared/dispblind.h`` decides (tests/native/test_dispblind.c), and
  ``gameres_display_verdict()`` asks Windows: Safe Mode (SM_CLEANBOOT /
  SAFEBOOT), base video (BASEVIDEO), session 0, Windows' legacy VGA device as
  the primary display (a vendor driver installed and not running - .186 at
  Code 43 - or none for the card: no PCI id on the entry hwprofile names the
  GPU from, which is exactly when the profile reads gpu 0000:0000) and, once
  probed, the PnP Standard VGA driver with no EDID. Every writer asks first:
  the startup pass, GAMESYNC's per-title pass, GAMERES APPLY, the refresh raise.
* Safe Mode, base video and the legacy VGA device also distrust the HARDWARE
  PROFILE (gpu 0000:0000): GAMESYNC refuses before copying anything and says so
  in its START reply; hwpublish - the startup thread AND the HWPUBLISH command -
  waits.
* ``gr_raise_worth()`` (tests/native/test_gameres.c t_raise_is_never_a_relabel)
  demands at least 2 Hz, so 59->60, 119->120, 143->144 are never "raised".

What a unit test cannot see is WHERE each guard sits relative to the write it
protects, and whether it actually RETURNS - which is what this file pins. A
guard that is present but falls through, is nested under the wrong branch, or
has its result ignored is exactly the "reported success" failure this project
keeps paying for, so each one is checked for its return, not only its text.
"""

import os
import pathlib
import re
import shutil
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = ROOT / "agent" / "src"
SHARED = ROOT / "agent" / "shared"


def read(p):
    text = p.read_text(errors="replace")
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)       # comments out
    return re.sub(r"//[^\n]*", " ", text)


def body(src, name):
    m = re.search(r"^[A-Za-z_][\w \*]*\b" + re.escape(name) + r"\s*\([^;]*?\)\s*\{",
                  src, re.M | re.S)
    assert m, f"{name}() not found"
    i = src.index("{", m.start())
    depth = 0
    for j in range(i, len(src)):
        if src[j] == "{":
            depth += 1
        elif src[j] == "}":
            depth -= 1
            if depth == 0:
                return src[i:j + 1]
    raise AssertionError(f"unbalanced braces in {name}()")


def depth_at(text, i):
    """Brace depth at offset i of a function body (1 = the body's own level)."""
    return text[:i].count("{") - text[:i].count("}")


# Inside a guard block: a C string literal whole (a JSON reply carries braces),
# a nested block whole (gs_start's log-once test), or any other character that
# is not a brace - so the guard's own `return` must sit at the guard's level.
_STR = r'"(?:[^"\\]|\\.)*"'
_FLAT = r'(?:' + _STR + r'|\{(?:' + _STR + r'|[^{}"])*\}|[^{}"])*?'


def guarded_return(text, cond_regex, ret):
    """The `if (<cond>) { ... <ret> }` block: the condition must lead to `ret`
    with no nested block in between. Returns the match (end = after the })."""
    return re.search(r"if \(" + cond_regex + r"\) \{" + _FLAT + r"\b" + re.escape(ret) + r"\s*\}",
                     text)


GAMERES = read(SRC / "gameres.c")
GAMESYNC = read(SRC / "gamesync.c")
HWPUB = read(SRC / "hwpublish.c")
HWPROFILE = read(SRC / "hwprofile.c")
VERDICT = r"gameres_display_verdict\(why, sizeof\(why\)\) != DB_SEEING"
TRUST = r"!gameres_profile_trustworthy\(why, sizeof\(why\)\)"


def test_the_verdict_asks_windows_for_every_reason():
    f = body(GAMERES, "gameres_display_verdict")
    assert "gr_start_options(opts, sizeof(opts));" in f       # SAFEBOOT / BASEVIDEO
    assert re.search(r"db_decide\(GetSystemMetrics\(SM_CLEANBOOT\), opts, gameres_in_session0\(\),"
                     r"\s*g_gr\.probed, g_gr\.panel\.ok, gr_primary_kind\(\)\)", f), \
        "every input, in db_decide's order: clean boot, options, session 0, probe, EDID, primary"
    opts = body(GAMERES, "gr_start_options")
    assert '"SYSTEM\\\\CurrentControlSet\\\\Control"' in opts and '"SystemStartOptions"' in opts


def test_the_profile_question_is_the_one_both_refusals_ask():
    t = body(GAMERES, "gameres_profile_trustworthy")
    assert "gr_start_options(opts, sizeof(opts));" in t
    assert re.search(r"db_profile_verdict\(GetSystemMetrics\(SM_CLEANBOOT\), opts, gr_primary_kind\(\)\)", t)
    # trusted ONLY when the verdict is DB_SEEING; anything else is a 0 with a reason
    assert re.search(r"if \(v == DB_SEEING\) \{[^{}]*?return 1;\s*\}", t)
    assert t.rstrip().rstrip("}").rstrip().endswith("return 0;")


def test_the_primary_display_kind_is_read_from_the_entry_the_profile_names():
    """"No PCI id" must be judged on the SAME entry hwprofile.c's gpu_identify()
    takes the GPU's ids from, or the rule stops meaning "the profile reads gpu
    0000:0000" the day either loop changes."""
    f = body(GAMERES, "gr_primary_kind")
    g = body(HWPROFILE, "gpu_identify")
    assert 'GetProcAddress(GetModuleHandleA("user32.dll")' in f and '"EnumDisplayDevicesA"' in f
    for s in ("if (!(dd.StateFlags & DISPLAY_DEVICE_ATTACHED_TO_DESKTOP))",
              "if (!found || (dd.StateFlags & DISPLAY_DEVICE_PRIMARY_DEVICE)) {",
              "best = dd;",
              "if (dd.StateFlags & DISPLAY_DEVICE_PRIMARY_DEVICE)"):
        assert s in f and s in g, f"the selection differs from gpu_identify(): {s}"
    # nothing attached, or no EnumDisplayDevicesA (NT4, Windows 95): the
    # pre-1.104.2 answer, never "blind"
    assert re.search(r"if \(!found\)\s*return DB_PRIMARY_VENDOR;", f)
    assert re.search(r"if \(!f\)\s*return DB_PRIMARY_VENDOR;", f)
    # the id rule: NT only, outside session 0, on THAT entry's strings
    assert re.search(r"nt = GetVersionExA\(&ov\) && ov\.dwPlatformId == VER_PLATFORM_WIN32_NT;", f)
    assert re.search(r"return db_primary_kind\(nt && !gameres_in_session0\(\), best\.DeviceID,"
                     r"\s*best\.DeviceKey, best\.DeviceString\);", f)


# PnP ids as Windows writes them (the fleet's META lines) and the shapes
# around them. parse_ven_dev() is strtoul-based, so ids Windows never writes
# ("VEN_ 10DE", "VEN_0x10") are deliberately not here.
PNP_IDS = [
    "PCI\\VEN_1002&DEV_67EF&SUBSYS_956D1682&REV_CF",
    "PCI\\VEN_121A&DEV_0009&SUBSYS_0001121A&REV_01",
    "PCI\\VEN_1013&DEV_00AC&SUBSYS_00000000&REV_00\\BUS_00&DEV_0C&FUNC_00",
    "PCI\\VEN_10DE&DEV_1F82",
    "pci\\ven_10de&dev_0291&subsys_c5843842&rev_a1",
    "PCI\\VEN_8086",
    "",
    "PCI\\VEN_0000&DEV_0000",
    "PCI\\VEN_&DEV_1F82",
    "ROOT\\LEGACY_VGASAVE\\0000",
    "USB\\VID_17E9&PID_4107",
    "VMBUS\\{da0a7802-e377-4aac-8e77-0558eb1073f8}",
]

MIRROR_MAIN = r"""
int main(void)
{
    char line[1024];
    while (fgets(line, sizeof(line), stdin)) {
        unsigned ven, dev;
        line[strcspn(line, "\r\n")] = 0;
        printf("%d %d\n", parse_ven_dev(line, &ven, &dev) ? 1 : 0,
               db_has_pci_vendor(line) ? 1 : 0);
    }
    return 0;
}
"""


def _cc():
    for cand in (os.environ.get("CC"), "gcc", "cc", "clang"):
        if cand and shutil.which(cand):
            return cand
    return None


def test_the_pci_id_rule_is_exactly_what_hwprofile_parses():
    """dispblind.h's db_has_pci_vendor() against hwprofile.c's own
    parse_ven_dev(), compiled side by side: where they disagree, "no PCI id"
    no longer means "the profile reads gpu 0000:0000". A missing compiler FAILS
    this test - two unverified copies is exactly what it exists to prevent."""
    cc = _cc()
    assert cc, "no C compiler"
    raw = (SRC / "hwprofile.c").read_text(errors="replace")
    m = re.search(r"static int parse_ven_dev\(const char \*s, unsigned \*ven, unsigned \*dev\)\n\{.*?\n\}\n",
                  raw, re.S)
    assert m, "parse_ven_dev() not found in hwprofile.c"
    prog = ("#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\n"
            "typedef unsigned long DWORD;\n" + m.group(0) +
            '#include "dispblind.h"\n' + MIRROR_MAIN)
    with tempfile.TemporaryDirectory() as d:
        c, exe = os.path.join(d, "mirror.c"), os.path.join(d, "mirror")
        with open(c, "w") as fh:
            fh.write(prog)
        r = subprocess.run([cc, "-std=c99", "-Wall", "-I", str(SHARED), c, "-o", exe],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        out = subprocess.run([exe], input="\n".join(PNP_IDS) + "\n",
                             capture_output=True, text=True, check=True).stdout.splitlines()
    assert len(out) == len(PNP_IDS)
    for s, line in zip(PNP_IDS, out):
        a, b = line.split()
        assert a == b, f"{s!r}: parse_ven_dev says {a}, db_has_pci_vendor says {b}"
    # and the cases that matter say what they should
    assert out[0] == "1 1" and out[PNP_IDS.index("")] == "0 0"

def test_the_startup_pass_asks_before_and_after_the_probe_and_writes_nothing_when_blind():
    f = body(GAMERES, "gameres_startup")
    first = f.index("gameres_display_verdict(")
    probe = f.index("gameres_probe();")
    second = f.index("gameres_display_verdict(", probe)
    apply_ = f.index("gr_apply_all(")
    assert first < probe < second < apply_
    # the refusal is NOT nested under the first verdict: a Safe Mode boot never
    # reaches the probe, and must still be refused
    assert depth_at(f, second) == depth_at(f, apply_) == 1
    m = guarded_return(f[probe:], VERDICT, "return 0;")
    assert m and probe + m.end() < apply_
    assert "NOT APPLIED" in m.group(0) and "gr_store_boot(msg)" in m.group(0)


def test_gameres_apply_refuses_a_blind_display_and_returns():
    f = body(GAMERES, "handle_gameres")
    a = f.index('str_starts_with(a, "APPLY")')
    apply_ = f.index("gr_apply_all(", a)
    m = guarded_return(f[a:], VERDICT, "return;")
    assert m and a + m.end() < apply_
    assert '\\"applied\\":false' in m.group(0) and "send_text_response(sock, json);" in m.group(0)


def test_the_refresh_raise_is_guarded_twice_before_it_writes():
    f = body(GAMERES, "gr_raise_desktop_refresh")
    cds = f.index("ChangeDisplaySettingsA(")
    for cond in (VERDICT, r"!gr_raise_worth\(g_gr\.t\.fr_hz, want\)"):
        m = guarded_return(f, cond, "return 0;")
        assert m and m.end() < cds, cond
    # the kill switch still comes first and still works
    assert f.index('"RefreshMax"') < f.index("gameres_display_verdict(")


def test_gs_run_treats_every_blind_display_as_blind_before_any_title_is_written():
    f = body(GAMESYNC, "gs_run")
    s0 = f.index("gs_session0_is_blind()")
    m = re.search(r"if \(" + VERDICT + r"\) \{\s*g_gs_gr_blind = 1;", f[s0:])
    assert m, "a blind verdict must set g_gs_gr_blind"
    # every resolution writer in the run is behind the flag, exactly
    assert re.search(r"if \(!host_games_only\(\) && !g_gs_gr_blind\)\s*gameres_apply_display\(\);", f)
    assert re.search(r"if \(!g_gs_gr_blind\)\s*gr_changed \+= gameres_apply_title\(", f)
    assert re.search(r"if \(!g_gs_abort && !g_gs_gr_blind\)\s*gr_vok = gameres_verify_sync\(", f)


def test_gamesync_refuses_untrustworthy_profiles_before_copying_anything():
    f = body(GAMESYNC, "gs_start")
    m = guarded_return(f, TRUST, "return -1;")
    assert m and m.end() < f.index("CreateThread(")             # before the worker exists
    assert "NOT SYNCING" in m.group(0) and "gs_set_msg(" in m.group(0)


def test_the_start_reply_says_refused_and_never_started():
    f = body(GAMESYNC, "handle_gamesync")
    s = f.index('str_starts_with(a, "START")')
    block = f[s:f.index('str_starts_with(a, "ABORT")')]
    assert "int r = gs_start(" in block
    assert re.search(r'if \(r > 0\)\s*send_text_response\(sock, "OK started"\);', block)
    assert re.search(r'else if \(r < 0\) \{[^}]*"OK refused - %s"', block)
    # the refusal text itself must not contain "start" (autodeploy reads "started")
    refusal = re.search(r'"NOT SYNCING: %s - ([^"]*)"\s*"([^"]*)"', GAMESYNC)
    assert refusal, "the refusal message moved - re-check it for the word 'start'"
    assert "start" not in (refusal.group(1) + refusal.group(2)).lower()


def test_hwpublish_never_publishes_an_untrustworthy_profile():
    f = body(HWPUB, "hwpublish_thread")
    m = guarded_return(f, TRUST, "return 0;")
    assert m and m.end() < f.index("hwpub_publish_once(")
    # the HWPUBLISH command too - inventory.py tells operators to run it by hand
    h = body(HWPUB, "handle_hwpublish")
    m = guarded_return(h, TRUST, "return;")
    assert m and m.end() < h.index("hwpub_publish_once(")
    assert "send_error_response(sock, e);" in m.group(0)
    assert h.rfind("if (!force)", 0, h.index("gameres_profile_trustworthy(")) != -1, \
        "an explicit HWPUBLISH force still publishes"


def test_the_decision_header_is_the_one_both_sides_include():
    hdr = (SHARED / "dispblind.h").read_text()
    assert '"SAFEBOOT"' in hdr and '"BASEVIDEO"' in hdr
    for f in ("gameres.c", "gamesync.c"):
        assert '#include "../shared/dispblind.h"' in (SRC / f).read_text()


def _c_literal(chunk):
    return "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', chunk))


def test_every_refusal_fits_the_buffers_that_carry_it():
    """The refusal reaches the operator through three fixed buffers; one that
    is too small cuts the sentence where its reason was."""
    raw_h = (SHARED / "dispblind.h").read_text()
    why = raw_h[raw_h.index("DB_FN const char *db_why"):]
    reasons = {case: _c_literal(lits) for case, lits in
               re.findall(r'case (DB_\w+):\s*return((?:\s*"(?:[^"\\]|\\.)*")+);', why)}
    profile = ("DB_SAFE_MODE", "DB_BASEVIDEO", "DB_VGASAVE")
    assert set(profile) <= set(reasons)
    for v, r in reasons.items():
        assert len(r) <= 199, f"{v}: every caller hands in a 200-byte why[]"
    raw_gs = (SRC / "gamesync.c").read_text()
    st = body(GAMESYNC, "gs_start")
    m = re.search(r'_snprintf\(g_gs_refused, sizeof\(g_gs_refused\) - 1,\s*((?:"(?:[^"\\]|\\.)*"\s*)+),\s*why\);', st)
    assert m, "the refusal format"
    fmt = _c_literal(m.group(1))
    message = int(re.search(r"char\s+message\[(\d+)\];", raw_gs).group(1))
    refused = int(re.search(r"static char g_gs_refused\[(\d+)\];", raw_gs).group(1))
    reply = int(re.search(r'char reply\[(\d+)\];\s*_snprintf\(reply, sizeof\(reply\) - 1, "OK refused - %s"',
                          raw_gs).group(1))
    hp = body(HWPUB, "handle_hwpublish")
    hfmt = _c_literal(re.search(r'_snprintf\(e, sizeof\(e\) - 1,\s*((?:"(?:[^"\\]|\\.)*"\s*)+),\s*why\);', hp).group(1))
    e_size = int(re.search(r"char why\[200\], e\[(\d+)\];", hp).group(1))
    for v in profile:
        s = fmt.replace("%s", reasons[v])
        assert len(s) <= message - 1, f"{v}: GAMESYNC STATUS message[{message}] cuts it ({len(s)})"
        assert len(s) <= refused - 1, f"{v}: g_gs_refused[{refused}]"
        assert len("OK refused - " + s) <= reply - 1, f"{v}: the START reply[{reply}]"
        assert "start" not in s.lower(), f"{v}: autodeploy reads 'started' as a run it began"
        assert len(hfmt.replace("%s", reasons[v])) <= e_size - 1, f"{v}: HWPUBLISH e[{e_size}]"


def test_a_repeated_refusal_is_logged_once_and_always_reported():
    """The startup loop asks every 2 minutes on an unprovisioned box: one log
    line per reason, but STATUS and the reply carry it every time."""
    st = body(GAMESYNC, "gs_start")
    assert "static char logged[sizeof(g_gs_refused)];" in st
    assert re.search(r'if \(lstrcmpA\(logged, g_gs_refused\) != 0\) \{\s*'
                     r'log_msg\(LOG_GS, "%s", g_gs_refused\);\s*'
                     r'lstrcpynA\(logged, g_gs_refused, sizeof\(logged\)\);\s*\}\s*'
                     r'gs_set_msg\("%s", g_gs_refused\);\s*return -1;', st)
