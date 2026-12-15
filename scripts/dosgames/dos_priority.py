#!/usr/bin/env python3
"""Put every staged DOS-* title into _priority.txt by POPULARITY RANK.

User directive 2026-12-15: "in the staged games order the dos game staging by
popularity". GAMESYNC copies titles in <library>\\_priority.txt order, and the
DOS block there is kept most-popular-first by the rank in
scripts/dosgames/specs/popular-dos-queue.json. Placing each new title by hand
does not scale to the 141-title queue, so this does it:

    python3 scripts/dosgames/dos_priority.py --dry-run   # show what moves
    python3 scripts/dosgames/dos_priority.py             # publish

Rules (insert_by_rank, tested by tests/python/test_dos_priority.py):
  * Only a STAGED title is added (a library directory DOS-* holding launch.txt):
    a listed name that is not a library title FAILS the validator.
  * A ranked title goes before the first listed DOS-* line with a HIGHER rank;
    with none, after the last RANKED one - lines already listed are never moved,
    including unranked titles placed by hand.
  * An unranked staged title goes at the end of the DOS block.
  * The agent reads only the first 8191 bytes of the file
    (validate-staged-library.py PRIORITY_READ_BYTES): a change that would put a
    title line past that is REFUSED, never written.
  * Line endings are kept (the file is CRLF), and nothing is written when
    nothing changes - the library is not touched for a no-op.

Publishing is ONE sharewrite.py put, verified back through /mnt (md5 + fresh
mtime). _priority.txt is in the library ROOT, which libwrite refuses by design;
writing it does not start a fleet resync (only a new title directory or a
changed _deploy_generation.txt does).
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
QUEUE = os.path.join(HERE, "specs", "popular-dos-queue.json")
LIB_DEFAULT = "/mnt/retro-share/Files/Games-Library"
SHARE_REL = "Files/Games-Library/_priority.txt"
SHAREWRITE = os.path.join(REPO, "scripts", "fleet", "sharewrite.py")
# agent/src/gamesync.c reads this many bytes; validate-staged-library.py pins it
PRIORITY_READ_BYTES = 8191
PREFIX = "DOS-"


def ranks_from_queue(path=QUEUE):
    return {t["lib"]: int(t["rank"]) for t in json.load(open(path))}


def staged_dos_titles(lib):
    """DOS-* library directories that hold a launch.txt (case-insensitive)."""
    out = []
    for d in sorted(os.listdir(lib)):
        full = os.path.join(lib, d)
        if not d.startswith(PREFIX) or not os.path.isdir(full):
            continue
        if any(f.lower() == "launch.txt" for f in os.listdir(full)):
            out.append(d)
    return out


def _is_title(line):
    s = line.strip()
    return bool(s) and not s.startswith(("#", ";"))


def insert_by_rank(lines, staged, ranks):
    """lines: the file's lines WITHOUT line endings. Returns (new_lines, added).
    Never moves or removes a line already there."""
    listed = {l.strip() for l in lines if _is_title(l)}
    new = [t for t in staged if t not in listed]
    if not new:
        return list(lines), []
    dos_idx = [i for i, l in enumerate(lines) if l.strip().startswith(PREFIX) and _is_title(l)]
    if not dos_idx:
        raise ValueError("no DOS- block in _priority.txt - place the first DOS title by hand")
    out = list(lines)
    added = []
    ranked_new = sorted((t for t in new if t in ranks), key=lambda t: ranks[t])
    unranked_new = [t for t in new if t not in ranks]
    for t in ranked_new:
        r = ranks[t]
        dos_idx = [i for i, l in enumerate(out) if l.strip().startswith(PREFIX) and _is_title(l)]
        at = None
        for i in dos_idx:
            ri = ranks.get(out[i].strip())
            if ri is not None and ri > r:
                at = i
                break
        if at is None:
            ranked = [i for i in dos_idx if out[i].strip() in ranks]
            at = (ranked[-1] if ranked else dos_idx[-1]) + 1
        out.insert(at, t)
        added.append(t)
    for t in unranked_new:
        dos_idx = [i for i, l in enumerate(out) if l.strip().startswith(PREFIX) and _is_title(l)]
        out.insert(dos_idx[-1] + 1, t)
        added.append(t)
    return out, added


def titles_past_read(data, limit=PRIORITY_READ_BYTES):
    """Title lines that do not END inside the agent's read window."""
    def names(blob):
        return [r.decode("latin-1").strip()
                for r in blob.replace(b"\r", b"\n").split(b"\n")
                if _is_title(r.decode("latin-1"))]
    head = data[:limit]
    cut = head.rfind(b"\n")
    seen = set(names(head[:cut + 1] if cut >= 0 else b""))
    return [t for t in names(data) if t not in seen]


def render(lines, eol):
    return (eol.join(lines) + eol).encode("latin-1")


def plan(lib, queue=QUEUE):
    path = os.path.join(lib, "_priority.txt")
    data = open(path, "rb").read()
    eol = "\r\n" if b"\r\n" in data else "\n"
    text = data.decode("latin-1")
    lines = text.split(eol)
    if lines and lines[-1] == "":
        lines = lines[:-1]
    new_lines, added = insert_by_rank(lines, staged_dos_titles(lib), ranks_from_queue(queue))
    out = render(new_lines, eol) if added else data
    return data, out, added


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--library", default=LIB_DEFAULT)
    ap.add_argument("--queue", default=QUEUE)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    before, after, added = plan(a.library, a.queue)
    if not added:
        print("_priority.txt already lists every staged DOS title - nothing to do")
        return 0
    lost = titles_past_read(after)
    if lost:
        print("REFUSED: %d title line(s) would lie past byte %d, which the agent never "
              "reads: %s - move notes below the list first"
              % (len(lost), PRIORITY_READ_BYTES, ", ".join(lost[:8])), file=sys.stderr)
        return 2
    ranks = ranks_from_queue(a.queue)
    for t in added:
        print("ADD  %-28s rank %s" % (t, ranks.get(t, "unranked - end of the DOS block")))
    print("%d -> %d bytes; the last title line ends inside the %d-byte read"
          % (len(before), len(after), PRIORITY_READ_BYTES))
    if a.dry_run:
        return 0
    fd, tmp = tempfile.mkstemp(prefix="priority-", suffix=".txt")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(after)
        r = subprocess.run([sys.executable, SHAREWRITE, "put", tmp, SHARE_REL])
        if r.returncode != 0:
            print("PUBLISH FAILED: sharewrite.py put exited %d" % r.returncode, file=sys.stderr)
            return r.returncode
    finally:
        os.unlink(tmp)
    now = open(os.path.join(a.library, "_priority.txt"), "rb").read()
    if now != after:
        print("PUBLISH FAILED: the share does not hold what was written", file=sys.stderr)
        return 3
    print("OK: _priority.txt published and read back byte-identical through /mnt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
