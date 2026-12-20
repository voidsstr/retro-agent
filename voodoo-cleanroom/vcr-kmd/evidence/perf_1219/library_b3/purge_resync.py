#!/usr/bin/env python3
"""Library fix B3/B2 (2026-12-19, clean-room lane) onto a box: purge the titles the fix changed and
redeploy them from the library with GAMESYNC, verifying every post-condition rather than a return
value (CLAUDE.md "Fixing a Staged Game"):

  B3  Carmageddon2 and UnrealGold shipped live game-local 3dfx splash plugins (3DfxSpl*.dll) that
      shadow system32's (our vcrsplash on a vcr-kmd box); the library now carries them as
      <name>.dll.game. GAMESYNC never deletes, so a box keeps the live copies until purged.
  B2  Doom3's launchers (Play DOOM 3.bat, Host DOOM 3 - LAN.bat) add image_useNormalCompression 1
      only where vcrmp runs with our ICD; a box gets them at its next sync.

Per box: refuse if a game from those titles is running; rd /s /q each title and LIST its parent
to prove it is gone; GAMESYNC RESET + START; wait for state=done and check failed_files == 0,
titles_done + titles_gated == titles_total (a box copies only what its gate lets through - .133
reads 46 done + 176 gated = 222) and titles_total == the library's title count; then list each
title: no live 3DfxSpl*.dll, the .game copies present, and the Doom3 launchers byte-identical to
the library's (md5 over DOWNLOAD). DIRLIST answers [] for a folder that is not there, so an empty
listing is "not installed here", never a listing of nothing.

  python3 purge_resync.py 192.168.1.124 [more hosts...]   (one box at a time, in order)
"""
import asyncio, hashlib, json, sys, time
from pathlib import Path

REPO = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection

LIB = Path("/mnt/retro-share/Files/Games-Library")
TITLES = ("Carmageddon2", "UnrealGold")
GAME_EXES = ("carma2_sw.exe", "carma2_hw.exe", "carmageddon2.exe", "unreal.exe")
LAUNCHERS = ("Play DOOM 3.bat", "Host DOOM 3 - LAN.bat")


def lib_titles():
    return sum(1 for p in LIB.iterdir() if p.is_dir() and not p.name.startswith("_"))


def lib_game_files(title):
    return sorted(p.relative_to(LIB / title).as_posix() for p in (LIB / title).rglob("*")
                  if p.is_file() and p.name.lower().startswith("3dfxspl") and p.name.lower().endswith(".dll.game"))


async def listing(c, path):
    st, d = await c.send_command(f"DIRLIST {path}", timeout=30)
    t = d.decode("ascii", "replace")
    if not t.strip().startswith("["):
        return None
    return {e.get("name", "").lower(): e for e in json.loads(t)}


async def one(host):
    c = RetroConnection(host, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    try:
        gd = "C:\\Games"
        st, d = await c.send_command("GAMESYNC STATUS", timeout=30)
        s0 = json.loads(d.decode("ascii", "replace"))
        gd = s0.get("dest") or gd
        if s0.get("state") in ("sizing", "copying"):
            return f"REFUSED: GAMESYNC is {s0.get('state')} - not purging under a running sync"
        procs = json.loads(await c.command_text("PROCLIST"))
        live = sorted({p.get("name", "").lower() for p in procs} & set(GAME_EXES))
        if live:
            return f"REFUSED: {live} running - rd would leave a partial tree"
        for t in TITLES:
            await c.send_command(f'EXEC cmd /c rd /s /q "{gd}\\{t}"', timeout=120)
        parent = await listing(c, gd)
        if parent is None:
            return f"REFUSED: could not list {gd}"
        left = [t for t in TITLES if t.lower() in parent]
        if left:
            return f"PURGE FAILED: {left} still in {gd} (a file held open?) - not syncing"
        await c.send_command("GAMESYNC RESET", timeout=30)
        st, d = await c.send_command("GAMESYNC START", timeout=30)
        started = d.decode("ascii", "replace")
        if "refused" in started.lower() or "not syncing" in started.lower():
            return f"GAMESYNC REFUSED: {started.strip()[:200]}"
        t0, s = time.time(), {}
        while time.time() - t0 < 5400:
            await asyncio.sleep(20)
            st, d = await c.send_command("GAMESYNC STATUS", timeout=30)
            s = json.loads(d.decode("ascii", "replace"))
            if s.get("state") in ("done", "failed", "skipped"):
                break
        nlib = lib_titles()
        res = [f"sync {s.get('state')} titles {s.get('titles_done')} done + {s.get('titles_gated')} gated "
               f"+ {s.get('titles_skipped')} skipped of {s.get('titles_total')} (library {nlib}) "
               f"failed_files {s.get('failed_files')} written {s.get('files_written')}"]
        ok = s.get("state") == "done" and s.get("failed_files") == 0 \
            and (s.get("titles_done") or 0) + (s.get("titles_gated") or 0) == s.get("titles_total") \
            and s.get("titles_total") == nlib
        for t in TITLES:
            want = lib_game_files(t)
            sub = {"UnrealGold": "\\System"}.get(t, "")
            lst = await listing(c, f"{gd}\\{t}{sub}")
            if not lst:
                res.append(f"{t}: NOT DEPLOYED (gated or skipped here?)")
                continue
            liveplug = sorted(n for n in lst if n.startswith("3dfxspl") and n.endswith(".dll"))
            have = sorted(n for n in lst if n.startswith("3dfxspl") and n.endswith(".dll.game"))
            want_names = sorted(Path(w).name.lower() for w in want)
            good = not liveplug and have == want_names
            ok = ok and good
            res.append(f"{t}: live plugins {liveplug or 'none'}, .game {len(have)}/{len(want_names)}"
                       + ("" if good else "  <-- WRONG"))
        dl = await listing(c, f"{gd}\\Doom3")
        if dl and not any(b.lower() in dl for b in LAUNCHERS):
            # .124 (2026-12-20): a Doom3 folder with none of the library's launchers is not a
            # GAMESYNC copy - DOOM 3 is gated there and the V5 benchmark campaign staged its own
            # tree (V56K*.BAT only). Nothing of the library's to compare; say so, never crash.
            res.append("Doom3: folder present but holds none of the library's launchers "
                       "(not a GAMESYNC copy here - gated, hand-staged)")
        elif dl:
            for b in LAUNCHERS:
                data = await c.command_binary(f"DOWNLOAD {gd}\\Doom3\\{b}")
                lib = (LIB / "Doom3" / b).read_bytes()
                same = hashlib.md5(data).hexdigest() == hashlib.md5(lib).hexdigest()
                ok = ok and same
                res.append(f"Doom3\\{b}: {'= library' if same else 'DIFFERS from the library'}")
        else:
            res.append("Doom3: not installed here")
        res.insert(0, "PASS" if ok else "FAIL")
        return "; ".join(res)
    finally:
        await c.close()


async def main(hosts):
    for h in hosts:
        try:
            r = await one(h)
        except Exception as e:
            r = f"ERROR {type(e).__name__}: {e}"
        print(f"{h}: {r}", flush=True)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
