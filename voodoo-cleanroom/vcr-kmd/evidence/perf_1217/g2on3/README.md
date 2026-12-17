# g2on3 on `.124`: our Glide 2 for the V5 6000, first run on the card (2026-12-17)

**Lane: clean-room.** `glide2x_g2on3_79983c9.dll` (78,848 B, md5 `2902ff2532fad724dcc98034139682a8`)
is our own Glide 2 API: a thin layer over our h5 `glide3x.dll`, built from fork branch
`retro3dfx-g2on3` `79983c9`. Plan, tests and gaps: [`../../../../docs/glide2-h5-plan.md`](../../../../docs/glide2-h5-plan.md).
It replaces AmigaMerlin's `glide2x.dll` (`a0d0841a`, 94,208 B, `2.70 1.00.01.0106GXP`), which is
also a translator over our glide3x. **Our layer is now proven on UT99 436 only.** Unreal Gold, Deus
Ex and the rest come next (plan section 4).

## Method

- **Box state:** `.124` at cfg 5 (four chips, no AA), one boot for both arms.
  - system32 `glide3x.dll` = Glide 094 C build `d2c099dc`;
  - system32 `glide2x.dll` = AmigaMerlin's, left in place as the rollback.
- **Order:** AmigaMerlin's translator first, then ours. Ours was staged game-local as
  `C:\Games\UnrealTournament436\System\glide2x.dll`, which shadows system32. It was deleted at
  the end, and the folder listing shows it gone.
- **Proof of which translator ran:** UT's own log, which prints the DLL's version string:
  - AmigaMerlin: `Found Glide: 2.70 1.00.01.0106GXP`;
  - ours: `Found Glide: 2.60.00.0415 g2on3 0.1 (glide3 3.10.00.40404)`.

  The bench's `versions.json` names only the system32 file, so it cannot tell the two arms apart.
- **Speed:** `run_ut99_g2on3.sh` drives `v56k_aa_round.py` with `cells_am.json` and
  `cells_g2on3.json`, using `UTbench.dem` and the GlideDrv renderer at 16 bpp.
- **Pictures:** `run_ut99_pictures.sh` drives `clut_run.py`, a copy of
  `colours_1214/hw/q3_clut_run.py`. For each arm it takes two captures of the menu with
  `vcrctl fbshot --clut`, which records what the monitor receives.

## Speed (UTbench.dem, average fps)

| cell | AmigaMerlin glide2x | g2on3 (ours) | change |
|---|---|---|---|
| 1024x768x16 warm-up | 64.0 | 65.6 | +2.5 % |
| 800x600x16 | 65.3 | 67.2 | +2.9 % |
| 1024x768x16 | 63.8 | 65.4 | +2.5 % |
| 1024x768x16 repeat | 64.0 | 66.0 | +3.1 % |

Ours was faster in every cell, by more than the 0.2 fps the repeats spread. This clears the speed
gate for UT99 at 16 bpp on four chips (plan section 5). The other configurations the gate names
(1 chip, AA) have not run yet.

## Pictures

- **The colour table matches:** both arms load the same gamma ramp into the DAC (`tc_clut_kind`
  `ramp`, identical entries).
- **The frames show the same scene, but not the same instant:** both arms draw the menu's
  flyby with the same textures and colours (`side_by_side_am_left_g2on3_right.png`).
  - The flyby moves, so no two captures show the same instant, and each read spans 11 to 15
    flips. The horizontal bands in the frames come from that, not from either DLL.
  - Colour statistics agree: mean RGB is 34.6/38.2/62.4 for AmigaMerlin's second capture against
    38.3/40.2/65.0 and 32.3/36.1/58.9 for ours. AmigaMerlin's first capture caught a brighter
    moment of the flyby.
- **Not yet done:** a pixel comparison of a still scene, such as a paused demo frame.

## Unreal Gold GlideDrv on g2on3 (`run_ug_g2on3.sh`, 12:55-13:12)

**Setup:** cfg 5, 1024x768x16. Our DLL was staged game-local in `C:\Games\UnrealGold\System`, and the
game ran through the bench's `V56KBENCH.BAT`. `Play Unreal Gold.bat` would not do: it moves a
game-local `glide2x.dll` aside when `FR_GLIDE=1`.

**Result:**
- **It renders.** `ug_g2on3_fbshot.png` (`vcrctl fbshot --clut`, `ramp` colour table, four chips)
  shows DmDeck16 with correct textures, lighting and HUD.
- **The game's log** (`ug_g2on3_Unreal.log`) reads `Found Glide: 2.60.00.0415 g2on3 0.1` and
  `grSstOpen Res=6 Ref=12 Buffers=3`. That build prints the two values swapped: Glide 2's resolution 12 is 1024x768 and refresh 6 is 100 Hz, which matches Deus Ex's `Res=12 Ref=6` below. It shuts down cleanly on WM_CLOSE (`Glide shut down`,
  `appExit`). The desktop came back at 1024x768x32 @ 100 Hz.
- **No fps.** UE1's `-benchmark` never exits here, as with UT 436, so both cells timed out at
  420 s.

**Not yet covered:** the sequence that hung AmigaMerlin's translator. `Play Unreal Gold.bat` opens at
320x200, shuts down, and opens again (retro-3dfx FINDINGS 2026-09-28); this run opened once, at the
ini's resolution. That sequence passed in Wine (`../../../../patches/glide2-g2on3/ue1probe-2026-12-17/`).
On the card it needs the launcher to reach our DLL, which means g2on3 in system32, step 4 of
[`../../../../docs/amigamerlin-removal.md`](../../../../docs/amigamerlin-removal.md).

**Side note:** Glide 2's `GrHwConfiguration` gives `fbRam`/`tmuRam` in MB, and g2on3 reports 58 and
2, as the real Glide 2.56 reports 4 for a Voodoo 2. AmigaMerlin's translator reports bytes
(60817408 / 2097152).

## Deus Ex GlideDrv on g2on3 (`run_dx_g2on3.sh`, 13:14-13:20)

The method was the same, with `fbshot --clut` taken 150 s in.
- **Log** (`dx_g2on3_DeusEx.log`): `Found Glide: 2.60.00.0415 g2on3 0.1` and
  `grSstOpen Res=12 Ref=6` (1024x768 at 100 Hz). WM_CLOSE closed it after 2 s, and the game-local
  DLL is gone.
- **Picture** (`dx_g2on3_fbshot.png`, four chips, `ramp` colour table): the intro's logo scene with
  correct shading and textures. The one dark row across the tower is the read racing a flip
  (29 flips during the read).
- **No fps:** UE1's `-benchmark` does not exit here either.
