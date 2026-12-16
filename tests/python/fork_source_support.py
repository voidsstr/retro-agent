"""Reading our forks' source at a BRANCH the clone's checkout is not on - read-only.

The 3dfx Control Panel (scripts/3dfx/3dfxctl, 2.3.0+) offers a value only where
the installed DLL DECLARES it: capability markers, "RETROGL_CAP:<VAR>=<value>" in
our ICD (fork retro3dfx-gl, fxcaps.h) and "RETRO3DFX_CAP:<VAR>=<value>" in our h5
Glide (fork retro3dfx-glide, gcaps.h / hwcaaf.c). A panel value whose build is on a
fork branch that is not yet on the fork's mainline - so not in the gitignored
clone's checkout under voodoo-cleanroom/build/ - is checked AT THAT BRANCH, through
the clone's own object store (git grep / git show on the ref). The clone's working
tree, index and refs are never touched.

A ref the clone does not have is reported as None, so a caller can SKIP LOUDLY -
never pass. Used by tests/python/test_3dfxctl_settings.py (a gated row's name is
read by the build that declares its values) and tests/python/test_icd_caps_source.py
(every marker the panel gates on is declared by the build that implements it).
"""
import re
import subprocess
from pathlib import Path

MAIN_CR = Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom")

# Fork branches whose builds declare values the panel gates on before the branch
# is on the fork's mainline (panel 2.4.0, 2026-12-16): the ICD's 0.1.94 tracks and
# our h5 Glide's 104fa84+ tracks. A value the CHECKOUT declares never consults
# them; once a branch is merged and the clone updated, delete its entry here.
PENDING_REFS = {
    "icd": ("origin/retro3dfx-094-cube",      # RETROGL_CUBEMAP=face (fxcube.h)
            "origin/retro3dfx-094-reuse"),    # RETROGL_TNL_REUSE (tnl/t_reuse.h)
    "glide": ("origin/retro3dfx-osd",         # FX_GLIDE_OSD* (gcaps.h, gosd.c)
              "origin/retro3dfx-quincunx"),   # FX_GLIDE_AA_FILTER / _LOD_BIAS / AA8_ROOKS (hwcaaf.c)
}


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
