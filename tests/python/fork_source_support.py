"""Reading our forks' source at a BRANCH the clone's checkout is not on - read-only.

The 3dfx Control Panel (scripts/3dfx/3dfxctl, 2.3.0+) offers a value only where
the installed DLL DECLARES it: capability markers, "RETROGL_CAP:<VAR>=<value>" in
our ICD (fork retro3dfx-gl, fxcaps.h) and "RETRO3DFX_CAP:<VAR>=<value>" in our h5
Glide (fork retro3dfx-glide, gcaps.h / hwcaaf.c). A panel value whose build is on a
fork branch that is not yet on the fork's mainline - so not in the gitignored
clone's checkout under voodoo-cleanroom/build/ - is checked AT THAT BRANCH, through
the clone's own object store (git grep / git show on the ref). The clone's working
tree, index and refs are never touched.

A ref the clone does not have is reported (has_ref), so a caller can SKIP LOUDLY -
never pass. Used by tests/python/test_3dfxctl_settings.py (a gated row's name is
read by the build that declares its values) and tests/python/test_icd_caps_source.py
(every marker the panel gates on is declared by the build that implements it).
"""
import io
import os
import re
import shutil
import subprocess
import tarfile
from pathlib import Path

MAIN_CR = Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom")

# The values the panel gates on that only a fork BRANCH declares so far - each
# marker with the branch that implements it (panel 2.4.0, 2026-12-16: the ICD's
# 0.1.94 tracks, our h5 Glide's tracks on 104fa84). Only a marker NAMED here may
# be found at a branch: any other marker the panel gates on must be declared by
# the clone's checkout - a typo on the mainline is not excused because some
# older branch still spells the value right. A marker the checkout declares never
# consults its branch; once a branch is merged and the clone updated, delete its
# lines here (a stale line is harmless).
PENDING_MARKERS = {
    # (ICD 0.1.94's RETROGL_CUBEMAP=face and RETROGL_TNL_REUSE=doom3/1 lines went with
    # the 0.1.94 landing: fork master 867a435 declares them in the checkout. ICD 0.1.95's
    # RETROGL_VBO=1/0, gated by panel 2.4.4, were never pending here: the 0.1.95 release
    # moved fork master and the main tree's clone to d966fc8 first, 2026-12-17.)
    "RETRO3DFX_CAP:FX_GLIDE_OSD=fps": "origin/retro3dfx-osd",               # gcaps.h, gosd.c
    "RETRO3DFX_CAP:FX_GLIDE_OSD=full": "origin/retro3dfx-osd",
    "RETRO3DFX_CAP:FX_GLIDE_OSD_KEY=*": "origin/retro3dfx-osd",
    "RETRO3DFX_CAP:FX_GLIDE_OSD_POS=tr": "origin/retro3dfx-osd",
    "RETRO3DFX_CAP:FX_GLIDE_OSD_POS=bl": "origin/retro3dfx-osd",
    "RETRO3DFX_CAP:FX_GLIDE_OSD_POS=br": "origin/retro3dfx-osd",
    "RETRO3DFX_CAP:FX_GLIDE_AA_FILTER=qx_sharp": "origin/retro3dfx-quincunx",  # hwcaaf.c
    "RETRO3DFX_CAP:FX_GLIDE_AA_FILTER=qx_smooth": "origin/retro3dfx-quincunx",
    "RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=auto": "origin/retro3dfx-quincunx",
    "RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-0.25": "origin/retro3dfx-quincunx",
    "RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-0.5": "origin/retro3dfx-quincunx",
    "RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-0.75": "origin/retro3dfx-quincunx",
    "RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-1.0": "origin/retro3dfx-quincunx",
    "RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-1.5": "origin/retro3dfx-quincunx",
    "RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=-2.0": "origin/retro3dfx-quincunx",
    "RETRO3DFX_CAP:FX_GLIDE_AA8_ROOKS=1": "origin/retro3dfx-quincunx",
}

# The fork branch whose fxcaps.h tests/native/fxcaps_pin.h was copied from, while that
# branch is not yet the fork's master; None when the pin is the fork master's. ICD 0.1.95's
# tests landed (1900bd25) with the pin copied from retro3dfx-095-vboguard while the main
# tree's clone was still on 0.1.94, and test_the_pin_is_the_forks_fxcaps_byte_for_byte
# failed in every checkout reading that clone (found 2026-12-17: the landing's suite ran in
# a worktree whose own clone was the branch). Name the branch here when a pin lands before
# its release: a clone behind it is then checked at THAT branch, as the panel's gates on
# pending values are (PENDING_MARKERS). Clear it in the release that moves the main tree's
# clone (test_the_pending_pin_branch_is_not_an_excuse_once_it_is_checked_out).
# It covers every ICD pin judged this way - fxcaps_pin.h (test_icd_caps_source.py) and
# fxdoom3_pin.h (test_icd_doom3_source.py) - and the panel's defaults check (d). Found
# 2026-12-19: the main tree's clone sat at 0.1.97 (972c3b9) while 0.1.99's pins landed, so
# those three tests failed in every checkout that reads it; the 0.1.100 pins came from
# retro3dfx-0100-lightsplit, and the 0.1.104 pins (RETROGL_UBCOLOR on by default, CULL,
# TRILINEAR, STRIPS and UBCOLOR declared) come from retro3dfx-0104 (2026-12-21), which
# descends from it and from the main tree's 0.1.97.
PENDING_ICD_PIN_REF = "origin/retro3dfx-0104"


def pending_icd_ref(root):
    """PENDING_ICD_PIN_REF when the clone at `root` holds it and its checkout is strictly
    BEHIND it (an ancestor of it, not the same commit): the ICD the pins and the panel's
    defaults are judged against is then that branch's. None otherwise - a clone at the
    branch, past it or on another line is judged by its own checkout."""
    ref = PENDING_ICD_PIN_REF
    if not ref or not has_ref(root, ref):
        return None
    rc1, head = _git(root, "rev-parse", "HEAD")
    rc2, tip = _git(root, "rev-parse", ref + "^{commit}")
    if rc1 != 0 or rc2 != 0 or head.strip() == tip.strip():
        return None
    return ref if is_ancestor(root, "HEAD", ref) else None


def pending_branch(markers):
    """The one branch that declares every marker in `markers` - or None when one of
    them is not a pending marker, or they are spread over several branches."""
    refs = {PENDING_MARKERS.get(m) for m in markers}
    return refs.pop() if len(refs) == 1 and None not in refs else None


def clone_root(sub, probe, repo):
    """The fork clone voodoo-cleanroom/build/<sub> of this checkout, else the main
    tree's, that carries `probe` (a path inside it); None when neither does."""
    for cr in (Path(repo) / "voodoo-cleanroom", MAIN_CR):
        root = cr / "build" / sub
        if (root / probe).exists():
            return root
    return None


def _git(root, *args):
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, timeout=120)
    return r.returncode, r.stdout


def has_ref(root, ref):
    """1 = the clone's object store has the commit `ref` names."""
    if root is None:
        return False
    rc, _ = _git(root, "rev-parse", "--verify", "--quiet", ref + "^{commit}")
    return rc == 0


def is_ancestor(root, older, newer):
    """1 = commit `older` is an ancestor of (or is) `newer` in the clone at root."""
    rc, _ = _git(root, "merge-base", "--is-ancestor", older, newer)
    return rc == 0


def files_containing(root, ref, needle, paths):
    """The files under `paths` (repo-relative) at `ref` whose text contains `needle`
    (a fixed string); [] when none. Assumes has_ref()."""
    rc, out = _git(root, "grep", "-l", "-F", needle, ref, "--", *paths)
    if rc not in (0, 1):
        raise RuntimeError(f"git grep {needle!r} at {ref} failed in {root}")
    pre = ref + ":"
    return [ln[len(pre):] if ln.startswith(pre) else ln
            for ln in out.decode("latin-1").splitlines() if ln]


def show(root, ref, path):
    """A file's text at `ref` (latin-1: 3dfx's sources are not UTF-8)."""
    rc, out = _git(root, "show", f"{ref}:{path}")
    if rc != 0:
        raise FileNotFoundError(f"{path} at {ref} in {root}")
    return out.decode("latin-1")


def strip_comments(text):
    """C comments blanked, string literals KEPT (offsets kept)."""
    out, i, n = list(text), 0, len(text)
    while i < n:
        if text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
        elif text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
        elif text[i] in "\"'":
            j = i + 1
            while j < n and text[j] != text[i]:
                j += 2 if text[j] == "\\" else 1
            i = j + 1
            continue
        else:
            i += 1
            continue
        for k in range(i, min(j, n)):
            if out[k] != "\n":
                out[k] = " "
        i = j
    return "".join(out)


LITERAL = re.compile(r'"((?:[^"\\\n]|\\.)*)"')
MARKER = r"(?:CAPS 1|CAP:\w+=[\w.*+-]+|DEFAULT:\w+=[\w.*+-]+)"


def declared_markers(text, prefix):
    """Every capability marker with `prefix` ("RETROGL_" / "RETRO3DFX_") that the
    C source `text` declares as a whole string: a literal of its own (fxcaps.h,
    gcaps.h), or a piece of a NUL-separated blob ("\\0RETRO3DFX_CAP:..." - hwcaaf.c).
    A comment never counts, nor a marker inside a longer string (a log format)."""
    rx = re.compile(re.escape(prefix) + MARKER)
    out = set()
    for m in LITERAL.finditer(strip_comments(text)):
        for piece in m.group(1).split("\\0"):
            if rx.fullmatch(piece):
                out.add(piece)
    return out


# ---- the Voodoo 2 lane's Glide: fork retro3dfx-glide, branch voodoo2-g3(-iter) ----------
# The fork commit this repo's Voodoo 2 tests and docs describe. Every checkout's
# voodoo-cleanroom/build/retro3dfx-glide-v2 is a worktree of build/retro3dfx-glide, so all of
# them share ONE object store, while each may have any branch checked out: the main tree's
# sat on `voodoo2` (83ca6d9, 2026-12-05) while voodoo2-g3 moved on, so every Voodoo 2 source
# test failed in a checkout that reads it - 26 of them, found 2026-12-20 landing 7ab0eb3's
# tests from a throwaway worktree (test_voodoo2_cmd_transport.py and
# test_voodoo2_glide_fixes.py had failed there unnoticed since they landed). Bump the pin in
# the commit whose tests need a newer fork; a newer fork commit alone never needs it.
# 2026-12-23: e2706dd on voodoo2-g3-iter (was 9b594e6 on voodoo2-g3), the source of the glide2x
# deployed on .243 that day (cff8df2d: the vertex colour sent unpacked, with setup procs of its
# own), so the lane's source tests read what the box runs. test_voodoo2_iter1222_apply.py
# asserts the unpacked switch at this pin. voodoo2-g3-iter sits on voodoo2-g3 (eb967c4).
V2_PIN = "e2706dd1bcdaffce7bccdfef318de4c77a0d72a1"
V2_PIN_BRANCH = "voodoo2-g3-iter"
V2_EXPORT_PATHS = ("glide2x/cvg", "glide3x/cvg", "swlibs")


def export_tree(root, ref, dest, paths):
    """`paths` at commit `ref` of the clone at `root`, written under `dest` once - git archive
    into a sibling temp dir, renamed into place, so a half-written export is never read - and
    reused while its .export-of names `ref`. Reads the object store only: the clone's working
    tree, index and refs are never touched."""
    dest = Path(dest)
    mark = dest / ".export-of"

    def current():
        return mark.is_file() and mark.read_text().strip() == ref

    if current():
        return dest
    rc, tar = _git(root, "archive", "--format=tar", ref, *paths)
    if rc != 0:
        raise RuntimeError(f"git archive {ref} failed in {root}")
    tmp = dest.parent / f"{dest.name}.tmp{os.getpid()}"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(tar)) as tf:
        tf.extractall(tmp, filter="data")
    (tmp / ".export-of").write_text(ref + "\n")
    if current():                       # another run finished first
        shutil.rmtree(tmp, ignore_errors=True)
        return dest
    if dest.exists():
        shutil.rmtree(dest)             # an export of an older pin, or a broken one
    try:
        tmp.rename(dest)
    except OSError:
        shutil.rmtree(tmp, ignore_errors=True)
    return dest


def v2_fork(repo):
    """(root, git_root, why) for the Voodoo 2 lane's fork source, judged against V2_PIN.

    root is the clone's WORKING TREE when its HEAD contains V2_PIN - so a local edit is what
    is tested, and a later fork commit that breaks a pinned feature fails - and otherwise the
    tree AT V2_PIN, exported from the shared object store into
    voodoo-cleanroom/build/v2fork-<pin> (gitignored). Files a build GENERATES (fxinline.h,
    fxgasm.h) are only in a working tree, so a test of one skips loudly on an export, as it
    does on an unbuilt clone. git_root is a clone to run git in. root is None, and `why` says
    so, when there is no clone or its store lacks the pin: the caller SKIPS LOUDLY."""
    clone = clone_root("retro3dfx-glide-v2", "glide2x/cvg", repo)
    if clone is None:
        return None, None, ("retro3dfx-glide-v2 clone absent (git -C "
                            "voodoo-cleanroom/build/retro3dfx-glide worktree add "
                            "../retro3dfx-glide-v2 %s)" % V2_PIN_BRANCH)
    if not has_ref(clone, V2_PIN):
        return None, clone, ("%s lacks the pinned fork commit %s (git -C %s fetch origin %s)"
                             % (clone, V2_PIN[:7], clone, V2_PIN_BRANCH))
    if is_ancestor(clone, V2_PIN, "HEAD"):
        return clone, clone, None
    dest = Path(repo) / "voodoo-cleanroom" / "build" / ("v2fork-" + V2_PIN[:12])
    return export_tree(clone, V2_PIN, dest, V2_EXPORT_PATHS), clone, None


def v2_out_why(out_dir, git_root):
    """None when voodoo2/out's DLLs were built from a fork tree that contains V2_PIN, or when
    it holds no BUILD.txt (no DLLs: the caller's 'absent' skip says so); otherwise why its
    DLLs cannot answer for the pinned source. Read from the 'tree: <path> @ <sha> (<branch>)'
    line build-v2.sh writes."""
    b = Path(out_dir) / "BUILD.txt"
    if not b.is_file():
        return None
    m = re.search(r"^tree: .* @ ([0-9a-f]{7,40}) \(", b.read_text(errors="replace"), re.M)
    if m is None:
        return "%s names no fork commit - rebuild with voodoo-cleanroom/voodoo2/build-v2.sh" % b
    built = m.group(1)
    if git_root is not None and has_ref(git_root, built) and is_ancestor(git_root, V2_PIN, built):
        return None
    return ("voodoo2/out was built from fork %s, which does not contain the pinned %s - "
            "rebuild with voodoo-cleanroom/voodoo2/build-v2.sh" % (built, V2_PIN[:7]))
