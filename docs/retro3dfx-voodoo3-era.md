# The clean-room driver stack in its Voodoo 3 era

*Moved here from the top-level [README](../README.md) on 2026-12-16, when the README became a showcase page. The text is carried over from the README, with its links adjusted to this folder; notes marked **Since this was written** or **Correction** were added on that date and say what has since changed, with a link to where.*

> [!IMPORTANT]
> **This page is a record, not the current state.** It is the README's driver
> section as it stood in August 2026, when `.124` held a Voodoo 3. The Voodoo 3
> was removed from `.124` on 2026-08-11 and a Voodoo 5 6000 moved in on
> 2026-09-15. `vcr-disp`, the display driver this page calls in progress, was
> superseded on 2026-09-25 by `vcr-kmd`, our own XP miniport and display DLL,
> which has driven the Voodoo 5 6000 since 2026-09-26. The stack as it is
> today - layers, benchmarks and a dated history of every change - is in
> [`voodoo-cleanroom/README.md`](../voodoo-cleanroom/README.md); the README's
> [3dfx driver work](../README.md#the-3dfx-driver-work) section is the
> overview.

> ### 🚀 retro3dfx: an open-source 3dfx Voodoo driver stack, optimized past what 3dfx shipped
>
> Using this agent as the remote harness, we built and tuned a **Voodoo 3/4/5 driver stack** — Glide 2/3 and a Mesa-based OpenGL ICD — **from genuinely open source code** (3dfx's 2000 Glide open release and the MIT-licensed Mesa), and iterated on it with a fully tracked benchmark→optimize→measure loop until it **beat the community-standard AmigaMerlin driver on real hardware** (and the era 3dfx official ICD at 1024x768). Games verified on real silicon: Quake III, Quake II, Counter-Strike 1.6, Half-Life, RtCW, UT99 and more — see the [compatibility table](#game-compatibility-on-the-voodoo-3-verified-on-hardware). Our clean-room **kernel display driver (`vcr-disp`) is still in progress**; that layer is honestly accounted for in the [Driver lane policy](#driver-lane-policy--what-this-repo-owns). Start at [voodoo-cleanroom — An Open-Source Driver Stack for 3dfx Voodoo Cards](#retro3dfx--an-open-source-driver-stack-for-3dfx-voodoo-cards) and [The Driver Optimization Process](#the-driver-optimization-process).

## retro3dfx — An Open-Source Driver Stack for 3dfx Voodoo Cards

3dfx died in 2000 and its Windows drivers froze with it. [`voodoo-cleanroom/`](../voodoo-cleanroom/README.md)
is our answer: run **Quake 3** (OpenGL) and **Unreal Tournament** (Glide) on real
Voodoo 3/4/5 hardware with **every layer — from the XP kernel display driver up
to the OpenGL ICD — built by us from source**, so the whole stack can be
optimized past what 3dfx ever shipped.

```
   Quake 3 (OpenGL)              Unreal Tournament (Glide)
        │                             │
   [3] OpenGL ICD ────────────────┐  │    retro3dfx-gl (MesaFX 6.2 fork)
        │  gr* calls              │  │    → opengl32.dll / retrogl.dll
        ▼                         ▼  ▼
   [2] glide3x.dll                        our build (retail ABI) or retro3dfx-glide fork
        │  register / FIFO writes
        ▼
   [1] XP kernel display driver           3dfxvsm.sys + 3dfxvs.dll (our build);
        │                                 vcr-disp = clean-room alternative
        ▼
   Voodoo 3 / Voodoo 5 hardware
```

The three layers:

| Layer | What we build | Source base |
|---|---|---|
| **[1] Kernel display driver** | `vcr-disp.dll` — our clean-room XPDM driver (**in progress**; 2D/D3D HAL not complete). The box currently still boots a vintage-source build (`3dfxv3d.dll`) as a **frozen legacy dependency** | `voodoo-cleanroom/vcr-disp/*.c` (original code). ⚠️ The vintage H5 display/D3D source lives in the sibling `retro-3dfx` repo, which is the **Voodoo 5 lane and is off-limits for edits from this repo** — see [Driver lane policy](#driver-lane-policy--what-this-repo-owns) |
| **[2] Glide (glide3x.dll)** | Retail-ABI Glide3 (96 exports, byte-compatible export list with the vintage Nov-2000 DLL) | Our deployed build, plus [voidsstr/retro3dfx-glide](https://github.com/voidsstr/retro3dfx-glide) (fork of sezero/glide) as the gcc-13 cross-built optimization vehicle |
| **[3] OpenGL ICD** | `retrogl.dll` — Mesa 6.2.2 OpenGL-over-Glide3, where the performance work lives | [voidsstr/retro3dfx-gl](https://github.com/voidsstr/retro3dfx-gl) (fork of sezero/MesaFX-6.2) |

**Result (2026-07-17):** the full self-built stack (**ALL-RETRO3DFX**) replaced
the community-standard AmigaMerlin driver on a real Voodoo3 AGP / XP SP3 box and
**beat it** — Quake 3 `timedemo four`, 16bpp, P3-845:

| Stack | 640x480 | 1024x768 |
|---|---|---|
| **ALL-RETRO3DFX** (self-built, all 3 layers) | **58.8 fps** | **51.3 fps** |
| AmigaMerlin hybrid, untuned (baseline) | 53.7 | 38.7 |
| Era reference: 3dfx official ICD on a V3 3000 | 75–91 | 44.3 |

The 1024x768 (fillrate-bound) number beats both AmigaMerlin and the era 3dfx
official ICD reference. The remaining 640x480 gap is CPU-side T&L in the ICD —
the queued deep work (SSE vertex emit, SSE 4-wide cliptest, end-to-end ubyte
colors).

**Open source based, licenses preserved.** The optimization work lives in real
GitHub forks of genuinely open upstreams: Glide under the **3dfx Glide Source
Code General Public License** (3dfx's authentic 2000 open release, open and
redistributable) and MesaFX under the **MIT/Mesa license** (Brian Paul et al.).
Both forks preserve the upstream license files; provenance is documented in
[`voodoo-cleanroom/FORKS.md`](../voodoo-cleanroom/FORKS.md). The clean-room `vcr-disp`
display driver is original code, *modeled on* open references (Device3Dfx,
RISCyVoodoo, vmdisp9x) — read for structure, not copied.

Everything is documented in [`voodoo-cleanroom/README.md`](../voodoo-cleanroom/README.md)
(architecture, ABI gotchas, build system), [`voodoo-cleanroom/CHANGELOG.md`](../voodoo-cleanroom/CHANGELOG.md)
(per-version changes and rationale), [`voodoo-cleanroom/FORKS.md`](../voodoo-cleanroom/FORKS.md)
(fork provenance and licenses).

### Stack layout — where the files live, build & test

Our open-source stack lives under [`voodoo-cleanroom/`](../voodoo-cleanroom/); the vintage 3dfx
H5 source it's contrasted with lives in the sibling `retro-3dfx` repo. Full
orientation (and the two-ICD gotcha) is in `CLAUDE.md` → "Driver Stack Map".

| | Source | Build | Output / deploy |
|---|---|---|---|
| **OpenGL ICD (MesaFX, ours)** | `voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fx*.c` (fork of sezero/MesaFX-6.2) | `voodoo-cleanroom/build-stack.sh` once, then `voodoo-cleanroom/build-mesafx-retail.sh` (mingw gcc-13, `-march=pentium3 -mfpmath=sse -ffast-math`) | `voodoo-cleanroom/out/opengl32_retail.dll` (~2.7 MB) → `retrogl.dll` on .124 |
| **Glide (ours)** | `voodoo-cleanroom/build/retro3dfx-glide/` (fork of sezero/glide) | `voodoo-cleanroom/build-stack.sh` | `voodoo-cleanroom/out/glide3x.dll` |
| **Display driver (ours)** | `voodoo-cleanroom/vcr-disp/*.c` (original, GDI_DRIVER) | W2K-DDK | `vcr-disp.dll` (clean-room track) |
| **Glide2 (ours)** | `voodoo-cleanroom/build/retro3dfx-glide/glide2x/h3/` | `voodoo-cleanroom/build-stack.sh` (incl. the dual-ABI `_grFoo@N` relink Glide2 games need) | `voodoo-cleanroom/out/glide2x.dll` — see limitations |
| ⛔ **Vintage H5 display + D3D HAL / SGL ICD** — the **Voodoo 5 lane, NOT ours** | `retro-3dfx/3dfx Driver Code/**` | *(don't build from this repo)* | Read-only reference. `3dfxv3d.dll` on the V3 box is a frozen legacy dependency until `vcr-disp` lands |

- **Version:** `voodoo-cleanroom/VERSION` + `.buildnum` → **0.1.N**; renderer string
  `Mesa Glide v0.62 [voodoo-cleanroom 0.1.N]`. Per-version fixes in `voodoo-cleanroom/CHANGELOG.md`.
- **Tests:** `bash tests/run_all.sh` (Python client + agent-C + MesaFX ICD logic);
  see [`tests/README.md`](../tests/README.md). Vintage H5/SGL tests are in
  `retro-3dfx/tests/`.
- **Which OpenGL ICD is this?** MesaFX (ours) = `fx*.c`, mingw, ~2.7 MB, **0.1.x**,
  `[voodoo-cleanroom 0.1.N]`. Vintage SGL = `__glSST*`/`SST_*.c`, MSVC, ~704 KB, **0.3.x**.
  Check before "fixing" or testing an ICD bug.

### The Driver Optimization Process

The stack didn't get fast by accident — it went through a disciplined
benchmark → change → measure → track loop, run entirely **remotely through the
retro agent** against a live fleet machine. Conventions and hard-won harness
rules live in [`benchmarks/README.md`](../benchmarks/README.md); the full loop is
packaged as the [`driver-bench` skill](../.claude/skills/driver-bench/SKILL.md).

**1. Every build self-identifies.** The ICD build injects an auto-incrementing
version into the `GL_RENDERER` string
(`Mesa Glide v0.62 Voodoo3 (tm) [voodoo-cleanroom 0.1.N]`), so every game log and
benchmark run records exactly which driver build produced it. No "which DLL was
that?" ambiguity, ever.

**2. One change per version, benchmarked before and after.** Each optimization
lands as its own version, is deployed to the test box over the agent, and gets
the same Quake 3 `timedemo four` matrix (640x480 + 1024x768, 16bpp, two runs
per resolution — the first warms the texture cache, the second is official).
The full per-version log is below; negative results are tracked as
deliberately as wins, because a documented dead end is knowledge that never
has to be re-litigated.

**3. Every result lands in a database, keyed by the exact stack.** Each run is
saved as JSON in [`benchmarks/`](../benchmarks/) *and* inserted into a production
Postgres with a `driver_stack` JSONB naming the exact binary at all three
layers (plus fork commit SHAs) and a `stack_composition` tag — **`HYBRID`**
(our ICD over the retail AmigaMerlin kernel driver + glide3x) vs
**`ALL-RETRO3DFX`** (every layer self-built) — so rows are only ever compared
like-for-like.

**4. Environment discipline.** `FX_GLIDE_SWAPINTERVAL` alone moves 1024x768
results by ~30%, so the env state is recorded in every result row, and any
cross-run comparison states its tuning (see the swap-interval saga in
`voodoo-cleanroom/CHANGELOG.md` before touching vsync behavior).

**5. Quality is a tracked lever, not an afterthought.** Alongside the fps runs,
an in-engine screenshot of q3dm1 (real `glReadPixels` output, not a GDI capture
of a Glide fullscreen buffer — which is always dark/interlaced garbage) is
diffed against a pristine baseline so a "faster" driver that breaks rendering
can't slip through.

**6. The loop is one command.** `python3 .claude/skills/driver-bench/run_bench.py
--ip <target>` runs preflight (agent version, 3dfx card check), detects the
stack composition from system32 fingerprints + `GL_RENDERER`, runs the timedemo
matrix, optionally captures the quality screenshot, and writes both the JSON
drop and the DB rows.

### Optimization Log — What Changed in Each Driver Version

Every run below is Quake 3 1.32 `timedemo four`, 16bpp, on the test box
(P3-845 no-SSE2, 384 MB, Voodoo3 AGP, XP SP3). "Tuned" means
`FX_GLIDE_SWAPINTERVAL=0` in the process environment. Full rationale in
[`voodoo-cleanroom/CHANGELOG.md`](../voodoo-cleanroom/CHANGELOG.md); raw per-run JSON in
[`benchmarks/`](../benchmarks/).

**0.1.1 — baseline (versioning introduced).** No functional change — the
version stamp was added to `GL_RENDERER` so every subsequent log
self-documents. Benchmarks: **53.7** @640x480, 50.4 @800x600, **38.7**
@1024x768; tuned env: 57.6 / 51.0.

**0.1.2 — modern compiler codegen.** Build flags `-march=<cpu> -mfpmath=sse
-DNDEBUG` (gcc had been emitting pentiumpro **x87** for every C hot loop) plus
a branchless SSE color pack replacing a store-forwarding-stall float→ubyte
conversion at 7 call sites. The audit had found **zero** SSE instructions in
the vertex-buffer object file — on a CPU with SSE1. After: 2,729 SSE scalar
ops. Result: 54.2 @640x480 (**+0.9%**). Honest read: most of the 640x480 frame
is Q3 engine + Glide time, not the ICD's C loops.

**0.1.3 — batched triangle submission.** One `grDrawVertexArrayContiguous`
call (and 768-vertex chunked pointer arrays on the indexed path) instead of
one `grDrawTriangle` **DLL call per triangle** on Q3 world geometry. Result:
58.1 @640x480 tuned (**+0.9%**), 1024x768 flat. Lesson learned: retail glide3x
loops per-triangle internally, so only the call-boundary overhead was saved.

**0.1.4 — swap-default env injection — INERT.** Tried setting
`FX_GLIDE_SWAPINTERVAL=0` from inside the ICD before `grGlideInit`. No effect:
retail glide3x is static-CRT and snapshots the environment at **DLL load**,
before any ICD code can run. Kept as a documented dead end.

**0.1.5 — Glide state shadow cache.** Shadow copies of the texture
clamp/filter/mipmap/source and color/alpha combine state; identical Glide
calls are skipped. Q3 rebinds a texture per surface, and every bind had been
re-issuing the full 8–10-call register set. Result: 54.9 @640x480 (**+0.7%**).
The q3dm1 quality screenshot after 0.1.2–0.1.5: pristine, no regressions.

**0.1.6 — swap-interval env-read fix.** A bisect proved
`FX_GLIDE_SWAPINTERVAL=0` *alone* was the entire +32% @1024x768 tuning — and
that a system-wide `=1` (planted years ago by a 3dfx tools install) was
reaching the driver. The ICD now reads the variable with its own CRT and
defaults to 0. Result @1024x768 on the hybrid stack: still 38.7 — retail
glide3x reads the env from its own load-time snapshot and **ignores the
`grBufferSwap(interval)` argument entirely**; no ICD-side code can override
it. The real fix was owning the Glide layer ourselves (next entry).

**2026-07-17 — ALL-RETRO3DFX milestone.** A self-built kernel display driver
and our glide3x replaced AmigaMerlin entirely (SetupAPI install via the
`deploy-3dfx-driver` skill). Result: **58.8 / 51.3 with no environment tuning
at all** — our Glide's swap defaults are sane in code. Rendering verified
pristine: mean pixel diff vs the hybrid baseline screenshot is 4.1/255, i.e.
animation noise. *(Caveat, added later: the kernel driver in that run was
compiled from the vintage H5 source in the sibling Voodoo 5 repo — we built it,
but it is not clean-room code and is now frozen. Layers [2] and [3] are ours;
our own display driver, `vcr-disp`, is still in progress. See
[Driver lane policy](#driver-lane-policy--what-this-repo-owns).)*

Cumulative scoreboard:

| Config | 640x480 | 1024x768 |
|---|---|---|
| HYBRID 0.1.1, env untouched (`SWAPINTERVAL=1` system-wide) | 53.7 | 38.7 |
| HYBRID 0.1.6, env untouched | 54.2 (+0.9%) | 38.7 |
| HYBRID 0.1.6 + `FX_GLIDE_SWAPINTERVAL=0` | ~58 (+8%) | ~51 (+32%) |
| **ALL-RETRO3DFX 0.1.6, no env tuning** | **58.8 (+9.5%)** | **51.3 (+32.6%)** |
| Era references (P3-850/933 + V3 3000, 3dfx official ICD) | 75–91 | **44.3 — we beat this** |

### Driver lane policy — what this repo owns

**This repo builds and ships only its own drivers**, from
[`voodoo-cleanroom/`](../voodoo-cleanroom/): the MesaFX OpenGL ICD, our Glide2 and
Glide3, and the clean-room `vcr-disp` display driver. That is the entire
supported surface for the **Voodoo 3** box.

The sibling `retro-3dfx` repo (3dfx's own vintage H5/Napalm source — display
driver, D3D/DDraw HAL, miniport, SGL ICD) is the **Voodoo 5 lane**. From this
repo it is **read-only reference**: fine to read to understand the hardware or
to port a *concept* into clean-room code, never to edit, build, or deploy.

One honest exception exists and is frozen: the Voodoo 3 box still boots the
vintage-source `3dfxv3d.dll` because `vcr-disp` cannot yet drive 2D + D3D. That
binary is a legacy dependency, not a development target — new work goes into
`voodoo-cleanroom/`, and a capability gap in our stack is never a reason to
patch the vintage tree. Finishing `vcr-disp` is the open task that retires it.

> [!NOTE]
> **Since this was written:** this policy was withdrawn on 2026-09-23. The
> vintage H5 tree in [voidsstr/retro-3dfx](https://github.com/voidsstr/retro-3dfx)
> is now built, deployed, tested and fixed as the project's second driver lane,
> and every fix, deploy and benchmark row says which lane it belongs to
> ([change history](../voodoo-cleanroom/README.md#155-display-driver-tooling-and-hardware)).

### Fixes since the 0.1.6 milestone

The optimization log above ends at the 2026-07-17 ALL-RETRO3DFX milestone.
What landed after it (full detail in
[`voodoo-cleanroom/CHANGELOG.md`](../voodoo-cleanroom/CHANGELOG.md)):

| Version(s) | Change | Result |
|---|---|---|
| **0.1.7–0.1.10** | CPU-side vertex work: `-O3`/unroll, SSE 4-wide cliptest + `rcpps` perspective divide, SSE viewport emit | **None merged** — the vertex path was already near-optimal; the hand-tuned x86-asm cliptest *beat* C intrinsics. A documented dead end, not a failure |
| **0.1.11** | Quality: default texture LOD bias `-0.5` (`FX_LOD_BIAS`) | Sharper textures on the V3 bilinear + nearest-mip path (the classic 3dfx trick) |
| **0.1.12–0.1.19** | **Quake II support** on our ICD (root cause: a missing/incompatible game-local `glide3x.dll`), plus a window message-pump before `grSstWinOpen`; new `FX_NO_PALETTED_TEXTURE` / `FX_NO_MULTITEXTURE` escape hatches | Q2 **93.6 fps** @640×480×16 vs 75.7 on the stock 3dfx MiniGL (**+23%**) |
| **0.1.30** | Quality defaults: gamma ramp, 4×4 dither, alpha-PFD matcher | 16-bit output no longer renders dark/banded |
| **0.1.34** | **Fullscreen refresh rate**: `fxBestRefresh()` picks the monitor's maximum for the mode (env-overridable) instead of a hardcoded 60 Hz | Games run at the monitor's real rate — verified 60 → **100 Hz**. In fullscreen, Glide programs the video timing itself, so nothing outside the ICD (game `-freq` flags, Windows display settings) could fix this |
| **0.1.35** | **Fullscreen mouse cursor**: a software cursor is composited into the back buffer while the OS says the pointer is visible (`FX_CURSOR=0` disables). Adds `FX_DUMP_FRONT` — dumps the real scanout buffer, the only way to verify fullscreen output remotely | Menu cursors are visible again in fullscreen OpenGL games; free during gameplay (the pointer is hidden there) |
| **Glide2 (2026-08-04)** | **glide2x brought up on XP**: ported the proven Glide3 hardware-mapping fixes (prime the per-process linear map before allocating a context; reject a zero register base instead of faulting) and added the MSVC-style `_grFoo@N` exports that Glide2-era games link against | Glide2 games now **initialize and render** (Unreal Gold verified). ⚠️ Not yet stable under load — see limitations below |

> [!WARNING]
> **Correction:** two of the changes in this table are in no source today:
> 0.1.35's software cursor and `FX_DUMP_FRONT`, and the Glide fork's
> 2026-08-04 glide2x XP bring-up guards. 0.1.34's monitor-max refresh was lost
> the same way and restored in fork commit `a30d353`. See
> [What was lost, and why](../voodoo-cleanroom/README.md#154-what-was-lost-and-why).

### Game compatibility on the Voodoo 3 (verified on hardware)

Every game below was checked on the live box; fps figures are our own
benchmark runs, not estimates.

| Game | Renderer | Status | Notes |
|---|---|---|---|
| **Quake III Arena** | OpenGL (our ICD) | ✅ Verified | 58.6 fps @640, 50.8 @1024 — beats the era 3dfx official ICD at 1024 |
| **Quake II** | OpenGL (our ICD) | ✅ Verified | 96.6 @640, 47.1 @1024 (+23% vs stock MiniGL) |
| **Counter-Strike 1.6** (GoldSrc) | OpenGL (our ICD) | ✅ Verified | ~41 fps @1024×768×16 @100 Hz. Also runs on D3D (~34 fps). Earlier "GoldSrc unsupported" note is obsolete |
| **Half-Life** | OpenGL (our ICD) | ✅ Verified | Same engine/config as CS |
| **Return to Castle Wolfenstein** | OpenGL (our ICD) | ✅ Verified | ~55 fps (`wolfbench`) |
| **Unreal Tournament 99** | OpenGL (our ICD) | ✅ Verified | ~30 fps (`UTbench`) |
| **Medal of Honor: Allied Assault** | OpenGL (our ICD) | ✅ Renders | Needs its CD image mounted; no bundled demo for an fps number |
| **Heretic II** | OpenGL (our ICD) | ✅ Installed/verified ICD | Uses the retail Glide3 alongside our ICD (documented hybrid) |
| **Descent 3** | OpenGL (our ICD) | ✅ Installed/verified ICD | |
| **SiN** | OpenGL (**bundled 3dfx MiniGL**) | ⚠️ Deliberate exception | Our ICD can't play SiN's demos; the game keeps its original MiniGL on purpose |
| **Unreal Gold** | **Direct3D** | ⚠️ D3D only | Verified stable at 1024×768×16. Its 3dfx/Glide renderer initializes and draws with our Glide2 but wedges the chip under load |
| **Carmageddon 2** | fallback (non-Glide) | ⚠️ Glide disabled | Shipped the nGlide wrapper; neutralized (see below). Verified it still launches |
| **Battlezone, 3DMark2000** | Direct3D | ✅ Runs | Exercise the D3D path, not our ICD |
| **Incoming** | Glide2 | ❌ Skip | Crashes the driver; a Glide2-era title, blocked by the same limitation |

**nGlide warning.** GOG re-releases (Unreal Gold, Carmageddon 2) bundle
**nGlide**, a Glide→Direct3D wrapper built for modern GPUs. On *real* 3dfx
hardware it detects a card it cannot open and retries until the chip hangs —
requiring a physical power cycle. Any `glide*.dll` over ~1 MB in a game folder
is a wrapper, not a driver; ours are ~730 KB (Glide2) and ~787 KB (Glide3).
Both were renamed to `.nglide-disabled` on the fleet box.

### Keeping every game on the verified driver

Windows loads a DLL from the **game's own folder before the system folder**, so
games silently accumulate old driver copies and keep running them long after a
system-wide update. A 2026-08-04 audit of the Voodoo 3 box found **19 stale
copies across five different driver versions** — several games were months
behind while the system copy was current.

The audit is now a standard procedure (fleetbook recipe *"Fleet-wide driver
audit"*):

1. Scan **both volumes** for `opengl32.dll`, `3dfxgl.dll`, `3dfxogl.dll`,
   `retrogl.dll`, `3dfxvgl.dll`, `glide2x.dll`, `glide3x.dll`.
2. Classify each by **exact byte size** against `voodoo-cleanroom/out/` — every
   shipped version has a distinct size.
3. Update stale copies from one staged upload, keeping a `.preNNNN` backup.
   **Never** touch `system32\opengl32.dll` or `dllcache` (Microsoft's, and
   Windows File Protection reverts them).
4. **Verify by renderer string, never by file size** — launch a game with
   logging and confirm
   `GL_RENDERER: Mesa Glide v0.62 Voodoo3 (tm) [voodoo-cleanroom 0.1.N]`.

### Known limitations

- **Glide2 (`glide2x.dll`) is not production-ready.** It initializes and
  renders correctly, but wedges the graphics chip under sustained load at any
  resolution — a hard hang needing a power cycle. Glide2-era games (Unreal
  Gold, Carmageddon 2, Incoming) should use Direct3D or software rendering
  until this is fixed. Suspects and a safe reproduction harness (a standalone
  exerciser that exits cleanly — never a game) are documented in the repo.
- **`vcr-disp`, our clean-room display driver, is incomplete** — no full 2D +
  D3D HAL yet, which is why the fleet box still boots a vintage-source display
  driver.
- **SiN** needs its bundled 3dfx MiniGL; our ICD can't play its demos.
- **The 640×480 gap to era references is CPU-bound**, not driver inefficiency —
  0.1.7–0.1.10 proved the vertex path has no headroom left on this card.
- **Never force-kill a fullscreen Glide2 game.** Terminating one mid-frame
  leaves the command FIFO mid-packet and hangs the hardware. Direct3D and
  OpenGL games exit safely (their waits are bounded).
