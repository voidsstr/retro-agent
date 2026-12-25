#!/usr/bin/env python3
r"""icdpick_c36.py - for the ICD 0.1.110-c36 step on .124: which ICD would v56k_bench stage, and would its
downgrade guard let it? (clean-room lane, 2026-12-25.) Run under ../../perf_1223/icd0106/checks/guard.py in the
step's dry run: it imports v56k_bench and reads files, nothing else. Adapted from
perf_1224/defer124/checks/icdpick_def.py (a simulated box, every stage through the class's own stage_icd with its
real guard_icd_downgrade), with this step's DLL and plan (checks/mkcells_c36.py plan()):
  C = opengl32_retail_v0.1.110-c36_94245806.dll  the candidate (tag 0.1.110-c36, suffixed: the bench's guard
      never compares it - v56k_bench._ver_tuple None); beside this folder (run_step.sh copies it in)
  P = perf_1219/icd0100/opengl32_retail_v0.1.100.dll  the box's own 0.1.100 (aa5b20e2): only put back

    V56K_CLEANROOM_ICD=<dll> [V56K_ALLOW_ICD_DOWNGRADE=1] \
        python3 .../icd0106/checks/guard.py checks/icdpick_c36.py <step> C
    python3 checks/icdpick_c36.py --list      every step in order, whether it needs the allow, and the bench's
                                              checks of the build that drew; ends "ICD PICK: ok"

<step> is <round>/<cell> (one v56k_aa_round invocation) or shot:<label> (a trishot.py frame). Exit 1 when:
V56K_CLEANROOM_ICD is unset; its md5 or tag is not the step's DLL; the DLL is not the step's in the plan; a
stage would be REFUSED with the environment as given; or V56K_ALLOW_ICD_DOWNGRADE=1 is set and no stage needs
it. --list exits 1 when a step needs the allow, or a check of the build that drew is not the expected answer.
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
import mkcells_c36 as mk  # noqa: E402

EV = REPO / "voodoo-cleanroom" / "vcr-kmd" / "evidence"
ARMS = {"C": (GATE / mk.DLL["C"][0], mk.DLL["C"][1][:8], mk.DLL["C"][2]),
        "P": (EV / "perf_1219" / "icd0100" / mk.DLL["P"][0], mk.DLL["P"][1][:8], mk.DLL["P"][2])}
START = "0.1.100"            # box_state.py's ICD: system32 and beside Quake II and III
REG = "    DLL    REG_SZ    retroicd.dll\r\n"
SYS = b.SYSTEM_ICD_DLL.lower()
LOCALS = (r"c:\games\quake2complete\retrogl.dll", r"c:\games\quake3-teamarena\retrogl.dll")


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


def spec_of(rnd, cell):
    for r, cells in mk.ROUNDS:
        if r == rnd:
            for name, key, _arm, _dll in cells:
                if name == cell:
                    return mk.TITLE[key][0]
    return None


def stages(p):
    """the titles a plan entry stages, in order: one entry per stage_icd call"""
    if p[0] == "shot":
        return [b.TITLES[p[3]]("retrogl")] * 2          # trishot: identify(), then prepare()
    spec = spec_of(p[1], p[2])
    tid, _, api = spec.partition(":")
    t = b.TITLES[tid](api) if api else b.TITLES[tid]()     # as v56k_bench builds it
    return [t, t] if hasattr(t, "stage_icd") else []         # one bench process a cell: identify, prepare


def name_of(p):
    return f"{p[1]}/{p[2]}" if p[0] == "piece" else f"shot:{p[1]}"


async def run_stages(box, ts, dll, replay):
    """each stage through its class's own stage_icd, so the guard_icd_downgrade of the module it was defined
    in; the guard's inputs recorded on the way in -> [(tid, {path: version}, refusal or None, downgrade or
    None)]. replay: an earlier step, for the box state only - V56K_ALLOW_ICD_DOWNGRADE=1 and the DLL's build
    tag staged in place of its 3 MB (only the tag matters to the guard). Else the real file, and this
    process's environment untouched."""
    saved_env = os.environ.get("V56K_ALLOW_ICD_DOWNGRADE")
    tag = next((f"[voodoo-cleanroom {v}]".encode() for p, _m, v in ARMS.values() if p == Path(dll)), None)
    if replay:
        os.environ["V56K_ALLOW_ICD_DOWNGRADE"] = "1"
    calls, mods = [], {}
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


def sys_tag(dll):
    return f"[voodoo-cleanroom {ARMS[dll][2]}]".encode()


def log_with(tag):
    return ("GL_VENDOR: Brian Paul\nGL_RENDERER: Mesa Glide v0.62 Voodoo5 6000 (tm)\n"
            f"GL_VERSION: 1.2 Mesa 6.2.2 [voodoo-cleanroom {tag}]\n")


def drew_checks():
    """the bench's checks of the build that DREW: cleanroom_tag_in_log reads the candidate's tag; RtCW's
    verify_driver (the system-ICD lane) accepts a log naming the staged DLL and refuses the start state's
    0.1.100; Quake II's and III's accept a log naming it; and icd_downgrade answers None for every pair the
    step stages over another -> [problem]"""
    bad = []
    tag = ARMS["C"][2]
    got = b.cleanroom_tag_in_log(log_with(tag))
    print(f"cleanroom_tag_in_log(GL_VERSION ... [voodoo-cleanroom {tag}]) = {got!r}")
    if got != tag:
        bad.append(f"cleanroom_tag_in_log reads {got!r} for C")
    t = b.TITLES["rtcw"]("retrogl")
    t._ver = tag
    for logtag, want in ((tag, True), (START, False), ("0.1.109-border", False)):
        ok, why = t.verify_driver(log_with(logtag))
        print(f"  rtcw:retrogl verify_driver (staged {tag}) on a log naming {logtag}: "
              f"{'accepted' if ok else 'refused: ' + why[:90]}")
        if ok != want:
            bad.append(f"rtcw:retrogl verify_driver {'refused' if want else 'accepted'} a log naming {logtag}"
                       f" with {tag} staged")
    for spec in ("quake2:retrogl", "quake3:retrogl"):
        tid, _, api = spec.partition(":")
        ok, _why = b.TITLES[tid](api).verify_driver(log_with(tag))
        print(f"  {spec} verify_driver accepts a log naming {tag}: {'yes' if ok else 'NO'}")
        if not ok:
            bad.append(f"{spec} verify_driver refuses a log naming {tag}")
    for new, old in ((tag, START), (tag, tag), (START, START)):
        why = b.icd_downgrade(new, {b.SYSTEM_ICD_DLL: old})
        print(f"icd_downgrade({new!r} over {old!r}) = {why!r}")
        if why is not None:
            bad.append(f"icd_downgrade answers {why!r} for {new} over {old}")
    print(f"  (_ver_tuple({tag!r}) = {b._ver_tuple(tag)!r}: a suffixed version never compares)")
    return bad


async def list_all():
    box = start_box()
    bad = []
    for p in mk.plan():
        dll = p[3] if p[0] == "piece" else p[2]
        sysfirst = p[0] == "piece" and p[5]
        if sysfirst:
            box.files[SYS] = sys_tag(dll)
        res = await run_stages(box, stages(p), ARMS[dll][0], True)
        need = any(r[3] for r in res)
        print(f"{name_of(p)} {dll}: {len(res)} stage(s){' (restore_icd.py first)' if sysfirst else ''}, "
              + ("NEEDS V56K_ALLOW_ICD_DOWNGRADE=1" if need else "no allow"))
        if need:
            bad.append(f"{name_of(p)} needs V56K_ALLOW_ICD_DOWNGRADE=1 - run_step.sh sets it for no step")
    bad += drew_checks()
    for x in bad:
        print(f"!!! {x}")
    print("ICD PICK: " + ("ok - every step stages its DLL with the bench's guard on, and the bench checks the"
                          " build that drew" if not bad else f"{len(bad)} problem(s)"))
    return 1 if bad else 0


async def amain(argv):
    if argv == ["--list"]:
        return await list_all()
    if len(argv) != 2 or argv[1] not in ARMS:
        raise SystemExit(__doc__)
    sname, dll = argv
    bad = []
    p = b.CLEANROOM_ICD
    if not os.environ.get("V56K_CLEANROOM_ICD"):
        bad.append("V56K_CLEANROOM_ICD is not set: the bench would stage this checkout's out/ build")
    data = p.read_bytes() if p.is_file() else b""
    md5 = hashlib.md5(data).hexdigest()
    ver = b.cleanroom_version(data) if data else "absent"
    print(f"v56k_bench CLEANROOM_ICD = {p}")
    print(f"  md5 {md5[:8]}  build tag {ver}")
    if not md5.startswith(ARMS[dll][1]):
        bad.append(f"md5 {md5[:8]}, want {dll} {ARMS[dll][1]}")
    if ver != ARMS[dll][2]:
        bad.append(f"build tag {ver}, want {dll} {ARMS[dll][2]}")
    steps = mk.plan()
    idx = next((i for i, s in enumerate(steps) if name_of(s) == sname), None)
    if idx is None:
        print(f"!!! icdpick_c36: {sname} is not a step of the plan")
        return 1
    me = steps[idx]
    pdll = me[3] if me[0] == "piece" else me[2]
    if pdll != dll:
        bad.append(f"{sname} is DLL {pdll} in the plan, not {dll}")
    box = start_box()
    for s2 in steps[:idx]:                              # the box as this step finds it
        d2 = s2[3] if s2[0] == "piece" else s2[2]
        if s2[0] == "piece" and s2[5]:
            box.files[SYS] = sys_tag(d2)
        await run_stages(box, stages(s2), ARMS[d2][0], True)
    if me[0] == "piece" and me[5]:
        box.files[SYS] = sys_tag(dll)
        print(f"  restore_icd.py puts {dll} in system32 first (no guard)")
    print("  the box before it: " + ", ".join(f"{k.rsplit(chr(92), 2)[-2]}\\{k.rsplit(chr(92), 1)[-1]} "
                                                f"{b.cleanroom_version(v) if v else 'absent'}"
                                                for k, v in sorted(box.files.items())))
    allow = os.environ.get("V56K_ALLOW_ICD_DOWNGRADE") == "1"
    res = await run_stages(box, stages(me), p, False) if data else []
    needed = False
    if not res:
        print("  no stage: this step's lane stages no ICD")
    lines = []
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
            bad.append(f"{sname}: the guard refuses {tid} over {over} - the step would have to set "
                       "V56K_ALLOW_ICD_DOWNGRADE=1 for this step")
    for line, n in lines:
        print(f"  {line}" + (f"  (x{n})" if n > 1 else ""))
    if allow and not needed:
        bad.append(f"{sname}: V56K_ALLOW_ICD_DOWNGRADE=1 is set but no stage needs it - the guard is off for nothing")
    print(f"  V56K_ALLOW_ICD_DOWNGRADE {'=1' if allow else 'unset'}; needed here: {'yes' if needed else 'no'}")
    for x in bad:
        print(f"!!! {x}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(amain(sys.argv[1:])))
