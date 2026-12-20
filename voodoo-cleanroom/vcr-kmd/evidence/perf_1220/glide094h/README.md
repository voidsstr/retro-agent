# h5 Glide 094h: the deployed 0.94g + TLSFAST + ENV-ONCE (clean-room lane, 2026-12-20)

**A built candidate, not run on the board yet.** It joins the two Glide changes that each won their
own A/B on `.124` against the deployed 0.94g C build `d2c099dc`:

| change | what | measured alone |
|---|---|---|
| TLSFAST ([`../tlsfast/`](../tlsfast/README.md)) | `GR_DCL_GC` reads the GC from the TEB on NT instead of calling `TlsGetValue` on every entry point | Quake III 1024x768x16 +0.8 %, RtCW about +1 % |
| ENV-ONCE ([`../envonce/`](../envonce/README.md)) | the SLI read toggles read `FX_GLIDE_A0_READ_ABORT` once, not on every LFB read lock | Serious Sam TSE 1024x768x32 +4.9 % |

Source and build: [`BUILT_FROM`](BUILT_FROM). The fork branch is `retro3dfx-094h` (`e184014`, pushed).
The two changes touch different files, so the merges were clean. Builds: C `f2214f62` and asm
`b8c2f406`, neither committed ([`MD5SUMS`](MD5SUMS)). `objdump` shows both changes in the C build.
It has 377 `%fs:` loads to `d2c099dc`'s 2 (TLSFAST). Its SLI read toggles reach `_hwcGetenv` only
behind the not-read-yet branch (ENV-ONCE).

## Before it can ship

1. **The gate on the board** (not run: `.124` was shut down to cool, at the user's request).
   - One clean cfg 5 boot through `v56k_aa_round.py`, 094h staged game-local against `d2c099dc`,
     alternating, several runs an arm.
   - The titles on our h5 Glide: Quake III, RtCW, Serious Sam TSE, DOOM 3 and Quake II.
   - Also the UE1 Glide titles through our Glide 2 translator, and System Shock 2 through ddglide.
   - Then cfg 6-8 (2x/4x/8x AA) once each. TLSFAST touches every entry point, and ENV-ONCE the SLI
     read toggles that multi-chip AA's LFB path also calls.
2. **The H1 regression guard rejects every TLSFAST build.**
   `tests/python/test_h5_glide_fixes.py::test_built_dll_has_no_raw_teb_tls_reads` allows at most two
   `mov %fs:(%eax),%eax` in `out/glide3x_h5.dll`, which is how it catches the 2026-09 H1 bug (raw
   TEB reads, 365 of them). TLSFAST's reads are gated by `h5tls_fast_ok`, and there are 282 of that
   form. Found 2026-12-20, when this build sat in `out/` and the full suite failed. The guard must
   learn to tell a gated read from H1's before 094h becomes the built artifact. It must keep failing
   an ungated read; TLSFAST's own `test_h5_glide_tlsfast.py` pins the gate's logic.
3. **The decision to make it system32's Glide is the user's.** Rollback is `d2c099dc`, kept in
   `../../perf_1216/glide094/`.

TRILIST (branch `retro3dfx-094g-trilist` `4fcb241`) is not in 094h. Part 2 of its gate, System
Shock 2 through ddglide among others, has not run ([`../trilist/`](../trilist/README.md)).
