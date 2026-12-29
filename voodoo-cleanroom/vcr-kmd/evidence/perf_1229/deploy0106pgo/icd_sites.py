#!/usr/bin/env python3
r"""icd_sites.py - every place OUR ICD is deployed on .124, and the deploy / roll-back over all of them
(perf_1229/deploy0106pgo, clean-room lane, 2026-12-29).

Why. The 2026-12-21 deploy step (perf_1221/deploy0104) put the new ICD in three named places: the system
ICD (C:\WINDOWS\system32\retroicd.dll) and the retrogl.dll beside Quake II and Quake III
(restore_icd.py --local). A copy of our ICD anywhere else - beside another game, under another name -
would have kept the old build and nothing would have said so. So this step FINDS the copies first:

  census   two searches, each written to a file on the box and DOWNLOADed (never a large EXEC stdout):
             1. dir /s /b on every fixed drive for the names our ICD has been deployed under
                (NAMES below: retrogl.dll, retroicd.dll, opengl32.dll, 3dfxvgl.dll);
             2. findstr /s /m for our build tag ("voodoo-cleanroom 0.1.") in every .dll under C:\Games.
           Every file either search names is DOWNLOADed and is OURS when its bytes carry the build tag
           `[voodoo-cleanroom 0.1.N(-suffix)]` (v56k_bench.CLEANROOM_TAG). Microsoft's opengl32.dll and
           AmigaMerlin's 3dfxOGL.dll carry none and are listed as "not ours" - never touched.
           The system ICD must be among the sites, or the census is refused (a search that did not
           find the one file it must find has found nothing).
           Writes census.json: {"sites": [{"path", "md5", "size", "version"}], "not_ours": [...],
           "searched": {...}} and saves each site's BEFORE bytes in --backup (outside git), which is
           what `rollback` puts back.
  deploy   every census site := the given ICD, each read back (md5). Refuses while any game image
           runs (games_gone.GAMES), refuses an ICD whose md5 is not --want.
  check    every census site's md5 now; exit 1 unless every one is --want.
  rollback every census site := its own BEFORE bytes from --backup, read back.

  python3 icd_sites.py census   --out census.json --backup DIR
  python3 icd_sites.py deploy   --census census.json --icd X.dll --want 5599d4d2
  python3 icd_sites.py check    --census census.json --want 5599d4d2
  python3 icd_sites.py rollback --census census.json --backup DIR
  python3 icd_sites.py --selftest      (no network)
"""
import argparse
import asyncio
import hashlib
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection, RetroProtocolError  # noqa: E402

HOST = "192.168.1.124"
SYS_ICD = r"C:\WINDOWS\system32\retroicd.dll"
NAMES = ("retrogl.dll", "retroicd.dll", "opengl32.dll", "3dfxvgl.dll")
TAG = re.compile(rb"\[voodoo-cleanroom (\d+\.\d+\.\d+(?:-[A-Za-z0-9._]+)?)\]")
FIND_TAG = "voodoo-cleanroom 0.1."
OUT_DIR = r"C:\vcr"
# the images that load an ICD here (perf_1223/icd0106/games_gone.py GAMES) - a running one holds its copy
GAMES = ("doom3.exe", "quake3.exe", "quake2.exe", "ioquake3.x86.exe", "hl.exe", "unrealtournament.exe",
         "wolfmp.exe", "wolfsp.exe", "doom3_v5.exe", "serioussam.exe")


def md5(b):
    return hashlib.md5(b).hexdigest()


def version_of(data):
    m = TAG.search(data or b"")
    return m.group(1).decode() if m else None


def parse_listing(text):
    r"""Paths from a dir /b /s or findstr /m output: one per line, CRLF, blank lines and
    'File Not Found' dropped; de-duplicated case-insensitively (Windows), first spelling kept."""
    seen, out = set(), []
    for ln in text.replace("\r", "").split("\n"):
        p = ln.strip()
        if not p or not re.match(r"^[A-Za-z]:\\", p):
            continue
        k = p.lower()
        if k not in seen:
            seen.add(k)
            out.append(p)
    return out


def is_deployed_location(path):
    r"""A place a game loads our ICD from: the system ICD, or a file in a games folder (X:\Games\...).
    A tagged copy anywhere else (a test build left in C:\vcr, C:\pgo) is ours but not a deployment:
    it is reported and never written."""
    p = path.lower()
    return p == SYS_ICD.lower() or bool(re.match(r"^[a-z]:\\games\\", p))


def classify(found):
    """found: {path: bytes or None} -> (sites, not_ours). A site is a file whose bytes carry our tag,
    in a deployed location; a tagged file elsewhere goes to not_ours with why "ours, not deployed"."""
    sites, not_ours = [], []
    for p, b in found.items():
        if not b:
            not_ours.append({"path": p, "why": "unreadable or empty"})
            continue
        v = version_of(b)
        rec = {"path": p, "md5": md5(b), "size": len(b)}
        if v and is_deployed_location(p):
            rec["version"] = v
            sites.append(rec)
        elif v:
            not_ours.append(dict(rec, version=v, why="ours, but not a place a game loads it from - not touched"))
        else:
            not_ours.append(dict(rec, why="no voodoo-cleanroom build tag"))
    sites.sort(key=lambda r: r["path"].lower())
    return sites, not_ours


def census_ok(sites):
    """None, or why the census cannot be trusted."""
    if not any(s["path"].lower() == SYS_ICD.lower() for s in sites):
        return f"the system ICD {SYS_ICD} is not among the sites - the search found nothing it must find"
    return None


def fixed_drives(sysinfo):
    """Drive letters SYSINFO reports as fixed (agent/src/sysinfo.c: {"root": "C:\\", "type": "fixed"});
    C always, so an odd answer can only widen the search, never empty it."""
    out = {"C"}
    for d in sysinfo.get("drives", []):
        root = (d.get("root") or "")[:1].upper()
        if root.isalpha() and d.get("type") == "fixed":
            out.add(root)
    return sorted(out)


def backup_name(path):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", path) + ".bin"


class Box:
    def __init__(self, host):
        self.host = host
        self.c = None

    async def __aenter__(self):
        self.c = RetroConnection(self.host, 9898)
        await self.c.connect("retro-agent-secret", timeout=15.0)
        return self

    async def __aexit__(self, *exc):
        await self.c.close()

    async def download(self, path):
        try:
            return await self.c.command_binary(f"DOWNLOAD {path}", timeout=180)
        except RetroProtocolError:
            return None

    async def upload(self, path, data):
        await self.c.send_command(f"UPLOAD {path}", binary_payload=data, timeout=180)

    async def text(self, cmd, timeout=120):
        st, d = await self.c.send_command(cmd, timeout=timeout)
        return d.decode("latin-1", "replace")

    async def games_running(self):
        d = json.loads(await self.text("PROCLIST"))
        procs = d.get("processes", d) if isinstance(d, dict) else d
        return sorted({(p.get("name") or "").lower() for p in procs} & set(GAMES))

    async def fixed_drives(self):
        return fixed_drives(json.loads(await self.text("SYSINFO")))

    async def run_to_file(self, cmd, name, timeout=900):
        r"""Run `cmd` with its stdout sent to C:\vcr\<name> on the box, DOWNLOAD that and delete it."""
        out = rf"{OUT_DIR}\{name}"
        await self.text(rf'EXECW {timeout} cmd /c {cmd} > "{out}" 2>nul < nul', timeout=timeout + 60)
        data = await self.download(out) or b""
        await self.text(rf'EXEC cmd /c del /f /q "{out}"', timeout=60)
        return data.decode("latin-1", "replace")


async def cmd_census(a):
    async with Box(a.host) as box:
        drives = await box.fixed_drives()
        specs = " ".join(rf"{d}:\{n}" for d in drives for n in NAMES)
        by_name = parse_listing(await box.run_to_file(f"dir /s /b /a-d {specs}", "icdsite_names.txt"))
        by_tag = parse_listing(await box.run_to_file(
            rf'findstr /s /m /c:"{FIND_TAG}" C:\Games\*.dll', "icdsite_tags.txt"))
        paths = parse_listing("\n".join(by_name + by_tag + [SYS_ICD]))
        found = {p: await box.download(p) for p in paths}
        st, reg = await box.c.send_command(
            r"REGREAD HKLM SOFTWARE\Microsoft\Windows NT\CurrentVersion\OpenGLDrivers", timeout=60)
    sites, not_ours = classify(found)
    why = census_ok(sites)
    bdir = Path(a.backup)
    bdir.mkdir(parents=True, exist_ok=True)
    for s in sites:
        f = bdir / backup_name(s["path"])
        f.write_bytes(found[s["path"]])
        if md5(f.read_bytes()) != s["md5"]:
            print(f"!!! backup of {s['path']} did not write intact")
            return 1
        s["backup"] = f.name
    rec = {"host": a.host, "drives": drives,
           "searched": {"names": NAMES, "by_name": by_name, "by_tag_under_C_Games": by_tag},
           "opengldrivers": reg.decode("latin-1", "replace").strip(),
           "sites": sites, "not_ours": not_ours}
    Path(a.out).write_text(json.dumps(rec, indent=1) + "\n")
    for s in sites:
        print(f"SITE  {s['path']}: {s['md5'][:8]} [voodoo-cleanroom {s['version']}] {s['size']} B")
    for n in not_ours:
        print(f"other {n['path']}: {n.get('md5', '-')[:8]} ({n['why']})")
    if why:
        print("!!! CENSUS REFUSED: " + why)
        return 1
    print(f"CENSUS: {len(sites)} site(s) of our ICD, {len(not_ours)} other file(s) by those names")
    return 0


async def put_all(a, want_for):
    """want_for(site) -> bytes to put there. Writes only what differs, reads every site back."""
    cen = json.loads(Path(a.census).read_text())
    bad = 0
    async with Box(a.host) as box:
        running = await box.games_running()
        if running:
            print(f"!!! {', '.join(running)} running - not touching any ICD copy")
            return 2
        for s in cen["sites"]:
            data = want_for(s)
            have = await box.download(s["path"])
            if have != data:
                await box.upload(s["path"], data)
            back = await box.download(s["path"])
            ok = back == data
            bad += not ok
            print(f"{s['path']}: {md5(have)[:8] if have else 'unreadable'} -> "
                  f"{md5(back)[:8] if back else 'unreadable'} {'OK' if ok else '!!! NOT the wanted bytes'}")
    print("ALL SITES " + ("OK" if not bad else f"!!! {bad} site(s) wrong"))
    return 1 if bad else 0


async def cmd_deploy(a):
    icd = Path(a.icd).read_bytes()
    if not md5(icd).startswith(a.want):
        print(f"!!! {a.icd} is {md5(icd)}, not {a.want}")
        return 1
    return await put_all(a, lambda s: icd)


async def cmd_rollback(a):
    bdir = Path(a.backup)
    cen = json.loads(Path(a.census).read_text())
    for s in cen["sites"]:
        b = (bdir / s["backup"]).read_bytes()
        if md5(b) != s["md5"]:
            print(f"!!! the backup of {s['path']} is {md5(b)}, not the {s['md5']} the census read")
            return 1
    return await put_all(a, lambda s: (bdir / s["backup"]).read_bytes())


async def cmd_check(a):
    cen = json.loads(Path(a.census).read_text())
    bad = 0
    async with Box(a.host) as box:
        for s in cen["sites"]:
            b = await box.download(s["path"])
            h = md5(b) if b else None
            ok = bool(h and h.startswith(a.want))
            bad += not ok
            print(f"{s['path']}: {h[:8] if h else 'unreadable'} "
                  f"[{version_of(b) or '-'}] {'ok' if ok else '!!! want ' + a.want}")
    print("SITES: " + ("every one " + a.want if not bad else f"{bad} differ"))
    return 1 if bad else 0


def selftest():
    lst = ("C:\\WINDOWS\\system32\\retroicd.dll\r\nC:\\Games\\Quake2Complete\\retrogl.dll\r\n\r\n"
           "File Not Found\r\nc:\\games\\quake2complete\\RETROGL.DLL\r\n")
    assert parse_listing(lst) == [r"C:\WINDOWS\system32\retroicd.dll", r"C:\Games\Quake2Complete\retrogl.dll"]
    ours = b"xx[voodoo-cleanroom 0.1.100]yy"
    pgo = b"zz[voodoo-cleanroom 0.1.106-pgo124h]"
    sites, other = classify({SYS_ICD: ours, r"C:\Games\Q3\retrogl.dll": pgo,
                             r"C:\WINDOWS\system32\opengl32.dll": b"MZ microsoft", r"C:\X\opengl32.dll": None})
    assert [s["version"] for s in sites] == ["0.1.106-pgo124h", "0.1.100"]
    assert {o["path"] for o in other} == {r"C:\WINDOWS\system32\opengl32.dll", r"C:\X\opengl32.dll"}
    assert census_ok(sites) is None
    s2, o2 = classify({r"C:\vcr\retrogl.dll": ours, r"D:\Games\X\opengl32.dll": ours})
    assert [s["path"] for s in s2] == [r"D:\Games\X\opengl32.dll"] and "not touched" in o2[0]["why"] \
        and o2[0]["path"] == r"C:\vcr\retrogl.dll"
    assert census_ok([s for s in sites if s["path"] != SYS_ICD])     # no system ICD: refused
    assert census_ok([]) is not None                                 # nothing found: refused
    assert fixed_drives({"drives": [{"root": "A:\\", "type": "removable"}, {"root": "D:\\", "type": "fixed"},
                                    {"root": "E:\\", "type": "cdrom"}, {"root": "S:\\", "type": "network"}]}) \
        == ["C", "D"]
    assert fixed_drives({}) == ["C"]
    assert backup_name(r"C:\Games\Quake 2\retrogl.dll") == "C_Games_Quake_2_retrogl.dll.bin"
    print("SELFTEST OK")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", nargs="?", choices=("census", "deploy", "check", "rollback"))
    ap.add_argument("--host", default=HOST)
    ap.add_argument("--out")
    ap.add_argument("--census")
    ap.add_argument("--backup")
    ap.add_argument("--icd")
    ap.add_argument("--want")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    need = {"census": ("out", "backup"), "deploy": ("census", "icd", "want"),
            "check": ("census", "want"), "rollback": ("census", "backup")}.get(a.cmd)
    if need is None or any(getattr(a, n) is None for n in need):
        ap.error(f"{a.cmd or 'a command'} needs --" + " --".join(need or ("census",)))
    fn = {"census": cmd_census, "deploy": cmd_deploy, "check": cmd_check, "rollback": cmd_rollback}[a.cmd]
    return asyncio.run(fn(a))


if __name__ == "__main__":
    sys.exit(main())
