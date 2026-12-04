#!/usr/bin/env python3
"""
v56k_stability.py - a stability campaign on the Voodoo 5 6000 box (.124): a
fixed, resumable sequence of the PROVEN tools, with the driver's own health
read between every two steps.

Between steps (never during one - a GDI escape issued while a Direct3D title
holds exclusive mode waits on the display lock, and so does the agent's EXEC):

  * leftover processes: anything running that was not running when the
    campaign started (minus OS transients). A title still alive means the
    next step would be judged against it, and a vcrctl call could block on
    its display lock - so the campaign STOPS there, reads nothing, and says so;
  * the command FIFO, chip 0, through `vcrctl reg` (one EXEC): status,
    cmdFifo0 base/size/readPtr/aMin/aMax/depth/holes, cmdFifo1 size. Glide's
    not-idle close leaves cmdFifo0 ENABLED, after which every Direct3D
    triangle silently vanishes and a surface in the FIFO window makes the 2D
    engine give up (vcr-kmd d3d-plan G01). A step after which a FIFO enable
    bit (baseSize bit 8) is set is reported as STALE FIFO, attributed to it;
  * the flight recorder's ERR/WRN entries since the previous read
    (`vcrctl log <after>` written to a file on the box and DOWNLOADed - a
    big ring does not go through EXEC's stdout), decoded by vcrlog.py from
    include/vcr_events.h, plus whether the ring wrapped past the previous
    read (then "nothing found" is not "nothing happened" - said so);
  * the desktop mode (DISPLAYCFG get): a title that exits without restoring
    strands the box, and the next launcher would read the wrong mode;
  * the agent: PING. A dead agent stops the campaign. The board probe is the
    sub-tool's job (lan_check / lan_sweep run glideprobe --noopen).

Steps run the existing tools UNCHANGED, each as a subprocess whose output
goes to <outdir>/<NNN>_<id>/: lan_check.py (timedemo, engine screenshot,
multiplayer soak), lan_sweep.py (a desktop shortcut the way a person starts
it), d3dprobe (paced) and gamerun. summary.json is rewritten after every
step; a step with a done.json is skipped on a re-run, so an interrupted
campaign continues where it stopped.

Conditional steps: `require_stale` (run only when the FIFO is / is not
stale), `once` + `group` (only the first of a group runs),
`require_prev_ran` (only if the step before it ran) and
`require_prev_failed` (only if the step before it ran AND failed, rc != 0 -
the reset after a G03 residue probe that failed on a clean FIFO, so the
next title does not inherit the residue). `"kind": "recover"`
issues `vcrctl reset-engine` (VcrHwResetEngine: baseSize0 = 0, command-
stream + graphics reset, bounded idle wait) and reads the registers back -
"it returned OK" is not evidence. When the ring shows the 2D engine gave up
(event 512 a=9 - acceleration off until a new PDEV), the campaign makes the
mode set that cures it: `vcrctl modeseq <plan.recover_2d_modeseq>` (paced,
restores the desktop mode itself), and reads the ring again.

It never reboots and never force-kills anything itself; the sub-tools' close
paths are their own (lan_sweep forces only after a grace, and reports it).

    python3 scripts/benchmarks/v56k_stability.py --host 192.168.1.124 \\
        --plan voodoo-cleanroom/vcr-kmd/evidence/stability_1204/plan.json \\
        --outdir scripts/benchmarks/results/v56k_stability_1204

To stop it cleanly, `touch <outdir>/PAUSE`: it finishes the step on screen,
reads the driver's health, and exits before the next one. Run it again to
continue. Every health read keeps the flight recorder's whole dump (ring.tsv
in the step's directory; start_<time>_ring.tsv for the start's own read).
"""
import argparse
import asyncio
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "voodoo-cleanroom" / "vcr-kmd" / "tools"))

from client.retro_protocol import RetroConnection  # noqa: E402
import vcrlog  # noqa: E402

SECRET = "retro-agent-secret"
VCRCTL = r"C:\vcr\vcrctl.exe"
RINGFILE = r"C:\vcr\stab_ring.tsv"
FIFO_REGS = [("status", "0"), ("cmdBaseAddr0", "80020"), ("cmdBaseSize0", "80024"),
             ("cmdRdPtrL0", "8002c"), ("cmdAMin0", "80034"), ("cmdAMax0", "8003c"),
             ("cmdFifoDepth0", "80044"), ("cmdHoleCnt0", "80048"), ("cmdBaseSize1", "80054")]
EVENTS = vcrlog.load_events()
# OS and agent transients that come and go on their own on this box
TRANSIENT = {"cmd.exe", "ping.exe", "wmiprvse.exe", "wuauclt.exe", "rundll32.exe", "dllhost.exe",
             "cscript.exe", "wscript.exe", "conime.exe", "vcrctl.exe", "ntvdm.exe", "taskkill.exe",
             "reg.exe", "regedit.exe", "wmic.exe", "dwwin.exe", "dumprep.exe", "drwtsn32.exe",
             "msiexec.exe", "verclsid.exe", "alg.exe", "wscntfy.exe", "userinit.exe", "imapi.exe",
             "logonui.exe", "ssstars.scr", "glideprobe.exe", "tasklist.exe", "find.exe"}


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


async def call(ip, cmd, timeout=60):
    """One agent command on its own connection, closed gracefully."""
    c = RetroConnection(ip, 9898)
    await c.connect(SECRET, timeout=20)
    try:
        return await c.send_command(cmd, timeout=timeout)
    finally:
        await c.close()


async def text(ip, cmd, timeout=60):
    st, d = await call(ip, cmd, timeout)
    return st, d.decode("ascii", "replace")


async def alive(ip, tries=1):
    for i in range(tries):
        try:
            st, t = await text(ip, "PING", timeout=20)
            if "PONG" in t:
                return True
        except Exception:                                   # noqa: BLE001
            pass
        if i + 1 < tries:
            await asyncio.sleep(15)
    return False


async def procs(ip):
    st, t = await text(ip, "PROCLIST", timeout=60)
    j = json.loads(t)
    items = j if isinstance(j, list) else j.get("processes", [])
    return {int(x["pid"]): (x.get("name") or "") for x in items if x.get("pid")}


def leftovers(now, baseline):
    return sorted({n for n in now.values() if n.lower() not in baseline and n.lower() not in TRANSIENT})


async def vcrctl_json(ip, args, timeout=60):
    st, t = await text(ip, f"EXEC {VCRCTL} {args}", timeout=timeout)
    for line in reversed(t.strip().splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                return json.loads(line)
            except ValueError:
                break
    return {"raw": t.strip()[:600]}


async def fifo(ip):
    cmd = "EXEC cmd /c " + " & ".join(f"{VCRCTL} reg {off}" for _, off in FIFO_REGS)
    st, t = await text(ip, cmd, timeout=60)
    by_off = {}
    for line in t.splitlines():
        try:
            j = json.loads(line.strip())
            by_off[str(j.get("offset"))] = j.get("value")
        except ValueError:
            pass
    out = {name: by_off.get(off) for name, off in FIFO_REGS}
    try:
        out["stale"] = bool(int(str(out["cmdBaseSize0"]), 16) & 0x100) or \
            bool(int(str(out["cmdBaseSize1"]), 16) & 0x100)
    except (TypeError, ValueError):
        out["stale"] = None                                 # unreadable is not "clean"
    return out


async def ring_since(ip, after, save_to=None):
    """ERR/WRN entries with seq > after (and the close-path INFO ones), the
    next seq, whether the 2D engine gave up, and whether the ring already
    overwrote entries we never read. `save_to` keeps the whole dump: the
    lists returned here are capped (done.json stays readable), the dump is
    not."""
    await text(ip, f"EXEC cmd /c {VCRCTL} log {after} > {RINGFILE}", timeout=90)
    st, d = await call(ip, f"DOWNLOAD {RINGFILE}", timeout=120)
    if save_to is not None:
        Path(save_to).write_bytes(d)
    hdr, ents = vcrlog.parse_tsv(d.decode("ascii", "replace"))
    ents = [e for e in ents if e["seq"] > after]
    nxt = int(hdr.get("next_seq", after) or after)
    oldest = min((e["seq"] for e in ents), default=nxt)
    keep_info = {"SLI_DONE", "HWC_EXCLUSIVE", "ENGINE_RESET", "DD_2D"}
    bad = [vcrlog.format_entry(e, EVENTS) for e in ents if e["level"] <= 1]
    info = [vcrlog.format_entry(e, EVENTS) for e in ents
            if e["level"] == 2 and EVENTS.get(e["code"], ("",))[0] in keep_info]
    gave_up = [vcrlog.format_entry(e, EVENTS) for e in ents if e["code"] == 512 and e["a"] == 9]
    return {"after": after, "next_seq": nxt, "entries_read": len(ents),
            "wrapped_past_last_read": after > 0 and oldest > after + 1,
            "err_wrn": bad[-200:], "err_wrn_count": len(bad), "close_path_info": info[-60:],
            "gave_up_2d": gave_up}


def mode_of(d):
    if isinstance(d, dict) and d.get("width"):
        return f"{d.get('width')}x{d.get('height')}x{d.get('bpp')}@{d.get('refresh')}"
    return json.dumps(d)[:120]


async def display(ip):
    try:
        st, t = await text(ip, "DISPLAYCFG get", timeout=30)
        return json.loads(t)
    except Exception as e:                                  # noqa: BLE001
        return {"error": f"{type(e).__name__}: {e}"}


async def health(ip, after, baseline, ring_file=None):
    h = {"t": time.strftime("%Y-%m-%d %H:%M:%S"), "agent": await alive(ip, tries=3)}
    if not h["agent"]:
        # an XP agent that died is relaunched by its watchdog; give it time
        await asyncio.sleep(120)
        h["agent"] = await alive(ip, tries=6)
        h["agent_note"] = "PING failed, retried after 120 s"
    if not h["agent"]:
        return h
    left = leftovers(await procs(ip), baseline)
    if left:
        await asyncio.sleep(45)                             # a title still closing
        left = leftovers(await procs(ip), baseline)
    h["leftovers"] = left
    if left:
        return h                                            # no vcrctl under a live title
    h["display"] = await display(ip)
    h["mode"] = mode_of(h["display"])
    h["fifo"] = await fifo(ip)
    h["ring"] = await ring_since(ip, after, save_to=ring_file)
    return h


def tool_argv(step, host, sdir):
    k = step["kind"]
    py = sys.executable
    if k == "lan_check":
        argv = [py, str(HERE / "lan_check.py"), "--host", host, "--titles", step["titles"],
                "--phases", step.get("phases", "timedemo,shot,soak"),
                "--server", step.get("server", "192.168.1.132"),
                "--soak", str(step.get("soak", 300)), "--outdir", str(sdir / "out")]
        if step.get("max_run"):
            argv += ["--max-run", str(step["max_run"])]
        return argv
    if k == "lan_sweep":
        argv = [py, str(HERE / "lan_sweep.py"), "--host", host, "--outdir", str(sdir / "out")]
        for opt in ("only", "exclude", "shots"):
            if step.get(opt):
                argv += [f"--{opt}", step[opt]]
        return argv
    if k == "tool":
        return [py if a == "python3" else a.replace("{host}", host).replace("{sdir}", str(sdir))
                for a in step["argv"]]
    raise ValueError(f"unknown step kind {k!r}")


def run_tool(argv, logpath, timeout):
    t0 = time.time()
    with open(logpath, "w") as f:
        f.write("$ " + " ".join(argv) + "\n")
        f.flush()
        try:
            p = subprocess.run(argv, stdout=f, stderr=subprocess.STDOUT, timeout=timeout, cwd=str(REPO))
            rc = p.returncode
        except subprocess.TimeoutExpired:
            rc = "timeout"
    return rc, round(time.time() - t0)


def sub_verdicts(sdir):
    """The sub-tool's own verdicts, read from the files it wrote."""
    out = []
    root = sdir / "out"
    if not root.exists():
        return out
    for p in sorted(root.rglob("summary.json")):
        try:
            for s in json.loads(p.read_text()):
                out.append({k: s.get(k) for k in ("title", "phase", "verdict", "fps", "renderer", "mode")})
        except Exception:                                   # noqa: BLE001
            pass
    for p in sorted(root.rglob("sweep.json")):
        try:
            for r in json.loads(p.read_text()):
                out.append({"shortcut": r.get("shortcut"), "verdict": r.get("verdict"),
                            "board": r.get("board"), "close_via": r.get("close_via"),
                            "forced": r.get("forced"), "survived_force": r.get("survived_force")})
        except Exception:                                   # noqa: BLE001
            pass
    return out


def tool_lines(sdir):
    """For d3dprobe/gamerun steps: the lines of the tool's own output that carry a verdict."""
    try:
        lines = (sdir / "stdout.log").read_text(errors="replace").splitlines()
    except OSError:
        return []
    keys = ("PASS", "FAIL", "RESULT", "avg", "verdict", "STALE", "ERROR", "Error", "passed", "failed")
    return [l for l in lines if any(k in l for k in keys)][-25:]


async def amain(a):
    plan = json.loads(Path(a.plan).read_text())
    out = Path(a.outdir)
    out.mkdir(parents=True, exist_ok=True)
    sumf = out / "summary.json"
    summary = json.loads(sumf.read_text()) if sumf.exists() else {"plan": str(a.plan), "steps": []}
    if (out / "STOPPED").exists() and not a.redo_stopped:
        sys.exit(f"{out / 'STOPPED'} exists - read it, fix the cause, then pass --redo-stopped")
    (out / "STOPPED").unlink(missing_ok=True)
    seq = summary.get("ring_next_seq", 0)
    steps = plan["steps"]
    pidx = {s["id"]: i for i, s in enumerate(steps)}
    if a.only:
        want = set(a.only.split(","))
        steps = [s for s in steps if s["id"] in want]
    start = pidx[a.start] if a.start else 0

    fresh = {n.lower() for n in (await procs(a.host)).values()}
    # The FIRST start's process list is the baseline for the whole campaign. A
    # resume after a STOPPED must not absorb the leftover that stopped it: a
    # baseline re-taken here would count a still-running game as normal and
    # every later step would be judged against it, silently.
    baseline = set(summary.setdefault("baseline_processes", sorted(fresh)))
    if fresh - baseline:
        log(f"running now but not in the campaign's baseline: {sorted(fresh - baseline)}")
    stamp = time.strftime("%H%M%S")
    last = await health(a.host, seq, baseline, ring_file=out / f"start_{stamp}_ring.tsv")
    if not last.get("agent"):
        log("agent not answering - nothing run")
        return 3
    if last.get("leftovers"):
        log(f"leftover processes at start: {last['leftovers']} - nothing run")
        return 3
    # The start's own read is evidence, not a preamble: after a STOPPED, the
    # step that stopped never had its post-read, so everything it put in the
    # ring is in THIS read and nowhere else. On 2026-12-04 Halo's 262 ERR/WRN
    # entries were logged here as a count and then lost.
    start_rec = {"t": time.strftime("%Y-%m-%d %H:%M:%S"), "after": seq, "mode": last.get("mode"),
                 "fifo": last.get("fifo"), "ring": last.get("ring"),
                 "ring_dump": f"start_{stamp}_ring.tsv"}
    (out / f"start_{stamp}.json").write_text(json.dumps(start_rec, indent=1))
    summary.setdefault("starts", []).append(
        {"t": start_rec["t"], "after": seq, "next_seq": last["ring"]["next_seq"],
         "err_wrn_count": last["ring"]["err_wrn_count"], "file": f"start_{stamp}.json"})
    sumf.write_text(json.dumps(summary, indent=1))
    seq = last["ring"]["next_seq"]
    log(f"start: mode {last['mode']}, fifo stale={last['fifo'].get('stale')}, ring next {seq}, "
        f"ERR/WRN before start {last['ring']['err_wrn_count']} (kept in start_{stamp}.json + its .tsv)")

    for step in steps:
        i = pidx[step["id"]]
        if i < start:
            continue
        sdir = out / f"{i:03d}_{step['id']}"
        if (sdir / "done.json").exists() and not a.redo:
            continue
        # A conditional step that was SKIPPED was judged against the state of
        # its own moment. Re-judging it on a resume, against whatever the box
        # is doing now, runs it out of order and pins today's state on it: on
        # 2026-12-04 a resume ran recover_sw_hidden_and_dangerous_deluxe
        # (skipped at 11:11, FIFO clean) at 12:20 against the stale FIFO that
        # Quake III had just left - "Hidden & Dangerous left the FIFO stale".
        if not a.redo and any(s.get("id") == step["id"] and s.get("skipped") for s in summary["steps"]):
            continue
        # PAUSE: the only clean way to stop a campaign - between two steps,
        # after the previous one's health read, with nothing on screen. A
        # killed runner leaves its step running unsupervised; this does not.
        if (out / "PAUSE").exists():
            (out / "PAUSE").unlink(missing_ok=True)
            log(f"PAUSED before {step['id']} (the PAUSE file was consumed) - run again to continue")
            return 0
        ran = {s["id"]: not s.get("skipped") for s in summary["steps"]}
        why = None
        if step.get("require_stale") is not None and last.get("fifo", {}).get("stale") != step["require_stale"]:
            why = f"FIFO stale={last.get('fifo', {}).get('stale')}, step wants {step['require_stale']}"
        elif step.get("once") and any(ran.get(s["id"]) for s in plan["steps"]
                                      if s.get("group") == step.get("group") and s["id"] != step["id"]):
            why = f"group {step.get('group')} already ran once"
        elif step.get("require_prev_ran") and not ran.get(plan["steps"][i - 1]["id"]):
            why = f"previous step {plan['steps'][i - 1]['id']} did not run"
        elif step.get("require_prev_failed") and not any(
                s.get("id") == plan["steps"][i - 1]["id"] and not s.get("skipped")
                and s.get("rc") not in (0, None) for s in summary["steps"]):
            # a probe that PASSED (or never ran) leaves nothing to reset: a
            # reset after a pass would hide what the next title inherits
            why = f"previous step {plan['steps'][i - 1]['id']} did not fail"
        if why:
            summary["steps"] = [s for s in summary["steps"] if s.get("id") != step["id"]]
            summary["steps"].append({"id": step["id"], "skipped": why})
            sumf.write_text(json.dumps(summary, indent=1))
            continue
        sdir.mkdir(parents=True, exist_ok=True)
        rec = {"id": step["id"], "kind": step["kind"], "note": step.get("note", ""),
               "t0": time.strftime("%Y-%m-%d %H:%M:%S"),
               "pre": {"mode": last.get("mode"), "fifo": last.get("fifo")}}
        try:
            await text(a.host, "EXEC cmd /c taskkill /f /im ssstars.scr 2>nul", timeout=30)
        except Exception:                                   # noqa: BLE001
            pass
        log(f"--- {step['id']} ({step['kind']}) {step.get('note', '')}")
        if step["kind"] == "recover":
            rec["result"] = await vcrctl_json(a.host, "reset-engine", timeout=60)
            rc, secs = (0 if rec["result"].get("ok") else 1), 0
        else:
            rc, secs = run_tool(tool_argv(step, a.host, sdir), sdir / "stdout.log", step.get("timeout", 3600))
        rec["rc"], rec["seconds"] = rc, secs
        rec["verdicts"] = sub_verdicts(sdir)
        if step["kind"] == "tool":
            rec["tool_lines"] = tool_lines(sdir)
        post = await health(a.host, seq, baseline, ring_file=sdir / "ring.tsv")
        rec["post"] = post
        if post.get("ring"):
            seq = post["ring"]["next_seq"]
        finding = []
        if not post.get("agent"):
            finding.append("AGENT DEAD")
        if post.get("leftovers"):
            finding.append(f"STILL RUNNING: {', '.join(post['leftovers'])}")
        f = post.get("fifo") or {}
        if f.get("stale"):
            finding.append(f"STALE FIFO (cmdBaseSize0 {f.get('cmdBaseSize0')}, size1 {f.get('cmdBaseSize1')}, "
                           f"status {f.get('status')}, readPtr {f.get('cmdRdPtrL0')})")
        if step["kind"] == "recover" and f.get("stale") is False:
            # a G03 reset (require_prev_failed) runs on a FIFO that was never
            # stale: "cured the stale FIFO" would be a claim about nothing
            if (rec["pre"].get("fifo") or {}).get("stale"):
                finding.append("reset-engine CURED the stale FIFO (registers read back)")
            else:
                finding.append("reset-engine done on a clean FIFO (G03 reset; FIFO still off)")
        rg = post.get("ring") or {}
        if rg.get("err_wrn_count"):
            finding.append(f"{rg['err_wrn_count']} ERR/WRN in the ring")
        if rg.get("wrapped_past_last_read"):
            finding.append("ring wrapped past the last read")
        if rg.get("gave_up_2d"):
            finding.append("2D ENGINE GAVE UP")
            if f.get("stale"):
                rec["recover_before_modeseq"] = await vcrctl_json(a.host, "reset-engine", timeout=60)
            rec["modeseq"] = await vcrctl_json(a.host, f"modeseq {plan['recover_2d_modeseq']}", timeout=120)
            again = await health(a.host, seq, baseline)
            rec["after_2d_recovery"] = again
            if again.get("ring"):
                seq = again["ring"]["next_seq"]
            post = again
        want = plan.get("desktop_mode")
        if want and post.get("mode") and post["mode"] != want:
            finding.append(f"desktop left at {post['mode']}")
            rec["restore"] = await vcrctl_json(a.host, "restore", timeout=90)
            rec["mode_after_restore"] = mode_of(await display(a.host))
        if step["kind"] == "lan_check" and rc == 2:
            finding.append("BOARD DOWN")
        if any(v.get("board") is False for v in rec["verdicts"]):
            finding.append("BOARD DOWN")
        if step["kind"] == "lan_sweep" and rc == 5:
            finding.append("SURVIVED A FORCED CLOSE")
        rec["findings"] = finding
        (sdir / "done.json").write_text(json.dumps(rec, indent=1))
        last = post
        summary["steps"] = [s for s in summary["steps"] if s.get("id") != step["id"]]
        summary["steps"].append({"id": step["id"], "rc": rc, "seconds": secs, "findings": finding,
                                 "verdicts": rec["verdicts"], "tool_lines": rec.get("tool_lines", [])[-6:],
                                 "fifo_after": post.get("fifo"), "mode_after": post.get("mode")})
        summary["ring_next_seq"] = seq
        sumf.write_text(json.dumps(summary, indent=1))
        log(f"    rc={rc} {secs}s findings={finding or 'none'}")
        for v in rec["verdicts"]:
            log(f"      {v}")
        for line in rec.get("tool_lines", [])[-4:]:
            log(f"      | {line[:160]}")
        stop = [x for x in finding if x.startswith(("AGENT DEAD", "BOARD DOWN", "STILL RUNNING", "SURVIVED"))]
        if stop:
            log("STOPPING: " + ", ".join(stop))
            (out / "STOPPED").write_text(json.dumps({"step": step["id"], "findings": finding}, indent=1))
            return 2
    log(f"campaign done -> {sumf}")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", required=True)
    ap.add_argument("--plan", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--only", help="comma-separated step ids")
    ap.add_argument("--start", help="first step id to run")
    ap.add_argument("--redo", action="store_true", help="re-run steps that have a done.json")
    ap.add_argument("--redo-stopped", action="store_true", help="continue after a STOPPED marker")
    a = ap.parse_args()
    if str(Path(a.outdir).resolve()).startswith(("/tmp", "/var/tmp")):
        sys.exit("results go in the repo tree, not /tmp")
    sys.exit(asyncio.run(amain(a)))


if __name__ == "__main__":
    main()
