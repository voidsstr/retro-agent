#!/usr/bin/env python3
"""
gpu_ab.py - benchmark one fleet box before and after its video card is swapped.

    python3 scripts/benchmarks/gpu_ab.py run --host 192.168.4.138 --label 9400gt
    # ... swap the card, let the driver bind, confirm HWPROFILE names the new card ...
    python3 scripts/benchmarks/gpu_ab.py run --host 192.168.4.138 --label 7900gt
    python3 scripts/benchmarks/gpu_ab.py compare <run A dir> <run B dir>

    python3 scripts/benchmarks/gpu_ab.py run --host ... --label x --titles doom3 --calibrate
        one launch per setting, screenshot, no statistics - for bringing up a recipe

WHAT MAKES THE TWO RUNS COMPARABLE - the point of this tool:

  * Every quality setting is PINNED: passed on the command line or written into a
    bench-only config, never left to the game. Doom 3, Far Cry, UT2004 and Halo
    choose their detail level from the hardware they find, so a swapped card would
    otherwise quietly be handed a different workload and the comparison would
    measure the auto-detect, not the card.
  * The player's own files a title touches are read before it and put back byte
    for byte after it (`keep`); bench-only files are deleted again. The box is a
    gaming machine, not a bench rig.
  * Same box, same driver build, same desktop mode, same recipes: each run records
    the GPU, driver, mode, script commit and a hash of the recipes, and `compare`
    says so when any of them differ.
  * The box is quiesced (AI engine off, Windows Update stopped and its client
    killed by PID) and its idle CPU is measured before every title and recorded.
  * One WARM-UP launch per setting - it also carries the screenshot that proves
    the run was fullscreen at the right mode - then N timed launches. The median
    is the number; every launch is kept in runs.json and raw/.

Results: scripts/benchmarks/gpu-ab/<hostname>/<label>_<stamp>/ - tracked in git,
because they are the evidence the comparison rests on (results/ is ignored).
"""

import argparse
import asyncio
import hashlib
import io
import json
import os
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection, RetroProtocolError  # noqa: E402

OUTROOT = HERE / "gpu-ab"
SECRET = os.environ.get("RETRO_AGENT_SECRET", "retro-agent-secret")
PORT = int(os.environ.get("RETRO_AGENT_PORT", "9898"))
WORK = r"C:\RETRO_AGENT\gpuab"          # bench-only scratch on the box (the launch .bat)
POLL_S = 4.0

# Background CPU thieves (CLAUDE.md "Benchmarking quiesces background CPU thieves").
# Killed by PID from PROCLIST, never by a name pattern on the host.
QUIESCE_KILL = ("wuauclt.exe", "retro-infer.exe", "rotate_wall.exe", "3dfxman.exe",
                "wmiprvse.exe", "dwwin.exe", "dumprep.exe")


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


# --------------------------------------------------------------------------- #
# the recipes
# --------------------------------------------------------------------------- #
# Every path is relative to the title's root. Format fields: {w} {h} plus the
# variant's own keys. `files` are bench-only (written before every launch,
# removed after the title); `keep` are the player's (put back byte for byte).
# done = "exit": the game quits by itself; "line": the result line appears in
# `log` and the run then closes the game.

Q3_CFG = """\
// gpu_ab.py - Quake III timedemo, every setting pinned (written per launch)
set timedemo 1
set nextdemo "quit"
seta com_maxfps "0"
seta r_swapInterval "0"
seta r_mode "-1"
seta r_customwidth "{w}"
seta r_customheight "{h}"
seta r_fullscreen "1"
seta r_colorbits "32"
seta r_depthbits "24"
seta r_stencilbits "8"
seta r_texturebits "32"
seta r_picmip "0"
seta r_lodbias "0"
seta r_subdivisions "4"
seta r_vertexLight "0"
seta r_ext_compressed_textures "0"
seta r_textureMode "GL_LINEAR_MIPMAP_LINEAR"
seta r_detailtextures "1"
seta r_dynamiclight "1"
seta r_fastsky "0"
seta r_flares "0"
seta r_gamma "1"
seta cg_shadows "1"
seta cg_marks "1"
seta cg_brassTime "2500"
seta cg_gibs "1"
seta cg_drawFPS "0"
vid_restart
demo four
"""

# Doom 3 1.3.1: id Tech 4 re-applies +set startup variables AFTER exec'ing
# DoomConfig.cfg, so the command line wins (CLAUDE.md "id Tech 4 IS THE OPPOSITE
# OF id Tech 3"). The image_* set is the High Quality preset (com_machineSpec 2,
# Com_ExecMachineSpec_f in the GPL source) written out explicitly, so neither
# card's auto-detect can change it. r_gamma/r_brightness 1 = identity ramp, so
# closing the game after its result cannot leave the desktop gamma changed.
# DOOM 3 reads at most 64 command-line tokens (idCmdArgs::MAX_COMMAND_ARGS,
# neo/idlib/CmdArgs.h) and drops the rest WITHOUT a word: the first recipe
# had ~90 and lost its own +timedemo, so the game sat at the menu. So the
# quality settings go in a bench-only autoexec.cfg, which InitGame executes
# BEFORE the renderer starts, and the command line keeps only the mode and the
# demo (max_args guards it). The values are DOOM 3's own High Quality preset,
# Com_ExecMachineSpec_f machine spec 2 (neo/framework/Common.cpp) - what the
# game itself picks for both cards here (>= 2.19 GHz Intel, >= 256 MB, >= 512 MB).
D3_CFG = """\
// gpu-ab bench config - written for the bench and removed after it
set com_machineSpec 2
set image_filter GL_LINEAR_MIPMAP_LINEAR
set image_anisotropy 8
set image_lodbias 0
set image_forceDownSize 0
set image_roundDown 1
set image_preload 1
set image_useAllFormats 1
set image_downSize 0
set image_downSizeSpecular 0
set image_downSizeSpecularLimit 64
set image_downSizeBump 0
set image_downSizeBumpLimit 256
set image_usePrecompressedTextures 1
set image_useCompression 1
set image_useNormalCompression 0
set image_ignoreHighQuality 0
set s_maxSoundsPerShader 0
set com_showFPS 0
set r_swapInterval 0
set r_gamma 1
set r_brightness 1
"""
D3_ARGS = (
    "+set logFile 2 +set com_allowConsole 1 "
    "+set r_mode -1 +set r_customWidth {w} +set r_customHeight {h} +set r_aspectRatio {ar} "
    "+set r_fullscreen 1 +set r_multiSamples {aa} "
    "+gfxInfo +timedemo demo1 usecache"
)

# Far Cry 1.4: the bench writes System.cfg IN FULL before every launch - the
# game's own Options > Video Advanced "Very High" preset (SetToSpec('veryhigh')
# in the 1.4 Scripts.pak VideoAdv.lua), every value QUOTED (an unquoted line is
# silently skipped - measured on .246) and sys_firstlaunch "0", which keeps
# FarCryConfigurator.exe's hardware auto-detect from running. r_FSAA must be
# the literal 1 for MSAA (other non-zero values are an HDR-FSAA path), and an
# unmatched samples/quality pair silently falls back to the lowest format, so
# log.txt's " Full scene AA:" line is recorded and compared. The engine quits
# by itself (#demo_quit=1 -> exit(0)), which also means it never rewrites the
# bench System.cfg; the player's copy is put back after the title.
FC_CFG = """\
-- gpu-ab bench config - written before every launch, the player's System.cfg is put back after the bench
r_Driver = "Direct3D9"
r_Fullscreen = "1"
r_Width = "{w}"
r_Height = "{h}"
r_ColorBits = "32"
r_DepthBits = "24"
r_StencilBits = "8"
r_VSync = "0"
r_FSAA = "{fc_fsaa}"
r_FSAA_samples = "{fc_samples}"
r_FSAA_quality = "0"
sys_firstlaunch = "0"
sys_spec = "3"
sys_skiponlowspec = "0"
r_DisplayInfo = "0"
r_HDRRendering = "0"
r_RenderMode = "0"
r_TexNormalMapCompressed = "0"
r_TexturesStreaming = "0"
r_SM30PATH = "1"
r_SM2XPATH = "1"
d3d9_TripleBuffering = "0"
d3d9_TextureFilter = "TRILINEAR"
r_Texture_Anisotropic_Level = "1"
r_Gamma = "1"
r_Brightness = "0.5"
r_Contrast = "0.5"
r_TexResolution = "0"
r_TexSkyResolution = "0"
r_TexBumpResolution = "0"
e_detail_texture_quality = "1"
r_DetailTextures = "1"
r_DetailNumLayers = "2"
r_DetailDistance = "16"
e_particles_max_count = "8192"
e_particles_lod = "1.0"
r_MotionBlur = "1"
r_Glare = "1"
r_GlareQuality = "2"
r_Flares = "1"
r_checkSunVis = "2"
r_Coronas = "1"
r_CoronaFade = "0.125"
r_HeatHaze = "1"
r_ScopeLens_fx = "1"
r_ProcFlares = "1"
r_CryvisionType = "0"
r_DisableSfx = "0"
r_Beams = "1"
es_EnableCloth = "1"
r_VolumetricFog = "1"
r_EnvCMResolution = "2"
r_EnvCMupdateInterval = "0.05"
r_EnvTexResolution = "3"
r_EnvTexUpdateInterval = "0.001"
e_decals = "1"
e_decals_life_time_scale = "3.0"
ca_EnableDecals = "1"
e_overlay_geometry = "1"
e_obj_lod_ratio = "10"
e_vegetation_sprites_distance_ratio = "1.0"
e_cgf_load_lods = "0"
e_vegetation_min_size = "0"
e_flocks = "1"
e_EntitySuppressionLevel = "0"
e_stencil_shadows = "1"
e_shadow_maps = "1"
e_active_shadow_maps_receving = "2"
r_ShadowBlur = "2"
e_shadow_maps_view_dist_ratio = "20"
r_WaterRefractions = "1"
r_WaterReflections = "1"
r_WaterUpdateFactor = "0.001"
r_Quality_Reflection = "0"
e_beach = "1"
e_use_global_fog_in_fog_volumes = "0"
r_Quality_BumpMapping = "3"
r_Vegetation_PerpixelLight = "1"
e_light_maps_quality = "2"
ca_ambient_light_intensity = "0.2"
ca_ambient_light_range = "10"
e_max_entity_lights = "4"
e_stencil_shadows_only_from_strongest_light = "0"
p_lightrange = "15"
r_EnvLightCMSize = "16"
r_EnvLCMupdateInterval = "0.05"
cl_projectile_light = "1"
cl_weapon_light = "2"
cl_weapon_fx = "2"
s_SoundEnable = "0"
s_MusicEnable = "0"
"""

# UT2003's own benchmark (Benchmark\\flyby-antalus.bat, as shipped) with the
# detail of its own Benchmark\\Stuff\\MaxDetail.ini. FirstRun = the build, so
# the engine does not treat the copy as a first start and re-pick details.
UT2003_PATCH = {
    "FirstRun": {"FirstRun": "2225"},
    "Engine.Engine": {"RenderDevice": "D3DDrv.D3DRenderDevice"},
    "WinDrv.WindowsClient": {"FullscreenViewportX": "{w}", "FullscreenViewportY": "{h}",
                             "StartupFullscreen": "True"},
    "D3DDrv.D3DRenderDevice": {"DesiredRefreshRate": "60", "OverrideDesktopRefreshRate": "True",
                               "UseVSync": "False", "UseTripleBuffering": "False",
                               "Use16bit": "False", "Use16bitTextures": "False"},
}

TITLES = [
    dict(
        id="ut2003", name="UT2003 2225 - built-in flyby DM-Antalus, MaxDetail.ini",
        api="Direct3D 8", root=r"C:\Games\UT2003",
        exe=r"System\ut2003.exe", proc="ut2003.exe", cwd="Benchmark",
        files={},
        derive=[(r"Benchmark\Stuff\MaxDetail.ini", r"System\GpuAB.ini", UT2003_PATCH),
                (r"Benchmark\Stuff\MaxDetailUser.ini", r"System\GpuABUser.ini", {})],
        keep=[],
        args=("dm-antalus?game=engine.gameinfo exec=..\\Benchmark\\Stuff\\flybyexec.txt "
              "-benchmark -seconds=77 -nosound ini=GpuAB.ini userini=GpuABUser.ini"),
        log=r"Benchmark\Results\avgfps.log", log_glob=r"Benchmark\Results\avgfps-*.log",
        done="exit", close="console_exit",
        result=r"([\d.]+) / ([\d.]+) / ([\d.#INF]+) fps", fps_group=2,
        extra_logs=[r"System\UT2003.log"],
        litter=[r"Benchmark\Logs\ut2003-*.log", r"Benchmark\CSVs\stats-*.csv"],
        info=[r"Best-match display mode: (\S+)", r"Enter SetRes: (.*)", r"szDescription=(.*)",
              r"(?i)(\S+ processor @ \d+ MHz)", r"Score = ([\d.]+)"],
        must_match=[r"Best-match display mode: (\S+)", r"Enter SetRes: (.*)"],
        timeout=420, shot_at=[30, 60],
        variants={"max": {}},
    ),
    dict(
        id="halo", name="Halo PC - built-in -timedemo",
        api="Direct3D 9", root=r"C:\Games\Halo",
        exe="halo.exe", proc="halo.exe", cwd="",
        files={}, keep=["timedemo.txt"],
        # -use20 pins the pixel-shader 2.0 path. The detail settings live in
        # the player's profile (blam.sav), not on a command line; timedemo.txt
        # PRINTS them, so they are recorded per run and compare refuses to
        # call two runs like-for-like when they differ (must_match).
        args="-novideo -vidmode {w},{h},60 -use20 -timedemo",
        log="timedemo.txt", done="line",
        result=r"Average frame rate=([\d.]+)fps", fps_group=1,
        info=[r"Resolution= (.*)", r"Refresh rate= (.*)", r"Framerate throttle= (.*)",
              r"Specular= (.*)", r"Shadows= (.*)", r"Decals= (.*)", r"Particles= (.*)",
              r"Texture Quality= (.*)", r"Shader=(\S+)", r"(\(DeviceID=.*)", r"Total Time=(\S+)",
              r"Frames=(\d+)"],
        must_match=[r"Resolution= (.*)", r"Refresh rate= (.*)", r"Framerate throttle= (.*)",
                    r"Specular= (.*)", r"Shadows= (.*)", r"Decals= (.*)", r"Particles= (.*)",
                    r"Texture Quality= (.*)", r"Shader=(\S+)", r"Frames=(\d+)"],
        timeout=1200, shot_at=[45, 120],
        variants={"profile": {}},
    ),
    dict(
        id="quake3", name="Quake III Arena 1.32c - demo four",
        api="OpenGL", root=r"C:\Games\Quake3-TeamArena",
        exe="quake3.exe", proc="quake3.exe", cwd="",
        files={r"baseq3\gpuab.cfg": Q3_CFG},
        keep=[r"baseq3\q3config.cfg", r"baseq3\qconsole.log"],
        args="+set fs_game baseq3 +set logfile 2 +exec gpuab.cfg",
        log=r"baseq3\qconsole.log", done="exit",
        result=r"(\d+) frames, ([\d.]+) seconds: ([\d.]+) fps", fps_group=3,
        info=[r"GL_RENDERER: (.*)", r"\.\.\.setting mode (-?\d+):\s*(\d+ \d+)"],
        must_match=[r"\.\.\.setting mode (-?\d+):\s*(\d+ \d+)"],
        timeout=240, shot_at=[12, 20],
        variants={"high": {}},
    ),
    dict(
        id="farcry", name="Far Cry 1.4 - timedemo research, Very High",
        api="Direct3D 9", root=r"C:\Games\FarCry",
        exe=r"Bin32\FarCry.exe", proc="FarCry.exe", cwd="",
        also_kill=["FarCryConfigurator.exe"],
        files={"System.cfg": FC_CFG}, keep=[r"Levels\Research\research.log"],
        extra_logs=["log.txt"],
        # run 0 of each launch warms up (texture upload, first touches);
        # run 1 is the measured one - the harness keeps the LAST run's fps
        args='-DEVMODE "#demo_num_runs=1" "#demo_quit=1" "#demo_scroll_pause=0" "map research" "demo research"',
        log=r"Levels\Research\research.log", done="exit",
        result=r"!TimeDemo Run (\d+) Finished\.\s+Play Time: (-?[\d.]+)s, Average FPS: (-?[\d.]+)",
        fps_group=3,
        info=[r" Current Resolution: (.*)", r" Full scene AA: (.*)", r"D3D Adapter: Driver description: (.*)",
              r" Pixel shaders usage: (.*)", r" Lighting quality: (.*)", r" HDR Rendering: (.*)",
              r" Texture filtering type: (.*)", r"Total Frames: (\d+)", r"\((\d+) Runs Performed\)"],
        must_match=[r" Current Resolution: (.*)", r" Full scene AA: (.*)", r" Pixel shaders usage: (.*)",
                    r" Lighting quality: (.*)", r" HDR Rendering: (.*)", r" Texture filtering type: (.*)",
                    r"Total Frames: (\d+)"],
        timeout=600, shot_at=[45, 90],
        variants={"veryhigh": {"fc_fsaa": 0, "fc_samples": 1},
                  "veryhigh_4xaa": {"fc_fsaa": 1, "fc_samples": 4}},
    ),
    dict(
        id="doom3", name="DOOM 3 1.3.1 - timedemo demo1 usecache, High Quality",
        api="OpenGL", root=r"C:\Games\Doom3",
        exe="DOOM3.exe", proc="DOOM3.exe", cwd="",
        # config.spec present = the engine does NOT re-detect the hardware.
        # Without it (a box that never ran DOOM 3) InitGame runs its machine
        # spec AGAIN after the command line has been applied, so the card's
        # detection, not the recipe, sets the detail. DoomConfig.cfg is the
        # player's - set aside so their binds and settings stay out of the bench.
        files={r"base\autoexec.cfg": D3_CFG,
               r"base\config.spec": "// gpu-ab: present so the bench does not re-detect\n",
               r"base\DoomConfig.cfg": "// gpu-ab: the player's config is put back after the bench\n"},
        keep=[r"base\qconsole.log"],
        args=D3_ARGS, max_args=64,
        log=r"base\qconsole.log", done="line",
        result=r"(\d+) frames rendered in ([\d.]+) seconds = ([\d.]+) fps", fps_group=3,
        info=[r"GL_RENDERER: (.*)", r"(MODE: .*)", r"(\S+) path ENABLED \(ACTIVE\)", r"(\.\.\.created window.*)",
              r"(qualifies for .*)"],
        must_match=[r"(MODE: .*)", r"(\S+) path ENABLED \(ACTIVE\)"],
        timeout=900, shot_at=[60, 120, 200],
        variants={"high": {"aa": 0}, "high_4xaa": {"aa": 4}},
    ),
]


def ini_patch(text, patches):
    """Set key=value in [section]s of a UE-style ini, keeping every other line as
    it was (UE allows repeated keys such as Paths=; only the first of a patched
    key is replaced). A missing key is added at the end of its section, a missing
    section at the end of the file. Returns CRLF text."""
    want = {sec.lower(): {k.lower(): (k, v) for k, v in kv.items()} for sec, kv in patches.items()}
    done = {sec: set() for sec in want}
    out, cur = [], None

    def flush(sec):
        if sec in want:
            for lk, (k, v) in want[sec].items():
                if lk not in done[sec]:
                    out.append(f"{k}={v}")
                    done[sec].add(lk)

    for line in text.replace("\r\n", "\n").split("\n"):
        m = re.match(r"^\s*\[(.+?)\]\s*$", line)
        if m:
            # insert before the blank lines that end the previous section
            tail = []
            while out and out[-1].strip() == "":
                tail.append(out.pop())
            flush(cur)
            out.extend(tail)
            cur = m.group(1).lower()
            out.append(line)
            continue
        kv = re.match(r"^\s*([^=;\s][^=]*?)\s*=", line)
        if cur in want and kv and kv.group(1).lower() in want[cur] \
                and kv.group(1).lower() not in done[cur]:
            k, v = want[cur][kv.group(1).lower()]
            out.append(f"{k}={v}")
            done[cur].add(kv.group(1).lower())
            continue
        out.append(line)
    flush(cur)
    for sec, kv in want.items():
        if not any(re.match(rf"^\s*\[{re.escape(sec)}\]\s*$", l, re.I) for l in out):
            out.append(f"[{next(k for k in patches if k.lower() == sec)}]")
            done[sec] = set()
            flush(sec)
    return "\r\n".join(out)


def recipe_hash(t=None):
    """What `compare` checks, per title: two runs of a title made with different
    recipes are not an A/B. With no title, a hash over every recipe."""
    blob = json.dumps(t if t is not None else TITLES, sort_keys=True, default=str).encode()
    return hashlib.sha256(blob).hexdigest()[:12]


def git_head():
    """The commit the script ran from, marked when this script itself had
    uncommitted changes - the recipe hashes are what pin the recipes."""
    try:
        head = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--short", "HEAD"],
                              capture_output=True, text=True, timeout=10).stdout.strip()
        dirty = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain", "--",
                                str(Path(__file__).resolve())],
                               capture_output=True, text=True, timeout=10).stdout.strip()
        return head + ("+uncommitted" if dirty else "")
    except Exception:  # noqa: BLE001
        return "?"


# --------------------------------------------------------------------------- #
# the box
# --------------------------------------------------------------------------- #

TRANSIENT = (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError, ConnectionError,
             EOFError)


class Box:
    """One connection, reopened when the link drops (the HP is behind Tailscale)."""

    def __init__(self, host):
        self.host = host
        self.conn = None
        self.greeting = ""

    async def open(self):
        for attempt in range(1, 6):
            try:
                self.conn = RetroConnection(self.host, PORT)
                self.greeting = (await self.conn.connect(SECRET, timeout=20)).strip()
                return
            except TRANSIENT as e:
                log(f"  connect {attempt}/5 failed: {type(e).__name__}: {e}")
                await asyncio.sleep(5 * attempt)
        raise ConnectionError(f"cannot reach the agent on {self.host}")

    async def close(self):
        if self.conn is not None:
            try:
                await self.conn.close()
            except Exception:  # noqa: BLE001
                pass
            self.conn = None

    async def send(self, command, payload=None, timeout=90.0, retry=True):
        """(status, bytes). A dropped link is reopened and the command resent ONCE
        - only for idempotent commands (retry=True)."""
        for attempt in (1, 2):
            try:
                if self.conn is None or not self.conn.connected:
                    await self.open()
                return await self.conn.send_command(command, binary_payload=payload,
                                                    timeout=timeout)
            except TRANSIENT as e:
                await self.close()
                if attempt == 2 or not retry:
                    raise
                log(f"  link dropped during {command.split()[0]} ({type(e).__name__}); reconnecting")
                await asyncio.sleep(3)

    async def text(self, command, timeout=90.0, retry=True):
        st, data = await self.send(command, timeout=timeout, retry=retry)
        t = data.decode("latin-1", "replace")
        if st == 0xFF:
            raise RetroProtocolError(t)
        return t

    async def exec(self, cmdline, timeout=60):
        try:
            if timeout > 55:
                return await self.text(f"EXECW {int(timeout)} {cmdline}", timeout=timeout + 30)
            return await self.text(f"EXEC {cmdline}", timeout=90)
        except RetroProtocolError as e:
            return f"__ERR__ {e}"

    async def download(self, path, timeout=90.0):
        """Bytes, or None when the agent says it cannot (absent or unreadable)."""
        st, data = await self.send(f"DOWNLOAD {path}", timeout=timeout)
        return None if st == 0xFF else data

    async def upload(self, path, data):
        st, out = await self.send(f"UPLOAD {path}", payload=data)
        if st == 0xFF:
            raise RetroProtocolError(f"UPLOAD {path}: {out.decode('latin-1', 'replace')}")
        back = await self.download(path)
        if back != data:
            raise RetroProtocolError(f"UPLOAD {path}: read-back differs")

    async def exists(self, path):
        out = (await self.exec(f'cmd /c if exist "{path}" (echo FOUND) else (echo MISSING)')).upper()
        if "FOUND" in out:
            return True
        if "MISSING" in out:
            return False
        return None

    async def delete(self, path):
        await self.exec(f'cmd /c del /f /q "{path}"')
        return await self.exists(path) is False

    async def procs(self):
        try:
            return json.loads(await self.text("PROCLIST"))
        except (RetroProtocolError, ValueError):
            return []

    async def kill_pid(self, pid):
        try:
            await self.text(f"PROCKILL {pid}")
            return True
        except RetroProtocolError as e:
            log(f"  PROCKILL {pid}: {e}")
            return False

    async def winlist(self):
        try:
            return json.loads(await self.text("WINLIST"))
        except (RetroProtocolError, ValueError):
            return {}


def pids_named(procs, name):
    return [p["pid"] for p in procs if str(p.get("name", "")).lower() == name.lower()]


# --------------------------------------------------------------------------- #
# keep / put back (byte for byte)
# --------------------------------------------------------------------------- #

async def read_kept(box, path):
    """The file's bytes, or None when it is PROVEN absent. Unreadable-but-present
    raises: putting back a guess would delete the player's file."""
    data = await box.download(path)
    if data is not None:
        return data
    there = await box.exists(path)
    if there is False:
        return None
    raise RetroProtocolError(f"{path}: present (or unknown) but unreadable")


async def put_back(box, kept, done=None):
    """Put each kept file back as it was. `done`, when given, collects what
    happened to each path ("unchanged" / "restored" / "removed"), so a run
    records that the player's files are back - not only when they are not."""
    bad = []
    for path, was in kept.items():
        try:
            now = await box.download(path)
            if now == was:
                if done is not None:
                    done[path] = "unchanged"
                continue
            if was is None:
                if not await box.delete(path):
                    raise RetroProtocolError("could not remove the run's copy")
                if done is not None:
                    done[path] = "removed"
            else:
                await box.upload(path, was)
                if done is not None:
                    done[path] = "restored"
        except Exception as e:  # noqa: BLE001 - reported loudly, never swallowed
            log(f"  !! NOT PUT BACK: {path}: {type(e).__name__}: {e}")
            bad.append(f"{path}: {e}")
    return bad


# --------------------------------------------------------------------------- #
# box state: quiesce + environment snapshot
# --------------------------------------------------------------------------- #

async def idle_cpu(box, secs=8):
    """Average total CPU % over `secs` seconds, from typeperf (XP has it)."""
    out = await box.exec(f'typeperf "\\Processor(_Total)\\% Processor Time" -si 1 -sc {secs}',
                         timeout=secs + 40)
    vals = []
    for line in out.splitlines():
        m = re.match(r'^"[^"]+","([\d.]+)"', line.strip())
        if m:
            vals.append(float(m.group(1)))
    vals = vals[1:] or vals          # the first sample is often a partial interval
    return round(sum(vals) / len(vals), 1) if vals else None


async def quiesce(box):
    notes = []
    try:
        notes.append("AI_DISABLE: " + (await box.text("AI_DISABLE")).strip()[:80])
    except RetroProtocolError as e:
        notes.append(f"AI_DISABLE: {e}"[:100])
    out = await box.exec("net stop wuauserv", timeout=60)
    notes.append("net stop wuauserv: " + " ".join(out.split())[:120])
    procs = await box.procs()
    for p in procs:
        if str(p.get("name", "")).lower() in QUIESCE_KILL:
            ok = await box.kill_pid(p["pid"])
            notes.append(f"killed {p['name']} pid {p['pid']}: {ok}")
    others = sorted({str(p.get("name")) for p in procs})
    notes.append("processes: " + ", ".join(others))
    cpu = await idle_cpu(box)
    notes.append(f"idle CPU after quiesce: {cpu}%")
    if cpu is None or cpu > 5:
        # name the thief: 2026-12-16 two orphaned `ftp -s:` processes left by an
        # earlier automation spun one core each for 52 h - 50% of this quad
        notes.append("BUSY - top processes: " + await top_procs(box))
    return notes


async def top_procs(box):
    out = await box.exec('cmd /c cd /d "%TEMP%" && wmic path Win32_PerfFormattedData_PerfProc_Process '
                         'where "PercentProcessorTime > 0" get Name,IDProcess,PercentProcessorTime '
                         '/format:csv < nul', timeout=60)
    rows = [l.split(",")[1:] for l in out.splitlines() if l.count(",") == 3 and "Node" not in l]
    return "; ".join(f"{n} pid {pid} {pc}%" for pid, n, pc in rows
                     if n not in ("Idle", "_Total"))[:400] or out.strip()[:200]


async def wake(box):
    """Reset the idle timer (the screensaver is 10 min) and dismiss a running one.
    Sent only BEFORE a launch: a key during a timedemo can end the demo."""
    try:
        await box.text("UIKEY SHIFT")
    except RetroProtocolError as e:
        log(f"  UIKEY SHIFT: {e}")
    await asyncio.sleep(1.5)


async def snapshot(box, envdir, tag):
    envdir.mkdir(parents=True, exist_ok=True)
    for cmd in ("SYSINFO", "HWPROFILE", "VIDEODIAG", "DISPLAYCFG get", "PROCLIST", "WINLIST"):
        try:
            out = await box.text(cmd, timeout=120)
        except Exception as e:  # noqa: BLE001
            out = f"__ERR__ {type(e).__name__}: {e}"
        (envdir / f"{tag}_{cmd.split()[0].lower()}.txt").write_text(out)


def gpu_facts(envdir, tag):
    """The card, driver and desktop mode a snapshot saw - what compare checks."""
    facts = {}
    try:
        hw = json.loads((envdir / f"{tag}_hwprofile.txt").read_text())
        gpu = hw.get("gpu") or {}
        facts["gpu"] = (gpu.get("name") or "").strip()
        facts["pci"] = f"{gpu.get('pci_ven')}:{gpu.get('pci_dev')}"
        facts["hardware_id"] = gpu.get("hardware_id")
        facts["driver"] = gpu.get("driver_version")
        facts["driver_date"] = gpu.get("driver_date")
        facts["vram_mb"] = gpu.get("vram_mb")
        d = hw.get("display") or {}
        facts["desktop"] = f"{d.get('width')}x{d.get('height')}x{d.get('bpp')}@{d.get('panel_hz')}"
        facts["cpu"] = (hw.get("cpu") or {}).get("brand", "").split("  ")[0] + \
            f" {(hw.get('cpu') or {}).get('mhz')} MHz"
        facts["ram_mb"] = hw.get("ram_mb")
    except Exception as e:  # noqa: BLE001
        facts["error"] = f"{type(e).__name__}: {e}"
    return facts


# --------------------------------------------------------------------------- #
# one launch
# --------------------------------------------------------------------------- #

async def listing(box, pattern):
    """Names matching a wildcard, newest first (lower-cased)."""
    out = await box.exec(f'cmd /c dir /b /a-d /o-d "{pattern}"')
    return [ln.strip().lower() for ln in out.splitlines()
            if ln.strip() and "file not found" not in ln.lower() and not ln.startswith("__ERR__")]


async def newest(box, pattern, exclude=()):
    """Full path of the newest file matching a wildcard that is not in exclude, or None."""
    folder = pattern.rsplit("\\", 1)[0]
    for name in await listing(box, pattern):
        if name not in exclude:
            return f"{folder}\\{name}"
    return None


def litter_globs(t):
    """Files a run CREATES (per-run result, log and stats files): whatever was
    not there before the title is deleted after it - never the player's own."""
    return t.get("litter", []) + ([t["log_glob"]] if t.get("log_glob") else [])


def bmp_to_jpg(bmp, path):
    from PIL import Image
    img = Image.open(io.BytesIO(bmp)).convert("RGB")
    img.save(path, "JPEG", quality=85, optimize=True)
    return img.size


async def derive_files(box, t, subs):
    """{relpath: bytes} for the title's `derive` entries: a copy of a file the
    game already ships (UT2003's Benchmark\\Stuff\\MaxDetail.ini), with the
    recipe's keys set - so the detail level is the game's own documented max,
    and only resolution/vsync are ours."""
    out, src_md5 = {}, {}
    for src, dst, patches in t.get("derive", []):
        data = await box.download(f"{t['root']}\\{src}")
        if data is None:
            raise RetroProtocolError(f"{src} is not on the box - cannot build {dst}")
        src_md5[src] = hashlib.md5(data).hexdigest()
        fp = {sec: {k: str(v).format(**subs) for k, v in kv.items()} for sec, kv in patches.items()}
        out[dst] = ini_patch(data.decode("latin-1"), fp).encode("latin-1")
    return out, src_md5


async def one_launch(box, t, subs, outdir, label, warm, derived):
    root = t["root"]
    logpath = f"{root}\\{t['log']}"
    rec = {"warmup": warm, "status": "pending", "fps": [], "notes": []}

    for rel, body in t["files"].items():
        await box.upload(f"{root}\\{rel}", body.format(**subs).replace("\n", "\r\n").encode())
    for rel, data in derived.items():
        await box.upload(f"{root}\\{rel}", data)
    # a log named per run (UT2003: Benchmark\\Results\\avgfps-<stamp>.log): only a file
    # this launch creates counts - the player's own older results are left alone
    old_results = set(await listing(box, f"{root}\\{t['log_glob']}")) if t.get("log_glob") else set()
    await box.delete(logpath)
    for rel in t.get("extra_logs", []):
        await box.delete(f"{root}\\{rel}")
    exe = f"{root}\\{t['exe']}"
    cwd = f"{root}\\{t['cwd']}" if t["cwd"] else root
    args = t["args"].format(**subs)
    if t.get("max_args") and len(args.split()) > t["max_args"]:
        raise ValueError(f"{t['id']}: {len(args.split())} command-line tokens, the engine "
                         f"reads only {t['max_args']} and silently drops the rest")
    bat = f'@echo off\r\ncd /d "{cwd}"\r\nstart "" "{exe}" {args}\r\nexit\r\n'
    await box.upload(f"{WORK}\\run.bat", bat.encode("ascii"))
    rec["command"] = f'"{exe}" {args}'

    before = {p["pid"] for p in await box.procs()}
    await wake(box)
    try:
        await box.text(f"LAUNCH {WORK}\\run.bat", timeout=60, retry=False)
    except Exception as e:  # noqa: BLE001
        rec["status"] = f"launch-failed: {e}"
        return rec
    t0 = time.time()
    shots_due = sorted(t["shot_at"])
    seen = False
    found = None
    rx = re.compile(t["result"])
    raw = b""
    while True:
        await asyncio.sleep(POLL_S)
        el = time.time() - t0
        procs = await box.procs()
        mine = [p for p in procs if str(p.get("name", "")).lower() == t["proc"].lower()
                and p["pid"] not in before]
        if mine:
            seen = True
        if t["done"] == "line" or (seen and not mine):
            if t.get("log_glob"):
                logpath = await newest(box, f"{root}\\{t['log_glob']}", old_results) or logpath
            raw = await box.download(logpath) or raw
            found = rx.search(raw.decode("latin-1", "replace")) if raw else None
        while warm and shots_due and mine and el >= shots_due[0]:
            at = shots_due.pop(0)
            try:
                st, bmp = await box.send("SCREENSHOT 0", timeout=120)
                wl = await box.winlist()
                shot = {"at_s": round(el), "foreground": wl.get("foreground"),
                        "game_windows": [w for w in wl.get("windows", [])
                                         if w.get("pid") in {p["pid"] for p in mine}]}
                if st != 0xFF:
                    f = outdir / "shots" / f"{t['id']}_{label}_{at}s.jpg"
                    f.parent.mkdir(exist_ok=True)
                    shot["file"] = str(f.relative_to(outdir))
                    shot["size"] = list(bmp_to_jpg(bmp, f))
                rec.setdefault("shots", []).append(shot)
            except Exception as e:  # noqa: BLE001
                rec["notes"].append(f"screenshot failed: {e}")
        if seen and not mine:
            rec["status"] = "exited"
            break
        if t["done"] == "line" and found:
            rec["status"] = "result-line"
            break
        if not seen and el > 90:
            rec["status"] = "never-started"
            break
        if el > t["timeout"]:
            rec["status"] = "timeout"
            break
    rec["elapsed_s"] = round(time.time() - t0, 1)

    if t.get("close") == "console_exit" and rec["status"] in ("timeout", "result-line"):
        # UE2 sets a gamma ramp a kill would leave on the desktop: close it the
        # way a player does (gamerun.py --console-exit, 2026-11-12)
        try:
            wl = await box.winlist()
            fg = (wl.get("foreground") or {}).get("pid")
            if fg in {p["pid"] for p in await box.procs()
                      if str(p.get("name", "")).lower() == t["proc"].lower()}:
                for key in ("TILDE", "TEXT:exit", "RETURN"):
                    await box.text(f"UIKEY {key}")
                    await asyncio.sleep(1.0)
                for _ in range(8):
                    await asyncio.sleep(2.5)
                    if not pids_named(await box.procs(), t["proc"]):
                        rec["notes"].append("closed from its console")
                        break
        except RetroProtocolError as e:
            rec["notes"].append(f"console exit failed: {e}")

    # close whatever is still running from this launch, and see it gone:
    # WM_CLOSE first (taskkill without /f) so the game restores the desktop's
    # gamma ramp and mode itself, then TerminateProcess
    for attempt in range(12):
        procs = await box.procs()
        names = {t["proc"].lower()} | {n.lower() for n in t.get("also_kill", [])}
        left = [p for p in procs if str(p.get("name", "")).lower() in names
                and p["pid"] not in before]
        if not left:
            break
        for p in left:
            if attempt < 4:
                await box.exec(f"taskkill /pid {p['pid']}")
            else:
                await box.kill_pid(p["pid"])
        if attempt == 4:
            rec["notes"].append("did not close on WM_CLOSE - terminated")
        await asyncio.sleep(3)
    else:
        rec["notes"].append(f"{t['proc']} would not close")
    # crash reporters / stray dialogs belong in the record, not on the screen
    for p in await box.procs():
        if str(p.get("name", "")).lower() in ("dwwin.exe", "dumprep.exe") and p["pid"] not in before:
            rec["notes"].append(f"{p['name']} appeared (the game crashed?) - closed")
            await box.kill_pid(p["pid"])

    await asyncio.sleep(2)
    if t.get("log_glob"):
        logpath = await newest(box, f"{root}\\{t['log_glob']}", old_results) or logpath
        rec["log_file"] = logpath
    raw = await box.download(logpath) or raw
    text = raw.decode("latin-1", "replace") if raw else ""
    if text:
        (outdir / "raw").mkdir(exist_ok=True)
    rec["log_bytes"] = len(raw or b"")
    vals = [float(m.group(t["fps_group"])) for m in rx.finditer(text)]
    rec["fps"] = vals
    rec["result_lines"] = [m.group(0) for m in rx.finditer(text)][:8]
    extra = {}
    for rel in t.get("extra_logs", []):
        data = await box.download(f"{root}\\{rel}")
        if data:
            extra[rel] = data.decode("latin-1", "replace")
    rec["extra_logs"] = {rel: len(v) for rel, v in extra.items()}
    alltext = "\n".join([text] + list(extra.values()))
    rec["info"] = {}
    for pat in t.get("info", []):
        ms = re.findall(pat, alltext)
        if ms:
            rec["info"][pat] = [(m if isinstance(m, str) else " ".join(m)).strip() for m in ms][-3:]
    if not vals and rec["status"] in ("exited", "result-line"):
        rec["status"] += "/no-result"
    elif vals:
        rec["status"] = "ok"
    rec["_text"] = text
    rec["_extra"] = extra
    return rec


# --------------------------------------------------------------------------- #
# a run
# --------------------------------------------------------------------------- #

def save(outdir, meta, rows):
    (outdir / "runs.json").write_text(json.dumps({"meta": meta, "rows": rows}, indent=1))
    (outdir / "summary.md").write_text(summary_md(meta, rows))


def cell_stats(row):
    vals = [l["fps"][-1] for l in row["launches"] if not l["warmup"] and l["status"] == "ok"
            and l["fps"]]
    if not vals:
        return None
    med = statistics.median(vals)
    return {"median": round(med, 1), "min": min(vals), "max": max(vals), "n": len(vals),
            "spread_pct": round(100 * (max(vals) - min(vals)) / med, 1) if med else None}


def summary_md(meta, rows):
    s = [f"# {meta['label']} on {meta['hostname']} ({meta['host']}) - {meta['stamp']}", ""]
    g = meta.get("gpu_start", {})
    s.append(f"- GPU: {g.get('gpu')} | driver {g.get('driver')} | VRAM {g.get('vram_mb')} MB")
    s.append(f"- resolution {meta['res']}, vsync off, {meta['warmups']} warm-up + "
             f"{meta['runs']} timed launch(es) per setting; median shown")
    s.append(f"- script {meta['git']} recipes {meta['recipes']}")
    s.append("")
    s.append("| title | setting | median fps | min - max | n | spread | warm-up fps | idle CPU | status |")
    s.append("|---|---|---:|---|---:|---:|---:|---:|---|")
    for r in rows:
        st = cell_stats(r)
        stat = ", ".join(sorted({l["status"] for l in r["launches"]}))
        wu = ", ".join(str(l["fps"][-1]) for l in r["launches"] if l["warmup"] and l["fps"]) or "-"
        if st:
            s.append(f"| {r['name']} | {r['variant']} | **{st['median']}** | {st['min']} - "
                     f"{st['max']} | {st['n']} | {st['spread_pct']}% | {wu} | {r.get('idle_cpu')}% | {stat} |")
        else:
            s.append(f"| {r['name']} | {r['variant']} | - | - | 0 | - | {wu} | {r.get('idle_cpu')}% | {stat} |")
    return "\n".join(s) + "\n"


async def run_suite(args):
    want = None if args.titles in (None, "all") else set(args.titles.split(","))
    titles = [t for t in TITLES if want is None or t["id"] in want]
    if not titles:
        log(f"no such titles: {args.titles}; known: {[t['id'] for t in TITLES]}")
        return 2
    w, h = (int(x) for x in args.res.lower().split("x"))
    box = Box(args.host)
    await box.open()
    hostname = box.greeting.split()[1] if len(box.greeting.split()) > 1 else args.host
    stamp = time.strftime("%Y%m%d-%H%M%S")
    outdir = OUTROOT / hostname / f"{args.label}_{stamp}"
    outdir.mkdir(parents=True, exist_ok=True)
    try:
        shown = outdir.resolve().relative_to(REPO)
    except ValueError:
        shown = outdir
    log(f"connected: {box.greeting}  ->  {shown}")
    warmups, runs = (1, 0) if args.calibrate else (args.warmups, args.runs)
    meta = {"host": args.host, "hostname": hostname, "label": args.label, "stamp": stamp,
            "res": f"{w}x{h}", "warmups": warmups, "runs": runs, "calibrate": args.calibrate,
            "git": git_head(), "recipes": recipe_hash(), "titles": [t["id"] for t in titles],
            "title_recipes": {t["id"]: recipe_hash(t) for t in titles}}
    rows = []
    try:
        await box.text(f"MKDIR {WORK}")
        await snapshot(box, outdir / "env", "start")
        meta["gpu_start"] = gpu_facts(outdir / "env", "start")
        log(f"GPU: {meta['gpu_start']}")
        meta["quiesce"] = await quiesce(box)
        for n in meta["quiesce"]:
            log(f"  {n[:150]}")
        save(outdir, meta, rows)
        for t in titles:
            if not await box.exists(f"{t['root']}\\{t['exe']}"):
                log(f"SKIP {t['name']}: {t['root']}\\{t['exe']} not on the box")
                rows.append({"id": t["id"], "name": t["name"], "variant": "-", "launches": [],
                             "status": "not-installed"})
                continue
            vlist = list(t["variants"].items())
            if args.variants:
                vlist = [v for v in vlist if v[0] in args.variants.split(",")]
            for vname, vsubs in vlist:
                subs = {"w": w, "h": h, "ar": 1 if w * 9 == h * 16 else (2 if w * 10 == h * 16 else 0),
                        "aa": 0}
                subs.update(vsubs)
                row = {"id": t["id"], "name": t["name"], "api": t["api"], "variant": vname,
                       "subs": subs, "launches": []}
                row["idle_cpu"] = await idle_cpu(box)
                log(f"=== {t['name']} [{vname}]  idle CPU {row['idle_cpu']}%")
                kept = {}
                before_litter = {g: set(await listing(box, f"{t['root']}\\{g}")) for g in litter_globs(t)}
                try:
                    derived, row["derived_from_md5"] = await derive_files(box, t, subs)
                    for p in t["keep"] + list(t["files"]) + list(derived) + t.get("extra_logs", []):
                        path = f"{t['root']}\\{p}"
                        kept[path] = await read_kept(box, path)
                    for i in range(warmups + runs):
                        warm = i < warmups
                        rec = await one_launch(box, t, subs, outdir, vname, warm, derived)
                        text = rec.pop("_text", "")
                        if text:
                            (outdir / "raw" / f"{t['id']}_{vname}_{i}.log").write_text(text[-60000:])
                        for rel, etext in rec.pop("_extra", {}).items():
                            (outdir / "raw").mkdir(exist_ok=True)
                            stem = re.sub(r"[^A-Za-z0-9]+", "_", rel).strip("_")
                            (outdir / "raw" / f"{t['id']}_{vname}_{i}.{stem}.txt").write_text(etext[-60000:])
                        row["launches"].append(rec)
                        log(f"  {'warm-up' if warm else f'run {i - warmups + 1}'}: {rec['status']} "
                            f"fps={rec['fps'][-3:]} {rec['elapsed_s']}s {'; '.join(rec['notes'])}")
                        save(outdir, meta, rows + [row])
                        await asyncio.sleep(4)
                finally:
                    done = {}
                    bad = await put_back(box, kept, done)
                    row["put_back"] = done
                    if bad:
                        row["not_put_back"] = bad
                    removed = []
                    for g, pre in before_litter.items():
                        folder = f"{t['root']}\\{g}".rsplit("\\", 1)[0]
                        for name in await listing(box, f"{t['root']}\\{g}"):
                            if name not in pre:
                                await box.delete(f"{folder}\\{name}")
                                removed.append(name)
                    if removed:
                        row["removed_run_files"] = removed
                        log(f"  removed {len(removed)} file(s) the run created: {', '.join(removed[:6])}")
                rows.append(row)
                save(outdir, meta, rows)
        return 0
    finally:
        try:
            out = await box.exec("net start wuauserv", timeout=60)
            meta["wuauserv_restart"] = " ".join(out.split())[:120]
            await snapshot(box, outdir / "env", "end")
            meta["gpu_end"] = gpu_facts(outdir / "env", "end")
        except Exception as e:  # noqa: BLE001
            meta["end_error"] = f"{type(e).__name__}: {e}"
        save(outdir, meta, rows)
        await box.close()
        print("\n" + summary_md(meta, rows))


# --------------------------------------------------------------------------- #
# compare
# --------------------------------------------------------------------------- #

def load_runs(dirs):
    """One side of a comparison: one run folder, or several (comma-separated) made
    with the same label - e.g. a baseline taken in two passes. Later folders win
    for a title/setting both contain."""
    metas, rows = [], {}
    for d in [x for x in dirs.split(",") if x]:
        data = json.loads((Path(d) / "runs.json").read_text())
        m = data["meta"]
        m.setdefault("title_recipes", {})
        metas.append(m)
        for r in data["rows"]:
            r["_recipe"] = m["title_recipes"].get(r["id"])
            r["_stamp"] = m["stamp"]
            rows[(r["id"], r["variant"])] = r
    return metas, list(rows.values())


def compare(a_dir, b_dir, out=None):
    MA, RA = load_runs(a_dir)
    MB, RB = load_runs(b_dir)
    ma, mb = MA[0], MB[0]
    s = [f"# {ma['label']} vs {mb['label']} on {ma['hostname']}", ""]
    for k, why in (("hostname", "different BOX"), ("res", "different resolution")):
        vals = {m.get(k) for m in MA + MB}
        if len(vals) > 1:
            s.append(f"> **WARNING: {why}:** {sorted(map(str, vals))}")
    for side, metas in (("A", MA), ("B", MB)):
        for m in metas:
            g = m.get("gpu_start", {})
            s.append(f"- {side}: {m['label']} {m['stamp']} | {g.get('gpu')} | driver {g.get('driver')} | "
                     f"{g.get('desktop')} | titles {', '.join(m.get('titles', []))}")
    drivers = {m.get("gpu_start", {}).get("driver") for m in MA + MB}
    if len(drivers) > 1:
        s.append(f"> driver differs between the runs: {sorted(map(str, drivers))}")
    s.append("")
    keyed = {(r["id"], r["variant"]): r for r in RB}
    must = {t["id"]: t.get("must_match", []) for t in TITLES}
    diffs = []
    for r in RA:
        rb = keyed.get((r["id"], r["variant"]))
        if not rb:
            continue
        if r.get("_recipe") and rb.get("_recipe") and r["_recipe"] != rb["_recipe"]:
            diffs.append(f"> **WARNING: {r['id']} [{r['variant']}] was run with a different recipe** "
                         f"({r['_recipe']} vs {rb['_recipe']}) - not an A/B")
        for pat in must.get(r["id"], []):
            va = {tuple(l.get("info", {}).get(pat) or ()) for l in r["launches"] if l["status"] == "ok"}
            vb = {tuple(l.get("info", {}).get(pat) or ()) for l in rb["launches"] if l["status"] == "ok"}
            if va != vb:
                diffs.append(f"> **WARNING: {r['id']} [{r['variant']}] ran with different settings** "
                             f"(`{pat}`): {sorted(va)} vs {sorted(vb)}")
    s.extend(diffs or ["Every recorded game setting and recipe matched between the two sides."])
    s.append("")
    s.append(f"| title | setting | {ma['label']} fps | {mb['label']} fps | change | "
             f"spread {ma['label']} / {mb['label']} |")
    s.append("|---|---|---:|---:|---:|---|")
    for r in RA:
        sa, rb = cell_stats(r), keyed.get((r["id"], r["variant"]))
        sb = cell_stats(rb) if rb else None
        fa = f"{sa['median']}" if sa else "-"
        fb = f"{sb['median']}" if sb else "-"
        ch = f"{100 * (sb['median'] / sa['median'] - 1):+.0f}%" if sa and sb else "-"
        sp = f"{sa['spread_pct'] if sa else '-'}% / {sb['spread_pct'] if sb else '-'}%"
        s.append(f"| {r['name']} | {r['variant']} | {fa} | {fb} | {ch} | {sp} |")
    for rb in RB:
        if (rb["id"], rb["variant"]) not in {(r["id"], r["variant"]) for r in RA}:
            sb = cell_stats(rb)
            s.append(f"| {rb['name']} | {rb['variant']} | - | {sb['median'] if sb else '-'} | - | |")
    text = "\n".join(s) + "\n"
    if out:
        Path(out).write_text(text)
    print(text)
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--host", required=True)
    r.add_argument("--label", required=True, help="the card, e.g. 9400gt")
    r.add_argument("--titles", default="all")
    r.add_argument("--variants", help="comma list, e.g. high (default: every setting)")
    r.add_argument("--res", default="1920x1080")
    r.add_argument("--runs", type=int, default=3)
    r.add_argument("--warmups", type=int, default=1)
    r.add_argument("--calibrate", action="store_true", help="one launch per setting, no stats")
    c = sub.add_parser("compare")
    c.add_argument("a")
    c.add_argument("b")
    c.add_argument("--out")
    sub.add_parser("list")
    args = ap.parse_args()
    if args.cmd == "list":
        for t in TITLES:
            print(f"{t['id']:<10} {t['name']}  [{', '.join(t['variants'])}]")
        return 0
    if args.cmd == "compare":
        return compare(args.a, args.b, args.out)
    return asyncio.run(run_suite(args))


if __name__ == "__main__":
    sys.exit(main())
