# ICD 0.1.94 - the release build of the four 0.1.94 tracks (clean-room lane; NOT yet run on hardware)

`opengl32_retail_v0.1.94_icd094.dll` - md5 **`679f8c11698314beb68d59cc5643b8fb`**, 2,867,356 bytes,
stamped `[voodoo-cleanroom 0.1.94]`, built from fork `voidsstr/retro3dfx-gl` branch `retro3dfx-094`
**`867a435`** (= `retro3dfx-093-fixes2` + `retro3dfx-094-reuse` + `retro3dfx-094-palette` +
`retro3dfx-094-cube` on 0.1.93 r10 `26d6ee5`, the log lines printf-checked - `43b2e84`, the release
candidate `be8b587e` - and the final review's three fixes: the face binner's bins drawn under the
triangles' raster state, a split edge cut by its endpoints' values, the two-sided split's point/line
count). What it is, every switch and default, the merge, the review and the plan below in full:
`voodoo-cleanroom/docs/research/doom3-v5/impl-icd094.md` (the review: section 3b).

Against the release r10 (`../../perf_1215/doom3_093/opengl32_retail_v0.1.93_r10.dll`, `def82204`):
imports + `msvcrt.dll!memcmp` (the reuse track's), exports identical (967), no SSE2 instruction, the
build's warnings the same set. Against `be8b587e`: imports and exports identical, `.text` 4,288 bytes
smaller (`fxRasterPrimitive` no longer inlined at its 80 call sites; it runs only on a raster
primitive change).

## Off-box: `wine_679f8c11/` - the three harnesses on THIS build, each against r10

All three PASS (`RUNLOG.txt`). `tools/auditfix_wine.sh` gained one check with the review: S2+S3 are six
separate two-sided draws, 4 point/line runs happened - this build's log reads `6 walked twice over one
transform (4 point/line run(s) ...`; `be8b587e`'s (`wine_be8b587e/auditfix/main.icdlog`) reads 8.

## Off-box: `wine_be8b587e/` - the three track harnesses on the release candidate, each against r10

| harness | result |
|---|---|
| `tools/auditfix_wine.sh` | every check passes, r10 shows every defect; `caps:` one line of 47 markers |
| `tools/d3pal_wine.sh` | PASS: `fast` = `0` at every draw (vertices and the card-side palette), r10's stream but for the two fixed steps; vertex-mode palette downloads 20 (`fast`) against 26 (`0`) |
| `tools/tnlreuse_wine.sh` | PASS: the same vertex stream and Glide state with reuse off/on/`doom3`, and r10's with reuse off; under `RETROGL_DOT3=skip` only a palette no draw samples differs (checked draw by draw); reuse counted as expected |

`RUNLOG.txt` keeps the first `d3pal`/`tnlreuse` runs, which FAILED: the merged ICD dropped every
vertex-mode DOT3 draw of both probes (`24 dropped (a unit-0 env, colour mask or lighting the emulation
does not reproduce)`). That is the auditfix group's gate (`fxdoom3.h fxd3_state_served`): the vertex
mode is right only with no R, G or B written, and the probes drew their bump passes with RGBA writes.
DOOM 3's bump pass writes alpha alone under a white colour; `tools/d3pal_probe.c` and
`tools/tnlreuse_probe.c` now draw it that way (r10 runs the same probes), and `tools/tnlreuse_wine.sh`
reads the merged `doom3 totals` line. Re-run with:

    bash voodoo-cleanroom/tools/<auditfix|d3pal|tnlreuse>_wine.sh <abs path of this DLL> <abs outdir> <abs path of r10>

(absolute paths: the runners mount the output directory into docker).

## On `.124`: `run_icd094.sh` (the lead runs it; NOT run; it checks this DLL is `679f8c11` first)

Round A on this ICD (`cells_icd094.json`, 12 cells: DOOM 3 640x480 bump ON A-B-A-B `RETROGL_DOT3PAL`
`fast` / `0`, `RETROGL_DOT3=skip`, the default normal maps, `nodl`, 1024x768 `fast` / `0`, Quake III
1024x768x32), round B on r10 in the same boot (`cells_icd094_r10ref.json`, 7 cells,
`V56K_ALLOW_ICD_DOWNGRADE=1`), six matched-frame captures (`def`, `pal0`, `skip`, `reuse`, `nodl`,
`face`) each keeping `C:\retrogl.log` (`shots/icd094_totals.txt` via `split_retrogl.py`), round C on this
ICD again (`cells_icd094_face.json`, 7 cells: `RETROGL_CUBEMAP=face` A-B-A-B against the defaults at
640x480, A-B at 1024x768 - the never-run rendering path last), then r10 back as the system ICD, read
back. The pass criteria are impl-icd094.md section 6.

**Do not open the 3dfx Control Panel 2.3.0 with this ICD installed**: its 1,536-byte capability list
overflows on this build's 47 markers (1,561 bytes) and it then offers no gated choice. Panel 2.4.x
(`worktree-panel24`) holds them.
