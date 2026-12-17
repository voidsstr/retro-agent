#!/usr/bin/env python3
"""ab_check.py - the checks around the asm-vs-C Glide A/B on .124 (run_ab.sh).

Written 2026-12-16 for the asmglide review fixes; its author had NO hardware
access, so the box half (preflight/post) has only run against a fake agent in
tests/python/test_h5_glide_asm_ab.py - never against .124. Second review pass
(same day): the ICD files the round would overwrite, and the profiles' freshness.

  ab_check.py commands  [--games ...] [--cells FILE]
                                              host only: prints every agent
                                              command preflight/post send (all
                                              read-only: REGREAD, EXEC `set`,
                                              DIRLIST, DOWNLOAD), so the lead
                                              sees - or runs by hand - exactly
                                              what is read; run_ab.sh prints it
                                              first
  ab_check.py preflight --host IP --out DIR --icd FILE [--cells FILE] [--allow-icd-restage]
                                              box, read-only
  ab_check.py post      --host IP --out DIR --icd FILE [--cells FILE]
                                              box, read-only
  ab_check.py report    --out DIR --cells FILE [--maplog FILE] [--prof DIR] [--shots DIR]
                        [--exact-shots]       host only

preflight - exit 2 (refuse) when the A/B would not measure what it claims:
  * FX_GLIDE_NO_CPU_EXTENSIONS would be ON in the asm Glide. hwcGetenv
    (minihwc.c) takes the PROCESS ENVIRONMENT first, then HKCU, then HKLM, at
    getRegPath()'s key: SYSTEM\\CurrentControlSet\\Services\\3dfxvs\\Device0\\glide
    when HKLM has 3dfxvs\\Device0, else ...\\banshee\\Device0\\glide. Only a
    REG_SZ value counts, the first REG_SZ found wins (an HKCU "0" hides an
    HKLM "1"), and GLIDE_GETENV turns it on when atol() of it is non-zero. The
    round safe-reboots the box before its cells, so the environment the cells
    inherit is the PERSISTED one (HKCU\\Environment, HKLM\\...\\Session Manager\\
    Environment) - read too, with the agent's current one (EXEC cmd /c set).
    A value that turns it on silently makes every asm cell plain x86, so it
    refuses: any environment value (persisted or the agent's) with a non-zero
    atol(), and the registry value hwcGetenv would return (the first REG_SZ of
    HKCU then HKLM at the chosen key) when its atol() is non-zero. (The
    environment is judged on its own: a "1" there refuses even if the
    registry says "0".) A value Glide does not read here - the other key, not
    REG_SZ, shadowed by an earlier REG_SZ, atol 0 - is a warning. Which key is "here": getRegPath() asks whether HKLM\\...\\3dfxvs\\
    Device0 opens; REGREAD answers TEXT (status 0) with a JSON object when it
    does.
  * system32\\glide3x.dll is not the deployed C build (md5 0fa2da0a...): the C
    arm would measure something else.
  * a glide3x.dll already sits beside a game exe the round runs: the C arm
    (retrogl lanes, system32 Glide) would load it instead.
  * an ICD file the round would OVERWRITE: v56k_bench stages --icd (its
    V56K_CLEANROOM_ICD) over each lane's ICD whenever the md5 differs - Quake
    II/III's game-local retrogl.dll, DOOM 3's system32\\retroicd.dll, the ICD
    of every OpenGL title on the box - and its only guard compares version
    tags (0.1.93 r1 to r10 all say 0.1.93). --allow-icd-restage (run_ab.sh:
    ALLOW_ICD_RESTAGE=1) makes a difference a warning, for a re-stage meant.
  It also records the size of C:\\RETRO_AGENT\\cr\\maplog.txt, so `post` keeps
  only what this round appended, and (--cells) the md5 of each RETROGL_PROF
  file already on the box, so `report --prof` can tell a profile this round
  wrote from one an earlier attempt left there.
post - downloads maplog.txt and keeps this round's part (maplog_ab.txt: the
  asm Glide's "cpu:" lines, one per process, name the routines it installed -
  fork commit c40e526 CPU-PATH), lists the game directories again (a staged
  glide3x.dll left behind is a finding: it would replace system32's in normal
  play), re-reads system32\\glide3x.dll's md5 and every lane's ICD (each must
  now be exactly --icd). Exit 1 on a finding.
report - from the round directory, no box: every cell produced fps; every row's
  glide3x_md5 is its arm's DLL (retrogl: the deployed 0fa2da0a...; allours:
  this directory's glide3x_h5_x86.dll); every cell of a title played the same
  number of demo frames (a timedemo's count is fixed - 1260 Quake III demo
  four, 688 Quake II, 2148 DOOM 3 demo1 in every committed row - so a cell
  that differs was cut short or played something else); the "cpu:" lines cover every asm cell
  and name the 3DNow! routines (the noext cells: plain x86, C texture
  downloads, x87 LFB copies); per title and size the asm mean against the C
  mean and the spread between the C cells; an asm cell more than SUSPECT_GAIN
  faster than C is SUSPECT - the asm grDrawTriangle (xdrawtri.asm) and the
  3DNow! routines skip their work while the context is lost (a window that
  takes the focus mid-cell), which reads as a speed-up with nothing drawn;
  with --prof, the two fetched profiles must hold samples and differ from
  what the box held before the round (preflight's profiles_before), the two
  profiled cells name the routines that ran, and the
  share of every Glide routine that differs between the arms is listed side
  by side - the setup, the triangle arrays, strips/fans, texture downloads
  and _grLfbReadRegionOrigin (MMX in the asm arm) - so a delta can be put
  where it came from; with --shots, the matched frames of the two arms are
  compared pixel by pixel and each is judged identical, ROUNDING or a PROBLEM
  (judge_shots, the tolerance named "asm-rounding": every differing pixel within
  SHOT_ROUNDING_LSB in every channel and at most SHOT_ROUNDING_PPM of the frame's
  pixels is ROUNDING - listed with its count, largest delta and bbox, not a
  finding; --exact-shots, or AB_EXACT_SHOTS=1 in the environment run_ab.sh
  passes on, makes any differing pixel a PROBLEM).
  Exit 0 all checks pass (ROUNDING frames included), 1 a check failed, 3 only
  SUSPECT gains.
"""
import argparse
import asyncio
import csv
import hashlib
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
SECRET = "retro-agent-secret"

DEPLOYED_C_MD5 = "0fa2da0a996f4bb8bb10dd0522aed02f"     # .124 system32\glide3x.dll, fork 104fa84, C setup
ASM_DLL = HERE / "glide3x_h5_x86.dll"


# The two arms are this directory's pair unless the environment names another
# (2026-12-16: perf_1216/glide094/run_ab_094g.sh runs the same A/B on the 094g
# integration pair - both arms carry TLS64-GUARD there): AB_C_MD5 = the C arm's
# system32 glide3x.dll, AB_ASM_DLL = the asm arm's game-local DLL. Read at each
# use, so one import serves both.
def c_md5():
    return (os.environ.get("AB_C_MD5") or DEPLOYED_C_MD5).strip().lower()


def asm_dll():
    return Path(os.environ["AB_ASM_DLL"]) if os.environ.get("AB_ASM_DLL") else ASM_DLL


def c_arm_name():
    return "the C arm's build (AB_C_MD5)" if os.environ.get("AB_C_MD5") else "the deployed C build"
SYSTEM32_GLIDE = r"C:\WINDOWS\system32\glide3x.dll"
MAPLOG = r"C:\RETRO_AGENT\cr\maplog.txt"                  # v56k_bench ALLOURS_MAPLOG
SWITCH = "FX_GLIDE_NO_CPU_EXTENSIONS"
KEY_3DFXVS = r"SYSTEM\CurrentControlSet\Services\3dfxvs\Device0\glide"
KEY_BANSHEE = r"SYSTEM\CurrentControlSet\Services\banshee\Device0\glide"
KEY_3DFXVS_DEV = r"SYSTEM\CurrentControlSet\Services\3dfxvs\Device0"
# where each lane stages its game-local glide3x.dll (v56k_bench: title.root)
GAME_DIRS = {"quake3": r"C:\Games\Quake3-TeamArena", "quake2": r"C:\Games\Quake2Complete",
             "doom3v5": r"C:\Games\Doom3"}
# where each lane stages the ICD (V56K_CLEANROOM_ICD) - and OVERWRITES it whenever the md5
# differs: Quake II/III beside the exe as retrogl.dll (v56k_bench _Cleanroom.stage_icd), DOOM 3
# as the system ICD (Doom3Cleanroom -> RTCWCleanroom.stage_icd). Its only guard,
# guard_icd_downgrade, compares version tags, and every 0.1.93 build r1..r10 says 0.1.93.
SYSTEM_ICD = r"C:\WINDOWS\system32\retroicd.dll"
ICD_PATHS = {"quake3": GAME_DIRS["quake3"] + r"\retrogl.dll",
             "quake2": GAME_DIRS["quake2"] + r"\retrogl.dll",
             "doom3v5": SYSTEM_ICD}
# the agent's frame status bytes (client/retro_protocol.py): REGREAD, DIRLIST
# and EXEC answer TEXT (0), DOWNLOAD answers BINARY (1), a failure ERROR
RESP_OK_TEXT, RESP_OK_BINARY, RESP_ERROR = 0x00, 0x01, 0xFF
# where the environment a process inherits after the round's reboot comes from
ENV_KEYS = (("HKCU", r"Environment"),
            ("HKLM", r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"))
SUSPECT_GAIN = 0.05
# The matched frames (report --shots) are judged by a tolerance with a NAME, which a report
# run with --shots states on its "shots:" line (it reads "shots: EXACT" instead when
# identical frames are demanded). Why a tolerance: the two arms are different code for the
# same work - the asm arm's 3DNow!/MMX routines (__trisetup_3DNow_* and the rest) against
# the C build's compiled C - BOTH in single precision (the C build's floats go through SSE:
# -mfpmath=sse in build-stack.sh), and different code need not agree to the last bit; a
# few pixels one step apart is that signature, where a wrong texel, a moved edge or a bias
# is not. That is the likely reading, not a traced cause: which routine moved the pixels
# measured below has not been found (not xdraw3.asm's PFRCP reciprocals - they are in the
# clip-coordinate paths, and the ICD draws in window coordinates, fxglidew.c).
# Measured on .124, 2026-12-16 (perf_1216/glide094/ab_quake, the first asm-vs-C round on
# silicon): Quake II's matched frame differed in 18 of 307,200 pixels (59 ppm), each
# channel by at most 1, all on one small distant model; Quake III's in none. A frame is
# ROUNDING - listed with its count, largest delta and bbox (PIL's: right/bottom exclusive),
# not a finding - when EVERY differing pixel is within SHOT_ROUNDING_LSB in every channel
# AND they are at most SHOT_ROUNDING_PPM of the frame: 500 ppm = 0.05 % = 153 px at
# 640x480 and 393 at 1024x768, ~8x the 18 measured. Anything more stays a PROBLEM: one
# pixel 2 apart (a wrong texel, a moved edge), or 1-LSB shifts over more of the frame (a
# bias every triangle carries, a dither or gamma change). Rounding cannot be told from a
# defect that moves at most that many pixels by exactly 1: --exact-shots (AB_EXACT_SHOTS=1
# through run_ab.sh) demands identical frames where that matters.
SHOT_ROUNDING = "asm-rounding"
SHOT_ROUNDING_LSB = 1
SHOT_ROUNDING_PPM = 500

CPU_LINE = re.compile(
    r"^cpu: pid=(?P<pid>\d+) (?P<vendor>.*?) family (?P<family>\d+) model (?P<model>\d+) "
    r"stepping (?P<stepping>\d+) features=(?P<features>0x[0-9a-f]+) os_support=(?P<os>0x[0-9a-f]+)"
    r"(?P<noext> FX_GLIDE_NO_CPU_EXTENSIONS \([^)]*\))? -> triangles (?P<tri>.+?), triangle arrays "
    r"(?P<arr>.+?), strips/fans (?P<vl>.+?), texture downloads (?P<tex>.+?), LFB copies (?P<lfb>\S+)\s*$")
# what the asm Glide installs on the Athlon XP (3DNow! is installed after SSE
# and wins), and with FX_GLIDE_NO_CPU_EXTENSIONS=1 (os_support zeroed)
EXPECT_AUTO = {"tri": "3DNow!", "arr": "3DNow!", "vl": "3DNow!", "tex": "3DNow!+MMX", "lfb": "MMX"}
EXPECT_NOEXT = {"tri": "x86 asm", "arr": "C", "vl": "x86 asm", "tex": "C", "lfb": "x87"}


# --------------------------------------------------------------------------- #
# the agent commands (all read-only) - ONE list, sent by box_state() and
# printed by `commands`, so what the lead is shown is what is sent
# --------------------------------------------------------------------------- #

def regread_cmd(hive, key):
    """REGREAD with the path QUOTED: the agent takes a quoted path as exactly
    that path ("Session Manager" has a space; agent/src/registry.c)"""
    return f'REGREAD {hive} "{key}"'


def box_commands(games, profiles=()):
    """[(what, agent command, answer kind)] in the order box_state() sends them.
    what: ("glide", hive, key) / ("device0",) / ("env", hive, key) /
    ("agent_env",) / ("system32",) / ("dir", game) / ("maplog",) /
    ("icd", game) / ("profile", path on the box);
    kind: text, raw (status + bytes) or binary (DOWNLOAD). profiles: the
    RETROGL_PROF paths of the cells file (profile_paths())."""
    cmds = [(("glide", hive, key), regread_cmd(hive, key), "text")
            for hive in ("HKCU", "HKLM") for key in (KEY_3DFXVS, KEY_BANSHEE)]
    cmds.append((("device0",), regread_cmd("HKLM", KEY_3DFXVS_DEV), "raw"))
    cmds += [(("env", hive, key), regread_cmd(hive, key), "text") for hive, key in ENV_KEYS]
    cmds.append((("agent_env",), f"EXEC cmd /c set {SWITCH}", "text"))
    cmds.append((("system32",), f"DOWNLOAD {SYSTEM32_GLIDE}", "binary"))
    cmds += [(("dir", g), f"DIRLIST {GAME_DIRS[g]}", "text") for g in games]
    cmds.append((("maplog",), f"DOWNLOAD {MAPLOG}", "binary"))
    cmds += [(("icd", g), f"DOWNLOAD {ICD_PATHS[g]}", "binary") for g in games]
    cmds += [(("profile", p), f"DOWNLOAD {p}", "binary") for p in profiles]
    return cmds


# --------------------------------------------------------------------------- #
# pure decisions (tested offline)
# --------------------------------------------------------------------------- #

def atol(text):
    """C atol(), as GLIDE_GETENV applies it: leading white space, an optional
    sign, decimal digits; 0 when there are none ("0x1" is 0, " 1" is 1)"""
    m = re.match(r"[ \t\n\v\f\r]*([+-]?[0-9]+)", str(text))
    return int(m.group(1)) if m else 0


def regread_values(text):
    """REGREAD output -> {lower-case name: (type, data)}; {} for a missing key or
    an error. Registry value names are case-insensitive, so the lookup is too."""
    try:
        return {str(v["name"]).lower(): (v.get("type"), v.get("data"))
                for v in json.loads(text).get("values", [])}
    except Exception:
        return {}


def regread_ok(status, data):
    """a REGREAD that found the key: status RESP_OK_TEXT and a JSON object.
    (Not RESP_OK_BINARY: REGREAD answers TEXT - reading 1 there called every
    present key absent.)"""
    if status != RESP_OK_TEXT:
        return False
    try:
        return isinstance(json.loads(data), dict)
    except Exception:
        return False


def agent_env_value(set_output):
    """`EXEC cmd /c set FX_GLIDE_NO_CPU_EXTENSIONS` -> the value in the agent's
    environment, or None (cmd prints 'Environment variable ... not defined')"""
    for ln in (set_output or "").splitlines():
        k, sep, v = ln.partition("=")
        if sep and k.strip().lower() == SWITCH.lower():
            return v.rstrip("\r")
    return None


def switch_findings(reads, device0_present, agent_env=None):
    """What FX_GLIDE_NO_CPU_EXTENSIONS the asm Glide will read in the round.

    reads: {(hive, key): REGREAD text} for the two Glide keys under HKCU and
    HKLM and the two ENV_KEYS; device0_present: HKLM has 3dfxvs\\Device0
    (getRegPath's choice); agent_env: the value in the agent's environment now,
    or None. Returns (problems, warnings): a value that turns the switch ON is a
    problem; one Glide does not read here, or that reads as off, a warning.

    minihwc.c hwcGetenv: getenv() first - the environment a launch inherits,
    which after the round's reboot is the persisted one (ENV_KEYS) - then HKCU,
    then HKLM at the chosen key; only REG_SZ counts and the first REG_SZ found
    is returned even when it reads 0. GLIDE_GETENV: on when atol() != 0."""
    chosen = KEY_3DFXVS if device0_present else KEY_BANSHEE
    problems, warnings = [], []

    def val(hive, key):
        return regread_values(reads.get((hive, key), "")).get(SWITCH.lower())

    env = [(f"{h}\\{k}", v) for h, k in ENV_KEYS for v in [val(h, k)] if v is not None]
    for where, (typ, data) in env:
        if atol(data) != 0:
            problems.append(f"{where}\\{SWITCH} = {data!r} ({typ}): every process started after the "
                            "round's reboot inherits it - every asm cell would run plain x86; remove it")
        else:
            warnings.append(f"{where}\\{SWITCH} = {data!r} ({typ}) reads as off (atol 0)")
    if agent_env is not None:
        if atol(agent_env) != 0:
            problems.append(f"{SWITCH} = {agent_env!r} in the agent's environment: every launch inherits "
                            "it - every asm cell would run plain x86; find where it is set")
        else:
            warnings.append(f"{SWITCH} = {agent_env!r} in the agent's environment reads as off (atol 0)")

    effective = None                    # the registry value hwcGetenv returns
    for hive in ("HKCU", "HKLM"):
        for key in (KEY_3DFXVS, KEY_BANSHEE):
            got = val(hive, key)
            if got is None:
                continue
            typ, data = got
            where = f"{hive}\\{key}\\{SWITCH} = {data!r} ({typ})"
            if key != chosen:
                warnings.append(f"{where}: not the key Glide reads on this box ({chosen})")
            elif typ != "REG_SZ":
                warnings.append(f"{where}: hwcGetenv takes REG_SZ only - ignored")
            elif effective is not None:
                warnings.append(f"{where}: shadowed by {effective[0]} = {effective[1]!r}")
            else:
                effective = (f"{hive}\\{key}", data)
    if effective is not None:
        where, data = effective
        if atol(data) != 0:
            problems.append(f"{where}\\{SWITCH} = {data!r}: every asm cell would run plain x86 - delete it first")
        else:
            warnings.append(f"{where}\\{SWITCH} = {data!r} reads as off (atol 0) - harmless, but delete it")
    return problems, warnings


def staged_glides(listings):
    """{game: DIRLIST json text} -> the games with a glide3x.dll beside the exe
    (case-insensitive: Windows names)."""
    out = []
    for game, text in sorted(listings.items()):
        try:
            rows = json.loads(text or "[]")
        except Exception:
            continue
        if any(isinstance(r, dict) and str(r.get("name", "")).lower() == "glide3x.dll" for r in rows):
            out.append(game)
    return out


def unlisted_games(listings):
    """games whose directory listed nothing: the agent answers [] for a path
    that does not exist, so "no glide3x.dll there" was not actually checked"""
    out = []
    for game, text in sorted(listings.items()):
        try:
            rows = json.loads(text or "[]")
        except Exception:
            rows = []
        if not isinstance(rows, list) or not rows:
            out.append(game)
    return out


def icd_findings(on_box, want, allow_restage=False, after=False):
    """on_box: {game: md5 of the ICD file its lane loads (ICD_PATHS), or None
    when absent}; want: md5 of the ICD the round is given (--icd). Before the
    round a difference is a problem - the round would silently OVERWRITE that
    file (a game-local retrogl.dll, or for DOOM 3 the system ICD every OpenGL
    title loads) - unless allow_restage says the re-stage is meant (then a
    warning). After the round every file must be exactly that ICD.
    Returns (problems, warnings)."""
    problems, warnings = [], []
    for g, got in sorted(on_box.items()):
        if got == want:
            continue
        have = "ABSENT" if got is None else f"md5 {got}"
        if after:
            problems.append(f"{ICD_PATHS[g]} {have} after the round - not the ICD it was given ({want})")
        elif allow_restage:
            warnings.append(f"{ICD_PATHS[g]} {have}: the round will put the ICD {want} there (--allow-icd-restage)")
        else:
            problems.append(f"{ICD_PATHS[g]} {have} - the round would OVERWRITE it with the ICD {want} "
                            "(v56k_bench stages whenever the md5 differs; its downgrade guard cannot tell one "
                            "0.1.93 build from another): pass ICD= the build the box runs, or set "
                            "ALLOW_ICD_RESTAGE=1 for a deliberate re-stage")
    return problems, warnings


def profile_paths(cells):
    """{arm: RETROGL_PROF path on the box} of the profiled cells (q3_<arm>_prof)"""
    out = {}
    for c in cells:
        m = re.fullmatch(r"q3_(\w+?)_prof", c[0])
        for x in c[4]:
            if m and str(x).startswith("RETROGL_PROF="):
                out[m.group(1)] = str(x).split("=", 1)[1]
    return out


PROF_HDR = re.compile(r"samples=(\d+)\s+idle=(\d+)\s+dropped=(\d+)")    # icdprof.py _HDR


def profile_problems(arm, raw, before_md5):
    """One fetched RETROGL_PROF file (icdprof.py --fetch writes an EMPTY file
    when the box has none, and exits 0): absent, empty, no fxprof header, no
    samples, or byte-identical to the file the box held BEFORE this round (a
    profiled cell that wrote nothing leaves an earlier attempt's profile there,
    which would otherwise be fetched and believed)."""
    if raw is None or not raw:
        return [f"prof_q3_{arm}.txt is {'absent' if raw is None else 'EMPTY'} - the profiled cell "
                "left no profile on the box"]
    text = raw.decode("latin-1", "replace")
    hdr = next((PROF_HDR.search(ln) for ln in text.splitlines() if ln.startswith("#") and PROF_HDR.search(ln)), None)
    rows = 0
    for ln in text.splitlines():
        parts = ln.split(None, 3)
        if not ln.startswith("#") and len(parts) == 4 and parts[1].isdigit():
            rows += int(parts[1])
    probs = []
    if hdr is None:
        probs.append(f"prof_q3_{arm}.txt has no fxprof header - not a RETROGL_PROF profile")
    elif int(hdr.group(1)) == 0 or rows == 0:
        probs.append(f"prof_q3_{arm}.txt has no samples (header samples={hdr.group(1)}, rows {rows})")
    if before_md5 and hashlib.md5(raw).hexdigest() == before_md5:
        probs.append(f"prof_q3_{arm}.txt is byte-identical to the file the box held BEFORE this round "
                     f"({before_md5}) - the profiled cell did not write a new one; it is an earlier attempt's")
    return probs


def new_maplog(before_size, data):
    """the part of maplog.txt this round appended; (bytes, note)"""
    if before_size is None:
        return data, "no size recorded by preflight - the whole file"
    if len(data) < before_size:
        return data, f"the file SHRANK ({before_size} -> {len(data)} B) - the whole file"
    return data[before_size:], ""


def parse_cpu_lines(text):
    return [m.groupdict() for m in (CPU_LINE.match(ln.strip()) for ln in text.splitlines()) if m]


def check_cpu_lines(lines, n_auto, n_noext):
    """Every "cpu:" line names the expected routines, and there is at least one
    per asm launch of each kind (a cell may launch the game more than once)."""
    problems = []
    auto = [ln for ln in lines if not ln["noext"]]
    noext = [ln for ln in lines if ln["noext"]]
    for ln in auto:
        bad = {k: ln[k] for k, want in EXPECT_AUTO.items() if ln[k] != want}
        if bad:
            problems.append(f"pid {ln['pid']}: not the 3DNow! routines: {bad}")
    for ln in noext:
        bad = {k: ln[k] for k, want in EXPECT_NOEXT.items() if ln[k] != want}
        if bad:
            problems.append(f"pid {ln['pid']} (FX_GLIDE_NO_CPU_EXTENSIONS): {bad}")
    if len(auto) < n_auto:
        problems.append(f"{len(auto)} 3DNow! launch line(s) for {n_auto} asm cell(s) - "
                        "a cell ran without the asm Glide, or without RETRO_GLIDE_MAPLOG")
    if len(noext) < n_noext:
        problems.append(f"{len(noext)} FX_GLIDE_NO_CPU_EXTENSIONS line(s) for {n_noext} plain-x86 cell(s)")
    if n_noext == 0 and noext:
        problems.append(f"{len(noext)} launch(es) ran with FX_GLIDE_NO_CPU_EXTENSIONS set - "
                        "the asm cells were not all 3DNow!")
    return problems


def cell_kind(cell):
    """warm / prof / noext / c / asm"""
    name, title = cell[0], cell[1]
    if name.endswith("_warm"):
        return "warm"
    if name.endswith("_prof"):
        return "prof"
    if any(f"{SWITCH}=1" in x for x in cell[4]):
        return "noext"
    return "asm" if title.endswith(":allours") else "c"


def pair_key(cell):
    """title, size and the bench arguments that are not the arm's own"""
    args, out = list(cell[4]), []
    while args:
        x = args.pop(0)
        if x == "--env" and args and (args[0].startswith("RETROGL_PROF=") or args[0].startswith(SWITCH)
                                      or args[0].startswith("RETRO_GLIDE_MAPLOG=")):
            args.pop(0)
            continue
        out.append(x)
    return cell[1].split(":")[0], cell[2], tuple(out)


def analyze(cells, fps, md5s, asm_md5, suspect_gain=SUSPECT_GAIN, frames=None):
    """cells: the cells file; fps: {name: fps or None}; md5s: {name: [glide3x_md5 of each row]};
    frames: {name: [frames of each row]} (results.csv). Returns (report lines, problems, suspects)."""
    lines, problems, suspects = [], [], []
    # a timedemo plays a fixed number of frames: every cell of a title must
    # report the same count (Quake III demo four 1260, Quake II 688, DOOM 3
    # demo1 2148 in every committed row); a cell that differs was cut short or
    # played something else, and its fps is not comparable
    by_title = {}
    for c in cells:
        for fr in (frames or {}).get(c[0]) or []:
            by_title.setdefault(c[1].split(":")[0], {}).setdefault(str(fr), []).append(c[0])
    for title, counts in sorted(by_title.items()):
        if len(counts) > 1:
            problems.append(f"{title}: the cells played different numbers of frames - "
                            + "; ".join(f"{n} frames: {', '.join(sorted(set(v)))}" for n, v in sorted(counts.items())))
        else:
            lines.append(f"{title}: every cell played {next(iter(counts))} frames")
    for c in cells:
        name, kind = c[0], cell_kind(c)
        if fps.get(name) is None:
            problems.append(f"{name}: no fps - the cell failed")
        want = c_md5() if c[1].endswith(":retrogl") else asm_md5
        got = md5s.get(name) or []
        if not got:
            problems.append(f"{name}: no result row with a glide3x_md5")
        elif any(m != want for m in got):
            problems.append(f"{name}: glide3x_md5 {sorted(set(got))} - expected {want} "
                            f"({'system32, ' + c_arm_name() if want == c_md5() else 'game-local asm build'})")
    groups = {}
    for c in cells:
        k = cell_kind(c)
        if k in ("c", "asm", "noext") and fps.get(c[0]) is not None:
            groups.setdefault(pair_key(c), {}).setdefault(k, []).append((c[0], fps[c[0]]))
    for key, g in sorted(groups.items()):
        if "c" not in g or "asm" not in g:
            continue
        cv = [v for _, v in g["c"]]
        av = [v for _, v in g["asm"]]
        cm, am = sum(cv) / len(cv), sum(av) / len(av)
        spread = (max(cv) - min(cv)) / cm if len(cv) > 1 else None
        delta = am / cm - 1.0
        verdict = ("beyond the C spread" if spread is not None and abs(delta) > spread else
                   "within the C spread" if spread is not None else "one C cell - no spread")
        lines.append(f"{key[0]} {key[1]}: C {cm:.1f} ({', '.join(f'{v:.1f}' for v in cv)}) "
                     f"asm {am:.1f} ({', '.join(f'{v:.1f}' for v in av)}) delta {delta * 100:+.1f} % "
                     f"spread {'-' if spread is None else f'{spread * 100:.1f} %'} -> {verdict}")
        for n, v in g["asm"] + g.get("noext", []):
            if v / cm - 1.0 > suspect_gain:
                suspects.append(f"{n}: {v:.1f} fps is {100 * (v / cm - 1):+.1f} % over C ({cm:.1f}) - "
                                "SUSPECT: check that the cell drew (its frames, the agent log for a focus change)")
        for n, v in g.get("noext", []):
            lines.append(f"    plain x86 {n}: {v:.1f} ({(v / cm - 1) * 100:+.1f} % vs C, "
                         f"{(v / am - 1) * 100:+.1f} % vs 3DNow!)")
    return lines, problems, suspects


# the Glide routines that differ between the arms, grouped as the README's
# "Everything that differs" table: (label, C-arm symbol prefixes, asm-arm prefixes)
PROF_GROUPS = (
    ("triangle setup", ("_internal_trisetup", "__trisetup_Default", "__trisetup_cull", "__trisetup_nocull"),
     ("__trisetup_3DNow", "__trisetup_Default", "__trisetup_SSE")),
    ("grDrawTriangle entry", ("_grDrawTriangle@",), ("_grDrawTriangle@",)),
    ("triangle arrays", ("__grDrawTriangles_Default", "_grDrawVertexArray@", "_grDrawVertexArrayContiguous@"),
     ("__grDrawTriangles_3DNow", "__grDrawTriangles_Default", "_grDrawVertexArray@", "_grDrawVertexArrayContiguous@")),
    ("strips/fans", ("__grDrawVertexList",), ("__grDrawVertexList", "__drawvertexlist")),
    ("texture downloads", ("__grTexDownload_",), ("__grTexDownload_",)),
    ("LFB reads", ("_grLfbReadRegionOrigin",), ("_grLfbReadRegionOrigin",)),
)
PROF_LINE = re.compile(r"^\s*([0-9.]+) %\s+(\d+)\s+glide3x\.dll!(\S+)\s*$")


def prof_shares(text):
    """icdprof.py report -> {symbol: percent} for glide3x.dll's functions"""
    out = {}
    for ln in text.splitlines():
        m = PROF_LINE.match(ln)
        if m:
            out[m.group(3)] = out.get(m.group(3), 0.0) + float(m.group(1))
    return out


def prof_breakdown(c_report, x86_report):
    """side-by-side share of each routine group that differs between the arms"""
    cs, xs = prof_shares(c_report), prof_shares(x86_report)
    pick = lambda shares, prefixes: sum(v for k, v in shares.items() if k.startswith(prefixes))
    lines = ["profile (share of all samples; icdprof --top 200), C arm vs asm arm:"]
    for label, cpre, apre in PROF_GROUPS:
        lines.append(f"    {label:<22} C {pick(cs, cpre):5.1f} %   asm {pick(xs, apre):5.1f} %")
    lines.append(f"    {'glide3x.dll total':<22} C {sum(cs.values()):5.1f} %   asm {sum(xs.values()):5.1f} %"
                 "   (the listed functions only)")
    return lines


def check_profiles(c_report, x86_report):
    """icdprof.py reports of the two profiled Quake III cells"""
    problems = []
    def glide(text):
        return [ln for ln in text.splitlines() if "glide3x.dll!" in ln]
    cg, xg = glide(c_report), glide(x86_report)
    if not any("_internal_trisetup" in ln for ln in cg):
        problems.append("C profile: no _internal_trisetup - the C arm did not run the C setup")
    if any("3DNow" in ln for ln in cg):
        problems.append("C profile: 3DNow! routines in the C arm")
    if any("_internal_trisetup" in ln for ln in xg):
        problems.append("asm profile: _internal_trisetup - the asm arm ran the C setup")
    if not any("_trisetup_3DNow" in ln for ln in xg):
        problems.append("asm profile: no __trisetup_3DNow_* samples")
    return problems


def shot_cap(width, height, ppm=SHOT_ROUNDING_PPM):
    """the most differing pixels a ROUNDING frame may have: ppm of its pixels, rounded
    down in integers (640x480 -> 153, 1024x768 -> 393, 8x8 -> 0)"""
    return width * height * ppm // 1_000_000


def shot_tolerance(exact=False):
    """the rule the matched frames are judged by, as the report names it"""
    if exact:
        return "shots: EXACT (--exact-shots / AB_EXACT_SHOTS) - any differing pixel is a PROBLEM"
    return (f"shots: tolerance {SHOT_ROUNDING} - a frame whose differing pixels each differ by at most "
            f"{SHOT_ROUNDING_LSB} LSB in every channel, and are at most {SHOT_ROUNDING_PPM / 10000:g} % of "
            "the frame, is ROUNDING (listed, not a finding); anything more is a PROBLEM; "
            "--exact-shots (AB_EXACT_SHOTS=1) demands identical frames")


def exact_shots_env():
    """AB_EXACT_SHOTS in the environment (run_ab.sh passes its own on): unset, empty or
    "0" keeps the tolerance; any other value demands identical frames (a typo errs strict)"""
    return os.environ.get("AB_EXACT_SHOTS", "").strip() not in ("", "0")


def shot_diff(ia, ib):
    """two RGB frames of one size -> {size, pixels, differ, bbox, max_delta, over}:
    differ = pixels with any channel different, max_delta = the largest channel
    difference, over = pixels with a channel more than SHOT_ROUNDING_LSB apart, bbox =
    PIL's (left, top, right, bottom) around the differing pixels (right/bottom exclusive)"""
    from PIL import ImageChops
    d = ImageChops.difference(ia, ib)
    r, g, b = d.split()
    worst = ImageChops.lighter(ImageChops.lighter(r, g), b)    # per pixel: its largest channel delta
    hist = worst.histogram()                                  # 256 counts, by that delta
    w, h = ia.size
    return {"size": (w, h), "pixels": w * h, "differ": w * h - hist[0], "bbox": d.getbbox(),
            "max_delta": max((k for k, n in enumerate(hist) if n), default=0),
            "over": sum(hist[SHOT_ROUNDING_LSB + 1:])}


def shot_verdict(diff, exact=False):
    """-> ("identical" | "ROUNDING" | "PROBLEM", [why a PROBLEM is not ROUNDING])"""
    if diff["differ"] == 0:
        return "identical", []
    if exact:
        return "PROBLEM", ["identical frames were demanded (--exact-shots / AB_EXACT_SHOTS)"]
    why = []
    if diff["max_delta"] > SHOT_ROUNDING_LSB:
        why.append(f"{diff['over']} of them by more than {SHOT_ROUNDING_LSB} LSB")
    w, h = diff["size"]
    cap = shot_cap(w, h)
    if diff["differ"] > cap:
        why.append(f"more than the {SHOT_ROUNDING} cap of {cap} px ({SHOT_ROUNDING_PPM / 10000:g} % of {w}x{h})")
    return ("PROBLEM", why) if why else ("ROUNDING", [])


def judge_shots(a_dir, b_dir, exact=False):
    """matched engine screenshots of the two arms (a_dir C, b_dir asm):
    (lines, problems, rounding). Each frame is identical, ROUNDING (within the
    asm-rounding tolerance: in lines and rounding, never in problems) or a PROBLEM -
    and so is a frame that is unmatched, of another size, unreadable, or (no Pillow)
    not byte-identical, since none of those can show that only rounding differs."""
    lines, problems, rounding = [], [], []
    a = {p.name: p for p in Path(a_dir).glob("*.png")}
    b = {p.name: p for p in Path(b_dir).glob("*.png")}
    if not a or set(a) != set(b):
        problems.append(f"shots: C {sorted(a)} vs asm {sorted(b)} - not one matched set")
    try:
        from PIL import Image
    except ImportError:
        Image = None

    def problem(name, detail):
        lines.append(f"shot {name}: PROBLEM - {detail}")
        problems.append(f"shot {name}: {detail} - a finding (the two arms should draw the same frame)")

    for name in sorted(set(a) & set(b)):
        if Image is None:
            if a[name].read_bytes() == b[name].read_bytes():
                lines.append(f"shot {name}: identical - byte-identical files (no Pillow to compare pixels)")
            else:
                problem(name, "the files differ and there is no Pillow to compare pixels - rounding "
                              "cannot be told from a defect")
            continue
        try:
            with Image.open(a[name]) as fa, Image.open(b[name]) as fb:
                ia, ib = fa.convert("RGB"), fb.convert("RGB")
        except Exception as e:      # noqa: BLE001 - an unreadable frame is a finding, not a crash
            problem(name, f"cannot be read ({type(e).__name__}: {e})")
            continue
        if ia.size != ib.size:
            problem(name, f"sizes {ia.size} vs {ib.size}")
            continue
        diff = shot_diff(ia, ib)
        verdict, why = shot_verdict(diff, exact)
        if verdict == "identical":
            lines.append(f"shot {name}: identical - 0 pixel(s) differ")
            continue
        detail = (f"{diff['differ']} pixel(s) differ in {diff['bbox']}, max delta {diff['max_delta']} LSB "
                  f"({100 * diff['differ'] / diff['pixels']:.4f} % of the frame)")
        if verdict == "ROUNDING":
            w, h = diff["size"]
            note = (f"{detail} - within {SHOT_ROUNDING} (<= {SHOT_ROUNDING_LSB} LSB in every channel, "
                    f"<= {shot_cap(w, h)} px = {SHOT_ROUNDING_PPM / 10000:g} % of {w}x{h}): not a finding")
            lines.append(f"shot {name}: ROUNDING - {note}")
            rounding.append(f"shot {name}: {note}")
        else:
            problem(name, f"{detail}: {'; '.join(why)}")
    return lines, problems, rounding


def compare_shots(a_dir, b_dir, exact=False):
    """judge_shots without its ROUNDING list: (lines, problems)"""
    lines, problems, _ = judge_shots(a_dir, b_dir, exact)
    return lines, problems


def load_round(round_dir):
    """round.json fps per cell, and each cell's results.csv glide3x_md5 and
    frames values"""
    rd = Path(round_dir)
    rec = json.loads((rd / "round.json").read_text())
    fps = {c["name"]: c.get("fps") for c in rec.get("cells", [])}
    md5s, frames = {}, {}
    for name in fps:
        f = rd / name / "results.csv"
        if f.exists():
            with f.open(newline="") as fh:
                rows = list(csv.DictReader(fh))
            md5s[name] = [r.get("glide3x_md5", "") for r in rows]
            frames[name] = [r.get("frames", "") for r in rows if r.get("frames", "")]
    return rec, fps, md5s, frames


def load_cells(path):
    return [list(c[:4]) + [list(c[4]) if len(c) > 4 else []] for c in json.loads(Path(path).read_text())]


# --------------------------------------------------------------------------- #
# the box (read-only commands only)
# --------------------------------------------------------------------------- #

class Box:
    def __init__(self, host):
        sys.path.insert(0, str(REPO))
        from client.retro_protocol import RetroConnection   # noqa: E402
        self._cls, self.host = RetroConnection, host

    async def cmd(self, c, timeout=90):
        con = self._cls(self.host, 9898)
        await con.connect(SECRET, timeout=20.0)
        try:
            return await con.send_command(c, timeout=timeout)
        finally:
            await con.close()

    async def text(self, c, timeout=90):
        st, d = await self.cmd(c, timeout)
        return d.decode("latin-1", "replace")

    async def download(self, path):
        st, d = await self.cmd(f"DOWNLOAD {path}", 180)
        return d if st == RESP_OK_BINARY else None


async def box_state(box, games, profiles=()):
    """send box_commands(games, profiles) in order -> what preflight/post decide on"""
    reads, listings, device0, agent_env, sys32, ml = {}, {}, False, None, None, None
    icds, profs = {}, {}
    md5 = lambda d: hashlib.md5(d).hexdigest() if d else None
    for what, cmd, kind in box_commands(games, profiles):
        if what[0] in ("glide", "env"):
            reads[what[1:]] = await box.text(cmd)
        elif what[0] == "device0":
            device0 = regread_ok(*(await box.cmd(cmd)))
        elif what[0] == "agent_env":
            agent_env = agent_env_value(await box.text(cmd))
        elif what[0] == "system32":
            sys32 = await box.download(SYSTEM32_GLIDE)
        elif what[0] == "dir":
            listings[what[1]] = await box.text(cmd)
        elif what[0] == "maplog":
            ml = await box.download(MAPLOG)
        elif what[0] == "icd":
            icds[what[1]] = md5(await box.download(ICD_PATHS[what[1]]))
        elif what[0] == "profile":
            profs[what[1]] = md5(await box.download(what[1]))
    return {"reads": reads, "device0": device0, "agent_env": agent_env,
            "sys32": md5(sys32), "listings": listings, "maplog": ml, "icds": icds, "profiles": profs}


def icd_md5(path):
    return hashlib.md5(Path(path).read_bytes()).hexdigest()


async def preflight(a):
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    want_icd = icd_md5(a.icd)
    profiles = sorted(set(profile_paths(load_cells(a.cells)).values())) if a.cells else []
    st = await box_state(a.box or Box(a.host), a.games, profiles)
    device0, sys32, listings, ml = st["device0"], st["sys32"], st["listings"], st["maplog"]
    problems, warnings = switch_findings(st["reads"], device0, st["agent_env"])
    if sys32 != c_md5():
        problems.append(f"{SYSTEM32_GLIDE} md5 {sys32} - not {c_arm_name()} {c_md5()}")
    for g in staged_glides(listings):
        problems.append(f"{GAME_DIRS[g]}\\glide3x.dll exists - the C arm of {g} would load it; delete it first")
    for g in unlisted_games(listings):
        warnings.append(f"DIRLIST {GAME_DIRS[g]} listed nothing (absent?) - a stray glide3x.dll there was not checked")
    p, w = icd_findings(st["icds"], want_icd, a.allow_icd_restage)
    problems += p
    warnings += w
    (out / "maplog_before.size").write_text(str(len(ml) if ml else 0))
    state = {"glide_key": KEY_3DFXVS if device0 else KEY_BANSHEE, "system32_glide3x_md5": sys32,
             "icd": str(a.icd), "icd_md5": want_icd, "icd_on_box": st["icds"],
             "profiles_before": st["profiles"],
             "problems": problems, "warnings": warnings}
    (out / "preflight.json").write_text(json.dumps(state, indent=1))
    for w in warnings:
        print(f"  preflight warning: {w}")
    for p in problems:
        print(f"  PREFLIGHT: {p}")
    print("  preflight " + ("REFUSED" if problems else "ok") + f" (Glide reads {state['glide_key']})")
    return 2 if problems else 0


async def post(a):
    out = Path(a.out)
    want_icd = icd_md5(a.icd)
    profiles = sorted(set(profile_paths(load_cells(a.cells)).values())) if a.cells else []
    st = await box_state(a.box or Box(a.host), a.games, profiles)
    sys32, listings, ml = st["sys32"], st["listings"], st["maplog"]
    problems = []
    if sys32 != c_md5():
        problems.append(f"{SYSTEM32_GLIDE} md5 {sys32} after the round - not {c_md5()}")
    for g in staged_glides(listings):
        problems.append(f"{GAME_DIRS[g]}\\glide3x.dll left behind - it replaces system32's Glide in "
                        "normal play; delete it")
    problems += icd_findings(st["icds"], want_icd, after=True)[0]
    (out / "post.json").write_text(json.dumps({"system32_glide3x_md5": sys32, "icd_md5": want_icd,
                                               "icd_on_box": st["icds"], "profiles_after": st["profiles"],
                                               "problems": problems}, indent=1))
    f = out / "maplog_before.size"
    before = int(f.read_text()) if f.exists() else None
    part, note = new_maplog(before, ml or b"")
    (out / "maplog_ab.txt").write_bytes(part)
    if note:
        print(f"  maplog: {note}")
    print(f"  maplog: {len(part)} B this round, {len(parse_cpu_lines(part.decode('latin-1')))} cpu: line(s)")
    for p in problems:
        print(f"  POST: {p}")
    return 1 if problems else 0


def report(a):
    out = Path(a.out)
    cells = load_cells(a.cells)
    rec, fps, md5s, frames = load_round(out)
    asm_md5 = hashlib.md5(asm_dll().read_bytes()).hexdigest()
    lines, problems, suspects = analyze(cells, fps, md5s, asm_md5, frames=frames)
    if rec.get("stopped"):
        problems.insert(0, f"the round stopped: {rec['stopped']}")
    maplog = Path(a.maplog) if a.maplog else out / "maplog_ab.txt"
    kinds = [cell_kind(c) for c in cells if c[1].endswith(":allours")]
    if maplog.exists():
        cpu = parse_cpu_lines(maplog.read_text(encoding="latin-1"))
        lines.append(f"cpu: lines {len(cpu)} - {sum(1 for c in cpu if not c['noext'])} 3DNow!, "
                     f"{sum(1 for c in cpu if c['noext'])} plain x86")
        problems += check_cpu_lines(cpu, sum(1 for k in kinds if k in ("asm", "prof", "warm")),
                                    kinds.count("noext"))
    else:
        problems.append(f"{maplog} absent - which routines the asm arm ran is unproven (run `post`)")
    if a.prof:
        # the fetched profiles themselves first: one that is empty, sample-less or the file the
        # box held before this round says nothing about this round, whatever its report reads
        pre = out / "preflight.json"
        before = json.loads(pre.read_text()).get("profiles_before") if pre.exists() else None
        if before is None:
            problems.append(f"{pre} has no profiles_before - whether the fetched profiles are this "
                            "round's is unproven (run preflight with --cells)")
        remote = profile_paths(cells)
        for arm in ("c", "x86"):
            if arm not in remote:
                problems.append(f"the cells file has no q3_{arm}_prof cell with RETROGL_PROF")
                continue
            raw = Path(a.prof) / f"prof_q3_{arm}.txt"
            problems += profile_problems(arm, raw.read_bytes() if raw.exists() else None,
                                         (before or {}).get(remote[arm]))
        pc, px = Path(a.prof) / "prof_q3_c.report.txt", Path(a.prof) / "prof_q3_x86.report.txt"
        if pc.exists() and px.exists():
            lines += prof_breakdown(pc.read_text(), px.read_text())
            problems += check_profiles(pc.read_text(), px.read_text())
        else:
            problems.append(f"profile reports absent in {a.prof}")
    exact = a.exact_shots or exact_shots_env()
    rounding = []
    if a.shots:
        lines.append(shot_tolerance(exact))
        sl, sp, rounding = judge_shots(Path(a.shots) / "shots_retrogl", Path(a.shots) / "shots_allours", exact)
        lines += sl
        problems += sp
    elif exact:
        lines.append("shots: exact frames were asked for, but no --shots - no frame was compared")
    text = "\n".join(lines + [f"PROBLEM: {p}" for p in problems] + [f"SUSPECT: {s}" for s in suspects]
                     + [f"ROUNDING: {r}" for r in rounding])
    (out / "ab_report.txt").write_text(text + "\n")
    print(text)
    rc = 1 if problems else 3 if suspects else 0
    print(f"RESULT: {'OK' if rc == 0 else 'PROBLEMS' if rc == 1 else 'SUSPECT - look before believing'}"
          + (f" - {len(rounding)} matched frame(s) differ only by rounding ({SHOT_ROUNDING}; ROUNDING above)"
             if rounding else ""))
    return rc


def commands(a):
    """print every agent command preflight/post send - none of them writes"""
    print(f"# ab_check.py preflight/post send these to {a.host}:9898, in this order - all read-only")
    print(f"# (REGREAD, EXEC `set`, DIRLIST, DOWNLOAD). Refused: {SWITCH} set to a non-zero number in")
    print("# any of the first four keys or the two Environment keys, or in the agent's environment;")
    print(f"# system32 glide3x.dll not md5 {c_md5()}; a glide3x.dll in a game directory; an ICD")
    print("# file the round would overwrite (not the md5 of ICD=). The profile DOWNLOADs record what the")
    print("# box held before the round, so a profile this round did not write is never believed.")
    profiles = sorted(set(profile_paths(load_cells(a.cells)).values())) if a.cells else []
    for _, cmd, _ in box_commands(a.games, profiles):
        print(cmd)
    return 0


def main(argv=None, box=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for n in ("preflight", "post"):
        p = sub.add_parser(n)
        p.add_argument("--host", required=True)
        p.add_argument("--out", required=True)
        p.add_argument("--games", default="quake3,quake2,doom3v5")
        p.add_argument("--icd", required=True,
                       help="the ICD build the round stages (V56K_CLEANROOM_ICD): its md5 must be the "
                            "box's copy of every lane's ICD file, before and after")
        p.add_argument("--cells", help="the cells file: its RETROGL_PROF paths are read too")
        if n == "preflight":
            p.add_argument("--allow-icd-restage", action="store_true",
                           help="a box ICD file that differs is a warning, not a refusal (a deliberate re-stage)")
    p = sub.add_parser("commands")
    p.add_argument("--host", default="192.168.1.124")
    p.add_argument("--games", default="quake3,quake2,doom3v5")
    p.add_argument("--cells")
    p = sub.add_parser("report")
    p.add_argument("--out", required=True, help="the round directory (round.json, <cell>/results.csv)")
    p.add_argument("--cells", required=True)
    p.add_argument("--maplog")
    p.add_argument("--prof")
    p.add_argument("--shots")
    p.add_argument("--exact-shots", action="store_true",
                   help=f"any differing pixel in a matched frame is a PROBLEM (default: the {SHOT_ROUNDING} "
                        f"tolerance, <= {SHOT_ROUNDING_LSB} LSB per channel on <= {SHOT_ROUNDING_PPM / 10000:g} %% "
                        "of the frame, is ROUNDING); AB_EXACT_SHOTS=1 in the environment does the same")
    a = ap.parse_args(argv)
    if a.cmd == "report":
        return report(a)
    a.games = [g for g in a.games.split(",") if g]
    unknown = [g for g in a.games if g not in GAME_DIRS]
    if unknown:
        ap.error(f"unknown game(s) {unknown}; known: {sorted(GAME_DIRS)}")
    if a.cmd == "commands":
        return commands(a)
    if not Path(a.icd).is_file():
        ap.error(f"--icd {a.icd}: no such file")
    a.box = box
    return asyncio.run(preflight(a) if a.cmd == "preflight" else post(a))


if __name__ == "__main__":
    sys.exit(main())
