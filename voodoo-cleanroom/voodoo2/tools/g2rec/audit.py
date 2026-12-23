#!/usr/bin/env python3
"""Audit a built recorder DLL: what the P54C can run, what it exports, what it imports.

    python3 audit.py <dll> --exports <list> [--ordinals] --imports A.DLL,B.DLL [--next NAME.DLL]
                     [--x87 fnstcw,flds]

  --exports   the names the DLL must export, exactly: ../g2shot/exports.txt (one per line) or
              minigl/exports.txt ("<ordinal|-> <name>@<pop> <owner>"; only numbered rows are
              exports, without their @pop)
  --ordinals  also require each name at its minigl/exports.txt ordinal
  --imports   the only DLLs it may import from
  --extra     names it exports beyond the list (g2rec: _fxV2XGetTransport@4), comma-separated
  --next      the DLL it forwards to: it must import exactly the --exports names from it
  --x87       the only x87 instructions allowed. A recorder never computes in floating point:
              it logs a float as its bits, so any other x87 instruction is a bug (and could
              change the caller's FPU stack or flags)

Fails (exit 1, every finding listed) on an instruction a P54C lacks (CMOV, MMX/SSE registers,
FCOMI/FUCOMI, SYSENTER, UD2), any other x87 instruction, an export set that differs, or an
import from anywhere else. Prints one summary line and the md5 when it passes.
"""
import argparse
import hashlib
import re
import subprocess
import sys

OBJDUMP = "i686-w64-mingw32-objdump"
P54C_BAD = re.compile(r"\bcmov|%xmm|%mm\d|\bfcomi|\bfucomi|sysenter|\bud2\b")
INSN = re.compile(r"^\s*[0-9a-f]+:\t[0-9a-f ]+\t([a-z][a-z0-9.]*)")


def load_exports(path):
    """[(ordinal or None, name)] from either list format."""
    out = []
    for line in open(path, encoding="ascii"):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        p = s.split()
        if len(p) == 1:
            out.append((None, p[0]))
        elif p[0] == "-":
            continue                                  # an extension name: not exported
        else:
            out.append((int(p[0]), p[1].split("@")[0]))
    return out


def pe_exports(p):
    """[(ordinal, name)] from objdump -p's name pointer table."""
    sec = p.split("[Ordinal/Name Pointer] Table", 1)
    if len(sec) < 2:
        return []
    body = sec[1].split("\n\n", 1)[0]
    return [(int(m.group(1)), m.group(2))
            for m in re.finditer(r"\]\s+\+base\[\s*(\d+)\]\s+[0-9a-f]+\s+(\S+)", body)]


def pe_imports(p):
    imports, dll = {}, None
    for line in p.splitlines():
        m = re.match(r"\s*DLL Name: (\S+)", line)
        if m:
            dll = m.group(1)
            imports.setdefault(dll, [])
            continue
        m = re.match(r"\s+[0-9a-f]+\s+(?:<none>\s+)?[0-9a-f]+\s+(\S+)\s*$", line)
        if dll and m:
            imports[dll].append(m.group(1))
    return imports


def audit(dll, exports_path, imports_ok, next_dll=None, x87_ok=(), ordinals=False, extra=()):
    """Returns (problems, summary)."""
    p = subprocess.run([OBJDUMP, "-p", dll], capture_output=True, text=True, check=True).stdout
    d = subprocess.run([OBJDUMP, "-d", dll], capture_output=True, text=True, check=True).stdout
    bad = []
    lines = d.splitlines()
    p54 = [l for l in lines if P54C_BAD.search(l)]
    if p54:
        bad.append("instructions a P54C lacks:\n  " + "\n  ".join(p54[:10]))
    x87 = sorted({m.group(1) for m in map(INSN.match, lines) if m and m.group(1).startswith("f")}
                 - set(x87_ok))
    if x87:
        bad.append("x87 instructions outside %s: %s" % (sorted(x87_ok), x87))
    want = load_exports(exports_path)
    got = pe_exports(p)
    if sorted(n for _, n in got) != sorted([n for _, n in want] + list(extra)):
        gn, wn = {n for _, n in got}, {n for _, n in want} | set(extra)
        bad.append("exports differ from %s: missing %s, extra %s"
                   % (exports_path, sorted(wn - gn)[:6], sorted(gn - wn)[:6]))
    elif ordinals:
        wo = dict((n, o) for o, n in want)
        off = [(n, o, wo[n]) for o, n in got if n in wo and wo[n] != o]
        if off:
            bad.append("exports at other ordinals than %s: %s" % (exports_path, off[:6]))
    imps = pe_imports(p)
    extra = set(imps) - set(imports_ok)
    if extra:
        bad.append("imports from DLLs outside %s: %s" % (sorted(imports_ok), sorted(extra)))
    if next_dll:
        names = sorted(imps.get(next_dll, []))
        if names != sorted(n for _, n in want):
            bad.append("%s imports %d names, the list has %d (extra %s)"
                       % (next_dll, len(names), len(want),
                          sorted(set(names) - {n for _, n in want})[:6]))
    md5 = hashlib.md5(open(dll, "rb").read()).hexdigest()
    summary = "%d exports, imports %s, x87 %s, P54C audit clean, md5 %s" % (
        len(got), ", ".join("%s %d" % (k, len(v)) for k, v in sorted(imps.items())),
        sorted({m.group(1) for m in map(INSN.match, lines) if m and m.group(1).startswith("f")}),
        md5)
    return bad, summary


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("dll")
    ap.add_argument("--exports", required=True)
    ap.add_argument("--ordinals", action="store_true")
    ap.add_argument("--imports", required=True)
    ap.add_argument("--next")
    ap.add_argument("--extra", default="")
    ap.add_argument("--x87", default="fnstcw")
    a = ap.parse_args(argv)
    bad, summary = audit(a.dll, a.exports, a.imports.split(","), a.next,
                         tuple(x for x in a.x87.split(",") if x), a.ordinals,
                         tuple(x for x in a.extra.split(",") if x))
    if bad:
        print("audit.py: %s FAILED:\n%s" % (a.dll, "\n".join("- " + b for b in bad)), file=sys.stderr)
        return 1
    print("audit.py: %s: %s" % (a.dll, summary))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
