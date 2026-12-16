# impl-aafscan - rebuilding the V5 6000's scan-out picture from per-chip sample dumps

Implementation note, 2026-12-16. Clean-room lane (our h5 Glide on our vcr-kmd
kernel driver). **Nothing here has run on silicon yet**: every claim is a read of
the source, a host test, or labelled as expected. It builds on the Quincunx track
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
| `RETRO_GLIDE_AA_DUMP_AT` | `lock:<k>[,<k>]` (the application's k-th ICD-shaped READ lock of the back buffer) or `swap:<n>[,<n>]` (the dump's own ICD-shaped lock at the top of the n-th `grBufferSwap` of the open); at most 4 values | `lock:1` - the engine's screenshot |
| `RETRO_GLIDE_AA_DUMP_MAX` | 1..4 dumps per process | 1 |
| `RETRO_GLIDE_AA_DUMP_REGS` | 0 = the safety reads only; 1 = + the video registers read under AA before; 2 = + never-read ones (`ATTENDED` only) | 1 |
| `RETRO_GLIDE_AA_DUMP_AS` | `own` (chip 0's own sample), or `stock` / `qx_sharp` / `qx_smooth` / `cfg6` `:<0-3>` | `own` |
| `RETRO_GLIDE_AA_DUMP_TAG` | text, recorded in every header | - |
| `RETRO_GLIDE_AA_DUMP_ATTENDED` | `1` lifts the envelope: 16 bpp, > 1024x768, REGS=2 | 0 |
| `Diag\AaDump` (HKLM `...\Services\vcrmp\Diag`, DWORD) | `0` = kill switch, read at every open | absent = allowed |

## What it does, and what it never does

**Arms** (`h5AadArmWhyNot`, at the end of a successful `grSstWinOpenExt`) only when
ALL hold - otherwise one `dump: REFUSED - <why>` line and nothing read: both
switches; `Diag\AaDump` not 0; `Diag\SliAAVendorRecipe` absent or 1;
`FX_GLIDE_SCREENSHOT_KEY` and `FX_GLIDE_A0_READ_ABORT` unset (environment AND glide
keys - both lead to forbidden config writes); no AA resolve filter asked
(`FX_GLIDE_AA_FILTER`: an LFB read never meets a filtered feeder); no temporal AA;
fullscreen, not forced-32-bpp, not 2X video (the master's `vidProcCfg` bit 26 - the
one register read at the open besides the precondition; Glide's own `hwcInitVideo`
and `hwcGammaTable` read it at every open); a proven shape (no multi-chip AA, cfg 6,
7 or 8 on 4 chips); 32 bpp and at most 1024x768 unless attended; the disk has room;
and **the precondition**.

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
own); `swap:<n>` takes the ICD's lock itself (the FIFO writes an ICD glReadPixels
makes, nothing else). **After the lock is released** (REGS >= 1) the 10 video
registers per chip the AAF open reads (`h5AafReadChip`'s), chip 0's
`vidCurrOverlayStartAddr`, every chip's `cfgVideoCtrl0`; REGS=2 adds
`vidMaxRGBDelta`, the slaves' `vidCurrOverlayStartAddr`, `cfgVideoCtrl1/2`,
`cfgSliLfbCtrl`, `cfgSliAAMisc`. A close (it may be DLL_PROCESS_DETACH) touches no
hardware: a capture still pending is written without its registers.

**Never**: a register write of any kind (no MMIO store, no config write, no escape of
its own, no DAC address write; a python test greps the dump for all of them), a read
of a slave's frame, `grLfbReadRegion`, a read of the front buffer, a C runtime
`getenv`/stdio after Glide's init, a new import (WriteFile, VirtualAlloc/Free,
GetFileAttributesA, GetDiskFreeSpaceExA through GetProcAddress - the DLL's import
and export tables equal the AAF build's).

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
| `f<frame>_regs.json` | every register read, the precondition at the open and at the read, Glide's buffer layout, the jitter row and each chip's aaCtrl, the gamma ramp + the DAC shadow `hwcGammaTable` now keeps (`hwcAadDac`: called, V56K DAC fix, dacBase, dacFailed), `SSTH3_OVERLAYMODE` as Glide read it |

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

`--filter stock | qx_sharp | qx_smooth` runs that layout's canonical scaler
(`h5AafScaler`'s words) over the captures carrying its POSITIONS; with no such set it
runs over the stock set and is labelled a **scaler-only what-if**. `as-dumped` takes
every chip's scaler from the registers (the dump's own `f<frame>_regs.json`, or
`--regs` a `vcrctl aafilter` JSON taken during a filtered session - round B's), and
refuses any state it does not cover (2X, chroma, half/interlaced/stereo, H-only or
V-only scaling, a non-half phase, a 16-bit overlay, a merge that is not cfg 7's
`cfgVideoCtrl0` table). For a matched Q4 layout it also writes the V6c
alternatives: `not_latched` (the same positions, all point =
`FX_GLIDE_AA_FILTER_MODE=point`) and `feeder+1` / `feeder-1` (the filtered feeders a
pixel late / early - the ghost A5 excludes).

Outputs (`--out DIR`): `predicted_<filter>.png` (labelled **PREDICTED (model), not
a capture**; a filtered one also **scan-out UNVERIFIED**), `chip<c>_<layout>.png`,
`diff_<filter>_vs_stock.png` (x8), `edge_profiles.json` / `.png` (luma across the
strongest edges, every prediction and every chip buffer), `report.json` (inputs and
their CRCs, the scalers as decoded, the kernel taps and centroid, the assumptions in
play, edge energy, every validation). Exit 0 = every check that ran passed, 1 = one
failed its bound, 2 = the inputs were refused.

## Validation

| check | how | bound | what a pass proves |
|---|---|---|---|
| V0 | `--tga`: the engine's lossless TGA of the same lock (Quake III with `r_ignorehwgamma 1` - the dump cells set it) vs the dump | 0 differing channels | the dump decodes what the engine read |
| V1 | the same cell twice (`stock_k0`, `stock_k0_again`) | byte-identical | the frame is deterministic across processes - without it nothing below holds |
| V2 | chip 0's own sample with no override vs its own string explicit (`stock_k0_explicit`) | byte-identical | the permutation is exact |
| input | a cfg 7 `glide_readback` vs its process's chip file | byte-identical | the file pipeline; NOT a merge check (R6) |
| **V4** | a **cfg 6** `glide_readback` (a `plain` cell in a cfg 6 boot) vs `floor((A'+B')/2)` and `floor((A'+B'+1)/2)`, A'/B' = row 10's samples captured at cfg 7 (`cfg6_A`, `cfg6_B`) | one hypothesis with 0 differing channels, no exclusions (`--tolerance N` relaxes it, the bound stays reported) | against the REAL memory of chips 1-3: they hold what chip 0 renders at their offsets, cfg 6's sample positions, equal weights, the read's rounding. A failure map: band-1 lines only = chips 2/3; edges only = positions; +-1 everywhere = the other rounding; scattered = V1 |
| V5 | cfg 7 stock: `M_stock` from the four stock captures | M in [ideal - 1.5, ideal] by construction | nothing about the analog stage: A1-A5 stay assumptions |
| V6 | Q4: (a) registers - round B's glideaa.log, `vcrctl aafilter`; (b) inputs - the Q4 captures (`q4` set, `FX_GLIDE_AA_CLIP=0`), positions by V3, equivalence by V4; (c) behaviour | (c) only from an external capture of the analog output (a VGA grabber behind a passive splitter, or a camera) compared with the three predictions | without (c) the verdict reads **"registers + inputs verified, scan-out UNVERIFIED"** |

V3 (fitting each sample's position from slanted edges to +-1/32 px) needs a static
target with known edges (a glidelab `aapattern` mode); it is not built yet - the
Quake III frames are matched by timedemo, which V1 checks.

## How to run it on .124 (the lead, attended the first time)

Deploy once - keep `system32\glide3x.dll` (`0fa2da0a`, or the AAF build if deployed)
as the rollback copy; put `vcr-kmd/evidence/perf_1216/aafscan/glide3x_h5_aafscan_*.dll`
in `system32\glide3x.dll`. With no `RETRO_GLIDE_AA_DUMP` it is the AAF build call for
call (and with no `FX_GLIDE_AA_*` the 104fa84 build). Run Round B of impl-quincunx
first: it proves the slave video-register reads the dump's REGS=1 makes.

```bash
# D7: cfg 7, no filter - every sample (stock + Q4 positions + row 10's A/B) and the
# V1/V2 repeats; 16 Quake III captures at 1024x768x32, ~35 s each
python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 7 \
    --aa-dump stock,q4,cfg6 --attended \
    --outdir voodoo-cleanroom/vcr-kmd/evidence/perf_1216/aafscan/d7_cfg7
# D6: cfg 6 - the read-back V4 checks (one cell); --dump-proven once D7 ran clean
python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 6 \
    --aa-dump plain --dump-proven \
    --outdir voodoo-cleanroom/vcr-kmd/evidence/perf_1216/aafscan/d6_cfg6
# the model over both rounds: V4 (exit 1 beyond its bound), V1/V2, the predictions
python3 voodoo-cleanroom/tools/aaf_scanout.py \
    voodoo-cleanroom/vcr-kmd/evidence/perf_1216/aafscan/d7_cfg7/dumps \
    voodoo-cleanroom/vcr-kmd/evidence/perf_1216/aafscan/d6_cfg6/dumps \
    --any-frame --out voodoo-cleanroom/vcr-kmd/evidence/perf_1216/aafscan/model
# Q4 as the filtered session really ran: round B's vcrctl_aaf aafilter output
python3 voodoo-cleanroom/tools/aaf_scanout.py .../d7_cfg7/dumps --filter as-dumped \
    --regs <round B>/vcrctl_aafilter.json --out .../model_roundB
```

Each `--aa-dump` round: safe-reboot, preflight (it also REFUSES a dump name left in a
glide or environment key - `RETRO_GLIDE_AA_*`, `FX_GLIDE_AA{2,4,8}_OFFSET_*`,
`FX_GLIDE_SCREENSHOT_KEY`, `FX_GLIDE_A0_READ_ABORT`, `FX_GLIDE_AA_CLIP` - printing the
`reg delete` line; the control panel's `SSTH3_OVERLAYMODE` is recorded, never
touched), arm `Diag\SliAA`, then per cell: `C:\glideaa.log` deleted, `C:\aadump\<cell>`
made empty (proven), one `v56k_shots.py` capture with the cell's environment
(`--cvar r_ignorehwgamma=1`), the agent PINGed, every file DOWNLOADed with its size
and CRC-32 checked, the remote copy removed (proven), the cell judged by its own
`glideaa.log` (`dump: ARMED` ... `dump: frame F DONE`); the first cell that is not
clean STOPS the round; the disarm tail deletes the dump-only names it finds (a value,
read back); `aaf_scanout.py` runs over `dumps/` into `scanout/`. `--dry-run` prints
every cell's environment. `--aa-dump` with `--aaf FX_GLIDE_AA_FILTER=qx_*` is refused.

**If the box freezes**: power-cycle it, then DOWNLOAD `C:\glideaa.log` and
`C:\glideaa_trace.log` - the last `dump: step:` line names the read (the precondition
config reads, the LFB copy, a register page). Kill: `REGWRITE HKLM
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

## Risks

- **R1 a hard freeze** (the PC dead, the NIC flooding PAUSE frames). The read is the
  proven one; new are: config reads inside the read lock (the precondition), slave
  video-register reads after it, a second pass over the frame. Hence: attended first
  round with FX_GLIDE_TRACE=2, flushed step lines, REGS=2 attended only, never beside
  a filter.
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

- `tests/native/test_h5_aadump.c` (17): the switches parse strictly; OFF unless both
  switches, at every shape; every refusal on its own; the proven shapes; the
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
- `tests/python/test_h5_glide_aadump.py` (35): pin == fork; vendored patch == branch;
  off = 1addbe8 call for call (every added line marked, every statement guarded);
  hook places and order; plain getenv; the forbidden switches; no register write; the
  lock trigger = the ICD's lock (cross-checked with fxdd.c); precondition before the
  copy, registers after the unlock, a close without hardware; nothing newly imported;
  no getenv after the init; the evidence DLL's md5/tables/SSE2; this note.
- `tests/python/test_aaf_scanout.py` (30): synthetic dumps in the Glide's format -
  stock / Q4 sharper / Q4 smoother end to end = an independent numpy reference and
  within quantisation of r08's continuous kernel (a wrong neighbour or the wrong
  feeder is caught); the numpy model = the C reference on random frames (every
  variant, identity and real ramps); matching by field; as-dumped from a `vcrctl
  aafilter` JSON; what-if labels; V4 pass / fail with the band map; V1/V2, input, V0;
  every refusal.
- `tests/python/test_v56k_aa_round.py` (the dump lane, 10): jitter strings round-trip;
  the cells; both switches in every cell; the refusals; leftovers (refused,
  deleted, the user's kept); the cell log verdict; the downloaded-file check; the
  runner's order; `v56k_shots.py --cvar`.
- `tests/python/test_h5_glide_aafilter.py` now reads the AAF layer of a clone that
  carries this branch (the dump's marked lines and regions stripped), so it checks
  exactly what it checked on `1addbe8`.
