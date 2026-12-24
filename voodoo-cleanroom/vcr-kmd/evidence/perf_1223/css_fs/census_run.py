#!/usr/bin/env python3
"""census_run.py - read the G49 census on silicon: Counter-Strike: Source's timedemo and d3dprobe's
default set through a vcrdd.dll that carries the census (clean-room lane, vcr-kmd D3D HAL, .124).

The census (d3d-plan G49 section 4.6, 513 what 45-50) is log-only: it counts what each context drew per
primitive family, and runs the part A / part B strip planner in shadow mode - what the chip WOULD receive
if strips, fans and edge-sharing list triangles were sent as one-vertex continuations - with no change to
what the chip receives. This script:

  1. waits for css_fs_ab.py to end (--wait), refuses if another job holds .124, and holds it itself;
  2. keeps the box's current vcrdd.dll on the box (C:\\vcr\\htab\\vcrdd_<md5>.dll) and on the host;
  3. installs the census build with its tree's own tools/deploy_box.py (DRVUPDATE + safe-reboot.py);
  4. checks the installed DLL's md5 is the census build's;
  5. plays the recorded CS:S timedemo (css_td.py play) once to warm up and twice timed;
  6. reads the flight recorder (vcrctl log 0, after the game is gone) and pulls the census lines;
  7. runs d3dprobe's default render set (d3dprobe_run.py render) and reads the recorder again;
  8. writes census.txt, summary.json; releases the hold.

It does NOT roll the DLL back: the census changes no register write, so the census build stays as the
box's display DLL if the timed plays match the A/B chain's absent arm (compare in the README). The
rollback is the kept DLL (deploy_box.py from the tree that built it, or the copy on the box).
"""
import argparse
import asyncio
import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "css_v5"))
sys.path.insert(0, str(REPO))
import css_td  # noqa: E402
import css_bots as cb  # noqa: E402
import css_fs_ab as css_fab  # noqa: E402  (diag_values, demo_present: the chain's own readers)

IP = "192.168.1.124"
CHAIN = r"^python3 -u voodoo-cleanroom/vcr-kmd/evidence/perf_1223/css_fs/css_fs_ab\.py"
S6A = r"^bash voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icdnv10s6a/run_step\.sh"   # DOOM 3 NV10, S4
RESP_ERROR = 0xFF           # client/retro_protocol.py: 0x00 text, 0x01 binary, 0xFF error
VCRDD = r"C:\WINDOWS\system32\vcrdd.dll"
CENSUS_WHATS = {2, 35, 45, 46, 47, 48, 49, 50}   # ctx gone, the payload line, the census


def log(m):
    print(time.strftime("%H:%M:%S"), m, flush=True)


def sh(cmd, timeout, cwd=None):
    r = subprocess.run(cmd, cwd=cwd or REPO, capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


async def box_md5(path):
    st, data = await cb.call(f"DOWNLOAD {path}", 200)
    if st == RESP_ERROR or not data:
        raise RuntimeError(f"DOWNLOAD {path}: status {st}, {len(data or b'')} bytes")
    return hashlib.md5(data).hexdigest(), data


def td_args(**kw):
    a = css_td.parser().parse_args(["play", "--out", "x"])
    for k, v in kw.items():
        setattr(a, k, v)
    return a


async def fetch_ring(out, tag):
    """the whole ring, after the game is gone; decoded with master's vcrlog.py (513 is decoded
    generically: what, a..d and the message, so it reads the census lines as they are)"""
    box = rf"C:\vcr\ring_census_{tag}.tsv"
    await cb.call(f"EXECW 300 cmd /c C:\\vcr\\vcrctl.exe log 0 > {box}", 320)
    st, data = await cb.call(f"DOWNLOAD {box}", 200)
    if st == RESP_ERROR or not data:
        raise RuntimeError(f"DOWNLOAD {box}: status {st}")
    tsv = out / f"ring_{tag}.tsv"
    tsv.write_bytes(data)
    rc, dec = sh([sys.executable, "voodoo-cleanroom/vcr-kmd/tools/vcrlog.py", "decode", str(tsv)], 120)
    (out / f"ring_{tag}.txt").write_text(dec)
    lines = []
    for ln in dec.splitlines():
        m = re.search(r"DD_D3D\s+([0-9a-f]{8})\s", ln)
        if m and int(m.group(1), 16) in CENSUS_WHATS:
            lines.append(ln.rstrip())
    return lines


async def main(a):
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tree = Path(a.tree).resolve()
    kmd = tree / "voodoo-cleanroom" / "vcr-kmd"
    built = kmd / "out" / "vcrdd.dll"
    want = hashlib.md5(built.read_bytes()).hexdigest()
    if a.want and not want.startswith(a.want):
        log(f"!!! {built} is {want[:8]}, not {a.want}")
        return 2
    if a.wait:
        while any(subprocess.run(["pgrep", "-f", pat], capture_output=True).returncode == 0
                  for pat in (CHAIN, S6A)):
            time.sleep(60)
        log("css_fs_ab.py and the S6a step have ended")
        time.sleep(60)
    rc, txt = sh([sys.executable, "scripts/fleet/deployhold.py", "show"], 30)
    if IP in txt and "census_run" not in txt:
        log(f"box held by another job - not run: {txt.strip()[:200]}")
        return 1
    sh([sys.executable, "scripts/fleet/deployhold.py", "hold", IP, str(a.hold_min),
        "census_run: the G49 census build of vcrdd.dll, CS:S timedemo + d3dprobe (operator: unattended OK)"], 30)
    summary = {"census_build": want, "tree": str(tree), "t_start": time.strftime("%Y-%m-%d %H:%M:%S")}
    rc_all = 0
    try:
        # the chain's demo must be on the box, and the chain's D3DFastSetup must be gone: the
        # plays are compared with its absent arm, so they must run on the default setup
        if not await css_fab.demo_present(a.demo):
            raise RuntimeError(f"no {a.demo}.dem on the box - css_fs_ab.py records it; not deployed")
        vals = await css_fab.diag_values()
        summary["diag_before"] = vals
        if "D3DFastSetup" in vals:
            raise RuntimeError(f"Diag D3DFastSetup is still {vals['D3DFastSetup']!r} after the chain; not deployed")
        before, data = await box_md5(VCRDD)
        summary["vcrdd_before"] = before
        (out / f"vcrdd_before_{before[:8]}.dll").write_bytes(data)
        if before == want:
            log(f"the census build {want[:8]} is already installed")
        else:
            await cb.text(rf"EXEC cmd /c copy /Y {VCRDD} C:\vcr\htab\vcrdd_{before[:8]}.dll", 60)
            log(f"kept {before[:8]} as C:\\vcr\\htab\\vcrdd_{before[:8]}.dll; installing {want[:8]}")
            rc, dl = sh([sys.executable, "-u", str(kmd / "tools" / "deploy_box.py"), "install", IP,
                         "--log-level", "2", "--evidence", str(out / "deploy")], 1800, cwd=kmd)
            (out / "deploy_install.log").write_text(dl)
            if rc != 0:
                raise RuntimeError(f"deploy_box.py install rc={rc} (deploy_install.log)")
            log(f"settling {a.settle} s")
            time.sleep(a.settle)
            after, _ = await box_md5(VCRDD)
            summary["vcrdd_after"] = after
            if after != want:
                raise RuntimeError(f"installed vcrdd.dll is {after[:8]}, not the census build {want[:8]}")
        info = await cb.text(r"EXEC C:\vcr\vcrctl.exe info", 60)
        (out / "vcrctl_info.txt").write_text(info)
        plays = []
        for i, tag in enumerate(["warm", "t1", "t2"]):
            # the warm-up's two GDI frames at 80 s and about 90 s: the demo renders from about 68 s
            # to 120 s after the launch, so css_td's default 200 s never fires (as in css_fs_ab.py)
            r = await css_td.play(td_args(name=a.demo, tag=f"census_{tag}", out=str(out), shots=(i == 0),
                                          shot_at=80))
            plays.append(r)
            log(f"  play {tag}: {r.get('fps')} fps ok={r.get('ok')}")
        summary["plays"] = plays
        summary["fps_timed"] = [p.get("fps") for p in plays[1:]]
        cs = await fetch_ring(out, "css")
        (out / "census_css.txt").write_text("\n".join(cs) + "\n")
        log(f"  CS:S census: {len(cs)} line(s)")
        # master's d3dprobe_run.py and out/d3dprobe.exe, as css_fs_ab.py uses them (the deployed
        # tree has no d3dprobe.exe); the default render set
        rc, pr = sh([sys.executable, "-u", "voodoo-cleanroom/vcr-kmd/tools/d3dprobe_run.py", IP, "render"], 1800)
        (out / "d3dprobe_render.txt").write_text(pr)
        summary["d3dprobe_rc"] = rc
        dp = await fetch_ring(out, "probe")
        (out / "census_probe.txt").write_text("\n".join(dp) + "\n")
        log(f"  d3dprobe rc={rc}, census: {len(dp)} line(s)")
    except Exception as e:  # noqa: BLE001
        summary["error"] = f"{type(e).__name__}: {e}"
        log(f"!!! stopped: {summary['error']}")
        rc_all = 1
    finally:
        sh([sys.executable, "scripts/fleet/deployhold.py", "release", IP], 30)
        summary["t_end"] = time.strftime("%Y-%m-%d %H:%M:%S")
        (out / "summary.json").write_text(json.dumps(summary, indent=1))
    return rc_all


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", required=True, help="the worktree whose voodoo-cleanroom/vcr-kmd/out holds the census build")
    ap.add_argument("--want", default="", help="md5 prefix the built vcrdd.dll must have")
    ap.add_argument("--out", default=str(HERE / "census"))
    ap.add_argument("--demo", default="fsab_d2b")
    ap.add_argument("--settle", type=int, default=150)
    ap.add_argument("--hold-min", type=int, default=120)
    ap.add_argument("--wait", action="store_true",
                    help="start once css_fs_ab.py and the NV10 S6a step (icdnv10s6a/run_step.sh) have ended")
    sys.exit(asyncio.run(main(ap.parse_args())))
