#!/usr/bin/env python3
"""mergecheck.py <repo> <base> <ours> <theirs> <merged tree-ish or INDEX>: is the merge each parent's
change and nothing else? For every path either parent changed from the base:
  - changed by one parent only: the merged blob must be that parent's blob;
  - changed by both: the merged file's diff from OURS must be THEIRS's hunks (base..theirs), and its diff
    from THEIRS must be OURS's hunks (base..ours) - hunks compared as their -/+ lines (git diff -U0,
    line numbers and context aside), in order.
Every other path must be the base's blob in all three. Prints each path's verdict and the hunks that
do not match (the conflict resolutions show up there)."""
import subprocess, sys
repo, base, ours, theirs, merged = sys.argv[1:6]
def git(*a):
    return subprocess.run(["git", "-C", repo] + list(a), capture_output=True, text=True, check=True).stdout
def names(a, b):
    return set(git("diff", "--name-only", a, b).split())
def blob(ref, p):
    if ref == "INDEX":
        out = git("ls-files", "-s", "--", p).split()
        return out[1] if out else None
    out = git("ls-tree", ref, "--", p).split()
    return out[2] if out else None
def hunks(a, b, p):
    if b == "INDEX":
        d = git("diff", "-U0", "--cached", a, "--", p)
    else:
        d = git("diff", "-U0", a, b, "--", p)
    res, cur = [], None
    for ln in d.splitlines():
        if ln.startswith("@@"):
            cur = []
            res.append(cur)
        elif cur is not None and (ln.startswith("-") or ln.startswith("+")) and not ln.startswith(("---", "+++")):
            cur.append(ln)
    return [tuple(h) for h in res]
po, pt = names(base, ours), names(base, theirs)
bad = 0
for p in sorted(po | pt):
    if p in po and p not in pt:
        ok = blob(merged, p) == blob(ours, p)
        print(f"{'ok ' if ok else 'BAD'} ours only   {p}")
    elif p in pt and p not in po:
        ok = blob(merged, p) == blob(theirs, p)
        print(f"{'ok ' if ok else 'BAD'} theirs only {p}")
    else:
        a = hunks(ours, merged, p)        # merged - ours: must be theirs's change
        b = hunks(base, theirs, p)
        c = hunks(theirs, merged, p)      # merged - theirs: must be ours's change
        d = hunks(base, ours, p)
        extra1 = [h for h in a if h not in b]
        miss1 = [h for h in b if h not in a]
        extra2 = [h for h in c if h not in d]
        miss2 = [h for h in d if h not in c]
        ok = not (extra1 or miss1 or extra2 or miss2)
        print(f"{'ok ' if ok else 'DIF'} both        {p}: merged-ours {len(a)} hunk(s) vs base-theirs {len(b)}; "
              f"merged-theirs {len(c)} vs base-ours {len(d)}")
        for tag, hs in (("in merged-ours, not base-theirs", extra1), ("in base-theirs, not merged-ours", miss1),
                        ("in merged-theirs, not base-ours", extra2), ("in base-ours, not merged-theirs", miss2)):
            for h in hs:
                print(f"      {tag}:")
                for ln in h:
                    print(f"        {ln}")
        ok = ok
    bad += not ok
print(f"paths changed by a parent: ours {len(po)}, theirs {len(pt)}, both {len(po & pt)}; not matching: {bad}")
