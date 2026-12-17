#!/usr/bin/env python3
"""Read-only snapshot of .124's state after Glide 094 round 2, saved as evidence (r2_post/state_<time>.json).

Records, with the local time of the read:
- the md5 of system32's glide3x.dll and retroicd.dll and of the Quake II / Quake III game-local
  retrogl.dll copies, and whether any glide3x.dll sits beside a game exe (it would shadow system32);
- every FX_GLIDE_OSD* / FX_GLIDE_AA_* value stored where Glide or a launcher would read it, and any
  key that could not be read (the round tool's own readers: read_aaf, stored_glide_switches);
- the kernel's AA switches (vcr-kmd's Diag key: SliAA, SliAALive, ...);
- whether a game is running (PROCLIST); every C:\\glideaa*.log (size, DIRLIST time, md5), and the box's
  map log C:\\RETRO_AGENT\\cr\\maplog.txt (md5 against r2_post/maplog_ab.txt, its time calibrating DIRLIST's).

Nothing is written to the box. The readers come from v56k_aa_round.py in the checkout given by
--tools (the round tool with GLIDE_SWITCHES_NOT_STORED; on 2026-12-17 that is a checkout of
worktree-glide094 at ad496dfa - master's copy predates it until Glide 094 lands).

  python3 r2_readback.py --tools /path/to/checkout-of-ad496dfa
"""
import argparse, asyncio, hashlib, json, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOST = "192.168.1.124"
DLLS = {
    "system32_glide3x": r"C:\WINDOWS\system32\glide3x.dll",
    "system32_retroicd": r"C:\WINDOWS\system32\retroicd.dll",
    "quake2_retrogl": r"C:\Games\Quake2Complete\retrogl.dll",
    "quake3_retrogl": r"C:\Games\Quake3-TeamArena\retrogl.dll",
}
GAME_DIRS = [r"C:\Games\Quake2Complete", r"C:\Games\Quake3-TeamArena", r"C:\Games\Doom3"]
GAME_EXES = ("quake2.exe", "quake3.exe", "ioquake3.x86.exe", "doom3.exe", "doom3_v5.exe")


async def main(a):
    sys.path.insert(0, str(Path(a.tools) / "scripts" / "benchmarks"))
    sys.path.insert(0, str(Path(a.tools)))
    import v56k_aa_round as r
    from client.retro_protocol import RetroConnection

    rec = {"host": HOST, "read_at": time.strftime("%Y-%m-%d %H:%M:%S %Z"), "tools": str(a.tools)}
    class_key = await r.glide_class_key(HOST)
    rec["glide_class_key"] = class_key
    rec["diag"] = await r.read_diag(HOST)
    reads = await r.read_aaf(HOST, class_key)
    rec["keys_read"] = [f"{root}\\{path}: " + ("absent" if v == r.AAF_KEY_ABSENT else
                                                "UNREADABLE" if v is None else f"{len(v)} value(s)")
                        for (root, path), v in reads.items()]
    rec["fx_glide_aa_stored"] = [f"{x}\\{p}:{n}={d}" for x, p, n, d in r.aaf_leftovers_from(reads)]
    rec["fx_glide_osd_stored"] = [f"{x}\\{p}:{n}={d}" for x, p, n, d in r.stored_glide_switches(reads)]
    rec["unreadable_keys"] = [f"{x}\\{p}" for x, p in r.aaf_unreadable(reads)]

    c = RetroConnection(HOST, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    try:
        rec["md5"] = {}
        for k, p in DLLS.items():
            try:
                rec["md5"][k] = hashlib.md5(await c.command_binary(f"DOWNLOAD {p}")).hexdigest()
            except Exception as e:
                rec["md5"][k] = f"UNREADABLE: {e}"
        rec["glide3x_beside_a_game"] = []
        for d in GAME_DIRS:
            st, data = await c.send_command(f"DIRLIST {d}")
            names = [x["name"] for x in json.loads(data.decode("ascii", "replace") or "[]")]
            rec["glide3x_beside_a_game"] += [f"{d}\\{n}" for n in names if n.lower() == "glide3x.dll"]
        procs = (await c.command_text("PROCLIST")).lower()
        rec["games_running"] = [e for e in GAME_EXES if e in procs]

        async def entry(dirpath, name_pred):
            st, data = await c.send_command(f"DIRLIST {dirpath}")
            out = []
            for x in json.loads(data.decode("ascii", "replace") or "[]"):
                if name_pred(x["name"].lower()):
                    full = dirpath.rstrip("\\") + "\\" + x["name"]
                    md5 = hashlib.md5(await c.command_binary(f"DOWNLOAD {full}")).hexdigest()
                    out.append({"path": full, "size": x.get("size"), "dirlist_modified": x.get("modified"), "md5": md5})
            return out
        # DIRLIST's "modified" is the file's FILETIME as stored (UTC); the map log, last written by
        # the round's final DOOM 3 shot at ~00:28 EST, calibrates that (it should read ~05:28).
        rec["glideaa_logs_on_c"] = await entry("C:\\", lambda n: n.startswith("glideaa"))
        rec["box_maplog"] = await entry(r"C:\RETRO_AGENT\cr", lambda n: n == "maplog.txt")
        saved = HERE / "r2_post" / "maplog_ab.txt"
        if saved.exists() and rec["box_maplog"]:
            rec["box_maplog_matches_r2_post_maplog_ab"] = rec["box_maplog"][0]["md5"] == hashlib.md5(saved.read_bytes()).hexdigest()
    finally:
        await c.close()
    out = HERE / "r2_post" / f"state_{time.strftime('%H%M')}.json"
    out.write_text(json.dumps(rec, indent=1) + "\n")
    print(out.name)
    print(json.dumps(rec, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tools", required=True, help="checkout whose scripts/benchmarks/v56k_aa_round.py to use")
    asyncio.run(main(ap.parse_args()))
