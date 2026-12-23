# mglx tools - step C's packet mix, its cost, and a timer for the P54C

Part of mglx (`voodoo-cleanroom/minigl`), MIT licence: see `../README.md`. Plan section 3.3
and WP8/WP12. Nothing here loads Glide, touches a card, or writes to a fleet box. The one
exception is `pkttime/run243.py --go`, and it copies a CPU-only program.

Results and the decision they support: `voodoo2/results/pkttime1223/README.md`.

| file | what it does |
|---|---|
| `pktcost.py mix` | the packet layouts of a step C run, from g2rec's fake-transport log (`@pkt3` lines; frames end at `@swap`). `minigl/wine/q2pkt.sh` runs it on demo1 |
| `pktcost.py pkttime` | reads pkttime's report into per-pass, per-layout rates. Its cpu line says whose clocks they are |
| `pktcost.py p5` | the P5 model over pkttime's instruction trace |
| `pktcost.py cost` | clocks a frame for the emitter over a mix, in four cases, and the decision rule |
| `p5model.py` | an in-order, two-pipe P5 (P54C) timing model over an instruction trace |
| `pkttime/pkttime.c` | `pkttime.exe`: runs step C's emitter bodies over recorded batches into memory, timed with RDTSC |
| `pkttime/pktrec.c` | the recorder, linked only into `mglx_rec.dll`. It writes the batches `mgl_emit_pkt` is given |
| `pkttime/pkttime.h` | the recording's format |
| `pkttime/build.sh <outdir>` | one `make dll` of mglx, then `pkttime.exe` and `mglx_rec.dll` from that build's objects |
| `pkttime/wine.sh <q2pkt out> <outdir>` | build, record demo1 under Wine, then `check`, `time` and `trace` |
| `pkttime/run243.py` | plan (c): `pkttime.exe` on .243. **Ran 2026-12-23: PASS on the P54C** (`voodoo2/results/mglx1223/pkttime/`) |

## pkttime

`pkttime.exe` links the DLL's own objects: `emit_pkt.c.o`, `emit_x87.S.o`, `xform.c.o` and
`mem.c.o`. They are the same files `mglx.dll` is linked from, not a rebuild. It makes the
transport itself: the program defines the import slots of `GetModuleHandleA` and
`GetProcAddress`, so `mgl_pkt_attach` finds a fake. The fake's FIFO is a 64 KB buffer in memory.

| mode | what it does |
|---|---|
| `pkttime time <recording> [report] [reps] [nonce]` | four passes, each call timed with RDTSC `reps` times; the minimum is kept |
| `pkttime check <recording> [report] [reps] [nonce]` | the same passes once, untimed: the checks only |

Both reports carry `run nonce=<nonce> recording_bytes=<n> recording_md5=<md5>`: the nonce
given (`-` when none; `?` when it is not letters and digits, at most 16), and the md5 of the
recording as read (`pkttime/pktmd5.h`).
| `pkttime trace <recording> <trace> [every]` | runs itself as a debuggee and single-steps one batch in `every` (50). For a host: a debug event for each instruction |

The four passes:

| pass | colour | body |
|---|---|---|
| UA | the recorded (unpacked) layout | as built: x87 where the asm takes the batch |
| UC | the recorded layout | `MGLX_EMIT=c` |
| PA | the packed twin (bit 28 with RGB) | as built |
| PC | the packed twin | `MGLX_EMIT=c` |

The checks count as failures:

- UA must return what the game's call returned, and count the same packets, vertices,
  refusals and culls.
- Every pass must send the same vertices in the same packets.
- UA must write the same FIFO words as UC, and PA the same as PC, batch for batch.

The report is one `key=value` line each: the head, the cpu, the passes, their layouts, the
checks, then `END`. `test_minigl_pkttime.py` pins the format.

- **P54C-safe** [V]: built with the DLL's own flags (`-march=pentium`, x87, no MMX or SSE).
  `audit.py` finds no instruction a P54C lacks.
- **No C runtime** [V]: `-nostdlib`, as the DLL. It imports 23 KERNEL32 names and 2 USER32
  names (the test pins the list), and neither `GetModuleHandleA` nor `GetProcAddress`. The PE
  header says subsystem 4.0 and has no TLS. Every name is one Windows 95 has [I]: the debug API
  for `trace`, files, the heap, `wsprintfA`.
- **Whose clocks** [V]: the cpu line carries the vendor, the family and the model (display
  values), and the CPUID signature. `pktcost.py` labels any family but 5 "NOT A P54C".
- **The FIFO's bus is not in pkttime's figures, and `pktcost.py` does not add it either.** Its
  `rates()` uses pkttime's CPU figures alone. The bus (WP13: 7.56 clocks a word back to back, 1.64
  spread) would add about 1.1-5.1 % to every body alike (`voodoo2/results/mglx1223/README.md`).

## The P5 model

`p5model.py` replays every traced instruction:

- the Intel P5 timing tables, U/V pairing, AGI, FDIV at PC24 (it blocks x87 work, not integer
  work), FXCH free after a pairable x87 instruction;
- a 2-bit BTB: a miss costs 3 clocks in U, 4 in V;
- every access an L1 hit;
- the FIFO's two write buffers draining one word per 7.56 clocks.

It is an estimate from tables, labelled "trace" wherever it is used. It has no cache or TLB
misses and no decode stalls, and it is not the P55C. Its x87 bodies come out at:

| body | the model | plan 3.3 by hand |
|---|---|---|
| 7 words | 184.7 clocks a vertex | 181 |
| 9 words | 273 clocks a vertex | 204 |

Until .243 times the bodies, the model is unvalidated.

## The decision it supports (2026-12-23)

Under the unpacked fork, 77 % of demo1's packet vertices use the 10-word layout
X Y R G B A Z Wb S0 T0. The x87 bodies do not take it; they take its packed twin.

- **By the P5 model, an x87 body for that layout pays:** 0.41M clocks a frame, 7.5 % of
  .243's 30.2 fps frame. The rule is at least 3 % (`GAIN_SHARE`).
- **It is NOT written yet.** Plan F7 says to measure on the P54C first. The model is not
  calibrated, and step C cannot run on .243 yet.
- **Next:** run plan (c) on .243. If `pktcost.py cost mix.json <.243's tsc json> --twins p5.json`
  says at least 3 %, write the body.

## run243.py (plan c; ran on .243 2026-12-23, PASS)

Without `--go` it prints its steps and contacts nothing. With `--go`, it does this, in order:

1. Takes a deployhold for .243 (30 minutes; refreshed before every wait; released in a
   `finally`). It refuses a wait longer than the hold can cover.
2. Opens one agent connection, with a 15 s timeout.
3. Refuses if WINLIST shows a `#32770` dialog, or a window of TIMER9X, PKTTIME, a Quake or
   Glide game.
4. Refuses if PROCLIST shows one of those programs. Stops `RETRO_CHAT.EXE` if it runs (its
   polls would land inside the timing), with PROCKILL, as `voodoo2/v2run.py` does.
5. Deletes the reports an earlier run left and refuses if one is still there. Uploads
   `PKTTIME.EXE`, the recording in 1 MiB chunks and a short `RUN.BAT` to `C:\PKTTIME`, and
   checks each file's size with DIRLIST.
6. LAUNCHes `C:\PKTTIME\RUN.BAT <nonce>` and closes the connection. `RUN.BAT` joins the
   chunks (`copy /b`) and runs `check`, then `time`, each with the nonce.
7. Waits, without touching the box.
8. Opens a new connection and DOWNLOADs the reports.
9. Checks WINLIST again, deletes every file, and starts `RETRO_CHAT.EXE` again if it stopped it.

- It never sends EXEC. Its one PROCKILL is the chat client's, which shows no dialog.
- It calls the run good only with `END`, `verdict=PASS` and `family=5` in the reports, the
  nonce in `DONE.TXT` and both reports, and the recording's size and md5 in both.
- `pkttime.exe` writes into its own memory only. It loads no Glide and draws nothing.

## Tests

`tests/python/test_minigl_pkttime.py`:

- the layouts and the mix (whole frames only);
- the report format, and the rates' labels;
- the cost and the decision, both ways;
- the P5 model's pairing, AGI, x87, FIFO and BTB rules on small cases;
- `run243.py` against a fake agent: the dry run contacts nothing; the run never sends EXEC;
  it refuses with a dialog or TIMER9X open; it never reads an earlier run's report; it checks
  the nonce and the recording's md5; it stops the chat client and starts it again;
- `pktmd5.h` against Python's hashlib (host gcc);
- built: pkttime runs the same code as `mglx.dll`, function by function, and it is a P54C,
  Windows 95 console program.

`MGLX_PKTTIME_OUT=<a wine.sh folder>` also checks a Wine run's reports.
