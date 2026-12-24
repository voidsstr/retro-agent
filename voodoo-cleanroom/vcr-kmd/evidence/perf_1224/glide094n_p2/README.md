# h5 Glide 094n: the shadow command FIFO's P2 (the trickle), and its UNARMED `.124` measurement step

**UNARMED. `run_gate.sh` does NOTHING until a file named `READY` exists in this folder** (the coordinator writes
it after review; `.gitignore` keeps it out of git). Without it the script prints `UNARMED: ...` and exits 0 before
it reads a file of the box. **It never runs while another holder holds `.124`**: its first box step after the
read-only baseline check is `gatebox.py hold`, which exits 3 on another job's live hold, and the step stops there.
Built and host-tested 2026-12-24. **NOT RUN on silicon.**

**Lane:** clean-room (`voodoo-cleanroom/`), OUR h5 Glide 3 on the Voodoo 5 6000 in `.124`. Not the vintage
`retro-3dfx` Glide.
**Design:** `voodoo-cleanroom/docs/research/v5-1222/shadow-fifo.md` §5.1-5.3 (the trickle), §3.3 (no fence per
slice), §9.1-9.3 (the switch, the P2 row, the host tests). **Why P2 next:** `../shadowsim2/README.md` - P1's measured
arms re-calibrated the model; with every copy ending on a packet end it predicts RtCW P2 at +5.9 % centrally and
+0.6 to +1.2 % under the five NO-GO calibrations, so RtCW's P2 cell decides whether P3 (the ICD hook) is built.
Tags: **[V]** verified from code, a run or data; **[I]** inferred.

## What mode 1 does, as built (fork `retro3dfx-094n-trickle` `185e733`)

`FX_GLIDE_SHADOWFIFO=1`: P1's shadow (the cached aliased mirror at the card's offsets, the drains at every sync
point, the wrap, the lost-context discard, the 16 KB cap's forced drain of the whole backlog) **plus the trickle**
[V `h5shadowx.h`]:
- **Where:** at every Glide room check, in `GR_CHECK_FOR_FENCE`'s branch (`_grShadowRoom`), after any MakeRoom and
  before the packet's stores - after the alias window, before the cap. `fifoPtr` is a packet's end there.
- **How much:** a model of the posted-write buffer keeps `tDrain`, the TSC cycle when everything sent has drained
  at BW (230 B/us). The budget is `min(SLICE 896, L 940 - outstanding, backlog)` in whole 64-byte lines, and the
  copy ends on the **last packet end inside it** (a ring of packet-end offsets recorded at the room checks), never
  inside a packet (§5.3). A packet larger than the budget waits for a later room check, the cap or a sync point.
- **The feedback:** every mode-1 copy (trickle, cap, alias, sync drains, the wrap) is timed with `rdtsc`; a copy
  that took more than a quarter of its drain time + 256 cycles stalled on full buffers, so `tDrain = t1 + L`.
  Otherwise `tDrain = max(t0, tDrain) + bytes x cycles a byte`, at most `t1 + L`. The model starts full at the arm.
- **Fences:** **none per slice** (§3.3). Mode 1 fences exactly where P1 does: the 64K rule inside `h5sfCopyOut`
  (every `fenceLimit - 1` dwords since the last card fence, in any copy, a trickle's too), every sync drain
  (`h5sfDrainAll`), both sides of the wrap's jump, and once at the arm [V code; the harness asserts it].
- **Cost:** no locked instruction and no system call on the trickle path; one `rdtsc` at a room check that has a
  line to send and a first packet within a slice, one more after each copy [V code, harness]. A K7 `rdtsc` costs
  on the order of 10-15 cycles [I].
- **Glue:** mode 1 needs CPUID's TSC bit (refused `no-tsc` without it), the TSC's rate measured once per process
  over `Sleep(50)` against `QueryPerformanceCounter`/`Frequency` (resolved through `GetProcAddress`: no new import),
  and a 64 KB ring (`VirtualAlloc`; refused `ring-alloc`). Knobs `FX_GLIDE_SHADOWFIFO_LEAD` (L, 940) and `_BW` (230).
- **The log line is v2**: v1's fields unchanged, then `lead bw tsc bytes_trickle bytes_sync trickle_copies
  trickle_misses slow_copies maxring` - the split this step judges [V `golden_lines.txt`].

Modes 0, 2 and 3 are 094m's: the engine harness compares their card stores, values and fences in order [V host].

## The build

`BUILT_FROM.txt`: `glide3x_h5_094n_p2_c_8da9eb23.dll` (the C triangle setup, the step's candidate) and
`glide3x_h5_094n_p2_x86_2d4c2d2b.dll` (asm; the shadow refuses to arm there), built from `git archive 185e733`
with the byte-identical `build-stack.sh --h5-only` (mingw gcc-13, `-march=pentium3`). Archived in
`~/.retro-fleet/v5-builds/glide094n/` with `MD5SUMS`; the DLLs are not committed. Exports and imports are 094m's
exactly; the C DLL has no SSE2 instruction; `rdtsc` is new only in the shadow's own functions; switched off, the
commit compiles to 094k's code [V `test_h5_shadow_artifact.py`, 12 P2 tests].

## The step

| round | boot | title | cells |
|---|---|---|---|
| rt | safe-reboot | RtCW 1024x768x16 (`rtcw:allours`, 094k's cvars) | warm + 5 ABBA pairs = 11 |
| q3 | same | Quake III 1024x768x16 (`quake3:allours`) | warm + 3 pairs = 7 |
| frames | same | Quake II 1024x768x32, `v56k_shots.py --stack allours`, m0 m1 m1 m0 m0 m1 | 6 captures |
| tse | same | Serious Sam TSE 1024x768x32 (`opengl-speed+ours`) | warm + 3 pairs = 7 |
| ue1 | same | Unreal Gold 1024x768x16 (`glide+ours`), both arms `FX_GLIDE_SHADOWFIFO_ALIAS=0 _CAP=0x40000` | warm + 2 pairs = 5 |

cfg 5 (four chips, no AA), one clean boot, one DLL for every cell, the arm in each cell's own environment
(`mkcells.py`). Unreal Gold runs a plain mirror with a 256 KB cap so a texture burst fits under the cap (§7.2;
the aliased mirror's cap is at most 32 KB, `h5sfCapMax`). The safety rules are P1's gate's, reused file for file
(`run_gate.sh` started as a copy of `../../perf_1223/glide094m_shadow/run_gate.sh`): the baseline read before
anything, `local_glides.py`, `putback.py running`, the deployhold through `gatebox.py`, `regcheck` (no stored
shadow knob), TSE's settings saved, old logs cleared, the Glide logs read before and after each round, a round
that does not finish or an armed cell forced closed stops the step, every capture checked, and the put-back from
the EXIT trap (never under a running game; the hold kept 720 min when something still runs).

**Before READY, the coordinator checks the baselines** `BASE_A`/`BASE_B` (ICD 0.1.100 + system32 094g, or 0.1.104
+ 094i, as P1's gate had them): `.124` may have moved on since 2026-12-23, and the step refuses a box in neither.

### The judges

- `sfstep.py judge`: every m0 cell left no shadow log; every m1 cell's v2 lines say `mode=1 armed=1 refused=-
  badknob=0`, a measured `tsc`, its knobs (the defaults, or Unreal Gold's), `disarm=-`, no packet-end drain, and at
  least one trickle copy; every row ok, `glide3x 8da9eb23` loaded, frame counts equal per fixed demo.
- `cmp_tl.py` and `q2diff.py`: Quake II's frames, off against m1.
- `sfstep.py p2` (`p2.txt`): per title the fps, the change (means, and the ABBA pairs with their spread), the off
  spread, **the simulator's prediction for this build** and **the split** (bytes at sites = `bytes_trickle`, forced
  = `bytes_forced`, sync = `bytes_sync`) against the predicted split: within 10 points passes, beyond fails. For
  RtCW, **which world the cell supports** - the reading that decides P3:
  - **CENTRAL** (change >= +3 %, and the pairs' spread does not reach +1.5 %): build P3;
  - **NO-GO** (change <= +1.5 %, and the spread does not reach +3 %): close the shadow-FIFO line;
  - **UNDECIDED** between, or when the spread reaches across a line: more RtCW pairs.
  Speed is reported, never judged.

### What the simulator predicts for this build (`results/predictions.txt`, `predict_p2.py`)

The re-calibrated simulator (`../shadowsim2/shadowsim2.py` as committed, md5 checked) on the archived FIFOSTAT
traces (MD5SUMS checked), central A and the 29 calibrations within the 1-point tolerance [V run; I as a forecast]:

| title | arm | central | within | the five NO-GO | split sites / forced / sync |
|---|---|---|---|---|---|
| **RtCW x16** | `built` (094n: the cap copies the whole backlog, L 940) | **+5.16 %** | -0.08 to +5.54 % | **-0.08 to +0.53 %** | 77.2 / 21.6 / 1.2 % |
| RtCW x16 | `sim` (shadowsim2's packet-bounded P2: the cap to cap - 896) | +5.93 % | +0.64 to +6.29 % | +0.64 to +1.23 % | 71.1 / 27.2 / 1.7 % |
| Quake III x16 | `built` | +0.52 % | -3.90 to +1.05 % | -3.32 to -2.43 % | 93.4 / 2.5 / 4.1 % |
| TSE x32 | `built` | +0.00 % | -4.47 to +0.38 % | -4.04 to -3.18 % | 91.5 / 7.9 / 0.6 % |
| Unreal Gold (UT 436 trace) | `built_ug` (plain mirror, 256 KB cap) | -2.42 % | -9.23 to -1.87 % | -9.23 to -8.19 % | 99.8 / 0.0 / 0.2 % |

- The `sim` arm reproduces the re-calibration's own numbers (RtCW +5.93 % central, +0.64 to +1.23 % NO-GO) [V
  `test_glide094n_p2_step.py`]. The `built` arm is what 094n does; the judge reads it.
- The split is predicted over the demo's frames; the log line covers the whole run, loading included [I: the
  10-point tolerance absorbs that].
- Unreal Gold has no trace: the UT 436 trace (the same engine through g2on3) stands in [I]. Its plain mirror
  pays the measured plain-mirror misses (2.64 cycles a byte): predicted slower. The aliased arm on the same
  trace is +0.63 %.

### Time

From P1's gate (2026-12-23) and earlier gates' per-cell medians: start checks, regcheck, safe-reboot and preflight
10 min; RtCW 11 x 48 s and Quake III 7 x 35 s, 13 min; 6 captures x 20 s, 2 min; TSE 7 x ~240 s, 28 min; Unreal
Gold 5 x ~178 s, 15 min; logs, the put-back and the judges 7 min. **About 1 h 15 min** [I].

## Host checks (2026-12-24)

- **Engine** (`tests/native/harness/h5_shadowfifo.c` via `tests/python/test_h5_shadowfifo.py`): the TRUE fork code
  over a simulated TSC and posted-write buffer, 25 mode-1 configurations (caps 0 to 256 KB, slices and L from 128
  to 4096, BW 60 to 2000, TSC 500 to 2005 MHz, plain and aliased, 1 and 4 chips, lost contexts, a small fence
  limit, a bus slower, faster and shallower than the model): every trickle copy starts and ends on a packet end,
  whole-line budgets within the slice and L, the model never more than L outstanding by a reference model in
  doubles, the feedback and the start-full rule held to that reference, no fence per slice, at most one TSC read
  at a room check that copies nothing and none outside mode 1, the packet-end ring sound, and on the model's own
  bus no trickle copy stalls. 094n's modes 2/3 store exactly 094m's; off stores exactly 094k's. 21 planted P2
  mutations caught, 20 by their own check; P1's 22 mutations caught on 094n too.
- **Policy** (`tests/native/test_h5_shadow_policy.c`, 20 tests on 094n; 12 on 094m): 30 planted P2 mutations
  caught, and the 33 P1 mutations whose rule P2 keeps.
- **Glue** (`tests/python/test_h5_shadowglue_p2.py`): 67 host cases (mode 1 arming, the TSC measured once, the
  knobs, every refusal) and 34 glue mutations (13 of them P2's); **under Wine 8 against a real kernel32, QueryPerformanceCounter and
  rdtsc: 64 of 64 cases** (`checks/glue_wine.txt`).
- **Coverage and design** (`test_h5_shadow_coverage.py`, `test_h5_shadowfifo_design.py`): re-run on 094n with no
  change to what they pin (P2 touches only the shadow's own files).
- **The step** (`tests/python/test_glide094n_p2_step.py`): unarmed without READY, the dry run, the cells,
  `sfstep.py selftest` (50 checks on the TRUE v2 lines), the predictions against the committed simulator.
- **Dry run** (`checks/dryrun.log`): `DRY_RUN=1 bash run_gate.sh`, 4 of 4 rounds planned, every local tool under
  `guard.py`, no box contact.

## What only `.124` can answer

Whether the posted-write model's L and BW hold while the chip renders (`slow_copies` counts the feedback), whether
the chip tolerates trickled packets (the frames and the WEDGE lines), and whether the trickle beats the noise -
RtCW's cell decides P3.

## Files

| file | what |
|---|---|
| `run_gate.sh` | the step; UNARMED until `READY`; `DRY_RUN=1` is host-only |
| `mkcells.py`, `cells_*.json`, `shots.json` | the cells (`--check`) |
| `sfstep.py` | judge, p2, selftest; the box chores are P1's `sfstep.py`, md5-checked at import |
| `predict_p2.py`, `results/predictions.{json,txt}` | the simulator's predictions for this build (`--check` recomputes) |
| `golden_lines.txt` | the TRUE glue's v2 lines (generated by `tests/python/test_h5_shadowglue_p2.py --golden`) |
| `BUILT_FROM.txt` | the commit, the build, the md5s |
| `checks/glue_wine.txt`, `checks/dryrun.log` | the glue under Wine; the dry run |
