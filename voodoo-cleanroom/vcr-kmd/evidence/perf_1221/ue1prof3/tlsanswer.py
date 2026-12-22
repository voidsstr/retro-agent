#!/usr/bin/env python3
r"""ue1prof3's answer for one title (clean-room lane, .124, 2026-12-22): is kernel32!TlsGetValue in the
frame on 094i?

    tlsanswer.py T FLAT MODULES        (T: ut, ug or dx; FLAT prof_<t>.flat.txt; MODULES modules_<t>.txt)

Prints the profile's kernel32 TlsGetValue row, the kernel32.dll module row and the glide3x.dll module
row, then one verdict line. Exit 0 = the profile answers the question, 1 = it does not.

A missing TlsGetValue row is an answer only when kernel32.dll's EXPORTS WERE READ: modules_<t>.txt
gives its md5 and "--exports". Without them icdprof cannot name a kernel32 address and every
kernel32 sample is "kernel32.dll!?", so the row is missing whatever the code did. That case is the
one this file exists for - it was the simulated run's result, 2026-12-22 - and it exits 1.
Also exit 1: no flat file, a flat file with no "by module:" table, and a kernel32 module row with no
kernel32 line in modules_<t>.txt.

"Not in the frame" is bounded, not zero: the flat file lists only the top N functions, so the line
names N and the share of the last one listed, and kernel32.dll's whole share bounds it as well.
icdprof names an address by the nearest export at or below it (module!~name), so ~TlsGetValue is
TlsGetValue or code the linker placed after it (icdprof.py's docstring).
"""
import re
import sys
from pathlib import Path

ROW = re.compile(r"^\s*(\d+(?:\.\d+)?) %\s+(\d+)\s+(\S.*?)\s*$")
TOP = re.compile(r"^top (\d+) functions")


def read_flat(text):
    """({module: (pct, n)}, [(pct, n, name)], N of 'top N functions' or None)"""
    mods, funs, top, part = {}, [], None, None
    for line in text.splitlines():
        if line.startswith("by module:"):
            part = "mod"
            continue
        m = TOP.match(line)
        if m:
            part, top = "fun", int(m.group(1))
            continue
        if not line.strip():
            if part == "fun" and funs:          # the function table ends at its first blank line
                part = None
            continue
        r = ROW.match(line)
        if r and part == "mod":
            mods[r.group(3).lower()] = (float(r.group(1)), int(r.group(2)))
        elif r and part == "fun":
            funs.append((float(r.group(1)), int(r.group(2)), r.group(3)))
        elif part == "mod":
            part = None
    return mods, funs, top


def kernel32_line(text):
    """(md5 or None, exports read?, the line) for kernel32.dll in modules_<t>.txt, or None"""
    for line in text.splitlines():
        f = line.split()
        if len(f) >= 3 and any(x.lower().endswith("\\kernel32.dll") for x in f[3:]):
            md5 = f[2] if re.fullmatch(r"[0-9a-fA-F]{32}", f[2]) else None
            return md5, bool(md5) and "--exports" in f, line.strip()
    return None


def is_tls(name):
    mod, _, fn = name.partition("!")
    return mod.lower() == "kernel32.dll" and fn.lstrip("~") == "TlsGetValue"


def answer(t, flat, modules):
    """(lines, rc)"""
    fp, mp = Path(flat), Path(modules)
    if not fp.is_file() or not fp.stat().st_size:
        return [f"!!! {t}: no {fp.name} - this title has no answer"], 1
    mods, funs, top = read_flat(fp.read_text(errors="replace"))
    if not mods:
        return [f"!!! {t}: {fp.name} has no 'by module:' table - this title has no answer"], 1
    k32, g3 = mods.get("kernel32.dll"), mods.get("glide3x.dll")
    out = [f"{t}: glide3x.dll module:  " + (f"{g3[0]:5.1f} % {g3[1]:8d}" if g3 else "no sample"),
           f"{t}: kernel32.dll module: " + (f"{k32[0]:5.1f} % {k32[1]:8d}" if k32 else "no sample")]
    tls = next((f for f in funs if is_tls(f[2])), None)
    if tls:
        return out + [f"{t}: kernel32!TlsGetValue: {tls[0]:.1f} % ({tls[1]} samples, row {tls[2]}) - "
                      f"STILL IN THE FRAME"], 0
    if not k32:
        return out + [f"{t}: kernel32!TlsGetValue: NOT IN THE FRAME - kernel32.dll has no sample at all"], 0
    k = kernel32_line(mp.read_text(errors="replace")) if mp.is_file() else None
    if not k or not k[1]:
        why = "has no kernel32.dll line" if not k else f"says: {k[2]}"
        return out + [f"!!! {t}: kernel32.dll's exports were not read ({mp.name} {why}) - its "
                      f"{k32[1]} samples cannot be named, so a missing TlsGetValue row is NOT an answer"], 1
    last = f"{funs[-1][0]:.1f} %" if funs else "no function listed"
    return out + [f"{t}: kernel32!TlsGetValue: NOT IN THE FRAME - absent from the top {top or len(funs)} "
                  f"functions (the last listed has {last}) with kernel32.dll's exports read (md5 {k[0][:8]}); "
                  f"kernel32.dll as a whole has {k32[0]:.1f} %"], 0


def main(argv=None):
    a = sys.argv[1:] if argv is None else argv
    if len(a) != 3:
        print(__doc__.split("\n\n")[1])
        return 2
    lines, rc = answer(*a)
    print("\n".join(lines))
    return rc


if __name__ == "__main__":
    sys.exit(main())
