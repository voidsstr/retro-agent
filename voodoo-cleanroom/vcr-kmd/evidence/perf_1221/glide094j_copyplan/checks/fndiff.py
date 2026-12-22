"""Function-by-function diff of two PE DLLs' disassembly, with every address inside each image
replaced by ADDR (a function that differs only in where things landed counts as the same)."""
# [copied from the session's scratch tools into the 094j evidence folder, 2026-12-21; the
#  worktree is found from this file's place (parents[6]) and scratch output goes to
#  $COPYPLAN_WORK or a new temp dir. Talks to nothing outside this host.]

import re, subprocess, sys
OD = "i686-w64-mingw32-objdump"
def image_range(path):
    p = subprocess.run([OD, "-p", path], capture_output=True, text=True).stdout
    base = int(re.search(r"^ImageBase\s+([0-9a-fA-F]+)", p, re.M).group(1), 16)
    size = int(re.search(r"^SizeOfImage\s+([0-9a-fA-F]+)", p, re.M).group(1), 16)
    return base, base + size
def funcs(path):
    lo, hi = image_range(path)
    out = subprocess.run([OD, "-d", "--no-show-raw-insn", path], capture_output=True, text=True).stdout
    def norm(m):
        v = int(m.group(0), 16)
        return "ADDR" if lo <= v < hi else m.group(0)
    fs, cur = {}, None
    for line in out.splitlines():
        m = re.match(r"^[0-9a-f]{8} <(.+)>:$", line)
        if m:
            cur = m.group(1); fs[cur] = []; continue
        if cur is None or not line.strip() or "\t" not in line:
            continue
        ins = line.split("\t", 1)[1]
        ins = re.sub(r"<[^>]*>", "<>", ins)
        ins = re.sub(r"\b(?:0x)?[0-9a-f]{6,8}\b", norm, ins)
        fs[cur].append(ins.strip())
    return fs
if __name__ == "__main__":
    a, b = funcs(sys.argv[1]), funcs(sys.argv[2])
    only_a = sorted(set(a) - set(b)); only_b = sorted(set(b) - set(a))
    changed = sorted(n for n in set(a) & set(b) if a[n] != b[n])
    print(f"functions: {len(a)} vs {len(b)}; only in first: {only_a}; only in second: {only_b}")
    print(f"changed ({len(changed)}):")
    for n in changed:
        print(f"  {n}: {len(a[n])} -> {len(b[n])} instructions")
