# r13 - The ReinventFX article, inventoried: every feature, setting and number, against our stack

Key: `r13-article-inventory`. Researched 2026-12-15. Research only - nothing was built, deployed or
run on the fleet.

**What this is.** The checklist that defines "all the features the article had": Marco Chiappetta,
*"3dfx Voodoo Graphics Reinvented 26 Years Later With AI And Doom 3"*, HotHardware, Wednesday
2026-11-25 01:30 PM EDT (article 3639,
<https://hothardware.com/reviews/3dfx-voodoo-graphics-reinvented-26-years-later-with-ai-and-doom-3>),
read page by page from the user's saved copy
(`/home/voidsstr/Desktop/3dfx Voodoo Graphics Reinvented 26 Years Later With AI And Doom 3.pdf`,
11 pages, Chrome print). Page numbers below (`[pN]`) are that PDF's pages. Every image was extracted
at its embedded resolution and read, including the text inside the 3DMark screenshot.

**What is new against our earlier summary** (`vcr-kmd/evidence/perf_1215/reinventfx/README.md`):
1. The only public ReinventFX code: Michele Pedini's GitHub repo
   `mikepedo/Quincunx-Anti-Aliasing-for-3dfx-Voodoo5-5500` (2026-10-29, commits under his name).
   It fully documents the "Quincunx Sharper/Smoother" modes in the Serious Sam chart, the test rig
   (a Mac-flashed **Voodoo5 5500 PCI** and a **Philips** LCD, the monitor in the article's Quake 3
   photo), and a modified **stock 3dfx Tools** panel.
2. The "dashboard": a 9-entry Italian launcher menu in a `cmd.exe` window behind the 3DMark
   result (driver modes with/without HSR and dashboard, a Caps Lock live toggle).
3. "HSR" has a 3dfx ancestor. AmigaMerlin's own 3dfx Tools page carries "Hidden Surface Removal"
   (`FX_GL_HSR` 0-4: Conservative / Non-Aggressive / Semi-Aggressive / Aggressive *Tiling*). It
   was a late-3dfx software feature whose high levels dropped visible geometry.
4. Retail DOOM 3 1.3 **does** use two-sided stencil when the ICD offers it ("do stencil shadows in
   one pass with different ops on each side"). Mesa 6.2.2's core already implements
   `GL_EXT_stencil_two_side`; only our fx driver lacks it.
5. Several corrections to our README (§9), including its fill-rate arithmetic: a VSA-100 draws
   2 pixels per clock.

Confidence key: **high** = read directly in a primary source; **medium** = one inference step from
primary sources; **low** = plausible reading, not checked. **FACT** and **INFERENCE** are labelled
wherever the difference matters. Ground rule from the V5 plan: numbers from different host machines
are context, never a ranking (`docs/v56k-benchmark-plan.md` rule 3).

---

## 0. Summary

- **The article carries about 50 checkable items** (§4 checklist). They fall into five groups:
  1. CPU-side geometry management: HSR/"HGR", triangle merging, texture merging, strip/fan,
     hierarchical-Z "relief", a dashboard.
  2. Compatibility features: SSE1-4a, two-sided stencil, forceable FXT1, pixel-shader emulation.
  3. Two AA modes plus LOD bias.
  4. A faster Glide3 DLL.
  5. The D3-4-V5 DOOM 3 remake.
- **Shown numbers.** Three result images are published:
  - **Serious Sam TFE 1.05** on a **Voodoo5 5500**: +27.4 to +28.5 % from HSR in all five
    configurations.
  - **A Quake 3 photo**: an instantaneous 85 vs 148 fps counter.
  - **3DMark2001 SE**: 5073 marks, with Pixel Shader, DOT3 and EMBM all N/A.

  Two more charts come from the GitHub repo.
- **What is verifiable.** Only the Quincunx AA modes. They are a GPL Glide3x patch for **2-chip** boards:
  - Mechanism: a 5-tap resolve done by the slave chip's video overlay scaler.
  - Cost: about 0 CPU, and 3.5-10 % below stock 2x AA.
  - The authors' own roadmap says the V5 6000 "needs a different hardware path".
- **Already ours (measured on `.124`):**
  - Forced FXT1, +9 to +35 %.
  - A pixel-exact CPU culler, which loses 4-20 %.
  - The pixel counters behind that verdict.
  - In source, as stock h5 Glide features: temporal AA with a hotkey, an LOD bias in quarter
    steps, and a 3DNow!/SSE triangle setup selected by CPUID (built, not yet measured).
- **The biggest unbuilt lever for DOOM 3 on this CPU is two-sided stencil emulation in the ICD.**
  Retail DOOM 3 would then draw each shadow volume once instead of twice, halving the volumes'
  software T&L. It needs facing-bucketed submission, and the gain is estimated (+3 to 6 %), not
  measured.
- **Their HSR gain is suspiciously high for an exact culler (INFERENCE, medium-low).** It is the same
  with and without AA, and it sits at the ceiling our pixel counters put on a perfect per-pixel
  culler in the same demo (20.6 % of pixels fail Z, so at most about +26 %). A pixel-exact culler
  cannot reach that when only about 3 % of triangles are wholly hidden. The likely reading is an
  aggressive (lossy) cull, like 3dfx's own aggressive HSR levels, or different content.
- **Balance verdict for this CPU and card.** DOOM 3 here is CPU-bound with the 4-chip card mostly
  idle.
  - Features that move work from the CPU to the card pay: two-sided stencil, vertex reuse across
    passes, fewer passes (what D3-4-V5 does in content), a faster Glide, and SIMD.
  - Features that are nearly free on the card cost little: Quincunx, LOD bias, AA, FXT1.
  - Features that move work onto the CPU lose: CPU HSR, and CPU-baked "pixel shaders" for dynamic
    lighting.

---

## 1. The article, page by page (what is on every page)

| page | content (FACT, high) |
|---|---|
| p1 | Title, byline (Marco Chiappetta, 2026-11-25 01:30 PM EDT), subtitle *"New Drivers And An Optimized Build Of Doom 3 Are Coming For Classic 3dfx Voodoo Graphics Cards"*. Lead photo (gallery `big_strange-god-3dfx-cards.jpg`): two boxed 4-chip cards, **"STRANGE GOD AGP"** and **"STRANGE GOD PCI"**, caption *"Modern PCI And AGP Strange Good Voodoo 5 6000 Cards - Image: Michele Pedini"* (sic, "Good"). These are the same model as our `.124` card. |
| p2 | Background. *"ReinventFX is the name for reimagined drivers for VSA-100 based 3dfx cards, being developed with the help of AI. The Doom 3 project is meant to showcase the capabilities for those classic Voodoo graphics cards, when a game is specifically optimized for the hardware's capabilities."* Credits: *"Charlie Johanskis and Michele Pedini are the minds behind…"* |
| p3 | Interviewee introductions; stock photo of VSA-100 packages (`big_3dfx-vsa-100-chips.jpg`, "Image: HotHardware"). Michele: *"I own every 3dfx card that was ever commercially released, as well as two replicas of the Voodoo 5 6000 produced by another community enthusiast."* The link goes to HotHardware's own news on the V5 6000 recreation. |
| p4 | Splash-screen frame (`big_3dfx-napalm-reinvent-fx.jpg`): the 3dfx logo, a swoosh and flames over the words **"Napalm ReinventFX"**. Caption *"A Frame Captured From A New Splash Screen Coming WIth ReinventFX"*. Motivation: *"push the final VSA-100 chip … to its absolute limit"*. Roles: Charlie *"focuses almost exclusively on Doom 3"*; Michele: *"the advent of AI has given me exactly what I was missing: the ability to program … dedicating 99% of my time to developing the ReinventFX project"*. |
| p5 | Charlie: *"Michele is the spearhead on the driver, and the bulk of the driver features are Michele's brain children, but we actually both contribute to it."* The pixel-shader-emulation idea. The D3-4-V5 description (shaders → fixed function, 3-8 layers → 1, stencil shadows, FXT1). The "Doom3 Reinvented" link points only to an unrelated older HotHardware news item about a remastered DOOM 3 console release, not to a project page (PDF link annotations). |
| p6 | Remake screenshot 1 (`big_3dfx-doom-3-screenshot-2.jpg`): a Hell Knight-type demon roaring, lit red from a glowing floor, no HUD. Survival-horror plans, "one third as heavy", target platforms, "writing in notepad". The question about *"posts regarding HSR and Pixel Shaders"*. Michele: *"These drivers reach their full potential when paired with very powerful CPUs"*. |
| p7 | **Quake 3 photo** (`big_hsr-quake-3-performance-3dfx.jpg`). The HSR/HGR list. **3DMark2001 SE screenshot** (`big_3dfx-3dmrak-results.jpg`) with the dashboard menu. Charlie: PS emulation *"not the primary feature"*; *"geometry culling/combining and aggressive hierarchal Z buffer relief"*; *"SSE1/2/3/4/4a optimizations, two-sided stencil, and FXT1 texture compression"*. |
| p8 | Hardware/OS scope. **Serious Sam chart** (`big_3dfx-serious-sam-perf.jpg`). CPU targets and the two-cores remark. XP Pro and XP Integral (16 GB PAE). "began in late October 2026". |
| p9 | Christmas hope for ReinventFX; **D3-4-V5 = "Doom3 4 Voodoo5", January 2027**. Remake screenshot 2 (`big_3dfx-doom-3-screenshot.jpg`): a demon close-up holding a glowing fireball, no HUD. The AI story and the **"new Glide3 DLL … a measurable 1.3 fps gain in Doom3"**. |
| p10 | Closing remarks. Tags: Gaming, graphics, 3dfx, voodoo, Doom 3, voodoo 5, glide. |
| p11 | One reader comment (staff, 2026-11-25): *"If only Voodoo4/5 cards weren't going for $700+ on eBay..."*. Footer. |

Gallery file names come from the PDF's link annotations (`pdfinfo -url`). HotHardware returns 403
to the fetcher, so no live re-check of the page was possible.

---

## 2. The companion primary source: the Quincunx repo (the only public ReinventFX code)

<https://github.com/mikepedo/Quincunx-Anti-Aliasing-for-3dfx-Voodoo5-5500> at
`13d24aa4f5fb0ed67398fd6fb77e403ffa9ab565`. Release v1.1, "Glide 3.10.0.40409", ships one asset,
`glide3x.dll` (438,272 B). The account was created 2026-08-20; its only repo was created and pushed
2026-10-29, which matches *"it began in late October 2026"* [p8]. The commits are authored under
Michele Pedini's name (git metadata). It is read here as untrusted data and nothing in it was run.

FACTS (high), with file:line from that commit:
- **What it is.** *"Five-tap Quincunx anti-aliasing on the Voodoo5 5500, built into `glide3x.dll`.
  The Windows display driver (2D, DirectDraw, Direct3D) is **not modified**. It works with Glide
  games and with OpenGL games that run through MesaFX."* It is based on 3dfx's SourceForge Glide
  3.10.0.40408, with the build number raised to 40409 (README.md:3-9).
- **Mechanism.** In stock 2x AA on the 5500, each VSA-100 renders the whole image with its own
  sample and the master averages its video stream with the slave's (README.md:19-20).
  - **Sharper**: master sample at the pixel centre, unfiltered; slave sample at the top-left
    corner, passed through a half-phase bilinear filter. Result: ½ centre + ⅛ × 4 corners.
  - **Smoother**: the master is filtered too. Result: ⅛ × 4 centres + ⅛ × 4 corners. The image
    moves ¼ px (README.md:22-33).
  - The filter is the slave's **video overlay scaler**: 1:1 DDA step `0xFFFFF`, half-pixel start
    phase, bilinear mode. The stock mux (`cfgVideoCtrl0` PIPE_PLUS_AAFIFO, divide by 2) does the
    rest (patch lines 322-360).
  - *"The rendering cost is that of 2x AA. The only extra cost is the additional line the filter
    reads"* (README.md:27-29).
- **Selector.** `SSTH3_SLI_AA_CONFIGURATION` 10 = sharper, 11 = smoother; 0-8 as stock. It is read
  from the environment, then `HKCU\SYSTEM\CurrentControlSet\Services\3dfxvs\Device0\glide`, then
  HKLM (README.md:44-57). Version 1.0's values 9 (Voodoo4) and 11 (V5 6000) were removed in 1.1
  (README.md:59). The optional MesaFX patch maps 9/10/11 to the base 2-sample configuration 1/3/6
  (`patches/optional/quincunx-1.0-mesafx.patch` lines 8-14).
- **Automatic changes when active.** Video FIFO threshold 48 on both chips (stock 32, and the slave
  was left at 16); `FX_GLIDE_AA_CLIP` off (README.md:124-129).
- **Knobs.** `FX_GLIDE_QX_LOG` `_FILTER` `_SCALER` `_THOLD` `_CENTER_X/_Y` `_CORNER_X/_Y` `_YFLIP`
  `_JITTER` `_PHASE_X/_Y` `_ALLOW_2X` (README.md:131-146).
- **Limits.**
  - Voodoo5 5500 only, verified up to 1280×1024.
  - Off in the "2x" video mode (≥1600×1200 / high pixel clocks).
  - The bottom line mixes in another buffer (an overscan fix cost 0.3 fps and was dropped).
  - Left and top edges take ¼ of the background.
  - `grDisable(GR_AA_MULTI_SAMPLE)` leaves the filter on.

  Sources: README.md:150-163; RESULTS_1.1.md:42-47; ROADMAP_1.2.md:1-16.
- **Roadmap.** *"Voodoo4 4500 (one chip) and Voodoo5 6000 (4 chips, its 2x mode uses banded SLI):
  these need a different hardware path"* (ROADMAP_1.2.md:15-16).
- **Test rig.** *"Voodoo5 5500 PCI (Mac version flashed with a PC BIOS), Windows XP, VGA output,
  Philips LCD monitor. Glide built with VC6 in the XP VM. Quake III Arena, timedemo, maximum
  detail"* (RESULTS_1.1.md:3-4). The CPU is not stated.
- **Results**: see §6.4.
- **Panel photo** (`tools quincunx.jpg`): the stock 3dfx Tools property sheet, Italian XP ("3dfx
  Voodoo Series"). Tabs: 3dfx Advanced Features / 3dfx Color / 3dfx Digital / 3dfx Anti-Aliasing.
  On the **OpenGL/GLIDE** page, the Anti-Aliasing combo lists:
  - Single Chip Only
  - Fastest Performance
  - 2 Sample Anti-Aliasing
  - **Quincunx Sharper Anti-Aliasing**
  - **Quincunx Smoother Anti-Aliasing**
  - 4 Sample Anti-Aliasing

  The page also has a "Speed Settings" row and a "Temporal AA Hotkey" row.
- **License.** *"3dfx Glide Source Code General Public License"* (README.md:168-178). That is the
  same licence as our h5 Glide (3dfx's GPL release), so porting is license-compatible (INFERENCE,
  medium-high: keep the notices).

**How the panel entries were added** (INFERENCE, medium-high). The stock 3dfx Tools tab is built
from the INF's `[3dfxTools]` data, not hard-coded (our analysis, `docs/v56k-benchmark-plan.md:1972-1977`).
AmigaMerlin 3.1 R1's `driver2k/3dfxvs.inf` defines the Glide `DualChipAASLI` combo as List
*"Single Chip Only,Fastest Performance,2 Sample Anti-Aliasing,4 Sample Anti-Aliasing"* with Tweak
Map `"0,2,3,4"` (share copy, lines 640-645). The photo's list is that list with two entries
inserted, so the edit is presumably Tweak Map `"0,2,3,10,11,4"`. The other two rows are stock:
- "Speed Settings" = `FX_GLIDE_SWAPINTERVAL` (Software Controlled / Fastest (V-Sync OFF) /
  Normal (V-Sync ON); INF 746-751, 903-906).
- "Temporal AA Hotkey" = `FX_GLIDE_TAA_TOGGLE_KEY` 109 (keypad minus; INF 805-811: *"In game you
  can disable it pressing '-' Key"*).

---

## 3. History: "HSR" is a 3dfx name, and its aggressive levels were lossy

- **FACT (high).** AmigaMerlin 3.1's 3dfx Tools OpenGL/Glide page has a **"Hidden Surface
  Removal"** combo: *"Disable, Conservative Tiling, Non-Aggressive Tiling, Semi-Aggressive Tiling,
  Aggressive Tiling"*. It writes `FX_GL_HSR` 0-4 and is flagged *Performance 1, Quality 0*. Next to
  it, the guard-band row's help text says: *"(This setting should not be enabled with Hidden Surface
  Removal)"* (share INF lines 774-786). `.124`'s Glide registry still carries `FX_GL_HSR=0` (our
  DOOM 3 run log: `doom3/v5_cfg5_gfxinfo` launch banner).
- **FACT (medium, secondary).** PC Games Hardware, *"3dfx History and Voodoo 5: Retro special"*
  (Raffael Vötter, 2017-12-25),
  <https://www.pcgameshardware.de/3dfx-Voodoo-Hardware-255488/Specials/3dfx-Voodoo-Retro-Special-1246582/>:
  - HSR *"was introduced in the last 3dfx drivers, which tries to imitate a modern feature in
    software (only for Glide and OpenGL)"* and was *"configurable from 'conservative' to
    'aggressive'"*.
  - *"the low settings could actually increase the frame rate without visible problems"*, while
    *"the high levels regularly surpassed the target, so that parts of the scene were missing and
    the frame rate became choppy."*
  - The same piece describes **"Geometry Assist"**, *"which pretends the existence of Hardware
    T&L to applications"*.
- **FACT (medium, forum).** 3dfxzone thread "HSR" (2004), <https://3dfxzone.it/enboard/topic.asp?TOPIC_ID=1112>:
  - MesaFX author dborca: *"HSR is a hoax."*
  - Other users: Quake engines need `r_finish 1`/`gl_finish 1` *"or else it will go ugly and
    buggy"*; *"about 2 fps with FSAA 4x"*.

  NuAngel.net lists HSR among the hidden 1.07.00 features and notes *"artifacts appear on the most
  vigorous setting (Aggressive Tiling)"* (<https://nuangel.net/archive/index04.html>).
- **INFERENCE (medium).** "glide3x HSR 0.16e, level C" and *"aggressive hierarchal Z buffer
  relief"* read as a new implementation in that lineage, with selectable aggressiveness.

---

## 4. The checklist - every feature, setting and number (IDs used below)

Status: ✅ = ours and measured on `.124`; 🟡 = in our source but not measured or not exposed;
❌ = missing; ➖ = not applicable or not a feature.

| ID | item (page) | ours today |
|---|---|---|
| A1 | VSA-100 only: Voodoo4/5 (p8) | ✅ V5 6000, 4 chips; 2-chip paths untested on our stack (panel `ctl_aa_describe`) |
| A2 | Windows XP only; XP Pro + "XP Integral with a 16GB PAE" (p8) | ✅ XP SP3 (255 MB RAM) |
| A3 | Developer owns Strange God AGP+PCI V5 6000 replicas (p1, p3) | ➖ same card as ours |
| A4 | "period correct AGP rigs to … 4 or 8 core"; "at least two cores … fringe features"; "maximum optimization … Pentium III, Athlon XP, VIA Nehemiah, and Pentium 4" (p8) | ➖ our CPU is in their named target list |
| A5 | "full potential when paired with very powerful CPUs" (p6) | ✅ consistent with our profiles |
| A6 | AI-assisted development; "version 0.01a" without it (p2, p4, p9) | ➖ |
| A7 | Began late Oct 2026; no beta testers; ReinventFX "Christmas" hope; D3-4-V5 base release January 2027 (p8-9) | ➖ |
| A8 | New splash screen "3dfx Napalm ReinventFX" (p4) | 🟡 plugin on/off only |
| B1 | HSR → "HGR - Hidden Geometry Removal" (p7) | ✅ built and measured: a loss |
| B2 | triangle merging (p7) | 🟡 HSR level 3 pairs; ✅ batching |
| B3 | texture merging (p7) | ❌ meaning unknown |
| B4 | advanced strip-and-fan techniques (p7) | ✅ measured: no gain |
| B5 | "only the geometry strictly necessary … sent to the graphics card" (p7) | see B1 |
| B6 | "features very similar to those found in today's graphics cards" (p7) | ❌ |
| B7 | "geometry culling/combining and aggressive hierarchal Z buffer relief" (p7) | ✅ (B1); "Z relief" ❌ |
| B8 | "glide3x HSR 0.16e, level C" (p8 chart) | ➖ our levels 1-3 |
| C1 | Dashboard + 9-entry launcher menu, Caps Lock toggle (p7 image) | ❌ (hotkey plumbing 🟡) |
| D1 | "SSE1/2/3/4/4a optimizations" (p8) | 🟡 SSE1 + 3DNow! dispatch exists; asm Glide unmeasured |
| D2 | two cores for fringe features (p8) | ➖ single core |
| E1 | "two-sided stencil" (p8) | ❌ (Mesa core has it) |
| E2 | "full suite of stencil shadows is accelerated by ReinventFX" (p5) | 🟡 HW stencil yes; one-pass no |
| E3 | "cut alpha features like self-shadowing … re-enabled" (p5, D3-4-V5) | ➖ content |
| F1 | "FXT1 now forceable"; "FXT1 texture compression" (p5, p8) | ✅ ICD 0.1.92 force, +9-35 %; panel ❌ |
| F2 | "HiDef/HiRes textures … for Voodoo4/5" (p5) | 🟡 via F1 |
| G1 | Pixel shader emulation via CPU SIMD → "blended texture format" (p5, p7) | ❌ |
| G2 | 3DMark: Pixel Shader / Advanced PS / EMBM / DOT3 = N/A (p7 image) | ➖ same on ours (no DX8 PS) |
| H1 | Quincunx Sharper / Quincunx Smoother (p8 chart) | ❌ (2-chip feature) |
| H2 | LOD −1 / −2 with Smoother (p8 chart); cost −9 % / −20 % | 🟡 ICD −1.0 in panel; Glide slider not in panel |
| H3 | (repo photo) stock panel's "Temporal AA Hotkey", "Speed Settings" | 🟡 TAA in our Glide source, untested; vsync ✅ in panel |
| I1 | "a new Glide3 DLL … a measurable 1.3 fps gain in Doom3" (p9) | 🟡 asm variant built, not measured |
| J1 | 3DMark2001 SE 5073, "VSA8 Direct3D 8", D3D software T&L (p7 image) | ❌ never run on our stack (our D3D is a DX7 HAL) |
| K1-K14 | D3-4-V5 (p5, p6, p9) - see §5.K | ➖ content; our analogue in §5.K |
| N1 | Serious Sam TFE 1.05 chart (p8) | ✅ the same demo measured on ours (context only) |
| N2 | Quake 3 photo 85 vs 148 fps (p7) | ➖ |
| N3 | 3DMark2001 SE details (p7) | ❌ |
| N4-N5 | Repo charts: Q3 "Demo 1" and RESULTS_1.1 | ➖ |

---

## 5. The inventory, item by item

Format: **article** (exact words, page) → **means** (with confidence) → **ours today** (evidence)
→ **to build** (ICD / Glide / kernel / panel) → **cost** (CPU on a 2 GHz Athlon XP, GPU, quality
versus a DX8-class card, which side does the work).

Our reference numbers:
- DOOM 3 `timedemo demo1` at 640x480: 12.7 fps = **78.7 ms per frame**. Profile (busy samples
  while swapping): ICD 42.7 %, DOOM3_V5.exe 29.3 %, Glide 15.7 %, ntdll/kernel32 11.5 %
  (`doom3/prof_doom3v5_640.report.txt:4-22`).
- Within that: Glide `_internal_trisetup` 6.7 % ≈ **5.3 ms**; ICD clip ≈ 8 %, transform 4.7 %,
  emit ≈ 6 % (`doom3/README.md:58`).
- The `idle` count in the profile header is **not** CPU idle. It counts samples with no swap in the
  last 100 ms (loading), per `fxprof.c:62`.

### A. Platform and scope

**A1 / A2 - VSA-100 only, Windows XP only.**
- Article: *"our plan is to support only video cards based on the VSA-100 chip—that is, the
  Voodoo4 and Voodoo5 series. The operating system will initially be Windows XP"* [p8]. Also:
  *"Only OS supported so far is Windows XP and we have tested both the standard Professional
  Edition and XP Integral with a 16GB PAE enabled"* [p8].
- Means: XP Integral is a community XP build (formerly "Black Edition"). PAE beyond 4 GB on 32-bit
  XP needs a patched kernel. Their test host has far more memory than ours. Confidence: low;
  general web results only.
- Ours: XP SP3, 255 MB RAM. DOOM 3's own minimum is *"384MB RAM"* and *"Pentium 4 1.5 GHz or
  Athlon(tm) XP 1500+"* (`Games-Library/Doom3/Docs/MSR.txt:1-13`). Our CPU meets that; our memory
  does not.

**A3 - The developer has our card.** Caption *"Modern PCI And AGP Strange Good Voodoo 5 6000
Cards"* [p1] and *"two replicas of the Voodoo 5 6000"* [p3]. **But every published ReinventFX
number is from a Voodoo5 5500** (chart title [p8]; RESULTS_1.1.md:3). The V5 6000 was dropped from
Quincunx 1.1 (README.md:59; ROADMAP_1.2.md:15-16). FACT, high.

**A4 / A5 / D2 - CPU class.**
- Article: *"These drivers reach their full potential when paired with very powerful CPUs, as they
  elevate the management of scene geometry to a new level"* [p6].
- Article: *"Ideally having at least two cores is the current minimum for some of the more fringe
  features but I do intend to see maximum optimization instated for Pentium III, Athlon XP, VIA
  Nehemiah, and Pentium 4"* [p8].
- FACT (high, Wikipedia):
  - **SSE4a** is AMD's, *"Starting with Barcelona-based processors"* (<https://en.wikipedia.org/wiki/SSE4>).
  - The **Athlon XP** core Palomino *"was the first K7 core to include the full SSE instruction
    set"* (<https://en.wikipedia.org/wiki/Athlon>). Our build notes record no SSE2 on `.124`-class
    CPUs (`voodoo-cleanroom/build-stack.sh` comments; CLAUDE.md).
  - **VIA Nehemiah** *"removes 3DNow! instructions in favour of implementing SSE"*
    (<https://en.wikipedia.org/wiki/VIA_C3>).
- INFERENCE (medium):
  - The common denominator of their named targets is **SSE1**, exactly what our CPU has. The
    "SSE2/3/4/4a" paths can only be CPUID-selected extras.
  - "SSE4a", a PCI 5500 and "two cores minimum" point to a newer multi-core development host,
    whose spare core can absorb CPU-side culling. We have one 2 GHz core.

**A6 / A7 - AI and timeline.**
- Article: *"In early 2026 Michele asked me about making a new VSA100 driver … Months later he
  sends me a new Glide3 DLL"* [p9].
- Article: *"The project is very new—it began in late October 2026"* [p8].
- Article: *"For D3-4-V5 (Doom3 4 Voodoo5) yes: January 2027 for the base release … For
  ReinventFX there is no set date yet, but Michele likes the sound of Christmas"* [p9].
- INFERENCE (medium): the two dates are consistent if the Glide3 DLL came from pre-project talks
  and "ReinventFX" was named in late October. The GitHub repo is dated 2026-10-25/29. Every claim
  was about a month old and unreleased when printed (2026-11-25).

**A8 - New splash screen.**
- Article [p4]: a frame reading "3dfx … Napalm ReinventFX" (Napalm is the VSA-100 codename).
- Means: a replacement for Glide's start-up splash animation. Glide plays it at `grSstWinOpen`,
  through the splash plugin or its built-in splash. Confidence: medium.
- Ours: Glide reads `FX_GLIDE_NO_SPLASH` and `FX_GLIDE_SHAMELESS_PLUG` (h5 `gpci.c:1438,1445`).
  The panel row "Play the 3dfx splash plugin (default) / Skip the splash plugin" writes
  `FX_GLIDE_NO_PLUGIN` (`scripts/3dfx/3dfxctl/ctl_logic.h:221-224`, row at 353).
- To build: a new splash plugin DLL (plugin interface in h5 `glide3/src/fxsplash.h`). Cosmetic.
- Cost: none per frame; 2-4 s at context open, and skippable. Not a performance item.

### B. Geometry management - the headline claim

**B1 / B5 / B7 / B8 - HSR → "HGR - Hidden Geometry Removal".**
- Article: *"This includes HSR (or rather, HGR—Hidden Geometry Removal; a little spoiler for you!),
  triangle merging, texture merging, advanced strip-and-fan techniques, and more—all working
  together to ensure that only the geometry strictly necessary for rendering is sent to the
  graphics card"* [p7].
- Article: *"Michele has put massive efforts into geometry culling/combining and aggressive
  hierarchal Z buffer relief for big fps gains"* [p7].
- Chart footnote: *"glide3x HSR 0.16e, level C"* [p8].
- Means:
  - It lives in glide3x (the footnote names the DLL; FACT, high).
  - It is CPU-side triangle rejection against a coarse depth representation, a software analogue
    of hierarchical Z (INFERENCE, medium).
  - "Level C" is an aggressiveness level. The 3dfx ancestor had four tiling levels (§3).
    INFERENCE, medium-low.
  - "HGR" stresses that whole primitives are removed before they reach the card, rather than
    pixels.
- Ours today:
  - Measured on `.124`: `FX_GLIDE_HSR` levels 1-3 (fork `retro3dfx-hsr` 4429ef61,
    <https://github.com/voidsstr/retro3dfx-glide/blob/4429ef61aa89c35bd7092b6e3a66120ed772876e/glide3x/h5/glide3/src/ghsr.h>).
  - Model: a 32x32-tile grid of integer depth bounds; a triangle is dropped only if it is provably
    behind fully covered tiles. Only active with LESS/LEQUAL depth, no bias, stencil off, no AA,
    fullscreen (`voodoo-cleanroom/FORKS.md:27`).
  - Result: −14.5 % / −19.6 % in TFE, −3.7 % / −7.2 % in Quake III 1024, −4.5 % in Quake II, ±0 at
    Quake III 1600x1200. Frames bit-identical. Only 1.4-4 % of triangles are wholly hidden. The
    test costs 0.8-2.7 ms per frame (`reinventfx/README.md:117-158`). That is **≈ 400-500 cycles
    per tested triangle** (derived: 2.66 ms / 12,800 triangles; 0.82 ms / 3,430).
- To build (if anything):
  - Nothing more in Glide without a cheaper test. Our culler is pixel-exact by design.
  - A non-pixel-exact ("aggressive") mode would buy fps by dropping visible pixels. That is the
    failure the 3dfx original was known for (§3).
  - In DOOM 3, our culler switches itself off whenever stencil is on (all shadow and interaction
    passes).
  - Culling after T&L cannot remove the dominant cost here, the ICD's per-pass T&L.
  - Panel: at most an "experimental, off" row. We have no measurement where it pays.
- Cost and balance: CPU +0.8-2.7 ms per frame (measured); GPU fill −(dropped share).
- Quality: identical if exact; missing geometry if aggressive.
- **Fit: wrong direction for this CPU** - it moves work onto the bottleneck. It can only win where
  the card is the bottleneck (AA, 1600x1200) and the test is far cheaper than ~450 cycles per
  triangle.

**B2 - triangle merging.** Article as B1 [p7].
- Means, three candidates (INFERENCE, low):
  - (a) Merge edge-sharing triangles into quads or fans, so one setup or one test covers two.
  - (b) Merge coplanar triangles into fewer, larger ones, which is content-side (D3-4-V5).
  - (c) Merge consecutive draws with identical state into one batch.
- Ours:
  - (a) Our HSR level 3 tests "edge-sharing pairs" (FORKS.md:27).
  - (c) Batched triangle submission (ICD 0.1.3), a Glide state shadow (0.1.5, 0.1.89) and
    clipped-path batching (0.1.69) (`reinventfx/README.md:41`).
- Cost: (a) ~10-30 cycles per triangle to find pairs in an indexed list. (b) is offline.
  (c) is already done. GPU: fewer FIFO packets; our bottleneck is not the FIFO.

**B3 - texture merging.** Article as B1 [p7].
- Means (INFERENCE, low; meaning unknown):
  - (a) Atlas small textures into one, so batches are not broken by `grTexSource`.
  - (b) Pre-combine multi-layer stages into one texture, as D3-4-V5 does offline (*"combined into
    a single layer … 3-8 layers"* [p5]).
  - (c) Coalesce downloads.
- Ours: none of these. `grTexSource` is 0.5 % of DOOM 3's frame (prof report line 54).
  Runtime atlasing breaks `GL_REPEAT` wrapping, and DOOM 3 tiles everything.
- Cost:
  - (a) CPU repacking at upload, small GPU state savings, a risk of edge bleeding.
  - (b) Content-side; GPU passes and fetches fall by up to 3-8x.
- Fit: (b) is the big one, and it belongs to content (§5.K), not the driver.

**B4 - "advanced strip-and-fan techniques".** Article as B1 [p7].
- Means: the driver re-strips independent triangles. Each new vertex is then sent once instead of
  three times; Glide vertex arrays support `GR_TRIANGLE_STRIP/FAN`.
- Ours: ICD 0.1.87 strips, *"measured with no gain"* (`reinventfx/README.md:41`).
- Cost: CPU ~100-300 cycles per triangle for on-the-fly stripping unless cached (estimate).
  FIFO bytes per triangle fall about 3x. That is not our limit.
- Fit: no gain on our box (measured).

**B6 - "features very similar to those found in today's graphics cards"** [p7]. INFERENCE
(medium): hierarchical-Z/early-Z style rejection and primitive culling, done on the CPU. PCGH
describes 3dfx's HSR the same way (*"tries to imitate a modern feature in software"*). Ours: not
present beyond B1.

**B7b - "Z buffer relief"** (the part of B7 not covered by B1).
- Means, three candidates (INFERENCE, low):
  - (a) The CPU coarse-Z itself, i.e. B1.
  - (b) Avoid per-frame Z clears by alternating depth range and compare direction every frame.
  - (c) Turn depth writes off for geometry that provably needs none.
- Cost of (b): saves one full-screen Z clear per frame. At 1024x768 on 4 chips in SLI each chip
  clears ~196 K pixels; at 2 pixels per clock and 166 MHz that is ≈ 0.6 ms of card time. It helps
  only when card-bound (estimate).
- Fit: marginal for DOOM 3 (CPU-bound). Possibly worth an A/B under AA.

**C1 - The "dashboard" and the live HSR toggle** (3DMark screenshot [p7]; FACT for the text,
INFERENCE for the meaning).
- A `C:\WINDOWS\system32\cmd.exe` window sits behind 3DMark. Its first lines read:
  - `1 = driver normale (niente HSR, niente dashboard)`
  - `2 = dashboard, driver normale (l'HSR resta bloccat[o])`
  - `3 = dashboard, HSR con rimozione (BLOC MAIUSC: rim…`
  - then truncated entries `4 = cone…`, `5 = diag…`, `6 = cone…`, `7 = TEST…`, `8 = ANAL…`,
    `9 = LIVE…`.
- Translated:
  - 1 = "normal driver (no HSR, no dashboard)"
  - 2 = "dashboard, normal driver (HSR stays blocked)"
  - 3 = "dashboard, HSR with removal (CAPS LOCK: rem[oval…])"
  - The rest are probably diagnostics, test, analysis and live modes. "cone…" is unreadable;
    confidence low.
- Means (medium):
  - A launcher that swaps driver builds or modes.
  - A "dashboard" that can run with HSR blocked, so it reports rather than acts: an on-screen or
    side statistics display.
  - **Caps Lock toggles removal live.** That is how one demo frame can be photographed at 85 and
    148 fps [p7].
- Ours:
  - No on-screen display.
  - Statistics exist offline: `FX_GLIDE_STATS` pixel counters (fork `retro3dfx-pixstats` b187da7)
    and `FX_GLIDE_HSR_STATS` (FORKS.md:27); the ICD profiler `RETROGL_PROF`.
  - Hotkey plumbing exists in our Glide's swap path: `KBHIT(key)` = `GetAsyncKeyState`
    (h5 `gglide.c:2601`), used for the temporal-AA toggle, an AA toggle key and a screenshot key
    (`gglide.c:2646-2700`).
- To build: Glide - an on-screen display drawn just before the swap (where `KBHIT` lives), so it
  covers Glide games and our ICD. It must save and restore Glide state, and draw per sample under
  AA. It could show fps, triangles per frame, culled %, pixel counters, the active modes and the
  CPU path. Plus one configurable A/B hotkey for any opt-in feature. **Not Caps Lock**: many games
  bind it to "always run". Panel: an "On-screen statistics" row and a hotkey row.
- Cost: CPU ≈ 0.02-0.1 ms per frame (≤100 glyph triangles plus a state save) and ≈ 1 µs for the
  key poll. GPU: negligible fill, one small font texture (≤32 KB).
- Fit: good. It is also the right A/B tool for everything else here.

### D. CPU instruction sets

**D1 - "SSE1/2/3/4/4a optimizations"** [p7-8, Charlie].
- Means: CPUID-dispatched SIMD paths. On our Athlon XP only SSE1, 3DNow! and 3DNow!+/MMX-ext can
  run; SSE2 and later are `#UD` (FACT, high: CLAUDE.md build rules, `-march=pentium3`, no SSE2).
- Ours, ICD:
  - Mesa core already dispatches at run time (`src/mesa/x86/common_x86.c:322-359`): `MESA_NO_ASM`,
    `MESA_NO_MMX`, `MESA_NO_3DNOW`, `MESA_NO_SSE`.
  - The 3DNow! transforms are installed first (`:341-344`). The SSE ones then **override** them
    when SSE is present (`:352-359`). The DOOM 3 profile confirms the SSE transforms are live:
    `__mesa_sse_transform_points3_general` 3.2 % (prof report line 28).
  - Shipping flags are `-march=pentium3 -mfpmath=sse`.
- Ours, Glide: the h5 tree has CPUID dispatch (`gpci.c:1316-1348`) and 3DNow!/SSE triangle-setup
  tables (`gpci.c:557-600`). We build **two** variants:
  - `glide3x_h5.dll`: C triangle setup. The deployed one; the profile shows `_internal_trisetup`.
  - `glide3x_h5_x86.dll`: 3dfx's asm setup plus 3DNow!/MMX/SSE, chosen by CPUID; SSE2 left out
    (`build-stack.sh:157-176` in the v5-hw1214 worktree). The `asm-glide` worktree's head says
    *"NOT yet on silicon"*.
- To build:
  - (1) Measure the asm Glide variant; it already exists.
  - (2) A/B `MESA_NO_SSE=1` (the 3DNow! transforms on a K7). This is a zero-code experiment.
  - (3) New SSE1/3DNow! code for the C hot spots in DOOM 3: emit ≈ 6 %, `interp_wg` 1.9 %,
    `triangle_offset` 2.3 %, `dotprod_vec3` texgen 1.0 % (prof report lines 30-45).
- Cost and benefit (estimate, unmeasured): halving triangle-setup time (5.3 ms) would be ≈ +3-4 %
  fps; halving those C hot spots ≈ +3-5 %. All of it reduces CPU work. **Right direction.**

**D2 - "at least two cores … for some of the more fringe features"** [p8]. INFERENCE (medium):
work run in a worker thread (culling, CPU "shader" baking) overlaps the game thread on a second
core. On our single core the same work adds directly to frame time, and thread switches cost
microseconds. Anything they gate on two cores should be assumed **not viable** here.

### E. Stencil and DOOM 3's shadows

**E1 - "two-sided stencil"** [p8, Charlie: *"I have however made sure that features include
SSE1/2/3/4/4a optimizations, two-sided stencil, and FXT1 texture compression, thus adding expanded
performance and compatibility for the 1999-2007 era of gaming"*].
- Means: expose `GL_EXT_stencil_two_side` (and/or `GL_ATI_separate_stencil`, D3D9
  `TWOSIDEDSTENCILMODE`) on hardware with one stencil-op set. The driver applies the front or back
  op per triangle by facing. FACT (high): Napalm Glide has one op triple, `grStencilOpExt(fail,
  zfail, zpass)` (h5 `glide3/src/g3ext.h:99-108`).
- **FACT (high) - retail DOOM 3 1.3 uses it.**
  - The staged `DOOM3.exe` (5,832,704 B) contains `GL_EXT_stencil_two_side`,
    `glActiveStencilFaceEXT`, `GL_ATI_separate_stencil` and `glStencilOpSeparateATI`, plus the
    cvar `r_useTwoSidedStencil` with the description *"do stencil shadows in one pass with
    different ops on each side"* (`strings` on `Games-Library/Doom3/DOOM3.exe`).
  - Detection in the GPL source: `RenderSystem_init.cpp:448-458` (<https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/RenderSystem_init.cpp#L448-L458>).
  - Without it, the GPL `RB_T_Shadow` draws each volume twice, front-culled then back-culled, and
    four times when the view is inside a volume (`draw_common.cpp:1146-1166`). The GPL release
    replaced the retail depth-fail code with a *"patent-free work around"*, so retail's exact
    two-sided branch is not in the GPL tree. Its existence is proven by the binary's cvar text.
- Ours: the fx driver advertises `GL_EXT_stencil_wrap` (`fxdd.c:1945`) but **not** two-sided, and
  programs one face (`fxsetup.c:2270-2336`). Mesa 6.2.2's **core** already implements it:
  - `_mesa_ActiveStencilFaceEXT` (`src/mesa/main/stencil.c:248-262`)
  - `{ OFF, "GL_EXT_stencil_two_side" }` (`main/extensions.c:108`)
  - the enable path in `main/enable.c:948-950`
- To build (ICD):
  - Enable the extension; give fx per-face state; set facing in the triangle path (rasterization
    templates already compute facing for culling).
  - **Bucket front and back triangles per draw, and submit each bucket with its op**, when order
    cannot matter: colour mask off, depth mask off, both ops in {KEEP, INCR_WRAP, DECR_WRAP}.
    Those ops commute modulo 256, which is exactly DOOM 3's shadow pass.
  - Otherwise switch `grStencilOpExt` at each facing change, which preserves order but is slower.
  - Glide and kernel: no change.
- Cost:
  - CPU per shadow triangle: ~10-15 cycles (facing plus bucket). Without bucketing, an op switch
    at every facing change at roughly 50-100 cycles each (estimate) could eat the gain.
  - **Saves one complete vertex pass over every shadow volume**: transform, cliptest, clip, emit
    and loopback.
  - Estimate: shadow volumes are 30-50 % of the ICD's vertex work, and vertex work is ≈ 22 % of
    the frame. That is ≈ 3-6 % of frame time, **+3-6 % fps (low confidence)**.
  - GPU: identical stencil fill.
  - Quality: identical to a DX9 card's.
  - **Right direction** - pure CPU saving. Measure the shadow share first: `r_shadows 0` vs `1`
    on `demo1` bounds it from above.

**E2 - "The full suite of stencil shadows is accelerated by ReinventFX"** [p5].
- Means (INFERENCE, medium): hardware stencil on the VSA-100 (24-bit Z + 8-bit stencil), plus
  driver-side savings. Two-sided (E1) is the obvious one; shadow-volume clipping and stencil
  clears are others.
- Ours:
  - Hardware stencil is used. DOOM 3 got `color 32, Z 24, stencil 8` (`doom3/README.md:51-52`).
  - Stencil clears go through `grBufferClearExt` with colour off and stencil REPLACE
    (`fxdd.c:195-206`; the stencil-only case is at 361-371).
  - Infinite volumes (w = 0) defeat a guard band (`doom3/README.md:69-71`).
- To build: E1 first. Then possibly a specialised clip for extruded silhouette quads: their
  infinite edge projects to a 2D vanishing direction, so clipping reduces to a 2D screen-rectangle
  test (INFERENCE, low, research-grade).
- Open question: whether a scissored stencil-only fastfill preserves the Z bits, and its cost per
  light.

**E3 - "even cut alpha features like self-shadowing have been re-enabled"** [p5]. Content-side
(D3-4-V5). It means more shadow volumes, so more CPU T&L on our stack. ➖

### F. Texture compression

**F1 / F2 - "FXT1 now forceable"; "FXT1 texture compression".**
- Article: *"With FXT1 now forceable in the ReinventFX driver, HiDef/HiRes textures have become an
  option for Voodoo4/5"* [p5]; *"FXT1 texture compression"* [p8].
- Means: compress textures to FXT1 even when the game does not ask (FACT, high, by wording). The
  VSA-100 implements FXT1 and DXTC and takes textures up to 2048x2048
  (<https://en.wikipedia.org/wiki/Voodoo_5>). A 4 bpp format lets far larger textures fit in 64 MB
  per chip; under SLI each chip holds a full texture copy.
- Ours ✅:
  - ICD 0.1.92 `RETROGL_TEXCOMPRESS=force`: Quake II +9.4 % / +18.1 %, Quake III +10.9 % /
    +30.6 % without AA. Under AA: 2x +13-32 %, 4x +20-35 %. Image 32-35 dB, slightly blotchier
    lightmaps (`forcefxt1/README.md:9-39`).
  - The default stays "game decides". S3TC requests are stored as FXT1 because *"Mesa carries an
    FXT1 encoder and no DXTn one"* (`voodoo-cleanroom/CHANGELOG.md:699-703`).
- For stock DOOM 3:
  - `pak001.pk4` holds **8,116 precompressed `.dds`** images, while pak000/002/004 hold 8,715 TGAs.
  - Our runs log `...using GL_ARB_texture_compression` and `...using
    GL_EXT_texture_compression_s3tc` (`doom3/v5_cfg5_gfxinfo` logs).
  - So DOOM 3's bulk textures already arrive compressed, and "force" mostly matters for
    D3-4-V5-style hi-res TGAs. INFERENCE, medium: depends on `image_usePrecompressedTextures` and
    on how our ICD stores precompressed DXT.
- Panel ❌: 2.2.1 offers only "Game decides (default)" and "Off" (`ctl_logic.h:244-247`). A
  "Force" choice needs a per-choice ICD marker, planned as panel 2.3.0
  (`forcefxt1/README.md:40-43`; plan `docs/v56k-benchmark-plan.md:223`).
- Cost: CPU - FXT1 encoding at upload (one-off, slow per texel; load-time only). GPU - texture
  bandwidth and memory ÷4-8. **Right direction** (measured).

### G. Pixel shader emulation

**G1 - pixel shader emulation via CPU SIMD.**
- Article [p5]: *"he was dead set on getting pixel shader emulation working without destroying
  performance. I thought of my old idea from 2008 where one could use SIMD extensions to produce
  the shaders in CPU, but the question was always how to blit it into the pipeline. Then it hit
  me! Convert the shaders on the fly to a blended texture format the VSA-100 can put in the
  pipeline natively!"* Also: *"(I will admit SIMD powered shaders were inspired by their presence
  in a certain 2007 office program.)"*
- Article [p7]: *"While pixel shader emulation is momentous it's not the primary feature."*
- Means: the CPU evaluates the shader and writes a texture; the card samples and blends it like any
  texture (FACT, high, by wording). Two readings, both INFERENCE (medium-low):
  - **(a) Texture-space baking**, cached per (material × light state).
    - CPU ≈ 6-12 cycles per texel with SSE1/3DNow! for an N·L-modulate-pack kernel. A 256² texture
      takes 0.4-0.8 M cycles = 0.2-0.4 ms, plus an upload of 128 KB at 16 bpp, ≈ 0.6-1.3 ms at an
      assumed 100-200 MB/s.
    - FXT1-encoding the result on the fly costs several times more.
    - It works for static lights and textures with unique UVs. **It does not work for DOOM 3's
      interactions**: materials tile across many surfaces, and lights move and flicker. Every
      (surface, light) pair would need its own baked copy every time the light changes.
  - **(b) Screen-space CPU shading** composited as a texture: 640x480 × 2-4 lights × 20-40 cycles
    ≈ 12-50 M cycles = **6-25 ms per frame**, plus a 0.6-1.2 MB upload per frame. Not viable on one
    2 GHz core. It is plausibly one of the "fringe features" that need two cores.
- G2, FACT (high): their own 3DMark2001 SE screenshot shows *"Environment Bump Mapping N/A, DOT3
  Bump Mapping N/A, … Pixel Shader N/A, Advanced Pixel Shader N/A"* [p7]. No pixel-shader or DOT3
  path was exposed to Direct3D when the screenshot was taken.
- Ours: none.
- Fit: **wrong direction for DOOM 3 on this CPU.** Realistic substitutes on our stack are other
  researchers' topics: per-vertex N·L on the CPU (the ARB path already builds tangent-space light
  vectors per vertex), emboss bump mapping with 2 TMUs and the combine extension's subtract/bias
  (`GR_FUNC_MODE_X_MINUS_HALF`, `g3ext.h:141-148`), or content-side baking as D3-4-V5 does.
  Quality: none of these matches DX8 per-pixel DOT3. Emboss approximates diffuse bumps only.

### H. Anti-aliasing and LOD bias

**H1 - "Quincunx Sharper" / "Quincunx Smoother"** (chart [p8]; fully documented in §2).
- Ours ❌. Our Glide has the per-chip sample-offset tables Quincunx rewrites
  (`FX_GLIDE_AA2_OFFSET_*`/`AA4_OFFSET_*`, `gpci.c:1464-1594`) and the minihwc video code it
  patches.
- On a **2-chip** board the GPL patch would port almost directly. Prerequisites: the slave's
  `slaveIOBase` mapping must exist under vcr-kmd (unverified), and a 2-chip board must run our
  stack at all (panel: "not yet run on a two-chip board", `ctl_logic.h:618-650`).
- On our **V5 6000** it is a different design:
  - The 2x shape is cfg 6 = {4 chips, SLI 1, AA 1, high 0, analog 1} (`docs/v56k-benchmark-plan.md:1992-1994`).
    Each sample is rendered in banded SLI, so a chip's overlay scaler never holds the next band's
    lines. A vertical half-phase filter would read the wrong line at every band edge (INFERENCE,
    medium; their roadmap agrees).
  - A horizontal-only variant fits banded SLI. A 4-sample (cfg 7) variant adds blur to 4 real
    samples and was judged poor by its authors (Quadrunx, RESULTS_1.1.md:42-44).
- Cost (their measurement, 5500): CPU 0 per frame (register setup at open). GPU: 2x AA plus one
  extra scan-out line read on the filtering chip(s): −3.5 % (sharper) and −9.8 % (smoother) versus
  stock 2x at Quake III 1024x768x32.
- Quality: Quincunx-class. Edges between 2x and 4x, textures softer, which LOD bias offsets. Not a
  DX8 feature at all; the GeForce3's Quincunx is the reference.
- **Right direction** (card-side, near zero cost).

**H2 - LOD bias −1 / −2.**
- Chart bars "Smoother LOD −1" and "Smoother LOD −2"; footnote *"LOD 0 unless noted"*; panel
  *"−9% · −20% Cost of LOD bias −1 and −2, with or without HSR"* [p8].
- Means (INFERENCE, medium-high): the stock Glide **"Level Of Detail Bias"** slider. It writes
  `FX_GLIDE_LOD_BIAS` from −8 to +8, displayed as −2.00 to +2.00 in 0.25 steps (share INF lines
  699-709, 897). Glide adds it in hardware 0.25-LOD units (`gtex.c:2452-2460`;
  `fxglide.h:3324-3325`). So −1 = −4 and −2 = −8.
- Ours 🟡:
  - The Glide variable is honoured (`gpci.c:1828`, `gtex.c:2455`). Our ICD calls
    `grTexLodBiasValue`, so it applies to OpenGL games too.
  - The panel exposes only the ICD's `FX_LOD_BIAS` choices: Sharp −0.5 (default), Sharper −1.0,
    Neutral 0, Softer +0.5 (`ctl_logic.h:229-234`). There is no −2 and no Glide slider.
- Cost: CPU 0. GPU: texture bandwidth and cache misses; their measurement is −9 % / −20%.
- Note (INFERENCE, medium): **in DOOM 3 at 640-800 our card has headroom** (CPU-bound, 12.7 →
  12.4 fps from 640 to 800), so sharper LOD and even AA may cost little there.

**H3 - the stock panel's "Temporal AA Hotkey" and "Speed Settings"** (repo photo; FACT, high).
- Temporal AA: our h5 Glide has it - `FX_GLIDE_TAA_TOGGLE_KEY` (`gpci.c:1814-1815`), with
  per-frame alternating jitter rows 13/14 (`gglide.c:2646-2665`). The source marks 4-chip 8x and
  1-chip 2x as TODO (`gsst.c:1944, 2013`). It is unmeasured on our stack and not in our panel.
- `.124`'s Glide key still carries the AmigaMerlin INF default `FX_GLIDE_TAA_TOGGLE_KEY=*`
  (`doom3/v5_cfg5_gfxinfo` banner). Glide's `atol("*")` reads that as 0 = off (h5 `gpci.c:1331-1332`
  `GLIDE_GETENV`; INFERENCE, high).
- "Speed Settings" = vsync. Our panel already has it (`FX_GLIDE_SWAPINTERVAL`, `ctl_logic.h:317`).

### I. The Glide3 DLL

**I1 - "Months later he sends me a new Glide3 DLL, and it gives me a measurable 1.3 fps gain in
Doom3"** [p9].
- Means: a glide3x build that cut CPU or driver time in DOOM 3. The base fps, CPU, resolution and
  DOOM 3 build are not stated, so the figure **cannot be converted to a percentage** (FACT, high).
- In our terms (arithmetic on our profile; INFERENCE, medium):
  - Glide is 15.7 % of 78.7 ms = 12.4 ms. A Glide costing nothing would give at most ≈ 15.1 fps
    (+2.4 fps).
  - **+1.3 fps here (12.7 → 14.0) would need Glide's CPU time cut by ≈ 59 %** (7.3 ms of 12.4 ms).
- Ours 🟡: the asm Glide (D1) is the closest existing candidate, unmeasured. The profile's other
  Glide entries are `_grLfbReadRegionOrigin` 1.9 % (DOOM 3 frame-buffer reads) and state
  validation ≈ 1.5 %.

### J. Direct3D / 3DMark

**J1 - 3DMark2001 SE "Running WIth ReinventFX Drivers"** [p7 caption]. All values FACT (high),
read from the screenshot (§6.3).
- Means: "Platform 3dfx Voodoo5 (VSA-100) - VSA8 Direct3D 8 …" is the Direct3D adapter/device
  description 3DMark shows. "VSA8" appears in no public source we could find (web search
  2026-12-15).
- The Quincunx README (2026-10-29) says the display driver's Direct3D is *"not modified"*, and a
  Glide-level HSR cannot touch a D3D benchmark on 3dfx's driver: its D3D HAL does not go through
  glide3x.
- Two hypotheses (low):
  - (a) "VSA8" is a ReinventFX Direct3D 8 layer, perhaps a game-local `d3d8.dll` over Glide.
    That would let glide3x features (HSR, FXT1 force, Quincunx) reach D3D titles. The dashboard
    menu running beside 3DMark hints at this.
  - (b) It is another community driver's adapter name, and the 3DMark result has little to do
    with the glide3x work.
- Ours: our D3D is vcr-kmd's own DX7 HAL, on its own 3D path; Glide features do not reach it.
  3DMark2001 has never been run on our stack.

### K. DOOM 3 - "D3-4-V5" (Doom3 4 Voodoo5)

All FACT (high) as quotes; all content-side unless stated.

| ID | article | means / our analogue |
|---|---|---|
| K1 | *"For D3-4-V5 (Doom3 4 Voodoo5) yes: January 2027 for the base release"* [p9] | not available; nothing to test until then |
| K2 | *"I want to see his 'baby' Doom3 Reinvented with more horror, more fun, and much more OPTIMIZATION"* [p5] | - |
| K3 | *"The shaders have been stripped and replaced with fixed function calls"* [p5] | Material stages rewritten for fixed function (likely no DOT3/cube-map stages). **Our analogue:** stock 1.3 with the 2-byte check bypass, so the ARB path runs without its DOT3 pass (`doom3/README.md:40-46`; GPL `draw_arb.cpp:154`, `if ( glConfig.envDot3Available && glConfig.cubeMapAvailable )`) |
| K4 | *"The textures have been combined into a single layer containing all the details of what used to be 3-8 layers, this makes 2TMU chips like the VSA100 fly on the engine"* [p5] | Offline baking: fewer stages, so fewer passes per light interaction. **On our stack every pass is re-transformed on the CPU**, so fewer passes cut the dominant cost almost proportionally (INFERENCE, medium). The ICD-side equivalent for stock content: reuse transformed vertices across a surface's passes (`doom3/README.md:63-68`) |
| K5 | *"I've also added hand drawn details for nearly every surface"* [p5] | Presumably baked into K4's single layer (INFERENCE, low) |
| K6 | *"All of the particle effects are being remade for maximum performance and greater realism"* [p5] | Fewer and larger particles: less CPU and fill |
| K7 | *"The full suite of stencil shadows is accelerated by ReinventFX"* [p5] | see E1/E2 |
| K8 | *"even cut alpha features like self-shadowing have been re-enabled"* [p5] | see E3 |
| K9 | *"With FXT1 now forceable in the ReinventFX driver, HiDef/HiRes textures have become an option"* [p5] | see F1 |
| K10 | *"assets in progress to alter the gameplay into true survival horror. You will have to run to survive … scavenge bodies for supplies"* [p6]; *"True survival horror gameplay enhancements to follow"* [p9] | gameplay; ➖ |
| K11 | *"This cut makes the game one third as heavy, maybe even light enough for AMD K6-2"* [p6] | A K6-2 has 3DNow! and no SSE, so the remake must run without SSE. Our Athlon XP has both |
| K12 | *"Intended systems include older XP PCs, OSX PowerMacG5, MorphOS Amigas, Android, and a special focus on Voodoo 4/5 with development being done strictly on real Voodoo 5 hardware"* [p6] | Multi-platform implies a GPL-engine port or content that runs on stock engines (INFERENCE, low). Retail DOOM 3 refuses a VSA-100 ICD without a check bypass (`RenderSystem_init.cpp:527-528`) |
| K13 | *"This isn't a demake, it's an artistically optimized remake... that I'm masochistically writing in notepad!"* [p6] | Text-file content: materials, defs, scripts (INFERENCE, low) |
| K14 | Two screenshots [p6, p9]: close-up demons, no HUD, dark scenes with strong surface detail and glints; Michele: *"no one would ever guess that there's a 3dfx card behind those graphics!"* [p5] | No resolution, fps or settings shown |

**Not comparable**: no D3-4-V5 numbers exist. Our stock-1.3 baseline is 12.7 / 12.4 / 10.7 fps
at 640 / 800 / 1024, Low spec, 4 chips (`doom3/README.md:30-33`).

---

## 6. Every published number and setting, exactly

### 6.1 Serious Sam chart [p8] (`big_3dfx-serious-sam-perf.jpg`) - FACT, high

Title *"Serious Sam TFE 1.05: HSR on Voodoo5 5500"*. Subtitle *"Average FPS in the built-in
benchmark, 1024×768, 16-bit, Quality · ■ HSR on · ■ HSR off"*. Footnote *"Demo "Centro Urbano
Coop" (auto-demoMP0001, 138 s) · MesaFX 6.3.0.1 · glide3x HSR 0.16e, level C · lens flares off ·
LOD 0 unless noted"*.

| configuration | HSR on | HSR off | gain (computed) |
|---|---|---|---|
| No FSAA | 103.2 | 81.0 | +27.4 % |
| Quincunx Sharper | 57.8 | 45.1 | +28.2 % |
| Quincunx Smoother | 56.4 | 43.9 | +28.5 % |
| Smoother LOD −1 | 51.2 | 40.0 | +28.0 % |
| Smoother LOD −2 | 44.9 | 35.1 | +27.9 % |

The chart's side panels:
- *"+27–28% Average HSR gain in all five configurations"*. The computed mean is 28.0 %; Smoother
  is 28.5 %.
- *"+21% Minimum FPS with Quincunx Sharper: 39.7 vs 32.9"*. Computed: +20.7 %.
- *"−9% · −20% Cost of LOD bias −1 and −2, with or without HSR"*. Computed: −9.2 % / −20.4 %
  (on) and −8.9 % / −20.0 % (off).

Derived: Quincunx costs −44 to −46 % against no FSAA; Smoother costs −2.4 to −2.7 % against
Sharper. The ICD is **MesaFX 6.3.0.1**, Daniel Borca's 2005 community MesaFX (author "dborca" on
the 3dfxzone MesaFX threads; INFERENCE, medium on the exact build). It is not 3dfx's ICD and not
ours. The TFE version is 1.05; ours is v1.00 (`reinventfx/README.md:89-90`).

Our same demo, context only (different card, CPU and game version; never a ranking): 77.3 fps at
1024x768x16 and 68.7 at x32 (`reinventfx/README.md:81-84`).

### 6.2 Quake 3 photo [p7] (`big_hsr-quake-3-performance-3dfx.jpg`) - FACT, high

A photo of a **Philips** monitor (bezel text). Two identical frames side by side: the same view of
a large block wall and the same HUD (11 ammo, 96 health). The engine's fps counter reads
**85 fps** on the left and **148 fps** on the right (+74 %). Caption: *"A Quake 3 Timedemo With
HSR And ReinventFX Drivers Show A BIG Performance Boost."* No demo, map, resolution, card, CPU or
average is stated.
- INFERENCE (medium): the same rig as the Quincunx tests (Philips LCD, RESULTS_1.1.md:3-4), so a
  V5 5500 PCI. The off/on pair is consistent with the menu's Caps Lock live toggle.
- INFERENCE (medium): a wall filling the view is a culler's best case, since everything behind it
  is wholly hidden. It is one frame, not a timedemo average.

### 6.3 3DMark2001 SE screenshot [p7] (`big_3dfx-3dmrak-results.jpg`) - FACT, high

Window "Senza titolo - 3DMark2001 SE Pro"; Details dialog.

Settings:

| field | value |
|---|---|
| Platform | 3dfx Voodoo5 (VSA-100) - VSA8 Direct3D 8 … (truncated) |
| CPU Optimization | D3D Software T&L |
| Resolution | 1024 x 768 |
| Depth | 32 bit |
| Z-Buffering | 24 bit |
| Texture Format | Compressed |
| Buffering | Double |
| Refresh Rate | 60 Hz |
| FSAA Mode | None |
| Show Title Screens / Demo Sounds / Game Sound Effects / Game Music | Yes |
| Continuous Benchmark / Continuous Demo | No |
| Benchmark Run Count | 1 |
| Game Detail Level | Low |

Results:
- **3DMark score: 5073.**
- Car Chase Low / High: 88.2 / 44.1 fps.
- Dragothic Low / High: 78.3 / 32.8.
- Lobby Low / High: 91.0 / 48.0.
- Nature: N/A.
- Fill rate: single-texturing **340.7 MTexels/s**, multi-texturing **626.2 MTexels/s**.
- High Polygon Count, 1 light / 8 lights: **10.9 / 7.3 MTriangles/s**.
- Environment Bump Mapping, DOT3 Bump Mapping, Pixel Shader and Advanced Pixel Shader: **N/A**.
- Vertex Shader: **23.8 fps**.
- Point Sprites: **1.0 MSprites/s**.

The desktop also shows the dashboard menu (§5.C1), 3DMark2001 SE, Quake III Arena, CPU-Z, a
"3DAnalyze" shortcut (a Direct3D capability-forcing tool), Painkiller (an "…verd…" title, likely
Overdose), a "pcibench" shortcut, an Italian XP desktop and a 23:15 clock.

**Fill-rate reading (corrects our README, §9-C10; INFERENCE, medium).** Wikipedia gives the
Voodoo5 5500 as **667 MPixels/s and 667 MTexels/s**, and the 6000 as 1333 / 1333. A VSA-100 draws
2 single-textured pixels per clock at 166 MHz (<https://en.wikipedia.org/wiki/Voodoo_5>). Our own
4-chip fill of 1124.6 Mpix/s agrees (CLAUDE.md, vcr-kmd row).
- So 340.7 / 626.2 is 51 % / 94 % of a 5500's peaks, and 26 % / 47 % of a 6000's.
- The single-texture figure is half the multi-texture one, which is typical of a test bound by
  32-bit frame-buffer bandwidth.
- The multi-texture figure at 94 % of a 5500's peak is what makes **two chips** the likely card.
  The card is not stated.

### 6.4 The Quincunx repo's own numbers (supporting; FACT, high)

- **RESULTS_1.1.md:6-17** - Quake III, timedemo, maximum detail, 1024x768x32, V5 5500 PCI:

  | configuration | fps |
  |---|---|
  | Stock 2x AA, `SSTVB_PIXTHOLD` 48 | 31.5 |
  | Stock 2x AA, stock threshold | 31.3 |
  | Quincunx 1.0 | 29.0 |
  | Quincunx 1.1 sharper | 30.4 |
  | Quincunx 1.1 smoother | 28.4 |
  | Point filter (diagnostic) | 31.5 |
  | Quincunx and stock 2x at 16-bit | 45.9 |

- **Where the 1.0 cost went** (RESULTS_1.1.md:21-27): the slave's `vidPixelBufThold` stuck at its
  power-on 16 (29.0 → 30.2 when copied, 30.4 at 48; 56 corrupts), plus the filter's second line
  read.
- **`image.png`**: "Quake 3 Arena Demo 1 - 3dfx Voodoo5 5500 PCI (3dfx ICD + GLide3x 40409)".
  No FSAA 80.4, FSAA 2X 42, Quincunx Sharper 38.8, Quincunx Smoother 38.3, FSAA 4X 18.9.
  Resolution not stated. This runs **3dfx's own ICD**, not MesaFX.

---

## 7. What their numbers imply (analysis; INFERENCE throughout)

1. **The HSR gain does not change with the regime (medium).** With 2-sample AA each 5500 chip
   renders the full frame, so the card's fill per frame doubles; the fps fell 44-46 %. Yet the HSR
   gain is +27.4 % without AA and +28.2 % with it.
   - A culler that saved only fill would gain more under AA.
   - Equal gains in both regimes mean HSR removes ≈ 22 % (1 − 1/1.28) of whatever bounds each
     regime: submission work and fill alike.
2. **That share is at the ceiling for an exact culler (medium-low).** Our VSA-100 counters on the
   same demo, `auto-demoMP0001` at 1024x768x16, measured **20.6 % of drawn pixels rejected by
   the depth test** (`reinventfx/README.md:100-103`).
   - A perfect per-pixel culler on a purely fill-bound card could gain at most 1/(1 − 0.206) =
     **+26 %**.
   - A triangle-granular exact culler realises far less: we measured **2.7-3.1 % of triangles
     wholly hidden** in that demo (`reinventfx/README.md:135-139`).
   - Their +28 % therefore implies one of:
     - (a) a non-pixel-exact cull that drops partly visible geometry - the "aggressive" end of 3dfx's
       own HSR, which *"regularly surpassed the target, so that parts of the scene were missing"*
       (PCGH);
     - (b) much more hidden work in TFE 1.05 or their "Quality" settings;
     - (c) savings from the non-culling parts (merging, batching) that happen to match.
   - Their images do not settle it. No screenshot comparison was published.
3. **Their CPU can afford the test; ours cannot (medium).** Our exact culler costs ≈ 400-500 cycles
   per triangle. On a 3-4 GHz multi-core with SSE4-class code, and possibly a second core, the same
   work is a small fraction of a frame. That fits *"full potential when paired with very powerful
   CPUs"* and *"two cores … minimum"*.
4. **The minimum-fps gain is smaller than the average** (+21 % against +28 %). The worst frames are
   open views with little hidden, which is consistent with culling (medium).
5. **For DOOM 3 on our box the balance points the other way (medium-high).** The frame is CPU-bound
   in our ICD's software T&L (42.7 %), and the 4-chip card idles at 640-800. So the wins are:
   - CPU savings: two-sided stencil (E1), vertex reuse across passes (K4), a faster Glide (I1),
     SIMD (D1);
   - card-side quality that is nearly free: AA, LOD bias, FXT1.

   CPU-side culling and CPU shader baking spend the scarce resource.

---

## 8. Control-panel implications (what a panel needs to cover "all the article's settings")

The stock 3dfx Tools in the repo photo exposes its Glide settings from INF data. Our panel is
3dfxctl 2.2.1 (`scripts/3dfx/3dfxctl/3dfxctl.c:74`), with tabs Overview / 3D & Glide /
Anti-aliasing & SLI / OpenGL / Display & 2D / Clock / Advanced (`3dfxctl.c:3589-3591`).

| article setting | stock / their panel | our panel 2.2.1 | gap and note |
|---|---|---|---|
| Quincunx Sharper / Smoother | AA combo entries (repo photo), presumed Tweak Map 10/11 | AA row `SSTH3_SLI_AA_CONFIGURATION`, choices by chip count (`ctl_logic.h:359`, `ctl_aa_describe` 567-680) | Offer only on a 2-chip board with a Glide that implements 10/11; never on the 6000 (§5.H1) |
| LOD −1 / −2 | Glide "Level Of Detail Bias" slider −2.00…+2.00, `FX_GLIDE_LOD_BIAS` (INF 699-709) | ICD `FX_LOD_BIAS` −0.5 / −1.0 / 0 / +0.5 only (`ctl_logic.h:229-234`) | Add −2.0, or a Glide LOD-bias row in 0.25 steps (Glide and our ICD both honour it) |
| FXT1 forceable | - | "Game decides" / "Off" (`ctl_logic.h:244-247`) | "Force" needs the per-choice ICD marker (planned 2.3.0) |
| HSR / HGR, "level C" | 3dfx's own `FX_GL_HSR` 0-4 tiling combo (INF 777-786); theirs is a launcher menu | none | Our `FX_GLIDE_HSR` loses on this CPU; at most an experimental row, default off |
| Dashboard + live toggle | launcher menu, Caps Lock | none | Needs the Glide OSD first (§5.C1); then a row plus a hotkey row |
| Temporal AA hotkey | stock row, `FX_GLIDE_TAA_TOGGLE_KEY`=109 | none | In our Glide, untested on 4 chips (TODOs at `gsst.c:1944,2013`) |
| Speed settings (vsync) | stock row | ✅ `FX_GLIDE_SWAPINTERVAL` (`ctl_logic.h:317`) | - |
| Splash | new splash | ✅ plugin on/off (`ctl_logic.h:353`) | cosmetic |
| Two-sided stencil | - | none | An ICD feature, not a panel row (maybe an "off" switch for A/B) |
| SSE paths | - | none | Possibly an Advanced row for `FX_GLIDE_NO_CPU_EXTENSIONS` / `MESA_NO_SSE` A/B, or which Glide variant is installed |

**Panel finding (FACT, high).** The 2.2.1 AA evidence strings predate the 2026-09-30 AA fix and the
2026-12-15 unattended AA rounds:
- `ctl_logic.h:590` says 2x *"draws a ghost / double image"*;
- `:596` says 4x *"FROZE THE WHOLE PC"*;
- `:602` says 8x *"never run on this board"*.

The plan records 2x/4x/8x rounds run unattended on clean boots (`docs/v56k-benchmark-plan.md:226-232`).
The rows can stay EXPERIMENTAL and confirmation-gated; only the evidence text is stale.

---

## 9. Corrections to our earlier summary (`vcr-kmd/evidence/perf_1215/reinventfx/README.md`)

| # | README text | correction | evidence |
|---|---|---|---|
| C1 | L4-5: Pedini = the driver, Johanskis = D3-4-V5 | Right, but the driver is joint work: Charlie *"made sure that features include SSE1/2/3/4/4a optimizations, two-sided stencil, and FXT1 texture compression"*, and the pixel-shader idea is his | p5, p7-8 |
| C2 | L12 target | Add the named CPU targets: *"Pentium III, Athlon XP, VIA Nehemiah, and Pentium 4"* (ours is on the list), and *"4 or 8 core"* builds | p8 |
| C3 | L14 HSR | Add the "HGR" naming, *"features very similar to those found in today's graphics cards"*, the dashboard menu and the live Caps Lock toggle. Add the lineage: AmigaMerlin's Tools carry 3dfx's "Hidden Surface Removal" (`FX_GL_HSR` 0-4, tiling levels), and its aggressive levels were lossy | p7; INF 777-786; PCGH |
| C4 | L19 pixel shaders | Add *"not the primary feature"* and the 3DMark *Pixel Shader N/A / DOT3 N/A* | p7 |
| C5 | L20 AA | Now documented from source: GPL glide3x patch, 2-chip only, video-scaler 5-tap resolve, values 10/11, costs −3.5 / −9.8 % against 2x; the 6000 is excluded by their own roadmap. "LOD −1/−2" is most likely the stock Glide LOD-bias slider (`FX_GLIDE_LOD_BIAS` −4/−8) | §2; INF 699-709 |
| C6 | L22 dates | The article is internally inconsistent: talks "in early 2026" and a Glide3 DLL "months later" against a project that "began in late October 2026". The repo dates (Oct 25-29) fit the latter | p8-9 |
| C7 | L28 Serious Sam | Add the third side panel *"−9% · −20% Cost of LOD bias −1 and −2, with or without HSR"*. "+27-28 %" is computed 27.4-28.5 % | p8 |
| C8 | L29 Q3 photo | The bezel says **Philips**, the monitor of the Quincunx rig (V5 5500 **PCI**, Mac-flashed), so the photo is very likely from that 5500 | p7; RESULTS_1.1.md:3 |
| C9 | L30 3DMark | Add "Texture Format: Compressed", "Game Detail Level: Low" and the menu on screen | p7 |
| **C10** | L32-33: *"two VSA-100s at 166 MHz (2 x 166 Mpixel/s single, x2 TMUs multi)"* | **Arithmetic wrong.** A VSA-100 draws **2** single-textured pixels per clock, so a 5500 peaks at 667 Mpix/s and a 6000 at 1333. 340.7 / 626.2 is 51 % / 94 % of a 5500's peaks. The conclusion "two chips" still holds, via the multi-texture figure (medium) | Wikipedia Voodoo 5; our 1124.6 Mpix/s 4-chip fill |
| C11 | L34 test host | Add: SSE4a is AMD K10 (Barcelona) or later; the Quincunx rig is a **PCI** 5500, consistent with a non-AGP, newer, multi-core board (medium-low) | Wikipedia SSE4; RESULTS_1.1.md:3 |
| **C12** | L44: *"no (Mesa 6.2 here exposes stencil wrap, not two-sided stencil); Doom 3 has not been run on the V5"* | **Stale and incomplete.** (a) DOOM 3 has been run since: 12.7 / 12.4 / 10.7 fps (same README L169-171). (b) Mesa 6.2.2's core implements `GL_EXT_stencil_two_side` (off by default); our fx driver lacks per-face state. (c) Retail DOOM 3 1.3 uses two-sided stencil when present (`r_useTwoSidedStencil`: *"do stencil shadows in one pass with different ops on each side"*) | `main/extensions.c:108`, `main/stencil.c:248-262`; DOOM3.exe strings |
| C13 | L47 Direct3D *"VSA8 Direct3D 8"* | Unexplained name. The Quincunx README (Oct 29) says the display driver's D3D is unmodified, and a glide3x HSR cannot affect a D3D benchmark unless a D3D layer runs over Glide | §5.J1 |
| C14 | L147-148 explanation of their +27 % | Add §7.1-7.2: the gain is the same with and without AA and sits at the ceiling our counters set for a perfect per-pixel culler, so an exact culler cannot be the whole explanation | §7 |
| C15 | (absent) | The dashboard, the splash screen, the "two cores" caveat, the D3-4-V5 content list (K1-K14) and the Glide3 DLL "+1.3 fps" in our terms (≈ 59 % less Glide time on our box) are missing | §5 |

---

## 10. Recommendations (in order, for THIS CPU and card)

1. **Two-sided stencil emulation in the ICD.** Advertise `GL_EXT_stencil_two_side`, add per-face
   state and facing-bucketed submission when order-independent. First size it with `r_shadows 0/1`
   on `demo1`. Estimated +3-6 % in DOOM 3 at zero quality cost. **This is the article's "two-sided
   stencil" and "stencil shadows accelerated" on our stack.**
2. **Measure the existing asm Glide** (`glide3x_h5_x86.dll`, 3DNow!/SSE triangle setup chosen by
   CPUID) on DOOM 3 and the CPU-bound titles; it is our counterpart of "a new Glide3 DLL". Also
   A/B `MESA_NO_SSE=1`. Both are zero-code.
3. **Panel 2.3.0, covering the article's settings that pay or cost nothing:**
   - texture compression "Force";
   - a Glide LOD-bias row in 0.25 steps (or −2.0 among the ICD choices);
   - a temporal-AA hotkey row, once tested;
   - refreshed AA evidence strings (§8).

   No HSR row unless explicitly experimental and off.
4. **Glide on-screen dashboard plus one configurable A/B hotkey** (not Caps Lock). It reuses the
   `KBHIT` swap path, costs about zero, and makes every opt-in feature demonstrable the way their
   85/148 photo was.
5. **ICD vertex reuse across DOOM 3's passes** (`doom3/README.md:63-68`). This is the
   stock-content route to what D3-4-V5 gets by baking 3-8 layers into one ("one third as heavy").
6. **Quincunx only where it fits:** port the GPL patch for 2-chip boards if a V5 5500 ever runs our
   stack. For the 6000, at most a horizontal-only variant. Low priority.
7. **Do not pursue** CPU HSR beyond the measured prototype, or CPU pixel-shader baking for dynamic
   lighting. Both spend the scarce resource (§7.3, §5.G1).

---

## 11. Open questions

- Is their HSR pixel-exact? A screenshot diff of HSR on/off at "level C" would settle §7.2. What
  are levels A/B/C?
- What exactly does the "dashboard" display, and what are menu items 4-9 (`cone…`, `diag…`,
  `TEST…`, `ANAL…`, `LIVE…`)?
- What is "VSA8 Direct3D 8": a ReinventFX D3D8-over-Glide layer, or another driver's name? Did the
  3DMark run exercise any ReinventFX code?
- What CPU, and how many cores, did their Serious Sam and Quake 3 numbers come from?
- Does D3-4-V5 ship on retail DOOM 3 with a check bypass or on a GPL-engine port? Does it need
  ReinventFX features (two-sided stencil, forced FXT1)?
- In DOOM 3 on our stack: what share of ICD time is shadow volumes (`r_shadows 0/1`)? Does Low spec
  load the `.dds` precompressed textures, and how does our ICD store them?
- Does a scissored, stencil-only `grBufferClearExt` preserve the Z bits on the VSA-100? What does a
  per-light stencil clear cost?
- Does vcr-kmd expose the slave mappings (`slaveIOBase`) a Quincunx port needs on a 2-chip board?

---

## 12. Sources

**Article and its images:**
- HotHardware article 3639 (URL above); saved PDF `/home/voidsstr/Desktop/3dfx Voodoo Graphics
  Reinvented 26 Years Later With AI And Doom 3.pdf`, pages 1-11.
- Gallery image names and link targets from the PDF's link annotations: `big_strange-god-3dfx-cards.jpg`
  p1, `big_3dfx-vsa-100-chips.jpg` p3, `big_3dfx-napalm-reinvent-fx.jpg` p4,
  `big_3dfx-doom-3-screenshot-2.jpg` p6, `big_hsr-quake-3-performance-3dfx.jpg` p7,
  `big_3dfx-3dmrak-results.jpg` p7, `big_3dfx-serious-sam-perf.jpg` p8, `big_3dfx-doom-3-screenshot.jpg`
  p9.

**Quincunx repo** (permalink base
<https://github.com/mikepedo/Quincunx-Anti-Aliasing-for-3dfx-Voodoo5-5500/blob/13d24aa4f5fb0ed67398fd6fb77e403ffa9ab565/>):
- `README.md`, `RESULTS_1.1.md`, `ROADMAP_1.2.md`
- `patches/quincunx-1.1-glide3x.patch`, `patches/optional/quincunx-1.0-mesafx.patch`
- `image.png`, `tools quincunx.jpg`
- the v1.1 release

**History:**
- PCGH retro special (2017):
  <https://www.pcgameshardware.de/3dfx-Voodoo-Hardware-255488/Specials/3dfx-Voodoo-Retro-Special-1246582/>
- 3dfxzone "HSR" thread: <https://3dfxzone.it/enboard/topic.asp?TOPIC_ID=1112>
- NuAngel archive: <https://nuangel.net/archive/index04.html>
- AmigaMerlin 3.1 R1 `driver2k/3dfxvs.inf` (share, read-only), lines 640-662, 699-709, 746-751,
  774-786, 805-811, 897-911.

**Hardware and CPU:**
- <https://en.wikipedia.org/wiki/Voodoo_5>
- <https://en.wikipedia.org/wiki/SSE4>
- <https://en.wikipedia.org/wiki/Athlon>
- <https://en.wikipedia.org/wiki/VIA_C3>

**DOOM 3:**
- GPL source <https://github.com/id-Software/DOOM-3/tree/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer>:
  `RenderSystem_init.cpp:334-362, 448-458, 527-528`, `draw_common.cpp:1048-1167`, `draw_arb.cpp:154`.
- Staged retail 1.3 (read-only): `DOOM3.exe` strings, `Docs/MSR.txt:1-13`, `base/pak00*.pk4` listings.

**Ours** (read-only):
- Evidence, under `.claude/worktrees/v5-hw1214/voodoo-cleanroom/vcr-kmd/evidence/perf_1215/`:
  - `reinventfx/README.md`
  - `doom3/README.md`
  - `doom3/prof_doom3v5_640.report.txt`
  - `doom3/v5_cfg5_gfxinfo/*.log`
  - `forcefxt1/README.md`
- ICD, `voodoo-cleanroom/build/retro3dfx-gl` @ a82c7e1 (0.1.92):
  - `src/mesa/drivers/glide/fxdd.c`, `fxsetup.c`
  - `src/mesa/main/extensions.c`, `stencil.c`, `enable.c`
  - `src/mesa/x86/common_x86.c`
- Glide, `voodoo-cleanroom/build/retro3dfx-glide` @ e767d895 (h5):
  - `glide3x/h5/glide3/src/gpci.c`, `gglide.c`, `gtex.c`, `gsst.c`, `fxglide.h`, `g3ext.h`
- HSR prototype: fork branch `retro3dfx-hsr` @ 4429ef61 (link above).
- Panel and build:
  - `scripts/3dfx/3dfxctl/ctl_logic.h`, `3dfxctl.c` (2.2.1)
  - `voodoo-cleanroom/build-stack.sh`, `FORKS.md`, `CHANGELOG.md`
  - `docs/v56k-benchmark-plan.md` (all in the v5-hw1214 worktree)
