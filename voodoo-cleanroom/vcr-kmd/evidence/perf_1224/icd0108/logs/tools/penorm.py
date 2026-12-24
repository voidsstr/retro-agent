#!/usr/bin/env python3
"""penorm.py A.dll [B.dll]: md5 of a PE32 image with its COFF TimeDateStamp, its export
directory's TimeDateStamp and its optional header CheckSum zeroed (the three fields a rebuild of
the same source changes). With two files: both normalised md5s, and every raw byte offset where
the two files differ, each named by the field it falls in."""
import hashlib, struct, sys

def fields(b):
    pe = struct.unpack_from("<I", b, 0x3C)[0]
    assert b[pe:pe + 4] == b"PE\0\0", "not a PE"
    coff = pe + 4
    nsec = struct.unpack_from("<H", b, coff + 2)[0]
    optsz = struct.unpack_from("<H", b, coff + 16)[0]
    opt = coff + 20
    assert struct.unpack_from("<H", b, opt)[0] == 0x10B, "not PE32"
    out = {"coff.TimeDateStamp": (coff + 4, 4), "opt.CheckSum": (opt + 64, 4)}
    exp_rva = struct.unpack_from("<I", b, opt + 96)[0]
    sec = opt + optsz
    for i in range(nsec):
        s = sec + 40 * i
        vsz, va, rsz, raw = struct.unpack_from("<IIII", b, s + 8)
        if exp_rva and va <= exp_rva < va + max(vsz, rsz):
            out["export.TimeDateStamp"] = (exp_rva - va + raw + 4, 4)
    return out

def norm(b):
    b = bytearray(b)
    for off, n in fields(b).values():
        b[off:off + n] = b"\0" * n
    return bytes(b)

def name(f, off):
    for k, (o, n) in f.items():
        if o <= off < o + n:
            return k
    return "OTHER"

def main(a, b=None):
    A = open(a, "rb").read()
    print(f"{a}: raw md5 {hashlib.md5(A).hexdigest()} size {len(A)} normalised md5 {hashlib.md5(norm(A)).hexdigest()}")
    if b is None:
        return 0
    B = open(b, "rb").read()
    print(f"{b}: raw md5 {hashlib.md5(B).hexdigest()} size {len(B)} normalised md5 {hashlib.md5(norm(B)).hexdigest()}")
    fa = fields(A)
    if len(A) != len(B):
        print("sizes differ"); return 1
    diffs = [i for i in range(len(A)) if A[i] != B[i]]
    print(f"raw bytes differing: {len(diffs)}")
    for i in diffs[:40]:
        print(f"  0x{i:x}: {A[i]:02x} {B[i]:02x}  {name(fa, i)}")
    other = [i for i in diffs if name(fa, i) == "OTHER"]
    print("normalised equal:", norm(A) == norm(B), "; differing bytes outside the three fields:", len(other))
    return 0 if norm(A) == norm(B) else 1

if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
