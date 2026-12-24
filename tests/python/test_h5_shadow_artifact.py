"""OUR h5 Glide 3 (fork voidsstr/retro3dfx-glide, branch retro3dfx-094m-shadow; the clean-room lane, NOT the
vintage retro-3dfx Glide): the BUILT shadow-FIFO DLLs (094m, design voodoo-cleanroom/docs/research/v5-1222/
shadow-fifo.md, 9.3 "artifact"), as staged in voodoo-cleanroom/vcr-kmd/evidence/perf_1223/glide094m_shadow/
with their md5 in their names, against 094k's (perf_1222/glide094k/, or the read-only archive
~/.retro-fleet/v5-builds/glide094k/ when the evidence folder has no copy).

* both load on XP SP3 and export and import exactly what 094k does (names, ordinals; no new import);
* no instruction needs SSE2 or later (the Athlon XP in .124 has none): the C build has none at all, the asm
  build only the CPUID-guarded probe 094k has too;
* the switch and its knobs are in the DLL;
* the record (BUILT_FROM.txt) names the commit the other shadow tests are pinned to, and the staged files;
* the off path: the pinned commit built with the shadow and the FIFOSTAT trace compiled out
  (-DGLIDE_SHADOWFIFO=0 -DGLIDE_FIFOSTAT=0, checks/build_off.sh) is 094k's code - the same functions, and
  every instruction that differs differs only in a room check's __LINE__ (checks/offdiff.py). With the switch
  unset at run time every hook is a guard that is false; test_h5_shadowfifo.py runs that half (the card
  stores, off, are 094k's on the simulated chip);
* the checks catch what they exist for: an SSE2 instruction patched in, a new import, a changed function.

Absent DLLs, objdump, mingw or a clone with the pinned commits: SKIPPED loudly, never passed.

P2 (094n, SHADOW_P2; the DLLs of voodoo-cleanroom/vcr-kmd/evidence/perf_1224/glide094n_p2/, archived in
~/.retro-fleet/v5-builds/glide094n/): the same checks against 094m's DLLs - exports and imports exactly
094m's (mode 1's QueryPerformanceCounter/Frequency are resolved through GetProcAddress, Sleep was imported
already), no SSE2 in the C DLL and only 094k's guarded probe in the asm one, the knobs (LEAD and BW too) in
the DLL, the build record naming SHADOW_P2 and the files, and the commit switched off still 094k's code.
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import fork_source_support as fss
from h5shadow_support import ROOT, SHADOW, SHADOW_P2, K094, clone_with

EV = ROOT / "voodoo-cleanroom" / "vcr-kmd" / "evidence" / "perf_1223" / "glide094m_shadow"
K = ROOT / "voodoo-cleanroom" / "vcr-kmd" / "evidence" / "perf_1222" / "glide094k"
# the read-only archive of the same two 094k DLLs (MD5SUMS beside them), for a checkout whose evidence folder
# has no copy: the switched-off checks then still run (review 2026-12-24: they skipped on every checkout once
# the evidence-folder copies were deleted)
K_ARCHIVE = Path.home() / ".retro-fleet" / "v5-builds" / "glide094k"
REF_NAMES = {"c": "glide3x_h5_094k_c_1a9c053b.dll", "x86": "glide3x_h5_094k_x86_9b869ed6.dll"}


def _ref(name):
    """the evidence folder's copy, else the archive's - either only when its md5 matches its name"""
    for d in (K, K_ARCHIVE):
        p = d / name
        if p.exists():
            tag = Path(name).stem.rsplit("_", 1)[1]
            assert hashlib.md5(p.read_bytes()).hexdigest().startswith(tag), f"{p}: md5 does not match its name"
            return p
    return K / name                        # absent: every user skips loudly


REF = {kind: _ref(name) for kind, name in REF_NAMES.items()}
TOOLS = ROOT / "voodoo-cleanroom" / "tools"
OBJDUMP = shutil.which("i686-w64-mingw32-objdump")
MINGW = shutil.which("i686-w64-mingw32-gcc")
SWITCHES = (b"FX_GLIDE_SHADOWFIFO\0", b"FX_GLIDE_SHADOWFIFO_LOG\0", b"FX_GLIDE_SHADOWFIFO_CAP\0",
            b"FX_GLIDE_SHADOWFIFO_SLICE\0", b"FX_GLIDE_SHADOWFIFO_ALIAS\0", b"h5shadow v")
# what build_off.sh needs from the commit
OFF_PATHS = ("glide3x/Makefile.mingw", "glide3x/h5/glide3/src", "glide3x/h5/minihwc", "glide3x/h5/incsrc",
             "glide3x/h5/cinit", "glide3x/h5/lib", "swlibs")


def _checker():
    sys.path.insert(0, str(TOOLS))
    try:
        import glide_dll_check
    finally:
        sys.path.remove(str(TOOLS))
    return glide_dll_check


def staged(kind):
    dlls = sorted(EV.glob(f"glide3x_h5_094m_shadow_{kind}_*.dll"))
    if not dlls or not REF[kind].exists() or OBJDUMP is None:
        pytest.skip(f"no staged 094m {kind} DLL, no 094k reference or no mingw objdump - the BUILT {kind} DLL "
                    "is NOT checked")
    assert len(dlls) == 1, dlls
    d = dlls[0]
    tag = d.stem.rsplit("_", 1)[1]
    assert hashlib.md5(d.read_bytes()).hexdigest().startswith(tag), f"{d.name}: md5 does not match its name"
    return d


def report(dll, ref):
    r, ok = _checker().check([dll], same_exports_ref=ref)
    return r[str(dll)], ok


@pytest.mark.parametrize("kind", ["c", "x86"])
def test_loads_on_xp_and_exports_and_imports_what_094k_does(kind):
    d = staged(kind)
    r, ok = report(d, REF[kind])
    assert ok, r
    assert not r["xp_problems"], r["xp_problems"]
    se = r["same_exports"]
    assert r["exports"] >= 390, r["exports"]
    for k in ("exports_only_here", "exports_only_in_ref", "ordinals_differ", "imports_only_here",
              "imports_only_in_ref"):
        assert se[k] == [], (k, se[k])
    # an empty parse would compare nothing: 094k imports from these six
    assert set(r["imports"]) == {"advapi32.dll", "ddraw.dll", "gdi32.dll", "kernel32.dll", "msvcrt.dll",
                                 "user32.dll"}, r["imports"]


@pytest.mark.parametrize("kind", ["c", "x86"])
def test_nothing_needs_sse2(kind):
    d = staged(kind)
    r, _ok = report(d, REF[kind])
    isa = r["isa"]
    assert isa["sse2_unexpected"] == [], isa["sse2_unexpected"]
    assert isa["undecodable"] in (0, [], None) or not isa["undecodable"], isa["undecodable"]
    ref, _ = report(REF[kind], REF[kind])
    if kind == "c":
        assert isa["sse2_or_later"] == [], isa["sse2_or_later"]
    else:
        # the asm build's CPUID-guarded probe (cpuid.c TEST_SSE2), exactly as 094k
        strip = lambda hits: sorted(h.split(" ", 1)[0] + " " + h.rsplit(" ", 2)[-2] for h in hits)
        assert strip(isa["sse2_or_later"]) == strip(ref["isa"]["sse2_or_later"]), \
            (isa["sse2_or_later"], ref["isa"]["sse2_or_later"])
        assert len(isa["sse2_or_later"]) == 1 and isa["sse2_or_later"][0].startswith("_check_feature")


@pytest.mark.parametrize("kind", ["c", "x86"])
def test_the_switch_and_its_knobs_are_in_the_dll(kind):
    data = staged(kind).read_bytes()
    missing = [s for s in SWITCHES if s not in data]
    assert not missing, missing
    assert b"FX_GLIDE_SHADOWFIFO" not in REF[kind].read_bytes(), "094k already reads the switch?"


def test_the_record_names_the_pinned_commit_and_the_staged_files():
    rec = EV / "BUILT_FROM.txt"
    if not rec.exists():
        pytest.skip("no BUILT_FROM.txt - the build record is NOT checked")
    text = rec.read_text()
    assert f"commit {SHADOW}" in text, "the DLLs are not recorded as built from the commit the tests are pinned to"
    for kind in ("c", "x86"):
        dlls = sorted(EV.glob(f"glide3x_h5_094m_shadow_{kind}_*.dll"))
        if not dlls:
            pytest.skip(f"no staged 094m {kind} DLL - the build record is NOT checked")
        d = dlls[0]
        md5 = hashlib.md5(d.read_bytes()).hexdigest()
        assert f"{d.name} md5 {md5} bytes {d.stat().st_size}" in text, f"{d.name} is not in the record"


_OFF = {}


def _image_base(dll):
    p = subprocess.run([OBJDUMP, "-p", str(dll)], capture_output=True, text=True, check=True).stdout
    return int(re.search(r"^ImageBase\s+([0-9a-fA-F]+)", p, re.M).group(1), 16)


@pytest.fixture(scope="module")
def off_build(tmp_path_factory):
    """the pinned commit built with both switches off, once per kind for the module"""
    def get(kind):
        if kind not in _OFF:
            _OFF[kind] = _build_off(tmp_path_factory.mktemp(f"off_{kind}"), kind)
        return _OFF[kind]
    return get


def _build_off(tmp_path, kind, commit=SHADOW, defines=None):
    clone = clone_with(commit)
    if clone is None or clone_with(K094) is None or MINGW is None or OBJDUMP is None:
        pytest.skip("no clone with both pinned commits, or no mingw - the switched-off build was NOT checked")
    tree = fss.export_tree(clone, commit, tmp_path / "tree", OFF_PATHS)
    out = tmp_path / f"off_{kind}.dll"
    nasm = []
    if kind == "x86":
        n = shutil.which("nasm") or next(iter(sorted(ROOT.glob("voodoo-cleanroom/build/*/build/nasm-install/bin/nasm"))),
                                         None)
        if n is None:
            pytest.skip("no nasm - the switched-off asm build was NOT checked")
        nasm = [str(Path(n).parent)]
    # link at 094k's base: offdiff refuses two bases (a constant inside one range only reads as an address)
    env = dict(os.environ, IMAGE_BASE=hex(_image_base(REF[kind])))
    if defines is not None:
        env["OFF_DEFINES"] = defines
    r = subprocess.run(["bash", str(EV / "checks" / "build_off.sh"), str(tree), kind, str(out), *nasm],
                       capture_output=True, text=True, timeout=900, env=env)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    return clone, out


def _offdiff(clone, ref, dll, newer=SHADOW):
    return subprocess.run([sys.executable, "-B", str(EV / "checks" / "offdiff.py"), str(ref), str(dll), str(clone), K094,
                           newer], capture_output=True, text=True, timeout=600)


@pytest.mark.parametrize("kind", ["c", "x86"])
def test_switched_off_the_build_is_094ks_code(off_build, kind):
    if not REF[kind].exists():
        pytest.skip(f"no 094k {kind} DLL - the switched-off build was NOT compared")
    clone, out = off_build(kind)
    r = _offdiff(clone, REF[kind], out)
    assert r.returncode == 0 and "RESULT: OK" in r.stdout, r.stdout[-3000:] + r.stderr[-2000:]
    assert "functions: " in r.stdout and "of which a room check's __LINE__ that moved" in r.stdout


# ---- the checks catch what they exist for ---------------------------------------------------

def _section(dll, name):
    """(file offset, size) of section `name`"""
    h = subprocess.run([OBJDUMP, "-h", str(dll)], capture_output=True, text=True, check=True).stdout
    for line in h.splitlines():
        f = line.split()
        if len(f) >= 6 and f[1] == name:
            return int(f[5], 16), int(f[2], 16)
    raise AssertionError(f"no {name} in {dll}")


def _text_offset(dll, function):
    """the file offset of `function`'s first instruction"""
    h = subprocess.run([OBJDUMP, "-h", str(dll)], capture_output=True, text=True, check=True).stdout
    vma = foff = None
    for line in h.splitlines():
        f = line.split()
        if len(f) >= 6 and f[1] == ".text":
            vma, foff = int(f[3], 16), int(f[5], 16)
    d = subprocess.run([OBJDUMP, "-d", "--no-show-raw-insn", str(dll)], capture_output=True, text=True,
                       check=True).stdout
    for line in d.splitlines():
        if line.endswith(f" <{function}>:"):
            return int(line.split()[0], 16) - vma + foff
    raise AssertionError(f"{function} not found in {dll}")


def test_an_sse2_instruction_is_caught(tmp_path):
    d = staged("c")
    bad = tmp_path / "sse2.dll"
    data = bytearray(d.read_bytes())
    at = _text_offset(d, "__grShadowDrain")
    data[at:at + 4] = bytes.fromhex("660f57c0")             # xorpd %xmm0,%xmm0
    bad.write_bytes(bytes(data))
    r, ok = report(bad, REF["c"])
    assert not ok and any("__grShadowDrain" in h and "xorpd" in h for h in r["isa"]["sse2_unexpected"]), \
        r["isa"]["sse2_unexpected"]


def test_a_new_import_is_caught(tmp_path):
    d = staged("c")
    data = bytearray(d.read_bytes())
    # the hint/name entry in the import section: a 2-byte hint, then the NUL-terminated name
    lo, size = _section(d, ".idata")
    at = [i for i in range(lo, lo + size) if data.startswith(b"Sleep\0", i)
          and not (chr(data[i - 1]).isalnum() or data[i - 1] == ord("_"))]
    assert len(at) == 1, f"the import name to rename is found {len(at)} times in .idata"
    data[at[0]:at[0] + 5] = b"Slept"
    bad = tmp_path / "import.dll"
    bad.write_bytes(bytes(data))
    r, ok = report(bad, REF["c"])
    assert not ok and r["same_exports"]["imports_only_here"] == ["kernel32.dll!Slept"], r["same_exports"]
    assert r["xp_problems"], "XP SP3's kernel32 has no Slept"


@pytest.mark.parametrize("defines,only_here", [("-DGLIDE_FIFOSTAT=0", "__grShadowDrain"),
                                               ("-DGLIDE_SHADOWFIFO=0", "__grFifoStatOpen")])
def test_offdiff_catches_a_build_that_keeps_either_switch(tmp_path, defines, only_here):
    """the off proof must fail when the code differs: the same commit with ONE switch left on"""
    if not REF["c"].exists():
        pytest.skip("no 094k C DLL - offdiff's negative control was NOT run")
    clone, out = _build_off(tmp_path, "c", defines=defines)
    r = _offdiff(clone, REF["c"], out)
    assert r.returncode == 1 and "RESULT: DIFFERENT" in r.stdout, r.stdout[-2000:]
    assert "only in 094m" in r.stdout and only_here in r.stdout, r.stdout[-2000:]


def test_offdiff_catches_a_moved_number_that_is_no_line_shift(off_build, tmp_path):
    """a differing immediate passes only as the SAME room check's line in both commits: one off by one fails"""
    if not REF["c"].exists():
        pytest.skip("no 094k C DLL - offdiff's line check was NOT exercised")
    clone, out = off_build("c")
    d = subprocess.run([OBJDUMP, "-d", str(out)], capture_output=True, text=True, check=True).stdout
    body = d[d.index(" <__FifoFlush>:"):]
    body = body[:body.index("\n\n")]
    # the MakeRoom(0, __FILE__, __LINE__) call's line, `mov $imm32,%eax` = b8 <imm32>
    m = [ln for ln in body.splitlines() if "\tb8 " in ln and "mov    $0x" in ln and ",%eax" in ln]
    assert len(m) == 1, m
    raw = bytes.fromhex("".join(m[0].split("\t")[1].split()))
    data = bytearray(out.read_bytes())
    assert data.count(raw) == 1, "the instruction is not unique in the file"
    at = data.index(raw)
    line = int.from_bytes(raw[1:5], "little")
    data[at + 1:at + 5] = (line + 1).to_bytes(4, "little")
    bad = tmp_path / "offbyone.dll"
    bad.write_bytes(bytes(data))
    r = _offdiff(clone, REF["c"], bad)
    assert r.returncode == 1 and "NOT A LINE SHIFT: __FifoFlush" in r.stdout, r.stdout[-2000:]


def test_offdiff_refuses_two_image_bases(off_build, tmp_path):
    """fndiff reads a number inside the image as an address, so two bases could hide or invent a difference"""
    if not REF["c"].exists():
        pytest.skip("no 094k C DLL - offdiff's image-base refusal was NOT checked")
    clone, out = off_build("c")
    data = bytearray(out.read_bytes())
    pe = int.from_bytes(data[0x3c:0x40], "little")
    base_at = pe + 4 + 20 + 28                          # PE sig, COFF header, OptionalHeader.ImageBase
    assert int.from_bytes(data[base_at:base_at + 4], "little") == _image_base(REF["c"])
    data[base_at:base_at + 4] = (_image_base(REF["c"]) + 0x10000).to_bytes(4, "little")
    moved = tmp_path / "moved.dll"
    moved.write_bytes(bytes(data))
    r = _offdiff(clone, REF["c"], moved)
    assert r.returncode == 2 and "RESULT: REFUSED - the image bases differ" in r.stdout, r.stdout[-1500:]


# ---- P2 (094n): the BUILT DLLs of the P2 step --------------------------------------------------
EV2 = ROOT / "voodoo-cleanroom" / "vcr-kmd" / "evidence" / "perf_1224" / "glide094n_p2"
SWITCHES_P2 = SWITCHES + (b"FX_GLIDE_SHADOWFIFO_LEAD\0", b"FX_GLIDE_SHADOWFIFO_BW\0", b"QueryPerformanceCounter\0",
                          b"QueryPerformanceFrequency\0", b"bytes_trickle")


def staged_p2(kind):
    dlls = sorted(EV2.glob(f"glide3x_h5_094n_p2_{kind}_*.dll"))
    if not dlls or OBJDUMP is None:
        pytest.skip(f"no staged 094n {kind} DLL or no mingw objdump - the BUILT P2 {kind} DLL is NOT checked")
    assert len(dlls) == 1, dlls
    d = dlls[0]
    tag = d.stem.rsplit("_", 1)[1]
    assert hashlib.md5(d.read_bytes()).hexdigest().startswith(tag), f"{d.name}: md5 does not match its name"
    return d


@pytest.mark.parametrize("kind", ["c", "x86"])
def test_p2_loads_on_xp_and_exports_and_imports_what_094m_does(kind):
    d = staged_p2(kind)
    m = staged(kind)                       # 094m's: the P1 DLL the P2 build must match
    r, ok = report(d, m)
    assert ok, r
    assert not r["xp_problems"], r["xp_problems"]
    se = r["same_exports"]
    assert r["exports"] >= 390, r["exports"]
    for k in ("exports_only_here", "exports_only_in_ref", "ordinals_differ", "imports_only_here",
              "imports_only_in_ref"):
        assert se[k] == [], (k, se[k])
    assert set(r["imports"]) == {"advapi32.dll", "ddraw.dll", "gdi32.dll", "kernel32.dll", "msvcrt.dll",
                                 "user32.dll"}, r["imports"]


@pytest.mark.parametrize("kind", ["c", "x86"])
def test_p2_nothing_needs_sse2(kind):
    d = staged_p2(kind)
    r, _ok = report(d, REF[kind]) if REF[kind].exists() else report(d, d)
    isa = r["isa"]
    assert isa["sse2_unexpected"] == [], isa["sse2_unexpected"]
    if kind == "c":
        assert isa["sse2_or_later"] == [], isa["sse2_or_later"]
    else:
        assert len(isa["sse2_or_later"]) == 1 and isa["sse2_or_later"][0].startswith("_check_feature"), \
            isa["sse2_or_later"]


@pytest.mark.parametrize("kind", ["c", "x86"])
def test_p2_the_switch_and_its_knobs_are_in_the_dll(kind):
    data = staged_p2(kind).read_bytes()
    missing = [s for s in SWITCHES_P2 if s not in data]
    assert not missing, missing


def _rdtsc_functions(dll):
    dis = subprocess.run([OBJDUMP, "-d", "--no-show-raw-insn", str(dll)], capture_output=True, text=True,
                         check=True).stdout
    fn, where = None, set()
    for line in dis.splitlines():
        if line.endswith(">:"):
            fn = line.split("<", 1)[1][:-2]
        elif "\trdtsc" in line:
            where.add(fn)
    return where


def test_p2_rdtsc_is_in_the_shadow_only():
    """mode 1's clock: the functions that read the TSC in 094n and not in 094m (whose rdtsc is FIFOSTAT's,
    094l's, inlined into MakeRoom and grBufferSwap) are the shadow's own - never a packet writer"""
    n, m = _rdtsc_functions(staged_p2("c")), _rdtsc_functions(staged("c"))
    new = n - m
    assert new, "no new rdtsc in the P2 C DLL: mode 1 has no clock"
    bad = sorted(f for f in new if not re.search(r"(?i)shadow|h5sf|sfg", f or ""))
    assert not bad, f"rdtsc outside the shadow: {bad} (094n reads it in {sorted(n)}, 094m in {sorted(m)})"
    assert m <= n, f"094m's own TSC reads are gone: {sorted(m - n)}"


def test_p2_the_record_names_the_pinned_commit_and_the_staged_files():
    rec = EV2 / "BUILT_FROM.txt"
    assert rec.exists(), f"{rec} is missing"
    text = rec.read_text()
    assert f"commit {SHADOW_P2}" in text, "the P2 DLLs are not recorded as built from SHADOW_P2"
    for kind in ("c", "x86"):
        dlls = sorted(EV2.glob(f"glide3x_h5_094n_p2_{kind}_*.dll"))
        if not dlls:
            pytest.skip(f"no staged 094n {kind} DLL - the build record is NOT checked")
        d = dlls[0]
        md5 = hashlib.md5(d.read_bytes()).hexdigest()
        assert f"{d.name} md5 {md5} bytes {d.stat().st_size}" in text, f"{d.name} is not in the record"


@pytest.mark.parametrize("kind", ["c", "x86"])
def test_p2_switched_off_the_build_is_094ks_code(tmp_path, kind):
    if not REF[kind].exists():
        pytest.skip(f"no 094k {kind} DLL - the switched-off P2 build was NOT compared")
    clone, out = _build_off(tmp_path, kind, commit=SHADOW_P2)
    r = _offdiff(clone, REF[kind], out, newer=SHADOW_P2)
    assert r.returncode == 0 and "RESULT: OK" in r.stdout, r.stdout[-3000:] + r.stderr[-2000:]
