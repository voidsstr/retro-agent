#!/usr/bin/env python3
"""One connection to .243: the state this stage must leave as found, plus a tick anchor.
(iter1222 copy of dither1222/measure/tools/boxstate.py: the export path, and more files read.)
Agent-internal commands only (no EXEC). Graceful close."""
import asyncio, hashlib, json, re, sys, time
sys.path.insert(0, "/home/voidsstr/.cache/v2iter-1222/v2iter")
from client.retro_protocol import RetroConnection

HOST = "192.168.1.243"

async def main(out, anchor_n=12):
    c = RetroConnection(HOST, 9898)
    await c.connect("retro-agent-secret", timeout=20.0)
    res = {"host_time_start": time.time()}
    try:
        async def txt(cmd):
            st, d = await c.send_command(cmd, timeout=60)
            return st, d.decode("latin-1", "replace")
        res["ping"] = (await txt("PING"))[1].strip()
        # tick anchor: SYSINFO uptime_seconds = GetTickCount()/1000; catch an increment
        samples = []
        for _ in range(anchor_n):
            t0 = time.time()
            st, d = await txt("SYSINFO")
            t1 = time.time()
            j = json.loads(d)
            samples.append({"t0": t0, "t1": t1, "uptime_s": j.get("uptime_seconds")})
            await asyncio.sleep(0.25)
        res["anchor"] = samples
        res["sysinfo"] = j
        st, d = await txt("GAMESYNC STATUS")
        res["gamesync"] = json.loads(d) if d.strip().startswith("{") else d
        st, d = await txt("WINLIST")
        wl = json.loads(d)
        res["winlist"] = wl
        res["dialogs"] = [w for w in (wl.get("windows") if isinstance(wl, dict) else wl) if w.get("class") == "#32770"]
        st, d = await txt("PROCLIST")
        res["procs"] = sorted({p["name"].split("\\")[-1].upper() for p in json.loads(d)})
        for k, path in (("q2", r"E:\GAMES\Quake2Win9x"), ("hl", r"E:\GAMES\HalfLife1"), ("v2", r"C:\V2")):
            st, d = await txt("DIRLIST " + path)
            try:
                ents = json.loads(d)
                ents = ents.get("entries", ents) if isinstance(ents, dict) else ents
                res[k + "_dlls"] = sorted((e.get("name"), e.get("size")) for e in ents
                                          if str(e.get("name", "")).lower().endswith((".dll", ".bmp", ".log")))
            except Exception:
                res[k + "_dlls"] = d[:400]
        # full listings (names, sizes) of the folders this stage's runs write into, and E:\ itself
        for k, path in (("ls_q2_root", r"E:\GAMES\Quake2Win9x"), ("ls_q2_baseq2", r"E:\GAMES\Quake2Win9x\baseq2"),
                        ("ls_hl_root", r"E:\GAMES\HalfLife1"), ("ls_hl_valve", r"E:\GAMES\HalfLife1\valve"),
                        ("ls_v2", r"C:\V2"), ("ls_e_root", "E:\\")):
            st, d = await txt("DIRLIST " + path)
            try:
                ents = json.loads(d)
                ents = ents.get("entries", ents) if isinstance(ents, dict) else ents
                res[k] = sorted([e.get("name"), e.get("size")] for e in ents)
            except Exception:
                res[k] = d[:400]
        for name in (r"E:\GAMES\Quake2Win9x\glide2x.dll", r"E:\GAMES\Quake2Win9x\glide3x.dll",
                     r"E:\GAMES\Quake2Win9x\3dfxgl.dll",
                     # iter1222 additions: 3dfx's system Glides, both games' configs, Q2's autoexec
                     r"C:\WINDOWS\SYSTEM\GLIDE2X.DLL", r"C:\WINDOWS\SYSTEM\GLIDE3X.DLL",
                     r"E:\GAMES\Quake2Win9x\baseq2\config.cfg", r"E:\GAMES\Quake2Win9x\baseq2\autoexec.cfg",
                     r"E:\GAMES\HalfLife1\valve\config.cfg", r"E:\GAMES\HalfLife1\3dfxgl.dll",
                     r"E:\GAMES\HalfLife1\valve\qconsole.log", r"E:\GAMES\HalfLife1\valve\voice_ban.dt"):
            st, d = await c.send_command("DOWNLOAD " + name, timeout=60)
            res.setdefault("md5", {})[name] = (hashlib.md5(d).hexdigest(), len(d)) if st == 1 else ("ERR", d[:100].decode("latin-1"))
        st, d = await txt(r"REGREAD HKCU Software\Valve\Half-Life\Settings")
        try:   # the Settings key holds the CD key: names matching key/serial/password are never kept
            vals = json.loads(d).get("values", [])
            res["hl_settings"] = {v["name"]: v.get("data") for v in vals
                                  if not re.search(r"key|serial|password|token", v["name"], re.I)}
        except Exception as e:  # noqa: BLE001
            res["hl_settings"] = "unparsed (%s)" % type(e).__name__
    finally:
        res["host_time_end"] = time.time()
        await c.close()
    json.dump(res, open(out, "w"), indent=1)
    print(json.dumps({k: v for k, v in res.items() if k not in ("winlist", "anchor", "sysinfo")}, indent=1)[:4000])
    a = res["anchor"]
    print("anchor:", [(round(s["t0"] % 1000, 2), s["uptime_s"]) for s in a])

asyncio.run(main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 12))
