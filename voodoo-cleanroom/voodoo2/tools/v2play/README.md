# v2play: replay a recorded Glide 2 call stream through any glide2x.dll

v2play answers one question that a game run cannot: **given exactly the same Glide calls, do two
Glide 2 DLLs draw the same pixels?** A game hands its Glide different calls from run to run
(particles, timing, snapshots), so two game runs that differ do not say which DLL made the
difference. v2play takes the calls one run made, recorded by g2rec (`../g2rec`), and makes them
again, in the same order and with the same x87 control word, through each DLL on the same box.

MIT, ours, like `../v2iter` and `../v2dither`. It uses no 3dfx code: every Glide entry point is
found by its stdcall-decorated export name (`_grDrawTriangle@12`) and called with the dwords the
log recorded.

## The pieces

| file | runs on | what it does |
|---|---|---|
| `g2rec2play.py` | host | a g2rec log + its `.bin` dump → `PLAY.BIN` (the script) + a meta JSON |
| `v2play.c`, `build.sh` | host builds, the box runs | `out/V2PLAY.EXE`: loads `glide2x.dll`, replays `PLAY.BIN`, writes `<tag>.RD` (the reads) and `<tag>.LOG` |
| `v2play_run.py` | host | stages V2PLAY.EXE, the script and each DLL on a Win98 box, runs one replay per DLL, brings the reads back |
| `v2play_compare.py` | host | each run's reads against a reference run and against the pixels the game got in the recording |

## Recording a game for it

g2rec in front of the Glide the game normally loads, with the raw dump on and a frame window
around the frames of interest. For Half-Life on `.243` through `../../hlrun.py`:

```
--dll <g2rec glide2x.dll> --stage G2NEXT.DLL=<the Glide to record through>
--env 'G2REC_LOG=E:\V2\g2rec.log' --env G2REC_FRAMES=390-520 --env G2REC_FRESH=1 --env G2REC_DUMP=1
--env FX_GLIDE_NO_SPLASH=1 --no-trace
```

The folder (`E:\V2`) must exist before the run. Read the log and `g2rec.log.bin` back with
`DOWNLOAD`.

## What the script holds

In the log's order: every setup, state and texture call of the session up to the end of the last
draw frame; every buffer swap with the game's interval; the draw calls and LFB writes of the draw
frames (`--draw-frames`, inside the log's window - outside it g2rec logs no draws); each
`grLfbReadRegion` of those frames as a READ (the game's own snapshot reads); the control word the
game had at every call (`@cw` lines). Texture downloads before the draw frames are left out only
where a later download with the same arguments rewrites the same rows (the memory ends up holding
the same bytes either way). Queries and `grLfbLock`/`grLfbUnlock` are not replayed: a query
changes no pixel, and what a game writes through a lock pointer is not in the log (the meta counts
them under `skipped`, so a frame that needs them is visible).

`--bisect-frame N --bisect-x 608-639` adds a READ of that band before the frame's first draw and
after every draw of frame N whose vertices reach the band (and after every clear), so the first
draw after which two DLLs differ can be named. `--bisect-rows 207-361` narrows each READ to those
rows (default the whole height); a script with more bisect READs than `--max-reads` (2000) is
refused, because every READ is read back and downloaded from the box.

`--compact-state` keeps a long session's script small enough to upload (Half-Life sets about 600
`grTexSource` and 800 `grHints` a frame: 422 frames of that made a 24.8 MB script, 13.3 MB with
this): before the first draw frame, a state call is left out where a later call of the same
function (on the same TMU, or of the same hint type) before that frame sets the same state again.
The functions are the pure setters in `COMPACT_KEY`; the draw frames are never compacted. Whether
the state the replay reaches is the game's is then answered by the snapshot reads below, not
assumed.

`--force-cw 007f` makes every call under that x87 control word instead of the game's (a CW record
at the start and in place of every recorded one): it asks whether a picture depends on the
control word the calls are made under.

`--lock-reads 640x480` is for a game that reads its pixels through a lock pointer (a READ_ONLY
`grLfbLock`) rather than `grLfbReadRegion`: such a read leaves no pixels in the log, so the script
reads the locked buffer in the lock's place instead (kind `snaplock`), and those READs are compared
with the picture the game saved.

Every data block is checked against the md5 the recorder logged before it goes into the script.

## Is the replay faithful?

The game's snapshot reads were also recorded: g2rec dumped the pixels 3dfx's Glide gave the game.
`v2play_compare.py` compares each run's snapshot READ with those bytes. A replay through the same
Glide that reproduces them exactly replays the frame faithfully; anything else is reported, never
assumed.

## Limits

- Only Glide 2 (`glide2x.dll`). Only the first 64 vertices of a vertex list are logged by g2rec;
  a longer list stops the conversion.
- A `grGlideSetState` whose block came from a `grGlideGetState` in the log gets the block the
  replaying DLL itself wrote (the blocks are each DLL's own layout); any other is refused.
- The box's registry, `voodoo2.ini` and the environment variables the log recorded at
  `grSstWinOpen` are what both DLLs read; the runner sets the recorded variables and records the
  rest before and after.
