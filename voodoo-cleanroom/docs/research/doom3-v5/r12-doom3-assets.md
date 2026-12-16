# r12 - DOOM 3's assets as they bear on the VSA-100 emulation choices

Key: `r12-doom3-assets` - research only, 2026-12-15. Inputs (all read-only): the staged DOOM 3 1.3
install `/mnt/retro-share/Files/Games-Library/Doom3` (`base/pak000..007.pk4`, `game00..03.pk4`), id's
GPL source (`id-Software/DOOM-3`, commit `a9c49da5afb18201d31e3f0a429a037e56ce2b9a`, the 1.3.1 code base),
our h5 Glide fork (`voodoo-cleanroom/build/retro3dfx-glide`), our MesaFX ICD fork
(`voodoo-cleanroom/build/retro3dfx-gl`, fork head `a82c7e1`, build 0.1.92), and our DOOM 3 run evidence
`vcr-kmd/evidence/perf_1215/doom3/` (v5-hw1214 worktree).

**Notation.** **FACT** = read from a cited source or measured here from the game's own files.
**INFERENCE** = reasoning from facts. Every claim carries a confidence (high / medium / low).
**[M]** = measured for this report from the staged pk4 files with the method in section 10 (scratch
scripts, not committed). Source links into id's code are permalinks at the commit above; `GLIDE:` and
`ICD:` are local paths under `/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/`.

---

## 0. Summary - what the assets say about the emulation choices

| # | Finding | Kind / confidence |
|---|---|---|
| 1 | `timedemo demo1` replays **`maps/game/mc_underground` (Mars City Underground, the "Energy Processing" section)**: 2,148 frames, 68.7 s of game time, camera path 9,940 units, 40 of the map's 58 areas, 578 distinct render models and **233 light defs (225 point, 8 projected)** were visible. | FACT [M], high |
| 2 | **Bump maps are everywhere, cube maps almost nowhere.** Of the 84,257 world/brush triangles demo1 shows, **95.7 % carry a bump stage and 94.5 % a specular stage**; **92 %** use the plain bump + diffuse + specular triple. Cube-map stages cover **1.2 %** (990 glass triangles, 28 sky triangles) plus goggles on the security heads and one console model. | FACT [M], high |
| 3 | **287 distinct normal maps are drawn in demo1, 349 are loaded by the level** (2,799 in the whole game). At the Low preset they are **RXGB DXT5, at most 256x256: 14.9 MB of the level's ~28 MB of material textures** - loaded at level load although our ARB path (no DOT3) never binds them. | FACT [M] + source, high |
| 4 | **World normal maps are "flat with bevels"**: median 2,062 distinct normals per world map, **13.5 % of bumped world triangles use a perfectly flat map** (`64swatch_local`, 1 distinct value) and 46 % use maps that are >=75 % flat. Character/weapon maps are rich (median 15,753 distinct normals). | FACT [M], high |
| 5 | **A 256-entry palette per normal map loses little**: median per-map mean angular error **0.63 deg** (p99 3.6 deg); it beats the RXGB DXT5 the game ships on **247 of 288** maps and is **lossless for 14 % of maps (24 % of bumped world triangles)**. 64 entries: **1.48 deg** (p99 8.1 deg). **One trained 256-entry palette for the whole level: 1.29 deg** (p99 5.0 deg). Shipped RXGB DXT5 for reference: 1.53 deg (p99 10.8 deg). | FACT [M], high |
| 6 | **DOOM 3 already has a 256-colour normal-map path** (`image_useNormalCompression 1` + `GL_EXT_shared_texture_palette`) and **our ICD already exposes that extension - the game logs "...using GL_EXT_shared_texture_palette" on .124**. But id's fixed 16x16 analytic palette is poor: **3.18 deg median, p99 24 deg**, and it cannot represent more than **41.4 deg of tilt along an axis**, so panel bevels are flattened. | FACT (source, log, [M]), high |
| 7 | **Height maps rarely carry the bump**: 185 of 288 demo1 bump programs (64 %) are normal maps only, 96 (33 %) add a detail height map whose own normals tilt a median **1.5 deg** (vs 19.6 deg for the normal map), and only 7 (2.4 %) are pure height maps. Emboss bump mapping from the shipped height maps would miss a median **14.7 deg** of the normal. | FACT [M], high |
| 8 | **Lighting assets are trivially simple**: every normal point light in demo1 uses the **same falloff image** (`makeIntensity(lights/squarelight1a.tga)`, a 64x8 linear tent); 125 of 233 lights use `lights/squarelight1` (128x128 monochrome pyramid); projected lights use `_noFalloff`; no light in the game projects a cube map. | FACT [M] + source, high |
| 9 | **VSA-100/Glide fit**: P8 and DXT1-5/FXT1 are native texture formats; Glide keeps **one 256-entry 8:8:8 palette per chip, broadcast to both TMUs**, and a full palette load is 256 register writes (~1.15 KB of FIFO). Our ICD downloads an RGB palette at full 8:8:8 precision (`GR_TEXTABLE_PALETTE`). | FACT (local source), high |

**What it means (INFERENCE, medium):** the asset statistics favour a **palette-based normal-map
representation** (P8 index texture + 256-entry codebook, the same 1 byte/texel as the RXGB the game already
loads) over emboss bump mapping, and favour **ICD-trained palettes** over id's analytic one. Because world
maps are mostly flat, a cheap per-vertex N.L term carries much of the lighting shape and the bump only has
to add bevels. Cube maps and specular are small asset problems for demo1. The light-vector variation across
a surface, which decides whether a per-draw N.L palette is acceptable, is outside these assets; section 9
gives the geometry numbers that bound it.

---

## 1. What demo1 records

### 1.1 File and format (FACT, high)

- `demos/demo1.demo` is in `pak000.pk4`, 74,967,621 bytes, dated 2004-07-09 [M].
- It has **no `DOOM 3 RDEMO` magic**. The engine then treats a demo as an **uncompressed** legacy file
  ([DemoFile.cpp:108-117](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/framework/DemoFile.cpp#L108-L117)),
  and it carries **no `DS_VERSION` token**, so it is a version-1 render demo
  ([Licensee.h:86-88](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/framework/Licensee.h#L86-L88)).
  It opens with a `DS_SOUND` (2) `SCMD_STATE` sound-world snapshot (bytes 0-291,397) [M].
- **The single `DC_LOADMAP` record is at byte 291,398.** It holds header version 4, `sizeof(renderEntity_t)`
  208, `sizeof(renderLight_t)` 208 and the map name **`maps/game/mc_underground`** [M]. The record layout is
  in [RenderWorld_demo.cpp:100-117](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/RenderWorld_demo.cpp#L100-L117)
  and the command enum in [tr_local.h:70-86](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/tr_local.h#L70-L86).
- I parsed the whole stream from byte 291,398 to EOF with id's record layouts. It ended cleanly at
  `DS_FINISHED` with no unknown token [M]. Command counts: 2,148 `DC_RENDERVIEW`, 2,148 `DC_END_FRAME`,
  2,148 `DC_GUI_MODEL` (one HUD per frame), 30,235 entity updates, 25,943 entity deletes, 5,367 light
  updates, 5,160 light deletes, 19 portal-state changes and 26 crop/capture(`_scratch`)/uncrop triples.
- **2,148 frames**, which is exactly the count the engine printed on .124: `2148 frames rendered in 168.2
  seconds = 12.8 fps`
  (`vcr-kmd/evidence/perf_1215/doom3/v5_cfg5_gfxinfo/d3v5_640/doom3v5-retrogl_640x480_32_cfg5.log:196`).
- Recorded game time runs 536,000 to 604,704 ms. Every step is exactly 32 ms, so the span is 68.7 s.
  The view is always the 640x480 virtual screen at fov 90 x 73.74 [M].
- The camera starts at (892, 688, 204) and ends at (580, -1096, 68), inside the box x 388..1008,
  y -1435..688, z 68..205, after 9,940 units of travel [M].
- The map's `info_location` entities place the start in **"Energy Processing"**
  (`#str_02859`, at (80, 360, 128) and (448, 448, 88)), next to "EP Control Unit" and "EP Aerobic
  Stabilizer" [M]. The HUD in our own screenshot reads "Energy Processing"
  (`vcr-kmd/evidence/perf_1215/doom3/shots/doom3v5_640x480_shot00003.png`).

### 1.2 What the demo shows (FACT [M], high)

A render demo writes an entity or light def **only when it is in a view and not yet archived**
([RenderWorld_demo.cpp:289-321](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/RenderWorld_demo.cpp#L289-L321)).
The defs in the file are therefore exactly the set that was **visible at least once** during demo1. They
cannot give per-frame visibility.

| Item | Count |
|---|---|
| Entity handles | 818 |
| Distinct render models | 578: 40 area models (`_areaN`, out of 58), 421 brush/inline models from the `.proc`, 68 `.lwo`, 18 `.md5mesh`, 9 `.ase`, 21 particle systems (`.prt`), 1 snapshot particle |
| Skins | 24 (zombie jumpsuit, security, labcoat, NPC heads, the flashlight-on view skin, doors, ...) |
| Light handles | 233: 225 point, 8 projected (4 `grate6`, 3 `grate8sqr`, 1 `flashlight5`). One point light is a fog light (`fogs/pitfog_to_black`). 139 are `noShadows`. |
| GUI (HUD) materials | 23 (fonts, crosshair, `guis/assets/hud/*`, `armorvieweffect`, `_scratch`) |
| Animated models (md5) | view shotgun 1,904 tris / 47 joints, security 1,628 / 62, imp 1,346 / 71, labcoat zombie 966, jumpsuit zombie 930, heads 272-452, gibs |

### 1.3 The level around it (FACT [M], high)

`mc_underground.map` holds 2,550 entities and **616 lights (602 normal point, 12 projected, 2 fog)**;
293 of them name no `texture` and so get the game's default `lights/squarelight1`
([Light.cpp:159](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/game/Light.cpp#L159)).
`mc_underground.proc` holds 778 models (58 areas + 720 brush/inline models), **125,706 triangles** and 274
distinct world materials.

---

## 2. The materials demo1 and the level use

### 2.1 Census

The material decls were parsed from all 65 `.mtr` files (6,279 decls), with the keyword semantics of
[Material.cpp](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Material.cpp).
Model materials come from the LWO `SURF` names, ASE `*BITMAP` paths
([Model_ase.cpp:173-190](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Model_ase.cpp#L173-L190))
and md5mesh `shader` lines. Skins are applied and particle `material` keys are included. The level set
also resolves the map's entity classnames through `def/*.def`: model, view/world weapon models and heads.
It is a **lower bound**: it does not include everything a projectile or debris def can spawn.

| Set (FACT [M], high) | Materials | Lit (interaction) | Bump stage | Specular | Cube-map stage | ARB2 program stage | World/brush tris |
|---|---|---|---|---|---|---|---|
| demo1-visible world+brush (`.proc` models) | 230 | 201 | 193 | 191 | 2 | 2 | 84,257 (bump 80,635 = 95.7 %; specular 79,593 = 94.5 %; cube 1,018 = 1.2 %) |
| demo1-visible, all (+ entity models, particles, skins) | 397 | 334 | 324 | 315 | 4 | 4 | - |
| level (whole `.proc` + map and def models + skins) | 504 (498 declared) | ~388 | ~376 | ~366 | 4 | 4 | 125,706 |
| whole game (all decls) | 6,279 | 4,253 | 4,027 | 3,850 | 106 | 42 | - |

**Layer composition in demo1** [M]: 260 materials (77,392 of the 84,257 world triangles, 92 %) are
exactly **bump + diffuse + specular**. 46 more add one ambient/blend stage, and the deepest have 6-8
stages. That matches the "3-8 layers" in the ReinventFX interview (HotHardware PDF, p. 5).

**The world triangles demo1 shows, by material** [M] (the top 12 hold 66 % of the triangles):

| World tris | Material | Bump program |
|---|---|---|
| 10,478 | `textures/base_wall/mcuswatch` | `64swatch_local` - **completely flat** (1 distinct normal) |
| 10,255 / 5,591 / 1,512 | `textures/object/a_tecpipe1red` / `...yel` / `...blkdirty` | `a_tecpipe1blkdirty_local` |
| 4,033 | `textures/base_wall/lfwall1b` | `lfwall1b_local` (11 distinct normals) |
| 3,209 / 1,238 | `textures/object/tecpipebraid2dirt` / `tecpipebraid1` | `addnormals(tecpipebraid1_local, heightmap(tecpipebraid1_bmp, 4))` |
| 3,005 | `textures/object/a_tecpipe2sil` | `addnormals(..._local, heightmap(..._b, 4))` |
| 2,563 | `textures/base_wall/lfwall27b` | `lfwall27b_local` |
| 2,137 | `textures/base_wall/lfwall2dirt` | `lfwall2_local` |
| 1,886 | `textures/base_wall/lfwall14g3` | `lfwall14g2_local` |
| 1,712 | `textures/enpro/enwall8a3` | `enwall8a_local` |
| 1,557 | `textures/base_wall/lfwall13g3` | `lfwall13g_local` |
| 1,170 | `textures/enpro/enwall14` | `addnormals(enwall14_local, heightmap(enwall14_bmp, 3))` |
| 1,123 | `textures/base_trim/yelhaz2` | `heightmap(yelhaz2bmp, 6)` (height only) |
| 990 | `textures/glass/outdoor_glass1` | none - heat-haze program + `cubeMap env/gen2` reflection |

Monster, character and view-model materials in demo1: `models/monsters/imp/imp`, the jumpsuit and labcoat
zombie bodies, zombie and NPC heads (`zhead01-03`, `head03`, `zsechead2` plus `gog`), `dsecurity`,
the view shotgun (`shotgun2`, muzzle flashes), the player arm and hand, gibs. Every one of them has a
bump + diffuse + specular triple, and most bumps are `addnormals(..._local, heightmap(..._h, 3..6))` [M].

---

## 3. How DOOM 3 declares and builds bump maps

### 3.1 Syntax and processing (FACT, high)

- **Declaration.** Either the shorthand `bumpmap <imageprogram>`, which the parser expands into a
  `blend bumpmap` / `map ...` stage
  ([Material.cpp:2029-2038](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Material.cpp#L2029-L2038)),
  or an explicit stage `{ blend bumpmap map <imageprogram> }`. Lit materials with no bump get an implicit
  `_flat` bump stage
  ([Material.cpp:1679-1712](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Material.cpp#L1679-L1712)).
- **The image programs seen** [M]:
  - `X_local` - a plain tangent-space normal map;
  - `heightmap(X, s)`;
  - `addnormals(X_local, heightmap(X_h, s))`, the common character form, with `s` = 1..6.
- **`heightmap(img, s)`** averages R, G and B into a height, takes **two 3-tap forward differences**, scales
  them by s/256 and averages two normals
  ([Image_program.cpp:79-135](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Image_program.cpp#L79-L135)).
- **`addnormals(a, b)`** resamples b to a's size by drop-sampling, rebuilds z for normals shorter than 1,
  adds b's x/y perturbation and renormalises
  ([Image_program.cpp:201-248](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Image_program.cpp#L201-L248)).
- **Stored layout.** For every bump image, unless `image_useNormalCompression` is 1, the engine **moves x
  (red) into alpha and zeroes red**, even for uncompressed TGA uploads ("RXGB" layout,
  [Image_load.cpp:648-655](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Image_load.cpp#L648-L655)).
  id and NVIDIA describe the format as "also known as RxGB compression, and was employed in the computer
  game DOOM III" ([van Waveren & Castano 2008, sec. 3.2](https://developer.download.nvidia.com/whitepapers/2008/real-time-normal-map-dxt-compression.pdf)).
- **Internal format chosen for a bump map**
  ([Image_load.cpp:271-284](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Image_load.cpp#L271-L284)):
  - `GL_COLOR_INDEX8_EXT` when `image_useCompression` is on, `image_useNormalCompression == 1` and the shared
    palette extension exists (the source comment: "should only be set to 1 on nv_10 and nv_20 paths");
  - otherwise DXT5 (RXGB) when compression is available;
  - otherwise `GL_RGBA8`.
- **Precompressed bump `.dds` files are used only when `image_useNormalCompression == 2`**
  ([Image_load.cpp:1347-1350](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Image_load.cpp#L1347-L1350)).
  The file name is derived from the canonical image-program string, with `.tga` stripped
  ([Image_init.cpp:1445](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Image_init.cpp#L1445);
  [Image_program.cpp:347-366](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Image_program.cpp#L347-L366)).
- **The shipped `.dds` files** [M]: `pak001.pk4` holds 8,113 of them. **All 287 demo1 normal maps (and all
  349 in the level) have an `RXGB` DXT5 version.** It agrees with my engine-exact rebuild to 2.45-3.98 deg
  mean, which is DXT5 error. A vertically flipped rebuild misses by 9-29 deg, which validates both the port
  and the orientation.

### 3.2 How many bump maps have a height map usable for emboss (FACT [M], high)

| Set | Bump programs | normal map only | `addnormals(normal, heightmap)` | `heightmap` only |
|---|---|---|---|---|
| demo1 (all visible materials) | 288 programs / 287 images | 185 (64 %) | 96 (33 %) | 7 (2.4 %) |
| demo1 world triangles (bumped) | 80,635 | 62,955 (78 %) | 16,606 (21 %) | 1,170 (1.5 %) |
| whole game (bump stages per material) | 4,027 materials | 2,301 (57 %) | 1,420 (35 %) | 335 (8.3 %) |

**What the height map contributes in the 96 `addnormals` maps** [M], measured on the engine-built maps:

| Quantity | Median |
|---|---|
| Mean tilt of the final normals | 17.0 deg |
| Mean tilt of the `_local` normal map alone | 19.6 deg |
| Mean tilt of the height-map normals alone | **1.5 deg** |
| Angle the height map adds to the normal map | 5.5 deg (p90 16.8) |
| Angle **lost if only the height map were embossed** | **14.7 deg** (p90 25.9) |

In 96 % of these maps the height map is the smaller, fine-detail term. The one big exception is the
braided pipe (`tecpipebraid1`), where the height map carries 27.9 deg of tilt against the normal map's 4.7.

**INFERENCE (high):** emboss from shipped height maps is faithful for about 3 % of maps. For the rest it
draws only the detail layer. A full-strength emboss would need height fields reconstructed offline from the
normal maps (an integration step), and that cannot recover the creases a normal map encodes.

### 3.3 Resolutions and formats (FACT [M], high)

| demo1 normal-map images | Count |
|---|---|
| Source TGA bit depth | 146 at 24-bit, 119 at 32-bit (the alpha is discarded by the R-to-A swap) |
| Full-resolution sizes | 256x256 x78, 128x128 x38, 128x256 x26, 128x64 x24, **512x512 x22**, 64x64 x17, 64x256 x13, 256x128 x12, 64x128 x8, 32x256 x6, 256x64 x5, 512x256 x5, one 512x1024 (player arm) |
| Height maps (97 files) | mostly 256x256 (33) and 512x512 (15), 24-bit grey |

The 512-wide maps are almost all characters, monsters and the view weapon. World textures are 32..256
texels on a side.

### 3.4 `image_downSizeBump` at Low (FACT, high)

The **Low preset** (`com_machineSpec 0`, the one our runs use, per
`vcr-kmd/evidence/perf_1215/doom3/README.md:16`) sets
`image_downSize 1`, `image_downSizeBump 1`, **`image_downSizeBumpLimit 256`**,
`image_downSizeSpecular 1` with limit **64**, `image_useCompression 1`, `image_usePrecompressedTextures 1`,
**`image_useNormalCompression 2`** and `image_ignoreHighQuality 1`
([Common.cpp:1471-1491](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/framework/Common.cpp#L1471-L1491)).
Medium also uses RXGB without a bump cap; High and Ultra set `image_useNormalCompression 0`
([Common.cpp:1411-1470](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/framework/Common.cpp#L1411-L1470)).

On .124 (255 MB RAM) the `< 512 MB` branch also applies: `image_downSizeLimit 256`, `com_purgeAll 1`,
`r_forceLoadImages 1`
([Common.cpp:1503-1516](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/framework/Common.cpp#L1503-L1516)).
On the ARB path `GetCardCaps` reports `oldCard`
([RenderSystem_init.cpp:2320-2323](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/RenderSystem_init.cpp#L2320-L2323)),
which turns off game decals, projectile lights and muzzle flashes
([Common.cpp:1517-1531](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/framework/Common.cpp#L1517-L1531)).
A render demo replays the recorded lights, so the 7 `muzzleflash` lights are drawn anyway
(INFERENCE, medium).

**How the cap is applied.** `GetDownsize` halves both axes until both are within the limit
([Image_load.cpp:428-468](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Image_load.cpp#L428-L468)).
For precompressed `.dds` files the upload **skips the mip levels above the limit**
([Image_load.cpp:1529-1548](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Image_load.cpp#L1529-L1548)).

**Effect on demo1** [M]: 32 of 288 maps shrink (22 at 512x512 to 256x256; the 512x1024 arm goes to
128x256 because both axes are halved). Normal-map texels drop from 14.95 M to 9.45 M (63 %).

---

## 4. How many normal maps a level loads, and what they cost

Every image referenced while the level loads is uploaded in `EndLevelLoad`
([Image_init.cpp:2038-2085](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Image_init.cpp#L2038-L2085)).
On the ARB path a bump image is bound **only inside the DOT3 + cube-map branch**
([draw_arb.cpp:154-196](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/draw_arb.cpp#L154-L196)).
With 2 TMUs that is the two-texture `RB_ARB_DrawInteraction`
([draw_arb.cpp:438-456](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/draw_arb.cpp#L438-L456)).
So **on our ICD today the normal maps are loaded and never sampled** (FACT from source, high).

**Distinct normal-map images** (canonical image-program strings, i.e. the engine's image-cache keys) [M]:
287 drawn in demo1; **349 for the level** (from 311 normal-map files and 113 height-map files); 2,799 in
the whole game.

**Texture memory at Low**, from the `.dds` headers, the Low caps (bump 256, diffuse 256, specular 64) and
mip chains [M]:

| Level `mc_underground` | Programs | Low texels incl. mips | Bytes as shipped (DXT) |
|---|---|---|---|
| Normal maps (RXGB DXT5, 8 bpp) | 350 | 15.6 M | **14.9 MB** |
| Diffuse (DXT1 301 / DXT3 97) | 398 | 17.9 M | 10.5 MB |
| Specular (DXT1, capped 64x64) | 357 | 1.4 M | 0.67 MB |
| Other stages | 122 | 3.2 M | 1.9 MB |
| **Total material textures** | | | **~28.0 MB** (demo1-visible set: 22.8 MB) |

**The same 15.6 M normal-map texels in other formats** [M arithmetic]:

| Format | Size |
|---|---|
| P8 + palette | **14.9 MB** (1 byte/texel, same as RXGB) |
| FXT1 / DXT1-class (4 bpp) | 7.4 MB |
| RGB565 | 29.7 MB |
| ARGB8888 | 59.5 MB |
| Full resolution (no Low cap): RXGB / ARGB8888 | 25.0 MB / 100.0 MB |

**Per-texture codebooks.** 349 x 256 entries x 4 bytes (Glide palette words) = **~357 KB of host memory**.
The card holds only one palette per chip at a time (section 8), so the cost is in palette loads, not
storage.

**INFERENCE (high):** on 64 MB per chip, 28 MB of material textures fits. An uncompressed ARGB8888
normal-map path (59.5 MB) would not. A P8 representation is free in memory relative to what the game
already loads.

---

## 5. Specular maps (the ARB path ignores them)

- **FACT (source, high):** `RB_ARB_DrawInteraction` never binds a specular image. Its passes are falloff to
  alpha, an optional DOT3 bump into alpha, then diffuse x light projection x destination alpha
  ([draw_arb.cpp:80-260](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/draw_arb.cpp#L80-L260)).
- **FACT [M], high:** in demo1, **315 of 334 lit materials (94.5 % of world triangles)** have a specular map.
- **FACT, high:** at Low specular maps are `GL_COMPRESSED_RGB_S3TC_DXT1` capped at 64x64
  ([Image_load.cpp:290-296](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Image_load.cpp#L290-L296);
  Common.cpp above), which is **0.67 MB for the whole level** [M].
- **INFERENCE (high):** specular is not limited by assets or memory. Adding it costs an extra pass per
  interaction (fill) and per-vertex half-vector math on the CPU.

---

## 6. Cube maps - which materials, where, and how big

**In demo1** (FACT [M], high):

| Material | Stage | Where in demo1 | Cube size |
|---|---|---|---|
| `textures/glass/outdoor_glass1` | `cubeMap env/gen2`, `texgen reflect`, blended by destination alpha; also a heat-haze `program` stage (ARB2 only) | windows (`func_static_52955` 432 tris, `52920`/`52921` 192 each, ...): **990 visible world tris** | 6 x 64x64 |
| `textures/skies/commoutside` | `cameraCubeMap env/cloudy`, `texgen skybox`, add | `_area38`, **28 tris** | 6 x 512x512 |
| `models/characters/male_npc/security/gog` | `cubeMap env/bland`, `texgen reflect`, add | goggles on `shelmet.md5mesh` (security NPC heads) | 6 x 256x256 |
| `textures/sfx/chiglass1blue` | `cubeMap env/gen1`, `texgen reflect`, add | `mfscompcell.lwo` console | 6 x 64x64 |

- No `.dds` versions of these cube faces were found [M].
- Two more demo1 materials, `textures/sfx/vp1` (and its `ghost`/`particle2` variants), are **heat-haze
  program stages, skipped outside ARB2**
  ([draw_common.cpp:789](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/draw_common.cpp#L789)).
- Without cube-map support `GenerateCubeImage` returns early
  ([Image_load.cpp:889](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Image_load.cpp#L889)),
  so these stages draw nothing on .124 today. The README records this
  (`vcr-kmd/evidence/perf_1215/doom3/README.md:43-44`).

**Game-wide** (FACT [M], high): 106 materials have a cube stage.

| Texgen | Materials |
|---|---|
| `reflect` | 88 (`env/bland` 30, `env/gen2` 15, `env/gen1` 5, `env/reactor` 5, ...) |
| `wobbleSky` | 9 (the Mars and Hell skies) |
| `skybox` | 6 |
| `normal` (ambient lights) | 3 |

No light material in `lights/*` uses a cube-map projection [M].

**The engine's own cube map.** The ARB bump pass needs a 32x32-per-face normalisation cube map,
`_normalCubeMap`, generated in code
([Image_init.cpp:589, 648-654, 1966](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Image_init.cpp#L648-L654)).
It is not an asset, but any DOT3 emulation must stand in for it.

---

## 7. Lights - types, shaders, falloff images

**FACT (source, high).** A point light's attenuation is the projection image (light-space XY) times the
falloff image (light-space Z). A light whose material has no `lightFalloffImage` takes the default:
`lights/defaultPointLight` = `makeIntensity(lights/squarelight1a.tga)` for point lights, `_noFalloff` for
projected lights
([tr_lightrun.cpp:350-380](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/tr_lightrun.cpp#L350-L380)).
The ARB path draws the falloff with object-plane texgen S into destination alpha, then
diffuse x projection with S/T/Q texgen
([draw_arb.cpp:98-135, 203-260](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/draw_arb.cpp#L98-L135)).

**The 233 light defs visible in demo1** (FACT [M], high):

| Lights | Type | Projection image | Falloff |
|---|---|---|---|
| 125 | point | `lights/squarelight1` (128x128, monochrome pyramid "square" tent) | default `makeIntensity(squarelight1a)` |
| 22 / 22 | point | `biground1` / `blamplight_cv` (128x128) | default |
| 9, 8, 7, 7, 7, 6, 4 | point | `squareishlight`, `round`, `spot01`, `muzzleflash` (`lights/round`), `impflash`, `triangle1` (64x64), `grate7` | default |
| 2, 2, 1, 1, 1 | point | `roundfire` (64x64), `duolight02grey`, `grate5`, `squarelight`, `rotate3` | default |
| 4 + 3 | projected | `grate6`, `grate8sqr` (128x128) | `_noFalloff` |
| 1 | projected | `lights/flashlight5` (256x256; an **implicit** material, no decl) | `_noFalloff` |
| 1 | point, fog | `fogs/pitfog_to_black` (`_fog`) | `lights/xfalloff` (64x8) |

- **All 224 normal point lights share one falloff image**: `squarelight1a` is 64x8, every row equal, a
  symmetric linear tent 0..255..0 [M].
- 19 distinct projection images in all; none is precompressed except `squarelight1`.
- Point-light box half-extent (`lightRadius`, largest axis): min 24, **median 96**, max 350 units.
- 139 of 233 lights are `noShadows`, 2 `noSpecular`.
- 28 handles moved or changed (muzzle flashes, imp fireball lights, rotating `grate6`, the flashlight).
- **Whole map:** 601 of 616 lights use the `squarelight1a` falloff, 12 use `_noFalloff`, 2 (fog) use
  `xfalloff`, 1 uses `roundfire`. 22 distinct projection images [M].

**INFERENCE (medium):** light attenuation is no asset problem. Two monochrome textures per light fit the
VSA-100's two TMUs in one pass, as the ARB path already draws them.

---

## 8. What the VSA-100 / Glide / MesaFX stack gives a palette representation

- **Formats (FACT, high).** The h5 `textureMode` formats include `SST_P8` and `SST_P8_ARGB6666` (8-bit
  palette), `SST_AP88`, and, with `SST_COMPRESSED_TEXTURES`, **FXT1 and DXT1-5**
  (`GLIDE: retro3dfx-glide/glide3x/h5/incsrc/h3defs.h:268-292`). The glide3 extension header defines
  `GR_TEXFMT_ARGB_CMP_DXT1..5` (`.../glide3/src/g3ext.h:159-168`).
  - Independent confirmation that the VSA-100 implemented both FXT1 and DXTC:
    [Wikipedia, Voodoo 5](https://en.wikipedia.org/wiki/Voodoo_5), and a period review claiming all five DXTC
    modes ([3dfxzone V5 6000 review](https://3dfxzone.it/dir/articles/3dfx/3dfx_voodoo5_6000_first_review/))
    - medium.
  - Our ICD maps `MESA_FORMAT_RGBA_DXT5` to `GR_TEXFMT_ARGB_CMP_DXT5`, so precompressed RXGB reaches the card
    unconverted (`ICD: retro3dfx-gl/src/mesa/drivers/glide/fxddtex.c:1217-1218`).
- **One palette per chip (FACT, high).** `_grTexDownloadPaletteExt` writes to chip field `0x06` (both TMUs):
  "we will only support one global texture palette no matter how many TMUs". Per-TMU palettes exist only
  under the compile option `GLIDE_POINTCAST_PALETTE`, and that comment warns it "will not work on future
  hardware" (`GLIDE: .../glide3/src/gtexdl.c:404-457`).
  - Each entry is one register write `0x80000000 | index | 24-bit RGB` (`gtexdl.c:476, 494, 513`).
  - So a full 256-entry load is 256 data words in 8-word groups: **1,024 B of payload, ~1.15 KB of FIFO
    with packet headers** (INFERENCE from the group layout, medium).
- **MesaFX palette path (FACT, high).**
  - `GL_EXT_paletted_texture` and `GL_EXT_shared_texture_palette` are enabled (`ICD: fxdd.c:1939-1940`).
  - `MESA_FORMAT_CI8` goes to `GR_TEXFMT_P_8` (`fxddtex.c:1197`).
  - A **`GL_RGB` palette is loaded as `GR_TEXTABLE_PALETTE` (8:8:8)**; only RGBA, alpha and intensity
    palettes use the 6:6:6:6 table (`fxddtex.c:587-604, 562-585`).
  - Per-texture and global palettes are both handled (`fxddtex.c:610-647`).
- **DOOM 3 detects it (FACT, high).** On .124 the 1.3 log shows
  `X..GL_ARB_texture_cube_map not found`, `X..GL_ARB_texture_env_dot3 not found`,
  `...using GL_EXT_texture_compression_s3tc` and **`...using GL_EXT_shared_texture_palette`**
  (`vcr-kmd/evidence/perf_1215/doom3/v5_cfg5_gfxinfo/d3v5_640/doom3v5-retrogl_640x480_32_cfg5.log:71,72,76,80`).
  - The engine sets `glConfig.sharedTexturePaletteAvailable` from that extension
    ([RenderSystem_init.cpp:400-404](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/RenderSystem_init.cpp#L400-L404)).
  - With `image_useNormalCompression 1` it uploads normal maps as `GL_COLOR_INDEX8_EXT` and loads one shared
    256-entry RGB palette with `glColorTableEXT(GL_SHARED_TEXTURE_PALETTE_EXT, ...)`
    ([Image_load.cpp:113-175](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Image_load.cpp#L113-L175);
    [Image_init.cpp:1300-1394](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Image_init.cpp#L1300-L1394)).
  - This combination has not been run on our ICD (open question).

---

## 9. Geometry numbers that bound any per-draw or per-vertex light-vector scheme

These come from the assets, not from a rendering measurement (FACT [M], high):

- **Visible world/brush triangles** (84,257): longest edge p25 8.9, **median 18.6**, p75 64.6, p90 136,
  p99 376 units.
- **Bumped triangles, weighted by area:** half of the bumped surface area lies in triangles whose longest
  edge exceeds **181 units**.
- **Point-light box half-extent:** median **96 units** (section 7).

**INFERENCE (medium):** for much of the bumped area a light's tangent-space direction turns by tens of
degrees across one triangle. A single light vector per draw, which is what a per-draw N.L palette
assumes, would be badly wrong on large wall triangles. It is reasonable for small or distant ones. DOOM 3
itself supplies per-vertex tangent-space light vectors and renormalises them per pixel with
`_normalCubeMap`, and per-vertex interpolation alone shortens long vectors mid-triangle. Others' research
should measure this on the real interactions.

---

## 10. The palette-quantisation experiment

### 10.1 Method [M]

- **Maps built exactly as the engine builds them.** I ported `R_HeightmapToNormalMap`, `R_AddNormalMaps`,
  `R_Dropsample` and `R_MipMap` (section 3.1 citations) and loaded the TGAs as top-down RGBA, the engine's
  layout. The rebuild matches the shipped RXGB `.dds` to DXT5 error, while a flipped variant misses by 9-29
  deg (section 3.1).
- **Size.** Every map was measured at the **Low-preset size**: halved while larger than 256, as
  `GetDownsize` + `R_MipMap` do. That is 9.45 M texels over 288 bump programs (287 distinct images; one
  program string differs only in `.tga`).
- **Error metrics.**
  - Angular error between the normalised source texel and the normalised quantised texel. It is taken over
    "valid" texels only (stored length >= 0.5) because masked decal regions hold near-zero vectors; those
    are 2.66 % of texels.
  - Statistics are pixel-weighted per map: mean, p99, max.
  - A shading error |max(0,N.L) - max(0,Nq.L)| in 8-bit levels, computed on the **stored, unnormalised**
    vectors (what a DOT3 combiner would see) and averaged over 64 light directions spread over the upper
    hemisphere.
- **Quantisers compared.**
  1. **id's fixed palette.** Ported from `SetNormalPalette` and `UploadCompressedNormalMap`: a separable
     16x16 grid in x/y with z derived, index 255 = the null normal
     ([Image_init.cpp:1300-1394](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Image_init.cpp#L1300-L1394);
     [Image_load.cpp:113-175](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Image_load.cpp#L113-L175)).
  2. **Per-texture spherical k-means.** 256 and 64 entries, k-means++ initialisation, up to 40 Lloyd
     iterations on the distinct normals weighted by count. One entry is reserved for the null normal when
     a map has one, as id does. Entries are stored at 8 bits per channel; a 6-bit variant models the
     `P8_ARGB6666` table.
  3. **One shared level-wide 256-entry k-means palette.** Trained on all 288 maps, each weighted equally.
  4. **The shipped RXGB DXT5.** Decoded from the `.dds` at the mip matching the Low size.

### 10.2 id's analytic palette, characterised (FACT [M], high)

- `compressedToOriginal` = 43, 72, 90, 103, 112, 119, 123, 126, 129, 132, 136, 143, 152, 165, 183, 212.
  The levels are dense near flat and sparse at the edges.
- Entry tilts run 0.6..69.3 deg, so **there is no exactly flat entry**: a perfectly flat map shows 0.64 deg
  of error.
- **|x| and |y| are at most 0.661, so tilt along an axis is capped at 41.4 deg.** Steeper texels, which
  are the bevels of world panels (4 % of `lfwall27b`), clamp to 41 deg. This is the source of its
  24-40 deg p99 errors.

### 10.3 Results over all 288 demo1 normal maps at Low size (FACT [M], high)

| Quantiser | per-map mean error: median / p75 / p90 / max | per-map p99: median / p90 | texel-weighted mean | world-tri-weighted mean | shading error (8-bit levels): median / p90 |
|---|---|---|---|---|---|
| id fixed 16x16 palette (`image_useNormalCompression 1`) | 3.18 / 4.63 / 5.94 / 17.2 deg | 24.1 / 39.9 deg | 3.61 deg | 2.45 deg | 6.2 / 11.3 |
| **per-texture k-means 256 (8-bit entries)** | **0.63 / 1.45 / 1.93 / 3.05 deg** | **3.58 / 5.77 deg** | 1.03 deg | 0.23 deg | **2.6 / 5.2** |
| per-texture k-means 256 (6-bit entries, `P8_ARGB6666`) | 1.31 / 1.72 / 2.06 / 3.12 deg | 3.77 / 5.89 deg | 1.52 deg | 0.93 deg | - |
| per-texture k-means 64 | 1.48 / 3.03 / 3.99 / 6.02 deg | 8.12 / 11.8 deg | 2.20 deg | 0.66 deg | 4.0 / 7.8 |
| **one shared, trained 256 palette for the level** | **1.29 / - / 2.56 / 4.00 deg** | **4.96 deg** (median) | - | - | - |
| shipped RXGB DXT5 (the game's Low/Medium path) | 1.53 / 2.22 / 3.07 / 5.61 deg | 10.8 / 18.1 deg | 1.67 deg | - | 3.7 / 6.9 |

**More results** [M]:

- Per-texture k-means 256 beats the shipped DXT5 on mean angular error for **247 of 288** maps. id's
  palette beats it on 10.
- **World maps vs model maps:**

  | | Maps | Median distinct normals | k-means 256 | RXGB DXT5 | id palette |
  |---|---|---|---|---|---|
  | World | 194 | 2,062 | 0.31 deg | 1.62 deg | 3.19 deg |
  | Models | 94 | 15,753 | 1.56 deg | 1.42 deg | 3.12 deg |

- **Distinct normals per map** (Low size): min 1, p10 143, p25 753, median 3,849, p75 13,207, p90 28,127,
  max 58,116.
- **Lossless palettes:** 14.2 % of maps have at most 255 valid distinct normals plus the null, so a
  256-entry palette is exact. Those maps carry **24.0 % of bumped world triangles**. 64 entries are exact
  for 6.2 % of maps (19.6 % of triangles).
- **Flatness:** texel-weighted, 29.3 % of valid texels are within 2 deg of flat and 12.6 % tilt more than
  45 deg. 2 maps (13.5 % of bumped world triangles) are >= 95 % flat; 33 maps (46.0 %) are >= 75 % flat;
  97 maps (65.1 %) are >= 50 % flat.
- **Worst cases** for k-means 256: skeleton (3.05 deg), brain gib, imp (2.59), teeth, pork gibs - organic
  maps with 35-48 K distinct normals. The worst for id's palette are alpha-masked decals (drop hoses,
  wires: 15-17 deg) and the security goggles.

### 10.4 Typical maps (FACT [M], high; Low size; mean / p99 in degrees)

| Map | World tris | Full -> Low | Distinct normals | Flat <2 deg | id palette | k-means 256 | k-means 64 | RXGB DXT5 |
|---|---|---|---|---|---|---|---|---|
| pipes (red/yel/blk) | 17,358 | 128x256 | 422 | 81 % | 1.37 / 17.8 | 0.03 / 0.3 | 0.18 / 3.4 | 0.55 / 8.5 |
| mcuswatch walls | 10,892 | 64x64 | 1 | 100 % | 0.64 / 0.6 | 0 / 0 | 0 / 0 | 0 / 0 |
| braided pipe (addnormals) | 4,847 | 64x256 | 386 | 2 % | 3.55 / 8.3 | 0.11 / 1.0 | 1.12 / 6.4 | 3.98 / 15.8 |
| lfwall1b | 4,033 | 128x64 | 11 | 91 % | 0.78 / 3.7 | 0 / 0 | 0 / 0 | 0.12 / 0.9 |
| tecpipe2sil (addnormals) | 3,005 | 128x256 | 1,100 | 74 % | 1.77 / 31.1 | 0.07 / 1.3 | 0.25 / 3.3 | 0.54 / 6.6 |
| lfwall27b | 2,563 | 128x128 | 409 | 73 % | 2.30 / 39.1 | 0.04 / 0.5 | 0.36 / 2.4 | 1.15 / 9.5 |
| lfwall2dirt | 2,137 | 128x256 | 905 | 30 % | 3.45 / 28.8 | 0.09 / 1.4 | 0.37 / 5.1 | 1.03 / 7.6 |
| enwall8a | 1,712 | 128x256 | 2,922 | 30 % | 3.71 / 19.6 | 0.29 / 2.8 | 0.86 / 6.7 | 2.00 / 10.7 |
| enwall14 (addnormals) | 1,170 | 256x256 | 13,881 | 28 % | 3.87 / 26.4 | 1.07 / 4.8 | 2.18 / 9.1 | 1.93 / 11.3 |
| yelhaz2 (height only) | 1,123 | 128x128 | 1,098 | 30 % | 0.91 / 4.5 | 0.35 / 2.6 | 1.08 / 6.2 | 1.08 / 8.5 |
| imp | model | 512 -> 256 | 47,817 | 7 % | 5.07 / 39.3 | 2.59 / 7.0 | 5.14 / 14.0 | 3.12 / 14.4 |
| jumpsuit zombie | model | 512 -> 256 | 29,711 | 7 % | 2.40 / 16.6 | 1.74 / 5.8 | 3.52 / 11.2 | 1.86 / 9.5 |
| zombie head zhead02 | model | 256x256 | 13,822 | 16 % | 1.58 / 8.9 | 1.18 / 4.7 | 2.30 / 9.1 | 0.84 / 5.7 |
| view shotgun | model | 512 -> 256 | 25,040 | 24 % | 3.09 / 36.6 | 1.49 / 6.3 | 3.01 / 13.2 | 1.69 / 11.4 |
| player arm | model | 512x1024 -> 128x256 | 8,864 | 37 % | 1.07 / 5.3 | 0.70 / 3.3 | 1.50 / 6.4 | 1.04 / 5.1 |

### 10.5 Interpretation

- **INFERENCE (high).** For world surfaces a 256-entry palette per map is near-lossless and clearly
  better than the RXGB DXT5 a real Low/Medium DX8 card samples. For characters it is equal to DXT5 on the
  mean and better in the tail.
- **INFERENCE (high).** 64 entries still match DXT5 on world maps. On characters they lose about twice as
  much (mean 3-5 deg, p99 11-14 deg).
- **INFERENCE (medium).** A single trained level palette is the hardware-friendliest choice: one resident
  palette, no reload per texture. It still has a better p99 than DXT5. id's analytic palette is the worst
  of all options because of its 41 deg axis clamp.

---

## 11. Techniques - costs, quality, fit (INFERENCE unless marked)

CPU costs assume a 2.0 GHz Athlon XP with 3DNow!/SSE1, roughly 1-2 G multiply-adds per second in practice.
The texel counts and asset facts are [M]; the cycle counts are estimates (medium).

| Technique | CPU cost | GPU cost | Quality vs a DX8 card | Fits VSA-100 + Glide 3 + MesaFX |
|---|---|---|---|---|
| **A. Per-texture P8 normal maps (k-means 256), per-draw N.L palette** | k-means offline (on the host, cached): **20-80 s on the Athlon for the 2.56 M distinct normals in demo1's 288 maps**, seconds on the dev host. Per draw: 256 dot products + clamp + pack, about 1.5-3 K cycles (~1 us) | 1 B/texel (14.9 MB/level at Low, the same as RXGB). One palette load (~1.15 KB FIFO) per draw. One TMU | Quantisation 0.63 deg median (beats RXGB on 86 % of maps). A constant L per draw adds an error these assets cannot measure (section 9) | P8 + palette native; per-texture palettes supported; one palette per chip shared by both TMUs |
| **B. One trained level/game-wide palette** | Train once offline. At load: a 64 K-entry (x-byte, y-byte) lookup table (~16.8 M dot products, about 25-50 ms), then ~3-5 cycles/texel (~50 ms for 15.6 M texels). Plus a DXT5 decode if the source is RXGB (~20-40 cycles/texel, ~0.3-0.6 s) | As A, but a palette load is needed only when the light term changes, not per texture | 1.29 deg median, p99 ~5 deg | Native. The ICD can recognise normal maps by RXGB layout (red always 0) or by their first use in a DOT3 combine |
| **C. DOOM 3's own 256-colour normal maps (`image_useNormalCompression 1`)** | Engine at load: TGA decode + image programs + palette mapping, because `.dds` is not used in this mode. Estimated +1-2 s per level (low) | P8 1 B/texel; one shared palette | **3.18 deg median, p99 24 deg; bevels clamped to 41 deg** | Works with no ICD detection: the extension is already exposed and detected. Best as a prototype |
| **D. 64-entry codebooks, four per palette** (index offsets baked into P8) | Offline k-means ~4x cheaper than A | One palette load serves 4 textures | 1.48 deg median, p99 8 deg | Native (P8); needs the ICD to pack textures in fours |
| **E. Emboss from height maps** | Per vertex per light: a tangent-space light offset (DOOM already computes the per-vertex tangent-space L), about 10-20 cycles. Offline height reconstruction for 64 % of maps | One pass with two TMUs (height and shifted height, subtract in the combiner) or two passes. 1 B/texel I8 height maps | Only 7 of 287 maps have a full height map. With shipped heights it misses a median 14.7 deg; reconstructed heights lose creases. Visibly below DX8 (first-order, light-direction sensitive) | Native ops; the SIGGRAPH 99 OpenGL notes describe the method ([Blythe et al.](https://ii.uni.wroc.pl/~anl/cgfiles/Sig99AdvOpenGLnotes/node141.html)) |
| **F. Flat-map shortcut: per-vertex N.L** | Per vertex per light: normalise L and take one dot, about 20-30 cycles | No extra pass: modulate the iterated colour in the existing diffuse pass | Exact cosine for the 13.5 % of bumped triangles with flat maps, and most of the shape for the 46 % that are >= 75 % flat; per-vertex interpolation suffers on large triangles (section 9) | Native (iterated RGB x texture) |
| **G. Reclaim normal-map memory while bump is not drawn** (e.g. a small `image_downSizeBumpLimit`) | None | Frees up to ~14 MB per chip | None today: the ARB path without DOT3 never binds bump images | Config-only; verify on the box |
| **H. Cube maps converted to 2D at load** (sphere / dual-paraboloid map, or six faces for the sky) | Load: resample the 4 demo1 cubes (6x64^2 x2, 6x256^2, 6x512^2 sky, capped to 256 at Low). Per vertex: reflection vector to 2D, about 15-25 cycles; Mesa already computes reflection texgen and exposes `GL_NV_texgen_reflection` (log line 161) | One 2D texture per stage; 1.2 % of world triangles | Sphere-map distortion at grazing angles; acceptable for small glass panes and goggles | Native 2D; ICD work only |
| **I. Keep RXGB DXT5 native (status quo)** | None | DXT5 decoded by the TMU, 1 B/texel | The reference: 1.53 deg median, p99 10.8 deg | Native, but no DOT3 in the combiner, so it cannot produce N.L by itself |
| **J. Specular pass** | Per vertex per light: a half vector, about 20-40 cycles | +1 pass per lit interaction; 64x64 DXT1 maps, 0.67 MB/level | DX8 cards on the NV10/NV20/R200/ARB2 paths draw specular; the ARB path never does | Native blending; cost is fill |

---

## 12. Recommendations (INFERENCE, medium)

1. **Choose a palette (P8) normal-map representation for any bump emulation**, built by the ICD from the
   game's RXGB data:
   - prefer **per-texture k-means-256 codebooks precomputed on the host** and shipped as a cache (keyed by
     the canonical image-program string, the way DOOM keys `dds/`);
   - or one **trained level-wide palette** if palette loads must be minimised;
   - do not rely on id's `image_useNormalCompression 1` palette except to prototype the plumbing.
2. **Exploit flat maps.** Skip the bump term where a map is flat (2 maps, 13.5 % of bumped world
   triangles) and test a per-vertex N.L term for the "mostly flat" maps (46 %) before spending per-pixel
   effort.
3. **Until bump is emulated**, try reclaiming the 14.9 MB/level of unused normal maps
   (`image_downSizeBumpLimit`), and measure whether it changes texture thrash on 4-chip SLI.
4. **Treat cube maps as a load-time conversion problem.** In demo1 they are four small cube images on
   1.2 % of world triangles plus the goggles and one console.
5. **Specular is asset-cheap** (64x64 DXT1 at Low). Its cost is one pass per interaction; decide it on the
   fill budget.

---

## 13. Open questions

- Is `GLIDE_POINTCAST_PALETTE` (a separate palette per TMU) functional on the VSA-100? The source comment
  suggests later hardware has one global palette. Test on silicon (low confidence either way).
- What is the measured cost of a palette load on 4-chip SLI (FIFO bytes, stalls), and does our ICD reload
  per-texture palettes on every bind?
- How many interactions (surface x light pairs) does a demo1 frame have, and how large is the
  constant-L-per-draw error on the real ones? Section 9 only bounds it from triangle and light sizes.
- Does `image_useNormalCompression 1` run end to end on our ICD (`COLOR_INDEX8` plus a shared GL_RGB
  palette, with mipmaps)? Untested.
- Does the DOOM 3 1.3 binary's `Com_ExecMachineSpec_f` match the GPL 1.3.1 source exactly? Likely; not
  checked against the binary.
- The level material set is a lower bound (projectile and debris defs not followed). GUI textures are not
  counted.

---

## 14. Reproduction notes

These scripts ran in the session scratchpad (`.../scratchpad/research/r12-doom3-assets/scripts/`). They
are not committed and the scratchpad is temporary, so the essentials are recorded here.

- **Demo parse.** Start at the `DC_LOADMAP` offset; the stream before it is a sound-world savegame. Each
  record is `int ds`: `0` = finished, `1` = render, `2` = sound, `3` = version.
  - Render commands follow `ProcessDemoCommand`, `ReadRenderEntity`, `ReadRenderLight`,
    `idGuiModel::ReadFromDemo` and `idRenderModelStatic::ReadFromDemoFile`. Bools are 1 byte; vectors and
    matrices are floats; MAX_ENTITY/GLOBAL_SHADER_PARMS = 12; MAX_RENDERENTITY_GUI = 3; a v1 demo has no
    `timeGroup` or `xrayIndex`.
  - Hash strings are `-1, len, chars` on first use and an index afterwards.
  - Sound commands 1-8 have fixed layouts (`snd_world.cpp` `ProcessDemoCommand`); only `SCMD_STATE` (0) is
    unparseable, and it appears only at the start.
- **Material parse.** Tokenise; strip `//` and `/* */` comments; skip `table` decls; treat `bumpmap`,
  `diffusemap` and `specularmap` shorthands as stages; parse image programs with parenthesis nesting.
- **DDS names.** Rebuild the image program as `R_ParseImageProgram_r` does (punctuation appended without a
  space, other tokens with a leading space), remove `.tga`, then apply `ImageProgramStringToCompressedFileName`:
  the first 4 of `/` `\` `(` become `/` and later ones a space; `<>:|".` become `_`; a space right after
  `/` is dropped; `)` and `,` are dropped.
- **id palette** (from `SetNormalPalette`): for i in 0..7, f = (i+1)/8.5, y = 1 - sqrt(1-f^2),
  c2o[7-i] = 127 - (int)(y*127+0.5), c2o[8+i] = 128 + (int)(y*127+0.5).
  - Entry (i*16+j) = (128 + floor(127 v0 + 0.5), 128 + floor(127 v1), 128 + floor(127 v2)), where
    v0 = (c2o[i]-127.5)/128, v1 = (c2o[j]-127.5)/128, v2 = sqrt(max(0, 1-v0^2-v1^2)); entry 255 = (128,128,128).
  - Texel index = (o2c[x]<<4) | o2c[y], with 255 changed to 254, except (128,128,128), which maps to 255.

---

## Sources

- id Software, DOOM 3 GPL source, commit a9c49da5afb18201d31e3f0a429a037e56ce2b9a: <https://github.com/id-Software/DOOM-3/tree/a9c49da5afb18201d31e3f0a429a037e56ce2b9a> (file and line links inline above).
- DOOM 3 1.3 assets: `/mnt/retro-share/Files/Games-Library/Doom3/base/*.pk4` (read-only; measured, section 10).
- J.M.P. van Waveren and I. Castano, "Real-Time Normal Map DXT Compression", id Software / NVIDIA, 2008, sec. 3.2: <https://developer.download.nvidia.com/whitepapers/2008/real-time-normal-map-dxt-compression.pdf>
- D. Blythe et al., SIGGRAPH 99 Advanced OpenGL course notes, bump mapping by embossing: <https://ii.uni.wroc.pl/~anl/cgfiles/Sig99AdvOpenGLnotes/node141.html>
- Voodoo 5 (texture-compression support): <https://en.wikipedia.org/wiki/Voodoo_5>; 3dfxzone, Voodoo5 6000 first review: <https://3dfxzone.it/dir/articles/3dfx/3dfx_voodoo5_6000_first_review/>
- Our h5 Glide: `voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/incsrc/h3defs.h:268-292`, `.../glide3/src/gtexdl.c:404-516`, `.../glide3/src/g3ext.h:159-168`.
- Our MesaFX ICD: `voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxddtex.c:562-647, 1137-1143, 1163-1179, 1197, 1217`; `fxdd.c:1939-1940, 1981`.
- Our DOOM 3 evidence: `.claude/worktrees/v5-hw1214/voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3/README.md` and `v5_cfg5_gfxinfo/d3v5_640/doom3v5-retrogl_640x480_32_cfg5.log`.
- ReinventFX interview (HotHardware, 2026-11-25), user's saved PDF `~/Desktop/3dfx Voodoo Graphics Reinvented 26 Years Later With AI And Doom 3.pdf`, pp. 5-6 (D3-4-V5: "the textures have been combined into a single layer containing all the details of what used to be 3-8 layers"; "this cut makes the game one third as heavy").
