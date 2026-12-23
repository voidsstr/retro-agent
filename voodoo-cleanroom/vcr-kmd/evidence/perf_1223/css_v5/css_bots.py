#!/usr/bin/env python3
"""css_bots.py - Counter-Strike: Source v34 in game on .124 (vcr-kmd D3D HAL):
a de_dust2 bot match watched as a spectator, photographed with the agent's
GDI SCREENSHOT 0, then closed through the game's own console (2026-12-23).

    css_bots.py --name css_run5_dust2 --w 1280 --h 960 --load 150 --shots 6 --gap 15

What it does, in order (one connection per call, closed gracefully):
  1. uploads C:\\vcr\\onbox\\<name>.bat (cd /d to the tree, start hl2.exe with
     -condebug +bot_quota +cl_showfps 1 +map de_dust2) and LAUNCHes it;
  2. waits --load seconds for the map (255 MB: the load pages), checking only
     PROCLIST/WINLIST every 30 s - a new #32770 dialog or hl2.exe gone ends it;
  3. with hl2.exe in the foreground: TILDE, `jointeam 1` (spectator),
     `spec_mode 4` (in-eye), TILDE - keys go to the FOCUSED window, so every
     key is sent only while the game owns the foreground; then one click on the
     MOTD panel's OK button (--ok, a fraction of the screen; run 5 left the
     panel over every frame) - Source's VGUI reads the OS cursor, so an
     absolute click lands;
  4. --shots frames, --gap seconds apart;
  5. closes it: TILDE, `exit`, RETURN; then WM_CLOSE by PID; then a forced
     kill by PID - never by image name; checks DISPLAYCFG and dialogs after.
No vcrctl/vcrlog while hl2.exe exists (the .124 D3D rule). Writes run.json.
"""
import argparse
import asyncio
import io
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from client.retro_protocol import RetroConnection  # noqa: E402

HOST = "192.168.1.124"
SECRET = "retro-agent-secret"
TREE = r"C:\Games\CounterStrikeSourceV34"


def log(msg):
    print(time.strftime("%H:%M:%S ") + msg, flush=True)


async def call(cmd, timeout=60, payload=None):
    t0 = time.time()
    last = None
    while time.time() - t0 < 120:
        try:
            c = RetroConnection(HOST, 9898)
            await c.connect(SECRET, timeout=15)
            try:
                return await c.send_command(cmd, binary_payload=payload, timeout=timeout)
            finally:
                await c.close()
        except Exception as e:  # noqa: BLE001
            last = e
            log(f"  agent call {cmd[:40]!r} failed: {type(e).__name__}: {e}; retrying")
            await asyncio.sleep(5)
    raise RuntimeError(f"agent silent for 120 s (last: {last})")


async def text(cmd, timeout=60):
    st, d = await call(cmd, timeout)
    return d.decode("latin1", "replace")


async def hl2_pids():
    j = json.loads(await text("PROCLIST"))
    items = j if isinstance(j, list) else j.get("processes", [])
    return {int(x["pid"]) for x in items if (x.get("name") or "").lower() == "hl2.exe"}


async def winlist():
    try:
        return json.loads(await text("WINLIST", 30))
    except ValueError:
        return {}


async def shot(path):
    from PIL import Image
    st, d = await call("SCREENSHOT 0", 120)
    if st == 0xFF:
        return {"error": d.decode("latin1", "replace")[:200]}
    img = Image.open(io.BytesIO(d))
    img.save(path, optimize=True)
    g = img.convert("L")
    return {"file": path.name, "size": img.size, "luma_extrema": g.getextrema()}


async def keys(seq, pids):
    """Send keys only while hl2.exe owns the foreground; False if it does not."""
    for k in seq:
        fg = (await winlist()).get("foreground") or {}
        if int(fg.get("pid") or 0) not in pids:
            log(f"  focus is {fg.get('class')}/{fg.get('title')} - key {k!r} NOT sent")
            return False
        await text(f"UIKEY {k}", 30)
        await asyncio.sleep(1.2)
    return True


async def main(a):
    out = Path(a.outdir) / a.name
    out.mkdir(parents=True, exist_ok=True)
    rec = {"name": a.name, "t_start": time.strftime("%Y-%m-%d %H:%M:%S")}
    args = (f"-game cstrike -novid -fullscreen -w {a.w} -h {a.h} -freq {a.hz} -condebug "
            f"+sv_lan {a.lan} +bot_quota {a.bots} +bot_join_after_player 0 +cl_showfps 1 +map {a.map}")
    rec["args"] = args
    rec["display_before"] = (await text("DISPLAYCFG get")).strip()
    wl = await winlist()
    if ((wl.get("foreground") or {}).get("class")) == "WindowsScreenSaverClass":
        await text("UIKEY SHIFT")
        await asyncio.sleep(3)
    dlg0 = {w.get("hwnd") for w in (wl.get("windows") or []) if w.get("class") == "#32770"}
    bat = "\r\n".join(["@echo off", f'cd /d "{TREE}"', f'start "" hl2.exe {args}', "exit", ""])
    (out / f"{a.name}.bat").write_text(bat)
    wrap = rf"C:\vcr\onbox\{a.name}.bat"
    await text(r"MKDIR C:\vcr\onbox")
    await call(f"UPLOAD {wrap}", payload=bat.encode("latin1"))
    t0 = time.time()
    rec["launch"] = (await text(f"LAUNCH {wrap}")).strip()
    log(f"launched: {rec['launch'][:100]}")
    pids = set()
    rec["events"] = []
    while time.time() - t0 < a.load:
        await asyncio.sleep(30)
        pids |= await hl2_pids()
        wl = await winlist()
        dlg = [(w.get("title"), w.get("pid")) for w in (wl.get("windows") or [])
               if w.get("class") == "#32770" and w.get("hwnd") not in dlg0]
        alive = bool(await hl2_pids())
        log(f"  {time.time() - t0:5.0f}s hl2 alive={alive} dialogs={dlg}")
        if dlg or (pids and not alive):
            rec["events"].append({"t": round(time.time() - t0), "dialogs": dlg, "alive": alive})
            break
    pids = await hl2_pids()
    rec["hl2_pids"] = sorted(pids)
    if pids:
        rec["spectate_keys_sent"] = await keys(
            ["TILDE", "TEXT:jointeam 1", "RETURN", "TEXT:spec_mode 4", "RETURN", "TILDE"], pids)
        await asyncio.sleep(3)
        if a.ok:
            fx, fy = (float(v) for v in a.ok.split(","))
            x, y = round(fx * a.w), round(fy * a.h)
            s0 = await shot(out / f"{a.name}_motd.png")
            fg = (await winlist()).get("foreground") or {}
            if int(fg.get("pid") or 0) in pids:
                rec["motd_ok"] = {"x": x, "y": y, "before": s0,
                                  "reply": (await text(f"UICLICK {x} {y}", 30)).strip()[:80]}
            else:
                rec["motd_ok"] = {"x": x, "y": y, "before": s0, "reply": "NOT sent: focus elsewhere"}
            log(f"  MOTD OK click: {rec['motd_ok']}")
        await asyncio.sleep(5)
        rec["shots"] = []
        for i in range(a.shots):
            s = await shot(out / f"{a.name}_{i:02d}.png")
            s["t"] = round(time.time() - t0, 1)
            rec["shots"].append(s)
            log(f"  shot {i}: {s}")
            await asyncio.sleep(a.gap)
        rec["exit_keys_sent"] = await keys(["TILDE", "TEXT:exit", "RETURN"], pids)
        for _ in range(10):
            await asyncio.sleep(4)
            if not (await hl2_pids()) & pids:
                break
        left = (await hl2_pids()) & pids
        if left:
            rec["wm_close"] = [(await text(f"EXEC taskkill /pid {p}", 30)).strip()[:160] for p in left]
            await asyncio.sleep(20)
            left = (await hl2_pids()) & pids
        if left:
            rec["forced"] = [(await text(f"EXEC taskkill /f /pid {p}", 30)).strip()[:160] for p in left]
            await asyncio.sleep(5)
            left = (await hl2_pids()) & pids
        rec["survived"] = sorted(left)
    await asyncio.sleep(6)
    rec["display_after"] = (await text("DISPLAYCFG get")).strip()
    wl = await winlist()
    rec["dialogs_after"] = [(w.get("title"), w.get("pid")) for w in (wl.get("windows") or [])
                            if w.get("class") == "#32770" and w.get("hwnd") not in dlg0]
    rec["t_end"] = time.strftime("%Y-%m-%d %H:%M:%S")
    (out / "run.json").write_text(json.dumps(rec, indent=1))
    log(f"done: display {rec['display_after']} dialogs {rec['dialogs_after']}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--w", type=int, default=1280)
    ap.add_argument("--h", type=int, default=960)
    ap.add_argument("--hz", type=int, default=85)
    ap.add_argument("--map", default="de_dust2")
    ap.add_argument("--bots", type=int, default=6)
    ap.add_argument("--load", type=int, default=150)
    ap.add_argument("--shots", type=int, default=6)
    ap.add_argument("--gap", type=int, default=15)
    ap.add_argument("--lan", type=int, default=1, help="sv_lan: 1 = no master-server traffic")
    ap.add_argument("--ok", default="0.219,0.778",
                    help="MOTD OK button as fractions of the screen (run 5: 175,467 at 800x600); '' = no click")
    ap.add_argument("--outdir", default=str(Path(__file__).resolve().parent))
    asyncio.run(main(ap.parse_args()))
