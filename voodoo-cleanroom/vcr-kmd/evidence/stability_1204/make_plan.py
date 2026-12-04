#!/usr/bin/env python3
"""make_plan.py - writes plan.json for scripts/benchmarks/v56k_stability.py:
the 2026-12-04 stability campaign on the Voodoo 5 6000 (.124, vcr-kmd stack).

Order, and why:
  D  Direct3D / DirectDraw first, while Glide's command FIFO is provably off
     (fresh boot): a D3D verdict taken after a GL title can be G01 - the
     stale cmdFifo0 that makes every D3D triangle vanish - instead of the
     title. One shortcut per step, so the ring and the FIFO are attributed.
  G  the OpenGL/Glide titles through lan_check (the deep route: timedemo,
     engine screenshot, multiplayer soak), ONE PHASE PER STEP - each phase is
     a launch + a quit, so every phase is one G01 sample (d3d-plan E0: how
     often does a 4-chip SLI close leave cmdFifo0 on?). After each title a
     windowed d3dprobe render runs only while the FIFO is clean (no mode
     switch; it checks that D3D still draws after that engine - G03's
     leftover 3D state). When the FIFO is stale: confirm G01 once with a
     fullscreen d3dprobe, cure it with `vcrctl reset-engine`, prove the cure
     once with the same probe, and from then on just cure.
  S  every other desktop shortcut, one per step, the same recovery after each.
  L  long multiplayer soaks.

The titles lan_check covers are excluded from S (same exe, same launcher,
deeper checks); setup / LAN host-join / fleet-server shortcuts are lan_sweep's
own SKIP. Not run, deliberately: Max Payne (only with the user present -
d3d-plan M1.4), Aliens vs Predator (game-data assertion), Battlefield 1942
single player (SafeDisc 2.80: exits at once), the Descent 3 dedicated server.
"""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
P = "voodoo-cleanroom/vcr-kmd/evidence/d3dplan_1112/onbox"
D3DPROBE = ["python3", f"{P}/d3dprobe_paced.py", "{host}", "render"]
FULL = ["--full", "--res", "1024x768", "--bpp", "32", "-v"]


def sweep_step(name, note=""):
    sid = "sw_" + re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    return {"id": sid, "kind": "lan_sweep", "only": "^" + re.escape(name) + "$",
            "shots": "30,60", "timeout": 1500, "note": note or name}


def recover(after):
    return {"id": f"recover_{after}", "kind": "recover", "require_stale": True,
            "note": "vcrctl reset-engine on a stale FIFO (the G01 guard's cure), registers read back"}


def g01(after):
    return [
        {"id": f"g01_confirm_{after}", "kind": "tool", "require_stale": True, "group": "g01_confirm",
         "once": True, "argv": D3DPROBE + FULL, "timeout": 600,
         "note": "G01 on the deployed build: cmdFifo0 left on - expect missing triangles (11-12: 9/31)"},
        recover(after),
        {"id": f"g01_cured_{after}", "kind": "tool", "require_prev_ran": True, "group": "g01_cured",
         "once": True, "argv": D3DPROBE + FULL, "timeout": 600,
         "note": "after reset-engine, no mode set in between: expect 40/0 (never measured before)"},
    ]


def post_gl(after):
    return {"id": f"postgl_d3d_{after}", "kind": "tool", "require_stale": False,
            "argv": D3DPROBE + ["-v"], "timeout": 600,
            "note": "windowed D3D after this GL engine, FIFO clean: expect 42/0 (G03 leftover 3D state)"}


steps = [
    {"id": "d3d_render_full_1024x768x32", "kind": "tool", "argv": D3DPROBE + FULL, "timeout": 600,
     "note": "the HAL on a clean FIFO: expect 40/0 (11-12: 40/0)"},
    {"id": "d3d_render_windowed", "kind": "tool", "argv": D3DPROBE + ["-v"], "timeout": 600,
     "note": "windowed on the 32 bpp desktop, no mode switch: expect 42/0"},
]
D3D_SHORTCUTS = ["Hidden and Dangerous Deluxe", "Jedi Knight - Dark Forces II",
                 "Jedi Knight - Mysteries of the Sith", "Red Faction", "System Shock 2", "Thief Gold",
                 "Thief II - The Metal Age", "Tom Clancy's Rainbow Six", "Unreal Tournament 2003",
                 "Unreal Tournament 2004", "Shogo - Mobile Armor Division", "Shogo - via launcher (fallback)"]
for n in D3D_SHORTCUTS:
    s = sweep_step(n)
    steps += [s, recover(s["id"])]
for tid in ("turok2", "ra2"):
    steps += [{"id": f"gl_{tid}_smoke", "kind": "lan_check", "titles": tid, "phases": "smoke", "timeout": 900,
               "note": "Turok 2 is Direct3D, Red Alert 2 DirectDraw: on the clean FIFO"},
              recover(f"gl_{tid}")]
steps += [
    {"id": "d3d_ut2003_flyby", "kind": "tool", "timeout": 900,
     "argv": ["python3", f"{P}/gamerun.py", "--name", "UT2003_flyby", "--dir", r"C:\Games\UT2003\Benchmark",
              "--exe", r"..\System\ut2003.exe", "--args",
              r"dm-antalus?game=engine.gameinfo exec=..\Benchmark\Stuff\flybyexec.txt -benchmark -seconds=77 -nosound",
              "--shots", "30,60,90", "--wait-exit", "150", "--console-exit", "--outdir", "{sdir}/out"],
     "note": "the deterministic D3D benchmark run of 11-12"},
    {"id": "d3d_halo_timedemo", "kind": "tool", "timeout": 900,
     "argv": ["python3", f"{P}/gamerun.py", "--name", "Halo_timedemo", "--dir", r"C:\Games\Halo", "--exe", "halo.exe",
              "--args", "-novideo -vidmode 1280,960,85 -timedemo", "--shots", "30,60,120,180", "--wait-exit", "240",
              "--outdir", "{sdir}/out"],
     "note": "Halo's shortcut is gated off this boot (the 1503 MHz clock changed the profile hash) - run directly"},
]

GL = [("q3", ("timedemo", "shot", "soak"), 300), ("q2", ("timedemo", "shot", "soak"), 300),
      ("cs16", ("timedemo", "shot", "soak"), 300), ("ut99", ("shot", "soak"), 300),
      ("rtcw", ("soak",), 300), ("sof2", ("soak",), 300), ("jka", ("soak",), 300),
      ("q1", ("timedemo", "shot"), 300), ("sof", ("soak",), 240), ("tfc", ("soak",), 240), ("dmc", ("soak",), 240)]
for tid, phases, soak in GL:
    for ph in phases:
        sid = f"gl_{tid}_{ph}"
        steps.append({"id": sid, "kind": "lan_check", "titles": tid, "phases": ph, "soak": soak, "timeout": 2400})
        if ph != phases[-1]:
            steps += g01(sid)
    steps.append(post_gl(tid))
    steps += g01(f"gl_{tid}")

COVERED = {"Quake III Arena", "Quake II", "Counter-Strike 1.6", "Unreal Tournament 436", "RTCW Multiplayer",
           "Soldier of Fortune II - Multiplayer", "Jedi Academy - Multiplayer", "Quake", "Soldier of Fortune",
           "Team Fortress Classic", "Deathmatch Classic", "Turok 2 - Seeds of Evil",
           "Command and Conquer - Red Alert 2"}
NOT_RUN = {"Max Payne", "Aliens vs Predator", "Battlefield 1942", "Descent 3 - Dedicated Server - no play"}
GL_ENGINES = {"Hexen II", "Hexen II - 3dfx Voodoo", "SiN", "Serious Sam - The First Encounter",
              "Serious Sam - The Second Encounter", "Tribes 2 Solo and LAN", "Medal of Honor Allied Assault",
              "Descent - Rebirth engine", "Descent 3", "Unreal Gold", "Unreal Tournament - 3dfx Voodoo", "Deus Ex",
              "Quake - 3dfx Voodoo", "Half-Life", "Quake III - Team Arena", "Return to Castle Wolfenstein",
              "Soldier of Fortune II", "Jedi Academy"}
SKIP = re.compile(r"(?i)setup|sound|host .*lan|join .*lan|lan game|join the fleet|join fleet|"
                  r"fleet server|retro agent|retro chat|network config|online|multiplayer server|"
                  r"collection menu|control panel")
rows = json.loads((HERE / "shortcuts_124.json").read_text())
rest = [r["name"] for r in rows if not SKIP.search(r["name"]) and r["name"] not in COVERED
        and r["name"] not in NOT_RUN and r["name"] not in D3D_SHORTCUTS]
for n in rest:
    s = sweep_step(n)
    steps.append(s)
    if n in GL_ENGINES:
        steps.append(post_gl(s["id"]))
    steps += g01(s["id"])

for tid, soak in (("q3", 1200), ("cs16", 1800), ("ut99", 1500)):
    sid = f"soak_{tid}_{soak}"
    steps.append({"id": sid, "kind": "lan_check", "titles": tid, "phases": "soak", "soak": soak,
                  "timeout": soak + 1200,
                  "note": "long multiplayer soak (the CS server changes map every 20 min)" if tid == "cs16" else ""})
    steps += g01(sid)

ids = [s["id"] for s in steps]
assert len(ids) == len(set(ids)), [i for i in ids if ids.count(i) > 1]
plan = {
    "campaign": "v56k stability 2026-12-04", "host": "192.168.1.124", "desktop_mode": "1280x1024x32@85",
    "recover_2d_modeseq": "5000 1024 768 32 85",
    "stack": {"vcrmp.sys": "fda1b8c9", "vcrdd.dll": "95678704", "glide3x.dll": "07c96fd9",
              "retroicd.dll": "be518e43 (MesaFX 0.1.84, system ICD)",
              "glide2x.dll": "a0d0841a (AmigaMerlin GlideXP wrapper over our glide3x)",
              "glide_cfg": "5 (4-chip SLI)", "vsync": "FX_GLIDE_SWAPINTERVAL=1",
              "diag": "D3D32=1 D3DBigTex=7 SliAA=0, campaign: LogLevel=2 LogEntries=16384",
              "cpu": "Athlon XP 2400+ at 1503 MHz (BIOS FSB back to 100 - it was 2004 MHz)"},
    "not_run": sorted(NOT_RUN), "covered_by_lan_check": sorted(COVERED),
    "steps": steps,
}
(HERE / "plan.json").write_text(json.dumps(plan, indent=1))
print(len(steps), "steps;", len(rest), "sweep titles:", rest)
