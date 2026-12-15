# Forced FXT1 (ICD 0.1.92 `RETROGL_TEXCOMPRESS=force`) on the V5 6000 - measured (2026-12-15)

ReinventFX (HotHardware 2026-11-25) lists "FXT1 now forceable"; our ICD 0.1.92 (fork `retro3dfx-092`
a82c7e1, DLL e51a87e9) adds it: with `force`, a plain RGB/RGBA 2D texture level is stored as FXT1 too
(as an S3TC request already is), until the game updates the texture in place within 64 frames.
Unset / `1` / `game` is 0.1.91 exactly. One clean boot, 4 chips no AA, the same DLL in every cell
(`force_noaa_cfg5/`, `run_force_noaa.sh`):

| cell | game's default | `force` | gain |
|---|---|---|---|
| Quake II 1024x768x32 | 174.3 / 174.2 | **190.6** | +9.4 % |
| Quake II 1024x768, real 16-bit (`RETROGL_COLOR16=1`) | 219.5 | 225.1 | +2.6 % |
| Quake II 1600x1200x32 | 88.5 | **104.5** | +18.1 % |
| Quake III 1024x768x32, game asks uncompressed | 121.6 | **134.8** | +10.9 % |
| Quake III 1024x768x32, game asks S3TC (`r_ext_compressed_textures 1`) | 133.2 | - | force is +1.2 % above even this |
| Quake III 1600x1200x32, game asks uncompressed | 54.3 | **70.9** | +30.6 % |

- Even without AA the card's TEXTURE bandwidth is a limit at high resolution: 4-bit FXT1 texels against
  16/32-bit ones. Force also beats Quake III's own S3TC request because it reaches what the game never
  asks to compress (lightmaps).
- **Image cost** (`shots_game/` vs `shots_force/`, the engines' own screenshots): Quake II's demo-end
  frame (deterministic) 35.4 dB PSNR at 1024x768 (34.3 at 640x480), 0.19 % of pixels moved by more
  than 24 levels; Quake III 32.0 dB, 1.43 % (its map frame is not deterministic, so part of that is
  timing). By eye (`q2_1024_centre_game_vs_force.png`, `q3_1024_centre_game_vs_force.png`): texture
  detail kept, slightly softer; lightmaps a little blotchier (purplish patches and a blockier shadow on
  Quake III's floor, light banding on curved metal); noisy textures shift hue in places; HUD and pickup
  art intact. The classic texture-compression trade of the period.
- **Under AA the gain grows** - each AA level is its own clean boot with `SliAA` armed for that round
  only and disarmed (read back) at its end (`force_cfg6_2x/`, `force_cfg7_4x/`, `run_force_aa.sh`):

  | 1024x768, 4 chips | 2x: default -> force | 4x: default -> force |
  |---|---|---|
  | Quake II 32-bit | 89.8 -> **107.1** (+19.3 %) | 51.5 -> **63.9** (+24.1 %) |
  | Quake II real 16-bit (`RETROGL_COLOR16=1`) | 124.6 -> **140.8** (+13.0 %) | 76.9 -> **92.5** (+20.3 %) |
  | Quake III, game asks uncompressed | 61.7 -> **81.3** (+31.8 %) | 32.9 -> **44.3** (+34.7 %) |
  | Quake III, game asks S3TC (no force) | 77.3 | 41.8 |

  With the real 16-bit buffer (0.1.90) and force together, Quake II at 4x AA goes from 51.5 fps (its
  default 32-bit, uncompressed) to 92.5.
- Opt-in, as built: the box default stays "compressed when the game asks" (the user's decision). The
  3dfx Control Panel cannot offer `force` yet - it checks the installed ICD per setting NAME, and a
  0.1.91 ICD would report a `force` choice as applied while ignoring it - so a per-choice ICD marker
  (panel 2.3.0) comes first.
