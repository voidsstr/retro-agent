#!/usr/bin/env python3
r"""pgobox.py - C:\pgo on .124 for the ICD 0.1.106 PGO step (clean-room lane, 2026-12-23).

The instrumented training build (opengl32_retail_v0.1.106-gen_fe275ffe.dll, pgo_build.sh gen) writes
its profile to C:\pgo: libgcov merges every process's counts into C:\pgo\<dir>#<file>.gcda (145 files)
every RETROGL_PGO_EVERY swaps (600) and once at detach, and the dump hook (fxpgo.c) appends one line
to C:\pgo\pgo_status.txt at a process's first swap, at each dump and at detach. The folder is fixed in
that DLL (-fprofile-generate=C:/pgo), so it is fixed here too: no command takes a box path.

  pgobox.py preflight <dir>     before training: C:\pgo must not exist. If it does and holds only what
                                the profile writes (*.gcda, pgo_status.txt), an earlier run left it: it
                                is fetched into <dir> and removed (said). Anything else there (a folder,
                                another name, or C:\pgo a file): not touched, exit 1.
  pgobox.py snap <dir> --cell <name> --cells <cells.json>
                                after ONE training cell: DOWNLOAD pgo_status.txt and the two sentinel
                                .gcda files (main#context, drivers#glide#fxdd) into <dir>/<cell>/, read
                                the .gcda on the host (gcov-dump, profstat.py) and decide whether this
                                cell's counts ARRIVED: a 'first swap' line and a dump line from the
                                cell's game image (v56k_bench's TITLES) among the status lines appended
                                since the last snap, `runs` up by >= 1 in both sentinels, and the
                                fxdd.c arc sum up. One JSON line per cell goes to <dir>/train.jsonl.
                                Exit 0 counted, 1 not (each reason said).
  pgobox.py fetch <dir>         every file in C:\pgo by DOWNLOAD (never `EXEC type`), each checked
                                against the size the listing gave, into the EMPTY or new <dir>, with
                                FETCH_MANIFEST.txt (md5, size, name). Exit 1 when a file is missing,
                                short, not a profile name, or there is no .gcda at all.
  pgobox.py clean               DELETE each file in C:\pgo by its own name (never a wildcard), list
                                C:\pgo: it must be empty; only then DELETE C:\pgo itself (the agent's
                                DELETE of a folder removes its tree - which is why it is sent only for
                                a folder read back empty), and list C:\: no pgo. Exit 0 gone, 1 not.
  pgobox.py rescue <dir>        for an exit path: nothing to do when C:\pgo is absent; else fetch what
                                is there into <dir> (best effort, said) and clean. Exit = clean's.
  pgobox.py absent              list C:\: exit 0 when there is no C:\pgo, 1 when there is, 2 unreadable
  pgobox.py --selftest          every decision above against a simulated box (no network)

Why "absent" lists C:\ and not C:\pgo: the agent's DIRLIST of a folder that does not exist answers []
(agent/src/files.c handle_dirlist: FindFirstFileA fails and the array stays empty), exactly what an
empty folder answers. Talks only to .124 (v56k_bench.Box: one connection per command, closed
gracefully); writes only under the <dir> it is given.
"""
import argparse
import asyncio
import contextlib
import hashlib
import io
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
HOST = "192.168.1.124"
PGO_DIR = "C:\\pgo"
ROOT = "C:\\"
STATUS = "pgo_status.txt"
SENTINELS = ("main#context.gcda", "drivers#glide#fxdd.gcda")
ARCS_FROM = SENTINELS[1]                 # fxdd.c runs every frame: its arc sum must grow with any frame
NAME_OK = re.compile(r"^(?:[A-Za-z0-9_+-]+#)*[A-Za-z0-9_+-]+\.gcda$|^pgo_status\.txt$")
STATUS_LINE = re.compile(r"^pid (\d+) (.+?): (first swap|dump\+reset|detach dump)(?: \([^)]*\))? - swap (\d+), "
                         r"dumps (\d+), every (\d+), first-swap tid (\d+), other_thread_swaps (\d+), (\d+) ms$")


def _box(host):
    sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
    from v56k_bench import Box  # noqa: E402
    return Box(host)


async def listing(box, folder):
    """{name: (is_dir, size)} of a box folder, or None when the answer is not a JSON list"""
    st, out = await box.cmd(f"DIRLIST {folder}")
    try:
        items = json.loads(out or "")
    except ValueError:
        return None
    if st != 0 or not isinstance(items, list):
        return None
    res = {}
    for it in items:
        if isinstance(it, dict) and it.get("name"):
            res[str(it["name"])] = (bool(it.get("is_dir")), int(it.get("size") or 0))
    return res


async def pgo_state(box):
    """'absent' | 'dir' | 'file', or None when C:\\ cannot be listed"""
    root = await listing(box, ROOT)
    if root is None:
        return None
    for name, (is_dir, _size) in root.items():
        if name.lower() == "pgo":
            return "dir" if is_dir else "file"
    return "absent"


def foreign_of(items):
    """what in C:\\pgo the profile never writes (a folder, or a name that is not a profile file's)"""
    return sorted(n for n, (d, _s) in items.items() if d or not NAME_OK.match(n))


async def fetch(box, dest, tag="FETCH"):
    state = await pgo_state(box)
    if state != "dir":
        print(f"{tag}: !!! C:\\pgo is {'unreadable (C:\\ did not list)' if state is None else state} - nothing to fetch")
        return 1
    items = await listing(box, PGO_DIR)
    if items is None:
        print(f"{tag}: !!! C:\\pgo could not be listed")
        return 1
    dest = Path(dest)
    if dest.exists() and any(dest.iterdir()):
        print(f"{tag}: !!! {dest} is not empty - two fetches are never mixed")
        return 1
    dest.mkdir(parents=True, exist_ok=True)
    bad, rows = [], []
    for name in foreign_of(items):
        bad.append(f"{name}: not a file the profile writes - not fetched")
    for name in sorted(n for n in items if n not in bad and NAME_OK.match(n) and not items[n][0]):
        size = items[name][1]
        data = await box.download(f"{PGO_DIR}\\{name}")
        if data is None:
            bad.append(f"{name}: DOWNLOAD failed")
            continue
        (dest / name).write_bytes(data)
        if len(data) != size:
            bad.append(f"{name}: {len(data)} bytes downloaded, the listing said {size}")
        rows.append((hashlib.md5(data).hexdigest(), len(data), name))
    (dest / "FETCH_MANIFEST.txt").write_text("".join(f"{m}  {s:8d}  {n}\n" for m, s, n in rows))
    n_gcda = sum(1 for _m, _s, n in rows if n.endswith(".gcda"))
    if not n_gcda:
        bad.append("no .gcda file came back")
    print(f"{tag}: {len(rows)} file(s), {sum(s for _m, s, _n in rows)} bytes ({n_gcda} .gcda"
          f"{', ' + STATUS if any(n == STATUS for *_x, n in rows) else ', no ' + STATUS}) -> {dest}")
    for b in bad:
        print(f"{tag}: !!! {b}")
    return 1 if bad else 0


async def clean(box, tag="CLEAN"):
    state = await pgo_state(box)
    if state is None:
        print(f"{tag}: !!! C:\\ could not be listed - C:\\pgo not touched")
        return 1
    if state == "absent":
        print(f"{tag}: no C:\\pgo on the box")
        return 0
    if state == "file":
        print(f"{tag}: !!! C:\\pgo is a FILE, not the profile's folder - not touched")
        return 1
    items = await listing(box, PGO_DIR)
    if items is None:
        print(f"{tag}: !!! C:\\pgo could not be listed - not touched")
        return 1
    foreign = foreign_of(items)
    if foreign:
        print(f"{tag}: !!! C:\\pgo holds what the profile never writes ({', '.join(foreign[:5])}) - nothing deleted")
        return 1
    failed = []
    for name in sorted(items):
        st, out = await box.cmd(f"DELETE {PGO_DIR}\\{name}")
        if st != 0:
            failed.append(f"{name}: {(out or '').strip()[:80]}")
    left = await listing(box, PGO_DIR)
    if left is None or left:
        print(f"{tag}: !!! C:\\pgo is not empty after the deletes "
              f"({'unreadable' if left is None else ', '.join(sorted(left)[:5])}) - the folder is left")
        for f in failed[:5]:
            print(f"{tag}: !!! DELETE {f}")
        return 1
    st, out = await box.cmd(f"DELETE {PGO_DIR}")      # read back empty just above
    after = await pgo_state(box)
    if after != "absent":
        print(f"{tag}: !!! C:\\pgo is still there ({after or 'C:\\ unreadable'}) after DELETE: {(out or '').strip()[:80]}")
        return 1
    print(f"{tag}: {len(items)} file(s) deleted one by one, C:\\pgo read back empty and removed; C:\\ listed: no pgo")
    return 0


async def absent(box):
    state = await pgo_state(box)
    print("ABSENT: " + {"absent": "no C:\\pgo on the box", "dir": "!!! C:\\pgo is there (a folder)",
                        "file": "!!! C:\\pgo is there (a file)", None: "!!! C:\\ could not be listed"}[state])
    return {"absent": 0, None: 2}.get(state, 1)


async def preflight(box, dest):
    state = await pgo_state(box)
    if state is None:
        print("PREFLIGHT: !!! C:\\ could not be listed")
        return 1
    if state == "absent":
        print("PREFLIGHT: no C:\\pgo - training starts from no profile")
        return 0
    if state == "file":
        print("PREFLIGHT: !!! C:\\pgo is a FILE - not ours, not touched")
        return 1
    items = await listing(box, PGO_DIR)
    if items is None:
        print("PREFLIGHT: !!! C:\\pgo could not be listed - not touched")
        return 1
    foreign = foreign_of(items)
    if foreign:
        print(f"PREFLIGHT: !!! C:\\pgo holds what the profile never writes ({', '.join(foreign[:5])}) - not ours,"
              " not touched")
        return 1
    print(f"PREFLIGHT: !!! an earlier run left C:\\pgo ({len(items)} file(s)) - it would merge into this training;"
          " fetching it as evidence, then removing it")
    if await fetch(box, dest, "PREFLIGHT fetch"):
        print("PREFLIGHT: !!! the leftover could not be fetched whole - C:\\pgo left as it is")
        return 1
    return await clean(box, "PREFLIGHT clean")


async def rescue(box, dest):
    state = await pgo_state(box)
    if state == "absent":
        print("RESCUE: no C:\\pgo left on the box")
        return 0
    lost = await fetch(box, dest, "RESCUE fetch") if state == "dir" else 0
    rc = await clean(box, "RESCUE clean")
    if lost:      # said after the clean, from what the clean did (the review: it once said "removed" first)
        print("RESCUE: !!! what C:\\pgo held could not all be saved - " +
              ("removed all the same (an exit path leaves no C:\\pgo behind)" if rc == 0 else
               "and C:\\pgo was NOT removed (RESCUE clean above says why)"))
    return rc


# ------------------------------------------------------------------ snap: one training cell's verdict
def parse_status(line):
    m = STATUS_LINE.match(line.strip())
    if not m:
        return None
    return {"pid": int(m.group(1)), "exe": m.group(2), "what": m.group(3), "swap": int(m.group(4)),
            "dumps": int(m.group(5)), "every": int(m.group(6)), "tid": int(m.group(7)),
            "other_thread_swaps": int(m.group(8)), "ms": int(m.group(9))}


def gcda_numbers(path):
    """(runs, arc sum) of one .gcda through profstat.parse (gcov-dump), or (None, None) when unreadable"""
    sys.path.insert(0, str(HERE))
    import profstat  # noqa: E402
    try:
        runs, funcs = profstat.parse(path)
    except (OSError, subprocess.CalledProcessError, ValueError):
        return None, None
    return runs, sum(sum(f["arcs"]) for f in funcs.values())


def decide(prev, status_text, sent, exe):
    """prev: the previous cell's record (None for the first); status_text: pgo_status.txt now (None when
    absent); sent: {sentinel: {"runs": n|None, "arc_sum": n|None, "bytes": n}}; exe: the cell's game
    image. -> this cell's record ("counted", "why", ...). Pure: the selftest calls it."""
    why = []
    n_prev = (prev or {}).get("status_lines", 0)
    lines = status_text.splitlines() if status_text is not None else None
    if lines is None:
        why.append(f"no C:\\pgo\\{STATUS}")
        new, n_now = [], n_prev
    elif len(lines) < n_prev:
        why.append(f"{STATUS} has {len(lines)} lines, fewer than the {n_prev} at the last check")
        new, n_now = [], len(lines)
    else:
        new, n_now = lines[n_prev:], len(lines)
    parsed = [parse_status(x) for x in new]
    mine = [p for p in parsed if p and p["exe"].lower() == exe.lower()]
    others = sorted({p["exe"] for p in parsed if p and p["exe"].lower() != exe.lower()})
    first = [p for p in mine if p["what"] == "first swap"]
    dumps = [p for p in mine if p["what"] != "first swap" and p["swap"] > 0]
    sessions, swaps = 0, 0
    cur = 0
    for p in mine:                      # a 'first swap' line starts a process; its last line has its swaps
        if p["what"] == "first swap":
            swaps += cur
            sessions, cur = sessions + 1, 0
        else:
            cur = max(cur, p["swap"])
    swaps += cur
    if not first:
        why.append(f"no 'first swap' line from {exe} since the last check: the instrumented ICD never drew there")
    if not dumps:
        why.append(f"no dump line from {exe} since the last check")
    psent = (prev or {}).get("sentinels") or {}
    for s in SENTINELS:
        before = (psent.get(s) or {}).get("runs") or 0
        now = (sent.get(s) or {}).get("runs")
        if now is None:
            why.append(f"{s}: not on the box, or gcov-dump could not read it")
        elif now < before + 1:
            why.append(f"{s}: runs {before} -> {now} - no process of this cell dumped into it")
    a0 = (psent.get(ARCS_FROM) or {}).get("arc_sum") or 0
    a1 = (sent.get(ARCS_FROM) or {}).get("arc_sum")
    if a1 is not None and a1 <= a0:
        why.append(f"{ARCS_FROM}: arc sum {a0} -> {a1} - no new counts")
    return {"exe": exe, "status_lines": n_now, "new_lines": len(new),
            "unparsed_lines": sum(1 for p in parsed if p is None), "processes": sessions,
            "first_swap_lines": len(first), "dump_lines": len(dumps),
            "detach_dump": any(p["what"] == "detach dump" for p in mine), "swaps": swaps,
            "other_thread_swaps": max((p["other_thread_swaps"] for p in mine), default=0),
            "other_images": others, "sentinels": sent, "arc_gain": (a1 - a0) if a1 is not None else None,
            "counted": not why, "why": why}


def verdict_line(cell, rec):
    s = rec["sentinels"]
    runs = ", ".join(f"{k.split('#')[-1]} runs {(s.get(k) or {}).get('runs')}" for k in SENTINELS)
    if rec["counted"]:
        return (f"TRAIN {cell}: COUNTED - {rec['exe']}: {rec['processes']} process(es), {rec['swaps']} swaps,"
                f" {rec['dump_lines']} dump line(s){' incl. the detach dump' if rec['detach_dump'] else ' (no detach dump: closed by force?)'},"
                f" other_thread_swaps {rec['other_thread_swaps']}; {runs}; fxdd arcs +{rec['arc_gain']}"
                + (f"; other images in the status file: {', '.join(rec['other_images'])}" if rec["other_images"] else ""))
    return f"TRAIN {cell}: !!! NOT COUNTED - " + "; ".join(rec["why"])


def cell_image(cells_file, cell):
    """the game image v56k_bench starts for a cell (its TITLES entry's proc)"""
    rows = {c[0]: c for c in json.loads(Path(cells_file).read_text())}
    if cell not in rows:
        raise SystemExit(f"pgobox: {cell} is not in {cells_file}")
    sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
    import v56k_bench as b  # noqa: E402
    tid, _, api = rows[cell][1].partition(":")
    return (b.TITLES[tid](api) if api else b.TITLES[tid]()).proc      # as v56k_bench builds it


async def snap(box, root, cell, exe):
    root = Path(root)
    d = root / cell
    if d.exists() and any(d.iterdir()):
        print(f"TRAIN {cell}: !!! {d} is not empty - a cell is read once")
        return 1
    d.mkdir(parents=True, exist_ok=True)
    jl = root / "train.jsonl"
    prev = None
    if jl.is_file():
        recs = [json.loads(x) for x in jl.read_text().splitlines() if x.strip()]
        prev = recs[-1] if recs else None
    items = await listing(box, PGO_DIR)
    status = await box.download(f"{PGO_DIR}\\{STATUS}")
    if status is not None:
        (d / STATUS).write_bytes(status)
    sent = {}
    for s in SENTINELS:
        data = await box.download(f"{PGO_DIR}\\{s}")
        runs = arcs = None
        if data:
            (d / s).write_bytes(data)
            runs, arcs = gcda_numbers(d / s)
        sent[s] = {"bytes": len(data or b""), "runs": runs, "arc_sum": arcs}
    rec = decide(prev, status.decode("latin-1") if status is not None else None, sent, exe)
    rec.update(cell=cell, box_files=len(items) if items is not None else None)
    with jl.open("a") as f:
        f.write(json.dumps(rec, sort_keys=True) + "\n")
    print(verdict_line(cell, rec))
    if rec["other_thread_swaps"]:
        print(f"TRAIN {cell}: !!! {rec['other_thread_swaps']} swap(s) from a thread other than the first swapping"
              " one (the counters are -fprofile-update=single: reported, the training goes on)")
    return 0 if rec["counted"] else 1


# ------------------------------------------------------------------ selftest
class FakeBox:
    """The agent's DIRLIST / DELETE / DOWNLOAD on an in-memory C:, as agent/src/files.c answers them:
    DIRLIST of a missing folder is [], DELETE of a folder removes its whole tree. Records every DELETE
    of a folder and what it still held."""

    def __init__(self, files=(), dirs=(), locked=(), short=(), failing=()):
        self.files = {k.lower(): (k, v) for k, v in dict(files).items()}
        self.dirs = {d.lower() for d in dirs}
        self.locked, self.short, self.failing = {x.lower() for x in locked}, {x.lower() for x in short}, \
            {x.lower() for x in failing}
        self.dir_deletes = []
        self.cmds = []

    def _children(self, folder):
        pre = folder.lower().rstrip("\\") + "\\"
        out = {}
        for low, (name, data) in self.files.items():
            if low.startswith(pre) and "\\" not in low[len(pre):]:
                out[name.rsplit("\\", 1)[1]] = (False, len(data))
        for low in self.dirs:
            if low.startswith(pre) and "\\" not in low[len(pre):] and low != pre.rstrip("\\"):
                out[low[len(pre):]] = (True, 0)
        return out

    async def cmd(self, c, timeout=60.0):
        self.cmds.append(c)
        verb, _, arg = c.partition(" ")
        if verb == "DIRLIST":
            kids = self._children(arg)
            return 0, json.dumps([{"name": n, "is_dir": d, "size": s, "modified": "2026-12-23 00:00:00",
                                   "hidden": False, "readonly": False} for n, (d, s) in sorted(kids.items())])
        if verb == "DELETE":
            low = arg.lower()
            if low in self.files:
                if low in self.locked:
                    return 1, "delete failed: error 32"
                del self.files[low]
                return 0, "OK"
            if low in self.dirs:
                held = [k for k in self.files if k.startswith(low + "\\")]
                self.dir_deletes.append((arg, len(held)))
                if any(k in self.locked for k in held):
                    return 1, "delete failed: error 145"
                for k in held:
                    del self.files[k]
                self.dirs.discard(low)
                return 0, "OK"
            return 1, "delete failed: error 2"
        return 1, f"Unknown command {verb}"

    async def download(self, path):
        low = path.lower()
        if low in self.failing or low not in self.files:
            return None
        data = self.files[low][1]
        return data[:-1] if low in self.short else data


def _status(*specs):
    out = []
    for pid, exe, what, swap, dumps in specs:
        label = {"first": "first swap (instrumented build, RETROGL_PGO_GEN)", "dump": "dump+reset",
                 "detach": "detach dump"}[what]
        out.append(f"pid {pid} {exe}: {label} - swap {swap}, dumps {dumps}, every 600, first-swap tid 7, "
                   f"other_thread_swaps 0, {swap * 10} ms")
    return "\n".join(out) + "\n"


def selftest():
    import tempfile
    checks = []

    def ok(cond, what):
        checks.append((bool(cond), what))

    P = PGO_DIR
    prof = {P + "\\main#context.gcda": b"g" * 40, P + "\\drivers#glide#fxdd.gcda": b"f" * 60,
            P + "\\pgo_status.txt": b"pid 1 x: ...\n"}
    root_files = {"C:\\retrogl.log": b"log"}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        # preflight: absent -> nothing touched
        bx = FakeBox(root_files, dirs=["C:\\WINDOWS"])
        ok(asyncio.run(preflight(bx, tmp / "l1")) == 0 and not any(c.startswith("DELETE") for c in bx.cmds),
           "preflight: no C:\\pgo -> 0, no DELETE")
        # preflight: our leftover -> fetched whole, removed, C:\ read back without pgo
        bx = FakeBox({**root_files, **prof}, dirs=["C:\\WINDOWS", P])
        rc = asyncio.run(preflight(bx, tmp / "l2"))
        ok(rc == 0 and (tmp / "l2" / "main#context.gcda").read_bytes() == b"g" * 40 and
           (tmp / "l2" / "FETCH_MANIFEST.txt").is_file() and P.lower() not in bx.dirs and
           not any(k.startswith(P.lower()) for k in bx.files), "preflight: our leftover fetched, then removed")
        ok(bx.dir_deletes == [(P, 0)], "the folder itself is deleted only once it is read back empty")
        ok("C:\\retrogl.log".lower() in bx.files, "nothing outside C:\\pgo is touched")
        # preflight: something foreign -> not touched at all
        bx = FakeBox({**prof, P + "\\readme.txt": b"x"}, dirs=[P])
        ok(asyncio.run(preflight(bx, tmp / "l3")) == 1 and not any(c.startswith("DELETE") for c in bx.cmds)
           and not (tmp / "l3").exists(), "preflight: a foreign file -> 1, no DELETE, no fetch")
        bx = FakeBox({**prof}, dirs=[P, P + "\\sub"])
        ok(asyncio.run(preflight(bx, tmp / "l4")) == 1 and not any(c.startswith("DELETE") for c in bx.cmds),
           "preflight: a folder inside C:\\pgo -> 1, no DELETE")
        bx = FakeBox({"C:\\pgo": b"a file"})
        ok(asyncio.run(preflight(bx, tmp / "l5")) == 1 and asyncio.run(clean(bx)) == 1 and
           not any(c.startswith("DELETE") for c in bx.cmds), "C:\\pgo a FILE -> refused, never deleted")
        # a leftover whose fetch fails is left as it is
        bx = FakeBox({**prof}, dirs=[P], failing=[P + "\\main#context.gcda"])
        ok(asyncio.run(preflight(bx, tmp / "l6")) == 1 and not any(c.startswith("DELETE") for c in bx.cmds),
           "preflight: a leftover that does not fetch whole is not deleted")
        # names: a path or a wildcard is never a profile name
        for bad in ("..\\x.gcda", "a*.gcda", "x.txt", "pgo_status.txt.bak", "#.gcda", "a##b.gcda"):
            ok(not NAME_OK.match(bad), f"{bad!r} is not a profile file name")
        for good in ("main#context.gcda", "drivers#glide#fxdd.gcda", "x86#common_x86.gcda", STATUS):
            ok(NAME_OK.match(good), f"{good!r} is a profile file name")
        # fetch: a short download fails the fetch (the file is kept, said)
        bx = FakeBox({**prof}, dirs=[P], short=[P + "\\drivers#glide#fxdd.gcda"])
        ok(asyncio.run(fetch(bx, tmp / "f1")) == 1, "fetch: a file shorter than its listing -> 1")
        bx = FakeBox({**prof}, dirs=[P])
        ok(asyncio.run(fetch(bx, tmp / "f1")) == 1, "fetch: into a folder that is not empty -> refused")
        bx = FakeBox({P + "\\pgo_status.txt": b"x"}, dirs=[P])
        ok(asyncio.run(fetch(bx, tmp / "f2")) == 1, "fetch: no .gcda at all -> 1")
        bx = FakeBox({}, dirs=[])
        ok(asyncio.run(fetch(bx, tmp / "f3")) == 1, "fetch: no C:\\pgo -> 1 (the training wrote nothing)")
        # clean: a locked file -> the folder is left, never deleted with something in it
        bx = FakeBox({**prof}, dirs=[P], locked=[P + "\\main#context.gcda"])
        ok(asyncio.run(clean(bx)) == 1 and bx.dir_deletes == [] and P.lower() in bx.dirs,
           "clean: a file that does not delete -> 1, the folder is not deleted")
        bx = FakeBox({**prof}, dirs=[P])
        ok(asyncio.run(clean(bx)) == 0 and bx.dir_deletes == [(P, 0)] and P.lower() not in bx.dirs,
           "clean: every file by name, then the empty folder")
        ok(sum(c.startswith("DELETE ") for c in bx.cmds) == 4 and
           all(c in (f"DELETE {P}", *(f"DELETE {k}" for k in prof)) for c in bx.cmds if c.startswith("DELETE")),
           "clean: exactly one DELETE per file and one for the folder, every one under C:\\pgo")
        ok(asyncio.run(absent(bx)) == 0, "absent: 0 once removed")
        # rescue: absent -> 0 and nothing; present -> fetched and removed
        ok(asyncio.run(rescue(FakeBox({}, dirs=[]), tmp / "r0")) == 0, "rescue: nothing to do -> 0")
        bx = FakeBox({**prof}, dirs=[P], failing=[P + "\\pgo_status.txt"])
        ok(asyncio.run(rescue(bx, tmp / "r1")) == 0 and P.lower() not in bx.dirs,
           "rescue: a fetch that fails still removes C:\\pgo (an exit path leaves none)")
        bx = FakeBox({**prof, P + "\\notours.dll": b"x"}, dirs=[P])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = asyncio.run(rescue(bx, tmp / "r2"))
        ok(rc == 1 and P.lower() in bx.dirs, "rescue: a foreign file -> 1, nothing deleted")
        ok("NOT removed" in buf.getvalue() and "removed all the same" not in buf.getvalue(),
           "rescue: a fetch that fails and a clean that refuses -> it says C:\\pgo was NOT removed")
    # decide: the training verdicts
    S = lambda r1, r2, a: {SENTINELS[0]: {"runs": r1, "arc_sum": 5, "bytes": 1},
                           SENTINELS[1]: {"runs": r2, "arc_sum": a, "bytes": 1}}
    st1 = _status((10, "quake2.exe", "first", 0, 0), (10, "quake2.exe", "dump", 600, 1),
                  (10, "quake2.exe", "detach", 4590, 1))
    r1 = decide(None, st1, S(1, 1, 1000), "quake2.exe")
    ok(r1["counted"] and r1["swaps"] == 4590 and r1["detach_dump"] and r1["status_lines"] == 3,
       "decide: first swap + dumps + runs 0->1 + arcs -> counted")
    st2 = st1 + _status((10, "WolfMP.exe", "first", 0, 0), (10, "WolfMP.exe", "dump", 600, 1))
    r2 = decide(r1, st2, S(2, 2, 3000), "WolfMP.exe")
    ok(r2["counted"] and r2["new_lines"] == 2 and r2["processes"] == 1 and not r2["detach_dump"],
       "decide: a reused pid is fine - the lines appended since the last check decide")
    r3 = decide(r1, st1 + _status((11, "WolfMP.exe", "first", 0, 0)), S(2, 2, 3000), "WolfMP.exe")
    ok(not r3["counted"] and any("no dump line" in w for w in r3["why"]), "decide: no dump line -> not counted")
    r4 = decide(r1, st2, S(1, 1, 1000), "WolfMP.exe")
    ok(not r4["counted"] and sum("runs 1 -> 1" in w for w in r4["why"]) == 2 and
       any("arc sum 1000 -> 1000" in w for w in r4["why"]), "decide: runs and arcs unchanged -> not counted")
    r5 = decide(r1, st2, S(2, 2, 3000), "SeriousSam.exe")
    ok(not r5["counted"] and r5["other_images"] == ["WolfMP.exe"], "decide: another image's lines do not count")
    ok(not decide(r1, None, S(2, 2, 3000), "WolfMP.exe")["counted"], "decide: no status file -> not counted")
    ok(not decide(r1, _status((1, "quake2.exe", "first", 0, 0)), S(2, 2, 3000), "quake2.exe")["counted"],
       "decide: a status file shorter than at the last check -> not counted")
    ok(not decide(r1, st2, {SENTINELS[0]: {"runs": None, "arc_sum": None, "bytes": 0},
                            SENTINELS[1]: {"runs": 2, "arc_sum": 9000, "bytes": 1}}, "WolfMP.exe")["counted"],
       "decide: an unreadable sentinel -> not counted")
    st6 = _status((20, "DOOM3.exe", "first", 0, 0), (20, "DOOM3.exe", "detach", 0, 0))
    ok(not decide(None, st6, S(1, 1, 10), "DOOM3.exe")["counted"], "decide: a detach dump at swap 0 is no dump")
    ok(parse_status("pid 304 DOOM3.exe: dump+reset - swap 500, dumps 1, every 500, first-swap tid 308, "
                    "other_thread_swaps 0, 2353 ms")["swap"] == 500, "the status line the hook writes parses")
    bad = [w for c, w in checks if not c]
    for c, w in checks:
        print(f"  {'ok ' if c else 'BAD'} {w}")
    print(f"SELFTEST {'ok' if not bad else 'FAILED'}: {len(checks) - len(bad)} of {len(checks)} checks")
    return 1 if bad else 0


def main():
    if sys.argv[1:] == ["--selftest"]:
        return selftest()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default=HOST)
    sub = ap.add_subparsers(dest="what", required=True)
    for name in ("preflight", "fetch", "rescue"):
        sub.add_parser(name).add_argument("dir", type=Path)
    p = sub.add_parser("snap")
    p.add_argument("dir", type=Path)
    p.add_argument("--cell", required=True)
    p.add_argument("--cells", required=True, type=Path)
    sub.add_parser("clean")
    sub.add_parser("absent")
    a = ap.parse_args()
    if a.what == "snap":
        exe = cell_image(a.cells, a.cell)
        return asyncio.run(snap(_box(a.host), a.dir, a.cell, exe))
    box = _box(a.host)
    if a.what in ("clean", "absent"):
        return asyncio.run({"clean": clean, "absent": absent}[a.what](box))
    return asyncio.run({"preflight": preflight, "fetch": fetch, "rescue": rescue}[a.what](box, a.dir))


if __name__ == "__main__":
    sys.exit(main())
