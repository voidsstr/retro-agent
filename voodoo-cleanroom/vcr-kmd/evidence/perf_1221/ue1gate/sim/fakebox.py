r"""A fake .124 agent for ue1gate/sim (2026-12-22): files, processes, a LAUNCHed vcrsamp, vcrctl fbshot,
and each bench cell's game acting as g2on3 does (g2on3.c g3_open: FX_G2ON3_GLIDE3 when not empty, else
system32; one "g2on3 0.1 over <path>" line per process, appended to FX_G2ON3_LOG). The bench's staging
of the "+ours" copy and its removal at the end of the cell are modelled too. State: $FAKEBOX (JSON),
shared by every process of the run under a lock file.

    python3 fakebox.py init        a fresh box: vcrctl, g2on3 as system32's glide2x.dll, a kernel32
                                   with one export (TlsGetValue). SIM_NOVCRCTL=1, SIM_K32=0 and
                                   SIM_OLD_LOG=1 (a stale g2on3 log for ut_b1) change it.
    python3 fakebox.py state       what is on the box now, as JSON: processes, every glide3x.dll in a
                                   UE1 System folder, the C:\vcr file names, vcrsamp
Run-time knobs: SIM_FAULT=old (g2on3 ignores FX_G2ON3_GLIDE3: the 2026-12-21 fault), SIM_NOLOG=a,b
(those cells write no log), SIM_REFUSE_B=1 (B cells log a REFUSED call), SIM_B_DELTA (B's fps offset),
SIM_NOPROF=ut,ug,dx (vcrsamp ends at that title's second process with no profile), SIM_IGNORE_CLOSE=1
(a game ignores WM_CLOSE: only taskkill /f ends it), SIM_IMMORTAL=1 (taskkill /f does not end it either).
Profiles are ue1prof2's real ones ($REAL_REPO), with the glide3x module line rewritten.
Also as the box does it (review 2026-12-22): taskkill/tasklist as v56k_bench.graceful_kill sends them,
PROCKILL, vcrsamp ending on its stop file, and DELETE of a staged glide3x.dll refused while its game runs.
"""
import base64
import fcntl
import json
import os
import re
import struct
import sys
import time
from contextlib import contextmanager
from pathlib import Path

STATE = Path(os.environ.get("FAKEBOX", "/nonexistent"))
SYS3 = r"C:\WINDOWS\system32\glide3x.dll"
EXES = {"ut99": "UnrealTournament.exe", "unrealgold": "Unreal.exe", "deusex": "DeusEx.exe"}
ROOTS = {"ut99": r"C:\Games\UnrealTournament436", "unrealgold": r"C:\Games\UnrealGold", "deusex": r"C:\Games\DeusEx"}
TOF = {"UnrealTournament.exe": "ut", "Unreal.exe": "ug", "DeusEx.exe": "dx"}
EVID = "voodoo-cleanroom/vcr-kmd/evidence"


@contextmanager
def state():
    with open(str(STATE) + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        st = json.loads(STATE.read_text()) if STATE.exists() else {"files": {}, "procs": [], "pid": 100,
                                                                   "vcrsamp": None}
        yield st
        STATE.write_text(json.dumps(st))


def put(st, path, data):
    st["files"][path.lower()] = [path, base64.b64encode(data).decode()]


def get(st, path):
    v = st["files"].get(path.lower())
    return None if v is None else base64.b64decode(v[1])


def bmp(w=8, h=4):
    row = (b"\x20\x90\xe0" * w).ljust((w * 3 + 3) & ~3, b"\0")
    pix = row * h
    return (struct.pack("<2sIHHI", b"BM", 54 + len(pix), 0, 0, 54)
            + struct.pack("<IiiHHIIiiII", 40, w, h, 1, 24, 0, len(pix), 2835, 2835, 0, 0) + pix)


def mini_pe(name, rva):
    """a PE whose only export is <name> at <rva>: icdprof names every sample above it ~<name>"""
    b = bytearray(0x400)
    b[0:2] = b"MZ"
    struct.pack_into("<I", b, 0x3C, 0x40)
    b[0x40:0x44] = b"PE\0\0"
    struct.pack_into("<HHIIIHH", b, 0x44, 0x14C, 1, 0, 0, 0, 0xE0, 0x2102)
    opt = 0x58
    struct.pack_into("<H", b, opt, 0x10B)
    struct.pack_into("<II", b, opt + 96, 0x200, 0x40)
    struct.pack_into("<8sIIIIIIHHI", b, opt + 0xE0, b".edata", 0x200, 0x200, 0x200, 0x200, 0, 0, 0, 0, 0x40000040)
    struct.pack_into("<IIHHIIIIIII", b, 0x200, 0, 0, 0, 0, 0, 1, 1, 1, 0x228, 0x22C, 0x230)
    struct.pack_into("<IIH", b, 0x228, rva, 0x234, 0)
    n = name.encode() + b"\0"
    b[0x234:0x234 + len(n)] = n
    return bytes(b)


def init():
    real = Path(os.environ["REAL_REPO"])
    for f in (STATE, Path(str(STATE) + ".lock")):
        if f.exists():
            f.unlink()
    with state() as st:
        if not os.environ.get("SIM_NOVCRCTL"):
            put(st, r"C:\vcr\vcrctl.exe", b"MZ vcrctl (sim)")
        put(st, r"C:\WINDOWS\system32\glide2x.dll",
            (real / EVID / "perf_1217/g2on3/glide2x_g2on3_79983c9.dll").read_bytes())
        if os.environ.get("SIM_K32", "1") == "1":
            put(st, r"C:\WINDOWS\system32\kernel32.dll", mini_pe("TlsGetValue", 0x1000))
        if os.environ.get("SIM_OLD_LOG"):
            put(st, r"C:\vcr\g2on3_ue1gate_ut_b1.log", rb"g2on3 0.1 over C:\WINDOWS\system32\glide3x.dll" + b"\n")


def held(st, path):
    """a <root>\\System\\glide3x.dll whose game runs: Windows refuses to delete a loaded DLL"""
    for base, root in ROOTS.items():
        if path.lower() == (root + r"\System\glide3x.dll").lower():
            return any(p["name"].lower() == EXES[base].lower() for p in st["procs"])
    return False


def end_vcrsamp(st, why):
    vs = st.get("vcrsamp")
    if vs:
        put(st, vs["out"] + ".done", f"vcrsamp (sim): {why}, no profile\n".encode())
        put(st, vs["log"], f"vcrsamp log (sim): {why}\n".encode())
        st["procs"] = [p for p in st["procs"] if p["pid"] != vs["pid"]]
        st["vcrsamp"] = None


def handle(command):
    verb, _, arg = command.partition(" ")
    with state() as st:
        st.setdefault("cmds", []).append(command[:160])          # every command, for reading a run afterwards
        if verb == "MKDIR":
            return 0, "OK"
        if verb == "PROCKILL":
            pid = int(arg)
            if st.get("vcrsamp") and st["vcrsamp"]["pid"] == pid:
                st["vcrsamp"] = None
            st["procs"] = [p for p in st["procs"] if p["pid"] != pid]
            return 0, "OK"
        m = re.fullmatch(r'cmd /c taskkill (/f )?/im "([^"]+)" 2>nul', arg) if verb == "EXEC" else None
        if m:
            if not os.environ.get("SIM_IMMORTAL") and (m.group(1) or not os.environ.get("SIM_IGNORE_CLOSE")):
                st["procs"] = [p for p in st["procs"] if p["name"].lower() != m.group(2).lower()]
            return 0, ""
        m = re.fullmatch(r'cmd /c tasklist /fi "imagename eq ([^"]+)" /nh', arg) if verb == "EXEC" else None
        if m:
            rows = [p for p in st["procs"] if p["name"].lower() == m.group(1).lower()]
            return 0, ("".join(f"{p['name']}   {p['pid']} Console  0  9,000 K\r\n" for p in rows)
                       or "INFO: No tasks are running which match the specified criteria.\r\n")
        if verb == "DIRLIST":
            folder = arg.rstrip("\\").lower()
            return 0, json.dumps([{"name": p.rsplit("\\", 1)[1], "size": len(base64.b64decode(b)), "is_dir": False}
                                  for k, (p, b) in st["files"].items() if k.rsplit("\\", 1)[0] == folder])
        if verb == "DELETE":
            if held(st, arg):
                return 1, "Access is denied."
            return (0, "OK") if st["files"].pop(arg.lower(), None) is not None else (1, "not found")
        if verb == "PROCLIST":
            return 0, json.dumps(st["procs"])
        if verb == "LAUNCH" and "vcrsamp.exe" in arg:
            a = arg.split()
            st["pid"] += 1
            st["procs"].append({"name": "vcrsamp.exe", "pid": st["pid"]})
            st["vcrsamp"] = {"exe": a[1], "out": a[2], "nth": int(a[a.index("--nth") + 1]),
                             "log": a[a.index("--log") + 1], "pid": st["pid"], "seen": 0}
            return 0, json.dumps({"pid": st["pid"], "command": arg})
        m = re.match(r"(\S+vcrctl\.exe) fbshot (\S+) --clut$", arg) if verb == "EXEC" else None
        if m:
            if get(st, m.group(1)) is None:
                return 0, "'vcrctl.exe' is not recognized"
            put(st, m.group(2), bmp())
            return 0, "fbshot\r\n" + json.dumps({"ok": True, "w": 1024, "h": 768, "flips": 21, "layer": "overlay",
                                                  "tc_clut_applied": True, "tc_clut_kind": "ramp",
                                                  "mean_luma": 41.5}) + "\r\n"
        return 1, f"unknown command (sim): {command[:80]}"


def profile_text(t, glide_path, size):
    real = Path(os.environ["REAL_REPO"])
    text = (real / EVID / "perf_1221/ue1prof2" / f"prof_{t}.txt").read_text(errors="replace")
    text = text.replace(SYS3, glide_path)
    return re.sub(r"^(# mod [0-9a-f]{8}) 001e3000 " + re.escape(glide_path),
                  lambda m: f"{m.group(1)} {size:08x} {glide_path}", text, flags=re.M)


def run_game(title, env, secs, marker=None, leave=False):
    """one bench cell: the lane stages, the game starts, g2on3 loads and logs, vcrsamp samples. With
    marker, the file is written (this process's pid) once the game runs - the cell a stop test hangs in.
    With leave, the game is still running afterwards and its staged copy still there (a bench that
    could not end it)"""
    base, _, lane = title.partition(":")
    exe, staged = EXES[base], lane.endswith("+ours")
    dest = ROOTS[base] + r"\System\glide3x.dll"
    cand = Path(os.environ["V56K_CLEANROOM_GLIDE"]).read_bytes()
    with state() as st:
        if staged:
            put(st, dest, cand)
        else:
            st["files"].pop(dest.lower(), None)
        st["pid"] += 1
        pid = st["pid"]
        st["procs"].append({"name": exe, "pid": pid})
        g = env.get("FX_G2ON3_GLIDE3") or SYS3
        if os.environ.get("SIM_FAULT") == "old":
            g = SYS3
        loaded = g if (g == SYS3 or get(st, g) is not None) else None
        log = env.get("FX_G2ON3_LOG")
        skip = [c for c in os.environ.get("SIM_NOLOG", "").split(",") if c]
        if log and not any(log.lower().endswith(f"_{c}.log") for c in skip):
            add = (f"g2on3 0.1 over {loaded}\ngrSstWinOpen(hwnd 000d00d6, res 8, ref 7, cf 1, org 0, 2+1) -> ctx 6e4b3574\n"
                   if loaded else
                   "glide3x.dll NOT FOUND (beside glide2x.dll, system dir, FX_G2ON3_GLIDE3) - every call fails\n")
            if os.environ.get("SIM_REFUSE_B") and staged:
                add += "REFUSED grFoo (refusal #1)\n"
            put(st, log, (get(st, log) or b"") + add.encode() + b"grSstWinClose ctx 6e4b3574\n")
        vs = st.get("vcrsamp")
        if vs and vs["exe"].lower() == exe.lower():
            vs["seen"] += 1
            if vs["seen"] == vs["nth"] and TOF[exe] in os.environ.get("SIM_NOPROF", "").split(","):
                end_vcrsamp(st, "the sampled thread could not be opened")
            elif vs["seen"] == vs["nth"]:
                size = 0x1E7000 if (loaded and loaded != SYS3) else 0x1E3000
                put(st, vs["out"], profile_text(TOF[exe], loaded or SYS3, size).encode())
                put(st, vs["out"] + ".done", b"vcrsamp (sim): 28020 samples\n")
                put(st, vs["log"], b"vcrsamp log (sim)\n")
                st["procs"] = [p for p in st["procs"] if p["pid"] != vs["pid"]]
                st["vcrsamp"] = None
    if marker:
        Path(marker).write_text(f"{os.getpid()}\n")
    time.sleep(secs)
    if leave:
        return loaded
    with state() as st:
        st["procs"] = [p for p in st["procs"] if p["pid"] != pid]
        if staged:
            st["files"].pop(dest.lower(), None)                # v56k_bench's unstage_local_glide
    return loaded


class Box:
    def __init__(self, ip):
        self.ip = ip

    async def cmd(self, command, timeout=60.0):
        return handle(command)

    async def text(self, command, timeout=60.0):
        st, out = handle(command)
        if st != 0:
            from client.retro_protocol import RetroProtocolError
            raise RetroProtocolError(out)
        return out

    async def exec_(self, cmdline, timeout=90.0):
        return handle("EXEC " + cmdline)[1]

    async def upload(self, remote, data):
        with state() as st:
            put(st, remote, data if isinstance(data, bytes) else data.encode())
            vs = st.get("vcrsamp")
            if vs and remote.lower() == (vs["out"] + ".stop").lower():
                end_vcrsamp(st, "ended by its stop file")

    async def download(self, remote):
        with state() as st:
            return get(st, remote)


def summary():
    with state() as st:
        files = [p for p, _ in st["files"].values()]
        return {"procs": st["procs"],
                "staged": [f for f in files if f.lower().endswith(r"\system\glide3x.dll")],
                "vcr": sorted(f.rsplit("\\", 1)[1] for f in files if f.lower().startswith("c:\\vcr\\")),
                "vcrsamp": st.get("vcrsamp")}


if __name__ == "__main__":
    if sys.argv[1:] == ["init"]:
        init()
    elif sys.argv[1:] == ["state"]:
        print(json.dumps(summary()))
    else:
        sys.exit(__doc__)
