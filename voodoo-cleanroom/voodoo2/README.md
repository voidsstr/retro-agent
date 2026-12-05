# The Voodoo 2 lane — our Glide 2 for a plain Pentium

Open-source Glide 2.x for the Voodoo 2 ("cvg"), from 3dfx's 1999 GPL release,
via `sezero/glide` → fork **`voidsstr/retro3dfx-glide` branch `voodoo2`**.
It is built for the fleet's Voodoo 2 box, **`.243`**: a Compaq Deskpro 2000,
Pentium P54C 166 (family 5: **no MMX, no CMOV, no FCOMI, no SSE, no MTRRs**),
Windows 98 SE, Voodoo 2 12 MB. It is also a debugging codebase for the Voodoo 2:
every init step can be traced to a file (`FX_V2_TRACE`, below).

## Build

    git -C voodoo-cleanroom/build/retro3dfx-glide fetch origin   # or clone the fork
    git -C voodoo-cleanroom/build/retro3dfx-glide worktree add ../retro3dfx-glide-v2 voodoo2
    bash voodoo-cleanroom/voodoo2/build-v2.sh

`out/` (gitignored) gets `glide2x_v2.dll` (3dfx's x86 asm triangle setup,
`USE_X86=1`, the one to deploy), `glide2x_v2_c.dll` (C setup, the A/B
control) and `BUILD.txt` (commit, flags, md5s). The script **fails the build**
if either DLL holds an instruction a P54C lacks outside the guarded CPU probes
(`audit()`), and exports `_grFoo@N` aliases, because 3dfx's MiniGL
(`3dfxgl.dll`, MSVC) imports those names.

Why not `build-stack.sh`: it targets Pentium III (`-march=pentium3
-mfpmath=sse`) and runs `fxgasm` on the 64-bit host. Both are fatal here.

## What it took to run (fork commits `38d0bfc`, `83ca6d9`)

| fix | symptom without it |
|---|---|
| MMIO `GET`/`SET` are `volatile`; gcc `P6FENCE` is `asm volatile` + `"memory"` | **every `grSstQueryBoards` hung forever.** gcc -O2 read the status register once, before `sst1InitIdleFBINoNOP`'s loop, and spun on the copy. 3dfx's MSVC never moved memory accesses across `_asm`. |
| `sst1InitIdleFBINoNOP` bounded (~1M reads, then `FXFALSE` + trace) | a chip that never reports idle hangs the game, silently |
| `sst1InitCaching` skips MTRRs unless CPUID.1:EDX bit 12 | MSR access on a P5 (3dfx's own `family >= 6` guard is commented out) |
| `FXGASM_CROSS=1`: offsets from the **target** compiler (`fxgasm_cross.sh`) | 64-bit host `fxgasm`: `reg_ptr` 0x08 (not 0x04), fog table 0x80 (not 0x40) |
| `init/p5math.c`: x87-only `pow()`; stdio from msvcrt | libmingwex `pow`/`__mingw_sformat` carry CMOV/FCOMI: #UD on the first `grSstWinOpen` |
| video filter threshold **0x180c18** (3dfx's own alternative) | see image quality below |

Tests: `tests/python/test_voodoo2_glide_fixes.py` (source invariants on the
fork clone, the built idle loop's disassembly, `pow` against libm, the
threshold). They skip loudly when the clone or the build is absent.

## Deploy / rollback

Game-local, beside the exe — it shadows `C:\WINDOWS\SYSTEM\GLIDE2X.DLL` for that
game only: `E:\GAMES\Quake2Win9x\glide2x.dll`. Rollback = delete that file.
System Glide (3dfx 3.02.02 reference, md5 `33688d39…`) is untouched.

## Debugging: `FX_V2_TRACE`

    set FX_V2_TRACE=E:\GAMES\Quake2Win9x\v2trace.log

Every `V2TRACE()` line (tick count + step) is appended and **flushed before the
call returns**, so after a hang the last line is the last step that finished:
pciOpen, BAR mapping, board detect, caching, every `sst1Init*` entry, the DAC
detect register snapshot, the filter threshold, `grSstWinClose`,
`grGlideShutdown`, `DllMain` detach. Unset = one `GetEnvironmentVariable` per call.
A LAUNCH line on Win9x is capped at 127 characters, so set it in a `.bat`
wrapper (see `voodoo-cleanroom/tools/glide2probe.c` for the probe that pairs
with it).

## Results on `.243` (`results/q2.csv`)

Quake II 3.20, 3dfx MiniGL, timedemo, 640x480x16:

| Glide | sound | demo1 | demo2 | 800x600 demo1 |
|---|---|---|---|---|
| stock 3dfx 3.02.02 | 11 kHz 8-bit | 24.0 | 23.4 | 24.1 |
| ours `38d0bfc` | 11 kHz 8-bit | 25.2 | 23.6 | 24.2 |
| ours `83ca6d9` | **22 kHz 16-bit** | 24.4 | 23.3 | – |

The box is CPU-bound: 800x600 costs nothing. 22 kHz 16-bit sound costs 2-3%.

SiN 1.11 over the 3dfx MiniGL, timedemo, 640x480x16, 22 kHz 16-bit
(`results/sin.csv`):

| Glide | textures | demo1 | demo2 |
|---|---|---|---|
| stock | half-size 8-bit (`gl_picmip 1`, `con_texmode 1`) | 11.6 | 11.6 |
| ours `83ca6d9` | half-size 8-bit | 11.9 | – |
| ours `83ca6d9` | **full-size 16-bit** (`gl_picmip 0`, `con_texmode 2`) | 12.0 | – |
| stock | full-size 16-bit | 12.0 | 11.5 |

Full-size 16-bit textures cost nothing on the P166, so the SiN Voodoo launchers
now use them (`stage-win9x.py` `SIN_LOW`). The half-size 8-bit preset was the
likeliest grain in SiN. Also found: SiN's 10 KB `autoexec.cfg` overflowed the
engine's 8 KB command buffer and never ran (validator `config-too-big`).

## Image quality — what is and is not proven

The Voodoo 2 output filter blends neighbouring pixels only when they differ by
less than `videoFilterRgbThreshold`. One RGB565 dither step is 8/4/8 in 8-bit
terms, and 3dfx's shipped default 0x080408 sits exactly on it. 0x180c18 smooths
dither and shallow gradients and leaves real texture edges. **There is no
capture of the analog output**, so this has not been judged by eye yet;
`SSTV2_VIDEO_FILTER_THRESHOLD=0x080408` restores 3dfx's value for an A/B, and
the same variable works with the stock 3.02.02 Glide.

## Known issues

- **Quake II hangs on exit after a timedemo** (`nextserver quit` or
  `killserver; quit`), with stock Glide and ours; the trace shows Glide never
  gets a close, so the hang is in the engine. A plain `quit` exits cleanly.
  The bench kills it, and **every forced kill leaves DirectSound and the CPU
  worse** (fps 25 → 16.6, then "Initializing DirectSound" hangs): reboot
  `.243` (`scripts/fleet/safe-reboot.py`) between benchmark batches.
- Quake II reads `s_khz`/`s_initsound` when DirectSound opens, **before** any
  cfg: they must be early `+set`s on the command line
  (`glquake_win9x_bench.py --cvar` does that).
