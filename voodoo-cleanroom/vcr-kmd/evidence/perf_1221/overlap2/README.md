# glidelab overlap, second sweep: the CPU's actual lead over the V5 6000's bus (2026-12-22)

Clean-room lane, `.124`. Queue step `run_overlap2.sh`.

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
