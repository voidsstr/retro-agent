# The 85 Hz refresh A/B on `.124` (2027-01-02)

Clean-room lane. Remaining-work item 6 (`voodoo-cleanroom/docs/remaining-work.md`). The user decided on
2027-01-02 that it may run unattended. No driver binary, registry value or config file on the box is
changed by this step.

## What the A/B is, and where that comes from

Item 6 itself says only "The 85 Hz refresh A/B". The record that defines it:

- **`perf_1216/quincunx/README.md`, "The unattended batch" (2026-12-17):** the Quincunx filter cost 23 % at
  1024x768x32, 5 % at 1024x768x16 and nothing at 800x600x32. The kernel ring showed each cell's refresh:
  1024x768 ran at **100.04 Hz** (113.35 MHz pixel clock), 800x600 at 119.96 Hz. It proposed the test that
  separates a scan-out cause: *"the same B2/A pair at 1024x768x32 with the refresh pinned at 85 Hz
  (94.5 MHz, -17 % scan-out) - if the cost falls with the refresh, read bandwidth is part of it."*
- **`docs/research/v5-1219/02-speed-aa.md`:** R2 (the fill-bound 32-bit gap of about 13-15 %, cause
  inferred), candidate **(c) scan-out load**: *"The 85 Hz A/B already waiting on the user would also answer
  it."* R7 (the Quincunx cost): *"Its root cause is the 85 Hz A/B."*
- **`vcr-kmd/README.md`, FOUR CHIPS (2026-09-26):** unpinned, our stack read 4-5 % low at 1024 and above
  because "our ICD asks for the highest refresh the driver lists ... the extra scanout bandwidth comes out
  of fill rate on every chip". That was measured against a 60 Hz pin, never against 85.
- The mechanism, in our ICD (`fxapi.c` `fxBestRefresh`, 0.1.64+, still in 0.1.107): the refresh Glide is
  opened with is `FX_GLIDE_REFRESH_RATE` (or `SSTV2_REFRESH_RATE` / `MESA_FX_REFRESH`) when set, else the
  highest rate `EnumDisplaySettings` lists for the mode. On `.124` that is 100 Hz at 1024x768 (the
  2027-01-02 deploy0107c rings: every ICD cell `1024x768x{16,32}@100`).

**This step runs the no-AA half (cfg 5)**: the same cells at 1024x768 with the ICD's own pick (100 Hz)
against 85 Hz, vsync off, as every bench row runs. It answers R2(c) directly: does 15 % less scan-out at
1024x768 give the chips measurable fill rate back? **The Quincunx half (cfg 7, A against B2 at 85 Hz) is
NOT in this step.** It needs the AAF Glide build `13812fea` in system32 in place of 094k `1a9c053b`, and
this step changes no driver binary. If this step finds that scan-out costs fill rate, the Quincunx pair
is the next step, in its own folder.

The bench turns vsync off (`FX_GLIDE_SWAPINTERVAL=0`), so this measures fill rate, not a vsync cap. With
vsync on, which is how the box is played (system `FX_GLIDE_SWAPINTERVAL=1`), a title above 85 fps is
capped lower at 85 Hz than at 100. That needs no measurement.

## Arms

| arm | the game's process environment (the bench's launch batch, per cell) | refresh Glide opens 1024x768 with |
|---|---|---|
| **A** | `FX_GLIDE_REFRESH_RATE`, `SSTV2_REFRESH_RATE`, `MESA_FX_REFRESH`, `FX_GLIDE_REFRESH` all unset | the ICD's pick: 100 Hz (what the box does today) |
| **B** | `FX_GLIDE_REFRESH_RATE=85`; the other three unset | 85 Hz |

- The setting lives only in each cell's process environment. Nothing persisted is touched, so there is
  nothing to restore. `stack.py` reads the registry environment (HKLM and HKCU) before and after. It
  refuses to start if any refresh variable is set there, because then arm A would not be the ICD's own
  pick.
- **Mode switches:** only the games' own mode sets, exactly as in every bench cell. The step makes no
  desktop mode switch of its own. 85 Hz at 1024x768 is a rate the driver lists: its modes 153
  (1024x768x32@85, 94.5 MHz) and 85 (1024x768x16@85). Both were set, and `mode set done` logged, in every
  deploy0107c round today (Quake III sets 85 first through GDI; UT99 runs at 85). The monitor is
  EDID-gated (CPD-G200, V 48-120 Hz). No rate the driver does not list is ever requested.
- The stack in both arms is the one the box runs: ICD 0.1.107-pgo124h `db0685a6` at every census site
  (the bench stages the same bytes game-local), system32 `glide3x.dll` 094k C `1a9c053b`, g2on3 `2902ff25`.

## Cells (`cells_{a1,b1,a2,b2}.json`), all cfg 5 (4 chips, no AA), each a warm-up + r1 + r2

| cell | title | res | why |
|---|---|---|---|
| `ut` | UT99 Glide (`ut99:glide`) | 1024x768x16 | **control**: our ICD is not in it, so the variable cannot reach it, and its ini asks 85 Hz in both arms |
| `q3_32` | Quake III `demo four` (`quake3:retrogl`, uncompressed) | 1024x768x32 | **judged**: the fill-bound 32-bit cell (R2) and the Quincunx cell |
| `q3_16` | Quake III, same | 1024x768x16 | reported |
| `rt16` | RtCW (bilinear, compressed) | 1024x768x16 | reported |
| `q2` | Quake II (its archived trilinear) | 1024x768x32 | reported |

The rounds run **A1 B1 A2 B2 in one clean boot** (`pieces.txt`; A1 safe-reboots, the rest `--no-reboot`),
through `scripts/benchmarks/v56k_aa_round.py --cfg 5 --no-shots`.

## Decision (written before the run; `refsum.py` applies it, with a 20-case `--selftest`)

A title's value per arm is the mean of that arm's four timed runs (A1 r1 r2 + A2 r1 r2; B1 r1 r2 + B2 r1 r2).

**INVALID**, any one:
- **I1** a timed cell has no fps line, or a round is missing;
- **I2** a row names an ICD other than `db0685a6` (UT99 loads none) or a Glide other than `1a9c053b`, or no
  row records them;
- **I3** a row's `cpu_mhz` is below 1950 (HWPROFILE is checked before anything is touched, too);
- **I4** the refresh is not the arm's, by the kernel's own ring (`round_<r>/ring_cfg5.txt`), the ICD log and
  the rows:
  - a round's ring is missing, does not cover the round, or names a different boot from A1's;
  - an A round's part of the ring has fewer 1024x768 mode sets @100 than it has ICD cells (12);
  - a B round's part has ANY 1024x768 mode set at a rate other than 85, or fewer @85 than 12;
  - an A round's ICD log lacks `max 100 Hz (EnumDisplaySettings)`, or a B round's lacks `max 85 Hz (env)`;
  - a B row's engine tag lacks `FX_GLIDE_REFRESH_RATE=85`, or an A row's has it;
- **I5** UT99 Glide, the control, moves more than 3 % between mean(A) and mean(B);
- **I6** Quake III 1024x768x32, the judged cell: mean(A1) and mean(A2) differ by more than 3 %.

**PASS**: Quake III 1024x768x32 mean(B) >= mean(A) x **1.02**. Pinning 85 Hz buys at least 2 % on the
fill-bound 32-bit cell, so scan-out is a measurable part of the 32-bit fill gap (R2(c)). The 2 % bar sits
above this cell's run-to-run spread today: deploy0107c's A1 and A2 agreed to 0.8 %.

**NOT-PASS**: anything else with valid data. 85 Hz does not buy 2 % at 1024x768x32, so scan-out is not a
lever there, and R2(c) closes at this size.

**Reported only**: Quake III x16, RtCW x16 and Quake II x32, each with its B-A. A title is marked
`A1/A2 drift` when its own A1 and A2 differ by more than 3 %, and then its B-A is no reading.

What a verdict changes: nothing on the box. PASS makes the Quincunx pair at 85 Hz the next step and puts
refresh on the list of bench-row pins. NOT-PASS closes R2(c) at 1024x768, and the Quincunx cost's cause
stays unproven, with scan-out ruled out as the main part of it. Either way, the play default (the ICD picks
the highest listed rate) is not changed by this step.

## Run

```bash
DRY=1 bash voodoo-cleanroom/vcr-kmd/evidence/perf_0102/refresh85/run_ab.sh   # host only (dryrun.txt)
setsid nohup bash voodoo-cleanroom/vcr-kmd/evidence/perf_0102/refresh85/run_ab.sh \
  > voodoo-cleanroom/vcr-kmd/evidence/perf_0102/refresh85/run_0102.log 2>&1 < /dev/null &
```

Run it from the repo root. It takes about 2.5 h (60 cells and one reboot). It refuses to run if evidence
from an earlier run is in this folder. Before it touches the box it runs `boxbusy.py` (and again before
the reboot), takes a `deployhold`, checks `hwmhz.py` (>= 1950 MHz), `stack.py --expect`, `box_state.py`,
`local_glides.py`, an `icd_sites.py` census (every site `db0685a6`) and `games_gone.py`. At the end, and
from its EXIT trap after an early end, it reads the box back: `stack.py --compare` must print
`STACK: as found` and `box_state.py` must print `BOX STATE: as found`.

## Files

- `run_ab.sh`: the step.
- `refsum.py`: the verdict, with a 20-case `--selftest`.
- `stack.py`: read-only stack and refresh-settings read-back, with a 7-case `--selftest`.
- `pieces.txt`, `cells_{a1,b1,a2,b2}.json`: the plan.
- `dryrun.txt`: output of the DRY run.
- `readback_on_return.sh`: the read-only stack read-back once the box answers again (added after the run).

## Run of 2027-01-02 11:33-11:51: INVALID (I1). `.124` went off the network during A1, and B never ran

`run_0102.log` has the whole run, `round_a1.log` the round and `refsum.txt` the verdict.

- **Before the box was touched, every check passed:** idle two looks in a row (the screensaver was
  running), the hold was taken, CPU at 2004 MHz, and `STACK: as expected` (`stack_before.txt`). That is
  ICD `db0685a6` at every census site, Glide `1a9c053b`, g2on3 `2902ff25`, vcrmp `acded001`, vcrdd
  `f0ab04f8`, no refresh variable in the HKLM/HKCU environment, and GAMERES 1024x768 best @100.
  `box_state.py` and `local_glides.py` read as found, and no game was running.
- **A1** safe-rebooted at 11:39 (activation ok, PXE hold armed, back in 2.4 min), then settled 150 s; the
  preflight was clean (SliAA 0). The first two cells, **UT99 Glide 1024x768x16**, ran: `ut_warm` 65.3 and
  `ut_r1` 65.28 fps. That is this morning's value (deploy0107c 65.5-65.9), and both ran with arm A's
  environment, which UT99 does not read anyway.
- **At the end of `ut_r1` (11:49:49) the agent refused a connection** while the bench was reading g2on3's
  log. It answered once more at 11:49:58-59 (the share's log mirror has a `DOWNLOAD bench.log` and a
  `taskkill`/`tasklist` of UnrealTournament.exe, which had already exited). After that **the whole
  machine left the network**: 9898, 9897, 445 and 139 all closed, `Errno 113` (no route), and the
  host's ARP entry for `.124` stayed `FAILED` from 11:51 to at least 11:56. `v56k_aa_round.py` stopped
  the round ("the box has probably frozen"), and `run_ab.sh` stopped the step. The rules were not
  changed, and there was no re-run.
- **Not an overheat shutdown, as far as the one sensor shows.** The temperature watchdog (`temp124.py`,
  which sends SHUTDOWN at 70 C) read the ACPI zone at 44.6 C at its last poll (11:49:33) and never sent
  SHUTDOWN. That zone is not the CPU die, though, and the CPU cooler failed once already (2026-12-30).
  **The cause is unproven**: a hard freeze and a power-off look the same from here, and the kernel ring
  could not be saved.
- **No verdict.** `refsum.py`: I1 (3 rounds missing and 9 of the 10 timed runs of A1; only `ut_r1` has a number), I2 (no ICD row recorded) and I4 (no
  rings, no ICD logs). The A/B question stays open.
- **The box was not read back**, because it does not answer. The step wrote nothing persistent: arm B's
  variable lives only in a launch batch, and B never ran. So the stack should read as found when the box
  comes back. `readback_on_return.sh` was started detached: it waits up to 48 h for the agent, then
  writes `stack_return.txt` (`stack.py --compare stack_before.json`) and `box_state_return.txt`.
  `box_state_after.txt`, `stack_after.txt` and `sites_after.txt` here are the failed read-backs at 11:51.
- **`.124` needs a person:** look at the screen (frozen picture, black, or off), power it back on, and
  check the CPU cooler and `wmic cpu get CurrentClockSpeed,ExtClock` (2004 / 133) before any further
  unattended step. The safe-reboot PXE hold from 11:39 is what the box boots through.

The next try is this folder's `run_ab.sh` unchanged, in a fresh boot, once the box is back and healthy.
It refuses to run while this run's evidence is in the folder, so move it to `run1_invalid/` first. The
rules stay as written above.
