"""Which ICD change a retro3dfx-gl clone holds, read from its git HISTORY - never
from the code a test is about to check (helper, not a test; clean-room lane).

WHY. A guard that decides whether to run by looking for its own fix SKIPS when a
later merge loses the fix: the suite stays green while the defect ships again.
The review of the ICD 0.1.94 reuse track (2026-12-16) showed exactly that: with
tnlc_realloc taken out of fork 6caafb4 again (the four grows back on
_mesa_realloc - the use-after-free the 0.1.93 audit found, on the default path of
every OpenGL process), test_icd_audit_reuse_source, test_icd_compact_real_mesa,
test_icd_tnlreuse_source and test_icd_doom3_source gave 31 passed, 46 skipped,
0 failed - every guard of the fix had skipped, because each one looked for
`tnlc_realloc(` to decide whether the clone was new enough.

So a guard asks instead whether the clone's commit is AT OR AFTER the change
that brought the fix in (at_or_after):

  * one of the change's commits is an ancestor of the clone's HEAD - a
    fast-forward or a merge keeps it (that is how fork master has taken every
    release so far: 0.1.93 r9/r10 fast-forwarded, 0.1.91 merged); or
  * a commit in HEAD's history carries one of the change's SUBJECT lines, as its
    subject or as a whole line of its message - a cherry-pick or a rebase keeps
    the subject, and git's own squash message lists every squashed subject; or
  * the caller's own content probe says the fix is there (an uncommitted tree
    being worked on) - a probe can only make a check RUN, never skip it.

At or after -> the check runs, and a fix that is missing FAILS. Before it (fork
master today: ICD 0.1.93 r10, 26d6ee5) -> the caller skips LOUDLY. A clone whose
history cannot be read (no git, not a repository) -> None: the caller skips
loudly and says the release could not be told.

What is NOT recognised: a landing that keeps neither the commits nor their
subjects (a squash given a new message). Whoever lands that way adds the landed
commit to the change's `commits` below in the same change.
"""
import subprocess
from pathlib import Path

# The 0.1.93 audit's "reuse" group fixed (RETROGL_TNL_COMPACT's grows through
# tnlc_realloc, fxd3PaletteForDraw's freed pointer, the 64-bit sums, the inline
# gather copy, the skip before fxSetupFXUnits). Two fork branches carry the
# same changed lines: retro3dfx-094-reuse 6caafb4 (with RETROGL_TNL_REUSE) and
# retro3dfx-094-compactfix 56d102b (without it).
AUDIT_FIXES = {
    "name": "the ICD 0.1.94 fixes to the 0.1.93 audit's \"reuse\" group "
            "(fork 6caafb4 / 56d102b)",
    "commits": ("6caafb4dffaaebfe8fea3f3e0e29d831915ca89e",
                "56d102b5b80d12d3a6746a94f77d042745f69439"),
    "subjects": (
        "ICD 0.1.94: the 0.1.93 audit's \"reuse\" group - RETROGL_TNL_COMPACT's scratch "
        "grows get C realloc's contract (tnlc_realloc: _mesa_realloc freed the old block "
        "on a failed malloc and the grows kept it - a use-after-free on the next draw, a "
        "double free on the next grow; fxd3PaletteForDraw drops its pointer the same way), "
        "the compaction sums 64-bit (printed as doubles, counted only for draws really "
        "compacted), the gather's per-vertex copy inline for 4/8/12/16-byte elements, and "
        "a dropped DOT3/cube draw returns before fxSetupFXUnits (its textures were set up, "
        "downloaded and stamped as used before the drop)",
        "ICD 0.1.94 compactfix: the 0.1.93 audit's \"reuse\" group fixed WITHOUT "
        "RETROGL_TNL_REUSE - for a release that drops the reuse switch (it measured no gain "
        "on .124). The same changed lines as retro3dfx-094-reuse 6caafb4: "
        "RETROGL_TNL_COMPACT's scratch grows get C realloc's contract (tnlc_realloc: "
        "_mesa_realloc frees the old block when its malloc fails, and the grows kept the "
        "freed pointer - a use-after-free on the next draw, a double free on the next grow), "
        "fxd3PaletteForDraw drops its pointer on a failed grow, the compaction sums 64-bit "
        "(printed as doubles, counted only for draws really compacted), the gather's "
        "per-vertex copy inline for 4/8/12/16-byte elements, and a dropped DOT3/cube draw "
        "returns before fxSetupFXUnits (its normal map was downloaded and stamped as used "
        "before the drop)",
    ),
}

# RETROGL_TNL_REUSE (branch retro3dfx-094-reuse only - an experiment that measured
# no gain on .124; a release built from retro3dfx-094-compactfix does not carry
# it). The feature commit 08ba675 brought tnl/t_reuse.h; ffbf107 (review fixes)
# and 6caafb4 sit on top of it. 573ce02, the first version on 0.1.93 r8, has the
# feature commit's subject.
REUSE = {
    "name": "RETROGL_TNL_REUSE (fork retro3dfx-094-reuse 08ba675+, an unlanded experiment "
            "unless that branch lands)",
    "commits": ("08ba675645c7a7eab8c506589eb053201eed19b9",
                "ffbf10779de9072e46f28c2a26ae7fc9e559cb70",
                "6caafb4dffaaebfe8fea3f3e0e29d831915ca89e"),
    "subjects": (
        "ICD 0.1.94 (experimental): RETROGL_TNL_REUSE - the transformed positions of one "
        "draw reused by the next draw of the same vertices with the same transform "
        "(research doom3-v5 r07 T4a, r14); default off, =1 opts in",
    ),
}


# The ICD 0.1.94 release integration (fork retro3dfx-094): the four 0.1.94 tracks
# merged, the merge's own d3why fix (34b2604: FXD3_WHY_D3_UNSERVED) and the log
# lines printf-checked (c055c72 rgl_log/rgl_sync, 43b2e84 the rgl_log_x/rgl_sync_x
# declarations). 43b2e84 is the head the final review read; the intermediate
# merges (396356a .. c055c72) carry neither every printf attribute nor (before
# 34b2604) the d3why fix, so test_icd094_merge_source gates on 43b2e84 itself -
# never on the presence of FXD3_WHY_D3_UNSERVED, a name its own check guards
# (a guard that looks for its fix skips when a later merge loses it).
INTEGRATION_094 = {
    "name": "the ICD 0.1.94 integration (fork retro3dfx-094 43b2e84)",
    "commits": ("43b2e84ea44650e14a3c54584c221da3e3ef5a91",),
    "subjects": (
        "ICD 0.1.94 integration: the rgl_log_x / rgl_sync_x wrappers are printf-checked too "
        "(fxdd.c, fxddtex.c, fxcube.c declarations)",
    ),
}


# ICD 0.1.95: the vertex-buffer guard and RETROGL_VBO (fork branch
# retro3dfx-095-vboguard). Its checks run on a clone at or after the commit that
# brought them, so a merge that LOSES the guard fails instead of skipping.
VBOGUARD = {
    "name": "the ICD 0.1.95 vertex-buffer guard and RETROGL_VBO (fork retro3dfx-095-vboguard)",
    "commits": ("eac2117ca93e186c838d1d47a27b77951087beaf",),
    "subjects": (
        "ICD 0.1.95: the vertex-buffer guard - no draw reads past the end of a buffer object "
        "(an array past its buffer reads its current value for that draw, positions past "
        "theirs drop it; DOOM 3's ARB path recorded its vertex-colour pointer against the "
        "lighting cache and 0.1.94 died reading past it) - and RETROGL_VBO (default doom3: "
        "GL_ARB_vertex_buffer_object withheld from RETROGL_EMULATE's scope, where DOOM 3's "
        "own memory gives the right colours)",
    ),
}
# The 0.1.95 review's fixes on top of the guard (fork retro3dfx-095-vboguard
# d966fc8): glDrawRangeElements' range path bounded by the largest index when an
# array is in a buffer object, Mesa's GL_BOOLEAN edge-flag type sized and
# imported, RETROGL_VBO's all/none, the reuse log's direction. The real-Mesa and
# source tests describe this state, so they gate on it - a clone at eac2117
# alone has the dropped glDrawRangeElements and the NULL edge-flag import.
VBOGUARD_REVIEW = {
    "name": "the ICD 0.1.95 review fixes to the vertex-buffer guard (fork retro3dfx-095-vboguard d966fc8)",
    "commits": ("d966fc87bdbbea04e69f02fe0a92a624b67de611",),
    "subjects": (
        "ICD 0.1.95 review: glDrawRangeElements' range path reads [0, the largest index] when "
        "an array is in a buffer object (a legal end past a buffer whose indices all lie inside "
        "it was dropped or given current values), Mesa's GL_BOOLEAN edge-flag type sized one "
        "byte by the guard and imported as unsigned bytes (Mesa 6.2 called a NULL translate "
        "function for every edge-flag array drawn with unfilled polygons), RETROGL_VBO takes "
        "all/none, and the reuse log says nothing can be keyed while vertex buffers are "
        "withheld",
    ),
}

# ICD 0.1.99: RETROGL_CUBEMAP's default became "doom3" - face inside
# RETROGL_EMULATE's scope, skip outside it (fork branch retro3dfx-099-facedefault
# ae3ddc0, user decision 2026-12-18). Before it (0.1.94-0.1.98) the default was
# skip everywhere; a clone of one of those releases is checked against THAT.
FACEDEFAULT = {
    "name": "the ICD 0.1.99 RETROGL_CUBEMAP default doom3 (fork retro3dfx-099-facedefault ae3ddc0)",
    "commits": ("ae3ddc01baa7d0fde202a464e323d87bb5675d20",),
    "subjects": (
        "ICD 0.1.99: RETROGL_CUBEMAP defaults to \"doom3\" - face by face inside "
        "RETROGL_EMULATE's scope (DOOM 3), skip outside it",
    ),
}


LIGHTSPLIT = {
    "name": "the ICD 0.1.100 candidate RETROGL_LIGHTSPLIT (fork retro3dfx-0100-lightsplit 0f9ba30, "
            "revision 2 b102002, revision 3 0b1b4e1, revision 4 f2d7ec2)",
    "commits": ("0f9ba3069d38948610d4b012744452241e77a19f",
                "b10200274bdf64a574b35f068c1667d99ca5a84a",
                "0b1b4e1c59f0b8aefcb2baf157c37331f87d1f71",
                "f2d7ec2bd526bc5ef94a89d89b33875e6e058027"),
    "subjects": (
        "RETROGL_LIGHTSPLIT: cut a vertex-mode DOT3 triangle where the chip interpolates "
        "its light term badly (candidate, ICD queue B1)",
        "RETROGL_LIGHTSPLIT rev 2: exact coverage - cut only shared edges, nothing under "
        "the pieces (0.1.100-lsplit2)",
        "RETROGL_LIGHTSPLIT rev 3: revision 2's cuts at less cost (0.1.100-lsplit3)",
        "RETROGL_LIGHTSPLIT rev 4: the edge set's range sized to the draw (0.1.100-lsplit4)",
    ),
}

# ICD 0.1.100, the release: the light split made opt-in (fxdoom3.h fxdm_offon). Before it, every
# candidate build read RETROGL_LIGHTSPLIT with fxdm_onoff (unset = on).
LIGHTSPLIT_OPTIN = {
    "name": "ICD 0.1.100's opt-in RETROGL_LIGHTSPLIT (fork retro3dfx-0100-lightsplit d9b2ed2)",
    "commits": ("d9b2ed24c3dbc1291cb5dd484ec933a480719b1c",),
    "subjects": (
        "ICD 0.1.100: RETROGL_LIGHTSPLIT is opt-in (fxdm_offon - only an on word turns it on; "
        "unset, an off word or an unknown word is 0.1.99's draw)",
    ),
}


# ICD 0.1.102 candidate RETROGL_STRIPS (fork retro3dfx-0102-strips 920ded0, on 0.1.101-cull3):
# an indexed GL_TRIANGLES list sent as Glide strips where it chains (fxstrip.h).
STRIPS = {
    "name": "the ICD 0.1.102 candidate RETROGL_STRIPS (fork retro3dfx-0102-strips 920ded0)",
    "commits": ("920ded00be5efb3530efb7f579860a7fff142b21",),
    "subjects": (
        "ICD 0.1.102-strips1 candidate: RETROGL_STRIPS (opt-in) sends an indexed GL_TRIANGLES "
        "list as Glide strips where it chains",
    ),
}

# ICD 0.1.103 candidate RETROGL_UBCOLOR (fork retro3dfx-0103-ubcolor dfcd559, on 0.1.102-strips1):
# a GL_UNSIGNED_BYTE colour array goes into the Glide vertex as its own bytes (fxubcol.h).
UBCOLOR = {
    "name": "the ICD 0.1.103 candidate RETROGL_UBCOLOR (fork retro3dfx-0103-ubcolor dfcd559)",
    "commits": ("dfcd55924ecc378138fad762e512957f8ee8cada",),
    "subjects": (
        "ICD 0.1.103-ubcolor1 candidate: RETROGL_UBCOLOR (opt-in) puts a GL_UNSIGNED_BYTE colour "
        "array into the vertex as its own bytes",
    ),
}

# ICD 0.1.105 candidate RETROGL_TEXROUND (fork retro3dfx-0105-texround 54b8096, on 0.1.104 372aa8a):
# a 16-bit texel is stored as the code nearest its source under MSB replication (main/texround16.h).
TEXROUND = {
    "name": "the ICD 0.1.105 candidate RETROGL_TEXROUND (fork retro3dfx-0105-texround 54b8096)",
    "commits": ("54b8096b8c91e419bbca588713f9b0f1e14ee8a7",),
    "subjects": (
        "ICD 0.1.105 candidate: RETROGL_TEXROUND - a 16-bit texel (565/4444/1555 colour) is "
        "stored as the code nearest its source under the TMU's MSB replication "
        "(main/texround16.h); on unless 0 or an off word",
    ),
}

def _git(where, *args):
    """(returncode, stdout bytes); returncode None when git cannot be run."""
    try:
        r = subprocess.run(["git", "-C", str(where), *args], capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return None, b""
    return r.returncode, r.stdout


def repo_root(path):
    """The retro3dfx-gl work tree holding `path`, or None when `path` is in no git
    repository or in one that is not a Mesa tree (a test's temporary copy of a
    few files may sit inside another repository - this one's history must never
    be read as the fork's)."""
    rc, out = _git(path, "rev-parse", "--show-toplevel")
    if rc != 0:
        return None
    root = Path(out.decode("utf-8", "replace").strip())
    if not (root / "src" / "mesa" / "main" / "mtypes.h").is_file():
        return None
    return root


def judge(root, change, rev="HEAD"):
    """True = `rev` of the repository at `root` is at or after `change` (by
    ancestry or by a subject line in its history), False = before it, None = the
    history could not be read."""
    rc, _ = _git(root, "rev-parse", "--verify", "--quiet", rev + "^{commit}")
    if rc != 0:
        return None
    for c in change["commits"]:
        rc, _ = _git(root, "merge-base", "--is-ancestor", c, rev)
        if rc == 0:
            return True
        if rc is None:
            return None
        # 1 = not an ancestor; 128 = the commit is not in this object store
    rc, out = _git(root, "log", "--format=%x1e%B", rev)
    if rc != 0:
        return None
    want = {s.strip() for s in change["subjects"]}
    for msg in out.decode("utf-8", "replace").split("\x1e"):
        if any(line.strip() in want for line in msg.splitlines()):
            return True
    return False


def at_or_after(path, change, probe=None):
    """Whether the retro3dfx-gl clone holding `path` is at or after `change`:
    True / False / None (the release cannot be told: not a repository). `probe`
    (optional, a callable of no arguments) is the caller's own content check: when
    it returns true the clone counts as at or after - a probe can only make a
    check run, never make it skip."""
    if probe is not None and probe():
        return True
    root = repo_root(path)
    if root is None:
        return None
    return judge(root, change)


def pick_clone(candidates, change, exists, probe=None):
    """The first candidate path for which exists(path) holds and the clone is at
    or after `change`; else (None, why) with why naming the candidates seen and
    their state, for the caller's loud skip."""
    seen = []
    for c in candidates:
        if not exists(c):
            continue
        state = at_or_after(c, change, (lambda c=c: probe(c)) if probe else None)
        if state:
            return c, ""
        seen.append(f"{c}: {'history unreadable' if state is None else 'before it'}")
    return None, ("; ".join(seen) if seen else "no clone found")
