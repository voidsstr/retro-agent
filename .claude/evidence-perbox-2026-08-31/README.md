# Per-box verification sweep, 2026-08-31 - raw evidence

This directory holds the raw output of the first per-(box, title) rendering
sweep. `scripts/perbox/` ran it on 2026-08-31 from 10:31:53 to 11:04:43, in
commits d66c6ebf, bb21f4cd and 137b7300. The sweep wrote its output into its
own worktree, `/home/voidsstr/development/retro-agent/.claude/worktrees/perbox/`.
None of it was committed. On 2026-12-02 the files were moved here unchanged,
because that worktree was being removed.

| file | what it is |
|---|---|
| `matrix.jsonl` | 290 JSON lines, one per measurement. It covers 7 boxes (.123 .124 .133 .143 .171 .240 .246) and 41 titles: 277 distinct (box, title, shortcut) cells. 13 cells have two lines. The second line carries `"retest": true`: it is `retest.py`'s 90 s re-measure, and it replaces the first. |
| `evidence/*.png` | 268 GDI `SCREENSHOT 0` frames, named `<box>_<title>_<shortcut>.png`. They are the files named in the `evidence` field: all 264 `runs` lines, plus 4 `launch_failed` lines. Two of those 4 are .240 launches where only the `daemon.exe` mounter appeared. The other two are UnrealTournament crashing on .133 and .143. |

## Old paths: everything that cites this sweep uses the worktree path

To find a cited file here, replace the prefix
`/home/voidsstr/development/retro-agent/.claude/worktrees/perbox/` (or the
relative `.claude/worktrees/perbox/`) with `.claude/evidence-perbox-2026-08-31/`.
The old prefix appears in:

- the `evidence` field of every line of `matrix.jsonl`. It is left unchanged
  here, because the file is the raw record.
- `compat_evidence.ref` in `~/.retro-fleet/fleetbook.db`: 268 rows with
  `kind='screenshot'`, one per frame.
- committed notes under `.claude/evidence-1080p/_results/`,
  `.claude/evidence-readiness-2026-11-11/`, `.claude/evidence-refresh/` and
  `voodoo-cleanroom/vcr-kmd/evidence/d3dplan_1112/designs/G70.md`.

## Reading it

- 66 lines have `capture` set to "black - exclusive fullscreen surface, GDI
  cannot capture". Their frames are black or nearly black, at whatever mode the
  title set. GDI could not photograph the game's surface, so nobody saw it
  render. Those cells are recorded as `runs`, never as `verified` (see
  `scripts/perbox/README.md`).
- `status` in `matrix.jsonl` is the harness's raw verdict: `runs` 264,
  `launch_failed` 25, `not_deployed` 1. `to_compat.py` loaded the matrix as
  201 verified, 75 runs and 12 failed cells (`origin='measured'`,
  `source='perbox'`). Later sessions have re-measured some of those cells.
- The hardware has changed since this sweep. `.124` was then the GeForce2 GTS
  box. `.240`'s GPU has changed. `.246` is today's `.195` (ADMIN-PC). These
  frames are evidence about the 2026-08-31 machines only.

## Do not load this matrix into the compat database again

`to_compat.py` loaded it once, on 2026-08-31. Running it again would do harm:

- `put_render` is `INSERT OR REPLACE` keyed on (ip, title, shortcut, origin),
  so a second load overwrites every later `measured` row for the same cell
  with the 08-31 verdict (68 such rows existed on 2026-12-02, 60 of them
  `manual`).
- `put_evidence` would insert 268 more refs to the old worktree path, which no
  longer exists.
- `desktopcheck.py` reads the `evidence` paths in `matrix.jsonl` as written, so
  it skips every line silently - they all name the old worktree.

## The frames are worth auditing

At least one `verified` row does not match its frame. For .240, the perbox
title-level row for Quake3-TeamArena reads `verified`, OpenGL, 1920x1080,
fullscreen. Its frame, `240_Quake3-TeamArena_Play_Quake_III_Arena.png`, shows
the desktop with a "Cannot locate the CD-ROM" dialog and a "Windows cannot find
'SeriousSam.exe'" dialog, not Quake III. That cell was separately verified by
hand on 2026-09-01 (a `manual` row for the shortcut), so the title still has
real evidence, but the perbox row on its own is not.
