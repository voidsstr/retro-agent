#!/usr/bin/env python3
r"""stack.py - read-only: the stack and the refresh settings on .124, before and after the 85 Hz A/B
(perf_0102/refresh85, clean-room lane, 2027-01-02). Nothing is written to the box.

Reads, on one connection (DOWNLOAD / REGREAD / GAMERES only, no EXEC):
  - md5 of system32 glide3x.dll, retroicd.dll, glide2x.dll (g2on3), the three game-local retrogl.dll,
    and the kernel pair vcrmp.sys / vcrdd.dll;
  - every refresh name our ICD reads (FX_GLIDE_REFRESH_RATE, SSTV2_REFRESH_RATE, MESA_FX_REFRESH) and
    FX_GLIDE_SWAPINTERVAL, in HKLM ...\Session Manager\Environment and HKCU\Environment;
  - GAMERES: the desktop mode and the driver's best rate for 1024x768.

  python3 stack.py --out stack_before.json --expect        # refuse unless the stack is the brief's
  python3 stack.py --out stack_after.json --compare stack_before.json
  python3 stack.py --selftest
Exit 0 = as expected / as found; 1 = a difference (printed); 3 = the box did not answer.
"""
import argparse, asyncio, hashlib, json, sys
from pathlib import Path
REPO = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(REPO))

HOST = "192.168.1.124"
FILES = {
    "glide3x": r"C:\WINDOWS\system32\glide3x.dll",
    "retroicd": r"C:\WINDOWS\system32\retroicd.dll",
    "glide2x": r"C:\WINDOWS\system32\glide2x.dll",
    "q2_retrogl": r"C:\Games\Quake2Complete\retrogl.dll",
    "q3_retrogl": r"C:\Games\Quake3-TeamArena\retrogl.dll",
    "rtcw_retrogl": r"C:\Games\ReturnToCastleWolfenstein\retrogl.dll",
    "vcrmp": r"C:\WINDOWS\system32\drivers\vcrmp.sys",
    "vcrdd": r"C:\WINDOWS\system32\vcrdd.dll",
}
EXPECT = {"glide3x": "1a9c053b", "retroicd": "db0685a6", "glide2x": "2902ff25",
          "q2_retrogl": "db0685a6", "q3_retrogl": "db0685a6", "rtcw_retrogl": "db0685a6"}
ENV_KEYS = {"HKLM": r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment", "HKCU": "Environment"}
REFRESH_NAMES = ("FX_GLIDE_REFRESH_RATE", "SSTV2_REFRESH_RATE", "MESA_FX_REFRESH")
WATCH_NAMES = REFRESH_NAMES + ("FX_GLIDE_SWAPINTERVAL",)


def expect_problems(s):
    out = []
    for k, want in EXPECT.items():
        if (s["md5"].get(k) or "")[:8] != want:
            out.append(f"{k} {FILES[k]}: {(s['md5'].get(k) or 'unreadable')[:8]}, want {want}")
    for root, vals in s["env"].items():
        for n in REFRESH_NAMES:
            if vals.get(n) is not None:
                out.append(f"{root} environment sets {n}={vals[n]} - arm A would not be the ICD's own pick")
    if s["gameres_1024x768"] is None:
        out.append("GAMERES lists no 1024x768 mode")
    elif not s["gameres_1024x768"].endswith("@100"):
        out.append(f"GAMERES 1024x768 best rate is {s['gameres_1024x768']}, not @100 - the A/B has no 100 Hz arm")
    return out


def compare_problems(before, after):
    out = []
    for k in FILES:
        if before["md5"].get(k) != after["md5"].get(k):
            out.append(f"{k}: {str(before['md5'].get(k))[:8]} -> {str(after['md5'].get(k))[:8]}")
    for root in ENV_KEYS:
        for n in WATCH_NAMES:
            b, a = before["env"].get(root, {}).get(n), after["env"].get(root, {}).get(n)
            if b != a:
                out.append(f"{root} {n}: {b!r} -> {a!r}")
    for k in ("desktop", "gameres_1024x768"):
        if before.get(k) != after.get(k):
            out.append(f"{k}: {before.get(k)!r} -> {after.get(k)!r}")
    return out


async def read(host):
    from client.retro_protocol import RetroConnection, RetroProtocolError
    c = RetroConnection(host, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    s = {"md5": {}, "env": {}, "desktop": None, "gameres_1024x768": None}
    try:
        for k, p in FILES.items():
            try:
                s["md5"][k] = hashlib.md5(await c.command_binary(f"DOWNLOAD {p}", timeout=120)).hexdigest()
            except RetroProtocolError:
                s["md5"][k] = None
        for root, path in ENV_KEYS.items():
            j = json.loads(await c.command_text(f"REGREAD {root} {path}", timeout=30))
            vals = {v["name"].upper(): v.get("data") for v in j.get("values", [])}
            s["env"][root] = {n: vals.get(n) for n in WATCH_NAMES}
        g = json.loads(await c.command_text("GAMERES", timeout=60))
        s["desktop"] = g.get("desktop")
        s["gameres_1024x768"] = next((m for m in g.get("modes", []) if m.startswith("1024x768@")), None)
    finally:
        await c.close()
    return s


def selftest():
    good = {"md5": {k: (EXPECT.get(k, "ab" * 4) + "0" * 24) for k in FILES},
            "env": {r: {n: None for n in WATCH_NAMES} for r in ENV_KEYS},
            "desktop": {"w": 1280}, "gameres_1024x768": "1024x768@100"}
    for r in ENV_KEYS:
        good["env"][r]["FX_GLIDE_SWAPINTERVAL"] = "1"
    assert expect_problems(good) == []
    bad = json.loads(json.dumps(good)); bad["env"]["HKCU"]["FX_GLIDE_REFRESH_RATE"] = "85"
    assert any("FX_GLIDE_REFRESH_RATE" in p for p in expect_problems(bad))
    bad = json.loads(json.dumps(good)); bad["md5"]["rtcw_retrogl"] = "5599d4d2" + "0" * 24
    assert any("rtcw_retrogl" in p for p in expect_problems(bad))
    bad = json.loads(json.dumps(good)); bad["gameres_1024x768"] = "1024x768@85"
    assert any("not @100" in p for p in expect_problems(bad))
    assert compare_problems(good, json.loads(json.dumps(good))) == []
    bad = json.loads(json.dumps(good)); bad["env"]["HKLM"]["FX_GLIDE_SWAPINTERVAL"] = "0"
    assert compare_problems(good, bad)
    bad = json.loads(json.dumps(good)); bad["md5"]["vcrmp"] = None
    assert compare_problems(good, bad)
    print("stack.py selftest OK (7 cases)")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default=HOST)
    ap.add_argument("--out")
    ap.add_argument("--expect", action="store_true")
    ap.add_argument("--compare")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    try:
        s = asyncio.run(read(a.host))
    except Exception as e:
        print(f"!!! {a.host} did not answer: {type(e).__name__}: {e}")
        return 3
    if a.out:
        Path(a.out).write_text(json.dumps(s, indent=1) + "\n")
    for k, p in FILES.items():
        print(f"{p}: {(s['md5'][k] or 'unreadable')[:8]}")
    for root in ENV_KEYS:
        print(f"{root} env: " + " ".join(f"{n}={s['env'][root][n]!r}" for n in WATCH_NAMES))
    print(f"GAMERES desktop {s['desktop']}; 1024x768 best {s['gameres_1024x768']}")
    prob = []
    if a.expect:
        prob += expect_problems(s)
    if a.compare:
        prob += compare_problems(json.loads(Path(a.compare).read_text()), s)
    for p in prob:
        print("!!! " + p)
    if a.compare:
        print("STACK: as found" if not prob else "STACK: CHANGED")
    elif a.expect:
        print("STACK: as expected" if not prob else "STACK: NOT as expected")
    return 1 if prob else 0


if __name__ == "__main__":
    sys.exit(main())
