#!/usr/bin/env python3
r"""Queue task H5 (library fix B3 on .124, clean-room lane): one title from its STAGED launcher, with
FX_G2ON3_LOG set for that run only, and what the game process really loads.

A wrapper batch on the box sets FX_G2ON3_LOG and CALLs the launcher (LAUNCH and EXEC pass no
environment block, so a game inherits the agent's; the batch's own `set` is what reaches it). Then:
  * the title's tree is listed for a live 3dfx splash plugin (3DfxSpl*.dll, case-insensitive; the
    library ships them as *.game since beb34017);
  * once the board's overlay is up (vcrctl info: "sli_active":1), `tasklist /m` for 3dfxSpl.dll,
    3dfxSpl2.dll, 3dfxSpl3.dll, glide2x.dll and glide3x.dll - does the game's image hold each one;
  * vcrctl fbshot --clut at fixed times after the overlay (what the monitor gets; the JSON's
    tc_clut_kind must be identity or ramp, never palette);
  * WM_CLOSE (taskkill WITHOUT /f), waiting for the process to go; a game that will not close is
    reported and left, never forced;
  * the g2on3 log (gate: no `g2_unsupported` line) and the game's own log, fetched by DOWNLOAD.

  b3_title_check.py <label> --dir C:\Games\Carmageddon2 --bat "Play Carmageddon 2.bat" \
      --image CARMA2_HW.EXE [--log C:\...\game.log] [--host 192.168.1.124]

Evidence goes to ./<label>/ (run.json, fb_*.png, g2on3.log, game.log).
"""
import argparse, asyncio, json, os, sys, time
from pathlib import Path

REPO = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection
from PIL import Image

MODULES = ("3dfxSpl.dll", "3dfxSpl2.dll", "3dfxSpl3.dll", "glide2x.dll", "glide3x.dll")
SHOT_TIMES = (4, 12, 25)


async def text(c, cmd, timeout=60):
    st, d = await c.send_command(cmd, timeout=timeout)
    return d.decode("latin-1", "replace")


async def running(c, image):
    return any(p.get("name", "").lower() == image.lower() for p in json.loads(await text(c, "PROCLIST")))


async def live_plugins(c, d, depth=2):
    """Every 3DfxSpl*.dll (not *.game) under d, two levels deep, case-insensitive."""
    found, todo = [], [(d, 0)]
    while todo:
        p, lv = todo.pop()
        try:
            ents = json.loads(await text(c, f"DIRLIST {p}"))
        except ValueError:
            continue
        for e in ents if isinstance(ents, list) else ents.get("entries", []):
            name = e.get("name", "")
            if e.get("dir") or e.get("is_dir") or e.get("type") == "dir":
                if lv < depth and name not in (".", ".."):
                    todo.append((p + "\\" + name, lv + 1))
            elif name.lower().startswith("3dfxspl") and name.lower().endswith(".dll"):
                found.append(p + "\\" + name)
    return found


async def main(a):
    out = Path(a.label)
    out.mkdir(exist_ok=True)
    rec = {"label": a.label, "dir": a.dir, "bat": a.bat, "image": a.image, "shots": [], "modules": {}}
    glog = rf"C:\vcr\g2on3_{a.label}.log"
    wrap = rf"C:\vcr\h5_{a.label}.bat"
    c = RetroConnection(a.host, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    try:
        gs = json.loads(await text(c, "GAMESYNC STATUS", 30))
        if gs.get("state") not in ("done", "idle", "never", None):
            sys.exit(f"!!! GAMESYNC is {gs.get('state')} - refusing to launch during a sync")
        if await running(c, a.image):
            sys.exit(f"!!! {a.image} is already running - refusing")
        rec["live_plugins"] = await live_plugins(c, a.dir)
        print("live splash plugins in the tree:", rec["live_plugins"] or "none")
        await text(c, f'EXEC cmd /c del /f /q "{glog}" 2>nul')
        bat = (f"@echo off\r\nset FX_G2ON3_LOG={glog}\r\ncd /d \"{a.dir}\"\r\n"
               f"call \"{a.bat}\"\r\n").encode("latin-1")
        await c.send_command(f"UPLOAD {wrap}", binary_payload=bat)
        await text(c, f'EXEC cmd /c start "" /D "{a.dir}" "{wrap}"')
        t0, ov = time.time(), None
        while time.time() - t0 < a.overlay_wait and ov is None:
            if b'"sli_active":1' in (await text(c, r"EXEC C:\vcr\vcrctl.exe info")).encode("latin-1"):
                ov = time.time()
            else:
                await asyncio.sleep(1)
        rec["overlay_at_s"] = round(ov - t0, 1) if ov else None
        print("overlay after", rec["overlay_at_s"], "s")
        for m in MODULES:
            t = (await text(c, f"EXEC tasklist /m {m}")).strip()
            rec["modules"][m] = {"image_holds_it": a.image.lower() in t.lower(), "tasklist": t[-400:]}
            print(f"  {m}: {'LOADED' if rec['modules'][m]['image_holds_it'] else 'not loaded'}")
        for target in SHOT_TIMES if ov else ():
            while time.time() - ov < target:
                await asyncio.sleep(0.3)
            d = await text(c, r"EXEC C:\vcr\vcrctl.exe fbshot C:\vcr\h5.bmp --clut", 120)
            js = [l for l in d.splitlines() if l.startswith("{")]
            j = json.loads(js[-1]) if js else {"raw": d[:300]}
            b = await c.command_binary(r"DOWNLOAD C:\vcr\h5.bmp")
            png = None
            if b[:2] == b"BM":
                tmp = out / "x.bmp"
                tmp.write_bytes(b)
                png = out / f"fb_{target:02d}s.png"
                Image.open(tmp).convert("RGB").save(png)
                tmp.unlink()
            rec["shots"].append({"t_after_overlay": target, "w": j.get("w"), "h": j.get("h"),
                                 "layer": j.get("layer"), "clut": j.get("tc_clut_kind"),
                                 "clut_applied": j.get("tc_clut_applied"), "png": png and png.name})
            print("  shot", rec["shots"][-1])
        if await running(c, a.image):
            await text(c, f'EXEC cmd /c taskkill /im "{a.image}" 2>&1')
            for i in range(30):
                await asyncio.sleep(2)
                if not await running(c, a.image):
                    rec["close"] = f"WM_CLOSE, gone after {2 * (i + 1)} s"
                    break
            else:
                rec["close"] = "STILL RUNNING 60 s after WM_CLOSE - left for the operator, not forced"
        else:
            rec["close"] = "exited by itself before the close"
        print("close:", rec["close"])
        g = await c.command_binary(f"DOWNLOAD {glog}")
        (out / "g2on3.log").write_bytes(g or b"")
        lines = (g or b"").decode("latin-1", "replace").splitlines()
        rec["g2on3_log_lines"] = len(lines)
        rec["g2_unsupported"] = [l for l in lines if "g2_unsupported" in l][:20]
        if a.log:
            gl = await c.command_binary(f"DOWNLOAD {a.log}")
            (out / "game.log").write_bytes(gl or b"")
        await text(c, f'EXEC cmd /c del /f /q "{wrap}"')
        rec["display_after"] = (await text(c, "DISPLAYCFG get")).strip()[:300]
    finally:
        await c.close()
    (out / "run.json").write_text(json.dumps(rec, indent=1))
    bad = rec["live_plugins"] or rec["g2_unsupported"] or any(
        s.get("clut") == "palette" for s in rec["shots"])
    print("RESULT:", "CHECK" if bad else "ok", "- g2on3 log", rec["g2on3_log_lines"], "line(s),",
          len(rec["g2_unsupported"]), "g2_unsupported")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("label")
    ap.add_argument("--dir", required=True)
    ap.add_argument("--bat", required=True)
    ap.add_argument("--image", required=True)
    ap.add_argument("--log", default="")
    ap.add_argument("--host", default="192.168.1.124")
    ap.add_argument("--overlay-wait", type=float, default=45.0)
    asyncio.run(main(ap.parse_args()))
