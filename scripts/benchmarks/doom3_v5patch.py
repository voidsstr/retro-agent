#!/usr/bin/env python3
"""DOOM3_V5.exe: the official id DOOM 3 1.3 DOOM3.exe with ONE two-byte change, so the engine
starts on a card without cube maps and DOT3 (VSA-100) - a benchmark experiment, not a library fix.
The patched bytes are never committed (they are id's binary): v56k_bench makes them on the box
from that box's own stock DOOM3.exe, and this file is the whole recipe.

R_CheckPortableExtensions ends (VA 0x4aac41, file 0xaac41):
    cmp [multitextureAvailable],bl ; je error
    cmp [textureEnvCombineAvailable],bl ; je error
    cmp [cubeMapAvailable],bl ; je error            <- 0x4aac51: 38 1d 17 b4 38 01 74 08
    cmp [envDot3Available],bl ; jne ok (0x4aac88)
    error: common->Error("#str_06780")  "The current video card / driver combination does not
                                          support the necessary features."
The patch turns the cube-map compare into `jmp 0x4aac88` (eb 35): multitexture and
texture_env_combine stay required; cube maps and DOT3 do not. The ARB back end already draws
without them - RB_ARB_DrawInteraction skips its bump pass unless envDot3Available &&
cubeMapAvailable - so what renders is the ARB path minus bump mapping (it has no specular
at all), and cube-map material stages (skies, reflections) bind nothing.

Refuses anything but the exact stock bytes (md5 and the 8 bytes at the patch site)."""
import hashlib, sys
from pathlib import Path

STOCK_MD5 = "7cd77c22b38c223ef1047083e374875a"   # id 1.3 DOOM3.exe (the library's until 2026-12-23)
PATCHED_MD5 = "db404e04e35ab928288372ed025a9d30"
OFF = 0xaac51
ORIG = bytes.fromhex("381d17b438017408")
NEW = bytes.fromhex("eb3517b438017408")

# 2026-12-23 the library moved to the official 1.3.1 update (OpenCoop needs it). Its
# R_CheckPortableExtensions tail is the same four compares - 38 1d <addr> 74 18/10/08, then
# 38 1d <addr> 75 27 - matched ONCE in the 1.3.1 exe, at file 0xaad51; only the absolute
# addresses differ. `jne ok` is still +0x27, so the patch is still eb 35.
STOCK_131_MD5 = "aeb70394c2fb93a8d16b727c66fcaf38"   # id 1.3.1 DOOM3.exe (DOOM3-1.3.1.exe)
PATCHED_131_MD5 = "6c2a293baba30b59d9ef2f756ce07263"
VERSIONS = {
    STOCK_MD5:     (OFF,     ORIG,                               NEW),
    STOCK_131_MD5: (0xaad61, bytes.fromhex("381d97c338017408"), bytes.fromhex("eb3597c338017408")),
}


class NotStock(ValueError):
    pass


def patch(data: bytes, check_md5: bool = True) -> bytes:
    md5 = hashlib.md5(data).hexdigest()
    if check_md5 and md5 not in VERSIONS:
        raise NotStock(f"not a stock DOOM3.exe 1.3 or 1.3.1 (md5 {md5})")
    off, orig, new = VERSIONS.get(md5, (OFF, ORIG, NEW))
    if data[off:off + len(orig)] != orig:
        raise NotStock(f"unexpected bytes at {off:#x}: {data[off:off+len(orig)].hex()}")
    out = data[:off] + new + data[off + len(new):]
    assert len(out) == len(data) and sum(a != b for a, b in zip(out, data)) == 2
    return out


if __name__ == "__main__":
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    out = patch(src.read_bytes())
    dst.write_bytes(out)
    print(f"{dst}: md5 {hashlib.md5(out).hexdigest()} (2 bytes changed)")
