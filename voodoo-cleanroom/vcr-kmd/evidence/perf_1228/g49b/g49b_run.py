#!/usr/bin/env python3
"""g49b_run.py - G49 part B (Diag\\D3DFastSetup bit 3) on .124: four interleaved boots on ONE build
(A 0x11, B 0x19, A2 0x11, B2 0x19), CS:S timedemo + d3dprobe + UT2003 flyby, then the census pair
put back (clean-room lane, vcr-kmd D3D HAL), 2026-12-28. The rule is README.md's, written first.

    g49b_run.py --build <worktree whose vcr-kmd/out holds the part B build> [--out <dir>]

Reuses the 12-23 chain's tools: css_fs_ab.py (diag_values, set_fastsetup, vcrctl_info),
census_run.py (box_free / still_free: boxbusy.py before every step), css_td.py (play) and
d3dplan_1112/onbox/gamerun.py (the UT2003 flyby). Whatever happens, the finally removes
D3DFastSetup (reg delete /v, read back) and re-installs the census pair with deploy_box.py from
the same tree, its vcrdd.dll swapped for the census build's, unless the box is busy or unreachable
(then it says so, loudly, and what is left on the box).
"""
import argparse
import asyncio
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
KMD = HERE.parents[2]
REPO = KMD.parents[1]
CSSFS = KMD / "evidence" / "perf_1223" / "css_fs"
sys.path.insert(0, str(CSSFS))
sys.path.insert(0, str(CSSFS.parent / "css_v5"))
sys.path.insert(0, str(REPO))
import css_bots as cb  # noqa: E402
import css_td  # noqa: E402
import css_fs_ab as fab  # noqa: E402
import census_run as cr  # noqa: E402

IP = "192.168.1.124"
VCRDD = r"C:\WINDOWS\system32\vcrdd.dll"
VCRMP = r"C:\WINDOWS\system32\drivers\vcrmp.sys"
WANT_DLL = "21f30df82377ff8bb63af5bac8663d22"
WANT_MP = "acded001a9557f87e8ff8891c2590913"
CENSUS_DLL = Path.home() / ".retro-fleet/v5-builds/census_g49_1225/vcrdd.dll"   # f0ab04f8
CENSUS_MD5 = "f0ab04f8e31d3c1797275c2ada0205ea"
BOOTS = [("A", 0x11), ("B", 0x19), ("A2", 0x11), ("B2", 0x19)]
UT_DIR = r"C:\Games\UT2003\Benchmark"
UT_RES = UT_DIR + r"\Results"
GAMERUN = KMD / "evidence" / "d3dplan_1112" / "onbox" / "gamerun.py"
RING_KEEP = re.compile(r"DD_D3D\s+([0-9a-f]{8})\s")
KEEP_WHATS = {2, 33, 35, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54}


def log(m):
    print(time.strftime("%H:%M:%S ") + m, flush=True)


def sh(cmd, timeout, out=None, cwd=None):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd or REPO)
    t = (p.stdout or "") + (p.stderr or "")
    if out:
        Path(out).write_text(t)
    return p.returncode, t


def save(out, s):
    (out / "summary.json").write_text(json.dumps(s, indent=1))


async def md5_on_box(path):
    st, d = await cb.call(f"DOWNLOAD {path}", 200)
    if st == 0xFF or not d:
        raise RuntimeError(f"DOWNLOAD {path} failed")
    return hashlib.md5(d).hexdigest()


async def ring(out, tag):
    box = rf"C:\vcr\ring_g49b_{tag}.tsv"
    await cb.call(rf"EXECW 300 cmd /c C:\vcr\vcrctl.exe log 0 > {box}", 320)
    st, d = await cb.call(f"DOWNLOAD {box}", 200)
    if st == 0xFF or not d:
        raise RuntimeError(f"DOWNLOAD {box} failed")
    tsv = out / f"ring_{tag}.tsv"
    tsv.write_bytes(d)
    rc, dec = sh([sys.executable, str(KMD / "tools" / "vcrlog.py"), "decode", str(tsv)], 120)
    (out / f"ring_{tag}.txt").write_text(dec)
    keep = [ln.rstrip() for ln in dec.splitlines()
            if (m := RING_KEEP.search(ln)) and int(m.group(1), 16) in KEEP_WHATS]
    keep += [ln.rstrip() for ln in dec.splitlines() if "prof " in ln]
    (out / f"keep_{tag}.txt").write_text("\n".join(keep) + "\n")
    return len(keep)


async def ut_results():
    try:
        return {e["name"] for e in json.loads(await cb.text(f"DIRLIST {UT_RES}", 60))}
    except (ValueError, RuntimeError):
        return set()


async def ut_flyby(out, tag):
    before = await ut_results()
    rc, txt = sh([sys.executable, "-u", str(GAMERUN), "--name", f"UT2003_flyby_{tag}", "--dir", UT_DIR,
                  "--exe", r"..\System\ut2003.exe", "--args",
                  r"dm-antalus?game=engine.gameinfo exec=..\Benchmark\Stuff\flybyexec.txt -benchmark "
                  r"-seconds=77 -nosound", "--shots", "60,120", "--wait-exit", "150", "--console-exit",
                  "--outdir", str(out)], 900, out / f"ut_{tag}.log")
    if rc == 9:
        raise RuntimeError("the agent stopped answering during the UT2003 flyby")
    res = {"rc": rc}
    new = sorted(n for n in (await ut_results()) - before if n.lower().startswith("avgfps"))
    res["files"] = new
    for n in new:
        st, d = await cb.call(rf"DOWNLOAD {UT_RES}\{n}", 60)
        (out / n).write_bytes(d or b"")
        t = (d or b"").decode("latin1", "replace")
        m = re.search(r"([\d.]+)\s*/\s*([\d.]+)\s*/\s*([\d.#INF]+)\s*fps", t)
        if m:
            res["min"], res["avg"] = float(m.group(1)), float(m.group(2))
    return res


async def boot(tag, word, out, a, s, first):
    bout = out / f"boot_{tag}"
    bout.mkdir(parents=True, exist_ok=True)
    b = {"tag": tag, "word": word, "t": time.strftime("%H:%M:%S")}
    s["boots"].append(b)
    log(f"== boot {tag}: D3DFastSetup 0x{word:x}")
    cr.still_free(f"boot {tag}'s reboot")
    vals = await fab.set_fastsetup(word)
    (bout / "diag_before_reboot.json").write_text(json.dumps(vals, indent=1))
    if first:
        rc, dl = sh([sys.executable, "-u", str(a.kmd / "tools" / "deploy_box.py"), "install", IP,
                     "--log-level", "2", "--evidence", str(bout / "deploy")], 1800, bout / "deploy_install.log",
                    cwd=a.kmd)
        s["deployed"] = True
        if rc != 0:
            raise RuntimeError(f"deploy_box.py install rc={rc}")
    else:
        rc, t = sh([sys.executable, "scripts/fleet/safe-reboot.py", IP], 1200, bout / "safe_reboot.txt")
        if rc != 0:
            raise RuntimeError(f"safe-reboot rc={rc}")
    await asyncio.sleep(a.settle)
    b["vcrdd"], b["vcrmp"] = await md5_on_box(VCRDD), await md5_on_box(VCRMP)
    if (b["vcrdd"], b["vcrmp"]) != (WANT_DLL, WANT_MP):
        raise RuntimeError(f"installed pair {b['vcrdd'][:8]}/{b['vcrmp'][:8]}, not {WANT_DLL[:8]}/{WANT_MP[:8]}")
    info = await fab.vcrctl_info()
    (bout / "vcrctl_info.json").write_text(json.dumps(info, indent=1))
    b["latched"] = info.get("d3d_fastsetup")
    if b["latched"] != word:
        raise RuntimeError(f"latched {b['latched']!r}, wrote 0x{word:x}")
    save(out, s)
    for name, extra in (("render", []), ("prims", ["--tests", "prims,strip_bigst"])):
        cr.still_free(f"d3dprobe {name}")
        rc, t = sh([sys.executable, "-u", str(KMD / "tools" / "d3dprobe_run.py"), IP, "render", *extra,
                    "--pace", "5000"], 1800, bout / f"d3dprobe_{name}.txt")
        b[f"probe_{name}_rc"] = rc
        log(f"  d3dprobe {name}: rc={rc} | {' '.join(t.strip().splitlines()[-1:])[:150]}")
    b["plays"] = []
    for i in range(a.plays + 1):
        ptag = f"{tag}_{'warm' if i == 0 else i}"
        cr.still_free(f"play {ptag}")
        r = await css_td.play(cr.td_args(name=a.demo, tag=ptag, out=str(bout), shots=(i == 0), shot_at=80))
        p = {k: r.get(k) for k in ("tag", "ok", "fps", "frames", "seconds", "variability", "bound_hit", "stopped")}
        if r.get("frames") and r.get("seconds"):
            p["fps_fine"] = round(r["frames"] / r["seconds"], 4)
        b["plays"].append(p)
        save(out, s)
        log(f"  play {ptag}: {p}")
        if not r.get("ok"):
            raise RuntimeError(f"play {ptag} failed")
        await asyncio.sleep(20)
    b["ring_css_lines"] = await ring(bout, "css")
    if not a.no_ut:
        cr.still_free("the UT2003 flyby")
        b["ut2003"] = await ut_flyby(bout, tag)
        log(f"  UT2003 flyby: {b['ut2003']}")
        b["ring_ut_lines"] = await ring(bout, "ut")
    timed = [p["fps_fine"] for p in b["plays"][1:]]
    b["fps_timed"] = timed
    b["fps_median"] = sorted(timed)[len(timed) // 2]
    save(out, s)
    log(f"  boot {tag} done: timed {timed}")


async def put_back(out, a, s):
    """D3DFastSetup gone, then the census pair, unless the box is in use or gone."""
    for attempt in range(1, 21):
        try:
            s["diag_after"] = await fab.set_fastsetup(None)
            s.pop("diag_after_error", None)
            log("  D3DFastSetup absent")
            break
        except Exception as e:  # noqa: BLE001
            s["diag_after_error"] = f"{type(e).__name__}: {e}"
            log(f"!!! could not clear D3DFastSetup (try {attempt}): {e}")
            time.sleep(60)
    if "diag_after_error" in s:
        log('!!! D3DFastSetup MAY STILL BE SET: EXEC reg delete "HKLM\\SYSTEM\\CurrentControlSet\\Services'
            '\\vcrmp\\Diag" /v D3DFastSetup /f, read it back')
        return
    if not s.get("deployed"):
        return
    busy = cr.box_free()
    if busy != 0:
        s["restore"] = f"NOT re-installed: boxbusy {busy}; the part B pair {WANT_DLL[:8]} is on the box"
        log("!!! " + s["restore"])
        return
    shutil.copyfile(CENSUS_DLL, a.kmd / "out" / "vcrdd.dll")
    if hashlib.md5((a.kmd / "out" / "vcrdd.dll").read_bytes()).hexdigest() != CENSUS_MD5:
        s["restore"] = "NOT re-installed: the census DLL copy is not f0ab04f8"
        return
    rc, dl = sh([sys.executable, "-u", str(a.kmd / "tools" / "deploy_box.py"), "install", IP,
                 "--log-level", "2", "--evidence", str(out / "restore" / "deploy")], 1800,
                out / "restore_install.log", cwd=a.kmd)
    await asyncio.sleep(a.settle)
    s["restore"] = {"rc": rc, "vcrdd": await md5_on_box(VCRDD), "vcrmp": await md5_on_box(VCRMP),
                    "diag": await fab.diag_values()}
    info = await fab.vcrctl_info()
    s["restore"]["latched"] = info.get("d3d_fastsetup")
    log(f"  restored: {s['restore']['vcrdd'][:8]}/{s['restore']['vcrmp'][:8]} latched {s['restore']['latched']}")
    # leave the build tree's out/ as it was
    shutil.copyfile(Path.home() / ".retro-fleet/v5-builds/g49b_silicon_1228/vcrdd.dll", a.kmd / "out" / "vcrdd.dll")


async def main(a):
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    a.kmd = Path(a.build).resolve() / "voodoo-cleanroom" / "vcr-kmd"
    for f, want in (("vcrdd.dll", WANT_DLL), ("vcrmp.sys", WANT_MP)):
        got = hashlib.md5((a.kmd / "out" / f).read_bytes()).hexdigest()
        if got != want:
            log(f"!!! {f} in the build tree is {got[:8]}, not {want[:8]}")
            return 2
    if cr.box_free() != 0:
        log("!!! .124 not free - not run, nothing changed")
        return 1
    rc, txt = sh([sys.executable, "scripts/fleet/deployhold.py", "show"], 30)
    if IP in txt and "g49b_run" not in txt and "expired" not in txt.split(IP, 1)[1].split("\n", 1)[0]:
        log(f"!!! .124 held by another job: {txt.strip()[:200]}")
        return 1
    sh([sys.executable, "scripts/fleet/deployhold.py", "hold", IP, str(a.hold_min),
        "g49b_run: G49 part B (D3DFastSetup 0x19) A/B on CS:S + UT2003, then the census pair back"], 30)
    s = {"t_start": time.strftime("%Y-%m-%d %H:%M:%S"), "build": WANT_DLL, "boots": []}
    rc_all = 0
    try:
        if not await fab.demo_present(a.demo):
            raise RuntimeError(f"no {a.demo}.dem on the box")
        vals = await fab.diag_values()
        if "D3DFastSetup" in vals:
            raise RuntimeError(f"D3DFastSetup already set ({vals['D3DFastSetup']!r}) - not run")
        s["before"] = {"vcrdd": await md5_on_box(VCRDD), "vcrmp": await md5_on_box(VCRMP)}
        log(f"box before: {s['before']}")
        for i, (tag, word) in enumerate(BOOTS):
            await boot(tag, word, out, a, s, i == 0)
    except Exception as e:  # noqa: BLE001
        s["error"] = f"{type(e).__name__}: {e}"
        log(f"!!! stopped: {s['error']}")
        rc_all = 1
    finally:
        try:
            await put_back(out, a, s)
        except Exception as e:  # noqa: BLE001
            s["restore_error"] = f"{type(e).__name__}: {e}"
            log(f"!!! put-back failed: {e}")
            rc_all = 1
        sh([sys.executable, "scripts/fleet/deployhold.py", "release", IP], 30)
        s["t_end"] = time.strftime("%Y-%m-%d %H:%M:%S")
        save(out, s)
    for b in s["boots"]:
        log(f"boot {b['tag']} 0x{b['word']:x}: {b.get('fps_timed')} ut {b.get('ut2003', {}).get('avg')}")
    return rc_all


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", required=True)
    ap.add_argument("--out", default=str(HERE / "run"))
    ap.add_argument("--demo", default="fsab_d2b")
    ap.add_argument("--plays", type=int, default=3)
    ap.add_argument("--settle", type=int, default=150)
    ap.add_argument("--hold-min", type=int, default=360)
    ap.add_argument("--no-ut", action="store_true")
    sys.exit(asyncio.run(main(ap.parse_args())))
