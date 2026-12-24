# shadowsim: the shadow FIFO simulator (P0, design sec. 7.4)

Clean-room lane, V5 6000 on `.124`, built 2026-12-22. It runs on the host only and never talks to a
box. The specification is [`docs/research/v5-1222/shadow-fifo.md`](../../../../docs/research/v5-1222/shadow-fifo.md):
§2, §4 and §5 for the mechanism, §7.1 for the model, §7.4 for what P0 adds, and §9 for the gates.
The question it answers before any shadow FIFO code is written: **would a cached shadow buffer,
copied out at Glide's room checks (P2) and at sites inside the ICD (P3), make RtCW faster on the
V5 6000, and by how much?**

| file | what |
|---|---|
| `shadowsim.py` | the simulator: **a copy of `glide094l_fifostat/fifosim.py`** (md5 `2aab847458db74a9ed25c959541d44a7`) plus §7.4. The reader, the TODAY model with its self-check, and design (b) are fifosim's, unchanged. `shadowsim.py fifosim TRACE ...` still runs fifosim's own command line. That folder belongs to the armed FIFOSTAT step, and nothing in it was touched. |
| `gentrace.py` | synthetic traces in **exactly the a23e3d1 format**, with known answers (below) |
| `mutate.py` | breaks each rule in turn and records which test catches it (the table below) |

## Result: GO for P1, with the aliased mirror (2026-12-23)

**Superseded for P2/P3 (2026-12-24, after review):** P1's measured arms re-calibrated this model, unchanged, in [`../../perf_1224/shadowsim2/`](../../perf_1224/shadowsim2/README.md):
RtCW sparse, aliased, central +11.4 %: GO by the rule, but NOT ROBUST. The 29 of 41 calibrations within 1 point of P1
span +1.3 to +11.8 %, and five are below +3 %. P2's RtCW cell is the discriminator. The plain mirror is NO-GO.

Run on the real traces (`../glide094l_fifostat/traces/`, archived with md5s) with the costs the ring-cost step
measured on `.124` (`../ringcost/costs.json`: **MEASURED**). The reports are in `results/`.

| title | self-check | P3 sparse, plain mirror | P3 sparse, aliased mirror |
|---|---|---|---|
| **RtCW 16-bit** (the decision) | PASS (11 %) | +4.2 % | **+13.8 %** |
| Quake III 16-bit (ICD share 16.3 %, a candidate) | PASS | -2.6 % | +2.4 % |
| Serious Sam TSE | PASS | -2.1 % | +1.9 % |
| UT 436 GlideDrv | **FAIL** | -1.3 % | +1.7 % (UNVERIFIED) |
| DOOM 3 | NOTHING TO CHECK | -0.1 % | 0 (its traced frames are not its timedemo) |

- **The go/no-go (design section 7.4): GO.** No marks were recorded, and the sparse placement predicts +4.2 %
  (plain) and +13.8 % (aliased) for RtCW, both at or over +3 %. P2 alone (copy-out at Glide's own room checks)
  predicts +3.3 % plain and +8.0 % aliased.
- **The mirror is the aliased one.** The ring-cost step's rule (a plain mirror over 0.3 ms a frame) already
  says so, and the plain mirror's misses (0.914 ms a frame) make Quake III and Serious Sam slower.
- **Robust to the cost variants:** RtCW with the `movq` copy, a cold or polluted cache, and either
  `PREFETCHW` placement gives +3.7 to +5.1 % plain and **+13.2 to +14.3 %** aliased (`results/rt_*.txt`).
- **What the prediction rests on:** fifosim's model of today's stall (11 % error on RtCW), the ICD's share of
  RtCW's frame (21.6 %, from the exe), and everything the reports list under "not modelled". A P2/P3 build
  that keeps the trace compares measured frames against these predictions cell by cell.

## What §7.4 added to fifosim

Tags: `[V]` is pinned by a test against a known answer; `[I]` is the design's inference, with a
switch to turn it off.

1. **ICD site sets for P3**, beside P2's sites at every room check:
   - `sparse`: three sites in the ICD's stretch of each gap (the pipeline's start, between its
     stages, before the `grDrawVertexArray` chunk); the next room check is the fourth. Each site
     copies at most one lead. `[V]`
   - `spread`: virtual sites every 2, 4 and 8 µs over the ICD's stretch (`--spread-us`). `[V]`
   - `marks`: sites at the trace's mark records. **The a23e3d1 format has no mark record**
     (`grFifoStatMarkExt` does not exist yet; §7.4 "Wanted for P3", 2). Such a trace reports
     `no marks in this trace`, and the marks placement is not predicted. It is never replaced by
     another placement. `[V]`
   - The mark record's type is `--mark-type` (default 14). A record's type is 4 bits and a23e3d1
     defines 0-13, so only **14 or 15** is accepted: any other value exits 2, because that type's
     records would be read as marks. `[V]`
   - **A trace that HAS marks decides on them or not at all.** If `--placements` leaves `marks`
     out, the report says `marks (record type T): N - LEFT OUT by --placements: no decision` and
     every decision is NO DECISION; it never prints "no marks", and sparse or spread never decide
     in their place. The same holds when a trace has no records of the mark type but has records
     of a type a23e3d1 does not define (marks under another `--mark-type`?). `[V]`

   Where the ICD's stretch sits and how long it is are `[I]`:
   - it is the **end** of each gap, just before the next Glide burst (§5.4);
   - its length is the ICD's share of the frame, spread over the gaps in proportion to their
     length;
   - the frame's first stretch (the game's logic) holds no ICD work and nothing to copy, because
     the swap ended drained (§7.1).
2. **The cap** (§5.3). A room check that finds more than `--cap` bytes pending (default 16384)
   copies down to cap − L, stalling as needed. `[V]` §5.3 also sets the cap's limits, against
   the trace's largest packet and its FIFO size (`fifo_bytes` in the header,
   `gc->cmdTransportInfo.fifoSize`):
   - every mirror needs **cap + 2 × the largest packet < the FIFO − 32**;
   - an aliased mirror also needs **cap + the largest packet < 64 KB**.

   A cap that breaks one makes that mirror kind's decision **INVALID**, with the limit named
   (`[INVALID: ...]` on the kind's header). An INVALID kind never decides the overall.
   `--no-cap` breaks both limits, and so does a trace with no FIFO size. `[V]`
3. **The lock window's write-through** (§4.1, §4.2), as glfb.c keeps `lfbLockCount` (a23e3d1):
   - a lock that succeeded adds one, an unlock that succeeded takes one away; **a failed unlock
     leaves the count** (`_grLfbUnlock` changes it only when `rval`);
   - every session end with the count above 0 drains everything pending;
   - **a call's own packets are written with the count at 0**: `_grLfbLock` and `_grLfbUnlock`
     save it, zero it for their packets and set it after them. A nested lock's or an unlock's own
     packets are therefore not written through, and a region read or write (a lock, no packets,
     an unlock) leaves the count as it found it. `[V]`
4. **`grLfbUnlock` is a drain point**, at its entry and at its end (§4.2). `_grLfbLock` drains
   right before its idle block, after its own packets, so **an idle lock's read waits for the
   lock's own last drain**; a region read's reads do the same after its inner lock. A NOIDLE lock
   has no read. `[V]`
5. **The mirror's costs are parameters.** They are cycles a byte of cache misses writing the
   mirror (plain: a 1 MB ring; aliased: a 64 KB section mapped 16 times), the copy-out's issue
   rate, a site check's cycles and a per-packet cost. The defaults are §7.2's estimates and are
   **UNMEASURED** (table below). Every prediction then carries `PROVISIONAL: costs UNMEASURED`
   until `--costs` gives the ring-cost step's measurements
   ([`../ringcost/`](../ringcost/README.md): `costs.json`). `[V]` for the charging; the numbers
   themselves are `[I]`.

   A `--costs` file counts as **MEASURED** only when all of these hold, and otherwise every
   prediction is PROVISIONAL and the report prints an `UNMEASURED: <why>` line for each:
   - it says `"measured": true` (the JSON bool: a missing key, `"yes"` or `1` is not);
   - it has `site_cycles` (without it the site check would be §7.2's 40 cycles);
   - it has `tsc_hz`, within 2 % of the trace's clock (cycles counted on another clock are not
     this machine's).

   `rcstep.py costs` writes `"measured": true` only under `--expect-cpu` (the run's CPU checked).
   Values hand-set on the command line (`--miss-plain` and the rest) are UNMEASURED too.
6. **The self-check's verdict on every prediction.** Unless fifosim's TODAY model reproduces the
   measured stall (in total and frame by frame) and says PASS, every prediction is marked
   `UNVERIFIED: the self-check said <verdict>`: FAIL, and also NOTHING TO CHECK (the measured
   stall is under 1 % of the frame, so there was nothing to reproduce) and NO FRAMES. `[V]`
7. **The predictions.** For P2 and for P3 under each placement, for a plain and an aliased mirror,
   it reports the frame time against the measured frames, and the frame-rate change
   (`frame / (frame − net) − 1`, §7.1). Each comes with its parts: stall removed, drain stall,
   read waits, MakeRoom, copy, misses, sites, and how many KiB a frame were trickled, copied by the
   ICD, forced, drained or written through.
8. **The go/no-go** (§7.4), for each mirror kind:
   - **GO** when marks predict at least +3 %, or, with no marks, when sparse does;
   - **RECORD THE MARKS FIRST** when only spread reaches +3 %;
   - **NO-GO** when marks, or sparse with no marks, were predicted and fall short;
   - **NO DECISION** when what the rule decides on was not predicted: no marks and no sparse
     (spread alone never decides), marks left out by `--placements`, or no ICD share;
   - **INVALID** when the cap breaks a §5.3 limit for that kind (item 2).

   The rule is RtCW's. For another title every decision is tagged `information only: the sec. 7.4
   rule is RtCW's`.

   **`GO/NO-GO overall:`** is the best decision of the kinds that decided (GO, then RECORD THE
   MARKS FIRST, then NO-GO; on a tie the plain mirror is named). It names a kind that is INVALID
   or NO DECISION, and when no kind decided it says NO DECISION or INVALID. **It carries the
   tags** of the decision it repeats: `PROVISIONAL: costs UNMEASURED`, `UNVERIFIED: the self-check
   said <verdict>`, `information only`. The JSON has it as `gonogo_overall` (with the tags) and
   as `gonogo_overall_decision` / `_kind` / `_why` / `_tags`.

   **The `--csv`** has one row a frame: `frame, selfcheck, costs, frame_ms, meas_stall_ms,
   model_stall_ms`, then each kind's and placement's frame time. Every row carries the self-check's
   verdict and MEASURED or UNMEASURED, so a row read on its own cannot pass for a verified,
   measured prediction.

Also `[I]`, each with its switch:
- MakeRoom's stall loop drains at its entry, and the copy runs inside the measured wait
  (`--no-mr-drain`).
- A read of the card waits for the bytes the mirror has copied ahead of it: PCI ordering, seen
  from the other side (`--no-read-wait`).
- A site copies whole 64-byte lines, up to the policy's lead (896 B) and its slice (896 B).

`--no-cap`, `--no-lock-wt` and `--no-unlock-drain` turn off items 2-4. With every addition off,
the model is fifosim's design (b), frame for frame; a test holds it to that.

### The defaults (UNMEASURED: sec. 7.2's estimates)

They are converted at the measured 2004.55 MHz and RtCW's 699,926-byte frame:

| `--cost-preset` | plain miss | aliased miss | copy-out issue | site check | per packet |
|---|---|---|---|---|---|
| `low` | 0.2 ms/frame = 0.573 cycles/B | 0.05 ms = 0.143 | 0.05 ms = 14,000 MB/s | 30 cycles | 0 |
| **`mid`** (default) | 0.5 ms = 1.432 | 0.05 ms = 0.143 | 0.125 ms = 5,600 MB/s | 40 | 0 |
| `high` | 0.8 ms = 2.291 | 0.05 ms = 0.143 | 0.2 ms = 3,500 MB/s | 50 | 0 |

The policy's constants:
- lead L = 896 B (14 lines, under the measured ~940 B);
- slice 896 B, cap 16384 B, 64-byte lines;
- an aliased mirror needs cap plus the largest packet under 64 KB;
- the bus is 230 MB/s (fifosim's `--bus-mbps`);
- a gap shorter than 1 µs is packing inside a burst, not ICD work `[I]`.

The ICD's share of the frame is taken from the trace's exe (§7.2), or given with `--icd-frac`:

| exe | share | from |
|---|---|---|
| `WolfMP.exe`, `WolfSP.exe` (RtCW) | 2.04 of 9.45 ms = 21.6 % | §7.1/§7.2 |
| `SeriousSam.exe` | 4.5 of 20.2 ms (TSE; TFE has the same exe name and no number) | §7.2 |
| `doom3.exe` | 51 % | §7.2 |
| `UnrealTournament.exe`, `Unreal.exe`, `DeusEx.exe` | 0: UE1 through g2on3, so P3 = P2 | §7.2 |
| `quake3.exe` | **none**: give `--icd-frac`. A candidate is 0.163, `retrogl.dll`'s share of the samples in `perf_1216/glide094/ab_quake/prof_q3_c.report.txt` (an older build) | |
| `quake2.exe`, `hl.exe` | none: card- or game-bound, so §7.2 expects 0 | |

## Running it on the real traces, once they exist

**No real trace exists yet.** The FIFOSTAT step (`../glide094l_fifostat/run_fifostat.sh`, armed and
queued on `.124`) fetches them to `glide094l_fifostat/traces/fifostat_<t>_fs.bin`, for `t` = `rt`,
`tse`, `q3`, `ut`, `d3`. **Read them there. Never write into that folder.** Results go into a new
`shadowsim/results/`:

```bash
T=voodoo-cleanroom/vcr-kmd/evidence/perf_1222/glide094l_fifostat/traces
S=voodoo-cleanroom/vcr-kmd/evidence/perf_1222/shadowsim
C=voodoo-cleanroom/vcr-kmd/evidence/perf_1222/ringcost/costs.json   # after the ring-cost step ran
mkdir -p $S/results
# RtCW: the decision (its ICD share comes from the exe)
python3 -B $S/shadowsim.py $T/fifostat_rt_fs.bin --costs $C \
    --json $S/results/rt.json --csv $S/results/rt.csv | tee $S/results/rt.txt
# without the ring-cost step: bracket with the three presets (every line PROVISIONAL)
for p in low mid high; do python3 -B $S/shadowsim.py $T/fifostat_rt_fs.bin --cost-preset $p > $S/results/rt_$p.txt; done
# Quake III has no ICD share in the design: give the candidate, and say so
python3 -B $S/shadowsim.py $T/fifostat_q3_fs.bin --icd-frac 0.163 --costs $C > $S/results/q3.txt
# the other titles, for information
for t in tse ut d3; do python3 -B $S/shadowsim.py $T/fifostat_${t}_fs.bin --costs $C > $S/results/$t.txt; done
# fifosim's own report, unchanged
python3 -B $S/shadowsim.py fifosim $T/fifostat_rt_fs.bin
```

The ring-cost step writes variants beside `costs.json`: `costs_movq.json`, `costs_cold.json`,
`costs_polluted.json`, and `costs_warm_hook.json` / `costs_warm_block.json` for `PREFETCHW`. Each
runs the same way. `costs_movq.json` is P4's "MMX copy" knob. §3.5's rule (a plain mirror over
0.3 ms per 700 KB moves the aliased mirror into P1) is printed in the ring-cost step's
`summary.txt`.

Exit status:
- 0: the trace was read and modelled, and the self-check did not FAIL;
- 1: the self-check FAILED (the predictions are printed, marked UNVERIFIED);
- 2: the trace could not be read, no frame could be modelled, or an argument is wrong.

## Synthetic traces: `gentrace.py`

```bash
python3 -B gentrace.py demo {burst,rtcw,lock,marks} OUT.bin [--script OUT.txt] [--frames N]
```

It writes a trace and prints its known answers as JSON:
- the sessions, the bytes and the direct-mode stall, frame by frame;
- every stretch with no Glide call (where an ICD site could sit).

The writer is a call-for-call port of the trace's own state machine. Every call is also one line
of a replay script, which `tests/native/harness/h5_fifostat_replay.c` feeds to the **true C code**:
the fork's `h5fifostat.h`, pinned as `tests/native/h5fifostat_pin.h`. The test requires both files
to be byte-identical, so "exactly the a23e3d1 format" is checked, not claimed.

`marks` writes hypothetical mark records (record type 14). Such a file is **not** an a23e3d1
trace, and the demo says so.

On the `rtcw` demo with the default (UNMEASURED) costs, the self-check PASSes and the report ends:

    GO/NO-GO (plain mirror, sec. 7.4): GO - no marks; sparse predicts +9.4 % >= +3 %  [PROVISIONAL: costs UNMEASURED]
    GO/NO-GO (aliased mirror, sec. 7.4): GO - no marks; sparse predicts +9.9 % >= +3 %  [PROVISIONAL: costs UNMEASURED]
    GO/NO-GO overall: GO (plain mirror)  [PROVISIONAL: costs UNMEASURED]

That is a synthetic scene, not a prediction for the game.

## Tests and mutations

- **`tests/python/test_shadowsim.py`**: 47 tests, all passing. They cover each addition against
  a known answer, the go/no-go on each side of +3 %, marks never faked, the self-check's FAIL
  and NOTHING TO CHECK marking every prediction, the costs (defaults, `--costs`, PROVISIONAL),
  and the byte-for-byte generator check through the native harness. Added after the review of
  `dee260df` (2026-12-22): the overall line, JSON and CSV carry the tags and the verdict; what a
  `--costs` file must prove to be MEASURED; `--mark-type` 14/15 only; NO DECISION when marks are
  left out or nothing the rule decides on was predicted; INVALID at each §5.3 limit; the lock
  count as glfb.c keeps it, case by case; a call's read after its own last drain.
- **`test_fifosim.py`** (27) and **`test_fifostep.py`** (11) still pass. `fifosim.py`'s md5 is
  unchanged.
- **`test_h5_shadowfifo_design.py`** (12) passes.
- **`mutate.py`** copies a module with **one** rule broken and runs `test_shadowsim.py` against the
  copy. The originals are never edited. A mutation whose text is not found exactly once is
  reported BAD; one that no test catches is SURVIVED and fails the run. Regenerate the table with
  `python3 -B mutate.py --markdown` (about 70 s). On 2026-12-22, after the review fixes,
  **65 mutations, 65 caught** (M32-M62 are the review's: the tags, the CSV, the costs file, the
  mark type, NO DECISION, INVALID, NOTHING TO CHECK and the lock count):

| id | rule broken | result | first failing test |
|---|---|---|---|
| M1 | the cap is enforced at the room check | caught | `test_the_cap_copies_down_to_cap_minus_the_lead` |
| M2 | the cap copies down to cap - L (not to cap) | caught | `test_the_cap_copies_down_to_cap_minus_the_lead` |
| M3 | a lock window writes through at every session end | caught | `test_a_lock_window_drains_at_every_session_end` |
| M4 | only a lock that succeeded opens a window | caught | `test_a_lock_window_drains_at_every_session_end` |
| M5 | grLfbUnlock is a drain point | caught | `test_a_lock_window_drains_at_every_session_end` |
| M6 | a site copies only what is pending (the ICD covers only its backlog) | caught | `test_with_every_addition_off_it_is_fifosims_design_b_frame_for_frame[rtcw]` |
| M7 | a site copies at most one lead (never stalls) | caught | `test_with_every_addition_off_it_is_fifosims_design_b_frame_for_frame[rtcw]` |
| M8 | no ICD sites in the stretch after the swap | caught | `test_the_stretch_after_a_swap_has_nothing_to_copy` |
| M9 | the ICD's stretch is the END of each gap | caught | `test_the_icd_stretch_is_the_end_of_each_gap_and_its_share_of_the_frame` |
| M10 | the stretches add up to the ICD's share of the frame | caught | `test_the_icd_stretch_is_the_end_of_each_gap_and_its_share_of_the_frame` |
| M11 | sparse: three sites a stretch | caught | `test_the_site_sets` |
| M12 | spread: the placement's own period | caught | `test_the_site_sets` |
| M13 | absent marks are reported, never faked | caught | `test_the_site_sets` |
| M14 | the self-check can FAIL | caught | `test_the_self_check_fails_where_today_cannot_reproduce_the_stall_and_marks_it` |
| M15 | a prediction carries UNVERIFIED when the self-check did not PASS | caught | `test_the_self_check_fails_where_today_cannot_reproduce_the_stall_and_marks_it` |
| M16 | GO at +3 % exactly (>=) | caught | `test_gonogo_rules_on_each_side_of_three_percent` |
| M17 | the threshold is +3 % | caught | `test_gonogo_rules_on_each_side_of_three_percent` |
| M18 | spread alone means RECORD THE MARKS FIRST, not GO | caught | `test_gonogo_rules_on_each_side_of_three_percent` |
| M19 | marks decide when the trace has them | caught | `test_marks_absent_is_reported_never_faked` |
| M20 | unmeasured costs are marked PROVISIONAL | caught | `test_gonogo_end_to_end_each_side_of_three_percent` |
| M21 | the mirror's misses and per-packet cost are charged | caught | `test_the_mirror_costs_are_charged` |
| M22 | the copy-out is charged at its rate | caught | `test_the_mirror_costs_are_charged` |
| M23 | a site check costs time | caught | `test_with_every_addition_off_it_is_fifosims_design_b_frame_for_frame[rtcw]` |
| M24 | MakeRoom's stall loop drains | caught | `test_makerooms_drain_runs_inside_the_measured_wait` |
| M25 | MakeRoom's drain runs inside the measured wait | caught | `test_makerooms_drain_runs_inside_the_measured_wait` |
| M26 | a read of the card waits for the bytes copied ahead of it | caught | `test_a_read_after_a_drain_waits_for_the_whole_backlog` |
| M27 | a site copies whole 64-byte lines | caught | `test_a_site_copies_whole_lines` |
| M28 | the default costs are sec. 7.2's estimates | caught | `test_the_costs_default_to_the_designs_estimates` |
| M29 | RtCW's ICD share is 2.04 of 9.45 ms | caught | `test_the_costs_default_to_the_designs_estimates` |
| M30 | the shadow removes today's measured stall | caught | `test_with_every_addition_off_it_is_fifosims_design_b_frame_for_frame[rtcw]` |
| M31 | a sync point drains what is pending | caught | `test_with_every_addition_off_it_is_fifosims_design_b_frame_for_frame[rtcw]` |
| M32 | the overall decision carries its kind's tags | caught | `test_nothing_to_check_tags_every_decision_unverified` |
| M33 | the overall's tags are the deciding kind's (or the run's) | caught | `test_nothing_to_check_tags_every_decision_unverified` |
| M34 | every CSV row carries the self-check's verdict | caught | `test_the_overall_decision_carries_its_tags_in_the_report_the_json_and_the_csv` |
| M35 | every CSV row carries the costs' state | caught | `test_the_overall_decision_carries_its_tags_in_the_report_the_json_and_the_csv` |
| M36 | a costs file must say "measured": true, the bool | caught | `test_a_costs_file_is_measured_only_when_it_says_so_and_matches_the_trace` |
| M37 | costs_state: anything but measured True is UNMEASURED | caught | `test_a_costs_file_is_measured_only_when_it_says_so_and_matches_the_trace` |
| M38 | a costs file with no site_cycles is UNMEASURED | caught | `test_a_costs_file_is_measured_only_when_it_says_so_and_matches_the_trace` |
| M39 | a costs file with no tsc_hz is UNMEASURED | caught | `test_a_costs_file_is_measured_only_when_it_says_so_and_matches_the_trace` |
| M40 | costs counted on another clock are UNMEASURED | caught | `test_a_costs_file_is_measured_only_when_it_says_so_and_matches_the_trace` |
| M41 | the TSC tolerance is 2 % | caught | `test_a_costs_file_is_measured_only_when_it_says_so_and_matches_the_trace` |
| M42 | --mark-type refuses a type a23e3d1 defines | caught | `test_the_mark_type_must_be_one_a23e3d1_leaves_free` |
| M43 | --mark-type is 4 bits | caught | `test_the_mark_type_must_be_one_a23e3d1_leaves_free` |
| M44 | no marks and no sparse is NO DECISION, never NO-GO | caught | `test_gonogo_rules_on_each_side_of_three_percent` |
| M45 | a trace with marks that --placements leaves out decides nothing | caught | `test_marks_left_out_or_never_predicted_decide_nothing` |
| M46 | records of an undefined type that are not the marks decide nothing | caught | `test_the_mark_type_must_be_one_a23e3d1_leaves_free` |
| M47 | a kind whose cap breaks sec. 5.3 is INVALID | caught | `test_a_cap_that_breaks_a_sec_5_3_limit_is_invalid` |
| M48 | an aliased mirror needs cap + the largest packet < 64 KB | caught | `test_a_cap_that_breaks_a_sec_5_3_limit_is_invalid` |
| M49 | every mirror needs cap + 2 x the largest packet < the FIFO - 32 | caught | `test_a_cap_that_breaks_a_sec_5_3_limit_is_invalid` |
| M50 | the FIFO limit makes BOTH kinds INVALID | caught | `test_a_cap_that_breaks_a_sec_5_3_limit_is_invalid` |
| M51 | no cap (--no-cap) is INVALID | caught | `test_a_cap_that_breaks_a_sec_5_3_limit_is_invalid` |
| M52 | a trace with no FIFO size cannot pass sec. 5.3 | caught | `test_a_cap_that_breaks_a_sec_5_3_limit_is_invalid` |
| M53 | NOTHING TO CHECK is UNVERIFIED too (only PASS verifies) | caught | `test_nothing_to_check_tags_every_decision_unverified` |
| M54 | a nested lock's own packets are written with the count at 0 | caught | `test_the_lock_count_is_glfbs[nested lock-2]` |
| M55 | an unlock's own packets are written with the count at 0 | caught | `test_the_lock_count_is_glfbs[unlock's own-1]` |
| M56 | a region's own packets are written with the count at 0 | caught | `test_the_lock_count_is_glfbs[write in lock-1]` |
| M57 | the count is back after a region | caught | `test_the_lock_count_is_glfbs[write in lock-1]` |
| M58 | a failed unlock leaves the count | caught | `test_the_lock_count_is_glfbs[failed unlock-3]` |
| M59 | a lock that succeeded adds one to the count | caught | `test_a_lock_window_drains_at_every_session_end` |
| M60 | an unlock that succeeded takes one away | caught | `test_a_lock_window_drains_at_every_session_end` |
| M61 | an idle lock's read waits for its own last drain | caught | `test_a_calls_read_waits_for_its_own_last_drain[lock]` |
| M62 | a region read's reads wait for its own last drain | caught | `test_a_calls_read_waits_for_its_own_last_drain[region read]` |
| G1 | the generator: the per-type event cap (seen >= cap) | caught | `test_the_generator_writes_byte_for_byte_what_the_c_trace_code_writes` |
| G2 | the generator: the window ends at its last frame | caught | `test_the_generator_writes_byte_for_byte_what_the_c_trace_code_writes` |
| G3 | the generator: a session stalls when the CPU is a lead ahead of the bus | caught | `test_a_burst_plus_a_gap_hides_min_L_and_g_times_BW[2.0]` |

## What it does not model `[I]`, said in every report

- MakeRoom's waits, and every other event, keep their measured length.
- The GPU finishes after the last byte as it does today.
- MakeRoom's wrap drain is not modelled (the trace has no wrap times).
- The forced-32-bpp LFB lock path is not modelled (there is no record for it).
- The policy's feedback is not modelled: the bus model is taken as exact.

Until the ring-cost step runs, the costs are §7.2's estimates. Until the FIFOSTAT traces arrive,
every number here comes from synthetic scenes.
