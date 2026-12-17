"""The h5 Glide INTEGRATION build - fork voidsstr/retro3dfx-glide, branch
retro3dfx-094g (2026-12-16, clean-room lane): 104fa84 (the Glide .124 runs,
system32 md5 0fa2da0a) + TLS64-GUARD (1ac2d04 cherry-picked) + the three
Glide tracks merged - retro3dfx-osd (FX_GLIDE_OSD), retro3dfx-quincunx (the AA
resolve filters) and retro3dfx-asm-104fa84 (PARTIALROW-4BIT, CPU-PATH,
LFB-DSTALIGN, PARTIALROW-TEXBYTES; it carries the same TLS64-GUARD) - + one
commit of its own: ONE RETRO3DFX_CAPS table (gcaps.h) for the whole build.
Design note: voodoo-cleanroom/docs/research/doom3-v5/impl-glide094.md.

Not a test module: the per-track tests (test_h5_glide_osd.py,
test_h5_glide_aafilter.py) import it to know when the fork clone they read is
the integration rather than their own branch.

Each track proves OFF IS THE OLD CODE on its own branch: deleting the lines it
marks gives 104fa84's file back byte for byte. On the integration one track's
marked lines are not the whole difference - the others' are there too - so the
reference changes, not the rule: deleting EVERY per-line-marked track's lines
(OSD, AAF) gives back the asm track's tip 57fed0a, the one track whose changes
are not marked line by line (TLS64-GUARD, PARTIALROW-4BIT r1+r2, CPU-PATH,
LFB-DSTALIGN, PARTIALROW-TEXBYTES - 104fa84 plus exactly those). Measured on the
merge: true for every file the OSD and AAF tracks edit. (The tip was 7af6bd5
until the asm track's second review added b11235b LFB-DSTALIGN, merged into the
integration as dd7bd26; glfb.c is touched by no other track. The 094g final
review added 57fed0a PARTIALROW-TEXBYTES - gtexdl.c's partial-row download
counts the dwords it sends - merged as a845115.)
"""
import subprocess
from pathlib import Path

INTEGRATION_BRANCH = "retro3dfx-094g"
BASE = "104fa84"
# retro3dfx-asm-104fa84: 104fa84 + TLS64-GUARD + PARTIALROW-4BIT (+ r2) + CPU-PATH + LFB-DSTALIGN
# + PARTIALROW-TEXBYTES (57fed0a, the 094g final review; b11235b before it)
UNMARKED_TIP = "57fed0a"

H5 = "glide3x/h5"
SRC = f"{H5}/glide3/src"
HWC = f"{H5}/minihwc"

# the per-line markers of the tracks that mark every line they add to a 104fa84 file
TRACK_MARKS = {
    "osd": "[retro3dfx OSD]",
    "aaf": "/* [retro3dfx AAF] */",
}
# what each track adds to glide3/src/Makefile.mingw (in this order on the integration)
TRACK_OBJECTS = {
    "osd": ["\tgosd.o \\"],
    "aaf": ["\tgaaf.o \\", "\t../../minihwc/hwcaaf.o \\"],
}
# every file a track adds or edits, relative to the fork root
TRACK_FILES = {
    "osd": {f"{SRC}/{n}" for n in ("fxglide.h", "gdraw.c", "gglide.c", "gpci.c", "gsst.c",
                                   "Makefile.mingw", "gosd.c", "gosd.h", "gcaps.h")},
    "aaf": {f"{SRC}/{n}" for n in ("gpci.c", "gsst.c", "gglide.c", "gtex.c", "distate.c", "fxglide.h",
                                   "Makefile.mingw", "gaaf.c")}
           | {f"{HWC}/{n}" for n in ("minihwc.c", "hwcaaf.c", "hwcaaf.h", "h5aafilter.h")},
    "asm": {f"{SRC}/{n}" for n in ("diglide.c", "gthread.c", "gpci.c", "gtexdl.c", "h5partialrow.h",
                                   "glfb.c")}
           | {f"{HWC}/{n}" for n in ("minihwc.c", "minihwc.h")},
}
# the files only the integration's own commit touches (the one capability table)
INTEGRATION_FILES = {f"{SRC}/gcaps.h", f"{SRC}/gosd.c", f"{HWC}/hwcaaf.c"}

# what tells the integration's working tree apart: every track's own new file
_SIGNATURE = (f"{SRC}/gosd.h", f"{HWC}/h5aafilter.h", f"{SRC}/h5partialrow.h")


def is_integration(tree):
    """True when a fork working tree (or a tree rebuilt from patches) carries every
    track: the overlay, the AA filters and the asm track's partial-row rule"""
    return tree is not None and all((Path(tree) / rel).is_file() for rel in _SIGNATURE)


def strip_track_lines(text):
    """the text without any line a per-line-marked track added"""
    return "\n".join(l for l in text.split("\n") if not any(m in l for m in TRACK_MARKS.values()))


def show(clone, commit, rel):
    """`git show <commit>:<rel>` in the clone, or None when it cannot"""
    r = subprocess.run(["git", "-C", str(clone), "show", f"{commit}:{rel}"], capture_output=True)
    return r.stdout.decode("latin-1") if r.returncode == 0 else None


def all_track_objects():
    return [o for t in ("osd", "aaf") for o in TRACK_OBJECTS[t]]


def all_track_files():
    out = set(INTEGRATION_FILES)
    for files in TRACK_FILES.values():
        out |= files
    return out
