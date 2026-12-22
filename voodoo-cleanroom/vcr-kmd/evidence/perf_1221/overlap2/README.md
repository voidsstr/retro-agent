# glidelab overlap, second sweep: the CPU's actual lead over the V5 6000's bus (2026-12-22)

Clean-room lane, `.124`. Queue step `run_overlap2.sh`.

## Result (2026-12-22 11:57-12:03, `.124`): the lead is 940 B

- **The CPU runs about 940 B ahead of the bus: 4.1 us of bus time.** That holds for every group
  size and for 1 chip and 4.
  - For groups from 1.8 KB to 28 KB with 8-100 us spins, the hidden time is 3.78-4.14 us in both
    sessions. The median is 4.07 us, or 937-938 B.
  - The largest groups (57 KB and 172 KB) scatter more, 2.4-4.7 us. Each group runs 250-750 us, so
    each reading carries more timer noise, but their medians (3.8 and 4.3 us) sit on the same level.
  - One chip and four agree, so the lead belongs to the path from the CPU to the bridge, not to the
    chips. Where the 940 B sit is not measured: write-combining buffers, the northbridge, the HiNT
    bridge, the VSA-100's PCI interface.
- **The checks hold.**
  - The TSC reads 2004.54-2004.55 MHz in both sessions.
  - Each spin lands within 0.23 us of its target at cfg 0, and within 0.45 us at cfg 5.
  - The combined time is never more than 0.18 % below the slower of its two parts.
  - The bus runs 230.2-230.8 MB/s (0.485-0.487 us a triangle).

| group K (bytes) | hidden us at S = 0 / 2 / 4 / 8 / 16 / 32 / 64 / 100, cfg 0 | cfg 5 |
|---|---|---|
| 16 (1.8 KB) | 0.00 / 2.03 / 3.99 / 4.10 / 4.02 / 4.07 / 4.07 / 4.08 | 0.01 / 2.04 / 4.01 / 4.11 / 4.10 / 4.07 / 4.11 / 4.07 |
| 64 (7 KB) | 0.01 / 1.97 / 3.95 / 4.04 / 4.06 / 4.07 / 4.02 / 4.08 | 0.02 / 1.99 / 3.97 / 4.05 / 4.04 / 4.05 / 4.05 / 4.09 |
| 256 (28 KB) | 0.04 / 2.15 / 4.10 / 4.14 / 4.11 / 3.95 / 4.12 / 3.98 | 0.07 / 1.89 / 4.00 / 3.96 / 4.08 / 4.09 / 4.05 / 3.91 |
| 1536 (168 KB) | 0.20 / 0.74 / 3.77 / 2.95 / 3.96 / 3.76 / 3.61 / 3.18 | 0.44 / 1.78 / 3.74 / 4.38 / 2.41 / 4.72 / 3.28 / 4.51 |

Every cell is in `overlap2.jsonl`; `c0_sys.log` and `c5_sys.log` print the same table.

**What it means for the FIFO interleave** (`docs/research/v5-1221/host-fifo.md` §5):
- **The CPU can hide at most about 4.1 us of bus time after each burst of FIFO writes.**
- **A software bus master** (a shadow FIFO trickled into the card) must split the frame's writes
  into slices of at most about 940 B, each followed by at least 4.1 us of CPU work that does not
  touch the bus.
  - Hiding all of RtCW's 2.66 ms stall per frame takes at least 650 such slices.
  - RtCW's frame holds about 6.4 ms of CPU work outside our Glide (`../rtmodes/`). That is room for
    about 1,500 gaps, but only if the trickle points fall evenly through it. The step-0
    FIFO-session trace measures whether they do.
  - A larger slice gains nothing: the CPU stalls on the excess.
- **Fused emission** can hide at most its own per-vertex work, about 1 ms a frame in RtCW.
- **The box was left as found:** system32 Glide `d2c099dc`, ICD `aa5b20e2`, no game-local Glide, AA
  value 5 (`box_state_after.txt`, `local_glides_after.txt`, `aa_after.txt`).

The first sweep (`../overlap/README.md`) found the lead **at least 920 B**: the 1.8 KB and 3.5 KB groups
hid its whole 4 us spin, the longest it had. This sweep's groups are always bigger than any lead that
sweep allows (1.8 KB to 168 KB), and its spins (up to 100 us, about 23 KB of bus time) outlast it. In
each group the CPU stalls until only the lead is left, and the lead then drains during the spin. So
`hidden_bytes` levels off **at the lead**, and no longer at the spin's length.

| | |
|---|---|
| K | 16, 32, 64, 128, 256, 512, 1536 triangles a group (112 B each with RtCW's vertex) |
| S | 0, 2, 4, 8, 16, 32, 64, 100 us of register-only spin after each group |
| rounds | 5 x 30 batches of 1536 triangles. `glidelab_run.py` bounds the work at 54.7 s against its 180 s timeout, and its refusal checks pass these arguments. |
| sessions | `c0_sys` (cfg 0, one chip) and `c5_sys` (cfg 5, four chips), both with the system32 Glide 094g `d2c099dc`; nothing staged |
| build | the first sweep's committed `glidelab_overlap_b736d0ba.exe`, checked by md5 |

**Why no 094i row.** The lead belongs to the CPU, the northbridge and the bridge, not to the Glide. In
the first sweep, the 094i row agreed with the system Glide within 0.05 us.

## How to read it

- **The lead.** For each K, read `hidden_bytes` as S grows. Below the lead, it follows S x 230 B/us; at
  the lead it stops growing. The lead is that level, read at the largest K.
- **Large K and S = 0** repeats tris's bus rate: about 0.486 us a triangle.
- **One more prediction:** comb ≈ tri + S - lead/BW once S exceeds lead/BW.
- **The first sweep's sanity checks apply unchanged:** TSC, spins alone, `comb` ≥ max(`tri`, `spin`).

Its result decides how large a slice the software "bus master" (design (b) in `../overlap/README.md`)
could trickle per Glide entry, and how much of each draw's tail game code between draws already hides.
