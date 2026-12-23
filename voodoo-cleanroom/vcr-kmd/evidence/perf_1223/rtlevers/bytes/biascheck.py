#!/usr/bin/env python3
"""What a depth-bias level puts in zaColor's depth field at 32 bpp in W mode (review finding 3).

Two code paths in our h5 Glide (build/retro3dfx-glide-094i/glide3x/h5/glide3/src, GPL: read,
cited by line, not quoted). Arithmetic paraphrased:

RELEASE path - the one that reaches the chip:
  distate.c:1295-1306  grDepthBiasLevel (the exported Glide 3 entry) stores the FxI32 level;
                       if the open was promoted to 32 bpp (forced32BPP, FX_GLIDE_BPP=32 on a
                       16-bit open) it multiplies the level by 256 first.
  distate.c:2208-2213  state validation masks the stored level to 24 bits (SST_ZACOLOR_DEPTH,
                       incsrc/h3defs.h:979) into zaColor. No W-mode shift, no 16-bit cast.

DEBUG-ONLY path - what review finding 3 (and this folder's first README) modelled:
  gglide.c:3600-3615   _grDepthBiasLevel: in W mode with a 4-byte pixel, shift left 8, OR 0xff,
                       cast to a signed 16-bit value, mask to 24 bits. Under GLIDE3 the macro
                       makes it the unexported _grDepthBiasLevel (fxglide.h:2209-2211); its only
                       caller is distate.c:2216 inside #if GLIDE_DEBUG, and distate.c:2220 then
                       overwrites the shadow it set with the release value. Our build does not
                       define GLIDE_DEBUG (Makefile.mingw:125-126 only with DEBUG; build-stack.sh:48
                       sets DEBUG only with --debug).

CLEAR path, for comparison: gglide.c:1526 grBufferClear is exported; :1570-1571 shifts the clear
depth left 8 and ORs 0xff in W mode at 32 bpp (no cast).

So in W mode at a native 32-bpp open, a bias level L adds L to a 24-bit depth whose top 16 bits
are the W16 value (if W24 = W16 << 8, as the clear assumes): L is L/256 of a 16-bit W step.
The 24-bit field is read as signed by the adder [I: the spec's adder sign-extends zaColor].
Host-only. Writes nothing but stdout (biascheck.txt is this script's output).
"""


def to_i16(v):
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def s24(v):
    v &= 0xFFFFFF
    return v - 0x1000000 if v & 0x800000 else v


def release(level, forced32):
    """distate.c:1303 then :2213"""
    if forced32:
        level *= 256
    return level & 0xFFFFFF


def debug_only(level):
    """gglide.c:3607-3611 in W mode at 32 bpp: shift, OR 0xff, FxI16 cast, mask"""
    shifted = ((level << 8) | 0xFF) & 0xFFFFFFFF
    return to_i16(shifted) & 0xFFFFFF


def clear_32bpp_w(depth16):
    """gglide.c:1570-1571"""
    return ((depth16 << 8) | 0xFF) & 0xFFFFFF


def main():
    levels = (0, 1, -1, -2, -4, 8, -8, 127, 128, -129, 256, -256, -1024, -4096, -12288, 32767, -32768)
    print("zaColor[23:0] in W mode at 32 bpp, as a signed 24-bit number, per bias level L")
    print("(one 16-bit W step = 256 in this field if W24 = W16 << 8, as the clear assumes)")
    print(f"{'L':>7} {'release, native 32bpp':>22} {'release, forced 32bpp':>22} {'debug-only path':>16}")
    for lv in levels:
        print(f"{lv:>7} {s24(release(lv, False)):>22} {s24(release(lv, True)):>22} {s24(debug_only(lv)):>16}")
    print()
    print("what the ICD must pass to get N 16-bit W steps of bias at a native 32-bpp open: L = 256 N")
    for n in (-1, -4, -64, -4096, -32768):
        L = 256 * n
        ok = -(1 << 23) <= L < (1 << 23)
        print(f"   N {n:>6} -> L {L:>9} -> field {s24(release(L, False)):>9} ({'fits' if ok else 'OUT OF RANGE'} in 24 bits)")
    print()
    print("the debug-only path, for the record (never reaches the chip in either build):")
    print("   only L's low 8 bits survive: -2 ->", s24(debug_only(-2)), " 128 ->", s24(debug_only(128)),
          " -4096 ->", s24(debug_only(-4096)))
    print()
    print("glClear's depth at 32 bpp in W mode (gglide.c:1570-1571): 0xFFFF ->", hex(clear_32bpp_w(0xFFFF)),
          " 0x8000 ->", hex(clear_32bpp_w(0x8000)))


if __name__ == "__main__":
    main()
