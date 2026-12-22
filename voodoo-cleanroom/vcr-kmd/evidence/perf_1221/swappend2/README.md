# FX_GLIDE_SWAPPENDINGCOUNT on the 4-chip V5 6000: not a lever; the default 2 stays (clean-room lane, `.124`, 2026-12-21/22)

**Outcome:** 1, 2 and 4 swaps pending give the same speed in every title measured. The
ICD's default (2, `fxapi.c` `fx_perf_defaults`) stays. The first sweep's "2 is slow in RtCW"
was RtCW's two speeds, not the setting.

Two rounds, each on one clean cfg 5 boot:
- ICD 0.1.104 `c8a1f86d`;
- h5 Glide 094i `877684c2` beside each game;
- the box put back as found after each (`box_state_after.txt`, `local_glides_after.txt`:
  "as found").

The value is an environment variable the game inherits, read at run time by both readers, the
ICD's `maxPendingSwapBuffers` and our Glide's `grBufferSwap` wait. There was no reboot
between cells.

## The first sweep (`../swappend`, 2026-12-21 02:09-02:24)

1, 2, 3 and 4, interleaved in both orders, on the two 1024x768 rows that are GPU-bound:

| arm | Quake III 32-bit | RtCW 16-bit |
|---|---|---|
| 1 | 121.4 / 122.1 | 105.9 / 105.6 |
| 2 (default) | 121.8 / 122.3 | 100.0 / 98.7 |
| 3 | 122.0 / 122.8 | 98.6 / 105.6 |
| 4 | 122.7 / 123.0 | 105.9 / 105.6 |

Quake III is flat. RtCW put both runs at 2 near 99, which no other round had seen. But RtCW's
stack profile (`../rtstk`, taken at 2) has the swap wait under 0.2 % of the demo, so this
second round was run to settle it.

## The second round (this folder, 2026-12-22 09:32-10:34)

1, 2 and 4 in balanced orders: RtCW 16-bit four times each, and the other titles twice each.
`spsum.py` summarises it into `spsum.txt`. Warm-up cells are not counted.

| title (1024x768) | 1 | 2 (default) | 4 |
|---|---|---|---|
| RtCW 16-bit | 103.2 / 105.8 / 105.8 / 105.7 (med 105.75) | 104.7 / 105.5 / 104.3 / 105.7 (med 105.10) | 105.4 / 105.2 / 105.8 / 104.6 (med 105.30) |
| RtCW 32-bit | 63.3 / 67.8 | 60.4 / 68.5 | 67.9 / 66.2 |
| Quake III 16-bit | 158.0 / 157.9 | 158.1 / 157.9 | 158.5 / 158.6 |
| Quake II 32-bit | 172.5 / 172.2 | 172.9 / 173.0 | 173.8 / 172.7 |
| Serious Sam TSE 32-bit | 52.1 / 52.1 | 52.0 / 53.3 | 52.2 / 53.3 |

- **No arm is faster than 2 in a way that holds.** RtCW 16-bit reads 104.3-105.7 at 2,
  every run. Only Quake III at 4 has both runs above both runs at 2, by 0.3 %. That is two
  runs against two, inside the 1.2 % this row varies between cells.
- **RtCW has two speeds, whatever the setting.** Across this week, on 0.1.104 + 094i after the
  warm-up, 3 of 20 RtCW 16-bit runs read 98.6-100.0 and the rest 102.2-105.9, in the same
  boot. Both of the first sweep's runs at 2 happened to land on the slow speed. 32-bit swings
  the same way (60.4-68.5 here). `../rtmodes` profiles 14 runs to find what the slow ones do
  differently.
- **R5's question ("swap-pending 3 as a Quake II bench default") is answered:** Quake II 32-bit
  reads the same at 1, 2 and 4.

Files:
- `cells_main.json`, `cells_tse.json`: the cells and their order;
- `round_main/`, `round_tse/`: per-cell results, `round.json`;
- `run_round.sh`, `run_round.log`: the step and its log;
- `box_state_*.txt`, `local_glides_*.txt`: the box before and after;
- `spsum.py` → `spsum.txt`: the summary.
