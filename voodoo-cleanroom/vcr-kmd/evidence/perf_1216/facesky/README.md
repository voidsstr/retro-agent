# DOOM 3 face mode across the whole demo (`RETROGL_CUBEMAP=face`, ICD 0.1.94, 2026-12-16)

Clean-room lane. `.124`, Voodoo 5 6000, four chips (cfg 5, no AA), vcr-kmd; system ICD 0.1.94
(`../icd094/opengl32_retail_v0.1.94_icd094.dll`, md5 `679f8c11`); system32 Glide = the Glide 094 C
build `d2c099dc` (identical to the released `0fa2da0a` within noise with its switches off -
`../glide094/README.md`). Stock `DOOM3.exe` 1.3, `demo1`, 640x480x32, bump mapping on
(`image_useNormalCompression 1`), unattended.

The ICD 0.1.94 captures (`../icd094/`) sampled frames 300 / 900 / 1500 and saw face mode change the
picture only once, over one window at frame 1500. This sweep samples **every 100th frame** (100 ...
2100 of the demo's 2,148) in two runs - the defaults (`RETROGL_CUBEMAP=skip`) and face mode - to
find every place in the demo where face mode draws something the defaults leave out.

## Result

**`demo1` has no sky.** Every sampled frame is indoors (Energy Processing and the corridors after it;
`shots/fs_def_*`), so its cube draws are reflections, and a sky still needs another map.

**Where face mode changes the picture, it is glass.** `compare_facesky.py` (pixels differing by more
than 8 levels, largest connected region) flags 14 of the 21 frame pairs, but most of that is the demo
drifting between runs, not the cube path: light flicker and the weapon switch land a frame apart
(frames 300, 600, 800, 1000-1300, 1600 differ over whole walls, in both directions). The regions
where face is consistently **brighter**, on a pane the defaults draw dark, are glass panels:

| frame | region (x, y) | face minus defaults, mean | what it is |
|---|---|---|---|
| 1400 | 480-624, 176-272 | +10.2 | the window at the right edge (the one the icd094 capture saw at 1500) |
| 1500 | 552-640, 148-252 | +15.5 | the same window |
| 1700 | 436-636, 164-356 | +10.8 | a large interior window, right of centre |

At frame 1700 (`cand_1700.png`, and the lead's 2x zoom described here) the defaults draw the pane as
dark see-through glass; face mode lays a mottled environment reflection over it and the room behind
stays visible through the reflection - DOOM 3's glass material with its cube-mapped reflection stage,
drawn on the VSA-100 face by face. One thing one frame cannot settle: a lighter vertical band at the
pane's left edge may be a cube-face boundary or simply that face's content. A reference render of
the same frame from a full OpenGL implementation would settle it.

**Speed and counters** (the ICD's own totals, `shots/*_retrogl.log`, the DOOM 3 process of each run):

| | defaults (`skip`) | face |
|---|---|---|
| `demo1` with 21 screenshots | 2148 frames in 201.5 s = 10.7 fps | 202.7 s = 10.6 fps |
| cube draws | 4,796 dropped | 4,554 drawn on the card face by face, 0 dropped |
| face-mode work | - | 324,340 triangles, 100,793 split into 213,230 pieces, 282 face levels stored |

The ~240-draw gap between `skip`'s count and face mode's (4,796 vs 4,554 here, 4,752 vs 4,512 in the
icd094 captures) is not a loss: `skip` counts a cube draw before T&L, face mode at its render start,
after the clip test, which a draw clipped away whole never reaches - settled from the source in
`../icd094/README.md` (the matched-frame captures).

## How it was run, and what went wrong first

`run_facesky.sh` runs `d3shots_facesky.py` (a copy of `../../perf_1215/doom3_093/d3shots_093.py`)
twice. Two faults were found and fixed in the copy, both recorded in its comments:

1. **21 `+wait`/`+screenshot` pairs on the command line killed DOOM 3 at startup** - no log, no
   dialog. id Tech 4's `ParseCommandLine` keeps the `+` commands in a fixed array of 32 console lines
   with no bounds check, and this needed 55. The pairs now go in `base\facesky.cfg` (`+exec`).
2. **DOOM 3 outlives a 10-second wait after `WM_CLOSE`**: the defaults instance was still shutting
   down when the face run started, so the face run's launch failed and its cleanup deleted the
   defaults instance's screenshots on the box (the frames had already been downloaded). The copy now
   waits up to 120 s for the exit and refuses to launch while an instance is alive;
   `run_face_only.sh` then re-ran the face arm alone. The failed attempt's logs are kept as
   `shots/fs_face_FAILED_*` (they hold only the defaults process).

    bash run_facesky.sh            # both arms (the second needs the fixed copy - it has it now)
    bash run_face_only.sh          # the face arm alone
    python3 compare_facesky.py     # compare.txt + cand_<frame>.png

## Files

| file | what |
|---|---|
| `shots/fs_def_640x480_<i>.png`, `shots/fs_face_640x480_<i>.png` | frame `(i + 1) * 100` of `demo1`, the engine's own screenshot (no AA, so the read-back is the image) |
| `shots/fs_*_qconsole.log`, `shots/fs_*_retrogl.log` | DOOM 3's console log and the ICD trace (with its totals) of each run |
| `compare.txt`, `cand_<frame>.png` | the comparison and its crops (defaults left, face right, 2x brightness) |
| `run.out`, `run_face.out` | the runs' console output |
