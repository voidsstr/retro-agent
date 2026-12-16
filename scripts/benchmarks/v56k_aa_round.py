#!/usr/bin/env python3
"""
v56k_aa_round.py - ONE unattended anti-aliasing round on the Voodoo 5 6000.

One AA setting (Glide's SSTH3_SLI_AA_CONFIGURATION, 4 chips: 6 = 2x, 7 = 4x,
8 = 8x) per CLEAN boot, as the first Glide work of that boot:

  1. scripts/fleet/safe-reboot.py (activation check + PXE hold), a completed
     PING, then a settle period;
  2. preflight: no Glide game running, Diag\\SliAALive 0 (a 1 means the last AA
     session never ended - a freeze record, not a state to run on top of),
     Diag\\SliPersistAll 0 (the ~9 s diagnostic enable that garbles the screen);
  3. arm Diag\\SliAA = 1 and READ IT BACK (vcr-kmd refuses every AA request
     while it is 0 - VCR_SLI_EDENIED, reason AA_OFF);
  4. the timed cells, one v56k_bench.py per cell (a warm-up first per title:
     a cold first run reads low), fill before any read-back;
  5. the matched-frame screenshots (v56k_shots.py --no-reboot): the engine's
     own capture at a fixed demo frame, lossless, our ICD - these READ the
     anti-aliased framebuffer back, which is why they come last;
  6. ALWAYS, if the box still answers: Diag\\SliAA = 0 and cfg 5 in both Glide
     keys, each read back, and the kernel's ring saved.

Between steps the agent must answer a PING. A box that stops answering in the
middle of an AA round has frozen: the round stops, says so, and leaves the
recovery to the kernel (SliAALive makes the next boot disarm AA by itself)
and to a person (a frozen .124 needs its power cut).

A cell whose v56k_bench said THE BOARD IS WEDGED (its own board check after a
failed cell; it exits 4) also stops the round, always: every later cell would
launch a Glide title fullscreen on a VSA-100 that will not initialise, and a
wedge one safe-reboot clears can become a frozen box. With
--stop-on-cell-failure ANY failed cell stops it - v56k_bench exited non-zero,
the cell timed out, or it printed no fps (the asm Glide A/B, run_ab.sh). Exit
10, the cell named in round.json's "stopped"; a staged game-local glide3x.dll
may be left beside the game (v56k_bench removes it only when a cell list
finishes).

User authorisation, 2026-12-15: "the aa runs can be unsupervised - you have a
process of restarting the right way before testing so you can do that."

Usage:
    python3 v56k_aa_round.py --host 192.168.1.124 --cfg 7 --outdir <repo dir>
    python3 v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot --outdir ...  # no-AA reference
    python3 v56k_aa_round.py ... --dry-run          # print the plan, touch nothing
"""

import argparse
import asyncio
import json
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection  # noqa: E402

SECRET = "retro-agent-secret"
DIAG = r"SYSTEM\CurrentControlSet\Services\vcrmp\Diag"
GLIDE_SVC_KEY = r"SYSTEM\CurrentControlSet\Services\3dfxvs\Device0\glide"
CLASS_GUID = r"SYSTEM\CurrentControlSet\Control\Class\{4D36E968-E325-11CE-BFC1-08002BE10318}"
VCRCTL = r"C:\vcr\vcrctl.exe"

LABEL = {5: "4chip-noaa", 6: "4chip-2xaa", 7: "4chip-4xaa", 8: "4chip-8xaa"}
AA_CFGS = {6, 7, 8}
# 1 = a malformed 4-chip request that froze the box (2026-09-26); 3 and 4 are
# 2-chip AA shapes never measured in a clean boot. Not for an unattended round.
REFUSED_CFGS = {1, 3, 4}

GLIDE_APPS = ("quake3.exe", "quake2.exe", "hl.exe", "wolfmp.exe", "wolfsp.exe",
              "serioussam.exe", "unrealtournament.exe", "unreal.exe",
              "ioquake3.x86.exe", "glquake.exe", "3dfxctl.exe", "glidelab.exe",
              "d3dprobe.exe", "shock2.exe")

# (name, bench title, WxH, depth, extra v56k_bench args). Cheap, well-trodden
# cells first; the 1600x1200 ones (the most memory per chip under AA) last.
Q3NC = ["--cvar", "r_ext_compressed_textures=0"]    # like-for-like with the published rows
DEFAULT_CELLS = [
    ("q3_warm", "quake3:retrogl", "1024x768", 32, Q3NC),
    ("q3_640x32", "quake3:retrogl", "640x480", 32, Q3NC),
    ("q3_800x32", "quake3:retrogl", "800x600", 32, Q3NC),
    ("q3_1024x16", "quake3:retrogl", "1024x768", 16, Q3NC),
    ("q3_1024x32", "quake3:retrogl", "1024x768", 32, Q3NC),
    ("q3_1280x32", "quake3:retrogl", "1280x1024", 32, Q3NC),
    ("q2_warm", "quake2:retrogl", "1024x768", 16, []),
    ("q2_800x16", "quake2:retrogl", "800x600", 16, []),
    ("q2_1024x16", "quake2:retrogl", "1024x768", 16, []),
    ("q2_1024x32", "quake2:retrogl", "1024x768", 32, []),
    ("q2_1280x32", "quake2:retrogl", "1280x960", 32, []),
    ("ut_warm", "ut99:glide", "1024x768", 16, []),
    ("ut_800x16", "ut99:glide", "800x600", 16, []),
    ("ut_1024x16", "ut99:glide", "1024x768", 16, []),
    ("tse_warm", "serioussam2", "1024x768", 32, []),
    ("tse_1024x32", "serioussam2", "1024x768", 32, []),
    ("tse_1024x16", "serioussam2", "1024x768", 16, []),
    ("cs_warm", "cs16", "1024x768", 32, []),
    ("cs_1024x32", "cs16", "1024x768", 32, []),
    ("rtcw_warm", "rtcw:retrogl", "1024x768", 32, []),
    ("rtcw_1024x32", "rtcw:retrogl", "1024x768", 32, []),
    ("q3_1600x32", "quake3:retrogl", "1600x1200", 32, Q3NC),
    ("q2_1600x16", "quake2:retrogl", "1600x1200", 16, []),
]
DEFAULT_SHOTS = {"games": "quake3,quake2", "res": "640x480,800x600,1024x768", "depth": 32}


def log(m):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {m}", flush=True)


# --------------------------------------------------------------------------- #
# pure helpers (tests/python/test_v56k_aa_round.py)
# --------------------------------------------------------------------------- #

def refuse_cfg(cfg, allow_suspect=False):
    """A reason this cfg must not run unattended, or None."""
    if cfg in REFUSED_CFGS and not allow_suspect:
        return (f"cfg {cfg} is not run unattended: 1 froze the box as a malformed 4-chip "
                f"request (2026-09-26), 3/4 were never measured in a clean boot")
    if cfg not in LABEL and cfg not in REFUSED_CFGS:
        return f"cfg {cfg} is not a 4-chip setting this round knows ({sorted(LABEL)})"
    return None


def bench_argv(cell, cfg, host, outdir, python=sys.executable):
    """The v56k_bench.py command line for one cell."""
    name, title, res, depth, extra = cell
    argv = [python, str(HERE / "v56k_bench.py"), "--host", host,
            "--titles", title, "--resolutions", res, "--depths", str(depth),
            "--configs", str(cfg), "--env", "FX_GLIDE_SWAPINTERVAL=0",
            "--no-resume", *extra, "--outdir", str(Path(outdir) / name)]
    if cfg == 8:
        argv.insert(argv.index("--no-resume"), "--allow-hazards")
    return argv


FPS_RE = re.compile(r"->\s+([0-9.]+)\s+fps")


def load_cells(path):
    """A cell list from JSON: [[name, title, "WxH", depth, [extra v56k_bench args]], ...].
    Every title must get a warm-up before its first real cell (a cold first run
    reads low), so a list whose first cell for a title is not *_warm is refused."""
    cells = [tuple(c[:4]) + (list(c[4]) if len(c) > 4 else [],) for c in json.loads(Path(path).read_text())]
    seen = set()
    for name, title, res, depth, extra in cells:
        if not re.fullmatch(r"\d+x\d+", str(res)) or int(depth) not in (16, 32):
            raise ValueError(f"{name}: bad resolution/depth {res}/{depth}")
        base = title.split(":")[0]
        if base not in seen:
            if not name.endswith("_warm"):
                raise ValueError(f"{name}: the first {title} cell must be a *_warm warm-up")
            seen.add(base)
    return [(n, t, r, int(d), x) for n, t, r, d, x in cells]


def parse_fps(text):
    """The last `-> N fps` line v56k_bench printed, or None."""
    m = FPS_RE.findall(text or "")
    return float(m[-1]) if m else None


# v56k_bench's own board check after a failed cell (it exits 4 after printing it)
WEDGED_TEXT = "THE BOARD IS WEDGED"
CELL_FAILED_RC = 10        # the round stopped after a failed cell (8 and 9 are the AA-filter rounds')


def cell_failure(rc, out, fps):
    """Why a finished cell counts as FAILED, or None. rc: v56k_bench's exit
    status, None when the cell timed out (v56k_bench: 4 = THE BOARD IS WEDGED,
    3 = the agent stopped answering, 5 = an ini knob not put back, 2 = a
    refusal); out: what it printed; fps: parse_fps(out)."""
    if WEDGED_TEXT in (out or ""):
        return f"v56k_bench: {WEDGED_TEXT} (exit {rc})"
    if rc is None:
        return "the cell timed out"
    if rc != 0:
        return f"v56k_bench exit {rc}"
    if fps is None:
        return "no fps"
    return None


def stops_round(why, out, stop_on_cell_failure):
    """A failed cell stops the round: always when the board is wedged, any
    failure with --stop-on-cell-failure."""
    return bool(why) and (stop_on_cell_failure or WEDGED_TEXT in (out or ""))


def diag_values(regread_json):
    """REGREAD output -> {name: data}."""
    try:
        return {v["name"]: v["data"] for v in json.loads(regread_json).get("values", [])}
    except Exception:
        return {}


def as_int(v, default=0):
    try:
        return int(str(v).strip(), 0)
    except Exception:
        return default


def preflight_problems(diag, procs):
    """Why the box is not in a state to start an AA round, as a list."""
    out = []
    running = sorted({p for p in procs if p.lower() in GLIDE_APPS})
    if running:
        out.append(f"Glide/OpenGL program(s) already running: {', '.join(running)}")
    if as_int(diag.get("SliAALive", 0)):
        out.append("Diag\\SliAALive = 1: the last AA session never ended (a freeze record) - "
                   "read vcrphases.py --prev before anything else")
    if as_int(diag.get("SliPersistAll", 0)):
        out.append("Diag\\SliPersistAll = 1 (diagnostic ~9 s enable, garbles the screen) - delete it first")
    return out


# --------------------------------------------------------------------------- #
# box plumbing
# --------------------------------------------------------------------------- #

async def cmd(ip, c, timeout=90, payload=None):
    con = RetroConnection(ip, 9898)
    await con.connect(SECRET, timeout=20.0)
    try:
        st, d = await con.send_command(c, timeout=timeout, binary_payload=payload) if payload is not None \
            else await con.send_command(c, timeout=timeout)
        return st, d
    finally:
        await con.close()


async def text(ip, c, timeout=90):
    st, d = await cmd(ip, c, timeout)
    return d.decode("latin-1", "replace")


async def alive(ip, tries=3):
    for _ in range(tries):
        try:
            if "PONG" in (await text(ip, "PING", 20)).upper():
                return True
        except Exception:
            pass
        await asyncio.sleep(10)
    return False


async def wait_agent(ip, timeout=900):
    """A completed PING, never a bare connect."""
    await asyncio.sleep(25)
    end = time.time() + timeout
    while time.time() < end:
        if await alive(ip, tries=1):
            return True
        await asyncio.sleep(15)
    return False


async def read_diag(ip):
    return diag_values(await text(ip, f"REGREAD HKLM {DIAG}"))


async def set_dword(ip, key, name, value):
    await text(ip, f"REGWRITE HKLM {key} {name} REG_DWORD {value}")
    got = diag_values(await text(ip, f"REGREAD HKLM {key}")).get(name)
    return as_int(got, -1) == value, got


async def set_sz(ip, key, name, value):
    await text(ip, f"REGWRITE HKLM {key} {name} REG_SZ {value}")
    got = diag_values(await text(ip, f"REGREAD HKLM {key}")).get(name)
    return str(got).strip() == str(value), got


async def glide_class_key(ip):
    prof = json.loads(await text(ip, "HWPROFILE", 60))
    inst = "0000"
    for v in prof.get("video_cards", []):
        if v.get("attached_to_desktop"):
            inst = v.get("instance", "0000")
    return rf"{CLASS_GUID}\{inst}\Settings\Glide"


async def procs(ip):
    try:
        return [p["name"] for p in json.loads(await text(ip, "PROCLIST", 60))]
    except Exception:
        return []


async def save_ring(ip, outdir, tag):
    """The kernel's flight-recorder ring, while no title runs."""
    remote = rf"C:\vcr\ring_{tag}.txt"
    try:
        await text(ip, f'EXEC cmd /c {VCRCTL} log > {remote} 2>&1', 120)
        st, d = await cmd(ip, f"DOWNLOAD {remote}", 120)
        if st == 1 and d:
            (Path(outdir) / f"ring_{tag}.txt").write_bytes(d)
            return len(d)
    except Exception as e:
        log(f"  ring not saved: {type(e).__name__}: {e}")
    return 0


# --------------------------------------------------------------------------- #

def reboot(ip):
    r = subprocess.run([sys.executable, str(REPO / "scripts" / "fleet" / "safe-reboot.py"), ip],
                       capture_output=True, text=True, timeout=600)
    return r.returncode == 0, (r.stdout + r.stderr).strip()


async def disarm(ip, class_key, rec):
    ok1, got1 = await set_dword(ip, DIAG, "SliAA", 0)
    ok2, got2 = await set_sz(ip, GLIDE_SVC_KEY, "SSTH3_SLI_AA_CONFIGURATION", 5)
    ok3, got3 = await set_sz(ip, class_key, "SSTH3_SLI_AA_CONFIGURATION", 5)
    rec["disarm"] = {"SliAA": got1, "glide_svc_cfg": got2, "glide_class_cfg": got3,
                     "ok": bool(ok1 and ok2 and ok3)}
    log(f"  disarmed: SliAA={got1} cfg(svc)={got2} cfg(class)={got3}"
        f"{'' if rec['disarm']['ok'] else '  <-- READ-BACK MISMATCH'}")


async def amain(a):
    outdir = Path(a.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    cfg = a.cfg
    cells = load_cells(a.cells_file) if a.cells_file else DEFAULT_CELLS
    if a.only:
        cells = [c for c in cells if c[0] in a.only]
    rec = {"host": a.host, "cfg": cfg, "label": LABEL.get(cfg), "started": datetime.now().isoformat(timespec="seconds"),
           "cells": [], "shots": None, "stopped": None}
    plan = [" ".join(bench_argv(c, cfg, a.host, outdir)[1:]) for c in cells]
    log(f"AA round cfg {cfg} ({LABEL.get(cfg)}) on {a.host}: {len(cells)} timed cell(s), "
        f"shots {DEFAULT_SHOTS if not a.no_shots else 'none'}")
    if a.dry_run:
        for p in plan:
            print("  ", p)
        return 0

    def save_rec():
        rec["updated"] = datetime.now().isoformat(timespec="seconds")
        (outdir / "round.json").write_text(json.dumps(rec, indent=1))

    if not a.no_reboot:
        log("safe-reboot ...")
        ok, out = reboot(a.host)
        rec["reboot"] = out[-2000:]
        if not ok:
            rec["stopped"] = "safe-reboot refused"
            save_rec()
            log("  safe-reboot REFUSED:")
            for line in out.splitlines()[-8:]:
                log(f"    {line}")
            return 2
        if not await wait_agent(a.host):
            rec["stopped"] = "the box did not come back after the reboot"
            save_rec()
            log("  the box did not come back - stopping")
            return 3
        log(f"  agent back; settling {a.settle} s")
        await asyncio.sleep(a.settle)

    class_key = await glide_class_key(a.host)
    diag = await read_diag(a.host)
    rec["diag_before"] = {k: diag.get(k) for k in ("SliAA", "SliAALive", "SliAAAutoOff", "SliPersistAll",
                                                   "SliAAVendorRecipe", "PalGuard", "ClutRead", "D3DSafe", "D3DFeat")}
    probs = preflight_problems(diag, await procs(a.host))
    if probs:
        rec["stopped"] = "preflight: " + "; ".join(probs)
        save_rec()
        for p in probs:
            log(f"  PREFLIGHT: {p}")
        return 4
    log(f"  preflight ok: {rec['diag_before']}")

    try:
        if cfg in AA_CFGS:
            ok, got = await set_dword(a.host, DIAG, "SliAA", 1)
            rec["arm"] = {"SliAA": got, "ok": ok}
            if not ok:
                rec["stopped"] = f"SliAA did not read back 1 (got {got})"
                save_rec()
                log(f"  SliAA did not read back 1 (got {got}) - stopping")
                return 5
            log("  armed: Diag\\SliAA = 1 (read back)")
        save_rec()

        for i, cell in enumerate(cells, 1):
            name = cell[0]
            argv = bench_argv(cell, cfg, a.host, outdir)
            t0 = time.time()
            rc = None
            try:
                r = subprocess.run(argv, capture_output=True, text=True, timeout=a.cell_timeout, cwd=str(REPO))
                out = r.stdout + r.stderr
                rc = r.returncode
            except subprocess.TimeoutExpired as e:
                out = ((e.stdout or b"").decode("latin-1", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")) \
                    + f"\n[v56k_aa_round: cell timed out after {a.cell_timeout} s]"
            (outdir / f"{name}.log").write_text(out)
            fps = parse_fps(out)
            row = {"name": name, "title": cell[1], "res": cell[2], "depth": cell[3], "extra": cell[4],
                   "fps": fps, "seconds": round(time.time() - t0, 1), "bench_rc": rc}
            st = re.findall(r"status[=:]\s*(\S+)", out)
            if fps is None:
                row["note"] = (out.strip().splitlines() or ["(no output)"])[-1][:300]
            rec["cells"].append(row)
            log(f"  [{i}/{len(cells)}] {name:<14} {cell[1]:<15} {cell[2]}x{cell[3]}  "
                f"{f'{fps:.1f} fps' if fps is not None else 'NO RESULT: ' + row.get('note', '')}"
                f"{'' if rc == 0 else '  (timed out)' if rc is None else f'  (v56k_bench exit {rc})'}")
            save_rec()
            if not await alive(a.host):
                rec["stopped"] = f"the agent stopped answering after {name} - the box has probably frozen"
                save_rec()
                log(f"  !!! {rec['stopped']}. A frozen .124 needs its power cut; on return the kernel "
                    f"disarms AA itself (SliAALive). Stopping.")
                return 6
            d = await read_diag(a.host)
            if as_int(d.get("SliAALive", 0)) and not any(p.lower() in GLIDE_APPS for p in await procs(a.host)):
                rec["stopped"] = f"SliAALive still 1 after {name} with no Glide program running - the AA session never ended"
                save_rec()
                log(f"  !!! {rec['stopped']} - stopping before anything else touches the board")
                return 7
            why = cell_failure(rc, out, fps)
            if stops_round(why, out, getattr(a, "stop_on_cell_failure", False)):
                rec["stopped"] = f"{name} failed: {why}"
                save_rec()
                log(f"  !!! {rec['stopped']} - stopping: no further Glide title is launched in this boot "
                    f"({len(cells) - i} cell(s) not run). Safe-reboot the box before anything else; a "
                    f"glide3x.dll this cell staged may still sit beside the game exe.")
                return CELL_FAILED_RC

        if not a.no_shots:
            shot_dir = outdir / "shots"
            argv = [sys.executable, str(HERE / "v56k_shots.py"), "--host", a.host, "--configs", str(cfg),
                    "--games", a.shots_games or DEFAULT_SHOTS["games"], "--res", DEFAULT_SHOTS["res"],
                    "--depth", str(DEFAULT_SHOTS["depth"]), "--no-reboot", "--outdir", str(shot_dir)]
            for e in a.shots_env:
                argv += ["--env", e]
            if a.shots_res:
                argv[argv.index("--res") + 1] = a.shots_res
            log(f"  shots: {' '.join(argv[2:])}")
            try:
                r = subprocess.run(argv, capture_output=True, text=True, timeout=a.cell_timeout * 3, cwd=str(REPO))
                out = r.stdout + r.stderr
            except subprocess.TimeoutExpired as e:
                out = f"[v56k_aa_round: shots timed out]"
            (outdir / "shots.log").write_text(out)
            files = sorted(p.name for p in shot_dir.glob("*.png")) if shot_dir.exists() else []
            rec["shots"] = {"files": files, "tail": out.strip().splitlines()[-4:]}
            log(f"  shots: {len(files)} PNG(s)")
            save_rec()
            if not await alive(a.host):
                rec["stopped"] = "the agent stopped answering after the screenshots - the box has probably frozen"
                save_rec()
                log(f"  !!! {rec['stopped']}. Stopping.")
                return 6
    finally:
        if await alive(a.host, tries=2):
            if cfg in AA_CFGS or rec.get("arm"):
                await disarm(a.host, class_key, rec)
            rec["diag_after"] = {k: v for k, v in (await read_diag(a.host)).items()
                                 if k in ("SliAA", "SliAALive", "SliAAAutoOff", "SliPersistAll")}
            n = await save_ring(a.host, outdir, f"cfg{cfg}")
            log(f"  diag after: {rec['diag_after']}; ring {n} bytes")
        else:
            log("  box not answering - nothing disarmed (the kernel does it at the next boot)")
        rec["finished"] = datetime.now().isoformat(timespec="seconds")
        save_rec()

    log(f"round done -> {outdir}/round.json")
    for row in rec["cells"]:
        log(f"  {row['name']:<14} {row['res']}x{row['depth']:<3} "
            f"{row['fps'] if row['fps'] is not None else '-'}")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", required=True)
    ap.add_argument("--cfg", type=int, required=True, help="6 = 2x, 7 = 4x, 8 = 8x (4 chips); 5 = no-AA reference")
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--no-reboot", action="store_true",
                    help="run in the current boot (only for cfg 5, or a boot already clean for this cfg)")
    ap.add_argument("--settle", type=int, default=150)
    ap.add_argument("--cell-timeout", type=int, default=1500)
    ap.add_argument("--only", default="", help="comma list of cell names")
    ap.add_argument("--cells-file", default=None,
                    help="JSON cell list instead of DEFAULT_CELLS: [[name, title, WxH, depth, [extra args]], ...]")
    ap.add_argument("--shots-games", default=None, help="override the shot games (comma list), e.g. quake2")
    ap.add_argument("--shots-res", default=None, help="override the shot resolutions (comma list)")
    ap.add_argument("--shots-env", action="append", default=[], metavar="K=V",
                    help="extra process environment for the SHOTS only (e.g. RETRO_GLIDE_AA_LFB_READ=1)")
    ap.add_argument("--no-shots", action="store_true")
    ap.add_argument("--stop-on-cell-failure", action="store_true",
                    help="stop the round (exit 10) after ANY failed cell - v56k_bench exited non-zero, "
                         "the cell timed out or printed no fps - not only after THE BOARD IS WEDGED")
    ap.add_argument("--allow-suspect", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    a.only = [x for x in a.only.split(",") if x]
    why = refuse_cfg(a.cfg, a.allow_suspect)
    if why:
        ap.error(why)
    if "/tmp/" in str(Path(a.outdir).resolve()) and not a.dry_run:
        ap.error("REFUSING a results directory under /tmp: reboots are unrecoverable hardware time")
    raise SystemExit(asyncio.run(amain(a)))


if __name__ == "__main__":
    main()
