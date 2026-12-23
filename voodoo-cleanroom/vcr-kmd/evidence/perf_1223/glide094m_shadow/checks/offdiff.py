"""The switched-off proof for OUR h5 Glide (clean-room lane, fork voidsstr/retro3dfx-glide): the 094m build
made with -DGLIDE_SHADOWFIFO=0 -DGLIDE_FIFOSTAT=0 against 094k, function by function (fndiff.py's
reading: every address inside the image replaced by ADDR).

It passes only if both DLLs have the same functions and every instruction that differs differs in one
immediate, and that immediate is a __LINE__: the line of the same room-check statement in the two commits'
source (GR_SET_EXPECTED_SIZE, REG_GROUP_BEGIN, REG_GROUP_LONG_BEGIN and MakeRoom's own direct calls pass __LINE__), which moved
because the P1 hooks added lines above it.

usage: offdiff.py <094k.dll> <094m-switched-off.dll> <fork clone> <094k commit> <094m commit>
Talks to nothing outside this host.
"""
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fndiff  # noqa: E402

SRC = "glide3x/h5/glide3/src"
IMM = re.compile(r"\$0x([0-9a-f]+)")


def sources(clone, commit):
    names = subprocess.run(["git", "-C", clone, "ls-tree", "--name-only", f"{commit}:{SRC}"], capture_output=True,
                           text=True, check=True).stdout.split()
    out = {}
    for n in names:
        if n.endswith(".c"):
            out[n] = subprocess.run(["git", "-C", clone, "show", f"{commit}:{SRC}/{n}"], capture_output=True,
                                    check=True).stdout.decode("latin-1").split("\n")
    return out


def main():
    ref, off, clone, kc, mc = sys.argv[1:6]
    if fndiff.image_range(ref)[0] != fndiff.image_range(off)[0]:
        # fndiff reads a number inside the image as an address: with two bases, a code constant inside one
        # range only (0x66666667, the /10 magic) would differ in one DLL's reading and not the other's
        print(f"RESULT: REFUSED - the image bases differ ({fndiff.image_range(ref)[0]:#x} vs "
              f"{fndiff.image_range(off)[0]:#x}); build with IMAGE_BASE={fndiff.image_range(ref)[0]:#x}")
        return 2
    a, b = fndiff.funcs(ref), fndiff.funcs(off)
    ka, mb = sources(clone, kc), sources(clone, mc)
    bad, shifted, changed = [], 0, 0
    if set(a) != set(b):
        bad.append(f"functions differ: only in 094k {sorted(set(a) - set(b))}, only in 094m {sorted(set(b) - set(a))}")
    for fn in sorted(set(a) & set(b)):
        if a[fn] == b[fn]:
            continue
        changed += 1
        if len(a[fn]) != len(b[fn]):
            bad.append(f"{fn}: {len(a[fn])} -> {len(b[fn])} instructions")
            continue
        for x, y in zip(a[fn], b[fn]):
            if x == y:
                continue
            if IMM.sub("$IMM", x) != IMM.sub("$IMM", y) or len(IMM.findall(x)) != 1:
                bad.append(f"{fn}: {x!r} -> {y!r} (not one immediate)")
                continue
            lo, ln = int(IMM.search(x).group(1), 16), int(IMM.search(y).group(1), 16)
            hits = [f for f in ka if f in mb and 0 < lo <= len(ka[f]) and 0 < ln <= len(mb[f])
                    and ka[f][lo - 1].strip() == mb[f][ln - 1].strip()
                    and re.search(r"\b(GR_SET_EXPECTED_SIZE|REG_GROUP_(?:LONG_)?BEGIN|GR_CHECK_FOR_ROOM|GR_BEGIN\w*|"
                                  r"_grCommandTransportMakeRoom)\b",
                                  ka[f][lo - 1])]
            if not hits:
                bad.append(f"{fn}: {x!r} -> {y!r}: {lo} -> {ln} is not one room check's line in both commits")
            else:
                shifted += 1
    print(f"functions: {len(a)} vs {len(b)}; changed {changed}; differing instructions {shifted + len(bad)}, "
          f"of which a room check's __LINE__ that moved: {shifted}")
    for x in bad:
        print("  NOT A LINE SHIFT:", x)
    print("RESULT:", "OK - the switched-off build is 094k's code" if not bad else "DIFFERENT")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
