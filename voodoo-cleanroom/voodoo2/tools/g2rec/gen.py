#!/usr/bin/env python3
"""Generate a recorder DLL's tables, stubs and .def files from its signature table.

    python3 gen.py g2rec  sigs.txt   ../g2shot/exports.txt  <outdir>
    python3 gen.py mglspy glsigs.txt ../../../minigl/exports.txt <outdir>

One generator serves both recorders (README.md):
  g2rec   a glide2x.dll: the 163 exports of 3dfx's glide2x 3.02.02 (../g2shot/exports.txt).
          Proxy mode forwards to G2NEXT.DLL through its import table; fake mode (-DG2REC_FAKE)
          answers itself (g2rec_fake.h) and imports nothing but KERNEL32 and USER32.
  mglspy  a GL shim: the 368 exports of minigl/exports.txt at the same ordinals, and the six
          extension names its wglGetProcAddress answers. It forwards to the MiniGL named by
          MGLSPY_NEXT, loaded at the first call.

Writes into <outdir>:
  <tool>.c       the tables (names, pops, classes, argument types, targets) and the includes of
                 the hand-written runtime (rec_rt.h, rec_core.h) and the tool's hooks
  stubs.s        one stub per name. A "tail" stub logs and jumps to the target, so the target
                 runs on the caller's own stack; a "through" stub calls the target and calls
                 rt_leave() afterwards (what came back, the frame counter, mglspy's substitution
                 of its own wrappers). Plus one `xor eax,eax; ret N` per stack pop N: the
                 answer of a fake function, or of a name the next DLL lacks.
  <tool>.def     the exports
  g2next.def     (g2rec) G2NEXT.DLL's import library, for dlltool

Refused, so a mistake cannot become a DLL: a name the export list lacks or does not have, a
pop that differs, argument sizes that do not add up to the pop, an unknown class or type, an
array length that names no earlier argument.
"""
import hashlib
import re
import struct
import sys

CLASSES = {"setup": "C_SETUP", "misc": "C_MISC", "swap": "C_SWAP", "state": "C_STATE",
           "tex": "C_TEX", "draw": "C_DRAW", "geom": "C_DRAW", "lfb": "C_LFB",
           "query": "C_QUERY", "attr": "C_ATTR"}
RETS = {"void": "R_VOID", "i": "R_I", "u": "R_U", "x": "R_X", "b": "R_B", "f": "R_F",
        "p": "R_P", "a": "R_A", "u16": "R_U16", "h": "R_H", "ge": "R_GE"}
TYPES = {"i": "T_I", "u": "T_U", "x": "T_X", "e": "T_E", "ge": "T_GE", "b": "T_B",
         "u8": "T_U8", "i8": "T_I8", "u16": "T_U16", "i16": "T_I16", "f": "T_F", "d": "T_D",
         "p": "T_P", "h": "T_H", "a": "T_A", "s": "T_S", "fn": "T_FN", "out": "T_OUT",
         "v": "T_V", "vn": "T_VN", "in": "T_IN", "ti": "T_TI", "arr": "T_ARR", "pv": "T_PV",
         "img": "T_IMG", "pfd": "T_PFD", "raw": "T_RAW", "c": "T_C"}
ELEMS = {"f": "E_F", "d": "E_D", "i": "E_I", "u": "E_U", "s": "E_S", "us": "E_US", "b": "E_B",
         "ub": "E_UB"}
FLAGS = ("!fake", "!through")
NAME_RE = re.compile(r"^(_{0,2}[A-Za-z][A-Za-z0-9_]*)@(\d+)$")
# mglspy calls these two through the recorder: the frame counter, and the substitution of its own
# wrappers for the extension names. Everything else is a tail stub: the MiniGL runs on the
# game's own stack, exactly as without the shim.
MGLSPY_THROUGH = {"wglSwapBuffers", "wglGetProcAddress"}


class Row:
    def __init__(self, export, pop, cls, ret, args, flags, lineno):
        self.export, self.pop, self.cls, self.ret = export, pop, cls, ret
        self.args, self.flags, self.lineno = args, flags, lineno   # args: [(name, type, spec)]

    @property
    def name(self):
        """The name as logged: no stdcall decoration, one leading underscore less (MSVC adds
        one to every C name: _grFoo@4 is grFoo; __pciFetchRegister@16 is _pciFetchRegister)."""
        n = self.export.split("@")[0]
        return n[1:] if n.startswith("_") else n

    @property
    def cname(self):
        return re.sub(r"\W", "_", self.name)


def parse_type(fn, spec, argnames):
    """`f`, `arr:f:3`, `arr:u:@n`, `pv:f` -> (type, elem, count) as C constant expressions.
    (`vn` and `in` are resolved by load_sigs, which knows the earlier arguments' types.)"""
    parts = spec.split(":")
    t = parts[0]
    if t not in TYPES or t in ("vn", "in"):
        raise SystemExit("gen.py: %s: unknown type %r" % (fn, spec))
    if t == "arr":
        if len(parts) != 3 or parts[1] not in ELEMS:
            raise SystemExit("gen.py: %s: bad array type %r (arr:<elem>:<n|@arg>)" % (fn, spec))
        if parts[2].startswith("@"):
            if parts[2][1:] not in argnames:
                raise SystemExit("gen.py: %s: %r names no earlier argument" % (fn, spec))
            cnt = "128 + %d" % argnames.index(parts[2][1:])
        else:
            n = int(parts[2])
            if not 0 < n < 128:
                raise SystemExit("gen.py: %s: array length %d out of range" % (fn, n))
            cnt = str(n)
        return "T_ARR", ELEMS[parts[1]], cnt
    if t == "pv":
        if len(parts) != 2 or parts[1] not in ELEMS:
            raise SystemExit("gen.py: %s: bad pname-array type %r (pv:<elem>)" % (fn, spec))
        if "pname" not in argnames:
            raise SystemExit("gen.py: %s: pv needs an earlier argument named pname" % fn)
        return "T_PV", ELEMS[parts[1]], "128 + %d" % argnames.index("pname")
    if len(parts) != 1:
        raise SystemExit("gen.py: %s: unknown type %r" % (fn, spec))
    return TYPES[t], "0", "0"


def load_sigs(path):
    rows = []
    for lineno, line in enumerate(open(path, encoding="ascii"), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        tok = line.split()
        m = NAME_RE.match(tok[0])
        if not m or len(tok) < 3:
            raise SystemExit("gen.py: %s:%d: not a row: %r" % (path, lineno, line))
        export, pop = tok[0], int(m.group(2))
        cls, ret = tok[1], tok[2]
        if cls not in CLASSES:
            raise SystemExit("gen.py: %s:%d: unknown class %r" % (path, lineno, cls))
        if ret not in RETS:
            raise SystemExit("gen.py: %s:%d: unknown return type %r" % (path, lineno, ret))
        args, flags = [], []          # args: (name, spec, (type, elem, count))
        for t in tok[3:]:
            if t.startswith("!"):
                if t not in FLAGS:
                    raise SystemExit("gen.py: %s:%d: unknown flag %r" % (path, lineno, t))
                flags.append(t)
                continue
            if ":" not in t:
                raise SystemExit("gen.py: %s:%d: argument %r has no type" % (path, lineno, t))
            an, spec = t.split(":", 1)
            names = [a[0] for a in args]
            if an in names:
                raise SystemExit("gen.py: %s:%d: argument %r twice" % (path, lineno, an))
            if spec in ("vn", "in"):
                cs = [i for i, a in enumerate(args) if a[1] == "c"]
                if not cs:
                    raise SystemExit("gen.py: %s:%d: %s needs an earlier count (:c)" % (path, lineno, an))
                if spec == "vn":
                    ins = [i for i, a in enumerate(args) if a[1] == "in"]
                    conv = ("T_VN", str(ins[-1] + 1) if ins else "0", "128 + %d" % cs[-1])
                else:
                    conv = ("T_IN", "0", "128 + %d" % cs[-1])
            else:
                conv = parse_type("%s:%d %s" % (path, lineno, export), spec, names)
            args.append((an, spec, conv))
        size = sum(8 if a[1] == "d" else 4 for a in args)
        if size != pop:
            raise SystemExit("gen.py: %s:%d: %s: arguments take %d bytes, the pop is %d"
                             % (path, lineno, export, size, pop))
        if len(args) > 16:
            raise SystemExit("gen.py: %s:%d: more than 16 arguments" % (path, lineno))
        rows.append(Row(export, pop, cls, ret, args, flags, lineno))
    if len({r.export for r in rows}) != len(rows):
        raise SystemExit("gen.py: %s names an export twice" % path)
    return rows


def load_g2_exports(path):
    names = []
    for line in open(path, encoding="ascii"):
        line = line.strip()
        if line and not line.startswith("#"):
            if not NAME_RE.match(line):
                raise SystemExit("gen.py: %r is not an export name" % line)
            names.append(line)
    return names


GL_ROW = re.compile(r"^(\d+|-)\s+([A-Za-z_]\w*)@(\d+)\s+(\S+)\s*$")


def load_gl_exports(path):
    """minigl/exports.txt: [(ordinal or None, 'name@pop')]"""
    out = []
    for line in open(path, encoding="ascii"):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        m = GL_ROW.match(s)
        if not m:
            raise SystemExit("gen.py: %s: not a row: %r" % (path, s))
        out.append((None if m.group(1) == "-" else int(m.group(1)), "%s@%s" % (m.group(2), m.group(3))))
    return out


def check_against(rows, exports):
    have = {r.export for r in rows}
    want = set(exports)
    if have != want:
        raise SystemExit("gen.py: the signature table and the export list differ: missing %s, extra %s"
                         % (sorted(want - have)[:8], sorted(have - want)[:8]))


def through(tool, r):
    if tool == "mglspy":
        t = r.name in MGLSPY_THROUGH
    else:
        t = ("!through" in r.flags or r.ret not in ("void", "f")
             or any(a[1] == "out" for a in r.args))
    if t and r.ret == "f":
        # a float comes back in st(0), and rt_leave is a C call: the x87 stack must be empty
        # across it. No row needs this; refuse rather than build a stub that breaks the ABI.
        raise SystemExit("gen.py: %s returns a float and would be called through the recorder"
                         % r.export)
    return t


def fogw_table():
    """fake guFogTableIndexToW: the answer Glide 2 itself gives for entry i, so that a fog table
    a GL builds from it under the fake is the table it builds on the board. Glide answers
    w = 2^(3+e) / (8-m) with e = i>>2 and m = i&3, worked in double and rounded to a float
    once (an interface fact read from the fork's gu.c answer table; the Voodoo 2 spec text gives
    no formula). Entry 5 is 16/7, not the 2.5 a "2 mantissa bits under the exponent" reading
    gives - the fake used that reading until 2026-12-22."""
    return [struct.unpack("<I", struct.pack("<f", (2.0 ** (3 + (i >> 2))) / (8 - (i & 3))))[0]
            for i in range(64)]


def c_file(tool, rows, sigs_md5, order):
    up = tool.upper()
    L = ["/* %s.c - generated by voodoo-cleanroom/voodoo2/tools/g2rec/gen.py from its signature" % tool,
         "   table; do not edit (README.md). */",
         '#define RT_TOOL "%s"' % tool,
         '#define RT_ENV(s) "%s_" s' % up,
         "#define RT_N %d" % len(rows)]
    if tool == "mglspy":
        L.append("#define RT_NEXPORT %d" % sum(1 for r in rows if order[r.export] is not None))
    L += ['#include "rec_rt.h"', "enum {"]
    for i, r in enumerate(rows):
        L.append("    I_%s = %d," % (r.cname, i))
    L += ["};", 'static const char rt_sigs_md5[] = "%s";' % sigs_md5]
    if tool == "g2rec":
        L.append('#include "g2rec_fake.h"')
    for i, r in enumerate(rows):
        if r.args:
            L.append("static const rt_u8 rt_ty_%d[] = { %s };" % (i, ", ".join(
                "%s, %s, %s" % a[2] for a in r.args)))
    L.append("static const rt_fn rt_fns[RT_N] = {")
    for i, r in enumerate(rows):
        L.append('    { "%s", %d, %s, %s, %d, %s, %s },' % (
            r.name, r.pop, CLASSES[r.cls], "M_THROUGH" if through(tool, r) else "M_TAIL",
            len(r.args), RETS[r.ret], "rt_ty_%d" % i if r.args else "0"))
    L.append("};")
    pops = sorted({r.pop for r in rows})
    for p in pops:
        L.append("void rt_ret_%d(void);" % p)
    if tool == "g2rec":
        L.append("#ifdef G2REC_FAKE")
        L.append("static void *const rt_fake[RT_N] = {")
        for r in rows:
            L.append("    (void *)%s," % ("fk_" + r.cname if "!fake" in r.flags else "rt_ret_%d" % r.pop))
        L.append("};")
        L.append("#else")
        for i, r in enumerate(rows):
            # dlltool names an import's slot __imp_ + "_" + the .def name (see ../g2shot/gen.py)
            L.append('extern void *rt_imp_%d __asm__("__imp__%s");' % (i, r.export))
        L.append("static void *const *const rt_slot[RT_N] = {")
        L += ["    &rt_imp_%d," % i for i in range(len(rows))]
        L.append("};")
        L.append("#endif")
    else:
        L.append("static void *const rt_missing[RT_N] = {")
        L += ["    (void *)rt_ret_%d," % r.pop for r in rows]
        L.append("};")
        # mglspy hands its own stubs out of wglGetProcAddress
        L += ["void rt_s_%d(void);" % i for i in range(len(rows))]
        L.append("static void *const rt_stub[RT_N] = {")
        L += ["    (void *)rt_s_%d," % i for i in range(len(rows))]
        L.append("};")
    L += ['#include "rec_core.h"', '#include "%s_hooks.h"' % tool]
    return "\n".join(L) + "\n"


def stubs(tool, rows):
    L = ["# stubs.s - generated by tools/g2rec/gen.py for %s; do not edit" % tool, "\t.text"]
    # the shared tail: [esp]=idx [esp+4]=caller's return address [esp+8]=the arguments
    L += ["\t.p2align 4",
          "rt_tail:",
          "\tpushl\t%eax",              # a slot for the control word
          "\tfnstcw\t(%esp)",
          "\tleal\t12(%esp), %ecx",     # &args
          "\tpushl\t%ecx",
          "\tcall\t_rt_enter",          # cdecl rt_enter(args, cw, idx) -> target
          "\taddl\t$12, %esp",          # [esp] = the caller's return address again
          "\tjmp\t*%eax"]
    for i, r in enumerate(rows):
        L += ["\t.globl\t_rt_s_%d" % i, "\t.p2align 2", "_rt_s_%d:\t# %s" % (i, r.export),
              "\tpushl\t$%d" % i]
        if not through(tool, r):
            L.append("\tjmp\trt_tail")
            continue
        L += ["\tpushl\t%eax", "\tfnstcw\t(%esp)", "\tleal\t12(%esp), %ecx", "\tpushl\t%ecx",
              "\tcall\t_rt_enter",
              # [esp]=&args [esp+4]=cw [esp+8]=idx [esp+12]=ret [esp+16]=args
              "\tpushl\t%ebp", "\tmovl\t%esp, %ebp"]
        for off in range(20 + r.pop - 4, 19, -4):
            L.append("\tpushl\t%d(%%ebp)" % off)
        L += ["\tcall\t*%eax",
              "\tcmpl\t%ebp, %esp",        # the target popped exactly its declared bytes?
              "\tje\t1f",
              "\tincl\t_rt_popbad",
              "\tmovl\t%ebp, %esp",
              "1:",
              "\tpushl\t%edx",
              "\tpushl\t%edx",             # rt_leave(idx, eax, args, edx)
              "\tleal\t20(%ebp), %ecx",
              "\tpushl\t%ecx",
              "\tpushl\t%eax",
              "\tpushl\t12(%ebp)",
              "\tcall\t_rt_leave",
              "\taddl\t$16, %esp",
              "\tpopl\t%edx",
              "\tpopl\t%ebp",
              "\taddl\t$12, %esp",
              "\tret\t$%d" % r.pop if r.pop else "\tret"]
    for p in sorted({r.pop for r in rows}):
        L += ["\t.globl\t_rt_ret_%d" % p, "\t.p2align 2", "_rt_ret_%d:" % p, "\txorl\t%eax, %eax",
              "\txorl\t%edx, %edx", "\tret\t$%d" % p if p else "\tret"]
    return "\n".join(L) + "\n"


def fake_stubs():
    L = ["# fakestubs.s - generated by tools/g2rec/gen.py; fake mode only", "\t.text",
         "\t.globl\t_fk_guFogTableIndexToW", "\t.p2align 2", "_fk_guFogTableIndexToW:",
         "\tmovl\t4(%esp), %eax", "\tandl\t$63, %eax", "\tflds\tfk_fogw(,%eax,4)", "\tret\t$4",
         "\t.section .rdata,\"dr\"", "\t.p2align 2", "fk_fogw:"]
    t = fogw_table()
    for i in range(0, 64, 8):
        L.append("\t.long\t" + ", ".join("0x%08x" % v for v in t[i:i + 8]))
    return "\n".join(L) + "\n"


# exports g2rec adds to 3dfx's list: (export, the C symbol behind it)
G2_EXTRA = [("_fxV2XGetTransport@4", "g2_xport_get")]


def def_file(tool, rows, order):
    if tool == "g2rec":
        L = ["; generated by tools/g2rec/gen.py - the same names as 3dfx's glide2x.dll",
             "LIBRARY glide2x.dll", "EXPORTS"]
        L += ["    %s = rt_s_%d" % (r.export, i) for i, r in enumerate(rows)]
        # the fork's private transport, not one of 3dfx's exports (g2rec_xport.h, README.md
        # "The transport"); not in G2NEXT.DLL's import library either: it is looked up there
        L += ["    %s = %s" % (name, sym) for name, sym in G2_EXTRA]
    else:
        L = ["; generated by tools/g2rec/gen.py - minigl/exports.txt's names at its ordinals",
             'LIBRARY "mglspy.dll"', "EXPORTS"]
        L += ["    %s = rt_s_%d @%d" % (r.name, i, order[r.export])
              for i, r in enumerate(rows) if order[r.export] is not None]
    return "\n".join(L) + "\n"


def next_def(rows):
    return "\n".join(['; generated by tools/g2rec/gen.py - imports from G2NEXT.DLL',
                      'LIBRARY "G2NEXT.DLL"', "EXPORTS"] + [r.export for r in rows]) + "\n"


def build_model(tool, sigs_path, exports_path):
    rows = load_sigs(sigs_path)
    if tool == "g2rec":
        exports = load_g2_exports(exports_path)
        check_against(rows, exports)
        pos = {n: i for i, n in enumerate(exports)}
        rows.sort(key=lambda r: pos[r.export])          # the export list's own order
        order = {r.export: None for r in rows}
    elif tool == "mglspy":
        ex = load_gl_exports(exports_path)
        check_against(rows, [n for _, n in ex])
        order = {n: o for o, n in ex}
        pos = {n: i for i, (_, n) in enumerate(ex)}
        # exports first, in ordinal order; then the extension names in the list's order
        rows.sort(key=lambda r: (order[r.export] is None, order[r.export] or 0, pos[r.export]))
    else:
        raise SystemExit("gen.py: tool must be g2rec or mglspy")
    md5 = hashlib.md5(open(sigs_path, "rb").read()).hexdigest()
    return rows, order, md5


def main(argv):
    if len(argv) != 5:
        raise SystemExit(__doc__)
    tool, sigs, exports, outdir = argv[1:]
    rows, order, md5 = build_model(tool, sigs, exports)
    files = [("%s.c" % tool, c_file(tool, rows, md5, order)), ("stubs.s", stubs(tool, rows)),
             ("%s.def" % tool, def_file(tool, rows, order))]
    if tool == "g2rec":
        files += [("g2next.def", next_def(rows)), ("fakestubs.s", fake_stubs())]
    for fn, text in files:
        with open("%s/%s" % (outdir, fn), "w", encoding="ascii") as f:
            f.write(text)
    nt = sum(1 for r in rows if through(tool, r))
    print("gen.py %s: %d names (%d through, %d tail), sigs md5 %s" % (tool, len(rows), nt, len(rows) - nt, md5))


if __name__ == "__main__":
    main(sys.argv)
