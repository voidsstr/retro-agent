"""icd_fork_history.py - telling which ICD change a retro3dfx-gl clone holds from
its git HISTORY - and the guards that now use it (clean-room lane, ICD 0.1.94).

REVIEW FINDING (2026-12-16, major): the guards of the 0.1.93 audit's "reuse"
fixes decided whether to run by looking for the fix - test_icd_audit_reuse_source
and test_icd_compact_real_mesa skipped unless t_array_api.c contained
`tnlc_realloc(`. With the fix taken out of fork 6caafb4 again (the four grows
back on _mesa_realloc: the use-after-free on the default path of every OpenGL
process), those files plus test_icd_tnlreuse_source and test_icd_doom3_source
gave 31 passed, 46 skipped, 0 failed: a revert shipped green.

So here:
  (a) the helper's verdicts on the fork's real commits: 0.1.93 r10 (fork master)
      is before both changes; 6caafb4 and 56d102b are after the audit fixes; only
      the reuse branch carries RETROGL_TNL_REUSE; a merge (ancestry), a
      cherry-pick and git's squash message (a subject line) keep the verdict; a
      landing with a new message is NOT recognised (the documented limit); a
      revert on top of the fix is still "after" (that is the point);
  (b) the subjects the helper matches are the commits' own;
  (c) END TO END: in a temporary clone of the fork whose HEAD is a fix commit
      but whose tree lost the fix, the guards FAIL - test_icd_audit_reuse_source,
      test_icd_compact_real_mesa (its by-name check) and, for a lost t_reuse.h,
      test_icd_tnlreuse_source; at 0.1.93 r10 they skip loudly. Checked against
      the old gates: (c) fails there (the guards skipped).

The fork's objects come from the clone under voodoo-cleanroom/build/ (this
checkout's, else the main tree's), shared read-only (git clone --shared into a
temporary directory: the clone's refs, index and working tree are never
touched). Without one, every check here SKIPS loudly; a check whose commits the
clone no longer holds (a branch deleted and pruned after a landing) skips loudly
on its own, the others still run.
"""
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import icd_fork_history as ifh  # noqa: E402

ROOT = HERE.parents[1]
CLONES = (ROOT / "voodoo-cleanroom/build/retro3dfx-gl",
          Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-gl"))
R10 = "26d6ee5e56c7de8751d1dc381f30994799c43564"       # fork master, ICD 0.1.93 r10
REUSE_HEAD = "6caafb4dffaaebfe8fea3f3e0e29d831915ca89e"  # retro3dfx-094-reuse
COMPACTFIX = "56d102b5b80d12d3a6746a94f77d042745f69439"  # retro3dfx-094-compactfix
FEATURE = "08ba675645c7a7eab8c506589eb053201eed19b9"     # RETROGL_TNL_REUSE itself


def _git(where, *args, check=True, inp=None):
    r = subprocess.run(["git", "-C", str(where), *args], capture_output=True, input=inp,
                       timeout=120)
    if check and r.returncode:
        raise RuntimeError(f"git {' '.join(args[:3])} failed: {r.stderr.decode()[-300:]}")
    return r.stdout.decode("utf-8", "replace").strip()


@pytest.fixture(scope="module")
def source():
    """The git directory of a fork clone whose object store holds every commit named
    here (a clone's worktree resolves to the repository it belongs to)."""
    for c in CLONES:
        if not (c / ".git").exists():
            continue
        r = subprocess.run(["git", "-C", str(c), "rev-parse", "--path-format=absolute",
                            "--git-common-dir"], capture_output=True, text=True)
        if r.returncode:
            continue
        common = Path(r.stdout.strip())
        if subprocess.run(["git", "--git-dir", str(common), "cat-file", "-e", f"{R10}^{{commit}}"],
                          capture_output=True).returncode == 0:
            return common
    pytest.skip("no retro3dfx-gl clone holding 26d6ee5 (0.1.93 r10) under voodoo-cleanroom/build/ "
                "- the fork-history checks did NOT run")


def _need(repo, *revs):
    """Skip THIS check loudly when the fork's object store lacks a commit it uses
    (a branch deleted after a landing and pruned): the other checks still run."""
    missing = [r[:7] for r in revs
               if subprocess.run(["git", "-C", str(repo), "cat-file", "-e", r + "^{commit}"],
                                 capture_output=True).returncode]
    if missing:
        pytest.skip(f"the fork clone's history has no {', '.join(missing)} - this check did NOT run")


@pytest.fixture(scope="module")
def scratch(source, tmp_path_factory):
    """A throwaway clone sharing the fork's objects read-only (nothing checked out)."""
    d = tmp_path_factory.mktemp("forkhist") / "fork"
    subprocess.run(["git", "clone", "-q", "--shared", "--no-checkout", str(source), str(d)],
                   check=True, capture_output=True, timeout=300)
    _git(d, "config", "user.name", "icd-fork-history test")
    _git(d, "config", "user.email", "test@invalid")
    return d


def _commit(repo, tree_of, parents, message):
    """A new commit (plumbing - no checkout) with `tree_of`'s tree."""
    args = ["commit-tree", f"{tree_of}^{{tree}}"]
    for p in parents:
        args += ["-p", p]
    return _git(repo, *args, inp=message.encode())


def _subject(repo, rev):
    return _git(repo, "log", "-1", "--format=%s", rev)


# ---- (a) the verdicts -----------------------------------------------------------
def test_fork_master_r10_is_before_both_changes(scratch):
    _need(scratch, R10)
    assert ifh.judge(scratch, ifh.AUDIT_FIXES, R10) is False
    assert ifh.judge(scratch, ifh.REUSE, R10) is False


def test_both_fix_branches_are_after_the_audit_fixes(scratch):
    _need(scratch, REUSE_HEAD, COMPACTFIX)
    assert ifh.judge(scratch, ifh.AUDIT_FIXES, REUSE_HEAD) is True
    assert ifh.judge(scratch, ifh.AUDIT_FIXES, COMPACTFIX) is True


def test_only_the_reuse_branch_carries_the_switch(scratch):
    _need(scratch, FEATURE, REUSE_HEAD, COMPACTFIX)
    assert ifh.judge(scratch, ifh.REUSE, FEATURE) is True
    assert ifh.judge(scratch, ifh.REUSE, REUSE_HEAD) is True
    # compactfix's message says "WITHOUT RETROGL_TNL_REUSE": no subject line matches
    assert ifh.judge(scratch, ifh.REUSE, COMPACTFIX) is False


def test_a_merge_keeps_the_verdict(scratch):
    _need(scratch, COMPACTFIX)
    merge = _commit(scratch, COMPACTFIX, [R10, COMPACTFIX], "Merge retro3dfx-094-compactfix\n")
    assert ifh.judge(scratch, ifh.AUDIT_FIXES, merge) is True


def test_a_cherry_pick_keeps_the_verdict_by_its_subject(scratch):
    _need(scratch, COMPACTFIX, FEATURE)
    msg = _git(scratch, "log", "-1", "--format=%B", COMPACTFIX) + "\n"
    pick = _commit(scratch, COMPACTFIX, [R10], msg)
    r = subprocess.run(["git", "-C", str(scratch), "merge-base", "--is-ancestor", COMPACTFIX, pick])
    assert r.returncode == 1, "the cherry-pick must not be a descendant (that is the case tested)"
    assert ifh.judge(scratch, ifh.AUDIT_FIXES, pick) is True
    feat = _commit(scratch, FEATURE, [R10], _git(scratch, "log", "-1", "--format=%B", FEATURE))
    assert ifh.judge(scratch, ifh.REUSE, feat) is True


def test_git_squash_message_keeps_the_verdict(scratch):
    """`git merge --squash` writes 'Squashed commit of the following:' with every
    squashed commit's message indented under it."""
    _need(scratch, REUSE_HEAD)
    msg = ("Squashed commit of the following:\n\ncommit %s\nAuthor: x <x@invalid>\n\n    %s\n"
           % (REUSE_HEAD, _subject(scratch, REUSE_HEAD)))
    sq = _commit(scratch, REUSE_HEAD, [R10], msg)
    assert ifh.judge(scratch, ifh.AUDIT_FIXES, sq) is True


def test_a_landing_with_a_new_message_is_not_recognised(scratch):
    _need(scratch, COMPACTFIX)
    """The documented limit: neither the commit nor its subject survives. Whoever
    lands that way adds the landed commit to the change's `commits`."""
    sq = _commit(scratch, COMPACTFIX, [R10], "ICD 0.1.94 lands\n")
    assert ifh.judge(scratch, ifh.AUDIT_FIXES, sq) is False
    assert ifh.judge(scratch, dict(ifh.AUDIT_FIXES, commits=(sq,)), sq) is True


def test_a_revert_on_top_of_the_fix_is_still_after_it(scratch):
    _need(scratch, REUSE_HEAD)
    """The point of the helper: a tree that LOST the fix after it landed is judged
    by its history, so the guards run - and fail."""
    lost = _commit(scratch, R10, [REUSE_HEAD], "merge conflict resolved the old way\n")
    assert ifh.judge(scratch, ifh.AUDIT_FIXES, lost) is True
    assert ifh.judge(scratch, ifh.REUSE, lost) is True


def test_a_tree_outside_a_fork_clone_is_unknown(tmp_path):
    assert ifh.at_or_after(tmp_path, ifh.AUDIT_FIXES) is None
    # inside a git repository that is not a Mesa tree (this repository): unknown,
    # never judged by ITS history
    assert ifh.repo_root(HERE) is None
    assert ifh.at_or_after(HERE, ifh.AUDIT_FIXES) is None
    # a probe can only make a check run
    assert ifh.at_or_after(tmp_path, ifh.AUDIT_FIXES, probe=lambda: True) is True


# ---- (b) the subjects are the commits' own --------------------------------------
@pytest.mark.parametrize("change", ["AUDIT_FIXES", "REUSE"])
def test_every_subject_is_one_of_the_changes_commits(scratch, change):
    ch = getattr(ifh, change)
    _need(scratch, *ch["commits"])
    own = {_subject(scratch, c) for c in ch["commits"]}
    for s in ch["subjects"]:
        assert s in own, f"{change}: a subject no listed commit carries: {s[:70]}..."
    assert len(ch["subjects"]) >= 1


# ---- (c) end to end: the guards fail on a tree that lost the fix ---------------
def _tree(scratch, tmp, rev, files, replace=None, drop=()):
    """A worktree of the scratch clone at `rev` holding only `files`, `replace`
    = {path: rev to take that file from} (the mutation), `drop` = paths removed."""
    d = tmp / ("tree_" + rev[:7] + ("_mut" if replace or drop else ""))
    _git(scratch, "worktree", "add", "-q", "--detach", "--no-checkout", str(d), rev)
    _git(d, "checkout", rev, "--", *files)
    for path, other in (replace or {}).items():
        (d / path).write_bytes(subprocess.run(["git", "-C", str(d), "show", f"{other}:{path}"],
                                              capture_output=True, check=True).stdout)
    for path in drop:
        (d / path).unlink()
    return d


AUDIT_FILES = ("src/mesa/main/mtypes.h", "src/mesa/tnl/t_array_api.c",
               "src/mesa/drivers/glide/fxsetup.c", "src/mesa/drivers/glide/fxtris.c",
               "src/mesa/drivers/glide/fxapi.c")
REUSE_FILES = AUDIT_FILES + ("src/mesa/tnl/t_reuse.h", "src/mesa/main/retrogen.h",
                             "src/mesa/drivers/glide/fxcaps.h")


def _expect_fail(fn):
    """fn must FAIL - any error pytest would report as a failure (an assertion, a
    file it needs gone, a function it looks for missing). A SKIP is the defect this
    file exists for (pytest's Skipped is not an Exception: it is caught first)."""
    try:
        fn()
    except pytest.skip.Exception as e:
        pytest.fail(f"{fn.__name__} SKIPPED on a clone whose history holds the change but "
                    f"whose tree lost it ({e}) - a revert would ship green")
    except Exception:
        return
    pytest.fail(f"{fn.__name__} passed on a tree that lost the change")


def _module(name):
    __import__(name)
    return sys.modules[name]


def test_the_audit_guards_fail_on_a_tree_that_lost_the_fix(scratch, tmp_path, monkeypatch):
    _need(scratch, COMPACTFIX)
    lost = _tree(scratch, tmp_path, COMPACTFIX, AUDIT_FILES,
                 replace={"src/mesa/tnl/t_array_api.c": R10})
    audit = _module("test_icd_audit_reuse_source")
    monkeypatch.setattr(audit, "CANDIDATES", (lost / "src/mesa",))
    _expect_fail(audit.test_no_scratch_grow_keeps_a_pointer_across_a_failed_mesa_realloc)
    _expect_fail(audit.test_the_compaction_sums_are_64_bit_and_printed_without_lu)
    _expect_fail(audit.test_the_gather_copies_without_a_call_per_vertex)
    compact = _module("test_icd_compact_real_mesa")
    monkeypatch.setattr(compact, "CANDIDATES", (lost,))
    _expect_fail(compact.test_the_clone_still_has_the_fix)


def test_the_audit_guards_run_and_pass_on_both_fix_branches(scratch, tmp_path, monkeypatch):
    _need(scratch, COMPACTFIX, REUSE_HEAD)
    audit = _module("test_icd_audit_reuse_source")
    compact = _module("test_icd_compact_real_mesa")
    for rev in (COMPACTFIX, REUSE_HEAD):
        t = _tree(scratch, tmp_path, rev, AUDIT_FILES)
        monkeypatch.setattr(audit, "CANDIDATES", (t / "src/mesa",))
        monkeypatch.setattr(compact, "CANDIDATES", (t,))
        audit.test_no_scratch_grow_keeps_a_pointer_across_a_failed_mesa_realloc()
        audit.test_the_compaction_sums_are_64_bit_and_printed_without_lu()
        compact.test_the_clone_still_has_the_fix()


def test_the_audit_guards_skip_loudly_before_the_fix(scratch, tmp_path, monkeypatch):
    _need(scratch, R10)
    old = _tree(scratch, tmp_path, R10, AUDIT_FILES)
    audit = _module("test_icd_audit_reuse_source")
    monkeypatch.setattr(audit, "CANDIDATES", (old / "src/mesa",))
    with pytest.raises(pytest.skip.Exception, match="did NOT run"):
        audit._mesa()


def test_the_reuse_guards_fail_on_a_tree_that_lost_the_switch(scratch, tmp_path, monkeypatch):
    _need(scratch, REUSE_HEAD)
    lost = _tree(scratch, tmp_path, REUSE_HEAD, REUSE_FILES,
                 drop=("src/mesa/tnl/t_reuse.h",))
    reuse = _module("test_icd_tnlreuse_source")
    monkeypatch.setattr(reuse, "CANDIDATES", (lost / "src/mesa",))
    _expect_fail(reuse.test_the_pin_is_the_fork_header_byte_for_byte)
    _expect_fail(reuse.test_the_capability_markers_are_values_the_parser_knows)


def test_the_reuse_guards_skip_on_the_compactfix_branch(scratch, tmp_path, monkeypatch):
    _need(scratch, COMPACTFIX)
    t = _tree(scratch, tmp_path, COMPACTFIX, AUDIT_FILES)
    reuse = _module("test_icd_tnlreuse_source")
    monkeypatch.setattr(reuse, "CANDIDATES", (t / "src/mesa",))
    with pytest.raises(pytest.skip.Exception, match="did NOT run"):
        reuse._mesa()
