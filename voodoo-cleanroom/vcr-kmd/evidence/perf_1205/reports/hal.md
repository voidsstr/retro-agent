# Our Direct3D HAL, end to end: transport, buffers, and every single-chip assumption

## 0. What this means for all-chip D3D

1. **D3D draws on chip 0 alone:** every 3D write is an uncached PIO store into chip 0's 31-entry PCI FIFO with no CMDFIFO (`display/vcrdd_3d.c:24-27`, `miniport/vcrmp.c:733-760`), targets and Z are linear in chip 0's memory, the G03 baseline forces 1 px/clk (`include/vcr_3dseq.h:268`), and every mode set and display reset turns SLI and snooping off (`miniport/vcrmp_hw.c:861`, `miniport/vcrmp.c:706`).
2. **Fill-bound titles lose first to the linear buffers, not to the chip count:** SS2 (21.8 fps) and Jedi Knight (22.1 fps) at 1024x768x16 are fill on one chip (`evidence/lan_20261205/NOTES.md:149,191`); SS2's frame is 1.7 ms + 59 ns per pixel (`evidence/ss2_1204/INDEX.md:53-54`), and the HAL fills texture + Z at 0.236 px/clk where tiled Glide gets 0.851 on the same chip at the same 1 px/clk, a 3.6x gap (`INDEX.md:128`).
3. **Four chips multiply fill about 3.4x** (Glide on our kernel: 330.2 to 1124.6 Mpix/s, `evidence/d3dplan_1112/designs/G51.md:25`); tiling (about 3x on SS2's fill share, `INDEX.md:139-141`, inferred) and SLI together could cut SS2's pixel time by up to about 10x (inferred), after which its 5-9 ms of transport is the largest cost (§9.5).
4. **Transport-bound titles gain nothing from SLI on today's transport:** UT2003 spends 116.7 of 123 ms in DrawPrimitive (`docs/d3d-plan.md:105-106`); each triangle is 27/36/45 uncached writes plus at least 3 status reads, with no vertex reuse for strips, fans or indexed primitives (`display/vcrdd_3d.c:183-239`, `display/vcrdd_d3d.c:1770-1847`), and the 31-entry FIFO keeps the CPU only 2-3 vertices ahead, so frame time is CPU + GPU, not the larger of the two.
5. **Drains and re-sends:** every Flip, Lock and TEXBLT fully drains the engine (`display/vcrdd_ddraw.c:334,658`; `display/vcrdd_d3d.c:1671,1690`), the first triangle of every DP2 call re-sends the target and all state (`vcrdd_d3d.c:1994,1480-1506`), and every texture bind, redundant or not, marks all state dirty and fires a DEBUG log IOCTL (`vcrdd_d3d.c:1545-1549,1758-1762`).
6. **E1 picks the transport:** the SPEC says memBase0 memory writes are not snooped, yet our Glide (`h5/minihwc/minihwc.c:2852-2891`) and the vendor's D3D (`DDFXNT.C:3161`) start the slaves' CMDFIFOs through the master's window only; a read-only `vcrctl fifo` in a Glide cfg-5 session settles it, and a CMDFIFO in snooped memBase1 works either way and restores CPU/GPU overlap (§10).
7. **SLI must change 24 single-chip assumptions (§7)**, chiefly baseline writes 1-2 and `combineMode`, the FIFO guard (it blocks on SLI and would treat a D3D CMDFIFO as Glide's), chip-0-only Room and Sync, chip-0 `vidDesktopStartAddr` flips, Lock and TEXBLT through chip 0's linear view, 2D-engine Blt, FASTFILL clears, and SLI being requestable only by Glide.
8. **Memory:** 64 MB per chip; D3D's one linear DirectDraw heap is `0-0x3cff000` (62,460 KB) in chip 0 with the desktop above it at `0x3d00000` (`evidence/lan_20261205/d3dsafe/ring_boot.tsv:15,117`); the slaves' memory is unused, SLI needs identical buffer offsets on every chip, textures stay replicated, and G51's 27 MB heap and 32 MB TileCompare example are stale (`G51.md:227,295`).
9. **Logging costs a kernel round trip even at LogLevel 2:** `VcrDd` always formats and sends an IOCTL and the miniport filters afterwards (`display/vcrdd_log.c:20-39`, `miniport/vcrmp_log.c:326-327`), so every texture bind, target change (about once a frame), TEXBLT, Flip, Lock and Blt pays one.
10. **Order of work:** counters (G46); a DLL level gate, no per-DP2 re-send, no dirtying on a redundant bind, packed colour and strip/fan setup; tiled targets on one chip with an A/B against the 3.6x; a CMDFIFO with all-chip room checks; 4-chip SLI (per-chip `sliCtrl`, overlay flips, tiled-aperture Lock, replicated textures, guard ownership); 2PPC last (+5% texture + Z, `INDEX.md:136-137`).

### Scope and method

**Lane:** the clean-room `voodoo-cleanroom/vcr-kmd` kernel pair (display DLL `vcrdd.dll` and miniport `vcrmp.sys`). This is not the vintage H5 stack.

**Source:** worktree `v56k-bench` at HEAD `951e98e8`. That is the code installed on `.124` as vcrmp `a89cd341` and vcrdd `e8fb8d88` (`evidence/lan_20261205/NOTES.md:170-172`).

**Method:**
- The code was read only. Nothing was built or deployed, and no box was contacted.
- Paths are relative to `voodoo-cleanroom/vcr-kmd/` unless they are absolute.
- `h5/...` means our Glide fork, `/home/voidsstr/development/retro-agent/.claude/worktrees/v56k-bench/voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/...`.
- **measured** means the figure comes from a ring or log in `evidence/`. **inferred** means it is arithmetic or a reading of the code, and nothing was run.

---

## 1. Context: what is measured today

| title (D3D, our HAL, `.124`) | result | bound by | source |
|---|---|---|---|
| System Shock 2, 1024x768x16 | 21.81 fps | GPU fill on chip 0 | `evidence/lan_20261205/NOTES.md:149-151` |
| System Shock 2, clock A/B at 1280x1024x16 | 12.71 vs 11.33 fps for a 0.898 clock ratio | the GPU clock | `evidence/ss2_1204/INDEX.md:34-41` |
| Jedi Knight, 1024x768x16, bilinear | 22.1 fps, about 280-295 triangles a frame | fill on one chip | `NOTES.md:165-166,191-192`; 723,887 triangles / 2452 flips (`evidence/lan_20261205/d3dsafe/jk/ring_jk_bilinear.tsv:796,857`) |
| UT2003 flyby, 640x480x16 | 9.41 fps average, 2.07 minimum | the transport (116.7 of 123 ms in DrawPrimitive) | `docs/d3d-plan.md:105-106` |

`.124` runs with these Diag values:
- `D3DSafe` = 3 (`NOTES.md:174`, `ring_boot.tsv:111`);
- `D3D32` on and `D3DBigTex` = 7 (`ring_boot.tsv:109-110`);
- `Reset3D` off (`ring_boot.tsv:109`);
- `LogLevel` = 2 (`NOTES.md:175-176`).

---

## 2. The path to the chip

### 2.1 What the display DLL can address

| view | how it is mapped | chip | caching | evidence |
|---|---|---|---|---|
| registers (`pd->pjRegs`) | `IOCTL_VIDEO_QUERY_PUBLIC_ACCESS_RANGES` → `VideoPortMapMemory(chip[0].mmio_phys, VCR_DD_MAP_LEN)` | **chip 0** | uncached | `miniport/vcrmp.c:733-760` (the comment at `:734-738` reads "chip 0's register window ... Glide has IOCTL_VCR_MAP_GLIDE"); `VCR_DD_MAP_LEN` = 0xa00000 (`miniport/vcrmp.h:109-110`); stored at `display/vcrdd_2d.c:811-818`; `display/vcrdd.h:60`; ring: `d0000000`, length `a00000` (`ring_boot.tsv:112`) |
| video memory (`pvRamBase`, `cjVram`) | `IOCTL_VIDEO_MAP_VIDEO_MEMORY` → `chip[0].lfb_phys`, length `fb_per_chip`, P6CACHE | **chip 0**, linear half of memBase1 | write-combined | `miniport/vcrmp.c:709-726`; `display/vcrdd.c:500-502`; ring: `c0000000`, length `04000000` (`ring_boot.tsv:108`) |
| an application's DirectDraw view (Lock) | `IOCTL_VCR_DD_SHARE` → `chip[0].lfb_phys + ViewOffset`, USER_MODE plus P6CACHE | **chip 0** | write-combined | `miniport/vcrmp_dd.c:24-52` (`:28-29`, `:36`, `:38`); `display/vcrdd_ddraw.c:124-145` (ViewOffset 0, ViewSize `cjVram`, `:133-135`) |
| slave registers | Glide only: `IOCTL_VCR_MAP_GLIDE` and the `GET_SLAVE_REGS` escape | slaves | n/a | `miniport/vcrmp_map.c:147-178` (slave pieces `:167-174`); `display/vcrdd_escape.c:116-126` |

These offsets apply inside `pjRegs`, all on chip 0:

| offset | what | where it is used |
|---|---|---|
| `+0` | status: free count in bits 4:0, busy in bit 9 | `display/vcrdd_2d.c:69-82` |
| `+0x100070` | the 2D engine's command | `display/vcrdd_3d.c:258,262` |
| `+0x200000` | the 3D registers (`V3D_BASE`) | `display/vcrdd_3d.c:24-27`; `include/vcr_3dregs.h:16-23` |
| `+0x600000` | the texture port | `display/vcrdd_3d.c:266` |

The 3D "chip field" (address bits 13:10) selects a unit inside one chip, never a different chip (`include/vcr_3dregs.h:9-11,16-23`):
- 0 broadcasts to the FBI and both TMUs;
- `0x800` is TMU0;
- `0x1000` is TMU1;
- `0x1800` is both TMUs.

**So the only way a D3D write can reach chips 1-3 is snooping.** Snooping is off whenever D3D draws. The SLI owner is Glide, and every mode set calls `VcrSliOff` (`miniport/vcrmp_hw.c:859-861`).

### 2.2 DrawPrimitives2

`D3d_DrawPrimitives2` (`display/vcrdd_d3d.c:1980-2031`) runs these steps on every call:

1. `c->dp2s++` (`:1993`).
2. `memset(&w, 0, sizeof w)` (`:1994`). This resets `w.prepared` and `w.based` on every call; the consequences are below.
3. `fvf_layout` (`:1996`). Vertices come from the application's memory (`USERMEMVERTICES`) or from the vertex buffer's `fpVidMem` (`:1997-2005`). The CPU reads every vertex.
4. `target_of` (`:2011`, body `:1057-1098`). It re-reads `fpVidMem` and `lPitch` of the render target and Z surfaces, because "a flip swaps the video memory of the flip chain's surfaces" (`:2007-2008`). A DEBUG log fires when the target offset moved (`:2012-2014`), which happens about once a frame on a flipping chain.
5. `drawable` = `g2d_ok && !exclusive_pid && fmt && (rt_pitch & 0xf) == 0` (`:2018-2019`). D3D therefore depends on the 2D engine being up.
6. `fifo_blocked` (`:2020`, body `:1372-1397`) → `VcrDdFifoGuard` (`display/vcrdd_2d.c:617-684`). With `D3DSafe` bit 0 it reads chip 0's `cmdFifo0` and `cmdFifo1` baseSize (`vcrdd_2d.c:625-626`), two uncached reads. Without the bit it reads nothing (`:622-623`).
7. `EngSaveFloatingPointState` (`:2021`) and `VcrDd3dDrawInit` (`:2022`; `display/vcrdd_3d.c:295-307` sets the xy bias to +0.5 and the s/t scale to 256).
8. `walk` (`:2027`, opcode loop `:1730-1978`).
9. `EngRestoreFloatingPointState` (`:2028`).

**Per triangle:** `tri()` (`vcrdd_d3d.c:1512-1519`) → `prepare()` (`:1461-1510`) → `VcrDd3dTriangle` (`display/vcrdd_3d.c:225-239`) → `vertex()` three times (`vcrdd_3d.c:183-223`).

**`prepare()`** runs before every triangle:
- **`baseline`** (`:1466` → `:1438-1459`) runs once per DP2 call (`w->based`, `:1442-1444`).
  - With `D3DSafe` bit 1 it is 22 writes, sent in `VcrDdRoom(<=8)` chunks, so 3 status reads (`vcrdd_3d.c:325-338`).
  - A context's first baseline also runs `VcrDd3dResidue`: a full `VcrDd2dSync` plus 6 register reads (`vcrdd_3d.c:345-359`, call at `vcrdd_d3d.c:1445-1453`).
- **The engine-reset check** (`:1468-1471`).
- **The texture-write check** (`:1472-1479`) compares the global `g_tex_writes` on every triangle. On a change it runs `flush_written` on both stages and clears `prepared`, which forces a full re-send.
- **The early return** (`:1480-1481`): `if (w->prepared && !c->dirty) return TRUE;`.
- **Otherwise** it runs `compute_regs` (`:1482`, body `:931-1039`, which clears `dirty` at `:1038`), picks the texture coordinate set (`:1483-1502`), then calls `VcrDd3dTarget` and `VcrDd3dState` (`:1506`).

**The per-DP2 re-send.** `w` is zeroed on every call (`:1994`), so `w->prepared` starts at 0. The first triangle of every DP2 call therefore sends:
- the target: 7 writes at 16 bpp, 9 at 32 bpp (`include/vcr_3dseq.h:58-80`; `display/vcrdd_3d.c:45-70`);
- the full state: 8-16 writes, plus 32 for a changed fog table (`display/vcrdd_3d.c:74-129`).

This is the d3d-plan's G53 (`docs/d3d-plan.md:233`).

**What marks the state dirty:**
- a render state that changed (`set_rs`, `vcrdd_d3d.c:1547-1549`);
- `D3DRENDERSTATE_TEXTUREHANDLE`, always, changed or not (`:1545-1549`);
- `D3DTSS_TEXTUREMAP`, always, changed or not, plus a DEBUG log (`:1758-1762`);
- any other texture stage state that changed (`:1763-1765`);
- a DX5 legacy texture state mapped onto stage 0 (`:1551-1562`);
- SETRENDERTARGET (`:1899-1900`);
- every clear (`:1577-1578`).

### 2.3 Clear2 and the DP2 CLEAR operation

**`D3d_Clear2`** (`vcrdd_d3d.c:2033-2064`):
1. `target_of` (`:2044`).
2. The same `drawable` and `fifo_blocked` checks as DP2 (`:2047-2049`).
3. FPU save (`:2050`).
4. `clear_rects(..., &r, 1)` **once per rectangle** (`:2051-2060`). Each call sends the target again.

The DP2 `CLEAR` operation goes through `clear_rects` from the walk (`:1913-1918`).

**`clear_rects`** (`:1565-1579`) runs `baseline`, `VcrDd3dTarget` and `VcrDd3dClear` (`:1573-1575`), then sets `dirty = 1` and `prepared = 0` (`:1577-1578`). The next triangle re-sends everything.

**`VcrDd3dClear`** (`display/vcrdd_3d.c:136-179`) uses **FASTFILL**:
1. `Room(3)`, then `fbzMode`, `c1` and `zaColor` (`:156-160`).
2. Per rectangle: `Room(3)`, then `clipLeftRight`, `clipBottomTop` and `fastfillCMD` (`:161-172`).
3. `Room(2)` and the clip restore (`:173-176`).

### 2.4 SETRENDERTARGET (a DP2 operation)

The walk handles it at `vcrdd_d3d.c:1883-1912`:
1. A WARN when a surface is missing (`:1889-1890`).
2. `target_of` (`:1895`).
3. `dirty = 1` and `prepared = 0` (`:1899-1900`).
4. `drawable` and `fifo_blocked` again (`:1906-1908`).

Nothing is written to the chip until the next triangle or clear.

### 2.5 Flip

`Dd_Flip` (`display/vcrdd_ddraw.c:315-361`):
1. Unless the flip is `DDFLIP_NOVSYNC`, it answers `DDERR_WASSTILLDRAWING` while the previous flip has not reached the screen (`:330-333`; `flip_done`, `:246-255`).
2. **`VcrDd2dSync(pd)`**, a full drain (`:334`).
3. `flip_to(pd, off)` (`:335`; `:214-219`) sends `IOCTL_VCR_DDFLIP`. The miniport then writes **chip 0's** `vidDesktopStartAddr`: `VcrWr(x, 0, VCR_R_VIDDESKTOPSTARTADDR, f.offset)` (`miniport/vcrmp_dd.c:76`, handler `:65-80`). The mode set writes the same register on chip 0 (`miniport/vcrmp_hw.c:793`).
4. A TRACE log (`:342-346`).
5. `flip_sample` (`:352`; `:232-239`) sends `IOCTL_VCR_VBLANK`. The miniport reads chip 0's status bit 6, which reads clear during the retrace (`vcrmp_dd.c:93`), and `vidCurrentLine` (`:97`) (handler `vcrmp_dd.c:81-103`).
6. `vcr_flip_begin` with the deadline rule (`:354-355`; `include/vcr_flip.h:28-60`). The start address is latched at vsync (`include/vcr_flip.h:9-16`).

`WaitForVerticalBlank` polls the VBLANK IOCTL up to 200,000 times per loop (`vcrdd_ddraw.c:153-183`).

Measured on SS2: "flips 3560: retrace 8, deadline 3552" (`evidence/ss2_1204/ring_t32.tsv:182`). At 12-22 fps the previous flip is long complete when the next Flip arrives, so the flip wait costs nothing today. Once SLI lifts the frame rate above the refresh, vsync becomes the cap.

### 2.6 Lock and Unlock

**`Dd_Lock`** (`display/vcrdd_ddraw.c:647-660`):
1. A TRACE log (`:650-651`).
2. `WASSTILLDRAWING` if this is the buffer a pending flip is taking off the screen (`:653-657`).
3. **`VcrDd2dSync`**, a full drain (`:658`).
4. `DDHAL_DRIVER_NOTHANDLED` (`:659`). The runtime computes the pointer from `fpVidMem` inside the SHARE view, which is chip 0's linear LFB, write-combined (`miniport/vcrmp_dd.c:24-52`).

**`Dd_Unlock`** (`:676-681`) calls `VcrDdD3dTexWritten` (`vcrdd_d3d.c:616-624`). That sets `SF_DIRTY` and increments `g_tex_writes`, which is **global**, at `:623`.

### 2.7 Blt

**`Dd_Blt`** (`display/vcrdd_ddraw.c:468-565`):
1. A TRACE log (`:479-480`).
2. The `flip_from` guard (`:501-504`).
3. A colour fill goes to the 2D engine through `VcrDd2dFill` (`:510`). Its fallback syncs, then fills with the CPU (`:511-522`).
4. A copy goes through `VcrDd2dCopy` (`:540-542`). Its fallback syncs, then uses `memmove` (`:547-557`).

`clipped_blt` (`:408-466`) drives the same 2D engine (`:449-456`). `Dd_GetBltStatus` reads chip 0's status once (`:567-578`, read at `:570`). The 2D engine sits in chip 0's register window and has no SLI mode.

### 2.8 TEXBLT (the DX7 texture download)

In the walk (`vcrdd_d3d.c:1919-1931`, DEBUG log `:1924-1927`), TEXBLT calls `texblt` (`:1657-1707`):
1. **`VcrDd2dSync`** (`:1671` or `:1690`).
2. A CPU `memcpy` of every level into `pvRamBase + fpVidMem`, up to 12 levels (`texblt_level`, `:1582-1607`, copy `:1599-1606`; DXT `:1614-1653`).
3. `VcrDdD3dTexWritten` (`:1672` or `:1691`).

The coherency flush then happens at the next `prepare` (§6.5).

---

## 3. FIFO status reads and idle waits: what and how often

| primitive | what it reads | where | how often |
|---|---|---|---|
| `VcrDdRoom(n)` | chip 0's status (`rd(pd, 0)`) in a spin until free ≥ n. The cap is 2,000,000 reads, then `give_up`: acceleration off, or the guard resets the engine. | `display/vcrdd_2d.c:111-127`; `SPIN_CAP` `:72`; `give_up` `:84-108` | see the next table |
| `VcrDd2dSync` | status until **three consecutive** reads show not busy (bit 9) **and** free equal to `g2d_fifo_full` (31) | `display/vcrdd_2d.c:137-151` | every Flip (`vcrdd_ddraw.c:334`); every Lock (`:658`); every TEXBLT (`vcrdd_d3d.c:1671,1690`); the residue read, once per context (`vcrdd_3d.c:350`); the Blt fallbacks (`vcrdd_ddraw.c:511-522,547-557`); the Glide escapes (`vcrdd_escape.c:104,129`); `DrvAssertMode` (`display/vcrdd.c:628`) |
| FIFO guard (`D3DSafe` bit 0) | 2 reads (chip 0's `cmdFifo0` and `cmdFifo1` baseSize), plus an IOCTL QUERY when one is on | `display/vcrdd_2d.c:617-684` (`:625-626`) | every DP2 (`vcrdd_d3d.c:2020`), every Clear2 (`:2049`), every SETRENDERTARGET (`:1906-1908`) |
| `Dd_GetBltStatus` | 1 read | `display/vcrdd_ddraw.c:567-578` | each application poll |
| flip and vblank | an IOCTL; the miniport reads chip 0's status bit 6 and `vidCurrentLine` | `miniport/vcrmp_dd.c:81-103` | each Flip (`vcrdd_ddraw.c:352`), each `GetFlipStatus` and `WaitForVerticalBlank` (`:153-183`, `:363-368`) |

These are the callers of `VcrDdRoom`:

| caller | reads | where |
|---|---|---|
| `vertex()` | 1 per vertex, asking for 9, 12 or 15 | `display/vcrdd_3d.c:188` |
| `VcrDd3dTarget` | 1 | `display/vcrdd_3d.c:64` |
| `VcrDd3dState` | 1-3, plus 4 for a fog table and 1 for a compressed texture | `display/vcrdd_3d.c:76-126` |
| `VcrDd3dClear` | 1 + 1 per rectangle + 1 | `display/vcrdd_3d.c:156-176` |
| `VcrDd3dTexFlush` | 1 per mip level | `display/vcrdd_3d.c:256` |
| `VcrDd3dBaseline` | 3 | `display/vcrdd_3d.c:332` |

**The FIFO is 31 entries deep:** "2D engine on (... FIFO free when empty 31)" (`ring_boot.tsv:113`).
- A vertex asks for 9-15 entries (`vcrdd_3d.c:188`), so the CPU is never more than about 31 writes, or 2-3 vertices, ahead of the chip.
- There is no per-triangle idle wait.
- Every `Room` is an uncached read across the bus, about 1 µs each (`evidence/d3dplan_1112/reports/perf.md`, citing VH5 `CFIFO.C:12-15`).
- When the GPU is the slower side, `Room` spins: the CPU waits instead of preparing the next batch.

**Under SLI**, our SLI enable sets the PCI wait states on every chip (`miniport/vcrmp_sli.c:903-906`). The vendor's note says "Each chip MUST must use 2ws reads and 1ws writes. Snooping does not work with 0ws writes or 1ws reads" (`/home/voidsstr/development/retro-3dfx/3dfx Driver Code/H5/W2K/Src/Video/Miniport/H5/SLIAA.C:2097-2098`). With snooping on, every PIO write and every status read gets slower (inferred, unmeasured).

---

## 4. Logging on the draw path

**Mechanism:**
- `VcrDd` (`display/vcrdd_log.c:20-39`) **always** formats the line (`vcr_vsnprintf`, `:36`) and sends `IOCTL_VCR_LOG_WRITE` (`:38`). There is no level check in the DLL.
- The miniport filters only after the IOCTL (`VcrLogFromUser`, `miniport/vcrmp_log.c:326-327`).
- The default level is DEBUG (`g_log_level`, `vcrmp_log.c:33`; Diag `LogLevel` default `VCR_LV_DEBUG`, `:279`). The levels are ERROR 0 to TRACE 4 (`include/vcr_log.h:42-46`).
- The deploy tool writes `LogLevel 3` (`tools/deploy_box.py:280`). `.124` was put back to 2 by hand (`NOTES.md:175-176`).

| line | level | how often | where |
|---|---|---|---|
| "stage %u texture %u" | DEBUG | **every `D3DTSS_TEXTUREMAP`**, redundant ones included | `vcrdd_d3d.c:1761-1762` |
| "DP2 %u: target %x -> %x" | DEBUG | each DP2 whose target moved, about once a frame on a flip chain | `vcrdd_d3d.c:2013-2014` |
| TEXBLT | DEBUG | each TEXBLT | `vcrdd_d3d.c:1924-1927` |
| "Flip %u: show ..." | TRACE | each Flip | `vcrdd_ddraw.c:342-346` |
| "Lock" | TRACE | each Lock | `vcrdd_ddraw.c:650-651` |
| Blt | TRACE | each Blt | `vcrdd_ddraw.c:479-480` |
| combine | INFO | the first time a combine hash is seen (2-3 lines) | `vcrdd_d3d.c:892-929` (`:915-928`) |
| `DdGetDriverInfo` | INFO | every call | `vcrdd_ddraw.c:703-704` |
| mip-chain allocation | DEBUG | each allocation | `vcrdd_d3d.c:471-473,589-591` |
| CreateSurface and MapMemory | DEBUG | each call | `vcrdd_ddraw.c:636-637,141-142` |
| FIFO blocked | WARN | once per context | `vcrdd_d3d.c:1372-1397` |
| context gone (the counters) | INFO | once per context | `vcrdd_d3d.c:1248-1251` |

None of these sits inside the per-triangle loop. The per-bind line comes closest: a title that binds textures hundreds of times a frame pays hundreds of format-plus-IOCTL round trips a frame, at any LogLevel. The fix is G52 (`docs/d3d-plan.md:231`): keep the level in the DLL and return before formatting.

---

## 5. How primitives are expanded

| DP2 operation | expansion | vertices sent per triangle | where (`vcrdd_d3d.c`) |
|---|---|---|---|
| TRIANGLELIST | `tri(s+3i, s+3i+1, s+3i+2)` | 3 | `:1770-1778` |
| TRIANGLESTRIP | one `tri` per triangle; odd triangles swapped to keep the winding | 3 (1 with strip setup) | `:1779-1791` |
| TRIANGLEFAN | `tri(s, s+i+1, s+i+2)` | 3 (1 with fan setup) | `:1792-1800` |
| INDEXEDTRIANGLELIST | absolute indices, no vertex cache | 3 | `:1801-1806` |
| INDEXEDTRIANGLELIST2 | a start index plus relative indices | 3 | `:1807-1816` |
| INDEXEDTRIANGLESTRIP and FAN | relative indices; the strip swaps odd triangles | 3 | `:1817-1835` |
| TRIANGLEFAN_IMM | inline vertices through `imm_tri` | 3 | `:1836-1847` |
| LINELIST_IMM, POINTS, LINELIST, LINESTRIP, INDEXEDLINELIST, INDEXEDLINELIST2, INDEXEDLINESTRIP | **skipped, not drawn** | 0 | `:1848-1873` |

Each triangle sends `vertex(a)`, `sBeginTriCMD`, `vertex(b)`, `sDrawTriCMD`, `vertex(c)`, `sDrawTriCMD` (`display/vcrdd_3d.c:225-239`).

- **The setup unit's strip and fan modes are never used.** `SM_FAN` (`include/vcr_3dregs.h:203`) and `SM_NO_PINGPONG` (`:206`) are defined, and no file in `display/` writes them (grep). A strip of N triangles costs 3N vertices instead of N+2, about three times the vertex traffic (G49).
- **The vertex format is XYZRHW only** (`vcrdd_3d.c:185`). It has eight base writes:
  - `sVx` and `sVy`, each with +0.5 (`:190-191`);
  - the colour as four floats in `sRed`, `sGreen`, `sBlue` and `sAlpha` (`:197-200`);
  - `sVz` scaled (`:201`);
  - `sOowfbi`, or the fog ramp (`:202-209`).

  Each texture stage adds three: `sOow`, `sSow` and `sTow` (`:210-221`). The packed `sARGB` register is not used (`:192-196`), so colour costs four writes where one would do.
- **Quality gap.** The line caps advertised are the same as the triangle caps (`vcrdd_d3d.c:2232-2233`), but every line and point operation is dropped. HUD lines, wireframe and point particles vanish without an error.

---

## 6. Surface placement

### 6.1 Memory map, per chip (64 MB on `.124`)

- **Memory size.** `fb_per_chip` comes from `dramInit0` (`miniport/vcrmp_hw.c:382-405`) and is capped at half of BAR1, "the upper half is tiled" (`:401-403`). The ring reads "fb 64 MB (4 parts x 16 MB), BAR1 256 MB" (`ring_boot.tsv:15`) and "adapter ready: 4 chip(s), 64 MB each" (`ring_boot.tsv:83`).
- **The desktop sits at the top of memory, per mode.** See `vcr_desktop_offset` (`common/vcr_modes.c:380-384`), applied at mode set (`miniport/vcrmp_hw.c:886-888`). `fb_reserved` = 0x118000 is the region Glide's CMDFIFO needs (`vcrmp_hw.c:528-537`).
- **The DirectDraw heap.** `DrvGetDirectDrawInfo` (`display/vcrdd_ddraw.c:61-120`) creates one `VIDMEM_ISLINEAR` heap (`:75-77`) over `vcr_dd_heap_range` (`vcrdd_ddraw.c:51-59`; `include/vcr_ddheap.h:44-61`). With `DdHeapFloor` the heap starts one page up (`vcr_ddheap.h:39`). The ring reads "**heap 0-3cff000 (62460 KB), primary at 3d00000**" (`ring_boot.tsv:117`).
  - The heap starts at 0 and so overlaps Glide's low CMDFIFO region. That is safe only because Glide and D3D never run together (`exclusive_pid`, `vcrdd_d3d.c:2018`).
  - **A D3D CMDFIFO would need its own region carved out of this heap.**
- **Alignment** is 16 bytes for DirectDraw surfaces (`vcrdd_ddraw.c:89-93`) and for the HAL's mip chains (`vcrdd_d3d.c:449-450`).
- **Who places surfaces.**
  - The DirectDraw runtime allocates the primary, back buffers, Z and textures from that heap. The driver only accepts them (`CanCreateSurface` and `CreateSurface`, `vcrdd_ddraw.c:610-645`).
  - The exception is the mip chains the HAL builds itself with `HeapVidMemAllocAligned` (`vcrdd_d3d.c:532-594`; the extended path `:377-476`).
  - Every surface is in **chip 0's** memory and **linear**.
- **The slaves' 3 x 64 MB are unused by D3D.**

### 6.2 Render targets and Z

- **Both are linear.** The target sequence writes `colBufferAddr`/`Stride` and `auxBufferAddr`/`Stride` with the linear-stride bit (`include/vcr_3dseq.h:58-80`, address and stride `:73-76`; `include/vcr_3dregs.h:224`).
- **`lfbMemoryConfig` is set linear at every mode set**, with the tile aperture pushed past the end of memory (`miniport/vcrmp_hw.c:794-798`; default `0x01803fff`, `:545`).
- **Formats.**
  - Colour is 16 bpp; 32 bpp only with `D3D32` (`display/vcrdd_2d.c:768`; caps `vcrdd_d3d.c:2240`).
  - Z is D16, or D24X8/D24S8 following the render depth (`include/vcr_rtfmt.h:150-164`; `vcrdd_d3d.c:2213-2218`).
  - At 32 bpp, `stencilMode` and `stencilOp` are written as 0 (`vcr_3dseq.h:68-71`).
- **The stride must be a multiple of 16** (`vcrdd_d3d.c:2019`).
- **The offsets are re-read from the surfaces on every DP2 and Clear2** (`target_of`, `vcrdd_d3d.c:1057-1098`).
- **The cost of linear.** The HAL behaves like "about one memory access a clock": blend 0.47 px/clk, Z 0.36, texture + Z 0.24. Glide stays at 0.85-0.94 at one pixel a clock, tiled (`evidence/ss2_1204/INDEX.md:121-141`). At 32 bpp the rate halves again, to 0.142 px/clk (`INDEX.md:175-181`).

### 6.3 Flip

See §2.5. The flip writes chip 0's start address through an IOCTL, completion is judged from chip 0's retrace bit or a deadline, and there is no overlay or `swapbufferCMD` path.

### 6.4 Lock

See §2.6. The engine is fully drained, then the runtime-computed pointer goes into chip 0's write-combined linear view.

### 6.5 Textures

**Formats and limits:**
- 565, 1555 and 4444 (`vcrdd_d3d.c:2242-2245`);
- A8R8G8B8 with `D3DBigTex` bit 2 (`:2248-2252`);
- DXT1-5 with bit 1 (`:2253-2259`);
- 256 maximum, or 2048 with bit 0 (`:2319`);
- 2 blend stages and 2 simultaneous textures (`:2330-2331`).

**Placement.** The default path builds 16 bpp mip chains only (`vcrdd_d3d.c:553-554`). The `D3DBigTex` path uses 26-bit "munged" addresses (`include/vcr_texlod.h`; `vcrdd_3d.c:255`).

**Management.** There is no driver-side texture manager: the runtime owns residency and eviction, and managed textures arrive through TEXBLT.

**Upload routes:**
1. Lock → CPU writes through chip 0's write-combined view → Unlock → `VcrDdD3dTexWritten` (`vcrdd_ddraw.c:676-681`).
2. DP2 TEXBLT → drain → `memcpy` (`vcrdd_d3d.c:1582-1707`).

**The coherency flush, at the next `prepare`** (`vcrdd_d3d.c:1472-1479` → `flush_written` `:1330-1363` → `VcrDd3dTexFlush`, `display/vcrdd_3d.c:253-270`). For each mip level, up to 12:
1. `Room(7)`.
2. A 2D NOP at `pjRegs+0x100070`.
3. `texBaseAddr = ~base`, broadcast; a `nopCMD`; `texBaseAddr = base`.
4. Another 2D NOP.
5. With `TexPortFlush` on and the level within 2 MB: **one uncached video-memory read** (`:264`) and one texture-port write back (`:266`).

`g_tex_writes` is global (`vcrdd_d3d.c:623`). An upload to **any** texture makes the next triangle re-flush both bound stages and re-send everything.

**Measured flush counts:** SS2 5 per context (`ring_t32.tsv:178`), UT2004 63 (`evidence/d3dplan_1112/onbox/games/UT2004_botmatch/ring_decoded.txt:1020`), Halo 77 (`evidence/d3dplan_1112/onbox/games/Halo_timedemo/ring.txt:1018`). Today the flush is negligible in these titles.

---

## 7. Every single-chip assumption: the list a 4-chip SLI D3D mode must change

| # | assumption | where | what SLI needs |
|---|---|---|---|
| 1 | The register window is chip 0's only, uncached | `miniport/vcrmp.c:733-760` (`:734-738`); `display/vcrdd.h:60`; `display/vcrdd_2d.c:811-818`; `display/vcrdd_3d.c:24-27` | Broadcast must come from snooping (E1, §9) or from a snooped CMDFIFO. Flow control and the residue read need the slaves' status or `readPtr`, so the DLL needs slave read access, or the kernel answers for it. |
| 2 | Room, idle and status reads go to chip 0 only | `display/vcrdd_2d.c:111-127,137-151,470-479`; `display/vcrdd_ddraw.c:567-578`; `display/vcrdd_3d.c:311-314` | Room must be the minimum over all chips. Glide reads every slave's `readPtrL` and status (`h5/glide3/src/fifo.c:1285-1311,1342-1346`; `h5/glide3/src/gglide.c:3151-3171`; `h5/glide3/src/gsst.c:3528`). Whether a slower slave's PCI FIFO can overflow under PIO broadcast is unknown (open question 2). |
| 3 | The baseline writes `chipMask = ALL` and `sliCtrl = 0`, and assumes snooping is off | `include/vcr_3dseq.h:243-251,260-261` | The header itself says G51 must replace writes 1 and 2 (`:248-251`). `sliCtrl` must be per chip for tiled targets. |
| 4 | The release reset writes chip 0 only | `include/vcr_3dseq.h:99-101,130-131`; `display/vcrdd_2d.c:419-447` (`:441`) | Reset every chip, or reset through the snooped master once SLI is on. |
| 5 | `combineMode = 0`, so 2PPC is off | `include/vcr_3dseq.h:268` | Choose per target. The first SLI build can keep 1PPC. |
| 6 | `aaCtrl`, the FBI chroma range and `clip1` are written for a single-chip context | `include/vcr_3dseq.h:269-274` | Check them against Glide's cfg-5 register values. |
| 7 | The FIFO guard reads chip 0, treats any CMDFIFO as Glide's, and returns `SLI` whenever `sli_chips` is set | `display/vcrdd_2d.c:617-684` (`:625-626`); `miniport/vcrmp_hw.c:277-302`; `include/vcr_fifoguard.h:199-215` (`:210-211`), `:264-275` | It needs an owner = D3D state for both the CMDFIFO and SLI. Without one, D3D SLI blocks its own drawing and a D3D CMDFIFO gets "cured". |
| 8 | Buffers are linear, and `lfbMemoryConfig` is linear | `include/vcr_3dseq.h:73-76`; `include/vcr_3dregs.h:224`; `display/vcrdd_d3d.c:1057-1098`; `miniport/vcrmp_hw.c:545,794-798` | Tiled targets, with TileCtrl and TileCompare per chip (G51 Approach R). |
| 9 | `lfbMemoryConfig` is written to chip 0 only at mode set | `miniport/vcrmp_hw.c:798`; G51 §1.4 | Program it on every chip, and restore it at teardown (`G51.md:378-382,523-529`). |
| 10 | The heap and the memory size are chip 0's | `display/vcrdd_ddraw.c:51-59,73-84,109-110`; `include/vcr_ddheap.h:44-61`; `miniport/vcrmp_hw.c:382-405`; `miniport/vcrmp.c:716`; `display/vcrdd.c:501` | SLI buffers at the same offset on every chip, budgeted per chip. |
| 11 | `MAP_VIDEO_MEMORY` and SHARE map chip 0's linear half | `miniport/vcrmp.c:709-726`; `miniport/vcrmp_dd.c:24-52` (`:36,38`); `display/vcrdd_ddraw.c:133-135` | Lock of an SLI target must read through the tiled SLI-read aperture. A texture Lock writes through the snooped master LFB, which replicates it. |
| 12 | Flip writes chip 0's `vidDesktopStartAddr`, and completion comes from chip 0's status bit 6 | `miniport/vcrmp_dd.c:65-80` (`:76`), `:81-103` (`:93`); `miniport/vcrmp_hw.c:793` | The overlay plus `swapbufferCMD` in the 3D stream, so each chip swaps at vsync. The pending count is in `status[30:28]`. |
| 13 | The primary is a linear heap surface at the top of chip 0 | `miniport/vcrmp_hw.c:886-888`; `display/vcrdd_ddraw.c:84` | Private tiled chain buffers, shown by the overlay (G51). |
| 14 | `target_of` follows DirectDraw's rotation of `fpVidMem` | `display/vcrdd_d3d.c:2007-2015` | Map the identity of DirectDraw's back buffer to the HAL's private buffer index (G51 promotion). |
| 15 | TEXBLT is a CPU `memcpy` through chip 0's write-combined view | `display/vcrdd_d3d.c:1599-1606,1645-1652` | This works under the memBase1 snoop, which replicates the write, as long as it stays below TileCompare. The alternative is PKT5 through the FIFO. |
| 16 | The texture flush uses chip 0's 2D NOP, an uncached memory read and a texture-port write | `display/vcrdd_3d.c:253-270` | The 2D NOP reaches chip 0 only. The port write reaches the slaves only if memBase0 writes are snooped. |
| 17 | Blt uses the 2D engine | `display/vcrdd_ddraw.c:408-565` (`:510,540-542`) | The 2D engine writes the master's memory only. A blit into a texture leaves the slaves' copies stale. Blits into or out of SLI targets need the CPU or the 3D engine. |
| 18 | Clears use FASTFILL | `display/vcrdd_3d.c:136-179` | FASTFILL runs at single-chip speed in SLI (G51). Use triangle clears or accept the cost. |
| 19 | Every mode set and `RESET_DEVICE` tears SLI down | `miniport/vcrmp_hw.c:859-861`; `miniport/vcrmp.c:706` | A D3D SLI session starts after the application's mode set and ends cleanly at context destroy and mode change. |
| 20 | Only Glide can request SLI | `display/vcrdd_escape.c:229-243`; `miniport/vcrmp_multi.c:360-436` (policy `:376`, `n > glide_chips` refused `:395-401`) | A request path from inside the DLL for D3D, under the same policy. |
| 21 | Only Glide gets slave mappings | `miniport/vcrmp_map.c:163-174`; `display/vcrdd_escape.c:116-126` | The slaves' status and `readPtr` need to be readable by the HAL (item 2). |
| 22 | `exclusive_pid` blocks D3D drawing | `display/vcrdd_d3d.c:2018,2047`; `display/vcrdd_escape.c:128-134` | Keep it. D3D's own SLI must not set it. |
| 23 | The residue read covers chip 0 only | `display/vcrdd_3d.c:345-359` | Read every chip. |
| 24 | The kernel programs no slave CMDFIFO (grep of `miniport/vcrmp_sli.c` and `include/vcr_sli.h` for cmdfifo, basesize and cmdAGP: nothing) | n/a | Under T-B, program each chip's CMDFIFO, from the kernel through `VcrWr(x, chip, ...)` (`miniport/vcrmp.h:249-250`) or through the snoop. |

Two gaps are not single-chip assumptions but cost quality or speed regardless:
- lines and points are not drawn (`vcrdd_d3d.c:1848-1873`);
- 2PPC is never used (`include/vcr_3dseq.h:268`).

---

## 8. The Diag switches that gate D3D

Unless noted, all are read in the miniport.

| switch | default | `.124` | read at | consumed at | effect |
|---|---|---|---|---|---|
| `D3D` | 1 | n/a | `miniport/vcrmp.c:234` (boot) | `display/vcrdd_2d.c:760`; `vcrdd_d3d.c:388,544,2219,2297` | 0 hides the HAL: no HalInfo and no DriverInfo. |
| `Accel2D` | 1 | n/a | `vcrmp.c:233` | `vcrdd_2d.c:759,821` | 0 also disables **D3D drawing**, because D3D needs `g2d_ok` (`vcrdd_d3d.c:2018,2219`). |
| `TexPortFlush` | 1 | n/a | `vcrmp.c:235` | `vcrdd_2d.c:761`; `vcrdd_3d.c:263` | The texture-port write-back in the flush. |
| `D3D32` | 0 | on (`ring_boot.tsv:109`) | `vcrmp.c:238` | `vcrdd_2d.c:768`; caps `vcrdd_d3d.c:2240` | 32 bpp targets and D24 Z (VSA-100 only). |
| `Reset3D` | 0 | off | `vcrmp.c:239` | `vcrdd_2d.c:769`; `vcrdd_escape.c:185-200`; `display/vcrdd.c:618` | Resets 3D state when Glide releases the chip. |
| `D3DBigTex` | 0 | 7 (`ring_boot.tsv:110`) | `vcrmp.c:244` | `vcrdd_2d.c:778-781` | Bit 0: textures to 2048. Bit 1: DXT1/3/5. Bit 2: A8R8G8B8. Any bit set: 26-bit texture addresses. |
| `D3DSafe` | 0 | 3 (`ring_boot.tsv:111`) | `vcrmp.c:260` | `vcrdd_2d.c:792-801`; `vcrmp_hw.c:290,758-759` | Bit 0: the stale-CMDFIFO guard (G01). Bit 1: the D3D baseline (G03). Bits 2, 3 and 7 are reserved (`include/vcr_ioctl.h:60-98`). |
| `D3DFeat` | **not read** | n/a | n/a (`vcrmp.c:258-259`) | always 0 (`vcrdd_2d.c:793`; `vcr_ioctl.h:83-84,110`) | No bits are defined yet. |
| `D3DMipChain` | **not in the code** | n/a | n/a | n/a | It exists only in `docs/d3d-plan.md` (designs G06/G07). |
| `ClutRead` | 0 | n/a | `vcrmp.c:250` | n/a | Tools only. |
| `LogLevel` | 3 (DEBUG) | 2 (`NOTES.md:175-176`) | `miniport/vcrmp_log.c:279` (default `:33`) | the filter after the IOCTL (`vcrmp_log.c:326-327`) | `tools/deploy_box.py:280` writes 3 on every deploy. |
| `LogEntries`, `DebugPort`, `DbgPrint` | 64-16384, 0, 0 | n/a | `vcrmp_log.c:280-284` | n/a | The ring size and debug outputs. |
| `FlipDeadline` | 0 | n/a | `vcrmp_hw.c:901-902` (every mode set) | `vcr_flip.h:28-60` | Uses the achieved-refresh deadline instead of the nominal one. |
| `DdHeapFloor` | 0 | n/a | `vcrmp.c:479` (every `DrvEnableSurface`) | `vcrdd_2d.c:772`; `vcrdd_ddraw.c:56,118` | Starts the heap at 0x1000. |
| `DesktopOffset` | 0 (auto: the top of memory) | n/a | `vcrmp_hw.c:535` | `vcrmp_hw.c:886-888` | Pins the desktop's position. |
| `LfbMemoryConfig` | `0x01803fff` | n/a | `vcrmp_hw.c:545` | `vcrmp_hw.c:798` | The linear LFB configuration. |
| `PciLowThresh`, `FixPciDecode` | 10, 1 | n/a | `vcrmp_hw.c:511,484` | n/a | PCI FIFO threshold and decode. |
| `Sli` | 1 | n/a | `miniport/vcrmp_multi.c:161` | `glide_chips` (`:215`) | Places the slaves; a precondition for any SLI. |
| `SliAA`, `SliPersistAll`, `SliOffAaCtrl` | 0, 0, 0 | n/a | `vcrmp_multi.c:265,157-158,365-366` | n/a | Glide SLI and AA policy. |
| `Accel2DText`, `Accel2DPattern`, `Accel2DLine`, `GdiGamma` | 0, 1, 1, 1 | n/a | `vcrmp.c:466,470,471,475` (every `DrvEnableSurface`) | n/a | 2D and GDI only. |

Most of the D3D switches are read at boot (`vcrmp.c:232-260`), and `fill_info` passes them to the DLL (`vcrmp.c:390-489`; `d3dsafe` at `:444`). **Changing one needs a reboot.**

---

## 9. Cost model

### 9.1 Unit costs

- A posted uncached write, `t_w`, costs about 45-150 ns. An uncached read, `t_r`, costs about 1 µs (`evidence/d3dplan_1112/reports/perf.md`, citing VH5 `CFIFO.C:12-15`). Both are inferred, not measured on `.124`.
- Under SLI each write carries one PCI wait state and each read two (`miniport/vcrmp_sli.c:903-906`).

### 9.2 Per vertex and per triangle (inferred from `display/vcrdd_3d.c:183-239`)

| | untextured | 1 texture | 2 textures |
|---|---|---|---|
| data writes per vertex | 8 | 11 | 14 |
| plus a command per vertex | 1 | 1 | 1 |
| `VcrDdRoom` request per vertex | 9 | 12 | 15 |
| **writes per triangle** | **27** | **36** | **45** |
| status reads per triangle (minimum) | 3 | 3 | 3 |
| time per triangle (`perf.md`) | 4.2-7.1 µs | 4.6-8.4 µs | 5.0-9.8 µs |
| ceiling (inferred) | ~140-240K tris/s | ~120-220K tris/s | ~100-200K tris/s |

The CPU also converts four colour bytes to floats and scales s, t and z per vertex (`vcrdd_3d.c:190-221`).

For comparison, a CMDFIFO packet-3 triangle list costs 25 dwords per triangle (0.5-1.0 µs), and a strip costs about 8.5 dwords per triangle (0.17-0.34 µs) (`perf.md`).

### 9.3 Per state change, per call, per frame event

| event | writes | reads | other costs | where |
|---|---|---|---|---|
| first triangle after anything dirty | target 7 or 9, plus state 8-16 (plus 32 for a fog table) | 2-3 (plus 4 for fog) | `compute_regs` | `vcrdd_d3d.c:1482-1506`; `vcrdd_3d.c:45-129` |
| a texture bind, redundant or not | the full re-send above, at the next triangle | as above | a DEBUG log IOCTL (TEXTUREMAP) | `vcrdd_d3d.c:1545-1549,1758-1762` |
| DP2 call, with `D3DSafe` = 3 as on `.124` | baseline 22, plus the forced target and state, 15-25 | guard 2, baseline 3, state 2-3 | `memset` of the walk, `fvf_layout`, `target_of`, FPU save and restore, a DEBUG log when the target moved | `vcrdd_d3d.c:1980-2031,1438-1510` |
| Clear2 | baseline 22 (once per call); per rectangle: target 7/9, clear 3 + 3 + 2 | 1 per Room | a full re-send afterwards | `vcrdd_d3d.c:2033-2064,1565-1579`; `vcrdd_3d.c:136-179` |
| TEXBLT | none until the next bind; then 7 per level for the flush, plus the full re-send | a full drain, plus 1 memory read per level | a CPU `memcpy`; a DEBUG log | `vcrdd_d3d.c:1582-1707`; `vcrdd_3d.c:253-270` |
| Flip | none (the kernel writes the start address) | a full drain, plus a VBLANK IOCTL | the DDFLIP IOCTL; a TRACE log | `vcrdd_ddraw.c:315-361` |
| Lock | none | a full drain | a TRACE log | `vcrdd_ddraw.c:647-660` |
| texture handle destroyed | n/a | n/a | the 4096-entry handle table rebuilt | `vcrdd_d3d.c:144-156` |

The fixed cost per DP2 call is about 37-47 writes and 7-9 reads, roughly 10-16 µs (inferred).

### 9.4 The measured shape of the work

| title | DP2 calls | triangles | triangles per call | DP2 calls per frame | clears | texture flushes | source |
|---|---|---|---|---|---|---|---|
| SS2, 1280x1024x16 | 17,805 | 3,764,648 | 211 | 5.0 (3560 flips) | 0 | 5 | `evidence/ss2_1204/ring_t32.tsv:178,182` |
| UT2004 botmatch | 26,145 | 15,221,308 | 582 | n/a | 1069 | 63 | `evidence/d3dplan_1112/onbox/games/UT2004_botmatch/ring_decoded.txt:1020` |
| Halo timedemo | 32,670 | 26,070,025 | 798 | n/a | 764 | 77 | `evidence/d3dplan_1112/onbox/games/Halo_timedemo/ring.txt:1018` |
| Jedi Knight, bilinear | 14,213 (6855 baselines) | 723,887 | 51 | 5.8 (2452 flips) | 0 | n/a | `evidence/lan_20261205/d3dsafe/jk/ring_jk_bilinear.tsv:796,857` |

The UT2004 and Halo rows were measured on the 2026-11-12 driver.

### 9.5 What the model says

- **SS2 is fill-bound.**
  - Transport: about 1057 triangles a frame at 4.6-8.4 µs is about 4.9-8.9 ms (inferred).
  - Per DP2 call: about 5 calls at 10-16 µs is under 0.1 ms.
  - Pixels: 59 ns per pixel is about 46 ms at 1024x768 (`INDEX.md:53-54`).
  - Tiling plus SLI could bring the pixels near 5 ms (inferred). The roughly 5-9 ms of transport would then be the largest remaining cost. **That is why the transport has to come with SLI.**
- **Jedi Knight is fill-bound.** It sends about 280-295 triangles a frame (`NOTES.md:165-166`; `ring_jk_bilinear.tsv:796,857`), so it gains everything from fill and nothing from transport work.
- **UT2003, UT2004 and Halo carry 580-800 triangles per DP2 call.** The per-triangle PIO cost dominates (`docs/d3d-plan.md:105-106`). SLI alone leaves them unchanged. They need the per-triangle fixes: packed colour, strip and fan setup, one Room per triangle, and in the end the CMDFIFO.

---

## 10. E1: do the master's register writes reach the slaves?

This decides between two transports:
- **T-A:** PIO broadcast with room checks on every chip.
- **T-B:** a CMDFIFO in memBase1 (`G51.md:244-269,694-716`).

**The SPEC** (`/home/voidsstr/development/retro-3dfx/3dfx Driver Code/H5/DOCS/avenger_spec.doc`, read with `strings`; G51 cites it as L5426):
- memBase0 snooping: "The PCI cycle is snooped if the address comparison passes and a memory read transaction is being performed. Note that memory writes are not snooped for memBaseAddr0."
- memBase1 snooping: "...a memory read or write transaction is being performed."
- Wait states: "When snooping is enabled, 2 PCI read wait states (pciInit0[8]=1) and 1 PCI write wait state (pciInit0[9]=1) must be used."

**What our kernel sets for a slave.** It enables address snoop, memBase0 snoop, memBase1 snoop, slave mode, **init-register snoop**, and puts the master's BAR0 bits 31:22 in the snoop field (`miniport/vcrmp_sli.c:926-934`). It puts the master's BAR1 bits in `cfgPciDecode` (`:936-940`). On hardware this read back as a slave `cfgInitEnable` of `4ba07b00`, logged as "slave snoops the master's memBase0/1 and init registers" (`evidence/glidelab/v5-7/vcrlog_after_cfg0_close.txt:604,617,630`).

**Our Glide relies on the slaves seeing master register writes:**
- `hwcInitFifo` (`h5/minihwc/minihwc.c:2816`) programs `cmdFifo0` only through `HWC_CAGP_STORE` (`:2852-2891`). That macro writes the master's `cmdAGPBase` (`h5/minihwc/hwcio.h:90-93`).
- Yet Glide waits on every slave's `readPtrL` (`h5/glide3/src/fifo.c:1285-1311,1342-1346`), which can only move if the slave's FIFO is on.
- The 4-chip fill is measured: 1124.6 Mpix/s (`G51.md:25`).
- The kernel programs no slave CMDFIFO (§7 item 24).

**The vendor's D3D relies on the same thing:** "reenable cmdfifo on master, slaves are snooping membase0" (`/home/voidsstr/development/retro-3dfx/3dfx Driver Code/H5/W2K/Src/Video/Displays/H5/DDFXNT.C:3161`).

**Reading.** The SPEC's "memory writes are not snooped" probably describes the memBase0 snoop path. The init-register snoop, bit 30, is then the likely carrier of register writes (inferred). Which register blocks it covers, CMDAGP only or also 3D, 2D and the texture port, is not established.

**The probe, read-only, for whoever runs the next on-box session.**
1. Start a Glide cfg-5 session, for example glidelab.
2. While it runs, run `vcrctl fifo` (`tools/vcrctl.c:2168-2225`). It prints each slave's `read`, `basesize` and `on` (`:2202-2215`).
3. Slaves with `on` set while nothing but the master's window was written means CMDAGP-block writes are snooped.
4. Whether the 3D block at `0x200000` is snooped under PIO needs a separate lab A/B: draw with PIO in SLI and look at the bands.

**Either way T-B works.** Its data travels through memBase1, which the SPEC says is snooped. The kernel can program each chip's CMDFIFO directly (`VcrWr(x, chip, ...)`, `miniport/vcrmp.h:249-250`). It also restores CPU/GPU overlap, which T-A never will.

---

## 11. Corrections to G51 (`evidence/d3dplan_1112/designs/G51.md`)

- **The heap.** "On `.124` the heap is ~27 MB" (`G51.md:227`) is stale. It is now `0-0x3cff000` = 62,460 KB, with the primary at `0x3d00000` (`ring_boot.tsv:117`), on 64 MB per chip (`ring_boot.tsv:15`).
- **TileCompare.** The `fb_per_chip >> 12` example with "below 32 MB stay linear" (`G51.md:295`) is now 64 MB. The SPEC revision note quoted at `G51.md:96` says "tiled and linear address space, each up to 64 MBytes", so a 64 MB chip uses the whole linear space, and the tiled aperture must sit above 64 MB in memBase1. BAR1 is 256 MB per chip (`ring_boot.tsv:15`).
- **The baseline.** It now exists (G03, `include/vcr_3dseq.h:255-276`), and writes 1 and 2 are the ones SLI must replace (`:248-251`).
- **The FIFO guard.** G01 now exists and blocks drawing on `VCR_FG_SLI` (`include/vcr_fifoguard.h:210-211,264-275`). G51's ownership work therefore has to cover the guard too.

---

## 12. Recommended order (HAL side)

1. **Measure (G46).** Add per-context counters for state sends, `Room` spin reads, drains and the time spent in `walk`. Print them in the existing "context gone" line (`vcrdd_d3d.c:1248-1251`). This splits CPU from transport from fill per title.
2. **Cheap single-chip transport fixes, independent of SLI:**
   1. A level check in `VcrDd` before formatting (G52).
   2. Do not mark state dirty on a redundant texture bind (`vcrdd_d3d.c:1545-1549,1758-1762`), and track texture writes per surface instead of `g_tex_writes`.
   3. Keep the sent state across DP2 calls. Invalidate it on a clear, a guard reset, a Glide release or a target change (G53).
   4. Use packed `sARGB`. A vertex drops from 8 writes to 5, and a single-textured triangle (27 writes) then fits one `Room` instead of three (G48, inferred).
   5. Use the strip and fan setup modes (`SM_FAN`, `SM_NO_PINGPONG`; G49).
3. **Tiled render targets and Z on one chip** (G51 S1), with an A/B in the fill lab against the 3.6x gap (`INDEX.md:139-141`).
4. **A CMDFIFO (G47)** in a heap carve-out, write-combined, with packet-3 strips and fans and packed colour. Room = the minimum over every chip's `readPtr`.
5. **4-chip SLI (G51):**
   - per-chip `sliCtrl` and `chipMask`;
   - private tiled chain buffers at identical offsets;
   - overlay `swapbufferCMD` flips;
   - Lock through the tiled aperture;
   - no 2D engine on SLI or texture surfaces;
   - replicated textures through the snooped LFB or PKT5;
   - FIFO-guard ownership;
   - a DLL-side SLI request with teardown at mode set and context destroy.
6. **2PPC where it pays.** It adds only 5% to texture + Z (`INDEX.md:136-137`).
7. **Quality:** draw lines and points (`vcrdd_d3d.c:1848-1873`), since the caps already claim them.

---

## 13. Open questions

1. **E1.** Which of the master's memBase0 write ranges (CMDAGP, 3D, 2D, texture port) do the slaves see with the bits our SLI enable sets? Probe with `vcrctl fifo` in a Glide cfg-5 session, then a PIO-in-SLI lab A/B.
2. **PIO and slave overflow.** Under PIO broadcast with snooping, can a slave's 31-entry PCI FIFO overflow, or stall the bus, while only the master's free count is checked?
3. **The tiled-target A/B on the HAL itself has never run.** Is the 3.6x texture + Z gap really the buffer layout?
4. **E4.** Does an SLI LFB read through the TileCompare aperture work beside a linear desktop, with 64 MB of linear memory per chip?
5. **E2/G46.** After the transport fixes, where does each title's frame time go?
6. **The real cost of an uncached status read** through the HiNT bridge on `.124` (`t_r`), with and without SLI wait states.
7. **UT2003's per-frame workload.** How many DP2 calls, state sends and texture binds does it issue per frame?
8. **The aperture layout.** Does BAR1 = 256 MB per chip hold linear 64 MB plus a tiled 64 MB window with the snoop decode as programmed?
9. **Logging cost.** What does one filtered DEBUG/TRACE log call (format plus IOCTL) cost, and how many does each title issue per frame?
10. **Quality.** Should lines and points be drawn, and what do the affected titles lose without them?
11. **The 2D engine under SLI.** Must GDI and DirectDraw Blt share a D3D CMDFIFO, or is a drain rule at the boundary enough?
12. **Ownership.** How do the FIFO guard (kernel and DLL) and `VcrSliOff` tell a D3D-owned CMDFIFO and SLI session from a stale Glide one?
13. **2PPC.** Does it help D3D's typical pixels beyond texture + Z (+5%), for example untextured or blended passes?
