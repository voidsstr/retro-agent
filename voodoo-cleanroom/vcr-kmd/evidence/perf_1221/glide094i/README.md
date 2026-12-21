# h5 Glide 094i on the V5 6000: the no-AA release gate (clean-room lane, 2026-12-21)

**Result: 094i passes without AA.** Serious Sam TSE gains 6.3 %, consistently in all three pairs.
RtCW at 16 bpp gains 5.7 %. Quake III 16-bit gains 1.1 % and DOOM 3 1.7 %. No title is slower.
The AA gate (cfg 7, 6 and 8, `run_gate_aa.sh`) is queued behind ICD 0.1.104's gate in
`../chain_1221.sh`. `.124`'s system32 Glide stays 0.94g C (`d2c099dc`) until both gates have
passed and the deploy is decided.

## The candidate

| | |
|---|---|
| what | 0.94g plus three changes: TLSFAST (the TLS fast path), ENV-ONCE (`FX_GLIDE_A0_READ_ABORT` read once instead of four registry walks per LFB read lock) and TRILIST (independent triangles as one packet) |
| fork | `voidsstr/retro3dfx-glide` branch `retro3dfx-094i`, `2b5366c` (merge of `retro3dfx-094g-trilist` into 094h = 0.94g + TLSFAST + ENV-ONCE) |
| C build | `glide3x_h5_094i_c_877684c2.dll` (the one gated here) |
| asm build | `glide3x_h5_094i_x86_12dc3edb.dll` (not gated) |
| DLLs | candidates, not committed |

## The run

- **Setup:** one clean `safe-reboot.py` boot, cfg 5 (4 chips, no AA).
- **Arms:** A is the deployed system32 0.94g (`d2c099dc`). B is 094i staged beside each game's exe.
- **Order:** interleaved A/B, after one warm-up per title.
- **Box:** ICD 0.1.100 (`aa5b20e2`) throughout, as system ICD and as Quake II's and Quake III's
  `retrogl.dll`.
- **Files:** script `run_gate.sh`, cells `cells_094i.json`, log `round.log`, per-cell logs
  `round/`.
- **Box state:** before and after in `box_state_*.txt` and `local_glides_*.txt`. The box ended
  as found: no game-local Glide, ICD `aa5b20e2`.

| title | mode | A (0.94g) | B (094i) | B vs A | runs in order |
|---|---|---|---|---|---|
| Serious Sam TSE, Speed preset | 1024x768x32 | 49.0 | 52.1 | **+6.3 %** | a1 48.6, b1 51.4, a2 48.7, b2 52.3, a3 49.7, b3 52.5 |
| RtCW | 1024x768x16 | 95.7 | 101.2 | +5.7 % | a1 97.6, b1 103.9, a2 90.1, b2 103.1, a3 99.5, b3 96.6 |
| Quake III, demo four | 1024x768x16 | 153.2 | 154.8 | +1.1 % | 153.2, 154.9, 153.0, 154.7, 153.4, 154.9 |
| Quake III, demo four | 1024x768x32 | 122.0 | 122.3 | +0.2 % | 122.1, 122.3, 122.0, 122.2, 122.0, 122.3 |
| CS 1.6 | 1024x768x32 | 99.3 | 106.0 | (drifts) | 78.0, 87.4, 101.8, 113.7, 118.2, 116.9 |
| UT99 (436, Glide) | 1024x768x16 | 65.4 | 65.4 | 0 | 65.8, 66.0, 65.2, 65.3, 65.2, 64.8 |
| Quake II | 1024x768x32 | 173.2 | 173.1 | 0 | 173.3, 173.2, 173.2, 173.0 |
| Unreal Gold | 1024x768x16 | 180.4 | 180.1 | 0 | 180.6, 179.9, 180.3, 180.3 |
| Deus Ex | 1024x768x16 | 133.0 | 139.9 | (noisy) | 134.4, 148.9, 131.6, 130.9 |
| DOOM 3, bump on | 640x480x32 | 12.1 | 12.3 | +1.7 % | 12.1, 12.3, 12.1, 12.3 |

**How to read it:**

- **TSE** is the clean result. Each B run beats both A runs around it, and the gain is the one
  ENV-ONCE was built for: TSE reads depth back for its lens flares, and every read lock walked
  the registry four times (`../../perf_1220/stkprof/`).
- **RtCW** has one slow A run (a2 90.1) and one slow B run (b3 96.6). The median pair is +5-6 %,
  in line with TRILIST's +2.3 % plus TLSFAST.
- **CS 1.6** climbs with run order on this 255 MB box, as it always does, so only adjacent pairs
  mean anything. Two pairs are +12 % and one is -1 %. That is not evidence of a regression or of
  a gain.
- **Deus Ex** has one high B run. The other pair is equal.
- **Quake III 32 bpp, Quake II and the UE1 titles** are bound by the card, or by the game, at
  these modes, and do not move.
