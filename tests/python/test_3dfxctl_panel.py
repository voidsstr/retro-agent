"""The 3dfx Control Panel (scripts/3dfx/3dfxctl) is safe on a 1998 CRT and a
V5 6000 whose anti-aliasing can freeze the PC, and it loads on Windows XP SP3.

Clean-room lane (vcr-kmd + our h5 Glide + our MesaFX ICD), 2026-09-28.

MONITOR. Every display-mode change the panel makes goes through
voodoo-cleanroom/vcr-kmd/tools/vcr_pace.h (at least 3 s between switches,
box-wide; a refused switch is not made), only to modes the driver enumerates,
never while the driver's list is unfiltered by the monitor, and never while a
Glide program holds the display. The 2D switches need a NEW display surface,
and a same-mode ChangeDisplaySettingsEx(CDS_RESET) is not one - measured on
XP SP3 with vcr-kmd in the QEMU test bed (2026-09-28): the recorder showed
only DrvAssertMode(FALSE/TRUE) and no DrvEnableSurface, so the switches were
never read. The panel therefore passes through another listed mode of the
same resolution and back (two paced switches; the recorder then shows
DrvEnablePDEV + DrvEnableSurface at the original mode). CDS_RESET is banned.

KERNEL. Only SliAA and the three Accel2D switches are ever written to
Services\\vcrmp\\Diag, a VALUE is deleted, never a key (that key also holds the
driver's phase history and every safety kill switch), and the writer itself
refuses any other Diag name.

AA. Diag\\SliAA = 1 is written only by the AA plan (which needs the person's
explicit confirmation - ctl_aa_make_plan, tests/native/test_3dfxctl_logic.c);
the confirmation's default button is No; no preset touches it; "Disarm AA
now" deletes it.

XP. The built exe imports only from kernel32, user32, gdi32, advapi32,
comctl32 and msvcrt, and EVERY imported name is in the export table of the
real XP SP3 DLL (scripts/3dfx/3dfxctl/xp_exports/, extracted from the I386
CABs); uxtheme is loaded at run time, never imported; the subsystem version is
below 6.0 (XP's loader refuses 6.0 before one instruction runs); the comctl32
v6 manifest and the icon are resources, and the icon's images are DIBs (a
PNG-compressed icon entry is Vista+).
"""
import re
import shutil
import struct
import subprocess
from pathlib import Path

import pytest

pefile = pytest.importorskip("pefile")

REPO = Path(__file__).resolve().parents[2]
CTL = REPO / "scripts" / "3dfx" / "3dfxctl"
SRC = (CTL / "3dfxctl.c").read_text()
LOGIC = (CTL / "ctl_logic.h").read_text()
MAKEFILE = (CTL / "Makefile").read_text()
EXE = CTL / "3dfxctl.exe"
XP = CTL / "xp_exports"
KMD = REPO / "voodoo-cleanroom" / "vcr-kmd"
XCC = shutil.which("i686-w64-mingw32-gcc")
XRC = shutil.which("i686-w64-mingw32-windres")

ALLOWED_DLLS = {"kernel32.dll", "user32.dll", "gdi32.dll", "advapi32.dll", "comctl32.dll",
                "msvcrt.dll"}


def _blank(text, strings=True):
    """comments (and string literals, unless strings=False) blanked, offsets kept"""
    out, i, n = list(text), 0, len(text)
    while i < n:
        if text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
        elif text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
        elif text[i] in "\"'":
            j = i + 1
            while j < n and text[j] != text[i]:
                j += 2 if text[j] == "\\" else 1
            j += 1
            if not strings:
                i = j
                continue
        else:
            i += 1
            continue
        for k in range(i, min(j, n)):
            if out[k] != "\n":
                out[k] = " "
        i = j
    return "".join(out)


def _functions(code):
    out, depth, start = {}, 0, 0
    for i, ch in enumerate(code):
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                head = re.split(r"\n\s*\n|[;}]", code[max(0, start - 400):start])[-1]
                m = re.search(r"(\w+)\s*\(", head)
                if m:
                    out[m.group(1)] = (start, i + 1)
    return out


def _body(name, strings=True):
    s, e = _functions(_blank(SRC))[name]
    return _blank(SRC, strings)[s:e]


CODE = _blank(SRC)
CODE_S = _blank(SRC, strings=False)             # comments gone, strings kept

SWITCH = r"ChangeDisplaySettings(?:Ex)?[AW]?"


# ---- the monitor ----------------------------------------------------------------------------

def test_the_panel_includes_the_gate_and_is_rebuilt_when_it_changes():
    assert '#include "vcr_pace.h"' in SRC
    deps = re.search(r"^DEPS\s*=\s*((?:.*\\\n)*.*)$", MAKEFILE, re.M).group(1)
    for h in ("vcr_pace.h", "vcr_ioctl.h", "ctl_logic.h"):
        assert h in deps, f"the Makefile does not rebuild the panel when {h} changes"
    assert re.search(r"^3dfxctl\.exe:\s*\$\(DEPS\)", MAKEFILE, re.M)


def test_every_display_switch_goes_through_the_pace_gate():
    funcs = _functions(CODE)
    sites = [(m.start(), m.group(0)) for m in re.finditer(rf"\b{SWITCH}\s*\(", CODE)]
    assert sites, "the switch pattern no longer matches the panel"
    for pos, api in sites:
        fname = next(f for f, (s, e) in funcs.items() if s <= pos < e)
        s, e = funcs[fname]
        body = CODE[s:e]
        at = pos - s
        prev = [m.end() for m in re.finditer(rf"\b{SWITCH}\s*\(", body) if m.end() <= at]
        before = body[(prev[-1] if prev else 0):at]
        nxt = [m.start() for m in re.finditer(rf"\b{SWITCH}\s*\(", body) if m.start() > at]
        after = body[at:(nxt[0] if nxt else len(body))]
        assert re.search(r"\bvcr_pace_before_switch\s*\(", before), \
            f"{fname}: {api} is not preceded by vcr_pace_before_switch()"
        assert re.search(r"\bvcr_pace_after_(?:switch|restore)\s*\(", after), \
            f"{fname}: {api} is not followed by vcr_pace_after_switch/_restore()"
    # every switch is the gate's helper, and nowhere else
    assert {next(f for f, (s, e) in funcs.items() if s <= p < e) for p, _ in sites} == \
        {"paced_switch"}
    assert len(sites) == 1


def test_a_refused_switch_is_not_made():
    p = _body("paced_switch")
    gate = re.search(r"if \(!vcr_pace_before_switch\(\)\)\s*return 0;", p)
    assert gate and gate.end() < p.index("ChangeDisplaySettingsExA(")
    # a temporary mode is recorded AS held (the exit hold / crash filter pace
    # XP's revert), a lasting one as given back - and both whether or not the
    # driver accepted the change
    assert re.search(r"if \(flags & CDS_FULLSCREEN\)\s*vcr_pace_after_switch\(\);\s*else\s*"
                     r"vcr_pace_after_restore\(\);\s*return 1;", p)
    w = _body("disp_worker")
    assert "ChangeDisplaySettings" not in w
    # a refusal of the FIRST switch: nothing switched, said, the end
    assert re.search(r"if \(!j->paced\) \{[^}]*PostMessageA\(g_main, WM_APP_DISPDONE, 0, "
                     r"\(LPARAM\)j\);\s*return 0;", w)
    # the way back from the temporary mode: only after it was made, and a
    # refusal takes NO other road (the exit hold paces XP's revert)
    assert re.search(r"if \(j->paced && j->cds == DISP_CHANGE_SUCCESSFUL\) \{\s*"
                     r"j->paced2 = paced_switch\(&j->dm, 0, &j->cds2\);", w)
    for bad in ("RestoreDisplayMode", "ExitProcess", "TerminateProcess", "vcr_pace_before",
                "vcr_pace_after"):
        assert bad not in w, bad
    assert "paced_switch(&j->dm, CDS_UPDATEREGISTRY, &j->cds)" in w
    assert "paced_switch(&j->alt, CDS_FULLSCREEN, &j->cds)" in w


def test_no_same_mode_reset_and_no_other_switching_api():
    # CDS_RESET at the same mode does not build a new display surface on XP
    # (QEMU test bed, 2026-09-28) - the 2D switches would never be read
    assert "CDS_RESET" not in CODE
    for bad in ("SetDisplayMode", "RestoreDisplayMode", "DirectDrawCreate", "Direct3DCreate",
                "grSstWinOpen", "SetExclusiveMode"):
        assert bad not in CODE, bad


def test_modes_come_only_from_the_driver_list_and_never_blind():
    a = _body("apply_all")
    # a new refresh: the monitor filter, then the driver's own list, then the job
    ref = a.index("g_job.want_refresh = 1;")
    assert a.index("if (mon_unfiltered())") < a.index("ctl_mode_listed(G.modes, G.nmodes") < ref
    # the 2D pass-through mode: chosen from the list, refused when unfiltered
    assert re.search(r"if \(mon_unfiltered\(\) \|\| !ctl_bounce_mode\(G\.modes, G\.nmodes, "
                     r"&cur, &alt\)\)", a)
    # no display change while a Glide program owns the display
    job = a.index("if ((g_job.want_refresh || g_job.want_bounce) && G.have_dd && G.dd[1])")
    assert "g_job.want_refresh = g_job.want_bounce = 0;" in a[job:job + 600]
    # the list is EnumDisplaySettings' own
    d = _body("stack_detect")
    assert re.search(r"EnumDisplaySettingsA\(NULL, i, &dm\)", d)
    # the Glide override offers the driver's rates only, none when unfiltered
    b = _body("build_row")
    assert "ctl_glide_rates(G.modes, G.nmodes" in b and "if (mon_unfiltered())" in b
    assert re.search(r"if \(G\.have_cur && !mon_unfiltered\(\)\)\s*n = ctl_desk_rates", b)
    m = _body("mon_unfiltered")
    assert "!G.info.mon_filter" in m


def test_a_changed_refresh_is_put_back_unless_kept():
    k = _body("KeepProc")
    assert "g_countdown = 15;" in k and "EndDialog(h, IDCANCEL);" in k
    assert "BS_DEFPUSHBUTTON" in _blank(SRC, False)[_functions(CODE)["KeepProc"][0]:
                                                     _functions(CODE)["KeepProc"][1]]
    d = _body("on_disp_done")
    assert re.search(r"if \(keep != IDOK\) \{", d) and "nj.revert = 1;" in d


# ---- the kernel ---------------------------------------------------------------------------

DANGEROUS = ("AllowPoke", "SliPersistAll", "SliAAVendorRecipe", "SliAAReadback", "D3D32",
             "Reset3D", "FlipDeadline", "Disable", "DebugPort", "EdidFilter", "MonTrustEnvelope",
             "MonReset", "MaxBootAttempts", "BootAttempts", "HwCursor", "TexPortFlush", "Ddc",
             "Accel2D", "D3D", "Sli", "Sli6kClock", "LogLevel", "DesktopOffset")


def test_no_dangerous_diag_name_is_ever_written():
    lits = set(re.findall(r'"((?:[^"\\]|\\.)*)"', CODE_S))
    for n in DANGEROUS:
        assert n not in lits, f"the panel carries the Diag name {n} as a string"
    # the table's Diag rows are the three 2D switches, and the only other Diag
    # name the panel writes is SliAA
    diag_rows = re.findall(r'CTL_ST_DIAG,\s*"(\w+)"', LOGIC)
    assert sorted(diag_rows) == ["Accel2DLine", "Accel2DPattern", "Accel2DText"]
    assert re.search(r'static const char \*const ok\[\] = \{ "SliAA", "Accel2DText", '
                     r'"Accel2DPattern", "Accel2DLine" \};', LOGIC)
    # the writer refuses anything else under the Diag key, before any write
    w = _body("write_value", strings=False)
    guard = w.index("!ctl_diag_name_ok(name)")
    assert guard < w.index("reg_del_value") and guard < w.index("reg_set_dword")
    assert "strcmp(path, CTL_KEY_DIAG) == 0" in w


def test_a_value_is_deleted_never_a_key():
    for bad in ("RegDeleteKey", "SHDeleteKey", "RegDeleteTree", "SHDeleteValue"):
        assert bad not in CODE, bad
    d = _body("reg_del_value")
    assert "RegDeleteValueA(h, name)" in d


def test_the_panel_never_writes_the_display_class_key():
    # v56k_bench's old trap: SSTH3_SLI_AA_CONFIGURATION written under the display
    # class key, which our Glide never reads (vcr-kmd README "Registry trap")
    assert "4D36E968" not in SRC.upper()


# ---- anti-aliasing --------------------------------------------------------------------------

def test_the_aa_switch_is_armed_only_by_the_confirmed_aa_plan():
    writes = [m.start() for m in re.finditer(r'write_value\([^;]*"SliAA"', CODE_S, re.S)]
    assert len(writes) == 2, "SliAA is written from somewhere new"
    armed = [p for p in writes if 'plan.sliaa > 0 ? "1" : NULL' in CODE_S[p:p + 200]]
    disarm = [p for p in writes if re.match(r'write_value\(HKEY_LOCAL_MACHINE, CTL_KEY_DIAG, '
                                            r'"SliAA", NULL,', CODE_S[p:p + 120])]
    assert len(armed) == 1 and len(disarm) == 1
    a = _body("apply_all", strings=False)
    plan = a.index("ctl_aa_make_plan(G.nchips")
    assert "g_aa_confirmed" in a[plan:plan + 160]
    assert a.index("if (plan.refused)") < a.index('"SliAA"')


def test_the_confirmation_is_explicit_and_defaults_to_no():
    c = _body("aa_confirm", strings=False)
    assert "MB_DEFBUTTON2" in c and "return r == IDYES;" in c
    assert "FROZE THE WHOLE PC" in c and "ghost" in c
    # 2026-12-24 (source only, ships with the next panel build): the warning says what ran
    # after the kernel's AA fix of 2026-09-30 (vcr-kmd/evidence/glidelab/aa_vendor_0930,
    # aa_multigame_0930) and keeps the risk that remains - the kernel's AA refusals are
    # proven only on the 86Box bed (voodoo-cleanroom/docs/remaining-work.md, "AA"), so
    # someone must be at the PC; 8x no longer reads "never been run"
    assert "fix of 2026-09-30" in c and "only in an emulator" in c and "power-cycle" in c
    assert "8x AA has never been run" not in c
    # the titles of the unattended rounds (perf_1215/aa_rounds; CS 1.6 at 2x has no verdict)
    # and DOOM 3 at 4x (perf_1216/aa_lodbias), 2026-12-24
    assert "RtCW and Serious Sam TSE, 4x and 8x in Counter-Strike 1.6, and 4x in DOOM 3" in c
    # every "confirmed" follows a yes from aa_confirm, in the same block
    for m in re.finditer(r"g_aa_confirmed = 1;", CODE):
        seg = CODE[max(0, m.start() - 300):m.start()]
        assert "aa_confirm(" in seg, "g_aa_confirmed set without asking"
    # and a new load forgets it: every session asks again
    assert re.search(r"g_aa_confirmed = 0;", _body("rows_load"))
    # AA modes are listed only once experimental modes are allowed
    assert re.search(r"ctl_aa_choices\(G\.nchips, g_allow_exp,", _body("aa_fill_combo"))


def test_presets_never_touch_anti_aliasing_or_the_kernel():
    p = _body("preset_apply", strings=False)
    assert "SliAA" not in p and "CTL_KEY_DIAG" not in p
    assert re.search(r"if \(aa && aa->pend_present && ctl_aa_is_aa\(atol\(aa->pend\)\)\)\s*"
                     r"set_pend\(aa, NULL\);", p)


def test_environment_writes_are_announced_to_explorer():
    a = _body("apply_all", strings=False)
    i = a.index("if (env_changed) {")
    assert re.search(r'SendMessageTimeoutA\(HWND_BROADCAST, WM_SETTINGCHANGE, 0,\s*'
                     r'\(LPARAM\)"Environment"', a[i:i + 300])


def test_every_write_is_read_back():
    w = _body("write_value")
    assert w.count("reg_get_") >= 3, "a write is not read back"
    assert "the read-back differs" in _body("write_value", strings=False)
    assert "still there after the delete" in _body("write_value", strings=False)


# ---- Windows XP SP3 -------------------------------------------------------------------------

def _xp(dll):
    f = XP / f"{dll}.txt"
    return {ln.strip() for ln in f.read_text().splitlines() if ln.strip() and not ln.startswith("#")}


def test_the_xp_tables_are_xp_s():
    """The tables would pass anything if they were a modern Windows'."""
    assert "GetTickCount64" not in _xp("kernel32.dll")          # Vista
    assert "TaskDialog" not in _xp("comctl32.dll")              # Vista
    assert "InitCommonControlsEx" in _xp("comctl32.dll")
    assert "EnableThemeDialogTexture" in _xp("uxtheme.dll")
    assert "ChangeDisplaySettingsExA" in _xp("user32.dll")
    assert "_vsnprintf" in _xp("msvcrt.dll")
    for dll in ALLOWED_DLLS | {"uxtheme.dll"}:
        assert "XP SP3" in (XP / f"{dll}.txt").read_text().splitlines()[0]


def check_pe(path):
    """[problems] that would stop XP SP3 loading or theming the panel"""
    problems = []
    pe = pefile.PE(str(path))
    oh = pe.OPTIONAL_HEADER
    if oh.Subsystem != 2:
        problems.append(f"subsystem {oh.Subsystem}, want 2 (GUI)")
    if (oh.MajorSubsystemVersion, oh.MinorSubsystemVersion) > (5, 1):
        problems.append(f"subsystem version {oh.MajorSubsystemVersion}."
                        f"{oh.MinorSubsystemVersion} - XP's loader refuses 6.0+")
    if (oh.MajorOperatingSystemVersion, oh.MinorOperatingSystemVersion) > (5, 1):
        problems.append("OS version above XP")
    n = 0
    for imp in pe.DIRECTORY_ENTRY_IMPORT:
        dll = imp.dll.decode().lower()
        if dll not in ALLOWED_DLLS:
            problems.append(f"imports from {dll}")
            continue
        table = _xp(dll)
        for s in imp.imports:
            n += 1
            if s.name is None:
                problems.append(f"{dll} by ordinal {s.ordinal}")
            elif s.name.decode() not in table:
                problems.append(f"{dll}!{s.name.decode()} is not exported by XP SP3")
    if n < 50:
        problems.append(f"only {n} imports - not the panel?")
    data = path.read_bytes()
    if b"uxtheme.dll" not in data.lower():
        problems.append("uxtheme.dll is not loaded at run time")
    # resources: the v6 manifest and the icon
    res = {}
    if hasattr(pe, "DIRECTORY_ENTRY_RESOURCE"):
        for t in pe.DIRECTORY_ENTRY_RESOURCE.entries:
            res[t.id] = t
    man = res.get(24)
    if not man:
        problems.append("no RT_MANIFEST")
    else:
        e = man.directory.entries[0]
        if e.id != 1:
            problems.append(f"manifest id {e.id}, want 1 (CREATEPROCESS_MANIFEST_RESOURCE_ID)")
        d = e.directory.entries[0].data.struct
        text = pe.get_data(d.OffsetToData, d.Size).decode("utf-8", "replace")
        if "Microsoft.Windows.Common-Controls" not in text or 'version="6.0.0.0"' not in text:
            problems.append("the manifest does not ask for comctl32 6.0")
    if 14 not in res:
        problems.append("no RT_GROUP_ICON")
    ver = re.search(r'#define CTL_VERSION\s+"([^"]+)"', SRC).group(1)
    if ver.encode() not in data:
        problems.append(f"the exe does not carry CTL_VERSION {ver}")
    # the VERSIONINFO block (file Properties) names the same version: 2.1.2 and
    # 2.2.0 shipped with it still saying 2.1.1, so two different binaries carried
    # one version there
    want = tuple(int(x) for x in ver.split(".")) + (0,) * (4 - len(ver.split(".")))
    fixed = getattr(pe, "VS_FIXEDFILEINFO", None)
    if not fixed:
        problems.append("no VERSIONINFO block")
    else:
        f = fixed[0]
        for what, ms, ls in (("FILEVERSION", f.FileVersionMS, f.FileVersionLS),
                             ("PRODUCTVERSION", f.ProductVersionMS, f.ProductVersionLS)):
            got = (ms >> 16, ms & 0xFFFF, ls >> 16, ls & 0xFFFF)
            if got != want:
                problems.append(f"VERSIONINFO {what} {got}, CTL_VERSION is {ver}")
        strings = {}
        for fi in (getattr(pe, "FileInfo", None) or [[]])[0]:
            if fi.Key == b"StringFileInfo":
                for st in fi.StringTable:
                    strings.update(st.entries)
        for key in (b"FileVersion", b"ProductVersion"):
            if strings.get(key) != ver.encode():
                problems.append(f"VERSIONINFO {key.decode()} {strings.get(key)!r}, "
                                f"CTL_VERSION is {ver}")
    return problems


def test_the_committed_exe_loads_on_xp_sp3():
    assert EXE.exists(), "3dfxctl.exe is not committed"
    assert check_pe(EXE) == []


def test_the_icon_is_readable_by_xp():
    """Our own icon since 2027-01-02 (make_icon.py, no 3dfx logo): 16/32/48 px at
    8 and 24 bits - BMP images XP and Win9x both decode."""
    ico = (CTL / "3dfxctl.ico").read_bytes()
    reserved, typ, count = struct.unpack_from("<HHH", ico)
    assert (reserved, typ) == (0, 1) and count == 6
    sizes = set()
    for i in range(count):
        w, h, _, _, _, bpp, size, off = struct.unpack_from("<BBBBHHII", ico, 6 + 16 * i)
        sizes.add((w or 256, bpp))
        assert ico[off:off + 4] != b"\x89PNG", "a PNG-compressed icon entry - Vista and later only"
        assert struct.unpack_from("<I", ico, off)[0] == 40, "not a BITMAPINFOHEADER"
        assert struct.unpack_from("<H", ico, off + 14)[0] == bpp
    assert sizes == {(n, b) for n in (16, 32, 48) for b in (8, 24)}


def test_a_fresh_build_loads_on_xp_sp3(tmp_path):
    if not (XCC and XRC):
        pytest.skip("i686-w64-mingw32-gcc/windres absent - the panel was NOT built")
    cflags = re.search(r"^CFLAGS\s*=\s*((?:.*\\\n)*.*)$", MAKEFILE, re.M).group(1)
    ldflags = re.search(r"^LDFLAGS\s*=\s*(.*)$", MAKEFILE, re.M).group(1)
    inc = f"-I{CTL} -I{KMD / 'include'} -I{KMD / 'tools'}"
    cflags = cflags.replace("\\\n", " ").replace("$(INC)", inc).split()
    res = tmp_path / "res.o"
    subprocess.run([XRC, "-O", "coff", "3dfxctl.rc", "-o", str(res)], cwd=CTL, check=True,
                   capture_output=True)
    out = tmp_path / "3dfxctl.exe"
    r = subprocess.run([XCC, *cflags, "-o", str(out), str(CTL / "3dfxctl.c"), str(res),
                        *ldflags.split()], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    assert "warning" not in r.stderr, r.stderr[-2000:]
    assert check_pe(out) == []


# ---- texture compression (2.2.0, 2026-12-15) -----------------------------------------------
#
# The user: "default to compressed, but allow me to change it in the 3dfx tool".
# One OpenGL-tab row, RETROGL_TEXCOMPRESS in HKCU\Environment, read by our ICD
# alone (ICD 0.1.89+, fork branch retro3dfx-089). Its decisions are pinned natively
# (test_3dfxctl_logic.c, section 8); here: what /report prints for it, the
# installed-ICD check's wiring, the committed exe, and the preset button.

REPORT_124 = KMD / "evidence" / "lan_20261205" / "3dfxctl_report_1205.txt"
ROWHEAD = re.compile(r'\{\s*CTL_ID_(\w+),\s*(CTL_LANE_\w+),\s*(CTL_TAB_\w+),\s*(CTL_ST_\w+),\s*'
                     r'"([^"]*)",[^\n]*\n\s*"([^"]*)",\s*"([^"]*)",')
ICD_NOTE_ARGS = ("G.icd_dll", 'G.icd_ver[0] ? " - " : ""', "G.icd_ver", "r->name")


def _table(lane="CTL_LANE_VCR"):
    return [dict(id=m.group(1), lane=m.group(2), tab=m.group(3), store=m.group(4),
                 name=m.group(5), group=m.group(6), label=m.group(7))
            for m in ROWHEAD.finditer(LOGIC) if m.group(2) == lane]


def _store_where(store, glide_key):
    """3dfxctl.c store_where(), for the stores of our lane"""
    return {"CTL_ST_ENV": "HKCU\\Environment", "CTL_ST_DISPLAY": "the display mode",
            "CTL_ST_GLIDE": "HKLM\\" + glide_key,
            "CTL_ST_DIAG": "HKLM\\SYSTEM\\CurrentControlSet\\Services\\vcrmp\\Diag"}[store]


def _report_line(row, where, value, note=""):
    """write_report's settings line, "  %-28s %-34s %s = %s%s%s" (C and Python
    pad %-Ns alike: to N, never cutting a longer string)"""
    return "  %-28s %-34s %s = %s%s%s" % (row["label"], where, row["name"] or "(mode)", value,
                                          "  NOTE: " if note else "", note)


def _icd_note_format():
    """the C format of rows_load's installed-ICD note, adjacent literals joined"""
    rl = _body("rows_load", strings=False)
    m = re.search(r"if \(ctl_icd_ignores\(r, G\.icd_present, G\.icd_reads\[r - ctl_rows\]\)\) "
                  r"\{\s*scat\(s->note, sizeof s->note, ((?:\"(?:[^\"\\]|\\.)*\"\s*)+),"
                  r"\s*([^;]*)\);", rl)
    assert m, "rows_load no longer notes an ICD that predates the row"
    fmt = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', m.group(1)))
    args = tuple(a.strip() for a in m.group(2).split(","))
    return fmt, args


def _game_icd_note_format(reads):
    """rows_load's note for the game-local copies of our ICD that do (reads=True) or
    do not (False) carry the row's name, adjacent literals joined. The "do read"
    one takes the list only; the "do not read" one takes the name, then the list."""
    rl = _body("rows_load", strings=False)
    key = "Game-local copies that do read it" if reads else "Game-local copies of our OpenGL"
    i = rl.index(key)
    call = rl[rl.rindex("scat(s->note, sizeof s->note,", 0, i):rl.index(");", i)]
    fmt = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', call))
    return fmt


def test_the_report_prints_the_texture_compression_row():
    # every loaded row is one settings line, in table order, nothing filtered
    w = _body("write_report", strings=False)
    assert re.search(r'for \(i = 0; i < NR; i\+\+\) \{\s*fprintf\(f, "  %-28s %-34s %s = %s%s%s\\n", '
                     r'R\[i\]\.row->label, store_where\(R\[i\]\.row->store\),\s*'
                     r'R\[i\]\.row->name\[0\] \? R\[i\]\.row->name : "\(mode\)",\s*'
                     r'R\[i\]\.present \? R\[i\]\.cur : "\(absent: the stack default\)",\s*'
                     r'R\[i\]\.note\[0\] \? "  NOTE: " : "", R\[i\]\.note\);\s*'
                     r'if \(G\.lane == CTL_LANE_VCR\)\s*report_offered\(f, R\[i\]\.row\);\s*\}', w), \
        "write_report's settings line changed - re-derive the expected lines below"
    rl = _body("rows_load", strings=False)
    assert re.search(r"for \(r = ctl_rows; r->name && NR < MAXROWS; r\+\+\) \{\s*ROWSTATE \*s;\s*"
                     r"if \(!\(r->lanes & G\.lane\)\)\s*continue;\s*s = &R\[NR\+\+\];", rl)
    assert int(re.search(r"#define MAXROWS\s+(\d+)", SRC).group(1)) >= len(_table())
    sw = _body("store_where", strings=False)
    assert 'case CTL_ST_ENV:     return "HKCU\\\\Environment";' in sw
    assert 'case CTL_ST_DISPLAY: return "the display mode";' in sw

    # the emulation reproduces a REAL /report: 2.1.2 on .124 (2026-12-05), every row
    # of our lane in table order - all but the one 2.2.0 adds
    rep = REPORT_124.read_text().splitlines()
    assert rep[0] == "3dfx Control Panel 2.1.2 report"
    key = re.search(r"^glide key: HKLM\\(\S+) ", "\n".join(rep), re.M).group(1)
    got = rep[rep.index("settings:") + 1:]
    got = got[:next(i for i, ln in enumerate(got) if ln.startswith("overrides found:"))]
    # (2.3.0 added six more OpenGL rows after it: ICD 0.1.90's real 16-bit colour
    # and ICD 0.1.93's DOOM 3-class features - not in a 2.1.2 report either)
    # (2.4.0 added seven: the on-screen statistics, the AA quality rows and vertex reuse)
    # (2.4.4 added one: vertex buffers, ICD 0.1.95's RETROGL_VBO)
    old = [r for r in _table() if r["id"] not in
           ("GL_TEXCOMPRESS", "GL_COLOR16", "GL_EMULATE", "GL_DOT3", "GL_CUBEMAP",
            "GL_STENCIL2S", "GL_ZBIAS", "GL_AALODBIAS", "GL_TNLCOMPACT", "GL_TNLREUSE",
            "OSD", "OSD_KEY", "OSD_POS", "AA_FILTER", "AA_LODBIAS", "AA8_ROOKS", "GL_VBO")]
    assert len(got) == len(old) == 17
    for r, ln in zip(old, got):
        head = _report_line(r, _store_where(r["store"], key), "")
        assert ln.startswith(head), f"{r['id']}: the emulated line differs from .124's\n" \
                                    f"  {head!r}\n  {ln!r}"

    # the row 2.2.0 adds: right after Texture sharpness, in the user environment
    table = _table()
    i = next(k for k, r in enumerate(table) if r["id"] == "GL_TEXCOMPRESS")
    assert table[i - 1]["id"] == "GL_LODBIAS"
    tc = table[i]
    where = _store_where(tc["store"], key)
    assert _report_line(tc, where, "0") == (
        "  Texture compression          HKCU\\Environment                   "
        "RETROGL_TEXCOMPRESS = 0")
    # .124 today: Game decides, and its ICD (0.1.86, as the 2026-12-15 bench ran
    # it) predates the reader - the line carries the note that says so
    fmt, args = _icd_note_format()
    assert args == ICD_NOTE_ARGS
    note = fmt % ("C:\\WINDOWS\\system32\\retroicd.dll", " - ", "voodoo-cleanroom 0.1.86",
                  "RETROGL_TEXCOMPRESS")
    assert _report_line(tc, where, "(absent: the stack default)", note) == (
        "  Texture compression          HKCU\\Environment                   "
        "RETROGL_TEXCOMPRESS = (absent: the stack default)  NOTE: The system OpenGL driver "
        "(C:\\WINDOWS\\system32\\retroicd.dll - voodoo-cleanroom 0.1.86) does not read "
        "RETROGL_TEXCOMPRESS - an older build, or not ours - so a game that loads it "
        "ignores this setting. ")
    # ...and on .124 that day Quake III 1.32c loaded a game-local 0.1.89 copy (the
    # icd089 bench run staged it): the same line then carries the copy that DOES read
    # it, because the system ICD's note alone said every game ignores the row
    fmt2 = _game_icd_note_format(reads=True)
    assert _report_line(tc, where, "(absent: the stack default)",
                        note + fmt2 % "C:\\Games\\Quake3-TeamArena\\retrogl.dll (0.1.89)").endswith(
        "so a game that loads it ignores this setting. Game-local copies that do read it (a "
        "game that loads one follows this setting): C:\\Games\\Quake3-TeamArena\\retrogl.dll "
        "(0.1.89). ")


def test_an_icd_that_predates_a_row_only_it_reads_is_said_on_that_row():
    d = _body("stack_detect", strings=False)
    i = d.index("char *b = read_file(G.icd_dll, &len);")
    blk = d[i:d.index("free(b);", i)]
    # searched while the system ICD's image is in memory, for every row it judges -
    # by icd_examine, the one examination the game-local copies get too
    assert "G.icd_present = 1;" in blk
    assert re.search(r"icd_examine\(b, len, G\.icd_ver, sizeof G\.icd_ver, G\.icd_reads, "
                     r"G\.icd_caps,\s*&G\.icd_ncaps, G\.icd_dll\);", blk)
    ex = _body("icd_examine", strings=False)
    assert re.search(r"for \(r = ctl_rows; r->name; r\+\+\)\s*if \(ctl_icd_only\(r\)\)\s*"
                     r"reads\[r - ctl_rows\] = \(unsigned char\)ctl_icd_names\(r, b, len\);", ex)
    assert 'mem_find(b, len, "voodoo-cleanroom ")' in ex and "ver[0] = 0;" in ex
    assert re.search(r"unsigned char icd_reads\[64\];", CODE_S)
    assert re.search(r"typedef char \w+\[\(sizeof ctl_rows / sizeof ctl_rows\[0\]\) <= 64 "
                     r"\? 1 : -1\];", CODE_S), "no compile-time check that every row has a slot"
    # judged per row by ctl_icd_ignores (an unread ICD proves nothing), said as a
    # WARNING on the row - the control stays usable, to be set ahead of the ICD
    rl = _body("rows_load", strings=False)
    blk = rl[rl.index("if (ctl_icd_ignores(r, G.icd_present, G.icd_reads[r - ctl_rows])) {"):]
    blk = blk[:blk.index("row_scan_elsewhere(s);")]
    assert "s->note_level = 1;" in blk and "disabled" not in blk
    fmt, args = _icd_note_format()
    assert "does not read %s" in fmt and args[-1] == "r->name"
    assert fmt.count("%s") == len(args) == 4 and "%" not in fmt.replace("%s", "")
    # and Apply does not end at "[OK] ... (read back)" for a value nothing will read -
    # but only for a value it WROTE (ctl_icd_warn, pinned natively): a deletion is the
    # default an ICD without the reader already gives, and 2.2.0 warned there too
    a = _body("apply_all", strings=False)
    ok = a.index('summary("  [OK] %s = %s  ->  %s\\\\%s %s%s (read back) - %s"')
    warn = a.index("if (ctl_icd_warn(r, G.icd_present, G.icd_reads[r - ctl_rows], val))", ok)
    assert warn < a.index("env_changed = 1;", ok)
    assert a[warn:warn + 300].count('summary("  [WARN] %s: the system OpenGL driver (%s) does '
                                    'not read %s - a game "') == 1
    assert "ctl_icd_ignores(" not in a, "Apply judges an ICD without knowing what it wrote"
    assert re.search(r"const char \*val = s->pend_present \? s->pend : NULL;", a)


def test_game_local_copies_of_our_icd_are_judged_like_the_system_one():
    """Review 2026-12-15: the 2.2.0 check looked at the system ICD alone, while .124
    also runs games on their OWN copy of our ICD - Quake III 1.32c loads
    C:\\Games\\Quake3-TeamArena\\retrogl.dll (the icd089 bench staged 0.1.89 there over
    a 0.1.86 system ICD). That game read the row while the row said games ignore it,
    and the reverse - a new system ICD, an old copy - would have been silent."""
    sc = _body("scan_game_icds", strings=False)
    # the game folders the AA warning's Glide scan walks, one level down, retrogl.dll
    assert 'static const char *const roots[] = { "C:\\\\Games", "D:\\\\Games" };' in sc
    assert '"%s\\\\%s\\\\retrogl.dll", roots[k], fd.cFileName' in sc
    assert "FILE_ATTRIBUTE_DIRECTORY" in sc and "fd.cFileName[0] == '.'" in sc
    # examined exactly like the system ICD, and only OUR copies are counted
    assert "icd_examine(b, len, g->ver, sizeof g->ver, g->reads, g->caps, &g->ncaps, g->path);" in sc
    assert re.search(r"if \(g->ver\[0\]\)\s*G\.ngicd\+\+;", sc)
    assert "free(b);" in sc and sc.index("free(b);") < sc.index("G.ngicd++")
    # bounded: never more copies than slots, never a run past the table
    assert re.search(r"#define MAXGAMEICD\s+16", SRC)
    assert re.search(r"GAMEICD\s+gicd\[MAXGAMEICD\];", CODE_S)
    assert sc.count("G.ngicd < MAXGAMEICD") == 2
    assert re.search(r"unsigned char reads\[64\];", CODE_S)
    # scanned at every detect (start, and after Apply), for our lane only - and the
    # whole STACK, copies included, is zeroed first
    d = _body("stack_detect", strings=False)
    assert d.index("memset(&G, 0, sizeof G);") < d.index("scan_game_icds();")
    assert re.search(r"if \(G\.lane == CTL_LANE_VCR\) \{\s*scan_game_icds\(\);\s*"
                     r"scan_game_glides\(\);\s*\}", d)
    # each copy judged by the same decision as the system ICD (ctl_icd_ignores)
    lg = _body("list_game_icds", strings=False)
    assert "ctl_icd_ignores(r, 1, g->reads[r - ctl_rows]) != ignoring" in lg
    assert 'scat(out, n, " and %d more", k - 2);' in lg
    # the row says it at warning level; the copies that DO read it only when the
    # system ICD does not (otherwise there is nothing to correct)
    rl = _body("rows_load", strings=False)
    blk = rl[rl.index("if (ctl_icd_only(r)) {"):rl.index("row_scan_elsewhere(s);")]
    assert re.search(r"if \(list_game_icds\(lst, sizeof lst, r, 1\)\) \{\s*scat\(", blk)
    assert "s->note_level = 1;" in blk and "disabled" not in blk
    assert re.search(r"if \(ctl_icd_ignores\(r, G\.icd_present, G\.icd_reads\[r - ctl_rows\]\) &&"
                     r"\s*list_game_icds\(lst, sizeof lst, r, 0\)\)", blk)
    lack = _game_icd_note_format(reads=False)
    assert lack.count("%s") == 2 and "%" not in lack.replace("%s", "")
    assert lack % ("RETROGL_TEXCOMPRESS", "C:\\Games\\Quake2Complete\\retrogl.dll (0.1.86)") == (
        "Game-local copies of our OpenGL driver that do not read RETROGL_TEXCOMPRESS (a game "
        "that loads one ignores this setting): C:\\Games\\Quake2Complete\\retrogl.dll (0.1.86). ")
    has = _game_icd_note_format(reads=True)
    assert has.count("%s") == 1 and "%" not in has.replace("%s", "")
    # the note has room for the system ICD's note, two copies of each kind and an
    # override note (2.2.0's 600 bytes did not)
    assert re.search(r"char    note\[1024\];", CODE_S)
    # Apply warns per copy only for a value it wrote, like the system ICD's [WARN]
    a = _body("apply_all", strings=False)
    w = a.index("if (val && ctl_icd_only(r)) {")
    assert a[w:w + 400].count("list_game_icds(lst, sizeof lst, r, 1)") == 1
    assert a[w:w + 400].count('summary("  [WARN] %s: game-local copies of our OpenGL driver') == 1
    # and /report lists every copy it judged, after the system ICD
    rep = _body("write_report", strings=False)
    assert re.search(r'for \(i = 0; i < G\.ngicd; i\+\+\) \{\s*fprintf\(f, "game-local ICD: %s %s\\n", '
                     r"G\.gicd\[i\]\.path, G\.gicd\[i\]\.ver\);\s*"
                     r"report_caps\(f, G\.gicd\[i\]\.caps, G\.gicd\[i\]\.ncaps, CTL_RD_ICD\);", rep)
    assert rep.index('"system ICD: %s %s\\n"') < rep.index('"game-local ICD: %s %s\\n"')


def test_the_game_folder_scan_cannot_raise_a_no_disk_dialog():
    """The game-local ICD scan runs at every panel start and walks D:\\Games: on a box
    whose D: is an empty CD drive XP would stop at "There is no disk in the drive"
    unless critical-error boxes are off. WinMain turns them off before anything is
    detected - and SetErrorMode was already an import (nothing new on XP)."""
    wm = _body("WinMain", strings=False)
    assert wm.index("SetErrorMode(SEM_FAILCRITICALERRORS") < wm.index("stack_detect(")


def test_the_committed_exe_carries_the_texture_compression_row():
    data = EXE.read_bytes()
    for s in (b"RETROGL_TEXCOMPRESS", b"Texture compression", b"Game decides (default)",
              b"Off - full-quality textures", b"116.7 fps compressed, 109.7 uncompressed",
              b"Quake III - its desktop icon too - and SoF II single player do not",
              b"does not read %s - an older build, or not ours - so a game that loads it",
              b"[WARN] %s: the system OpenGL driver (%s) does not read %s - a game",
              b"Game-local copies of our OpenGL driver that do not read %s",
              b"[WARN] %s: game-local copies of our OpenGL driver that do not read",
              b"game-local ICD: %s %s",
              b"Maximum quality\nvsync, dithering, full textures"):
        assert s in data, f"the committed 3dfxctl.exe lacks {s!r} - rebuild it (make)"
    for s in (b"114.9 fps compressed", b"On this box Quake III", b"slightly softer"):
        assert s not in data, f"the committed 3dfxctl.exe still says {s!r} - rebuild it (make)"


def test_the_quality_preset_button_says_it_turns_compression_off():
    """Maximum quality writes RETROGL_TEXCOMPRESS=0 (the full-quality textures
    cost Quake III 6%): the button must say so, not only the tab."""
    # (2.4.0, audit finding: Maximum speed DELETED a chosen Force - it now asks for
    # Force, through the gate that falls back to the default where no ICD offers it)
    assert re.search(r'\{ CTL_ID_GL_TEXCOMPRESS, \{ CTL_ABSENT, "0",\s*"force"\s*\} \},', LOGIC)
    assert '"Maximum quality\\nvsync, dithering, full textures"' in CODE_S


# ---- panel 2.4.0 (2026-12-16): the 2.3.0 audit's findings, and our Glide's values ------
#
# The decisions are pinned natively (test_3dfxctl_logic.c section 9); here, the
# Win32 half's wiring - what the row, /report, the combo, Apply and the presets do
# with them, and that the Glide images are examined like the ICD's.

def test_a_gated_values_verdict_reaches_the_row_before_the_override_scan():
    """Audit finding 1: 2.3.0's capability verdicts reached neither the row nor
    /report - a stored Force a game-local 0.1.89 copy ignores carried no note."""
    rl = _body("rows_load", strings=False)
    assert re.search(r"gated_notes\(s\);\s*row_scan_elsewhere\(s\);", rl), \
        "the verdict is not noted on every row, before the override scan"
    g = _body("gated_notes", strings=False)
    # a STORED gated value only - and every image of ITS reader that lacks it is named
    # with what can be said of it (ctl_gated_note, pinned natively:
    # t_a_stored_value_an_older_build_may_implement_is_not_said_to_get_the_default)
    stored = g.index("if (s->present && (c = ctl_choice_for(r, s->cur)) != NULL && c->cap) {")
    call = "ctl_gated_note(lst, sizeof lst, c, m, vc, vn, vv, reader_what(rd));"
    assert g.index(call, stored) > stored
    assert "n = reader_images(r, rd, caps, name, ver, named, MAXIMG);" in g
    # 2.4.2 (review of 2.4.1): an image the NAME check already reported is left out of
    # the value note (native: t_an_icd_that_does_not_read_the_row_does_not_implement_its_values)
    drop = g.index("m = ctl_images_drop_named(n, vc, vn, vv, named);", stored)
    assert drop < g.index(call, stored)
    assert re.search(r"lv = n && !m \? CTL_NOTE_NONE\s*: ctl_gated_note\(", g), \
        "every image named by the name check would read as 'no driver could be read'"
    for a in ("vc", "vn", "vv"):
        assert f"memcpy({a}, " in g[stored:drop], a
    # review of 2.4.0: an image that declares no values is "cannot be told" - grey; only
    # the note's own WARN level (an image that lists its values and lacks this one, or
    # none read) turns the row orange. 2.4.0 composed the note here and ended every
    # list with "gets the default instead", the declares-nothing one included.
    assert re.search(r"if \(lv == CTL_NOTE_WARN && s->note_level < 1\)\s*s->note_level = 1;", g)
    assert "gets the default" not in g and "declares no values" not in g, \
        "gated_notes composes the stored-value note itself again - it is ctl_gated_note's"
    assert g.count("s->note_level = 1;") == 2            # the note's WARN, the overflow
    assert "reader_overflowed(rd)" in g


def test_the_report_prints_each_images_capabilities_and_each_rows_offered_values():
    """Audit finding 1 (r10 section 8): the agent reads /report (push_3dfxctl.py
    --report); it now says what every examined image declares and where each gated
    value stands."""
    w = _body("write_report", strings=False)
    for call in ("report_caps(f, G.glide_caps, G.glide_ncaps, CTL_RD_GLIDE);",
                 "report_caps(f, G.gglide[i].caps, G.gglide[i].ncaps, CTL_RD_GLIDE);",
                 "report_caps(f, G.icd_caps, G.icd_ncaps, CTL_RD_ICD);",
                 "report_caps(f, G.gicd[i].caps, G.gicd[i].ncaps, CTL_RD_ICD);"):
        assert call in w, call
    assert w.index('"system ICD: %s %s\\n"') < w.index("report_caps(f, G.icd_caps")
    rc = _body("report_caps", strings=False)
    assert '"  caps: (none declared - %s)\\n"' in rc and "OVERFLOW" in rc
    ro = _body("report_offered", strings=False)
    assert "cs = choice_state(r, c);" in ro and "ctl_choice_state_name(cs)" in ro
    assert '"    offered: %s; not offered: %s\\n"' in ro


def test_a_stored_unoffered_value_says_not_implemented_only_when_that_is_known():
    """Audit finding 2: ICD 0.1.92 implements force and declares nothing - "not
    implemented ... behaves as the default" and Apply's [WARN] said it about it."""
    # (2.4.1: the choice combo is filled by choice_fill_combo, from build_row and again
    # when the experimental-AA checkbox changes)
    assert "choice_fill_combo(s);" in _body("build_row", strings=False)
    b = _body("choice_fill_combo", strings=False)
    i = b.index("if (unoffered && unoffered_state == CTL_CS_NONE)")
    assert b.index('"Current: \\"%s\\" - not implemented by the "', i) > i
    j = b.index("else if (unoffered)", i)
    assert b.index('"Current: \\"%s\\" - not offered: the installed %s "', j) > j
    a = _body("apply_all", strings=False)
    k = a.index("ctl_choice_lacking(wc, ni, caps, lack);")
    assert a.index("if (lack[k] == CTL_LACK_NOT)", k) < a.index('does not implement \\"%s\\"', k) \
        < a.index("else if (lack[k] == CTL_LACK_UNLISTED)", k) < a.index("declares no values", k)
    # 2.4.2 (review of 2.4.1): the lists are the ones each image counts with for THE ROW
    # (ctl_image_caps) - every caller of choice_state/reader_images names its row
    defs = {"choice_state": "const ctl_row *r", "reader_images": "const ctl_row *r"}
    for fn, decl in defs.items():
        args = re.findall(r"(?<![\w])" + fn + r"\(([^,()]+),", CODE)
        assert decl in args and len(args) >= 3, (fn, args)
        assert all(x.strip() == "r" for x in args if x != decl), (fn, args)
    assert "int cs = choice_state(r, c);" in b
    # 2.4.2 (review of 2.4.1): an image the name check reported - it does not read the row -
    # gets its [WARN] from that check only (2.4.1 printed both)
    assert "int ni = reader_images(r, rd, caps, name, ver, named, MAXIMG);" in a
    assert re.search(r"if \(named\[k\]\)\s*continue;\s*else if \(lack\[k\] == CTL_LACK_NOT\)", a[k:])
    # a system image that is not ours - and since 2.4.2 an ICD that does not carry the
    # row's NAME - is a LISTED empty list ("does not implement"), an image of ours
    # without a list is "cannot be told" (ctl_image_caps, pinned natively)
    ri = _body("reader_images", strings=False)
    assert "caps[n] = ctl_image_caps(r, reader, G.icd_ver[0] != 0, nm, G.icd_caps);" in ri
    assert "caps[n] = ctl_image_caps(r, reader, G.glide_ours, 1, G.glide_caps);" in ri
    assert 'static const char ctl_caps_empty_icd[] = "RETROGL_CAPS 1\\0";' in LOGIC
    assert 'static const char ctl_caps_empty_glide[] = "RETRO3DFX_CAPS 1\\0";' in LOGIC
    assert "k_icd_empty_list" not in SRC and "k_glide_empty_list" not in SRC


def test_a_preset_never_writes_a_value_no_installed_image_offers():
    """Audit finding 3: Maximum speed now asks for Force - through ctl_preset_offered,
    which turns it back into the default where no installed ICD declares it."""
    pa = _body("preset_apply", strings=False)
    assert re.search(r"want = v;\s*v = preset_gate\(R\[i\]\.row, v\);", pa)
    # gated before anything is filled in: the AA same-mode check and set_pend see it
    assert pa.index("v = preset_gate(") < pa.index("ctl_aa_same_mode(") < pa.index("set_pend(&R[i], v);")
    pg = _body("preset_gate", strings=False)
    assert "return ctl_preset_offered(r, v, n, caps);" in pg
    assert "reader_images(r, ctl_cap_reader(c->cap), caps, name, ver, NULL, MAXIMG)" in pg


def test_a_capability_list_overflow_is_said_and_keeps_what_fit():
    """Audit finding 4: an overflow emptied the list without a word (2.3.0's
    `caps[0] = caps[1] = 0`); now it is logged, reported and noted on the row."""
    assert "caps[0] = caps[1] = 0" not in CODE_S
    ce = _body("caps_examine", strings=False)
    assert "int n = ctl_caps_collect(b, len, caps, CTL_CAPS_MAX);" in ce
    assert re.search(r"if \(n < 0\)\s*ctl_log\(", ce) and "more capability markers" in ce
    assert "*ncaps = caps_examine(b, len, caps, path);" in _body("icd_examine", strings=False)
    assert "caps_examine(b, len, caps, path);" in _body("glide_dll_check", strings=False)
    assert re.search(r"#define CTL_CAPS_MAX 8192", LOGIC)


def test_our_glide_images_are_examined_like_the_icds():
    """2.4.0: a Glide row's value is offered only where the Glide a game loads
    declares it - system32's glide3x.dll and every game-local copy of OURS (a copy
    that is not ours, a wrapper or AmigaMerlin's, is not judged)."""
    d = _body("stack_detect", strings=False)
    assert re.search(r"G\.glide_present = glide_dll_check\(G\.glide_dll, &G\.glide_guard, "
                     r"&G\.glide_trace,\s*&G\.glide_noplugin, G\.glide_caps, &G\.glide_ncaps,"
                     r"\s*&G\.glide_ours\);", d)
    sg = _body("scan_game_glides", strings=False)
    assert 'static const char *const roots[] = { "C:\\\\Games", "D:\\\\Games" };' in sg
    # 2.4.1: the game folder AND the folders a title keeps its exe in (Bin, System)
    assert "for (sub = ctl_game_dll_subdirs; *sub && G.ngglide < MAXGAMEGLIDE; sub++) {" in sg
    assert re.search(r'"%s\\\\%s%s\\\\glide3x\.dll", roots\[k\],\s*fd\.cFileName, \*sub\);', sg)
    assert "&& ours)" in sg or re.search(r"&&\s*ours\)", sg)
    assert "G.ngglide < MAXGAMEGLIDE" in sg
    gd = _body("glide_dll_check", strings=False)
    assert '*ours = mem_find(b, len, "RETRO3DFX_") != NULL;' in gd
    # review of 2.4.0: the branches must read THEIR reader's copies - a Glide branch that
    # took the ICD copies' lists (caps[n] = G.gicd[k].caps, indexed by the Glide copy
    # count) passed every test; each branch is now held to its own arrays
    ri = _body("reader_images", strings=False)
    assert "if (reader == CTL_RD_ICD) {" in ri and "} else if (reader == CTL_RD_GLIDE) {" in ri
    icd_b = ri[ri.index("if (reader == CTL_RD_ICD) {"):ri.index("} else if (reader == CTL_RD_GLIDE) {")]
    gl_b = ri[ri.index("} else if (reader == CTL_RD_GLIDE) {"):]
    for want in ("caps[n] = ctl_image_caps(r, reader, 1, nm, G.gicd[k].caps);",
                 "int nm = ri >= 0 ? G.gicd[k].reads[ri] : 1;", "name[n] = G.gicd[k].path;",
                 "ver[n] = G.gicd[k].ver;", "k < G.ngicd", "G.icd_present", "name[n] = G.icd_dll;",
                 "int nm = ri >= 0 ? G.icd_reads[ri] : 1;"):
        assert want in icd_b, want
    assert icd_b.count("named[n] = (unsigned char)ctl_image_named(r, reader, nm);") == 2
    for want in ("caps[n] = ctl_image_caps(r, reader, 1, 1, G.gglide[k].caps);",
                 "name[n] = G.gglide[k].path;", "k < G.ngglide",
                 "G.glide_present", "name[n] = G.glide_dll;"):
        assert want in gl_b, want
    assert gl_b.count("named[n] = 0;") == 2, "a Glide image has no name check"
    assert "gglide" not in icd_b and "glide_" not in icd_b
    assert "gicd" not in gl_b and "icd_" not in gl_b
    ro = _body("reader_overflowed", strings=False)
    ro_icd = ro[ro.index("if (reader == CTL_RD_ICD) {"):ro.index("} else if (reader == CTL_RD_GLIDE) {")]
    ro_gl = ro[ro.index("} else if (reader == CTL_RD_GLIDE) {"):]
    assert "G.gicd[k].ncaps < 0" in ro_icd and "k < G.ngicd" in ro_icd and "gglide" not in ro_icd
    assert "G.gglide[k].ncaps < 0" in ro_gl and "k < G.ngglide" in ro_gl and "gicd" not in ro_gl
    cs = _body("choice_state", strings=False)
    assert "n = reader_images(r, ctl_cap_reader(c->cap), caps, name, ver, NULL, MAXIMG);" in cs


def test_a_games_own_glide_is_looked_for_where_the_bench_stages_it():
    """Review of 2.4.0: the panel judged only <games>\\<title>\\glide3x.dll, while a game
    loads glide3x.dll from its EXE's folder and v56k_bench stages our Glide in Serious
    Sam's Bin\\ - that copy was never judged, so a Glide row read "(all)" with no note
    while the game's copy ignored the value. Both scans (the capability one and the AA
    warning's unguarded-Glide one) walk ctl_game_dll_subdirs, and every place the
    bench stages a game-local Glide is in that list."""
    subdirs = re.search(r'static const char \*const ctl_game_dll_subdirs\[\] = \{([^}]*)\};', LOGIC)
    assert subdirs, "ctl_game_dll_subdirs is gone from ctl_logic.h"
    listed = re.findall(r'"((?:[^"\\]|\\.)*)"', subdirs.group(1))
    listed = {x.replace("\\\\", "\\") for x in listed}
    assert listed == {"", "\\Bin", "\\System"}, listed
    sd = _body("scan_glide_dirs", strings=False)
    assert "for (sub = ctl_game_dll_subdirs; *sub && found < 200; sub++) {" in sd
    assert re.search(r'"%s\\\\%s%s\\\\glide3x\.dll", roots\[k\], game, \*sub\);', sd)
    bench = (REPO / "scripts" / "benchmarks" / "v56k_bench.py").read_text()
    sites = re.findall(r'_stage_local_glide\(box, (rf"\{self\.root\}([^"]*)"|self\.root)', bench)
    assert sites, "v56k_bench no longer stages a game-local Glide this test can read"
    for whole, sub in sites:
        assert sub in listed, f"v56k_bench stages a game-local Glide in <root>{sub}, where the panel never looks"


def test_the_aa_quality_rows_need_the_aa_confirmation():
    """Review of 2.4.0: the AA quality rows (FX_GLIDE_AA_FILTER, _AA_LOD_BIAS,
    _AA8_ROOKS) went through the plain write path - no experimental-AA checkbox, no AA
    confirmation - while a filter makes our Glide write never-run slave-chip scaler
    registers at the next AA open; and "Disarm AA now" left them set. The decisions are
    native (t_the_aa_quality_rows_are_listed_and_written_only_with_the_aa_confirmation);
    here, that the Win32 half asks them at every door."""
    # listed only while the checkbox is ticked: the combo goes through ctl_choice_listed
    cf = _body("choice_fill_combo", strings=False)
    assert "if (!ctl_choice_listed(r, c, cs, g_allow_exp)) {" in cf
    assert "ctl_choice_offered(cs)" not in cf.replace("ctl_choice_offered(unoffered_state)", "")
    assert '"Current: %s - kept; tick \\"Allow EXPERIMENTAL "' in cf
    # ...and follow it: refilled when it changes; unticking takes back a NEW pending value
    pp = _body("PageProc", strings=False)
    allow = pp[pp.index("case IDC_AA_ALLOW: {"):pp.index("case IDC_AA_DISARM: {")]
    assert allow.index("g_allow_exp = 1;") < allow.index("aa_quality_refresh(!g_allow_exp);")
    rf = _body("aa_quality_refresh", strings=False)
    assert re.search(r"if \(revert && ctl_aa_quality_needs_consent\(q->row, q->present, q->cur,\s*"
                     r"q->pend_present \? q->pend : NULL\)\)\s*set_pend\(q, q->present \? q->cur : NULL\);", rf)
    assert "choice_fill_combo(q);" in rf and "CTL_F_AA_QUALITY" in rf
    # choosing one asks like an AA mode
    sel = pp[pp.index("if (s && code == CBN_SELCHANGE) {"):pp.index("if (s && code == BN_CLICKED")]
    assert re.search(r"if \(ctl_aa_quality_needs_consent\(s->row, s->present, s->cur, v\)\)\s*exp = 1;", sel)
    assert sel.index("ctl_aa_quality_needs_consent(") < sel.index("if (exp && !g_aa_confirmed) {") \
        < sel.index("aa_confirm(GetParent(h))")
    # Apply refuses a new one without this session's confirmation, before the write
    a = _body("apply_all", strings=False)
    chk = a.index("if (ctl_aa_quality_needs_consent(r, s->present, s->cur,")
    gen = a.index("/* a plain value, or three (R|G|B) written alike */") if \
        "/* a plain value" in a else a.index("const char *p = r->name;")
    assert chk < a.index("const char *p = r->name;")
    seg = a[chk:chk + 600]
    assert "&& !g_aa_confirmed) {" in seg and "fails++;" in seg and "continue;" in seg
    assert '"  [NOT APPLIED] %s = %s: an anti-aliasing quality setting needs the "' in seg
    # Disarm removes them (values, read back - never a key), HKLM and HKCU Glide keys,
    # and says what is still set in the environment
    dis = pp[pp.index("case IDC_AA_DISARM: {"):pp.index("case IDC_AA_SCAN: {")]
    assert dis.index('"SliAA", NULL') < dis.index("aa_quality_disarm(gone, sizeof gone, left, sizeof left, bad, sizeof bad);")
    dq = _body("aa_quality_disarm", strings=False)
    assert "if (!(r->flags & CTL_F_AA_QUALITY) || !(r->lanes & G.lane))" in dq
    assert "{ HKEY_LOCAL_MACHINE, \"HKLM\" }, { HKEY_CURRENT_USER, \"HKCU\" }" in dq
    assert "write_value(where[k].root, G.glide_key, r->name, NULL, 0, why, sizeof why)" in dq
    assert "CTL_KEY_USER_ENV" in dq and "CTL_KEY_SYSTEM_ENV" in dq
    # the button is there while anything is armed
    pb = _body("page_build", strings=False)
    assert "EnableWindow(GetDlgItem(page, IDC_AA_DISARM), G.sliaa_present || aa_quality_stored());" in pb
    st = _body("aa_quality_stored", strings=False)
    assert "(R[i].row->flags & CTL_F_AA_QUALITY) && R[i].present" in st


def test_the_aa_quality_rows_sit_below_the_chip_modes_own_controls():
    """2.4.0 (seen under Wine, evidence/20261216_wine): the AA tab built every row
    first and the chip mode's experimental switch, mode list and Disarm after them,
    which put the new AA quality rows between the chip mode and its mode list. The
    rows up to the chip mode come first, its controls, then the rest."""
    pb = _body("page_build", strings=False)
    aa = pb[pb.index("case CTL_TAB_AA: {"):pb.index("case CTL_TAB_DISPLAY: {")]
    assert re.search(r"for \(i = 0; i < NR && !aa; i\+\+\)", aa)
    assert "aa_rest = i;" in aa
    tail = aa.index("y = aa_rows_after(page, tab, aa_rest, y, w);\n        break;\n    }")
    assert aa.index('"Disarm AA now"') < tail and aa.index("Hidden overrides of the chip mode") < tail
    # the vintage lane (no chip-mode controls) still gets every row of the tab
    v = aa.index("if (G.lane != CTL_LANE_VCR) {")
    assert aa.index("y = aa_rows_after(page, tab, aa_rest, y, w);", v) < aa.index("break;", v)
    rest = _body("aa_rows_after", strings=False)
    assert "for (i = from; i < NR; i++) {" in rest and "build_row(page, &R[i], i, &y, w);" in rest


def test_a_label_wider_than_its_column_gets_a_second_line():
    """2.4.0 (seen under Wine): a row label is a one-line STATIC 16 px tall, so 2.3.0's
    "Constant polygon offset in hardware", "Texture sharpness under anti-aliasing" and
    "Indexed geometry without the per-index path" were cut after their first line.
    The label is measured with the panel's own font, and one that does not fit gets
    two lines and a taller row."""
    b = _body("build_row", strings=False)
    assert "GetTextExtentPoint32A(dc, r->label, (int)strlen(r->label), &sz)" in b
    assert "sz.cx > cx - 18" in b and "SelectObject(dc, g_font)" in b
    assert 'mk(page, "STATIC", r->label, SS_LEFT | SS_NOPREFIX, 14, *y + (two ? 0 : 4), cx - 18,' in b
    assert "two ? 30 : 16" in b
    assert re.search(r"if \(two && lh < 28\)\s*lh = 28;[^\n]*\n\s*\*y \+= lh \+ 4;", b)


def test_the_committed_exe_carries_the_2_4_0_rows():
    data = EXE.read_bytes()
    for s in (b"FX_GLIDE_OSD", b"FX_GLIDE_OSD_KEY", b"FX_GLIDE_OSD_POS", b"FX_GLIDE_AA_FILTER",
              b"FX_GLIDE_AA_LOD_BIAS", b"FX_GLIDE_AA8_ROOKS", b"RETROGL_TNL_REUSE",
              b"RETRO3DFX_CAP:FX_GLIDE_AA_FILTER=qx_sharp", b"RETROGL_CAP:RETROGL_CUBEMAP=face",
              b"On - skies and reflections drawn on the card, face by face",
              b"AA edge filter (Quincunx)", b"On-screen statistics",
              b"Force - plain textures compressed too (FXT1, fastest)",
              b"    offered: %s; not offered: %s", b"  caps: (none declared - %s)",
              b"declares no values (an older build) - whether it implements",
              b"game-local glide3x.dll (ours): %s"):
        assert s in data, f"the committed 3dfxctl.exe lacks {s!r} - rebuild it (make)"
    for s in (b"Force - every texture compressed", b"a real 16-bit buffer on a 16-bit desktop",
              b"costs no CPU time", b"before any CPU work"):
        assert s not in data, f"the committed 3dfxctl.exe still says {s!r} - rebuild it (make)"


def test_the_committed_exe_carries_the_2_4_1_fixes():
    """The review of 2.4.0, in the binary: the stored-value note in two kinds, the AA
    quality gate and Disarm's removal, the subfolder scan - and the version 2.4.1."""
    data = EXE.read_bytes()
    for s in (b" declares no values (an older build): whether a game that loads it honours \"",
              b" declare no values (older builds): whether a game that loads one of them honours \"",
              b" does not implement it: a game that loads it gets the default instead. ",
              b"Current: %s - kept; tick \"Allow EXPERIMENTAL anti-aliasing modes\" to change it",
              b"an anti-aliasing quality setting needs the anti-aliasing confirmation",
              b"Removed the anti-aliasing quality settings too",
              b"%s\\%s%s\\glide3x.dll", b"\\Bin", b"\\System"):
        assert s in data, f"the committed 3dfxctl.exe lacks {s!r} - rebuild it (make)"
    for s in (b"declares no values - an older build, so it cannot be told",):
        assert s not in data, f"the committed 3dfxctl.exe still says {s!r} - rebuild it (make)"
    # (the version is pinned by the newest build's test below)


def test_the_committed_exe_carries_the_2_4_2_fixes():
    """The review of 2.4.1, in the binary: the AA confirmation names the AA quality
    settings it unlocks, Maximum speed's status line says it forces FXT1. (The
    image-list rule is pure logic: native
    t_an_icd_that_does_not_read_the_row_does_not_implement_its_values.)"""
    data = EXE.read_bytes()
    for s in (b"Saying yes also lists the anti-aliasing quality settings below the chip mode ",
              b"it also FORCES lossy FXT1 compression of every OpenGL game's plain textures - ",
              b"Preset \"%s\" filled in %d setting(s)%s%s - press Apply or OK to write them.",
              b"preset: %s = %s - %s"):
        assert s in data, f"the committed 3dfxctl.exe lacks {s!r} - rebuild it (make)"
    # (the version is pinned by the newest build's test below)


def _row_help(row_id):
    """The help of ctl_logic.h's row CTL_ID_<row_id>: its adjacent C string literals after
    the label, joined as the compiler joins them."""
    m = re.search(r'\{\s*CTL_ID_%s,[^{}]*?"[^"]*",\s*"[^"]*",\s*((?:"(?:[^"\\]|\\.)*"\s*)+)\}'
                  % row_id, LOGIC)
    assert m, f"the help of CTL_ID_{row_id} could not be read from ctl_logic.h"
    text = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', m.group(1)))
    assert "\\" not in text, "an escape in the help - decode it before comparing"
    return text


def test_the_committed_exe_carries_the_2_4_3_cube_map_help():
    """2.4.3: the cube map help says what face mode did on .124 under ICD 0.1.94
    (voodoo-cleanroom/vcr-kmd/evidence/perf_1216/icd094 and perf_1216/facesky) in place of
    2.4.2's "not yet run on this board" - the whole help as ctl_logic.h has it is in the
    binary, 2.4.2's words are not. (What the help may and may not claim is pinned
    natively: t_the_cube_map_help_says_what_face_mode_did_on_this_board; 2.4.4 added what
    the sky viewpoints showed, and the version is pinned by the newest build's test.)"""
    data = EXE.read_bytes()
    text = _row_help("GL_CUBEMAP")
    assert text.startswith("The card cannot sample a cube map.")
    assert "perf_1216/icd094" in text and "perf_1216/facesky" in text
    assert text.encode("ascii") in data, \
        "the committed 3dfxctl.exe lacks 2.4.3's cube map help - rebuild it (make)"
    for s in (b"Face by face: ICD 0.1.94+, not yet run on this board.",
              b"about a thousand triangles a frame, well under a millisecond"):
        assert s not in data, f"the committed 3dfxctl.exe still says {s!r} - rebuild it (make)"
    # (the version is pinned by the newest build's test below)


def test_the_committed_exe_carries_the_2_4_4_rows():
    """2.4.4 (ICD 0.1.95, perf_1217/d3sky): the Vertex buffers row (RETROGL_VBO), its
    gated values and its help; the cube map help with the sky the face mode drew; the
    on-screen statistics help with what it cost on .124 (Glide 094 round 2); the reuse
    help's note that 0.1.95's default leaves it nothing to key in DOOM 3 - each whole, as
    ctl_logic.h has it, in the binary, the words they replace gone - and the version
    2.4.4. (What the helps may claim is pinned natively:
    t_the_vertex_buffer_row_offers_only_what_icd_0_1_95_declares and the 2.4.0/2.4.3
    tests.)"""
    data = EXE.read_bytes()
    for rid, starts in (("GL_VBO", "Whether a game is offered GL_ARB_vertex_buffer_object"),
                        ("GL_CUBEMAP", "The card cannot sample a cube map."),
                        ("OSD", "A small panel in a corner of every Glide and OpenGL game"),
                        ("GL_TNLREUSE", None)):
        text = _row_help(rid)
        if starts:
            assert text.startswith(starts), rid
        assert len(text) <= 1023, f"{rid}: {len(text)} characters - over the tooltip's 1023"
        assert text.encode("ascii") in data, \
            f"the committed 3dfxctl.exe lacks 2.4.4's {rid} help - rebuild it (make)"
    assert "perf_1217/d3sky" in _row_help("GL_VBO") and "perf_1217/d3sky" in _row_help("GL_CUBEMAP")
    assert "perf_1216/glide094" in _row_help("OSD")
    for s in (b"RETROGL_VBO", b"RETROGL_CAP:RETROGL_VBO=1", b"RETROGL_CAP:RETROGL_VBO=0",
              b"Vertex buffers", b"All but DOOM 3 - where the emulation applies (default)",
              b"Every OpenGL game, DOOM 3 too - its blends come out wrong", b"No game"):
        assert s in data, f"the committed 3dfxctl.exe lacks {s!r} - rebuild it (make)"
    for s in (b"No sky has been seen (demo1 has none), so it is not the default.",
              b"anti-aliasing. Not yet run on this board."):
        assert s not in data, f"the committed 3dfxctl.exe still says {s!r} - rebuild it (make)"
    # (the version is pinned by the newest build's test below)


def test_the_committed_exe_carries_the_2_4_5_helps():
    """2.4.5: the AA quality helps (edge filter, texture sharpening, 8-rooks) say what they
    did on .124 (perf_1216/quincunx) in place of "Not yet run on this board", and the cube
    map help says what ICD 0.1.97 settled (perf_1217/d3ref, perf_1217/icd097) in place of
    2.4.4's unsettled band - each whole, as ctl_logic.h has it, in the binary, the words they
    replace gone - and the version 2.4.5. (What the helps may claim is pinned natively:
    t_the_aa_quality_helps_say_what_ran_on_this_board,
    t_the_cube_map_help_says_what_0_1_97_settled.)"""
    data = EXE.read_bytes()
    def help_of(rid):
        # the AA filter's help names C:\\glideaa.log: the row's only escape, a backslash
        m = re.search(r'\{\s*CTL_ID_%s,[^{}]*?"[^"]*",\s*"[^"]*",\s*((?:"(?:[^"\\]|\\.)*"\s*)+)\}'
                      % rid, LOGIC)
        assert m, rid
        text = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', m.group(1)))
        assert re.sub(r"\\\\", "", text).count("\\") == 0, f"{rid}: an escape other than \\\\"
        return text.replace("\\\\", "\\")
    for rid in ("AA_FILTER", "AA_LODBIAS", "AA8_ROOKS", "GL_CUBEMAP"):
        text = help_of(rid)
        assert len(text) <= 1023, f"{rid}: {len(text)} characters - over the tooltip's 1023"
        assert text.encode("ascii") in data, \
            f"the committed 3dfxctl.exe lacks 2.4.5's {rid} help - rebuild it (make)"
        assert "Not yet run on this board" not in text, rid
    for rid in ("AA_FILTER", "AA_LODBIAS", "AA8_ROOKS"):
        assert "perf_1216/quincunx" in help_of(rid), rid
    assert "perf_1217/d3ref" in _row_help("GL_CUBEMAP") and \
        "perf_1217/icd097" in _row_help("GL_CUBEMAP")
    for s in (b"Not yet run on this board.",
              b"may be a cube-face seam; until that is settled, it is not the default.",
              b"estimated -2 to -4 % against stock 4x"):
        assert s not in data, f"the committed 3dfxctl.exe still says {s!r} - rebuild it (make)"
    # (the version is pinned by the newest build's test below)


def test_the_committed_exe_carries_the_2_4_6_cube_map_row():
    """2.4.6 (ICD 0.1.99, fork retro3dfx-099-facedefault: RETROGL_CUBEMAP absent = "doom3",
    face by face in DOOM 3, user decision 2026-12-18): the cube map row's absent choice says
    DOOM 3 draws skies/reflections face by face, skip is a gated value to write, and the help
    says face is DOOM 3's default since ICD 0.1.99 and older ICDs skip - each whole, as
    ctl_logic.h has it, in the binary, 2.4.5's words gone - and the version 2.4.6. (What the
    row may claim is pinned natively: t_the_cube_map_row_says_face_is_doom3s_default_since_0_1_99.)"""
    data = EXE.read_bytes()
    text = _row_help("GL_CUBEMAP")
    assert text.startswith("The card cannot sample a cube map.")
    assert text.endswith("Since ICD 0.1.99 it is DOOM 3's default; older ICDs skip.")
    assert len(text) <= 1023, f"{len(text)} characters - over the tooltip's 1023"
    assert text.encode("ascii") in data, \
        "the committed 3dfxctl.exe lacks 2.4.6's cube map help - rebuild it (make)"
    for s in (b"On - DOOM 3 draws skies/reflections face by face (default)",
              b"On - for bump mapping only; skies/reflections not drawn",
              b"RETROGL_CAP:RETROGL_CUBEMAP=skip",
              b"On - skies and reflections drawn on the card, face by face"):
        assert s in data, f"the committed 3dfxctl.exe lacks {s!r} - rebuild it (make)"
    for s in (b"(perf_1217/icd097). Not yet the default.",
              b"On - for bump mapping; skies/reflections not drawn (default)",
              b"bump-mapping lookups; by default a surface that samples one any other way"):
        assert s not in data, f"the committed 3dfxctl.exe still says {s!r} - rebuild it (make)"
    assert re.search(r'#define CTL_VERSION\s+"([0-9.]+)"', SRC).group(1) == "2.4.6"
    assert "2.4.6".encode("utf-16-le") in data, "the exe's VERSIONINFO is not 2.4.6"
    rc = (CTL / "3dfxctl.rc").read_text()
    assert rc.count("2,4,6,0") == 2 and rc.count('"2.4.6"') == 2, "3dfxctl.rc is not 2.4.6"



def test_the_on_box_tooltip_check_names_the_longest_help():
    """DEPLOY.md's on-box step 2 holds the pointer on the panel's LONGEST help, because no
    XP tooltip has yet shown one that long (Wine's shows 1,023 characters; native
    t_every_help_fits_its_tooltip). 2.4.4 made the reuse help (1,008) longer than the cube
    map help the step named (982, then 998): the step must name the row that is longest
    now, its length and its last words - else the XP check runs on a shorter tip and a cut
    longer one goes unseen."""
    helps = {}
    for m in ROWHEAD.finditer(LOGIC):
        try:
            helps[m.group(1)] = (m.group(7), _row_help(m.group(1)))
        except AssertionError:
            continue                                  # a row with no help (NULL)
    assert len(helps) > 20, "the rows' helps could not be read"
    rid, (label, text) = max(helps.items(), key=lambda kv: len(kv[1][1]))
    deploy = (CTL / "DEPLOY.md").read_text()
    step = deploy[deploy.index("2. **Look at it**"):deploy.index("3. **Glide values**")]
    step = " ".join(step.split())
    assert label in step, f"on-box step 2 does not name the longest help's row ({label!r}, {rid})"
    assert f"({len(text):,} characters)" in step, \
        f"on-box step 2 does not give the longest help's length ({len(text):,})"
    end = re.search(r'on XP it must end "([^"]+)"', step)
    assert end and text.endswith(end.group(1)), \
        f"on-box step 2's end words are not how the {rid} help ends: {text[-60:]!r}"
    assert len(end.group(1)) >= 20, "end words too short to show the tip is whole"

def test_the_aa_confirmation_names_the_quality_settings_and_speed_says_force():
    """Review of 2.4.1: the AA confirmation also unlocks the AA quality values (the
    Quincunx filter and the rook pattern write scan-out and sample registers at the next
    AA open, then never run on this board) but said only "Saying yes lists the AA modes";
    and Maximum speed asks for Force (FXT1 in every OpenGL game) while its button says "no
    vsync, deeper frame queue". 2026-12-24 (source only): they ran on .124 on 2026-12-16/17
    (perf_1216/quincunx) with no verdict on the picture recorded, and the text says that in
    place of "never run"."""
    ac = _body("aa_confirm", strings=False)
    i = ac.index('"Saying yes also lists the anti-aliasing quality settings below the chip mode "')
    end = ac.index("Allow experimental anti-aliasing?")
    assert ac.index('"Saying yes lists the AA modes.') < i < end
    for w in ("Quincunx", "8x rook pattern", "perf_1216/quincunx", "no verdict", "Disarm AA"):
        assert w in ac[i:i + 700], w
    assert "never run" not in ac[i:end]
    # 2026-12-24: "ran on this board" was false on a Voodoo5 5500 - they ran on the 6000 only
    assert "the Voodoo5 6000 (four chips) in Quake III" in ac[i:end]
    assert "never on two chips" in ac[i:end] and "this board in Quake III" not in ac[i:end]
    pa = _body("preset_apply", strings=False)
    k = pa.index("set_pend(&R[i], v);\n        n++;")
    assert pa.index("if ((say = ctl_preset_says(p, R[i].row, v)) != NULL) {", k) > k
    assert 'scat(says, sizeof says, "; %s", say);' in pa and "ctl_log(" in pa
    st = pa.index("ui_set_status(")
    assert re.search(r'gated \? " \(a value no installed driver declares was left at its default\)" : "",'
                     r'\s*says\);', pa[st:]), "the status line does not carry what the preset says"


def test_the_native_suite_runs_every_logic_test():
    t = (REPO / "tests" / "native" / "test_3dfxctl_logic.c").read_text()
    assert '#include "../../scripts/3dfx/3dfxctl/ctl_logic.h"' in t
    defined = set(re.findall(r"^TEST\((\w+)\)", t, re.M))
    ran = set(re.findall(r"RUN\((\w+)\);", t))
    assert defined and defined == ran
