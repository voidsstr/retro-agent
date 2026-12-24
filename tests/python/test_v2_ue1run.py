"""ue1run.py: Unreal Gold's castle-flyby timedemo on .243's Voodoo 2, the [S2] period target
(2026-12-24, Voodoo 2 lane, voodoo-cleanroom/voodoo2/ue1run.py; v2batch.py "runner": "ue1run").

Never run on .243 yet. Everything here is proven against a FAKE Win9x box (no fleet box and no VM
is contacted): an agent that answers HWPROFILE, GAMESYNC STATUS, PROCLIST, WINLIST, DIRLIST (an
empty list for a missing folder, as agent/src/files.c answers), DOWNLOAD, DELETE, UPLOAD, MKDIR,
LAUNCH, UIKEY, UICLICK, PROCKILL and SCREENSHOT, on a virtual clock; and an Unreal 226 that runs
the batch the way COMMAND.COM would (a line over 126 characters is cut), loads the GLIDE2X.DLL
Windows would load (the game folder's first, else C:\\WINDOWS\\SYSTEM's), prints that DLL's own
@#% ident as "Found Glide", logs grSstOpen with GlideDrv 226's swapped labels, holds Unreal.log
open while it runs, writes Running.ini at start and rewrites the run ini and User.ini at a clean
exit. Its log lines are the formats of the tracked .124 and .243 logs. The fake records every
command with its time, every connection, and every rule broken (a command on a closed connection,
an EXEC, a key typed while the game lacks the focus, a PROCKILL of a faulted process, a batch line
COMMAND.COM would cut, a LAUNCH line over 127 characters).

What is pinned, each in both directions where it can be:
- both arms, sound on and off: accepted runs that leave System byte-for-byte as found (bar the
  run's own Unreal.log), with every rule of CLAUDE.md's Win9x sections kept;
- every refusal: no cycle 2, the wrong map, another renderer, another resolution, another
  version, another Glide's banner, the wrong sound, a dialog left open, a trace from the stock
  arm, the timedemo not ending the game;
- the refusals before anything changes: a LAUNCH or batch line COMMAND.COM would cut, a running
  unreal.exe, another job's hold, a busy or unreadable GAMESYNC, a window that is not the job's,
  a first-run Default.ini, a folder that is not the tree, an unreadable file it would touch;
- the quiet window, the stuck game (console exit typed only with the focus, a fault dialog closed
  with its own buttons and never PROCKILLed, UE1's Critical Error box, a kill with no dialog up,
  a stranger's dialog left alone), the chat client left running, the put-back (and its failure);
- v2batch.py running a ue1run plan, and the committed plans/ue1p1224.json.
"""
import asyncio
import hashlib
import importlib.util
import io
import json
import os
import re
import sys
import time
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
V2 = ROOT / "voodoo-cleanroom" / "voodoo2"
LOG124 = (ROOT / "voodoo-cleanroom" / "vcr-kmd" / "evidence" / "perf_1220" / "ue1_timedemo" / "round_ours_a"
          / "ug_640" / "unrealgold-glide_640x480_16_cfg5.log")
LOG243 = ROOT / ".claude" / "evidence-readiness-2026-11-11" / "scout-UnrealGold" / "243_unreal.log"
SHARE = Path("/mnt/retro-share/Files")
LIB_DEFAULT_INI = SHARE / "Games-Library" / "UnrealGold" / "System" / "Default.ini"
LIB_KIT = SHARE / "Drivers" / "3DFX" / "Win9x" / "voodoo2-30202-fleet" / "GLIDE2X.DLL"

GD = "E:\\GAMES\\UnrealGold"
SYS = GD + "\\System"
RUN_LAUNCH = "C:\\WINDOWS\\COMMAND.COM /E:4096 /C C:\\V2\\RUN.BAT"
KERNEL, EXPLORER, AGENT = 4279221105, 4294950001, 4294787963        # Win9x pids (unsigned)
CHAT, CHAT_VM, GAME = 4294811111, 4294822222, 4294901234
KIT = b"MZ" + b"\x00" * 62 + b"3dfx Glide 3.02.02 kit\x00@#%2.56.00.0459\x00more"
OURS = b"MZ" + b"\x00" * 62 + b"a fake build of our fork\x00@#%2.56\x00FX_V2_TRACE\x00grSstWinOpen"
NGLIDE = b"MZ" + b"\x00" * 62 + b"nGlide wrapper\x00@#%2.60.00.0415 nGlide\x00"
SPLASH = b"MZ 3dfx splash plugin 3DfxSpl2"
USER_INI = b"[Engine.Input]\r\nW=MoveForward\r\nS=MoveBackward\r\n\r\n[DefaultPlayer]\r\nName=Player\r\n"
OLD_LOG = b"Log: Log file open, 10/03/26 07:33:28\r\nInit: Command line: -INI=Voodoo.ini\r\n"
# Default.ini's layout and the keys the run changes, as the library's (2026-08-29) has them
DEFAULT_INI = ("[URL]\r\nProtocol=unreal\r\nName=Player\r\nMap=Index.unr\r\nLocalMap=Unreal.unr\r\n"
               "Class=UPak.UPakFemaleOne\r\n\r\n[FirstRun]\r\nFirstRun=226\r\n\r\n[Engine.Engine]\r\n"
               "GameRenderDevice=D3DDrv.D3DRenderDevice\r\nAudioDevice=Galaxy.GalaxyAudioSubsystem\r\n"
               "Console=UPak.UPakConsole\r\nWindowedRenderDevice=SoftDrv.SoftwareRenderDevice\r\n"
               "RenderDevice=D3DDrv.D3DRenderDevice\r\nDefaultGame=UPak.UPakGame\r\n\r\n"
               "[WinDrv.WindowsClient]\r\nWindowedViewportX=640\r\nWindowedViewportY=480\r\n"
               "FullscreenViewportX=1024\r\nFullscreenViewportY=768\r\nFullscreenColorBits=32\r\n"
               "StartupFullscreen=True\r\n\r\n[Galaxy.GalaxyAudioSubsystem]\r\nUseDirectSound=True\r\n"
               "OutputRate=22050Hz\r\n\r\n[GlideDrv.GlideRenderDevice]\r\nTranslucency=True\r\n"
               "HighDetailActors=True\r\nDetailTextures=True\r\nRefreshRate=60Hz\r\nDetailBias=-1.500000\r\n"
               "FastUglyRefresh=False\r\n\r\n[D3DDrv.D3DRenderDevice]\r\nUseFullscreen=True\r\n").encode("ascii")
FPS = {"2.56.00.0459": [17.62, 17.21, 17.18, 17.20, 17.19], "2.56": [17.40, 16.95, 16.91, 16.93, 16.92]}
STARTUP = 26.237502
CYCLE_S = 43.30
RES = {(512, 384): 3, (640, 480): 7, (800, 600): 8}


def md5(b):
    return hashlib.md5(b).hexdigest()


def s32(pid):
    pid = int(pid) & 0xFFFFFFFF
    return pid - (1 << 32) if pid >= 1 << 31 else pid


def ident(data):
    m = re.search(rb"@#%([0-9][^\x00]*)\x00", data or b"")
    return m.group(1).decode() if m else None


def fake_ini(data):
    """the fake engine's own reading of an ini (not ue1run's): {(section, key): value}, lower-case"""
    out, sec = {}, None
    for line in (data or b"").decode("latin-1").splitlines():
        m = re.match(r"^\s*\[([^\]]+)\]\s*$", line)
        if m:
            sec = m.group(1).lower()
        elif sec and "=" in line:
            k, v = line.split("=", 1)
            out.setdefault((sec, k.strip().lower()), v.strip())
    return out


class Clock:
    def __init__(self):
        self.t = 1767000000.0

    def now(self):
        return self.t

    async def sleep(self, s):
        self.t += max(0.0, float(s))


class FakeConn:
    """one agent connection (RetroConnection's interface)"""

    def __init__(self, box):
        self.box, self.open = box, False

    async def connect(self, secret, timeout=None):
        self.box.tick()
        if self.box.refuse_connect:
            raise ConnectionRefusedError("fake: 9898 refused")
        self.open = True
        self.box.conns += 1
        self.box.max_conns = max(self.box.max_conns, self.box.conns)
        self.box.events.append((self.box.clock.t, "<connect>"))

    async def close(self):
        if self.open:
            self.open = False
            self.box.conns -= 1
            self.box.events.append((self.box.clock.t, "<close>"))

    async def send_command(self, text, binary_payload=None):
        if not self.open:
            self.box.violations.append("a command on a closed connection: " + text[:60])
            raise ConnectionError("fake: not connected")
        return self.box.command(text, binary_payload)


class FakeUE1Box:
    """.243 as ue1run.py sees it, with an Unreal 226 that behaves as described in the module doc"""

    def __init__(self, clock, *, system_glide=KIT, local_glide=None, splash=SPLASH, user_ini=USER_INI,
                 running_ini=None, old_log=OLD_LOG, default_ini=DEFAULT_INI, chat=True, gamesync="done",
                 already_running=False, **knobs):
        self.clock = clock
        self.files = {}                    # lower path -> [display path, bytes]
        self.dirs = set()
        self.locked = set()                # files the game holds open (DOWNLOAD fails)
        self.events, self.violations = [], []
        self.conns = self.max_conns = 0
        self.refuse_connect = False
        self.game, self.games = None, []
        self.dialog = None                 # the #32770 up now: {"kind", "hwnd", "title", "pid", "buttons", ...}
        self.extra_windows = []
        self.chat, self.chat_pid = chat, CHAT
        self.gamesync, self.already_running = gamesync, already_running
        self.glresets = self.deskfixes = 0
        self.corrupt, self.undeletable, self.unreadable = set(), set(), set()
        self.k = dict(version="226", map_seen=None, device=None, res_fallback=False, banner_seen=None,
                      cycles_logged=None, galaxy_using="DirectSound", audio_fail=False,
                      sound_ignores_switch=False, stuck=None, fault_at=50.0, engine_writes=(),
                      dialog_after=None, chat_restarts=False, focus_elsewhere=False, no_start=False)
        bad = set(knobs) - set(self.k)
        assert not bad, bad
        self.k.update(knobs)
        for d in ("C:\\", "C:\\WINDOWS", "C:\\WINDOWS\\SYSTEM", "C:\\RETRO_AGENT", "E:\\", "E:\\GAMES", GD, SYS):
            self.dirs.add(d.lower())
        for n in ("Unreal.exe", "GlideDrv.dll", "GlideDrv.int", "Core.dll", "Engine.dll", "Galaxy.dll",
                  "SoftDrv.dll", "D3DDrv.dll", "glide2x.dll.nglide", "Voodoo.tpl"):
            self.put(SYS + "\\" + n, b"MZ " + n.encode())
        self.put(SYS + "\\Default.ini", default_ini)
        if splash is not None:
            self.put(SYS + "\\3DfxSpl2.dll", splash)
        if local_glide is not None:
            self.put(SYS + "\\glide2x.dll", local_glide)
        if user_ini is not None:
            self.put(SYS + "\\User.ini", user_ini)
        if running_ini is not None:
            self.put(SYS + "\\Running.ini", running_ini)
        if old_log is not None:
            self.put(SYS + "\\UNREAL.log", old_log)
        self.put(GD + "\\DESKFIX9.EXE", b"MZ deskfix9")
        if system_glide is not None:
            self.put("C:\\WINDOWS\\SYSTEM\\GLIDE2X.DLL", system_glide)
        for n in ("RETRO_AGENT.EXE", "RETRO_CHAT.EXE", "WINTEXT9.EXE", "GLRESET9.EXE"):
            self.put("C:\\RETRO_AGENT\\" + n, b"MZ " + n.encode())

    # ---- files ----
    def put(self, path, data):
        cur = self.files.get(path.lower())
        self.files[path.lower()] = [cur[0] if cur else path, bytes(data)]

    def get(self, path):
        e = self.files.get(path.lower())
        return None if e is None else e[1]

    def delete(self, path):
        return self.files.pop(path.lower(), None) is not None

    def folder(self, folder):
        """{lower: (display name, md5)} of the files directly in a folder"""
        f = folder.lower()
        return {k: (v[0].rsplit("\\", 1)[1], md5(v[1])) for k, v in self.files.items() if k.rsplit("\\", 1)[0] == f}

    def cmds(self, verb=None):
        return [x for _, x in self.events if not x.startswith("<") and (verb is None or x.split(" ")[0] == verb)]

    # ---- the game ----
    def start_batch(self):
        bat = self.get("C:\\V2\\RUN.BAT")
        if bat is None:
            self.violations.append("RUN.BAT is not there")
            return
        env, drive, cwd = {}, "C:", "\\"
        for raw in bat.decode("ascii").split("\r\n"):
            if len(raw) > 126:
                self.violations.append("COMMAND.COM cuts this batch line: " + raw[:60])
                raw = raw[:126]
            s = raw.strip()
            if not s or s.lower().startswith(("@echo", "rem ")):
                continue
            if s.lower().startswith("set "):
                k, _, v = s[4:].partition("=")
                env[k.upper()] = v
            elif re.fullmatch(r"[A-Za-z]:", s):
                drive = s.upper()
            elif s.lower().startswith("cd "):
                cwd = s[3:].strip()
            elif s.lower().startswith("unreal.exe"):
                folder = drive + cwd
                if self.get(folder + "\\Unreal.exe") is None:
                    self.violations.append("Bad command or file name: Unreal.exe in " + folder)
                    return
                if self.k["no_start"]:          # it died before it opened its log
                    return
                self.start_game(folder, s, env)
            else:
                self.violations.append("a batch line the fake does not know: " + s[:60])

    def start_game(self, folder, line, env):
        k, t = self.k, self.clock.t
        args = line.split()[1:]
        ini_name = next((a.split("=", 1)[1] for a in args if a.upper().startswith("-INI=")), "Unreal.ini")
        exec_name = next((a.split("=", 1)[1] for a in args if a.upper().startswith("-EXEC=")), None)
        nosound = any(a.lower() == "-nosound" for a in args)
        mp = next((a for a in args if not a.startswith("-")), "Index.unr")
        vals = fake_ini(self.get(folder + "\\" + ini_name))
        dev = (k["device"] or vals.get(("engine.engine", "gamerenderdevice"), "D3DDrv.D3DRenderDevice")).split(".")[0]
        w = int(vals.get(("windrv.windowsclient", "fullscreenviewportx"), "1024"))
        h = int(vals.get(("windrv.windowsclient", "fullscreenviewporty"), "768"))
        local = self.get(folder + "\\GLIDE2X.DLL")
        glide = local if local is not None else self.get("C:\\WINDOWS\\SYSTEM\\GLIDE2X.DLL")
        xf = self.get(folder + "\\" + exec_name) if exec_name else None
        mx = re.match(r"timedemo 1 0 (\d+)", (xf or b"").decode("latin-1"))
        sound = not nosound or k["sound_ignores_switch"]
        seen_map = k["map_seen"] or mp
        cycles = list(range(1, int(mx.group(1)) + 1)) if mx else []
        if k["cycles_logged"] is not None:
            cycles = list(k["cycles_logged"])
        banner = ident(glide)
        fps = list(FPS.get(banner, [15.0] * 5))
        fps += [fps[-1]] * 10
        fps = [round(x - (0.55 if sound else 0.0) - (0.9 if (w, h) == (800, 600) else 0.0), 3) for x in fps]
        g = {"folder": folder, "cmdline": " ".join(args), "ini_name": ini_name, "exec_name": exec_name,
             "ini_values": vals, "device": dev, "res": (w, h), "sound": sound, "map": mp,
             "bits": vals.get(("windrv.windowsclient", "fullscreencolorbits")),
             "vsync_off": vals.get(("glidedrv.gliderenderdevice", "disablevsync"), "False").lower() == "true",
             "glide_local": local is not None, "glide_md5": md5(glide) if glide else None, "banner": banner,
             "splash_local": self.get(folder + "\\3DFXSPL2.DLL") is not None, "env": dict(env),
             "exec_text": xf, "keys": [], "how": None, "t_launch": t}
        g["trace"] = env.get("FX_V2_TRACE") if glide and b"FX_V2_TRACE" in glide else None
        g["t_start"] = t + 2.0
        g["t_cycles"] = g["t_start"] + STARTUP + 1.5
        lines = []

        def at(tt, s):
            lines.append((tt, s))
        t0 = g["t_start"]
        for s in ("Log: Log file open, 12/24/26 10:00:00", "Init: Name subsystem initialized",
                  "Init: Detected: Microsoft Windows 98 4.10 (Build: 67766446)", "Init: Version: %s" % k["version"],
                  "Init: Compiled: Aug 15 2000 14:16:34", "Init: Command line: %s" % g["cmdline"],
                  "Init: Base directory: E:\\GAMES\\UNREALGOLD\\SYSTEM\\", "Log: Bound to Engine.dll",
                  "Log: Bound to Core.dll", "Log: Bound to Window.dll", "Init: CPU Speed=166.196131 MHz",
                  "Init: CPU Detected: Pentium-class processor (GenuineIntel)", "Init: CPU Features: FPU RDTSC"):
            at(t0, s)
        if sound:
            at(t0 + 2, "Log: Bound to Galaxy.dll")
            if k["audio_fail"]:
                at(t0 + 2, "Init: Safely failed to initialize Galaxy: -1")
                at(t0 + 2, "Log: Audio initialization failed.")
            else:
                at(t0 + 2, "Init: Galaxy is using %s" % k["galaxy_using"])
                at(t0 + 2, "Init: Galaxy initialized")
        at(t0 + 3, "Init: Unreal engine initialized")
        at(t0 + 3, "Log: Bound to WinDrv.dll")
        at(t0 + 3, "Log: Bound to Render.dll")
        at(t0 + 4, "Log: LoadMap: Entry")
        at(t0 + 5, "Log: Game class is 'EntryGameInfo'")
        url = "%s?Name=Player?Class=UPak.UPakFemaleOne?Skin=Female1Skins.Gina?Team=255" % seen_map
        at(t0 + 6, "Log: Browse: " + url)
        at(t0 + 6, "Log: LoadMap: " + url)
        flyby = seen_map.lower() == "unreal.unr"
        at(t0 + 15, "Log: Game class is '%s'" % ("Intro" if flyby else "UPakGameInfo"))
        at(t0 + 20, "Log: Bound to %s.dll" % dev)
        if dev == "GlideDrv":
            code = RES.get((w, h), 7)
            at(t0 + 20, "Init: Initializing Glide...")
            at(t0 + 20, "Init: Found Glide: %s" % (k["banner_seen"] or banner))
            at(t0 + 20, "Init: Glide info: Type=0, fbRam=4 fbiRev=260 nTexelfx=2 Sli=0")
            if k["res_fallback"]:
                at(t0 + 21, "Init: Glide: Resolution %d failed, falling back..." % code)
                code = 3
            at(t0 + 21, "Init: grSstOpen Res=0 Ref=%d Buffers=3" % code)      # GlideDrv 226: labels swapped
        at(t0 + STARTUP, "Init: Game engine initialized")
        at(t0 + STARTUP, "Log: Startup time: %.6f seconds" % STARTUP)
        if xf is not None:
            at(g["t_cycles"] - 0.5, "Log: Execing %s" % exec_name)
        if flyby:
            at(g["t_cycles"], "ScriptLog: *************************")
        tc = g["t_cycles"]
        if xf is not None:
            for n in cycles:
                sec = round(CYCLE_S + 0.01 * n, 6)
                tc += sec
                at(tc, "ScriptLog: Cycle #%d: %.6f FPS (%d frames, %.6f seconds)" % (n, fps[n - 1], round(fps[n - 1] * sec), sec))
        g["lines"], g["fps"], g["cycles"] = lines, fps, cycles
        stuck = k["stuck"] or (None if (xf is not None and cycles) else "never")
        g["t_end"] = tc + 3.0 if stuck is None else None
        g["t_fault"] = g["t_cycles"] + k["fault_at"] if stuck in ("fault", "critical") else None
        g["stuck"] = stuck
        self.games.append(g)
        self.game = g
        self.put(folder + "\\Running.ini", b"[Running]\r\n")
        self.put(folder + "\\Unreal.log", b"Log: Log file open, 12/24/26 10:00:00\r\n")
        self.locked.add((folder + "\\Unreal.log").lower())
        if g["trace"]:
            self.put(g["trace"], b"grSstWinOpen ok\r\n")

    def end_game(self, how, at=None):
        g = self.game
        t = self.clock.t if at is None else at
        f = g["folder"]
        lines = [s for tt, s in g["lines"] if tt <= t]
        if how == "critical":
            lines += ["Critical: UGlideRenderDevice::Lock", "Critical: General protection fault!",
                      "Exit: Executing UObject::StaticShutdownAfterError"]
        if how in ("clean", "console"):
            lines += ["Log: appRequestExit(0)", "Exit: appPreExit", "Log: Purging garbage", "Exit: Game engine shut down"]
            if g["sound"]:
                lines += ["Log: Unbound to Galaxy.dll", "Exit: Galaxy shut down"]
            lines += ["Exit: Glide shut down", "Log: Unbound to GlideDrv.dll", "Exit: appExit"]
            ini = self.get(f + "\\" + g["ini_name"])
            if ini is not None:                           # UE1 saves its config at exit
                txt = ini.decode("latin-1")
                for old, new in self.k["engine_writes"]:
                    txt = txt.replace(old, new)
                self.put(f + "\\" + g["ini_name"], txt.encode("latin-1"))
            ui = self.get(f + "\\User.ini")
            self.put(f + "\\User.ini", (ui or b"[Engine.Input]\r\n") + b"\r\n[Engine.PlayerPawn]\r\nbSaved=True\r\n")
            self.delete(f + "\\Running.ini")
            if g["trace"]:
                self.put(g["trace"], self.get(g["trace"]) + b"grSstWinClose ok\r\n")
        self.locked.discard((f + "\\Unreal.log").lower())
        self.put(f + "\\Unreal.log", ("\r\n".join(lines) + "\r\n").encode("latin-1"))
        g["how"], g["t_ended"] = how, t
        self.game = None
        if how in ("clean", "console") and self.k["dialog_after"]:
            self.dialog = {"kind": "foreign", "hwnd": "00000ABE", "title": self.k["dialog_after"],
                           "pid": EXPLORER, "buttons": {"OK": (360, 290, 440, 314)}}

    def tick(self):
        g, t = self.game, self.clock.t
        if g is None:
            return
        if g["t_fault"] is not None and t >= g["t_fault"] and self.dialog is None:
            if g["stuck"] == "fault":
                self.dialog = {"kind": "fault", "hwnd": "00000ABC", "title": "Unreal", "pid": GAME, "details": False,
                               "buttons": {"&Close": (520, 256, 580, 280), "&Details >>": (520, 312, 580, 336)}}
            else:
                self.dialog = {"kind": "critical", "hwnd": "00000ABD", "title": "Critical Error", "pid": GAME,
                               "buttons": {"OK": (360, 290, 440, 314)}}
        if g["stuck"] == "foreign" and t >= g["t_cycles"] + 60 and self.dialog is None:
            self.dialog = {"kind": "foreign", "hwnd": "00000ABE", "title": "Insert Disk", "pid": EXPLORER,
                           "buttons": {"OK": (360, 290, 440, 314)}}
        if g["t_end"] is not None and t >= g["t_end"]:
            self.end_game(g["how"] or "clean", at=g["t_end"])

    def running(self):
        g = self.game
        return g is not None and self.clock.t >= g["t_start"]

    # ---- the agent ----
    def procs(self):
        p = [{"pid": KERNEL, "name": "C:\\WINDOWS\\SYSTEM\\KERNEL32.DLL", "threads": 4, "parent_pid": 0},
             {"pid": EXPLORER, "name": "C:\\WINDOWS\\EXPLORER.EXE", "threads": 2, "parent_pid": KERNEL},
             {"pid": AGENT, "name": "C:\\RETRO_AGENT\\RETRO_AGENT.EXE", "threads": 6, "parent_pid": EXPLORER}]
        if self.chat:
            p += [{"pid": self.chat_pid, "name": "C:\\RETRO_AGENT\\RETRO_CHAT.EXE", "threads": 2, "parent_pid": AGENT},
                  {"pid": CHAT_VM, "name": "C:\\WINDOWS\\SYSTEM\\WINOA386.MOD", "threads": 1, "parent_pid": self.chat_pid}]
        if self.running() or self.already_running:
            p.append({"pid": GAME, "name": "E:\\GAMES\\UNREALGOLD\\SYSTEM\\UNREAL.EXE", "threads": 3,
                      "parent_pid": EXPLORER})
        return p

    def windows(self):
        w = [{"hwnd": "00000010", "title": "Program Manager", "class": "Progman", "pid": s32(EXPLORER)},
             {"hwnd": "00000020", "title": "GAMESYNC", "class": "tty", "pid": s32(AGENT)}]
        if self.chat:
            w.append({"hwnd": "00000030", "title": "Retro Chat", "class": "tty", "pid": s32(CHAT_VM)})
        game = None
        if self.running():
            game = {"hwnd": "00000100", "title": "Unreal", "class": "UnrealWWindowsViewportWindow", "pid": s32(GAME)}
            w.append(game)
        d = None
        if self.dialog:
            d = {"hwnd": self.dialog["hwnd"], "title": self.dialog["title"], "class": "#32770",
                 "pid": s32(self.dialog["pid"])}
            w.append(d)
        w += self.extra_windows
        fg = d or (game if game and not self.k["focus_elsewhere"] else w[0])
        return {"windows": w, "foreground": dict(fg)}

    def wintext(self):
        out = []
        d = self.dialog
        if d:
            out.append('DIALOG hwnd=%s "%s" rect=198,224,602,348 fg=1' % (d["hwnd"], d["title"]))
            for i, (label, r) in enumerate(d["buttons"].items()):
                out.append('  [Button] id=%d  rect=%d,%d,%d,%d text="%s"' % (i + 1, r[0], r[1], r[2], r[3], label))
            if d["kind"] == "fault":
                out.append('  [Static] id=3  rect=254,257,485,333 text="This program has performed an illegal '
                           'operation and will be shut down.\n\nIf the problem persists, contact the program vendor."')
                if d["details"]:
                    out.append('  [Edit] id=8  rect=212,348,589,481 text="UNREAL caused an invalid page fault in\r\n'
                               'module GLIDE2X.DLL at 0167:10003f2a.\r\nRegisters:\r\nEAX=00000000 CS=0167 '
                               'EIP=10003f2a EFLGS=00010246\r\n"')
            elif d["kind"] == "critical":
                out.append('  [Static] id=65535  rect=270,220,530,280 text="General protection fault!\n\nHistory: '
                           'UGlideRenderDevice::Lock <- URender::DrawWorld <- UGameEngine::Draw"')
            else:
                out.append('  [Static] id=65535  rect=270,220,530,280 text="Please insert the disk labeled '
                           "'Windows 98 Second Edition CD-ROM', and then click OK.\"")
        out.append("--end--")
        return ("\r\n".join(out) + "\r\n").encode("latin-1")

    def command(self, text, payload=None):
        self.tick()
        t = self.clock.t
        self.events.append((t, text))
        verb, _, arg = text.partition(" ")
        if verb in ("EXEC", "EXECW", "REBOOT", "SHUTDOWN", "RESTART", "QUIT", "REGWRITE", "REGDELETE", "FILECOPY"):
            self.violations.append("%s was sent: %s" % (verb, text[:80]))
            return 0xFF, b"ERR not on this box"
        if verb == "HWPROFILE":
            return 0, b'{"cpu": {"vendor": "GenuineIntel", "family": 5, "mhz": 166}, "os": "Windows 98 4.10"}'
        if text == "GAMESYNC STATUS":
            if self.gamesync is None:
                return 0xFF, b"ERR busy"
            return 0, json.dumps({"state": self.gamesync, "current_title": "Quake2Win9x"}).encode()
        if verb == "PROCLIST":
            if self.k["chat_restarts"] and self.games:
                self.chat_pid = CHAT + 5
            return 0, json.dumps(self.procs()).encode()
        if verb == "WINLIST":
            return 0, json.dumps(self.windows()).encode()
        if verb == "DIRLIST":
            f = arg.rstrip("\\").lower()
            ents = [{"name": v[0].rsplit("\\", 1)[1], "is_dir": False, "size": len(v[1]),
                     "modified": "2026-08-27 16:09:22", "hidden": False, "readonly": False}
                    for k, v in self.files.items() if k.rsplit("\\", 1)[0] == f]
            ents += [{"name": d.rsplit("\\", 1)[1], "is_dir": True, "size": 0, "modified": "2026-08-27 16:09:22",
                      "hidden": False, "readonly": False} for d in self.dirs if d.rsplit("\\", 1)[0] == f and d != f]
            return 0, json.dumps(ents).encode()          # a folder that is not there: [] (agent/src/files.c)
        if verb == "DOWNLOAD":
            d = self.get(arg)
            if d is None or arg.lower() in self.locked or arg.lower() in self.unreadable:
                return 0xFF, b"ERR cannot open " + arg.encode()
            return 1, d
        if verb == "DELETE":
            if arg.lower() in self.undeletable:
                return 0, b"OK"
            return (0, b"OK") if self.delete(arg) else (0xFF, b"ERR cannot delete")
        if verb == "UPLOAD":
            if arg.rsplit("\\", 1)[0].lower() not in self.dirs:
                return 0xFF, b"ERR cannot create"
            data = bytes(payload)
            if arg.lower() in self.corrupt:
                data = data[:-1] + bytes([data[-1] ^ 0xFF])
            self.put(arg, data)
            return 0, b"OK"
        if verb == "MKDIR":
            self.dirs.add(arg.rstrip("\\").lower())
            return 0, b"OK"
        if verb == "LAUNCH":
            if len(arg) > 127:
                self.violations.append("a LAUNCH line COMMAND.COM would cut: " + arg[:60])
            if arg.upper() == RUN_LAUNCH:
                self.start_batch()
            elif arg.upper() == "C:\\RETRO_AGENT\\WINTEXT9.EXE":
                self.put("C:\\RETRO_AGENT\\WINTEXT.TXT", self.wintext())
            elif arg.upper() == "C:\\RETRO_AGENT\\GLRESET9.EXE":
                self.glresets += 1
                self.put("C:\\RETRO_AGENT\\GLRESET.TXT", b"OK the Voodoo 2 pass-through is off: the 2D card has the monitor\r\n")
            elif arg.upper() == (GD + "\\DESKFIX9.EXE").upper():
                self.deskfixes += 1
            else:
                self.violations.append("a LAUNCH the fake does not know: " + arg[:80])
            return 0, b'{"pid": 4294900000, "command": "x"}'
        if verb == "UIKEY":
            fg = self.windows()["foreground"]
            g = self.game
            if not self.running() or fg.get("pid") != s32(GAME) or fg.get("class") == "#32770":
                self.violations.append("a key typed while unreal.exe does not have the focus: " + arg)
                return 0, b"OK"
            g["keys"].append(arg)
            if g["keys"][-3:] == ["TILDE", "TEXT:exit", "RETURN"] and g["stuck"] in ("console", "never"):
                g["t_end"], g["how"] = t + 2.0, "console"
            return 0, b"OK"
        if verb == "UICLICK":
            x, y = (int(v) for v in arg.split()[:2])
            d = self.dialog
            for label, (l, tp, r, b) in (d or {}).get("buttons", {}).items():
                if ((l + r) // 2, (tp + b) // 2) == (x, y):
                    if d["kind"] == "foreign":
                        self.violations.append("clicked %r on a dialog that is not the game's" % label)
                    elif label.startswith("&Details"):
                        d["details"] = True
                    else:
                        self.dialog = None
                        self.end_game("fault" if d["kind"] == "fault" else "critical")
                    return 0, b"OK"
            self.violations.append("a click on nothing: " + arg)
            return 0, b"OK"
        if verb == "PROCKILL":
            pid = int(arg) & 0xFFFFFFFF
            if self.dialog and self.dialog["kind"] in ("fault", "critical") and pid == GAME:
                self.violations.append("PROCKILL of a faulted unreal.exe")
            if pid in (self.chat_pid, CHAT_VM):
                self.violations.append("PROCKILL of the chat client")
            if pid == GAME and self.running():
                self.dialog = None if (self.dialog or {}).get("kind") in ("fault", "critical") else self.dialog
                self.end_game("killed")
            return 0, b"OK"
        if verb == "SCREENSHOT":
            try:
                from PIL import Image
                b = io.BytesIO()
                Image.new("RGB", (4, 3)).save(b, format="BMP")
                return 1, b.getvalue()
            except Exception:  # noqa: BLE001
                return 1, b"BM"
        return 0xFF, b"ERR unknown command " + verb.encode()


# ---- the harness ----------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def ue1():
    for p in (str(ROOT), str(ROOT / "scripts" / "fleet"), str(ROOT / "scripts" / "benchmarks"), str(V2)):
        if p not in sys.path:
            sys.path.insert(0, p)
    spec = importlib.util.spec_from_file_location("ue1run", V2 / "ue1run.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)       # both are in this repo: a module that does not import FAILS, never skips
    return m


def put_hold(tmp_path, by, minutes=60, ip="fake"):
    (tmp_path / "holds").mkdir(exist_ok=True)
    until = time.time() + minutes * 60
    rec = {"ip": ip, "by": by, "why": "test", "until": until,
           "until_text": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(until))}
    (tmp_path / "holds" / (ip + ".json")).write_text(json.dumps(rec))
    return rec


def ours_dll(tmp_path, data=OURS):
    p = tmp_path / "glide2x_v2.dll"
    p.write_bytes(data)
    return str(p)


def run(ue1, monkeypatch, tmp_path, box, *argv, hold="deployhold.py (tester)", label=None):
    """ue1run.main() against the fake box, on its clock: (rc, results.json, the run's folder)"""
    monkeypatch.setenv("USER", "tester")
    monkeypatch.setattr(ue1, "now", box.clock.now)
    monkeypatch.setattr(ue1, "asyncio", types.SimpleNamespace(sleep=box.clock.sleep))
    monkeypatch.setattr(ue1, "RetroConnection", lambda host, port: FakeConn(box))
    monkeypatch.setattr(ue1, "HERE", str(tmp_path))
    monkeypatch.setattr(ue1, "HOLD_DIR", str(tmp_path / "holds"))
    monkeypatch.setattr(ue1.deployhold, "HOLD_DIR", str(tmp_path / "holds"))
    monkeypatch.setattr(ue1, "KIT_MD5", md5(KIT))
    monkeypatch.setattr(ue1, "DEFAULT_INI_MD5", md5(DEFAULT_INI))
    if hold:
        put_hold(tmp_path, hold)
    label = label or "t%d" % len(list((tmp_path / "results").glob("*")) if (tmp_path / "results").is_dir() else [])
    rc = asyncio.run(ue1.main(["--host", "fake", "--label", label] + list(argv)))
    (out,) = [p for p in (tmp_path / "results").iterdir() if p.name.endswith("_" + label)]
    return rc, json.loads((out / "results.json").read_text()), out


def box_rules_kept(box, launched=True):
    """what every run must keep (CLAUDE.md's Win9x sections), read off the fake"""
    assert box.violations == [], box.violations
    assert box.max_conns <= 1 and box.conns == 0, (box.max_conns, box.conns)   # one at a time, all closed
    assert not [c for c in box.cmds() if c.split(" ")[0] in ("EXEC", "EXECW", "REBOOT", "RESTART", "QUIT")]
    if launched:
        (i,) = [i for i, (t, c) in enumerate(box.events) if c == "LAUNCH " + RUN_LAUNCH]
        return i


def sys_files(box):
    return {k: v for k, v in box.folder(SYS).items() if not k.endswith("\\unreal.log")}


# ---- the accepted runs ------------------------------------------------------------------------------
@pytest.mark.parametrize("arm", ["stock", "ours"])
@pytest.mark.parametrize("sound", ["off", "on"])
def test_an_accepted_run_is_s2s_setup_and_leaves_the_box_as_found(ue1, monkeypatch, tmp_path, arm, sound):
    box = FakeUE1Box(Clock())
    before = sys_files(box)
    dll = "stock" if arm == "stock" else ours_dll(tmp_path)
    rc, res, out = run(ue1, monkeypatch, tmp_path, box, "--dll", dll, "--sound", sound)
    assert rc == 0, res.get("refusals") or res.get("error") or res.get("refused")
    assert res["accepted"] and res["refusals"] == [] and res["unverified"] == []
    (g,) = box.games
    # what the game ran with: the castle flyby, Glide, 640x480x16, vsync off, the asked sound, 3 cycles
    assert g["cmdline"] == "Unreal.unr -INI=V2UE1.INI -EXEC=V2UE1TD.TXT" + (" -nosound" if sound == "off" else "")
    assert g["device"] == "GlideDrv" and g["res"] == (640, 480) and g["bits"] == "16" and g["vsync_off"] is True
    assert g["ini_values"][("engine.engine", "windowedrenderdevice")] == "GlideDrv.GlideRenderDevice"
    assert g["ini_values"][("windrv.windowsclient", "startupfullscreen")] == "True"
    assert g["exec_text"] == b"timedemo 1 0 3\r\n" and g["sound"] is (sound == "on")
    # the arm's Glide and nothing of 3dfx's in the game folder but ours
    assert g["glide_local"] is (arm == "ours") and g["splash_local"] is False
    assert g["banner"] == ("2.56.00.0459" if arm == "stock" else "2.56") == res["banner_expected"]
    assert res["glide2x_md5"] == md5(KIT if arm == "stock" else OURS) and res["glide2x_is_kit"] is (arm == "stock")
    assert (g["trace"] is not None) is (arm == "ours") and (res.get("trace_lines") or 0) == (2 if arm == "ours" else 0)
    # the figure: cycle 2 of the log, against [S2]'s 640x480
    want = round(FPS[g["banner"]][1] - (0.55 if sound == "on" else 0.0), 3)
    assert res["cycle2_fps"] == res["fps"] == want and res["target_fps"] == 17.06
    assert res["gap_fps"] == round(want - 17.06, 3) and [c["n"] for c in res["cycles"]] == [1, 2, 3]
    assert res["warm"]["cycles"] == [2, 3] and res["mode_ran"] == "640x480" and res["quit"] == "exited"
    assert res["period_comparable"]["ok"] is True and res["log"]["version"] == "226"
    assert res["log"]["sst_open"] == [{"refresh": 0, "res": 7, "buffers": 3}]
    assert res["log"]["galaxy"]["bound"] is (sound == "on") and res["renderer"] == "GlideDrv"
    # the box as found: System byte for byte (bar the run's own log), the chat client untouched
    assert sys_files(box) == before
    assert box.get(SYS + "\\Unreal.log").startswith(b"Log: Log file open")      # this run's, left on the box
    assert (out / "Unreal.log").read_bytes() == box.get(SYS + "\\Unreal.log")
    assert (out / "Unreal.log.original").read_bytes() == OLD_LOG and (out / "User.ini.original").read_bytes() == USER_INI
    assert res["chat_client"]["running"] and res["chat_client"]["left_running"] and not res.get("restore_error")
    assert box.deskfixes == 1 and box.glresets == 0 and not box.cmds("PROCKILL") and not box.cmds("UIKEY")
    box_rules_kept(box)


def test_nothing_is_sent_while_the_flyby_runs(ue1, monkeypatch, tmp_path):
    box = FakeUE1Box(Clock())
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off")
    i = box_rules_kept(box)
    quiet = res["quiet_for"]
    assert rc == 0 and quiet == 60 + 55 * 3
    t_launch = box.events[i][0]
    # the connection is closed right after the LAUNCH, and the next contact is the reconnect, after
    # the whole quiet window; the game had ended inside it, so one PROCLIST found it gone
    assert box.events[i + 1] == (t_launch, "<close>")
    assert box.events[i + 2] == (t_launch + quiet, "<connect>") and box.events[i + 3][1] == "PROCLIST"
    assert all(t >= t_launch + quiet for t, _ in box.events[i + 2:])
    assert res["contacts_s"] == [quiet, quiet] and res["gone_at_s"] == quiet
    assert res["contacts_inside_warm"] == [] and res["contacts_inside_cycles"] == []


def test_a_contact_that_may_land_in_the_warm_cycles_is_flagged(ue1, monkeypatch, tmp_path):
    box = FakeUE1Box(Clock())
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off", "--quiet-for", "90")
    assert rc == 0 and res["accepted"]
    assert res["contacts_inside_warm"] and res["contacts_inside_warm"][0] == 90.0
    assert any(x.startswith("!!! ") and "inside the warm cycles" in x for x in res["unverified"])
    assert res["period_comparable"]["ok"] is False
    box_rules_kept(box)


# ---- refusals: the log does not prove the run -----------------------------------------------------
REFUSE = [
    ("no cycle 2", dict(cycles_logged=[1]), ["no Cycle #2 in the log (cycles logged: [1])"]),
    ("the wrong map", dict(map_seen="UPack.unr"),
     ["the map is UPack.unr (game class 'EntryGameInfo', 'UPakGameInfo'), not Unreal.unr's castle flyby"]),
    ("another renderer", dict(device="SoftDrv"),
     ["the renderer is not GlideDrv: bound SoftDrv.dll", "Glide was not opened (grSstOpen lines 0",
      "the log says Found Glide: None"]),
    ("another resolution", dict(res_fallback=True),
     ["grSstOpen opened Glide resolution 3, not 7 (640x480) - GlideDrv fell back: Resolution 7"]),
    ("another version", dict(version="225"), ["the log's Init: Version is 225, not 226"]),
    ("another Glide", dict(banner_seen="2.60.00.0415 g2on3 0.1"),
     ["the log says Found Glide: '2.60.00.0415 g2on3 0.1', the arm's GLIDE2X.DLL is '2.56.00.0459'"]),
    ("sound off ignored", dict(sound_ignores_switch=True), ["sound off was asked, and the log shows Galaxy bound"]),
    ("a cycle missing", dict(cycles_logged=[1, 2]), ["the log holds cycles [1, 2], the run asked for 1..3"]),
]


@pytest.mark.parametrize("why,knobs,texts", REFUSE, ids=[r[0] for r in REFUSE])
def test_a_log_that_does_not_prove_the_run_is_not_accepted(ue1, monkeypatch, tmp_path, why, knobs, texts):
    box = FakeUE1Box(Clock(), **knobs)
    before = sys_files(box)
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off")
    assert rc == 4 and res["accepted"] is False and res["cycle2_fps"] is None and res["mode_ran"] is None
    # every refusal this fault causes, and nothing else
    assert len(res["refusals"]) == len(texts) and all(
        any(t in r for r in res["refusals"]) for t in texts), res["refusals"]
    assert res["period_comparable"]["ok"] is False and res["error"].startswith("not accepted: ")
    assert sys_files(box) == before and not res.get("restore_error")
    box_rules_kept(box)


def test_sound_on_needs_galaxy_initialized(ue1, monkeypatch, tmp_path):
    """Engine.dll logs 'Audio initialization failed' when Galaxy's Init fails (strings of the
    staged Engine.dll and Galaxy.dll: 'Safely failed to initialize Galaxy: %i')"""
    box = FakeUE1Box(Clock(), audio_fail=True)
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "on")
    assert rc == 4 and res["refusals"] == ["sound on was asked, and the log shows Audio initialization failed"]
    box_rules_kept(box)


def test_sound_through_winmm_is_measured_and_said(ue1, monkeypatch, tmp_path):
    box = FakeUE1Box(Clock(), galaxy_using="WinMM")
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "on")
    assert rc == 0 and res["unverified"] == ["!!! Galaxy is using WinMM, not DirectSound"]


def test_a_dialog_left_open_after_the_run_is_not_a_clean_run(ue1, monkeypatch, tmp_path):
    box = FakeUE1Box(Clock(), dialog_after="System Settings Change")
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off")
    assert rc == 4 and any("a dialog was left open after the run: 'System Settings Change'" in r
                           for r in res["refusals"]), res["refusals"]
    # and the window check after the restore says so too; the dialog itself was left alone
    assert "a window this run did not open is up after it" in res["restore_error"]
    assert box.dialog is not None and not box.cmds("UICLICK") and not box.cmds("UIKEY")
    box_rules_kept(box)


def test_the_stock_arm_must_not_write_our_trace(ue1, monkeypatch, tmp_path):
    """ours in C:\\WINDOWS\\SYSTEM: the 'stock' arm would time our fork and call it 3dfx's"""
    box = FakeUE1Box(Clock(), system_glide=OURS)
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off")
    assert rc == 4 and any("the stock arm wrote C:\\V2\\T.LOG" in r for r in res["refusals"]), res["refusals"]
    assert any("not 3dfx's 3.02.02 kit" in x for x in res["unverified"])


# ---- refusals before anything on the box changes ---------------------------------------------------
def changed_nothing(box):
    assert not box.cmds("UPLOAD") and not box.cmds("DELETE") and not box.cmds("MKDIR") and not box.cmds("LAUNCH")
    assert box.games == []


def test_a_launch_line_command_com_would_cut_is_refused_before_connecting(ue1, monkeypatch, tmp_path):
    monkeypatch.setattr(ue1, "WORK", "C:\\" + "V" * 120)
    box = FakeUE1Box(Clock())
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off")
    assert rc == 3 and "the LAUNCH line is" in res["refused"] and "COMMAND.COM keeps 127" in res["refused"]
    assert box.events == []                     # not even a connect


def test_a_batch_line_command_com_would_cut_is_refused_before_connecting(ue1, monkeypatch, tmp_path):
    box = FakeUE1Box(Clock())
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off",
                     "--game-dir", "E:\\" + "G" * 130)
    # line 5 is "cd \GGG...\System": 3 + 1 + 130 + 7 characters
    assert rc == 3 and "batch line 5 is 141 characters, COMMAND.COM keeps 127" in res["refused"], res["refused"]
    assert box.events == []


@pytest.mark.parametrize("argv,text", [
    (["--cycles", "1"], "--cycles 1: cycle 2 is [S2]'s figure"),
    (["--env", "FX_GLIDE_X=a b"], "--env FX_GLIDE_X=a b: NAME=VALUE"),
    (["--env", "NOEQUALS"], "--env NOEQUALS: NAME=VALUE"),
    (["--game-dir", "UnrealGold"], "--game-dir UnrealGold: a drive and a folder"),
])
def test_bad_arguments_are_refused_before_connecting(ue1, monkeypatch, tmp_path, argv, text):
    box = FakeUE1Box(Clock())
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off", *argv)
    assert rc == 3 and text in res["refused"], res["refused"]
    assert box.events == []


def test_a_dll_without_a_glide_ident_is_refused_before_connecting(ue1, monkeypatch, tmp_path):
    box = FakeUE1Box(Clock())
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", ours_dll(tmp_path, b"MZ no ident here"),
                     "--sound", "off")
    assert rc == 3 and "is not a glide2x.dll with a Glide version string" in res["refused"]
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", str(tmp_path / "none.dll"), "--sound", "off")
    assert rc == 3 and "no such file" in res["refused"] and box.events == []


BEFORE_REFUSE = [
    ("unreal.exe already running", dict(already_running=True), {}, "unreal.exe is already running"),
    ("GAMESYNC copying", dict(gamesync="copying"), {}, "GAMESYNC is copying"),
    ("GAMESYNC unreadable", dict(gamesync=None), {}, "GAMESYNC STATUS could not be read"),
    ("a first-run Default.ini", dict(default_ini=DEFAULT_INI.replace(b"FirstRun=226", b"FirstRun=0")), {},
     "FirstRun is '0'"),
    ("not the tree", {}, {"--game-dir": "E:\\GAMES\\Nothing"}, "lists nothing"),
]


@pytest.mark.parametrize("why,knobs,args,text", BEFORE_REFUSE, ids=[r[0] for r in BEFORE_REFUSE])
def test_a_box_that_is_not_ready_is_refused_and_left_untouched(ue1, monkeypatch, tmp_path, why, knobs, args, text):
    box = FakeUE1Box(Clock(), **knobs)
    before = dict(box.files)
    extra = [x for kv in args.items() for x in kv]
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off", *extra)
    assert rc == 3 and text in res["refused"], res["refused"]
    changed_nothing(box)
    assert box.files == before
    box_rules_kept(box, launched=False)


def test_another_jobs_hold_is_refused_and_no_hold_says_so(ue1, monkeypatch, tmp_path):
    box = FakeUE1Box(Clock())
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off",
                     hold="v56k_aa_round.py pid 4242")
    assert rc == 3 and "is held by v56k_aa_round.py pid 4242" in res["refused"]
    changed_nothing(box)
    # the batch's own name is accepted when it is passed
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off",
                     "--held-by", "v56k_aa_round.py pid 4242", hold=None)
    assert rc == 0, res.get("refused")
    # no hold at all: it runs, and says so
    (tmp_path / "holds" / "fake.json").unlink()
    rc, res, _ = run(ue1, monkeypatch, tmp_path, FakeUE1Box(Clock()), "--dll", "stock", "--sound", "off", hold=None)
    assert rc == 0 and any(x.startswith("!!! no deployhold on fake") for x in res["unverified"])


def test_a_window_that_is_not_the_jobs_before_the_launch_is_refused(ue1, monkeypatch, tmp_path):
    box = FakeUE1Box(Clock())
    box.extra_windows.append({"hwnd": "00000500", "title": "Confirm File Delete", "class": "#32770",
                              "pid": s32(EXPLORER)})
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off")
    assert rc == 3 and "a window this run did not open is up" in res["refused"] and "Confirm File Delete" in res["refused"]
    changed_nothing(box)
    assert not box.cmds("UICLICK") and not box.cmds("UIKEY")


def test_a_file_it_would_touch_that_cannot_be_read_is_refused(ue1, monkeypatch, tmp_path):
    box = FakeUE1Box(Clock())
    box.unreadable.add((SYS + "\\3DfxSpl2.dll").lower())
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off")
    assert rc == 3 and "System\\3DfxSpl2.dll exists but could not be read - not touching it" in res["refused"]
    changed_nothing(box)


# ---- the put-back --------------------------------------------------------------------------------
def test_a_game_local_glide_is_set_aside_for_the_run_and_put_back(ue1, monkeypatch, tmp_path):
    for arm in ("stock", "ours"):
        d = tmp_path / arm
        d.mkdir()
        box = FakeUE1Box(Clock(), local_glide=NGLIDE)
        before = sys_files(box)
        dll = "stock" if arm == "stock" else ours_dll(d)
        rc, res, out = run(ue1, monkeypatch, d, box, "--dll", dll, "--sound", "off")
        (g,) = box.games
        assert rc == 0, res.get("refusals")
        assert g["glide_md5"] == md5(KIT if arm == "stock" else OURS)       # never the nGlide
        assert sys_files(box) == before and box.get(SYS + "\\glide2x.dll") == NGLIDE
        assert (out / "GLIDE2X.DLL.original").read_bytes() == NGLIDE
        box_rules_kept(box)


def test_a_put_back_that_does_not_land_says_the_box_was_not_put_back(ue1, monkeypatch, tmp_path):
    box = FakeUE1Box(Clock())
    box.corrupt.add((SYS + "\\3DfxSpl2.dll").lower())
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off")
    assert rc == 5 and res["accepted"] is True                 # measured, then not put back
    assert res["restore_error"] == "the original System\\3DfxSpl2.dll was NOT put back", res["restore_error"]
    assert res["system_after"]["3DFXSPL2.DLL"]["md5"] != md5(SPLASH)       # what the box holds instead


def test_a_game_that_never_started_is_not_read_off_an_earlier_runs_log(ue1, monkeypatch, tmp_path):
    """the box holds a complete Unreal.log of an earlier ue1run run: the runner deletes it before
    the launch, so a game that never starts reads as no log, never as that run's figure"""
    good = FakeUE1Box(Clock())
    (tmp_path / "earlier").mkdir()
    assert run(ue1, monkeypatch, tmp_path / "earlier", good, "--dll", "stock", "--sound", "off")[0] == 0
    box = FakeUE1Box(Clock(), old_log=good.get(SYS + "\\Unreal.log"), no_start=True)
    rc, res, out = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off")
    assert rc == 4 and res["refusals"][0] == "no System\\Unreal.log after the run", res["refusals"]
    assert res["cycle2_fps"] is None and box.get(SYS + "\\Unreal.log") is None
    assert (out / "Unreal.log.original").read_bytes() == good.get(SYS + "\\Unreal.log")
    box_rules_kept(box)


def test_a_value_the_engine_writes_back_to_the_run_ini_is_said(ue1, monkeypatch, tmp_path):
    box = FakeUE1Box(Clock(), engine_writes=[("DisableVSync=True", "DisableVSync=False")])
    rc, res, out = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off")
    assert rc == 0 and res["unverified"] == [
        "!!! the engine wrote GlideDrv.GlideRenderDevice DisableVSync=False back to the run ini (the run set True)"]
    assert b"DisableVSync=False" in (out / "run_ini.after.ini").read_bytes()


def test_a_default_ini_that_is_not_the_librarys_is_measured_and_not_s2s(ue1, monkeypatch, tmp_path):
    box = FakeUE1Box(Clock(), default_ini=DEFAULT_INI + b"; edited on the box\r\n")
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off")
    assert rc == 0 and res["accepted"] and res["default_ini"]["library"] is False
    assert len(res["unverified"]) == 1 and res["unverified"][0].startswith("!!! the box's Default.ini (md5 ")
    assert res["period_comparable"]["ok"] is False and "is not the library's" in res["period_comparable"]["why"][0]


def test_an_env_setting_reaches_the_game_and_makes_the_run_not_s2s(ue1, monkeypatch, tmp_path):
    box = FakeUE1Box(Clock())
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", ours_dll(tmp_path), "--sound", "off",
                     "--env", "FX_V2_NOP=1")
    assert rc == 0 and box.games[0]["env"] == {"FX_V2_TRACE": "C:\\V2\\T.LOG", "FX_V2_NOP": "1"}
    assert res["period_comparable"]["why"] == ["--env FX_V2_NOP=1 - not the period's environment"]


@pytest.mark.parametrize("mode,code,target", [("512x384", 3, 17.78), ("800x600", 8, 15.97)])
def test_each_s2_resolution_runs_at_its_own_glide_mode(ue1, monkeypatch, tmp_path, mode, code, target):
    box = FakeUE1Box(Clock())
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off", "--res", mode)
    w, h = (int(x) for x in mode.split("x"))
    assert rc == 0 and box.games[0]["res"] == (w, h) and res["target_fps"] == target
    assert res["log"]["sst_open"] == [{"refresh": 0, "res": code, "buffers": 3}] and res["mode_ran"] == mode
    assert res["gap_fps"] == round(res["cycle2_fps"] - target, 3)


def test_vsync_on_is_the_games_own_switch_and_not_s2s(ue1, monkeypatch, tmp_path):
    box = FakeUE1Box(Clock())
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off", "--vsync", "on")
    assert rc == 0 and box.games[0]["vsync_off"] is False
    assert box.games[0]["ini_values"][("glidedrv.gliderenderdevice", "disablevsync")] == "False"
    assert res["period_comparable"]["why"] == ["vsync on - [S2] ran with vsync off"]


def test_the_jobs_own_dos_box_is_reported_and_left_open(ue1, monkeypatch, tmp_path):
    box = FakeUE1Box(Clock())
    box.extra_windows.append({"hwnd": "00000600", "title": "Finished - RUN", "class": "tty", "pid": -123456})
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off")
    assert rc == 0 and res["dos_boxes_left"] == ["Finished - RUN"] and not res.get("restore_error")
    assert not box.cmds("UICLICK") and not box.cmds("UIKEY")


def test_no_user_ini_before_means_none_after(ue1, monkeypatch, tmp_path):
    box = FakeUE1Box(Clock(), user_ini=None)
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off")
    assert rc == 0 and box.get(SYS + "\\User.ini") is None and res["user_ini"]["deleted"] is True


def test_a_running_ini_from_an_earlier_crash_is_kept_aside_never_put_back(ue1, monkeypatch, tmp_path):
    box = FakeUE1Box(Clock(), running_ini=b"[Running]\r\nold\r\n")
    rc, res, out = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off")
    assert rc == 0 and box.get(SYS + "\\Running.ini") is None
    assert res["running_ini"]["deleted_before"] is True and (out / "Running.ini.original").exists()


def test_a_file_that_will_not_delete_stops_the_run_before_the_launch(ue1, monkeypatch, tmp_path):
    box = FakeUE1Box(Clock())
    box.undeletable.add((SYS + "\\3DfxSpl2.dll").lower())
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off")
    assert rc == 1 and "could not be deleted" in res["error"] and box.games == []
    box_rules_kept(box, launched=False)


# ---- a game that does not end by itself -------------------------------------------------------------
def test_a_game_still_up_is_asked_to_exit_by_its_console_with_the_focus(ue1, monkeypatch, tmp_path):
    box = FakeUE1Box(Clock(), stuck="console")
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off", "--timeout", "260")
    assert rc == 4 and res["quit"] == "console exit"
    assert any("did not end by the timedemo's own exit (quit: console exit)" in r for r in res["refusals"])
    assert box.cmds("UIKEY") == ["UIKEY TILDE", "UIKEY TEXT:exit", "UIKEY RETURN"] and not box.cmds("PROCKILL")
    assert not res.get("restore_error") and box.get(SYS + "\\3DfxSpl2.dll") == SPLASH
    box_rules_kept(box)


def test_no_key_is_typed_without_the_focus_and_a_game_with_no_dialog_is_killed(ue1, monkeypatch, tmp_path):
    box = FakeUE1Box(Clock(), stuck="console", focus_elsewhere=True)
    rc, res, out = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off", "--timeout", "260")
    assert rc == 4 and res["quit"] == "killed" and res["killed"] is True and "killed" in res["note"]
    assert not box.cmds("UIKEY") and box.cmds("PROCKILL") == ["PROCKILL %d" % GAME]
    assert box.glresets == 1 and res["glreset"].startswith("OK")
    # the kill left Running.ini: kept and deleted, never put back
    assert box.get(SYS + "\\Running.ini") is None and (out / "Running.ini.after_run.original").exists()
    assert any("Recovery Mode" in n for n in res["notes"]) and not res.get("restore_error")
    box_rules_kept(box)


def test_a_fault_dialog_is_closed_with_its_own_buttons_and_never_prockilled(ue1, monkeypatch, tmp_path):
    box = FakeUE1Box(Clock(), stuck="fault")
    rc, res, out = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off", "--timeout", "260")
    assert rc == 4 and res["quit"] == "fault closed" and not box.cmds("PROCKILL")
    fc = res["fault_close"]
    assert fc["kind"] == "Windows fault dialog" and fc["closed_with"] == "its Close button" and fc["exited"]
    assert fc["summary"] == {"program": "UNREAL", "kind": "invalid page fault", "module": "GLIDE2X.DLL",
                             "address": "0167:10003f2a"}
    assert box.cmds("UICLICK") == ["UICLICK 550 324", "UICLICK 550 268"]       # Details, then Close
    assert box.glresets == 1 and "faulted" in res["note"] and not box.cmds("UIKEY")
    assert box.get(SYS + "\\3DfxSpl2.dll") == SPLASH and not res.get("restore_error")
    box_rules_kept(box)


def test_ue1s_own_critical_error_box_is_closed_with_its_ok(ue1, monkeypatch, tmp_path):
    box = FakeUE1Box(Clock(), stuck="critical")
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off", "--timeout", "260")
    assert rc == 4 and res["quit"] == "fault closed" and res["fault_close"]["kind"] == "Unreal's own Critical Error box"
    assert box.cmds("UICLICK") == ["UICLICK 400 302"] and not box.cmds("PROCKILL")
    assert any("the log records a crash" in r for r in res["refusals"])
    box_rules_kept(box)


def test_a_strangers_dialog_over_the_game_is_left_alone(ue1, monkeypatch, tmp_path):
    box = FakeUE1Box(Clock(), stuck="foreign")
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off", "--timeout", "260")
    assert rc == 4 and res["quit"] == "left"
    assert not box.cmds("PROCKILL") and not box.cmds("UICLICK") and not box.cmds("UIKEY")
    assert "it needs a person" in res["restore_error"] and "unreal.exe still running" in res["restore_error"]
    assert box.dialog["title"] == "Insert Disk" and box.game is not None
    box_rules_kept(box)


# ---- the chat client --------------------------------------------------------------------------------
def test_the_chat_client_is_left_running_and_a_new_pid_is_a_restore_error(ue1, monkeypatch, tmp_path):
    box = FakeUE1Box(Clock(), chat_restarts=True)
    rc, res, _ = run(ue1, monkeypatch, tmp_path, box, "--dll", "stock", "--sound", "off")
    assert rc == 5 and "RETRO_CHAT.EXE ran as pid %d" % CHAT in res["restore_error"]
    assert not box.cmds("PROCKILL")


# ---- the pure parts ---------------------------------------------------------------------------------
def test_ini_set_keeps_the_files_spelling_and_adds_what_is_missing(ue1):
    src = b"[A]\r\nKey=1\r\nkey=2\r\n\r\n[B]\r\nX=1\r\n\r\n[A]\r\nKEY=3\r\nY=1\r\n"
    out = ue1.ini_set(src, [("A", "key", "9"), ("A", "New", "n"), ("C", "Z", "z")])
    assert out == b"[A]\r\nKey=9\r\nNew=n\r\n\r\n[B]\r\nX=1\r\n\r\n[A]\r\nY=1\r\n\r\n[C]\r\nZ=z\r\n"
    assert ue1.ini_values(out)["a"] == {"key": "9", "new": "n", "y": "1"}


RUN_INI_DIFF = sorted([
    "-GameRenderDevice=D3DDrv.D3DRenderDevice", "+GameRenderDevice=GlideDrv.GlideRenderDevice",
    "-WindowedRenderDevice=SoftDrv.SoftwareRenderDevice", "+WindowedRenderDevice=GlideDrv.GlideRenderDevice",
    "-RenderDevice=D3DDrv.D3DRenderDevice", "+RenderDevice=GlideDrv.GlideRenderDevice",
    "-FullscreenViewportX=1024", "+FullscreenViewportX=640", "-FullscreenViewportY=768", "+FullscreenViewportY=480",
    "-FullscreenColorBits=32", "+FullscreenColorBits=16", "+DisableVSync=True"])


def changed_lines(a, b):
    import difflib
    return sorted(x for x in difflib.unified_diff(a.decode("latin-1").splitlines(), b.decode("latin-1").splitlines(),
                                                  lineterm="", n=0)
                  if x[:1] in "+-" and x[:3] not in ("+++", "---"))


def test_the_run_ini_changes_exactly_the_eight_keys(ue1):
    ini, rec = ue1.run_ini(DEFAULT_INI, 640, 480, "off")
    assert [(r["section"], r["key"], r["value"]) for r in rec] == [
        ("Engine.Engine", "GameRenderDevice", "GlideDrv.GlideRenderDevice"),
        ("Engine.Engine", "WindowedRenderDevice", "GlideDrv.GlideRenderDevice"),
        ("Engine.Engine", "RenderDevice", "GlideDrv.GlideRenderDevice"),
        ("WinDrv.WindowsClient", "FullscreenViewportX", "640"), ("WinDrv.WindowsClient", "FullscreenViewportY", "480"),
        ("WinDrv.WindowsClient", "FullscreenColorBits", "16"), ("WinDrv.WindowsClient", "StartupFullscreen", "True"),
        ("GlideDrv.GlideRenderDevice", "DisableVSync", "True")]
    assert rec[-1]["default"] is None and rec[0]["default"] == "D3DDrv.D3DRenderDevice"
    # StartupFullscreen is already True in Default.ini: that line is unchanged
    assert changed_lines(DEFAULT_INI, ini) == RUN_INI_DIFF
    assert ini.endswith(b"\r\n") and b"\n" not in ini.replace(b"\r\n", b"")
    assert ue1.ini_values(ue1.run_ini(DEFAULT_INI, 512, 384, "on")[0])["glidedrv.gliderenderdevice"]["disablevsync"] == "False"


def test_the_run_ini_from_the_librarys_default_ini(ue1):
    if not LIB_DEFAULT_INI.is_file():
        pytest.skip("the share is not mounted: the library's Default.ini NOT checked")
    d = LIB_DEFAULT_INI.read_bytes()
    assert md5(d) == ue1.DEFAULT_INI_MD5
    ini, rec = ue1.run_ini(d, 640, 480, "off")
    assert changed_lines(d, ini) == RUN_INI_DIFF
    assert [r["default"] for r in rec] == ["D3DDrv.D3DRenderDevice", "SoftDrv.SoftwareRenderDevice",
                                           "D3DDrv.D3DRenderDevice", "1024", "768", "32", "True", None]


def test_the_kits_banner_is_its_ident(ue1):
    assert ue1.glide_ident(KIT) == "2.56.00.0459" and ue1.glide_ident(OURS) == "2.56"
    assert ue1.glide_ident(b"MZ nothing") is None and ue1.glide_ident(None) is None
    if not LIB_KIT.is_file():
        pytest.skip("the share is not mounted: 3dfx's kit NOT checked")
    k = LIB_KIT.read_bytes()
    assert md5(k) == ue1.KIT_MD5 and ue1.glide_ident(k) == "2.56.00.0459"


def test_the_243_log_reads_as_measured(ue1):
    """.243's own Unreal.log (2026-10-03, the Voodoo launcher, kit 3.02.02): grSstOpen 'Res=0 Ref=7'
    at 640x480 60 Hz - the labels swapped, so the resolution is the SECOND number"""
    p = ue1.parse_log(LOG243.read_text("latin-1"))
    assert p["version"] == "226" and p["cpu_mhz"] == 166.196131 and p["cpu_features"] == "FPU RDTSC"
    assert p["glide"] == "2.56.00.0459" and p["sst_open"] == [{"refresh": 0, "res": 7, "buffers": 3}]
    assert p["sst_open"][0]["res"] == ue1.RES_CODE["640x480"]
    assert p["galaxy"] == {"bound": True, "using": "DirectSound", "initialized": True}
    assert p["maps"] == ["Entry", "Unreal.unr"] and p["game_classes"] == ["EntryGameInfo", "Intro"]
    assert p["startup_s"] == 26.237502 and p["cycles"] == [] and p["exit_requested"] is True
    bad = ue1.log_refusals(p, {"res": "640x480", "sound": "on", "banner": "2.56.00.0459", "cycles": 3})
    assert any("not this run's" in b for b in bad) and any("no Cycle #2" in b for b in bad)


def test_the_124_timedemo_log_reads_as_measured(ue1):
    p = ue1.parse_log(LOG124.read_text("latin-1"))
    assert p["command_line"] == "Unreal.unr -nosound -EXEC=V56KTD.TXT" and p["execed"] == ["V56KTD.TXT"]
    assert [c["n"] for c in p["cycles"]] == [1, 2, 3] and p["cycles"][1]["fps"] == 207.413208
    assert p["cycles"][1]["frames"] == 8969 and p["flyby_path"] and p["galaxy"]["bound"] is False
    assert p["glide"].startswith("2.60.00.0415 g2on3") and p["sst_open"] == [{"refresh": 7, "res": 7, "buffers": 3}]
    assert p["exit_requested"] and p["crash"] == []
    bad = ue1.log_refusals(p, {"res": "640x480", "sound": "off", "banner": p["glide"], "cycles": 3})
    assert bad == ["the log's command line is 'Unreal.unr -nosound -EXEC=V56KTD.TXT', not this run's - the log "
                   "is not this run's", "Unreal never ran V2UE1TD.TXT (no 'Execing' line): no timedemo"]


@pytest.mark.parametrize("sound", ["on", "off"])
def test_every_batch_line_fits_command_com(ue1, sound):
    lines = ue1.bat_lines(ue1.GAME_DIR_DEFAULT, ue1.WORK + "\\T.LOG", [], sound)
    assert ue1.line_problems(lines, ue1.launch_line()) == []
    assert lines[-3:] == ["E:", "cd \\GAMES\\UnrealGold\\System", ue1.game_line(sound)]
    assert ue1.game_line(sound) == "Unreal.exe Unreal.unr -INI=V2UE1.INI -EXEC=V2UE1TD.TXT" + (
        " -nosound" if sound == "off" else "")
    assert len(ue1.launch_line()) - len("LAUNCH ") <= 127


def test_contacts_inside_and_the_period_check(ue1):
    p = {"startup_s": 26.0, "cycles": [{"n": 1, "seconds": 43.0}, {"n": 2, "seconds": 43.0}, {"n": 3, "seconds": 43.0}]}
    assert ue1.contacts_inside([10.0, 30.0, 80.0, 170.0, 200.0], p) == ([30.0, 80.0, 170.0], [80.0, 170.0])
    assert ue1.contacts_inside([5.0], {"startup_s": None, "cycles": []}) == ([5.0], [5.0])
    ok = {"accepted": True, "vsync": "off", "env": {}, "default_ini": {"md5": ue1.DEFAULT_INI_MD5},
          "contacts_inside_warm": [], "sound": "off"}
    assert ue1.period_check(ok)["ok"] is True
    assert "vsync on" in ue1.period_check(dict(ok, vsync="on"))["why"][0]
    assert "--env" in ue1.period_check(dict(ok, env={"A": "1"}))["why"][0]


# ---- v2batch.py runs a ue1run plan ------------------------------------------------------------------
@pytest.fixture(scope="module")
def v2b():
    for p in (str(ROOT), str(V2)):
        if p not in sys.path:
            sys.path.insert(0, p)
    spec = importlib.util.spec_from_file_location("v2batch", V2 / "v2batch.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)       # both are in this repo: a module that does not import FAILS, never skips
    return m


def ue1_plan(tmp_path, cells=None, **kw):
    dll = tmp_path / "out" / "glide2x_v2.dll"
    dll.parent.mkdir(exist_ok=True)
    dll.write_bytes(OURS)
    p = {"name": "ue1t", "runner": "ue1run", "why": "test", "md5": {"out/glide2x_v2.dll": md5(OURS)},
         "common": ["--game-dir", GD, "--res", "640x480", "--vsync", "off", "--cycles", "3"],
         "cells": cells if cells is not None else [
             {"label": "ue1_stock_ns", "args": ["--dll", "stock", "--sound", "off"]},
             {"label": "ue1_ours_ns", "args": ["--dll", "out/glide2x_v2.dll", "--sound", "off"]}]}
    p.update(kw)
    return p


def batch(v2b, monkeypatch, tmp_path, box, plan, cell_rc=None, argv=()):
    """v2batch.main() with the box faked and each ue1run.py cell faked (it writes a results.json)"""
    import subprocess as real_subprocess
    events = []
    sys.path.insert(0, str(ROOT / "scripts" / "fleet"))
    import deployhold as dh
    monkeypatch.setattr(dh, "HOLD_DIR", str(tmp_path / "holds"))
    monkeypatch.setattr(v2b, "HOLD_DIR", str(tmp_path / "holds"), raising=False)
    count = [0]

    def run(args, **kw):
        args = [str(x) for x in args]
        if any(x.endswith("deployhold.py") for x in args):
            k = [i for i, x in enumerate(args) if x.endswith("deployhold.py")][0]
            rc = dh.main(args[k + 1:])
            if kw.get("check") and rc:
                raise real_subprocess.CalledProcessError(rc, args)
            return types.SimpleNamespace(returncode=rc, stdout="", stderr="")
        if args[0] == "journalctl":
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")
        events.append(args)
        label = args[args.index("--label") + 1]
        count[0] += 1
        d = tmp_path / "results" / ("20261224-0100%02d_%s" % (count[0], label))
        d.mkdir(parents=True)
        arm = "stock" if args[args.index("--dll") + 1] == "stock" else "ours"
        res = {"label": label, "arm": arm, "sound": args[args.index("--sound") + 1], "res": "640x480", "vsync": "off",
               "fps": 17.21, "cycle2_fps": 17.21, "target_fps": 17.06, "gap_fps": 0.15, "gap_pct": 0.9,
               "accepted": True, "refusals": [], "renderer": "GlideDrv", "gl_driver": None,
               "glide": {"glide2x.dll": "stock (SYSTEM)" if arm == "stock" else "glide2x_v2.dll md5 " + md5(OURS)},
               "glide2x_md5": md5(KIT if arm == "stock" else OURS), "glide2x_is_kit": arm == "stock",
               "banner_expected": "2.56.00.0459" if arm == "stock" else "2.56",
               "cycles": [{"n": 1, "fps": 17.6}, {"n": 2, "fps": 17.21}, {"n": 3, "fps": 17.18}],
               "warm": {"cycles": [2, 3], "fps": 17.2}, "period_comparable": {"ok": True, "why": []},
               "dialogs_after": [], "unverified": [], "quit": "exited", "mode_ran": "640x480"}
        rc = 0
        if cell_rc:
            rc, extra = cell_rc(label)
            res.update(extra)
        (d / "results.json").write_text(json.dumps(res))
        return types.SimpleNamespace(returncode=rc, stdout="", stderr="")

    async def idle(*a, **k):
        return {"state": "idle"}

    monkeypatch.setattr(v2b, "HERE", str(tmp_path))
    monkeypatch.setattr(v2b, "RetroConnection", lambda host, port: FakeConn(box))
    monkeypatch.setattr(v2b, "subprocess", types.SimpleNamespace(run=run))
    monkeypatch.setattr(v2b, "wait_sync_idle", idle)
    p = tmp_path / "plan.json"
    p.write_text(json.dumps(plan))
    monkeypatch.setattr(sys, "argv", ["v2batch.py", "--host", "fake", "--plan", str(p)] + list(argv))
    (tmp_path / "results").mkdir(exist_ok=True)
    before = set((tmp_path / "results").glob("batch_*"))
    rc = asyncio.run(v2b.main())
    (bdir,) = set((tmp_path / "results").glob("batch_*")) - before
    return rc, bdir, events


def test_a_ue1run_plan_runs_its_cells_with_ue1run_under_the_live_hold(v2b, monkeypatch, tmp_path):
    box = FakeUE1Box(Clock())
    rc, bdir, argvs = batch(v2b, monkeypatch, tmp_path, box, ue1_plan(tmp_path))
    summ = json.loads((bdir / "summary.json").read_text())
    assert rc == 0, summ["stopped"]
    assert [a[1] for a in argvs] == [str(tmp_path / "ue1run.py")] * 2
    for a in argvs:                                   # the batch's own hold is the cell's
        assert a[a.index("--held-by") + 1] == summ["hold"]["by"] and summ["hold"]["by"].startswith("v2batch.py pid ")
        assert a[a.index("--host") + 1] == "fake" and "--step-c" not in a
    assert argvs[1][argvs[1].index("--dll") + 1] == str(tmp_path / "out" / "glide2x_v2.dll")
    # it read System (where GlideDrv loads from) and System\User.ini, not Quake II's folder
    assert box.cmds("DIRLIST") == ["DIRLIST " + SYS] * 2
    assert "DOWNLOAD " + SYS + "\\3DfxSpl2.dll" in box.cmds("DOWNLOAD")
    assert summ["box_initial"]["md5"] == {"glide2x.dll": None, "glide3x.dll": None, "3dfxspl2.dll": md5(SPLASH)}
    assert summ["box_final"]["match"] is True and summ["runner"] == "ue1run"
    assert summ["config_cfg"]["path"] == SYS + "\\User.ini" and summ["config_cfg"]["before"]["md5"] == md5(USER_INI)
    assert (bdir / "user_ini_before.ini").read_bytes() == USER_INI and (bdir / "user_ini_after.ini").exists()
    row = summ["cells"][1]
    assert row["runner"] == "ue1run" and row["arm"] == "ours" and row["cycle2_fps"] == 17.21
    assert row["glide2x_md5"] == md5(OURS) and row["period_comparable"]["ok"] is True
    md = (bdir / "summary.md").read_text()
    assert "User.ini before: md5 %s" % md5(USER_INI) in md and "| GlideDrv |" in md
    assert "gl_driver" not in md
    assert box.violations == [] and box.max_conns <= 1 and box.conns == 0


def test_a_ue1run_cell_under_a_job_hold_is_passed_the_jobs_holder(v2b, monkeypatch, tmp_path):
    put_hold(tmp_path, "deployhold.py (tester)", 720)
    monkeypatch.setenv("USER", "tester")
    rc, bdir, argvs = batch(v2b, monkeypatch, tmp_path, FakeUE1Box(Clock()), ue1_plan(tmp_path))
    assert rc == 0 and {a[a.index("--held-by") + 1] for a in argvs} == {"deployhold.py (tester)"}


def test_a_ue1run_cell_that_is_not_accepted_stops_the_batch(v2b, monkeypatch, tmp_path):
    why = "not accepted: no Cycle #2 in the log (cycles logged: [1]) - [S2]'s figure is cycle 2"
    rc, bdir, argvs = batch(v2b, monkeypatch, tmp_path, FakeUE1Box(Clock()), ue1_plan(tmp_path),
                            cell_rc=lambda l: (4, {"accepted": False, "error": why}) if l == "ue1_stock_ns" else (0, {}))
    summ = json.loads((bdir / "summary.json").read_text())
    assert rc == 1 and summ["stopped"] == "cell 1 (ue1_stock_ns): ue1run exit 4 - " + why
    assert len(argvs) == 1


def test_a_ue1run_fault_stops_the_batch_and_needs_a_reboot(v2b, monkeypatch, tmp_path):
    rc, bdir, _ = batch(v2b, monkeypatch, tmp_path, FakeUE1Box(Clock()), ue1_plan(tmp_path),
                        cell_rc=lambda l: (4, {"quit": "fault closed"}) if l == "ue1_stock_ns" else (0, {}))
    summ = json.loads((bdir / "summary.json").read_text())
    assert rc == 1 and summ["needs_reboot"] is True and "ue1run exit 4" in summ["stopped"]


PLAN_BAD = [
    ("an unknown runner", dict(runner="hlrun"), '"runner" is \'hlrun\''),
    ("a cell of another runner", dict(cells=[{"label": "a", "runner": "v2run", "args": ["--dll", "stock", "--sound", "off"]}]),
     "one runner per plan"),
    ("a step", dict(step="B"), 'a ue1run plan has no "step"'),
    ("no md5 pins", dict(md5=None), "pins the md5 of every file it stages"),
    ("the batch's own flag", dict(cells=[{"label": "a", "args": ["--dll", "stock", "--sound", "off", "--held-by", "x"]}]),
     "a ue1run plan never carries --held-by"),
    ("no sound named", dict(cells=[{"label": "a", "args": ["--dll", "stock"]}]), "the following arguments are required: --sound"),
    ("one cycle", dict(cells=[{"label": "a", "args": ["--dll", "stock", "--sound", "off", "--cycles", "1"]}]),
     "--cycles 1: cycle 2 is [S2]'s figure"),
    ("a resolution [S2] has no figure for", dict(cells=[{"label": "a", "args": ["--dll", "stock", "--sound", "off",
                                                                                "--res", "1024x768"]}]), "invalid choice: '1024x768'"),
    ("a game dir COMMAND.COM would cut", dict(common=["--game-dir", "E:\\" + "G" * 130]), "COMMAND.COM keeps 127"),
]


@pytest.mark.parametrize("why,kw,text", PLAN_BAD, ids=[p[0] for p in PLAN_BAD])
def test_a_ue1run_plan_is_judged_before_the_box_is_touched(v2b, monkeypatch, tmp_path, why, kw, text):
    plan = ue1_plan(tmp_path, **kw)
    if plan.get("md5") is None:
        plan.pop("md5")
    monkeypatch.setattr(v2b, "HERE", str(tmp_path))
    probs = v2b.plan_problems(plan, host="fake", port=9898)
    assert any(text in p for p in probs), probs
    box = FakeUE1Box(Clock())
    rc, bdir, argvs = batch(v2b, monkeypatch, tmp_path, box, plan)
    summ = json.loads((bdir / "summary.json").read_text())
    assert rc == 1 and "REFUSED, the plan may not run" in summ["stopped"] and argvs == [] and box.events == []


def test_a_good_ue1run_plan_has_no_problem_and_v2run_plans_are_unchanged(v2b, monkeypatch, tmp_path):
    monkeypatch.setattr(v2b, "HERE", str(tmp_path))
    assert v2b.plan_problems(ue1_plan(tmp_path), host="192.168.1.243", port=9898) == []
    assert v2b.runner_name({}) == "v2run" and v2b.game_dir_of({"cells": []}) == "C:\\Games\\Quake2Win9x"
    assert v2b.game_dir_of({"runner": "ue1run", "cells": []}) == GD
    assert v2b.RUNNERS["v2run"]["script"] == "v2run.py" and v2b.RUNNERS["v2run"]["dlls"] == v2b.BOX_DLLS


def test_the_committed_ue1_plan_may_run(v2b):
    plan = json.loads((V2 / "plans" / "ue1p1224.json").read_text())
    assert plan["runner"] == "ue1run" and "step" not in plan
    labels = [c["label"] for c in plan["cells"]]
    assert len(set(labels)) == len(labels)
    probs = v2b.plan_problems(plan, host="192.168.1.243", port=9898)
    missing = [f for f in plan["md5"] if not (V2 / f).is_file()]
    if missing:
        # not built here: every problem is that file, nothing else in the plan is wrong
        assert probs and all(any(f in p for f in missing) for p in probs), probs
    else:
        assert probs == [], probs
    common = plan["common"]
    assert common[common.index("--res") + 1] == "640x480" and common[common.index("--vsync") + 1] == "off"
    arms = {(c["args"][c["args"].index("--dll") + 1] == "stock", c["args"][c["args"].index("--sound") + 1])
            for c in plan["cells"] if c.get("timing", True)}
    assert arms == {(True, "off"), (False, "off"), (True, "on"), (False, "on")}


DEPLOYED = Path.home() / ".retro-fleet" / "v2-evidence" / "2026-12-23" / "deploy_20261223-010734" / "glide2x_v2.dll"


def test_the_committed_ue1_plan_runs_once_the_deployed_build_is_staged(v2b, monkeypatch, tmp_path):
    """out/ is not tracked: staged as the plan's why says (a copy of the build deployed on .243),
    the plan passes every check - its md5 pin, and ue1run's own (the DLL's @#% ident)"""
    if not DEPLOYED.is_file():
        pytest.skip("%s is not on this host - the plan NOT checked against the deployed build" % DEPLOYED)
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "glide2x_v2.dll").write_bytes(DEPLOYED.read_bytes())
    monkeypatch.setattr(v2b, "HERE", str(tmp_path))
    plan = json.loads((V2 / "plans" / "ue1p1224.json").read_text())
    assert v2b.plan_problems(plan, host="192.168.1.243", port=9898) == []
    assert ident(DEPLOYED.read_bytes()) == "2.56" and b"FX_V2_TRACE" in DEPLOYED.read_bytes()
