"""h5 Glide LFB-DSTALIGN (fork branch retro3dfx-asm-104fa84, 2026-12-16; README
16.1 H11; clean-room lane; NOT on silicon): the asm build's 32-bit LFB-write
row copies align their 8-byte stores to the frame buffer, as 3dfx's MSVC and
Watcom versions always did.

The defect (pre-existing in every GCC build of glfb.c, found by the second
review of the asm A/B): the GCC versions of MMX_DSTLINE4 and FPU_DSTLINE4 -
grLfbWriteRegion's 32 bpp row copy when SET_LFB_STRAIGHT && GL_X86, i.e. the
asm build only - tested `testl $1, %%edi` where the MSVC and Watcom versions
test `edi, 4`. A dword-aligned LFB pointer never has bit 0 set, so the
one-dword step that 8-aligns the destination never ran: a row starting at an
odd pixel had every movq / fistpq 4 mod 8, two bus writes each, on the V5's
LFB. The pixels were right. Our ICD never calls grLfbWriteRegion, so the A/B
does not reach it; any Glide 3 title that writes 32-bit LFB rows would, once
the asm build is the system Glide.

Pinned here:
  1. the source AS COMMITTED (git show, the fork clone that has the commit;
     SKIPPED loudly without one): at the A/B DLL's commit (BUILT_FROM) the
     GCC macros test `$4, %%edi` like MSVC/Watcom; at 7af6bd5 (the commit of
     44c63e2e, the second pass's A/B DLL) they tested `$1`; the fix changed those two
     immediates and nothing else in glfb.c (same line count, so no __LINE__
     moves and the C build's glfb.o stays byte-identical);
  2. the macros RUN (tests/native/harness/h5_lfb_dstline.c: the macro text
     from that commit, a 32-bit freestanding program, gcc -m32 + ld -m
     elf_i386): every row copied exactly - every width 0..33, every source
     byte offset, the destination at 0 and 4 mod 8, nothing outside the row
     written - and with EFLAGS.AC set (Linux runs ring 3 with CR0.AM, so a
     misaligned access raises #AC = SIGBUS) no misaligned access at all;
  3. the same harness on 7af6bd5's macros: exact, and #AC at the first row
     that starts at an odd pixel - the defect, caught (the mutation check, in
     the suite). A probe (a deliberately misaligned movq) proves the host
     enforces AC first; without it, or without a 32-bit build, SKIPPED loudly.
"""
import functools
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
CR = REPO / "voodoo-cleanroom"
MAIN_CR = Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom")
EVID = CR / "vcr-kmd" / "evidence" / "perf_1216" / "asmglide"
HARNESS = REPO / "tests" / "native" / "harness" / "h5_lfb_dstline.c"
BUILT_FROM = {ln.split()[0]: ln.split()[1] for ln in (EVID / "BUILT_FROM").read_text().splitlines()
              if ln.strip() and not ln.startswith("#")}
ASM_COMMIT = BUILT_FROM["glide3x_h5_x86.dll"]
BUGGY = "7af6bd5bfb6d6357658ff6b2427777e81cc7c356"        # the second-pass A/B DLL 44c63e2e: `testl $1`
CLONES = tuple(p / "build" / "retro3dfx-glide" for p in (CR, MAIN_CR))
GLFB = "glide3x/h5/glide3/src/glfb.c"


def _git(clone, *args):
    return subprocess.run(["git", "-C", str(clone), *args], capture_output=True, text=True)


@functools.lru_cache(maxsize=None)
def _clone_with(commit):
    for c in CLONES:
        if (c / ".git").exists() and _git(c, "cat-file", "-e", f"{commit}^{{commit}}").returncode == 0:
            return c
    return None


def glfb(commit):
    clone = _clone_with(commit)
    if clone is None:
        pytest.skip(f"no retro3dfx-glide clone has {commit[:7]} - the LFB-DSTALIGN checks were NOT run "
                    "(fetch fork branch retro3dfx-asm-104fa84 into voodoo-cleanroom/build/retro3dfx-glide)")
    r = _git(clone, "show", f"{commit}:{GLFB}")
    assert r.returncode == 0, r.stderr
    return r.stdout


def _block(lines, i):
    j = i
    while lines[j].endswith("\\"):
        j += 1
    return "\n".join(lines[i:j + 1])


def macro(text, name, nth=0):
    """the nth #define of name in glfb.c, continuation lines included (0 = the GCC one:
    glfb.c defines each macro for __GNUC__, then for __MSC__)"""
    lines = text.splitlines()
    return _block(lines, [k for k, ln in enumerate(lines) if re.match(rf"#define {name}\(", ln)][nth])


def watcom(text, name):
    """the __WATCOMC__ version: `#pragma aux name = \\` and its continuation lines"""
    lines = text.splitlines()
    return _block(lines, [k for k, ln in enumerate(lines) if re.match(rf"#pragma aux {name} =", ln)][0])


def gcc_header(text):
    """MMX_RESET, MMX_DSTLINE4 and FPU_DSTLINE4 exactly as glfb.c's __GNUC__ blocks define them"""
    out = []
    for name in ("MMX_RESET", "MMX_DSTLINE4", "FPU_DSTLINE4"):
        m = macro(text, name)
        assert "__asm __volatile (" in m, (name, m[:80])           # the GCC (AT&T) definition
        out.append(m)
    return "\n\n".join(out) + "\n"


def align_imm(m):
    """the immediate of the destination-alignment test (the first test of %edi)"""
    return int(re.search(r"testl\s+\$(\d+),\s*%%edi", m).group(1))


# --- 1. the source ----------------------------------------------------------
def test_the_gcc_lfb_write_copies_test_the_same_bit_as_msvc_and_watcom():
    new, old = glfb(ASM_COMMIT), glfb(BUGGY)
    for name in ("MMX_DSTLINE4", "FPU_DSTLINE4"):
        assert align_imm(macro(new, name)) == 4, name                         # the fix
        assert align_imm(macro(old, name)) == 1, name                         # the defect
        msvc, wat = macro(new, name, 1), watcom(new, name)
        assert re.search(r"__asm\s+test\s+edi,\s*4\b", msvc), name           # 3dfx's own reference
        assert re.search(r'"test\s+edi,\s*4"', wat), name
    # the 16-bit copies were always right (bit 1, then bit 2), and the source copies align esi
    for name in ("MMX_DSTLINE2", "FPU_DSTLINE2"):
        m = macro(new, name)
        assert re.findall(r"testl\s+\$(\d+),\s*%%edi", m) == ["2", "4"], name


def test_the_fix_moved_nothing_else_in_glfb_c():
    """two immediates, in place: no line added or removed (the C build's glfb.o, which
    never expands these macros, stays byte-identical - compare_commits.txt)"""
    new, old = glfb(ASM_COMMIT).splitlines(), glfb(BUGGY).splitlines()
    assert len(new) == len(old)
    diff = [(a, b) for a, b in zip(old, new) if a != b]
    assert len(diff) == 2, diff
    for a, b in diff:
        assert re.fullmatch(r"\s*testl\s+\$1, %%edi\s*\\n\\", a) and b == a.replace("$1,", "$4,"), (a, b)


# --- 2./3. the macros, run --------------------------------------------------
CFLAGS = ["-m32", "-std=gnu11", "-O1", "-ffreestanding", "-fno-builtin", "-fno-pie", "-fno-stack-protector",
          "-fno-asynchronous-unwind-tables", "-fno-tree-loop-distribute-patterns", "-mno-sse"]


class _NoBuild(Exception):
    pass


def _build_run(work, header, variant):
    work.mkdir(parents=True, exist_ok=True)
    (work / "h5_lfb_dstline_macros.h").write_text(header)
    obj, exe = work / f"v{variant}.o", work / f"v{variant}"
    r = subprocess.run(["gcc", *CFLAGS, f"-DVARIANT={variant}", "-I", str(work), "-c", str(HARNESS), "-o", str(obj)],
                       capture_output=True, text=True, timeout=600)
    if r.returncode:
        raise _NoBuild(f"gcc -m32 -c: {r.stderr.strip()[-400:]}")
    r = subprocess.run(["ld", "-m", "elf_i386", "-static", "-nostdlib", "-e", "_start", "-o", str(exe), str(obj)],
                       capture_output=True, text=True, timeout=600)
    if r.returncode:
        raise _NoBuild(f"ld -m elf_i386: {r.stderr.strip()[-400:]}")
    r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=600)
    return r.returncode, r.stdout


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    """the harness builds and runs here, and this host raises #AC on a misaligned movq"""
    if not (shutil.which("gcc") and shutil.which("ld")):
        pytest.skip("no gcc/ld - the LFB row copies were NOT run")
    work = tmp_path_factory.mktemp("lfb_probe")
    try:
        rc, out = _build_run(work, "", 3)
    except _NoBuild as e:
        pytest.skip(f"no 32-bit freestanding build here ({e}) - the LFB row copies were NOT run")
    except OSError as e:
        pytest.skip(f"a 32-bit program does not run here ({e}) - the LFB row copies were NOT run")
    if rc != 22:
        pytest.skip(f"EFLAGS.AC raises no #AC on this host (probe exit {rc}: {out.strip()}) - "
                    "the 8-byte alignment of the LFB row copies was NOT checked")
    return tmp_path_factory


@pytest.mark.parametrize("variant,name", [(1, "MMX_DSTLINE4"), (2, "FPU_DSTLINE4")])
def test_the_ab_dlls_lfb_row_copies_are_exact_and_8_aligned(harness, variant, name):
    rc, out = _build_run(harness.mktemp(f"new{variant}"), gcc_header(glfb(ASM_COMMIT)), variant)
    assert rc == 0 and out.strip() == "ok", (name, rc, out)


@pytest.mark.parametrize("variant,name,ac", [(1, "MMX_DSTLINE4", 20), (2, "FPU_DSTLINE4", 21)])
def test_the_harness_catches_the_old_copies_misaligned_stores(harness, variant, name, ac):
    """7af6bd5's macros: every copy exact (the defect never showed in a picture), and
    #AC at the first row that starts at an odd pixel - the narrowest one the 8-byte
    loop runs for, two pixels"""
    rc, out = _build_run(harness.mktemp(f"old{variant}"), gcc_header(glfb(BUGGY)), variant)
    assert rc == ac, (name, rc, out)
    assert f"misaligned access in {name} src+4 dst+4 width 2" in out, out
