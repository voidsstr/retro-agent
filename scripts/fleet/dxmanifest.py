#!/usr/bin/env python3
"""DXCORE.LST - the exact list of files DXCORE.EXE copies before DirectSetup runs.

WHY IT EXISTS. DirectX 7's DirectSetup cannot install from the share's UNC path,
so DXCORE 2 (agent/tools/dxcore.c) copies its DIRECTX folder to %TEMP% first.
Its first rehearsal did that by LISTING the share, and copied 771 of DirectX
6.1's 1,469 files while calling the copy complete: Win98's network client drops
long SMB reads from this NAS (error 55), and the folder listing that was open at
that moment simply ended with "no more files". Over that link a listing cannot
tell a short folder from a whole one. So the folder is listed ONCE, here on the
host, and DXCORE copies exactly this list, checks each file's size on the share
against it, and requires the end line's count and total to match:

    # comments
    <bytes><TAB><path relative to the folder, backslashes>
    end<TAB><file count><TAB><total bytes>

The C parser is dx_lst_line() in agent/shared/dxprereq.h; path_ok() here is
dx_lst_path_ok() there (tests/python/test_dxprereq.py compiles the header and
holds the two to the same answers).

    python3 scripts/fleet/dxmanifest.py write <DIRECTX folder> [--out FILE]
    python3 scripts/fleet/dxmanifest.py check <DIRECTX folder>

`write` with no --out writes <folder>/DXCORE.LST, so point it at a LOCAL copy
and publish the result with sharewrite.py (the share is read-only through /mnt).
`check` exits 1 when the list is missing or no longer matches the folder;
validate-staged-library.py runs it for every redist whose run line is DXCORE.EXE.
Regenerate the list whenever anything in the folder changes - DXCORE.EXE too.
"""
import argparse
import os
import sys

NAME = "DXCORE.LST"
PATH_MAX = 200
SEGS_MAX = 5   # dxprereq.h DX_LST_SEGS_MAX: DXCORE deletes its copy to this depth
BAD_CHARS = set(':*?"<>|')


def path_ok(p):
    """dx_lst_path_ok: relative, no drive, no '.'/'..' or empty segment, no
    wildcard or control character, shorter than PATH_MAX, at most SEGS_MAX
    parts."""
    if not p or p[0] in "\\/" or len(p) > PATH_MAX:
        return False
    if any(ord(c) < 32 or c in BAD_CHARS for c in p):
        return False
    segs = p.replace("/", "\\").split("\\")
    if len(segs) > SEGS_MAX:
        return False
    return all(s and s not in (".", "..") for s in segs)


def entries(folder):
    """[(relative path with backslashes, bytes)] for every file under folder
    except the list itself, sorted case-insensitively (stable output)."""
    out = []
    for dp, dns, fns in os.walk(folder):
        dns.sort(key=str.lower)
        for fn in fns:
            full = os.path.join(dp, fn)
            rel = os.path.relpath(full, folder).replace(os.sep, "\\")
            if rel.lower() == NAME.lower():
                continue
            out.append((rel, os.path.getsize(full)))
    out.sort(key=lambda e: e[0].lower())
    return out


def build(folder):
    """The DXCORE.LST bytes for folder (CRLF, latin-1)."""
    ents = entries(folder)
    bad = [r for r, _ in ents if not path_ok(r)]
    if bad:
        raise ValueError("paths DXCORE would refuse: %s" % bad[:5])
    if not ents:
        raise ValueError("%s has no files" % folder)
    lines = [
        "# %s - the files DXCORE.EXE copies from this folder before it runs DirectSetup" % NAME,
        "# (a listing of the share over Win98's network client can end early and look whole)."
        " Written by retro-agent",
        "# scripts/fleet/dxmanifest.py - regenerate it whenever anything here changes.",
    ]
    lines += ["%d\t%s" % (sz, rel) for rel, sz in ents]
    lines.append("end\t%d\t%d" % (len(ents), sum(sz for _, sz in ents)))
    return ("\r\n".join(lines) + "\r\n").encode("latin-1")


def _u32(t):
    """dx_lst_num: ASCII digits only, and the value fits 32 bits (DXCORE's DWORD)."""
    return bool(t) and all("0" <= c <= "9" for c in t) and int(t) <= 0xFFFFFFFF


def parse(data):
    """(entries, (count, total)) from DXCORE.LST bytes; ValueError on anything
    dx_lst_line would refuse, or no end line."""
    ents = []
    for raw in data.decode("latin-1").split("\n"):
        line = raw[:-1] if raw.endswith("\r") else raw
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if parts[0] == "end":
            if len(parts) != 3 or not all(_u32(p) for p in parts[1:]):
                raise ValueError("bad end line %r" % line)
            return ents, (int(parts[1]), int(parts[2]))
        if len(parts) != 2 or not _u32(parts[0]):
            raise ValueError("line not understood %r" % line)
        rel = parts[1].replace("/", "\\")
        if not path_ok(rel):
            raise ValueError("path DXCORE would refuse %r" % rel)
        ents.append((rel, int(parts[0])))
    raise ValueError("no end line - the list was cut short")


def find_ci(folder, name):
    try:
        for n in os.listdir(folder):
            if n.lower() == name.lower():
                return os.path.join(folder, n)
    except OSError:
        pass
    return None


def check(folder):
    """Problems with folder's DXCORE.LST, [] when it matches the folder exactly."""
    p = find_ci(folder, NAME)
    if not p:
        return ["no %s - DXCORE 2 will not copy this folder without it (%s write)"
                % (NAME, os.path.relpath(__file__))]
    try:
        listed, (count, total) = parse(open(p, "rb").read())
    except ValueError as e:
        return ["%s does not parse: %s" % (NAME, e)]
    out = []
    if count != len(listed) or total != sum(sz for _, sz in listed):
        out.append("%s end line says %d file(s), %d bytes; its lines add up to %d, %d"
                   % (NAME, count, total, len(listed), sum(sz for _, sz in listed)))
    have = {rel.lower(): (rel, sz) for rel, sz in entries(folder)}
    want = {rel.lower(): (rel, sz) for rel, sz in listed}
    for k in sorted(set(want) - set(have)):
        out.append("%s lists %s, which is not in the folder" % (NAME, want[k][0]))
    for k in sorted(set(have) - set(want)):
        out.append("%s does not list %s - DXCORE would not copy it" % (NAME, have[k][0]))
    for k in sorted(set(have) & set(want)):
        if have[k][1] != want[k][1]:
            out.append("%s says %s is %d bytes, the folder has %d - DXCORE refuses that"
                       % (NAME, want[k][0], want[k][1], have[k][1]))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("write")
    w.add_argument("folder")
    w.add_argument("--out")
    c = sub.add_parser("check")
    c.add_argument("folder")
    a = ap.parse_args(argv)
    if a.cmd == "write":
        data = build(a.folder)
        out = a.out or os.path.join(a.folder, NAME)
        with open(out, "wb") as f:
            f.write(data)
        ents, (count, total) = parse(data)
        print("%s: %d file(s), %d bytes" % (out, count, total))
        return 0
    probs = check(a.folder)
    for p in probs:
        print("PROBLEM: %s" % p)
    if not probs:
        print("OK: %s matches %s" % (NAME, a.folder))
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main())
