# WP13's FIFO write-rate reading on `.243` (Voodoo 2 lane, clean-room, 2026-12-22 10:05)

One Quake II demo1 timedemo on `.243` (Pentium P54C 166 MHz, Intel 430HX, Voodoo 2, Win98 SE). Our
Glide 2 was built with `FX_V2_FIFORATE` (fork `voodoo2-g3-fiforate` `deaaaa4`, unpushed):
`glide2x_v2.dll` md5 `9e3a84c6621363b19fe148e92589f2f7`, 248,334 B. It was staged game-local for
this run and taken back out afterwards (the folder's own `glide2x.dll` `79b8644c` before and
after, `results.json`). The DLL is not committed; a copy is kept beside this folder in
`../fiforate_1222/`.

    python3 voodoo-cleanroom/voodoo2/v2run.py --host 192.168.1.243 --game-dir 'E:\GAMES\Quake2Win9x' \
      --dll <glide2x_v2.dll> --dll3 keep --cvar s_initsound=0 --env FX_V2_FIFORATE=1 --label fiforate

At the first `grSstWinOpen` the switch times 16,384 packet-0 NOP words with RDTSC, in 1,024-word
chunks, from an idle chip. Glide's own room checks stay outside the timed stores. It runs three
patterns, twice, and the trace (`trace.log`) gets one line per pattern per pass:

| pattern | pass 1 | pass 2 |
|---|---|---|
| back to back, chip idle | 7.67 clk/word | 7.56 clk/word |
| spread between x87 work (the x87 work alone: 6.09) | 7.73 clk/word | 7.80 clk/word |
| back to back behind 4 full-screen clears | 7.56 clk/word | 7.64 clk/word |

**Result line:** back to back 7.56 clk/word with the chip idle, 7.56 behind its clears; spread 7.73
clk/word over 6.09 of x87 work, so **a store exposes 1.64 clocks**.

- **The bus sets the rate, not the chip.** A word costs the same with the chip idle and with four
  full-screen clears queued ahead of it. 7.56 clocks at 166 MHz is about 45 ns a word, roughly
  88 MB/s of the PCI bus's 133.
- **The P5 overlaps a store with FP work.** Spread between x87 instructions, the 7.56-clock store
  costs 1.64 clocks over the FP work it sits between. This settles the mglx plan's open question
  in §3.3 ("If the bus is exposed") and its risk R4. Step C's ~48,000 words a frame cost about 0.08M
  clocks exposed instead of the pessimistic 0.3M, **provided the emit loop keeps its stores
  between FP instructions.** Issued back to back they would cost about 0.36M.
- **The switch costs nothing outside the open.** demo1 ran at 29.6 fps (688 frames in 23.2 s),
  the same as this box's interleaved runs without it (29.4-29.6, `plans/tgt1221.json`). No dialog
  was open before or after, and the run's flight recorder came back (258 trace lines).

Files: `results.json` (the run, incl. the DLLs found before and after), `trace.log` (the FIFORATE
lines are at the open), `qconsole.log`, `v2run.log`.
