#!/usr/bin/env python3
"""census_run.py - read the G49 census on silicon: Counter-Strike: Source's timedemo and d3dprobe's
default set through a vcrdd.dll that carries the census (clean-room lane, vcr-kmd D3D HAL, .124).

The census (d3d-plan G49 section 4.6, 513 what 45-50) is log-only: it counts what each context drew per
primitive family, and runs the part A / part B strip planner in shadow mode - what the chip WOULD receive
if strips, fans and edge-sharing list triangles were sent as one-vertex continuations - with no change to
what the chip receives. This script:

  1. waits for css_fs_ab.py and the NV10 S6a step to end, and then for nobody to be using .124
     (--wait); reads the A/B chain's arms from its summary.json (the D3DFastSetup word each boot
     latched, and its median fps); refuses if a person or another job is using .124 - scripts/fleet/boxbusy.py says busy
     (1) or cannot ask (2): unsure = busy - or another job holds it; and holds it itself. (2026-12-23:
     this run, queued behind the S6a step, was stopped by hand at 20:31 because a person was playing
     at the box - it deploys a display driver and safe-reboots .124, and nothing had asked.)
     And it LOOKS AGAIN - one boxbusy.py look - right before each thing it starts on the box: the
     deploy (DRVUPDATE + a safe-reboot), each of the three plays, d3dprobe. Not free = stopped there,
     nothing more done on the box, the hold released (a person who sits down during the run is never
     rebooted under, and never has `exit` typed into their CS:S - css_td.py also refuses to launch
     over an hl2.exe that is already running, and closes only the one it started).
  2. keeps the box's current vcrdd.dll and vcrmp.sys on the box (C:\\vcr\\htab\\vcrdd_<md5>.dll,
     C:\\vcr\\htab\\vcrmp_<md5>.sys) and on the host;
  3. installs the census build with its tree's own tools/deploy_box.py (DRVUPDATE + safe-reboot.py):
     the tree's vcrmp.sys along with its vcrdd.dll;
  4. checks the installed DLL's and miniport's md5 are the tree's;
  5. reads the D3DFastSetup word the miniport latched (vcrctl info d3d_fastsetup) and picks the chain's
     arm that ran the same word - 0: A and A2, 0x11: B - and refuses, before any play, a word no arm ran;
  6. plays the recorded CS:S timedemo (css_td.py play) once to warm up and twice timed;
  7. reads the flight recorder (vcrctl log 0, after the game is gone) and pulls the census lines;
  8. runs d3dprobe's default render set (d3dprobe_run.py render) and reads the recorder again;
  9. writes census.txt, summary.json; releases the hold.

It does NOT roll back. The census itself changes no register write, but deploy_box.py installs the
tree's vcrmp.sys too, and a vcrmp.sys from 2026-12-23 on reads an ABSENT Diag\\D3DFastSetup as
VCR_FS_DEFAULT = 0x11 (include/vcr_ioctl.h) where every earlier build read 0. Deployed from such a
tree, the box's default Direct3D register stream changes with the census (packed colour, TMU1's W
from W0: 5.2 % on this timedemo by itself). So the plays are compared with the chain's arm that
latched the same word (step 5), never with arm A by default, and summary.json records the word, the
arm and both drivers' md5 before and after. The census pair stays installed if its timed plays match
that arm (compare in the README). The rollback is the kept pair: deploy_box.py from the tree that
built the box's previous pair (vcrdd_before and vcrmp_before name it), or the copies on the box;
D3DFastSetup = REG_DWORD 0 turns the new default off by itself (Diag is read at boot).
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
import css_fs_ab as css_fab  # noqa: E402  (diag_values, demo_present, vcrctl_info: the chain's own readers)

IP = "192.168.1.124"
BOXBUSY = "scripts/fleet/boxbusy.py"   # is a person (or another job) using the box? 0 idle, 1 busy, 2 no answer
BUSY_WHY = {1: "a person or another job is using .124 (boxbusy.py: busy - or, with --wait, never idle in time)",
            2: ".124 could not be asked whether anyone is using it (boxbusy.py: no answer)"}
CHAIN = r"^python3 -u voodoo-cleanroom/vcr-kmd/evidence/perf_1223/css_fs/css_fs_ab\.py"
S6A = r"^bash voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icdnv10s6a/run_step\.sh"   # DOOM 3 NV10, S4
RESP_ERROR = 0xFF           # client/retro_protocol.py: 0x00 text, 0x01 binary, 0xFF error
VCRDD = r"C:\WINDOWS\system32\vcrdd.dll"
VCRMP = r"C:\WINDOWS\system32\drivers\vcrmp.sys"   # where DRVUPDATE puts the miniport (v56k_bench reads it there)
CHAIN_SUMMARY = HERE / "summary.json"              # css_fs_ab.py's record of the A/B chain
CENSUS_WHATS = {2, 35, 45, 46, 47, 48, 49, 50}   # ctx gone, the payload line, the census


def log(m):
    print(time.strftime("%H:%M:%S"), m, flush=True)


def sh(cmd, timeout, cwd=None):
    r = subprocess.run(cmd, cwd=cwd or REPO, capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def jobs_running():
    """css_fs_ab.py or the NV10 S6a step still runs on this host (anchored: a pattern never matches its
    own pgrep)."""
    return any(subprocess.run(["pgrep", "-f", pat], capture_output=True).returncode == 0
               for pat in (CHAIN, S6A))


def box_free(wait_s=0, every_s=180):
    """boxbusy.py on .124: one look, or (wait_s > 0) up to wait_s s for two idle looks in a row, every_s
    s apart. Its lines go straight to this run's log. 0 = nobody is using the box; anything else - 1
    busy (or never idle in time), 2 no answer, a usage error, no verdict here - is not free."""
    cmd = [sys.executable, BOXBUSY, IP]
    if wait_s:
        cmd += ["--wait", str(wait_s), "--every", str(every_s)]
    try:
        return subprocess.run(cmd, cwd=REPO, timeout=wait_s + 600).returncode
    except subprocess.TimeoutExpired:
        log(f"!!! boxbusy.py gave no verdict within {wait_s + 600} s")
        return 2


def still_free(before):
    """one boxbusy.py look right before the run starts something on the box (the deploy, a play,
    d3dprobe): the first look was minutes - or a deploy and a reboot - ago. Not free = RuntimeError,
    so main's finally releases the hold and nothing more is done on the box."""
    busy = box_free()
    if busy != 0:
        raise RuntimeError(f"before {before}: {BUSY_WHY.get(busy, f'boxbusy.py exit {busy}: not known to be free')}"
                           f" - stopped, nothing more done on the box")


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


def chain_arms(path=None):
    """the A/B chain's boots by the word they ran: {word: {tag: median fps}}. Each boot's "fastsetup"
    in css_fs_ab.py's summary.json is the word `vcrctl info` read back on that boot (the chain stops a
    boot whose word is not the one it wrote), so it is what the miniport latched - 2026-12-23:
    {0: {A, A2}, 0x11: {B}}"""
    arms = {}
    for b in json.loads(Path(path or CHAIN_SUMMARY).read_text()).get("boots", []):
        if isinstance(b.get("fastsetup"), int) and b.get("tag"):
            arms.setdefault(b["fastsetup"], {})[b["tag"]] = b.get("fps_median")
    return arms


def arm_for(word, arms):
    """the chain's arm(s) to compare plays that ran `word` with, or None: an unread word (None, no
    vcrctl info) and a word no arm ran have nothing to be compared with"""
    return arms.get(word) if isinstance(word, int) and not isinstance(word, bool) else None


def arms_text(arms):
    return ", ".join("0x%x: %s" % (w, "/".join(t)) for w, t in sorted(arms.items())) or "none"


def load_arms():
    """(arms, None), or (None, why) when the A/B chain's summary cannot give the plays anything to be
    compared with: a host-only refusal, made before .124 is asked anything"""
    try:
        arms = chain_arms()
    except (OSError, ValueError, TypeError, AttributeError) as e:
        return None, (f"!!! the A/B chain's {CHAIN_SUMMARY} cannot be read ({type(e).__name__}: {e}): "
                      "nothing to compare the plays with - not run, nothing changed")
    if not arms:
        return None, (f"!!! the A/B chain's {CHAIN_SUMMARY} has no finished boot: nothing to compare the plays "
                      "with - not run, nothing changed")
    return arms, None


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
    # deploy_box.py installs the tree's miniport with its DLL: a vcrmp.sys from 2026-12-23 on reads an
    # absent D3DFastSetup as 0x11 (VCR_FS_DEFAULT), an older one as 0 - the plays' word is the miniport's
    want_mp = hashlib.md5((kmd / "out" / "vcrmp.sys").read_bytes()).hexdigest()
    if a.want and not want.startswith(a.want):
        log(f"!!! {built} is {want[:8]}, not {a.want}")
        return 2
    if a.wait:
        while True:
            while jobs_running():
                time.sleep(60)
            log("css_fs_ab.py and the S6a step have ended")
            time.sleep(60)
            # read after the wait (the chain writes its summary as it goes) and before .124 is asked:
            # a host-only refusal never touches the box
            arms, why = load_arms()
            if why:
                log(why)
                return 2
            log(f"waiting up to {a.idle_wait} s for nobody to be using .124 (boxbusy.py: two idle looks in a "
                f"row, {a.idle_every} s apart)")
            busy = box_free(a.idle_wait, a.idle_every)
            if busy != 0 or not jobs_running():
                break
            log("a job started while .124 was watched - waiting for it to end again")
    else:
        arms, why = load_arms()
        if why:
            log(why)
            return 2
        busy = box_free()
    if busy != 0:
        log(f"!!! {BUSY_WHY.get(busy, f'boxbusy.py exit {busy}: not known to be free')} - not run: no hold "
            f"taken, nothing deployed")
        return 1
    rc, txt = sh([sys.executable, "scripts/fleet/deployhold.py", "show"], 30)
    if IP in txt and "census_run" not in txt:
        log(f"box held by another job - not run: {txt.strip()[:200]}")
        return 1
    sh([sys.executable, "scripts/fleet/deployhold.py", "hold", IP, str(a.hold_min),
        "census_run: the G49 census build of vcrdd.dll, CS:S timedemo + d3dprobe (operator: unattended OK)"], 30)
    summary = {"census_build": want, "vcrmp_tree": want_mp, "tree": str(tree),
               "chain_arms": {f"0x{w:x}": t for w, t in sorted(arms.items())},
               "t_start": time.strftime("%Y-%m-%d %H:%M:%S")}
    rc_all = 0
    try:
        # the chain's demo must be on the box, and the chain's D3DFastSetup must be gone: a value left
        # behind would pin the plays to the chain's last arm and says the chain did not end clean. With
        # it absent the word is the installed miniport's default - 0 before 2026-12-23, VCR_FS_DEFAULT
        # 0x11 from then on - read back after the deploy and matched with the chain's arm that ran it
        if not await css_fab.demo_present(a.demo):
            raise RuntimeError(f"no {a.demo}.dem on the box - css_fs_ab.py records it; not deployed")
        vals = await css_fab.diag_values()
        summary["diag_before"] = vals
        if "D3DFastSetup" in vals:
            raise RuntimeError(f"Diag D3DFastSetup is still {vals['D3DFastSetup']!r} after the chain; not deployed")
        before, data = await box_md5(VCRDD)
        summary["vcrdd_before"] = before
        (out / f"vcrdd_before_{before[:8]}.dll").write_bytes(data)
        mp_before, mp_data = await box_md5(VCRMP)
        summary["vcrmp_before"] = mp_before
        (out / f"vcrmp_before_{mp_before[:8]}.sys").write_bytes(mp_data)
        if before == want:
            log(f"the census build {want[:8]} is already installed (vcrmp.sys {mp_before[:8]}): not deployed")
            summary["vcrdd_after"], summary["vcrmp_after"] = before, mp_before
        else:
            still_free("the deploy (deploy_box.py install: DRVUPDATE + safe-reboot)")
            await cb.text(rf"EXEC cmd /c copy /Y {VCRDD} C:\vcr\htab\vcrdd_{before[:8]}.dll", 60)
            await cb.text(rf"EXEC cmd /c copy /Y {VCRMP} C:\vcr\htab\vcrmp_{mp_before[:8]}.sys", 60)
            log(f"kept {before[:8]} as C:\\vcr\\htab\\vcrdd_{before[:8]}.dll and vcrmp.sys {mp_before[:8]} "
                f"as C:\\vcr\\htab\\vcrmp_{mp_before[:8]}.sys; installing {want[:8]} with vcrmp.sys {want_mp[:8]}")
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
            mp_after, _ = await box_md5(VCRMP)
            summary["vcrmp_after"] = mp_after
            if mp_after != want_mp:
                raise RuntimeError(f"installed vcrmp.sys is {mp_after[:8]}, not the tree's {want_mp[:8]}")
        info = await css_fab.vcrctl_info()
        (out / "vcrctl_info.json").write_text(json.dumps(info, indent=1))
        word = info.get("d3d_fastsetup")
        summary["d3d_fastsetup"] = word
        ref = arm_for(word, arms)
        if not ref:
            raise RuntimeError(
                f"the miniport latched D3DFastSetup {word!r}, a word no arm of the A/B chain ran "
                f"({arms_text(arms)}): nothing to compare the plays with - not played. The census pair "
                f"is installed if it was deployed (vcrdd_before / vcrmp_before name the previous pair)")
        summary["compare_with"] = {"word": f"0x{word:x}", "arms": ref}
        log(f"D3DFastSetup latched 0x{word:x} (vcrmp.sys {summary['vcrmp_after'][:8]}): the plays compare "
            f"with the chain's arm {' / '.join(f'{t} {m} fps' for t, m in ref.items())}")
        plays = []
        for i, tag in enumerate(["warm", "t1", "t2"]):
            still_free(f"play {tag}")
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
        still_free("d3dprobe_run.py render")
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
                    help="start once css_fs_ab.py and the NV10 S6a step (icdnv10s6a/run_step.sh) have ended "
                         "and nobody is using .124 (boxbusy.py --wait)")
    ap.add_argument("--idle-wait", type=int, default=43200,
                    help="with --wait: how long to wait for .124 to be idle, in s (then: not run)")
    ap.add_argument("--idle-every", type=int, default=180, help="with --wait: seconds between boxbusy.py's looks")
    sys.exit(asyncio.run(main(ap.parse_args())))
