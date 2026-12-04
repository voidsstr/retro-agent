# TFC by hand, 2026-12-04 16:41-16:46 (.124, clean-room stack, agent 1.101.0)

The same command line campaign step 113 ran (`C:\Games\HalfLife1\LANCHECK.BAT`:
`hl.exe -nosierra -full -gl -w 1280 -h 960 -toconsole -game tfc -condebug +exec lancheck.cfg +map 2fort`),
driven one agent command at a time, with WINLIST checked before every key
(`hl.exe` owned the foreground each time).

| time | step | result |
|---|---|---|
| 16:41 | `vcrctl reset-engine` (the soak's close had left cmdFifo0 on) | `ok`; FIFO read back off; ring 11499 `engine reset (requested): idle again` (`ring_reset.tsv`) |
| 16:43:27 | `LAUNCH LANCHECK.BAT` | `hl.exe` pid 1292, window "Team Fortress" 1280x960 |
| 16:44:31 | `UIKEY F5` (the staged config.cfg binds F5 to `snapshot`) | `C:\Games\HalfLife1\2fort0000.bmp`, 1280x960, in the ROOT - not `tfc\` (`f5_snapshot_2fort0000_half.png`, scaled to 640x480: 2fort rendered, TFC's MOTD up) |
| 16:45:13 | `UIKEY TILDE`, then F5 | the console opens over the MOTD (`tilde_console_open_2fort0001_half.png`) |
| 16:45:28 | `UIKEY TEXT:quit`, `UIKEY RETURN` | `hl.exe` gone by 16:45:34; foreground the agent's console |
| 16:46 | FIFO, ring, DISPLAYCFG | cmdFifo0 baseSize 0 (off), readPtr 0xdc71c; `SLI/AA off: Glide asked` -> `HWCRLSEXCLUSIVE` -> `released 14 views` (`ring_session.tsv`); desktop 1280x1024x32@85 |

`tfc\qconsole.log` (written by `-condebug` in the MOD directory, not the root)
held only `Using secondary sound buffer` throughout, as in the soak and in DMC's
09-28 run. The F10/F9 binds of `tfc\lancheck.cfg` were not in force: config.cfg
runs after the command line on WON 1.1.0.8 (its `valve.rc` has `exec
autoexec.cfg` and `stuffcmds`, no `exec config.cfg`), and the config.cfg the
soak's exit wrote still read `bind "F10" "quit prompt"` and had no F9.
