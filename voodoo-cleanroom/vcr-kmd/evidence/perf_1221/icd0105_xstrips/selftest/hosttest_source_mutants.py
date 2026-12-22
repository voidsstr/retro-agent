#!/usr/bin/env python3
"""Mutation check for tests/python/test_icd_xstrips_source.py, entirely in scratch: a copy of the test
and of fork_source_support.py under <scratch>/tree/tests/python, the pin under tree/tests/native, and a
conftest.py that rewrites ONE file's text as fss.show returns it for the branch (the fork and its git
objects are never touched; files_containing still greps the real objects). A mutant is KILLED when
pytest returns non-zero. Part of run_selftest.sh: writes only in a temp dir; exit 0 = the control
passes and every mutant is killed.

    hosttest_source_mutants.py [repo]        (default: this checkout)"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

REPO = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[6]
SCR = Path(tempfile.mkdtemp(prefix="xs-source-mutants-"))
T = SCR / "tree"
CONF = '''
import os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fork_source_support as fss
_show = fss.show
def _mut(root, ref, path):
    text = _show(root, ref, path)
    import json
    for p, old, new in json.loads(os.environ.get("MUT_JSON", "[]")):
        if path.endswith(p) and "xstrips" in ref:
            assert text.count(old) == 1, (p, old, text.count(old))
            text = text.replace(old, new)
    return text
fss.show = _mut
_fc = fss.files_containing
def _fc_mut(root, ref, needle, paths):
    hits = set(_fc(root, ref, needle, paths))
    import json
    if "xstrips" in ref:
        for p, old, new in json.loads(os.environ.get("MUT_JSON", "[]")):
            full = "src/mesa/drivers/" + p
            text = _mut(root, ref, full)
            if needle in text:
                hits.add(full)
            else:
                hits.discard(full)
    return sorted(hits)
fss.files_containing = _fc_mut
'''
MUTANTS = [
    ("P0 none (control: must PASS)", None, None, None, False),
    ("P1 the pin differs by one byte", "PIN", "#define FXSTRIP_YTIE      0.125f", "#define FXSTRIP_YTIE      0.126f", False),
    ("P2 DOOM 3 = only the image name", "glide/fxsetup.c", "fxstrip_d3 = fxem_scope || fxem_exe_d3;", "fxstrip_d3 = fxem_exe_d3;", False),
    ("P3 a fan run sent as a strip", "glide/fxtris.c", "grDrawVertexArray(GR_TRIANGLE_FAN, c, ptrs);", "grDrawVertexArray(GR_TRIANGLE_STRIP, c, ptrs);", False),
    ("P4 the block runs with RETROGL_CULL on", "glide/fxtris.c", "if (fxstrip_min && cm == FXCULL_DISABLE) {", "if (fxstrip_min) {", False),
    ("P5 selection: DOOM 3 not forced off (pin too)", "glide/fxstrip.h", "   if (in_doom3) {\n      sel = FXSTRIP_SEL_OFF;", "   if (0) {\n      sel = FXSTRIP_SEL_OFF;", True),
    ("P6 DOOM 3 state outside the scope", "glide/fxdd.c", "   if (!fxem_scope)\n      return FXD3S_NONE;", "   if (0)\n      return FXD3S_NONE;", False),
    ("P7 the exact builder gets the wrong stride", "glide/fxtris.c", "(int) (sizeof(GrVertex) / sizeof(float)),", "(int) (sizeof(GrVertex) / sizeof(int) + 1),", False),
    ("P8 a capability marker changed", "glide/fxcaps.h", "RETROGL_DEFAULT:RETROGL_STRIPS=0", "RETROGL_DEFAULT:RETROGL_STRIPS=2", False),
    ("P9 the totals lose the area cuts", "glide/fxapi.c", "fxstrip_lists, fxstrip_xties, fxstrip_xareas, fxstrip_xculls);",
     "fxstrip_lists, fxstrip_xties, 0UL, fxstrip_xculls);", False),
    ("P10 0.1.102's builder changed (pin too)", "glide/fxstrip.h", "      if (best >= min_len) {", "      if (best > min_len) {", True),
    ("P11 strips selected before the scope is known", "glide/fxsetup.c",
     [("   fxstrip_d3 = fxem_scope || fxem_exe_d3;\n   fxstrip_sel = fxstrip_select(getenv(\"RETROGL_STRIPS\"), fxstrip_d3,\n"
       "                                &fxstrip_min, &fxstrip_known);\n", ""),
      ("   fxem_exe_d3 = fxem_exe_is_doom3(fxwgl_exe_path());\n",
       "   fxstrip_d3 = fxem_scope || fxem_exe_d3;\n   fxstrip_sel = fxstrip_select(getenv(\"RETROGL_STRIPS\"), fxstrip_d3,\n"
       "                                &fxstrip_min, &fxstrip_known);\n   fxem_exe_d3 = fxem_exe_is_doom3(fxwgl_exe_path());\n")], None, False),
    # [xstrips2] the cull rule
    ("P12 the exact builder is told no cull mode", "glide/fxtris.c", "(int) fxMesa->cullMode, FX_ELT_CHUNK, sidx,",
     "FXSTRIP_CULL_DISABLE, FX_ELT_CHUNK, sidx,", False),
    ("P13 the totals lose the cull cuts", "glide/fxapi.c", "fxstrip_lists, fxstrip_xties, fxstrip_xareas, fxstrip_xculls);",
     "fxstrip_lists, fxstrip_xties, fxstrip_xareas, 0UL);", False),
    ("P14 FXSTRIP_CULL_* not Glide's values (pin too)", "glide/fxstrip.h", "#define FXSTRIP_CULL_POSITIVE 2",
     "#define FXSTRIP_CULL_POSITIVE 3", True),
    ("P15 the cull mode read a third time in the renderer", "glide/fxtris.c",
     "   int cm;\n   (void) flags;", "   int cm = (int) fxMesa->cullMode;\n   (void) flags;", False),
    ("P16 fxSetupCull stops keeping cullMode with grCullMode", "glide/fxsetup.c",
     "      fxMesa->cullMode = mode;\n      grCullMode(mode);", "      grCullMode(mode);", False),
    ("P17 fxstrip_culled's sign inverted (pin too)", "glide/fxstrip.h",
     "return (cull == FXSTRIP_CULL_NEGATIVE && s < 0) || (cull == FXSTRIP_CULL_POSITIVE && s > 0);",
     "return (cull == FXSTRIP_CULL_NEGATIVE && s > 0) || (cull == FXSTRIP_CULL_POSITIVE && s < 0);", True),
    ("P18 the cull counter not declared", "glide/fxdrv.h",
     "fxstrip_xareas, fxstrip_xculls;", "fxstrip_xareas;", False),
    # [xstrips3] the last whole frame
    ("P19 the swap no longer marks the frame", "glide/fxapi.c",
     "   if (fxstrip_min)\n      fxstrip_frame_mark();\n", "", False),
    ("P20 the mark runs with strips off", "glide/fxapi.c",
     "   if (fxstrip_min)\n      fxstrip_frame_mark();\n", "   fxstrip_frame_mark();\n", False),
    ("P21 the mark runs twice a swap", "glide/fxapi.c",
     "   if (fxstrip_min)\n      fxstrip_frame_mark();\n",
     "   if (fxstrip_min)\n      fxstrip_frame_mark();\n   if (fxstrip_min)\n      fxstrip_frame_mark();\n", False),
    ("P22 a frame's fans are the process's", "glide/fxapi.c",
     "fxstrip_frame.fanned = now.fanned - fxstrip_atswap.fanned;", "fxstrip_frame.fanned = now.fanned;", False),
    ("P23 the fan count read from the wrong counter", "glide/fxapi.c",
     "now.fans = fxstrip_fans;", "now.fans = fxstrip_fanned;", False),
    ("P24 the last swap's counts replaced before the frame is taken", "glide/fxapi.c",
     [("   fxstrip_atswap = now;\n", ""),
      ("   fxstrip_frame.tris = now.tris - fxstrip_atswap.tris;\n",
       "   fxstrip_atswap = now;\n   fxstrip_frame.tris = now.tris - fxstrip_atswap.tris;\n")], None, False),
    ("P25 the swaps not counted", "glide/fxapi.c", "   fxstrip_swaps++;\n", "", False),
    ("P26 the line's arguments swapped", "glide/fxapi.c",
     "fxstrip_swaps, fxstrip_frame.fanned,\n              fxstrip_frame.tris,",
     "fxstrip_swaps, fxstrip_frame.tris,\n              fxstrip_frame.fanned,", False),
    ("P27 the line's words changed", "glide/fxapi.c", '"strip last frame: swap %lu sent %lu of %lu',
     '"strip last frame: swap %lu sent %lu out of %lu', False),
    ("P28 the line printed with strips off", "glide/fxapi.c",
     "   if (fxstrip_min)   /* [retro3dfx 0.1.105 candidate] the last whole frame",
     "   if (1)   /* [retro3dfx 0.1.105 candidate] the last whole frame", False),
    ("P29 another file swaps buffers", "glide/fxwgl.c",
     "   if (ctx && WindowFromDC(hdc) == hWND) {\n      fxMesaSwapBuffers();",
     "   if (ctx && WindowFromDC(hdc) == hWND) {\n      grBufferSwap(1);", False),
    ("P30 fxapi.c swaps outside fxMesaSwapBuffers", "glide/fxapi.c",
     "   glbProcessExiting = 1;\n", "   glbProcessExiting = 1;\n   grBufferSwap(0);\n", False),
    ("P31 the line dropped", "glide/fxapi.c",
     '   if (fxstrip_min)   /* [retro3dfx 0.1.105 candidate] the last whole frame (fxstrip_frame_mark) */\n'
     '      rgl_log("strip last frame:', '   if (0)\n      rgl_log("strip last frame:', False),
]
pin_text = (REPO / "tests/native/fxstrip_exact_pin.h").read_text(encoding="latin-1")
results, killed = [], 0
for name, path, old, new, pin_too in MUTANTS:
    if T.exists():
        shutil.rmtree(T)
    (T / "tests/python").mkdir(parents=True)
    (T / "tests/native").mkdir(parents=True)
    shutil.copy(REPO / "tests/python/test_icd_xstrips_source.py", T / "tests/python/")
    shutil.copy(REPO / "tests/python/fork_source_support.py", T / "tests/python/")
    (T / "tests/python/conftest.py").write_text(CONF)
    pin = pin_text
    env = dict(os.environ)
    import json
    env.pop("MUT_JSON", None)
    edits = old if isinstance(old, list) else ([(old, new)] if old is not None else [])
    if path == "PIN" or pin_too:
        for o, n in edits:
            assert pin.count(o) == 1, (name, pin.count(o))
            pin = pin.replace(o, n)
    if path and path != "PIN":
        env["MUT_JSON"] = json.dumps([[path, o, n] for o, n in edits])
    (T / "tests/native/fxstrip_exact_pin.h").write_text(pin, encoding="latin-1")
    r = subprocess.run([sys.executable, "-m", "pytest", str(T / "tests/python/test_icd_xstrips_source.py"),
                        "-p", "no:cacheprovider", "-q", "-x", "--no-header"], capture_output=True, text=True,
                       env=env, cwd=str(T))
    last = [l for l in r.stdout.splitlines() if l.strip()][-1:] or ["?"]
    failed = [l.split("::")[-1].split(" ")[0] for l in r.stdout.splitlines() if l.startswith("FAILED")]
    if name.startswith("P0"):
        results.append((name, f"rc={r.returncode} {last[0]}"))
        continue
    if r.returncode != 0:
        killed += 1
    results.append((name, f"{'KILLED' if r.returncode else 'SURVIVED'} rc={r.returncode} {last[0]} {failed[:1]}"))
for n, res in results:
    print(f"{n}: {res}")
shutil.rmtree(SCR, ignore_errors=True)
control_ok = results and results[0][1].startswith("rc=0")
print(f"== {killed} of {len(MUTANTS) - 1} mutants killed ==" + ("" if control_ok else "  !!! the control failed"))
sys.exit(0 if control_ok and killed == len(MUTANTS) - 1 else 1)
