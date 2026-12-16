# impl-aafscan - rebuilding the V5 6000's scan-out picture from per-chip sample dumps

Implementation note, 2026-12-16 (review fixes the same evening: fork `c638eb9`).
Clean-room lane (our h5 Glide on our vcr-kmd kernel driver). **Nothing here has
run on silicon yet**: every claim is a read of the source, a host test, or
labelled as expected. It builds on the Quincunx track
([impl-quincunx.md](impl-quincunx.md), research [r08-quincunx-aa.md](r08-quincunx-aa.md)
sections 3, 7 and 12).

| what | where |
|---|---|
| fork branch | `voidsstr/retro3dfx-glide` **`retro3dfx-aafscan`** (from `retro3dfx-quincunx` `1addbe8`); vendored for the tests as `voodoo-cleanroom/patches/h5-glide-aafscan/h5-glide-aafscan.patch` |
| pure decisions (switches, arming, the proven read controls, the sample check, the copy, names, CRC-32, JSON) | `glide3x/h5/minihwc/h5aadump.h` (pinned as `tests/native/h5aadump_pin.h`) |
| glue (hooks, reads, files) | `glide3x/h5/glide3/src/gaadump.c`; one marked line each in `gpci.c`, `gsst.c` (open, close), `glfb.c` (`grLfbLock`, `grLfbUnlock`), `gglide.c` (`grBufferSwap`), `fxglide.h`, `minihwc.c` (the DAC shadow), `Makefile.mingw`; a marked region in `hwcaaf.c/.h` (the AA log) |
| the build to test | `vcr-kmd/evidence/perf_1216/aafscan/` (README: md5, deploy) |
| host model | `voodoo-cleanroom/tools/aaf_scanout.py` (numpy); C reference `voodoo-cleanroom/tools/aafscan_model.h` |
| round integration | `scripts/benchmarks/v56k_aa_round.py --aa-dump SETS` (+ `v56k_shots.py --cvar`) |
| tests | `tests/native/test_h5_aadump.c`, `tests/native/test_aaf_scanout_model.c`, `tests/python/test_h5_glide_aadump.py`, `tests/python/test_aaf_scanout.py`, `tests/python/test_v56k_aa_round.py` (the dump lane) |

## Why the picture has to be rebuilt

At 4-sample AA (`SSTH3_SLI_AA_CONFIGURATION` 7: 4 chips, no SLI, one sample per
chip) the frame is merged at **scan-out**: chips 1 and 3 feed their pixel streams
into chips 0 and 2 (DIV4), and chips 0 and 2 add in the analog domain. The Q4
resolve filters act there too, in a feeder's overlay scaler. So no framebuffer read
can show the monitor's picture - and four facts decided what can be read at all:

1. **There is no per-chip LFB select.** vcr-kmd maps every slave's memBase1 at one
   shared address (`miniport/vcrmp_sli.c` `map_slaves`); `GET_SLAVE_REGS` maps the
   four register pages only. A slave's frame cannot be read without rewriting BAR,
   snoop and decode configuration.
2. **Glide's only per-chip read is forbidden.** `hwcAAReadRegion16` (reached only
   through `FX_GLIDE_SCREENSHOT_KEY` -> `hwcAAScreenShot`) remaps every chip's
   memBase1, turns snooping off and writes 0 into `cfgSliLfbCtrl`, `cfgAALfbCtrl`
   and `cfgAADepthBufferAperture` on every chip - on vcr-kmd the zeros pass, which
   clears READ_EN mid-session: the state that froze every AA session in September.
   It is also the only software combine in Glide.
3. **The proven read** is our ICD's glReadPixels: `fxDDReadPixels8888` takes
   `grLfbLock(GR_LFB_READ_ONLY, BACK, GR_LFBWRITEMODE_ANY, GR_ORIGIN_UPPER_LEFT,
   FXFALSE)` and makes 32-bit loads, rows bottom-up. It ran clean on `.124` on
   2026-12-15 under `RETRO_GLIDE_AA_LFB_READ=1` and vcr-kmd's vendor recipe: Quake
   III and Quake II at 640x480 / 800x600 / 1024x768 x32 at cfg 6, 7 and 8, one
   full frame per process (`perf_1215/aa_rounds/readback_cfg*`).
4. **What that read returns.** At cfg 7/8 chip 0's primary sample, raw: the vendor
   recipe makes every tiled buffer read as depth (3dfx's NT miniport: "we just punt
   and only return aliased data (color from the first chip)", SLIAA.C:2384-2390;
   the spec, section 16.28). At cfg 6 the read IS a hardware merge: base = tile mark,
   DIV4, `(2A + 2B) >> 2` from the owning SLI pair.

**So the premise that "Glide's AA read-back combines samples in software" is wrong
for this stack.** Neither our ICD nor `grLfbLock`/`grLfbReadRegion` combines
anything (read in `glfb.c`); only the hardware does, and only at cfg 6. At cfg 7
`f<frame>_glide_readback.raw` is chip 0's sample - the same bytes as its chip file -
and comparing a cfg 7 reconstruction with it would compare an output with an input
(R6). The **stock-merge validation** that exists is V4 below: the cfg 6 read merge
against the model of it, built from cfg 7 captures.

**Chips 1-3 are reproduced by permutation.** All four chips run one broadcast command
stream and the same texture downloads; at 32 bpp the only per-chip differences are
the `aaCtrl` sample offset and the fogMode dither rotation (inert at 32 bpp). So
chip c's buffer is what chip 0 renders with chip c's offset: one process per sample,
`FX_GLIDE_AA4_OFFSET_X0/_Y0` = chip c's string (Glide's own calibration override;
an explicit value wins, unflipped). `RETRO_GLIDE_AA_DUMP_AS=<layout>:<c>` names the
sample, and the dump writes `f<frame>_chip<c>.raw` only when the field chip 0 was
programmed with IS that sample's (`h5AadAsCheck`) - a file is never labelled with a
sample it does not hold. V2 and V4 prove the equivalence on hardware.

## Switches (process environment only)

Every `RETRO_GLIDE_AA_*` is a plain `getenv`: a value left in a glide registry key
(which Glide's `hwcGetenv` reads) can never arm a dump in a later game. Pass them
per cell - `v56k_aa_round.py --aa-dump` does.

| variable | values | default |
|---|---|---|
| `RETRO_GLIDE_AA_DUMP` | an existing local directory `X:\...` (never a share, never `..`) | unset = **off**: the AAF build call for call |
| `RETRO_GLIDE_AA_LFB_READ=1` | **required as well** (glfb.c's own opt-in, compared exactly to "1") | - |
| `RETRO_GLIDE_AA_DUMP_AT` | `lock:<k>[,<k>]` (the application's k-th ICD-shaped READ lock of the back buffer) or `swap:<n>[,<n>]` (the dump's own ICD-shaped lock at the top of the n-th `grBufferSwap` of the open - FIFO writes the engine's read never made: `ATTENDED` only); at most 4 values | `lock:1` - the engine's screenshot |
| `RETRO_GLIDE_AA_DUMP_MAX` | 1..4 dumps per process | 1 |
| `RETRO_GLIDE_AA_DUMP_REGS` | 0 = the safety reads only; 1 = + every chip's 10 video registers and `cfgVideoCtrl0` - the slaves' were never read on `.124` before Round B, so 1 also needs `Diag\AaDumpSlaveRegs` = 1; 2 = + never-read ones (`ATTENDED` as well) | **0** |
| `RETRO_GLIDE_AA_DUMP_AS` | `own` (chip 0's own sample), or `stock` / `qx_sharp` / `qx_smooth` / `cfg6` `:<0-3>` | `own` |
| `RETRO_GLIDE_AA_DUMP_TAG` | text, recorded in every header | - |
| `RETRO_GLIDE_AA_DUMP_ATTENDED` | `1` = someone is at the box: allows REGS=2 and `swap:<n>`; `ENVELOPE_OFF` needs it. It does **not** lift the envelope | 0 |
| `RETRO_GLIDE_AA_DUMP_ENVELOPE_OFF` | `1` lifts the envelope (16 bpp, > 1024x768) - only with `ATTENDED=1`; without it, a game that opens at a mode it was not asked for is refused, attended or not | 0 |
| `Diag\AaDump` (HKLM `...\Services\vcrmp\Diag`, DWORD) | `0` = kill switch, read at every open | absent = allowed |
| `Diag\AaDumpSlaveRegs` (same key, DWORD) | `1` = the slaves' video registers are proven readable (the lead sets it once impl-quincunx's Round B ran clean): REGS >= 1 and the open's slave scaler check need it | absent = never read |

## What it does, and what it never does

**Arms** (`h5AadArmWhyNot`, at the end of a successful `grSstWinOpenExt`) only when
ALL hold - otherwise one `dump: REFUSED - <why>` line and nothing read: both
switches; `Diag\AaDump` not 0; `Diag\SliAAVendorRecipe` absent or 1; REGS >= 1 only
with `Diag\AaDumpSlaveRegs` = 1; REGS=2 and `swap:<n>` only attended;
`ENVELOPE_OFF` only attended; `FX_GLIDE_SCREENSHOT_KEY` and `FX_GLIDE_A0_READ_ABORT`
unset (environment AND glide keys - both lead to forbidden config writes); no AA
resolve filter asked (`FX_GLIDE_AA_FILTER`: an LFB read never meets a filtered
feeder); no temporal AA; fullscreen, not forced-32-bpp, not 2X video (the master's
`vidProcCfg` bit 26); **no scaler running** on any chip read (H/V scaling or the
bilinear filter mode 11, `h5AadScalerWhyNot` - one an earlier process left on a feeder
included): the master's `vidProcCfg` always (Glide's own `hwcInitVideo` and
`hwcGammaTable` read it at every open), the slaves' only with `Diag\AaDumpSlaveRegs`
= 1 (each announced by its own flushed line; without the gate the log says the slaves'
scalers were NOT read and only this process's own filter state is checked); a proven
shape (no multi-chip AA, cfg 6, 7 or 8 on 4 chips); 32 bpp and at most 1024x768
unless `ENVELOPE_OFF`; the disk has room; and **the precondition**.

**The precondition** (`h5AadPreWhyNot`), read at the open and again before every read
(HWCEXT_PCI_OP reads: the pair the pig loop reads at every SLI/AA open), must be
EXACTLY the vendor recipe's state as `.124` traced it on 2026-09-30
(`evidence/glidelab/aa_vendor_0930`), and the read-before-the-read must equal the
open's:

| shape | `cfgAALfbCtrl` | `cfgAADepthBufferAperture` |
|---|---|---|
| cfg 7 | DIV4, read format = the open's, base = tile mark, **READ_EN on chips 0/1, off on 2/3** (`0xdf1ee000` / `0xcf1ee000` at 1280x960) | `[tile mark, total memory)` on every chip (`0x400031ee`), the back buffer inside it |
| cfg 8 | as cfg 7, base = the secondary buffer (`0xde3dc000` / `0xce3dc000`) | as cfg 7 |
| cfg 6 | DIV4, READ_EN on every chip, base = tile mark (`0xdf8f6000`) | the aux buffer's LFB range Glide asked for (`0x4f7647f6`) |

**Reads**: inside the READ lock - the precondition, then the frame: one volatile load
of the pixel's size per pixel, memory rows H-1 .. 0, as `fxDDReadPixels8888`.
`lock:<k>` copies inside the application's own lock (no lock, no FIFO write of its
own); `swap:<n>` (attended only) takes the ICD's lock itself (the FIFO writes an ICD
glReadPixels makes, nothing else), never while the application holds a READ or a
WRITE lock (a READ lock would change the `lfbMode` a held write lock writes through).
**After the lock is released**, with REGS >= 1 (and the gate): the 10 video registers
per chip the AAF open reads (`h5AafReadChip`'s) and every chip's `cfgVideoCtrl0`;
REGS=2 adds `vidCurrOverlayStartAddr` (the master's too - never read under AA),
`vidMaxRGBDelta`, `cfgVideoCtrl1/2`, `cfgSliLfbCtrl`, `cfgSliAAMisc`. **Every
register read is announced by its own flushed line** (`dump: step: dump: register
read - chip <c> video IO <name>`), so a freeze names the register. With the default
REGS=0 nothing is read but the precondition, the frame and the open's `vidProcCfg`.
A close (it may be DLL_PROCESS_DETACH) touches no hardware: a capture still pending
is written without its registers.

**The guard.** When the dump finds an AA LFB read unsafe on an open - the read
controls are not the vendor recipe's (at the open, or before a read), the SLI/AA shape
was never read on `.124` (with the opt-in set), a scaler runs on a chip, or the AAF's
own state says a filter runs - it reads nothing **and every READ lock of that open is
given back at once and refused** (`FXFALSE`, through the public unlock with the dump's
own-lock flag set: the writes the application's unlock would make, nothing else).
Before the review the dump refused its own read and then let the engine's read
(`RETRO_GLIDE_AA_LFB_READ=1` is set) go through the very same lock - in exactly the
state the dump had just found dangerous, with a last log line saying `NOTHING READ`.
The guard is set by a flushed `dump: GUARD -` line, logs its first 8 refusals, and is
cleared by that context's close (which counts them) or its next open. A failed lock is
legal Glide (SLIAA-GUARD relies on it); our ICD's glReadPixels then reads nothing.

**Never**: a register write of any kind (no MMIO store, no config write, no escape of
its own, no DAC address write; a python test greps the dump for all of them), a read
of a slave's frame, a slave's video register without `Diag\AaDumpSlaveRegs` = 1,
`grLfbReadRegion`, a read of the front buffer, a C runtime `getenv`/stdio after
Glide's init, a new import (WriteFile, VirtualAlloc/Free, GetFileAttributesA,
GetDiskFreeSpaceExA through GetProcAddress - the DLL's import and export tables equal
the AAF build's).

**The origin a frame was drawn with** is `grSstOrigin`'s stored argument
(`stateArgs.grSstOriginArgs.origin`; every open sets it through `assertDefaultState`),
not `gc->state.origin` (the open's argument): a Glide title that opens upper-left and
switches gets its sample positions and AS check right. Headers carry both
(`origin`, `origin_at_open`).

**Every hardware step** is announced by a flushed `dump: step:` line in
`C:\glideaa.log` (FX_GLIDE_AA_LOG - the AA filters' log, mirrored to
RETRO_GLIDE_MAPLOG) and a FX_GLIDE_TRACE step: after a freeze the last line names
the read it died in.

## Files

In `RETRO_GLIDE_AA_DUMP` (CREATE_NEW: never overwritten), per dump of frame F
(F = the frame being drawn when the read happened = 1 + the swaps since the open;
`swap:<n>` = n):

| file | what |
|---|---|
| `f<frame>_glide_readback.raw` + `.json` | the bytes the read returned = what glReadPixels returns (cfg 7/8: chip 0's primary; cfg 6: the pair's read merge) |
| `f<frame>_chip<n>.raw` + `.json` | the same bytes as chip n's sample buffer - only where the read is one chip's buffer and chip 0 carries the sample `RETRO_GLIDE_AA_DUMP_AS` names |
| `f<frame>_regs.json` | every register read (`chip[].io/cfg`, REGS >= 1), each chip's `vidProcCfg` as the open read it (`chip[].at_open`), `slave_regs_gate`, the precondition at the open and at the read, Glide's buffer layout (`software`: `n_col_buffers`, tile mark, ...), the jitter row and each chip's aaCtrl, the gamma ramp + the DAC shadow `hwcGammaTable` now keeps (`hwcAadDac`: called, V56K DAC fix, dacBase, dacFailed), `SSTH3_OVERLAYMODE` as Glide read it, `attended` / `envelope_off`, `origin_drawn` |

A `.raw` is W x H x (bpp/8) bytes, rows **top-down** (file row 0 = the top scan
line of the UPPER_LEFT lock), the pixel's bytes as read (a little-endian
`0xAARRGGBB`: B, G, R, A). A header (`"format": "retro-aadump 1"`) carries width,
height, bpp, layout, stride, the LFB stride, frame, trigger, buffer index, cfg, chips,
samples, origin, the merge the read is, `crc32` (zlib's), the jitter row with
`aactrl` and `s16` (each chip's sample in 1/16 px, screen y down) and, for a chip
file, `stands_for` and `sample.reg_x/reg_y` - the field chip 0 really carried.

## The model (aaf_scanout.py)

cfg 7, 1X video, 32 bpp. B_c = chip c's buffer (8 bits per channel).

- P_c = B_c for a point chip - and, **assumption A1**, for the 2x2 / 4x1
  dither-subtract filters stock 4x selects at 32 bpp in our fork (3dfx's original
  forced POINT there); `SSTH3_OVERLAYMODE=-1` (the `a1` dump set) removes A1.
- P_c = the RESOLVE bilinear for a chip whose registers read mode 11, H+V, step
  0xFFFFF, phases in `[0x40000, 0x40000 + extent]`: the DDA puts every output pixel
  on its own index with a fraction of one half (`aafs_dda`; a scaler with up to 9
  bits of weight blends exactly 1/2:1/2), so P_c = the mean of B_c over
  (x..x+1, y..y+1). Its integer arithmetic is unknown: `--variant floor | round |
  exact` bracket it - floor in [exact - 1, exact], round in [exact, exact + 1], so
  the two differ by up to **2** in P (a = 1, b = 0, c = 2, d = 1), one step of the
  pair's /4 at most - not the "1 LSB" first stated.
- D_d = floor((P_d + P_{d+1}) / 4) on chips 0 and 2 (**A2**: truncation;
  `--divide round` for the other hypothesis).
- M = T[D_0] + T[D_2], T the 7-bit CLUT Glide loads for 4-chip >= 4-sample AA
  (`hwcGammaTable`: T[0] = ramp[0], T[i] = ramp[2i+1] >> 1, T[128..255] = T[127];
  identity ramp: T[i] = i) - **A3** chip 2's CLUT = chip 0's, **A4** equal DAC gains,
  **A5** the feeder streams pixel-aligned. M is 0..254 in 8-bit units.
- The bottom row and right column of a bilinear chip read past the buffer (QX's
  faint bottom line): computed with a clamp, **masked**, excluded from every metric.
  With `FX_GLIDE_AA_CLIP` on, row 0 and column 0 are undrawn and masked too.

**A capture's identity** is the aaCtrl field chip 0 really carried, together with
everything else that changes its bytes: the header's `jitter.aa_clip`
(`FX_GLIDE_AA_CLIP`, Glide's default 1, leaves row 0 / column 0 undrawn) and
`aaf_lod_quarters`, the session's `SSTH3_OVERLAYMODE` (its cell's regs.json), the
size and - unless `--any-frame` - the frame. D7 carries one such collision:
`qx_sharp_k3` (clip 0) and `cfg6_A` (clip 1) both put chip 0 on 04/04. A set is one
clip and one LOD bias for all four chips, and where several captures carry a field
the one whose `stands_for` names that chip of that layout is taken (stock's chip 0
also as `own:0`); V4 takes A'/B' with the read-back's clip and LOD, `cfg6:0`/`cfg6:1`
first.

`--filter stock | qx_sharp | qx_smooth` runs that layout's canonical scaler
(`h5AafScaler`'s words) over the captures carrying its POSITIONS; with no such set it
runs over the stock set and is labelled a **scaler-only what-if**. `as-dumped` takes
every chip's scaler from the registers (the dump's own `f<frame>_regs.json` - REGS >= 1
- or `--regs` a `vcrctl aafilter` JSON taken during a filtered session - round B's),
and refuses any state it does not cover (2X, chroma, half/interlaced/stereo, H-only
or V-only scaling, a non-half phase, a 16-bit overlay, a merge that is not cfg 7's
`cfgVideoCtrl0` table) **and any register it needs that was not read** (a chip with
no `cfgVideoCtrl0` or `vidScreenSize` - `vcrctl` prints null when its escape fails -
is never "as modelled"). The CLUT is always the dumps' own recorded ramp (the set's
chip-0 cell; said when the cells disagree), also when `--regs` supplies the scalers.
For a matched Q4 layout it also writes the V6c alternatives: `not_latched` (the same
positions, all point = `FX_GLIDE_AA_FILTER_MODE=point`), `feeder+1` / `feeder-1` (the
filtered feeders a pixel late / early - the ghost A5 excludes) and `feeder_dy+1` /
`feeder_dy-1` (a whole line late / early: a vertical tap or phase error).

Outputs (`--out DIR`): `predicted_<filter>.png` (labelled **PREDICTED (model), not
a capture**; a filtered one also **scan-out UNVERIFIED**), `chip<c>_<layout>.png`,
`diff_<filter>_vs_stock.png` (x8), `edge_profiles.json` / `.png` (luma across the
strongest edges, every prediction and every chip buffer), `report.json` (inputs and
their CRCs, the scalers as decoded, the kernel taps and centroid, the assumptions in
play, edge energy, every validation, `validated`, `v0_not_run`, `untrusted`). **Only a
check that passed or failed counts** - "not run" and "not comparable" never do: exit 0
= every check that ran passed (the verdict reads `OK - validated: V0, V1/V2, ...`, or
`OK - PREDICTIONS ONLY` when none decided), 1 = one failed its bound, 2 = the inputs
were refused, or nothing was rebuilt and nothing decided (`NOTHING VALIDATED`).

## Validation

| check | how | bound | what a pass proves |
|---|---|---|---|
| V0 | **every cell**: the engine's lossless TGA of the same lock (Quake III with `r_ignorehwgamma 1` - the dump cells set it; `v56k_aa_round` keeps it under `<cell>/shot/`) vs the read-back **in that cell's directory** (the nearest one above the TGA); found under the sources, or `--tga` | 0 differing channels | the dump decodes what the engine read. **Any V0 failure marks every prediction UNTRUSTED** (label and verdict); cells with no TGA are listed (`v0_not_run`), never passed |
| V1 | the same cell twice (`stock_k0`, `stock_k0_again`) | byte-identical | the frame is deterministic across processes - without it nothing below holds |
| V2 | chip 0's own sample with no override vs its own string explicit (`stock_k0_explicit`) | byte-identical | the permutation is exact. The same field under another clip / LOD is reported **not comparable**, never as a failure |
| V2b | every pair of captures with DIFFERENT chip-0 fields (one clip and LOD) | not byte-identical | the read follows chip 0's field - were it another chip's buffer, or the override never taken, every capture would be the same bytes (and V1/V2 would still pass) |
| V2c | the same pairs: each pair's global shift by least squares on the luma gradients of the pixels away from every edge (aliased edges and thin lines jump by whole pixels), aggregated over all pairs | slope 0.6..1.4 per axis, correlation > 0.5 | the frames move by the field difference: a mirrored axis (slope -1) or a two-chip merge (slope 0.5) fails. Single pairs are too noisy to judge (measured on the synthetic scene); the aggregate held 0.95..1.03 |
| A1 | each `a1` cell (`SSTH3_OVERLAYMODE=-1`) vs the stock cell of its field | byte-identical | the overlay mode changes the scan-out only: `predicted_stock` is the a1 session's picture exactly, and the stock session differs from it only by its filter mode (`report.json` `a1`: each session's master filter mode as read at the open) - which only an external capture can show |
| file consistency | a cfg 7 `glide_readback` vs its own process's chip file | byte-identical | two copies of one buffer: the files, nothing more - **not a validation** (R6) |
| **V4** | a **cfg 6** `glide_readback` (a `plain` cell in a cfg 6 boot) vs `floor((A'+B')/2)` and `floor((A'+B'+1)/2)`, A'/B' = row 10's samples captured at cfg 7 (`cfg6_A`, `cfg6_B`) with the read-back's clip and LOD, from sessions with **its colour-buffer count** (Quake III's screenshot reads frame N-2 or N-3 by it) and frame (a frame mismatch is compared only under `--any-frame`, and said) | one hypothesis with 0 differing channels, no exclusions (`--tolerance N` relaxes it, the bound stays reported); another buffer count or clip = **not comparable** | against the REAL memory of chips 1-3: they hold what chip 0 renders at their offsets, cfg 6's sample positions, equal weights, the read's rounding. A failure map: band-1 lines only = chips 2/3; edges only = positions; +-1 everywhere = the other rounding; scattered = V1 |
| V5 | cfg 7 stock: `M_stock` from the four stock captures | M in [ideal - 1.5, ideal] by construction | nothing about the analog stage: A1-A5 stay assumptions |
| V6 | Q4: (a) registers - round B's glideaa.log, `vcrctl aafilter`; (b) inputs - the Q4 captures (`q4` set, `FX_GLIDE_AA_CLIP=0`), positions by V3, equivalence by V4; (c) behaviour | (c) only from an external capture of the analog output (a VGA grabber behind a passive splitter, or a camera) compared with the three predictions | without (c) the verdict reads **"registers + inputs verified, scan-out UNVERIFIED"** |

V3 (fitting each sample's position from slanted edges to +-1/32 px) needs a static
target with known edges (a glidelab `aapattern` mode); it is not built yet - the
Quake III frames are matched by timedemo, which V1 checks.

## How to run it on .124 (the lead, attended the first time)

Deploy once - keep `system32\glide3x.dll` (`0fa2da0a`, or the AAF build if deployed)
as the rollback copy; put `vcr-kmd/evidence/perf_1216/aafscan/glide3x_h5_aafscan_*.dll`
in `system32\glide3x.dll`. With no `RETRO_GLIDE_AA_DUMP` it is the AAF build call for
call (and with no `FX_GLIDE_AA_*` the 104fa84 build).

**REGS stays 0 (the default) until Round B.** D7 and D6 below need no register beyond
the safety reads: the model takes the canonical scalers, the gamma ramp is Glide's
software state, and the as-dumped Q4 prediction takes its scaler registers from Round
B's `vcrctl aafilter` JSON anyway. Only once impl-quincunx's Round B ran clean - it
reads the slaves' video registers through `h5AafReadChip` and `vcrctl aafilter` -
may the lead set `REGWRITE HKLM SYSTEM\CurrentControlSet\Services\vcrmp\Diag
AaDumpSlaveRegs REG_DWORD 1` (read it back); a `--dump-regs 1` round is then a NEW
round at its cfg (attended again: the ledger records the level).

**Proven is per cfg** (and per `--dump-regs` level), on the box: a clean attended,
traced round writes one row to `vcr-kmd/evidence/aadump_proven.json` (commit it with
the evidence), and `--dump-proven` is refused for any cfg / level without one. D7
proves nothing about D6 - 2-way SLI plus AA, `READ_EN` on every chip - so D6's first
round is attended and traced too.

```bash
# D7: cfg 7, no filter - every sample (stock + Q4 positions + row 10's A/B), the V1/V2
# repeats and the a1 control (SSTH3_OVERLAYMODE=-1: A1 at 1024x768x32 is the 4x1 mode,
# never measured); 20 Quake III captures at 1024x768x32, ~35 s each; REGS 0
python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 7 \
    --aa-dump stock,q4,cfg6,a1 --attended \
    --outdir voodoo-cleanroom/vcr-kmd/evidence/perf_1216/aafscan/d7_cfg7
# D6: cfg 6 - the read-back V4 checks (one cell) - its own first round: attended, traced
python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 6 \
    --aa-dump plain --attended \
    --outdir voodoo-cleanroom/vcr-kmd/evidence/perf_1216/aafscan/d6_cfg6
# the model over both rounds: V0 per cell, V1/V2, V2b/V2c, A1, V4, the predictions
python3 voodoo-cleanroom/tools/aaf_scanout.py \
    voodoo-cleanroom/vcr-kmd/evidence/perf_1216/aafscan/d7_cfg7/dumps \
    voodoo-cleanroom/vcr-kmd/evidence/perf_1216/aafscan/d6_cfg6/dumps \
    --any-frame --out voodoo-cleanroom/vcr-kmd/evidence/perf_1216/aafscan/model
# Q4 as the filtered session really ran: round B's vcrctl_aaf aafilter output
python3 voodoo-cleanroom/tools/aaf_scanout.py .../d7_cfg7/dumps --filter as-dumped \
    --regs <round B>/vcrctl_aafilter.json --out .../model_roundB
```

Each `--aa-dump` round: safe-reboot, preflight (it also REFUSES `Diag\AaDump` = 0, a
`--dump-regs` >= 1 without `Diag\AaDumpSlaveRegs` = 1 - printing the `REGWRITE` line -,
and a dump name left in a glide or environment key - `RETRO_GLIDE_AA_*`, `FX_GLIDE_AA{2,4,8}_OFFSET_*`,
`FX_GLIDE_SCREENSHOT_KEY`, `FX_GLIDE_A0_READ_ABORT`, `FX_GLIDE_AA_CLIP` - printing the
`reg delete` line; the control panel's `SSTH3_OVERLAYMODE` is recorded, never
touched), arm `Diag\SliAA`, then per cell: `C:\glideaa.log` deleted, `C:\aadump\<cell>`
made empty (proven), one `v56k_shots.py` capture with the cell's environment
(`--cvar r_ignorehwgamma=1`), the agent PINGed, every file DOWNLOADed with its size
and CRC-32 checked, the remote copy removed (proven), the cell judged by its own
`glideaa.log` (`dump: ARMED` ... `dump: frame F DONE`); the first cell that is not
clean STOPS the round; the disarm tail deletes the dump-only names it finds (a value,
read back); a clean attended round writes its ledger row; `aaf_scanout.py` runs over
`dumps/` into `scanout/` (V0 for every cell; `round.json` `scanout` carries the
verdict and the V0 count). Each cell's environment carries the Glide's `ATTENDED` only
where REGS=2 or `--dump-envelope-off` needs it, so an attended round keeps the
envelope. `--dry-run` prints every cell's environment. `--aa-dump` with `--aaf
FX_GLIDE_AA_FILTER=qx_*` is refused.

**If the box freezes**: power-cycle it, then DOWNLOAD `C:\glideaa.log` and
`C:\glideaa_trace.log` - the last `dump: step:` line names the read (the precondition
config reads, the LFB copy, the register by name). Kill: `REGWRITE HKLM
SYSTEM\CurrentControlSet\Services\vcrmp\Diag AaDump REG_DWORD 0` (read it back).

## Departures from the design, each deliberate

- **Both switches always**, cfg 5 included (the design let a no-AA open dump without
  `RETRO_GLIDE_AA_LFB_READ`): the task's rule, and no read path differs.
- **The registers are read after the READ lock is released**, not before the copy:
  inside the lock only the precondition and the frame are read, so the read happens in
  the proven context with as little added as possible; the video registers do not
  change within a frame. Attribution is unchanged (flushed step lines).
- **No register-only mode for a filtered session**: it would need the read opt-in
  beside a filtered feeder (the game's own reads would then go through). Round B's
  registers come from `glideaa.log` and `vcrctl aafilter`, which `--regs` reads.
- **No `dacData` read** (the design's tier 2, chip 2): reading a DAC data port may
  advance its address on some DACs - a side effect. A3 stays an assumption; with
  `r_ignorehwgamma 1` the CLUT is Glide's identity ramp anyway.
- **The disarm does not delete `FX_GLIDE_AA_CLIP` or `SSTH3_OVERLAYMODE`** from the
  keys (the design asked for the whole leftover set): the second is the control
  panel's setting, the first may be a user's; the preflight refuses the one and
  records the other.
- The bilinear variants differ by up to 2 in P, not 1 (above).

## Review fixes (2026-12-16 evening, fork `c638eb9`)

The adversarial review found the read path sound and the defaults not: `REGS`
defaulted to 1, so a D7 run as documented would have read 30 slave video registers
nobody had ever read on `.124`, with only a README sentence ordering Round B first.

| finding | fix |
|---|---|
| REGS=1 by default read never-read slave registers | REGS defaults to 0 (Glide and `--dump-regs`); REGS >= 1 needs `Diag\AaDumpSlaveRegs` = 1 in both; the master's `vidCurrOverlayStartAddr` moved to REGS=2; one flushed line per register |
| D7's `qx_sharp_k3` / `cfg6_A` both 04/04: V1/V2 failed, the qx set took cfg6_A's clipped buffer | identity = field + clip + LOD + overlay mode (+ frame); not comparable is said, not failed; `stands_for` decides |
| V0 never ran in a round; `--tga` paired with another cell | every cell's TGA, against its own cell's read-back; a failure marks everything UNTRUSTED |
| the dump refused a dangerous state and the engine read anyway | the guard |
| `--dump-proven` global: D6 (the first cfg 6 dump) would run untraced | the per-cfg ledger; D6 runs attended |
| an attended round lifted the envelope | `ENVELOPE_OFF` split from `ATTENDED`; the round passes `ATTENDED` only for REGS=2 / `--dump-envelope-off` |
| a scaler an earlier process left on a slave was invisible | the open reads every chip's `vidProcCfg` (slaves with the gate) and refuses a running scaler |
| `swap:<n>` FIFO writes, and with an application WRITE lock held | attended only; refused while either lock is held |
| `pass: null` counted as validated (D6 alone said OK) | only pass/fail counts; `NOTHING VALIDATED` exits 2 |
| the cfg 7 read = chip 0's sample was never checked | V2b, V2c |
| V4 ignored the colour-buffer count, frame and clip | compared, refused when they differ |
| D7 at 1024x768x32 runs the never-measured 4x1 mode | `a1` in D7 (and in `all`); the A1 check and report |
| a register not read was "as modelled"; `--regs` dropped the gamma | refused; the gamma is the dumps' own |
| `gc->state.origin` is the open's, not the current one | `stateArgs.grSstOriginArgs.origin` |
| V6c shifted the feeder along x only | `feeder_dy+-1` |

## Risks

- **R1 a hard freeze** (the PC dead, the NIC flooding PAUSE frames). The read is the
  proven one; new are: config reads inside the read lock (the precondition), a second
  pass over the frame - and, only with `Diag\AaDumpSlaveRegs` = 1 after Round B, slave
  video-register reads after it. Hence: attended, traced first round at every cfg,
  flushed step lines (one per register), REGS 0 by default, REGS=2 attended only,
  never beside a filter, and the guard refusing every READ lock of an open found
  unsafe.
- **R2 leftovers**: every switch rides the cell's process environment; the round
  refuses and deletes the dump names in keys.
- **R3 model assumptions** A1-A5, the scaler's arithmetic (bracketed), the undefined
  edges (masked) - each named in `report.json`.
- **R4 per-chip equivalence holds at 32 bpp only** - 16 bpp is refused by the model.
- **R5 frame matching** - Quake III timedemo + `wait 400`; V1 decides.
- **R6 mislabelled evidence** - every prediction says it is one; a cfg 7 read-back is
  never used as a merge check.
- **R7 transfer** - ~6 MB per 1024x768 cell (read-back + chip file); every file
  checked by CRC-32 before the remote copy goes.

## Tests (host, all green)

- `tests/native/test_h5_aadump.c` (18): the switches parse strictly (REGS unset = 0);
  OFF unless both switches, at every shape; every refusal on its own (REGS >= 1 without
  the gate, `ENVELOPE_OFF` without `ATTENDED`, attended alone not lifting the
  envelope, `swap:<n>` unattended); a running scaler (`h5AadScalerWhyNot`); the proven shapes; the
  precondition accepts exactly `.124`'s traced values for cfg 6/7/8 and refuses every
  one-field change (READ_EN off on chip 0/1 named), garbage included; the stock rows =
  gpci.c's strings through GLIDE_34GETENV (and `.124`'s traced aaCtrl words), the Q4
  rows = r08 7.3 for both origins; a field's string parses back through
  GLIDE_34GETENV for all 128 fields; the sample check; the copy's loads (one per
  pixel, rows bottom-up, every address once, file top-down); names, CRC-32 (zlib's
  check value), the JSON writer, the disk estimate.
- `tests/native/test_aaf_scanout_model.c` (6): the DDA at Glide's phase at every 1X
  extent, the half weight, the plain 0x40000 drift; the bilinear variants; the merge
  and the 7-bit CLUT; impulses (1/4 point, 1/16 filtered); the REGISTER columns give
  r08's 1-D taps, centred; cfg 6's read merge.
- `tests/python/test_h5_glide_aadump.py` (38): pin == fork; vendored patch == branch;
  off = 1addbe8 call for call (every added line marked, every statement guarded);
  hook places and order; plain getenv; the forbidden switches; no register write (the
  only unlocks give a READ lock back); the lock trigger = the ICD's lock
  (cross-checked with fxdd.c); precondition before the copy, registers after the
  unlock, a close without hardware; **the guard** (first in the lock hook, READ locks
  only, set by every unsafe finding, cleared by the close); the slaves' registers
  behind the gate, one flushed line per register; the drawn origin; nothing newly
  imported; no getenv after the init; the evidence DLL's md5/tables/SSE2; this note.
- `tests/python/test_aaf_scanout.py` (41): synthetic dumps in the Glide's format -
  stock / Q4 sharper / Q4 smoother end to end = an independent numpy reference and
  within quantisation of r08's continuous kernel (a wrong neighbour or the wrong
  feeder is caught); the numpy model = the C reference on random frames (every
  variant, identity and real ramps); matching by field; as-dumped from a `vcrctl
  aafilter` JSON; what-if labels; V4 pass / fail with the band map, and refused on
  another colour-buffer count or clip; V1/V2, file consistency, V0 per cell; **the D7
  and D6 rounds as `dump_cells` makes them** (each cell's clip, its TGA, the a1 cells)
  end to end; the review's three reproductions; V2b / V2c (identical frames, a
  mirrored axis); a register not read; the gamma with `--regs`; the vertical ghosts;
  every refusal.
- `tests/python/test_v56k_aa_round.py` (the dump lane, 14): jitter strings round-trip;
  the cells (`all` includes a1); both switches in every cell, `ATTENDED` only for
  REGS=2 / the envelope; the refusals; the per-cfg, per-level ledger; the Diag kill
  switch and slave-register gate; the ledger written only by a clean attended round;
  the command line (`--dump-proven` without its row, a 20-cell dry run at REGS 0);
  leftovers (refused, deleted, the user's kept); the cell log verdict; the
  downloaded-file check; the runner's order; `v56k_shots.py --cvar`.
- `tests/python/test_h5_glide_aafilter.py` now reads the AAF layer of a clone that
  carries this branch (the dump's marked lines and regions stripped), so it checks
  exactly what it checked on `1addbe8`.
