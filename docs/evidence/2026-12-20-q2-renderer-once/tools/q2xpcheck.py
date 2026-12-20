#!/usr/bin/env python3
"""q2xpcheck.py - how many times a STAGED Quake II launcher on an XP fleet box loads its renderer,
and with which driver, after another run left its own state in config.cfg (2026-12-20).

Quake II 3.20 loads the renderer in VID_Init, before autoexec.cfg runs. Until 2026-12-20 the staged
autoexec.cfg set gl_mode 6, and fleetres.cfg then put the box's own mode back. That marked gl_mode
modified, so ref_gl loaded the whole renderer a second time at every mode but 1024x768. The model is
tests/python/test_q2_renderer_once.py.

This plants a config.cfg that holds a --saved state plus `set logfile "2"` (the log then starts with
config.cfg, so every renderer load is in it). It wakes the box from its screensaver and starts the
launcher the way a desktop shortcut does (LAUNCH on the .bat). It photographs the attract demo, then
quits through the console (TILDE, quit, RETURN), with taskkill only as a fallback, which is recorded.
It reads the ref_*.dll loads, the mode sets, GL_RENDERER and any "could not load" from qconsole.log.
Stock 3.20 logs no LoadLibrary line, so GL_RENDERER is the driver's fingerprint: Microsoft's opengl32
hands the card's own ICD the context, which reports the card, and a driver that fails to load prints
`ref_gl::R_Init() - could not load "<driver>"`.
The box's own config.cfg is put back byte for byte afterwards.

    python3 q2xpcheck.py --host 192.168.1.240 --label before_typical --saved typical --out DIR
        [--bat "Quake II.bat"] [--game baseq2] [--shot-at 15] [--seconds 25]
        [--expect-loads N] [--expect-renderer "Radeon X1950 Pro"] [--extra '<config line>' ...]
Writes DIR/<label>.json, DIR/qconsole_<label>.log, DIR/config_<label>_before.cfg (when there was
one) and DIR/<label>_<s>s.png. Exits 1 when an --expect is given and the run disagrees.
"""
import argparse
import asyncio
import hashlib
import io
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
sys.path.insert(0, REPO)
from client.retro_protocol import RESP_ERROR, RetroConnection  # noqa: E402

TEST_BAT = r"C:\RETRO_AGENT\q2xpt.bat"
SAVED = {   # what another start can leave in config.cfg
    "typical": ['set vid_ref "gl"', 'set gl_driver "opengl32"', 'set gl_mode "3"', 'set vid_fullscreen "1"'],
    "soft": ['set vid_ref "soft"', 'set sw_mode "3"', 'set vid_fullscreen "1"'],
    # the 3dfx MiniGL ships in this tree, so a saved 3dfxgl is a real state - and on a card with no
    # Glide it cannot load at all, so a launcher that does not choose its own driver falls to software
    "wrongdriver": ['set vid_ref "gl"', 'set gl_driver "3dfxgl"', 'set gl_mode "3"', 'set vid_fullscreen "0"'],
}


def planted(saved, extra=()):
    lines = ["// planted by q2xpcheck.py: the state another run left behind"] + SAVED[saved]
    lines += list(extra)
    lines.append('set logfile "2"')
    return ("\r\n".join(lines) + "\r\n").encode("ascii")


def read_log(text):
    return {
        # a load after the loading plaque follows the plaque's own text on the SAME line
        "refs": re.findall(r"------- Loading (ref_\w+\.dll) -------", text),
        "loadlibrary": re.findall(r"^\.\.\.calling LoadLibrary\( '([^']+)' \): (\w+)", text, re.M),
        "modes": re.findall(r"^\.\.\.setting mode (-?\d+):\s*(\d+) (\d+) ?(FS|W)?", text, re.M),
        "gl_renderer": re.findall(r"^GL_RENDERER: (.*?)\s*$", text, re.M),
        "gl_version": re.findall(r"^GL_VERSION: (.*?)\s*$", text, re.M),
        "could_not_load": re.findall(r"^.*(?:could not load|failed to load).*$", text, re.M | re.I),
        "execs": re.findall(r"^execing (\S+)", text, re.M),
    }


async def cmd(c, text, binary_payload=None):
    st, data = await c.send_command(text, binary_payload=binary_payload)
    return st, data


async def text_cmd(c, text):
    st, data = await cmd(c, text)
    return data.decode("latin-1", "replace")


async def procs(c):
    j = json.loads(await text_cmd(c, "PROCLIST"))
    lst = j if isinstance(j, list) else j.get("processes", [])
    return {(p.get("name") or "").lower() for p in lst}


async def foreground(c):
    return json.loads(await text_cmd(c, "WINLIST")).get("foreground") or {}


async def download(c, path):
    st, data = await cmd(c, "DOWNLOAD " + path)
    if st == RESP_ERROR:
        return None
    return data


async def run(a):
    os.makedirs(a.out, exist_ok=True)
    rec = {"host": a.host, "label": a.label, "saved": a.saved, "extra": a.extra, "bat": a.bat,
           "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    c = RetroConnection(a.host, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    try:
        gs = json.loads(await text_cmd(c, "GAMESYNC STATUS"))
        if gs.get("state") not in ("done", "idle", "aborted"):
            raise SystemExit("GAMESYNC is %s - not testing under a sync" % gs.get("state"))
        dest = gs.get("dest") or r"C:\Games"
        tree = dest.rstrip("\\") + "\\Quake2Complete"
        rec["tree"] = tree
        if "quake2.exe" in await procs(c):
            raise SystemExit("quake2.exe is already running - someone may be playing")
        fg = await foreground(c)
        rec["foreground_before"] = fg.get("class")
        if fg.get("class") == "WindowsScreenSaverClass":
            await text_cmd(c, "UIKEY SHIFT")
            await asyncio.sleep(3)
            fg = await foreground(c)
            if fg.get("class") == "WindowsScreenSaverClass":
                raise SystemExit("the screensaver did not close")
        cfg_path = "%s\\%s\\config.cfg" % (tree, a.game)
        log_path = "%s\\%s\\qconsole.log" % (tree, a.game)
        old_cfg = await download(c, cfg_path)
        rec["config_before_md5"] = hashlib.md5(old_cfg).hexdigest() if old_cfg is not None else None
        if old_cfg is not None:
            open(os.path.join(a.out, "config_%s_before.cfg" % a.label), "wb").write(old_cfg)
        if a.line is not None:
            # a direct start, for bisecting the engine: a throwaway batch OUTSIDE the tree
            # (GAMESYNC never deletes, so nothing may be left in a staged title)
            bat = ('@echo off\r\ncd /d "%s"\r\nstart "" quake2.exe %s\r\n' % (tree, a.line)).encode("ascii")
            st, _ = await cmd(c, "UPLOAD " + TEST_BAT, binary_payload=bat)
            if st == RESP_ERROR:
                raise SystemExit("could not write " + TEST_BAT)
        else:
            bat = await download(c, "%s\\%s" % (tree, a.bat))
        if bat is None:
            raise SystemExit("%s is not in %s" % (a.bat, tree))
        rec["bat_md5"] = hashlib.md5(bat).hexdigest()
        rec["bat_start_lines"] = [l for l in bat.decode("latin-1").split("\r\n") if "quake2.exe" in l.lower()]
        auto = await download(c, "%s\\%s\\autoexec.cfg" % (tree, a.game))
        rec["autoexec_md5"] = hashlib.md5(auto).hexdigest() if auto is not None else None
        st, _ = await cmd(c, "UPLOAD " + cfg_path, binary_payload=planted(a.saved, a.extra))
        if st == RESP_ERROR:
            raise SystemExit("could not plant config.cfg")
        fr_path = "%s\\%s\\fleetres.cfg" % (tree, a.game)
        old_fr = await download(c, fr_path) if a.fleetres is not None else None
        if a.fleetres is not None:
            await cmd(c, "UPLOAD " + fr_path,
                      binary_payload=("\r\n".join(a.fleetres.split("|")) + "\r\n").encode("ascii"))
        rec["line"], rec["fleetres_planted"] = a.line, a.fleetres
        try:
            t0 = time.time()
            rec["launch"] = await text_cmd(c, 'LAUNCH "%s"' % (TEST_BAT if a.line is not None
                                                               else "%s\\%s" % (tree, a.bat)))
            up = False
            for _ in range(30):
                await asyncio.sleep(1)
                if "quake2.exe" in await procs(c):
                    up = True
                    break
            rec["started_after_s"] = round(time.time() - t0, 1)
            if not up:
                raise SystemExit("quake2.exe never started")
            while time.time() - t0 < a.shot_at:
                await asyncio.sleep(1)
            st, bmp = await cmd(c, "SCREENSHOT 0")
            if st != RESP_ERROR and bmp[:2] == b"BM":
                from PIL import Image
                im = Image.open(io.BytesIO(bmp))
                png = os.path.join(a.out, "%s_%ds.png" % (a.label, a.shot_at))
                im.save(png, optimize=True)
                rec["shot"] = {"file": os.path.basename(png), "size": list(im.size),
                               "extrema": [list(x) for x in im.convert("RGB").getextrema()]}
            rec["foreground_in_game"] = (await foreground(c)).get("title")
            while time.time() - t0 < a.seconds:
                await asyncio.sleep(1)
            for k in ("UIKEY TILDE", "UIKEY TEXT:quit", "UIKEY RETURN"):
                rec.setdefault("quit_keys", []).append(await text_cmd(c, k))
                await asyncio.sleep(1)
            gone = False
            for _ in range(20):
                await asyncio.sleep(1)
                if "quake2.exe" not in await procs(c):
                    gone = True
                    break
            rec["quit"] = "console" if gone else "taskkill"
            if not gone:
                rec["taskkill"] = await text_cmd(c, "EXEC taskkill /f /im quake2.exe")
                await asyncio.sleep(3)
        finally:
            if a.fleetres is not None:
                if old_fr is not None:
                    await cmd(c, "UPLOAD " + fr_path, binary_payload=old_fr)
                    rec["fleetres_restored"] = await download(c, fr_path) == old_fr
                else:
                    await text_cmd(c, "DELETE " + fr_path)
            if a.line is not None:
                await text_cmd(c, "DELETE " + TEST_BAT)
            if old_cfg is not None:
                await cmd(c, "UPLOAD " + cfg_path, binary_payload=old_cfg)
                back = await download(c, cfg_path)
                rec["config_restored"] = back == old_cfg
            else:
                await text_cmd(c, "DELETE " + cfg_path)
                rec["config_restored"] = await download(c, cfg_path) is None
        log = await download(c, log_path)
        if log is None:
            raise SystemExit("no qconsole.log - the planted logfile never took")
        open(os.path.join(a.out, "qconsole_%s.log" % a.label), "wb").write(log)
        rec.update(read_log(log.decode("latin-1")))
        rec["desktop_after"] = (await text_cmd(c, "DISPLAYCFG get"))[:300]
        rec["foreground_after"] = (await foreground(c)).get("class")
    finally:
        await c.close()
    gl_loads = rec["refs"].count("ref_gl.dll")
    rec["verdict"] = {"ref_loads": len(rec["refs"]), "ref_gl_loads": gl_loads,
                      "renderers": rec["gl_renderer"], "could_not_load": rec["could_not_load"]}
    ok = True
    if a.expect_loads is not None and len(rec["refs"]) != a.expect_loads:
        ok = False
    if a.expect_renderer and (not rec["gl_renderer"] or rec["could_not_load"]
                              or any(a.expect_renderer not in r for r in rec["gl_renderer"])):
        ok = False
    rec["verdict"]["ok"] = ok if (a.expect_loads is not None or a.expect_renderer) else None
    json.dump(rec, open(os.path.join(a.out, "%s.json" % a.label), "w"), indent=1)
    print(json.dumps(rec["verdict"]), rec.get("modes"), rec.get("gl_renderer"), rec.get("quit"),
          "config_restored=%s" % rec.get("config_restored"))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--saved", choices=sorted(SAVED), default="typical")
    ap.add_argument("--out", required=True)
    ap.add_argument("--bat", default="Quake II.bat")
    ap.add_argument("--game", default="baseq2")
    ap.add_argument("--shot-at", type=int, default=15)
    ap.add_argument("--seconds", type=int, default=25)
    ap.add_argument("--expect-loads", type=int)
    ap.add_argument("--expect-renderer")
    ap.add_argument("--line", help="start quake2.exe directly with these arguments instead of a launcher")
    ap.add_argument("--fleetres", help="plant this fleetres.cfg for the run, lines split at |")
    ap.add_argument("--extra", action="append", default=[],
                    help="one more line for the planted config.cfg, e.g. an alias d1 that skips idlog.cin")
    a = ap.parse_args()
    sys.exit(asyncio.run(run(a)))


if __name__ == "__main__":
    main()
