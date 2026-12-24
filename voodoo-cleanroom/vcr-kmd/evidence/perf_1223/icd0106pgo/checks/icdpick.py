#!/usr/bin/env python3
r"""icdpick.py - for one step of the ICD 0.1.106 PGO step on .124: which ICD would v56k_bench stage, and
would its downgrade guard let it (clean-room lane, 2026-12-23)? Run under checks/guard.py in the step's
dry run: it imports v56k_bench and reads files, nothing else. A copy of perf_1223/icd0106/checks/icdpick.py
with three arms instead of two - T, the instrumented training build (0.1.106-pgogen, fe275ffe), A, plain
0.1.106 (8b5f1da7), and B, the PGO+LTO build the step trains and builds (0.1.106-pgo124h; its file and
md5 come from the b_arm.txt the build writes: $ICDPGO_B_ARM, default <step folder>/b_arm.txt) - and with
the training round in front of the gate's (checks/mkcells.py). Every other line of the logic is the
original's.

    V56K_CLEANROOM_ICD=<dll> [V56K_ALLOW_ICD_DOWNGRADE=1] [ICDPGO_B_ARM=<b_arm.txt>] python3 checks/guard.py \
        checks/icdpick.py <step> <arm T|A|B> [<title>] --state 0100|0104
    python3 checks/icdpick.py --list [--state 0100|0104]   every step in order, and whether it needs the allow

<step> is <round>/<piece> of checks/mkcells.py (pieces_<round>.txt: one v56k_aa_round invocation each)
or shot:<label> (with the shot's trishot title, quake3 or rtcw). A suffixed build (0.1.106-pgogen,
0.1.106-pgo124h) is one the bench's guard never compares (v56k_bench._ver_tuple: None), staged or found. It prints the path v56k_bench resolved
from V56K_CLEANROOM_ICD (the variable, else this checkout's voodoo-cleanroom/out build - which the gate
must never stage), its md5 and the build tag the bench reads from it. Then it REPLAYS the gate up to the
step on a simulated box: the start state's ICD as the system ICD and as Quake II's and Quake III's
game-local retrogl.dll; restore_icd.py putting the arm in system32 before every Counter-Strike and TSE
round and before the training round's TSE and Counter-Strike cells (no guard there); after the training
round, restore_icd.py --local putting the start state's ICD back (system ICD and both game-local copies); every cell and every shot staging its arm through the bench's own stage_icd.
The step itself then runs through the bench's real stage_icd - so its real guard_icd_downgrade, with
this process's environment - on that box. The guard compares the build to stage with the newest
voodoo-cleanroom build on the paths it reads: the game-local copy and the system ICD for Quake II/III,
the system ICD for RtCW and DOOM 3. Counter-Strike and TSE stage nothing (their arm is restore_icd.py's).

Exit 1 when: V56K_CLEANROOM_ICD is unset; its md5 or build tag is not the arm's; the arm or title is not
the step's in the plan; a stage would be REFUSED with the environment as given (the gate must set
V56K_ALLOW_ICD_DOWNGRADE=1 for that step); or V56K_ALLOW_ICD_DOWNGRADE=1 is set and no stage of the step
needs it (the guard off for nothing). So the gate's list of steps that set it (run_gate.sh ALLOW) is
exact; --list prints the list the replay derives.
"""
import asyncio
import hashlib
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GATE = HERE.parent
REPO = HERE.parents[5]
sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
sys.path.insert(0, str(HERE))
import v56k_bench as b  # noqa: E402
import mkcells  # noqa: E402

B_TAG = "0.1.106-pgo124h"        # run_step.sh: pgo_build.sh use <profile> pgo124h (PGO_HOTALL=1)


def read_b_arm(path):
    """b_arm.txt -> (dll Path, md5 first 8, build tag), or None when the file is absent or not whole"""
    p = Path(path)
    if not p.is_file():
        return None
    kv = dict(line.split(" ", 1) for line in p.read_text().splitlines() if " " in line)
    dll, md5, tag = kv.get("dll", "").strip(), kv.get("md5", "").strip(), kv.get("tag", "").strip()
    if not (dll and len(md5) == 32 and tag):
        return None
    return Path(dll), md5[:8], tag


B_ARM_FILE = Path(os.environ.get("ICDPGO_B_ARM") or GATE / "b_arm.txt")
_B = read_b_arm(B_ARM_FILE)
ARMS = {"T": (GATE / "opengl32_retail_v0.1.106-gen_fe275ffe.dll", "fe275ffe", "0.1.106-pgogen"),
        "A": (GATE / "opengl32_retail_v0.1.106-plain_8b5f1da7.dll", "8b5f1da7", "0.1.106"),
        # B: the trained build, known once the step built it; before that only its tag (the replay
        # stages tags, never files, so --list needs no more)
        "B": _B if _B else (GATE / "b_arm.txt:not-built-yet", "????????", B_TAG)}
STATES = {"0100": "0.1.100", "0104": "0.1.104"}
# the gate's frozen frames, in run order: (label, arm, trishot --title) - run_gate.sh's shot lines
SHOTS = (("q3a32", "A", "quake3"), ("q3b32", "B", "quake3"), ("q3a32r", "A", "quake3"),
         ("q3a16", "A", "quake3"), ("q3b16", "B", "quake3"), ("q3a16r", "A", "quake3"),
         ("rta16", "A", "rtcw"), ("rtb16", "B", "rtcw"), ("rta16r", "A", "rtcw"),
         ("q3a32L", "A", "quake3"), ("q3b32L", "B", "quake3"))
REG = "    DLL    REG_SZ    retroicd.dll\r\n"
SYS = b.SYSTEM_ICD_DLL.lower()


class FakeBox:
    """The files the guard and stage_icd read and write, in memory; every other command answers nothing
    (and `reg query` the registration RtCW's stage checks)."""

    def __init__(self, files):
        self.files = dict(files)

    async def download(self, path):
        return self.files.get(path.lower())

    async def upload(self, path, data):
        self.files[path.lower()] = bytes(data)

    async def exec_(self, cmd, *a, **k):
        return REG if "reg query" in cmd else ""


def stages(cells, title=None):
    """the bench titles a step stages, in order: one entry per stage_icd call"""
    if title:
        return [b.TITLES[title]("retrogl")] * 2          # trishot: identify(), then prepare()
    out = []
    for _name, spec, *_ in cells:
        tid, _, api = spec.partition(":")
        t = b.TITLES[tid](api) if api else b.TITLES[tid]()     # as v56k_bench builds it
        if hasattr(t, "stage_icd"):
            out += [t, t]                                   # one bench process a cell: identify, prepare
    return out


def plan():
    """[(step, arm, title or None, restore_icd.py first?, cells)] - the gate's order"""
    out = []
    for rnd in mkcells.ORDER:
        arm = mkcells.ROUNDS[rnd][0]
        rows = {c[0]: c for c in mkcells.cells(rnd)}
        for i, (piece, _pr, names) in enumerate(mkcells.pieces(rnd)):
            out.append((f"{rnd}/{piece}", arm, None, mkcells.sysicd_first(rnd, i, piece),
                        [rows[n] for n in names]))
    out += [(f"shot:{lab}", arm, title, False, []) for lab, arm, title in SHOTS]
    return out


async def run_stages(box, ts, dll, replay):
    """each stage through the bench's own stage_icd, so its own guard_icd_downgrade; the guard's inputs
    are recorded on the way in -> [(tid, {path: version the guard read}, refusal or None, downgrade or None)].
    replay: an earlier step, for the box state only - V56K_ALLOW_ICD_DOWNGRADE=1, and the arm's build tag
    staged in place of its 3 MB (only the tag matters to the guard). Else the real file, and this
    process's environment untouched."""
    b.CLEANROOM_ICD = Path(dll)
    saved_env = os.environ.get("V56K_ALLOW_ICD_DOWNGRADE")
    real_guard, real_build = b.guard_icd_downgrade, b.require_icd_build
    if replay:
        os.environ["V56K_ALLOW_ICD_DOWNGRADE"] = "1"
        tag = next(f"[voodoo-cleanroom {v}]".encode() for p, _m, v in ARMS.values() if p == Path(dll))
        b.require_icd_build = lambda path: tag
    calls = []

    async def spy(box_, data, paths, env=os.environ):
        found = {}
        for path in paths:
            have = await box_.download(path)
            found[path] = b.cleanroom_version(have) if have else None
        calls.append((found, b.icd_downgrade(b.cleanroom_version(data), found)))
        return await real_guard(box_, data, paths, env)

    b.guard_icd_downgrade = spy
    res = []
    try:
        for t in ts:
            n = len(calls)
            refused = None
            try:
                await t.stage_icd(box)
            except b.RetroProtocolError as e:
                refused = str(e)
            found, need = calls[n] if len(calls) > n else ({}, None)
            res.append((t.tid, found, refused, need))
            if refused:
                break
    finally:
        b.guard_icd_downgrade, b.require_icd_build = real_guard, real_build
        if saved_env is None:
            os.environ.pop("V56K_ALLOW_ICD_DOWNGRADE", None)
        else:
            os.environ["V56K_ALLOW_ICD_DOWNGRADE"] = saved_env
    return res


LOCALS = (r"c:\games\quake2complete\retrogl.dll", r"c:\games\quake3-teamarena\retrogl.dll")


def start_box(state):
    start = f"[voodoo-cleanroom {STATES[state]}]".encode()
    return FakeBox({SYS: start, **{p: start for p in LOCALS}})


def put_back(box, state):
    """after the training round: restore_icd.py --local, the start state's ICD everywhere it was"""
    start = f"[voodoo-cleanroom {STATES[state]}]".encode()
    box.files.update({SYS: start, **{p: start for p in LOCALS}})


def after(step_name, box, state):
    """what the step does after a step: the put-back once the training round's last piece ran"""
    if step_name == f"train/{mkcells.pieces('train')[-1][0]}":
        put_back(box, state)


def sys_tag(arm):
    return f"[voodoo-cleanroom {ARMS[arm][2]}]".encode()


async def list_all(state):
    """every step, and whether the bench's guard would refuse it without the allow"""
    box = start_box(state)
    for s, arm, title, sysfirst, cells in plan():
        if sysfirst:
            box.files[SYS] = sys_tag(arm)
        res = await run_stages(box, stages(cells, title), ARMS[arm][0], True)
        need = any(r[3] for r in res)
        print(f"{s} {arm}{' ' + title if title else ''}: {len(res)} stage(s), "
              + ("NEEDS V56K_ALLOW_ICD_DOWNGRADE=1" if need else "no allow"))
        after(s, box, state)


async def amain(argv):
    state = None
    if "--state" in argv:
        i = argv.index("--state")
        state = argv[i + 1] if i + 1 < len(argv) else None
        argv = argv[:i] + argv[i + 2:]
    if argv[:1] == ["--list"]:
        await list_all(state or "0104")
        return 0
    if len(argv) < 2 or state not in STATES:
        raise SystemExit(__doc__)
    step, arm = argv[0], argv[1]
    title = argv[2] if len(argv) > 2 else None
    if arm not in ARMS:
        raise SystemExit(f"icdpick: arm {arm} is not T, A or B")
    if arm == "B" and _B is None:     # printed: checks/guard.py drops a SystemExit's text
        print(f"!!! icdpick: arm B has no build yet ({B_ARM_FILE} absent or not whole)")
        return 1
    bad = []
    p = b.CLEANROOM_ICD
    if not os.environ.get("V56K_CLEANROOM_ICD"):
        bad.append("V56K_CLEANROOM_ICD is not set: the bench would stage this checkout's out/ build")
    data = p.read_bytes() if p.is_file() else b""
    md5 = hashlib.md5(data).hexdigest()
    ver = b.cleanroom_version(data) if data else "absent"
    print(f"v56k_bench CLEANROOM_ICD = {p}")
    print(f"  md5 {md5[:8]}  build tag {ver}")
    if not md5.startswith(ARMS[arm][1]):
        bad.append(f"md5 {md5[:8]}, want arm {arm} {ARMS[arm][1]}")
    if ver != ARMS[arm][2]:
        bad.append(f"build tag {ver}, want arm {arm} {ARMS[arm][2]}")
    steps = plan()
    idx = next((i for i, s in enumerate(steps) if s[0] == step), None)
    if idx is None:
        raise SystemExit(f"icdpick: {step} is not a step of the gate")
    _s, parm, ptitle, sysfirst, cells = steps[idx]
    if (parm, ptitle) != (arm, title):
        bad.append(f"{step} is arm {parm}{' title ' + ptitle if ptitle else ''} in the plan, not "
                   f"{arm}{' ' + title if title else ''}")
    box = start_box(state)
    for _s2, a2, t2, sf2, c2 in steps[:idx]:            # the box as this step finds it
        if sf2:
            box.files[SYS] = sys_tag(a2)
        await run_stages(box, stages(c2, t2), ARMS[a2][0], True)
        after(_s2, box, state)
    if sysfirst:
        box.files[SYS] = sys_tag(arm)
        print(f"  restore_icd.py puts arm {arm} in system32 first (no guard)")
    print("  the box before it: " + ", ".join(f"{k.rsplit(chr(92), 2)[-2]}\\{k.rsplit(chr(92), 1)[-1]} "
                                                f"{b.cleanroom_version(v) if v else 'absent'}"
                                                for k, v in sorted(box.files.items())))
    allow = os.environ.get("V56K_ALLOW_ICD_DOWNGRADE") == "1"
    res = await run_stages(box, stages(cells, title), p, False) if data else []
    needed = False
    if not res:
        print("  no stage: this step's lanes stage no ICD")
    lines = []                                          # [line, times]: one per run of identical stages
    for tid, seen, refused, need in res:
        needed |= bool(need)
        what = ("REFUSED - " + refused) if refused else ("allowed by V56K_ALLOW_ICD_DOWNGRADE=1 (a downgrade)"
                                                         if need else "allowed")
        over = ", ".join(f"{k.rsplit(chr(92), 1)[-1]} {v or 'absent'}" for k, v in seen.items())
        line = f"stage {tid:16s} (the guard reads {over}): {what}"
        if lines and lines[-1][0] == line:
            lines[-1][1] += 1
        else:
            lines.append([line, 1])
        if refused:
            bad.append(f"{step}: the guard refuses {tid} over {over} - the gate must set "
                       "V56K_ALLOW_ICD_DOWNGRADE=1 for this step")
    for line, n in lines:
        print(f"  {line}" + (f"  (x{n})" if n > 1 else ""))
    if allow and not needed:
        bad.append(f"{step}: V56K_ALLOW_ICD_DOWNGRADE=1 is set but no stage needs it - the guard is off for nothing")
    print(f"  V56K_ALLOW_ICD_DOWNGRADE {'=1' if allow else 'unset'}; needed here: {'yes' if needed else 'no'}")
    for x in bad:
        print(f"!!! {x}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(amain(sys.argv[1:])))
