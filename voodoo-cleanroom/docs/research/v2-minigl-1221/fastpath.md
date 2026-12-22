**Quake II MiniGL fast path for the P54C on .243: recommended architecture, cost model, private export, risks**

Recommendation: option (b), built in steps from option (a). The model gives +25-35 % on demo1 with sound off, and even the pessimistic case reaches 33.5 fps, ahead of Kingpin's MiniGL 1.48 at 30.6. Nothing was measured on hardware for this; every number below is modelled from existing results.

## 1. Recommendation

- **Phase 1 is option (a)** and stays as the permanent fallback. It uses only the public Glide 2 calls, needs no GPL changes and runs on 3dfx's stock glide2x as well as ours:
  - `grDrawPolygonVertexList` for polygons, fans and quads;
  - `grDrawTriangle` for strips and triangles;
  - `grTexDownloadMipMapLevelPartial` for lightmaps.
- **Phase 2 adds one private export to our glide2x**, `fxV2XGetTransport()`, about 50 lines. The MiniGL's asm vertex loop then writes packet-3 strips and fans straight into the CMDFIFO. If the export is absent (stock Glide), the MiniGL drops back to phase 1 by itself.
- **Phase 2b adds `fxV2XTexDownloadRect()`**, about 40 lines. Build it only after a trace shows the real lightmap row traffic.
- **No fast texture-bind export.** `grTexSource` is 0.8 % of the frame, so it can save at most about 1 %.

Why (b):
- Most of the gain comes from the GL layer itself: transform, clip test, colour conversion and the API entry points. That part is the same in (a), (b) and (c).
- The Glide interface decides the next 11-14 %. Per frame, (a) costs about 1.40M clocks, (c) with the public API about 1.18M, and (b) about 0.90M. 3dfx's MiniGL plus Glide's triangle setup costs 2.95M.
- In the pessimistic case only (b) stays clearly above 3dfx's best build: (b) 33.5 fps, (a) 30.3 fps.

**Hedge: (c'), our MiniGL over glide3x_v2 using the transport it already has** (`_grCommandTransportInfoExt2`). It would be as fast as (b) and needs no new GPL code. It is the second choice for testability:
- 3dfx's MiniGL exists only for glide2x, so (c') cannot be A/B-tested against it on the same Glide.
- Glide 3 applies state lazily: the transport must be fetched again after every batch of state changes.
- glide3x_v2 has much less running time on .243 than our glide2x, which every MiniGL title already uses.
- With the stock 3dfx kit, the transport interface of 3dfx's glide3x is unknown, so the fallback would be the slower public `grDrawVertexArray`.

## 2. What a GL layer saves at the Glide 2 interface

- **`grDrawTriangle` (xdraw2.inc)** is about 10.7 % of the frame today.
  - Culling is done in software: about 55 clocks per culled triangle for the signed area.
  - A drawn triangle sends a packet of 1 + 3N words, and repacks each vertex's float colour every time. That costs about 250-295 clocks per drawn triangle.
  - demo1 per frame: 3,662 calls, of which 2,412 are drawn and 1,250 culled; 56,870 FIFO words.
  - V2FANSTAT totals: calls 2,519,815, drawn 1,659,480, vertex sizes 3:19,824 / 4:981 / 7:1,161,246 / 9:477,429, layout changes 2,521.
- **`grDrawPolygonVertexList` (gdraw.c)** sends fans of up to 15 vertices (BDDDDD, then DDDDDD).
  - Its per-vertex loop is C: x and y, a walk over the data list, and `RGBA_COMP_CLAMP` (4 fadd/fstp per colour). That is about 55-60 clocks per vertex.
  - Glide 2 has no strip call.
- **Packet 3** (spec §11.3, cvgdefs.h):
  - header bits: [28] packed colour; [27:22] setup mode (22 fan, 23 cull, 24 cull sign, 25 ping-pong off); [21:10] parameter mask; [9:6] vertex count 1-15; [5:3] 000 BDDBDD, 001 BDDDDD, 010 DDDDDD; [2:0] 011;
  - word order: X, Y, ARGB, Z, Wb, W0, S0, T0, W1, S1, T1.
  - A strip vertex costs N words instead of 3N per triangle, and hardware culling costs no CPU.
- **Glide 2 state is applied eagerly** (`GR_FLUSH_STATE` is empty). `paramMask`, `cullStripHdr` and `curVertexSize` are correct as soon as a state call returns. The layout changes about 3.7 times per frame.
- **The CMDFIFO depends on hole counting with our Glide 2.**
  - Our Glide 2 never writes `cmdFifoBump` or `cmdFifoDepth`. The spec (fbiInit7 bit 10) requires software to bump the depth when hole counting is off, so `SSTV2_CMDFIFO_NOHOLES` is not a usable mode.
  - With hole counting on (§11.3.1.2), out-of-order writes are legal. The hardware stops at the first unwritten slot until it is filled, so writing the header last is legal.
  - Never write a word you might later abandon: once the gap closes, everything up to the highest written address executes.
- **Texture port** (§10, §12.2):
  - Only 32-bit aligned writes are allowed, so a 16-bit rectangle needs even x and even width.
  - Address bits: [22:21] TMU, [20:17] LOD, [16:9] T, [8:2] S[7:1]. The low half of each dword is the even texel.
  - textureMode, tLOD and texBaseAddr must be valid during the load.
  - The partial download sends full-width rows. A 17-row update of a 128-wide lightmap costs 8 + 17·(2+64) = 1,130 words; the same update as an 18×17 rectangle costs 8 + 17·(2+9) = 195.
- **Coordinate range and clipping.**
  - Vertex x and y are 12.4 fixed point (−2048 to +2047.9375).
  - The spec has no guard-band section.
  - The clip rectangle works per pixel: left and low-Y edges inclusive, right and high-Y exclusive.
  - fbiPixelsIn counts walked pixels, so whether clipped pixels cost fill time is unknown and must be measured.

## 3. Cost model

**Assumptions about the P54C at 166 MHz** (not measured on .243 unless stated):
- Integer instructions pair in the U/V pipes. FP instructions do not pair, except FXCH, which is free.
- FADD and FMUL issue in 1 clock with 3 clocks of latency. FMUL may only issue every 2 clocks; that changes little, because it is about 17 of roughly 60 FP instructions per vertex. FLD m32 costs 1 clock, FST/FSTP m32 2.
- FDIV takes 19, 33 or 39 clocks at precision control PC24, PC53 or PC64 (the Win32 default is PC53). During FDIV only integer work and FXCH run. FLDCW costs about 8.
- There are two write buffers and no write-allocate. An uncached write to the CMDFIFO costs at least 5 CPU clocks of host bus (2 bus clocks at 66 MHz). Whether the 430HX bursts these writes on PCI is unknown.
- Calibration: `V2_TRICONT` saved 19.1k FIFO words per frame and still lost 5 % of fps. So a FIFO word costs at most about 5 clocks at the margin; the lever is instructions per vertex, not words.

**Frame base:**
- The only profile, `o2_prof`, has 3dfxgl at 33.8 % and Glide's triangle setup at 10.7 %. It was taken with sound on and before MaxPhysPage was set, and the sampler cost about 18 % (19.1 fps while profiling).
- Applied to today's sound-on frame (25.05 fps = 39.9 ms = 6.63M clocks), the MiniGL costs 2.24M clocks and triangle setup 0.71M, 2.95M together.
- These are assumed not to depend on sound. The sound-off frame is 29.3 fps = 34.1 ms = 5.67M clocks.

**Workload per frame** (688 demo frames; totals from the README, the split is inferred):
- world multitexture: 694 drawn 9-word triangles, about 198 polygons, about 1,090 vertices;
- models: about 1,350 drawn plus 1,250 culled triangles in about 590 strips and fans, about 3,780 vertices;
- particles: about 150 triangles (450 vertices); 2D: about 60 quads (240); sky, warp and alpha: about 300;
- total about 5,860 vertices (likely range 5,800-7,200) and about 900 glBegin/glEnd pairs.

**3dfx:** MiniGL 2.24M clocks, 382 per vertex.
- Shares from earlier measurements:
  - per-vertex processing 12.6 + 4.1 %: 1.11M, 189 per vertex;
  - clipper 5.3 %: 0.35M, 60 per vertex;
  - everything else 0.78M, 133 per vertex (API entry points, a glColor4f of about 60 instructions, begin/end, grDrawTriangle call setup, state, texture conversion).
- Glide triangle setup: 0.71M, 121 per vertex (294 per drawn triangle).
- All in: **503 clocks per vertex, 1,223 per drawn triangle.**

**Ours, option (b):** precision PC24 inside glEnd.
- **7-word layout vertex** (x, y, ARGB, Z, Wb, S0, T0): about 80 clocks.
  - transform: 36 FP instructions;
  - screen x, y: 6 clocks (two FMULs and two stores to L1);
  - post-divide multiplies and FIFO stores: about 13;
  - storing W: 2;
  - the divide: 19, with the near/far test, pointer bumps and loop control inside it;
  - branches: about 3.
- **9-word layout vertex** (adds S1, T1): about 88-90 clocks. Add 14 per vertex if the divide runs at PC53.
- **API cost per vertex:**
  - model vertex about 45: TexCoord2f 6 + Color4f about 25 + Vertex3fv about 14;
  - world vertex about 30: two MTexCoord2fSGIS + Vertex3fv;
  - other vertices about 25.

| item | clocks per frame |
|---|---|
| 1,090 9-word vertices × 90 | 98k |
| 4,770 7-word vertices × 80 | 382k |
| API calls | 228k |
| ~900 glBegin/glEnd × 90 (FPU control word, room, header, loop fill) | 81k |
| state on the MiniGL side (`grTexSource` itself stays in Glide) | 30k |
| slow path: ~60-100 clipped triangles × ~600 | 50k |
| FIFO stalls (~44k words, stores spread out) | 30k |
| **total** | **≈ 0.90M = 154 per vertex, 373 per drawn triangle** |

Per vertex, side by side:

| clocks per vertex | 3dfx | ours (b) |
|---|---|---|
| vertex processing | 189 | 82 |
| clip test and clipper | 60 | 9 (slow path; the test sits inside the divide) |
| API, begin/end, state | 133 | 58 |
| Glide triangle setup | 121 | 5 (FIFO stalls) |
| **total** | **503** | **154** |

**FIFO words:** ours are about 44k per frame against 56.9k (−22 %): world 10.0k, models 27.1k, particles 3.2k, 2D 1.7k, other 2.2k. For models, hardware culling sends the culled vertices too, so models break even on words.

**Other options:**
- (a): +0.50M, about 1.40M in total. About 0.24M of that is strips through `grDrawTriangle` and 0.21M Glide's C polygon loop.
- (c) with the public API: 1.18M.
- (c') with the transport: about 0.90M.
- (b) staged variant (finished packets copied from L1): about 1.08M.

**Speedup on demo1 at 640x480** (today 29.3 fps sound off, 25.05 sound on):

| case | assumption | ours | sound off | sound on |
|---|---|---|---|---|
| base | profile shares exact, ours as modelled | 0.90M | 45.9 fps (+57 %) | 36.2 (+45 %) |
| middle | 85 % of the shares, ours ×1.25 | 1.12M | 38.7 (+32 %) | 31.6 (+26 %) |
| pessimistic | 70 % of the shares, ours ×1.5 | 1.35M | 33.5 (+14 %) | 28.1 (+12 %) |
| (a) only, middle / pessimistic | | 1.64M / 1.88M | 34.6 / 30.3 | – |

- **Planning number: +25-35 % with sound off.** This is above the research estimate of +10-20 %, because (b) also removes Glide's per-triangle setup and the repacking of shared vertices.
- 640x480 stays CPU-bound after the speedup (about 41 of the card's 90 Mpix/s). 800x600 (about 64 Mpix/s) may become fill-bound.

## 4. The hot path

**4.1 Data structures**
- Each primitive fills a 64-slot vertex buffer, 32 bytes per slot (x, y, z, s0, t0, s1, t1, argb), 2 KB in L1.
- Current state is one packed argb dword and s0, t0, s1, t1.
- One folded 4×4 matrix M = depth range · viewport · projection · modelview, with rows X', Y', Z', W':
  - X' = (w/2)·row0 + (w/2 + x0)·row3, and Y' the same way; the y-origin convention comes from trace M1.
  - Z' = A·row2 + B·row3 with A = 65535(f−n)/2 and B = 65535(f+n)/2. So ooz = Z'/W, which makes glDepthRange and the reversed ranges of gl_ztrick exact.
  - Rebuilt in double precision at the next glBegin after any matrix, viewport or depth-range change: about 150 clocks, about 100 times per frame.
- When a projection is loaded, detect the glFrustum form (last row 0, 0, −1, 0, so W = −z_eye).
  - That gives the near and far bit patterns NEAR = bits(n) and FAR = bits(f); for Quake II, 4 and 4096.
  - If the combined last row is (0, 0, 0, 1), use the orthographic path with no divide (2D).
  - Any other form gets the generic, slow clip test.

**4.2 API fast paths**
- `glVertex3f/3fv`: copy xyz plus the current argb, s and t into the slot; flush at 64 while keeping the strip or fan context. About 14 clocks.
- `glColor4f/3f` converts at the call (about 24 clocks, against about 60 instructions in 3dfx's):
  - fmul by 255, fadd 2^23, fstp as m32; the low bits are then round(c·255) at any precision control;
  - one OR test of all four results against 0x7FFF00; a branchless clamp runs only if it fails (the P5 has no CMOV);
  - pack to ARGB.
- `glColor4ub/4ubv`: load, bswap, ror 8 turns RGBA bytes into ARGB. About 8 clocks.
- No dirty flag: every model vertex changes colour, and no target title calls glColor more often than glVertex.
- `glTexCoord2f` and `glMTexCoord2fSGIS`: two stores, about 6-8 clocks.

**4.3 glEnd**
- Choose the emitter from the primitive mode, the layout and the projection form.
- Re-derive the layout only when `*stateSerial` changed; debug builds check it against `vertexBytes`.
- Asm emitters cover the 7- and 9-word layouts. A C emitter covers the 3-, 4- and 6-word layouts; any unknown mask goes to the public API.
- Save the FPU control word, set PC24 with round-to-nearest, and restore it on every exit. That costs about 18 clocks per flush and saves about 14 per vertex.
- Reserve 4·(1 + 15N) bytes per packet before writing anything. If room is short, call `makeRoom` and reload `fifoPtr`.

**4.4 Transform and emit loop** (7-word strip or fan; vertex i is finished while vertex i+1 is transformed):

```
; esi = slot i, edi = next FIFO dword, p = header slot, k = vertices in this packet
; FPU: oow(i) on top after the previous divide
loop:
 A: fld X'i ; fmul st,oow ; fld Y'i ; fmul st,oow
    fstp tx[i&1] ; fstp ty[i&1]                 ; L1 temps, kept by parity
 B: (FP)  X',Y' rows of v(i+1)                  ; fld v ; fmul [m] ; faddp, FXCH-scheduled
          zs = Z'i*oow ; ss = s0i*kS0*oow ; ts = t0i*kT0*oow    ; kept on the stack
    (int, in FMUL latency gaps)
          mov eax,tx ; mov ebx,ty ; guard(eax,ebx) ; jnz fail_i  ; predicted not taken
    in address order, one uncached store per >= 4 FP instructions:
          mov [edi],eax ; mov [edi+4],ebx ; mov ecx,[esi+28] ; mov [edi+8],ecx
          fstp [edi+12]=zs ; fst [edi+16]=oow (Wb) ; fstp [edi+20]=ss ; fstp [edi+24]=ts
          interleaved with the Z',W' rows of v(i+1)
    fst tw ; fdivr [one]                        ; oow(i+1), 19 clocks
 C: (integer work inside the divide, <= 19 clocks; the last stores drain here)
          add edi,28 ; add esi,32 ; inc k
          mov edx,tw ; cmp edx,NEAR ; jl fail_next ; cmp edx,FAR ; jg fail_next
          cmp k,15 ; je split                   ; commit, open a DDDDDD packet at edi
          dec n ; jnz loop
commit:   if k: [p] = cullStripHdr | fan<<22 | parity<<24 | k<<6 | cmd
          *fifoRoom -= (edi-p)*4 ; *fifoPtr = edi   ; k = 0: write nothing
guard(x,y) on IEEE bits: ((x & 0x7fffffff) > (x<0 ? GN : GP)) | the same for y
          GP = bits(width+G), GN = bits(G): accepts x in [-G, width+G], y in [-G, height+G]
fail:     commit the k good vertices (the failed one is never written), then the slow path
```

- **9-word layout:** S1 and T1 add 4 FMULs and 2 FSTPs and are written last. S0 and T0 are stored before S1 and T1 are computed, so the stack stays within 8 registers.
- **GL_TRIANGLES:** same loop with BDDBDD packets of k = 3m ≤ 15 vertices. A failure ends the packet at whole triangles; only the failed triangle goes to the slow path.
- **Orthographic (W ≡ 1):** no divide, oow = 1, about 40 clocks per vertex.

**4.5 Clipping**
- **Near and far** are integer compares on W's bits inside the divide; a negative W compares below NEAR.
- **The divide is issued for every vertex**, because it overlaps the previous vertex's stores; a failed vertex simply never uses the result. Testing W before the divide would add about 4 clocks to every vertex to save a divide on fewer than 1 %.
- **x and y:** a guard band of G pixels plus `grClipWindow` set to the viewport.
  - Start at G = 0, which clips x and y in software as 3dfx does, so the pixels walked are the same as 3dfx's.
  - Sweep G over 0, 32, 128, 512 and the maximum, reading pixelsIn per frame from `grSstPerfStats` each time. The maximum, with a 16-pixel margin, is 1,391 (x) / 1,551 (y) at 640x480 and 1,231 / 1,431 at 800x600.
  - Expected value is about 1 % either way: even at G = 0 the slow path costs only about 50-70k clocks per frame.
- **Slow path** (C, in a cold section):
  1. Take the triangles that touch the failed vertex.
  2. Clip them in clip space (Sutherland-Hodgman) against the failing planes, one divide per new vertex.
  3. Emit each result as a fan; a strip's parity goes into the cull-sign bit (header XOR 1<<24).
  4. Resume the fast path at the next two consecutive good vertices.

**4.6 Primitive mapping**
- TRIANGLE_FAN and POLYGON: fan packets (BDDDDD with the fan bit, then DDDDDD every 15 vertices; the hardware keeps the centre).
- TRIANGLE_STRIP and QUAD_STRIP: strip packets, with ping-pong handling the alternating winding.
- QUADS: one 4-vertex fan per quad, 1 + 4N words, against 2·(1 + 3N) today.
- TRIANGLES: BDDBDD, up to 5 triangles per packet.
- Lines, points, flat shading and polygon modes go through the public Glide calls in C; Quake II uses none of them on the hot path.

**4.7 Culling**
- Default is hardware culling. The header copies the cull bits from Glide's `cullStripHdr`; the MiniGL sets them with `grCullMode` from glFrontFace, glCullFace and the y origin.
- For BDDBDD packets, keep the cull bit and set the ping-pong-disable bit (25). This must be verified in 86Box and on the real card; the fallback is to clear the cull bit.
- Software culling with strip splitting would save about 8.6k words per frame for about 10 clocks per triangle, which nets ±1 %. Measure it rather than assume.

**4.8 Depth**
- The word counts cannot tell which depth buffer 3dfx uses. The 7- and 9-word sizes fit both:
  - a Z-buffer: x, y, ARGB, Z, Wb, S, T [, S1, T1];
  - a W-buffer with the `GR_STWHINT_W_DIFF_TMU0` hint: x, y, ARGB, Wb, W0, S, T.
  - A plain W-buffer would give 6 and 8 words, and those never appear.
- The W-buffer reading fits glDepthRange naturally: Wb scaled for depth, the true 1/w sent as W0 for perspective texturing.
- Our Glide supports both: `grDepthBufferMode` Z or W (each with or without COMPARE_TO_BIAS), `grDepthBiasLevel`, `grDepthBufferFunction`, `grDepthMask`, and the hint.
- Both cost one FMUL and one store per vertex, so the choice only matters for matching 3dfx's picture. Decide it from trace M1.
- Default until then: Z-buffer with the folded depth range, exact for the weapon's `glDepthRange(min, min + 0.3·range)` and for gl_ztrick 1.

**4.9 Textures**
- **Binds:**
  - Precompute per texture object and per TMU the Glide arguments: start address, `GrTexInfo`, evenOdd, filter, clamp, mipmap and LOD bias.
  - Call `grTexSource` and the changed parameter calls only when that TMU's binding actually differs.
  - Raw register blocks would bypass the shadow registers that `grTexSource` and the download restore keep, to save at most 1 %.
- **Lightmaps** (glTexSubImage2D sub-rectangles of 128×128 blocks):
  - Convert RGBA8 to 16-bit into a host shadow copy of each texture, about 6 clocks per texel.
  - Download with `fxV2XTexDownloadRect`. Round x down to even and the width up to even; the extra texels come from the shadow.
  - Fallback: `grTexDownloadMipMapLevelPartial` rows from the same shadow.
  - Texture download is 2.1 % of the frame today, about 139k clocks, roughly 20 full-width 17-row updates of 1,130 words. The rectangle saves up to about 1.7-2 % of the frame.
  - The real row traffic comes from M1. GLQuake and Hexen II update full-width rows, so they gain nothing here.

**4.10 Cache budget**
- The I-cache is 8 KB (2-way, 32-byte lines). Hot code is about 2.2-2.5 KB:
  - API entry points about 0.5 KB, glEnd dispatch about 0.2 KB, 7-word loop about 0.7 KB, 9-word loop about 0.85 KB;
  - the slow path, state code and the C emitter live in a separate cold section;
  - loop heads are 32-byte aligned, and there are no jump tables inside the loops.
  - This replaces 3dfx's MiniGL hot code plus Glide's two hot triangle routines.
- The D-cache holds the vertex buffer plus constants, about 2.3 KB.

## 5. Private glide2x export

The MiniGL declares this interface itself (MIT); our Glide implements it (GPL). The names are ours and can be changed.

```c
#define FXV2X_ABI 1
typedef struct FxV2XTransport {
  FxU32   abi;                  /* FXV2X_ABI */
  FxU32   size;                 /* sizeof(FxV2XTransport) */
  FxU32 **fifoPtr;              /* &gc->cmdTransportInfo.fifoPtr: next FIFO dword */
  FxI32  *fifoRoom;             /* &gc->cmdTransportInfo.fifoRoom: bytes left before makeRoom */
  const FxU32 *cullStripHdr;    /* sMode<<22 | paramMask | 3, cull/sign/ping-pong as Glide set them */
  const FxU32 *paramMask;       /* bits [21:10] + packed-colour bit 28 */
  const FxI32 *vertexBytes;     /* &_GlideRoot.curVertexSize = (2+params)*4 */
  const FxU32 *stateSerial;     /* incremented in _grUpdateParamIndex and _grUpdateTriPacketHdr */
  FxU32   flags;                /* bit 0: vertex continuation (V2TC) live */
  void (FX_CALL *makeRoom)(FxI32 bytes); /* if (fifoRoom < bytes) _FifoMakeRoom(...); may wrap */
  void (FX_CALL *forget)(void);          /* V2TC_FORGET(); no-op unless V2TC is built in */
} FxV2XTransport;

FX_ENTRY const FxV2XTransport * FX_CALL fxV2XGetTransport(FxU32 abiWanted);

FX_ENTRY FxBool FX_CALL fxV2XTexDownloadRect(GrChipID_t tmu, FxU32 startAddress,
    GrLOD_t thisLod, GrLOD_t largeLod, GrAspectRatio_t aspectRatio,
    GrTextureFormat_t format, FxU32 evenOdd,
    FxU32 x, FxU32 y, FxU32 w, FxU32 h, const void *data, FxU32 strideBytes);
```

**`fxV2XGetTransport`:**
- Returns NULL, and the MiniGL then uses the public API, when:
  - `abiWanted` is not 1;
  - it is called before `grSstWinOpen`;
  - `SSTV2_CMDFIFO_NOHOLES` is set;
  - the switch `FX_V2_CMD_TRANSPORT=0` is set (the name our Glide 3 already uses).
- The pointers become invalid at `grSstWinClose`. Fetch them again after every `grSstWinOpen` (for example after vid_restart).

**Rules for the caller:**
- Never call any Glide function while a packet is open.
- Never emit while the MiniGL holds an LFB lock.
- Reserve room for the whole packet before writing any of it.
- Write the vertex words in address order and the header slot last.
- Never write a vertex that might still be abandoned, and never move `fifoPtr` backwards.
- If flags bit 0 is set, call `forget()` before the next public `grDraw*` call.

**Packet 3 words** (N = vertexBytes/4, k = 1 to 15):
- Strip start: `cullStripHdr | k<<6 | 1<<3` (BDDDDD). A restart at odd parity XORs `1<<24`.
- Fan start: the same, plus `1<<22`.
- Continuation: `cullStripHdr | fan<<22 | k<<6 | 2<<3` (DDDDDD). The hardware keeps the strip parity and the fan centre across packets.
- Independent triangles: `cullStripHdr | 1<<25 | k<<6 | 0` (BDDBDD), with k = 3m.
- A packet is 1 + k·N words: the header, then the vertex words in Glide's order.

**`fxV2XTexDownloadRect`:**
- Accepts only 16-bit formats, even x and even w, with `data` pointing at texel (x, y). Anything else returns FXFALSE and writes nothing.
- Reuses the prologue and restore of `grTexDownloadMipMapLevelPartial`, refactored into shared helpers:
  - prologue: packet 4 with textureMode, tLOD and texBaseAddr, 4 words;
  - one packet 5 per row t from y to y+h−1:
    - word0 = `3<<30 | (w/2)<<3 | 5` (texture port, all bytes enabled);
    - word1 = `((tmu<<21) | (thisLod<<17) | (t<<9) | 2x) & 0x1FFFFFF`;
    - then w/2 data dwords, with texel x in the low half;
  - restore: 4 words.
- Total: 8 + h·(2 + w/2) words.

## 6. Risks, most severe first

1. **The profile base is a single sample.** The one profile was taken before MaxPhysPage, with sound on and a sampler costing about 18 %. The real saving could be 70-100 % of the base estimate. Phase 1 gives a measured number quickly, and the pessimistic case still beats 3dfx's best build.
2. **FIFO protocol bugs hang the board.** Causes: a wrong vertex count, a layout that differs from `paramMask`, writing past the reserved room, calling Glide with a packet open, or the FIFO wrap. Mitigations:
   - the state serial;
   - a debug validator that copies each packet to an L1 ring and parses it again;
   - host-side tests of header building, word order per mask, room and wrap, and the clipper, plus the asm emitter checked bit for bit against the C emitter;
   - first runs in 86Box, where `fifoscan.py` decodes the stream.
3. **The CPU-to-CMDFIFO write rate on the Deskpro's 430HX is unknown** (PCI bursting unknown). At about 15 clocks per dword the loop becomes bus-bound: about 105 clocks per vertex, +0.17M per frame. Measure it first (M0).
4. **Hardware culling behaviour is unverified:** cull sign against the y origin, strip ping-pong, culling in BDDBDD packets. So is the fill cost of walked-but-clipped pixels in the guard band. 86Box may differ from the real card, so verify on both.
5. **Pixel-identical output is unlikely.**
   - PC24 math, 1/16-pixel snapping and colour rounding give scattered edge pixels and ±1 LSB differences.
   - The conventions must come from M1, not from screenshot differences alone: y origin and half-pixel rule, texel scale, ooz formula, colour rounding, combine modes.
   - Judge the result with a difference metric using the existing shot harness (`plans/mglshot1221.json`).
6. **Texture coordinate range.** The TMU's s/w and t/w are fixed point, I believe 14.18 (±8192); check the register table. Repeating world textures with large s could overflow. The fix is to shift s and t by a whole number per primitive when either exceeds a threshold; Quake II's near plane keeps oow at or below 0.25.
7. **Compatibility surface** across Quake II, SiN, Kingpin, Half-Life/Counter-Strike, GLQuake and Hexen II:
   - export every GL 1.1 entry point (3dfx's build exports 737 symbols), plus the wgl functions, the minidriver SwapBuffers and pixel-format paths, and `gl3DfxSetPaletteEXT`;
   - match each title's renderer-string test (Quake II needs "voodoo");
   - build the list from each title's import tables and GetProcAddress strings.
8. FMUL throughput (1 or 2 clocks), branch-target-buffer misses and address-generation stalls: about ±10 % on the vertex loop.
9. Leaving the FPU at PC24 would change Quake II's own math, so the control word must be restored on every exit path.

## 7. Measurements to run next (none were run for this)

- **M0, CMDFIFO write rate on .243:** time 16k dwords of packet-0 NOPs with RDTSC, both back to back and spread across FP work, in a Glide self-test. This sets the bus term of the model.
- **M1, black-box trace at our own DLL boundary:** run demo1 under 3dfx's MiniGL on our glide2x with `FX_V2_TRACE`. Log the arguments of:
  - `grDepthBufferMode`, `grDepthBufferFunction`, `grDepthMask`, `grDepthBiasLevel`;
  - `grHints`, `grSstOrigin`, `grClipWindow`, `grCullMode`, and the combine and blend calls;
  - `grTexSource` call counts and the row ranges of `grTexDownloadMipMapLevelPartial`.

  Alternatively, a `fifoscan` snapshot answers Z against W0 directly (mask bit 12 against 14). Optionally, a GL-side logging shim of ours in front of 3dfx's MiniGL would pair GL inputs with Glide outputs to fit the conventions exactly.

  This observes only interfaces, never 3dfx's code. **The synthesis agent should confirm it fits the clean-room rules:** they allow inference from existing measurements, and this would be a new one.
- **M2:** host-side tests in the `tests/native` pattern.
- **M3:** 86Box shot cells and `fifoscan`.
- **M4, .243 batches:** 5 runs per arm on clean boots, sound off and on, at 640x480 and 800x600. Arms:
  - 3dfx MiniGL on stock glide2x;
  - 3dfx MiniGL on our glide2x;
  - our MiniGL (a) on stock glide2x;
  - our MiniGL on our glide2x with the transport switched off;
  - our MiniGL (b) on our glide2x.
- **M5:** the guard-band sweep with pixelsIn.
- **M6:** a `FX_V2_PROF` profile of our MiniGL to check the 80/90 clocks per vertex.
- **Optional, later:** `GL_EXT_compiled_vertex_array` with a real `glArrayElement` and `gl_vertex_arrays 1`. Each model vertex would be transformed once instead of about three times, worth about 0.15-0.28M clocks per frame. It changes a Quake II setting, so benchmark it as its own arm.

## 8. What I read

- **Voodoo2 spec r1.16**, fetched from bitsavers through the trailing-edge mirror:
  - §5 registers, including 5.3, 5.16-5.17, 5.22, 5.34-5.35, 5.61 (cmdFifoBump), 5.66, 5.69-5.85 and the fbiInit7 hole-counting bit;
  - §10 texture memory and load format;
  - §11.3 CMDFIFO, including 11.3.1.2 and packets 0-5;
  - §12.2 and §12.4.
- **Our Glide 2 (cvg)**, read-only export of the fork at 7ab0eb3:
  - glide2x/cvg/glide/src: gdraw.c, xdraw2.asm, xdraw2.inc, fxglide.h, gglide.c, fifo.c, gtex.c, gtexdl.c, xtexdl.c, gpci.c, Makefile.mingw;
  - incsrc/cvgdefs.h, init/util.c, swlibs/fxmisc/v2prof.h.
- **Our Glide 3 (cvg):** glide3/src/diget.c (the transport); distrip.c, gaa.c and gglide.c by grep only.
- **id Software's GPL Quake II**, only to learn which GL calls, states and extensions it uses; no code taken: gl_rmain.c, gl_mesh.c, gl_rsurf.c, gl_draw.c, gl_warp.c, gl_light.c, gl_image.c, gl_rmisc.c, gl_model.c, qgl_win.c, glw_imp.c, gl_local.h.
- **The voodoo2 lane:**
  - README.md, out/BUILD.txt, research/2026-12-19/02 and 03, plans/mglshot1221.json;
  - results: `o2_prof` (prof.txt header, qconsole.log, results.json), the `vm-fanstat` trace with the V2FANSTAT counts, and the mgl1221, tc1221, mpp1221 and snd1221 tables.
- **3dfx MiniGL binaries** (mgl226, mgl145, mgl148, q2_3dfxgl): export and import tables (`objdump -p`) and strings only, no disassembly.
- **Not opened:** anything under `retro-3dfx/"3dfx Driver Code"`, or any other 3dfx OpenGL, MiniGL or LIBGL source.
- **The OpenGL 1.1 spec was not fetched.** The GL rules used here (depth range, clip volume, colour clamping, strip winding) are the standard ones and should be checked against the spec during implementation.

No repository file was changed, and no fleet machine or VM was contacted. The downloaded spec and the Quake II sources are in `/tmp/claude-1000/s/853737761776/scratchpad/minigl/dl/spec/` and `/tmp/claude-1000/s/853737761776/scratchpad/minigl/dl/q2/`.
