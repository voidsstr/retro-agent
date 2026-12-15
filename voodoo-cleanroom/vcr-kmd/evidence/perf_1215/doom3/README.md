# DOOM 3 on the Voodoo 5 6000 - the baseline to measure against (2026-12-15)

Why: ReinventFX (HotHardware, 2026-11-25) measures its Voodoo work in DOOM 3 ("a measurable 1.3 fps
gain in Doom3" from a new Glide3 DLL; a Voodoo-optimised remake, D3-4-V5, is planned for January 2027).
This is where OUR stack stands in the industry-standard DOOM 3 benchmark, run the same way every time.

## The benchmark

- **`timedemo demo1 usecache`** - DOOM 3's own demo, played once untimed ("Precaching...") and then
  timed: the run the 2004-05 reviews (HardOCP and others) reported. The engine prints
  `N frames rendered in S seconds = F fps`.
- **DOOM 3 1.3** (id's official patch; its `DOOM3.exe` has no SafeDisc), copied from the staged library
  `Games-Library/Doom3` onto `.124` at `C:\Games\Doom3` - the benchmark subset only (exe, `base\`, `pb\`),
  every file's size verified (`copy_doom3.py`). NOT a GAMESYNC: the capability gate refuses Doom 3 on
  this box, and `.124` is frozen for the V5 campaign.
- **Low spec** (`com_machineSpec 0` + `execMachineSpec`, the game's own preset - 255 MB RAM, 64 MB per
  chip), `r_mode -1` at the cell's size, fullscreen, vsync off for the run, 32-bit colour (8-bit
  stencil for the shadow volumes). `base\config.spec` is written before each run so the first-run
  machine-spec detection cannot set r_mode 3 before the renderer starts.
- **Our whole stack:** vcr-kmd kernel pair, our h5 Glide (`glide3x` 0fa2da0a, system32), our MesaFX ICD
  as the **system** ICD (`retroicd.dll`): id Tech 4 sets its pixel format through GDI -> opengl32 ->
  the registered ICD whatever `r_glDriver` names, so a game-local ICD by name cannot work. 4 chips, no
  AA (cfg 5). `+gfxInfo` before the timedemo puts the GL strings, mode and pixel format in the log, and
  the bench refuses a row whose GL_VERSION names another build or whose mode is not the cell's.
- Run: `scripts/benchmarks/v56k_aa_round.py --cfg 5 --no-reboot --cells-file <cells> ...` with titles
  `doom3:retrogl` (stock exe) and `doom3v5:retrogl` (below); `run_doom3*.sh` here are the exact runs.

## Results

| exe | 640x480 | 800x600 | 1024x768 | round |
|---|---|---|---|---|
| `DOOM3.exe` 1.3, stock | **does not start** | - | - | `baseline_cfg5` |
| `DOOM3_V5.exe` (2-byte start-check bypass) | **12.7 fps** | **12.4** | **10.7** | `v5_cfg5` (ICD 0.1.91) |

- **The stock game refuses on any VSA-100 ICD that is honest about the chip.** `R_CheckPortableExtensions`
  requires GL_ARB_multitexture, GL_ARB_texture_env_combine, GL_ARB_texture_cube_map and
  GL_ARB_texture_env_dot3; the VSA-100 has no cube maps and no DOT3. The log:
  `X..GL_ARB_texture_cube_map not found`, `X..GL_ARB_texture_env_dot3 not found`, then
  `ERROR: The current video card / driver combination does not support the necessary features.`
- **`DOOM3_V5.exe`** = the stock exe with two bytes changed at file offset 0xaac51 (`38 1d` -> `eb 35`):
  the cube-map compare becomes a jump to the "all present" label, so multitexture and combine stay
  required and cube maps/DOT3 do not. DOOM 3's ARB back end then draws WITHOUT bump mapping on its own
  (`RB_ARB_DrawInteraction` skips its DOT3 pass unless both extensions exist; the ARB path has no
  specular at all), and material stages that use cube maps (skies, reflections) bind nothing. The
  patched exe is made on the box from the box's own stock exe (`scripts/benchmarks/doom3_v5patch.py`,
  which refuses anything but the stock bytes) - id's binary is never committed.
- **CPU-bound:** 12.7 -> 12.4 -> 10.7 fps from 640x480 to 1024x768. Pixel format: color 32, Z 24,
  stencil 8. Every vertex of every pass is transformed (and its texgen computed) on the CPU by Mesa,
  and DOOM 3 builds its shadow volumes and skins its models on the CPU without vertex programs.
- The 640x480 cell of `v5_cfg5` ran before `+gfxInfo` was added and is recorded `driver-mismatch`
  (fps valid, the build unproven); `v5_cfg5_gfxinfo` repeats it attributed, with a profiled cell.

## Not comparable with ReinventFX

Their DOOM 3 is a remake built for the card (D3-4-V5) on a far newer multi-core CPU; ours is id's 1.3
with the start check bypassed, on an Athlon XP 2400+. The table above is OUR baseline for OUR work.
