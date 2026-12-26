#!/usr/bin/env python3
r"""d3shots_memo.py - DOOM 3's own screenshots at demo1 frames 300, 900, 1500, 1800 and 2100 on .124 for one
arm of the NV10 program-memo step (clean-room lane, ICD 0.1.111-nv10memo 3dd4688d, 2026-12-25;
perf_1225/icd0108s6's d3shots_s6.py with this step's DLL and its arms O and M). run_step.sh takes three
runs: O (tag o), M (tag m) and O again (tag o2: the run-to-run control memosum.py needs).

    python3 d3shots_memo.py --arm O --tag o [--out shots]     arm O: RETROGL_NV10=ratio, the memo off
    python3 d3shots_memo.py --arm M --tag m [--out shots]     arm M: RETROGL_NV10=ratio, RETROGL_NV10MEMO=1
    python3 d3shots_memo.py --arm O --tag o2 [--out shots]    arm O again
    python3 d3shots_memo.py --arm M --tag m --plan            the launch batch and the steps; no box
    python3 d3shots_memo.py --selftest [--work <dir>]         the whole flow against a simulated box

(--fbshot - one `vcrctl fbshot --clut` during play - is kept from S6 and not used by this step: the memo
changes which code answers the classifier, never a colour, and S6 took D's fbshot already.)

The method is perf_1219/lsplit/d3shots_ls.py's - `+timedemo demo1 +wait N +screenshot ...` (no
usecache, so the waits count demo frames, as perf_1217/d3ref's llvmpipe frames were made) - with these
differences, each one a rule of the step:
  * it never stages, swaps or restores an ICD: run_step.sh has installed 0.1.111-nv10memo as the system ICD
    (restore_icd.py, read back), and this script REFUSES unless system32\retroicd.dll's md5 is
    3dd4688d4a49ec6c8cd3cdf43d1fac71 (the whole md5);
  * the launch batch is v56k_bench's own Doom3.launch_bat - the bench's environment for cfg 5
    (bench_env: SSTH3_SLI_AA_CONFIGURATION=5, FX_GLIDE_SWAPINTERVAL=0 and the ICD and Glide-key pins),
    the cell's knobs from mkcells_memo.py (BASE and the arm's), the same +set line - with only its last
    words, "+timedemo demo1 usecache", replaced by the screenshot sequence. Its own file name,
    V56KMEMO.BAT, deleted at the end; base\config.spec gets the bench's marker, as before every bench run;
  * the CD key (base\doomkey) is checked before the launch and after the close with the bench's own
    Doom3.ensure_key (put back from the library's copy when it is missing or another key; never
    printed, never saved); a key that cannot be put back refuses the launch;
  * old screenshots are left where they are: the names in base\screenshots are read first, and only
    the TGAs this run adds are downloaded (PNG) and then deleted on the box;
  * C:\retrogl.log and base\qconsole.log are deleted before the launch (the ICD appends) and kept after;
  * DOOM 3 is closed by ITS PID (the DOOM3.exe that appeared after this launch) with WM_CLOSE -
    `taskkill /pid` without /f - and given 90 s. It is NEVER forced: a forced end skips Glide's
    unmap and once emptied the CD key; one that stays is said, the exit is 1, and run_step.sh's
    put-back (games_gone.py) waits for it before any ICD is touched;
  * the fbshot (--fbshot, which this step never passes): once the second screenshot (frame 900) is on disk, and only when
    `vcrctl info` says Diag\ClutRead is armed (flags 0x2000) and the Diag key reads SliAA 0 and
    SliAALive 0 (multi-chip AA is not live: an LFB read under AA froze the board); otherwise it is
    skipped and said. A moving demo photographs in bands from different frames (`flips` in the JSON):
    judge colours within a band. The BMP is converted to PNG here and deleted on the box.
Exit 0: every screenshot, the game's log with its "frames rendered in" line and a clean close.
1: a refusal, a missing screenshot, a stuck or failed start, or a game that did not close.
2: the agent did not answer.
"""
import argparse
import asyncio
import hashlib
import io
import json
import re
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
sys.path.insert(0, str(HERE))
import v56k_bench as b  # noqa: E402
import mkcells_memo as mk  # noqa: E402

HOST = "192.168.1.124"
ROOT = r"C:\Games\Doom3"
BAT = ROOT + r"\V56KMEMO.BAT"
SPEC = ROOT + r"\base\config.spec"
QLOG = ROOT + r"\base\qconsole.log"
SHOTDIR = ROOT + r"\base\screenshots"
ICDLOG = r"C:\retrogl.log"
SYS_ICD = r"C:\WINDOWS\system32\retroicd.dll"
SYS_GLIDE = r"C:\WINDOWS\system32\glide3x.dll"
VCRCTL = r"C:\vcr\vcrctl.exe"
FBBMP = r"C:\vcr\fb_memo.bmp"     # one at a time: deleted after each fbshot
DIAG = r"SYSTEM\CurrentControlSet\Services\vcrmp\Diag"
CLUTREAD = 0x2000
WANT_ICD = "3dd4688d4a49ec6c8cd3cdf43d1fac71"
WANT_TAG = "0.1.111-nv10memo"
IMAGE = "doom3.exe"
WAITS = (300, 600, 600, 300, 300)          # -> demo1 frames 300, 900, 1500, 1800, 2100
CFG = 5
W, H = 640, 480
PID_WAIT, SHOTS_WAIT, END_WAIT, CLOSE_WAIT, POLL = 120, 1500, 900, 90, 20
STUCK_AFTER = 180       # s after the launch: a log with no GL_VENDOR after "Common Initialization Complete"
FB_AFTER = 2            # the fbshot once this many screenshots are on disk (frame 900)


def frames(waits=WAITS):
    out, n = [], 0
    for w in waits:
        n += w
        out.append(n)
    return out


def arm_knobs(arm):
    """(env extra, cvars) of the arm's fps cells (mkcells_memo.py), without the bench-only --max-run"""
    return mk.knobs_of(mk.BASE + mk.KNOBS[arm])


def shot_bat(arm, waits=WAITS):
    env_extra, cvars = arm_knobs(arm)
    t = b.Doom3()
    t.cvars = cvars
    bat = t.launch_bat(W, H, 32, b.bench_env(CFG, env_extra))
    tail = " +timedemo demo1 usecache\r\n"
    if not bat.endswith(tail):
        raise SystemExit("!!! v56k_bench's DOOM 3 launch line no longer ends in '+timedemo demo1 usecache'")
    seq = " ".join(f"+wait {n} +screenshot" for n in waits)
    return bat[:-len(tail)] + f" +timedemo demo1 {seq}\r\n"


def md5(data):
    return hashlib.md5(data).hexdigest() if data is not None else None


def last_json(text):
    for ln in reversed((text or "").strip().splitlines()):
        ln = ln.strip()
        if ln.startswith("{"):
            try:
                return json.loads(ln)
            except ValueError:
                return None
    return None


def as_int(v, default=-1):
    try:
        return int(str(v).strip(), 0)
    except (TypeError, ValueError):
        return default


def diag_values(regread):
    try:
        return {v["name"]: v.get("data") for v in json.loads(regread).get("values", [])}
    except (ValueError, AttributeError, TypeError, KeyError):
        return None


def fb_safe(info, diag):
    """None when the fbshot may run, else why not"""
    if not info:
        return "vcrctl info gave no JSON (is C:\\vcr\\vcrctl.exe there?)"
    if not as_int(info.get("flags"), 0) & CLUTREAD:
        return "Diag\\ClutRead is not armed (vcrctl info flags lack 0x2000): no colour verdict possible"
    if diag is None:
        return "the Diag key could not be read: multi-chip AA cannot be ruled out"
    aa, live = as_int(diag.get("SliAA")), as_int(diag.get("SliAALive"))
    if aa != 0 or live != 0:
        return f"Diag reads SliAA {diag.get('SliAA')!r}, SliAALive {diag.get('SliAALive')!r}: multi-chip AA may be live"
    return None


def fb_verdict(res):
    """what the fbshot JSON says about the colours the monitor gets"""
    if not res:
        return "!!! no JSON from vcrctl fbshot"
    if not res.get("ok"):
        return f"!!! fbshot not ok (gate {res.get('gate')!r})"
    kind = res.get("tc_clut_kind")
    if res.get("tc_clut_applied") is not True:
        return "!!! tc_clut_applied is not true: the colours are UNVERIFIED"
    if kind not in ("identity", "ramp"):
        return f"!!! tc_clut_kind {kind!r}: false colours (a palette in the bank the layer reads)"
    return f"ok - tc_clut_applied, kind {kind}, {res.get('sli_chips')} chip(s), {res.get('flips')} flip(s) during the read"


async def doom3_pids(box):
    st, out = await box.cmd("PROCLIST")
    procs = json.loads(out)
    procs = procs.get("processes", procs) if isinstance(procs, dict) else procs
    return sorted(int(p["pid"]) for p in procs if (p.get("name") or "").lower() == IMAGE)


async def names_in(box, folder):
    st, out = await box.cmd(f"DIRLIST {folder}")
    try:
        items = json.loads(out or "[]")
    except ValueError:
        return None
    if st != 0 or not isinstance(items, list):
        return None
    return {(it.get("name") or "") for it in items if isinstance(it, dict)}


def tgas(names):
    return sorted(n for n in (names or ()) if n.lower().endswith(".tga"))


class Clock:
    def now(self):
        return time.monotonic()

    async def sleep(self, s):
        await asyncio.sleep(s)


def say(rec, msg):
    print(msg, flush=True)
    rec["said"].append(msg)


async def shoot(box, a, out, clock):
    """the run; returns (exit code, record)"""
    from PIL import Image
    rec = {"arm": a.arm, "tag": a.tag, "frames": frames(), "said": [], "shots": [],
           "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    env_extra, cvars = arm_knobs(a.arm)
    rec["knobs"] = {"env": env_extra, "cvars": cvars}
    if await doom3_pids(box):
        say(rec, "!!! DOOM3.exe is already running - not starting another (nothing staged)")
        return 1, rec
    icd = await box.download(SYS_ICD)
    rec["system_icd"] = md5(icd)
    if not icd or md5(icd) != WANT_ICD:
        say(rec, f"!!! the system ICD is {md5(icd) or 'unreadable'}, not 0.1.111-nv10memo's {WANT_ICD} - refusing (run_step.sh installs it)")
        return 1, rec
    rec["system_glide"] = md5(await box.download(SYS_GLIDE))
    say(rec, f"system ICD {rec['system_icd'][:8]} (0.1.111-nv10memo), system32 glide3x {str(rec['system_glide'])[:8]}")
    t = b.Doom3()
    state, said, by_shape = await t.ensure_key(box, f"BEFORE THE {a.tag.upper()} SHOT LAUNCH")
    rec["key_before"] = {"state": state, "said": said, "by_shape": by_shape}
    if state == "failed":
        say(rec, f"!!! the CD key could not be put back - not launched: {said}")
        return 1, rec
    before = await names_in(box, SHOTDIR)
    rec["screenshots_before"] = None if before is None else len(tgas(before))
    before = before or set()
    for p in (ICDLOG, QLOG):
        await box.cmd(f"DELETE {p}")
        if await box.download(p) is not None:
            say(rec, f"!!! {p} is still there after DELETE - not launched")
            return 1, rec
    bat = shot_bat(a.arm)
    await box.upload(SPEC, t.SPEC_MARKER)
    await box.upload(BAT, bat)
    if await box.download(BAT) != bat.encode("ascii"):
        say(rec, f"!!! {BAT} did not read back - not launched")
        return 1, rec
    rc, pids, closed = 1, [], False
    try:
        await box.text(f"LAUNCH {BAT}")
        t0 = clock.now()
        while clock.now() - t0 < PID_WAIT and not pids:
            await clock.sleep(5)
            pids = await doom3_pids(box)
        rec["pids"] = pids
        if not pids:
            say(rec, f"!!! no DOOM3.exe {PID_WAIT} s after the launch")
            return 1, rec
        say(rec, f"DOOM3.exe pid {pids} up {round(clock.now() - t0)} s after the launch")
        new, raw, why = [], "", None
        fb_due = a.fbshot
        while clock.now() - t0 < SHOTS_WAIT:
            await clock.sleep(POLL)
            new = tgas((await names_in(box, SHOTDIR) or set()) - before)
            raw = ((await box.download(QLOG)) or b"").decode("latin-1")
            if fb_due and len(new) >= FB_AFTER:
                fb_due = False
                rec["fbshot"] = await fbshot(box, out, a.tag, rec)
            if len(new) >= len(WAITS):
                break
            if b.Doom3.FATAL_RE.search(raw):
                why = "the game's log has an ERROR line: " + b.Doom3.FATAL_RE.findall(raw)[-1].strip()[:160]
                break
            if clock.now() - t0 > STUCK_AFTER and t.stuck_at_menu(raw):
                why = t.stuck_at_menu(raw)[0] + " - at its menu, start-up commands not run"
                break
            if not set(pids) & set(await doom3_pids(box)):
                why = "DOOM3.exe ended before its screenshots were taken"
                break
        if fb_due:
            rec["fbshot"] = {"skipped": "the second screenshot never came: no fbshot"}
        rec["shots_wait_s"] = round(clock.now() - t0)
        say(rec, f"{len(new)} of {len(WAITS)} screenshot(s) {rec['shots_wait_s']} s after the launch"
            + (f" - {why}" if why else ""))
        t1 = clock.now()
        while not why and clock.now() - t1 < END_WAIT and not b.Doom3.DOOM3_FPS_RE.search(raw):
            await clock.sleep(15)
            raw = ((await box.download(QLOG)) or b"").decode("latin-1")
        m = None
        for m in b.Doom3.DOOM3_FPS_RE.finditer(raw):
            pass
        rec["frames_line"] = m.group(0) if m else None
        rec["gl_version"] = (re.findall(r"GL_VERSION:\s*(.+)", raw) or [None])[-1]
        rec["active"] = re.findall(r"(\w+) path ENABLED \(ACTIVE\)", raw)
        rec["render_system"] = re.findall(r"using (\w+) renderSystem", raw)
        (out / f"{a.tag}_qconsole.log").write_text(raw.replace("\r\n", "\n"), encoding="latin-1")
        say(rec, f"game log: {rec['frames_line'] or 'NO frames-rendered line'}; GL_VERSION {rec['gl_version']}; "
            f"ACTIVE {rec['active']}; renderSystem {rec['render_system']}")
        for k, n in enumerate(new[:len(WAITS)]):
            data = await box.download(SHOTDIR + "\\" + n)
            if not data:
                say(rec, f"!!! {n} could not be downloaded")
                continue
            img = Image.open(io.BytesIO(data))
            dst = out / f"{a.tag}_{W}x{H}_{k}.png"
            img.convert("RGB").save(dst, optimize=True)
            await box.cmd(f"DELETE {SHOTDIR}\\{n}")
            gone = await box.download(SHOTDIR + "\\" + n) is None
            rec["shots"].append({"frame": frames()[k], "tga": n, "png": dst.name, "size": list(img.size),
                                 "deleted_on_box": gone})
            say(rec, f"{dst.name}: demo frame {frames()[k]}, {img.size[0]}x{img.size[1]}"
                + ("" if gone else f" - !!! {n} NOT deleted on the box"))
        closed = await close(box, pids, clock, rec)
        if len(rec["shots"]) == len(WAITS) and rec["frames_line"] and closed and not why:
            rc = 0
    finally:
        if pids and not closed:
            try:
                left = set(pids) & set(await doom3_pids(box))
                if left:
                    say(rec, f"!!! leaving: DOOM3.exe {sorted(left)} still runs - one WM_CLOSE by pid, never forced")
                    for p in sorted(left):
                        await box.exec_(f"cmd /c taskkill /pid {p} 2>&1", timeout=30)
            except Exception as e:                      # noqa: BLE001 - said; the put-back handles it
                say(rec, f"!!! the closing WM_CLOSE could not be sent ({type(e).__name__})")
        try:
            await box.cmd(f"DELETE {BAT}")
        except Exception:                               # noqa: BLE001
            pass
    if closed:
        state, said, _ = await t.ensure_key(box, f"AFTER THE {a.tag.upper()} SHOT CLOSE")
        rec["key_after"] = {"state": state, "said": said}
        if state == "failed":
            say(rec, f"!!! the close left base\\doomkey without its key and it could NOT be put back: {said}")
            rc = 1
        icdlog = await box.download(ICDLOG)
        (out / f"{a.tag}_retrogl.log").write_bytes(icdlog or b"")
        lines = (icdlog or b"").decode("latin-1").splitlines()
        rec["icd_log_lines"] = len(lines)
        nv = [ln for ln in lines if ln.startswith(("nv10: mode", "nv10: ratio mode", "nv10 memo", "nv10 totals:",
                                                   "nv10 p4:", "nv10 ratio:"))]
        for ln in nv[-7:]:
            say(rec, "  " + ln[:200])
        if not icdlog:
            say(rec, f"!!! no {ICDLOG} after the close")
            rc = 1
    return rc, rec


async def fbshot(box, out, tag, rec):
    info = last_json(await box.exec_(f"{VCRCTL} info", timeout=60))
    diag = diag_values((await box.cmd(f"REGREAD HKLM {DIAG}"))[1])
    why = fb_safe(info, diag)
    res = {"info_flags": (info or {}).get("flags"),
           "diag": {k: (diag or {}).get(k) for k in ("SliAA", "SliAALive", "ClutRead")}}
    if why:
        res["skipped"] = why
        (out / f"{tag}_fbshot.json").write_text(json.dumps(res, indent=1))   # memosum.py reports why
        say(rec, f"fbshot SKIPPED: {why}")
        return res
    shot = last_json(await box.exec_(f"{VCRCTL} fbshot {FBBMP} --clut", timeout=150))
    res["fbshot"] = shot
    res["verdict"] = fb_verdict(shot)
    data = await box.download(FBBMP)
    if data and data[:2] == b"BM":
        from PIL import Image
        bmp = out / f"{tag}_fbshot.bmp"
        bmp.write_bytes(data)
        Image.open(bmp).save(out / f"{tag}_fbshot.png", optimize=True)
        bmp.unlink()
        res["png"] = f"{tag}_fbshot.png"
    else:
        res["png"] = None
    await box.cmd(f"DELETE {FBBMP}")
    res["bmp_deleted_on_box"] = await box.download(FBBMP) is None
    (out / f"{tag}_fbshot.json").write_text(json.dumps(res, indent=1))
    say(rec, f"fbshot: {res['verdict']}; PNG {res['png'] or 'NONE'}"
        + ("" if res["bmp_deleted_on_box"] else f" - !!! {FBBMP} NOT deleted on the box"))
    return res


async def close(box, pids, clock, rec):
    """WM_CLOSE to our DOOM3.exe by pid, never forced; True when it is gone within CLOSE_WAIT s"""
    for p in pids:
        await box.exec_(f"cmd /c taskkill /pid {p} 2>&1", timeout=30)
    t0 = clock.now()
    while clock.now() - t0 < CLOSE_WAIT:
        await clock.sleep(3)
        if not set(pids) & set(await doom3_pids(box)):
            rec["closed"] = f"WM_CLOSE, gone in {round(clock.now() - t0)} s"
            say(rec, f"closed: {rec['closed']}")
            return True
    rec["closed"] = f"STILL RUNNING {CLOSE_WAIT} s after WM_CLOSE - NOT forced"
    say(rec, f"!!! {rec['closed']}: run_step.sh's put-back waits for it (games_gone.py) before any ICD is touched")
    return False


def plan(a):
    print(f"d3shots_memo.py plan for arm {a.arm} (tag {a.tag}) - nothing below is sent")
    print(f"  refuse unless: no DOOM3.exe runs; {SYS_ICD} md5 is {WANT_ICD}; the CD key is intact or put back")
    print(f"  read {SHOTDIR} (the TGAs there stay); DELETE {ICDLOG} and {QLOG}, read back absent")
    print(f"  UPLOAD {SPEC} (the bench's marker) and {BAT}:")
    for ln in shot_bat(a.arm).splitlines():
        print("    | " + ln)
    print(f"  LAUNCH {BAT}; the DOOM3.exe that appears is the one closed later (by pid)")
    print(f"  poll every {POLL} s, up to {SHOTS_WAIT} s, for {len(WAITS)} new TGA(s) = demo frames {frames()}")
    if a.fbshot:
        print(f"  after screenshot {FB_AFTER}: vcrctl info (flags 0x2000) + REGREAD Diag (SliAA 0, SliAALive 0), "
              f"then EXEC {VCRCTL} fbshot {FBBMP} --clut, DOWNLOAD, PNG, DELETE")
    print(f"  wait up to {END_WAIT} s for 'frames rendered in'; download each new TGA as PNG, DELETE it on the box")
    print(f"  taskkill /pid <pid> (WM_CLOSE, no /f), up to {CLOSE_WAIT} s, never forced; DELETE {BAT}")
    print(f"  the CD key again; DOWNLOAD {ICDLOG} -> {a.tag}_retrogl.log")
    return 0


# --------------------------------------------------------------------------------------------- #
# --selftest: the whole flow against a simulated box (no socket, no subprocess)

class FakeClock:
    def __init__(self, box):
        self.t, self.box = 0.0, box

    def now(self):
        return self.t

    async def sleep(self, s):
        self.t += s
        self.box.tick(self.t)


class FakeBox:
    """files, processes and a DOOM 3 that plays demo1 at ~10 fps once launched"""

    def __init__(self, icd=b"S4", aa_live=0, clutread=True, close_s=8, stuck=False, old_tgas=1, mode="ratio", memo=0):
        from PIL import Image
        self.files = {SYS_ICD.lower(): icd, SYS_GLIDE.lower(): b"glide"}
        for i in range(old_tgas):
            self.files[(SHOTDIR + rf"\shot{i:05d}.tga").lower()] = b"old"
        self.diag = {"SliAA": 0, "SliAALive": aa_live, "ClutRead": 1 if clutread else 0}
        self.clutread, self.close_s, self.stuck, self.mode, self.memo = clutread, close_s, stuck, mode, memo
        self.sent, self.procs, self.t, self.launched, self.close_at = [], [], 0.0, None, None
        buf = io.BytesIO()
        Image.new("RGB", (W, H), (40, 60, 80)).save(buf, format="TGA")
        self.tga = buf.getvalue()
        buf = io.BytesIO()
        Image.new("RGB", (W, H), (10, 20, 30)).save(buf, format="BMP")
        self.bmp = buf.getvalue()
        self.next_shot = old_tgas

    def tick(self, t):
        self.t = t
        if self.launched is None:
            return
        el = t - self.launched
        if el >= 10 and not self.procs and self.close_at is None:
            self.procs = [{"pid": 4242, "name": "DOOM3.exe"}]
        log = ("--- Common Initialization Complete ---\n"
               + ("" if self.stuck else "GL_VENDOR: Brian Paul\nGL_VERSION: 1.2 Mesa 6.2.2 [voodoo-cleanroom 0.1.111-nv10memo]\n"
                  "...using GL_NV_register_combiners\nNV10 path ENABLED (ACTIVE)\nusing NV10 renderSystem\n"))
        if not self.stuck and self.procs:
            shot_at = [60 + f / 10 for f in frames()]
            while len([1 for s in shot_at if s <= el]) > self.next_shot - self.old:
                self.files[(SHOTDIR + rf"\shot{self.next_shot:05d}.tga").lower()] = self.tga
                self.next_shot += 1
            if el >= 60 + 2148 / 10:
                log += "2148 frames rendered in 214.8 seconds = 10.0 fps\n"
        if self.procs:
            self.files[QLOG.lower()] = log.encode()
        if self.close_at is not None and t >= self.close_at and self.procs:
            self.procs = []
            m = self.mode.encode()
            self.files[ICDLOG.lower()] = (b"nv10: mode " + m + b", scope DOOM3.exe (in RETROGL_EMULATE's scope) - "
                                          b"GL_NV_register_combiners ADVERTISED.\nnv10 memo: RETROGL_NV10MEMO=" + str(self.memo).encode()
                                          + b" (fxnvmatch.h) - ...\nnv10 totals: RETROGL_NV10=" + m
                                          + b" (S4) - 9 draw(s) under combiners\nnv10 memo totals: RETROGL_NV10MEMO=" + str(self.memo).encode()
                                          + b" - 0 of the classifier's 9 lookup(s)\n"
                                          + (b"nv10 ratio: P4 render starts ... Not drawn: culled calls 1\n"
                                             if self.mode == "ratio" else b""))

    async def cmd(self, command, timeout=60.0):
        self.sent.append(command)
        verb, _, arg = command.partition(" ")
        if verb == "PROCLIST":
            return 0, json.dumps(self.procs)
        if verb == "DIRLIST":
            pre = arg.lower().rstrip("\\") + "\\"
            names = [k[len(pre):] for k in self.files if k.startswith(pre) and "\\" not in k[len(pre):]]
            return (0, json.dumps([{"name": n} for n in names])) if names else (1, "ERR path not found")
        if verb == "DELETE":
            return (0, "OK") if self.files.pop(arg.lower(), None) is not None else (1, "ERR not found")
        if verb == "REGREAD":
            return 0, json.dumps({"values": [{"name": k, "data": v} for k, v in self.diag.items()]})
        if verb == "LAUNCH":
            self.launched = self.t
            self.old = self.next_shot
            return 0, json.dumps({"pid": 1000})
        return 1, "ERR unknown"

    async def text(self, command, timeout=60.0):
        st, out = await self.cmd(command, timeout)
        if st != 0:
            raise b.RetroProtocolError(out)
        return out

    async def exec_(self, cmdline, timeout=90.0):
        self.sent.append("EXEC " + cmdline)
        if "taskkill" in cmdline:
            if "/pid 4242" in cmdline and self.procs and self.close_at is None and self.close_s is not None:
                self.close_at = self.t + self.close_s
            return "SUCCESS: Sent termination signal to the process with PID 4242.\r\n"
        if cmdline.endswith(" info"):
            return json.dumps({"cmd": "info", "flags": 0xAF90 if self.clutread else 0x8F90}) + "\r\n"
        if " fbshot " in cmdline:
            self.files[FBBMP.lower()] = self.bmp
            return "reading...\r\n" + json.dumps({"cmd": "fbshot", "ok": True, "gate": "ok", "flips": 140,
                                                  "sli_chips": 4, "cfgAALfbCtrl": "00000000",
                                                  "tc_clut_applied": True, "tc_clut_kind": "identity"}) + "\r\n"
        return ""

    async def upload(self, path, data):
        self.files[path.lower()] = data.encode("ascii") if isinstance(data, str) else bytes(data)

    async def download(self, path):
        return self.files.get(path.lower())


def selftest(work):
    import types
    bad = []

    def check(what, cond):
        if not cond:
            bad.append(what)

    S4 = b"S4"
    want = WANT_ICD
    real_md5 = globals()["md5"]
    globals()["md5"] = lambda d: want if d == S4 else real_md5(d)
    state = {"key": "intact"}

    async def fake_key(self, box, when):
        return state["key"], r"C:\Games\Doom3\base\doomkey (selftest: never read)", None
    real_key = b.Doom3.ensure_key
    b.Doom3.ensure_key = fake_key
    work = Path(work)
    if work.exists():
        shutil.rmtree(work)
    try:
        def run(box, arm="M", tag="m", fb=False, key="intact"):
            state["key"] = key
            out = work / f"{tag}_{len(list(work.glob('*')))}"
            out.mkdir(parents=True)
            a = types.SimpleNamespace(arm=arm, tag=tag, fbshot=fb)
            buf = io.StringIO()
            old = sys.stdout
            sys.stdout = buf
            try:
                rc, rec = asyncio.run(shoot(box, a, out, FakeClock(box)))
            finally:
                sys.stdout = old
            return rc, rec, out

        def no_force(box, what):
            sent = " | ".join(box.sent)
            check(f"{what}: never forced (no /f) and never by image name (no /im)",
                  "/f" not in sent and "/im" not in sent.lower())

        # 1. arm M, everything as planned, with an fbshot (the option kept from S6)
        box = FakeBox(memo=1)
        rc, rec, out = run(box, fb=True)
        check("good M: exit 0", rc == 0)
        check("good M: five PNGs at the five frames",
              [s["frame"] for s in rec["shots"]] == [300, 900, 1500, 1800, 2100]
              and all((out / f"m_640x480_{k}.png").is_file() for k in range(5)))
        check("good M: only the new TGAs deleted, the old one kept",
              (SHOTDIR + r"\shot00000.tga").lower() in box.files
              and not any(k.endswith(".tga") and box.files[k] == box.tga for k in box.files))
        check("good M: the fbshot taken, PNG kept, BMP deleted on the box",
              (rec.get("fbshot") or {}).get("png") == "m_fbshot.png" and (out / "m_fbshot.png").is_file()
              and not (out / "m_fbshot.bmp").exists() and FBBMP.lower() not in box.files)
        check("good M: the fbshot verdict is ok", str((rec.get("fbshot") or {}).get("verdict", "")).startswith("ok"))
        check("good M: the bat deleted, the logs kept", BAT.lower() not in box.files
              and (out / "m_retrogl.log").stat().st_size > 0 and (out / "m_qconsole.log").is_file())
        check("good M: closed by WM_CLOSE", str(rec.get("closed", "")).startswith("WM_CLOSE"))
        check("good M: the ICD and qconsole logs deleted before the launch",
              box.sent.index(f"DELETE {ICDLOG}") < box.sent.index(f"LAUNCH {BAT}"))
        no_force(box, "good M")
        # 2. the system ICD is not 0.1.111-nv10memo's: refused before anything is staged
        box = FakeBox(icd=b"0.1.100")
        rc, rec, out = run(box)
        check("wrong ICD: exit 1, nothing launched or uploaded",
              rc == 1 and not any(s.startswith("LAUNCH") for s in box.sent) and BAT.lower() not in box.files)
        # 3. DOOM 3 already running: refused
        box = FakeBox()
        box.procs = [{"pid": 77, "name": "DOOM3.exe"}]
        rc, rec, out = run(box)
        check("DOOM 3 running: exit 1, nothing launched", rc == 1 and not any(s.startswith("LAUNCH") for s in box.sent))
        # 4. multi-chip AA live: the fbshot skipped, the shots still taken, exit 0
        box = FakeBox(aa_live=1)
        rc, rec, out = run(box, fb=True)
        check("AA live: fbshot skipped and said", "SliAALive" in str((rec.get("fbshot") or {}).get("skipped", ""))
              and not any(" fbshot " in s for s in box.sent))
        check("AA live: the shots still taken, exit 0", rc == 0 and len(rec["shots"]) == 5)
        fbj = out / "m_fbshot.json"
        check("AA live: m_fbshot.json records why it was skipped",
              fbj.is_file() and "SliAALive" in json.loads(fbj.read_text()).get("skipped", ""))
        # 5. ClutRead not armed: skipped
        box = FakeBox(clutread=False)
        rc, rec, out = run(box, fb=True)
        check("no ClutRead: fbshot skipped", "ClutRead" in str((rec.get("fbshot") or {}).get("skipped", ""))
              and not any(" fbshot " in s for s in box.sent))
        # 6. arm O: no fbshot asked, the arm's knobs in the batch
        box = FakeBox(memo=0)
        rc, rec, out = run(box, arm="O", tag="o", fb=False)
        bat = shot_bat("O")
        check("O: exit 0, no fbshot", rc == 0 and "fbshot" not in rec and not any(" fbshot " in s for s in box.sent))
        check("O: the batch sets RETROGL_NV10MEMO=0 once and RETROGL_NV10=ratio",
              "\r\nset RETROGL_NV10MEMO=0\r\n" in bat and bat.count("RETROGL_NV10MEMO") == 1
              and "\r\nset RETROGL_NV10=ratio\r\n" in bat and "+set r_renderer nv10" in bat)
        # 7. a game that does not close: not forced, exit 1
        box = FakeBox(close_s=None)
        rc, rec, out = run(box)
        check("no close: exit 1, said, not forced", rc == 1 and "NOT forced" in str(rec.get("closed")))
        no_force(box, "no close")
        # 8. stuck at its menu (no key): stopped early, closed, exit 1
        box = FakeBox(stuck=True)
        rc, rec, out = run(box)
        check("stuck: exit 1, said", rc == 1 and any("start-up commands not run" in s for s in rec["said"]))
        check("stuck: stopped soon after the stuck check began, not after the 1500 s",
              STUCK_AFTER <= rec.get("shots_wait_s", 10 ** 6) <= STUCK_AFTER + 2 * POLL)
        # 9. the key cannot be put back: refused
        box = FakeBox()
        rc, rec, out = run(box, key="failed")
        check("key failed: exit 1, nothing launched", rc == 1 and not any(s.startswith("LAUNCH") for s in box.sent))
        # the batch itself
        bc = shot_bat("M")
        for need in ("set SSTH3_SLI_AA_CONFIGURATION=5\r\n", "set FX_GLIDE_SWAPINTERVAL=0\r\n",
                     "set RETROGL_NV10=ratio\r\n", "set RETROGL_NV10MEMO=1\r\n", "+set r_swapInterval 0", "+set r_customWidth 640",
                     "+set image_useNormalCompression 1", "+set r_renderer nv10", "+gfxInfo",
                     "+timedemo demo1 +wait 300 +screenshot +wait 600 +screenshot +wait 600 +screenshot "
                     "+wait 300 +screenshot +wait 300 +screenshot\r\n"):
            check(f"M batch has {need.strip()!r}", need in bc)
        check("M batch: no usecache, RETROGL_NV10= and RETROGL_NV10MEMO= set once each", "usecache" not in bc
              and bc.count("RETROGL_NV10=") == 1 and bc.count("RETROGL_NV10MEMO=") == 1 and "RETROGL_PROF" not in bc)
        check("M batch: r_skipSpecular stated 0", "+set r_skipSpecular 0" in bc)
        bd = shot_bat("O")
        check("O and M batches differ only in the memo switch",
              bd.replace("RETROGL_NV10MEMO=0", "RETROGL_NV10MEMO=1") == bc)
        # 10. arm O again under the control's tag: the ratio and memo lines kept in the ICD log
        box = FakeBox(memo=0)
        rc, rec, out = run(box, arm="O", tag="o2")
        check("o2: exit 0, five shots under its own tag", rc == 0 and len(rec["shots"]) == 5
              and all((out / f"o2_640x480_{k}.png").is_file() for k in range(5)))
        check("o2: the ICD log's ratio and memo lines said", any("nv10 ratio:" in s for s in rec["said"])
              and any("nv10 memo totals: RETROGL_NV10MEMO=0" in s for s in rec["said"]))
        no_force(box, "o2")
        # 11. a system ICD whose md5 only STARTS with this step's: refused (the whole md5 is compared)
        box = FakeBox(icd=b"prefix")
        globals()["md5"] = lambda d: (want[:8] + "f" * 24) if d == b"prefix" else (want if d == S4 else real_md5(d))
        rc, rec, out = run(box)
        check("an md5 matching only in its first 8: refused", rc == 1 and not any(s.startswith("LAUNCH") for s in box.sent))
        globals()["md5"] = lambda d: want if d == S4 else real_md5(d)
        check("frames", frames() == [300, 900, 1500, 1800, 2100])
        check("fb_verdict palette", fb_verdict({"ok": True, "tc_clut_applied": True, "tc_clut_kind": "palette"}).startswith("!!!"))
        check("fb_safe absent Diag values refuse", fb_safe({"flags": 0x2000}, {}) is not None)
    finally:
        b.Doom3.ensure_key = real_key
        globals()["md5"] = real_md5
        shutil.rmtree(work, ignore_errors=True)
    for x in bad:
        print(f"!!! {x}")
    print(f"SELFTEST {'ok' if not bad else 'FAILED'} ({len(bad)} problem(s); 11 simulated runs)")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--arm", choices=("O", "M"))
    ap.add_argument("--tag")
    ap.add_argument("--out", default=str(HERE / "shots"))
    ap.add_argument("--host", default=HOST)
    ap.add_argument("--fbshot", action="store_true", help="one vcrctl fbshot --clut after screenshot 2")
    ap.add_argument("--plan", action="store_true", help="print the batch and the steps; no box")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--work", default=str(HERE / "dryrun" / "d3shots_selftest"))
    a = ap.parse_args()
    if a.selftest:
        return selftest(a.work)
    if not a.arm or not a.tag:
        ap.error("--arm and --tag are needed")
    if a.plan:
        return plan(a)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    try:
        rc, rec = asyncio.run(shoot(b.Box(a.host), a, out, Clock()))
    except (OSError, asyncio.TimeoutError, TimeoutError) as e:
        print(f"!!! the agent did not answer ({type(e).__name__}: {e})")
        return 2
    rec["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    rec["exit"] = rc
    (out / f"{a.tag}_run.json").write_text(json.dumps(rec, indent=1))
    print(f"d3shots_memo {a.tag}: exit {rc} -> {out}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
