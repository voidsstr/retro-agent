#!/usr/bin/env python3
"""css_fs_ab.py - Diag\\D3DFastSetup 0x11 against 0, on Counter-Strike: Source's timedemo
(.124, vcr-kmd D3D HAL, clean-room lane), 2026-12-23.

THE QUESTION: does 0x11 (the vertex colour as one packed sARGB write + TMU1 taking W from W0;
the FIFO credit stays OFF) make a bus-bound Direct3D title faster, with the same pictures? It
was pixel-exact on silicon on 2026-12-08 and gave System Shock 2 +1.8 % with 26 % fewer setup
words (evidence/fastsetup_boots) - but SS2 draws ~1,000 triangles a frame and is the chip's.
CS:S draws 13-19 thousand, and its HAL time is ~6.2 us a triangle of register writes
(evidence/perf_1223/css_v5, run 7): the transport is most of that frame. This is the
multi-game check 0x11 waits on before it can be a default.

Boots, each a clean safe-reboot (Diag is read at boot):
  A   D3DFastSetup 0        d3dprobe exactness set; the demo recorded if missing; 1 warm-up + 3 plays
  B   D3DFastSetup 0x11     d3dprobe exactness set; 1 warm-up + 3 plays
  A2  0 again               1 warm-up + 3 plays (drift: A2 against A)
Every boot writes its word as a REG_DWORD and judges the boot by the word `vcrctl info` reads back.
A and A2 are an explicit 0 since 2026-12-23. The run in this folder (2026-12-23 19:23-20:10) left
them ABSENT, which the vcrmp.sys it ran on read as 0 (boot_A and boot_A2: no D3DFastSetup in
diag_before_reboot.json, d3d_fastsetup 0 in vcrctl_info.json). A vcrmp.sys from that day on reads an
absent value as VCR_FS_DEFAULT = 0x11 (include/vcr_ioctl.h): an absent A would run B's word, and
the boot's own check would stop it. An explicit 0 is the same word, the proven transport, on every
build.
After each boot's plays, with hl2.exe gone, the flight recorder is read (prof lines: HAL time per
frame, FIFO room, status reads; 513 what 35: setup words per triangle).
The value is written with REGWRITE and read back; it is removed with `reg delete /v` (never
REGDELETE on Services\\vcrmp\\Diag: that erases every Diag switch) and read back absent. Whatever
happens, the finally removes it, so the box's next boot runs its miniport's own default (0 before
2026-12-23, 0x11 from then on) rather than the last boot's word; the deploy hold is released.

    css_fs_ab.py --out <folder> [--wait-queue]   (--wait-queue: after icd0106pgo/run_step.sh)

--out defaults to this folder, whose summary.json, boot_* and chain.log are the 2026-12-23 run
(census_run.py reads that summary.json for its arms): give a re-run a folder of its own.
"""
import argparse
import asyncio
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "css_v5"))
import css_bots as cb  # noqa: E402
import css_td  # noqa: E402

IP = cb.HOST
DIAG = r"SYSTEM\CurrentControlSet\Services\vcrmp\Diag"
VCRCTL = r"C:\vcr\vcrctl.exe"
PROBE_TESTS = "iterexact,texpersp,tex2persp,tex2persp_fogv"
# explicit words only (the docstring): an absent value is whatever the installed miniport defaults to
BOOTS = [("A", 0), ("B", 0x11), ("A2", 0)]
# anchored: the tool shell that started the queue runner has this path in its own command text and
# lives as long as the runner (which idles for up to 3 h after the step)
PGO_STEP = r"^bash voodoo-cleanroom/vcr-kmd/evidence/perf_1221/\.\./perf_1223/icd0106pgo/run_step\.sh"


def log(msg):
    print(time.strftime("%H:%M:%S ") + msg, flush=True)


def sh(args, timeout, out=None):
    p = subprocess.run(args, capture_output=True, text=True, timeout=timeout, cwd=REPO)
    txt = p.stdout + p.stderr
    if out:
        Path(out).write_text(txt)
    return p.returncode, txt


async def diag_values():
    j = json.loads(await cb.text(f"REGREAD HKLM {DIAG}", 30))
    return {v.get("name"): v.get("data") for v in j.get("values", [])}


async def set_fastsetup(word):
    if word is None:
        if "D3DFastSetup" in await diag_values():
            r = await cb.text(f'EXEC reg delete "HKLM\\{DIAG}" /v D3DFastSetup /f', 30)
            log(f"  reg delete: {r.strip()[:80]}")
    else:
        r = await cb.text(f"REGWRITE HKLM {DIAG} D3DFastSetup REG_DWORD {word}", 30)
        log(f"  REGWRITE: {r.strip()[:60]}")
    vals = await diag_values()
    got = vals.get("D3DFastSetup")
    # `int(got or -1)` read a REG_DWORD 0 back as -1: harmless while every word written was 0x11,
    # a false refusal of every explicit 0 since boots A and A2 write one
    if (word is None and got is not None) or (word is not None and (got is None or int(got) != word)):
        raise RuntimeError(f"D3DFastSetup reads back {got!r}, wanted {word!r}")
    return vals


async def vcrctl_info():
    st, d = await cb.call(f"EXEC {VCRCTL} info", 60)
    t = d.decode("latin1", "replace")
    try:
        return json.loads(t[t.index("{"):t.rindex("}") + 1])
    except ValueError:
        return {"raw": t[:300]}


async def demo_present(name):
    try:
        ents = json.loads(await cb.text(rf"DIRLIST {cb.TREE}\cstrike", 60))
    except ValueError:
        return False
    return any((e.get("name") or "").lower() == f"{name}.dem" for e in ents)


async def fetch_ring(tag, out):
    await cb.call(rf"EXECW 300 cmd /c {VCRCTL} log 0 > C:\vcr\ring_fsab_{tag}.tsv", 320)
    st, d = await cb.call(rf"DOWNLOAD C:\vcr\ring_fsab_{tag}.tsv", 200)
    (out / f"ring_{tag}.tsv").write_bytes(d)
    rc, txt = sh([sys.executable, "voodoo-cleanroom/vcr-kmd/tools/vcrlog.py", "decode",
                  str(out / f"ring_{tag}.tsv")], 120, out / f"ring_{tag}.txt")
    keep = [l for l in txt.splitlines() if any(k in l for k in (
        "prof ", "setup words", "D3DFastSetup", "surface handle table", "local gone", "texture refusals"))]
    (out / f"prof_{tag}.txt").write_text("\n".join(keep) + "\n")
    return len(keep)


def td_args(**kw):
    a = css_td.parser().parse_args(["play", "--out", "x"])
    for k, v in kw.items():
        setattr(a, k, v)
    return a


async def boot(tag, word, out, a, summary):
    bout = out / f"boot_{tag}"
    bout.mkdir(parents=True, exist_ok=True)
    if word is None:
        # what an absent value latches is the miniport's choice (0 before 2026-12-23, 0x11 after):
        # there is no word to judge the boot by
        raise RuntimeError(f"boot {tag} has no D3DFastSetup word: give every boot an explicit one")
    log(f"== boot {tag}: D3DFastSetup {hex(word)}")
    vals = await set_fastsetup(word)
    (bout / "diag_before_reboot.json").write_text(json.dumps(vals, indent=1))
    rc, txt = sh([sys.executable, "scripts/fleet/safe-reboot.py", IP], 1200, bout / "safe_reboot.txt")
    log(f"  safe-reboot rc={rc}: {' | '.join(txt.strip().splitlines()[-2:])[:160]}")
    if rc != 0:
        raise RuntimeError(f"safe-reboot rc={rc}")
    await asyncio.sleep(a.settle)
    info = await vcrctl_info()
    (bout / "vcrctl_info.json").write_text(json.dumps(info, indent=1))
    want = word
    if info.get("d3d_fastsetup") != want:
        raise RuntimeError(f"vcrctl info d3d_fastsetup={info.get('d3d_fastsetup')!r}, wanted {want}")
    b = {"tag": tag, "fastsetup": want, "plays": []}
    if tag != "A2":
        rc, txt = sh([sys.executable, "voodoo-cleanroom/vcr-kmd/tools/d3dprobe_run.py", IP, "render",
                      "--tests", PROBE_TESTS], 900, bout / "d3dprobe_exact.txt")
        b["probe_rc"] = rc
        log(f"  d3dprobe {PROBE_TESTS}: rc={rc}")
    if tag == "A" and not await demo_present(a.demo):
        r = await css_td.record(td_args(mode="record", name=a.demo, out=str(bout), secs=a.secs, load=180))
        b["record"] = {"ok": r.get("ok"), "demo": r.get("demo")}
        if not r.get("ok"):
            raise RuntimeError("the demo was not recorded")
    for i in range(a.plays + 1):
        ptag = f"{tag}_{'warm' if i == 0 else i}"
        r = await css_td.play(td_args(name=a.demo, tag=ptag, out=str(bout), shots=(i == 0)))
        b["plays"].append({k: r.get(k) for k in ("tag", "ok", "fps", "frames", "seconds", "variability",
                                                  "exited_after_s", "bound_hit", "stopped")})
        if not r.get("ok"):
            raise RuntimeError(f"play {ptag} failed: {b['plays'][-1]}")
        await asyncio.sleep(20)
    b["prof_lines"] = await fetch_ring(tag, bout)
    fps = sorted(p["fps"] for p in b["plays"][1:])
    b["fps_measured"] = fps
    b["fps_median"] = fps[len(fps) // 2]
    summary["boots"].append(b)
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    log(f"  boot {tag}: measured fps {fps} (median {b['fps_median']})")


async def main(a):
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    if a.wait_queue:
        # the PGO step itself, not the queue runner: after it the runner idles for up to 3 h on
        # deploy0104, which is held (not READY) and touches no box
        while subprocess.run(["pgrep", "-f", PGO_STEP], capture_output=True).returncode == 0:
            time.sleep(60)
        log("the PGO step has ended")
        time.sleep(120)
    rc, txt = sh([sys.executable, "scripts/fleet/deployhold.py", "show"], 30)
    if IP in txt and "css_fs_ab" not in txt:
        log(f"box held by another job - not run: {txt.strip()[:200]}")
        return 1
    sh([sys.executable, "scripts/fleet/deployhold.py", "hold", IP, str(a.hold_min),
        "css_fs_ab: D3DFastSetup 0x11 A/B on the CS:S timedemo (operator: unattended OK)"], 30)
    summary = {"question": "D3DFastSetup 0x11 vs 0 on CS:S de_dust2 timedemo, 800x600x32@120",
               "t_start": time.strftime("%Y-%m-%d %H:%M:%S"), "boots": []}
    rc_all = 0
    try:
        for tag, word in BOOTS:
            await boot(tag, word, out, a, summary)
    except Exception as e:  # noqa: BLE001
        summary["error"] = f"{type(e).__name__}: {e}"
        log(f"!!! stopped: {summary['error']}")
        rc_all = 1
    finally:
        # the box may be rebooting or wedged right now: keep trying for 20 minutes, because a word left
        # behind pins every later boot of .124 to it - a 0x11 arming the transport on a vcrmp.sys before
        # 2026-12-23, a 0 turning its 0x11 default off on one from then on. Removed, the next boot runs
        # the installed miniport's own default
        for attempt in range(1, 21):
            try:
                vals = await set_fastsetup(None)
                summary["diag_after"] = vals
                log(f"  D3DFastSetup absent (the next boot runs the miniport's default; try {attempt})")
                summary.pop("diag_after_error", None)
                break
            except Exception as e:  # noqa: BLE001
                summary["diag_after_error"] = f"{type(e).__name__}: {e}"
                log(f"!!! could not clear D3DFastSetup (try {attempt} of 20): {e}")
                time.sleep(60)
        if "diag_after_error" in summary:
            log("!!! D3DFastSetup may STILL BE SET on .124 - remove it by hand: "
                'EXEC reg delete "HKLM\\' + DIAG + '" /v D3DFastSetup /f, then read it back')
            rc_all = 1
        sh([sys.executable, "scripts/fleet/deployhold.py", "release", IP], 30)
        summary["t_end"] = time.strftime("%Y-%m-%d %H:%M:%S")
        (out / "summary.json").write_text(json.dumps(summary, indent=1))
    for b in summary["boots"]:
        log(f"boot {b['tag']} (0x{b['fastsetup']:x}): {b['fps_measured']} median {b['fps_median']}")
    return rc_all


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(HERE))
    ap.add_argument("--demo", default="fsab_d2b")
    ap.add_argument("--secs", type=int, default=75)
    ap.add_argument("--plays", type=int, default=3)
    ap.add_argument("--settle", type=int, default=150, help="seconds after the box is back")
    ap.add_argument("--hold-min", type=int, default=200)
    ap.add_argument("--wait-queue", action="store_true", help="start once the icd0106pgo step (run_step.sh) has ended")
    sys.exit(asyncio.run(main(ap.parse_args())))
