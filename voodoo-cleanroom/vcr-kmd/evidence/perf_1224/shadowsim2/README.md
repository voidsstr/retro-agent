# shadowsim2: the shadow FIFO model re-calibrated on what P1 measured

Clean-room lane, V5 6000 on `.124`, 2026-12-24. **Host only**: nothing here talks to a box. The Glide fork is
read with `git show 7b4d28e:...` and is not changed. The question comes from P1's "Next"
([`../../perf_1223/glide094m_shadow/README.md`](../../perf_1223/glide094m_shadow/README.md)) and the design's
§7.4 ([`docs/research/v5-1222/shadow-fifo.md`](../../../../docs/research/v5-1222/shadow-fifo.md)):
**P1's mirror cost 3-14 %. With that cost measured, does the simulator still predict at least +3 % for RtCW with
the ICD's real sites?** If yes, P2/P3 may be built. If no, the line closes.

Tags: **[V]** checked against data or code (a file, a replay, a test); **[I]** inferred. A parameter is
**MEASURED** (ringcost on `.124`), **FITTED** (solved here from P1's measured arms) or **ASSUMED**. A fitted
value is never called measured.

| file | what |
|---|---|
| `shadowsim2.py` | the re-calibration. It loads P0's `../../perf_1222/shadowsim/shadowsim.py` (md5 `4996dc6f`, unchanged) and uses its trace reader, TODAY model, bus, removed stall, drains, MakeRoom, read waits and lock count. It adds P1's two modes as built, the FIFO wrap, the cost terms P1 constrains, the calibrations, the predictions and the decision. `all` writes `results/`; `sens` writes `results/sensitivity.*`; `replay` replays one trace |
| `mutate2.py` | breaks one rule at a time in a copy of `shadowsim2.py` and runs the test against it (table at the end) |
| `results/report.txt` | the whole run: P1's arms, every calibration cell by cell, the cross-checks, every prediction, the decision |
| `results/shadowsim2.json`, `cells.csv`, `predictions.csv` | the same, as data |
| `results/sensitivity.txt`, `.json` | what would turn the decision |
| `tests/python/test_shadowsim2.py` | the true-source test: 16 tests, about 3 s. 13 are synthetic; 3 run on the real traces and skip loudly without them |

## Result: GO for P2/P3, with the aliased mirror only (2026-12-24)

RtCW 1024x768x16. Frame-rate change against direct mode; FIFOSTAT's hook is taken out of both frames:

| RtCW 16-bit | aliased mirror (64 KB, mapped 17 times) | plain mirror (1 MB) |
|---|---|---|
| P2: Glide's own room checks | +7.0 % (+4.4 to +7.3) | +1.8 % (-1.0 to +2.1) |
| **P3, sparse ICD sites (the decision)** | **+11.4 % (+7.8 to +11.8): GO** | +1.7 % (-1.1 to +2.1): NO-GO |
| P3, spread 2/4/8 us | +11.3 to +11.5 % | +1.7 to +1.8 % |

The central figure is calibration A. The range covers the 16 other calibrations, A-call excepted (below). Its low
end, +7.8 %, is A-joint with RtCW's mode-3 arm one standard error faster (A-joint-rt3+). A-call gives +2.8 % sparse
and +1.5 % P2. P0's own terms gave +14.2 % [V `results/report.txt` §4-5].

- **The rule** (§7.4, P1's "Next"): GO only if RtCW is still predicted at +3 % or more with the ICD's real sites.
  The traces have no marks, so the real sites are the sparse placement. **Central: +11.4 %. GO** [V].
- **Only with the aliased mirror.** The plain mirror is NO-GO under every calibration. Its measured misses
  (2.64 cycles a byte, ringcost) cost about 0.9 ms a RtCW frame [V].
- **RtCW is the only title that gains.** Quake III 16-bit, TSE and UT stay between -1.6 and +1.6 % with the
  aliased mirror, and lose 2.4 to 6.2 % with the plain one (P2 and sparse, every calibration but A-call; table
  below) [V].
- **What the GO rests on** [I]:
  - P2's trickle needs no fence per slice (§5.3). With a fence after every slice, RtCW sparse falls to -7.2 %
    (A) or -5.8 % (A-joint): the trickle would then wait on the bus at every slice, as mode 3 does
    (`results/sensitivity.txt`) [V replay].
  - A copy call costs well under 699 cycles. That is the copy-call cost at which RtCW sparse falls to +3 % with
    the central values (P2: 513) [V `sens`]. h5sfCopy is a short loop with no locked instruction [V source], and
    ringcost's slices cost about 12 cycles a call [V]. A-call's fitted 727 cycles lies past that line, which is
    why it alone is below +3 %.
  - The per-byte cost cb stays under 2.85 cycles a byte (the fitted 0.583, 4.9 times) [V `sens`].
  - The card can take the extra commands: RtCW's MakeRoom waits are 0.12 ms a frame today. AmigaMerlin with
    Wicked3D runs RtCW 1024x768x16 at 117.9 fps on `.124` (`perf_1205/TARGETS.md`), and the central +11.4 % is
    113.5 fps.
  - The RtCW trace stands for P1's RtCW cell. Their texture settings differ (below).

## Why P1 read "6-11 times the simulator"

**That "bound" was not a model of P1's modes** [V]. P1's speed table compared its arms with P0's aliased **P2**
row: the copy's issue time plus the misses, 0.184 + 0.007 ms on RtCW's 9.977 ms (-1.9 %), and 0.071 + 0.003 ms on
Quake III's 6.536 ms (-1.1 %) (`speed.txt`). It kept P2's trickle and P2's overlap with the bus. **Mode 2 has
neither** [V source]:

- **Mode 2** (`FX_GLIDE_SHADOWFIFO=2`) never trickles. It copies the WHOLE backlog when a room check finds more
  than the 16 KB cap. The copy runs 16 times faster than the bus (3746 against 230 MB/s), so the CPU waits for the
  bus through almost all of every cap copy. In direct mode most of that bus time hid under Glide's own packing
  [I: P0's TODAY model, which passes its self-check on both traces].
- **Mode 3** drains every packet as it ends: one copy and one **locked `xchg`** (`H5SF_CARD_FENCE`, h5shadowx.h)
  per packet, about 2,900 a RtCW frame. P0 had no cost for a fence.

**P0's own machinery, run on P1's modes with no new term, already predicts most of mode 2** [V, `report.txt` §1]:

| cell | P0's terms only | measured (P1) | what the replay says the frame paid |
|---|---|---|---|
| RtCW m2 | -11.95 % | -13.88 +- 0.41 % | +1.32 ms: 1.576 ms of stall removed, 2.636 ms of bus waited out in 40.6 cap copies a frame, 0.184 copy, 0.050 room hook |
| Quake III m2 | -11.41 % | -12.24 +- 0.09 % | +0.82 ms: 0.302 removed, 1.014 bus waited out in 15.4 cap copies |
| RtCW m3 | **+0.87 %** | -6.56 +- 0.88 % | -0.08 ms: no fence cost, so draining every packet looks free |
| Quake III m3 | **-1.25 %** | -7.40 +- 0.08 % | +0.08 ms |

So the "6-11 times" splits into three parts:
- **Mode 2: a comparison error, not a model error.** P0's terms, mostly the serialized cap copy, are 86 % (RtCW)
  and 93 % (Quake III) of the measured cost. The rest, 1.9 and 0.8 pp, is the per-byte term cb below [FITTED].
- **Mode 3: a missing term.** P0's terms leave 7.4 pp (RtCW) and 6.2 pp (Quake III) unexplained. cb takes about
  2 and 1 pp of that, the copy call's assumed 34.9 cycles 0.05 and 0.03 ms a frame, and the fence's wait on the
  bus the rest [FITTED].
- **For P2 and P3**, which do not fence per slice (§5.3), the fence matters only at the sync points, the wraps and
  the cap: freeing every fence moves RtCW sparse by 0.06 pp. Of the 2.8 pp between P0's +14.2 % and A's +11.4 %,
  cb takes 2.2, the assumed 34.9-cycle copy call 0.5, and the fences and the wraps 0.1 together [V `sens`].

## The calibration (central: A)

Each term is fitted per title, then the titles' mean is used. Two rounds, because cb and qf interact. The traced
cells are RtCW x16 (`fifostat_rt_fs.bin`) and Quake III x16 (`fifostat_q3_fs.bin`). Their md5s match the archive's
`MD5SUMS` [V].

| value | central (A) | per title | how | label |
|---|---|---|---|---|
| `cb`, cycles a byte through the mirror (over ringcost's misses and copy) | **0.583** | RtCW 0.689, Quake III 0.478 | solved on mode 2 | FITTED |
| `qf`, the queue left when a fence ends (a fence waits for the bus to drain to it) | **125.1 B** | RtCW 138.2, Quake III 112.1 | solved on mode 3 | FITTED |
| the copy call's own cost | 34.9 cycles | | ringcost's site-check stand-in | ASSUMED |
| misses: aliased / plain | 0.0195 / 2.6394 cycles a byte | | ringcost `costs.json` (md5 `61b994d3`) | MEASURED |
| copy | 3746.4 MB/s | | ringcost, cached to cached (the write-combined destination was refused) | MEASURED |
| bus | 230 MB/s, lead 940 B | | P0's TODAY fit; self-check PASS on both traces | FITTED (P0) |

**Every traced P1 cell, predicted against measured** (tolerance 1 point, design §9.2) [V `results/cells.csv`]:

| cell | measured | predicted (A) | error | leave-one-out (the other title's values) |
|---|---|---|---|---|
| RtCW m2 | -13.88 +- 0.41 % | -13.60 % | +0.28 pp | -13.32 % (+0.56) |
| RtCW m3 | -6.56 +- 0.88 % | -7.20 % | -0.64 pp | -7.59 % (-1.03) |
| Quake III m2 | -12.24 +- 0.09 % | -12.41 % | -0.17 pp | -12.58 % (-0.34) |
| Quake III m3 | -7.40 +- 0.08 % | -6.98 % | +0.43 pp | -6.75 % (+0.65) |

**Worst error 0.64 pp: within the tolerance.** The replay's counts agree with P1's own logs. A log covers the
whole run, loading included, over the demo's frames, so it reads high [V §3]:

| cell | cap copies a frame | packet drains | wraps | fences |
|---|---|---|---|---|
| RtCW m2 | 40.6 (log 48.5) | 0 (0) | 0.66 (0.79) | 6.6 (6.9) |
| RtCW m3 | 0 (0) | 2,871 (3,181) | 0.66 (0.79) | 2,872 (3,182) |
| Quake III m2 | 15.4 (15.2) | 0 (0) | 0.26 (0.25) | 3.1 (3.2) |
| Quake III m3 | 0 (0) | 1,719 (1,777) | 0.26 (0.25) | 1,719 (1,777) |

The RtCW log's bytes agree too [I]. 348.1 MB a run against 421 x 694 KB = 292.3 MB a demo. The 56 MB difference
is about 80 frames: the 75-98 frames before the demo (`perf_1222/glide094l_fifostat`).

**The untraced cells cannot be replayed.** For Counter-Strike, Quake II and Quake III x32, `report.txt` §3 gives
mode 3's net change per packet drain (1/fps_m3 - 1/fps_m0 over the log's drains). Counter-Strike: 552 cycles;
Quake II: 209; Quake III x32: 250; Quake III x16: 584 (the replay, the same way: 559); RtCW: 434 (replay: 528).
Quake II and Quake III x32 pay less than half of what the CPU-bound cells pay. That fits a card-bound title hiding
the CPU's extra work (design §7.2) [I]. Those cells are no test of the model.

**What the fitted values mean** [I]:
- **A fence waits on the bus.** A fixed cost per packet would have to be 835 cycles in RtCW and 540 in Quake
  III. Their mean (A-f0: 688) misses RtCW's mode 3 by +1.17 pp and Quake III's by -1.37 pp [V]. A fence that
  waits until the bus has drained to qf bytes needs 138 B and 112 B, and the mean fits both. A locked
  instruction must drain the write-combining buffers. When the posted-write path is full, that waits on PCI. So
  mode 3 serializes the CPU with the bus at every packet: in the replay, RtCW's fences average 1,283 cycles.
- **cb is 0.48-0.69 cycles a byte.** That is about 0.2 ms a RtCW frame. It is 25-35 times ringcost's warm aliased
  miss cost, and 4-6 times its polluted one (0.123). It is the size of the copy's own issue cost (0.535 cycles a
  byte at 3746 MB/s). A likely reading is the 64 KB aliased mirror, the size of the Athlon's L1 data cache,
  evicting the game's own data. P1 cannot tell what it is. Every P2/P3 prediction pays it on every byte.

## The other calibrations: the sensitivity

Each row refits on P1's arms with one assumption changed. "Within" means all four traced cells within 1 point of
that row's own targets. RtCW is sparse with the aliased mirror unless marked [V `report.txt` §2, §4-5]:

| calibration | what changes | fitted | worst cell | RtCW P2 | **RtCW sparse** | plain sparse |
|---|---|---|---|---|---|---|
| **A** (central) | | cb 0.583, qf 125.1 | 0.64 within | +7.0 % | **+11.4 %** | +1.7 % |
| A-f0 | a fence costs a fixed f0 | cb 0.608, f0 688 | 1.37 OUTSIDE | +7.0 % | +11.4 % | +1.6 % |
| A-call | EXTREME: all of mode 3's per-packet cost is the copy call; fences free | cb 0.569, call 727 | 1.37 OUTSIDE | +1.5 % | **+2.8 %** | -5.2 % |
| A-call150 | a copy call costs 150 cycles (ASSUMED) | cb 0.577, qf 161.9 | 0.28 within | +6.0 % | +9.8 % | +0.4 % |
| A-joint | the call/fence split both titles agree on | cb 0.575, call 198.9, qf 181.3 | 0.28 within | +5.6 % | +9.1 % | -0.1 % |
| A-joint-rt3+ | A-joint, RtCW's mode 3 + 1 SE (less cost) | cb 0.572, call 301.4, qf 268.0 | 0.28 within | +4.7 % | **+7.8 %** | -1.1 % |
| A-joint-rt3- | A-joint, RtCW's mode 3 - 1 SE (more cost) | cb 0.579, call 111.5, qf 138.3 | 0.28 within | +6.4 % | +10.3 % | +0.8 % |
| A-fsb | a copy into write-combined memory at 2133 MB/s | cb 0.584, qf 128.2 | 0.57 within | +6.2 % | +9.8 % | +0.2 % |
| A-room0 | P1's room hook and P2's site check free | cb 0.768, qf 124.5 | 0.79 within | +7.3 % | +11.6 % | +1.7 % |
| A-nowrap | no wrap drains (P0's model) | cb 0.578, qf 124.8 | 0.64 within | +7.1 % | +11.5 % | +1.7 % |
| A-gpu | P1's slower frames absorbed direct mode's MakeRoom waits | cb 0.805, qf 124.1 | 0.60 within | +6.7 % | +10.6 % | +0.9 % |
| A-busLo | the bus 226.5 MB/s, lead 1034 B (TODAY re-modelled: PASS on both) | cb 0.514, qf 125.9 | 0.61 within | +6.9 % | +11.8 % | +2.1 % |
| A-busHi | the bus 233.5 MB/s, lead 893 B (PASS on both) | cb 0.681, qf 125.7 | 0.66 within | +7.1 % | +11.1 % | +1.3 % |
| B | the stall removed is TODAY's modelled one, not the measured one | cb 0.485, qf 162.2 | 1.66 OUTSIDE | +4.4 % | +9.1 % | -0.2 % |
| B-f0 | B with a fixed fence cost | cb 0.509, f0 580 | 0.78 within | +4.5 % | +9.0 % | -0.2 % |
| A+se | the arms + 1 standard error (less cost) | cb 0.480, qf 130.7 | 0.96 within | +7.1 % | +11.8 % | +2.1 % |
| A-se | the arms - 1 standard error (more cost) | cb 0.688, qf 120.9 | 0.41 within | +6.8 % | +11.0 % | +1.3 % |
| A-own | each title with its own cb and qf | RtCW cb 0.689, qf 138.2 | | +6.8 % | +11.0 % | +1.3 % |
| P0's terms | cb 0, fences and the copy call free, no wraps (P0's convention: +13.8 %) | | | +8.2 % | +14.2 % | |

- **The bus.** With the lead held at 940 B, moving R by 1 % fails TODAY's self-check on one trace, and by 5 % on
  both. R and L trade off along a ridge, and A-busLo and A-busHi are points on it that pass on both traces
  [V `sensitivity.txt`, `report.txt` §2].
- **RtCW's mode 3 is the loosest cell** (+-0.88 pp; the other three are within +-0.41). A-joint's split moves
  with it. A faster measured mode 3 leaves less for the fences, so more of the per-packet cost lands on the copy
  call, which P2 pays at every copy: 301 cycles and +7.8 % at +1 SE, 111 cycles and +10.3 % at -1 SE [V
  `report.txt` §2]. A, which charges the fence, moves 0.4 pp with all four arms at +-1 SE (A+se, A-se).
- **Why A-call is left out of the range** [I]. It puts all of mode 3's ~727 cycles a packet into `h5sfCopy`'s call
  and none into the fence. `h5sfCopy` is an unrolled 8-dword loop plus a remainder, and it fences only every
  fence-limit dwords [V `git show 7b4d28e:glide3x/h5/glide3/src/h5shadowx.h`]. ringcost's slice copies have an
  intercept of about 12 cycles [V `../../perf_1222/ringcost`]. The locked `xchg` is the one instruction in a
  mode-3 drain that can cost hundreds of cycles. A-call also misses the cells by 1.37 pp. **A-joint is the
  pessimistic honest split.** It is the one split for which both titles' fences agree, and it charges all 199
  cycles to the call (301 with RtCW's mode 3 one SE faster). So P2's trickle pays them at every copy, even if
  they belong to the fence.

## Predictions per title

P2 = Glide's room checks only; P3 = P2 plus the sparse ICD sites. Central A, with the range over A-f0, A-call150,
A-joint and B. The A-call extreme is in brackets [V `results/predictions.csv`]:

| title (self-check) | ICD share | aliased P2 | **aliased P3 sparse** | plain P2 | plain P3 sparse |
|---|---|---|---|---|---|
| **RtCW 16-bit** (PASS) | 21.6 % (design §7.1) | +7.0 % (+4.4 to +7.0) [+1.5] | **+11.4 % (+9.1 to +11.4) [+2.8]** | +1.8 % (-0.5 to +1.8) [-5.0] | +1.7 % (-0.2 to +1.7) [-5.2] |
| Quake III 16-bit (PASS) | 16.3 % (a candidate, as P0) | +0.8 % (-0.6 to +1.4) [-4.9] | +0.8 % (-0.7 to +1.6) [-5.0] | -4.0 % (-5.3 to -3.3) [-9.2] | -4.1 % (-5.4 to -3.4) [-9.3] |
| Serious Sam TSE 32-bit (PASS) | 22.3 % (design §7.2) | +0.4 % (-0.9 to +0.9) [-5.0] | +0.7 % (-0.8 to +1.3) [-5.0] | -3.3 % (-4.6 to -2.6) [-8.5] | -3.4 % (-4.7 to -2.7) [-8.7] |
| UT 436 via g2on3 (**FAIL**: UNVERIFIED) | 0 (P3 = P2) | +0.7 % (-1.0 to +0.7) [-5.6] | = P2 | -2.4 % (-3.9 to -2.4) [-8.1] | = P2 |
| DOOM 3 | | not predicted: NOTHING TO CHECK, 3.2 KiB a frame. Its traced frames are not its timedemo (P0) | | | |

Quake III was also replayed with the other calibrations. Its lowest is A-joint-rt3+: aliased P2 -1.51 % and sparse
-1.55 %, plain sparse -6.19 % [V `predictions.csv`].

## What would turn the decision (`results/sensitivity.txt`)

RtCW 16-bit, aliased mirror; every other value central (A) [V replays, `results/sensitivity.txt` / `.json`]:

| what changes | P2 | P3 sparse |
|---|---|---|
| nothing (A) | +7.0 % | **+11.4 %** |
| fences free (qf infinite) | +7.1 % | +11.5 % |
| a fence waits for the bus to empty (qf 0) | +7.0 % | +11.4 % |
| cb 0 | +7.8 % | +13.6 % |
| **a fence after every trickle slice** | **-7.0 %** | **-7.2 %** |
| the same with A-joint | -5.7 % | -5.8 % |
| the same, plain mirror (A / A-joint) | -14.4 / -13.0 % | -14.6 / -13.1 % |

Where RtCW falls to +3 %, one value moved, the rest central:

| value | central | P2 at +3 % | sparse at +3 % |
|---|---|---|---|
| the copy call (ASSUMED) | 34.9 cycles | 513 cycles | **699 cycles** |
| cb (FITTED) | 0.583 cycles a byte | 2.65 | **2.85** |

From A back to P0's prediction, one term at a time (sparse): A +11.44 %; cb 0: +13.60; fences free: +13.65; the
copy call free: +14.16; no wraps (P0's terms): +14.22 %.

**So three things could turn the decision, and the fitted fence is not one of them** [I]: a fence per trickle
slice, which §5.3 rules out; a copy call of about 700 cycles, which only A-call reaches; or a per-byte cost about
five times the fitted one.

## What the model does not know

- **Whether the card keeps up** [I]. The model holds the card's consumption at what direct mode showed. RtCW's
  MakeRoom waits are 0.120 ms a frame (Quake III 0.013). A-gpu, which assumes the card absorbed them, still gives
  +10.6 %. The Wicked3D number above says the card can draw this title faster than the predicted 113.5 fps. It
  was another ICD, so the commands differ.
- **The trace and P1's RtCW cell ran different texture settings** [V for P1, I for the trace]. P1's cell set
  `r_textureMode=GL_LINEAR_MIPMAP_NEAREST` and `r_ext_compressed_textures=1` (`cells_rt.json`). The trace
  (`round_rt`, 2026-12-22) set neither, so it ran the bench's RtCW pins: trilinear and uncompressed
  (`scripts/benchmarks/v56k_bench.py`). The frames are close: 9.74 ms traced without the hook, 9.82 ms P1's m0.
  The bytes agree (above). A P2 gate should take its trace and its arms with the same cvars.
- **The wraps' times** [I]. The trace counts wraps per frame but gives no time. They are placed where the frames'
  bytes cross the FIFO's 1,044,480 B, and every counted wrap is placed. Without them (A-nowrap) RtCW moves 0.1 pp.
- **The ICD shares** (21.6 % RtCW, 22.3 % TSE) come from the design's profiles. Quake III's 16.3 % is a candidate
  from an older profile, as P0 used it. The traces have no marks.
- **The GPU-bound titles** (Quake II, Quake III x32, Counter-Strike) have no trace. P3 needs none of them.

## Reproduce

```
cp ~/.retro-fleet/v5-evidence/2026-12-23/fifostat-traces/* <scratch>/traces/   # the archive is read-only
cd voodoo-cleanroom/vcr-kmd/evidence/perf_1224/shadowsim2
python3 -B shadowsim2.py all  --traces <scratch>/traces --out results           # ~19 min (1151 s)
python3 -B shadowsim2.py sens --traces <scratch>/traces --results results       # ~25 s
FIFOSTAT_TRACES=<scratch>/traces python3 -B -m pytest -q tests/python/test_shadowsim2.py   # from the repo root
FIFOSTAT_TRACES=<scratch>/traces python3 -B mutate2.py
```

`all` verifies the traces against `MD5SUMS` and refuses a P0 file that is not md5 `4996dc6f`.

## Tests and mutations

`tests/python/test_shadowsim2.py`, 16 tests:
- 13 synthetic, on gentrace scenes. P1's arms are read as recorded. P2 with the new terms off is P0's
  `model_shadow`, to 1e-12, on three scenes and with sparse and spread sites. Mode 2 never trickles, even when
  given P2's slice, and its cap copies the whole backlog. Mode 3 drains and fences every packet. A fence costs
  f0, or waits for the bus to drain to qf. cb is charged once a byte. A counted wrap is placed and copies the
  lap's tail. The slice-fence switch adds one priced fence per trickle copy, and changes nothing in modes 2 and
  3. The solver finds a root, and says when there is none.
- 3 on the real traces, which **skip loudly** without them. The traces match their md5s. The central calibration
  reproduces all four traced cells within one point, with cb > 0 and a finite qf. P0's terms alone give RtCW
  mode 2 between -13 and -11 %. The committed decision follows from a fresh replay of the central calibration,
  and P0's own RtCW figure (+13.8 %) is reproduced.

`mutate2.py` [V, run 2026-12-24]:

| mutation | the rule broken | caught by |
|---|---|---|
| S1 | mode 2 does not trickle | `test_mode_2_never_trickles_and_its_cap_copies_the_whole_backlog` |
| S2 | mode 3 drains and fences at every packet end | `test_mode_3_drains_and_fences_at_every_packet_end` |
| S3 | cb is charged for every byte through the mirror | `test_cb_is_charged_once_a_byte` |
| S4 | a fence waits for the bus to drain to qf bytes | `test_a_fence_costs_f0_or_waits_for_the_bus_to_drain_to_qf` |
| S5 | a counted wrap copies the lap's tail | `test_a_counted_wrap_is_placed_and_copies_the_laps_tail` |
| S6 | mode 2's cap copies the whole backlog (keep 0) | `test_mode_2_never_trickles_and_its_cap_copies_the_whole_backlog` |
| S7 | FIFOSTAT's hook is taken out of both frames (needs the traces) | `test_the_central_calibration_reproduces_p1_within_one_point` |
| S8 | the stall a shadow mode removes is the session's measured one | `test_p2_with_the_new_terms_off_is_p0s_model_shadow[burst-None]` |
| S9 | the sensitivity run's slice fence follows every trickle copy | `test_the_slice_fence_switch_fences_after_every_trickle_copy_and_nothing_else` |

9 of 9 caught. Two faults in the harness itself came out first:
- The first run called every mutation SURVIVED. The copy in a temporary folder could not find P0's file, so no
  test ever ran. `mutate2.py` now points the copy at the evidence folder (`SHADOWSIM2_EVIDENCE`), and reports a
  copy that does not load as BROKEN.
- S1 then survived. The mode-2 test used P1's slice of 0, so a mode 2 that trickled had nothing to trickle. The
  test now also gives mode 2 P2's slice.
