#!/usr/bin/env python3
"""pecmp.py A.dll B.dll - are two builds of the ICD the same code and data?

The mingw linker stamps the build time into a PE image, so two builds of the
same source never have the same md5. This compares the two images with every
build-time field set to zero - the file header's TimeDateStamp, the optional
header's CheckSum, and the TimeDateStamp of the export directory, each import
descriptor, each resource directory and each debug directory entry - and
prints, for the raw images, every differing byte range and which of those
fields it falls in.

"SAME CODE AND DATA" (exit 0) means: same size, and every byte that differs
lies inside one of those fields. Anything else prints "DIFFERENT" (exit 1).
Plain struct parsing, PE32 only (the ICD is a 32-bit DLL).
"""
import struct
import sys


def fields(b):
    """(offset, length, name) of every build-time field of the PE32 image b"""
    out = []
    e = struct.unpack_from("<I", b, 0x3C)[0]
    assert b[e:e + 4] == b"PE\0\0", "not a PE image"
    fh = e + 4
    out.append((fh + 4, 4, "FileHeader.TimeDateStamp"))
    nsec, = struct.unpack_from("<H", b, fh + 2)
    optsz, = struct.unpack_from("<H", b, fh + 16)
    oh = fh + 20
    magic, = struct.unpack_from("<H", b, oh)
    assert magic == 0x10B, "not PE32"
    out.append((oh + 64, 4, "OptionalHeader.CheckSum"))
    ndd, = struct.unpack_from("<I", b, oh + 92)
    dd = [struct.unpack_from("<II", b, oh + 96 + 8 * i) for i in range(min(ndd, 16))]
    secs = []
    for i in range(nsec):
        s = oh + optsz + 40 * i
        vsz, va, rsz, rptr = struct.unpack_from("<IIII", b, s + 8)
        secs.append((va, max(vsz, rsz), rptr))

    def off(rva):
        for va, sz, rptr in secs:
            if va <= rva < va + sz:
                return rptr + (rva - va)
        return None

    if len(dd) > 0 and dd[0][0]:
        o = off(dd[0][0])
        if o is not None:
            out.append((o + 4, 4, "export directory TimeDateStamp"))
    if len(dd) > 1 and dd[1][0]:
        o = off(dd[1][0])
        while o is not None and struct.unpack_from("<5I", b, o) != (0, 0, 0, 0, 0):
            out.append((o + 4, 4, "import descriptor TimeDateStamp"))
            o += 20
    if len(dd) > 2 and dd[2][0]:
        base = off(dd[2][0])
        todo, seen = [base], set()
        while todo:
            d = todo.pop()
            if d is None or d in seen:
                continue
            seen.add(d)
            out.append((d + 4, 4, "resource directory TimeDateStamp"))
            nn, ni = struct.unpack_from("<HH", b, d + 12)
            for k in range(nn + ni):
                _, od = struct.unpack_from("<II", b, d + 16 + 8 * k)
                if od & 0x80000000:
                    todo.append(base + (od & 0x7FFFFFFF))
    if len(dd) > 6 and dd[6][0]:
        o = off(dd[6][0])
        for k in range(dd[6][1] // 28 if o is not None else 0):
            out.append((o + 28 * k + 4, 4, "debug directory TimeDateStamp"))
    return out


def ranges(a, b):
    r, i, n = [], 0, min(len(a), len(b))
    while i < n:
        if a[i] != b[i]:
            j = i
            while j < n and a[j] != b[j]:
                j += 1
            r.append((i, j))
            i = j
        else:
            i += 1
    return r


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    a = open(sys.argv[1], "rb").read()
    b = open(sys.argv[2], "rb").read()
    print(f"A {sys.argv[1]} ({len(a)} bytes)")
    print(f"B {sys.argv[2]} ({len(b)} bytes)")
    if len(a) != len(b):
        print("DIFFERENT: the sizes differ")
        return 1
    fa = fields(a)
    if sorted(fa) != sorted(fields(b)):
        print("DIFFERENT: the images do not have the same build-time fields")
        return 1
    bad = 0
    rr = ranges(a, b)
    for lo, hi in rr:
        names = sorted({nm for o, ln, nm in fa if o < hi and lo < o + ln})
        inside = any(o <= lo and hi <= o + ln for o, ln, _ in fa)
        if not inside:
            bad += 1
        print(f"  bytes {lo:#x}-{hi - 1:#x} differ: {', '.join(names) if names else 'NOT a build-time field'}"
              f"{'' if inside else '  <-- code or data'}")
    print(f"{len(rr)} differing range(s) in the raw images, {bad} outside the "
          f"{len(fa)} build-time field(s)")
    if bad:
        print("DIFFERENT: code or data differ")
        return 1
    print("SAME CODE AND DATA: the images differ only in build-time fields")
    return 0


if __name__ == "__main__":
    sys.exit(main())
