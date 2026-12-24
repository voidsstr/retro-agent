#!/usr/bin/env python3
r"""icdpick_oos.py - for one step of the OUT-OF-SAMPLE PGO step on .124: which ICD would v56k_bench (or
v56k_shots, for the Quake II pictures) stage, and would its downgrade guard let it? (clean-room lane,
2026-12-24.) Run under ../icd0106/checks/guard.py in the step's dry run: it imports v56k_bench and
v56k_shots and reads files, nothing else. A copy of the in-sample step's checks/icdpick.py
(perf_1223/icd0106pgo) with two arms instead of three - A, plain 0.1.106 (8b5f1da7), and B, the in-sample
step's PGO+LTO build 0.1.106-pgo124h (5599d4d2), both the copies run_step.sh puts in this folder - the
plan of checks/mkcells_oos.py, ONE start state (box_state.py's: ICD 0.1.100 in system32 and beside
Quake II and III), Quake II picture steps, and the S6a step's checks of the build that drew
(perf_1223/icdnv10s6a/icdpick_s6a.py) added to --list. Every other line of the logic is the original's.

    V56K_CLEANROOM_ICD=<dll> [V56K_ALLOW_ICD_DOWNGRADE=1] python3 ../icd0106/checks/guard.py \
        checks/icdpick_oos.py <step> <arm A|B> [<title>]
    python3 checks/icdpick_oos.py --list    every step in order, whether it needs the allow, and the
                                            bench's checks of the build that drew; ends "ICD PICK: ok"

<step> is <round>/<piece> of checks/mkcells_oos.py (pieces_<round>.txt: one v56k_aa_round invocation
each), shot:<label> (a trishot.py frame, with its title, quake3 or rtcw) or q2shot:<label> (a
v56k_shots.py Quake II frame, q2shot.py). A suffixed build (0.1.106-pgo124h) is one the bench's guard
never compares (v56k_bench._ver_tuple: None), staged or found. It prints the path v56k_bench resolved
from V56K_CLEANROOM_ICD (the variable, else this checkout's voodoo-cleanroom/out build - which the step
must never stage), its md5 and the build tag the bench reads from it. Then it REPLAYS the step up to
that point on a simulated box: restore_icd.py putting the arm in system32 before every Serious Sam
round (no guard there), every cell and every picture staging its arm through the bench's own
stage_icd (v56k_shots' Quake II class inherits the bench's). The step itself then runs through that
real stage_icd - so its real guard_icd_downgrade, with this process's environment - on that box. The
guard compares the build to stage with the newest voodoo-cleanroom build on the paths it reads: the
game-local copy and the system ICD for Quake II/III, the system ICD for RtCW and DOOM 3. Serious Sam
stages nothing (its arm is restore_icd.py's).

Exit 1 when: V56K_CLEANROOM_ICD is unset; its md5 or build tag is not the arm's; the arm or title is not
the step's in the plan; a stage would be REFUSED with the environment as given; or
V56K_ALLOW_ICD_DOWNGRADE=1 is set and no stage of the step needs it (the guard off for nothing) - so
run_step.sh's ALLOW (empty) is exact. --list exits 1 when a step needs the allow, or a check of the
build that drew is not the expected answer.
"""
import asyncio
import hashlib
import importlib.util
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GATE = HERE.parent
REPO = HERE.parents[5]
sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
sys.path.insert(0, str(HERE))
import v56k_bench as b  # noqa: E402
import mkcells_oos as mk  # noqa: E402

ARMS = {"A": (GATE / "opengl32_retail_v0.1.106-plain_8b5f1da7.dll", "8b5f1da7", "0.1.106"),
        "B": (GATE / "opengl32_retail_v0.1.106-pgo124h_5599d4d2.dll", "5599d4d2", "0.1.106-pgo124h")}
START = "0.1.100"            # box_state.py's ICD: system32 and beside Quake II and III
# the step's frozen frames, in run order: (step, arm, trishot --title or None for a Quake II frame) -
# run_step.sh's shot and q2shot lines
SHOTS = (("shot:q3a640", "A", "quake3"), ("shot:q3b640", "B", "quake3"), ("shot:q3a640r", "A", "quake3"),
         ("shot:rta640", "A", "rtcw"), ("shot:rtb640", "B", "rtcw"), ("shot:rta640r", "A", "rtcw"),
         ("shot:q3a640L", "A", "quake3"), ("shot:q3b640L", "B", "quake3"),
         ("q2shot:q2a", "A", None), ("q2shot:q2b", "B", None), ("q2shot:q2ar", "A", None),
         ("q2shot:q2aL", "A", None))
REG = "    DLL    REG_SZ    retroicd.dll\r\n"
SYS = b.SYSTEM_ICD_DLL.lower()
LOCALS = (r"c:\games\quake2complete\retrogl.dll", r"c:\games\quake3-teamarena\retrogl.dll")
_SHOTS_MOD = None


def shots_module():
    """v56k_shots, loaded under its own name (its import runs its own copy of v56k_bench - _load_bench -
    which takes sys.modules["v56k_bench"]; this file's `b` stays the module it imported)"""
    global _SHOTS_MOD
    if _SHOTS_MOD is None:
        spec = importlib.util.spec_from_file_location("v56k_shots_icdpick_oos",
                                                      REPO / "scripts" / "benchmarks" / "v56k_shots.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _SHOTS_MOD = mod
    return _SHOTS_MOD


class FakeBox:
    """The files the guard and stage_icd read and write, in memory; every other command answers nothing
    (and `reg query` the registration RtCW's and DOOM 3's stage checks)."""

    def __init__(self, files):
        self.files = dict(files)

    async def download(self, path):
        return self.files.get(path.lower())

    async def upload(self, path, data):
        self.files[path.lower()] = bytes(data)

    async def exec_(self, cmd, *a, **k):
        return REG if "reg query" in cmd else ""


def stages(cells, step=None, title=None):
    """the titles a step stages, in order: one entry per stage_icd call"""
    if step and step.startswith("q2shot:"):
        t = shots_module().Q2ShotRetrogl()
        return [t, t]                       # v56k_shots capture(): stage_icd(), then prepare()'s identify()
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
    """[(step, arm, title or None, restore_icd.py first?, cells)] - the step's order"""
    out = []
    for rnd in mk.ORDER:
        arm = mk.ROUNDS[rnd][0]
        rows = {c[0]: c for c in mk.cells(rnd)}
        for i, (piece, _pr, names) in enumerate(mk.pieces(rnd)):
            out.append((f"{rnd}/{piece}", arm, None, mk.sysicd_first(rnd, i, piece), [rows[n] for n in names]))
    out += [(s, arm, title, False, []) for s, arm, title in SHOTS]
    return out


async def run_stages(box, ts, dll, replay):
    """each stage through its class's own stage_icd, so the guard_icd_downgrade of the module it was
    defined in (v56k_bench, or v56k_shots' own copy of it); the guard's inputs are recorded on the way in
    -> [(tid, {path: version the guard read}, refusal or None, downgrade or None)]. replay: an earlier
    step, for the box state only - V56K_ALLOW_ICD_DOWNGRADE=1, and the arm's build tag staged in place of
    its 3 MB (only the tag matters to the guard). Else the real file, and this process's environment
    untouched."""
    saved_env = os.environ.get("V56K_ALLOW_ICD_DOWNGRADE")
    tag = next((f"[voodoo-cleanroom {v}]".encode() for p, _m, v in ARMS.values() if p == Path(dll)), None)
    if replay:
        os.environ["V56K_ALLOW_ICD_DOWNGRADE"] = "1"
    calls = []
    mods = {}
    for t in ts:
        g = type(t).stage_icd.__globals__
        mods[id(g)] = g
    saved = {k: (g["guard_icd_downgrade"], g["require_icd_build"], g["CLEANROOM_ICD"]) for k, g in mods.items()}

    def spy_for(real_guard):
        async def spy(box_, data, paths, env=os.environ):
            found = {}
            for path in paths:
                have = await box_.download(path)
                found[path] = b.cleanroom_version(have) if have else None
            calls.append((found, b.icd_downgrade(b.cleanroom_version(data), found)))
            return await real_guard(box_, data, paths, env)
        return spy

    for k, g in mods.items():
        g["CLEANROOM_ICD"] = Path(dll)
        g["guard_icd_downgrade"] = spy_for(saved[k][0])
        if replay and tag:
            g["require_icd_build"] = lambda path: tag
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
        for k, g in mods.items():
            g["guard_icd_downgrade"], g["require_icd_build"], g["CLEANROOM_ICD"] = saved[k]
        if saved_env is None:
            os.environ.pop("V56K_ALLOW_ICD_DOWNGRADE", None)
        else:
            os.environ["V56K_ALLOW_ICD_DOWNGRADE"] = saved_env
    return res


def start_box():
    start = f"[voodoo-cleanroom {START}]".encode()
    return FakeBox({SYS: start, **{p: start for p in LOCALS}})


def sys_tag(arm):
    return f"[voodoo-cleanroom {ARMS[arm][2]}]".encode()


def log_with(tag):
    return ("GL_VENDOR: Brian Paul\nGL_RENDERER: Mesa Glide v0.62 Voodoo5 6000 (tm)\n"
            f"GL_VERSION: 1.2 Mesa 6.2.2 [voodoo-cleanroom {tag}]\n")


def drew_checks():
    """the bench's checks of the build that DREW, per arm: cleanroom_tag_in_log must read each arm's tag
    from its GL_VERSION line; RtCW's and DOOM 3's verify_driver (the system-ICD lanes) must accept a log
    naming the staged arm and refuse the other arm and the start state's 0.1.100; Quake II's and III's
    must accept a log naming any voodoo-cleanroom build (they check the lane, the md5 check is
    stage_icd's); icd_downgrade must answer None for B over 0.1.100 and over A, and for A over B (a
    suffixed version never compares). -> [problem]"""
    bad = []
    for arm, (_p, _m, tag) in ARMS.items():
        got = b.cleanroom_tag_in_log(log_with(tag))
        print(f"cleanroom_tag_in_log(GL_VERSION ... [voodoo-cleanroom {tag}]) = {got!r}")
        if got != tag:
            bad.append(f"cleanroom_tag_in_log reads {got!r} for arm {arm}")
        for spec in ("rtcw:retrogl", "doom3:retrogl"):
            tid, _, api = spec.partition(":")
            t = b.TITLES[tid](api)
            t._ver = tag
            other = next(v for a2, (_p2, _m2, v) in ARMS.items() if a2 != arm)
            for logtag, want in ((tag, True), (other, False), (START, False)):
                ok, why = t.verify_driver(log_with(logtag))
                print(f"  {spec} verify_driver (staged {tag}) on a log naming {logtag}: "
                      f"{'accepted' if ok else 'refused: ' + why[:90]}")
                if ok != want:
                    bad.append(f"{spec} verify_driver {'refused' if want else 'accepted'} a log naming {logtag}"
                               f" with {tag} staged")
    for spec in ("quake2:retrogl", "quake3:retrogl", "quake2d2:retrogl"):
        tid, _, api = spec.partition(":")
        t = b.TITLES[tid](api)
        for tag in (ARMS["A"][2], ARMS["B"][2]):
            ok, _why = t.verify_driver(log_with(tag))
            if not ok:
                bad.append(f"{spec} verify_driver refuses a log naming {tag}")
        print(f"  {spec} verify_driver accepts logs naming {ARMS['A'][2]} and {ARMS['B'][2]}: "
              f"{'yes' if not any(spec in x for x in bad) else 'NO'}")
    for new, old in ((ARMS["B"][2], START), (ARMS["B"][2], ARMS["A"][2]), (ARMS["A"][2], ARMS["B"][2])):
        why = b.icd_downgrade(new, {b.SYSTEM_ICD_DLL: old})
        print(f"icd_downgrade({new!r} over {old!r}) = {why!r}")
        if why is not None:
            bad.append(f"icd_downgrade answers {why!r} for {new} over {old}")
    print(f"  (_ver_tuple({ARMS['B'][2]!r}) = {b._ver_tuple(ARMS['B'][2])!r}: a suffixed version never compares)")
    return bad


async def list_all():
    """every step, whether the bench's guard would refuse it without the allow, then the drew checks"""
    box = start_box()
    bad = []
    for s, arm, title, sysfirst, cells in plan():
        if sysfirst:
            box.files[SYS] = sys_tag(arm)
        res = await run_stages(box, stages(cells, s, title), ARMS[arm][0], True)
        need = any(r[3] for r in res)
        print(f"{s} {arm}{' ' + title if title else ''}: {len(res)} stage(s)"
              f"{' (restore_icd.py first)' if sysfirst else ''}, "
              + ("NEEDS V56K_ALLOW_ICD_DOWNGRADE=1" if need else "no allow"))
        if need:
            bad.append(f"{s} needs V56K_ALLOW_ICD_DOWNGRADE=1 - run_step.sh sets it for no step")
    bad += drew_checks()
    for x in bad:
        print(f"!!! {x}")
    print("ICD PICK: " + ("ok - every step stages its arm with the bench's guard on, and the bench checks the"
                          " build that drew" if not bad else f"{len(bad)} problem(s)"))
    return 1 if bad else 0


async def amain(argv):
    if argv[:1] == ["--list"]:
        return await list_all()
    if len(argv) < 2:
        raise SystemExit(__doc__)
    step, arm = argv[0], argv[1]
    title = argv[2] if len(argv) > 2 else None
    if arm not in ARMS:
        raise SystemExit(f"icdpick_oos: arm {arm} is not A or B")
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
        print(f"!!! icdpick_oos: {step} is not a step of the plan")
        return 1
    _s, parm, ptitle, sysfirst, cells = steps[idx]
    if (parm, ptitle) != (arm, title):
        bad.append(f"{step} is arm {parm}{' title ' + ptitle if ptitle else ''} in the plan, not "
                   f"{arm}{' ' + title if title else ''}")
    box = start_box()
    for s2, a2, t2, sf2, c2 in steps[:idx]:            # the box as this step finds it
        if sf2:
            box.files[SYS] = sys_tag(a2)
        await run_stages(box, stages(c2, s2, t2), ARMS[a2][0], True)
    if sysfirst:
        box.files[SYS] = sys_tag(arm)
        print(f"  restore_icd.py puts arm {arm} in system32 first (no guard)")
    print("  the box before it: " + ", ".join(f"{k.rsplit(chr(92), 2)[-2]}\\{k.rsplit(chr(92), 1)[-1]} "
                                                f"{b.cleanroom_version(v) if v else 'absent'}"
                                                for k, v in sorted(box.files.items())))
    allow = os.environ.get("V56K_ALLOW_ICD_DOWNGRADE") == "1"
    res = await run_stages(box, stages(cells, step, title), p, False) if data else []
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
            bad.append(f"{step}: the guard refuses {tid} over {over} - the step would have to set "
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
