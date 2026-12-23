# The gate's hung DOOM 3 runs: what was read off `.124` (2026-12-22, 19:30-19:45)

From 17:39, the gate's DOOM 3 runs (`round_doom3_105a` d3_r1, d3_c1 and all three of `round_doom3_104`)
each used up their 30-minute cell with no fps line. The diagnosis, read while the fourth was hung:

- **The qconsole log stops after the warnings block** (`round_doom3_105a/d3_r1/diag/*FAILED*.log`). The
  run had loaded `opengl32` (the system ICD 0.1.105 for this lane), made its GL context current,
  initialised the game and the session, and printed `--- Common Initialization Complete ---`. It never
  printed `GL_VENDOR`, which `+gfxInfo` (the first start-up command) prints. The run at 17:34 that
  worked prints it right after the warnings.
- **The kernel ring shows a complete Glide open** for the hung run (pid 1988; `ring_live_doom3_pid1988.txt.xz`,
  `vcrctl log` read at 19:37): CRTC and sequencer setup, `pciInit0`, `sliCtrl`, `hwcSetSLIAAMode: enable
  done`, `SLI_AA_REQUEST -> ioctl 0, result 0, 4 chips live`, `hwcext 17`, then a gamma ramp load. After
  that it shows nothing, which is normal for a Glide game drawing over MMIO.
  - The `hwcext 19` / `hwcext 7` sessions near it (pids 840 and 816) are the bench's probes. Their
    `GET_SLAVE_REGS` is refused while a game holds the board, which is also the failure dumps'
    `ERR GET_SLAVE_REGS(0) failed`.
- **WINLIST and PROCLIST**: DOOM3.exe in the foreground, a 640x480 window, no dialog.
- **`C:\Games\Doom3\base\doomkey`**: 131 bytes, with an **empty key line**, rewritten at 19:11 by the
  run then hung. The staged library's copy (`Games-Library\Doom3\base\doomkey`) is 134 bytes with an
  18-character key line. Only sizes and lengths were compared; the key was never printed.
  - A retail DOOM 3 1.3 adds no start-up command without a valid key, so `+gfxInfo +timedemo demo1
    usecache` never ran, and the game waited at its main menu.

**At 19:44**, the steps taken:
- the hung run ended (PROCKILL 1424);
- the library's `doomkey` copied back with FILECOPY from the share, then read back byte for byte equal;
- the file made read-only (`attrib +r`).

The next DOOM 3 run (`round_doom3_105b/d3_warm`, 19:45) played the demo at 12.5 fps. Its log shows the
writes the attribute now refuses: `Couldn't write ../base/doomkey.` after the start-up commands, and again
after `guid set to ...` at the end of the demo. That run was also force-killed 10 s after WM_CLOSE.

The driver was not involved. The lost DOOM 3 rounds are run again by `../../../perf_1222/icd0105_d3redo`,
whose README has the rest.
