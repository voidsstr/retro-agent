#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""gen_exports.py - exports.txt -> out/mglx.def and out/stubs.c (plan sections 4.1-4.3, 5.1).

Part of mglx (voodoo-cleanroom/minigl), MIT licence: see README.md.

  gen_exports.py --mode normal|partial|skeleton --out OUT --built FILE [FILE ...]

--built names the src/ files this build compiles (the Makefile passes them). Then:
  out/mglx.def  every numbered row of exports.txt, as  name = name@pop @ordinal, under
                LIBRARY "OPENGL32.dll". The six "-" rows are not exported.
  out/stubs.c   - mgl_build_mode, the line the log writes after its first;
                - a loud stub (plan section 4.3) for every exported name whose owner is
                  "stub", or whose owner is not built: it pops the right bytes, returns 0,
                  logs "!!! STUB <name>" on its first call and counts every call. A name
                  that src/mgl.h declares keeps that prototype; any other gets
                  "unsigned int MGLAPI name(unsigned int a0, ...)" with pop/4 arguments;
                - the same for the six extension names of owners not built;
                - for each internal function of an owner not built, a fallback: loud,
                  except emit_pkt.c's, which are quiet (without emit_pkt.c step C is
                  simply off). The functions are the @owner blocks of src/mgl.h and of a
                  work package's own header (src/mgl_tex.h, src/mgl_pkt.h: every other
                  src/mgl_*.h that has @owner blocks);
                - mgl_ext_lookup(), wglGetProcAddress's table: the six extension names,
                  then each "#alias <name> <function>" line of exports.txt, which answers
                  one more name with a "-" row's function (3DFX_set_global_palette:
                  3dfx's builds answer the extension's own name, and Hexen II asks for it).

Modes:
  normal    every module of plan section 5.1 must be built (emit_pkt.c and emit_x87.S are
            optional); otherwise this fails and says which are missing.
  partial   whatever is built; the rest is loud stubs (a build for work in progress).
  skeleton  only dll.c, log.c and mem.c (WP0): every GL and wgl export is a loud stub.

A module that defines a name exports.txt still calls "stub" fails at the link (a duplicate
definition): give the name its owner in exports.txt first. Output files are rewritten only
when their content changes.
"""
import argparse
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# plan section 5.1: every file that may own a name
WP0_FILES = ("dll.c", "log.c", "mem.c")
REQUIRED = WP0_FILES + ("wgl.c", "window.c", "state.c", "matrix.c", "ident.c", "combine.c",
                        "vtx.c", "xform.c", "clip.c", "emit_api.c", "tex.c", "texconv.c",
                        "texmem.c", "lfb.c")
OPTIONAL = ("emit_pkt.c", "emit_x87.S")
OWNERS = REQUIRED + OPTIONAL
EXPORT_COUNT = 368
EXT_COUNT = 6
ALIAS_COUNT = 1             # 3DFX_set_global_palette (plan section 4.2)

# emit_pkt.c absent: step C is off, quietly (plan section 3.2)
QUIET = {
    "mgl_emit_pkt": "    (void)c; (void)prim; (void)s; (void)n;\n    return 0;\n",
    "mgl_pkt_attach": "    c->em.tp = 0;\n",
    "mgl_pkt_detach": "    c->em.tp = 0;\n",
    "mgl_pkt_sync": "    (void)c;\n",
}

ROW_RE = re.compile(r"^(\d+|-)\s+([A-Za-z_]\w*)@(\d+)\s+(\S+)\s*$")
# "#alias <name> <function>": a comment to every other reader of exports.txt
ALIAS_LINE_RE = re.compile(r"^#alias(\s|$)")
ALIAS_RE = re.compile(r"^#alias\s+(\w+)\s+([A-Za-z_]\w*)\s*$")
GLPROTO_RE = re.compile(r"^\s*([A-Za-z_][\w\s\*]*?)\s*\bMGLAPI\s+(\w+)\s*\(([^()]*)\)\s*;")
INTPROTO_RE = re.compile(r"^\s*([A-Za-z_][\w\s\*]*?)\s*\b(mgl_\w+)\s*\(([^()]*)\)\s*"
                         r"(?:MGL_PRINTF\s*\([^()]*\)\s*)?;", re.M)
OWNER_RE = re.compile(r"/\*\s*@owner\s+(\S+)")
END_RE = re.compile(r"/\*\s*@end\s*\*/")


class GenError(Exception):
    pass


def read_exports(path):
    """[(ordinal or None, name, pop, owner)] in file order."""
    rows = []
    for lineno, line in enumerate(Path(path).read_text().splitlines(), 1):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        m = ROW_RE.match(s)
        if not m:
            raise GenError("%s:%d: not a row: %r" % (path, lineno, line))
        ordv = None if m.group(1) == "-" else int(m.group(1))
        rows.append((ordv, m.group(2), int(m.group(3)), m.group(4)))
    return rows


def read_aliases(path):
    """[(name, function)] from the "#alias <name> <function>" lines, in file order."""
    aliases = []
    for lineno, line in enumerate(Path(path).read_text().splitlines(), 1):
        s = line.strip()
        if not ALIAS_LINE_RE.match(s):
            continue
        m = ALIAS_RE.match(s)
        if not m:
            raise GenError("%s:%d: not an alias line '#alias <name> <function>': %r"
                           % (path, lineno, line))
        aliases.append((m.group(1), m.group(2)))
    return aliases


def check_aliases(rows, aliases):
    """each alias is a new name for a "-" row's function"""
    names = {r[1] for r in rows}
    ext = {r[1] for r in rows if r[0] is None}
    seen = set()
    for name, target in aliases:
        if name in names:
            raise GenError("exports.txt: the alias %s is also a row's name" % name)
        if name in seen:
            raise GenError("exports.txt: the alias %s is given twice" % name)
        if target not in ext:
            raise GenError("exports.txt: the alias %s names %s, which is not a \"-\" row"
                           % (name, target))
        seen.add(name)
    if len(aliases) != ALIAS_COUNT:
        raise GenError("exports.txt has %d alias line(s), not %d" % (len(aliases), ALIAS_COUNT))


def check_exports(rows):
    exported = [r for r in rows if r[0] is not None]
    ext = [r for r in rows if r[0] is None]
    names = [r[1] for r in rows]
    if len(set(names)) != len(names):
        dup = sorted({n for n in names if names.count(n) > 1})
        raise GenError("exports.txt names a function twice: %s" % ", ".join(dup))
    if len(exported) != EXPORT_COUNT:
        raise GenError("exports.txt has %d exported rows, not %d" % (len(exported), EXPORT_COUNT))
    order = sorted(r[1] for r in exported)
    for ordv, name, _pop, _owner in exported:
        if order.index(name) + 1 != ordv:
            raise GenError("exports.txt: %s has ordinal %d; its place in ASCII order makes it %d"
                           % (name, ordv, order.index(name) + 1))
    if len(ext) != EXT_COUNT:
        raise GenError("exports.txt has %d extension rows, not %d" % (len(ext), EXT_COUNT))
    for ordv, name, pop, owner in rows:
        if pop % 4:
            raise GenError("exports.txt: %s@%d - a stdcall pop is a multiple of 4" % (name, pop))
        if owner != "stub" and owner not in OWNERS:
            raise GenError("exports.txt: %s is owned by %r, which is not a file of plan section "
                           "5.1" % (name, owner))
        if ordv is None and owner == "stub":
            raise GenError("exports.txt: the extension %s has no owner" % name)


def strip_glue(text):
    """mgl.h without its #ifdef MGL_WIN32_GLUE blocks (nesting-aware)."""
    out, depth, skip_at = [], 0, None
    for line in text.splitlines():
        s = line.strip()
        if re.match(r"#\s*if(n?def)?\b", s):
            depth += 1
            if skip_at is None and re.match(r"#\s*ifdef\s+MGL_WIN32_GLUE\b", s):
                skip_at = depth
                continue
        elif re.match(r"#\s*endif\b", s):
            if skip_at is not None and depth == skip_at:
                skip_at = None
                depth -= 1
                continue
            depth -= 1
        if skip_at is None:
            out.append(line)
    return "\n".join(out)


def strip_comments(text):
    return re.sub(r"/\*.*?\*/", " ", text, flags=re.S)


def param_bytes(params):
    """The stack bytes of a C parameter list (GL types; no function pointers)."""
    params = params.strip()
    if params in ("", "void"):
        return 0
    total = 0
    for p in params.split(","):
        p = p.strip()
        if p == "...":
            raise GenError("variadic parameter list")
        if "*" in p or "[" in p:
            total += 4
            continue
        words = p.split()
        base = words[-2] if len(words) >= 2 else words[0]
        total += 8 if base in ("GLdouble", "GLclampd", "double") else 4
    return total


def param_names(params):
    params = params.strip()
    if params in ("", "void"):
        return []
    names = []
    for p in params.split(","):
        m = re.search(r"(\w+)\s*(\[[^\]]*\])?\s*$", p.strip())
        names.append(m.group(1))
    return names


def read_header(path, required=True):
    """(gl, internal): gl maps a GL entry point the header declares outside the glue to
    (ret, params); internal maps an owner file to [(ret, name, params)]. A header that is
    not required may have no @owner blocks at all (then internal is empty)."""
    text = Path(path).read_text()
    nonglue = strip_glue(text)
    gl = {}
    for line in strip_comments(nonglue).splitlines():
        m = GLPROTO_RE.match(line)
        if m:
            gl[m.group(2)] = (" ".join(m.group(1).split()), m.group(3).strip())
    internal = {}
    marks = [(m.start(), m.group(1)) for m in OWNER_RE.finditer(text)]
    end = END_RE.search(text)
    if not marks and not required:
        return gl, internal
    if not marks or end is None:
        raise GenError("%s has no @owner blocks or no @end marker" % path)
    for pos, owner in marks:
        if owner not in OWNERS and owner != "stubs.c":
            raise GenError("%s: @owner %s is not a file of plan section 5.1" % (path, owner))
        if pos > end.start():
            raise GenError("%s: @owner %s comes after the @end marker" % (path, owner))
    for i, (pos, owner) in enumerate(marks):
        stop = marks[i + 1][0] if i + 1 < len(marks) else end.start()
        block = strip_comments(text[pos:stop].split("*/", 1)[1] if "*/" in text[pos:stop]
                               else text[pos:stop])
        funcs = []
        for m in INTPROTO_RE.finditer(block):
            funcs.append((" ".join(m.group(1).split()), m.group(2), m.group(3).strip()))
        internal.setdefault(owner, []).extend(funcs)
    return gl, internal


def stub_def(name, pop, gl):
    if name in gl:
        ret, params = gl[name]
        sig = "%s MGLAPI %s(%s)" % (ret, name, params)
        retline = "" if ret == "void" else "    return 0;\n"
    else:
        n = pop // 4
        args = ", ".join("unsigned int a%d" % i for i in range(n)) or "void"
        sig = "unsigned int MGLAPI %s(%s)" % (name, args)
        retline = "    return 0;\n"
    return "%s\n{\n    mgl_stub(\"%s\");\n%s}\n" % (sig, name, retline)


def fallback_def(ret, name, params, owner, shared=True):
    """shared: declared in src/mgl.h (called from outside the owner's package). Only those
    of emit_pkt.c are quiet; a package header's functions are called inside the package,
    and a call to one whose owner was not built is a fault, so its fallback is loud."""
    if "..." in params:
        raise GenError("%s (%s) is variadic: it cannot be stubbed - %s must be built"
                       % (name, owner, owner))
    if owner == "emit_pkt.c" and shared:
        if name not in QUIET:
            raise GenError("emit_pkt.c's %s has no quiet fallback in gen_exports.py" % name)
        body = QUIET[name]
    else:
        voids = "".join("    (void)%s;\n" % p for p in param_names(params))
        body = voids + "    mgl_stub(\"%s (%s not built)\");\n" % (name, owner)
        if ret != "void":
            body += "    return 0;\n"
    return "%s %s(%s)\n{\n%s}\n" % (ret, name, params, body)


def write_if_changed(path, text):
    path = Path(path)
    if path.exists() and path.read_text() == text:
        return False
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text)
    tmp.replace(path)
    return True


def generate(mode, built, out, exports=HERE / "exports.txt", header=HERE / "src" / "mgl.h"):
    rows = read_exports(exports)
    check_exports(rows)
    aliases = read_aliases(exports)
    check_aliases(rows, aliases)
    gl, internal = read_header(header)
    # a work package's own header (src/mgl_tex.h, src/mgl_pkt.h; mgl.h's rules)
    seen = {name: owner for owner, funcs in internal.items() for _r, name, _p in funcs}
    private = set()
    pkg_headers = []
    for extra in sorted(Path(header).parent.glob("mgl_*.h")):
        _gl, more = read_header(extra, required=False)
        if more:
            pkg_headers.append(extra.name)
        for owner, funcs in more.items():
            for ret, name, params in funcs:
                if name in seen:
                    raise GenError("%s declares %s, which %s already declares (owner %s)"
                                   % (extra.name, name, Path(header).name, seen[name]))
                seen[name] = owner
                private.add(name)
                internal.setdefault(owner, []).append((ret, name, params))
    built = {Path(b).name for b in built}

    missing_wp0 = [f for f in WP0_FILES if f not in built]
    if missing_wp0:
        raise GenError("not built: %s - every build compiles dll.c, log.c and mem.c"
                       % ", ".join(missing_wp0))
    if mode == "skeleton":
        built = set(WP0_FILES)
    absent = [f for f in OWNERS if f not in built]
    absent_required = [f for f in REQUIRED if f not in built]
    if mode == "normal" and absent_required:
        raise GenError("not built: %s - a normal build needs every module of plan section 5.1; "
                       "use PARTIAL=1 for loud stubs in their place, or SKELETON=1"
                       % ", ".join(absent_required))

    # the declared prototypes must agree with exports.txt's pops
    for ordv, name, pop, owner in rows:
        if name in gl:
            got = param_bytes(gl[name][1])
            if got != pop:
                raise GenError("src/mgl.h declares %s with %d bytes of arguments; exports.txt "
                               "says @%d" % (name, got, pop))
        elif owner != "stub" and not name.startswith("wgl"):
            raise GenError("exports.txt gives %s to %s, but src/mgl.h does not declare it"
                           % (name, owner))
        elif owner != "stub" and name.startswith("wgl") and ordv is None:
            raise GenError("src/mgl.h does not declare the extension %s" % name)

    if mode == "skeleton":
        build_mode = "!!! SKELETON build: every GL and wgl export is a loud stub"
    elif mode == "partial" and absent_required:
        build_mode = "!!! PARTIAL build: not built: " + ", ".join(absent_required)
        if "emit_pkt.c" not in built:
            build_mode += "; emit_pkt.c not built - step C off"
    elif "emit_pkt.c" not in built:
        build_mode = "build: emit_pkt.c not built - step C off"
    else:
        build_mode = ""

    stubbed = [r for r in rows if r[0] is not None and (r[3] == "stub" or r[3] not in built)]
    ext_stubbed = [r for r in rows if r[0] is None and r[3] not in built]
    lines = [
        "/* SPDX-License-Identifier: MIT */",
        "/* out/stubs.c - GENERATED by gen_exports.py (mode %s) from exports.txt and src/mgl.h."
        % mode,
        " * Do not edit: change exports.txt, or build the module that owns a name.",
        " * %d loud stub(s), %d extension stub(s). */" % (len(stubbed), len(ext_stubbed)),
        "#include \"mgl.h\"",
    ] + ["#include \"%s\"" % h for h in pkg_headers] + [
        "",
        "const char mgl_build_mode[] = \"%s\";" % build_mode,
        "",
        "/* ---- loud stubs (plan section 4.3) ---------------------------------------------- */",
    ]
    for _ordv, name, pop, _owner in stubbed:
        lines.append(stub_def(name, pop, gl))
    lines.append("/* ---- the extension names of owners not built ----------------------------- */")
    for _ordv, name, pop, _owner in ext_stubbed:
        lines.append(stub_def(name, pop, gl))
    lines.append("/* ---- internal functions of owners not built ------------------------------ */")
    nfall = 0
    for owner in OWNERS:
        if owner in built:
            continue
        for ret, name, params in internal.get(owner, []):
            lines.append(fallback_def(ret, name, params, owner, name not in private))
            nfall += 1
    ext = [r for r in rows if r[0] is None]
    lines.append("/* ---- wglGetProcAddress's table (plan section 4.2) -------------------------- */")
    lines.append("MglFn mgl_ext_lookup(const char *name)\n{")
    lines.append("    static const struct { const char *name; MglFn fn; } t[] = {")
    for _ordv, name, _pop, _owner in ext:
        lines.append("        { \"%s\", (MglFn)%s }," % (name, name))
    for name, target in aliases:
        lines.append("        { \"%s\", (MglFn)%s },     /* #alias */" % (name, target))
    lines.append("    };")
    lines.append("    unsigned i;")
    lines.append("    if (!name)\n        return 0;")
    lines.append("    for (i = 0; i < sizeof t / sizeof t[0]; i++)")
    lines.append("        if (mgl_strcmp(name, t[i].name) == 0)\n            return t[i].fn;")
    lines.append("    return 0;\n}")
    stubs = "\n".join(lines) + "\n"

    exported = sorted((r for r in rows if r[0] is not None), key=lambda r: r[0])
    deflines = ["; out/mglx.def - GENERATED by gen_exports.py from exports.txt. Do not edit.",
                "LIBRARY \"OPENGL32.dll\"", "EXPORTS"]
    for ordv, name, pop, _owner in exported:
        deflines.append("    %s = %s@%d @%d" % (name, name, pop, ordv))
    deftext = "\n".join(deflines) + "\n"

    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    write_if_changed(out / "mglx.def", deftext)
    write_if_changed(out / "stubs.c", stubs)
    return {"mode": mode, "stubs": len(stubbed), "ext_stubs": len(ext_stubbed),
            "fallbacks": nfall, "absent": absent, "build_mode": build_mode, "aliases": aliases}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--mode", choices=("normal", "partial", "skeleton"), default="normal")
    ap.add_argument("--out", default=str(HERE / "out"))
    ap.add_argument("--exports", default=str(HERE / "exports.txt"))
    ap.add_argument("--header", default=str(HERE / "src" / "mgl.h"))
    ap.add_argument("--built", nargs="*", default=[])
    a = ap.parse_args(argv)
    try:
        r = generate(a.mode, a.built, a.out, a.exports, a.header)
    except GenError as e:
        print("gen_exports.py: " + str(e), file=sys.stderr)
        return 1
    print("gen_exports.py: mode %s, %d loud stub(s), %d extension stub(s), %d fallback(s)%s"
          % (r["mode"], r["stubs"], r["ext_stubs"], r["fallbacks"],
             (", not built: " + " ".join(r["absent"])) if r["absent"] else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
