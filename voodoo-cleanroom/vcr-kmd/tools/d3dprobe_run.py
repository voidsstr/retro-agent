#!/usr/bin/env python3
"""d3dprobe_run.py - run d3dprobe.exe (tools/d3dprobe.c) on a box or a test bed.

    d3dprobe_run.py 127.0.0.1 --port 19920 caps
    d3dprobe_run.py 127.0.0.1 --port 19920 render [--full --res 800x600 --bpp 16]
    d3dprobe_run.py 127.0.0.1 --port 19920 render --zfmt d24s8     (a device the HAL must refuse)
    d3dprobe_run.py 192.168.1.124 render --full --res 640x480 --bpp 32 --noz
                                        (no depth buffer: the colour path alone)
    d3dprobe_run.py 192.168.1.124 perf --full --res 800x600 --frames 300
    d3dprobe_run.py 192.168.1.124 perf --full --novsync --res 1280x1024 --fill 8 --tex 1 --zt
                                        (fill rate: 8 full-screen layers a frame)

Uploads out/d3dprobe.exe to C:\\vcr\\d3dprobe\\, runs it through `start /wait`
(a normal desktop window - a device needs one) under EXECW, and prints the
RESULT json from the flushed log. Exit 1 when a check failed or no RESULT -
and, with an explicit --tests list, when any of them was SKIPPED (a check
that was asked for and did not run is not a pass).

`render` and `perf` with --full create a fullscreen device at --res x --bpp
with the default refresh - the driver / XP picks the rate - so before
anything is uploaded the mode is checked on the host against the monitor's
EDID ranges at the HIGHEST refresh the driver lists there (mode_sweep.py's
gate: `vcrctl info` and `vcrctl modes`; under another driver --monitor-info,
used once the box's registry says that monitor is the one on it, or with
--i-have-checked-the-monitor when it cannot say). The EXECW adds the pace
gate's worst case for the two switches (a busy switch lock, then the floor)
to --timeout, and a budget past the agent's clamp is refused.

--pace MS (milliseconds, the unit d3dprobe.exe takes) raises d3dprobe's floor
between its switches (vcr_pace.h's 3 s at least) and the EXECW budgets it; more than
VCR_PACE_MAX_MS (30 s) is refused before anything connects. Only when it is
given does the lab's command line carry it - every other caller's is today's
(residue_ab.py gives its 5 s as 5000: every mode switch of the residue A/B is paced
alike).

On vcr-kmd every RESULT carries "cmdfifo" (d3dprobe's read of Glide's command
FIFOs before the device and after its release, G01). A run whose FIFO was ON
before and is still on after - the stale command FIFO guard did not clear it,
or is not armed - is reported as `STALE COMMAND FIFO (G01) - not a HAL result`
and fails: while that FIFO is on every Direct3D triangle is dropped and clears
still draw, so its checks measure the FIFO, not the HAL (9/40 on .124,
2026-11-12). "after" is null when it was not read - a device whose release the
pace gate refused is held to the exit and never read under - and a FIFO on
before such a run is reported the same way ("not read after it"). A RESULT
without "cmdfifo" (another driver) is judged as before.

A run that does not end civilly - the EXECW's timeout marker in the reply, no
reply at all, or no RESULT line (a crash skips the lab's exit hold) - is
cleaned up before this returns, and fails: PROCLIST, a d3dprobe.exe that was
not running before this launch killed BY PID through `vcrctl pace-kill`
(paced, the revert stamped), confirmed gone, and the pace. A lab that lost
the focus ("focus_lost") or found the switch lock busy ('pace lock busy')
fails too.
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
KMD = HERE.parent
sys.path.insert(0, str(KMD.parents[1]))
sys.path.insert(0, str(HERE))
from client.retro_protocol import RetroConnection  # noqa: E402
import mode_sweep as ms  # noqa: E402  (the cleanup every tool that launches a lab shares)

DIR = r"C:\vcr\d3dprobe"


async def call(a, cmd, payload=None, timeout=60):
    c = RetroConnection(a.host, a.port)
    await c.connect("retro-agent-secret", timeout=20)
    try:
        if payload is not None:
            st, d = await c.send_command(cmd, binary_payload=payload, timeout=timeout)
        else:
            st, d = await c.send_command(cmd, timeout=timeout)
        return d
    finally:
        await c.close()


async def call_st(a, cmd, timeout=60):
    """(status, text) on a fresh connection - mode_sweep.reap()'s call."""
    c = RetroConnection(a.host, a.port)
    await c.connect("retro-agent-secret", timeout=20)
    try:
        st, d = await c.send_command(cmd, timeout=timeout)
        return st, d.decode("latin1", "replace")
    finally:
        await c.close()


def refused(a, why):
    """A run that may not start: the banner, and a RESULT-shaped line the
    battery records (rc 2 - nothing was uploaded or switched)."""
    ms.refuse(why)
    print(json.dumps({"mode": a.mode, "error": f"REFUSED: {why}", "refused": True}))
    return 2


def lab_pace_s(a):
    """The pace d3dprobe's switches wait when --pace MS is given, in s: never
    below vcr_pace.h's floor (the lab would not go below it either) - else
    None, and the lab keeps its own floor."""
    pace = getattr(a, "pace", None)
    return None if pace is None else max(pace / 1000.0, ms.PACE_FLOOR_S)


def lab_args(a, log):
    """d3dprobe's command line: exactly today's unless --zfmt, --noz or
    --pace is asked for."""
    args = f"{a.mode} --res {a.res} --bpp {a.bpp} --frames {a.frames} --log {log}"
    if a.full:
        args += " --full"
    if a.novsync:
        args += " --novsync"
    if a.tests:
        args += f" --tests {a.tests}"
    if getattr(a, "zfmt", None):
        args += f" --zfmt {a.zfmt}"
    if getattr(a, "noz", False):
        args += " --noz"
    pace = lab_pace_s(a)
    if pace is not None:
        args += f" --pace {int(round(pace * 1000))}"   # d3dprobe.exe: decimal ms
    fill = getattr(a, "fill", None)
    if fill is not None:
        # perf --fill: the fill-rate mode (L full-screen quads a frame)
        args += f" --fill {fill} --tex {getattr(a, 'tex', 1)}"
        if getattr(a, "minify", 1) != 1:
            args += f" --minify {a.minify}"
        for flag in ("zt", "blend", "point"):
            if getattr(a, flag, False):
                args += f" --{flag}"
    return args


def exec_budget(a, full):
    """The EXECW: --timeout of work plus the pace gate's worst case for the
    two switches a --full device makes, at the --pace given (if any)."""
    return ms.execw_budget(2 if full else 0, a.timeout, lab_pace_s(a) or ms.PACE_FLOOR_S)


def arg_refusal(a):
    """None, or why this combination is refused before anything connects:
    d3dprobe refuses --zfmt with --noz itself, but only after the upload and
    with the run already counted - and caps makes no device at all. A
    --pace past VCR_PACE_MAX_MS: d3dprobe.exe would refuse it too, but after
    the upload."""
    if getattr(a, "noz", False) and getattr(a, "zfmt", None):
        return (f"--noz with --zfmt {a.zfmt}: --noz asks for NO depth buffer and --zfmt for "
                "one of a given format - pick one")
    if getattr(a, "noz", False) and a.mode == "caps":
        return "--noz with caps: caps creates no device, so there is no depth buffer to leave out"
    fill = getattr(a, "fill", None)
    fill_opts = [f"--{n}" for n in ("zt", "blend", "point") if getattr(a, n, False)]
    if getattr(a, "tex", 1) != 1:
        fill_opts.append("--tex")
    if getattr(a, "minify", 1) != 1:
        fill_opts.append("--minify")
    if fill is None and fill_opts:
        return f"{' '.join(fill_opts)} without --fill: they shape the fill-rate mode only"
    if fill is not None:
        if a.mode != "perf":
            return f"--fill with {a.mode}: the fill-rate mode is a perf mode"
        if not 0 <= fill <= 64:
            return f"--fill {fill}: 0-64 layers a frame"
        if getattr(a, "tex", 1) not in (0, 1, 2):
            return f"--tex {a.tex}: 0, 1 or 2 texture stages"
        if not 1 <= getattr(a, "minify", 1) <= 16:
            return f"--minify {a.minify}: 1-16 texels a pixel"
        if getattr(a, "zt", False) and getattr(a, "noz", False):
            return "--zt with --noz: a Z test needs the depth buffer --noz leaves out"
    pace = getattr(a, "pace", None)
    if pace is not None and not 0 <= pace <= ms.PACE_MAX_S * 1000:     # NaN too
        return (f"--pace {pace:g} REFUSED: decimal milliseconds, 0 to "
                f"{ms.PACE_MAX_S * 1000:g} (VCR_PACE_MAX_MS; d3dprobe.exe refuses anything else)")
    return None


async def main_async(a):
    box = lambda cmd, t: call_st(a, cmd, t)  # noqa: E731
    why = arg_refusal(a)
    if why:
        return refused(a, why)
    # caps creates no device; render / perf go fullscreen only with --full
    full = bool(a.full) and a.mode != "caps"
    budget = exec_budget(a, full)
    why = ms.budget_refusal(budget, f"d3dprobe {a.mode} with --timeout {a.timeout}")
    if why:
        return refused(a, why)
    if getattr(a, "test_bed", False) and not ms.is_loopback(a.host):
        return refused(a, f"--test-bed is for the VM test bed behind a loopback port; {a.host} "
                          "is a real box with a real monitor")
    if full and getattr(a, "test_bed", False):
        # the QEMU bed's Bochs VGA has no EDID (mon_src 0) and no tube to
        # protect; it is still paced by vcr_pace.h on the box
        print("plan: test bed - no monitor gate (loopback only)", flush=True)
    elif full:
        try:
            w, h = (int(v) for v in a.res.lower().split("x"))
        except ValueError:
            return refused(a, f"--res {a.res} is not WxH")
        rng, calc, modes, why = await ms.fullscreen_gate(
            box, a.tool, [(w, h, a.bpp, False)], getattr(a, "monitor_info", None),
            getattr(a, "i_have_checked_the_monitor", False))
        if why:
            return refused(a, why)
        pace = lab_pace_s(a)
        print(f"plan: d3dprobe {a.mode} fullscreen at {modes[0]} (the highest refresh the driver "
              f"lists there: the default refresh lets it pick)  {ms.rates(calc, modes[0])}"
              + (f"\n  each of its 2 switches >= {pace:g} s from the last (--pace)" if pace else "")
              + f"\n  monitor {ms.describe(rng)}", flush=True)
    await call(a, rf"MKDIR {DIR}")
    await call(a, rf"UPLOAD {DIR}\d3dprobe.exe", (KMD / "out" / "d3dprobe.exe").read_bytes())
    log = rf"{DIR}\{a.mode}.log"
    await call(a, rf'EXEC cmd /c del /f /q "{log}"')
    args = lab_args(a, log)
    # a d3dprobe.exe already running is not this run's: a cleanup never kills
    # it (None - PROCLIST did not answer - kills nothing, and says so)
    image = "d3dprobe.exe"
    spare = await ms.pids_of(box, [image])
    trouble = marker = None
    try:
        reply = await call(a, f'EXECW {budget} cmd /c start "d3dprobe" /wait '
                           f'"{DIR}\\d3dprobe.exe" {args}', timeout=budget + ms.HOST_SLACK_S)
        reply = reply.decode("latin1", "replace")
        marker = next((ln.strip() for ln in reply.splitlines() if ms.EXECW_TIMED_OUT in ln), None)
        if marker:
            trouble = (f"the agent's EXECW timed out after {budget} s and tried to kill "
                       "the tree (best effort - the lab may still hold its mode)")
    except Exception as e:  # the host gave up, or the connection dropped
        trouble = f"EXECW did not answer: {type(e).__name__}: {e}"
    try:
        text = (await call(a, f"DOWNLOAD {log}")).decode("latin1", "replace")
    except Exception as e:
        text = f"(log not read: {type(e).__name__}: {e})"
    res = None
    for ln in text.splitlines():
        if ln.startswith("RESULT "):
            try:
                res = json.loads(ln[7:])
            except ValueError:  # a garbled RESULT is not a pass
                res = {"mode": a.mode, "error": "unparsable RESULT line", "raw": ln}
    if res is None:
        res = {"mode": a.mode, "error": "no RESULT line", "log_tail": text.splitlines()[-8:]}
    if trouble:
        res["error"] = trouble + (f" (and: {res['error']})" if "error" in res else "")
        res["timed_out"] = True
        if marker:
            res["execw"] = marker     # the agent's own words: silicon_battery keys on them
    halt = ms.lab_halt(res, text)
    if halt:
        # the screen or the pacing was not the lab's alone: a failure, and
        # the battery stops switching on it
        res["halt"] = halt
        res["error"] = halt + (f" (and: {res['error']})" if "error" in res else "")
    if trouble or "RESULT line" in str(res.get("error", "")):
        # it timed out, or died without a RESULT (a crash skips the exit
        # hold, so XP reverted its mode unstamped): nothing else switches
        # until it is gone and the box's pace file says "just now"
        res["cleanup"] = await ms.reap(box, [image], a.tool, ms.PACE_FLOOR_S, spare=spare)
    skip_note = named_skips(a, res)
    if skip_note:
        res["skipped_named"] = skip_note
    stale = stale_cmdfifo(res)
    if stale:
        # a failure that shows up as itself, not as 9/40
        ms.banner("STALE COMMAND FIFO (G01)", stale)
        res["stale_cmdfifo"] = stale
        res["error"] = stale + (f" (and: {res['error']})" if "error" in res else "")
    print(json.dumps(res))
    if a.verbose:
        print(text)
    return exit_code(a, res)


def named_skips(a, res):
    """A check named with --tests that did not run is not a pass: the caller
    asked for exactly that check. d3dprobe SKIPS a VSA-100 texture test the
    HAL does not offer (MaxTextureWidth under the size, a format
    CheckDeviceFormat refuses) so the same list runs on any driver - which,
    with Diag\\D3DBigTex off or a miniport that predates it, turns
    `--tests tex2048,dxt1` into an all-skipped run that read as green
    (integration review, 2026-09-28). A default run (no --tests) keeps
    reporting skips without failing on them."""
    try:
        n = int(res.get("skipped") or 0)
    except (TypeError, ValueError):
        n = 1                   # an unreadable count is not a clean run
    if not getattr(a, "tests", "") or n <= 0:
        return None
    return (f"{n} of the checks named with --tests did not run (skipped) - not a pass; "
            "is Diag\\D3DBigTex armed on a VSA-100?")


def _fifo_on(side):
    """baseSize bit 8 (VCR_CMDFIFO_EN) of either command FIFO in one side of
    d3dprobe's "cmdfifo" ({"size0": hex, "size1": hex, "on": 0/1, ...}). A
    word that does not parse counts as ON: an unreadable FIFO is not a clean
    one."""
    for key in ("size0", "size1"):
        try:
            if int(str(side.get(key, "0")), 16) & 0x100:
                return True
        except ValueError:
            return True
    return bool(side.get("on"))


def stale_cmdfifo(res):
    """None, or why the run is not a HAL result: Glide's command FIFO was ON
    before it (cmdfifo.before) and the guard did not clear it - still on after
    the release, or the after-read missing. A RESULT with no "cmdfifo" -
    another driver, a vcr-kmd before the guard - says nothing either way."""
    fifo = res.get("cmdfifo") if isinstance(res, dict) else None
    if not isinstance(fifo, dict):
        return None
    before, after = fifo.get("before"), fifo.get("after")
    if not isinstance(before, dict) or not _fifo_on(before):
        return None
    if isinstance(after, dict) and not _fifo_on(after):
        return None                     # on before, cleared by the guard: a HAL result
    still = (f"still on after it (baseSize {after.get('size0')}/{after.get('size1')})"
             if isinstance(after, dict) else "not read after it")
    return (f"STALE COMMAND FIFO (G01) - not a HAL result: Glide's command FIFO was on before "
            f"the run (baseSize {before.get('size0')}/{before.get('size1')}, live owners "
            f"{before.get('owners')}) and {still} - every Direct3D triangle was dropped. "
            "Clear it first (vcrctl fifo --guard, or Diag\\D3DSafe bit 0) and run again")


def exit_code(a, res):
    if "error" in res or res.get("fail"):
        return 1
    if stale_cmdfifo(res):
        return 1                        # even if a caller dropped the "error" it was given
    return 1 if named_skips(a, res) else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("host")
    ap.add_argument("mode", choices=("caps", "render", "perf"))
    ap.add_argument("--port", type=int, default=9898)
    ap.add_argument("--res", default="640x480")
    ap.add_argument("--bpp", type=int, default=16)
    ap.add_argument("--frames", type=int, default=200)
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--novsync", action="store_true")
    ap.add_argument("--tests", default="")
    ap.add_argument("--zfmt", choices=("d16", "d24x8", "d24s8"),
                    help="render/perf: ask for this depth format instead of d3dprobe's pick "
                         "(a 16 bpp device with d24s8 is one a Voodoo3 HAL must refuse)")
    ap.add_argument("--noz", action="store_true",
                    help="render/perf: no depth buffer at all (EnableAutoDepthStencil FALSE) - "
                         "the colour path alone, clears TARGET only, ztest skipped; the first "
                         "32 bpp step on silicon (plan step 16). Not with --zfmt or caps")
    ap.add_argument("--pace", type=int, default=None, metavar="MS",
                    help="MILLISECONDS: raise d3dprobe's floor between its display-mode switches "
                         f"(--full) above vcr_pace.h's {ms.PACE_FLOOR_S:g} s - 5000 is the .124 rule; "
                         f"at most {ms.PACE_MAX_S * 1000:g} (VCR_PACE_MAX_MS) - more is refused "
                         "before anything connects. Passed to d3dprobe.exe only when given")
    ap.add_argument("--fill", type=int, default=None, metavar="L",
                    help="perf: the fill-rate mode - L full-screen quads a frame (0-64; 0 = Clear "
                         "+ Present only, the control); RESULT mpix_s = L*w*h*fps")
    ap.add_argument("--tex", type=int, default=1, help="--fill: texture stages, 0-2 (default 1)")
    ap.add_argument("--zt", action="store_true", help="--fill: Z test + write, every pixel passes")
    ap.add_argument("--blend", action="store_true", help="--fill: SRCALPHA/INVSRCALPHA blending")
    ap.add_argument("--point", action="store_true", help="--fill: point sampling (default bilinear)")
    ap.add_argument("--minify", type=int, default=1, help="--fill: texels a pixel, 1-16, no mips")
    ap.add_argument("--timeout", type=int, default=180,
                    help="seconds of WORK; the EXECW adds the pace gate's worst case per switch")
    ap.add_argument("--tool", default=r"C:\vcr\vcrctl.exe",
                    help="vcrctl.exe on the box (info and modes for the gate; pace-kill and "
                         "pace-mark after a run that did not end civilly)")
    ap.add_argument("--test-bed", action="store_true",
                    help="the QEMU VM test bed (loopback host only): no EDID, no monitor gate")
    ap.add_argument("--monitor-info", help="--full under another driver: a `vcrctl info` saved "
                    "from OUR driver on this box (used only when the registry says that monitor "
                    "is the one on the box)")
    ap.add_argument(ms.CHECKED_FLAG, action="store_true",
                    help="with --monitor-info: go on when the box's registry cannot confirm the "
                         "monitor - only after looking at it (a different one is still refused)")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args()
    sys.exit(asyncio.run(main_async(a)))


if __name__ == "__main__":
    main()
