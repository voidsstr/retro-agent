#!/usr/bin/env python3
r"""q2_dynamic.py - read-only: can Quake II's frames on .124 show H9 at all? (2026-12-22)

H9 is a 32-bit partial texture row of two texels (094i sent only the first). Quake II reaches that
path only through its lightmap re-uploads, a glTexSubImage2D of ONE surface's smax x tmax
rectangle (narrower than the 128-texel lightmap page, so our ICD sends it row by row through
grTexDownloadMipMapLevelPartialRowExt), and only while those lightmaps are 32-bit textures. Which
re-uploads are such rectangles depends on the renderer's path (id's ref_gl source, gl_rsurf.c):

  multitexture (GL_RenderLightmappedPoly)  every re-upload - a dynamic light, an animated light
                                           style, a switched light - is the surface's rectangle
  single texture (R_RenderBrushPoly)       only a switchable light style (32 and up) that changes
                                           with no dynamic light on the surface re-uploads its
                                           rectangle; dynamic lights and the animated styles 1-31
                                           are rebuilt in the dynamic page and re-uploaded as whole
                                           128-texel rows (LM_UploadBlock), which never take the
                                           partial-row path

Quake II takes the multitexture path when the ICD offers GL_SGIS_multitexture and
gl_ext_multitexture is not 0 AS THE RENDERER STARTS (gl_rmain.c R_Init). Our ICD offers it: every
Quake II log from .124 says "...using GL_SGIS_multitexture". The renderer starts after config.cfg
and before autoexec.cfg (common.c Qcommon_Init execs config.cfg; cl_main.c CL_Init runs VID_Init,
then autoexec.cfg), so only config.cfg (and what it execs) decides gl_ext_multitexture; an
autoexec.cfg value is too late until a vid_restart. The other cvars are read when a map loads,
after both files.

This reads the box's Quake II configs - DOWNLOAD only, nothing written - with the engine's own
defaults (gl_rmain.c R_Register) where nothing sets them:

  gl_dynamic           "1"        0 = no lightmap is ever re-uploaded: H9 unreachable
  gl_monolightmap      "0"        anything else changes the lightmap format: judged by hand (R_Init
                                  resets a config.cfg value to 0 unless its second letter is F, so
                                  this is conservative: it can call a reachable path unreachable,
                                  never the reverse)
  gl_texturesolidmode  "default"  the RGB lightmap's internal format; default / GL_RGB / GL_RGB8
                                  reach our ICD's ARGB8888 (TEXFMT); GL_RGB5 and smaller are 16-bit
  gl_ext_multitexture  "1"        0 = the single-texture path: H9 only through a switchable light
  gl_flashblend        "0"        1 = dynamic lights become blended spheres (light styles still
                                  re-upload lightmaps, so this is a note, not a stop)

Order read, as Quake II 3.20 executes them: config.cfg, then autoexec.cfg, each with every `exec`
it makes followed one level deep (the bench's and the shots' own cfgs set none of these;
default.cfg sits inside pak0.pak and is not read - id's ships binds, not these). gl_dynamic,
gl_flashblend and gl_monolightmap are not archive cvars, so config.cfg holds them only if someone
wrote them there by hand; gl_ext_multitexture and gl_texturesolidmode are, and the engine writes them.

Exit 0 = the 32-bit multitexture lightmap path (H9 rows reachable on every lightmap re-upload);
     3 = the single-texture path (H9 only through a switchable light style - frames will rarely
         show it); 1 = not reachable (the reason is printed); 2 = a file could not be read.

--console LOG... reads what Quake II actually did instead: the "...using / ...ignoring
GL_SGIS_multitexture" and "...GL_SGIS_multitexture not found" lines R_Init prints, which the bench
keeps in every Quake II cell's log. Exit 0 = every log that has the line took the multitexture path
(at least one); 3 = some log took the single-texture path; 2 = no log has the line.

  python3 q2_dynamic.py [--host 192.168.1.124] [--root C:\Games\Quake2Complete]
  python3 q2_dynamic.py --console <cell log> [<cell log> ...]
  python3 q2_dynamic.py --selftest        (no network: the parser and both verdicts on built-in cases)
"""
import argparse, asyncio, sys
from pathlib import Path

DEFAULTS = {"gl_dynamic": "1", "gl_monolightmap": "0", "gl_texturesolidmode": "default",
            "gl_ext_multitexture": "1", "gl_flashblend": "0"}
WIDE_SOLID = ("default", "gl_rgb", "gl_rgb8")
RENDERER_AFTER = "config.cfg"        # R_Init runs after this file and before autoexec.cfg
# what R_Init prints about the extension (gl_rmain.c), in Quake II 3.20 as in id's source release
CONSOLE = (("...using GL_SGIS_multitexture", "multitexture"),
           ("...ignoring GL_SGIS_multitexture", "single texture (gl_ext_multitexture 0)"),
           ("...GL_SGIS_multitexture not found", "single texture (the ICD does not offer GL_SGIS_multitexture)"))


def commands(text):
    """Quake-style command lines: `//` comments and `;` separators outside quotes, then tokens."""
    out = []
    for raw in text.replace("\r", "\n").split("\n"):
        cur, q, i = "", False, 0
        cmds = []
        while i < len(raw):
            ch = raw[i]
            if ch == '"':
                q = not q
                cur += ch
            elif not q and raw.startswith("//", i):
                break
            elif not q and ch == ";":
                cmds.append(cur)
                cur = ""
            else:
                cur += ch
            i += 1
        cmds.append(cur)
        for c in cmds:
            toks, t, q = [], "", False
            for ch in c:
                if ch == '"':
                    q = not q
                    continue
                if ch.isspace() and not q:
                    if t:
                        toks.append(t)
                        t = ""
                    continue
                t += ch
            if t:
                toks.append(t)
            if toks:
                out.append(toks)
    return out


def assignment(toks):
    """(cvar, value) when the command sets one of ours, else None."""
    if toks[0].lower() in ("set", "seta", "sets", "setu") and len(toks) >= 3:
        name, val = toks[1].lower(), toks[2]
    elif len(toks) >= 2:
        name, val = toks[0].lower(), toks[1]
    else:
        return None
    return (name, val) if name in DEFAULTS else None


def walk(read, order=("config.cfg", "autoexec.cfg"), renderer_after=RENDERER_AFTER):
    """read(name) -> text, None (absent) or raises. Returns (effective, sources, notes, at_renderer):
    the values when a map loads, where each came from, what was read, and the values as the
    renderer started (after `renderer_after` and what it execs)."""
    eff = dict(DEFAULTS)
    src = {k: "engine default" for k in DEFAULTS}
    notes = []
    at_renderer = None

    def run(name, depth):
        text = read(name)
        if text is None:
            notes.append(f"{name}: absent")
            return
        notes.append(f"{name}: {len(text)} bytes")
        for toks in commands(text):
            a = assignment(toks)
            if a:
                eff[a[0]] = a[1]
                src[a[0]] = f"{name}: {' '.join(toks)}"
            elif toks[0].lower() == "exec" and len(toks) >= 2:
                if depth >= 1:
                    notes.append(f"{name}: exec {toks[1]} not followed (more than one level deep)")
                else:
                    run(toks[1], depth + 1)

    for n in order:
        run(n, 0)
        if n == renderer_after:
            at_renderer = dict(eff)
    return eff, src, notes, (at_renderer if at_renderer is not None else dict(DEFAULTS))


def _num(v):
    try:
        return float(v)
    except ValueError:
        return 0.0                       # Cvar_VariableValue reads atof: a word is 0


def verdict(eff, at_renderer=None):
    """(state, reasons, remarks): state 'reachable', 'single' (the single-texture path: only a
    switchable light style) or 'not'."""
    init = eff if at_renderer is None else at_renderer
    why, rem = [], []
    if _num(eff["gl_dynamic"]) == 0.0:
        why.append(f"gl_dynamic {eff['gl_dynamic']!r}: no lightmap is ever re-uploaded")
    if eff["gl_monolightmap"].strip()[:1] not in ("0", ""):
        why.append(f"gl_monolightmap {eff['gl_monolightmap']!r}: not the default RGB lightmap - judge by hand")
    if eff["gl_texturesolidmode"].strip().lower() not in WIDE_SOLID:
        why.append(f"gl_texturesolidmode {eff['gl_texturesolidmode']!r}: a 16-bit-or-smaller lightmap")
    single = _num(init["gl_ext_multitexture"]) == 0.0
    if eff["gl_ext_multitexture"] != init["gl_ext_multitexture"]:
        rem.append(f"gl_ext_multitexture is {init['gl_ext_multitexture']!r} as the renderer starts and "
                   f"{eff['gl_ext_multitexture']!r} after autoexec.cfg: the later value has no effect "
                   f"until a vid_restart")
    lim = ([f"gl_ext_multitexture {init['gl_ext_multitexture']!r} as the renderer starts: the single-texture "
            f"path - dynamic lights and the animated light styles 1-31 re-upload whole 128-texel rows, which "
            f"never take the partial-row path; only a switchable light style (32 and up) changing with no "
            f"dynamic light on the surface re-uploads its rectangle"] if single else [])
    if _num(eff["gl_flashblend"]) != 0.0:
        rem.append("gl_flashblend on: dynamic lights do not touch lightmaps (light styles still do)")
    state = "not" if why else "single" if single else "reachable"
    return state, why + lim, rem


def report(eff, src, notes, at_renderer):
    for n in notes:
        print("read", n)
    for k in DEFAULTS:
        print(f"{k:20} {eff[k]!r:12} ({src[k]})")
    state, why, rem = verdict(eff, at_renderer)
    for r in rem:
        print("NOTE:", r)
    print("NOTE: assumes the ICD offers GL_SGIS_multitexture (ours does); the gate reads what Quake II "
          "really did from the rounds' logs (--console)")
    if state == "reachable":
        print("Q2 H9 PATH: reachable - 32-bit lightmaps re-uploaded by surface rectangle (the multitexture path)")
        return 0
    if state == "single":
        print("Q2 H9 PATH: SINGLE-TEXTURE PATH only - " + "; ".join(why))
        return 3
    print("Q2 H9 PATH: NOT reachable: " + "; ".join(why))
    return 1


def console_state(text):
    """The path the LAST R_Init line in a Quake II console names (a vid_restart prints it again),
    or None when there is none."""
    best, where = None, -1
    for line, state in CONSOLE:
        i = text.rfind(line)
        if i > where:
            best, where = state, i
    return best


def console(paths):
    seen = []
    for p in paths:
        try:
            st = console_state(Path(p).read_text(encoding="latin-1", errors="replace"))
        except OSError as e:
            st = None
            print(f"{p}: !!! unreadable ({e})")
            continue
        print(f"{p}: {st or 'no R_Init line (no Quake II console in this log)'}")
        seen.append(st)
    have = [s for s in seen if s]
    if not have:
        print("Q2 CONSOLE: !!! no log names Quake II's lightmap path - whether its frames could show H9 is unknown")
        return 2
    single = [s for s in have if s != "multitexture"]
    if single:
        print(f"Q2 CONSOLE: !!! {len(single)} of {len(have)} run(s) took the SINGLE-TEXTURE path: H9 only "
              f"through a switchable light style")
        return 3
    print(f"Q2 CONSOLE: every run that logged it ({len(have)}) took the multitexture path: every lightmap "
          f"re-upload is a surface rectangle, H9's path")
    return 0


async def fetch(host, root):
    sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "scripts" / "benchmarks"))
    from v56k_bench import Box
    b = Box(host)
    texts = {}

    async def get(name):
        if name in texts:
            return
        data = await b.download(rf"{root}\baseq2\{name}")
        texts[name] = None if data is None else data.decode("latin-1", "replace")

    await get("config.cfg")
    await get("autoexec.cfg")
    # the files they exec (one level), fetched before the walk so it stays synchronous
    for top in ("config.cfg", "autoexec.cfg"):
        for toks in commands(texts.get(top) or ""):
            if toks[0].lower() == "exec" and len(toks) >= 2:
                await get(toks[1])
    return texts


def selftest():
    cases = [
        ("nothing set", {}, "reachable"),
        ("autoexec turns dynamic lights off", {"autoexec.cfg": 'bind w +forward\nset gl_dynamic "0"\n'}, "not"),
        ("config off, autoexec back on", {"config.cfg": "gl_dynamic 0\n", "autoexec.cfg": "gl_dynamic 1 // on\n"},
         "reachable"),
        ("a comment does not count", {"autoexec.cfg": '// set gl_dynamic 0\necho "gl_dynamic 0"\n'}, "reachable"),
        ("; separates commands", {"autoexec.cfg": 'set gl_flashblend 1; set gl_dynamic 0\n'}, "not"),
        ("quoted ; is one argument", {"autoexec.cfg": 'echo "a;gl_dynamic 0"\n'}, "reachable"),
        ("an exec'd file is followed", {"autoexec.cfg": "exec fleetres.cfg\n", "fleetres.cfg": "gl_dynamic 0\n"},
         "not"),
        ("exec order: the exec'd file, then the rest", {"autoexec.cfg": "exec x.cfg\ngl_dynamic 1\n",
                                                        "x.cfg": "gl_dynamic 0\n"}, "reachable"),
        ("16-bit lightmaps", {"config.cfg": 'set gl_texturesolidmode "GL_RGB5"\n'}, "not"),
        ("GL_RGB8 stays 32-bit", {"config.cfg": 'set gl_texturesolidmode "GL_RGB8"\n'}, "reachable"),
        ("mono lightmaps", {"autoexec.cfg": "gl_monolightmap L\n"}, "not"),
        ("flashblend is a note only", {"autoexec.cfg": "gl_flashblend 1\n"}, "reachable"),
        ("CRLF and case", {"autoexec.cfg": "SET GL_DYNAMIC 0\r\n"}, "not"),
        # gl_ext_multitexture (review of the 094k gate): read as the renderer starts, i.e. config.cfg
        ("config.cfg turns multitexture off", {"config.cfg": 'set gl_ext_multitexture "0"\n'}, "single"),
        ("a file config.cfg execs turns it off", {"config.cfg": "exec mt.cfg\n", "mt.cfg": "gl_ext_multitexture 0\n"},
         "single"),
        ("autoexec.cfg turning it off is too late", {"config.cfg": 'set gl_ext_multitexture "1"\n',
                                                     "autoexec.cfg": "gl_ext_multitexture 0\n"}, "reachable"),
        ("autoexec.cfg turning it back on is too late", {"config.cfg": "set gl_ext_multitexture 0\n",
                                                         "autoexec.cfg": "set gl_ext_multitexture 1\n"}, "single"),
        ("dynamic lights off outranks the path", {"config.cfg": "set gl_ext_multitexture 0\nset gl_dynamic 0\n"},
         "not"),
        ("the engine's own config line", {"config.cfg": 'set gl_ext_multitexture "1"\nset gl_texturesolidmode '
                                                        '"default"\n'}, "reachable"),
    ]
    bad = 0
    for name, files, want in cases:
        eff, src, notes, init = walk(lambda n, f=files: f.get(n))
        got = verdict(eff, init)[0]
        ok = got == want
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name}: {got} (want {want}) gl_dynamic={eff['gl_dynamic']!r} "
              f"gl_ext_multitexture={init['gl_ext_multitexture']!r}")
    logs = [
        ("R_Init took the multitexture path", "GL_EXTENSIONS: GL_ARB_multitexture GL_SGIS_multitexture\n"
                                              "...using GL_SGIS_multitexture\n", "multitexture"),
        ("gl_ext_multitexture 0", "...ignoring GL_SGIS_multitexture\n", "single texture (gl_ext_multitexture 0)"),
        ("an ICD without the extension", "...GL_SGIS_multitexture not found\n",
         "single texture (the ICD does not offer GL_SGIS_multitexture)"),
        ("the extension string alone is not the path", "GL_EXTENSIONS: GL_SGIS_multitexture\n", None),
        ("the last R_Init wins (vid_restart)", "...ignoring GL_SGIS_multitexture\n...using GL_SGIS_multitexture\n",
         "multitexture"),
    ]
    for name, text, want in logs:
        got = console_state(text)
        ok = got == want
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} console - {name}: {got!r} (want {want!r})")
    n = len(cases) + len(logs)
    print("SELFTEST:", f"all {n} cases pass" if not bad else f"{bad} case(s) FAILED")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="192.168.1.124")
    ap.add_argument("--root", default=r"C:\Games\Quake2Complete")
    ap.add_argument("--console", nargs="*", metavar="LOG", default=None,
                    help="judge from Quake II's own console lines in these logs instead of the box's configs")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.console is not None:
        return console(a.console)
    try:
        texts = asyncio.run(fetch(a.host, a.root))
    except Exception as e:                          # noqa: BLE001
        print(f"!!! could not read Quake II's configs on {a.host}: {type(e).__name__}: {e}")
        return 2
    eff, src, notes, init = walk(lambda n: texts.get(n))
    return report(eff, src, notes, init)


if __name__ == "__main__":
    sys.exit(main())
