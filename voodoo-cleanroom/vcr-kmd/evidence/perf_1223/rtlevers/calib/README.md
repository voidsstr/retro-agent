# Shadow FIFO: the mirror's costs calibrated on P1, and P3 predicted again (host only)

Clean-room lane: our MesaFX ICD over our h5 Glide 3 on the Voodoo 5 6000 in `.124`.
Host-only analysis, 2026-12-23. It was revised the same day after an adversarial review; the
table "After the review" says what changed. There was no box contact of any kind. Nothing outside
this folder was written.

Tags: **[V]** = read in a file or computed from data here (the path or the script is given).
**[I]** = inferred. "ms" means milliseconds a timed frame unless it says otherwise. A P3 "rate" is
baseline frame / P3 frame - 1. "Own" means against the fit's own baseline; the other baseline is
in brackets.

## The answer

**Part 1, the cost model.** Two costs and a replay:
- m = cycles a byte that the mirror adds to Glide's packing;
- β = cycles a copy call. Its fit rests on mode 3, whose calls all fence: 2,871 a frame on RtCW,
  against mode 2's 44 (40.9 cap copies + 3.0 sync drains) [V calib.txt, "Physics"];
- the replay runs P1 as built on the two FIFOSTAT traces that cover a P1 title (RtCW x16,
  Quake III x16). It is fitted to the four measured differences (two titles, modes 2 and 3).

Quake III's trace window carries more bytes than its timed demo (267,342 against 241,963 B a
frame). Since the review, the window's replayed differences are carried to the demo by a
per-frame regression on bytes and packets over the window's 100 frames (method 4).
- Only baseline A' fits pass: 2 of 8 configurations, **m = 1.39 cycles/B, β = 428-478 cycles**
  [V calib.txt, "regBD: 2 of 8"]. Two other transfers (bytes only; the reviewer's ratios) pass 3 of
  8 each, with m 1.43-1.45 and β 418-575. No baseline-B fit passes under any transfer.
- Hold-out (fit one title, predict the other), A': mode 2 is off by 0.05-0.15 ms and mode 3 by
  0.13-0.27 ms [V calib.txt, "Hold-out"]. That is the model's accuracy on effects of 0.5-1.6 ms.
  It is far outside Quake III's run noise (se 0.006-0.007 ms).
- The three titles with no trace no longer test anything (finding 2). The method misses the
  traced titles themselves by 0.21-0.25 ms, as much as its prediction ranges are wide.
- A mode-2 cost that the model lacks fits the data at least as well (finding 4). With 0.2 ms taken
  off both titles' mode 2, the B fits match all four numbers (chi2 0.02-0.71) with m = 0.10 [V].

**Part 2, why shadowsim's bound was 6-11x low.** The bound was the copy plus warm misses at 0.0195
cycles/B [V perf_1223/glide094m_shadow/speed.txt:4,6; perf_1222/ringcost/costs.json
`miss_cpb.aliased`]. It missed three terms:
1. **Mode 2 serialises the bus:** +1.15 ms on RtCW and +0.70 ms on Quake III's demo, with no
   mirror cost at all [V calib.txt, "Physics", baseline A'].
2. **The mirror costs 1.39-1.45 cycles/B in the game, not 0.0195:** 0.48-0.50 ms a frame on
   RtCW. Mode 2 shows all of it in the frame. Mode 3 shows 18 % (RtCW) and 38-39 % (Quake III); the
   bus hides the rest [V calib.txt, "Titles with no trace"].
3. **Mode 3 pays a fenced call at every packet:** β·D = 0.61-0.68 ms (RtCW) and 0.36-0.40 ms
   (Quake III) of CPU. The frame shows 56 % and 81 % of it [V same section].

**Part 3, P3 again** (aliased mirror, the design's 16 KB cap, the ICD's sparse sites). RtCW x16,
over the 8 passing fits of the three transfers [V calib.txt, "P3 summary" and the crossing scan]:

| P3 copy call costs | every-site trickle (the design) | a site copies only 512 B or more |
|---|---|---|
| 0.2 β (84-115 cycles) | +8.4..+8.9 % (+6.4..+6.9) | +9.3..+9.6 % (+7.2..+7.5) |
| β (418-575 cycles) | **+2.8..+4.6 % (+0.9..+2.6)** | **+6.6..+7.6 % (+4.6..+5.5)** |
| copy calls a frame, at β | 2,292-2,354 | 1,052-1,056 |
| the call cost at which it reads +3 % | 554-571 cycles (377-394) | 1,191-1,230 cycles (835-874) |

- Quake III x16 and TSE do not gain: -3.9..-0.1 % and -3.5..+0.2 % [V].
- The original simulator's costs gave +15.1 % for RtCW sparse in the same replay [V].

**VERDICT: the data cannot decide P3 as designed. A P3 that batches its site copies probably
clears +3 % for RtCW.**
- **Batched sites (512 B or more a copy):** every passing fit clears +3 % on both baselines at
  any call cost up to β: +6.6..+7.6 % own, +4.6..+5.5 % on the other [V]. That stays true in every
  passing refit for a mode-2 cost the model lacks or over-counts (finding 4: u from -0.1 to
  +0.3 ms): +6.3..+10.8 % own, +4.3..+11.5 % on the other baseline [V calib.txt "Refits";
  calib.json]. The best refits that fail the residual test (u = -0.1 and +0.3, flat) still read
  +4.4 % or more own and +3.9 % or more on the other [V calib.json `u_refits`]. The worst passing
  case, +4.3 %, clears +3 % by 1.3 points. That is inside the model's own error on RtCW (1.0-2.8 %,
  next point). So "probably" [I].
- **The design's every-site trickle:** at a call cost of β it reads +2.4..+7.0 % own across the
  same fits, +0.9..+7.5 % on the other [V]. It straddles +3 %.
- **The model's error on RtCW** is 0.10-0.27 ms, 1.0-2.8 % of the frame: the passing fits miss
  RtCW's mode 3 by 0.10-0.20 ms, and the hold-out by up to 0.27 ms [V calib.txt; 0.274 / 9.855].
- **The verdict turns on two numbers P1 did not measure** [I]:
  - c_u, the cost of a copy call with no fence. β was fitted on fenced calls (above).
  - How much of mode 2's cost is m·B. If some of it is a cost P3 would not pay, m is smaller and
    P3 gains 0.7-3.2 points (finding 4).

**What would decide it: a cap sweep on the existing P1 build.** No new code. Run P1 mode 2
(`FX_GLIDE_SHADOWFIFO=2`) with `FX_GLIDE_SHADOWFIFO_CAP` = 16384, 4096, 1024 and 0 on Quake III x16:
3 or more runs each, interleaved with m0 [V the knobs: shadowfifo.c:124-127 in fork 7b4d28e].
- **Cap 0 copies every packet with no packet fence** [V, fork 7b4d28e, read, not quoted]:
  - "0" parses and is kept (h5shadow.h:197-216, 233, 236). The clamp at h5shadowx.h:224 only
    lowers a cap, and no refusal depends on the cap (h5shadow.h:256-272);
  - the cap end is the whole backlog whenever there is one (h5shadow.h:280-288);
  - arming sets Glide's fence limit to its minimum (h5shadowx.h:245), so every packet's room check
    calls the shadow hook in place of the fence (fxcmd.h:298, 305-311, 322-333);
  - the hook copies with no packet fence (h5shadowx.h:146-182). The copy fences only every
    fenceLimit dwords, as Glide does today (h5shadowx.h:55-84).

  That is P3's kind of call, at a known count: about 1,716 a window frame [V calib.txt]. It
  measures c_u.
- **Caps 4096 and 1024** test finding 4. If mode 2 carries a cost that grows with the cap (H1,
  [I]), the sweep's slope shows it.
- Run noise alone would pin m to ±0.07 cycles/B, c_u to ±12 cycles and the extra mode-2 cost to
  ±0.012 ms [V calib.txt, "How well each run set pins"]. The model's own error adds to this.

Predicted mode 2 - m0 for Quake III x16, ms [V calib.txt, "The deciding runs"]:

| cap | H0: no extra cost (m 1.39) | H1: 0.2 ms at 16 KB, in proportion to the cap (m 0.36) |
|---|---|---|
| 16384 (measured: +0.903) | +0.870..+0.873 | +0.946..+0.950 |
| 4096 | +0.700..+0.711 | +0.627..+0.640 |
| 1024 | +0.235..+0.259 | +0.179..+0.205 |
| 0, with c_u = 0.2 β / 0.5 β / β | +0.17..+0.18 / +0.26..+0.28 / +0.41..+0.45 | +0.12..+0.13 / +0.23..+0.24 / +0.40..+0.44 |

How to read it [I]. The H0 cap-0 prediction is linear in c_u: 0.071 ms per 100 cycles between
0.5 β and β, extended past β [V calib.json `decider_cap_sweep`, both main fits; the three
thresholds below agree between the fits to 0.001 ms]. The crossings come from all eight passing
fits (calib.txt crossing scan); the mapping from cap 0 to c_u uses the two main fits only:
- Quake III cap 0 under +0.376 ms: c_u is under 377 cycles, the lowest of the trickle's crossings
  on the other baseline (377-394). The every-site trickle clears +3 % on both baselines.
- Cap 0 over +0.515 ms: c_u is over 571 cycles, above every fit's own crossing (554-571). The
  trickle fails even on its own baseline; build the batched sites.
- Cap 0 under +0.702 ms (c_u under 835 cycles, the lowest batched crossing on the other
  baseline): the batched sites clear +3 % on both baselines.
- In every case: refit m, c_u and the extra cost on the four caps, then re-run calib.py's P3 step
  with them. If caps 4096 and 1024 fall outside both columns by more than 0.05 ms, the model's
  mode-2 physics is wrong and its P3 numbers should not be used.
- The model's own error (0.1-0.3 ms on RtCW) stays. Only P3 measured on RtCW removes it.

## After the review

| finding | held? | what I did | old → new |
|---|---|---|---|
| 1. The verdict leaves out the site copy rule, which moves P3 as much as the call cost | **yes** | Added `min_copy` to the copy's site rule (CALIB; 0 = the original rule, byte-identical). P3 at 0 and 512 B, a scan from 0 to 1,024 B, the crossing for both rules, copy calls counted by kind | Old: one rule; "2,445-2,545 calls" (that was the 0.2 β level only). New, RtCW sparse at call β: trickle +2.8..+4.6 % with 2,292-2,354 calls; 512 B +6.6..+7.6 % with 1,052-1,056 calls. The +3 % crossing moves from 554-571 to 1,191-1,230 cycles |
| 2. The untraced and Part 2 mode-3 arithmetic adds m·B and β·D, but the replay does not | **yes** | Mode 3 for the untraced titles now comes from each traced title's own replay terms, with a cross-title control. Part 2 gives the shown shares (mode 3: 18-39 % of m·B, 56-81 % of β·D; mode 2: 100 % and 1-2 %) | The old formula over-predicts the traced titles themselves by 0.08-0.67 ms. CS 1.6 still falls inside its range (+0.22..+0.55 against 0.521), but the control misses by 0.21-0.25 ms, so it is not evidence |
| 3. Quake III's scale 1.000 is contradicted by the measured bytes | **yes** | Replaced the two scalar scales with a per-frame regression on bytes and packets (main), plus bytes only, the reviewer's ratios, and the trace's demo frames as a bound | Old: 10 of 16 fits passed, m 0.90-1.45, β 430-660. New: 2-3 of 8 per transfer, all A', m 1.39-1.45, β 418-575. No B fit passes |
| 4. m is pinned only by mode 2, which may carry a cost the model lacks | **yes; the bias favours P3** | Refits with a mode-2-only cost u from -0.1 to +0.3 ms; P3's exposure to m; a decider that pins m apart from mode 2's extra cost; its conditioning | P3 shows 83-92 % of m·B, so m matters. u = 0.1-0.2 ms lowers m to 0.10-1.09 and raises RtCW P3 by 0.7-3.2 points; u = -0.1 (bytes form) lowers it by 0.6-1.0 point. The reviewer's two-title no-fence run cannot separate m from c_u (rows' cosine 0.998, m ±5.7 cycles/B). A cap sweep on one title can (m ±0.07, c_u ±12 cycles) |
| own: P3 rates were read against both baselines | yes | Each fit is now read against its own baseline; the other is in brackets | — |
| own: "the deciding run" needed a new build | yes | Replaced by the cap sweep, which the existing build supports | — |
| own: the trace's demo frames are only the start of the timed demo | yes | They are the first 564 of 1,260 timed frames. That transfer is now a bound only | — |

## Inputs (read only)

| what | path (under `voodoo-cleanroom/vcr-kmd/evidence/` unless it says otherwise) |
|---|---|
| P1 gate: fps per run, every arm | `perf_1223/glide094m_shadow/round_{cs,q2,q3,rt}/<cell>/results.csv` |
| P1 gate: the shadow logs' close lines | `perf_1223/glide094m_shadow/sflogs/sf_<cell>.log` |
| P1 gate: the simulator's bounds | `perf_1223/glide094m_shadow/speed.txt` (md5 aca59b34...) |
| FIFOSTAT traces (100 window frames each) | `perf_1222/glide094l_fifostat/traces/fifostat_{rt,q3,tse}_fs.bin` |
| the simulator | `perf_1222/shadowsim/shadowsim.py` (md5 4996dc6f...) |
| ring-cost measurements | `perf_1222/ringcost/costs.json`, `summary.txt` |
| P1's knobs and copy paths (GPL, read only, never quoted) | fork 7b4d28e under `voodoo-cleanroom/build/cand-shadow2/build/retro3dfx-glide/glide3x/h5/glide3/src/`: `shadowfifo.c`, `h5shadow.h`, `h5shadowx.h`, `fxcmd.h` |

All md5s are in `checks.txt`.

## Method

### 1. Measured differences [V data.py -> data.json]
- Frame time = 1000 / fps for each run.
- Mode 2 minus m0 and mode 3 minus m0 are differences of means. Their standard errors combine the
  two arms' standard errors.
- B is the bytes and D the packets per timed frame, from the shadow logs' totals (D from mode 3's
  packet count).
  - RtCW and Quake III: the trace gives the pre-demo part (the level upload and the frames before
    the demo), which is taken out [V].
  - CS and Quake II have no trace, so B and D are ranges [I] (method in data.py's docstring).
  - Quake III x32 is given x16's B and D [I: same demo].

| title | m0 frame | m2 - m0 (se) | m3 - m0 (se) | B a frame | D a frame |
|---|---|---|---|---|---|
| CS 1.6 | 7.685 | +0.919 (0.034) | +0.521 (0.040) | 96,932-129,243 | 1,418-1,891 |
| Quake II | 5.780 | +0.776 (0.009) | +0.302 (0.005) | 197,253-263,004 | 2,173-2,898 |
| Quake III x16 | 6.475 | +0.903 (0.007) | +0.518 (0.006) | 241,963 | 1,692 |
| Quake III x32 | 8.177 | +0.489 (0.004) | +0.222 (0.005) | 241,963 [I] | 1,692 [I] |
| RtCW x16 | 9.818 | +1.582 (0.048) | +0.691 (0.099) | 689,135 | 2,780 |

Run spreads (max - min of the runs; m0 / m2 / m3): RtCW 0.243 / 0.104 / 0.472 ms; Quake III x16
0.008 / 0.022 / 0.015 ms [V data.json].

### 2. Replaying P1 as built [V shadowsim_calib.py `model_p1`]
`shadowsim_calib.py` is a copy of `shadowsim.py`. Its changes are marked CALIB. With default
options its output is byte-identical to the original on both traces (`checks.txt`).

`model_p1` replays P1's two modes on the trace's own timeline. Each replay:
- removes the measured stall;
- charges m for each byte and β for each copy call;
- takes the trace's hook out at every session (165 cycles on RtCW, 164 on Quake III), so the
  replay is of an untraced run;
- re-times the bus with shadowsim's model (230 MB/s; the CPU may lead by 940 B).

The two modes:
- **Mode 2** copies only when the backlog passes the 16 KB cap. It copies the whole backlog with no
  fence of its own (`h5shadowx.h:146-182` in fork 7b4d28e; GPL, read, not quoted). Like every copy,
  it fences only every fenceLimit dwords, as Glide does today (`h5shadowx.h:55-84`). It also copies,
  and fences, at the sync points: swap, flush, pending, MakeRoom, the wrap, LFB lock and unlock,
  state and gamma loads (`h5shadowx.h:96-111`; the drain types in the logs, data.json).
- **Mode 3** copies at every packet end and then fences (`h5shadowx.h:96-103`, `:114-119`).

A fence is a locked `xchg`. The model makes it wait until the backlog is no more than `lead_post`:
the part of the 940 B lead that sits beyond the CPU's own write-combining buffers [I]. Four values:
None (a fence costs no wait), 684, 556 and 428 B (256, 384 and 512 B of the lead inside the CPU).

### 3. Two baselines for the untraced m0 frame [V calib.txt, "Baselines"]
- **A'** = the measured traced frame, minus the hook, plus the model's extra stall once the hook
  is gone. RtCW: 9.977 - 0.236 + 0.114 = 9.855 ms. Quake III window: 6.436 ms.
- **B** = the TODAY model replayed with the hook cut (`model_off`). RtCW 9.669 ms; Quake III window
  6.448 ms.
- They differ by the model's own error on today's stall: 1.39 modelled against 1.58 ms measured on
  the traced RtCW frame. The truth is between them [I].
- Both are also computed per window frame, for the regressions below. The per-frame means equal the
  scalars [V calib.txt].
- **Since the review, a fit is read only against its own baseline.** The other baseline is shown in
  brackets.

### 4. Quake III: the window carried to the timed demo (review finding 3) [V calib.txt]
- The window's 100 frames carry 80,904-434,588 B and 584-3,041 packets each; bytes and packets
  correlate at 0.961.
- Bytes a packet run from 112.3 to 187.4 a frame (10th-90th percentile 132.0-177.8). The demo's
  143.0 lies inside, so the transfer interpolates.
- **regBD (main):** for every replayed difference, a least-squares line on (1, B_f, D_f) over the
  window frames, evaluated at the demo's 241,963 B and 1,691.7 packets (the logs).
- Alternatives: **regB** (bytes only); **ratio** (the reviewer's: mode 2 × 0.905, mode 3 × 0.984);
  **regBD-tr** (regBD at the trace's own demo frames, 220,469 B and 1,523.7 packets). The trace
  holds only the first 564 of the demo's 1,260 timed frames, so regBD-tr is a bound, not a
  transfer.
- Demo / window, regBD: mode 2 0.922-0.928, mode 3 0.975-1.018 at four grid nodes.
- With baseline B, the mode-3 regression residual is 0.011-0.017 ms with packets against 0.040-0.061
  ms with bytes only. Packets matter for mode 3, as they should. With A' the residuals are larger
  (0.059-0.062 ms with packets, 0.066-0.090 bytes only): A' carries the measured per-frame noise.

### 5. The fit [V calib.py `grid`, `Model.solve`]
- The replay ran on a grid: m = 0, 1, 2, 3 cycles/B; β = 0, 200, 400, 600 cycles; four lead_post
  values; both modes; both traces. That is 256 replays.
- (m, β) is found by least squares on a bilinear interpolation, weighted by each difference's
  standard error (floored at 0.02 ms). A coarse search (m 0-4 in steps of 0.05, β 0-1,000 in steps
  of 10) is refined twice.
- β above 600 is a linear extrapolation. Direct replays at five fitted points, one past the grid,
  match the interpolation within 0.0012 ms (`checks.txt`).
- Each configuration is fitted three ways: RtCW only, Quake III only, both.
- A joint fit "passes" when every residual is within max(2 se, 0.05 ms).

### 6. The titles with no trace (review finding 2) [V calib.py, "Titles with no trace"]
- Each traced title's mode-3 replay at a fitted point splits into three terms:
  - physics: the replay at m = 0, β = 0;
  - the m term: the replay at (m, 0) minus physics;
  - the call term: the replay at (m, β) minus the replay at (m, 0).
- An untraced title gets (physics + call term) × D / D_n + m term × B / B_n, from each traced title
  n. A shown share is a term over m·B or β·D.
- Control: each traced title is predicted from the other's terms.
- Mode 2 cannot be replayed without a trace. The check is the stall today that would make the
  measured mode-2 cost fit. If it must be negative, mode 2 has a cost the model lacks.

### 7. P3 with the calibrated costs [V calib.py, the P3 step]
- The model is shadowsim's own `model_shadow`: aliased mirror, the design's 16 KB cap, and sites for
  P2, P3 sparse and P3 spread 2/4/8 us.
- Traces: RtCW (ICD share 21.6 %), Quake III x16 (16.3 %, a candidate share) and TSE (22.3 %).
- Every passing joint fit brings its own m, β and lead_post. The main fits (regBD) run every
  placement; the other passing fits run RtCW sparse.
- The copy call is charged at two levels:
  - 0.2 β: a P3 site does not fence (shadow-fifo.md sec. 3.3), so it may cost far less than a P1
    drain [I];
  - 1.0 β: it costs as much as a P1 drain.
- **The site rule (review finding 1).** A site copies min(slice 896, pending, 896 - Q), rounded
  down to 64 B lines; 896 B is the policy's lead and Q the bytes queued for the bus
  (shadowsim_calib.py `model_shadow`, `site`). The design copies whenever that is above 0. `min_copy` makes a site copy only
  when it is at least that many bytes. Two rules: 0 (the design) and 512 B. A scan covers 0-1,024 B.
- The site check stays at ringcost's 34.9 cycles. The sync drains fence (lead_post applies).
- Scans: the call cost at which RtCW sparse reads +3 %, for both rules.

### 8. Finding 4: m apart from mode 2 [V calib.py, "m attribution"]
- P3's exposure to m: the P3 frame's change for m + 0.25, over 0.25 × B.
- Refits with mode 2's measured cost reduced by u, a cost P3 would not pay: u = -0.1, 0.1, 0.2,
  0.3 ms. "Flat" takes u off both titles. "Bytes" takes u off RtCW and u × B_q3 / B_rt off Quake III.
  The negative u is the other sign: a mode-2 cost the model over-counts.
- The deciding runs: P1 mode 2 replayed at caps 16384, 4096, 1024 and 0, the cap copy's call at
  f × β. H0 is the main fit. H1 is the flat u = 0.2 refit, with u in proportion to the cap [I: the
  shape is assumed].
- Conditioning: the Jacobian of those predictions in (m, c_u, u) at the first main fit, with
  c_u = 0.5 β. The weights are the runs' noise only.

## Results

### P1 replayed with zero mirror cost (m = 0, β = 0) [V calib.txt, "Physics"]

| replay | vs A' | vs B | stall in the replay (removed) | fence waits |
|---|---|---|---|---|
| RtCW mode 2 | +1.15 | +1.34 | 2.64 (1.58) | 0 |
| RtCW mode 3, no fence wait | -0.14 | +0.05 | 1.37 (1.58) | 0 |
| RtCW mode 3, lead_post 684 / 556 / 428 | -0.02 / +0.04 / +0.12 | +0.16 / +0.23 / +0.30 | 0.28 / 0.02 / 0.00 | 1.21 / 1.53 / 1.62 |
| Quake III mode 2, demo (regBD) | +0.70 | +0.68 | 1.01 (0.30), window | 0 |
| Quake III mode 3, demo, lead_post None / 684 / 556 / 428 | +0.05 / +0.10 / +0.14 / +0.17 | +0.03 / +0.09 / +0.12 / +0.15 | 0.32 / 0.05 / 0.00 / 0.00, window | 0 / 0.33 / 0.41 / 0.46 |

The mode-2 replay copied 40.9 times a frame on RtCW and 15.5 on Quake III's window. The logs counted
40.4 and 13.9 cap copies a timed frame [V data.json]. The replay's copy time is 0.184 ms (RtCW) and
0.071 ms (Quake III), as in the bound.

### The fits [V calib.txt, "Fits"]

| transfer | lead_post | m (cycles/B) | β (cycles) | residuals: RtCW m2, m3; Quake III m2, m3 (ms) |
|---|---|---|---|---|
| regBD (main) | 556 | 1.39 | 478 | +0.063, -0.176; -0.030, +0.008 |
| regBD (main) | 428 | 1.39 | 428 | +0.062, -0.141; -0.030, +0.008 |
| regB | 684 / 556 / 428 | 1.43 | 575 / 530 / 472 | +0.076..+0.078, -0.156..-0.100; -0.040, +0.005..+0.008 |
| ratio | 684 / 556 / 428 | 1.45 | 525 / 478 / 418 | +0.084..+0.085, -0.197..-0.144; -0.043, +0.008..+0.010 |

All are baseline A'. The pass limits are 0.096 and 0.198 ms for RtCW, 0.05 ms for Quake III.
- **No B fit passes under any transfer.** They miss RtCW mode 2 by +0.157 to +0.229 ms and Quake III
  mode 2 by -0.078 to -0.128 ms.
- regBD-tr passes nothing. Its A' fits need m 1.62-1.63 and miss RtCW mode 2 by +0.146..+0.147 ms.
- **The two titles disagree on m when fitted alone.** RtCW alone gives 1.19-1.20 (A') or 0.66-0.68
  (B). Quake III alone gives 1.64-1.81 (A') or 1.77-1.90 (B), over regBD, regB and ratio. Each
  single-title fit is exact on its own two numbers. In a single-title fit mode 2 sets m and mode 3
  sets β, so the gap is mode 2's: its cost does not scale between the titles the way the model says
  [I]. That is finding 4's question.
- β trades against the fence wait: each step down in lead_post takes 42-70 cycles off β.

Sensitivity: RtCW's mode-3 runs drift upward (92.3, 94.7, 96.1, 96.3, 96.5 fps,
`perf_1223/glide094m_shadow/README.md:43`). Refitting regBD with runs 2-5 (+0.610 ms, se 0.063)
passes A' at lead_post 684 / 556 / 428 with m 1.39 and β 525 / 482 / 428. No B fit passes [V
calib.txt, "Sensitivity"]. The calibration does not depend on the first run.

### Hold-out [V calib.txt "Hold-out"; se and spreads from data.json]

Fit on one title (two numbers, two unknowns: an exact fit) and predict the other, regBD.
Residual = predicted - measured.

| baseline | fit → predict | mode 2 | mode 3 |
|---|---|---|---|
| A' | RtCW → Quake III | -0.053..-0.051 ms: 7 se, 2.3-2.4x the arm's spread | +0.127..+0.234 ms: 23-42 se, 9-16x |
| A' | Quake III → RtCW | +0.148..+0.154 ms: 3 se, 1.4-1.5x | -0.274..-0.147 ms: 1.5-2.8 se, 0.3-0.6x |
| B | RtCW → Quake III | -0.134 ms: 19 se, 6x | -0.041..+0.066 ms: 2-12 se, 0.7-4.5x |
| B | Quake III → RtCW | +0.382..+0.387 ms: 8 se, 3.7x | -0.068..+0.059 ms: under 1 se, at most 0.14x |

No configuration carries both modes both ways inside 3 se. The model is good to tenths of a ms
across titles, not to Quake III's noise.

### Titles with no trace [V calib.txt, "Titles with no trace"]

| title | mode 3 predicted | measured | mode 2: today's stall needed |
|---|---|---|---|
| CS 1.6 | +0.22..+0.55 | +0.521 (0.040) | -0.46..-0.30: **impossible** |
| Quake II | +0.35..+0.86 | +0.302 (0.005) | +0.17..+0.48 |
| Quake III x32 | +0.28..+0.53 | +0.222 (0.005) | +0.66 |

- **Control:** RtCW from Quake III's terms gives +0.94 (measured +0.691, off by +0.25). Quake III
  from RtCW's gives +0.28..+0.30 (measured +0.518, off by -0.235..-0.215). The method's error is as
  big as its ranges, so the table tests nothing [V].
- The pre-review formula assumed mode 3 shows all of m·B and β·D. On the traced titles it gives
  RtCW +1.18..+1.36 and Quake III +0.60..+0.71, over by 0.49-0.67 and 0.08-0.19 ms [V]. CS
  falling inside its old range was luck.
- **CS 1.6's mode 2 still needs a negative stall today**, so mode 2 costs it at least 0.30 ms more
  than the model allows [V arithmetic in calib.txt]. Candidates [I]: commands held in the mirror
  (up to 16 KB) delay the card's start and a card-bound stretch idles; or B is above the log-based
  range. This is the cost finding 4 is about.
- **Quake III x32 is card-bound.** Its mode-2 MakeRoom drains run 2.92 a frame against 0.26 at x16
  [V data.json]. With the same bytes, its costs are 54 % (mode 2) and 43 % (mode 3) of x16's [V
  0.489 / 0.903, 0.222 / 0.518]. A card wait hides CPU cost, and no model here has the card [I].

### Part 2: what the bound left out, with arithmetic

The bound was copy + warm misses [V speed.txt:4,6]:
- RtCW: 0.184 + 0.007 = 0.191 ms. Quake III: 0.071 + 0.003 = 0.074 ms.
- Measured mode 2: 1.582 and 0.903 ms, so 8.3x and 12.2x in ms. The P1 gate's "6-11 times" is in
  rate: -13.88 % / -1.9 % = 7.3x and -12.24 % / -1.1 % = 11.1x [V speed.txt:4,6;
  perf_1223/glide094m_shadow/README.md:46-47].

**Mode 2, in the fitted model** (A', regBD, lead_post 556; calib.txt "Physics" and "Titles with no
trace"):
- RtCW: physics +1.154 ms (bus serialisation and the copy). m·B = 689,135 × 1.3875 / 2,004,540
  cycles/ms = 0.477 ms, all shown. The calls show 2 % of β·D: 0.02 × 2,780 × 477.5 / 2,004,540 =
  0.013 ms. Sum 1.644 ms against 1.582 measured.
- Quake III (demo): +0.701 + 241,963 × 1.3875 / 2,004,540 = 0.168 ms + about 0.004 ms of calls =
  0.873 ms against 0.903 measured.

**Burst serialisation, by hand** [I, arithmetic on data.json's events]. Exposed bus time a frame =
sum over copies of (bytes - 940) / 230 B/us.
- RtCW: cap copies 40.43 × (16,598 - 940) / 230 = 2.752 ms; MakeRoom, wrap and flush drains
  0.71 × (8,290 - 940) / 230 + 0.66 × (8,693 - 940) / 230 + 1.16 × (5,751 - 940) / 230 = 0.069 ms;
  total 2.82 ms against today's stall of 1.58 ms: **+1.24 ms**.
- Quake III: 13.9 × (16,570 - 940) / 230 = 0.945 ms, plus 0.047 ms of drains = 0.99 ms, against
  0.30 ms of stall: **+0.69 ms**.
- With the shadow off, the same RtCW bytes need 689,135 / 230 = 3.00 ms of bus. Only the 1.58 ms
  stall shows in the frame; the rest overlaps Glide's packing and the game. The replay agrees
  within 0.1 ms (+1.15 A', +1.34 B).

**Mirror cost a byte.**
- Fitted: 1.39-1.45 cycles/B, 71-74x the 0.0195 the bound used [V arithmetic].
- ringcost measured the aliased 1 MB ring absolute at 0.277 cycles/B warm, 0.541 cold and 2.946
  polluted, against 0.257, 0.324 and 2.823 for a 16 KB L1 buffer [V perf_1222/ringcost/summary.txt].
  1.39 lies between the warm and the polluted absolute costs [V].
- Finding 4's alternative is m = 0.10 (B) or 0.36 (A') with a 0.2 ms mode-2-only cost. The first
  lies inside ringcost's extra cost over the L1 buffer (0.020 warm to 0.217 cold). The second lies
  between that and the cold absolute cost (0.541) [V]. ringcost cannot choose between them [I]: m
  is a net cost in the game, and the game's own misses after the mirror evicts its lines are not in
  ringcost.

**Mode 3, in the fitted model** (same fit; calib.txt "Titles with no trace"):

| term | RtCW | Quake III (demo) |
|---|---|---|
| physics (fence waits replace the stall) | +0.044 | +0.135 |
| m term | +0.085 = 18 % of m·B (694,348 B × 1.3875) | +0.065 = 39 % of m·B |
| call term | +0.386 = 56 % of β·D (2,871 × 477.5 cycles = 0.684 ms) | +0.326 = 81 % of β·D (0.403 ms) |
| sum / measured | +0.515 / +0.691 | +0.526 / +0.518 |

The shares are why an additive formula over-predicts. On RtCW the bus is the limit, so it hides
more of the per-byte and per-call CPU than on Quake III [I]. RtCW's terms use the trace's own bytes
and packets (694,348 and 2,871).

**What β is made of is not measured.** Candidates [I]:
- the call path: the armed test, the call, the lost-context test, the fence-limit arithmetic and
  the counters (`h5shadowx.h:38-119`);
- the locked `xchg`. It waits for every earlier store, including mirror stores still missing L1, so
  it exposes about one memory latency a packet that mode 2 overlaps;
- partial write-combining lines flushed at every fence, costing bus time while the bus is the limit.

A P3 site has none of the last two (no fence; lines merge across copies). That is why a P3 call
may cost well under β. Cap 0 measures it.

**The simulator had no row for P1's modes.** The bound was its copy cost only
(`perf_1223/glide094m_shadow/README.md:392`) [V]. Its P2 cap copies down to cap - lead, while P1's
cap copies the whole backlog (`h5shadow.h:274-288` in fork 7b4d28e) [V].

### Part 3: P3 [V calib.txt, "P3 summary", the crossing scan and the min_copy scan]

Rates in percent, own baseline (other in brackets). The P2, spread, Quake III and TSE rows use the
two main fits; the RtCW sparse row also includes the six regB and ratio fits.

| trace | placement | call 0.2 β, trickle | call 0.2 β, 512 B | call β, trickle | call β, 512 B | original costs |
|---|---|---|---|---|---|---|
| RtCW | P2 | +5.5..+5.6 (+3.6) | +5.4 (+3.4) | +2.3..+2.7 (+0.4..+0.7) | +4.3..+4.4 (+2.3..+2.5) | +8.0 (+6.0) |
| RtCW | sparse | **+8.4..+8.9 (+6.4..+6.9)** | **+9.3..+9.6 (+7.2..+7.5)** | **+2.8..+4.6 (+0.9..+2.6)** | **+6.6..+7.6 (+4.6..+5.5)** | +15.1 (+12.9) |
| RtCW | spread 2 / 4 / 8 us | +8.8..+9.1 (+6.7..+7.0) | +9.4..+9.7 (+7.4..+7.6) | +4.0..+4.9 (+2.1..+2.9) | +7.0..+7.7 (+5.0..+5.6) | +13.9..+15.6 (+11.8..+13.4) |
| Quake III x16 | sparse | -0.6..-0.5 (-0.4) | -0.1 (+0.1) | -3.9..-3.5 (-3.7..-3.3) | -1.2..-1.1 (-1.1..-0.9) | +3.0 (+3.2) |
| TSE | sparse | -0.4..-0.3 (-0.3..-0.2) | +0.2 (+0.3) | -3.5..-3.1 (-3.4..-3.0) | -0.8..-0.7 (-0.7..-0.6) | +2.6 (+2.7) |

The original simulator's own report said +13.8 % for RtCW sparse (aliased), against the traced
frame [V perf_1222/shadowsim/results/rt.txt:20].

**RtCW sparse, the call cost at which the rate reads +3 %** [V calib.txt, crossing scan]:
- every-site trickle: 554-571 cycles own (377-394 other), that is 1.0-1.3 β (0.7-0.9 β);
- 512 B rule: 1,191-1,230 cycles own (835-874 other), that is 2.1-2.9 β (1.5-2.0 β).

**The site rule, scanned** (fit A' lead_post 556, call β) [V calib.txt, min_copy scan]:

| minimum copy (B) | 0 | 128 | 256 | 384 | 512 | 640 | 768 | 896 | 1,024 |
|---|---|---|---|---|---|---|---|---|---|
| rate own (%) | +4.0 | +4.5 | +5.5 | +6.7 | +7.3 | +7.7 | +7.8 | +7.7 | -2.7 |
| copy calls a frame | 2,331 | 2,132 | 1,768 | 1,281 | 1,053 | 894 | 806 | 767 | 585 |
| forced copies a frame | 5.6 | 5.7 | 7.1 | 10.9 | 15.4 | 16.8 | 20.8 | 30.0 | 582.4 |

- Fewer, larger copies cut the call time (0.555 to 0.251 ms at 512 B) and add a little stall
  (0.020 to 0.036 ms) [V calib.txt P3 rows].
- The rule has a plateau from 512 to 896 B. At 1,024 B, more than the 896 B slice, no site can ever
  copy: everything waits for the cap, and the rate drops to -2.7 %. The rule must stay at or under
  the slice [V].
- At call 0.2 β the same scan runs +8.8 % (0 B) to +9.6 % (640-768 B) [V].

**Where the RtCW gain goes** (fit A' 556, sparse, call β) [V calib.txt P3 rows; the CLI report in
checks.txt]:
- P3 removes the 1.58 ms stall.
- It pays copy 0.185, misses 0.481 and drain stall 0.020-0.036 ms. Sites cost 0.068 ms.
- Calls: 2,331 × 477.5 cycles = 0.555 ms with the trickle; 1,053 × 477.5 = 0.251 ms with the 512 B
  rule.
- Quake III and TSE have little stall to remove: 0.30 ms of 6.5 and 1.0 ms of 26.2 [V calib.txt
  "Baselines"; perf_1222/shadowsim/results/tse.txt:6-7]. Their mirror and call costs are bigger
  than that. Neither gains.

### Finding 4: how much of P3's answer depends on m [V calib.txt, "m attribution"]

**P3 shows 83-92 % of m·B** (0.286-0.319 ms per cycle/B on RtCW sparse). So if m is too high by
0.5 cycles/B, P3 is under-predicted by 0.14-0.16 ms. At the main fit that is 1.6-1.9 points
(9.473 - 0.143 ms reads +5.6 % against +4.0 %; 9.187 - 0.160 ms reads +9.2 % against +7.3 %) [V
arithmetic].

**Refits for a mode-2 cost P3 would not pay (u).** RtCW P3 sparse at call β, own baseline:

| u (ms) | form | passing fits | m | β | trickle | 512 B |
|---|---|---|---|---|---|---|
| -0.1 | flat | none (best shown) | 1.90 (A'), 1.63 (B) | 385, 470 | +1.4..+3.4 | +4.4..+5.9 |
| -0.1 | bytes | 2 (A') | 1.68 | 402-455 | +3.4..+4.0 | +6.3..+6.6 |
| 0 | main | 2 (A') | 1.39 | 428-478 | +4.0..+4.6 | +7.3..+7.6 |
| 0.1 | flat | 6 (2 A', 4 B) | 0.88 (A'), 0.61 (B) | 468-662 | +2.4..+5.8 | +7.0..+9.3 |
| 0.1 | bytes | 2 (A') | 1.09 | 450-502 | +4.7..+5.3 | +8.3..+8.6 |
| 0.2 | flat | 6 (2 A', 4 B) | 0.36 (A'), 0.10 (B) | 508-708 | +3.5..+7.0 | +8.5..+10.8 |
| 0.2 | bytes | 2 (A') | 0.80 | 472-525 | +5.3..+6.0 | +9.2..+9.5 |
| 0.3 | flat | none (best shown) | 0.00 | 535, 598 | +5.1..+7.8 | +9.4..+11.9 |
| 0.3 | bytes | 2 (A') | 0.51 | 495-548 | +6.0..+6.7 | +10.1..+10.4 |

- The lowest chi2 by u (flat): -0.1: 22.4; 0: 6.2; 0.1: 2.6; 0.2: 0.02 (B); 0.3: 20.9 [V]. The data
  lean toward a mode-2-only cost of 0.1-0.2 ms. Four numbers and three unknowns make that weak
  evidence [I].
- **The bias runs in P3's favour.** A positive u lowers m and raises P3. The other sign does not
  fit in the flat form, and in the bytes form it lowers P3 by 0.6-1.0 point.
- On the other baseline the passing fits' 512 B rule stays at +4.3 % or more [V calib.json, with
  the frame ratio 9.6694 / 9.8547].
- Under the best-fitting refits the trickle's +3 % crossing moves to 608-857 cycles own [V calib.txt
  "under the u fits"].

**Why the decider is a cap sweep and not the reviewer's two-title run** [V calib.txt]:

| run set | m ± | c_u ± | u ± |
|---|---|---|---|
| RtCW and Quake III at cap 0 | 5.7 cycles/B | 503 cycles | - |
| Quake III caps 16384 and 0 | 0.058 | 11 | - |
| Quake III caps 16384, 4096, 1024, 0 | 0.068 | 12 | 0.012 ms |
| the same plus RtCW caps 16384 and 0 | 0.066 | 12 | 0.012 ms |

At cap 0 the two titles' rows point the same way (cosine 0.998, with c_u per 100 cycles). RtCW
carries 248 B a packet and Quake III 143, but RtCW's bus hides more of m, which cancels most of the
difference [I]. Cap 16384 is almost all m (0.121 ms per cycle/B, 0.001 ms per 100 cycles), so one
title at two caps is well conditioned (cosine 0.67). These are the runs' noise only; the model's
own error adds to them.

## Limits

- The bus model is shadowsim's: 230 MB/s and a 940 B lead. It under-counts today's RtCW stall by
  12 % (1.39 against 1.58 ms) [V]. The A'/B pair carries that.
- No card model. Card-bound frames (Quake III x32, likely Quake II) hide CPU cost, and the replay
  keeps the card's finish as today [I].
- m and β are fitted. What they are made of is inferred. β is for a fenced call; P3's call is not
  fenced, so its cost is the open number.
- The window-to-demo transfer is a regression across the window's frames. The demo's own frames
  were traced only for the first 564 of 1,260 [V data.json]. The transfer choice moves m by up to
  0.06 cycles/B and β by about 50 cycles at the same lead_post [V].
- Quake III and TSE's P3 rates are at their trace windows, not their timed runs. TSE's window frame
  (26.2 ms) is heavier than its timed cell (51.3 fps = 19.5 ms) [V
  perf_1222/glide094l_fifostat/round_tse.log]. They are information only. The sec. 7.4 rule is
  RtCW's.
- Quake III's ICD share of 16.3 % is a candidate, not a profile.
- The model misses RtCW's mode 3 by 0.10-0.20 ms in the passing fits and by up to 0.27 ms in the
  hold-out: 1.0-2.8 % of the frame [V]. The trickle's margin is that size.
- H1's shape (an extra cost in proportion to the cap) is assumed [I].
- c_u from cap 0 is a copy from P1's room hook. A P3 site runs the same copy from the ICD's sites.
  The call overheads should be close, but they are not the same code path [I].
- Not modelled, as in shadowsim: MakeRoom's wrap drain timing; the forced-32-bpp LFB path; any card
  idle caused by commands held in the mirror (the likely CS 1.6 term, and perhaps u).

## Files

| file | what |
|---|---|
| `README.md` | this |
| `data.py` -> `data.json` | the measured inputs: per-run frame times, differences, B, D, mode-2 events |
| `shadowsim_calib.py` | the calibrated copy of `shadowsim.py`. CALIB changes; defaults byte-identical. Since the review: `min_copy` (also `--min-copy`) and copy calls counted by kind |
| `calib.py` -> `calib.txt`, `calib.json` | replays, transfers, fits, hold-out, untraced titles, P3, the crossing and min_copy scans, the u refits, the deciding runs and their conditioning, sensitivity. `calib.json` also keeps the grid |
| `checks.txt` | md5s of the inputs and outputs; the copy-equals-original check; a CLI cross-check; the grid-node replay check; interpolation against direct replays; the P1 source lines read |

## How to re-run (host only, about 5.5 minutes)

```
cd voodoo-cleanroom/vcr-kmd/evidence/perf_1223/rtlevers/calib
python3 -B data.py      # writes data.json
python3 -B calib.py     # writes calib.txt and calib.json (about 5.5 minutes)
```

The copy's CLI takes the calibrated fields: `--lead-post`, `--call-cycles`, `--hook-cut N|trace`,
`--cap-keep`, `--fence-sync` and `--min-copy`. With `--hook-cut`, its printed "% rate" is still
against the traced frame, so compare its frame ms with calib.txt's baselines instead. For a P3 row,
leave `--cap-keep` out: P3 uses the design's cap. `checks.txt` has a worked example.
