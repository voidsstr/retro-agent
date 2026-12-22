#!/usr/bin/env python3
r"""ue1step.py - the .124 chores around ue1gate's and ue1prof3's rounds (perf_1221, 2026-12-22).

    ue1step.py clear PREFIX [--fetched DIR]
        delete every C:\vcr\PREFIX* file, then list C:\vcr to prove each one gone (exit 1 if one
        is still there, or C:\vcr cannot be listed). With --fetched DIR, delete only a file whose
        copy DIR\<rest of its name> holds the same number of bytes: a log that never reached the
        host is LEFT on the box and named, never lost.
    ue1step.py fetch PREFIX DIR CELLS.json...
        DOWNLOAD every cell's C:\vcr\PREFIX<cell>.log into DIR\<cell>.log. Nothing is deleted. A
        copy fetched earlier is kept when the box has none. Exit 1 if a cell has no log at all.
    ue1step.py unstage MD5
        a glide3x.dll left in a UE1 title's System folder (a bench process that died before its
        own unstage_local_glide): deleted when its md5 starts with MD5 - the candidate this step
        staged - and the folder listed to prove it gone. Any other glide3x.dll is LEFT and named.
        Exit 1 when one is left, or a folder cannot be listed.
    ue1step.py g2on3sys MD5
        system32\glide2x.dll must be g2on3 (its md5 starting with MD5: 79983c9 is 2902ff25), and
        no UE1 System folder may hold a glide2x.dll that would shadow it - except nGlide's
        1,310,720 B copy, which v56k_bench's own preflight moves aside before every cell.
    ue1step.py picture T DELAY OUTDIR [--wait S] [--prefix P] [--ready FILE]
        the untimed B cell's picture (T: ut, ug or dx): note the game processes already running
        (then create FILE, so the caller starts the round only after that), wait up to S s for a NEW one,
        DELAY s more, then `vcrctl fbshot --clut` - the frame the card scans out, through the
        colour table the DAC uses. The JSON goes to OUTDIR\pic_<T>.json, the BMP comes back as
        OUTDIR\pic_<T>.png, and the BMP is deleted from the box (listed to prove it gone).
    ue1step.py close [--wait S]
        close every UE1 game (UnrealTournament.exe, Unreal.exe, DeusEx.exe) still running on the box
        the way v56k_bench closes a cell's game (graceful_kill: WM_CLOSE, then taskkill /f after S s,
        default 10), and read PROCLIST again until none is left (up to 3 passes, 5 s apart: a launch
        a dying bench sent can still start one). Exit 1 if one is left. The steps' cleanup runs it
        FIRST, so a game left by a stopped round no longer holds the System\glide3x.dll the unstage
        after it must delete (review 2026-12-22, finding 3). With no UE1 game running it only lists.
    ue1step.py bat CELLS.json NAME [--cfg N]
        offline, no box: the V56KBENCH.BAT v56k_bench would write for that cell - the round's
        bench_argv, the bench's own --env parse, bench_env and the title's launch_bat - so a
        reviewer sees the `set` lines a cell's --env becomes.

Every box call goes through v56k_bench's Box (one connection per command, closed after it).
Nothing here starts a game, switches a mode or touches a driver; `picture` runs vcrctl.exe,
which only reads the board; `close` ends only the three UE1 games, by image name ON THE BOX,
through the bench's own graceful_kill.
"""
import argparse
import asyncio
import hashlib
import inspect
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
sys.path.insert(0, str(HERE))
import g2on3_check as ck  # noqa: E402

HOST = "192.168.1.124"
VCR = r"C:\vcr"
SYS_G2 = r"C:\WINDOWS\system32\glide2x.dll"
NGLIDE_BYTES = 1310720                      # v56k_bench.WRAPPER_GLIDE
UE1_SYSTEM = [r + r"\System" for r in ck.UE1_ROOTS.values()]
EXES = {"ut": "UnrealTournament.exe", "ug": "Unreal.exe", "dx": "DeusEx.exe"}


def md5(data):
    return hashlib.md5(data).hexdigest()


def box():
    from v56k_bench import Box
    return Box(HOST)


async def listing(b, folder):
    """{lower-case name: DIRLIST entry} for folder, or None when the agent will not list it"""
    st, out = await b.cmd(f"DIRLIST {folder}")
    if st != 0:
        return None
    try:
        return {str(e.get("name") or "").lower(): e for e in json.loads(out or "[]")}
    except ValueError:
        return None


async def delete_proven(b, folder, name):
    """DELETE folder\\name, then list the folder: True only when it is gone"""
    st, out = await b.cmd(rf"DELETE {folder}\{name}")
    if st != 0:
        print(rf"  DELETE {folder}\{name}: {out.strip()[:160]}")
    names = await listing(b, folder)
    return names is not None and name.lower() not in names


async def do_clear(prefix, fetched=None):
    b = box()
    await b.cmd(f"MKDIR {VCR}")                     # there already (vcrctl lives in it): an error is fine
    names = await listing(b, VCR)
    if names is None:
        print(f"!!! {VCR} cannot be listed")
        return 1
    mine = sorted((e.get("name") or n) for n, e in names.items() if n.startswith(prefix.lower()))
    left, kept, gone = [], [], 0
    for n in mine:
        if fetched is not None:
            local = Path(fetched) / n[len(prefix):]
            size = names[n.lower()].get("size")
            if not local.is_file() or size is None or local.stat().st_size != int(size):
                kept.append(n)
                continue
        if await delete_proven(b, VCR, n):
            gone += 1
        else:
            left.append(n)
    print(f"{VCR}\\{prefix}*: {len(mine)} file(s), {gone} deleted and listed gone"
          + (f"; !!! NOT fetched, so LEFT on the box: {kept}" if kept else "")
          + (f"; !!! STILL THERE after DELETE: {left}" if left else ""))
    return 1 if (left or kept) else 0


async def do_fetch(prefix, outdir, cell_files):
    cells = ck.load_cells(cell_files)
    bad = [c.name for c in cells if ck.norm(c.log_box) != ck.norm(rf"{VCR}\{prefix}{c.name}.log")]
    if bad:
        print(f"!!! these cells do not log to {VCR}\\{prefix}<cell>.log: {bad}")
        return 2
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    b, missing = box(), []
    for c in cells:
        data = await b.download(rf"{VCR}\{prefix}{c.name}.log")
        local = outdir / f"{c.name}.log"
        if data is not None:
            local.write_bytes(data)
            n = len(data.decode("ascii", "replace").splitlines())
            print(f"  {c.name}: {len(data)} B, {n} line(s) -> {local.name}")
        elif local.is_file():
            print(f"  {c.name}: none on the box - the copy fetched earlier is kept")
        else:
            missing.append(c.name)
            print(f"  !!! {c.name}: NO g2on3 LOG on the box ({VCR}\\{prefix}{c.name}.log)")
    print(f"fetched into {outdir}: {len(cells) - len(missing)} of {len(cells)} cell(s) have a log"
          + (f"; !!! none for {missing}" if missing else ""))
    return 1 if missing else 0


async def do_unstage(want):
    b, bad = box(), 0
    for d in UE1_SYSTEM:
        names = await listing(b, d)
        if names is None:
            print(f"!!! {d} cannot be listed")
            bad += 1
            continue
        if "glide3x.dll" not in names:
            print(rf"{d}\glide3x.dll: absent ok")
            continue
        data = await b.download(rf"{d}\glide3x.dll")
        h = md5(data) if data else None
        if h is None or not h.startswith(want.lower()):
            print(rf"!!! {d}\glide3x.dll is not the candidate {want} (md5 {h or 'unreadable'}) - LEFT, "
                  rf"this step did not stage it")
            bad += 1
        elif await delete_proven(b, d, "glide3x.dll"):
            print(rf"{d}\glide3x.dll: the staged {h[:8]} deleted, listed gone")
        else:
            print(rf"!!! {d}\glide3x.dll ({h[:8]}) is STILL THERE after DELETE")
            bad += 1
    return 1 if bad else 0


async def do_g2on3sys(want):
    b, bad = box(), 0
    data = await b.download(SYS_G2)
    h = md5(data) if data else None
    if h and h.startswith(want.lower()):
        print(f"{SYS_G2}: {h[:8]} ({len(data)} B) - g2on3, as this step assumes")
    else:
        print(f"!!! {SYS_G2}: {h or 'unreadable'} - not g2on3 {want}; the UE1 titles would not reach "
              f"FX_G2ON3_GLIDE3 and the logs would prove nothing")
        bad += 1
    for d in UE1_SYSTEM:
        names = await listing(b, d)
        if names is None:
            print(f"!!! {d} cannot be listed")
            bad += 1
            continue
        e = names.get("glide2x.dll")
        if e is None:
            print(rf"{d}\glide2x.dll: absent - GlideDrv loads system32's g2on3")
        elif int(e.get("size") or -1) == NGLIDE_BYTES:
            print(rf"{d}\glide2x.dll: nGlide ({NGLIDE_BYTES} B) - v56k_bench moves it aside before "
                  rf"each cell (preflight_title_dlls)")
        else:
            print(rf"!!! {d}\glide2x.dll ({e.get('size')} B) shadows system32's g2on3 for this title")
            bad += 1
    return 1 if bad else 0


async def procs(b):
    return json.loads(await b.text("PROCLIST", timeout=60.0))


def pids(ps, exe):
    return {p.get("pid") for p in ps if str(p.get("name") or "").lower() == exe.lower()}


async def do_picture(t, delay, outdir, wait, prefix, ready=None):
    exe, b, outdir = EXES[t], box(), Path(outdir)
    names = await listing(b, VCR)
    if names is None or "vcrctl.exe" not in names:
        print(rf"!!! no {VCR}\vcrctl.exe - no picture")
        return 1
    before = pids(await procs(b), exe)
    if ready:
        Path(ready).write_text(f"{exe} before the round: {sorted(before)}\n")
    if before:
        print(f"  {exe} already runs (pid {sorted(before)}) - waiting for a NEW one")
    t0 = time.monotonic()
    new = set()
    while time.monotonic() - t0 < wait:
        new = pids(await procs(b), exe) - before
        if new:
            break
        await asyncio.sleep(3)
    if not new:
        print(f"!!! no new {exe} within {wait} s - no picture")
        return 1
    pid = sorted(new)[0]
    print(f"  {exe} pid {pid} up {time.monotonic() - t0:.0f} s after the start; the picture {delay} s later")
    await asyncio.sleep(delay)
    if pid not in pids(await procs(b), exe):
        print(f"!!! {exe} pid {pid} ended before the picture - none taken")
        return 1
    bmp = rf"{VCR}\{prefix}{t}.bmp"
    st, out = await b.cmd(rf"EXEC {VCR}\vcrctl.exe fbshot {bmp} --clut", timeout=120.0)
    js = [ln for ln in out.splitlines() if ln.strip().startswith("{")]
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / f"pic_{t}.json").write_text((js[-1] if js else out.strip()) + "\n")
    try:
        info = json.loads(js[-1]) if js else {}
    except ValueError:
        info = {}
    print(f"  fbshot: ok={info.get('ok')} layer={info.get('layer')} {info.get('w')}x{info.get('h')} "
          f"flips={info.get('flips')} clut_applied={info.get('tc_clut_applied')} "
          f"clut_kind={info.get('tc_clut_kind')} mean_luma={info.get('mean_luma')}"
          + (f" colours={info.get('colours')}" if info.get("colours") else ""))
    data = await b.download(bmp)
    rc = 0
    if data and data[:2] == b"BM":
        from PIL import Image
        tmp = outdir / f"pic_{t}.bmp"
        tmp.write_bytes(data)
        with Image.open(tmp) as im:
            im.convert("RGB").save(outdir / f"pic_{t}.png", optimize=True)
        tmp.unlink()
        print(f"  -> {outdir / f'pic_{t}.png'}")
    else:
        print(f"!!! {bmp} could not be fetched as a BMP ({len(data) if data else 0} B): {out.strip()[:300]}")
        rc = 1
    if not info.get("ok") or not info.get("tc_clut_applied"):
        print("!!! the fbshot did not say ok with the colour table applied - the colours are UNVERIFIED")
        rc = 1
    names = await listing(b, VCR)
    if names is not None and f"{prefix}{t}.bmp".lower() in names:
        if not await delete_proven(b, VCR, f"{prefix}{t}.bmp"):
            print(f"!!! {bmp} is STILL THERE after DELETE")
            rc = 1
    return rc


async def do_close(wait_s, passes=3, settle_s=5):
    import v56k_bench as vb
    b, exes = box(), {e.lower(): e for e in EXES.values()}

    async def running():
        return sorted({exes[str(p.get("name") or "").lower()] for p in await procs(b)
                       if str(p.get("name") or "").lower() in exes})
    left = await running()
    if not left:
        print("no UE1 game runs on the box")
        return 0
    for n in range(passes):
        for exe in left:
            clean = await vb.graceful_kill(b, exe, wait_s)
            print(f"{exe}: " + ("closed by WM_CLOSE" if clean else
                                f"still there {wait_s} s after WM_CLOSE - taskkill /f sent"))
        await asyncio.sleep(settle_s)
        left = await running()
        if not left:
            print(f"every UE1 game closed: PROCLIST shows none ({n + 1} pass(es))")
            return 0
    print(f"!!! STILL RUNNING after {passes} pass(es): {left} - the Glide it holds cannot be unstaged")
    return 1


def do_bat(cells_file, name, cfg):
    import v56k_aa_round as ar
    import v56k_bench as vb
    cell = next((c for c in ar.load_cells(cells_file) if c[0] == name), None)
    if cell is None:
        print(f"!!! no cell {name} in {cells_file}")
        return 2
    argv = ar.bench_argv(cell, cfg, HOST, "OUTDIR")             # the round's own v56k_bench line
    envs = [argv[i + 1] for i, a in enumerate(argv) if a == "--env"]
    extra = dict(e.split("=", 1) for e in envs)                 # v56k_bench's own parse of --env
    base, _, api = cell[1].partition(":")
    title = vb.TITLES[base](api) if api else vb.TITLES[base]()
    env = vb.bench_env(cfg, extra)
    nargs = len(inspect.signature(title.launch_bat).parameters)
    w, h = (int(x) for x in cell[2].split("x"))
    bat = title.launch_bat(env) if nargs == 1 else title.launch_bat(w, h, int(cell[3]), env)
    print(f"# {name}: v56k_bench {' '.join(argv[2:])}")
    print(f"# {getattr(title, 'bat', '?')} as v56k_bench would write it (local_glide="
          f"{getattr(title, 'local_glide', '?')}, local_glide_dir={getattr(title, 'local_glide_dir', '?')}):")
    print(bat.replace("\r\n", "\n"), end="")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)
    p = sub.add_parser("clear")
    p.add_argument("prefix")
    p.add_argument("--fetched")
    p = sub.add_parser("fetch")
    p.add_argument("prefix")
    p.add_argument("outdir")
    p.add_argument("cells", nargs="+")
    p = sub.add_parser("unstage")
    p.add_argument("md5")
    p = sub.add_parser("g2on3sys")
    p.add_argument("md5")
    p = sub.add_parser("picture")
    p.add_argument("title", choices=sorted(EXES))
    p.add_argument("delay", type=int)
    p.add_argument("outdir")
    p.add_argument("--wait", type=int, default=600)
    p.add_argument("--prefix", default="ue1gate_pic_")
    p.add_argument("--ready", help="a file created once the running processes are noted")
    p = sub.add_parser("close")
    p.add_argument("--wait", type=int, default=10)
    p = sub.add_parser("bat")
    p.add_argument("cells")
    p.add_argument("name")
    p.add_argument("--cfg", type=int, default=5)
    a = ap.parse_args(argv)
    if getattr(a, "prefix", None) is not None and len(a.prefix) < 8:
        ap.error("a prefix this short could match files that are not this step's")
    if a.what == "clear":
        return asyncio.run(do_clear(a.prefix, a.fetched))
    if a.what == "fetch":
        return asyncio.run(do_fetch(a.prefix, a.outdir, a.cells))
    if a.what == "unstage":
        return asyncio.run(do_unstage(a.md5))
    if a.what == "g2on3sys":
        return asyncio.run(do_g2on3sys(a.md5))
    if a.what == "picture":
        return asyncio.run(do_picture(a.title, a.delay, a.outdir, a.wait, a.prefix, a.ready))
    if a.what == "close":
        return asyncio.run(do_close(a.wait))
    return do_bat(a.cells, a.name, a.cfg)


if __name__ == "__main__":
    sys.exit(main())
