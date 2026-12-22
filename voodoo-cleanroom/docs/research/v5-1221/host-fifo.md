# Can the V5 6000 fetch its command FIFO from host memory? No. (2026-12-21)

Clean-room lane. A read-only research pass: no fleet box, VM or share was touched, nothing was
built. Question: on `.124` (Athlon XP 2400+, Voodoo 5 6000 = four VSA-100s behind a HiNT HB1
PCI-to-PCI bridge, PCI-66), RtCW spends 27.6 % of its frame in our Glide's
`__grDrawTriangleList`, mostly the CPU stalled on its write-combined stores into the frame-buffer
command FIFO (`vcr-kmd/evidence/perf_1221/rtstk/README.md`; the link runs about 230 MB/s,
`perf_1220/tris/README.md`). Could the chip pull its commands from cached system RAM instead
(bus mastering), so the transfer overlaps the game's own work?

**Verdict: no.** In PCI mode a VSA-100 is a write-only target. It cannot start a bus transfer, and
its only way to read host memory is the AGP sideband path: that is how an "AGP FIFO" and the
AGP-to-frame-buffer move work. On `.124` that path is strapped off on all four chips, and the
bridge in front of them forwards no AGP signals. No 3dfx or open driver ever ran a host-memory
FIFO on a PCI Voodoo. The levers left are sending fewer bytes and overlapping the stores with CPU
work in small slices (section 5).

Sources, by prefix: `GL` = our h5 Glide (`voodoo-cleanroom/build/retro3dfx-glide-094i/glide3x/h5`),
`KMD` = `voodoo-cleanroom/vcr-kmd`, `H5` = 3dfx's vintage driver tree under `retro-3dfx/3dfx Driver
Code/H5` (proprietary: read for guidance, paraphrased only), `SPEC` = `H5/DOCS/avenger_spec.doc`
(Napalm spec rev 1.13), `DATABOOK` = `H5/DOCS/DATABOOK.PDF` (rev 1.12).

## 1. No bus mastering in PCI mode

- **No REQ# pin.** The pin list has no PCI REQ# and no AGP PIPE#. FRAME#, IRDY# and C/BE# are inputs
  only (DATABOOK table 3.4, pp. 18-19). A PCI device without REQ# cannot ask for the bus.
- **The spec says so.** Command-register bit 2 (Master Enable) is read-only. Min_Gnt and Max_Lat are
  hardwired to 0 because the part does not bus-master (SPEC §16.3, §16.20-16.21). SPEC §3.1: a
  PCI-configured Napalm only receives CPU writes. Only an AGP-configured one can use commands in AGP
  system memory.
- **The host-read hardware is AGP sideband only.** Requests go out on SBA[7:0]/SB_STB, and data comes
  back under GNT# and ST[2:0]. On a PCI card, or an SLI slave, those pins are pull resistors only
  (DATABOOK §3.4.1-3.4.2, pp. 38-40). A PCI-to-PCI bridge does not pass SBA or ST.
- **`.124`'s own configuration capture agrees** (`KMD/golden/sli_amigamerlin-3.1-r11_cfg5_192.168.1.124.json`):
  - miscInit1 reads 0x26008001, 0x26008101, 0x36008101 and 0x36008101: bit 27 (AGP enabled) is 0
    on all four chips, and bit 26 (PCI 66) is 1 (bit map `GL/incsrc/h3defs.h:1554-1559`);
  - every chip's capability pointer is 0x60 (power management only). SPEC §16.21 gives 0x54, the AGP
    capability, only when AGP is strapped on;
  - the command words read 0x0003/0x0002, master bit 0;
  - the bridge (3388:0021, a type-1 header) lists power management, hot-swap and VPD, and no AGP.
- **vcr-kmd never sets Master Enable** (`KMD/miniport/vcrmp_sli.c:233-240, 349-352`) and allocates no
  common buffer. The bit is read-only anyway.

## 2. What an AGP board would have needed (not this one)

- Our Glide builds an AGP FIFO only with `FX_GLIDE_BUMP` set (`GL/glide3/src/gpci.c:2001`,
  `gsst.c:2487-2503`), and only if the display driver answers `HWCEXT_GETAGPINFO` with the
  aperture's linear and physical address and size (`GL/minihwc/minihwc.c:6905-7008`). vcr-kmd
  answers neither GETAGPINFO nor FIFOINFO (`KMD/display/vcrdd_escape.c:90-277`), so
  `FX_GLIDE_BUMP=1` falls back to the frame-buffer FIFO.
- The register setup:
  - base is the physical address >> 12, and readPtrL/H is the full address;
  - aMin and aMax are base - 4;
  - baseSize has the enable bit, hole counting off and the AGP bit (bits 8, 10 and 9,
    `GL/incsrc/h3gdefs.h:174-176`);
  - bumping is software-only, since an AGP FIFO has no hardware hole counting (SPEC §13.1.1);
  - the wrap uses two-word AGP jump packets.
- The memory is GART aperture pages from `VideoPortGetAgpServices`, not plain contiguous RAM.
- `HWCEXT_FIFO_HOST` is not a chip fetch either: the display driver copies that host buffer and runs
  it synchronously (`minihwc.c:3478, 3670, 3983`).

## 3. SLI

- The slaves never fetch commands. They snoop the master's PCI writes into their own frame buffers
  (`KMD/miniport/vcrmp_sli.c:911-940`). Each chip keeps its own read pointer, and Glide takes the
  minimum over all four (`GL/glide3/src/fifo.c:1263-1350`).
- An AGP fetch would feed one chip only: AGP read data goes point to point (inferred). 3dfx's own
  Win9x driver refuses the AGP FIFO whenever several chips run SLI or AA
  (`H5/Win9x/DX/DD32/DDFLIP.C:1263-1268`).

## 4. Has any driver ever used one?

- **3dfx Windows 2000/XP: not even compiled.** The build sets AFIFO=0 (the miniport and display
  `SOURCES` files). It would also need an AGP capability in config space and a registry opt-in.
- **3dfx Win9x: compiled, enabled for one board.** It is on only for a primary AGP card with GART
  whose subsystem id is 0x0004121a, the single-chip Voodoo 4 4500 AGP. `.124`'s ids fail that test.
  A build note forces AGP to 1x for it. No performance figure was found.
- **The open drivers never did.**
  - Linux `tdfxfb` uses no CMDFIFO: it polls the 32-entry register FIFO.
  - `xf86-video-tdfx` keeps the FIFO in the frame buffer and never sets the AGP bit.
  - The DRM tdfx driver had no DMA and no AGP.
  - Linux Glide's `hwcInitAGPFifo` just calls `hwcInitFifo` (`GL/minihwc/linhwc.c:705-708`).
- **The emulators do not answer the hardware question.** 86Box reads an AGP FIFO straight from guest
  memory with no bus model. MAME ignores bit 9. Both model only the Banshee and Voodoo3.

## 5. What is left

- **Do NOT set cmdBaseSize0 bit 9, or rewrite miscInit1 bit 27, on `.124`.** Bit 27 only reflects the
  strap, and rewriting it changes what the chip reports in config space (SPEC §17.6). With bit 9 set,
  the command processor would send sideband requests that nobody answers, or latch bus noise as
  commands (GNT# is held asserted by its pull-down). Most likely the result is CMD0 busy forever and
  a wedged engine that needs someone at the box (inferred).
- **The link is the limit.** 230 MB/s is about 86 % of 66 MHz x 32 bits. AGP Fast Writes would widen
  it, but need AGP end to end.
- **Fewer bytes is the main lever.** Strips of 2 already carry 1.5x the triangles at the same 230 MB/s
  (`perf_1220/tris/README.md`). Exact strips (ICD 0.1.105 XSTRIPS) are in the `.124` queue.
- **Overlap only works in small slices.** The Athlon XP has four 64-byte write-combining buffers in
  its bus unit, only one combining at a time, plus a 32-entry store queue (AMD 22007J, appendix B
  pp. 214/217, appendix C table 9 p. 234). So the CPU gets only about 0.25-0.5 KB (1-2 us) ahead of
  the bus, plus whatever the northbridge and bridge post (inferred). Game code between draw calls
  cannot hide the transfer; only work interleaved at that grain can. Two ways to get it:
  - **(a) Fused emission:** write each vertex straight into the FIFO between its stores, instead of
    building an array and copying it in one burst. In RtCW the ICD work that could hide there is the
    emit (3.8 %) plus transform and clip test (3.7 %), about 0.73 ms a frame. That bounds the gain
    near 0.7 ms (9.74 to about 9.0 ms, 102 to 110 fps); expect about half.
  - **(b) A software "bus master":** build packets in cached RAM, and from every GL or Glide entry
    trickle at most 256-512 bytes into the FIFO. Drain fully at sync points: swap, grFinish and LFB
    access. (Corrected 2026-12-22: a texture download is not one. In our Glide it travels as
    packet-5 FIFO packets, `gtexdl.c`/`xtexdl_def.c`, so it needs no drain; the full list is
    `../v5-1222/shadow-fifo.md` sections 4 and 4.3.) This could also hide the transfer under the game's own 3.6 ms. The
    gain is bounded by the store-stall share (up to 2.7 ms), minus one more read of about 0.6 MB a
    frame. It is more invasive and adds latency.
- **Keep uncached reads out of the hot path.** Each one closes the open write-combining line, and the
  SLI read-pointer check is four reads through the bridge. MakeRoom is only 0.2 % of RtCW's frame
  today.
- **The measurement to make first:** a glidelab mode on the existing frame-buffer FIFO. Write N
  bytes of harmless packets, then spin M us of ALU work, sweeping N from 64 B to 4 KB and M from 0
  to 5 us. Where the stalls stop gives the CPU's real lead on `.124`, and so the size of the overlap
  prize, before (a) or (b) is built. It needs no new hardware path.

The 094j COPYPLAN gate (`perf_1221/glide094j_copyplan/`) is that A/B for the function's own
instructions. It cut the per-float list walk out of `__grDrawTriangleList` and moved RtCW by
+0.8 % (not significant). So the function is store-bound, and only fewer bytes or overlap will help.
