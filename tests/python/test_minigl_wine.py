"""mglsmoke, q2wine and q2pkt: mglx under Wine (WP9 and WP8 step C of
voodoo-cleanroom/docs/v2-minigl-plan.md, voodoo-cleanroom/minigl/wine/, 2026-12-22).

mglsmoke.exe loads mglx.dll over g2rec's FAKE glide2x.dll (it logs every Glide call and answers
it itself), draws Quake II's frame shapes with the GL calls Quake II's renderer makes, and then
reads both logs back: the clear rule, the lightmap update order, every vertex Glide got, the
state each draw ran under, and that no STUB or UNSUPPORTED line appears but the four it causes
on purpose. Its modes pkt, pktc and pktv draw step C's shapes (packets split at 15, an odd
strip restart, a fan, independent triangles, a clipped triangle in the middle of a batch, an LFB
lock between draws) over the fake's transport, its colour PACKED (G2REC_XPORT_PACKED=1, where
the scene is an x87 body's 7-word layout), with each emitter and the validator, and their
packet streams must be identical; pktu draws them over the fake's default UNPACKED colour (the
shipping fork's form: 10 words, the C body). run.sh builds all three and runs mglsmoke's seven
modes in
docker image retro-wine-gl:bookworm; q2wine.sh plays Quake II's demo1 as a timedemo over mglx
the same way, twice; q2pkt.sh plays it four times - step B, step C, step C with the C emitter,
step C validated - and compares step B's triangles with step C's (voodoo2/tools/pktdiff.py).

What must hold, with no Wine (these always run):
- the scripts keep everything inside the container: --network none, --rm, --init, --user, Xvfb
  on the container's own display (never the host's :23), no fleet address or VM port, no kill
  by process name, and an output folder that git ignores. q2wine.sh never copies 3dfxgl.dll;
- mglsmoke.c is MIT, includes nothing but the Windows/C headers and mglx's own mgl_glide.h,
  and builds with mingw with no warning. It imports neither OPENGL32 nor GLIDE2X (it loads mglx
  by name, as Quake II does);
- its GL constants equal mingw's GL/gl.h and GL/glext.h (SGIS_multitexture's two are pinned),
  and every function it calls takes the stack bytes exports.txt gives that name (a float where
  a double belongs would corrupt the stack, under Wine and on the box alike). Every name it
  draws with is implemented, and the two it calls as stubs (glIsEnabled, glGenLists) are stubs:
  if one stops being a stub, the alarm checks must change with it;
- exports.txt holds the 374 rows / 368 exported names mglsmoke checks at run time.

Opt-in, because each needs docker and takes minutes:
- MGLX_WINE=1: run.sh in a fresh folder; main exits 0 with RESULT pass=N fail=0 and every
  named check present for each of the three load cycles, strict exits 3, strictcheck exits 0.
  MGLX_DLL=<path> tests that DLL instead of building one from the tree.
- MGLX_Q2WINE=1: q2wine.sh (copies the staged Quake II tree, about 200 MB, from
  /mnt/retro-share or Q2DIR, and plays demo1 twice under MGLX_STRICT=1).
- MGLX_Q2PKT=1: q2pkt.sh (the same tree; four runs, about 1 GB of logs in
  minigl/out/q2pkt-test, which git ignores; it needs the fork checkout with the packet oracle,
  voodoo-cleanroom/build/v2fork-xport2, or PKTREF_SEQ). Two verdicts: the runs' health and the
  step C packet streams (asm emitter = C emitter = validated) over every timedemo frame must
  pass; step B's triangles against step C's are SAME, or this test XFAILS LOUDLY when the only
  regions that differ are clipped polygons that are not convex on screen (the open decision
  recorded in minigl/CHANGELOG.md) and FAILS on any other difference.
All SKIP LOUDLY otherwise.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MGL = ROOT / "voodoo-cleanroom" / "minigl"
WINE = MGL / "wine"
SMOKE = WINE / "mglsmoke.c"
RUN_SH = WINE / "run.sh"
Q2WINE_SH = WINE / "q2wine.sh"
Q2PKT_SH = WINE / "q2pkt.sh"
EXPORTS = MGL / "exports.txt"
MINGW_GCC = "i686-w64-mingw32-gcc"
MINGW_OBJDUMP = "i686-w64-mingw32-objdump"
MINGW_GL = Path("/usr/share/mingw-w64/include/GL")
WINE_IMAGE = "retro-wine-gl:bookworm"
Q2DIR = Path(os.environ.get("Q2DIR", "/mnt/retro-share/Files/Games-Library/Quake2Win9x"))
SMOKE_CFLAGS = ["-std=gnu99", "-O1", "-Wall", "-Wextra", "-Wno-unused-parameter",
                "-Wno-missing-field-initializers"]


def exports():
    """exports.txt as mglsmoke reads it: {name: (ordinal or None, pop, owner)}"""
    rows = {}
    for line in EXPORTS.read_text().splitlines():
        if line.startswith("#") or not line.split():
            continue
        ordinal, decorated, owner = line.split()[:3]
        name, pop = decorated.split("@")
        rows[name] = (None if ordinal == "-" else int(ordinal), int(pop), owner)
    return rows


def smoke_src():
    return SMOKE.read_text()


# ---------------------------------------------------------------------------------------------
# the scripts

@pytest.mark.parametrize("script", [RUN_SH, Q2WINE_SH, Q2PKT_SH], ids=["run.sh", "q2wine.sh", "q2pkt.sh"])
def test_the_scripts_keep_everything_inside_the_container(script):
    s = script.read_text()
    assert s.startswith("#!/usr/bin/env bash\n# SPDX-License-Identifier: MIT\n")
    assert "set -euo pipefail" in s
    run = re.findall(r"docker run ([^\n]*(?:\\\n[^\n]*)*)", s)
    assert len(run) == 1, "one docker run, which this test reads"
    for flag in ("--rm", "--init", "--network none", '--user "$(id -u):$(id -g)"', '--name "$NAME"'):
        assert flag in run[0], flag
    # the only removal of a container is the one it named itself
    assert re.findall(r"docker rm[^\n]*", s) == ['docker rm -f "$NAME" >/dev/null 2>&1 || true   '
                                                 '# ours, by the name we gave it']
    # Xvfb on the container's own display, started inside the container script
    assert "Xvfb :7 -screen 0 1024x768x24 -nolisten tcp" in s and "DISPLAY=:7" in s
    assert ":23" not in s
    for bad in ("pkill", "killall", "pgrep", "192.168.", "19898", "19930", "19931", "19940"):
        assert bad not in s, bad
    # the default output folder is under minigl/out/, which git ignores
    assert re.search(r'OUT="\$\(mkdir -p "\$\{1:-\$MGL/out/\w+\}"', s)
    assert "out/" in (ROOT / "voodoo-cleanroom" / ".gitignore").read_text().split()


@pytest.mark.parametrize("script", [Q2WINE_SH, Q2PKT_SH], ids=["q2wine.sh", "q2pkt.sh"])
def test_q2wine_never_copies_3dfx_minigl(script):
    s = script.read_text()
    copies = [ln for ln in s.splitlines() if re.match(r"\s*(\[.*\] && )?cp ", ln)]
    assert copies and not any("3dfxgl" in ln for ln in copies)
    assert 'never run 3dfx\'s MiniGL here' in s          # it refuses a tree that holds one
    # Quake II's minidriver path, the strict switch, and nothing that needs the network or sound
    for arg in ("+set gl_driver mglx", "+set vid_ref gl", "+set s_initsound 0", "+set cd_nocd 1",
                "MGLX_STRICT=1", "demomap demo1.dm2", 'set nextserver "quit"'):
        assert arg in s, arg


# q2wine.sh's comparison of its two runs (norm()), run on a made-up g2rec log
Q2LOG = """# g2rec 1 session=1 pid={pid} tick={tick} qpf=0000000000989680
@swap 1 interval=1 tick={tick} qpc={qpc} qpcx={qpc} cw=007f calls=9
grTexDownloadMipMapLevelPartial 1 a:8000 1 1 3 10 0x3 p:{p1} 0 127
.md5 {static} n=32768 lod=1 128x128x2 rows=0-127
grTexDownloadMipMapLevelPartial 1 a:28000 1 1 3 10 0x3 p:{p2} 0 127
.md5 {dyn1} n=32768 lod=1 128x128x2 rows=0-127
grTexDownloadMipMapLevelPartial 1 a:28000 1 1 3 10 0x3 p:{p2} 0 14
.md5 {dyn2} n=3840 lod=1 128x128x2 rows=0-14
grTexDownloadMipMapLevelPartial 0 a:ff2a8 5 1 2 5 0x3 p:{p3} 0 3
.md5 {pal} n=32 lod=5 8x4x1 rows=0-3
grSstWinOpen h:{h} 7 0 0 0 2 1
@xport get abi=1 -> p:{p4}
@xport layout serial=3 paramIndex=0x2f paramMask=0x1000bc00 cullStripHdr=0x1200bc03 vertexBytes=28
grDrawTriangle v v v
.v {v0} 4384d63a 0 432c7ae1 43023d71 42451eb8 477de33d 437f0000 3b16cfa0 3eb4a8b7 3e3bef0a
.v 43a51f23 4385b702 0 431ad70b 42e9d70b 4230f5c3 477de3f1 437f0000 3b16a283 3eb14f4b 3e2c43b1
.v 43a58d95 4385146b 0 4340147c 43110a3e 425b851f 477de668 437f0000 3b1604ed 3eb1a080 3e37dea7
@pkt3 hdr=0x1200bccb cmd=tris k=3 words=7 pmask=0x1000bc00 pc=1 fan=0 cull=0 neg=0 nopp=1
@pv {w0} 43a14000 ff8080ff 46ffff00 3f800000 3e800000 3e800000
@pv 43a20000 43a14000 ff8080ff 46ffff00 3f800000 3e900000 3e800000
@pv 43a20000 43a24000 ff8080ff 46ffff00 3f800000 3e900000 3e900000
grBufferSwap 1
@xport end at=grGlideShutdown gets=1 packets=1 vertices={nv} words=22 makeroom=0 wraps=0 forget=0 hash={hash} alarms=0
@end at=grGlideShutdown frame=2 calls=9 lines=20 capped=0 popbad=0
@count grDrawTriangle {ntri}
"""
Q2BASE = dict(pid=312, tick=456389523, qpc="00000425ded6f761", p1="00cde028", p2="00ccdb88",
              p3="00d5eab8", h="00030056", static="d813bb1a2613c0fe4fa668cc4647e894",
              dyn1="98e32a8201df551a3eecbd5aabe4db7e", dyn2="0dfcd7a3cbeaa5dd1bd21ce49b836154",
              pal="470ffe5277bdd0da4a404f178774f229", v0="43a614bd", ntri=1, p4="00d6e000",
              w0="43a14000", nv=3, hash="0x563b29e7")


def q2wine_norm(tmp_path, name, **change):
    log = tmp_path / name
    log.write_bytes(Q2LOG.format(**dict(Q2BASE, **change)).replace("\n", "\r\n").encode())
    r = subprocess.run(["bash", "-c", 'eval "$(sed -n "/^norm() {/,/^}/p" "$1")"; norm "$2"', "_",
                        str(Q2WINE_SH), str(log)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and r.stdout, r.stderr
    return r.stdout


def test_q2wine_compares_every_call_but_the_dynamic_lightmaps_texels(tmp_path):
    base = q2wine_norm(tmp_path, "a.log")
    assert "@swap 1 interval=1 cw=007f calls=9\n" in base and "\r" not in base
    assert "d813bb1a2613c0fe4fa668cc4647e894" in base         # a static lightmap: compared
    assert "98e32a8201df551a3eecbd5aabe4db7e" not in base     # the updated one: left out
    # what differs between two runs of one build: the clock, pointers, the window, and the
    # texels of the RGB565 texture glTexSubImage2D updates
    assert q2wine_norm(tmp_path, "b.log", pid=999, tick=1, qpc="0000000000000001",
                       p1="11111111", p2="22222222", p3="33333333", h="001d0068",
                       dyn1="0" * 32, dyn2="1" * 32, p4="00e00000", hash="0xd13b29e7") == base
    # the packets and the transport's lines are compared (step C, mglx's default under the fake)
    assert "@pkt3 hdr=0x1200bccb " in base and "@pv 43a14000 " in base and "@xport layout " in base
    assert "@xport end " in base and "hash=" not in base
    # everything else is compared. A static lightmap's texels: an awk that reads g2rec's CRLF
    # lines without stripping the CR sees "rows=0-127\r", takes every lightmap for an updated
    # one and leaves them all out (the first version did)
    assert q2wine_norm(tmp_path, "c.log", static="2" * 32) != base
    assert q2wine_norm(tmp_path, "d.log", pal="3" * 32) != base           # a paletted texture
    assert q2wine_norm(tmp_path, "e.log", v0="43a614be") != base          # one vertex, one bit
    assert q2wine_norm(tmp_path, "f.log", ntri=2) != base                 # the totals
    assert q2wine_norm(tmp_path, "g.log", w0="43a14001") != base          # one packet word
    assert q2wine_norm(tmp_path, "h.log", nv=4) != base                   # the transport's counts


def test_run_sh_judges_what_mglsmoke_prints():
    s, c = RUN_SH.read_text(), smoke_src()
    # run.sh greps the lines mglsmoke and the container script write
    assert 'say("RESULT pass=%d fail=%d\\n", g_pass, g_fail);' in c
    assert "grep -qE '^RESULT pass=[1-9][0-9]* fail=0$'" in s
    assert 'echo "$name rc=$?"' in s
    for want in ("main rc=0", "strict rc=3", "strictcheck rc=0"):
        assert "grep -qx '%s'" % want in s, want
    for mode in ("run main main", "run strict strict", "run strictcheck strictcheck"):
        assert mode in s
    # LF lines, so that run.sh's grep $ anchors match
    assert 'g_outf = fopen(path, "wb");' in c


# ---------------------------------------------------------------------------------------------
# mglsmoke.c itself

def test_mglsmoke_is_mit_and_includes_only_what_it_may():
    c = smoke_src()
    assert c.startswith("/* SPDX-License-Identifier: MIT */\n")
    incs = re.findall(r'^\s*#\s*include\s+([<"][^>"]+[>"])', c, re.M)
    assert incs == ["<windows.h>", "<stdio.h>", "<stdlib.h>", "<string.h>", "<stdarg.h>",
                    "<math.h>", '"../src/mgl_glide.h"']
    # the Glide values come from mglx's own declaration, never from a Glide header
    for bad in ("xdraw2", "3dfx Driver Code", "GL/gl.h", "<glide.h>", '"glide.h"', "glidesys.h"):
        assert bad not in c, bad


def gl_defines(text):
    out = {}
    for m in re.finditer(r"^\s*#\s*define\s+(GL_\w+)\s+(0x[0-9A-Fa-f]+|\d+)\b", text, re.M):
        out.setdefault(m.group(1), int(m.group(2), 0))
    return out


def test_gl_constants_match_mingws_headers():
    if not (MINGW_GL / "gl.h").exists() or not (MINGW_GL / "glext.h").exists():
        pytest.skip("%s/gl.h or glext.h absent - mglsmoke's GL constants NOT checked" % MINGW_GL)
    mine = gl_defines(smoke_src())
    ref = gl_defines((MINGW_GL / "gl.h").read_text(errors="replace"))
    for k, v in gl_defines((MINGW_GL / "glext.h").read_text(errors="replace")).items():
        ref.setdefault(k, v)
    assert len(mine) >= 50
    sgis = {"GL_TEXTURE0_SGIS": 0x835E, "GL_TEXTURE1_SGIS": 0x835F}
    for k, v in mine.items():
        if k in sgis:
            assert v == sgis[k], k
        else:
            assert k in ref, "%s is in neither GL/gl.h nor GL/glext.h" % k
            assert v == ref[k], "%s = 0x%x, mingw says 0x%x" % (k, v, ref[k])
    # the wrong value each would give: the ARB unit enum is another extension's
    assert mine["GL_TEXTURE0_SGIS"] != ref["GL_TEXTURE0_ARB"] == 0x84C0


def arg_bytes(params):
    """stdcall stack bytes of a C parameter list: a double is 8, anything else here 4"""
    params = params.strip()
    if params in ("void", ""):
        return 0
    n = 0
    for p in params.split(","):
        p = p.strip()
        n += 8 if re.match(r"(const\s+)?(GLdouble|GLclampd|double)\b(?!\s*\*)", p) else 4
    return n


def smoke_calls():
    """{name: stack bytes} of every GL/wgl function mglsmoke calls through a pointer"""
    c = smoke_src()
    table = c[c.index("#define GL_FUNCS(X)"):c.index("#define X_TYPE")]
    rows = re.findall(r"X\(\s*[^,]+?,\s*(\w+),\s*\((.*?)\)\)\s*\\?\n", table, re.S)
    calls = {name: arg_bytes(params) for name, params in rows}
    for name, params in re.findall(r"typedef \w+ \(WINAPI \*T_(\w+)\)\(([^;]*)\);", c):
        if name not in calls:
            calls[name] = arg_bytes(params)
    return calls


def test_every_call_takes_the_stack_bytes_exports_txt_gives():
    ex, calls = exports(), smoke_calls()
    assert len(calls) >= 60
    for name, nbytes in sorted(calls.items()):
        assert name in ex, "%s is not in exports.txt" % name
        assert nbytes == ex[name][1], "%s: mglsmoke passes %d bytes, exports.txt pops %d" % (
            name, nbytes, ex[name][1])
    # the doubles are where a float would be the bug
    assert calls["glFrustum"] == calls["glOrtho"] == 48 != 24
    assert calls["glDepthRange"] == 16 != 8


def test_what_mglsmoke_draws_with_is_implemented_and_its_two_stubs_are_stubs():
    ex, calls = exports(), smoke_calls()
    stubs = {"glIsEnabled", "glGenLists"}
    for name in calls:
        owner = ex[name][2]
        if name in stubs:
            assert owner == "stub", ("%s is no longer a stub: mglsmoke's alarm checks (one "
                                     "'!!! STUB %s' line, strict mode's exit) must change" % (
                                         name, name))
        else:
            assert owner != "stub", "mglsmoke draws with %s, which mglx leaves a stub" % name
    # the six names only wglGetProcAddress answers are reached through it, never exported
    six = [n for n, r in ex.items() if r[0] is None]
    assert sorted(six) == sorted(re.findall(r'"(\w+)"', smoke_src()[
        smoke_src().index("ext_names[6] = {"):smoke_src().index("bad_names[3]")]))


def test_exports_txt_holds_what_mglsmoke_counts():
    ex = exports()
    assert len(ex) == 374 and sum(1 for r in ex.values() if r[0] is not None) == 368
    assert 'g_nexp != 374 || g_nexp_ord != 368' in smoke_src()


def test_the_md5_values_mglsmoke_pins():
    c = smoke_src()
    for data, want in ((b"", "d41d8cd98f00b204e9800998ecf8427e"),
                       (b"abc", "900150983cd24fb0d6963f7d28e17f72"),
                       (b"The quick brown fox jumps over the lazy dog",
                        "9e107d9d372bb6826bd81d3542a419d6")):
        assert hashlib.md5(data).hexdigest() == want and want in c


def test_mglsmoke_builds_with_mingw_without_a_warning(tmp_path):
    if not shutil.which(MINGW_GCC) or not shutil.which(MINGW_OBJDUMP):
        pytest.skip("%s or %s absent - mglsmoke NOT built" % (MINGW_GCC, MINGW_OBJDUMP))
    exe = tmp_path / "mglsmoke.exe"
    r = subprocess.run([MINGW_GCC] + SMOKE_CFLAGS + ["-Werror", "-o", str(exe), str(SMOKE),
                        "-lgdi32", "-luser32"], capture_output=True, text=True)
    assert r.returncode == 0 and not r.stderr.strip(), r.stderr
    assert "-Wall -Wextra -Wno-unused-parameter -Wno-missing-field-initializers" in \
        RUN_SH.read_text(), "run.sh builds with other flags than this test"
    dump = subprocess.run([MINGW_OBJDUMP, "-p", str(exe)], capture_output=True, text=True).stdout
    dlls = {d.lower() for d in re.findall(r"DLL Name: (\S+)", dump)}
    assert "opengl32.dll" not in dlls and "glide2x.dll" not in dlls and "mglx.dll" not in dlls
    assert {"kernel32.dll", "user32.dll"} <= dlls


# ---------------------------------------------------------------------------------------------
# opt-in: under Wine

def need_wine(switch, what):
    if os.environ.get(switch) != "1":
        pytest.skip("%s=1 not set - %s NOT run under Wine (opt-in: minutes in docker image %s)" % (
            switch, what, WINE_IMAGE))
    docker = shutil.which("docker")
    if not docker or subprocess.run([docker, "image", "inspect", WINE_IMAGE],
                                    capture_output=True).returncode:
        pytest.skip("docker or the image %s absent - %s NOT run under Wine" % (WINE_IMAGE, what))
    if not shutil.which(MINGW_GCC):
        pytest.skip("%s absent - %s NOT built" % (MINGW_GCC, what))


# the checks every load cycle must report, by the start of their names in smoke_main.txt
CYCLE_CHECKS = (
    "LoadLibrary: no Glide call and no log line from DllMain",
    "exports: every name of exports.txt",
    "pixel format:", "wglCreateContext: one grSstWinOpen", "wglMakeCurrent",
    "glGetString: the four strings", "wglGetProcAddress: the six extension names",
    "default state, palette",
    "frame 1: R_BeginFrame's 2D setup",
    "frame 1: R_Clear's depth-only clear with GL_DEPTH_TEST off (the clear rule)",
    "R_SetupGL: glGetFloatv(GL_MODELVIEW_MATRIX)",
    "world A: the wall's 7 levels", "world A: two multitextured polygons",
    "lightmap update: glTexSubImage2D's rows 32-39 reach TMU 1 at once, between the "
    "lightmap's two draws",
    "world B:", "clipped triangle:", "sky: six GL_QUADS faces", "alias model: the strip",
    "sprite: one GL_QUADS quad", "particles: 300 triangles from one glBegin(GL_TRIANGLES)",
    "alpha surface:", "R_PolyBlend: the untextured full-screen quad", "2D: Draw_Pic",
    "frame 1: no STUB or UNSUPPORTED line", "frame 1: wglSwapBuffers is one grBufferSwap(1)",
    "frame 2: R_Clear again (the clear rule)", "frame 2: the world polygon and text",
    "frame 2: no !!! line", "window hook: WM_ACTIVATEAPP",
    "wglGetProcAddress of an unknown name", "a called stub:", "glDeleteTextures",
    "wglDeleteContext: grSstWinClose and grGlideShutdown", "x87: every Glide call made at 0x007F",
    "FreeLibrary: no Glide call, both DLLs unloaded",
)
CYCLE1_ONLY = ("clear: scissor box (100,50 200x120), colour and depth, GL_DEPTH_TEST off",
               "clear: scissor box, colour and depth, GL_DEPTH_TEST on",
               "clear: a 300x200 viewport does not clip glClear", "clear: the colour buffer only",
               "clear: depth only with glDepthMask(GL_FALSE) sends nothing",
               "clear: depth only with GL_DEPTH_TEST on", "clears: no !!! line")
# the only !!! lines a cycle may write: what mglsmoke causes on purpose, and the summary's list
ALLOWED_BANGS = {
    "!!! UNSUPPORTED wglGetProcAddress(glActiveTextureARB) 0x0000",
    "!!! UNSUPPORTED wglGetProcAddress(wglGetExtensionsStringARB) 0x0000",
    "!!! UNSUPPORTED wglGetProcAddress(glBegin) 0x0000",
    "!!! UNSUPPORTED wglDescribePixelFormat format 0x0002",
    "!!! STUB glIsEnabled", "!!! STUB glGenLists",
}


# the step C checks every pkt mode must report (mglsmoke.c), each after the mode's name
PKT_CHECKS = (
    ": the scene", ": both logs written",
    ": mglx draws step C with the mode's emitter and validator, and logs no !!! line",
    ": g2rec answered the transport and found no hole",
    ": g2rec decoded the packets mglx says it wrote",
    ": every packet in X Y C Z Wb S0 T0",
    " strip: 38 triangles in GL's order, a 15-vertex start then continuations",
    " fan: 18 triangles around vertex 0, a fan start of 15 and a fan continuation",
    " tris: 12 triangles in independent-triangle packets of 15, 15 and 6 vertices",
    " twist: the back faces culled, the strip started again at triangle 9 with the sign flipped",
    " degen: the triangles with no area culled, started again at triangle 8 with the sign kept",
    " lfb strip 1:", " lfb strip 2:",
    " clip: triangles 0-3 in a packet, the clipped triangle 4 through step B",
    " lfb: the first strip's packet before grLfbLock, none while locked, the second's after "
    "grLfbUnlock",
)


def run_script(script, out, env_extra=None, timeout=2400):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    env.update(env_extra or {})
    r = subprocess.run(["bash", str(script), str(out)], capture_output=True, text=True, env=env,
                       timeout=timeout)
    return r


def test_mglsmoke_under_wine(tmp_path):
    need_wine("MGLX_WINE", "mglsmoke")
    out = tmp_path / "wine"
    r = run_script(RUN_SH, out)
    text = r.stdout + r.stderr
    assert r.returncode == 0, text[-6000:]
    run = (out / "run.txt").read_text()
    rcs = dict(re.findall(r"^(\w+) rc=(\d+)$", run, re.M))
    assert rcs == {"main": "0", "strict": "3", "strictcheck": "0", "pkt": "0", "pktc": "0",
                   "pktv": "0", "pktu": "0"}, run[-3000:]
    main = (out / "smoke_main.txt").read_text().splitlines()
    assert main[-1].startswith("RESULT pass=") and main[-1].endswith(" fail=0")
    fails = [ln for ln in main if ln.startswith("FAIL")]
    assert not fails, fails[:10]
    oks = [ln[3:] for ln in main if ln.startswith("ok ")]
    assert int(re.match(r"RESULT pass=(\d+)", main[-1]).group(1)) == len(oks)
    for c in (1, 2, 3):
        for name in CYCLE_CHECKS + (CYCLE1_ONLY if c == 1 else ()):
            assert any(o.startswith("c%d %s" % (c, name)) for o in oks), "c%d %s" % (c, name)
    for name in ("md5: RFC 1321's test values", "exports.txt: 368 exported names",
                 "both logs written", "g2rec: no !!! alarm in its log"):
        assert any(o.startswith(name) for o in oks), name
    # the logs are kept, and say what the checks say
    g2 = (out / "g2rec_main.log").read_text()
    assert [int(s) for s in re.findall(r"^# g2rec 1 session=(\d+) ", g2, re.M)] == [1, 2, 3]
    assert "\n!!!" not in g2
    mx = (out / "mglx_main.log").read_text().splitlines()
    assert sum(1 for ln in mx if ln.startswith("summary wglDeleteContext:")) == 3
    assert sum(1 for ln in mx if ln.startswith("mglx 0.1.") and "exe=mglsmoke.exe" in ln) == 3
    bangs = [ln.split(": ")[0] if re.search(r": \d+ (call|time)\(s\)$", ln) else ln
             for ln in mx if ln.startswith("!!!")]
    assert set(bangs) == ALLOWED_BANGS, sorted(set(bangs) ^ ALLOWED_BANGS)
    # strict mode: the first !!! line is the stub, and the process ended there
    strict = (out / "mglx_strict.log").read_text().splitlines()
    first = [ln for ln in strict if ln.startswith("!!!")][:2]
    assert first == ["!!! STUB glIsEnabled", "!!! MGLX_STRICT=1: ending the process with exit code 3"]
    sc = (out / "smoke_strictcheck.txt").read_text().splitlines()
    assert sc[-1] == "RESULT pass=4 fail=0", sc
    # step C: each mode passes the same checks, and the three packed packet streams are one
    for m in ("pkt", "pktc", "pktv", "pktu"):
        lines = (out / ("smoke_%s.txt" % m)).read_text().splitlines()
        assert lines[-1] == "RESULT pass=15 fail=0", (m, lines[-20:])
        oks = [ln[3:] for ln in lines if ln.startswith("ok ")]
        for name in PKT_CHECKS:
            if m == "pktu" and name == ": every packet in X Y C Z Wb S0 T0":
                name = ": every packet in X Y R G B A Z Wb S0 T0 (unpacked colour"
            assert any(o.startswith(m + name) for o in oks), m + name
        g2 = (out / ("g2rec_%s.log" % m)).read_text()
        assert "\n!!!" not in g2 and re.search(r"^@xport end at=grGlideShutdown .* alarms=0\r?$", g2, re.M)
        assert re.search(r"^@xport get abi=1 -> p:.*, colour %s \(" % ("unpacked" if m == "pktu" else "packed"),
                         g2, re.M), m
        pkts = re.findall(r"^@pkt3 hdr=0x[0-9a-f]+ cmd=\w+ k=\d+ words=(\d+) pmask=0x([0-9a-f]+) pc=(\d)", g2, re.M)
        assert pkts and set(pkts) == ({("10", "0000bc00", "0")} if m == "pktu" else {("7", "1000bc00", "1")}), \
            (m, sorted(set(pkts)))
    st = (out / "pkt_streams.txt").read_text()
    assert st.startswith("packet streams: pkt (x87 bodies) = pktc (MGLX_EMIT=c) = pktv "
                         "(MGLX_VALIDATE=1, V2TC): "), st
    assert int(re.search(r": (\d+) lines,", st).group(1)) > 100


def test_quake2_over_mglx_under_wine(tmp_path):
    need_wine("MGLX_Q2WINE", "Quake II over mglx")
    if not (Q2DIR / "quake2.exe").is_file() or not (Q2DIR / "baseq2" / "pak0.pak").is_file():
        pytest.skip("no Quake II tree at %s (set Q2DIR) - Quake II NOT run" % Q2DIR)
    out = tmp_path / "q2wine"
    r = run_script(Q2WINE_SH, out, {"Q2DIR": str(Q2DIR)}, timeout=3600)
    text = r.stdout + r.stderr
    assert r.returncode == 0, text[-6000:]
    assert "Quake II over mglx under Wine: PASS" in text
    for n in (1, 2):
        log = (out / ("run%d" % n) / "mglx.log").read_text()
        assert "\n!!!" not in "\n" + log
        assert re.search(r"^\d+ frames, [\d.]+ seconds: [\d.]+ fps",
                         (out / ("run%d" % n) / "qconsole.log").read_text(errors="replace"), re.M)


@pytest.fixture(scope="module")
def q2pkt_run():
    """q2pkt.sh once, for the two verdicts below"""
    need_wine("MGLX_Q2PKT", "Quake II step B against step C")
    if not (Q2DIR / "quake2.exe").is_file() or not (Q2DIR / "baseq2" / "pak0.pak").is_file():
        pytest.skip("no Quake II tree at %s (set Q2DIR) - Quake II NOT run" % Q2DIR)
    fork = Path(os.environ.get("PKTREF_FORK", ROOT / "voodoo-cleanroom" / "build" / "v2fork-xport2"))
    if not os.environ.get("PKTREF_SEQ") and not (fork / "glide2x/cvg/glide/pktref/build.sh").is_file():
        pytest.skip("no fork checkout with the packet oracle at %s (PKTREF_FORK, or PKTREF_SEQ) - "
                    "step B cannot be turned into packet words - q2pkt NOT run" % fork)
    out = MGL / "out" / "q2pkt-test"          # about 1 GB of logs: on disk, not in /tmp
    r = run_script(Q2PKT_SH, out, {"Q2DIR": str(Q2DIR)}, timeout=5400)
    text = r.stdout + r.stderr
    verdicts = out / "verdicts.txt"
    assert verdicts.is_file(), "q2pkt.sh wrote no verdicts (rc %d):\n%s" % (r.returncode, text[-6000:])
    v = dict(ln.split(" ", 1) for ln in verdicts.read_text().splitlines() if " " in ln)
    return out, r.returncode, text, v


def test_quake2_step_c_runs_and_its_packet_streams_agree(q2pkt_run):
    out, rc, text, v = q2pkt_run
    assert v.get("health") == "PASS", text[-6000:]
    assert v.get("streams") == "SAME", text[-6000:]
    for n in ("runCc", "runCv"):
        res = json.loads((out / ("stream_C_%s.json" % n[3:])).read_text())
        assert res["verdict"] == "SAME" and res["from_frame"] > 1
        assert res["frames"][0] == res["frames"][1] >= 600 and res["packets"][0] > 400000, res
    # health covers the logs' "!!!" lines (q2pkt.sh greps g2rec's 300 MB logs); mglx's are short
    for n in ("runB", "runC", "runCc", "runCv"):
        assert "\n!!!" not in "\n" + (out / n / "mglx.log").read_text()


def test_quake2_step_b_and_step_c_draw_the_same_triangles(q2pkt_run):
    out, rc, text, v = q2pkt_run
    assert v.get("health") == "PASS", text[-6000:]
    res = json.loads((out / "tris_B_C.json").read_text())
    assert res["frames"] >= 16 and res["verdict"] in ("SAME", "DIFFERS"), res["verdict"]
    if res["verdict"] == "SAME":
        assert rc == 0
        return
    other = [d for d in res["differing_regions"] if not (d["b_polygon"] and not d["b_polygon"]["convex"])]
    assert not other, "step B and step C differ where B's side is not a polygon that is not " \
        "convex on screen:\n%s" % json.dumps(other[:5], indent=1)
    pytest.xfail("!!! step B and step C differ in %d region(s), each a clipped polygon that is not "
                 "convex on screen (GL leaves those undefined; mglx culls each fan triangle on its "
                 "own and the two steps fan from different vertices) - the open decision in "
                 "minigl/CHANGELOG.md; everything else is SAME (%d re-triangulated regions)"
                 % (len(res["differing_regions"]), res["retriangulated"]))
