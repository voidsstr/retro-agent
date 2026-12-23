# Voodoo 2: the transport on the deployed Glide 2 - fork `voodoo2-g3-xport2` (2026-12-23)

Voodoo 2 lane of the clean-room stack. Fork `voidsstr/retro3dfx-glide` (GPL), Glide 2 for
`.243` (P54C 166, Windows 98 SE, Voodoo 2).

WP8 of `docs/v2-minigl-plan.md` (mglx step C) needs a glide2x that exports
`fxV2XGetTransport`. Until today that export lived only on branch `voodoo2-g3-xport`. That
branch left `voodoo2-g3` at `9b594e6`, before two fixes that are now deployed:
- the dither fix (`eb967c4`);
- the vertex colour sent unpacked (`3184842`), with its own setup procs (`e2706dd`).

The Glide 2 deployed beside Quake II on `.243` is **cff8df2d**, built from `e2706dd`
(`../iter1222/README.md`). This work puts the transport on that Glide.

**Nothing here ran on `.243`.** This is a host build with host and Wine evidence. Four plans
now name this build: two for the inert check and two for step C. None of them has run.

## State

| | |
|---|---|
| fork branch | `voodoo2-g3-xport2`, pushed; head **`bd0cd78`** (the DLLs' sources are `2c02e4c`'s) |
| commits | `174026f` merges `voodoo2-g3-xport` `26b5243` onto `e2706dd`; `2c02e4c` states the transport's contract for unpacked colour and builds the packet oracle in the shipped form; `bd0cd78` adds the oracle's `setstate` directive and touches only `glide2x/cvg/glide/pktref/` |
| builds | `out/` (gitignored); `candidate_BUILD.txt` is its `BUILD.txt` |
| deployed | no. `.243` still runs cff8df2d (`e2706dd`) |
| plans that use it | `../../plans/xport_inert.json`, `xport_inert_shot.json`, `mglx_gate_c.json`, `mglx_shot_c.json`, all NOT RUN |
| raw evidence | `~/.retro-fleet/v2-evidence/2026-12-23/xport2_q2b/` (the Wine run's g2rec log, zstd; its logs; the replay results; the two DLLs it loaded) |

| DLL (`out/`) | md5 | bytes |
|---|---|---|
| `glide2x_v2.dll` (asm setup; what Quake II uses) | `91c78e4aef8adf72ede5a15063f5ec2b` | 239630 |
| `glide2x_v2_c.dll` (C setup) | `98963b96e9e6afa2516145506223ce37` | 239118 |
| `glide2x_v2_tc.dll` | `3c5db50501a9fdeccf23f802e531a50b` | 241678 |
| `glide2x_v2_tcn.dll` | `06c29640b5000713157afd5f337367d2` | 242190 |
| `glide2x_v2_tcs.dll` | `b22b9be3fa5f0a9689cfda7334f8b9bb` | 242190 |
| `glide3x_v2.dll` | `63dc4ae6aade6675a2ee98dfb57372ab` | 262158 |

Rebuild with the clone at `2c02e4c` or `bd0cd78` (`out/` is gitignored, so a run elsewhere
needs this). [V] `git diff --stat 2c02e4c bd0cd78 -- glide2x glide3x swlibs` lists only the
seven `pktref/` files, none of which a DLL build reads, so `out/` was not rebuilt for
`bd0cd78` and its md5s stand:

    GLIDE_V2_TREE=$PWD/voodoo-cleanroom/build/v2fork-xport2 \
    V2_OUT=$PWD/voodoo-cleanroom/voodoo2/results/xport2_1223/out \
    bash voodoo-cleanroom/voodoo2/build-v2.sh

- [V] The lane's P54C audit lists only the three mingw runtime functions it allows, in all six
  DLLs.
- [V] No 3dfx art signature (`art-signatures.txt`) in any of them.
- [I] The md5s depend on where the tree sits: `--enable-auto-image-base` hashes the path into
  the image base. Built elsewhere, the bytes differ and the code does not (see "Same code"
  below).

## The merge (`174026f`)

| file | both branches changed it? | what was decided |
|---|---|---|
| `.gitignore` | yes: **conflict** | Both added a block for the same build outputs (`glide.res`, `glide2x.def`, the `*_us.def` copies). Kept xport's anchored list: iter's unanchored `*.res` and `glide2x.def` also matched the h3/h5 trees' TRACKED files of those names. [V] After a build, `git status --ignored` lists the same ten generated files in a checkout of each branch. |
| `fxglide.h` | yes, merged cleanly | iter's hunks (dither policy, colour procs, unpacked proc externs) and xport's one (`extern FxU32 _grV2XSerial`) are in separate regions. Read after the merge. |
| `gglide.c` | yes, merged cleanly | iter chooses the unpacked setup proc in `_grUpdateTriPacketHdr`; xport adds three serial increments. The increment stays that function's last statement, after the proc choice and the header writes. Read after the merge. |
| `gsst.c`, `init/util.c`, `init/sst1init.[ch]`, `pktref/` | xport only | taken as they were |
| `Makefile.mingw`, `gpci.c`, `xdraw2.*`, `v2dither.h`, `glide3x/` | iter only | taken as they were |

The merge message lists every file with its reason.

## Does the transport tell the truth under unpacked colour?

What `fxV2XGetTransport` describes, against what the shipped build (`GLIDE_PACKED_RGB=0`,
`GLIDE_UNPACKED_PROCS=1`) sends. Source walk of the merged tree, then checked by the oracle.

| the transport says | what the build does | how it was shown |
|---|---|---|
| `*paramMask` = header bits 21:10; bit 28 (packed colour) set only by a `GLIDE_PACKED_RGB=1` build | `_grRebuildDataList` sets bit 28 only `#if GLIDE_PACKED_RGB` (gglide.c 2539) | [V] source; [V] oracle: every shipped layout line has `paramMask=0x0000....`; the packed record has `0x1000....` |
| a vertex = x, y, then each parameter word in the data list's order: R, G, B, A, 1/z, 1/w, W0, S0, T0, W1, S1, T1 | the unpacked procs (`_trisetup[_cull]_urgb`/`_uargb`) send R, G, B, (A) from the vertex, then walk the rest of the list | [V] source (fork xdraw2.inc, gxdraw.c); [V] oracle: (255, 128, 0, 255) is sent as 0x437f0000 0x43000000 0x00000000 0x437f0000 after x and y |
| `*vertexBytes` = 4 x (2 + parameter words) | `_GlideRoot.curVertexSize = (2 + params) << 2` (gglide.c 2530) | [V] oracle: 32 bytes for RGB + A + Z + W (8 words); 20 in the packed form |
| `triSetupProc`: Glide's own choice | `_grUpdateTriPacketHdr` picks it (e2706dd's `TRISETUP_RGB` or `TRISETUP_ARGB`, `GLIDE_UNPACKED_PROCS`), then writes `paramMask`, `cullStripHdr`, `triPacketHdr`, then bumps the serial | [V] source |
| `*stateSerial` changes after any change of the above | bumped in `_grUpdateParamIndex`, at the top of `_grRebuildDataList`, and as the last statement of `_grUpdateTriPacketHdr`, which every rebuild and `grCullMode` end in | [V] source; [V] the oracle's serial check over every example and the whole Quake II replay (below) |

Packed-colour code is not compiled into the shipped form at all:
- [V] Every source line that names `RGBA_COMP`, `RGBA_COMP_CLAMP`, a `kPack*` constant or the
  pool's `fBiasHi`/`fBiasLo` sits in an `#if GLIDE_PACKED_RGB` branch. That is 87 logical
  lines: fxglide.h 16, gaa.c 31, gdraw.c 28, gxdraw.c 8, gpci.c 2, fxgasm.c 2.
- [V] **Poison build.** `tools/poison.h` (`#pragma GCC poison` of all those names) was added to
  every C compile with `-include`, in a full `build-v2.sh` of `2c02e4c`.
  - It built, and the six DLLs were byte-identical to the same build without it.
  - Control: the same compile lines with `GLIDE_PACKED_RGB=1` fail in 24 of 26 files, gaa.c,
    gdraw.c and gpci.c among them. In the C variant, 25 of 27, gxdraw.c among them.
- [V] **The asm.** The four `xdraw2.inc` lines that read `fBiasHi`/`fBiasLo` sit under
  `%IF GLIDE_PACK_RGB`. `xdraw2.asm` builds a proc with `GLIDE_PACK_RGB 1` only
  `%IF GLIDE_PACKED_RGB`.
  - The built `glide2x_v2.dll` has no packed proc. Its setup procs are `__trisetup`,
    `__trisetup_cull` and the `_urgb`/`_uargb` pairs.
  - The generated `fxgasm.h` defines no `fBiasHi`/`fBiasLo`: its generator (`fxgasm.c`
    149-154) writes them only `#if GLIDE_PACKED_RGB`.

So the RGBA_COMP sequencing fault of the packed form cannot reach a 2c02e4c DLL. That fault
sent (255, 128, 0, 255) as 0xffffff00 instead of 0xffff8000 (fork `pktref/README.md`,
"Packed colour").

**A correction to `2c02e4c`'s commit message.** It says `paramMask` is written "only in
`_grUpdateTriPacketHdr`". That is wrong for `paramMask`: `_grRebuildDataList` also builds it
from scratch (gglide.c 2332-2540) before it calls `_grUpdateTriPacketHdr`. The serial is
still right: `_grRebuildDataList` bumps at its top, and the call it ends in bumps again after
the last write. The merge message (`174026f`) has it right. The commit is pushed, so it is not
amended; `bd0cd78`'s message carries the correction (review of 2026-12-23, R1 6).

## The oracle (`pktref/`) in the shipped form

`fork_pktref` links the fork's own `gglide.c`, `gxdraw.c` and `gdraw.c` over a FIFO in memory.

What changed in `2c02e4c`:
- **The default build is the shipped form.** `build.sh` names `-DGLIDE_PACKED_RGB=0` once, so a
  tool can change it in one place.
  - `check` prints `colour: unpacked` and compares `examples/*.out` and `*.seq.out`.
  - With the define at 1 it compares `*.packed.out` and `*.packed.seq.out`.
- **The serial.** Every `layout` line ends with `serial=+N`: how far that call moved the
  transport's state serial. A state directive moves it +2 (`_grRebuildDataList`, then
  `_grUpdateTriPacketHdr`), a `cull` directive +1. The oracle exits 3, naming the field, when
  `paramMask`, `cullStripHdr` or the vertex size changed and the serial did not.
- **`cull <mode>`.** A new directive that calls the public `grCullMode`.
- **The examples.**
  - The 2026-12-22 recordings became `*.packed.out`. They are byte for byte the old ones once
    `serial=+2` is removed from each layout line.
  - New shipped-form recordings: colour 50 words (packed: 32), params 86 (80), split 155 (105),
    cull 30 (30). In `split`, 52 bytes of room now take two 24-byte vertices before Glide asks
    for more, where they took three 16-byte ones.
  - New `serial.txt`: state and cull lines, a `grCullMode` layout equal to a full rebuild's,
    then a fan and two triangles, one of them culled.
  - In the shipped form `fork_pktref_seq` (RGBA_COMP sequenced) prints exactly what
    `fork_pktref` prints: nothing uses RGBA_COMP.

Checked 2026-12-23:

| check | result |
|---|---|
| `build.sh check`, shipped form | [V] 10 match, 0 differ |
| `build.sh check`, packed form (define at 1, in a linked copy) | [V] 10 match, 0 differ |
| `fork_pktref.exe` (mingw, the DLL's flags) under Wine, the five examples | [V] byte-identical to `examples/*.out`, 371 words |
| mutation: `_grUpdateTriPacketHdr`'s bump removed | [V] 0/10 match; `serial.txt` exits 3 at its line 6: `cullStripHdr changed 0x02003c03 -> 0x01803c03 and the state serial did not move` |
| mutation: `_grRebuildDataList`'s bump removed | [V] 0/10 match |
| mutation: G and B swapped in the data list | [V] 8 differ |
| mutation: packed-colour bit forced on | [V] 8 differ |

**`setstate` (`bd0cd78`, review of 2026-12-23, R1 7).** The `state` directive calls
`_grRebuildDataList` directly, so no recording ran the first of the three bumps, the one in
`_grUpdateParamIndex`: the path `grGlideSetState`, `grHints(GR_HINT_STWHINT)` and
`_grValidateState` take. `setstate key=<n> ...` calls the public `grGlideSetState` (in
`gglide.c`, linked already) with a copy of the gc's state; the keys are the fields
`_grUpdateParamIndex` reads. `examples/setstate.txt` walks RGB + 1/z, + A + 1/w, + S0 T0,
+ W0 (`hints=2`) and a cull change.

| check | result |
|---|---|
| `build.sh check`, shipped form | [V] 12 match, 0 differ; the ten older recordings unchanged |
| the packed form, through `voodoo2/tools/pktref_build.sh ... packed` | [V] 12 match, 0 differ; `colour=packed` proven |
| every `setstate` line | [V] `serial=+3`, the same state twice included; paramIndex 0x05, 0x05, 0x0b, 0x2b, 0x3b |
| mutation: `_grUpdateParamIndex`'s bump removed | [V] 10 match, 2 differ: `setstate` only. The exit-3 check cannot see it, because the next two bumps move the serial before any field changes; the recorded `+3` does |
| not covered | `grHints` itself (diglide.c) and `_grValidateState` (gsst.c) are not linked: both reach the layout only through `_grUpdateParamIndex` [V source] |

## Same code: the only differences are the transport, the serial and the mode record

The source diff `e2706dd..2c02e4c`, outside `pktref/` and `.gitignore`:

| file | added / removed | what |
|---|---|---|
| `gsst.c` | +132 / 0 | `fxV2XGetTransport`, its two helpers, the contract |
| `fxglide.h` | +7 / 0 | `extern FxU32 _grV2XSerial` |
| `gglide.c` | +3 / 0 | the three `_grV2XSerial++` |
| `init/util.c` | +58 / -4 | the CMDFIFO mode record: a per-board array and `sst1InitNoteCmdFifoMode`/`sst1InitCmdFifoMode`. Four notes: three `ISET`s of fbiInit7 (one over two lines) rewritten to compute the value, write it and note it, and one note after a write that already had the value |
| `init/sst1init.c` | +1 / 0 | `sst1InitRegisters` notes the mode it writes |
| `init/sst1init.h` | +4 / 0 | the two prototypes |

The built DLLs say the same.

**1. Same code once moved to one image base** (`tools/pecmp.py`). It applies one DLL's base
relocations for the other's image base, then compares every section and the export table.
- [V] Each of the six `../../out/` DLLs (cff8df2d and its siblings) is the same code and data
  as `e2706dd` rebuilt at one fixed path.
- [V] Each of the six `out/` DLLs here is the same as `2c02e4c` rebuilt at that same path.
- [V] Control: cff8df2d against 91c78e4a is reported DIFFERENT.
- So the function compare below, made on the two rebuilds, holds for the real files.
- [V] Exports: Glide 2, 528 → 532. Added: `fxV2XGetTransport`, `fxV2XGetTransport@4`,
  `_fxV2XGetTransport`, `_fxV2XGetTransport@4`. None removed.
- [V] Glide 3: 396 exports. Byte-identical between the two rebuilds at one path.

**2. Function by function** (`tools/fncmp.py`, mingw objdump of the unstripped `.full` images).
Before comparing, it normalises the code:
- every in-image address becomes the symbol it names, and a string reference becomes the
  string's text;
- padding is dropped, and branch targets inside a function become labels;
- jump encodings (short or near) compare equal, and `CSWTCH.N` switch tables are compared by
  their contents.

The builds compared were made with `-D__LINE__=0` added to the C flags, because `__LINE__` is
compiled into the FIFO macros and the source lines moved.

| `e2706dd` → `2c02e4c` | glide2x_v2 (asm setup) | glide2x_v2_c | glide3x_v2 |
|---|---|---|---|
| functions | 511 → 517, 504 identical | 470 → 475, 463 identical | 570, all identical |
| only in `2c02e4c` | `_fxV2XGetTransport@4`, `__grV2XMakeRoom@4`, `__grV2XForget@0`, `_sst1InitCmdFifoMode`, `_sst1InitNoteCmdFifoMode`; `__grUpdateTriPacketHdr` (now out of line; it was inlined) | the same five | - |
| differ | 7 (below) | the same 7 | - |
| switch tables | 4 and 4, contents identical | 4 and 4, identical | - |

The seven functions that differ, and why ([V], read from the diffs):

| function | changed instructions | why |
|---|---|---|
| `__grUpdateParamIndex@0` | 3 | exactly `mov _grV2XSerial,%eax; inc %eax; mov %eax,_grV2XSerial` |
| `__grRebuildDataList@0` | 111 (136 → 70 instructions) in the asm variant; 11 (87 → 91) in the C variant | the bumps. In the asm variants the inlined header update also became a jump to `_grUpdateTriPacketHdr` |
| `_grCullMode@4` | 75 (76 → 6) in the asm variant; 8 in the C variant | now a jump to `_grUpdateTriPacketHdr`; in the C variant, the bump inside the inlined update |
| `_sst1InitCmdFifo@24` | 101 | its two mode notes (master and slave), inlined: each a loop over the boards and one store |
| `_sst1InitCmdFifoDirect@28` | 116 | the same, for its two notes (CMDFIFO off, CMDFIFO on) |
| `_sst1InitRegisters@4` | 3 | `call _sst1InitNoteCmdFifoMode(sstbase, 0x8080000)` (`SST_FBIINIT7_DEFAULT`) |
| `_sst1InitClearBoardInfo` | 1 | a label only: the loop end is `&sst1BoardInfo + 0x11ac` in both, and the symbol nearest that address changed |

- [V] Register access is unchanged (`tools/hwseq.py`, all five Glide 2 variants, both kinds of
  build).
  - It compares `_sst1InitCmdFifo`, `_sst1InitCmdFifoDirect` and `_sst1InitRegisters`.
  - What it compares: the calls (register writes go through `sst1InitWrite32` and the PCI
    config calls) and the fenced register reads, by offset.
  - They match `e2706dd`'s, in the same order. The only extra is the one
    `sst1InitNoteCmdFifoMode` call in `_sst1InitRegisters`.
- [V] In the source, `_grUpdateParamIndex`, `_grRebuildDataList`, `_grUpdateTriPacketHdr` and
  `grCullMode` write no FIFO word and no register. They set gc fields, and now the serial.
- [V] Without `-D__LINE__=0` three more functions differ (`_grSstIsBusy@0`,
  `_grSstOrigin@4`, `_grSstResetPerfStats@0`), only in `__LINE__` immediates and in the label
  of a jump to the error path.
- [V] No function differs only in the `-D__LINE__=0` builds.
- [V] The tc, tcn and tcs variants show the asm variant's seven.

None of the seven writes the FIFO or a register that `e2706dd` did not. The serial is a counter
in memory. The mode record is a store into a static array.

## Same Glide stream with the transport unused (a Quake II demo under Wine)

The real DLLs need a Voodoo 2, and Wine has none, so they were not run there. Instead the
stream was recorded once and replayed through both trees' own code:

1. **Recording** (`tools/q2b.sh`). Quake II demo1 timedemo under Wine, in docker
   `retro-wine-gl:bookworm`, no network, its own Xvfb.
   - mglx at `MGLX_TRANSPORT=0`, step B (md5 `f888d53a`).
     - It was built from this worktree's `minigl/` at `af75b606`.
     - That tree carried another job's uncommitted change to one step B log message.
     - It never asked for the transport: g2rec logged 0 `@xport get`.
   - Over g2rec's FAKE glide2x (`596b975a`, P54C audit clean), every frame logged.
   - [V] 688 frames, 811.3 fps; `pkt: step B - MGLX_TRANSPORT=0`; no `!!!` line; g2rec ended at
     `grGlideShutdown`, uncapped (492 MB).
   - [V] 537,760 `grDrawTriangle` and 478,220 `grDrawPolygonVertexList` calls, equal to mglx's
     own counts; 0 `grCullMode` (mglx culls in software).
2. **Replay** (`tools/q2replay.py` → oracle directives; `tools/runora.sh`). The run became one
   input:
   - 1,015,980 draws and 3,612,461 vertices, bit-exact;
   - a `state` line before a draw wherever the parameter set or the cull mode had changed since
     the last one: 2,636.
   - The parameter sets come from g2rec's 7,718 `@xport layout` lines: g2rec's model of Glide's
     state, the same input for every oracle.

   It was replayed through three oracles, all in the shipped form:
   - A = `e2706dd`'s Glide files, driven by `26b5243`'s `fork_pktref.c`;
   - B = `2c02e4c`'s Glide files, the same driver;
   - B2 = `2c02e4c` with its own `fork_pktref.c`, which checks the serial.

| replay | A (`e2706dd`) | B (`2c02e4c`) | B2 (serial check on) |
|---|---|---|---|
| as logged (cull off) | `97e8f48d9877a41601feab58723bfeb6` | the same | the same |
| synthetic `cull negative` | `9442182366ab0d65859ec7be9a66f199` | the same | the same |
| synthetic `cull positive` | `3974b0d9da42b434678736f60fa8db8b` | the same | the same |

- md5 of the whole FIFO stream, ` serial=+N` removed.
- As logged: 35,126,836 words, 134 makeRoom calls, every one of the 1,015,980 draws done.
- Positive cull: 18,456,279 words and 70 makeRooms.
- [V] Every replay exited 0 with nothing on stderr. So in B2 the serial check found no layout
  change without a bump, anywhere in the demo.
- [V] Control: G and B swapped in a copy of B's data list gives `a8592c78...`. The replay sees a
  wrong word.
- [V] Later, the same three replays through `26b5243`'s own oracle, built unpacked by
  `voodoo2/tools/pktref_build.sh` (`ec4a016d`): the same three md5s and the same counts
  (`replay_results/*_26.*` and `oracle26_*` under the raw evidence folder).

What this proves and what it does not:
- [V] For every draw Quake II makes over mglx's step B, the C path of the two trees writes the
  same packets.
- The oracle runs Glide's C setup, not the asm setup that `glide2x_v2.dll` uses. [V] The
  function compare shows the asm setup (`_trisetup*`) identical in both builds.
- **So "the same stream" is the C path's.** [I] The asm setup writes the same words: nobody has
  compared it with the C path packet by packet. That diff (asm against C, the same draws) is a
  precondition of the first step C run: `gate.py`'s step C record names it (`asm_diff`), and
  `plans/mglx_gate_c.json` and `mglx_shot_c.json` say so (review of 2026-12-23, R1 3).
- The state calls (combine, texture, depth) were not replayed as calls: the replay sets the
  parameter set they lead to. [V] Their code is identical in both builds (function compare).
  The one function they share with the transport, `_grUpdateParamIndex`, differs only by the
  bump.
- With `FX_V2_CMD_TRANSPORT=0` the transport is never handed out, and the init code programs
  fbiInit7 and records the mode exactly as without the switch, in all four `SSTV2_CMDFIFO_*`
  settings. [V] A host build of the fork's own init and transport code over a fake register
  block shows it (`test_xport_switched_off_changes_no_cmdfifo_write_and_hands_out_nothing`).
- Not done: a run of this build on `.243`. That is `xport_inert.json` (fps within about 1 % of
  cff8df2d under 332ee07b) and `xport_inert_shot.json` (pixel-equal). Both NOT RUN.

## Tests (`tests/python/test_voodoo2_cmd_transport.py`, `test_v2_gate.py`)

| test | pins |
|---|---|
| the transport tests, now at `XPORT_PIN = 2c02e4c` | every earlier rule kept; the fbiInit7 harness now builds the shipped colour form |
| `test_xport_switched_off_changes_no_cmdfifo_write_and_hands_out_nothing` | `FX_V2_CMD_TRANSPORT=0`: every transport NULL; fbiInit7 and the record unchanged in all four CMDFIFO settings |
| `test_xport2_adds_only_the_transport_to_the_deployed_glide` | descends from `e2706dd` and `9d82302`; the code diff is exactly the table above |
| `test_xport2_shipped_colour_form_compiles_no_packed_colour_code` | the 87 lines all under `#if GLIDE_PACKED_RGB`, no other file names them, `Makefile.mingw` sets `=0` once |
| `test_pktref_oracle_builds_and_reproduces_its_recorded_examples` | the shipped form by default: `colour: unpacked`, 10 match |
| `test_pktref_packed_form_still_reproduces_its_records` | the packed records: 10 match |
| `test_pktref_records_the_shipped_unpacked_colour_and_keeps_the_packed_record` | the four float words; no bit 28; the packed 0xffffff00 / 0xffff8000 kept |
| `test_pktref_serial_moves_with_every_layout_change` | +2 per state, +1 per cull, in both forms; every layout line carries it (+3 for setstate) |
| `test_pktref_setstate_runs_update_param_index_and_moves_the_serial_by_three` | `PKTREF_PIN = bd0cd78`: +3 per setstate in all four recordings, the repeated state equal, the hint adds W0 |
| `test_pktref_records_catch_update_param_index_without_its_bump` | a copy without `_grUpdateParamIndex`'s bump: `10 match, 2 differ`, `setstate` only |
| `test_pktref_catches_a_layout_change_without_a_serial_bump` | a copy without the bump exits 3 with the message |
| `test_the_step_c_plans_name_the_builds_they_run` (test_v2_gate.py) | the four plans name 91c78e4a / `2c02e4c` and cff8df2d / `e2706dd`, nothing replaced since |

Each new assertion was broken once by hand and failed (for example: a guard widened to
`|| 1`, a use moved into an `#else`, `Makefile.mingw` set to 1, a recorded word changed, a
serial changed, the oracle's check disabled, a plan naming 0b4553a9).

## Open

- **Not run on `.243`.** `xport_inert.json` and `xport_inert_shot.json` come first (no mglx,
  no step C). Step C on silicon still needs a clean step C in the 86Box VM first, and the user
  present for the first run.
- **Another job has planned the same inert check under MiniGL 1.48**, the MiniGL `.243`'s
  Quake II runs: `plans/xport2_inert.json` and `xport2_inert_shot.json`, judged by
  `tools/inertjudge.py` (retro-agent `ec4a016d`). Those plans and this folder's plans all read
  `out/glide2x_v2.dll`. Keep `out/` as built: `candidate_BUILD.txt` holds its md5s.
- **mglx's x87 bodies cover only packed-colour layouts.** Over this build a vertex with
  iterated RGB is X Y R G B (A) Z W ..., so mglx writes those packets with its C body. That
  changes what step C costs on the P54C (F7: estimate 1.9-2.4M clocks a frame against 0.90M
  planned). Measure it.
- **The packet tools' oracle is `build/v2fork-xport2` since 2026-12-23** (review R2 9):
  `PKTREF_FORK` defaults there in `minigl/wine/q2pkt.sh`, `test_g2rec_xport.py`,
  `test_pktdiff.py`, `test_minigl_wine.py` and `minigl/README.md`. `test_pktdiff.py`'s frames are
  in the packed form, so it now builds its oracle packed through
  `voodoo2/tools/pktref_build.sh` (which proves the form) instead of `build.sh check`, which
  at `2c02e4c` and later builds the unpacked form. [V] `test_pktdiff.py` and
  `test_g2rec_xport.py` pass against `bd0cd78` (35 tests). Before 2026-12-23 it was `build/v2fork-xport`
  (`26b5243`).
  - [V] Built unpacked by `pktref_build.sh`, `26b5243`'s oracle writes the same packets as
    `2c02e4c`'s: the three demo1 replays above give the same three md5s, and four of the five
    examples match once ` serial=+N` is removed.
  - It cannot read `serial.txt`: the `cull` directive is new in `2c02e4c` (exit 2).
  - So moving the default to `build/v2fork-xport2` adds only the serial check.
- Step B and step C still differ in a few clipped polygons that are not convex on screen (an
  XFAIL in `test_minigl_wine.py`; the open decision in `minigl/CHANGELOG.md`). Not changed here.

## Tools (`tools/`, MIT)

| file | what |
|---|---|
| `pecmp.py A B` | same code and data once B is relocated to A's image base? |
| `fncmp.py A.full B.full [fn...]` | function-by-function compare, addresses symbolised; with names, the diffs |
| `hwseq.py A.full B.full fn...` | the calls and fenced register reads of each function, A against B without its mode notes |
| `poison.h` | the `#pragma GCC poison` list for the poison build |
| `q2b.sh <out> <mglx.dll> <fake glide2x.dll>` | the Wine recording run |
| `q2replay.py LOG OUT [--cull MODE]` | a g2rec log's draws as oracle input |
| `runora.sh <oracle> <input> <tag> <out>` | one replay: md5, directive counts, exit code |

The comparison builds used `voodoo2/build-v2.sh` with `HERE` set to the lane folder, run from
a worktree at a fixed path. The `__LINE__` builds also add `-D__LINE__=0` to `CPUFLAGS`; the
poison build adds `-include tools/poison.h`. `CPUFLAGS` reaches only the C compiles, not nasm.
