# Removing AmigaMerlin from the clean-room stack

**Lane: clean-room.** User directive, 2026-12-17: *"no dependencies on amegamerlin in the clean room
driver stack"*. Every piece must be built from our source and tested, and must be at least as fast
and draw the same picture as today.

**Sources we may use:**
- open source first: 3dfx's GPL Glide release and MIT Mesa;
- the vintage `retro-3dfx` tree where it is better, labelled as such in `FORKS.md`.

**Status, 2026-12-17:**

| step | state |
|---|---|
| 1. Inventory | **done on `.124`**, table below |
| 2. Our own Glide import library for the ICD | **landed** (`glide-implib/`, `tests/python/test_icd_glide_implib.py`). The ICD's import list is identical to 0.1.97's. The old `libglide3x_retail.dll.a` came from 3dfx's GPL h3 `.def`, not from AmigaMerlin |
| 3. Our own Glide 2 for the V5 (`g2on3`) | **built and tested** ([`glide2-h5-plan.md`](glide2-h5-plan.md)). On `.124`, UT99 436 runs 2.5-3.1 % faster than AmigaMerlin's translator, with the same colour table and the same scene in the pictures (`vcr-kmd/evidence/perf_1217/g2on3/`). Unreal Gold, Deus Ex and the rest are next |
| 4. Remove AmigaMerlin's files from `.124` | **not started.** One class of file per clean `safe-reboot.py` boot, after an activation check |
| 5. Picture and speed gates | applied per step (below) |
| 6. Docs | the clean-room README section 1 now lists what remains; the main README, `FORKS.md` and the stack figure come at the end |

## 1. Inventory: what AmigaMerlin still provides on `.124` (read 2026-12-17)

Source: the agent's `DIRLIST` of `system32`, `system32\drivers` and `C:\vcr`, plus the registry. The
AmigaMerlin 3.1 files all carry the date 2003-04-02 05:25.

| file | what it is | still used? |
|---|---|---|
| `system32\glide2x.dll` (94,208 B, `a0d0841a`, `2.70 1.00.01.0106GXP`) | AmigaMerlin's Glide 2 → Glide 3 translator | **replaced 2026-12-18**: system32 `glide2x.dll` is now g2on3 `2902ff25`, and AmigaMerlin's is kept as `glide2x_am31.dll` for rollback. UT 436, Unreal Gold (including its re-open), Deus Ex and Carmageddon 2 were run from their own launchers (`vcr-kmd/evidence/perf_1218/g2on3_sys32/`). Delete the rollback copy once the remaining Glide 2 titles have run |
| `system32\3dfxSpl3.dll` (1,105,408 B) | the 3dfx splash/shameless plug plugin | **yes**: our h5 Glide calls `LoadLibrary("3dfxspl3.dll")` in `gsst.c` unless `FX_GLIDE_NO_PLUGIN=1`. Remove by making "no plugin" the default, or by writing our own splash. Splash on or off is a user-visible choice |
| `system32\3dfxSpl2.dll` (1,105,408 B) | the same plugin for Glide 2 | through AmigaMerlin's glide2x only. g2on3 does not load it (to be confirmed with Process Explorer-style module lists) |
| `system32\3dfxOGL.dll` (2,646,009 B) | AmigaMerlin's OpenGL ICD | **no**: `OpenGLDrivers\3dfx\DLL` = `retroicd.dll` (ours). Only the vendor-ICD benchmark rows load it |
| `system32\glide3x_am31.dll` (344,064 B) | AmigaMerlin's Glide 3, kept for A/B rows | no, except deliberate vendor-stack rows |
| `system32\3dfxvs.dll` + `drivers\3dfxvsm.sys` | AmigaMerlin's display driver and miniport | **no**: `vcrmp`/`vcrdd` drive the card. The `3dfxvs` service key still exists (Start=3), but there is no `3dfxvsm` service key |
| the 3dfx Control Panel icon | AmigaMerlin's `Driver Setup.exe` art | yes (panel); **operator's call** |

**Game-local 3dfx files in `C:\Games` (2026-12-17, `dir /s`).** None of them is AmigaMerlin's.
They are 3dfx's own files that the games shipped, staged with each title, and the clean-room stack
does not load them:
- the 3dfx MiniGLs `3dfxgl.dll` / `OPENGL32.DLL` (Half-Life, Counter-Strike, Quake 1, Hexen II,
  Quake II, SiN, MOHAA). FINDINGS records that these fail on VSA-100 before `grSstWinOpen`;
- splash plugins in `Carmageddon2` (`3DfxSpl.dll`, `3DfxSpl2.dll`, `3DfxSpl3.dll`) and in
  `UnrealGold\System\3DfxSpl2.dll`;
- Turok 2's `Video_3DFx.dll`, and the Unreal-engine `GlideDrv.dll` renderers. Those are the
  games' own code.

The `retrogl.dll` copies in Quake II, Quake III and RtCW are our ICD, staged by the bench.

**Still to check:**
- per-title module lists (which DLLs each benchmarked game really loads). The trap: the bench's
  `versions.json` names only the system32 files;
- the AmigaMerlin 3.1-R11 package hashes, against the files listed here.

## 2-3. Code (landed or in test)

See the status table. Each piece has native tests, a Wine smoke test where it applies, and an
on-box A/B.

## 4. Removing the files

- **Before anything is removed,** keep a rollback copy on the share:
  `Utility\Drivers\AmigaMerlin-3.1-R11-xp-x86\`, unless the package is already there.
- **Order of removal:**
  1. `glide2x.dll`, once g2on3 passes every Glide 2 title;
  2. `3dfxSpl3.dll` / `3dfxSpl2.dll`, once our Glide no longer loads them;
  3. `3dfxOGL.dll`, `glide3x_am31.dll`, `3dfxvs.dll`, `3dfxvsm.sys` and the `3dfxvs` service key.
     The rows that compare against the vendor stack need these, so they move to the share with
     the benchmark tooling pointed there.
- **Each removal:**
  - gets its own `safe-reboot.py` boot, after an activation check;
  - is followed by checking that no game loads an AmigaMerlin DLL.
- **Rule:** 3dfx drivers are never changed automatically. These are hand-driven, explicit steps
  (CLAUDE.md, "3dfx DRIVERS ARE NEVER CHANGED AUTOMATICALLY").

## 5. Gates (both must pass before a step lands)

- **Picture:** `vcrctl fbshot --clut` captures of each title against today's stack, with the frames
  themselves read, not only a diff. On a moving scene, compare the colour table and the colour
  statistics, then a still frame.
- **Speed:** a same-boot A/B against today's stack with the `v56k` harness, at 16 and 32 bit, with
  AA off and at 2x/4x/8x. The new stack must be at parity or better. Each row is labelled with the
  stack and build that produced it.
- **Every fix needs** a regression test, a `tests/README` row and a FINDINGS entry.

## Open questions for the operator

- If vintage H5 code is ever taken, should `FORKS.md` label it "derived from leaked 3dfx source"?
  None has been taken so far: g2on3 and the import library are our own code over the GPL tree.
- The panel's logo is AmigaMerlin's art: replace it with our own?
- The Glide splash: keep a splash (ours), or default to none?
