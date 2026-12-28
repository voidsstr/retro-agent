#!/usr/bin/env python3
"""smoke_all.py [title ...] - start each Glide 2 title on .243 from its STAGED launcher (the
desktop shortcut's own .bat), prove it ran on OUR Glide, photograph a rendered frame, close it.

Voodoo 2 lane, 2026-12-28 (README.md beside this file). For each title:
  - refuses while any game image of the list runs or a #32770 dialog is up;
  - writes C:\\V2S\\R.BAT: SET FX_V2_TRACE / FX_V2_SHOT / FX_V2_SHOT_SWAPS (only our Glide reads
    them - 3dfx's 3.02.02 kit has no such variables), cd to the title, CALL the staged launcher.
    So a trace file proves our glide2x.dll was the one loaded, and a shot is the back buffer
    of a frame it rendered (pre-filter, pre-gamma: voodoo2/README.md "FX_V2_SHOT");
  - LAUNCHes it (a line under 127 characters), waits for the last shot or the timeout;
  - closes the game the way the lane's runners do: the engine's console quit when the game has
    the focus (Quake family, Half-Life: `quit`; UE1: `exit`), else WM_CLOSE through WINKEY9X;
    a fault dialog owned by the game is closed with its own Close/OK button (never PROCKILL a
    faulted Win9x process); a game still up with no dialog is PROCKILLed and GLRESET9 hands the
    monitor back to the 2D card (v2run.py quit_game);
  - DOWNLOADs the trace and the shots (BMP -> PNG) into <out>/<title>/, record.json per title.
One connection per title, closed gracefully; no EXEC, no UIKEY unless the game has the focus.
"""
import asyncio
import io
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
V2 = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, V2)
import v2run  # noqa: E402
import hlrun  # noqa: E402

sys.path.insert(0, v2run.REPO)
from client.retro_protocol import RetroConnection  # noqa: E402

HOST = "192.168.1.243"
WORK = "C:\\V2S"
WINKEY = "C:\\RETRO_AGENT\\WINKEY9X.EXE"
# title, folder under E:\GAMES, staged launcher (launch.txt column 1), image, quit, swaps, timeout s
TITLES = [
    ("Quake2Win9x", "Quake2Win9x", "Play Quake II - Voodoo.bat", "QUAKE2.EXE", "q2", "250,600", 120),
    ("Quake2Complete", "Quake2Complete", "Play Quake II - The Reckoning - Voodoo.bat", "QUAKE2.EXE",
     "q2", "250,600", 120),
    ("Quake1", "Quake1", "Q1V640.BAT", "GLQUAKE.EXE", "q2", "250,900", 120),
    ("HexenII", "HexenII", "Play Hexen II - Voodoo.bat", "GLH2.EXE", "q2", "250,600", 150),
    ("HalfLife1", "HalfLife1", "Play Half-Life - Voodoo.bat", "HL.EXE", "hl", "150,400", 150),
    ("SiNGold", "SiNGold", "Play SiN - Voodoo.bat", "SIN.EXE", "q2", "250,600", 180),
    ("UnrealGold", "UnrealGold", "Play Unreal Gold - Voodoo.bat", "UNREAL.EXE", "ue1", "250,600", 180),
    ("UnrealTournament436", "UnrealTournament436", "Play Unreal Tournament 436 - Voodoo.bat",
     "UNREALTOURNAMENT.EXE", "ue1", "250,600", 200),
    ("Carmageddon2", "Carmageddon2", "Play Carmageddon 2 - Voodoo.bat", "CARMA2_HW.EXE", "close",
     "250,600", 150),
    ("DieByTheSword", "DieByTheSword", "DBTS.BAT", "WINDIE.EXE", "close", "250,600", 150),
    ("WCProphecy", "WCProphecy", "WCP.BAT", "PROPHECY.EXE", "close", "250,600", 150),
    ("WCSecretOps", "WCProphecy", "WCSO.BAT", "SECRETOPS.EXE", "close", "250,600", 150),
    ("RogueSquadron", "RogueSquadron", "ROGUESQ.BAT", "ROGUE SQUADRON.EXE", "close", "250,600", 240),
]
# a game's own #32770 window that is not a fault: Half-Life's WON launcher is a dialog-class window
# titled "Half-Life" that stays up behind the engine (seen 2026-12-28 15:53, desktop.png)
OWN_WINDOWS = {"HalfLife1": ("Half-Life",)}
IMAGES = sorted({t[3] for t in TITLES} | {"KINGPIN.EXE", "WPOD3DFX.EXE", "MOTOR.EXE", "NFS2SEA.EXE",
                                          "STARSIEGE.EXE", "CARMA2.EXE"})


def bat(i, folder, launcher, swaps):
    return ("@echo off\r\n"
            f"set FX_V2_TRACE={WORK}\\T{i:02d}.LOG\r\n"
            f"set FX_V2_SHOT={WORK}\\S{i:02d}\r\n"
            f"set FX_V2_SHOT_SWAPS={swaps}\r\n"
            "E:\r\n"
            f"cd \\GAMES\\{folder}\r\n"
            f"call \"{launcher}\"\r\n"
            "C:\r\n"
            "cls\r\n").encode("ascii")


async def listing(box, folder):
    st, d = await box.cmd("DIRLIST " + folder)
    if st == 0xFF:
        return None
    return {e["name"].upper(): e for e in json.loads(d)}


async def game_windows(box, pids):
    wl = await box.winlist()
    if not wl:
        return wl, []
    j = json.loads(wl)
    wins = j if isinstance(j, list) else j.get("windows", [])
    return wl, [w for w in wins if (int(w.get("pid") or 0) & 0xFFFFFFFF) in pids]


async def close_fault(box, image, rec):
    t = await v2run.read_dialogs(box)
    if t is None:
        rec["fault"] = "WINTEXT9 gave nothing - left alone"
        return False
    rec["wintext"] = t[:4000]
    want = image.rsplit(".", 1)[0].upper()
    for d in hlrun.parse_wintext(t):
        title = str(d.get("title", "")).strip().upper()
        if title == want or title.startswith(want[:6]):
            for label in ("Close", "OK"):
                b = hlrun.button(d, label)
                if b:
                    await box.cmd("UICLICK %d %d" % b)
                    rec["fault"] = "closed %r with its %s button" % (d.get("title"), label)
                    return True
    rec["fault"] = "a dialog is up that is not %s's - left alone" % image
    return False


async def quit_game(box, image, how, rec):
    for attempt in range(2):
        pids = await box.pids(image)
        if not pids:
            return "exited" if attempt else "already gone"
        wl, wins = await game_windows(box, pids)
        if wl and v2run.game_focused(wl, pids) and how in ("q2", "ue1", "hl"):
            # -toconsole leaves Half-Life's console open, where TILDE would close it: try the
            # bare quit first there, TILDE first elsewhere, and the other way on the second go
            tilde = (how != "hl") != bool(attempt)
            keys = (("UIKEY TILDE",) if tilde else ()) + (
                "UIKEY TEXT:" + ("exit" if how == "ue1" else "quit"), "UIKEY RETURN")
            for k in keys:
                await box.cmd(k)
                await asyncio.sleep(1.5)
            label = "console " + ("exit" if how == "ue1" else "quit")
        else:
            titled = [w for w in wins if w.get("title")]
            if not titled:
                rec.setdefault("quit_notes", []).append("no titled window of %s" % image)
                break
            sub = titled[0]["title"][:40].replace('"', "")
            await box.cmd('LAUNCH %s "%s" CLOSE' % (WINKEY, sub))
            label = "WM_CLOSE"
        for _ in range(12):
            await asyncio.sleep(3)
            if not await box.pids(image):
                return label
        dl = await box.winlist_dialogs()
        if dl:
            rec["dialogs_at_quit"] = dl
            if await close_fault(box, image, rec):
                await asyncio.sleep(6)
                if not await box.pids(image):
                    await glreset(box, rec)
                    return "fault dialog closed"
            return "left (a dialog is up)"
    dl = await box.winlist_dialogs()
    if dl:
        rec["dialogs_at_quit"] = dl
        return "left (a dialog is up)"
    await box.kill(image)
    await asyncio.sleep(3)
    await glreset(box, rec)
    return "killed (no dialog; GLRESET9 run)"


async def glreset(box, rec):
    try:
        rec["glreset"] = await v2run.glreset(box)
    except Exception as e:  # noqa: BLE001
        rec["glreset"] = "error %s" % e


async def one(i, spec, out):
    name, folder, launcher, image, how, swaps, timeout = spec
    od = os.path.join(out, name)
    os.makedirs(od, exist_ok=True)
    rec = {"title": name, "launcher": "E:\\GAMES\\%s\\%s" % (folder, launcher), "image": image,
           "swaps": swaps, "started": time.strftime("%H:%M:%S")}
    c = RetroConnection(HOST, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    box = v2run.Box(c)
    try:
        st, d = await box.cmd("PROCLIST")
        running = set(v2run.names(d)) & set(IMAGES)
        dl = await box.winlist_dialogs()
        if running or dl:
            rec["refused"] = "running %s, dialogs %s" % (sorted(running), dl)
            return rec
        await box.cmd("MKDIR " + WORK)
        have = await listing(box, WORK) or {}
        for n in have:
            if n.startswith(("T%02d." % i, "S%02d_" % i)):
                await box.cmd("DELETE %s\\%s" % (WORK, n))
        await box.put(WORK + "\\R.BAT", bat(i, folder, launcher, swaps))
        line = "LAUNCH %s\\R.BAT" % WORK
        assert len(line) < 127
        await box.cmd(line)
        last = "S%02d_%s.BMP" % (i, swaps.split(",")[-1])
        t0 = time.time()
        seen_game = False
        while time.time() - t0 < timeout:
            await asyncio.sleep(5)
            if await box.pids(image):
                seen_game = True
            have = await listing(box, WORK) or {}
            if last in have:
                await asyncio.sleep(3)
                break
            if seen_game and not await box.pids(image):
                rec["exited_early"] = round(time.time() - t0)
                break
            dl = [x for x in (await box.winlist_dialogs() or [])
                  if x.get("title") not in OWN_WINDOWS.get(name, ())]
            if dl:
                rec["dialog_during"] = dl
                break
        rec["seen_game"] = seen_game
        rec["waited_s"] = round(time.time() - t0)
        try:
            st, bmp = await box.cmd("SCREENSHOT 1")
            from PIL import Image
            Image.open(io.BytesIO(bmp)).save(os.path.join(od, "desktop.png"), optimize=True)
        except Exception as e:  # noqa: BLE001
            rec["desktop_shot"] = str(e)[:100]
        rec["quit"] = await quit_game(box, image, how, rec)
        await asyncio.sleep(8)          # the launcher's DESKFIX9 + CLS, then its DOS box closes
        have = await listing(box, WORK) or {}
        tr = await box.read("%s\\T%02d.LOG" % (WORK, i))
        rec["trace"] = tr is not None
        if tr is not None:
            with open(os.path.join(od, "trace.log"), "wb") as f:
                f.write(tr)
            rec["trace_lines"] = tr.count(b"\n")
        rec["shots"] = []
        for n in sorted(have):
            if n.startswith("S%02d_" % i) and n.endswith(".BMP"):
                b = await box.read("%s\\%s" % (WORK, n))
                if b:
                    from PIL import Image
                    img = Image.open(io.BytesIO(b))
                    png = n.lower().replace(".bmp", ".png")
                    img.save(os.path.join(od, png), optimize=True)
                    ext = img.convert("L").getextrema()
                    rec["shots"].append({"file": png, "size": img.size, "luma_extrema": ext})
                await box.cmd("DELETE %s\\%s" % (WORK, n))
        rec["after_running"] = sorted(set(v2run.names((await box.cmd("PROCLIST"))[1])) & set(IMAGES))
        rec["after_dialogs"] = await box.winlist_dialogs()
    finally:
        try:
            await c.close()
        except Exception:  # noqa: BLE001
            pass
        with open(os.path.join(od, "record.json"), "w") as f:
            json.dump(rec, f, indent=1, default=str)
    return rec


async def main(argv):
    out = HERE
    sel = [t for t in TITLES if not argv or t[0] in argv]
    for spec in sel:
        i = [t[0] for t in TITLES].index(spec[0]) + 1
        rec = await one(i, spec, out)
        print(json.dumps({k: rec.get(k) for k in ("title", "refused", "seen_game", "waited_s", "trace",
                                                  "trace_lines", "quit", "exited_early", "dialog_during",
                                                  "dialogs_at_quit", "after_running", "after_dialogs")},
                         default=str))
        print("   shots:", [(s["file"], s["luma_extrema"]) for s in rec.get("shots", [])])
        if rec.get("refused") or (rec.get("quit") or "").startswith("left") or rec.get("after_dialogs"):
            print("!!! stopping: the box needs a look")
            return 1
        await asyncio.sleep(10)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1:])))
