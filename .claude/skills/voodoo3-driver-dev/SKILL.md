---
name: voodoo3-driver-dev
description: Build, test, diagnose, fix, and deploy OUR clean-room 3dfx driver stack (MesaFX OpenGL ICD + open Glide, voodoo-cleanroom/) for the Voodoo 3 box .124. Use when the user reports a rendering/perf/stability problem in an OpenGL or Glide game on the Voodoo3, asks to rebuild or update "our driver" / MesaFX / retrogl / glide3x, wants a driver fix verified or deployed on .124, or asks to A/B a driver change. NOT for the Voodoo5/.143 vintage stack (use voodoo5-driver-dev).
---

# Voodoo 3 driver work — the clean-room stack (voodoo-cleanroom, box .124)

You are working on **OUR open-source stack**: the MesaFX OpenGL ICD
(`retro3dfx-gl` fork) + open Glide (`retro3dfx-glide` fork), built in
`voodoo-cleanroom/` in THIS repo. Versions are **0.1.N**, renderer string
`Mesa Glide v0.62 ... [voodoo-cleanroom 0.1.N]`. Read the **Driver Stack Map
in CLAUDE.md first** — there are two 3dfx codebases; a `0.3.x` / `SST_*.c` /
`SWLIBS` bug is the OTHER stack (voodoo5-driver-dev), not this one.

**Target box:** `.124` (192.168.1.124). **The hardware moved:** since 2026-09 it
is a **Voodoo 5 6000** (4x VSA-100, 4-chip SLI) on XP SP3 with Windows on C:,
running the WHOLE clean-room stack: our kernel driver `vcr-kmd`
(`voodoo-cleanroom/vcr-kmd/`, deployed by `vcr-kmd/tools/deploy_box.py`), our
h5 `glide3x.dll` in system32, and our ICD. The "Voodoo3 on D:, vintage display
driver" setup this skill was written for is gone. Ask the box (`HWPROFILE`)
before trusting any hardware line here, and see `docs/v56k-benchmark-plan.md`
for the current state.

## SEE THE VIDEO OUTPUT — verify picture quality by LOOKING at it (REQUIRED)

**User directive, 2026-12-15:** the harness must be able to see the video
output, so that I can check quality visually myself. On `.124` (vcr-kmd) it
can, and **a colour or picture-quality verdict is made from this capture,
never from an engine screenshot**:

```
EXEC C:\vcr\vcrctl.exe fbshot C:\vcr\fb_<label>.bmp --clut    # plain EXEC, during play
DOWNLOAD C:\vcr\fb_<label>.bmp     # -> PNG with Pillow, then Read the PNG and look at it
EXEC C:\vcr\vcrctl.exe clut 0 16   # the colour table itself (bank 0 = entries 0-255)
```

- **What it is.** The frame the video processor SCANS OUT: the desktop, or a
  fullscreen Glide game's overlay; the whole SLI frame through the tile
  aperture, following flips. Every pixel then goes through the CLUT the DAC
  uses, so the PNG holds **the colours the monitor gets**.
- **Prerequisite:** `Diag\ClutRead = 1` at boot. It is set on `.124`; check that
  `vcrctl info` `flags` has `0x2000`. Without it the JSON says
  `"colours":"UNVERIFIED ..."`, and that is no verdict.
- **Read the JSON as well as the picture:**
  - `tc_clut_applied: true`.
  - `tc_clut_kind`:
    - `identity` or `ramp` is fine (a ramp is a gamma curve; id Tech 3's
      overbright ramp has entry 128 = `ffffff`);
    - **`palette` means false colours on screen.**
  - `tc_clut_exact`: true at 24/32 bpp through a point-sampled layer. At 16 bpp
    the picture is approximate (the dither filter), but the kind is still exact.
- **What CANNOT see a colour fault** (all read the frame BEFORE the CLUT):
  - an engine screenshot;
  - ddglide's LFB grabs;
  - the agent's `SCREENSHOT` (GDI);
  - `fbshot` without `--clut`;
  - `fbshot --probe`.

  Quake III's garbled colours were called "fixed" from two of these on
  2026-12-05, and the user kept seeing them until 12-15.
- **The worked example**, a template for any title:
  `voodoo-cleanroom/vcr-kmd/evidence/colours_1214/hw/q3_clut_run.py <label>`.
  - It starts Quake III from its desktop launcher and waits for the menu.
  - During the menu it reads the CLUT (both banks) and `fbshot --clut`.
  - It closes the game with WM_CLOSE (never forced) and saves `run.json`,
    `fbshot.png` and the ring.
  - The three runs under `colours_1214/hw/` (T1 garbled / T2 guard / T3 fixed)
    show what each verdict looks like.
- **Limits:**
  - It is refused while multi-chip AA is live (an LFB read froze the V5 6000).
  - Read during STEADY play: a read during one of Glide's gamma loads (open,
    `vid_restart`, close) can misplace that write.
  - A single dark row can be the read racing a flip; check with the user before
    calling one a fault.
  - A MOVING scene comes out in horizontal bands from different frames: the
    read spans many flips (`flips` in the JSON; Quake II's demo: 66). Judge the
    colours and the detail within a band, or capture a still scene (a menu, a
    pause).
  - `vcrctl` talks through ExtEscape, so run one at a time through plain EXEC
    (never `start`). Not while a Direct3D game holds the display lock (Max
    Payne parks it in the kernel): use `fbshot --probe` there, which is safe
    but reads no colour table.
  - It is vcr-kmd only. On the vintage H5 lane or AmigaMerlin the user's eyes
    are still the colour check.
- **Zoom** with Pillow (`crop` + `resize(..., Image.NEAREST)`) for detail, and
  keep the PNG in the evidence tree, not the scratchpad.

**Lanes (user directive 2026-09-23, replacing the 2026-08-04 hard rule):**
this skill covers the clean-room stack in `voodoo-cleanroom/`. The vintage
`retro-3dfx/` tree is no longer off-limits — it is ours to build, deploy, fix
and optimize too, through the `voodoo5-driver-dev` skill and that repo's own
gates (`predeploy.sh`, target tests, regression test with every fix). Keep the
two lanes labelled apart. See CLAUDE.md → Driver Stack Map.

**Key files/docs (read before deep work):**
- Source: `voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fx*.c`
  (ICD), `voodoo-cleanroom/build/retro3dfx-glide/` (glide2x/glide3x).
- Fix ledger: `voodoo-cleanroom/CHANGELOG.md` (every 0.1.x fix). Debug lore:
  `voodoo-cleanroom/DEBUGGING-NOTES.md`, `RUNNING-GAMES.md`,
  `OPTIMIZATIONS.md`. Cross-repo findings:
  `/home/voidsstr/development/retro-3dfx/FINDINGS.md`.
- Fleetbook: `python3 scripts/retro_fleetbook.py search <keywords>` BEFORE
  diagnosing; `log --host 192.168.1.124 --summary ...` after every change.

## Build

```bash
cd /home/voidsstr/development/retro-agent
bash voodoo-cleanroom/build-stack.sh          # once per session: glide2x/glide3x + GL SDK
bash voodoo-cleanroom/build-mesafx-retail.sh  # -> voodoo-cleanroom/out/opengl32_retail.dll (~2.7MB)
```

- Toolchain: mingw `i686-w64-mingw32-gcc` (gcc-13), `-O2 -ffast-math
  -march=pentium3 -mtune=pentium3 -mfpmath=sse`.
- Version = `voodoo-cleanroom/VERSION` + `.buildnum` → 0.1.N. **Every shipped
  build must carry a NEW 0.1.N** and a CHANGELOG.md entry — verify the version
  is baked in: `strings out/opengl32_retail.dll | grep voodoo-cleanroom`.
- "retail" links the retail AmigaMerlin glide import lib (the deployed
  config); the non-retail path links our retro3dfx-glide.

## Test (gate — before ANY deploy)

```bash
bash tests/run_all.sh    # native + python suite, runs in <1s on this host
```

Non-green = do not deploy. When a fix is hardware-verified, add its
regression test **in the same commit**: a `tests/native/test_<fix>.c`
pure-logic invariant (cite source file:function + fix version, assert BOTH
fixed and old-buggy values) or a `tests/python/test_*.py` case; update
`tests/README.md`'s fix→test table. A fix without a regression test is not
done.

## Deploy to .124 (the game-local shadow rule is CRITICAL)

LoadLibrary checks the **game's directory before system32** — fleet games
carry app-local GL DLLs and will silently keep an old ICD if you only update
system32. Deploy = system32 alias **plus every game-local copy**.

1. Build + test green (above). Use `mcp__retro__retro_upload` to push files;
   `retro_command` for the EXEC steps (host `192.168.1.124`).
2. Inventory copies:
   `EXECW 180 cmd /c dir /s /b C:\opengl32.dll C:\3dfxogl.dll D:\opengl32.dll`
   (Windows is on D:; games may live on either drive).
3. **Kill every GL game first** (`EXEC taskkill /f /im quake3.exe` etc.) — a
   loaded DLL is locked and `copy /Y` silently fails; check each copy output
   for `1 file(s) copied`.
4. Upload once to a staging path (e.g. `C:\RETRO_AGENT\stage\opengl32.dll`),
   keep a `.preNNN` backup of each target on first replacement, then
   `EXEC cmd /c copy /Y` over: system32 alias **`retrogl.dll`** + every
   game-local `opengl32.dll`/`3dfxogl.dll`. **NEVER touch
   `system32\opengl32.dll` or `dllcache\opengl32.dll`** (Microsoft's, WFP).
   Game-local files are never WFP-tracked — no WFP handling needed there.
5. glide3x.dll (when it changed): system32 + game-local copies, same rules.
6. Verify by **renderer string, not file size** (builds are often same-size):
   game GL console must show `[voodoo-cleanroom 0.1.N]` with the NEW N.
   `retro_screenshot` after launching the game, or use the game's console.
7. Log the change in fleetbook. For perf claims, run the **driver-bench**
   skill (it quiesces AI engine/wallpaper/etc. — never bench without that).

Full deploy detail: the **deploy-3dfx-driver** and **driver-install** skills.
Never REBOOT without explicit user approval (fleet rule).

## Diagnose

- **Which ICD is the game actually loading?** — the #1 trap. Renderer string
  first; a "fixed" bug that persists is usually a stale game-local DLL.
- `VIDEODIAG` / `SCREENSHOT` / `PCISCAN` via `mcp__retro__retro_command` for
  machine state; `FX_DUMP_FRONT` env (MesaFX 0.1.35+) dumps the front buffer
  for pixel-level checks; GDI screenshots garble in exclusive fullscreen —
  and NONE of these sees the colour table: on .124 judge colours and picture
  quality from `vcrctl fbshot --clut` ("SEE THE VIDEO OUTPUT" above) —
  prefer windowed test modes.
- A/B: swap `.preNNN` backup vs new build game-locally, same map/timedemo.
- Search fleetbook + CHANGELOG.md + FINDINGS.md before rediscovering a known
  gotcha (swap-interval, LOD bias, gamma/dither, refresh snap-down, cursor
  overlay all have history).

## Fix workflow

1. Reproduce + localize (which layer: ICD `fx*.c`, glide2x/glide3x, or the
   display/D3D HAL). **If it localizes to the display/D3D HAL**, that code is the vintage
   H5 tree in `retro-3dfx/`: fix it there with the `voodoo5-driver-dev`
   workflow (predeploy gate, regression test in the same commit), or build the
   missing piece in `vcr-disp` — whichever fits the problem.
2. Edit the source in `voodoo-cleanroom/build/retro3dfx-gl/` (or
   `retro3dfx-glide/`), rebuild, bump 0.1.N, CHANGELOG entry.
3. `bash tests/run_all.sh` green → deploy (above) → verify on hardware by
   renderer string + the visual/perf symptom.
4. Same commit: regression test + CHANGELOG + (if milestone) CLAUDE.md line.
   Record findings in fleetbook and in `voodoo-cleanroom/DEBUGGING-NOTES.md`
   (our own docs — `retro-3dfx/FINDINGS.md` belongs to the other lane).
5. **Never regress a shipped fix** — the driver-change policy (memory:
   driver-change-policy) requires gated, default-safe behavior for anything
   risky.
