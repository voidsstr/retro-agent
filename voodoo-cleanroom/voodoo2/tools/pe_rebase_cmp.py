#!/usr/bin/env python3
"""pe_rebase_cmp.py - is a rebuilt DLL the same as another one, apart from where it is linked?

The Voodoo 2 lane links with --enable-auto-image-base, and ld takes the image base from a hash
of the link's output path, which is inside the fork tree (build-v2.sh links $TREE/.../lib/*.dll).
So the same commit built in another checkout gets another base, every absolute address in it
moves, and its md5 differs from the deployed DLL's even when nothing else does (2026-12-24: fork
e2706dd built in a new worktree gave bbb0a00f, not the deployed cff8df2d).

This moves CANDIDATE to REFERENCE's image base by applying the candidate's own .reloc table
(every IMAGE_REL_BASED_HIGHLOW entry gets the delta; that is what the Windows loader does when a
DLL cannot load at its preferred base), sets ImageBase, recomputes the PE checksum, and lists
every byte that still differs from REFERENCE. It does not use pefile's relocate_image(): that
fixes the bytes correctly, but it also adds the delta to pefile's parsed import entries, and an
image saved with pefile's write() then differs in its import table (84 bytes of .idata on
tests/python/test_v2_pe_rebase_cmp.py's DLLs). pefile's __data__ after relocate_image() is
sound, and voodoo-cleanroom/tools/glide_dll_check.py compares that. Applying the .reloc
entries here keeps --write's saved image free of the trap.

    python3 pe_rebase_cmp.py REFERENCE.dll CANDIDATE.dll [--write OUT.dll]

Exit 0 when the moved candidate is REFERENCE byte for byte, 1 when bytes differ (each is listed,
offset and both values), 2 when the files cannot be compared (not PE32, another layout, a
relocation type this does not apply). --write saves the moved candidate.
"""
import argparse
import hashlib
import struct
import sys

try:
    import pefile
except ImportError:                                   # pragma: no cover - reported, not hidden
    pefile = None

PE32_MAGIC = 0x10B
HIGHLOW = 3          # IMAGE_REL_BASED_HIGHLOW
ABSOLUTE = 0         # IMAGE_REL_BASED_ABSOLUTE: padding, nothing to apply


class Mismatch(Exception):
    pass


def _opt_offset(pe):
    return pe.DOS_HEADER.e_lfanew + 4 + 20            # PE signature + IMAGE_FILE_HEADER


def rebase(raw, new_base):
    """raw moved to new_base by its own relocations; (bytes, relocations applied)."""
    pe = pefile.PE(data=raw, fast_load=False)
    if pe.OPTIONAL_HEADER.Magic != PE32_MAGIC:
        raise Mismatch("not PE32 (magic %#x)" % pe.OPTIONAL_HEADER.Magic)
    delta = (new_base - pe.OPTIONAL_HEADER.ImageBase) & 0xFFFFFFFF
    out = bytearray(raw)
    applied = 0
    for blk in getattr(pe, "DIRECTORY_ENTRY_BASERELOC", []):
        for e in blk.entries:
            if e.type == ABSOLUTE:
                continue
            if e.type != HIGHLOW:
                raise Mismatch("relocation type %d at rva %#x is not applied by this tool"
                               % (e.type, e.rva))
            off = pe.get_offset_from_rva(e.rva)
            v, = struct.unpack_from("<I", out, off)
            struct.pack_into("<I", out, off, (v + delta) & 0xFFFFFFFF)
            applied += 1
    opt = _opt_offset(pe)
    struct.pack_into("<I", out, opt + 28, new_base)                    # OptionalHeader.ImageBase
    if pe.OPTIONAL_HEADER.CheckSum:          # a link that writes no checksum (0) keeps none
        struct.pack_into("<I", out, opt + 64, pefile.PE(data=bytes(out)).generate_checksum())
    return bytes(out), applied


def compare(ref_raw, cand_raw):
    """(moved candidate, relocations applied, [(offset, ref byte, moved byte), ...])."""
    if len(ref_raw) != len(cand_raw):
        raise Mismatch("sizes differ: %d against %d" % (len(ref_raw), len(cand_raw)))
    ref = pefile.PE(data=ref_raw, fast_load=True)
    cand = pefile.PE(data=cand_raw, fast_load=True)
    layout = lambda pe: [(s.Name, s.VirtualAddress, s.Misc_VirtualSize, s.PointerToRawData,
                          s.SizeOfRawData) for s in pe.sections]
    if layout(ref) != layout(cand):
        raise Mismatch("section layouts differ - not the same link with another base")
    moved, applied = rebase(cand_raw, ref.OPTIONAL_HEADER.ImageBase)
    diffs = [(i, ref_raw[i], moved[i]) for i in range(len(moved)) if moved[i] != ref_raw[i]]
    return moved, applied, diffs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("reference")
    ap.add_argument("candidate")
    ap.add_argument("--write", metavar="OUT.dll", help="save the moved candidate")
    a = ap.parse_args(argv)
    if pefile is None:
        print("pefile is not installed (pip install pefile) - nothing compared")
        return 2
    ref_raw = open(a.reference, "rb").read()
    cand_raw = open(a.candidate, "rb").read()
    try:
        moved, applied, diffs = compare(ref_raw, cand_raw)
    except Mismatch as e:
        print("cannot compare: %s" % e)
        return 2
    if a.write:
        with open(a.write, "wb") as f:
            f.write(moved)
    md5 = lambda b: hashlib.md5(b).hexdigest()
    print("reference %s  candidate %s  moved candidate %s  (%d relocations applied)"
          % (md5(ref_raw), md5(cand_raw), md5(moved), applied))
    if not diffs:
        print("IDENTICAL: the candidate is the reference, linked at another base")
        return 0
    print("%d byte(s) differ after the move:" % len(diffs))
    for off, r, m in diffs[:200]:
        print("  %#08x  %02x -> %02x" % (off, r, m))
    if len(diffs) > 200:
        print("  ... %d more" % (len(diffs) - 200))
    return 1


if __name__ == "__main__":
    sys.exit(main())
