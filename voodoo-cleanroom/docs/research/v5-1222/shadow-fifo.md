# A shadow FIFO with trickle for our h5 Glide on the V5 6000 (design (b), 2026-12-22)

Clean-room lane. A read-only design study: nothing was built, changed or run on the card.

**Status 2026-12-25 - CLOSED, NO-GO:** P2 (Glide 094n `415b3dda`, mode 1) was measured on `.124` in [`vcr-kmd/evidence/perf_1224/glide094n_p2/`](../../../vcr-kmd/evidence/perf_1224/glide094n_p2/README.md): RtCW -0.44 % over 5 ABBA pairs (95 % -1.27 to +0.39 %), Quake III -3.97 %, TSE -4.44 %, Unreal Gold -8.07 %, frames unchanged. That is the NO-GO world the re-calibration named: the copy call is expensive (the trickle logged 643 cycles a copy in RtCW, between the A and B worlds), so P3 is not built and `FX_GLIDE_SHADOWFIFO` stays off by default.

**Status 2026-12-24 (after review):** P1's measured arms re-calibrated the model in [`vcr-kmd/evidence/perf_1224/shadowsim2/`](../../../vcr-kmd/evidence/perf_1224/shadowsim2/README.md)
(host only). By §7.4's no-marks rule the central calibration predicts RtCW sparse, aliased, +11.4 %: GO for P2/P3 [I], but
NOT ROBUST. The 29 of 41 calibrations that reproduce P1 within 1 point span +1.3 to +11.8 %, and five of them (TODAY's
modelled stall removed, a copy call of 550-675 cycles) are below +3 %. P2 may be built as §9.2's measurement step, its
trickle ending on packet boundaries (§5.3), and its RtCW cell decides P3's code: central +5.9 %, the five +0.6 to +1.2 %.
The plain mirror is NO-GO. P2 takes no fence per slice (§3.3).

- **Glide base:** fork `retro3dfx-glide`, branch `retro3dfx-094i` @ `2b5366c` (0.94g + TLSFAST + ENV-ONCE +
  TRILIST), checked out at `voodoo-cleanroom/build/retro3dfx-glide-094i/`. Paths are under
  `glide3x/h5/glide3/src/` unless they start with `minihwc/` (`glide3x/h5/minihwc/`).
- **ICD base:** `retro3dfx-gl` @ `088f007`, paths under `src/mesa/`.
- **Evidence** paths are under `voodoo-cleanroom/vcr-kmd/evidence/`.
- **[V]** = verified in source, a log or a measurement (cited). **[I]** = inferred.

Design (b) is the software "bus master" that `perf_1221/overlap/README.md:57-77` left open, and
`docs/research/v5-1221/host-fifo.md:107-111` sketched. Design (a), the fused vertex path, is in
`fused-vertex-path.md` beside this file.

## 1. Verdict

**What it is.** Glide's packet writers keep writing exactly as they do today, but into a cached copy
of the command FIFO laid out at the card's own offsets. A copy-out ("the trickle") moves whole 64-byte
lines from that copy to the card, only as fast as the PCI path accepts them without stalling the CPU.
Before the CPU touches the card in any other way (a register read, an LFB access, a direct write), the
copy-out first sends everything still pending (a "drain").

**The lead is now measured.** `perf_1221/overlap2` ran this morning (11:57-12:03):
- **the CPU runs about 940 B ahead of the bus, 4.1 us of bus time, for every group size and for one
  chip and four** (`overlap2/README.md:5-15`) [V]. For groups of 1.8-28 KB with 8-100 us spins, the
  median hidden time is 4.07 us, i.e. 937-938 B (`:9-10`);
- my own count from the log agrees: medians 935 B (one chip) and 937 B (four chips) over the 30
  cells per session with K ≤ 512 and S ≥ 8 us (`run_overlap2.log:15-59`, `:78-122`) [V];
- the bus runs 230.2-230.8 MB/s, 0.485-0.487 us per 112-B triangle (`overlap2/README.md:20`) [V].

A trickle slice of 14 lines (896 B) therefore never stalls when the posted buffers are empty. The
README draws the same consequence: slices of at most ~940 B, each followed by at least 4.1 us of CPU
work, and at least 650 of them a frame to hide RtCW's 2.66 ms (`overlap2/README.md:31-40`) [V].

**The central finding.** The shadow acts like a posted-write buffer of up to `cap` bytes, but its
contents move only while the CPU passes a trickle site. Today's direct writes already hide one lead
(about 0.93 KB) in every gap between FIFO bursts. Sites inside Glide's own writers sit at those
bursts, so for engines that batch their draws, Glide-only trickling can at best equal direct mode
[I, §5.4]. The gain needs sites inside CPU work that writes no FIFO: the ICD's pipeline, reached
through an exported hook. UE1, which draws polygon by polygon, is the one exception (§5.4).

In id Tech 3, the game's own logic and renderer front end issue no GL calls at all, so they offer no
site [I]. Its back end does: it interleaves its own tessellation and per-stage colour work with GL
state calls, each worth up to one lead. The bound for RtCW is therefore about the ICD's 2.04 ms a
frame plus one lead per GL call in that back end, not the game's whole 3.5 ms that
`overlap/README.md:68-70` counted [I].

**Correctness reduces to four rules:**
1. drain before every non-FIFO access to the card, with no FIFO writer between the drain and the
   access;
2. while an LFB lock is held, write through: drain at the end of every packet, at the release
   `GR_CHECK_SIZE()` hook that is empty today (`fxcmd.h:368`). The application then never touches
   the LFB with a packet still in the mirror (§4.2). Mode 3 uses the same hook;
3. `grBufferSwap` ends drained;
4. a lost context discards the backlog.

The room logic needs no change, because the copy has the card's offsets. MakeRoom cannot deadlock
while `cap` plus two packets stays below the FIFO's size (§4.5).

**Estimate [I], with every site in place (P3):**

| title | P3 estimate |
|---|---|
| RtCW | 0 to +12 % (an upper bound, with the whole ICD covered: +8 to +23 % with the plain mirror, +17 to +25 % aliased; §7.1) |
| TSE | 0 to +4 % |
| Quake III 16-bit | 0 to +5 % |
| DOOM 3 | 0 to +8 % (widest: its bus share is unknown) |
| UE1 titles | -2 to +3 % (texture bursts under per-polygon Glide sites, which the hook does not add to; needs a large cap, so the plain mirror and its cost) |

**Glide sites alone (P2) gain nothing and pay the costs** [I, §7.1]. For RtCW that is about -1 to
-3 % with an aliased mirror, and -3 to -10 % with the plain one. The biggest cost is that writing a
1 MB mirror misses the cache: an estimated 0.2-0.8 ms a frame for RtCW's ~700 KB, unless the mirror is
aliased onto 64 KB (§3.5).

**Recommendation.** Build P0 first: the step-0 trace (committed elsewhere as `914cb72`, with its
replay simulator `fifosim.py`), the ICD site sets added to that simulator, and a write-cost
microbench on `.124`. Write Glide code only if the simulator, fed the measured costs, predicts at
least +3 % for RtCW with ICD sites. The sites must be where the ICD's own marks put them (P0b); a
prediction from virtual sites spread over the gaps counts only if the sparse placement also clears
+3 % (§7.4).

## 2. The transport as it is

### 2.1 Where the FIFO is and where `fifoPtr` points

| what | value | where |
|---|---|---|
| placement | frame-buffer offset `pad` = 96 KB ("Get out of the way of VGA"); `FX_GLIDE_FIFOEXTRA` changes the pad | `minihwc/minihwc.c:2567-2571`, `:2592` [V] |
| length | `fifoLength = (MAXFIFOSIZE_16MB + pad) - pad` = `0xff000` = 1,044,480 B (1,020 KB), shrunk only when the minimum texture memory would not fit | `minihwc.c:1045`, `:2573-2591` [V] |
| length knob | none for the Napalm FIFO (`FX_GLIDE_V3FIFO` switches to the older layout) | `minihwc.c:2564-2566` [V] |
| consumption | hole counting on (`hwcInitFifo` is called with `autoBump`, which is true by default) | `gsst.c:2488-2489`, `minihwc.c:2817`, `:2875`, `:2892-2895`, `gpci.c:2001` [V] |
| CPU view | `fifoStart = rawLfb + fifoOffset/4`, i.e. inside the LFB aperture | `gsst.c:2832-2834` [V] |
| start state | `roomToEnd = fifoSize - 32`; `fifoRoom = roomToReadPtr = roomToEnd - 4`; `fifoPtr = fifoStart`; `fifoRead = HW_FIFO_PTR` | `gsst.c:2845-2853` [V] |
| sanity check | open fails if the read pointer is not at `fifoPtr` | `gsst.c:2857-2863` [V] |
| wrap jump | `fifoJmpHdr[0]` = a packet-0 local JMP to `fifoOffset` | `gsst.c:2889-2892` [V] |
| the state | `cmdTransportInfo`: `fifoPtr` (FxU32 *), `fifoRead` (unsigned long), `fifoRoom`, `autoBump`, ..., `fifoStart/End/Offset/Size`, `fifoJmpHdr[2]`, `roomToReadPtr`, `roomToEnd`, `lfbLockCount`, `lastFence` | `fxglide.h:1737-1827` (`:1755-1756`, `:1797`) [V] |

The CPU writes this aperture write-combined at 230-231 MB/s (`overlap/README.md:22-23`,
`overlap2/README.md:20`) [V]. On `.124` the registers read back base 0x18 (0x18000) and `baseSize`
0x1fe, i.e. 255 pages with the enable bit (`d3dplan_1112/designs/G47.md:36-38`, `:136-137`) [V].

### 2.2 How room is computed and refreshed

Every packet starts with `GR_CHECK_FOR_ROOM` (`fxcmd.h:299-313`); in this release build
`GR_SET_EXPECTED_SIZE` is the same macro (`fxcmd.h:370`) [V]. It compares the cached `fifoRoom` with the
packet's size, calls `_grCommandTransportMakeRoom` when short, then runs `GR_CHECK_FOR_FENCE`
(`fxcmd.h:288-297`) [V].

`_grCommandTransportMakeRoom` (`fifo.c:797-1252`) [V]:

| step | lines |
|---|---|
| context check: `contextP = !*lostContext` | `fifo.c:938-942` |
| `FX_GLIDE_NO_HW` hack (resets the pointers) | `:956-970` |
| charge the bytes written since the last call to `roomToReadPtr` and `roomToEnd` | `:975-999` |
| bump if `autoBump` is off (never, by default) | `:1002-1003` |
| stall loop while `roomToReadPtr < blockSize` | `:1014` |
| master read pointer through `HW_FIFO_PTR` | `:1015` |
| each slave's read pointer; keep the chip furthest behind | `:1020-1043` |
| G3 WEDGE-BREAK after 4,000,000 polls without progress | `:1046-1061` |
| one more uncached read per poll (`depth`, statistics) | `:1128` |
| wrap correction, then cache `fifoRead` and `roomToReadPtr` | `:1131`, `:1138-1140` |
| `fifoRoom = MIN(roomToReadPtr, roomToEnd)` | `:1212` |

**A poll is about 16 uncached reads with four chips** [V by code; the cost of one read is not
measured]. `_grHwFifoPtr` reads `readPtrL`, then `_grSstStatus()`, then `readPtrL` again, until two
reads agree (`fifo.c:1314-1323`). `_grSstStatus` reads the master's status and every slave's
(`gsst.c:3512-3538`). Each slave pointer costs three more reads (`fifo.c:1341-1347`), and the loop adds
`depth` (`:1128`).

**The read pointer comes back in `fifoStart`'s coordinates:** `fifoStart + readPtrL - fifoOffset`
(`fifo.c:1325-1327`, slaves `:1349-1350`) [V]. Section 3 rests on this.

### 2.3 The wrap

When `roomToEnd` cannot hold the next block (`fifo.c:1149`) [V], with `autoBump`:
1. `P6FENCE`;
2. the JMP header is stored at `*fifoPtr` without advancing (`:1176-1178`);
3. `P6FENCE` again (`:1183`);
4. `roomToReadPtr -= roomToEnd`, `roomToEnd = fifoSize - 32` (`:1190-1191`);
5. `fifoPtr = fifoStart` (`:1197`), `lastFence = fifoStart` (`:1201`), and the room check runs again.

The 32-byte reserve (`FIFO_END_ADJUST`, `fxcmd.h:223`) guarantees room for the jump [V].

### 2.4 How the chip consumes

With hole counting the chip fetches only dwords that have been written, so write-combined lines may
arrive in any order. The one rule is the 3dfx comment at `fxcmd.h:282-286`: "we must fence every 64K
writes". `GR_CHECK_FOR_FENCE` fences when a packet would cross `fenceLimit` dwords since `lastFence`;
`fenceLimit` is `FX_GLIDE_FENCE_LIMIT`, default and maximum 0x10000 (`gpci.c:2025-2028`) [V]. Bump
mode (`autoBump` off) is not used [V `gpci.c:2001`].

Every command goes through the FIFO, the swap included: the direct swap write at `gglide.c:2838` is
under `!USE_PACKET_FIFO` and is not built [V].

### 2.5 Every path that writes the FIFO

Every write of `fifoPtr` in the C build, found by preprocessing all 28 of its C files with
`Makefile.mingw`'s release defines plus `GLIDE_USE_C_TRISETUP`, and counting the expanded stores
by the macro at their source line [V: `i686-w64-mingw32-gcc -E` over `2b5366c`, 2026-12-22, pinned by
`tests/python/test_h5_shadowfifo_design.py`]:

| writer | publishes `fifoPtr` at | packet end (`GR_CHECK_SIZE()`) | sites | what |
|---|---|---|---|---|
| `REG_GROUP_BEGIN` / `_END` | `fxcmd.h:850` | inside the macro, `:855` | 147 | state, clears, swap commands |
| the `STORE_FIFO` family behind `GR_SET`, `GR_SET_INDEX` (and `GR_SET_WAX`, `GR_SET16`, `GR_SETF`, `GR_SETF_INDEX`, `fxcmd.h:1326-1331`) | `fifoPtr += 2` at `fxcmd.h:872`, `:895`, `:918`, `:941`, `:964`, `:987` | none in the macro: the caller closes its `GR_SET_EXPECTED_SIZE` with `GR_CHECK_SIZE()`, `GR_END()` or `GR_RETURN()` | 32 (30 `GR_SET`, 2 `GR_SET_INDEX`) | single registers |
| `LINEAR_WRITE_BEGIN` / `_END` (`fxcmd.h:1395-1408`) | `FIFO_LINEAR_WRITE_END`, `:1314` | `:1407` | 27 | texture downloads, packet 5 (`gtexdl.c:1090-1311`, `xtexdl_def.c:103-449`): one packet per texel row of `maxS` dwords, at most a few KB [I: a 2048-texel 32-bit row is 8 KB] |
| `TRI_PACKET_BEGIN` `:1024`, `TRI_STRIP_BEGIN` `:1035`, then `TRI_END` | `fxcmd.h:1167` | none in the macro; every use is followed by one | 16 | vertex-list draws, the C triangle setup |
| `GR_TEX_FLUSH_WRITE` (through `GR_TEX_FLUSH_PRE` / `_POST`, `ditex.c:2073`, `:2120`, `gtexdl.c:1475`, `:1663`, `:1796`, `:2022`) | `fxglide.h:1627` | `:1629` | 6 | texture-cache flushes |
| `DA_BEGIN` / `DA_END` (`gdraw.c:379-404`) | `gdraw.c:402` | none in the macro; each of the four built uses is followed by one, `gdraw.c:645`, `:731`, `:935`, `:1046` | 4 | `grDrawVertexArray` points and lines |
| TRILIST, `_grDrawTriangleList` (`gxdraw.c:340-407`): at most 15 vertices a packet (`:355-360`), room check `:382`, local pointer `:384` | `gxdraw.c:398` | `:401` | 1 | RtCW's hot path |
| MakeRoom's wrap (§2.3) | the jump stored at `*fifoPtr` (`fifo.c:1177`), then `fifoPtr = fifoStart` (`:1197`) and `lastFence` (`:1201`) | inside a room check | 1 | |

Compiled, but not reached in this configuration:
- the bump-mode jump stores `fifo.c:1167-1168` (`autoBump` off only);
- the windowed flush `fifo.c:867` and the windowed attach `gsfc.c:505` (windowed only);
- the `noHW` reset `fifo.c:967` (`FX_GLIDE_NO_HW` only).

The open sets `fifoPtr` once (`gsst.c:2851`); the shadow installs after it (§3.1).

Not compiled at all:
- the `DA_END` at `gdraw.c:542` (`#ifndef FX_GLIDE_H5_CSIM`, `:466`; the Makefile defines it);
- `AMG_TRI_END` (`fxcmd.h:1218`, `FAST_C_CLIP` only);
- the alignment pads `xtexdl_def.c:357` and `:518`, inside `#if macintosh` (`:334`, `:495`);
- the DRI path (`fifo.c:1450-1504`, `DRI_BUILD`);
- the assembly setup (`xdraw3.asm:195-299`, `USE_X86` only). It reads `fifoRoom`/`fifoPtr`, stores
  with MMX `movq` (`:256`, `:276`) and publishes `fifoPtr` (`:295`). The C build links `gxdraw.o`
  instead (`Makefile.mingw:188-192`, `:242-269`). The gated 094i DLL `877684c2` is that C build
  (`perf_1221/glide094i/README.md:37`) [V].

The `COMMAND_TRANSPORT` extension (`grCommandTransportInfoExt2`, `...MakeRoomExt2`,
`diget.c:1115-1116`) would hand the pointers to a caller; our ICD does not use it.

**Two properties hold for every packet in that table** [V: the same preprocessed walk]:
- each writer keeps a local packet pointer and publishes `fifoPtr` only at the packet's end, after a
  room check in the same function;
- **every packet publish is followed by a `GR_CHECK_SIZE()` before its function returns or makes its
  next room check.** Only MakeRoom's wrap (with its unreached bump-mode stores), the open and the
  three unreached resets lack one, and each of those leaves at a `return` or at one of MakeRoom's two
  `goto`s. Two packets are closed only by the `GR_CHECK_SIZE()` inside `GR_END()` / `GR_RETURN()`
  (`fxglide.h:3197`, `:3202`): `grAADrawTriangle`'s last packet, a `nopCMD` and the `fbzMode`
  restore (`gaa.c:524-528`), and `_grSstResetPerfStats` (`gsst.c:3500-3502`). The debug build
  enforces the pairing at run time: its `GR_SET_EXPECTED_SIZE` asserts that the previous
  `GR_CHECK_SIZE()` reset the counters (`fxcmd.h:338-360`) [V].

That second property is what the write-through of §4.2 hangs on. The walk follows text, not control
flow. A branch that publishes and leaves before the check would show up as a `return` or a `goto`
between them. None does after a packet: the only such `return`s follow the `noHW` reset
(`fifo.c:969`), the windowed attach (`gsfc.c:562`) and the open (`gsst.c:2862`), and the only such
`goto`s are MakeRoom's own, after the windowed flush (`fifo.c:925`) and after the wrap (`:1208`).
No file of the C build uses `longjmp`: `cpuid.c` does, in its CPU probe, and is linked only into the
asm build (`Makefile.mingw:242-244`) [V]. The
harness of §9.3 checks the property at run time.

On x86 a FIFO store is a plain, non-volatile C assignment (`SET_FIFO` = `SET` = `d = s`,
`fxcmd.h:528-529`, `minihwc/hwcio.h:51-52`). The GCC `P6FENCE` is an `xchg` with no `"memory"`
clobber (`fxglide.h:2177`) [V]. The compiler is therefore free to move FIFO stores across that fence.
This is a latent hazard in today's code; the new copy-out must not inherit it (§3.3).

### 2.6 Two 3dfx precedents

- **Windowed Glide already buffers.** It builds commands in a cached `windowedFifo`
  (`fxglide.h:1806-1816`) and flushes at MakeRoom (`fifo.c:804-931`), `grFlush` (`gsst.c:3590-3596`),
  `grFinish` (`:3617-3626`), the swap (`gglide.c:2630-2637`) and `_grSstIsBusy` (`gsst.c:3681-3685`)
  [V]. This is the same sync set as §4.
- **PowerPC builds wrote the FIFO cached.** They mapped it copy-back (`gsst.c:2866-2867`) and flushed
  lines before a bump (`fxcmd.h:254-263`, `fifo.c:1162-1164`) [V]. On x86, user mode can neither
  change a mapping's memory type nor flush a line: `CLFLUSH` is SSE2, which `.124` lacks. Hence a
  separate copy.

## 3. The shadow

### 3.1 A cached mirror at the card's offsets

Allocate one cached, page-aligned region of `fifoSize` bytes (`VirtualAlloc`). Install it in
`grSstWinOpen` after the start-state check and the jump header (`gsst.c:2857-2892`), and before the
first commands (`REG_GROUP_BEGIN` at `:2946`):
- `fifoStart`, `fifoEnd`, `fifoPtr` and `lastFence` move to the mirror;
- `fifoRead` is translated by the same delta;
- the card's start is kept in a new `gc->sf.cardStart`, and `sf.copyPtr = fifoStart`.

The card FIFO starts at 0x18000, which is page-aligned, so a page-aligned mirror has the same
position inside every 64-byte line [V/I: 96 KB pad, `minihwc.c:2568`].

**Why the room logic stays valid unchanged:**

| what | why it still holds |
|---|---|
| `_grHwFifoPtr`, `_grHwFifoPtrSlave` | return `fifoStart + readPtrL - fifoOffset` (`fifo.c:1325-1327`, `:1349-1350`), now a mirror address at the card's offset [V] |
| MakeRoom's arithmetic | only differences of pointers in one ring (`fifo.c:975-999`, `:1131`, `:1212`) [V] |
| pending swaps | recorded as `fifoPtr - fifoStart` (`gglide.c:2796-2798`), compared with `readPtrL - fifoOffset` (`:3158`): both offsets [V] |
| the jump | `fifoJmpHdr` holds the card offset, not a pointer (`gsst.c:2889-2892`) [V] |
| the writers | only advance `fifoPtr` and lower `fifoRoom` (§2.5) [V] |

**The invariant that makes the copy-out safe:** the card bytes `[copyPtr, fifoPtr)` are room that
MakeRoom has already reserved against the card's read pointer. The chip cannot fetch them before
they are written (hole counting). So the copy-out never waits for the chip, only for the bus [I from
the above].

**Rejected alternatives:**
- **A separate small ring** would need two write positions, one for the mirror and one for the card.
  Every row of the table above would change, and so would MakeRoom.
- **A pump thread** cannot help on one core. It runs only when the scheduler preempts the game, and
  any store it makes beyond the lead stalls the CPU it shares [I].

### 3.2 Eligibility

The shadow arms only when all of these hold; anything else leaves direct mode with one log line:
- `FX_GLIDE_SHADOWFIFO` is set (§9.1);
- the C triangle-setup build (§2.5: the asm writers keep their own pointer and have no hook);
- fullscreen, not windowed;
- `autoBump` on (no `FX_GLIDE_BUMP`);
- `grPixelSample == 1` and AAF off. The AA swap does direct I/O (`gglide.c:2896` → `gaaf.c:237-240` →
  `hwcaaf.c:719-727` → `aafRd`/`aafWr` `:408-441`), and AA is fill-bound anyway
  (`perf_1221/glide094i/README.md:4-5`) [V];
- not `FX_GLIDE_NO_HW` (`gpci.c:1552`);
- the allocation succeeded.

### 3.3 The copy-out

**What it copies.** Exactly `[copyPtr, fifoPtr)`, never past `fifoPtr`, never a dword twice. A trickle
slice is whole 64-byte lines, ending at the last full line before `fifoPtr`. A drain also copies the
partial tail, then fences. Full lines leave the write-combining buffers by themselves, so slices need
no fence. A tail left in a partial buffer is what the drain's fence is for [I: P6/K7 write-combining
behaviour].

**Fences on the card side** use a new fence with a `"memory"` clobber, and the card stores go through
a `volatile` pointer, so the compiler cannot move one across the other (cf. §2.5). A fence comes:
- at every drain;
- on both sides of the wrap's jump;
- whenever `fenceLimit` dwords have been copied since the last card-side fence (the 64K rule).

There is no fence per slice. A locked instruction flushes the write-combining buffers and can wait on
the bus [I]. G47 places its ring's fences the same way, around the jump, every 64K dwords, before
read-pointer waits and at the end of a call, and its fence carries the `"memory"` clobber
(`G47.md:41-42`, `:265-276`) [V].

**The writer-side `GR_CHECK_FOR_FENCE` must not fence the mirror.** There it would fence cached
memory for nothing, and its locked `xchg` could wait behind the copy-out's posted lines [I]. Its
branch becomes the P2 trickle site instead (§5.1), using the step-0 trace's own edit of that macro:
- the stock test is a signed pointer difference against `fenceLimit`, a signed `FxI32`
  (`fxcmd.h:288-297`, `fxglide.h:2110`) [V];
- while the shadow is armed, `fenceLimit` is set below any distance, so every room check takes the
  branch. Inside it, an armed shadow ticks and skips the CPU fence; otherwise the original fence
  runs;
- the copy-out keeps the real limit for its card-side fences. Off, nothing is added outside the
  branch.

The step-0 fork does exactly this with `INT_MIN` and its session start (`fxcmd.h` at `914cb72` on
`retro3dfx-094l-fifostat`) [V]. The two edits must be merged into one macro.

**The packet-end hook is the other half of that merge.** The step-0 build makes the release
`GR_CHECK_SIZE()` end its session, and drops it from `GR_END()` (and so from `GR_RETURN()`) so that
an exit costs no test; a session open there ends at the next room check as NOEND (`fxglide.h:3197-3201`
at `914cb72`) [V]. The shadow's write-through (§4.2) needs that hook in `GR_END()` and `GR_RETURN()`:
two packets are closed only there (§2.5). A merged build therefore keeps `GR_CHECK_SIZE()` in
`GR_END()` whenever the shadow is compiled in, and lets the trace's own test inside it be the cheap
one.

**Which store instructions:**

| instruction | allowed on `.124`? | verdict |
|---|---|---|
| 32-bit `mov`, 16 a line, unrolled | yes | **the default.** The bus pattern the C writers make today, measured at 230 MB/s |
| MMX `movq`, 8 a line, then `femms` | yes (MMX, 3DNow!) | **a knob** (`..._MMX=1`). Half the stores; might buy a little more lead [I]. Legal in a called function: the Win32 ABI enters every call with the x87 stack empty [I] |
| `movntq` (SSE1 integer) | yes | no gain: the target is already write-combined [I] |
| SSE1 `movaps`/`movntps` | yes (XP enables SSE1) | no gain: the K7 splits 128-bit stores into two 64-bit halves [I]; adds XMM use |
| `rep movsd` | yes | microcoded; no reason to prefer it |
| SSE2 anything | **no** | the Athlon XP 2400+ has none; forbidden |

All of these are correct into a write-combined mapping. Write-combining may flush lines out of order,
and hole counting exists to tolerate that (`fxcmd.h:282-286`) [V comment]. Ordering where it matters
comes from the drains and fences.

### 3.4 The wrap with a shadow

- **P1-P4 (simple):** at `fifo.c:1149`, drain to `fifoPtr`. Then run the existing fence, jump, fence
  sequence, with the jump stored at the card's address for `fifoPtr` (it is also kept in the mirror
  for the harness). Finally `fifoPtr = copyPtr = fifoStart` and `lastFence = fifoStart`, and reset
  the card-side fence counter.
- **P5 (lazy wrap):** store the jump in the mirror only and let the copy-out do the rest: copy the
  lap's tail, fence, copy the jump, fence, wrap `copyPtr`. The writer never stalls at the wrap. The
  room logic already keeps it from overrunning the old lap.

### 3.5 What the mirror costs in the cache

A 1 MB ring is larger than the Athlon XP's L2 (256 KB) [I]. Every line written misses, so the line is
read from DRAM before it is written, and written back later. That is about 1.4 MB of memory traffic
for RtCW's ~700 KB a frame [I: 2 x `rtmodes/README.md:121`]. Partly overlapped with work, this costs an
estimated **0.2-0.8 ms a frame** [I]. That is the same order as the gain, so it is measured first
(P0).

Three ways to remove it, all P4 knobs unless P0 says otherwise:

| option | how | price |
|---|---|---|
| **aliased mirror** | one 64 KB page-file section (`CreateFileMapping`) mapped 16 times, back to back, over 1 MB (`MapViewOfFileEx`; 64 KB is XP's allocation granularity). XP cannot map a view into reserved memory, so: reserve 1 MB to find a free range, release it, map the views there, and retry elsewhere if another allocation took part of it. The pointer arithmetic still sees 1 MB at the card's offsets; the cache sees 64 KB | needs backlog + largest packet < 64 KB (`cap` 16 KB + an 8 KB packet is enough), so it cannot hold UE1's texture bursts; falls back to the plain mirror if the views fail [I] |
| **a shorter card FIFO** | a new `FX_GLIDE_FIFOLEN` in the Napalm block, `minihwc.c:2567-2592` (no such knob today) | less CPU run-ahead of the chip; MakeRoom waits sooner when the chip is behind [I] |
| **`PREFETCHW` (3DNow!)** | the trickle hook prefetches the lines just past `fifoPtr` for writing | hides the miss latency, not the traffic [I] |

If P0 shows the plain mirror costing more than about 0.3 ms per 700 KB, the aliased mirror moves
into P1.

## 4. Every sync point that must drain first

### 4.1 The rule

The shadow is invisible when the bus has seen every FIFO byte written so far before each of these:
- an uncached read of the card;
- a direct register, I/O or PCI-config write;
- an LFB access.

So each such site drains first, and **no FIFO writer may run between the drain and the access**:
neither a packet macro nor a call to a function that writes the FIFO. A drain at a function's entry
does not cover an access that follows the function's own packets (`_grLfbUnlock`, §4.2).

Three further rules:
- **while an LFB lock is held, write through.** The application's own LFB stores happen between
  Glide calls, where Glide has no site. So every packet written while `lfbLockCount != 0` is drained
  at its packet end, the release `GR_CHECK_SIZE()` (`fxcmd.h:368`, empty today; §2.5 shows that every
  packet reaches one before its function returns). Mode 3 drains there always;
- **`grBufferSwap` ends drained**, so that a swap command is never left in the backlog (§4.2, last
  rows);
- **a lost context discards**: `copyPtr = fifoPtr`, nothing copied. The card memory may belong to the
  desktop by then. The packet-end hook therefore checks the context before it copies.

### 4.2 The sites

| site | where | what it touches | action |
|---|---|---|---|
| `grFlush` | `gsst.c:3580-3603` | writes a `nopCMD` (`:3586-3588`) | drain + fence at the end. This covers `glFinish`: the ICD's `Driver.Finish` calls `grFlush` and `Driver.Flush` is NULL (`fxdd.c:1637-1644`, `:2537-2538`) [V] |
| `grFinish` | `gsst.c:3608-3656` | status polls (`:3639`) | covered by `grFlush` at `:3616` |
| `_grSstIsBusy` | `gsst.c:3663-3700` | a nop, then status reads | drain after the nop (`:3675-3679`) |
| `_grSstStatus` | `gsst.c:3512-3538` | master and slave status | drain at the top: a catch-all for every caller, near free when the backlog is 0 |
| `grGet(GR_FIFO_FULLNESS)` | `diget.c:482-490` | via `_grSstStatus` | covered |
| `grGet(GR_IS_BUSY)` | `diget.c:522-526` | via `_grSstIsBusy` | covered |
| `grGet(GR_PENDING_BUFFERSWAPS)` | `diget.c:622-626` | via `_grBufferNumPending` | covered (next row) |
| `grGet(GR_STATS_*)` | `diget.c:658-741` | direct reads of the stats registers | drain (rare) |
| `_grBufferNumPending` | `gglide.c:3111-3222` | `readPtrL` before `_grSstStatus` (`:3138-3156`), `depth` (`:3163-3164`) | drain at entry |
| MakeRoom stall loop | `fifo.c:1014` | the polls of §2.2 | drain at loop entry (§4.5 says why this is not about deadlock) |
| MakeRoom wrap | `fifo.c:1149-1209` | the jump | §3.4 |
| `grBufferSwap` | `gglide.c:2619-2916` | the pending wait (`:2763`), the swap's packets, `P6FENCE` (`:2908`) | the first pending check drains; then a full drain before `:2908` |
| `_grLfbLock` | `glfb.c:1346-1939` | `hwcSLIReadDisable` (`:1399`; PCI config, only with `FX_GLIDE_A0_READ_ABORT`, `minihwc.c:6454`); its own packets with the count at 0 (`:1613` to `:1932`: `lfbMode` `:1624-1625`, the `fbzMode` group `:1631-1637`, `colBufferAddr` `:1767-1770`/`:1814-1817`/`:1823-1825`, `_grSstOrigin` `:1872`); the idle block (`:1879-1899`); `hwcSLIReadEnable` (`:1903`) | drain at entry (before `:1399`), and unconditionally right before `:1879`, after the last of its packets, even for `GR_LFB_NOIDLE` |
| `_grLfbUnlock` | `glfb.c:2057-2172` | `hwcSLIReadDisable` (`:2098`); then its own packets with the count at 0 (`:2089` to `:2150`: `colBufferAddr` `:2112`/`:2123`, `colBufferStride` `:2118`, `zaColor`/`fbzMode` `:2132`/`:2135`, `renderMode` `:2144`, `_grEnableSliCtrl` `:2147`); then the SLI read toggles, `grFinish` + `hwcSLIReadEnable` (`:2159-2161`) or `hwcSLIReadDisable` with no drain (`:2164`) | drain at entry (before `:2098`), and again after `:2150`, before the toggles. The second drain is the one `:2164` needs; today it is latent, because `hwcSLIRead*` do nothing unless `FX_GLIDE_A0_READ_ABORT` is set (`minihwc.c:6473`, `:6509`) |
| region reads/writes | `glfb.c:2349`/`:2502`, `:2621`/`:2777`, `:2811`/`:2923` | through `_grLfbLock`/`_grLfbUnlock` | covered. So is the forced-32-bit lock hack of the exported `grLfbLock`/`grLfbUnlock` (`glfb.c:1976-2035`, `:2202-2247`): it hands the application a `malloc`'d copy, never the LFB (`info->lfbPtr = forced_32bpp_lock_buffer`), fills it through `grLfbReadRegionOrigin`, so through `_grLfbLock`/`_grLfbUnlock`, and changes `lfbLockCount` with no packet: while it holds the count, the write-through is on for nothing [V] |
| **while a lock is held** | `lfbLockCount` (`glfb.c:1932`, `:2150`, and the hack's `:1995`, `:2029`, `:2217`, `:2242`; also read by the OSD, which draws nothing while a lock is held, `gosd.c:713-716`, `gosd.h:233`) | the application's own LFB stores between Glide calls | **write-through**: while `lfbLockCount != 0`, the packet-end hook (`GR_CHECK_SIZE()`, and so `GR_END()` and `GR_RETURN()`) drains, so every packet is on the card before its Glide call returns (§2.5). A cap of 0 would not do it: the cap is enforced at the room check, before the packet's stores, so each call's last packet would stay in the mirror |
| gamma | `gsst.c:3725`, `:3760` (`hwcGammaRGB`/`Table`) | direct DAC writes | not ordered with the FIFO even today; drain for symmetry (rare) |
| `grSstWinClose` | `gsst.c:3197-3362` | `grFlush` (`:3265`), `grFinish` (`:3310`), `hwcRestoreVideo` (`:3313`) | covered; a lost context (`hwcResetVideo`, `:3319`) discards; free the mirror after the drain |
| `_grTraceSync` | `gsst.c:1065-1085` | `grFinish` (`:1076`) | covered |
| WEDGE-BREAK exits | `fifo.c:1046-1061`, `gglide.c:2763-2773`, `gsst.c:3637-3645` | | each sits after a drain above |
| shutdown | `grGlideShutdown`, `gglide.c:4104` | via `grSstWinClose` | covered |

**Mode changes** are a close and an open in Glide 3, so they are covered by `grSstWinClose` and the
open's fresh start [I].

**Error paths** need nothing new: `GR_BEGIN_NOFIFOCHECK` returns early when the context is lost
(`fxglide.h:3141-3169`) [V]. A backlog stranded that way is discarded at close, and the next open
re-initialises the FIFO.

**Why a swap must never sit in the backlog.** `_grBufferNumPending` treats "read pointer unchanged and
`depth` 0" as "every swap retired" (`gglide.c:3160-3182`) [V]. A chip that has consumed everything up
to `copyPtr` reads exactly like that. So a swap command still in the mirror would be retired wrongly,
and the CPU would run more frames ahead than `swapPendingCount` allows. The swap's own wait loop runs
before its swap command is written (`:2763` before `:2833-2835`) [V]. If every swap ends drained, the
backlog never holds one.

### 4.3 Not sync points (they go through the FIFO) [V]

- texture downloads (packet 5: `gtexdl.c:1090-1311`, `xtexdl_def.c:103-449`);
- state setters;
- `_grChipMask`, `_grAAOffsetValue`, the SLI control and `_grRenderMode` (`gsst.c:3984-4227`);
- the OSD (`gosd.c`).

`_grSstVRetraceOn` (`gsst.c:3558-3567`) reads only the retrace bit and does not depend on the FIFO.

**A correction for `host-fifo.md:107-111`:** it lists "texture download" as a drain point (`:108-109`). In our
Glide, downloads are packets in the FIFO, so they need no drain.

### 4.4 Behind Glide's back

- **The ICD:**
  - no `COMMAND_TRANSPORT` use;
  - `Finish` → `grFlush`;
  - the LFB only through `grLfbLock`/`grLfbUnlock` (`fxddspan.c:82`, `:94`, `:249`, `:261`, `:341`) and
    `grLfbReadRegion`;
  - its own pending-swap loop after `grBufferSwap` is `#if 0` (`fxapi.c:1811-1823`).

  Nothing direct [V].
- **g2on3** passes `grLfbLock`/`grLfbUnlock` through (`patches/glide2-g2on3/glide2-g2on3.patch`, patch
  lines 860-864) [V] and otherwise calls Glide 3 entries [I].
- **The games:** UE1's GlideDrv writes the LFB between lock and unlock, which the write-through rule
  covers. A game that writes through a pointer after unlock is broken in direct mode too.
- **The display driver** (vcr-kmd) leaves the 3D engine alone while a Glide context is exclusive [I].
  The shadow is drained before `hwcRestoreVideo` hands the board back.

### 4.5 The deadlock, and why it does not happen in MakeRoom

The danger is a poll that waits for the chip to reach bytes that are still only in the mirror.

MakeRoom waits for the chip to consume the bytes it wrote **one lap ago**: room for B bytes at the
write position needs the read pointer past that position's previous contents. The copy-out lags the
writer by the backlog. The hook enforces `cap` in the branch of `GR_CHECK_FOR_FENCE`, but MakeRoom
runs earlier in the same room check (`fxcmd.h:305-309`, then the fence check at `:310`) [V]. So when
MakeRoom runs, the backlog can be `cap` plus the previous packet, and it reserves room for the next
one. Whenever `cap + 2 x largest packet < fifoSize - 32` (16 + 8 + 8 KB against 1,020 KB), the bytes
MakeRoom waits for are already on the card. The poll cannot hang on the shadow [I, by the arithmetic
of §2.2]. The drain at the stall loop's entry (below) makes the bound moot in practice.

The real hazards are **wrong answers**, not hangs:
- an idle wait that reads "idle" while the backlog still holds commands (`grFinish`, LFB locks);
- the pending-swap heuristic above.

Hence the drain before every read. MakeRoom still drains at the stall loop's entry, for three
reasons: the CPU is about to wait anyway; its uncached reads would queue behind the posted lines
regardless; and it keeps the loop identical to direct mode.

## 5. The trickle

### 5.1 Where it runs

| site | phase | how often |
|---|---|---|
| the branch of `GR_CHECK_FOR_FENCE`, which every room check runs after any MakeRoom (`fxcmd.h:288-297`, called at `:310`; armed as in §3.3) | P2 | every C packet. This is where the step-0 trace starts a session, so P2's sites are exactly the trace's session starts (§7.4) |
| `grBufferSwap`'s wait loop, MakeRoom's stall loop | P2 | while the CPU waits anyway (they drain) |
| exported hook `grShadowFifoTrickleExt` | P3 | wherever the ICD calls it |

The hook joins the extension table (`diget.c:1094-1135`). The ICD resolves it once with
`grGetProcAddress`, as it already does for other extensions (`fxtexman.c:729`, `fxwindow.c:75-77`,
`fxg.c:2250-2254`) [V]. It must treat NULL as "absent": AmigaMerlin's Glide, or any other Glide, will
not have it [I].

The hook takes no argument and finds the shadow through a process-global pointer, set at install and
cleared at close. It must not pay for `GR_DCL_GC`'s thread-local lookup on every call [I].

**ICD call sites (P3), in order of expected value [I]:**
1. inside `fx_render_triangles_elts_batched` (`drivers/glide/fxtris.c:1239`), before each chunk's
   `grDrawVertexArray`;
2. in `fxRunPipeline` (`fxtris.c:1529`), before and after the TNL pipeline, and between its stages;
3. every 16-32 vertices in the emit loops and the clip loop. The SSE transform and the cliptest are
   assembly, so they get a site between chunks;
4. the driver's state hooks (texture bind, TexEnv, blend, enable). In id Tech 3's stage iterator these
   are spread between the game's own per-stage colour and texture-coordinate work [I].

Fused emission (a) would be the densest site of all (§8).

### 5.2 The policy: a model of the posted-write buffer

The posted buffers (CPU write-combining plus the chipset and bridge) hold `L` bytes and drain at
`BW`. The model keeps one number, `t_drain`: the TSC time when everything posted will have drained.

| quantity | value |
|---|---|
| `L` | **896 B** (14 lines), under the measured ~940 B [V `overlap2/README.md:5-10`] |
| `BW` | **230 B/us** [V `overlap2/README.md:20`, `overlap/README.md:22-23`] |
| `cpb`, TSC cycles a byte | TSC rate / `BW`, about 8.7 at the measured 2004.55 MHz [V `run_overlap2.log:10`]. Measured at open against `QueryPerformanceFrequency`, as the step-0 trace's glue does over 50 ms (`fifostat.c:100`, `:144`, `:259` at `914cb72`) [V] |

**At a site at time `now`:**
- `free = L - max(0, t_drain - now) / cpb`;
- copy `n = min(backlog, free)`, rounded down to whole lines;
- then `t_drain = max(now, t_drain) + n * cpb`.

**Feedback.** Time each copy. If it took much longer than its issue cost, the posted buffers were full
(the chip was busy, or `BW` was overestimated), so set `t_drain = now_after + L * cpb`. The model then
corrects itself instead of stalling on every later slice [I].

**The fast path, a few cycles when there is nothing to do.** Inline in the macro is only
`if (gc->sf.on) tick();`, a load and a branch when the shadow is off. The out-of-line `tick` returns
at once unless both hold:
- the backlog is at least one line;
- `rdtsc` has passed `t_ready`, the moment when the model next frees a line.

That costs about 15-30 cycles including `rdtsc` [I]. RtCW draws 7,391 triangles a frame: 9,693 less
2,302 culled (`perf_1219/rtcw/gs_rtcw16q.jsonl`, its `steady` block) [V]. In TRILIST packets of up
to 5 that is about 1,500 triangle packets, plus the state packets, so about 2,000 checks and
0.02-0.03 ms a frame [I].

### 5.3 The cap: a bounded backlog that forces a drain

When a room check finds `backlog > cap`, the hook copies down to `cap - L`, stalling as needed. That is
direct mode's pacing plus the mirror's costs (§7.1). The cap bounds the backlog and the latency, not
the cost [I].

**P1 as built (2026-12-23, after two reviews of the P1 build; fork `7b4d28e`).** P1 arms with keep 0: its
cap copies the whole backlog, to `fifoPtr`, which Glide moves only at a packet's end. The copy down to
`cap - L` above is P2's trickle, and it can end inside a packet. The reviewed P1 build (`e3c0992`) did
that, so the card held a packet's header while its payload waited in the mirror ("hole counting with
gaps", §10). A forced end, or a lost context, could then leave every chip waiting mid-packet. P2 must
end its trickle on a packet boundary, or prove on `.124` that the gap is safe. The engine harness
checks both cases: the copy pointer on a packet boundary whenever a packet starts, and where each chip
stops at a lost context (`tests/native/harness/h5_shadowfifo.c` checks 5b and 7b; the reviewed build
fails both) [V host]. A `TerminateProcess` during a copy can still stop it inside a packet, as a kill
during a packet write can in direct mode [I].

The cap must satisfy two limits:
- `cap + 2 x largest packet < fifoSize - 32` (§4.5: MakeRoom runs before the cap is enforced);
- for an aliased mirror, `cap + largest packet < 64 KB`. The writer stores a packet only after its
  room check has enforced the cap, so the bytes not yet copied and the packet being written never
  span more than that. The wrap drains first (§3.4).

Start at `cap` = 16 KB; the simulator chooses (§7.4). **The cap is not what keeps a lock window
safe.** It is enforced at the room check, before a packet's stores, so it always leaves the last
packet in the mirror; a cap of 0 would still leave each Glide call's last packet behind. The lock
window is covered by the write-through at the packet end instead (§4.1, §4.2). A larger cap only helps
when enough sites follow a burst to drain it before the next sync point. UE1's texture uploads are the
case where that might happen (§7.2).

### 5.4 What a site can buy, and why Glide-only sites cannot win in a batching engine

A gap of `g` us with no site lets the posted buffer drain, but it cannot refill it, so it hides at
most `min(L, g * BW)`. Direct mode already gets exactly that after every burst. In an engine that
batches its draws, shadow mode with sites only at Glide's own packets gets the same: those sites sit
at the start and inside of each burst, and the gaps between bursts hold no site.

Gain appears only where a site sits **inside** a gap: every site spaced about 4 us or more from the
last adds up to one more `L`, and dense sites add `BW` times the time they cover.

```
direct   CPU  [game tess][ICD xform/clip/emit][Glide draw: stall until 0.93 KB left][game tess]
         bus   .0.93 KB.                       [busy ...........................]  .0.93 KB.
shadow   CPU  [game tess][ICD + sites........][Glide draw into the mirror][game tess]
         bus   .0.93 KB.  [busy, previous batch] [busy, credit-paced]       .0.93 KB.
```

Shadow mode's extra bus time is the ICD's own stretch, which only the hook reaches. Where the sites
fall depends on the engine [I]:
- **id Tech 3:** the game's logic and renderer front end issue no GL calls, so the bus sits idle there
  in both modes after the first 0.93 KB. The step-0 trace will show it as a long run with no session
  at each frame's start. The back end interleaves its tessellation and per-stage colour and
  texture-coordinate work with GL state calls (bind, state, array pointers), so an ICD site at those
  entries adds up to one lead per call.
- **UE1:** the game draws polygon by polygon through g2on3, so Glide's own room checks already fall
  between stretches of the game's per-polygon work. That is why UE1 is the one case where Glide sites
  alone could help (§7.2).

overlap2 puts the requirement in numbers: hiding RtCW's 2.66 ms takes at least 650 slices, and the
6.4 ms of CPU work outside our Glide has room for about 1,500 gaps, "but only if the trickle points
fall evenly through it" (`overlap2/README.md:36-39`) [V].

## 6. Latency and pacing

**The swap.** Every swap ends drained, so when `grBufferSwap` returns, its commands are on the card,
as in direct mode up to the posted lead. Flip timing and the pending count are unchanged.

**Vsync.** The ICD sets `FX_GLIDE_SWAPINTERVAL=0`, `SST_SWAP_EN_WAIT_ON_VIDSYNC=0` and
`FX_GLIDE_SWAPPENDINGCOUNT=2` (`fxapi.c:181-200`) [V]. The UE1 titles' registry sets the pending count
to 1 (`perf_1221/ue1prof/README.md:75`) [V]. None of this changes.

**Within a frame,** commands reach the card up to `backlog / BW` later than in direct mode: at most
16 KB / 230 B/us = 70 us with the default cap [I]. In a CPU-bound title the chip has slack and catches
up. The frame's last commands leave earlier in wall time, because the CPU reaches the swap sooner.

**Drains move stalls, they do not add them.** The bytes left at a sync point would have stalled a
writer earlier in direct mode. The stall at the swap's drain is at most `(cap - L) / BW`, about 66 us.
It is steady from frame to frame, so it is not a source of jitter [I].

**Benchmarks.** Compare RtCW on body fps: its timedemo fps carries up to 4 % from the first demo frame
(`perf_1221/rtmodes/README.md:3-12`, `:81-89`) [V]. TSE's three A runs in the 094i gate spread 2.3 %
(48.6-49.7 fps, `perf_1221/glide094i/README.md:55`) [V], so a TSE gain under about 3 % needs more
pairs. One DLL serves both arms through the per-cell environment (§9.1), so no reboot sits between
them.

**What can go visibly wrong, by cause:**

| cause | symptom |
|---|---|
| a missing drain before an LFB read | TSE's lens flares flicker or pop (its depth reads, `tsestk2/README.md:62-66`); DOOM 3's `_currentRender` effects show stale content |
| a missing drain before LFB writes | UE1 HUD or menu pixels under or over the wrong frame |
| a packet left in the mirror while a lock is held (no write-through, or a lock's own packets not drained before it returns) | the application's LFB stores meet the old `lfbMode`, `fbzMode` or `colBufferAddr`: pixels in the wrong format, buffer or depth state |
| a packet written between a drain and a PCI-config toggle (`_grLfbUnlock`'s `:2164`) | only with `FX_GLIDE_A0_READ_ABORT`: an SLI read setting changed under commands the chips have not run yet |
| a dword copied twice or skipped | garbage triangles, or a stuck chip ending in a WEDGE-BREAK line and a frozen screen |
| the jump before the lap's tail (a missing fence) | the chip runs stale commands at the top: garbage or a hang |
| a copy after a lost context | desktop corruption after alt-tab |
| a swap left in the backlog | the CPU runs further ahead than `swapPendingCount`: input lag |
| the backlog at the swap too large | a late flip and a steady stutter |

## 7. Expected gain per title

### 7.1 The model

The bus has a fixed amount of work a frame, `T_bus`. In direct mode it is busy whenever the CPU is in
Glide's writers, which are bus-limited, and for one lead after each burst. Shadow mode keeps it busy
only where the CPU passes sites. Whatever is left becomes a forced drain, which stalls the CPU exactly
as direct mode does. So, per frame [I]:
- `stall` = the time today's writers wait for the bus: their time less Glide's own packing `P`;
- `covered` = bus time shadow mode overlaps with CPU work:
  - Glide's packing `P` (a site at every packet);
  - in each stretch `i` of other CPU work with sites about every 4 us, at most
    `min(g_i, b_i / BW)`: the stretch's length, or as long as the backlog `b_i` it starts with lasts.
    `b_i` is at most `cap` plus one packet (about 24 KB, ~107 us of bus), and 0 for the frame's first
    stretch, because the swap ended drained;
  - one lead (`L / BW`, about 4 us) after each burst whose following stretch has no site, as today.
    A stretch already counted in the previous item gets no lead on top;
- `forced` = `max(0, T_bus - covered)`, which still stalls;
- `cost` = the mirror's cache misses + the copy's issue time + the site checks.

The gain ≈ `stall - forced - cost`.

**RtCW, in numbers.** The frame is 9.45 ms [V `rtmodes/README.md:93`]:

| part | value a frame | source |
|---|---|---|
| `__grDrawTriangleList` | 2.66 ms | [V `rtmodes:105`] |
| the ICD | 2.04 ms | [V `rtmodes:99`] |
| the game | 4.05 ms (3.54 + 0.51) | [V `rtmodes:97`, `:100`] |
| triangles drawn | 7,391 (9,693 less 2,302 culled), 94.7 B of vertex data each (699,926 B) | [V `perf_1219/rtcw/gs_rtcw16q.jsonl`, `steady`] |
| FIFO bytes | 712,852 under 094g; TRILIST's shared packet headers take out about 23 KB, so 690-713 KB | [V the same file, `fifo_bytes`; I the header saving: 7,209 triangle packets a frame there, about 1,500 with TRILIST] |
| `T_bus` at 230 B/us | 3.0-3.1 ms, taken as 3.04 | [V `overlap2/README.md:20`; I the product] |
| Glide's own packing `P` | 0.53-0.67 ms | [I: 0.085-0.09 us per 112-B triangle (`overlap/README.md:41-44`) [V], counted per triangle (0.63-0.67) or scaled to 95 B (0.53-0.56)] |
| **stall** | 2.0-2.1 ms | [I: 2.66 - `P`] |
| leads already hidden after bursts | about 0.38 ms, ~94 leads | [I: 3.04 - 2.66] |

The cases, with `λ` the leads after bursts that are followed by game work rather than ICD work
(0 to 0.38 ms; the back end's GL calls, §5.4, add up to one lead each there):

| case | `covered` | `forced` | gain before costs | plain mirror, costs 0.3-1.0 ms | aliased mirror, costs 0.13-0.3 ms |
|---|---|---|---|---|---|
| P2: Glide sites only | `P` + 0.38 (today's leads) | = the stall | 0 | **-3 to -10 %** | **-1 to -3 %** |
| P3, the whole ICD covered (an upper bound) | `P` + 2.04 + `λ` | 0-0.47 ms | 1.66-2.04 ms | **+8 to +23 %** | **+17 to +25 %** |
| P3, half the ICD covered | `P` + 1.02 + `λ` | 1.0-1.5 ms | 0.64-1.02 ms | **-4 to +8 %** | **+4 to +10 %** |

Percentages are frame-rate changes, `9.45 / (9.45 - net) - 1` [I]. The leads are counted once: an
earlier draft added all 0.38 ms on top of the whole ICD, and so read +12 to +22 % for that row.

**Why the full-coverage row is an upper bound** [I]:
- a stretch is covered only while its backlog lasts (`b_i / BW` above). On average RtCW's bytes take
  1.5 times the ICD's time on the bus (3.04 ms against 2.04 ms over the same batches), so the average
  stretch has enough backlog, but a batch smaller than the ICD work after it leaves the bus idle in
  that stretch;
- the frame's first ICD stretch has nothing to copy;
- a stretch longer than the cap's ~107 us is covered only for that long;
- the sites must be dense: one site covers one lead.

**The planning range is 0 to +12 %** [I]. Half coverage at mid costs (0.65 ms, plain mirror) gives
about 0 to +4 %; whole coverage at mid costs gives +12 to +17 %, less the per-stretch losses above. The
simulator measures those losses on the trace (§7.4).

`T_bus` is the weakest number. The bytes and the 230 B/us come from different runs; `rtmodes` itself
divides 700 KB by the 2.66 ms and gets 260 MB/s (`rtmodes/README.md:120-122`). A 12 % error in
`T_bus` moves `forced` by about 0.4 ms. So the simulator calibrates on the trace before it predicts
anything (§7.4).

### 7.2 Per title

| title, mode | today | what (b) can hide it under | P2 (Glide sites) | P3 (+ ICD hook) |
|---|---|---|---|---|
| **RtCW** 1024x768x16, body ~106 fps | C setup 28.1 % (2.66 ms) [V `rtmodes:105`]; read as 27.6 % of the frame stalled on stores (`overlap/README.md:81-82`, from `rtstk`) | the ICD's 2.04 ms, and the back end's GL calls | -1 to -3 % aliased, -3 to -10 % plain (§7.1) | **0 to +12 %** (whole ICD covered, an upper bound: +8 to +23 % plain, +17 to +25 % aliased) |
| **TSE** 1024x768x32, 51.6 fps | `__grDrawTriangleList` 7.0 %, `__grDrawVertexList` 1.6 %, MakeRoom 1.3 % of 20.2 ms; `grFinish` 5.2 % (flare depth reads, one lock a row) (`tsestk2/README.md:27`, `:42-43`, `:56-66`) [V] | the ICD's 4.5 ms (22.5 %) | 0 less the costs | **0 to +4 %**: stall about 1-1.5 ms [I]; flare reads force drains; MakeRoom's share is the chip being behind, which (b) cannot help |
| **Quake III** demo four, x16, 154 fps | TRILIST gave +1.1 % against RtCW's +5.7 % (`glide094i/README.md:56-57`) [V], so less stall | ICD | 0 less the costs | **0 to +5 %** |
| Quake III x32, 122 fps | bound by the card (`glide094i/README.md:77-78`) [V] | — | 0 (the CPU has slack) | 0 |
| **UE1** (UT 436 65 fps, Unreal Gold 180, Deus Ex 130; via g2on3) | game-bound. Unreal Gold: glide3x 23.4 %, `__grTexDownload_Default_8_WideS` 5.4 % (+1.0 % `_16_WideS`), `__grSstStatus` + `__grBufferNumPending` 5.4 % (`ue1prof/README.md:36`, `:50-51`); fps (`ue1prof2/README.md:30-36`) [V] | per-polygon Glide entries after a texture upload, if `cap` holds the upload (a plain mirror: §3.5) | **-2 to +3 %** (Unreal Gold), decided by the cost per byte; 0 to -1 % for the others | as P2: the hook adds nothing that g2on3's Glide 3 calls do not already give |
| **DOOM 3** 640x480x32 bump on, 12.1-12.3 fps (`glide094i/README.md:64`) | C setup 11.7 % (9.6 ms); ICD 51 % (`d3stk/README.md:10-11`, `:52`) [V]; CPU-bound (094i +1.7 %) [V] | the ICD's ~42 ms | 0 less the costs | **0 to +8 %**: unknown how much of the 11.7 % is bus stall and how much packing; the trace's session bytes settle it |
| Quake II, CS 1.6 | card- or game-bound (094i: Quake II 0) [V] | — | 0 | 0 |

**Costs [I], per 700 KB frame.** They scale with the bytes a frame:

| cost | estimate |
|---|---|
| the mirror's cache misses | 0.2-0.8 ms; about 0.05 ms aliased |
| copy loads and stores, for the bytes trickled (forced bytes hide them under the bus) | 0.05-0.2 ms (`movq` at the low end) |
| site checks | about 0.03-0.05 ms |

UE1 has one condition of its own: it reaches Glide 3 through g2on3, which loads it from system32 or
from `FX_G2ON3_GLIDE3`, never from the game's folder (`ue1prof2/README.md:12-15`) [V]. Every UE1 cell
must set that variable and check g2on3's own log.

### 7.3 What the numbers depend on

- the trickle-site density inside the ICD;
- the mirror's write cost on `.124`;
- whether a busy chip still accepts 230 B/us across PCI. overlap2 measured an idle chip under a
  register-only spin.

The three are measured in P0 and P1. None of them is known today.

### 7.4 What the step-0 trace must capture, and how the simulator uses it

The step-0 fork (`build/cand-fifostat/build/retro3dfx-glide`, branch `retro3dfx-094l-fifostat`) is
committed as `914cb72` on top of `2b5366c`, not pushed, with its evidence in
`perf_1222/glide094l_fifostat/` (not run on `.124` and not armed, as read on 2026-12-22,
`README.md:3-6`) [V]. It adds `fifostat.c` and `h5fifostat.h` (799 lines) and hooks in `fxcmd.h`,
`fxglide.h`, `fifo.c`, `gsst.c`, `gglide.c`, `glfb.c`, `gpci.c`, `diget.c` and the Makefile. It
records:
- **sessions:** each from the branch of `GR_CHECK_FOR_FENCE` (after any MakeRoom) to the packet's
  size check, with start time, duration, bytes (across wraps) and the source line;
- **MakeRoom** poll loops, with time and iterations;
- **the sync calls** (finish, status, busy, LFB lock/unlock and region read/write, pending, flush,
  swap), timed;
- **per frame:** totals, fences and wraps, and frame marks (window, open, close, partial row);
- the hook's own cost, the TSC rate, the chips and the mode.

That header is the trace's own specification and may still change. It exports no marker the ICD
could call.

**That covers what the simulator needs for P2,** because a session start *is* a P2 trickle site
(§5.1). A session that follows a MakeRoom starts after the wait; the MakeRoom record gives its start.
Required, and present:
1. each session's start, duration and bytes, in order, with frame boundaries;
2. each sync event's start and duration, with its type;
3. MakeRoom polls;
4. the TSC rate and the trace's own cost, which is subtracted.

**Wanted for P3** (by the trace's agent or in a P0b):
1. an optional per-frame count of Glide entries that write nothing (state setters);
2. an optional `grFifoStatMarkExt(id)` export that the ICD calls at its draw entry and stage
   boundaries. `914cb72` has none [V: no such name in `h5fifostat.h` or `fifostat.c`]. Without it,
   the simulator has to place the ICD's sites itself (below).

**The simulator exists for P2.** The step-0 agent's `fifosim.py` (same folder) replays each frame
against the trace's own timeline in two models [V `fifosim.py:12-40`, as read 2026-12-22]:
- **today**, as a self-check: a session's intrinsic cost `a + c x B`, fitted on sessions that cannot
  have stalled, a bus at `R` and a lead `L`. It must reproduce the measured stall within a tolerance,
  or design (b)'s numbers are marked UNVERIFIED;
- **design (b)**, with a site at every session start (P2): each copies `min(slice, pending, L - Q)`;
  every sync event drains everything pending.

**What P0 adds to it** for this design [I, from `fifosim.py:84`, `:357-417`]:
1. **ICD site sets**, the P3 question, in three placements:
   - *marks*: the positions `grFifoStatMarkExt` records (P0b);
   - *sparse*: only where the hook is sure to sit. That is the pipeline's start, between its stages
     and before each `grDrawVertexArray` chunk: three or four sites a gap, each worth at most one
     lead;
   - *spread*: virtual sites every 2, 4 or 8 us over the share of each gap that the profile gives
     the ICD;
2. the cap, with its forced copies at the room check;
3. the lock window's write-through: a drain at every session end while a lock is held. RtCW takes
   no lock in its steady frames (`lfb_locks` 0, `gs_rtcw16q.jsonl`) [V]; TSE locks once a flare row;
4. `grLfbUnlock` as a drain point. Its `DRAINS` list holds the lock and the region reads and writes,
   not the unlock, whose own packets and SLI toggle §4.2 drains;
5. the mirror's cache-miss cost per byte, measured in P0. It has a copy rate and a per-session cost
   only.

The per-stretch bound of §7.1 needs nothing new: a replay copies only what is pending.

**The go/no-go for P1** is the RtCW P3 prediction with the costs measured in P0 (§9.2), reported
under every placement. It is **go** when the marks predict at least +3 %, or, without marks, when
the *sparse* placement does. A *spread*-only +3 % means "record the marks first", because spread
sites are exactly the assumption the gain rests on.

**Fused emission (a)** is one more site set: sites every vertex inside the emit time.

**The trace also checks the simulator later.** A build with both the trace and the shadow records
shadow-mode sessions and drains. So the P2 and P3 cells can compare the measured frame against the
prediction, cell by cell [I].

## 8. How (b) combines with (a) and with G47

**With (a), the fused vertex path.** Its step 4 is "the FIFO interleave (RtCW, at most ~0.7
ms/frame)" (`fused-vertex-path.md:213-216`), and it calls itself a vehicle for exactly this
(`:13`) [V].

The two overlap rather than add:
- **(a)'s interleave** writes packets from inside the emit loop: no copy and no mirror, but only the
  emit stretch is covered, and the ICD must produce packet bytes itself.
- **(b) with the hook** covers every ICD stage and Glide's own non-bus work, and the ICD makes only a
  function call. It pays the copy and the mirror for that.

**Built together:** the fused loop is (b)'s densest site; (a) ships first because it is exact and
cheap; and (b) is worth adding only if P0's simulator shows the non-emit stages matter. The
simulator models both as site sets (§7.4), so it ranks them from the same trace.

**With G47, the vcr-kmd D3D HAL command FIFO.** That is a different driver (`vcrdd.dll`, kernel-mode
display DLL) that plans the transport our Glide already has: `cmdFifo0` filled through the
write-combined LFB view. It also plans the same fences, around the wrap, every 64K dwords and before
read-pointer waits (`G47.md:41-42`, `:265-276`) [V], and its own table of sync points, each of which
drains or disarms the ring first (`:406-412`) [V].

What carries over:
- the fence and jump rules;
- the posted-buffer model and its measured `L` and `BW`. Both drivers use the same PCI-66 link, and
  overlap2 found one and four chips alike [V];
- a shared, Win32-free header for the policy, tested once on the host [I].

What does not:
- **the copy loop:** kernel-mode code cannot use MMX or x87 without saving the FPU state, so G47's
  loop would be integer `mov` [I];
- **the value:** a DP2 batch converts and writes inside one call, so its gaps are the D3D runtime's
  and the game's, where the driver has no site [I]. G47 should land the plain ring first; a shadow is
  a later, separate question there.

The two never run at once: G47 quiesces its ring at the Glide hand-off (`GETLINEARADDR`,
`HWCSETEXCLUSIVE`) and at `DrvAssertMode(FALSE)` (`G47.md:408-410`) [V].

## 9. Phased plan

### 9.1 The switch

`FX_GLIDE_SHADOWFIFO` is read once per process. `hwcGetenv` prefers the process environment to the
registry (`minihwc.c:9571-9584`) [V], so a bench cell's `--env` reaches it the same way
`["--env","FX_GLIDE_SWAPPENDINGCOUNT=2"]` does (`perf_1221/swappend2/cells_main.json`) [V].

| value | behaviour |
|---|---|
| unset, `0` | off: direct mode, the same card stores as 094i |
| `1` | shadow and trickle (the product) |
| `2` | shadow; copies only at sync points and the cap: the largest backlogs, a correctness stress |
| `3` | shadow; a drain at every packet end (the write-through hook of §4.1, always on), so every exported entry returns drained: a bisect mode, closest to direct. The cap does not give this: it is enforced at the room check, before the packet's stores |

**Knobs:**

| knob | default |
|---|---|
| `..._SLICE` | 896 B, rounded to lines |
| `..._CAP` | 16 KB |
| `..._BW` | 230 B/us |
| `..._MMX` | 0 |
| `..._ALIAS` | 0 (P4) |
| `..._LOG` | a file for the counters |

A new `FX_GLIDE_FIFOLEN` in minihwc (P4) changes the card's FIFO too, so it is separate.

**Every cell proves its arm.** One DLL serves all arms, so the md5 cannot tell them apart. At close the
shadow writes one line to `..._LOG`:
- the mode and the knobs;
- bytes copied at sites and bytes forced;
- drains by type;
- the largest backlog;
- refusals (AA, windowed, ...).

The bench checks that the line exists in "on" cells and not in "off" cells.

### 9.2 Phases and their `.124` gates

Gates run at cfg 5 (four chips, no AA) in one clean boot, in ABBA rounds. Every cell's log names the
md5 the game loaded, and UE1 cells also carry `FX_G2ON3_GLIDE3` and g2on3's log (`ue1prof2`).

| phase | what | host | `.124` gate | pass |
|---|---|---|---|---|
| **P0** measure | step-0 trace (`914cb72`); `fifosim.py` extended with the ICD site sets, the cap, the lock window's write-through, the unlock drain and the mirror's cost (§7.4); a `glidelab` microbench: write cost into a 1 MB and a 64 KB ring, plain and aliased, with and without `PREFETCHW`, and the copy loop's issue cost (`mov` vs `movq`); P0b: the ICD's marks | simulator tests | trace cells: RtCW, TSE, Q3 x16, DOOM 3, Unreal Gold; one microbench step; P0b: the same trace cells with the marking ICD | **go** if the simulator, with the measured costs, predicts RtCW P3 ≥ +3 % at the recorded marks, or, without marks, under the *sparse* placement. A *spread*-only ≥ +3 % sends P0b first (§7.4) |
| **P1** correctness | the mirror, drains, wrap, lost context, the lock window's write-through; modes 2 and 3; plain mirror (aliased if P0 says so) | all of §9.3 | off / mode 2 / mode 3 cells. RtCW (5 pairs), TSE (3), Q3 x16 and x32 (3), Quake II x32 (frames), DOOM 3 (2), CS 1.6 (frames), UT 436 / Unreal Gold / Deus Ex (2 each). A new `glidelab` lock cell, independent of whether a game draws inside its lock: lock (write, idle and `GR_LFB_NOIDLE`), draw, write the LFB, unlock, draw again, read back with `grLfbReadRegion`. AA rounds through `v56k_aa_round.py`: the shadow must refuse. One alt-tab cell | identical frames (Quake II `q2diff`/`cmp_tl`; TSE flare stills, DOOM 3 and a UE1 HUD through `vcrctl fbshot --clut`; the lock cell's read-back equal to the off arm's); no WEDGE-BREAK line; no hang; refusal logged under AA; modes 2/3 no slower than off by more than P0's copy cost |
| **P2** trickle at Glide sites | mode 1 | policy tests | RtCW, TSE, Q3 x16; Unreal Gold with a cap large enough for its texture bursts | it proves the machinery and the simulator, not a gain: frames identical; each title's loss within the simulator's predicted cost plus the off arm's spread; the measured split of bytes at sites against forced within 10 points of the prediction. Unreal Gold is the one title where a gain is possible (§7.2) |
| **P3** ICD hook | the export, and ICD call sites under the ICD's own switch | ICD harness: hook absent = no-op | RtCW (5 pairs), TSE (3), Q3 x16 (3), DOOM 3 (2) | RtCW body fps up by at least twice the off arm's spread, in at least 4 of 5 pairs; frames identical; no title below the off arm's spread |
| **P4** cost knobs | aliased mirror, `FX_GLIDE_FIFOLEN`, MMX copy, `PREFETCHW` | as P1 | one knob per A/B | as P3 |
| **P5** lazy wrap | §3.4 | wrap tests | RtCW, DOOM 3 | as P3 |

P2 is expected to lose its cost, so it is a measurement step, not a release. It may run as an extra
arm inside P3's rounds once the simulator has predicted P1's mode-2 cells within 1 point.

### 9.3 Host tests

They follow the pattern of `tests/native/harness/h5_partialrow_32bit.c` with
`tests/python/test_h5_partialrow_32bit.py`:
- extract the TRUE fork code with `git show <commit>:<path>`;
- compile it against a simulated device;
- expect `PASSED: 0 failure(s)`;
- skip loudly without a clone.

**How to build it.** The fork code casts pointers to `FxU32` (for example `gglide.c:2796-2798`).
Either map the simulated card and mirror with `MAP_32BIT`, so the casts round-trip in a 64-bit build,
or build 32-bit freestanding as `tests/native/harness/h5_lfb_dstline.c` does. The host has no 32-bit
libc. `P6FENCE`'s `xchg` assembles in both [I].

| test | what it runs | asserts | mutations it must catch |
|---|---|---|---|
| `harness/h5_shadowfifo.c` + `test_h5_shadowfifo.py` | the true `_grCommandTransportMakeRoom`, `_grHwFifoPtr(Slave)` and the packet macros, plus the new `h5shadow.h`. A simulated chip consumes dwords in order only once written (hole counting), follows the jump (payload values never equal the jump header), counts fences, and serves `readPtrL`/`depth`/status. Random packet streams (4 B-8 KB) over many laps, random sync events, lost-context toggles, modes 0-3, several cap and slice values | (1) the chip's consumed stream equals direct mode's; (2) backlog 0 at every simulated uncached read, PCI-config access and direct write; (3) backlog 0 at every simulated application LFB store, which the harness makes between Glide calls while a lock is held, and at the return of every exported entry while a lock is held or in mode 3; (4) every card dword written once per lap; (5) a card fence within every 0x10000 dwords and on both sides of every jump; (6) backlog ≤ cap + one packet when MakeRoom runs, and ≤ cap when the packet's stores begin; (7) backlog 0 when a swap returns; (8) no card store after a lost context; (9) mode 0's card stores identical to the unmodified 094i code | drain before the lock removed; the drain before `_grLfbLock`'s `:1879` removed (a `GR_LFB_NOIDLE` lock returns with its own packets in the mirror); the drain after `_grLfbUnlock`'s `:2150` removed (its packets are in the mirror at the `:2164` toggle); the write-through removed from the packet-end hook; `GR_CHECK_SIZE()` removed from `GR_END()`, as the FIFOSTAT build does (`grAADrawTriangle`'s last packet stays behind); swap-end drain removed (the pending heuristic retires a swap wrongly); a copy one dword past `fifoPtr`; a skipped line; the wrap's fences removed; the discard removed; the cap check removed |
| `native/test_h5_shadow_policy.c` | the Win32-free policy (`h5shadow.h`) | whole lines only; never more than `L` outstanding by the model; feedback after a slow copy; cap; fast path | each rule broken in turn |
| `python/test_h5_shadow_coverage.py` | source invariant over the fork's `glide3/src` and `minihwc` | every uncached read or direct write (`GR_GET`, `GR_CAGP_GET`, `GET(gc->...)`, `GR_SET_DIRECT`, `GR_SET_IO`, `hwcSLIRead*`, `hwcGamma*`) has a drain before it in its function **with no FIFO writer between the two**: no packet macro (§2.5's table) and no call to a function that writes the FIFO. Otherwise it is on an allow-list with a reason (retrace, AA paths, `#if 0` blocks such as `gtex.c:3416`). A drain at a function's entry does not count for an access after the function's own packets | a new direct access added without a drain; a packet added between a drain and its access (`_grLfbUnlock` as it is today must fail it) |
| `python/test_h5_shadow_artifact.py` | the built DLL | imports unchanged but for `VirtualAlloc`/`VirtualFree` (and the mapping calls if aliased); no SSE2 opcode; the extension's name present | an SSE2 instruction; a new import |
| `python/test_fifosim.py` (the step-0 agent's, already testing the trace reader, the self-check and P2's model) | the simulator, extended in P0 | added: a burst plus a gap hides `min(L, g * BW)`; an ICD stretch is covered only while its backlog lasts, and not at all after the swap; with zero costs, cap pacing equals direct mode; a lock window drains at every session end; `grLfbUnlock` drains; the three placements of §7.4 | each rule broken in turn |
| `python/test_h5_shadowfifo_design.py` (exists, with this document) | `2b5366c`'s source through `git show`; its 28 C files preprocessed by `i686-w64-mingw32-gcc -E` with the release defines; this document | the facts this design rests on: MakeRoom runs before the fence branch in the room check (§4.5); the release `GR_CHECK_SIZE()` is empty and `GR_END()`/`GR_RETURN()` carry it; the inventory of §2.5, macro by macro; every packet publish reaches a `GR_CHECK_SIZE()` before a `return`, a `goto` or the next room check, and exactly two only through `GR_END()`/`GR_RETURN()`; `_grLfbLock`/`_grLfbUnlock` zero the lock count around their own packets, a `GR_LFB_NOIDLE` lock has no drain after them, and `:2164` follows packets with no drain; nothing else writes the count but the exported functions' forced-32-bit hack, which hands out a `malloc`'d copy and writes no packet; the OSD reads the count; every built `DA_END` is followed by `GR_CHECK_SIZE()` and the `xtexdl_def.c` pads are Mac-only; the RtCW arithmetic of §7.1 from the evidence files, and the document's statements of all this | a new publish path, or a new store through `fifoPtr`; a packet with no packet end after it (an early `return` or `goto`); a publish before its function's room check; the fence branch moved before MakeRoom; `GR_CHECK_SIZE()` taken out of `GR_END()`; a drain added before `:2164` or before the lock's idle block upstream (the design's premise changed); the hack handing out the LFB or writing a packet; the leads double-counted; the document's old claims put back. 52 mutations, all caught (2026-12-22) |

Each test is mutation-checked before it counts, and `bash tests/run_all.sh` stays green.

## 10. Risks, and what only hardware can answer

| risk | why it matters | answered by |
|---|---|---|
| **`L` and `BW` under load** | overlap2 measured an idle chip under a register-only spin. A chip that is drawing may accept PCI writes more slowly | the feedback rule (§5.2) limits the harm; P0's calibration on real titles measures it |
| **K7 write-combining details** | whether full lines leave at once; how many buffers; whether a locked op waits for the bus. Behind "no fence per slice" and moving the writer-side fence into the copy-out | P0 microbench; P1 frame checks |
| **the mirror's cache cost** | could eat the whole gain (§3.5) | P0 microbench |
| **site density in the ICD** | the gain is the `covered` bus time of §7.1, and the spread placement assumes it | the ICD's marks (P0b), or the sparse placement as the floor (§7.4); then P3 |
| **the lock window's write-through** | every packet written while a lock is held is copied and fenced at once: direct mode's pacing plus a fence a packet. A title that draws much inside a lock pays it | the P1 lock cell and the UE1 cells; the shadow's log counts the drains by type |
| **hole counting with gaps** | a packet's header can now arrive tens of us before its payload. The chip should wait; no timeout is known | P1 cells, plus the WEDGE-BREAK log |
| **slave chips** | the copy-out's stores reach four chips through the bridge as today's do | overlap2's equal one- and four-chip readings support it [V]; P1 frames |
| **a shorter FIFO** | less run-ahead in GPU-heavy scenes | P4 A/B |
| **alt-tab** | lost-context discard, then reopening | one P1 cell (an exclusive Glide context and synthetic keys: see CLAUDE.md's `UIKEY` limits) |
| **AmigaMerlin and other Glides** | `grGetProcAddress` should return NULL for an unknown name [I] | an ICD host test with a fake table; one cell on the retail Glide |
| **`P6FENCE` has no `"memory"` clobber** (`fxglide.h:2177`) | the new code must not rely on it; the old code already does | code review; the harness checks the store order |
| **visual faults** (§6 table) | | P1 frame comparisons |
| **noise** | RtCW's first demo frame, CS 1.6's drift with run order | body fps; adjacent pairs only |

**P1 as built (2026-12-23).** "Hole counting with gaps" cannot arise in P1: every copy ends at a
packet's end (§5.3); it stays P2's risk. The glue (`shadowfifo.c`: the section, the views, the alias
proof, the log) ran against XP SP3's own kernel32 in the XP build VM and under Wine, 47 of 47 cases
(`vcr-kmd/evidence/perf_1223/glide094m_shadow/checks/glue_xpvm.txt`, `glue_wine.txt`). That harness
found two faults in the reviewed build, both fixed in `7b4d28e`: the aliased section's handle kept in
one global, and four knobs read through `hwcGetenv`'s one static registry buffer. The P1 gate has no
lock cell and no alt-tab cell; both stay host-only (`glide094m_shadow/README.md`, "After the review").

**What only `.124` can answer:**
- the posted-buffer behaviour while the chip renders;
- the mirror's write cost;
- whether the chip tolerates trickled packets;
- whether any of this beats the noise.

The host can prove that the card sees the same command stream in the same order relative to every
read, and can predict the gain from the trace. It cannot measure the gain.
