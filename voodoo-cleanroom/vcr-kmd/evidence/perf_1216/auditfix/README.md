# ICD 0.1.94 auditfix - the 0.1.93 audit's "auditfix" group fixed (NOT yet on hardware)

Clean-room lane. Fork `retro3dfx-gl` branch `retro3dfx-093-fixes2` on fork master `26d6ee5`
(0.1.93 r10). What changed and why: `voodoo-cleanroom/CHANGELOG.md`, entry "0.1.94 auditfix".
Findings: `docs/research/doom3-v5/audit-0.1.93.md` (and the workflow's `wf2/audit_auditfix.json`).

| file | what |
|---|---|
| `opengl32_retail_v0.1.94_auditfix.dll` | the build to test: md5 `5f79101d103f159347ab595caecd87bb`, 2,834,569 bytes, stamped 0.1.94; imports and exports identical to 0.1.93 r10 (`def82204`), no SSE2 instruction |
| `auditfix_probe.exe` | `tools/auditfix_probe.c` built by `tools/auditfix_wine.sh` (md5 `86c28980132b266df260723735d4d51d`) - the GL program for item 4 below |
| `wine_5f79101d/` | the off-box run of this DLL and of r10 under Wine (`results.txt`, each run's probe output, event log and `C:\retrogl.log`) |

## Off-box (done on the dev host, no hardware)

- `tests/native/test_icd_doom3.c` 22/22 (the six new decisions with their 0.1.93 values; 12 mutations
  of them all killed).
- `tests/python/test_icd_auditfix_walk_real.py`: `fxs2Begin` / `fxs2ProgramForPrim` /
  `fxMultipass_TwoSide` / `fxSetupCull` / `fxSetupZBias` / `fxRasterPrimitive` / `fxRenderPrimitive`
  extracted verbatim and RUN through Mesa's render loop: lines/points +1 in every split, triangles
  unchanged, the bias on triangles only. The same harness over 0.1.93 r10 reads the audit's numbers
  (+0, -1, bias -600 on lines and points).
- `tests/python/test_icd_stencil_popattrib_real.py`: the fork's own `attrib.c`, `stencil.c`,
  `enable.c`, `imports.c` compiled natively; 0.1.93 r10 fails 6 of 8 checks (the back face holds the
  front's saved values), and the fixed pop with 0.1.93's stencil hooks leaves the card on the old
  front state.
- `tests/python/test_icd_doom3_source.py`: the call sites; every new check fails on 0.1.93 r10.
- **The BUILT DLL under Wine** (`wine_5f79101d/`, `bash voodoo-cleanroom/tools/auditfix_wine.sh
  <this dll> <outdir> <r10 dll>`): `tools/auditfix_probe.c` sets the audit's states through the ICD
  over an event-recording fake glide3x (`tools/glide3evt_gen.py`: a Voodoo5 with no hardware, logging
  the bias, stencil op and write mask of every draw and every combine call). This build: triangles
  drawn with the bias -600 and lines/points with none (S1); in a two-sided split lines and points +1
  each with culling off and under `glCullFace(GL_FRONT)`, triangles as before (S2/S3); the stencil pop
  restores both faces, the active face and the enable, the enable group too (S4, GL queries);
  SUBTRACT with a ONE_MINUS Arg1 programs `(1-A)+(1-B)` inverted, ADD_SIGNED of two ONE_MINUS operands
  scaled goes to software and is counted (S5); the DOT3 gate drops REPLACE and RGB-writing states and
  counts a grey primary colour (S6); a 16-bit context Glide reports at 32 bpp takes no chip bias, says
  so and counts it, and the 16-bit control takes it (S7); `caps:` one line of 38 markers;
  `FX_LOD_BIAS=0` reported as not winning. **The 0.1.93 r10 DLL (`def82204`) fails every one of those
  defect checks**: lines/points biased -600, lines +0 / -1 each, the back face holding the front's
  saved state, `(X, -B)` for the SUBTRACT, the ADD_SIGNED drawn on the card, the DOT3 states drawn,
  31 caps markers, "FX_LOD_BIAS is set and wins", the promoted context biased -600 (`results.txt`).

## On `.124` (the lead runs it; nothing here has been on hardware)

One clean boot, 32-bit desktop, this DLL as the system ICD (`retroicd.dll`), `C:\retrogl.log` kept.

1. **DOOM 3 must not change** (`timedemo demo1 usecache`, 640x480, `image_useNormalCompression 1`,
   bump ON; then the default normal maps): fps within noise of r10's 11.6 / 12.4, the same picture.
   In `C:\retrogl.log`: the `doom3 totals` line must read `0 dropped (a unit-0 env, colour mask or
   lighting ...)`, `0 with a primary colour that is not white`, `0 point/line run(s)`, `0 left to the
   per-triangle path`; the DOT3/palette/two-sided counts in r10's range. No `combine totals` line.
2. **The log lines.** `caps:` is ONE line ending `RETROGL_DEFAULT:RETROGL_TNL_COMPACT=1` (38
   markers, 1,263 characters). With `FX_LOD_BIAS=0` and `RETROGL_AA_LOD_BIAS=auto` under an AA config
   (`SSTH3_SLI_AA_CONFIGURATION=7`): `aa lod bias: ... renders 4 sample(s): forced at every texture
   setup (FX_LOD_BIAS is set but reads 0, the same as unset: it does not win)`; with
   `FX_LOD_BIAS=-1.0`: `a non-zero FX_LOD_BIAS is set and wins`. (Log only; nothing renders
   differently from r10 here.)
3. **Any OpenGL game** (Quake III `demo four`, 1024x768x32): fps and picture as r10 - the changes are
   per-state and Quake III sets none of them except, possibly, a constant polygon offset on its
   decals (`glPolygonOffset(-1,-2)` has a slope term: not the bias, unchanged).
4. **The fixes themselves** need a GL program that sets the states (no fleet title sends them; the
   audit's scenarios): `RETROGL_EMULATE=all`, 32-bit, stencil cleared to 0x80, two-sided stencil
   front `(KEEP,KEEP,INCR_WRAP)` / back `(KEEP,KEEP,DECR_WRAP)`, func ALWAYS, colour and depth writes
   off: `GL_LINES` and `GL_POINTS` must read 0x81 with culling off and with `glCullFace(GL_FRONT)`
   (r10: 0x80 and 0x7F); a constant offset `(0, -600)` on `GL_LINES` 300 depth steps behind a quad at
   16-bit depth must leave them hidden (r10: shown through). Optional - the decisions and the walk are
   proven off-box above. `auditfix_probe.exe` (md5 `86c28980132b266df260723735d4d51d`, built from
   `tools/auditfix_probe.c`, imports KERNEL32/USER32/msvcrt only, no SSE2) does S2-S4 on a real board:
   `set RETROGL_EMULATE=all` then `auditfix_probe.exe C:\WINDOWS\system32\retroicd.dll` at the
   console; it reads the stencil back after S2/S3 and queries S4's GL state, printing `CHECK ok|FAIL`
   lines (with no event recorder present it reads back instead of marking). **That on-target mode has
   never run** - Wine only exercised the recorder mode; treat a FAIL there as a probe question first.

Risks: the changes are per-state; a game that never reaches one renders as r10. The one path every
game takes anew is `fxSetupZBias` at a raster-primitive change (one compare, no Glide call while the
level is 0), and the stencil hooks raise `FX_NEW_STENCIL` on every call while two-sided stencil is
advertised (DOOM 3 only by default; its calls already changed the state nearly every time).
