#!/usr/bin/env python3
"""ctxlayout.py - where every member of the ICD's struct tfxMesaContext sits, as the build lays it out.

ICD 0.1.106-quality (fork 455aae9, I4) put three GLboolean fields into the middle of struct
tfxMesaContext (fxdrv.h, after haveGlobalPaletteTexture). This tool measures what that moved and
checks a fix that must move nothing.

For one fork commit it exports src/mesa and include (git archive, nothing checked out), writes a
probe C file beside fxdrv.h:

    const struct row ctx_layout[] = { {"glCtx", offsetof(...), sizeof(...)}, ... };
    int main(void) { ... printf("%s %u %u\\n", ...) ... }

and compiles it with the ICD build's own compiler, flags, include paths and defines
(build-mesafx-retail.sh / Makefile.mgw: i686-w64-mingw32-gcc -O2 -ffast-math -march=pentium3
-mtune=pentium4 -mfpmath=sse -DNDEBUG -DBUILD_GL32 -D_OPENGL32_ -DFX -DUSE_*_ASM, the same -I
list, run from src/mesa). The dev host has no wine, so the program is not run: the numbers are
compile-time constants, read back from its assembly (a numeric twin of the table). The member list
comes from fxdrv.h's text and is checked against the DWARF the same compile emits with -g (same
names, same order, same offsets), so a member the text parse missed cannot hide.

    python3 ctxlayout.py --clone <retro3dfx-gl clone> --base b42ed8d --ref retro3dfx-0106
    python3 ctxlayout.py ... --json out.json

Prints one row per member of the base layout: its offset and size in each, how far it moved and
which 64-byte line (the Athlon XP's L1 line) it is on in each, then the new members and both
sizeofs. Exit 0 always for a measurement; --require-unmoved exits 1 when a base member moved or
changed size.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CROSS = "i686-w64-mingw32-"
CFLAGS = ["-O2", "-ffast-math", "-march=pentium3", "-mtune=pentium4", "-mfpmath=sse",
          "-DNDEBUG", "-DBUILD_GL32", "-D_OPENGL32_", "-DFX", "-DUSE_X86_ASM", "-DUSE_MMX_ASM",
          "-DUSE_SSE_ASM", "-DUSE_3DNOW_ASM"]
INCS = ["../../include", "../../src/mesa", "../../src/mesa/main", "../../src/mesa/glapi",
        "../../src/mesa/math", "../../src/mesa/tnl", "../../src/mesa/shader",
        "../../src/mesa/swrast", "../../src/mesa/swrast_setup"]
REPO = Path(__file__).resolve().parents[6]
GLIDE_INC = REPO / "scripts" / "3dfx" / "glide-sdk" / "include"   # == the build's out/sdk/include
LINE = 64
FXDRV = "src/mesa/drivers/glide/fxdrv.h"


def struct_body(text, name="tfxMesaContext"):
    m = re.search(r"(?m)^struct %s\s*\{" % name, text)
    if not m:
        raise ValueError(f"struct {name} not found")
    i, depth = m.end(), 1
    while depth:
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        i += 1
    return text[m.end():i - 1]


def strip_comments(s):
    s = re.sub(r"/\*.*?\*/", " ", s, flags=re.S)
    return re.sub(r"//[^\n]*", " ", s)


def members(fxdrv_text):
    """the member names of struct tfxMesaContext, in declaration order"""
    body = strip_comments(struct_body(fxdrv_text))
    if re.search(r"(?m)^\s*#", body):
        raise ValueError("a preprocessor line inside struct tfxMesaContext - the text parse does not handle it")
    names = []
    for decl in body.split(";"):
        decl = " ".join(decl.split())
        if not decl:
            continue
        if "(" in decl or "{" in decl:
            raise ValueError(f"declaration the text parse does not handle: {decl!r}")
        for part in decl.split(","):
            part = re.sub(r"\[[^\]]*\]", "", part)          # array bounds
            ids = re.findall(r"[A-Za-z_]\w*", part)
            if not ids:
                raise ValueError(f"no name in {decl!r}")
            names.append(ids[-1])
    return names


def export(clone, ref, dest):
    """src/mesa + include of `ref` into dest (git archive: nothing is checked out)"""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    tar = subprocess.run(["git", "-C", str(clone), "archive", "--format=tar", ref, "src/mesa", "include"],
                         capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", str(dest)], input=tar, check=True)
    # build-mesafx-retail.sh's one edit of fxdrv.h (idempotent; the forks carry it already)
    p = dest / FXDRV
    t = p.read_text(encoding="latin-1")
    p.write_text(t.replace("char rendererString[64];", "char rendererString[96];"), encoding="latin-1")
    return dest


PROBE = r'''/* ctxlayout probe: offsetof / sizeof of every member of struct tfxMesaContext.
 * Compiled with the ICD build's flags; read back from its assembly (ctx_layout_num). */
#include <stddef.h>
#include <stdio.h>
#include "fxdrv.h"

struct row { const char *name; unsigned off, size; };
#define M(m) { #m, (unsigned) offsetof(struct tfxMesaContext, m), \
               (unsigned) sizeof(((struct tfxMesaContext *) 0)->m) }
#define N(m) { (unsigned) offsetof(struct tfxMesaContext, m), \
               (unsigned) sizeof(((struct tfxMesaContext *) 0)->m) }
const struct row ctx_layout[] = {
@ROWS@
};
const unsigned ctx_layout_num[][2] = {
@NUMS@
};
const unsigned ctx_sizeof_align[2] = { (unsigned) sizeof(struct tfxMesaContext),
                                       (unsigned) __alignof__(struct tfxMesaContext) };
struct tfxMesaContext ctx_probe_instance;   /* DWARF for the type */

int
main(void)
{
   unsigned i;
   for (i = 0; i < sizeof ctx_layout / sizeof ctx_layout[0]; i++)
      printf("%-26s %5u %5u\n", ctx_layout[i].name, ctx_layout[i].off, ctx_layout[i].size);
   printf("sizeof %u align %u\n", ctx_sizeof_align[0], ctx_sizeof_align[1]);
   return 0;
}
'''


def _longs_after(asm, label):
    """the .long values right after `label:` in gas output"""
    m = re.search(r"(?m)^%s:\s*$" % re.escape(label), asm)
    if not m:
        raise ValueError(f"{label} not in the probe's assembly")
    out = []
    for ln in asm[m.end():].splitlines():
        ln = ln.strip()
        if not ln:
            continue
        mm = re.fullmatch(r"\.long\s+(\d+)", ln)
        if not mm:
            break
        out.append(int(mm.group(1)))
    return out


def _dwarf_members(obj, cross=CROSS):
    """[(name, offset)] of struct tfxMesaContext's members from the object's DWARF"""
    txt = subprocess.run([cross + "objdump", "--dwarf=info", str(obj)], capture_output=True, text=True,
                         check=True).stdout
    # walk the DIEs: find the structure_type named tfxMesaContext that has children (the
    # definition), then take its DW_TAG_member children in order
    out, cur = [], None
    state = "seek"          # seek -> (a structure_type DIE) maybe -> (named ours) inside -> done
    depth0 = die_depth = None
    die_tag = None
    for ln in txt.splitlines():
        m = re.match(r"\s*<(\d+)><[0-9a-f]+>: Abbrev Number: (\d+)(?: \((DW_TAG_\w+)\))?", ln)
        if m:
            die_depth, die_tag = int(m.group(1)), m.group(3)
            if state == "inside":
                if cur is not None:
                    out.append(tuple(cur))
                    cur = None
                if die_depth <= depth0:
                    break
                if die_depth == depth0 + 1 and die_tag == "DW_TAG_member":
                    cur = [None, None]
            elif state == "maybe":
                # the DIE right after our struct: a child (depth + 1) means the definition
                state = "inside" if die_depth == depth0 + 1 else "seek"
                if state == "inside" and die_tag == "DW_TAG_member":
                    cur = [None, None]
            continue
        if state == "seek" and die_tag == "DW_TAG_structure_type" and "DW_AT_name" in ln \
                and ln.rstrip().endswith(": tfxMesaContext"):
            state, depth0 = "maybe", die_depth
            continue
        if state == "inside" and cur is not None:
            if "DW_AT_name" in ln:
                cur[0] = ln.rsplit(": ", 1)[1].strip()
            elif "DW_AT_data_member_location" in ln:
                cur[1] = int(ln.rsplit(": ", 1)[1].split()[0], 0)
    if cur is not None:
        out.append(tuple(cur))
    if not out:
        raise RuntimeError("no struct tfxMesaContext definition in the probe's DWARF")
    return out


def measure(tree, cc=None, glide_inc=GLIDE_INC, keep=False):
    """{"members": [(name, off, size)], "sizeof": n, "align": n} for the export at `tree`"""
    tree = Path(tree)
    cc = cc or (CROSS + "gcc")
    if shutil.which(cc) is None:
        raise FileNotFoundError(cc)
    gdir = tree / "src/mesa/drivers/glide"
    names = members((tree / FXDRV).read_text(encoding="latin-1"))
    src = PROBE.replace("@ROWS@", ",\n".join(f"   M({n})" for n in names)) \
               .replace("@NUMS@", ",\n".join(f"   N({n})" for n in names))
    probe = gdir / "ctxlayout_probe.c"
    probe.write_text(src)
    cwd = tree / "src/mesa"
    args = [cc] + CFLAGS + [f"-I{i}" for i in INCS] + [f"-I{glide_inc}"]
    rel = "drivers/glide/ctxlayout_probe.c"
    asm = subprocess.run(args + ["-S", "-o", "-", rel], cwd=cwd, capture_output=True, text=True)
    if asm.returncode:
        raise RuntimeError(f"the probe did not compile:\n{asm.stderr[-3000:]}")
    nums = _longs_after(asm.stdout, "_ctx_layout_num")
    sa = _longs_after(asm.stdout, "_ctx_sizeof_align")
    if len(nums) != 2 * len(names) or len(sa) != 2:
        raise RuntimeError(f"read {len(nums)} numbers for {len(names)} members from the probe's assembly")
    rows = [(n, nums[2 * i], nums[2 * i + 1]) for i, n in enumerate(names)]
    obj = gdir / "ctxlayout_probe.o"
    r = subprocess.run(args + ["-g", "-c", "-o", str(obj), rel], cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"the probe did not compile with -g:\n{r.stderr[-3000:]}")
    dw = _dwarf_members(obj, cross=cc[:-3] if cc.endswith("gcc") else CROSS)
    if [(n, o) for n, o, _ in rows] != dw:
        raise RuntimeError("the text parse and the DWARF disagree:\n"
                           f"text:  {[(n, o) for n, o, _ in rows]}\nDWARF: {dw}")
    if not keep:
        probe.unlink()
        obj.unlink()
    return {"members": rows, "sizeof": sa[0], "align": sa[1]}


def measure_ref(clone, ref, workdir, cc=None):
    return measure(export(clone, ref, Path(workdir) / re.sub(r"\W", "_", ref)), cc=cc)


def measure_tree(tree, workdir, cc=None):
    """the layout of a checkout's working files (copied first: the probe is never written into it)"""
    dest = Path(workdir) / ("tree_" + re.sub(r"\W", "_", str(tree)))
    for sub in ("src/mesa", "include"):
        shutil.copytree(Path(tree) / sub, dest / sub, dirs_exist_ok=True)
    p = dest / FXDRV
    t = p.read_text(encoding="latin-1")
    p.write_text(t.replace("char rendererString[64];", "char rendererString[96];"), encoding="latin-1")
    return measure(dest, cc=cc)


def compare(base, new):
    """rows for every base member: (name, base_off, size, new_off, new_size, moved, base_line, new_line);
    plus the members only `new` has"""
    nb = {n: (o, s) for n, o, s in new["members"]}
    rows = []
    for n, o, s in base["members"]:
        no, ns = nb.get(n, (None, None))
        rows.append((n, o, s, no, ns, None if no is None else no - o, o // LINE,
                     None if no is None else no // LINE))
    have = {n for n, _, _ in base["members"]}
    added = [(n, o, s, o // LINE) for n, o, s in new["members"] if n not in have]
    return rows, added


def moved(rows):
    return [r for r in rows if r[3] is None or r[5] != 0 or r[4] != r[2]]


def holes(layout):
    """padding inside the struct: [(offset, bytes, after_member)]"""
    out, end, prev = [], 0, None
    for n, o, s in sorted(layout["members"], key=lambda r: r[1]):
        if o > end:
            out.append((end, o - end, prev))
        end, prev = max(end, o + s), n
    if layout["sizeof"] > end:
        out.append((end, layout["sizeof"] - end, prev))
    return out


def table(base, new, base_name, new_name, only_moved=False):
    rows, added = compare(base, new)
    out = [f"{'member':26} {base_name + ' off':>12} {'size':>5} {new_name + ' off':>12} {'size':>5} "
           f"{'moved':>6} {'line':>5} {'line':>5}"]
    for n, o, s, no, ns, mv, bl, nl in rows:
        if only_moved and mv == 0 and ns == s:
            continue
        flag = "" if (mv == 0 and ns == s) else ("  <- line changed" if bl != nl else "  <- moved")
        out.append(f"{n:26} {o:12} {s:5} {('-' if no is None else no):>12} {('-' if ns is None else ns):>5} "
                   f"{('-' if mv is None else f'{mv:+d}'):>6} {bl:5} {('-' if nl is None else nl):>5}{flag}")
    for n, o, s, ln in added:
        out.append(f"{n:26} {'(new)':>12} {'':5} {o:12} {s:5} {'':>6} {'':>5} {ln:5}")
    out.append(f"sizeof {base_name} {base['sizeof']} (align {base['align']}), "
               f"{new_name} {new['sizeof']} (align {new['align']})")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--clone", required=True)
    ap.add_argument("--base", required=True, help="the layout no member may move from (0.1.105: b42ed8d)")
    ap.add_argument("--ref", action="append", default=[], help="a commit to compare (repeat for several)")
    ap.add_argument("--tree", action="append", default=[], help="a checkout's working files to compare")
    ap.add_argument("--json", default=None)
    ap.add_argument("--only-moved", action="store_true")
    ap.add_argument("--holes", action="store_true", help="also list the base layout's padding")
    ap.add_argument("--require-unmoved", action="store_true")
    a = ap.parse_args()
    work = Path(tempfile.mkdtemp(prefix="ctxlayout_"))
    try:
        base = measure_ref(a.clone, a.base, work)
        res = {"base": {"ref": a.base, **base}, "refs": {}}
        bad = 0
        if a.holes:
            print(f"padding in {a.base}:")
            for o, n, after in holes(base):
                print(f"  offset {o:5} {n} byte(s) after {after} (line {o // LINE})")
        if not a.ref and not a.tree:
            ap.error("give --ref or --tree")
        for ref in a.ref + [f"tree:{x}" for x in a.tree]:
            new = measure_tree(ref[5:], work) if ref.startswith("tree:") else measure_ref(a.clone, ref, work)
            res["refs"][ref] = new
            print(f"\n== {a.base} -> {ref}")
            print(table(base, new, a.base[:8], ref[:16], only_moved=a.only_moved))
            mv = moved(compare(base, new)[0])
            print(f"{len(mv)} member(s) of {a.base} moved or changed size in {ref}")
            bad += bool(mv)
        if a.json:
            Path(a.json).write_text(json.dumps(res, indent=1))
        return 1 if (a.require_unmoved and bad) else 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
