# h5 Glide 094i on the V5 6000: the no-AA release gate (clean-room lane, 2026-12-21)

**Result: 094i passes both gates.** Without AA, Serious Sam TSE gains 6.3 %, consistently in all
three pairs. RtCW at 16 bpp gains 5.7 %. Quake III 16-bit gains 1.1 % and DOOM 3 1.7 %. No title is
slower. With AA (2x, 4x, 8x; below) every title reads the same in both arms: AA is fill-bound, and
094i's changes are on the CPU side. `.124`'s system32 Glide stays 0.94g C (`d2c099dc`) until the
deploy (`../deploy0104/`) is run; making it system32's Glide is the user's call.

## Correction (2026-12-22): the UE1 rows compared 0.94g with 0.94g

- **Under UT99, Unreal Gold and Deus Ex, both arms ran 0.94g (`d2c099dc`).**
  - Those titles reach Glide 3 through system32's `glide2x.dll`, our g2on3.
  - g2on3 loads its Glide 3 by full path: `FX_G2ON3_GLIDE3` if set, else the copy beside itself in
    system32 (`g2on3.c` `g3_open`). It never looks in the game's folder, by design, so a game-local
    nGlide cannot capture it.
  - So the 094i staged in each game's `System\` was never loaded. The md5 the bench printed for those
    cells is the file it staged, not the file the game loaded.
- **Found by** `../ue1prof2/`'s own module check: in its UT round, `glide3x.dll` came from system32,
  md5 `d2c099dc`.
- **What it changes:**
  - The UT99, Unreal Gold and Deus Ex rows in the no-AA table, and UT99's cfg 7 and cfg 8 rows,
    measure one DLL against itself.
  - Deus Ex's 133.0 against 139.9 is therefore that title's run-to-run noise.
  - "the UE1 titles ... do not move" is not a result. **094i has never run under a UE1 title.**
- **Every other row stands.** The ICD imports Glide 3 by name, so the copy beside the exe wins. The
  profiles' `# mod` lines confirm 094i under RtCW and TSE (`../rtmodes/`, `../tsestk2/`).
- **Next:** `../ue1gate/` measures the UE1 rows with `FX_G2ON3_GLIDE3` pointing at the staged copy,
  and checks g2on3's own log in every cell. Until it runs, the only UE1 check before a deploy is
  `../deploy0104/`'s smoke round: one `ut99:glide` cell, with a floor 3 % under 0.94g's lowest A.

## The candidate

| | |
|---|---|
| what | 0.94g plus three changes: TLSFAST (the TLS fast path), ENV-ONCE (`FX_GLIDE_A0_READ_ABORT` read once instead of four registry walks per LFB read lock) and TRILIST (independent triangles as one packet) |
| fork | `voidsstr/retro3dfx-glide` branch `retro3dfx-094i`, `2b5366c` (merge of `retro3dfx-094g-trilist` into 094h = 0.94g + TLSFAST + ENV-ONCE) |
| C build | `glide3x_h5_094i_c_877684c2.dll` (the one gated here) |
| asm build | `glide3x_h5_094i_x86_12dc3edb.dll` (not gated) |
| DLLs | the C build is committed here (`deploy0104`'s candidate); the asm build is not |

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

## The AA gate (2026-12-21 18:10-19:42)

`run_gate_aa.sh`: one clean `safe-reboot.py` boot per setting through `v56k_aa_round.py`
(`Diag\SliAA` armed and read back for that round only, disarmed with cfg 5 afterwards; the ring is
in `round_aa*/ring_cfg*.txt`). A = system32's 0.94g (`d2c099dc`), B = 094i (`877684c2`) beside the
exe, a warm-up then a1 b1 a2 b2 per title. Cells: `cells_094i_aa_cfg{7,6,8}.json`, logs
`round_aa{7,6,8}.log` and `round_aa*/`. **Every A cell's log names `glide3x.dll md5 d2c099dc` and
every B cell's `877684c2`.** After the last round the box was as found (`run_gate_aa.log`: no
game-local Glide, ICD `aa5b20e2` in system32 and both game folders).

| setting | title | mode | A (0.94g) | B (094i) |
|---|---|---|---|---|
| cfg 7 (4x) | Quake III, demo four | 1024x768x32 | 32.8 / 32.8 | 32.9 / 32.9 |
| cfg 7 (4x) | UT99 (436, Glide) | 1024x768x16 | 43.1 / 43.0 | 43.1 / 42.9 |
| cfg 7 (4x) | Quake II | 1024x768x32 | 51.5 / 51.5 | 51.5 / 51.5 |
| cfg 7 (4x) | CS 1.6 | 1024x768x32 | 37.0 / 44.4 | 42.6 / 47.4 |
| cfg 6 (2x) | Quake II | 1024x768x32 | 89.4 / 89.5 | 89.5 / 89.5 |
| cfg 8 (8x) | Quake III, demo four | 1024x768x32 | 12.9 / 12.9 | 12.9 / 12.9 |
| cfg 8 (8x) | UT99 (436, Glide) | 1024x768x16 | 24.3 / 24.4 | 24.4 / 24.4 |
| cfg 8 (8x) | Quake II | 1024x768x32 | 20.3 / 20.3 | 20.3 / 20.3 |

- **CS 1.6 says nothing here.** Its cells climbed with run order (warm-up 32.4, then 37.0, 42.6,
  44.4, 47.4), as in every round on this box; only the other titles' interleaved pairs count.
- The warm-ups read like their title's A arm (Quake III 32.8 at 4x and 12.9 at 8x, UT99 43.2 and
  24.4, Quake II 51.3, 89.0 and 20.3).

