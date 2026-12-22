#!/usr/bin/env python3
"""Make glsigs.txt, mglspy's signature table, from mingw-w64's public-domain GL/gl.h.

    python3 mkglsigs.py [/usr/share/mingw-w64/include/GL/gl.h] > glsigs.txt

Run once (2026-12-22) and kept: glsigs.txt is the source gen.py reads. This script stays so the
inference rules are written down, and tests/python/test_mglspy.py checks that the table is still
exactly what the header and these rules make - so a hand edit to glsigs.txt goes into this
script too (a rule, or HAND_ROWS), and the two never drift apart.

gl.h gives the 336 core GL 1.1 prototypes. The rows gl.h does not have (DllInitialize, the six
Glmf* metafile entries, glDebugEntry, the 24 wgl* functions and the six extension names of
minigl/exports.txt) are written out below in HAND_ROWS. Their argument lists are the Win32
SDK's (wingdi.h) for wgl*, and raw dwords where only the stack pop is known (Glmf*,
glDebugEntry).

Row format and types: ../g2rec/README.md "Signature tables".
"""
import re
import sys

GL_H = "/usr/share/mingw-w64/include/GL/gl.h"

SCALAR = {
    "GLenum": "ge", "GLboolean": "b", "GLbitfield": "x", "GLbyte": "i8", "GLubyte": "u8",
    "GLshort": "i16", "GLushort": "u16", "GLint": "i", "GLsizei": "i", "GLuint": "u",
    "GLfloat": "f", "GLclampf": "f", "GLdouble": "d", "GLclampd": "d",
}
ELEM = {
    "GLfloat": "f", "GLclampf": "f", "GLdouble": "d", "GLint": "i", "GLuint": "u",
    "GLshort": "s", "GLushort": "us", "GLbyte": "b", "GLubyte": "ub", "GLboolean": "ub",
}
RET = {"void": "void", "GLboolean": "b", "GLenum": "ge", "GLint": "i", "GLuint": "u",
       "const GLubyte *": "p"}

# image arguments: md5 of the pixels the game hands over, sized by the tracked unpack state
IMG = {("glTexImage1D", "pixels"), ("glTexImage2D", "pixels"), ("glTexSubImage1D", "pixels"),
       ("glTexSubImage2D", "pixels"), ("glDrawPixels", "pixels"), ("glBitmap", "bitmap"),
       ("glPolygonStipple", "mask")}
# array arguments whose length is another argument
COUNT_ARG = {("glDeleteTextures", "textures"): "n", ("glPrioritizeTextures", "textures"): "n",
             ("glPrioritizeTextures", "priorities"): "n", ("glAreTexturesResident", "textures"): "n",
             ("glPixelMapfv", "values"): "mapsize", ("glPixelMapuiv", "values"): "mapsize",
             ("glPixelMapusv", "values"): "mapsize"}
FIXED = {"glLoadMatrixf": 16, "glLoadMatrixd": 16, "glMultMatrixf": 16, "glMultMatrixd": 16,
         "glClipPlane": 4, "glEdgeFlagv": 1, "glRectfv": 2, "glRectdv": 2, "glRectiv": 2,
         "glRectsv": 2}

GEOM = re.compile(r"^gl(Vertex\d|Begin$|End$|EvalCoord|EvalPoint|EvalMesh|ArrayElement$|"
                  r"DrawArrays$|DrawElements$|Rect[dfis]v?$|CallLists?$)")
ATTR = re.compile(r"^gl(Color[34]|TexCoord\d|Normal3|Index(d|f|i|s|ub)v?$|EdgeFlagv?$|Material)")
TEX = re.compile(r"^gl(TexImage|TexSubImage|CopyTex|DeleteTextures$|GenTextures$|"
                 r"PrioritizeTextures$)")
DRAW = re.compile(r"^gl(Clear$|Finish$|Flush$|DrawPixels$|Bitmap$|CopyPixels$|Accum$)")
QUERY = re.compile(r"^gl(Get|Is[A-Z]|AreTexturesResident$|ReadPixels$|RenderMode$|"
                   r"FeedbackBuffer$|SelectBuffer$|GenLists$)")

HAND_ROWS = """\
DllInitialize@12 misc b hinst:h reason:u reserved:p
GlmfBeginGlsBlock@4 misc b a0:raw
GlmfCloseMetaFile@4 misc b a0:raw
GlmfEndGlsBlock@4 misc b a0:raw
GlmfEndPlayback@4 misc b a0:raw
GlmfInitPlayback@12 misc b a0:raw a1:raw a2:raw
GlmfPlayGlsRecord@16 misc b a0:raw a1:raw a2:raw a3:raw
glDebugEntry@8 misc b a0:raw a1:raw
wglChoosePixelFormat@8 setup i hdc:h pfd:pfd
wglCopyContext@12 setup b src:h dst:h mask:x
wglCreateContext@4 setup h hdc:h
wglCreateLayerContext@8 setup h hdc:h layer:i
wglDeleteContext@4 setup b hglrc:h
wglDescribeLayerPlane@20 setup b hdc:h format:i layer:i bytes:u lpd:out
wglDescribePixelFormat@16 setup i hdc:h format:i bytes:u pfd:out
wglGetCurrentContext@0 setup h
wglGetCurrentDC@0 setup h
wglGetDefaultProcAddress@4 setup p name:s
wglGetLayerPaletteEntries@20 setup i hdc:h layer:i start:i n:i colors:out
wglGetPixelFormat@4 setup i hdc:h
wglGetProcAddress@4 setup p name:s
wglMakeCurrent@8 setup b hdc:h hglrc:h
wglRealizeLayerPalette@12 setup b hdc:h layer:i realize:b
wglSetLayerPaletteEntries@20 setup i hdc:h layer:i start:i n:i colors:p
wglSetPixelFormat@12 setup b hdc:h format:i pfd:pfd
wglShareLists@8 setup b hglrc1:h hglrc2:h
wglSwapBuffers@4 swap b hdc:h
wglSwapLayerBuffers@8 setup b hdc:h planes:x
wglUseFontBitmapsA@16 setup b hdc:h first:u count:u base:u
wglUseFontBitmapsW@16 setup b hdc:h first:u count:u base:u
wglUseFontOutlinesA@32 setup b hdc:h first:u count:u base:u deviation:f extrusion:f format:i gmf:out
wglUseFontOutlinesW@32 setup b hdc:h first:u count:u base:u deviation:f extrusion:f format:i gmf:out
wglSwapIntervalEXT@4 setup b interval:i
glColorTableEXT@24 tex void target:ge internalformat:ge width:i format:ge type:ge table:img
glSelectTextureSGIS@4 state void target:ge
glMTexCoord2fSGIS@12 attr void target:ge s:f t:f
glMTexCoord2fvSGIS@8 attr void target:ge v:arr:f:2
gl3DfxSetPaletteEXT@4 tex void pal:img
"""


def pointer_type(fn, raw, name, prev):
    const = raw.strip().startswith("const")
    t = raw.replace("const", "").strip()
    stars = t.count("*")
    base = t.replace("*", "").strip()
    if (fn, name) in IMG:
        return "img"
    if not const or stars > 1:
        return "out"
    if base in ("GLvoid", "void"):
        return "p"
    el = ELEM.get(base)
    if el is None:
        raise SystemExit("mkglsigs: %s: unknown pointer element %r" % (fn, base))
    if (fn, name) in COUNT_ARG:
        return "arr:%s:@%s" % (el, COUNT_ARG[(fn, name)])
    if fn in FIXED:
        return "arr:%s:%d" % (el, FIXED[fn])
    if name == "params" and "pname" in prev:
        return "pv:%s" % el
    if fn.startswith(("glMap1", "glMap2")):
        return "p"
    m = re.search(r"(\d)(b|s|i|f|d|ub|us|ui)v$", fn)
    if m:
        return "arr:%s:%s" % (el, m.group(1))
    if re.match(r"^glIndex(d|f|i|s|ub)v$", fn):
        return "arr:%s:1" % el
    raise SystemExit("mkglsigs: %s(%s %s): no rule gives this array a length" % (fn, raw, name))


def klass(fn):
    for rx, k in ((GEOM, "geom"), (ATTR, "attr"), (TEX, "tex"), (DRAW, "draw"), (QUERY, "query")):
        if rx.search(fn):
            return k
    return "state"


def rows_from_header(text):
    out = []
    for m in re.finditer(r"WINGDIAPI\s+(.+?)\s*APIENTRY\s+(gl\w+)\s*\(([^)]*)\)\s*;", text):
        ret, fn, params = m.group(1).strip(), m.group(2), m.group(3).strip()
        if ret not in RET:
            raise SystemExit("mkglsigs: %s: unknown return type %r" % (fn, ret))
        args, pop, prev = [], 0, []
        if params and params != "void":
            for p in params.split(","):
                p = p.strip()
                pm = re.match(r"^(.*?)(\w+)$", p)
                raw, name = pm.group(1).strip(), pm.group(2)
                if "*" in raw:
                    t = pointer_type(fn, raw, name, prev)
                    size = 4
                else:
                    t = SCALAR.get(raw.replace("const ", "").strip())
                    if t is None:
                        raise SystemExit("mkglsigs: %s: unknown scalar %r" % (fn, raw))
                    size = 8 if t == "d" else 4
                args.append("%s:%s" % (name, t))
                prev.append(name)
                pop += size
        out.append((fn, pop, klass(fn), RET[ret], args))
    return out


def main(argv):
    path = argv[1] if len(argv) > 1 else GL_H
    text = open(path, encoding="ascii", errors="replace").read()
    rows = rows_from_header(text)
    names = [r[0] for r in rows]
    if len(set(names)) != len(names):
        raise SystemExit("mkglsigs: %s declares a name twice" % path)
    print("# mglspy signature table: one row per name of voodoo-cleanroom/minigl/exports.txt (368")
    print("# exports and the six extension names wglGetProcAddress answers). gen.py refuses a table")
    print("# whose names or pops differ from that list. Made by mkglsigs.py from mingw-w64's")
    print("# public-domain GL/gl.h plus its HAND_ROWS, 2026-12-22; edited by hand since.")
    print("#")
    print("# Row:  <name>@<pop> <class> <ret> [<arg>:<type> ...]")
    print("#   class  setup misc swap state tex draw geom attr query  (attr: geom inside")
    print("#          glBegin/glEnd, state outside)")
    print("#   types  ../g2rec/README.md \"Signature tables\". mglspy never logs what comes back.")
    for r in HAND_ROWS.splitlines():
        print(r)
    for fn, pop, k, ret, args in rows:
        print(" ".join(["%s@%d" % (fn, pop), k, ret] + args))


if __name__ == "__main__":
    main(sys.argv)
