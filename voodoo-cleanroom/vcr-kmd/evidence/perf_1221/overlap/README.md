# glidelab overlap: how far the CPU runs ahead of the V5 6000's bus (2026-12-22)

Clean-room lane, `.124` (Athlon XP 2400+, Voodoo 5 6000 behind the HiNT bridge, PCI-66).
**Status: built and host-tested. It has NOT run on hardware.** `run_overlap.sh` is the queue
step. There is no `READY` file: the coordinator reviews the step, then queues it.

## Why

Our Glide sends commands to the card as CPU stores: write-combined, into a FIFO in card
memory, over PCI-66 at about 230 MB/s (`perf_1220/tris`: 0.486 us per 112-byte triangle). In
RtCW, 27.6 % of the frame is the CPU stalled on those stores (`perf_1221/rtstk`). The chip
cannot fetch commands itself: there is no bus mastering, and AGP is strapped off on all four
chips (`voodoo-cleanroom/docs/research/v5-1221/host-fifo.md`). So the transfer can be hidden
only under CPU work done while the stores drain, and only as far as the CPU can run ahead of
the bus.

That lead (L) is the sum of three buffers:
- the K7's write-combining buffers (four of 64 bytes);
- its store queue;
- whatever the northbridge and the HiNT bridge post.

host-fifo.md §5 estimates 0.25-0.5 KB from the CPU's buffers alone; the posted part is not
known. The overlap design depends on L, and nothing has measured it. This mode measures it.

## What the mode measures (glidelab.c `do_overlap`, glidelab_ov.h)

Each cell is a pair (K, S):
- **K** triangles a group. Each is tris's `tri` kind: one `grDrawTriangle` call and one 3dfx
  packet. With RtCW's vertex (`--tris-tex 2 --tris-z 1`, the default) a triangle is 1 + 3x9
  words, 112 bytes.
- **S** microseconds of spin after each group.

The spin is an RDTSC loop on registers only: RDTSC, MOV, SUB, CMP, JB. It has no memory
operand, no LOCK, no CPUID, no fence and no uncached access, and on the K7 RDTSC waits for no
store. So the stores before the spin keep draining while it runs.

The spin's length comes from the TSC rate. That rate is measured against
QueryPerformanceCounter over about 100 ms before the rounds (`tsc_mhz`) and again after them
(`tsc_mhz_end`).

A batch is the same 1536 triangles tris uses, in 1536/K groups. In each round, every cell runs
in turn, so drift on the box shows in every cell alike. Each cell runs:
1. one warm batch, then grFinish;
2. `--tris-batches` batches timed from that grFinish to a closing grFinish (**comb**);
3. the same spins with no triangle, also closed by a grFinish (**spin alone**).

Per cell, from the medians over the rounds run, each in us a group:

| key | meaning |
|---|---|
| `comb_us` | the groups with their spins |
| `tri_us` | the same K's S = 0 cell: the triangles alone |
| `spin_alone_us` | the spins alone |
| `hidden_us` | `tri + spin - comb`: the time the CPU's spin and the bus's drain overlapped |
| `hidden_frac` | `hidden / min(tri, spin)`: 1 = all of the shorter hidden, 0 = none (null at S = 0) |
| `hidden_bytes` | `hidden x bytes_per_group / tri`: the bus bytes that moved while the CPU spun (null at S = 0) |
| `comb`, `spin` | the per-round values the medians came from |

The defaults are K = 1,2,4,8,16,32 (112 B to 3.5 KB a group) and S = 0,0.5,1,2,4 us. That is
30 cells x 5 rounds x 100 batches, about 40 s of work (the host bounds it at 61 s, against a
180 s `--timeout`). host-fifo.md §5 asked for 64 B-4 KB x 0-5 us, and this is that sweep in
whole packets.

`--ov-k` and `--ov-spin` pick other cells. Their limits are glidelab_ov.h's: up to 8 entries
each, K a divisor of 1536, S 0 to 100 us with at most 3 decimals, ascending, and the first S
must be 0. `--tris-tex`, `--tris-z`, `--tris-rounds` and `--tris-batches` apply. glidelab.exe
and glidelab_run.py both refuse, before anything loads or connects:
- anything out of those limits;
- `--ov-*` in another mode;
- `--tris-cull` and `--tris-kinds` in overlap;
- a sweep `--timeout` cannot hold.

Nothing is clamped or dropped.

## How to read it

Take a simple model: a bus at BW bytes/us (≈ 230), a lead of L bytes, and a CPU issue time
I(K) for K triangles.

- **A group bigger than the lead** (K x 112 > L): the CPU stalls inside the group until only
  L bytes are left to drain. Those L bytes then drain during the spin. So `hidden = min(S, L/BW)`:
  - a spin shorter than L/BW is hidden whole (`hidden_frac` ≈ 1, `hidden_bytes` ≈ S x BW);
  - a longer one hides L/BW, so **`hidden_bytes` levels off at L**. Read the lead there: the
    level `hidden_bytes` reaches as S grows, at the largest K.
- **A group that fits in the lead** (K x 112 ≤ L): no stall. The whole group drains during its
  spin, less the time the CPU took to issue it: `hidden ≈ min(S, D(K) - I(K))`, where
  D(K) = K x 112 / BW.
- **`hidden_frac` ≈ 1 at the largest S for the largest K** means L ≥ S_max x BW (about 920 B
  at 4 us). The lead is at least that, and a follow-up with a longer `--ov-spin` (up to 100
  us) and larger K measures it.
- **`hidden` ≈ 0 everywhere** means the stores do not run ahead at all: something in the
  triangle path serializes them. Then neither design below gains anything; only fewer bytes
  help.

Sanity checks to make before believing a row:
- `tsc_mhz` ≈ `tsc_mhz_end` ≈ the CPU clock (about 2000 MHz). If they differ, the spins were
  not the length asked.
- `spin_alone_us` ≈ the S asked.
- K = 1, S = 0 `tri_us` ≈ tris's `tri` row: 0.4857 us at cfg 0 and 0.4909 at cfg 5, both with
  RtCW's vertex (`perf_1220/tris`).
- `comb_us` ≥ max(`tri_us`, `spin_alone_us`), within noise. A cell below that is an artefact.
- `rounds_run` = `rounds`. A round cut short by a lost foreground is not counted, and the
  RESULT then carries `focus_lost` and an error.

## The decision it informs (host-fifo.md §5)

**(a) Fused emission.** Write each vertex straight into the FIFO between the ICD's own
per-vertex stores, instead of building an array and copying it in one burst.
- It needs only a small lead: a vertex or a packet, about 36-112 B.
- In RtCW the work that could hide there is the emit, transform and clip test: about 0.73 ms
  a frame. That bounds the gain near 0.7 ms (102 to about 110 fps); expect about half.

**(b) A software "bus master".** Build packets in cached RAM. From every GL or Glide entry,
trickle at most a fixed slice into the FIFO, and drain fully at swap, grFinish, LFB access and
texture download.
- It could hide up to about 2.7 ms under the game's own work, minus one more read of about
  0.6 MB a frame. It is more invasive and adds latency.
- It needs each slice to fit the lead (a slice bigger than L stalls like a burst), and the
  entries to be at least a slice's drain time apart (slice/BW, 1-2 us for 256-512 B).

What each outcome points to (an inference, to be argued over the numbers rather than read
off them):

| measured | points to |
|---|---|
| L ≥ ~512 B (or ≥ 920 B, `hidden_frac` 1 at 4 us) | (b) is feasible with 256-512 B slices; it has the larger prize |
| L ≈ 256 B (the WC buffers only) | (b) needs ≤ 256 B slices, twice as many entries per byte; (a) is the safer first step |
| L below a packet (< ~112 B), or `hidden` ≈ 0 | neither design hides the transfer: fewer bytes (XSTRIPS) is the lever |

## The step (`run_overlap.sh`)

The step runs the following, in order:
1. Before anything connects:
   - check by md5 the committed glidelab.exe (`glidelab_overlap_b736d0ba.exe`, md5
     `b736d0ba1cc1322d3090095eb474de44`, 508,410 bytes, named in `glidelab.md5`);
   - check the 094i candidate (`perf_1221/glide094i/glide3x_h5_094i_c_877684c2.dll`) the same
     way.
2. Check the box as found:
   - `box_state.py --glide d2c099dc --icd aa5b20e2`;
   - `local_glides.py`: no game-local `glide3x.dll`;
   - `SSTH3_SLI_AA_CONFIGURATION` = 5.

   If any of these fails, the step does not run.
3. Take `deployhold.py hold 192.168.1.124 60`, then do one clean boot with `safe-reboot.py`
   and settle 150 s.
4. Before each row, delete `C:\vcr\glidelab\overlap.log` (proven by a listing).

   Every overlap session logs there, and glidelab truncates the file only once it runs. A
   session that never started would otherwise hand the runner the previous row's RESULT.
5. Run the three rows. The default sweep passes no list on the command line, so no comma goes
   through `cmd /c start`.

   ```
   python3 voodoo-cleanroom/vcr-kmd/tools/glidelab_run.py 192.168.1.124 overlap --res 640x480 \
     --exe voodoo-cleanroom/vcr-kmd/evidence/perf_1221/overlap/glidelab_overlap_b736d0ba.exe \
     --json-out voodoo-cleanroom/vcr-kmd/evidence/perf_1221/overlap/overlap.jsonl \
     --cfg 0 --glide 'C:\WINDOWS\system32\glide3x.dll'                # c0_sys
   ...same... --cfg 5 --glide 'C:\WINDOWS\system32\glide3x.dll'     # c5_sys
   ovstep.py stage .../glide3x_h5_094i_c_877684c2.dll                # -> C:\vcr\glidelab\g094i\, md5 read back
   ...same... --cfg 5 --glide 'C:\vcr\glidelab\g094i\glide3x.dll'   # c5_094i
   ```

   What reaches the box for the c0_sys row (EXECW 236 s):

   ```
   cmd /c start "glidelab" /wait "C:\vcr\glidelab\glidelab.exe" overlap --res 640x480 --refresh 60
     --dll C:\WINDOWS\system32\glide3x.dll --log C:\vcr\glidelab\overlap.log --frames 200
     --layers 4 --cycles 2 --cfg 0
   ```

   Each row prints its plan lines, the md5 of the exe it uploaded and a table (`ovstep.py
   table`). A failed row stops the step.
6. On every exit after the hold, the trap runs:
   - remove the staged DLL, proven by a listing (the empty `g094i` folder is left);
   - put the AA value back to 5 when it differs, read back;
   - `local_glides.py` and `box_state.py` again, and an "as found" verdict;
   - release the hold.

Output, written here:
- `c0_sys.log`, `c5_sys.log`, `c5_094i.log`: each row's runner log, with the RESULT JSON;
- `overlap.jsonl`: the three RESULTs;
- `box_state_{before,after}.txt`, `local_glides_{before,after}.txt`;
- `aa_{before,after}.txt`, `reboot.txt`, `unstage.txt`.

The whole step should take about 12 minutes: about 1 minute a row, plus the reboot and the
checks.

## What is not verified

- **Nothing here has run on hardware.** The mode and the step are reviewed and host-tested
  only.
- **The spin's non-serializing claim is architectural.** It rests on the K7 manual and the
  disassembly of the build (`_ov_batch` holds `rdtsc / mov / rdtsc / sub / cmp / jb`, on
  registers). `spin_alone_us` ≈ S and a comb below tri + spin are what show it on the box.
- **Comma lists through `cmd /c start` were never run.** If a list (`--ov-k 1,2,...`) arrives
  mangled, glidelab_run's echo check fails the session; it does not record a wrong row. The
  same holds for tris's `--tris-kinds`, which was never passed on hardware either. This step
  passes no list.
- **glidelab.exe's machine code is not identical to the previous build in other modes.**
  Their source is unchanged. Function by function, the 110 functions both builds keep out of
  line are identical (tris_batch, do_fill, fill_quad, do_edges, do_texmem, now_s and pump
  among them). `main` differs:
  - it has the new dispatch and refusals;
  - GCC's inlining moved: do_bands and five parse helpers are now inlined into it, and
    tris_state, tris_triples, tris_words and do_tbuffer are now separate functions.

  tris_state's four error RESULTs now print `O.mode`, which in tris is the same bytes as
  before.
- **The 230 MB/s bandwidth and the K7 buffer sizes are taken from elsewhere.** They come from
  `perf_1220/tris` and host-fifo.md. The mode reports its own `tri_us`, so `hidden_bytes`
  uses the bandwidth measured in the same row.
