"""h5 Glide SHADOWFIFO P1: the TRUE glue against a REAL kernel32 - Wine (opt-in), or the XP build VM.

OUR h5 (Voodoo 4/5) Glide 3 - fork voidsstr/retro3dfx-glide, branch retro3dfx-094m-shadow, the
clean-room lane (NOT the vintage retro-3dfx Glide). Not run on silicon.

test_h5_shadowglue.py runs the glue (shadowfifo.c, the TRUE code from git show) against a SIMULATED
kernel32 on the host. The first review of 2026-12-23 asked for the glue to run against a real one
before .124 is armed: the 64 KB pagefile section, the reserve-release-map of 17 views at chosen
addresses, the alias proof, the section's handle closed under live views, the unmapping, the log
appended. This builds the same harness (tests/native/harness/h5_shadowglue.c) with mingw for
Windows, where each kernel32 entry is the real one behind the same bookkeeping and checks, and
runs the same cases with the same expectations (test_h5_shadowglue.CASES / problems):

  H5SHADOW_WINE=1 python3 -m pytest tests/python/test_h5_shadowglue_win32.py   Wine 8 (retro-wine:bookworm, docker)
  python3 tests/python/test_h5_shadowglue_win32.py --wine [--record]           the same, as a CLI
  python3 tests/python/test_h5_shadowglue_win32.py --xpvm [--record]           the XP build VM's agent, 127.0.0.1:19898
  ... --p2                                                                      P2's glue (094n, SHADOW_P2) and cases

--record writes checks/glue_wine.txt or checks/glue_xpvm.txt in the gate folder. The XP run uses
only C:\\h5glue in the build VM and removes it, read back gone; it never touches a fleet box.
Two cases stay host-only: log_too_long and log_max_path build host paths of MAX_PATH +- 1
characters, which say nothing about a kernel.
"""
import asyncio
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from h5shadow_support import ROOT, SHADOW  # noqa: E402
import test_h5_shadowglue as G  # noqa: E402
import test_h5_shadowglue_p2 as P  # noqa: E402

MINGW = "i686-w64-mingw32-gcc"
IMAGE = "retro-wine:bookworm"
GATE = ROOT / "voodoo-cleanroom/vcr-kmd/evidence/perf_1223/glide094m_shadow"
HOST_ONLY = {"log_too_long": "a host path of MAX_PATH + 1 characters",
             "log_max_path": "a host path of MAX_PATH characters"}
WIN_CASES = [n for n in sorted(G.CASES) if n not in HOST_ONLY]
XPVM = ("127.0.0.1", 19898, "retro-agent-secret")
XP_DIR = "C:\\h5glue"


def configure_p2():
    """P2 (094n, SHADOW_P2): its glue, its cases (test_h5_shadowglue_p2.win32_cases: mode 1 against the real
    QueryPerformanceCounter/Frequency, Sleep and rdtsc), its v2 log lines; the record in the P2 step's checks/"""
    global SHADOW, GATE, WIN_CASES
    from h5shadow_support import SHADOW_P2
    SHADOW = SHADOW_P2
    GATE = ROOT / "voodoo-cleanroom/vcr-kmd/evidence/perf_1224/glide094n_p2"
    G.CASES = P.win32_cases()
    G.LINE_VERSION = "v2"
    HOST_ONLY.update(P.WIN32_HOST_ONLY)
    WIN_CASES = [n for n in sorted(G.CASES) if n not in HOST_ONLY]


def exe_name(case):
    return "h5glueasm.exe" if case["defines"] else "h5glue.exe"


def build_win32(out):
    """the two harness exes (C triangle setup, and the asm build for refuse_asm) from the pinned glue"""
    if not shutil.which(MINGW):
        pytest.skip(f"no {MINGW} - the glue was NOT run against a real kernel32")
    out.mkdir(parents=True, exist_ok=True)
    src = G.extract(SHADOW)
    for name, text in src.items():
        (out / name).write_text(f"/* generated from the TRUE fork source - do not edit */\n{text}\n",
                                encoding="latin-1")
    exes = {}
    for name, defines in (("h5glue.exe", ()), ("h5glueasm.exe", ("-DGLIDE_USE_C_TRISETUP=0",))):
        cmd = [MINGW, "-std=gnu11", "-O1", "-Wall", "-Wno-unused-function", "-Wno-unused-variable",
               "-Wno-unused-but-set-variable", "-Wno-pointer-to-int-cast", "-Wno-int-to-pointer-cast",
               "-Wno-pointer-sign", "-D__USE_MINGW_ANSI_STDIO=1", "-static-libgcc", "-Wl,--no-insert-timestamp", *defines,
               f"-I{out}", "-o", str(out / name), str(G.HARNESS)]
        r = subprocess.run(cmd, capture_output=True, text=True)
        assert r.returncode == 0, f"{name} did not build:\n" + r.stderr[-4000:]
        exes[name] = out / name
    return exes


def case_args(case):
    """the case's arguments, its log a relative sf.log in the folder it runs in"""
    args = [a.format(log="sf.log") for a in case["args"]] + [f"ops={case['ops']}"]
    if case["log"]:
        args.append("env:FX_GLIDE_SHADOWFIFO_LOG=sf.log")
    for a in args:
        assert not set(a) & set(" \t\"'%^&|<>()"), f"an argument the runners do not quote: {a!r}"
    return args


def judge(work, names):
    """name -> problems ([] = verified), from each case's folder r/<name> (out.txt, err.txt, rc.txt, the log)"""
    got = {}
    for name in names:
        d = work / "r" / name
        if not (d / "out.txt").exists():
            got[name] = ["the case did not run (no out.txt)"]
            continue
        out = (d / "out.txt").read_bytes().decode("latin-1")
        err = (d / "err.txt").read_bytes().decode("latin-1") if (d / "err.txt").exists() else ""
        rc_text = (d / "rc.txt").read_text().strip() if (d / "rc.txt").exists() else ""
        rc = int(rc_text) if rc_text.lstrip("-").isdigit() else -999
        res = G.collect(d, out, err, rc)
        probs = G.problems(name, G.CASES[name], res)
        if res.get("result", {}).get("win32") != "1":
            probs.append(f"not the Windows build (RESULT win32={res.get('result', {}).get('win32')})")
        got[name] = probs
    return got


def md5(p):
    return hashlib.md5(Path(p).read_bytes()).hexdigest()


# ---------------------------------------------------------------- Wine
def run_wine(work):
    if not shutil.which("docker"):
        pytest.skip("no docker - the glue was NOT run under Wine")
    if subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True).returncode != 0:
        pytest.skip(f"no {IMAGE} image - the glue was NOT run under Wine")
    exes = build_win32(work / "build")
    for name, p in exes.items():
        shutil.copy2(p, work / name)
    lines = ["#!/bin/sh",
             'export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml=" HOME=/tmp/home '
             'WINEPREFIX=/tmp/home/wp32 WINEARCH=win32 DISPLAY=:7',
             "mkdir -p /tmp/home/wp32",
             "Xvfb :7 -screen 0 640x480x24 -nolisten tcp >/tmp/xvfb.log 2>&1 &",
             "sleep 2",
             'timeout 300 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?"',
             "wine cmd /c ver > /w/ver.txt 2>/dev/null"]
    for name in WIN_CASES:
        case = G.CASES[name]
        (work / "r" / name).mkdir(parents=True, exist_ok=True)
        argv = " ".join(shlex.quote(a) for a in case_args(case))
        lines.append(f"cd /w/r/{name} && timeout 120 wine /w/{exe_name(case)} {argv} > out.txt 2> err.txt; "
                     f"echo $? > rc.txt")
    lines.append("echo CONTAINER-DONE")
    script = work / "cases.sh"
    script.write_text("\n".join(lines) + "\n")
    script.chmod(0o755)
    cname = f"h5glue-{os.getpid()}-{int(time.time())}"
    cmd = ["timeout", "1500", "docker", "run", "--rm", "--init", "--network", "none", "--name", cname,
           "--user", f"{os.getuid()}:{os.getgid()}", "-v", f"{work}:/w", IMAGE, "/w/cases.sh"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or "CONTAINER-DONE" not in r.stdout:
        subprocess.run(["docker", "rm", "-f", cname], capture_output=True)   # ours, by the name we gave it
        raise AssertionError(f"the Wine container did not finish (rc {r.returncode}):\n{r.stdout[-2000:]}"
                             f"\n{r.stderr[-2000:]}")
    ver = (work / "ver.txt").read_bytes().decode("latin-1").strip() if (work / "ver.txt").exists() else "?"
    return judge(work, WIN_CASES), {"kernel": f"Wine ({IMAGE}): {ver}", "exes": exes}


@pytest.mark.skipif(os.environ.get("H5SHADOW_WINE") != "1",
                    reason="opt-in: H5SHADOW_WINE=1 runs the glue under Wine in docker (about a minute)")
def test_the_glue_under_wine(tmp_path):
    got, _ = run_wine(tmp_path)
    bad = {n: p for n, p in got.items() if p}
    assert not bad, json.dumps(bad, indent=1)[:6000]


@pytest.mark.skipif(os.environ.get("H5SHADOW_WINE") != "1",
                    reason="opt-in: H5SHADOW_WINE=1 runs P2's glue under Wine in docker (about a minute)")
def test_the_p2_glue_under_wine(tmp_path, monkeypatch):
    for mod, name in ((sys.modules[__name__], "SHADOW"), (sys.modules[__name__], "GATE"),
                      (sys.modules[__name__], "WIN_CASES"), (G, "CASES"), (G, "LINE_VERSION")):
        monkeypatch.setattr(mod, name, getattr(mod, name))
    monkeypatch.setattr(sys.modules[__name__], "HOST_ONLY", dict(HOST_ONLY))
    configure_p2()
    got, _ = run_wine(tmp_path)
    bad = {n: p for n, p in got.items() if p}
    assert not bad, json.dumps(bad, indent=1)[:6000]


# ---------------------------------------------------------------- the XP build VM
async def _xp_run(work, exes):
    sys.path.insert(0, str(ROOT))
    from client.retro_protocol import RetroConnection
    host, port, secret = XPVM
    c = RetroConnection(host, port)
    await asyncio.wait_for(c.connect(secret), timeout=20.0)
    info = {}
    try:
        sysinfo = json.loads(await c.command_text("SYSINFO", timeout=30))
        info["sysinfo"] = {k: sysinfo.get(k) for k in ("hostname", "os", "os_version", "agent_version")
                           if k in sysinfo}
        os_text = json.dumps(sysinfo).lower()
        assert "xp" in os_text or "5.1" in os_text, f"the agent at {host}:{port} is not Windows XP: {sysinfo}"
        info["ver"] = (await c.command_text("EXEC cmd /c ver", timeout=30)).strip()
        await c.command_text(f"EXEC cmd /c if exist {XP_DIR} rd /s /q {XP_DIR}", timeout=60)
        await c.command_text(f"MKDIR {XP_DIR}", timeout=30)
        bat = ["@echo off"]
        for name in WIN_CASES:
            case = G.CASES[name]
            bat += [f"mkdir {XP_DIR}\\r\\{name}", f"cd /d {XP_DIR}\\r\\{name}",
                    f"{XP_DIR}\\{exe_name(case)} {' '.join(case_args(case))} > out.txt 2> err.txt",
                    ">rc.txt echo %errorlevel%"]          # never "echo 0> f": cmd reads 0> as a handle
        bat.append(f">{XP_DIR}\\done.txt echo done")
        uploads = {**{n: Path(p).read_bytes() for n, p in exes.items()},
                   "run.bat": ("\r\n".join(bat) + "\r\n").encode("ascii")}
        for name, data in uploads.items():
            st, _ = await c.send_command(f"UPLOAD {XP_DIR}\\{name}", binary_payload=data)
            back = await c.command_binary(f"DOWNLOAD {XP_DIR}\\{name}", timeout=60)
            assert back == data, f"{name}: the upload did not read back"
        info["exec"] = (await c.command_text(f"EXECW 600 cmd /c {XP_DIR}\\run.bat", timeout=660))[-500:]
        listing = json.loads(await c.command_text(f"DIRLIST {XP_DIR}", timeout=30))
        assert any(e["name"].lower() == "done.txt" for e in listing), "run.bat did not finish"
        for name in WIN_CASES:
            d = work / "r" / name
            d.mkdir(parents=True, exist_ok=True)
            for e in json.loads(await c.command_text(f"DIRLIST {XP_DIR}\\r\\{name}", timeout=30)):
                if not e.get("is_dir"):
                    (d / e["name"]).write_bytes(
                        await c.command_binary(f"DOWNLOAD {XP_DIR}\\r\\{name}\\{e['name']}", timeout=60))
    finally:
        try:
            await c.command_text(f"EXEC cmd /c if exist {XP_DIR} rd /s /q {XP_DIR}", timeout=120)
            gone = json.loads(await c.command_text(f"DIRLIST {XP_DIR}", timeout=30))
            info["cleanup"] = "C:\\h5glue removed (read back: absent)" if gone == [] else f"LEFT: {gone}"
        finally:
            await c.close()
    return info


def run_xpvm(work):
    exes = build_win32(work / "build")
    info = asyncio.run(_xp_run(work, exes))
    os_line = info.get("ver") or json.dumps(info.get("sysinfo"))
    return judge(work, WIN_CASES), {"kernel": f"the XP build VM ({XPVM[0]}:{XPVM[1]}): {os_line}",
                                    "exes": exes, "cleanup": info.get("cleanup", "?")}


# ---------------------------------------------------------------- the record
def record(kind, got, meta, out):
    ok = sorted(n for n, p in got.items() if not p)
    bad = {n: p for n, p in got.items() if p}
    lines = [f"# glue_{kind}.txt - the shadow FIFO's TRUE glue against a REAL kernel32 "
             f"({time.strftime('%Y-%m-%d %H:%M')}).",
             f"# GENERATED: python3 tests/python/test_h5_shadowglue_win32.py --{kind} --record",
             f"# fork {SHADOW} (shadowfifo.c, h5shadow.h, h5shadowx.h, minihwc.c's hwcGetenv, from git show)",
             f"# kernel32: {meta['kernel']}",
             "# harness: tests/native/harness/h5_shadowglue.c, mingw (" +
             ", ".join(f"{n} md5 {md5(p)}" for n, p in sorted(meta['exes'].items())) + ")",
             "# The same cases and expectations as the host run (test_h5_shadowglue.py); "
             "host-only: " + ", ".join(sorted(HOST_ONLY)) + "."]
    if "cleanup" in meta:
        lines.append(f"# cleanup: {meta['cleanup']}")
    lines.append("")
    for name in sorted(got):
        d = out / "r" / name
        res_line = ""
        if (d / "out.txt").exists():
            res_line = next((ln for ln in (d / "out.txt").read_bytes().decode("latin-1").splitlines()
                             if ln.startswith("RESULT ")), "")
        lines.append(f"{'ok  ' if not got[name] else 'FAIL'} {name}: {res_line.strip()}")
        for p in got[name]:
            lines.append(f"     {p}")
    lines += ["", f"RESULT: {len(ok)} of {len(got)} case(s) verified" + ("" if not bad else
              f"; FAILED: {', '.join(sorted(bad))}")]
    return "\n".join(lines) + "\n"


def main(argv):
    import tempfile
    kinds = [a[2:] for a in argv if a in ("--wine", "--xpvm")]
    if len(kinds) != 1 or set(argv) - {"--wine", "--xpvm", "--record", "--p2"}:
        sys.exit(__doc__)
    if "--p2" in argv:
        configure_p2()
    kind = kinds[0]
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as td:
        work = Path(td)
        got, meta = (run_wine if kind == "wine" else run_xpvm)(work)
        text = record(kind, got, meta, work)
    print(text)
    if "--record" in argv:
        dest = GATE / "checks" / f"glue_{kind}.txt"
        dest.write_text(text)
        print(f"wrote {dest}")
    return 0 if all(not p for p in got.values()) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
