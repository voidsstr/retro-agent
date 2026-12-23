#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""pecmp.py A B - are two PE images the same code and data once B sits at A's image base?
Applies B's base relocations for (A.base - B.base), then compares every section's raw bytes,
the section table and the export table. Prints one verdict line; exit 0 same, 1 different."""
import sys
import pefile

def load(p):
    pe = pefile.PE(p, fast_load=False)
    return pe

a, b = load(sys.argv[1]), load(sys.argv[2])
ba, bb = a.OPTIONAL_HEADER.ImageBase, b.OPTIONAL_HEADER.ImageBase
if ba != bb:
    b.relocate_image(ba)
diff = []
sa = [(s.Name.rstrip(b"\0"), s.VirtualAddress, s.Misc_VirtualSize, s.SizeOfRawData) for s in a.sections]
sb = [(s.Name.rstrip(b"\0"), s.VirtualAddress, s.Misc_VirtualSize, s.SizeOfRawData) for s in b.sections]
if sa != sb:
    diff.append("section tables differ")
else:
    for x, y in zip(a.sections, b.sections):
        if x.get_data() != y.get_data():
            n = sum(1 for i, j in zip(x.get_data(), y.get_data()) if i != j)
            diff.append("%s: %d bytes differ" % (x.Name.rstrip(b"\0").decode(), n))
ea = sorted((e.name, e.address) for e in a.DIRECTORY_ENTRY_EXPORT.symbols) if hasattr(a, "DIRECTORY_ENTRY_EXPORT") else []
eb = sorted((e.name, e.address) for e in b.DIRECTORY_ENTRY_EXPORT.symbols) if hasattr(b, "DIRECTORY_ENTRY_EXPORT") else []
if ea != eb:
    diff.append("export tables differ")
tag = "image base 0x%08x vs 0x%08x" % (ba, bb)
if diff:
    print("DIFFERENT (%s): %s" % (tag, "; ".join(diff)))
    sys.exit(1)
print("SAME code and data (%s, %d sections, %d exports)" % (tag, len(sa), len(ea)))
