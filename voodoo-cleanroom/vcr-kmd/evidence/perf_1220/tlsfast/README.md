# h5 Glide TLSFAST on the Voodoo 5 6000 (.124), 2026-12-20

**Clean-room lane.** Candidate h5 Glide `glide3x_h5_tlsfast_c_926b4a46.dll` (C triangle-setup build,
md5 `926b4a46`), and its asm twin `glide3x_h5_tlsfast_x86_8ab14016.dll` (`8ab14016`, built, not yet
run). Both come from fork `voidsstr/retro3dfx-glide` branch `retro3dfx-094g-tlsfast` `a4b432b`, which
sits on the deployed 094g `cc72588`. **Neither DLL is committed here.** Reference: the deployed 094g C
build `glide3x_h5_094g_c_d2c099dc.dll` (`perf_1216/glide094/`, also not committed).

## What it changes

Every Glide entry point starts with `GR_DCL_GC`, which looks up the current context in thread-local
storage. In the mingw build `getThreadValueFast()` (fxglide.h) was `TlsGetValue(_GlideRoot.tlsIndex)`.
That is a call through kernel32's import table on every API entry, and twice per triangle on the C
triangle path: `grDrawTriangle`, then `internal_trisetup`. In RtCW at 1024x768x16 it was 74 of 2,156
profile samples, 3.4 % of the frame (`perf_1219/cull/prof_c16_ref.report.txt`, kernel32 3.6 %).

On Windows NT, `TlsGetValue` for an index below 64 returns `TEB->TlsSlots[index]` at TEB + 0xE10. FS
holds the TEB's base, so the same value is one load: `fs:[_GlideRoot.tlsOffset]`. That is the address
3dfx's asm triangle setup (xdrawtri.asm, xdraw3.asm) has always read. `initThreadStorage()` decides
once, after `TlsAlloc`, whether the C code may use it (`h5tlsfast.h` `h5tls_fast_ok`). It may only
when all three hold:

- `FX_GLIDE_TLSFAST` is not `0`;
- the OS is not Windows 9x;
- the index is below 64.

`freeThreadStorage()` turns the read off before `TlsFree`. Anything else reads through `TlsGetValue`,
including every lookup before `initThreadStorage()`. That keeps out the fault the h3 port recorded in
this function's comment, where a high index was read at TEB + tlsOffset. The read is
`__asm__ __volatile__` with a `"memory"` clobber, so the compiler orders it as it ordered the
`TlsGetValue` call: never across a `setThreadValue`.

## Checked off the box

- **Tests.**
  - `tests/native/test_h5_tlsfast.c` (6) runs the decision against a model of the 32-bit NT TEB.
    Where the decision allows the read, the TEB load returns what `TlsGetValue` returns, for every
    slot and for two threads. For every index from 64 up, the same load reads other TEB fields, never
    the stored value (index 64 is `TlsLinks.Flink`).
  - `tests/python/test_h5_glide_tlsfast.py` (5): the change is additive (deleting the marked lines
    gives `cc72588` back), the TEB read is in the gcc branch only, and the decision is made after
    `tlsOffset` and cleared before `TlsFree`.
  - Five mutations of the header each fail the native test: `<=` for `<`, dropping the 9x test,
    0xE14 for 0xE10, ignoring the switch, and always on.
- **The build reproduces the deployed DLLs.** I rebuilt `cc72588` with `build-stack.sh`'s own flags
  and linked it at the deployed image base (0x6e440000). It differs from `d2c099dc` in 8 bytes and
  from `dfc09847` (asm) in 9, all of them link timestamps or the PE checksum. The candidates are linked
  the same way, so each differs from its reference only by this change.
- **Disassembly** (`objdump -d`):
  - The C build has 377 `%fs:` loads where `d2c099dc` has 2.
  - `_grDrawTriangle@12` is now `test _grTlsFast` / `mov tlsOffset,%eax` / `mov %fs:(%eax),%eax`,
    then the tail jump to `gc->triSetupProc`. The `TlsGetValue` call sits out of line.
  - `_internal_trisetup` loads the GC the same way; `d2c099dc` calls `TlsGetValue` through `%esi`.
- **Exports and imports.** 392 exports and 105 imports (asm: 108), identical to the reference.
  `TlsGetValue` is still imported for the fallback. The file is 14 KB larger, from the out-of-line
  fallbacks.

## The A/B (`run_tlsfast.sh`, queued as `../after_chain4.sh` behind chain 3)

ICD 0.1.100 (`aa5b20e2`, the deployed one); cfg 5 (4 chips, no AA). The Glide under test is staged
beside each game (the `allours` lane, `V56K_CLEANROOM_GLIDE`), so system32's `d2c099dc` stays.

- **Round `cand`:** one clean boot. The candidate runs with `FX_GLIDE_TLSFAST=0` (the old lookup
  behind one extra test) and unset (on), alternating. RtCW 1024x768x16 (bilinear, compressed,
  `nextdemo quit`, as `perf_1219/cull` and `asm_rtcw`) three times an arm, 640x480x16 once, one
  frame-gated profile an arm (`RETROGL_PROF_FRAME=30`), then Quake III 1024x768x16 twice an arm, with a
  warm-up first per title.
- **Round `ref`:** no reboot. `d2c099dc` as the same game-local copy, the reference the `=0` cells
  must match.

The change cannot alter a pixel: the GC pointer is either exactly right or wrong enough to crash or to
draw into another context. A timedemo that completes with the right frame count shows it was right
in every frame. No pictures are taken.

## Results (2026-12-20 10:31-10:52, `../after_chain4.sh`)

Every cell loaded the Glide it was meant to: `926b4a46` in all 16 `cand` cells, `d2c099dc` in all
6 `ref` cells (md5 read back at load, `run_tlsfast.log`). Every timedemo completed with its full
frame count (RtCW 421, Quake III 1260).

| cell | `=0` (old lookup) | on | `ref` `d2c099dc` (2nd round, no reboot) |
|---|---|---|---|
| RtCW 1024x768x16 | 93.2, 99.8, 99.4 (mean 97.5) | 95.1, 98.7, 101.7 (mean 98.5) | 101.5, 101.7 |
| RtCW 640x480x16 | 105.4 | 105.6 | 99.6 |
| Quake III 1024x768x16 | 152.6, 152.5 | 153.8, 153.8 | 153.5 |
| RtCW, profiled (not a timing) | 99.2 | 100.6 | - |

Warm-ups, not counted: RtCW 100.8 (`cand`) and 96.1 (`ref`); Quake III 153.5 and 153.1.

- **On against `=0`, in one boot:** Quake III **+0.8 %**, with each arm spreading 0.1 %. RtCW
  +1.1 % on the means, but pair by pair +2.0, -1.1, +2.3 %, so it is inside RtCW's noise.
- **On against the deployed build:** Quake III +0.2 % (153.8 against 153.5). That is a different
  round, and two rounds of one boot differ by more than this in RtCW. The `ref` round read
  101.6 at 1024x768, above both candidate arms, and 99.6 at 640x480, below them. So the
  cross-round RtCW numbers compare nothing. The true gain over `d2c099dc` lies between
  the two Quake III readings, +0.2 and +0.8 %. The `=0` path pays one extra test for its
  `TlsGetValue`, so it is slightly slower than the original.

### Where the time went (RtCW 1024x768x16, frame-gated profile)

| samples | `=0` | on | change |
|---|---|---|---|
| all | 4,247 | 4,193 | -54 (-1.3 %) |
| `kernel32.dll` (the `TlsGetValue` calls) | 83 | 5 | **-78** |
| triangle setup (`internal_trisetup` and friends) | 380 | 465 | **+85** |
| `glide3x.dll`, all of it | 701 | 780 | +79 |
| our ICD | 605 | 527 | -78 |
| the game | 2,443 | 2,416 | -27 |

**The lookup is gone from the profile, and the time it took went into the triangle setup.** The
same thing happened with the asm setup in this game (`../asm_rtcw/`). There, a cheaper setup
did not shrink its own share. The likeliest reading, not proven: in RtCW at 16 bpp the setup
waits for the command FIFO, so CPU work saved ahead of it turns into waiting inside it. If so,
the lever in this game is fewer FIFO bytes per triangle (`../strips/`, `../trilist/`,
`../ubcolor/`), not a cheaper lookup.

### Verdict

**Keep it, as part of the next h5 Glide build, not as a release of its own.** It cannot change a
pixel. Its tests hold the decision against a model of the TEB, and five mutations of it each fail
a test. It removes a measured 2 % of a profile, and it is +0.2 to +0.8 % in Quake III. Its asm
twin `8ab14016` is built and has not run. Fold both into the build that settles the UBCOLOR gate
(`../ubcolor/gate/`) and the asm question (`../asmquake/`, whose DOOM 3 stage is the user's
decision). No deploy follows from this round: `.124`'s `system32\glide3x.dll` is still `d2c099dc`.
