#!/usr/bin/env python3
r"""ue1prof.py - vcrsamp around one UE1 title's benchmark round on .124 (run_ue1prof.sh, 2026-12-21).

  python3 ue1prof.py upload        C:\vcr\vcrsamp.exe, read back and compared by md5
  python3 ue1prof.py launch <t>    start vcrsamp waiting for the title's SECOND new process (--nth 2:
                                   the round's warm-up is the first), and check that it runs
  python3 ue1prof.py collect <t>   wait for its <out>.done (a stop file if it still waits), fetch the
                                   profile, its .stk and log, fetch the modules the samples fall in,
                                   name them with icdprof (flat + stacks) and print a per-second timeline
  python3 ue1prof.py analyse <label> --prof P --stk S --modules DIR [--out DIR]
                                   collect's naming step alone, on files already here (no box)
  python3 ue1prof.py cleanup       delete vcrsamp's files from C:\vcr and read the folder back

t: ut (UT 436, UnrealTournament.exe), ug (Unreal Gold, Unreal.exe), dx (Deus Ex, DeusEx.exe).
The DLLs fetched for naming (Microsoft's, the games') go to a temporary folder that is deleted
afterwards: none lands in the tree. modules_<t>.txt records each one's path, md5 and whether it is
byte-identical to the library's copy (/mnt/retro-share, read-only).

ue1prof3 (2026-12-22): ue1prof2's file with ONE change, in fetch_modules. v56k_bench deletes a +ours
lane's staged <root>\System\glide3x.dll when each bench process ends (unstage_local_glide,
v56k_bench.py:4814), so by the time collect runs, the copy the profiled cell ran is gone from the box
and could not be fetched: no md5, no symbols for its samples - ue1prof2's module check could never
have named 094i even if g2on3 had loaded it. Such a module is now named from V56K_CLEANROOM_GLIDE, the
file the bench staged there and read back by md5, but ONLY when the profile's own module line (path in
a UE1 title's System folder, and SizeOfImage from vcrsamp's GetModuleInformation) matches that file.
The md5 on such a line is therefore the LOCAL file's, not one read on the box: the line matches the
module by path and SizeOfImage, and its note says so (review 2026-12-22, finding 5). Which Glide 3 the
cell really ran is proven by g2on3's own log (../ue1gate/g2on3_check.py) and the bench's read-back of
the staged copy.
"""
import argparse
import asyncio
import bisect
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
sys.path.insert(0, str(REPO))
import icdprof  # noqa: E402

HOST = "192.168.1.124"
VCR = r"C:\vcr"
EXE_LOCAL = REPO / "voodoo-cleanroom" / "tools" / "vcrsamp" / "vcrsamp.exe"
EXE_REMOTE = VCR + r"\vcrsamp.exe"
LIBRARY = Path("/mnt/retro-share/Files/Games-Library")
ICDPROF = REPO / "scripts" / "benchmarks" / "icdprof.py"
WAIT_S = 900              # the round's preflight and its warm-up cell come first
MODULE_MAX = 32 << 20     # a module bigger than this is not fetched (none of these titles has one)

# The sampled window, from the bench's own timings (v56k_bench.py) and the rows of
# perf_1220/ue1_timedemo: vcrsamp's clock starts when it sees the process (within 250 ms of the
# launch), then --delay, then the 1 s thread pick, then --secs. The timeline file shows each run's
# seconds by module, so a window that caught a level load is visible. The windows assume today's
# rates at 1024x768x16 (UT ~65 fps, Unreal Gold ~180, Deus Ex ~135): UT's demo is a fixed 2937
# frames, so at 84 fps it ends near 62 s; above 200 fps a UE1 timedemo runs faster than real time.
TITLES = {
    "ut": {"exe": "UnrealTournament.exe", "delay": 32, "secs": 28,
           "window": "UTbench.dem: F9 24 s after the launch, the demo's map load, then 2937 frames "
                     "(about 45 s at 65 fps): samples from about 34 s to 62 s"},
    "ug": {"exe": "Unreal.exe", "delay": 60, "secs": 90,
           "window": "the castle flyby: a few seconds' load, then three 51.9 s cycles (below 200 fps "
                     "a cycle is fixed real time); samples from about 62 s to 152 s = cycles 2 and 3, "
                     "the row's own"},
    "dx": {"exe": "DeusEx.exe", "delay": 45, "secs": 90,
           "window": "DX.dx, then 00_Intro's load, then 133.6 s of cinematic; samples from about "
                     "46 s to 136 s"},
}


def remote(t, suffix=""):
    return rf"{VCR}\ue1prof_{t}.txt{suffix}"


def remote_log(t):
    return rf"{VCR}\ue1prof_{t}.log"


def md5(data):
    return hashlib.md5(data).hexdigest()


def pname(p):
    return str(p.get("name") or "").lower()


# ---- the box -------------------------------------------------------------------------------------

def box():
    from v56k_bench import Box
    return Box(HOST)


async def procs(b):
    return json.loads(await b.text("PROCLIST", timeout=60.0))


async def vcr_names(b):
    st, out = await b.cmd(f"DIRLIST {VCR}")
    if st != 0:
        raise RuntimeError(f"DIRLIST {VCR}: {out.strip()}")
    return {str(e.get("name") or "").lower() for e in json.loads(out or "[]")}


async def do_upload():
    b, data = box(), EXE_LOCAL.read_bytes()
    mine = [p for p in await procs(b) if pname(p) == "vcrsamp.exe"]
    if mine:
        print(f"!!! vcrsamp.exe already runs on {HOST} (pid {mine[0].get('pid')}) - not replaced")
        return 1
    await b.cmd(f"MKDIR {VCR}")                     # there already (vcrctl): an error is fine
    await b.upload(EXE_REMOTE, data)
    back = await b.download(EXE_REMOTE)
    ok = back is not None and md5(back) == md5(data)
    print(f"{EXE_REMOTE}: {md5(back)[:8] if back else 'unreadable'}"
          f" {'= ' if ok else '!!! is not '}{md5(data)[:8]} ({len(data)} bytes)")
    return 0 if ok else 1


async def do_launch(t):
    spec, b = TITLES[t], box()
    busy = [p for p in await procs(b) if pname(p) in ("vcrsamp.exe", spec["exe"].lower())]
    if busy:
        print("!!! already running: " + ", ".join(f"{p.get('name')} pid {p.get('pid')}" for p in busy)
              + " - not started")
        return 1
    stale = [n for n in await vcr_names(b) if n.startswith(f"ue1prof_{t}.")]
    for n in stale:
        await b.cmd(rf"DELETE {VCR}\{n}")
    names = await vcr_names(b)
    left = [n for n in names if n.startswith(f"ue1prof_{t}.")]
    if left:
        print(f"!!! an earlier run's files could not be deleted: {left}")
        return 1
    if "vcrsamp.exe" not in names:
        print(rf"!!! no vcrsamp.exe in {VCR} - run 'upload' first")
        return 1
    line = (f"{EXE_REMOTE} {spec['exe']} {remote(t)} --nth 2 --wait {WAIT_S} --delay {spec['delay']}"
            f" --secs {spec['secs']} --stack --log {remote_log(t)} --quiet")
    st, out = await b.cmd(f"LAUNCH {line}")
    print(f"LAUNCH {line}\n  -> status {st}: {out.strip()[:200]}")
    for _ in range(15):                             # LAUNCH's pid is cmd.exe's: ask for vcrsamp
        await asyncio.sleep(1)
        mine = [p for p in await procs(b) if pname(p) == "vcrsamp.exe"]
        if mine:
            print(f"vcrsamp pid {mine[0].get('pid')} waits up to {WAIT_S} s for the second "
                  f"{spec['exe']} to start (the round's warm-up is the first); window: {spec['window']}")
            return 0
    done = await b.download(remote(t, ".done"))
    print("!!! vcrsamp is not running"
          + (": " + done.decode("ascii", "replace").strip() if done else " and left no .done"))
    return 1


async def wait_done(b, t, secs):
    for _ in range(max(1, secs // 5)):
        if f"ue1prof_{t}.txt.done" in await vcr_names(b):
            return await b.download(remote(t, ".done"))
        await asyncio.sleep(5)
    return None


async def do_collect(t):
    spec, b = TITLES[t], box()
    done = await wait_done(b, t, 120)
    if done is None:
        if [p for p in await procs(b) if pname(p) == "vcrsamp.exe"]:
            print(f"vcrsamp still waits (no second {spec['exe']} came?) - writing its stop file")
            try:
                await b.upload(remote(t, ".stop"), b"stop\r\n")
            except Exception as e:                  # noqa: BLE001 - said, and the wait below tells
                print(f"!!! the stop file could not be written: {e}")
            done = await wait_done(b, t, 60)
    if done is None:
        ps = await procs(b)
        mine = [p for p in ps if pname(p) == "vcrsamp.exe"]
        game = [p for p in ps if pname(p) == spec["exe"].lower()]
        if mine and not game:
            print(f"!!! vcrsamp ignored its stop file and {spec['exe']} is gone: ending pid "
                  f"{mine[0].get('pid')} (it holds no thread of a process that is not there)")
            await b.cmd(f"PROCKILL {mine[0].get('pid')}")
        elif mine:
            print(f"!!! vcrsamp pid {mine[0].get('pid')} still runs beside {spec['exe']} - left alone: "
                  f"it is never ended while it may hold the game's thread suspended")
        else:
            print("!!! vcrsamp is gone and wrote no .done")
        return 1
    first = done.decode("ascii", "replace").strip()
    print(f"{t}: {first.splitlines()[0] if first else '(empty .done)'}")
    got = {}
    for suf, local in (("", f"prof_{t}.txt"), (".stk", f"prof_{t}.txt.stk"), (".done", f"prof_{t}.txt.done")):
        data = await b.download(remote(t, suf))
        if data is not None:
            (HERE / local).write_bytes(data)
            got[suf] = data
    log = await b.download(remote_log(t))
    if log is not None:
        (HERE / f"prof_{t}.log").write_bytes(log)
    if "" not in got:
        print("!!! no profile to fetch: " + (log.decode("ascii", "replace")[-600:] if log else "no log"))
        return 1
    text = got[""].decode("ascii", "replace")
    stk = icdprof.parse_stk(got[".stk"]) if ".stk" in got else None
    tmp = Path(tempfile.mkdtemp(prefix="ue1prof_"))
    try:
        mods = await fetch_modules(b, text, stk, tmp)
        rc = analyse(t, text, stk, mods, HERE)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    cost(t)
    return rc


async def do_cleanup():
    b = box()
    mine = [p for p in await procs(b) if pname(p) == "vcrsamp.exe"]
    if mine:
        print(f"!!! vcrsamp.exe still runs (pid {mine[0].get('pid')}) - its files are left; it ends at "
              f"its --wait or --secs, or with its stop file")
        return 1
    ours = sorted(n for n in await vcr_names(b) if n == "vcrsamp.exe" or n.startswith("ue1prof_"))
    for n in ours:
        await b.cmd(rf"DELETE {VCR}\{n}")
    left = sorted(n for n in await vcr_names(b) if n == "vcrsamp.exe" or n.startswith("ue1prof_"))
    print(rf"{VCR}: deleted {len(ours) - len(left)} of {len(ours)} vcrsamp file(s)"
          + (f"; !!! LEFT: {left}" if left else " - as found"))
    return 1 if left else 0


# ---- naming --------------------------------------------------------------------------------------

_MODLINE = re.compile(r"^# mod ([0-9a-fA-F]{8}) ([0-9a-fA-F]{8}) (.+)$")


def mod_lines(text):
    """`# mod` lines -> sorted [(base, size, full path)] - icdprof keeps only the basename"""
    out = []
    for line in text.splitlines():
        m = _MODLINE.match(line.strip())
        if m:
            out.append((int(m.group(1), 16), int(m.group(2), 16), m.group(3).strip()))
    return sorted(out)


def hit_modules(text, stk, mods):
    """indices into mods of every image a sample's EIP, chain or stack word falls in"""
    bases = [m[0] for m in mods]

    def idx(a):
        i = bisect.bisect_right(bases, a) - 1
        return i if i >= 0 and mods[i][0] <= a < mods[i][0] + max(mods[i][1], 1) else None

    hit = set()
    _, rows = icdprof.parse_profile(text)
    for eip, _, _, _ in rows:
        hit.add(idx(eip))
    for rec in (stk or {}).get("recs", ()):
        for a in (rec[1],) + rec[4] + rec[5]:
            hit.add(idx(a))
    hit.discard(None)
    return sorted(hit)


# ue1prof3: the folders a +ours UE1 lane stages its glide3x.dll in (v56k_bench, Unreal1.local_glide_dir)
STAGED_DIRS = (r"c:\games\unrealtournament436\system", r"c:\games\unrealgold\system",
               r"c:\games\deusex\system")


def size_of_image(data):
    """a PE file's SizeOfImage - what GetModuleInformation reports for it once mapped - or None"""
    try:
        e = struct.unpack_from("<I", data, 0x3C)[0]
        if data[e:e + 4] != b"PE\0\0":
            return None
        return struct.unpack_from("<I", data, e + 24 + 56)[0]
    except struct.error:
        return None


def staged_candidate(path, size):
    """(file, bytes) of V56K_CLEANROOM_GLIDE when the module at path is the copy v56k_bench staged
    for a +ours UE1 lane and removed after the cell: a glide3x.dll in a UE1 System folder whose mapped
    size is that file's SizeOfImage. None otherwise - the module then stays unnamed, as before."""
    folder, _, name = path.lower().replace("/", "\\").rpartition("\\")
    cand = os.environ.get("V56K_CLEANROOM_GLIDE")
    if name != "glide3x.dll" or folder not in STAGED_DIRS or not cand:
        return None
    try:
        data = Path(cand).read_bytes()
    except OSError:
        return None
    return (Path(cand), data) if size_of_image(data) == size else None


async def fetch_modules(b, text, stk, tmp):
    mods = mod_lines(text)
    out = []
    for i in hit_modules(text, stk, mods):
        base, size, path = mods[i]
        name = path.replace("/", "\\").rsplit("\\", 1)[-1]
        d = {"base": base, "size": size, "path": path, "name": name.lower(), "local": None}
        if size > MODULE_MAX:
            d["note"] = f"not fetched: {size} bytes"
        else:
            data = await b.download(path)
            st = staged_candidate(path, size) if data is None else None
            if st:
                f, data = st
                d.update(local=f, md5=md5(data), bytes=len(data),
                         note=f"the box's copy is gone (v56k_bench removes it after each cell): named from "
                              f"V56K_CLEANROOM_GLIDE {f.name} by path and SizeOfImage {size:#x}; the md5 is "
                              f"that LOCAL file's, not read on the box - g2on3's log says which Glide ran")
            elif data is None:
                d["note"] = "could not be fetched"
            else:
                f = tmp / f"{i:03d}_{name}"
                f.write_bytes(data)
                d.update(local=f, md5=md5(data), bytes=len(data))
        out.append(d)
    return out


def modules_from_dir(text, stk, folder):
    """analyse without a box: the modules the samples hit, taken from a folder of copies"""
    mods = mod_lines(text)
    have = {p.name.lower(): p for p in Path(folder).iterdir() if p.is_file()}
    out = []
    for i in hit_modules(text, stk, mods):
        base, size, path = mods[i]
        name = path.replace("/", "\\").rsplit("\\", 1)[-1].lower()
        f = have.get(name)
        d = {"base": base, "size": size, "path": path, "name": name, "local": f}
        if f:
            data = f.read_bytes()
            d.update(md5=md5(data), bytes=len(data))
        else:
            d["note"] = "no copy in " + str(folder)
        out.append(d)
    return out


_dir_cache = {}


def ci_child(folder, name):
    """a Windows name in a Linux folder, case-insensitively (CLAUDE.md: never a case-sensitive miss)"""
    if folder not in _dir_cache:
        try:
            _dir_cache[folder] = {c.name.lower(): c for c in folder.iterdir()}
        except OSError:
            _dir_cache[folder] = {}
    return _dir_cache[folder].get(name.lower())


def library_copy(path):
    """C:\\Games\\<Title>\\... -> the library's file, or None"""
    parts = path.replace("/", "\\").split("\\")
    if len(parts) < 4 or parts[0].lower() != "c:" or parts[1].lower() != "games":
        return None
    p = LIBRARY
    for part in parts[2:]:
        p = ci_child(p, part)
        if p is None:
            return None
    return p if p.is_file() else None


_ours_cache = None


def unstripped_ours(d):
    """a local build of one of our DLLs (glide*.dll) with this md5 that nm can name, or None"""
    global _ours_cache
    if not d.get("md5") or not d["name"].startswith("glide"):
        return None
    if _ours_cache is None:
        _ours_cache = {}
        for f in (REPO / "voodoo-cleanroom").rglob("*.dll"):
            if f.name.lower().startswith("glide") and f.is_file():
                _ours_cache.setdefault(f.stat().st_size, []).append(f)
    for f in _ours_cache.get(d.get("bytes"), ()):
        if md5(f.read_bytes()) == d["md5"]:
            try:
                from v56k_diag import nm_table
                if nm_table(str(f)):
                    return f
            except Exception:                    # noqa: BLE001 - no nm: the export table names it
                return None
    return None


def analyse(label, text, stk, mods, outdir):
    outdir = Path(outdir)
    lines, args = [], []
    lib_up = None                            # the share is asked only when a game module needs it
    for d in mods:
        p = d["path"].lower().replace("/", "\\")
        origin = ("system" if p.startswith("c:\\windows\\") else
                  "game" if p.startswith("c:\\games\\") else "other")
        lib = ""
        if origin == "game" and d.get("md5"):
            if lib_up is None:
                lib_up = LIBRARY.is_dir()
            if not lib_up:
                lib = "library not mounted"
            else:
                lc = library_copy(d["path"])
                lib = ("library: not there (case-insensitive)" if lc is None else
                       "library: same" if md5(lc.read_bytes()) == d["md5"] else
                       "library: !!! DIFFERENT - the box's copy was used")
        how = "-"
        if d.get("local"):
            ours = unstripped_ours(d)
            if ours:
                args += ["--dll", f"{d['name']}={ours}"]
                how = f"--dll {ours.relative_to(REPO)}"
            else:
                args += ["--exports", f"{d['name']}={d['local']}"]
                how = "--exports"
        lines.append(f"{d['base']:08x} {d['size']:08x} {d.get('md5', '-'):32} {origin:6} {how:12} "
                     f"{d['path']}{'  ' + lib if lib else ''}{'  ' + d['note'] if d.get('note') else ''}")
    names = [d["name"] for d in mods]
    dup = sorted({n for n in names if names.count(n) > 1})
    if dup:
        lines.append(f"!!! the same name from two folders, which icdprof (one table per basename) "
                     f"cannot tell apart: {dup}")
    (outdir / f"modules_{label}.txt").write_text(
        "# the modules this run's samples fall in: base size md5 origin naming path [library]\n"
        + "\n".join(lines) + "\n")
    prof = outdir / f"prof_{label}.txt"
    if not prof.exists():
        prof.write_text(text)
    rc = 0
    runs = [("flat", [str(prof), "--top", "60"])]
    if stk is not None:
        stk_path = outdir / f"prof_{label}.txt.stk"
        runs.append(("stacks", [str(prof), "--stacks", str(stk_path), "--frames", "all",
                                "--top", "40", "--callers", "4"]))
    for kind, argv in runs:
        r = subprocess.run([sys.executable, str(ICDPROF)] + argv + args, capture_output=True, text=True)
        (outdir / f"prof_{label}.{kind}.txt").write_text(r.stdout + (r.stderr and "\n" + r.stderr))
        if r.returncode:
            print(f"!!! icdprof {kind} rc={r.returncode}: {r.stderr.strip()[-400:]}")
            rc = 1
    if stk is not None:
        (outdir / f"prof_{label}.timeline.txt").write_text(timeline(text, stk))
    hdr = next((ln for ln in text.splitlines() if ln.startswith("# retrogl fxprof")), "")
    end = next((ln for ln in text.splitlines() if ln.startswith("# vcrsamp end=")), "")
    print(f"{label}: {hdr[:160]}\n{label}: {end[:200]}")
    flat = (outdir / f"prof_{label}.flat.txt").read_text().splitlines()
    print("\n".join(f"  {ln}" for ln in flat[:22]))
    return rc


def timeline(text, stk):
    """each 1 s slice's samples by module - a level load reads as Core/ntdll, a frame as the renderer"""
    mods = icdprof.parse_mods(text)
    by = {}
    for rec in stk["recs"]:
        m, _ = icdprof.mod_of(mods, rec[1])
        d = by.setdefault(rec[0], {})
        d[m or "?"] = d.get(m or "?", 0) + 1
    out = ["# slice ms samples: the three modules with most samples (share of the slice)"]
    for i, us in enumerate(stk["durs"]):
        d = by.get(i, {})
        n = sum(d.values())
        top = sorted(d.items(), key=lambda kv: -kv[1])[:3]
        out.append(f"{i:4d} {us // 1000:5d} {n:5d}  " + "  ".join(f"{m} {100 * c / n:4.1f} %" for m, c in top))
    return "\n".join(out) + "\n"


FPS_LINE = re.compile(r"\]\s+\[\d+/\d+\]\s+(\S+)\s+\S+\s+\S+\s+([\d.]+) fps")


def cost(t):
    """the profiled cell against the unprofiled one after it: what sampling cost the game"""
    f = HERE / f"round_{t}.log"
    if not f.exists():
        return
    fps = dict(FPS_LINE.findall(f.read_text(errors="replace")))
    s, u = fps.get(f"{t}_stk"), fps.get(f"{t}_t")
    if s and u:
        print(f"{t}: profiled {s} fps, unprofiled {u} fps after it, warm-up {fps.get(f'{t}_warm', '?')}"
              f" - sampling cost {100 * (float(s) / float(u) - 1):+.1f} %")
    else:
        print(f"{t}: the round log has no fps for both {t}_stk and {t}_t: {fps}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("upload", "launch", "collect", "analyse", "cleanup"))
    ap.add_argument("title", nargs="?")
    ap.add_argument("--prof")
    ap.add_argument("--stk")
    ap.add_argument("--modules")
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.what in ("launch", "collect") and a.title not in TITLES:
        ap.error(f"{a.what} needs a title: {', '.join(TITLES)}")
    if a.what == "upload":
        return asyncio.run(do_upload())
    if a.what == "launch":
        return asyncio.run(do_launch(a.title))
    if a.what == "collect":
        return asyncio.run(do_collect(a.title))
    if a.what == "cleanup":
        return asyncio.run(do_cleanup())
    if not (a.title and a.prof and a.modules):
        ap.error("analyse needs a label, --prof and --modules")
    text = Path(a.prof).read_text(errors="replace")
    stk = icdprof.parse_stk(Path(a.stk).read_bytes()) if a.stk else None
    out = Path(a.out or Path(a.prof).parent)
    if a.stk and Path(a.stk) != out / f"prof_{a.title}.txt.stk":
        shutil.copyfile(a.stk, out / f"prof_{a.title}.txt.stk")
    if Path(a.prof) != out / f"prof_{a.title}.txt":
        shutil.copyfile(a.prof, out / f"prof_{a.title}.txt")
    return analyse(a.title, text, stk, modules_from_dir(text, stk, a.modules), out)


if __name__ == "__main__":
    sys.exit(main())
