"""The ICD submits triangles in batches, not one Glide call per triangle (fork voidsstr/retro3dfx-gl
3a4e790, ICD 0.1.3, 2026-07-16; clean-room lane, CHANGELOG 0.1.3).

Before 0.1.3, fxtris.c's fx_render_vb_triangles looped `grDrawTriangle(fxVB + (j-2), ...)`, one
call across the DLL boundary per triangle, and the indexed GL_TRIANGLES path did the same. 0.1.3:

* fx_render_vb_triangles makes ONE grDrawVertexArrayContiguous(GR_TRIANGLES, j, fxVB + start,
  sizeof(GrVertex)) for the buffer's whole triangles, j = (count - start) / 3 * 3, and is the
  GL_TRIANGLES entry of fx_render_tab_verts;
* fx_render_triangles_elts_batched gathers the indexed vertices into chunks of FX_ELT_CHUNK = 768
  pointers (a multiple of 3, so no triangle is split) and submits each with grDrawVertexArray;
  fxDDInitTriFuncs installs it as fx_render_tab_elts[GL_TRIANGLES]. That is the only assignment
  to the entry in fxtris.c, so any other one - a later one that puts the per-triangle
  fx_render_triangles_elts back, say - is reported too.

Measured +0.9 % in Quake III at 640x480 on the Voodoo 3 (57.6 -> 58.1, tuned environment): retail
glide3x loops per triangle internally, so only the call boundary was saved. At 0.1.104 the chunk
loop also has a strip-runs branch (RETROGL_STRIPS) and a CPU-cull branch; each still submits
through grDrawVertexArray.

Read at the deployed ICD (0.1.100, fork master 0faa1de: .124's system ICD since 2026-12-20,
README 1 and 15.1) and at fork_source_support.PENDING_ICD_PIN_REF (0.1.104, passed its gate, not
deployed) from any fork clone under voodoo-cleanroom/build/ that holds them (git show only);
SKIPS loudly when none does. test_the_check_fails_before_the_fix runs it on 3a4e790's parent.
"""
import functools
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fork_source_support as fss  # noqa: E402
from fork_source_support import strip_comments  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CR = ROOT / "voodoo-cleanroom"
FXTRIS = "src/mesa/drivers/glide/fxtris.c"

DEPLOYED = "0faa1ded009f91e42be8eecc34b59b5fd969ff3f"   # ICD 0.1.100, .124's system ICD
PINS = {"0.1.100-deployed": DEPLOYED, "0.1.104-pending": fss.PENDING_ICD_PIN_REF}
FIX = "3a4e79058a03e6b78b0c5025ec70e55358252e00"         # 0.1.3
FIX_PARENT = "1bfd21979e00651b5fbd9a9954fc91e32ee1ccfd"
GL_TRIANGLES = 4                                         # the GL enum: the table's index


def _block(text, brace):
    """text[brace:] up to the brace matching text[brace] (a '{'); string literals skipped."""
    depth, k, n = 0, brace, len(text)
    while k < n:
        ch = text[k]
        if ch in "\"'":
            k += 1
            while k < n and text[k] != ch:
                k += 2 if text[k] == "\\" else 1
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[brace:k + 1]
        k += 1
    return None


def _after(text, pattern, flags=0):
    """The braced block that opens at the end of `pattern`'s first match; None without one."""
    m = re.search(pattern + r"\s*\{", text, flags)
    return _block(text, m.end() - 1) if m else None


def _blank_strings(text):
    """String and character literals blanked to spaces (offsets kept): code is counted, text is not."""
    out, i, n = list(text), 0, len(text)
    while i < n:
        if text[i] in "\"'":
            q, j = text[i], i + 1
            while j < n and text[j] != q:
                j += 2 if text[j] == "\\" else 1
            for k in range(i + 1, min(j, n)):
                if out[k] != "\n":
                    out[k] = " "
            i = j + 1
        else:
            i += 1
    return "".join(out)


def check_batching(fxtris):
    """0.1.3's invariant; the problems found, [] when there are none."""
    t = strip_comments(fxtris)
    probs = []
    vb = _after(t, r"\bstatic\s+void\s+fx_render_vb_triangles\s*\([^)]*\)")
    if vb is None:
        probs.append("no fx_render_vb_triangles()")
    else:
        if re.search(r"\bgrDrawTriangle\s*\(", vb):
            probs.append("fx_render_vb_triangles makes one grDrawTriangle call per triangle (pre-0.1.3)")
        if re.search(r"\b(for|while)\s*\(", vb):
            probs.append("fx_render_vb_triangles loops: the buffer is not submitted in one call")
        if not re.search(r"\bj\s*=\s*\(\s*count\s*-\s*start\s*\)\s*/\s*3\s*\*\s*3\s*;", vb):
            probs.append("fx_render_vb_triangles does not cut the buffer to whole triangles")
        calls = re.findall(r"\bgrDrawVertexArrayContiguous\s*\(\s*GR_TRIANGLES\s*,\s*j\s*,\s*fxVB\s*\+\s*start\s*,"
                           r"\s*sizeof\s*\(\s*GrVertex\s*\)\s*\)", vb)
        if len(calls) != 1:
            probs.append(f"fx_render_vb_triangles makes {len(calls)} grDrawVertexArrayContiguous("
                         "GR_TRIANGLES, j, fxVB + start, ...) calls, want 1")
    tab = re.search(r"\bfx_render_tab_verts\s*\[[^\]]*\]\s*\)\s*\([^)]*\)\s*=\s*\{([^}]*)\}", t)
    names = re.findall(r"\w+", tab.group(1)) if tab else []
    if len(names) <= GL_TRIANGLES or names[GL_TRIANGLES] != "fx_render_vb_triangles":
        probs.append("fx_render_tab_verts[GL_TRIANGLES] is not fx_render_vb_triangles")
    chunk = re.search(r"#\s*define\s+FX_ELT_CHUNK\s+(\d+)\b", t)
    if chunk is None:
        probs.append("no FX_ELT_CHUNK: the indexed path has no chunked submission (pre-0.1.3)")
    elif int(chunk.group(1)) != 768:
        probs.append(f"FX_ELT_CHUNK is {chunk.group(1)}, want 768")
    el = _after(t, r"\bstatic\s+void\s+fx_render_triangles_elts_batched\s*\([^)]*\)")
    if el is None:
        probs.append("no fx_render_triangles_elts_batched(): indexed triangles go one call each (pre-0.1.3)")
    else:
        if re.search(r"\bgrDrawTriangle\s*\(", el):
            probs.append("fx_render_triangles_elts_batched makes a grDrawTriangle call per triangle")
        if not re.search(r"\bstatic\s+void\s*\*\s*ptrs\s*\[\s*FX_ELT_CHUNK\s*\]\s*;", el):
            probs.append("the chunk's pointer array is not FX_ELT_CHUNK long")
        if not re.search(r"\bend\s*=\s*start\s*\+\s*\(\s*count\s*-\s*start\s*\)\s*/\s*3\s*\*\s*3\s*;", el):
            probs.append("the indexed path does not cut the range to whole triangles")
        if not re.search(r"\bn\s*=\s*\(\s*end\s*-\s*j\s*>\s*FX_ELT_CHUNK\s*\)\s*\?\s*FX_ELT_CHUNK\s*:\s*"
                         r"\(\s*end\s*-\s*j\s*\)\s*;", el):
            probs.append("a chunk is not min(FX_ELT_CHUNK, what is left)")
        if not re.search(r"\bgrDrawVertexArray\s*\(\s*GR_TRIANGLES\s*,\s*n\s*,\s*ptrs\s*\)\s*;", el):
            probs.append("no chunk is submitted whole with grDrawVertexArray(GR_TRIANGLES, n, ptrs)")
    init = _after(t, r"\bvoid\s+fxDDInitTriFuncs\s*\(\s*GLcontext\s*\*\s*ctx\s*\)")
    if init is None or not re.search(r"\bfx_render_tab_elts\s*\[\s*GL_TRIANGLES\s*\]\s*=\s*"
                                     r"fx_render_triangles_elts_batched\s*;", init):
        probs.append("fxDDInitTriFuncs does not install fx_render_triangles_elts_batched for GL_TRIANGLES")
    elts = re.compile(r"\bfx_render_tab_elts\s*\[\s*(?:GL_TRIANGLES|0*4)\s*\]\s*=(?!=)([^;]*);")
    sets = [" ".join(m.group(1).split()) for m in elts.finditer(_blank_strings(t))]
    if sets and sets != ["fx_render_triangles_elts_batched"]:
        probs.append("GL_TRIANGLES elts entry is overwritten after the batched install: fxtris.c sets "
                     f"fx_render_tab_elts[GL_TRIANGLES] to {', '.join(sets)}, want only "
                     "fx_render_triangles_elts_batched")
    return probs


def _clones():
    out, seen = [], set()
    for cr in (CR, fss.MAIN_CR):
        b = cr / "build"
        if b.is_dir():
            for c in sorted(b.iterdir()):
                if (c / ".git").exists() and c.resolve() not in seen:
                    seen.add(c.resolve())
                    out.append(c)
    return out


@functools.lru_cache(maxsize=None)
def _clone_with(*refs):
    return next((c for c in _clones() if all(fss.has_ref(c, r) for r in refs)), None)


def _need(*refs):
    if not all(refs):
        pytest.skip("fork_source_support.PENDING_ICD_PIN_REF names no pending ICD - nothing to check there")
    c = _clone_with(*refs)
    if c is None:
        pytest.skip(f"no retro3dfx-gl clone under {CR / 'build'} or {fss.MAIN_CR / 'build'} holds "
                    f"{', '.join(refs)} - the ICD's batched triangle submission was NOT checked there")
    return c


@pytest.mark.parametrize("pin", sorted(PINS))
def test_triangles_are_submitted_in_batches(pin):
    ref = PINS[pin]
    c = _need(ref, FIX)
    assert fss.is_ancestor(c, FIX, ref), f"0.1.3 ({FIX[:7]}) is not in {pin} {ref}"
    problems = check_batching(fss.show(c, ref, FXTRIS))
    assert problems == [], f"{pin} {ref}: {problems}"


def test_the_check_fails_before_the_fix():
    """1bfd219 (3a4e790's parent) loops grDrawTriangle in both paths: the check must say so; the
    fix commit itself must pass."""
    c = _need(FIX_PARENT, FIX)
    before = check_batching(fss.show(c, FIX_PARENT, FXTRIS))
    assert any("one grDrawTriangle call per triangle (pre-0.1.3)" in p for p in before), before
    assert any("no fx_render_triangles_elts_batched()" in p for p in before), before
    assert check_batching(fss.show(c, FIX, FXTRIS)) == []
