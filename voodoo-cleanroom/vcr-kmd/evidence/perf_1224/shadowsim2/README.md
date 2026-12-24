# shadowsim2: the shadow FIFO model re-calibrated on what P1 measured

Clean-room lane, V5 6000 on `.124`, 2026-12-24. **Host only**: nothing here talks to a box. The Glide fork is
read with `git show 7b4d28e:...` and is not changed. The question comes from P1's "Next"
([`../../perf_1223/glide094m_shadow/README.md`](../../perf_1223/glide094m_shadow/README.md)) and the design's
§7.4 ([`docs/research/v5-1222/shadow-fifo.md`](../../../../docs/research/v5-1222/shadow-fifo.md)):
**P1's mirror cost 3-14 %. With that cost measured, does the simulator still predict at least +3 % for RtCW with
the ICD's real sites?** If yes, P2/P3 may be built. If no, the line closes.

Tags: **[V]** checked against data or code (a file, a replay, a test); **[I]** inferred. A parameter is
**MEASURED** (ringcost on `.124`), **FITTED** (solved here from P1's measured arms) or **ASSUMED**. A fitted
value is never called measured. Ranges are labelled:
- **central**: calibration A;
- **within**: the calibrations that reproduce all four traced P1 cells within 1 point of their own targets,
  with every solve converged (`judge()`; 29 of 41);
- **all**: all 41.

| file | what |
|---|---|
| `shadowsim2.py` | the re-calibration. It loads P0's `../../perf_1222/shadowsim/shadowsim.py` (md5 `4996dc6f`, unchanged) and uses its trace reader, TODAY model, bus, removed stall, drains, MakeRoom, read waits and lock count. It adds P1's two modes as built, mode 3 without its fence (m3nf, not built), packet-bounded copies, the FIFO wrap, the cost terms P1 constrains, 41 calibrations, the predictions and the decision. `all` writes `results/`; `sens` writes `results/sensitivity.*`; `replay` replays one trace. `all` and `sens` take `--jobs` |
| `mutate2.py` | breaks one rule at a time in a copy of `shadowsim2.py` and runs the test against it (table at the end) |
| `results/report.txt` | the whole run: P1's arms, every calibration cell by cell, the cross-checks, every prediction, the decision |
| `results/shadowsim2.json`, `cells.csv`, `predictions.csv` | the same, as data |
| `results/sensitivity.txt`, `.json` | the copy-call scan, the discriminators, what would turn the decision |
| `tests/python/test_shadowsim2.py` | the true-source test: 26 tests, about 30 s. 22 run without the traces; 4 need them and skip loudly without them |

## Result: GO by the rule at the central calibration, NOT ROBUST (2026-12-24, after review)

RtCW 1024x768x16. Frame-rate change against direct mode; FIFOSTAT's hook is taken out of both frames
[V `results/report.txt` §4-5]:

| RtCW 16-bit | aliased mirror (64 KB, mapped 17 times) | plain mirror (1 MB) |
|---|---|---|
| P2: Glide's own room checks | central +7.0 %; within -0.4 to +7.3 | central +1.8 %; within -6.1 to +2.1 |
| **P3, sparse ICD sites (the decision)** | **central +11.4 %: GO**; within **+1.3 to +11.8**; all +1.3 to +11.8 | central +1.7 %; within -6.3 to +2.1: NO-GO |
| P2, every copy ending on a packet end (§5.3) | central +5.9 %; within +0.6 to +6.3 | not run |
| P3 sparse, every copy ending on a packet end | central +11.3 %; within +3.0 to +11.6 | not run |
| P3, spread 2/4/8 us | central +11.3 to +11.5 % | central +1.7 to +1.8 % |

- **The rule** (§7.4, the §9.2 P0 row, P1's "Next"): GO if the simulator predicts RtCW P3 at +3 % or more at the
  recorded marks or, without marks, under the sparse placement. The traces have no marks, so §7.4's no-marks
  rule applies and the sparse placement decides [I: the ICD's real sites are unrecorded, P0b]. Central sparse
  +11.4 % [V replay]: **GO** [I].
- **NOT ROBUST** [V `report.txt` §5]. Five calibrations within the tolerance predict less than +3 %: B-call
  +1.9 % (a copy call of 619 cycles), B-call-rt3+ +2.5 % (564), B-call-rt3- +1.3 % (673), B-call-last3 +2.6 %
  (550) and B-joint +2.1 % (601 cycles, qf 889 B). All five remove TODAY's modelled stall (B) and put 550-675
  cycles of mode 3's per-packet cost in the copy call. Their worst cell is 0.78 pp; A's is 0.64 and A-joint's
  0.28 [V]. By the design's 1-point tolerance P1 cannot tell them apart [I].
- **NO-GO needs B and an expensive copy call, both** [V]. Under B with a fixed fence (B-f0, within: 0.78 pp)
  RtCW sparse is +9.0 %. Under A every calibration within the tolerance is GO; the lowest is A-call-rt3+ (a
  671-cycle call) at +3.4 %. Within the tolerance, A gives GO with a copy call of up to 671 cycles and no NO-GO;
  B gives GO up to 412 cycles and NO-GO from 550 (`report.txt` §5).
- **With every copy ending on a packet boundary**, which §5.3 asks of P2 ("P2 must end its trickle on a packet
  boundary, or prove on `.124` that the gap is safe"), every calibration within the tolerance stays at +3.0 % or
  more. The lowest is B-call-rt3- at +3.04 % [V replay]. That clears the line by 0.04 pp, far inside the 1-point
  tolerance, so it does not make the decision robust [I]. A packet-bounded trickle copies less often: 1,354
  copies a RtCW frame against 2,607 (P2, A), and 1,405 against 2,354 under B-call. A call-heavy calibration gains
  from that (B-call P2 +0.05 to +0.91 %). A loses 1 pp, because more bytes wait for the cap copy (133 cap copies a
  frame against 106) [V `replay --pkt-bound`].
- **Only with the aliased mirror.** The plain mirror is NO-GO under every calibration. Its measured misses (2.64
  cycles a byte, ringcost) cost about 0.9 ms a RtCW frame [V].
- **RtCW is the only title that gains.** Quake III 16-bit, aliased sparse: central +0.8 %, within -4.6 to
  +1.6 %. TSE: +0.7 %, within -3.6 to +1.2 %. UT: P2 +0.7 %, within -5.8 to +0.7 % (table below) [V].

**What to do next** [I]:
- **P2 may be built as §9.2's measurement step**, with its trickle ending on packet boundaries (§5.3). Its gate,
  "once the simulator has predicted P1's mode-2 cells within 1 point", is met by all 29 calibrations within the
  tolerance. Under A the errors are +0.28 pp (RtCW) and -0.17 pp (Quake III) [V `cells.csv`].
- **Decide P3's code on P2's RtCW cell.** §9.2 already runs RtCW in P2's gate. With packet-bounded copies the
  central A predicts P2 at +5.9 %, and the five NO-GO calibrations predict +0.6 to +1.2 %. The off arm's spread
  is about 1 %: P1's five mode-0 runs read 100.2-102.7 fps, sd 1.0 fps [V `speed.txt`]. A cell near +6 % confirms
  A. A cell near +1 % says the copy call is expensive, and then P3 sparse would be +3.0 to +4.1 % packet-bounded:
  on the line.
- **Cheaper discriminators.** m3nf is mode 3 without its per-packet fence: one change in P1's drain, not built
  here (the forks are not changed). It predicts RtCW +0.2 % under A and -6.4 to -6.5 % under B-call and B-joint.
  A microbench of `h5sfCopy`'s call into the card's write-combined FIFO, and of the locked `xchg` with stores
  outstanding, would settle the split too. ringcost measured cached to cached only, because the write-combined
  destination was refused.
- **Take more RtCW mode-3 runs, or warm-ups, in the next gate.** P1's five mode-3 runs rise in time order: 92.3,
  94.7, 96.1, 96.3, 96.5 fps. The last three give -5.46 +- 0.44 %, against all five's -6.56 +- 0.88 %. The mode-0
  runs show no such trend: 102.7, 102.0, 100.2, 102.7, 101.7 [V `results.csv` stamps, `report.txt` head].

## What the split is, and why P1 cannot see it

Mode 3 pays one copy call and one locked `xchg` per packet, 2,871 a RtCW frame. P1 therefore measures their
SUM. P2 pays the call at every trickle copy (2,607 a RtCW frame under A) and the fence only at the syncs, the
wraps and the cap (6.6 a frame) [V replay]. **So the split of mode 3's per-packet cost between the call and the
fence decides P2/P3, and P1 constrains only the sum** [I].

| the stall removed | how mode 3's per-packet cost is fitted | within | RtCW sparse |
|---|---|---|---|
| A: the session's measured one | a fence that waits on the bus: qf 138 B (RtCW), 112 (Quake III), the mean 125 | yes (0.64) | +11.4 % |
| A | a fixed fence (A-f0) or the call alone (A-call): 835 / 540 or 874 / 579 cycles, so neither mean fits both titles | no (1.37) | +11.4 / +2.8 % |
| A | a 198.7-cycle call plus a fence with qf 181 B, where both titles' qf agree (A-joint) | yes (0.28) | +9.1 % |
| B: TODAY's modelled one | a fixed fence: 583 / 577 cycles (B-f0) | yes (0.78) | +9.0 % |
| B | the call alone: 622 / 615 cycles (B-call) | yes (0.78) | **+1.9 %** |
| B | a 601.3-cycle call plus a fence with qf 889 B (B-joint) | yes (0.78) | **+2.1 %** |

Under B a fixed cost of about 600 cycles a packet fits both titles. Whether it sits in the fence (GO) or in the
call (NO-GO) is exactly what P1 cannot see [V fits, `report.txt` §2].

**A is the central on physics, not on fit** [I]:
- The stall A removes is the one FIFOSTAT measured in the session: 1.576 ms a RtCW frame and 0.302 ms a Quake III
  frame. B removes TODAY's model of it: 1.403 and 0.342 ms [V].
- A charges the copy call 34.9 cycles. That is ASSUMED: ringcost's measured site check, used as a stand-in.
  `h5sfCopy` is an unrolled loop of plain volatile stores. It fences, with a locked `xchg` through `h5sfFence`,
  only every `fenceLimit` - 1 dwords, and the model prices those as fences [V `git show
  7b4d28e:glide3x/h5/glide3/src/h5shadowx.h`]. ringcost's copy slices cost about 12 cycles a call into a cached
  destination [V `../../perf_1222/ringcost`]. Nothing read or measured supplies 550-675 cycles a call. The locked
  `xchg` is the one instruction in a mode-3 drain that can plausibly cost hundreds of cycles: it must drain the
  write-combining buffers, which waits on PCI when the posted-write path is full [I].
- By fit, P1 does not prefer A: A-joint fits better (0.28 pp), and B-call and B-joint fit as well (0.78) [V].
  Judged against P1's own standard errors instead of the 1-point tolerance, every B calibration misses Quake III's
  mode 2 by 0.48 pp, 5.5 of its SE (0.087). A misses Quake III's mode 3 by 0.43 pp (5.6 SE). The A-joint family,
  A-call150 and A-rt3- fit all four cells within about 2 SE, and all are GO (+7.3 to +11.4 %) [V `cells.csv`].
  That favours A over B only if cb is one cost shared by both titles [I]. Fitted per title, A's titles need 0.69
  and 0.48 cycles a byte, and the B family's 0.18-0.21 (RtCW) and 0.77-0.81 (Quake III) [V `shadowsim2.json`].
- Between 150 and 250 cycles a call, RtCW sparse is +9.8 to +8.4 % under A [V `sensitivity.txt` §1].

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
  2 and 1 pp of that, and mode 3's per-packet cost the rest: a fence that waits on the bus under A, a fixed
  ~600 cycles under B (above) [FITTED].
- **For P2 and P3**, which take no fence per slice (§3.3: "There is no fence per slice"), the fence matters only
  at the sync points, the wraps and the cap: freeing every fence moves RtCW sparse by 0.06 pp under A. Of the
  2.8 pp between P0's +14.2 % and A's +11.4 %, cb takes 2.2, the assumed 34.9-cycle copy call 0.5, and the fences
  and the wraps 0.1 together [V `sensitivity.txt` §5].

## The calibration (central: A)

Each term is fitted per title, then the titles' mean is used. Two rounds, because cb and the mode-3 term
interact. The traced cells are RtCW x16 (`fifostat_rt_fs.bin`) and Quake III x16 (`fifostat_q3_fs.bin`). The run
reads a copy of the archive `~/.retro-fleet/v5-evidence/2026-12-23/fifostat-traces`: the archive and the copy
both match the archive's `MD5SUMS`, and the two `MD5SUMS` files are identical [V `report.txt` line 3].

| value | central (A) | per title | how | label |
|---|---|---|---|---|
| `cb`, cycles a byte through the mirror (over ringcost's misses and copy) | **0.583** | RtCW 0.689, Quake III 0.478 | solved on mode 2 | FITTED |
| `qf`, the queue left when a fence ends (a fence waits for the bus to drain to it) | **125.1 B** | RtCW 138.2, Quake III 112.1 | solved on mode 3 | FITTED |
| the copy call's own cost | 34.9 cycles | | ringcost's site-check stand-in | ASSUMED |
| misses: aliased / plain | 0.0195 / 2.6394 cycles a byte | | ringcost `costs.json` (md5 `61b994d3`) | MEASURED |
| copy | 3746.4 MB/s | | ringcost, cached to cached (the write-combined destination was refused) | MEASURED |
| bus | 230 MB/s, lead 940 B | | P0's TODAY fit; self-check PASS on both traces | FITTED (P0) |

**Every traced P1 cell, predicted against measured**, with the error in pp (tolerance 1 point, design §9.2)
[V `results/cells.csv`]:

| cell | measured | A | A leave-one-out | A-joint | B-f0 | B-call | B-joint |
|---|---|---|---|---|---|---|---|
| RtCW m2 | -13.88 +- 0.41 % | -13.60 (+0.28) | -13.32 (+0.56) | -13.60 (+0.28) | -14.66 (-0.78) | -14.66 (-0.78) | -14.66 (-0.78) |
| RtCW m3 | -6.56 +- 0.88 % | -7.20 (-0.64) | -7.59 (-1.03) | -6.57 (-0.01) | -6.54 (+0.02) | -6.53 (+0.03) | -6.56 (0.00) |
| Quake III m2 | -12.24 +- 0.09 % | -12.41 (-0.17) | -12.58 (-0.34) | -12.41 (-0.17) | -11.76 (+0.48) | -11.76 (+0.48) | -11.76 (+0.48) |
| Quake III m3 | -7.40 +- 0.08 % | -6.98 (+0.43) | -6.75 (+0.65) | -7.40 (0.00) | -7.43 (-0.03) | -7.44 (-0.03) | -7.40 (0.00) |

A's worst error is 0.64 pp: within the tolerance. The leave-one-out column predicts each title with the other
title's values. The replay's counts agree with P1's own logs. A log covers the whole run, loading included, over
the demo's frames, so it reads high [V §3]:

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

**What cb means** [I]. It is 0.48-0.69 cycles a byte under A, about 0.2 ms a RtCW frame. That is 25-35 times
ringcost's warm aliased miss cost, and 4-6 times its polluted one (0.123). It is the size of the copy's own issue
cost (0.535 cycles a byte at 3746 MB/s). A likely reading is the 64 KB aliased mirror, the size of the Athlon's L1
data cache, evicting the game's own data. P1 cannot tell what it is. Every P2/P3 prediction pays it on every byte.

## The grid: 41 calibrations

Eight families, each with four sets of targets, plus nine single changes from A. Each refits on P1's arms
[V `report.txt` §2, §4-5]:
- **Families.** The stall removed is the measured one (A) or TODAY's modelled one (B). Mode 3's per-packet cost
  is a fence that waits on the bus (qf), a fixed fence (f0), the copy call alone with fences free (call), or a
  call plus a qf fence where both titles' qf agree (joint).
- **Target sets.** As measured; RtCW's mode 3 one standard error faster (-rt3+: less cost) or slower (-rt3-);
  or RtCW's mode 3 from its last three runs (-last3).
- **Within the tolerance** means all four traced cells within 1 point of that calibration's own targets AND
  every solve converged. A NO ROOT, or a solve that hits its iteration limit, is outside however close its
  cells are. There is no EXTREME label any more: A-call is in the grid and is judged by the same rule.

| calibration | fitted | worst cell (pp) | RtCW P2 | **RtCW sparse** | sparse, packet-bounded | plain sparse | Quake III sparse |
|---|---|---|---|---|---|---|---|
| **A** (central) | cb 0.583, qf 125.1 | 0.64 within | +7.0 % | **+11.4 %** | +11.3 % | +1.7 % | +0.8 % |
| A-rt3+ | cb 0.584, qf 135.4 | 1.01 OUTSIDE | +7.0 % | +11.4 % | +11.3 % | +1.7 % | +0.8 % |
| A-rt3- | cb 0.583, qf 116.4 | 0.28 within | +7.0 % | +11.4 % | +11.3 % | +1.7 % | +0.8 % |
| A-last3 | cb 0.584, qf 138.2 | 1.10 OUTSIDE | +7.0 % | +11.4 % | +11.3 % | +1.7 % | +0.8 % |
| A-f0 | cb 0.608, f0 687.6 | 1.37 OUTSIDE | +7.0 % | +11.4 % | +11.3 % | +1.6 % | +0.8 % |
| A-f0-rt3+ | cb 0.608, f0 632.3 | 0.86 within | +7.0 % | +11.4 % | +11.3 % | +1.6 % | +0.8 % |
| A-f0-rt3- | cb 0.608, f0 743.8 | 1.89 OUTSIDE | +7.0 % | +11.4 % | +11.3 % | +1.6 % | +0.8 % |
| A-f0-last3 | cb 0.609, f0 618.6 | 0.73 within | +7.0 % | +11.4 % | +11.3 % | +1.6 % | +0.8 % |
| A-call | cb 0.569, call 726.5 | 1.37 OUTSIDE | +1.5 % | **+2.8 %** | +4.7 % | -5.2 % | -5.0 % |
| A-call-rt3+ | cb 0.572, call 670.8 | 0.86 within | +1.9 % | +3.4 % | +5.2 % | -4.7 % | -4.6 % |
| A-call-rt3- | cb 0.565, call 783.0 | 1.89 OUTSIDE | +1.1 % | **+2.2 %** | +4.1 % | -5.7 % | -5.5 % |
| A-call-last3 | cb 0.573, call 656.9 | 0.73 within | +2.0 % | +3.5 % | +5.3 % | -4.6 % | -4.5 % |
| A-joint | cb 0.575, call 198.7, qf 181.3 | 0.28 within | +5.6 % | +9.1 % | +9.8 % | -0.1 % | -0.6 % |
| A-joint-rt3+ | cb 0.572, call 301.5, qf 268.1 | 0.28 within | +4.7 % | +7.8 % | +8.8 % | -1.2 % | -1.5 % |
| A-joint-rt3- | cb 0.579, call 107.7, qf 137.1 | 0.28 within | +6.4 % | +10.4 % | +10.7 % | +0.9 % | +0.2 % |
| A-joint-last3 | cb 0.571, call 339.3, qf 323.8 | 0.28 within | +4.4 % | +7.3 % | +8.5 % | -1.5 % | -1.9 % |
| B | cb 0.485, qf 162.2 | 1.66 OUTSIDE | +4.4 % | +9.1 % | +8.6 % | -0.2 % | +1.6 % |
| B-rt3+ | cb 0.486, qf 195.9 | 2.10 OUTSIDE | +4.4 % | +9.1 % | +8.6 % | -0.2 % | +1.6 % |
| B-rt3- | cb 0.484, qf 138.3 | 1.21 OUTSIDE | +4.4 % | +9.1 % | +8.6 % | -0.2 % | +1.6 % |
| B-last3 | cb 0.487, qf 205.0 | 2.20 OUTSIDE | +4.4 % | +9.1 % | +8.6 % | -0.2 % | +1.6 % |
| B-f0 | cb 0.509, f0 579.9 | 0.78 within | +4.5 % | +9.0 % | +8.5 % | -0.2 % | +1.6 % |
| B-f0-rt3+ | cb 0.510, f0 525.6 | 0.78 within | +4.5 % | +9.0 % | +8.5 % | -0.2 % | +1.6 % |
| B-f0-rt3- | cb 0.509, f0 634.3 | 0.78 within | +4.5 % | +9.0 % | +8.5 % | -0.2 % | +1.6 % |
| B-f0-last3 | cb 0.510, f0 511.9 | 0.78 within | +4.5 % | +9.0 % | +8.5 % | -0.2 % | +1.6 % |
| B-call | cb 0.476, call 618.5 | 0.78 within | +0.0 % | **+1.9 %** | +3.5 % | -5.8 % | -3.5 % |
| B-call-rt3+ | cb 0.480, call 563.6 | 0.78 within | +0.5 % | **+2.5 %** | +4.0 % | -5.3 % | -3.1 % |
| B-call-rt3- | cb 0.473, call 673.3 | 0.78 within | -0.4 % | **+1.3 %** | +3.0 % | -6.3 % | -4.0 % |
| B-call-last3 | cb 0.481, call 549.9 | 0.78 within | +0.6 % | **+2.6 %** | +4.1 % | -5.2 % | -3.0 % |
| B-joint | cb 0.476, call 601.3, qf 889.0 | 0.78 within | +0.2 % | **+2.1 %** | +3.7 % | -5.6 % | -3.4 % |
| B-joint-rt3+ | cb 0.488, call 0 (NO ROOT), qf 180.7 | 2.24 OUTSIDE | +4.7 % | +9.5 % | +8.9 % | +0.2 % | +1.9 % |
| B-joint-rt3- | cb 0.470, call 411.7, qf 392.5 | 0.77 within | +1.6 % | +4.2 % | +5.4 % | -3.9 % | -1.8 % |
| B-joint-last3 | cb 0.488, call 0 (NO ROOT), qf 189.6 | 2.34 OUTSIDE | +4.7 % | +9.5 % | +8.9 % | +0.2 % | +1.9 % |
| A-call150 | a copy call costs 150 cycles (ASSUMED): cb 0.577, qf 161.9 | 0.28 within | +6.0 % | +9.8 % | +10.3 % | +0.4 % | -0.2 % |
| A-fsb | a copy into write-combined memory at 2133 MB/s: cb 0.584, qf 128.2 | 0.57 within | +6.2 % | +9.8 % | +9.9 % | +0.2 % | +0.0 % |
| A-room0 | P1's room hook and P2's site check free: cb 0.768, qf 124.5 | 0.79 within | +7.3 % | +11.6 % | +11.6 % | +1.7 % | +1.1 % |
| A-nowrap | no wrap drains (P0's model): cb 0.578, qf 124.8 | 0.64 within | +7.1 % | +11.5 % | +11.4 % | +1.7 % | +0.9 % |
| A-gpu | P1's slower frames absorbed direct mode's MakeRoom waits: cb 0.805, qf 124.1 | 0.60 within | +6.7 % | +10.6 % | +10.6 % | +0.9 % | +0.4 % |
| A-busLo | the bus 226.5 MB/s, lead 1034 B (TODAY PASS on both): cb 0.514, qf 125.9 | 0.61 within | +6.9 % | +11.8 % | +11.5 % | +2.1 % | +0.9 % |
| A-busHi | the bus 233.5 MB/s, lead 893 B (PASS on both): cb 0.681, qf 125.7 | 0.66 within | +7.1 % | +11.1 % | +11.1 % | +1.3 % | +0.7 % |
| A+se | all four arms + 1 standard error (less cost): cb 0.480, qf 130.7 | 0.96 within | +7.1 % | +11.8 % | +11.6 % | +2.1 % | +1.1 % |
| A-se | all four arms - 1 standard error (more cost): cb 0.688, qf 120.9 | 0.41 within | +6.8 % | +11.0 % | +11.0 % | +1.3 % | +0.6 % |

Two more rows are not calibrations and are not in the ranges: A-own (each title with its own cb and qf) gives
RtCW P2 +6.8 % and sparse +11.0 %; P0's terms (cb 0, fences and the copy call free, no wraps) give +8.2 % and
+14.2 % (+13.8 % in P0's convention) [V `predictions.csv`].

- **The qf and f0 families do not move with RtCW's mode-3 target.** P2 has no per-packet fence, so the fitted qf
  or f0 enters only at the few sync, wrap and cap fences. Only the call and joint families move, because P2 pays
  the call at every copy [V table].
- **The joint split is found per run.** Its range is 0 to the smaller title's call-alone value, from the same
  round (A: 0-578.4 cycles; B: 0-614.9). The difference of the titles' qf can have several roots or none, so a
  split that finds no root is outside. That happens to B-joint-rt3+ and B-joint-last3. With RtCW's mode 3
  faster, RtCW's call alone falls to 512 cycles while Quake III's stays at 614, and at a zero call the titles' qf
  still differ by +179 B [V `report.txt` §2].
- **RtCW's mode 3 is the loosest cell** (+-0.88 pp; the other three are within +-0.41), and it drifts (above). A
  faster mode 3 leaves less for the fence, so the call grows: A-joint 199 cycles as measured, 302 at +1 SE and
  339 on the last three runs (+9.1, +7.8 and +7.3 % sparse) [V].
- **The bus.** With the lead held at 940 B, moving R by 1 % fails TODAY's self-check on one trace, and by 5 % on
  both. R and L trade off along a ridge, and A-busLo and A-busHi are points on it that pass on both traces
  [V `sensitivity.txt` §6].

## The copy call: scanned, with cb and qf refitted (`sensitivity.txt` §1)

The copy call is held at each value; cb and qf are refitted on P1's four cells each time. The qf column gives
each title's own value [V]:

| stall removed | copy call (cycles) | cb | qf: mean (RtCW / Quake III) | worst cell (pp) | RtCW P2 | RtCW sparse |
|---|---|---|---|---|---|---|
| A | 34.9 | 0.583 | 125.1 (138.2 / 112.1) | 0.64 within | +6.99 % | +11.44 % |
| A | 150 | 0.577 | 161.9 (167.9 / 155.8) | 0.28 within | +6.04 % | +9.81 % |
| A | 250 | 0.573 | 206.4 (197.3 / 215.5) | 0.28 within | +5.17 % | +8.44 % |
| A | 350 | 0.569 | 289.3 (236.7 / 341.9) | 0.72 within | +4.33 % | +7.14 % |
| A | 450 | 0.567 | 419.4 (295.3 / 543.5) | 0.95 within | +3.54 % | +5.89 % |
| A | 500 | 0.567 | 507.4 (339.7 / 675.2) | 1.08 OUTSIDE | +3.15 % | +5.31 % |
| A | 550 | 0.568 | 611.2 (390.1 / 832.4) | 1.22 OUTSIDE | +2.78 % | +4.73 % |
| A | 600 | 0.568 | 694.8 (449.6 / 940.0) | 1.21 OUTSIDE, NO ROOT | +2.40 % | +4.18 % |
| A | 650 | 0.566 | 729.9 (519.9 / 940.0) | 1.20 OUTSIDE, NO ROOT | +2.03 % | +3.63 % |
| A | 700 | 0.564 | 769.0 (598.0 / 940.0) | 1.54 OUTSIDE, NO ROOT | +1.67 % | +3.09 % |
| B | 34.9 | 0.485 | 162.2 (224.9 / 99.6) | 1.66 OUTSIDE | +4.45 % | +9.06 % |
| B | 150 | 0.480 | 214.3 (293.0 / 135.7) | 1.25 OUTSIDE | +3.66 % | +7.49 % |
| B | 250 | 0.476 | 274.6 (359.8 / 189.5) | 1.00 OUTSIDE | +2.94 % | +6.19 % |
| B | 350 | 0.473 | 371.4 (451.5 / 291.2) | 0.77 within | +2.14 % | +4.95 % |
| B | 450 | 0.472 | 532.2 (594.6 / 469.8) | 0.77 within | +1.33 % | +3.77 % |
| B | 500 | 0.472 | 632.9 (682.5 / 583.4) | 0.77 within | +0.94 % | +3.20 % |
| B | 550 | 0.473 | 748.8 (777.3 / 720.4) | 0.78 within | +0.56 % | **+2.63 %** |
| B | 600 | 0.475 | 885.1 (886.0 / 884.3) | 0.78 within | +0.18 % | **+2.08 %** |
| B | 650 | 0.474 | 940.0 (940.0 / 940.0) | 0.78 OUTSIDE, NO ROOT | -0.19 % | **+1.54 %** |
| B | 700 | 0.471 | 940.0 (940.0 / 940.0) | 0.79 OUTSIDE, NO ROOT | -0.55 % | **+1.02 %** |

940 B, the bus's lead, is qf's upper bound: a fence that ends with 940 B queued never waits.

- **Break-even, refitted.** Under B, RtCW sparse crosses +3 % at a copy call of about 517 cycles, between two
  refits within the tolerance. Refitted there: sparse +3.00 %, P2 +0.81 %, worst cell 0.77 pp. Under A it does
  not cross on the grid: the last refit within the tolerance (450 cycles) gives +5.9 %, and at 700 cycles it is
  still +3.1 %, but outside. With the A family's other target sets, a call of up to 671 cycles is within and GO
  (A-call-rt3+) [V `sensitivity.txt` §1, `report.txt` §5].
- **Break-even, nothing refitted** (A's values otherwise): sparse reaches +3 % at a 699-cycle call, P2 at 513
  [V `sensitivity.txt` §2].
- **Where the titles agree.** Under A the titles' qf cross between 150 and 250 cycles (A-joint: 198.7). Under B
  they come within 1.7 B at 600 cycles and meet at 601.3 (B-joint); past that, qf hits its bound [V].

## What would tell them apart (`sensitivity.txt` §3)

For each calibration, at its own fit [V replays]. m3 is fitted. m3nf is mode 3 with the fence at each packet end
taken out, so it fences only where mode 2 does. It is NOT built:

| calibration | within | RtCW P2 (packet-bounded) | RtCW sparse (packet-bounded) | m3nf RtCW | m3nf Quake III |
|---|---|---|---|---|---|
| A | yes | +6.99 % (+5.93) | +11.44 % (+11.32) | +0.18 % | -2.11 % |
| A-f0 | no | +7.00 % (+5.96) | +11.38 % (+11.26) | +0.16 % | -2.14 % |
| A-call | no | +1.47 % (+2.27) | +2.78 % (+4.65) | -5.38 % | -8.78 % |
| A-joint | yes | +5.61 % (+5.27) | +9.13 % (+9.84) | -1.14 % | -3.74 % |
| A-call150 | yes | +6.04 % (+5.48) | +9.81 % (+10.29) | -0.75 % | -3.26 % |
| B | no | +4.45 % (+3.26) | +9.06 % (+8.56) | -1.79 % | -1.82 % |
| B-f0 | yes | +4.46 % (+3.29) | +9.00 % (+8.51) | -1.82 % | -1.84 % |
| B-call | yes | +0.05 % (+0.91) | +1.87 % (+3.52) | -6.53 % | -7.44 % |
| B-joint | yes | +0.17 % (+0.99) | +2.06 % (+3.67) | -6.39 % | -7.28 % |

Over all 29 within the tolerance: RtCW P2 -0.36 to +7.30 % (packet-bounded +0.64 to +6.29), RtCW m3nf -6.97 to
+0.56 %, Quake III m3nf -8.26 to -1.82 % [V `sensitivity.txt` §3].

- **P2's RtCW cell** separates the calibrations by about 5 points: +5.9 % (A, packet-bounded) against +0.6 to
  +1.2 % (the five NO-GO calibrations) [V]. RtCW's off arm spreads about 1 % [V `speed.txt`]. It is the cell
  §9.2's P2 gate runs anyway [I].
- **m3nf** separates them by 6-7 points in RtCW: about 0 % where the per-packet cost is the fence, -6.4 to
  -6.5 % where it is the call (B-call, B-joint) [V]. It needs a new build of the drain, which this step does not
  make.

## Predictions per title

P2 = Glide's room checks only; P3 = P2 plus the sparse ICD sites. Central A; the range is over the calibrations
within the tolerance: 29 for RtCW and Quake III; 6 of the 9 main ones for TSE and UT (A, A-call150, A-joint, B-f0,
B-call, B-joint) [V `results/predictions.csv`]:

| title (self-check) | ICD share | aliased P2 | **aliased P3 sparse** | plain P2 | plain P3 sparse |
|---|---|---|---|---|---|
| **RtCW 16-bit** (PASS) | 21.6 % (design §7.1) | +7.0 % (-0.4 to +7.3) | **+11.4 % (+1.3 to +11.8)** | +1.8 % (-6.1 to +2.1) | +1.7 % (-6.3 to +2.1) |
| Quake III 16-bit (PASS) | 16.3 % (a candidate, as P0) | +0.8 % (-4.5 to +1.4) | +0.8 % (-4.6 to +1.6) | -4.0 % (-8.8 to -3.3) | -4.1 % (-8.9 to -3.4) |
| Serious Sam TSE 32-bit (PASS) | 22.3 % (design §7.2) | +0.4 % (-3.6 to +0.8) | +0.7 % (-3.6 to +1.2) | -3.3 % (-7.0 to -2.6) | -3.4 % (-7.2 to -2.7) |
| UT 436 via g2on3 (**FAIL**: UNVERIFIED) | 0 (P3 = P2) | +0.7 % (-5.8 to +0.7) | = P2 | -2.4 % (-8.4 to -2.4) | = P2 |
| DOOM 3 | | not predicted: NOTHING TO CHECK, 3.2 KiB a frame. Its traced frames are not its timedemo (P0) | | | |

Packet-bounded (aliased): RtCW P2 +5.9 % (+0.6 to +6.3), sparse +11.3 % (+3.0 to +11.6); Quake III sparse
+0.9 % (-4.1 to +1.6); TSE sparse +0.6 % (-3.3 to +1.2) [V]. Quake III's lowest is A-call-rt3+; TSE's and UT's
is B-call.

## What would turn the decision (`results/sensitivity.txt` §2, §4-5)

RtCW 16-bit, aliased mirror; every other value central (A) [V replays]:

| what changes | P2 | P3 sparse |
|---|---|---|
| nothing (A) | +7.0 % | **+11.4 %** |
| fences free (qf infinite) | +7.0 % | +11.5 % |
| a fence waits for the bus to empty (qf 0) | +7.0 % | +11.4 % |
| cb 0 | +7.8 % | +13.6 % |
| **a fence after every trickle slice** (§3.3 says P2 takes none) | **-7.0 %** | **-7.2 %** |
| the same with A-joint / B-f0 | -5.7 / +0.2 % | -5.8 / +1.9 % |
| the same with B-call / B-joint (their fences cost nothing or almost nothing) | +0.05 / +0.2 % | +1.9 / +2.1 % |
| the same, plain mirror (A / A-joint) | -14.4 / -13.0 % | -14.6 / -13.1 % |

Where RtCW falls to +3 %, one value moved, the rest central (no refit):

| value | central | P2 at +3 % | sparse at +3 % |
|---|---|---|---|
| the copy call (ASSUMED) | 34.9 cycles | 513 cycles | **699 cycles** |
| cb (FITTED) | 0.583 cycles a byte | 2.64 | **2.85** |

From A back to P0's prediction, one term at a time (sparse): A +11.44 %; cb 0: +13.60; fences free: +13.65; the
copy call free: +14.16; no wraps (P0's terms): +14.22 %.

**So three things could turn the decision, and the fitted fence is not one of them** [I]:
- a copy call of about 517 cycles or more under B, or about 700 or more under A;
- a fence per trickle slice, which §3.3 rules out;
- a per-byte cost about five times the fitted one.

The first is the one P1 leaves open.

## What the model does not know

- **How mode 3's per-packet cost splits between the copy call and the fence** [I]. This is the open question
  (above). P2's RtCW cell, m3nf, or a microbench of the call and of the locked `xchg` into the card's
  write-combined FIFO would answer it.
- **Where P2's copies end** [I]. P0's trickle, used for every P2/P3 figure, copies down to `cap - L`, and that can
  end inside a packet. §5.3 asks P2 to end its trickle on a packet boundary, or to prove on `.124` that the gap is
  safe. The packet-bounded runs round every trickle copy down, and every cap copy up, to a packet end
  [V `test_a_packet_bounded_copy_ends_on_a_packet_end`]. That is a model of §5.3's rule, not of P2's code, which
  does not exist yet.
- **Whether the card keeps up** [I]. The model holds the card's consumption at what direct mode showed. RtCW's
  MakeRoom waits are 0.120 ms a frame (Quake III 0.013). A-gpu, which assumes the card absorbed them, still gives
  +10.6 %. AmigaMerlin with Wicked3D runs RtCW 1024x768x16 at 117.9 fps on `.124` (`perf_1205/TARGETS.md`), and
  the central +11.4 % is 113.5 fps. That was another ICD, so the commands differ.
- **Why RtCW's mode 3 drifts** [I]. Its five runs rise in time order by 4.6 % (above); mode 0's and mode 2's do
  not. The last three runs (the -last3 target sets) move A-joint from +9.1 to +7.3 % and the call family from
  +2.8 to +3.5 %.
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
python3 -B shadowsim2.py all  --traces <scratch>/traces --out results --jobs 14      # 285 s with 14 workers
python3 -B shadowsim2.py sens --traces <scratch>/traces --results results --jobs 12 # 124 s with 12
python3 -B shadowsim2.py replay <scratch>/traces/fifostat_rt_fs.bin --mode p2 --cb 0.5834 --qf 125.14 \
        --copy-cycles 34.9 [--pkt-bound]                                            # one replay: the copy counts
FIFOSTAT_TRACES=<scratch>/traces python3 -B -m pytest -q tests/python/test_shadowsim2.py   # from the repo root, 30 s
FIFOSTAT_TRACES=<scratch>/traces python3 -B mutate2.py --jobs 10
```

`all` verifies the archive and the copy against `MD5SUMS`, and refuses a P0 file that is not md5 `4996dc6f`.
`--jobs` defaults to the CPUs less two, at most 12; `--jobs 1` runs in-process.

## Tests and mutations

`tests/python/test_shadowsim2.py`, 26 tests:
- **18 synthetic, on gentrace scenes.**
  - P2 with the new terms off is P0's `model_shadow`, to 1e-12, on three scenes and with sparse and spread sites
    (5 cases).
  - Mode 2 never trickles, even when given P2's slice, and its cap copies the whole backlog.
  - Mode 3 drains and fences every packet. m3nf drains every packet and fences only where mode 2 does.
  - A packet-bounded copy ends on a packet end: the trickle rounds down, the cap rounds up. Modes 2 and 3 do not
    change.
  - A fence costs f0, or waits for the bus to drain to qf. cb is charged once a byte. A counted wrap is placed and
    copies the lap's tail. The slice-fence switch adds one priced fence per trickle copy, and changes nothing in
    modes 2 and 3.
  - The solver finds a root, and says when there is none.
  - `calibrate()` fits cb on mode 2 as the titles' mean (true 0.7 and 0.4, recovered as 0.705 and 0.409) and qf
    on mode 3.
  - The joint split's range ends at the smaller title's call alone. A joint split with no root is NOT within the
    tolerance, though its cells are within 0.31 pp. `judge()` fails a calibration whose solve did not converge.
- **4 on P1's recorded data and the committed results.**
  - P1's arms are read as recorded.
  - The runs are read in time order, and a target set moves only what it names (RtCW's last three mode-3 runs:
    -5.46 %).
  - The committed decision is what `decide()` makes of the committed rates, for both arms (free and
    packet-bounded): the ranges, the within-tolerance set and the robustness.
  - Every committed joint calibration converged with its titles' qf agreeing, or says it did not.
- **4 on the real traces, which skip loudly without them.**
  - The traces match their md5s, and the central calibration reproduces all four traced cells within one point.
  - This code re-fits the committed central calibration: cb 0.583 and qf 125.1, to 1e-9 of the JSON.
  - P0's terms alone give RtCW mode 2 between -13 and -11 %.
  - The committed decision, free and packet-bounded, follows from a fresh replay of the central calibration, and
    P0's own RtCW figure (+13.8 %) is reproduced.

`mutate2.py` [V, run 2026-12-24: 19 of 19 caught]:

| mutation | the rule broken | caught by |
|---|---|---|
| S1 | mode 2 does not trickle | `test_mode_2_never_trickles_and_its_cap_copies_the_whole_backlog` |
| S2 | mode 3 drains and fences at every packet end | `test_mode_3_drains_and_fences_at_every_packet_end` |
| S3 | cb is charged for every byte through the mirror | `test_cb_is_charged_once_a_byte` |
| S4 | a fence waits for the bus to drain to qf bytes | `test_mode_3_without_its_fence_drains_every_packet_and_fences_only_where_mode_2_does` |
| S5 | a counted wrap copies the lap's tail | `test_a_counted_wrap_is_placed_and_copies_the_laps_tail` |
| S6 | mode 2's cap copies the whole backlog (keep 0) | `test_mode_2_never_trickles_and_its_cap_copies_the_whole_backlog` |
| S7 | FIFOSTAT's hook is taken out of both frames (needs the traces) | `test_the_central_calibration_reproduces_p1_within_one_point` |
| S8 | the stall a shadow mode removes is the session's measured one | `test_p2_with_the_new_terms_off_is_p0s_model_shadow[burst-None]` |
| S9 | the sensitivity run's slice fence follows every trickle copy | `test_the_slice_fence_switch_fences_after_every_trickle_copy_and_nothing_else` |
| R1 | cb is the titles' MEAN, not one title's | `test_calibrate_fits_cb_on_mode_2_as_the_titles_mean_and_qf_on_mode_3` |
| R2 | cb is fitted on mode 2 | `test_calibrate_fits_cb_on_mode_2_as_the_titles_mean_and_qf_on_mode_3` |
| R3 | the decision's range and robustness count only calibrations within the tolerance | `test_the_committed_decision_is_what_decide_makes_of_the_committed_rates` |
| R4 | the joint split's range ends at the smaller title's call alone, found per run | `test_the_joint_splits_range_ends_at_the_smaller_call_alone` |
| R5 | a calibration whose solve did not converge is not within the tolerance | `test_a_joint_split_without_a_root_is_not_within_the_tolerance` |
| R6 | a packet-bounded trickle rounds down to a packet end | `test_a_packet_bounded_copy_ends_on_a_packet_end` |
| R7 | m3nf takes no fence at a packet end | `test_mode_3_without_its_fence_drains_every_packet_and_fences_only_where_mode_2_does` |
| R8 | a last-N target uses the LATEST runs | `test_the_runs_are_read_in_time_order_and_a_target_set_moves_only_what_it_names` |
| R9 | the decision is robust only when no calibration within the tolerance disagrees | `test_the_committed_decision_is_what_decide_makes_of_the_committed_rates` |
| R10 | a packet-bounded cap copy rounds up to a packet end | `test_a_packet_bounded_copy_ends_on_a_packet_end` |

The harness runs the whole test file with `-x` against each mutated copy and names the first test that fails.
Faults in the harness and the tests came out on the way:
- The first run called every mutation SURVIVED. The copy in a temporary folder could not find P0's file, so no
  test ever ran. `mutate2.py` now points the copy at the evidence folder (`SHADOWSIM2_EVIDENCE`), and reports a
  copy that does not load as BROKEN.
- S1 then survived. The mode-2 test used P1's slice of 0, so a mode 2 that trickled had nothing to trickle. The
  test now also gives mode 2 P2's slice.
- The review of 2026-12-24 found that R1-R4 survived the first version. Each now has a test, and R5-R10 came with
  the new rules. A trial showed R10 would survive the first packet-bounded test, whose byte totals are equal
  either way, so the test also asserts that rounding the cap copy up leaves fewer cap copies (11 against 17 on
  its scene).
