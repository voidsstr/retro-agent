# G01 E0 on silicon: which game closes leave the command FIFO on, and why (2026-12-04)

Clean-room lane: `.124`, V5 6000, 4-chip SLI. Stack:

| component | build |
|---|---|
| `vcrmp.sys` | fda1b8c9 |
| `vcrdd.dll` | 95678704 |
| `glide3x.dll` (retro3dfx-glide h5) | 07c96fd9 |
| `retroicd.dll` | 0.1.84 be518e43 |

This answers G01 open question 3 (`d3dplan_1112/designs/G01.md` section 11), "Which Glide path does it?". The evidence came from the stability campaign's own reads. No extra experiment was run.

## 1. What was counted

After each GL title, the runner reads `vcrctl fifo` with nothing on screen.

| title | engine path | closes | cmdFifo0 left on |
|---|---|---|---|
| Quake III Team Arena | ioquake3 (SDL2) -> system ICD | 4 (timedemo, shot, soak, soak re-run) | **4** (baseSize0 0x1fe, status 0x1f) |
| Quake II | Quake2Complete (own Win32 GL code) -> system ICD | 3 (timedemo, shot, soak) | 0 |
| Counter-Strike 1.6 | hl.exe -gl -> system ICD | 3 (timedemo, shot, soak) | 0 |
| Unreal Tournament 436 | Epic's `OpenGLDrv.dll` -> system ICD | 2 (shot, soak) | **2** (baseSize0 0x1fe, status 0x1f) |
| RtCW MP | retail `WolfMP.exe` -> system ICD | 1 (soak), closed by the harness's WM_CLOSE when its frame budget ran out (`notes.json`) | **1**, not counted with the own-quit closes |
| Soldier of Fortune II MP | retail `SoF2MP.exe` -> system ICD | 1 (soak) | 0 |
| Jedi Academy MP | retail `jamp.exe` -> system ICD | 1 (soak), closed by the harness's WM_CLOSE: its ESC at 58 s landed during the map load and disconnected it (`notes.json`) | **1**, not counted with the own-quit closes |
| Quake (GLQuake) | `GLQUAKE.EXE` -> system ICD | 1 (timedemo): its scripted `quit` opened the quit menu, the harness's WM_CLOSE raised WinQuake's "Confirm Exit" box, and the close came three hours later when it was answered (section 2a) | **1**, the measured popup trigger |
| Team Fortress Classic | WON `hl.exe -gl` -> system ICD | 2: the soak (16:23), where the harness's F10 was the stock `quit prompt` and the close came when its box was answered (section 2b); then a hand-run `~` quit (16:45) | **1** (the `quit prompt` close); the console quit closed clean |

The campaign continues past these titles. Each later title's read is in its step's `done.json` (`post.fifo`) and in `REPORT.md`.

Every Quake III close was the game's own `quit`: `nextdemo "quit"`, or a scripted `quit`. UT99's was its own `Exit` command, bound to F10 by the harness. The harness logged no "still running - WM_CLOSE" line for any of them. So none of these closes was a kill.

## 2. Why: the lost-context close

The evidence is in three places:
- `ring_q3_vs_q2_close.txt`: the ring's Glide-session events for every run;
- `retrogl_q3_q2_closes.txt`: the ICD's own trace;
- the Glide source.

**Quake II's close (clean).** It runs while still in its mode:
- `SLI_AA_REQUEST disable` -> `SLI/AA off: Glide asked`;
- `VGA_RESTORE` -> `HWCRLSEXCLUSIVE`;
- the desktop mode set;
- `released 14 views`.

This is `hwcRestoreVideo`'s idle branch (`minihwc.c:5980`), which writes `cmdFifo0.baseSize = 0` before the SLI/AA escape.

**Quake III's close (stale).** The probe session closes normally (see section 4). The real session's close, in all four runs:
- `SLI/AA off: display reset`: a mode set arrives while the Glide session is still open;
- the desktop mode set;
- `DirectDraw exclusive 0`;
- `released 14 views` at process exit.

There is no Glide-initiated SLI disable, no `VGA_RESTORE` and no `HWCRLSEXCLUSIVE`.

The ICD did its part. For pid 1036 (ring pid 0x40c) `retrogl.log` shows:
- `wglDeleteContext` -> `fxMesaDestroyContext: board closed`;
- at process exit, `cleangraphics: process exit -> grGlideShutdown()`.

So the close happened below the ICD, and the order of the engine's own shutdown decided it.

1. **The session is marked lost before its context is deleted.** The engine tears down its window or its fullscreen state first. That reaches Glide's window hook as `WM_DISPLAYCHANGE` or `WM_ACTIVATEAPP(FALSE)`, and either one sets the session's lost word (see "Where lost comes from" below).
2. **The context is deleted afterwards.** `wglDeleteContext` -> `grSstWinClose` (`glide3/src/gsst.c`, the `GLIDE_CHECK_CONTEXT` block) finds `*gc->lostContext` set. It takes the WIN32 `else` branch, `hwcResetVideo` -> `resetVideo` (`minihwc/win_mode.c:372`). That branch does only DirectDraw work: RestoreDisplayMode, SetCooperativeLevel(NORMAL) (the ring's `DirectDraw exclusive 0`) and Release. It sends **no HWC escape**, and it **never writes cmdFifo0**.
3. **The process exits.** Its views are released with the fetcher still enabled. Every later D3D triangle is dropped (G01).

Every stale close has exactly ONE desktop mode set, preceded by `SLI/AA off: display reset`. The ring cannot say who asked for it. It may be the engine: SDL2 restores the desktop mode as it hides a fullscreen window. Or it may be Glide's own lost-branch `RestoreDisplayMode`, after the window merely lost the foreground. Both give the same signature. What the ring does show, in every stale close and in no clean one, is the missing pieces: no Glide-initiated SLI disable, no `VGA_RESTORE`, no `HWCRLSEXCLUSIVE`. The harness and the agent set no modes, and no other program was running.

**UT99 is the second engine, and its own log gives the order** (`ut99_shot.log`, the campaign's step 071):

    Exit: Game engine shut down
    Log: Unbound to WinDrv.dll
    Log: DirectDraw End Mode
    Log: DirectDraw RestoreDisplayMode: DDERR_NOEXCLUSIVEMODE
    Exit: DirectDraw released
    Exit: Windows client shut down        <- the viewport and its window are gone
    ...
    Exit: Rendering shut down
    Log: Unbound to OpenGLDrv.dll         <- the GL context goes with the render device

UE1 destroys the Windows client (the viewport window Glide hooked) before it shuts down rendering. `WinDrv`'s own DirectDraw object never held exclusive mode, so its `RestoreDisplayMode` failed harmlessly. The ring then shows the lost-branch signature (pid 0x6dc = 1756):
- `SLI/AA off: display reset`;
- mode 159;
- `DirectDraw exclusive 0`;
- `released 14 views`.

So "SDL vs native Win32" was the wrong axis. **The axis is whether the engine deletes its GL context while its window is still the active, fullscreen one.**
- Quake II and GoldSrc do, and close clean (0/3 each).
- ioquake3 (SDL2) and UE1 do not, and leave the FIFO on (4/4, 2/2).

**Where "lost" comes from on this stack.** At open, `hwcShareContextData` (`minihwc.c`, the NT branch) asks the kernel for the shared context word with HWCEXT 0x17 (`VCR_HWC_CONTEXT_DWORD_NT`).
- vcr-kmd does not implement 0x17. It falls into `vcrdd_escape.c`'s `default:` branch and answers FAIL.
- That is the `hwcext 17` WRN logged twice in **every** GL session. It accounts for most of each step's "ERR/WRN in the ring" count. It is the designed fallback, not a fault.
- Glide then uses its own `dummyContextDWORD`. Only Glide's `WINXP_ALT_TAB_FIX` window hook (`_XPAltTabProc`, `minihwc.c:9612`) writes that word. It sets it on:
  - **`WM_DISPLAYCHANGE`** (unconditional);
  - `WM_ACTIVATEAPP(FALSE)` (unconditional);
  - minimize, hide, iconic or disabled, but only in a `WINXP_SAFER_ALT_TAB_FIX` build.

So on vcr-kmd, "context lost" means **"this process's window saw a display change, or lost the foreground"**. It never means "another program took the board", because nothing reports that. SDL's shutdown restores the desktop mode before deleting the context. The resulting `WM_DISPLAYCHANGE` reaches the hooked window first, and that alone sends the close down the lost branch.

*Predicted by the same rule, not yet measured on hardware:* the close also takes the lost branch, leaving the FIFO on, after any of these during a fullscreen Glide session:
- alt-tab out;
- a screensaver;
- a popup that takes the foreground - **measured since, section 2a**;
- any program's mode set;
- a game's own in-session `ChangeDisplaySettings` (the GLQuake video-menu case in `retro-3dfx/FINDINGS.md`, 2026-10-15) - **measured since, section 2b**.

*Candidate Glide-side complement to the kernel guard (not made):* in the lost-context branch, ask the kernel whether this process is still the exclusive owner and the only one mapped (`HWCEXT_QUERYCONTEXT`, or a new query). If it is, write `cmdFifo0.baseSize = 0` and release exclusive as the idle path does. Today the lost-context close never releases exclusive either; the release happens only when the views are torn down at process exit.

## 2a. Measured: a popup that takes the foreground (GLQuake, 12-04 13:14 - 16:10)

The Quake 1 timedemo step left `GLQUAKE.EXE` running (its harness defect: `notes.json`, fixed in `lan_check.py`). The campaign stopped at 13:15:37. The box was then left untouched until 16:09, and the close was made by answering the dialog. Ring ticks are milliseconds. Evidence: `q1_confirm_exit/` (`ring_after_yes.tsv` - the whole session, read after the exit; `health_after_yes.json`; `before_yes.png`; `reset_engine.json`).

| ring tick | what happened |
|---|---|
| 7617064 | GLQuake's own `ChangeDisplaySettings`: mode 155, 1280x960x32 **@60** (no refresh asked) |
| 7618267 - 7619001 | Glide opens: DirectDraw exclusive, mode 156 1280x960x32@85, `HWCSETEXCLUSIVE`, 4-chip SLI on. Two CRT mode sets 1.2 s apart, the game's and Glide's |
| 7919470 | +300.5 s, the harness's WM_CLOSE at its time budget. WinQuake answers WM_CLOSE with a `MessageBox` ("Confirm Exit"); GLQuake loses the foreground and restores the desktop mode: `SLI/AA off: display reset`, mode 159 1280x1024x32@85. The session is now lost |
| 7936408 | pid 204 maps and releases its own 14 views while GLQuake still holds its 14: G01's OWNED case, harmless. By its timing (13:14:52, right after the phase's JSON) and its calls (a Glide init with no window open), this is lan_check's `board_alive`, `glideprobe --noopen`. The process name is not in the ring |
| 8521626 | +602 s: the 600 s screensaver (`ssstars.scr`) starts; GLQuake logs `DirectDraw exclusive 0` |
| 18452017 | 16:10:06, "Yes" answered: GLQuake re-sets its own mode 155 (@60) as the dialog closes |
| 18452689 | +672 ms: `DirectDraw exclusive 0`, `released 14 views`, mode 159. No `HWCRLSEXCLUSIVE`, no "Glide asked" - the lost branch |

Read with nothing on screen afterwards: cmdFifo0 baseSize 0x1fe, status 0x1f, readPtr 0x9423c (**stale**). `vcrctl reset-engine` cured it (baseSize0 0, readPtr 0).

Two more facts from the same three hours:
- **An idle orphaned FIFO does not stall the 2D engine.** The screensaver drew through the 2D engine for three hours with cmdFifo0 on and idle (0x1f): `2D engine released after 15752278 ops`, no give-up. The 11-12 give-up came from a BUSY FIFO (0xa1f).
- **Every user close of a WinQuake-derived window takes this path.** A person closing GLQuake's window (Alt+F4 or the taskbar's Close) gets the same "Confirm Exit" box, which deactivates the game before it quits. This is inferred from the WM_CLOSE handler, not measured separately.

## 2b. Measured: a game's own mode set before its quit box (WON TFC, 12-04 16:23 - 16:45)

Campaign step 113 (`gl_tfc_soak`) left `hl.exe` running. WON 1.1.0.8 runs config.cfg after the command line, so the harness's F10 was the stock bind `quit prompt` (its harness defect: `notes.json` `gl_tfc_soak`, fixed in `lan_check.py`). The box was answered by hand, and the same command line was then run by hand and quit through the console, for comparison. Evidence: `tfc_stuck/` (`ring_after_ok.tsv` - the soak's whole session; `health_after_ok.json`; `winlist.json`; the two screens), `tfc_console_quit/` (`ring_reset.tsv`, `ring_session.tsv`, `f5_snapshot_2fort0000_half.png`, `tilde_console_open_2fort0001_half.png`, `steps.md`).

| ring tick | what happened |
|---|---|
| 19254603 - 19255431 | `hl.exe` starts: DirectDraw exclusive, its own mode sets 76 (640x480x16@85), 159, 87 (1280x960x16@60) |
| 19256525 - 19257353 | Glide opens: mode 156 1280x960x32@85, `HWCSETEXCLUSIVE`, 4-chip SLI on |
| 19340900 | ~88 s after the launch, the first F10: `quit prompt`. Before showing its Win32 "Are you sure you want to quit?" box, HL sets its OWN modes while Glide still owns the board: `SLI/AA off: display reset`, then mode 78 800x600x16@60 and mode 73 640x480x16@60. The session is now lost |
| 19688994 | 16:30:38, right after the phase: pid 456 maps and releases its own 14 views while `hl.exe` holds its 14 - lan_check's `board_alive` (`glideprobe --noopen`), G01's OWNED case, harmless (as in 2a) |
| 19773478 - 19773759 | 16:33, the box answered OK by hand (foreground checked first): mode 159, `2D engine released after 76 ops`, `DirectDraw exclusive 0`, `released 14 views` (pid 1056). No `HWCRLSEXCLUSIVE`, no "Glide asked" - the lost branch |

Read with nothing on screen afterwards: cmdFifo0 baseSize 0x1fe, status 0x1f (**stale**). `vcrctl reset-engine` cured it at 16:41 (ring seq 11499, `engine reset (requested): idle again`).

The same command line at 16:43, quit by typing `~`, `quit`, RETURN into the console (`ring_session.tsv`):

| ring tick | what happened |
|---|---|
| 20455509 - 20456275 | Glide opens as above (mode 156, `HWCSETEXCLUSIVE`, SLI on) |
| 20574025 - 20574228 | the console `quit`: `SLI/AA off: Glide asked`, mode 156 re-programmed after the exclusive owner, **`HWCRLSEXCLUSIVE`**, mode 159, `DirectDraw exclusive 0`, `released 14 views` |
| 20574322 - 20574697 | THEN HL's same two mode sets (78 800x600x16@60, 73 640x480x16@60) and the desktop mode again |

Read afterwards: cmdFifo0 baseSize 0 (**off**), readPtr 0xdc71c.

So WON Half-Life sets 800x600 and 640x480 at every exit. On the console quit it sets them after Glide has closed. On `quit prompt` it sets them for its box while Glide still owns the board, and that mode set loses the session. This is the "game's own in-session `ChangeDisplaySettings`" trigger, measured. **It is a stock user path:** F10 is `quit prompt` in every WON mod's staged config.cfg, so a player who quits with F10 and answers OK leaves the FIFO on. A G01 verification should include a WON F10 quit.

## 3. What it means for the fix

- **Glide is right not to touch the hardware on a lost context.** The context may have been lost to another live Glide owner, and disabling the FIFO then would kill that owner's command stream. Only the kernel knows whether a live owner remains. This supports G01's choice of a kernel guard over a Glide change.
- **The mode set that loses the context is NOT where the guard may reset.** The owner (pid 1036) is still alive at the desktop restore. It holds the board mapped, its context is open and it is still exclusive. That is G01's OWNED case.
- **The cure point is the unmap at process exit** (`released 14 views` with cmdFifo0 on and no other mapping). G01 session-2 step 2 expects exactly this: event 309 "unmap: reset". Today's data shows that a plain Quake III quit takes that path every time, not only a killed client.
- *Prediction, to be checked by the rest of this campaign:* the close leaves the FIFO on whenever the engine tears down its window or fullscreen state before it deletes its GL context. That is SDL ports (ioquake3; ioRTCW / OpenJK if those are what is staged) **and** engines like UE1, whose window belongs to a different subsystem from the renderer. Engines that delete the context first close clean (Quake II, GoldSrc). The first version of this prediction split the engines into SDL and native Win32; UT99 refuted that split at its first close. Each title's `vcrctl fifo` read after its close confirms or refutes the prediction.
- **For the driver, the trigger does not matter.** The kernel guard's unmap reset covers every one of these closes, whichever message marked the session lost.
- **A process leaves the process list before it leaves the board.** In RtCW's soak the runner saw no leftover process at 12:53:51. It read the FIFO with `vcrctl` (ring pid 620, the same 14-view mapping every health read makes) 6.6 s before `WolfMP.exe` released its own 14 views, in its own context (ring seq 9104). So a guard must judge "who still has the board" from the miniport's mapping table, never from a process list. The runner's "no vcrctl under a live title" check did not see this; it was harmless here only because the session had already closed.
- A process that loses its context and then lives on would keep the FIFO on until it exits. The guard's OWNED rule refuses D3D in that same process (open question 4). Examples:
  - a game that falls back from GL to D3D in-process;
  - a menu that returns to 2D after a GL session.

## 4. Side finding: SDL's WGL probe window costs three CRT mode sets per launch

SDL creates a 10x10 window and a context to read the WGL extensions. Our ICD maps 10x10 to Glide resolution 0, so it opens the board at **320x200x16**. The kernel sets mode 97.

About 5 s later the probe closes:
- `VGA_RESTORE` re-programs mode 97;
- the desktop mode 159 follows **46 ms** later;
- the game's 1280x960 mode follows **650 ms** after that.

This happens at every ioquake3 start. It is harmless so far (the probe closes properly and enables no SLI), but it puts a 1998 CRT through mode changes 46 ms apart.

*Candidate ICD change, not made:* serve a tiny, hidden context without opening the board at a real mode.

## 5. Also seen: G03 confirmed with a real game (FIFO clean, D3D still broken)

On this boot, before any GL title, d3dprobe passed:
- 40/0 fullscreen 1024x768x32;
- 42/0 windowed.

Quake II then closed clean (`cmdBaseSize0 0`, status 0x1f). Afterwards a **windowed d3dprobe passed 10 of 42 checks**. Every drawing check failed:
- flat, gouraud, tex, modulate, blend, ztest, bigtex, present, fog, tex2.

That is G03 ("the HAL relies on 3D state Glide leaves behind"), separate from G01.

## 6. G03 measured: a mode set does NOT cure it, an engine reset does

The campaign's PAUSE file stopped the runner right after the next clean-FIFO probe, `postgl_d3d_cs16`. That froze the state Counter-Strike 1.6 had left. `g03_followup_after_cs16/` holds the logs and the script that was run (`g03_followup.py`).

| step (12:37-12:38, FIFO off throughout) | d3dprobe | what failed |
|---|---|---|
| CS 1.6 closes clean (campaign step 067, windowed) | 26/16 | every textured check: tex, modulate, bigtex, tex2mod, tex2add |
| fullscreen 1024x768x32: a real mode set, no reset | **24/16** | the same 16 textured checks |
| `vcrctl reset-engine` (ok), then the same fullscreen probe | **40/0** | - |
| windowed, no mode set | **42/0** | - |

After Quake II (step 054, windowed) the residue was **worse**: 10/32. Every drawn primitive failed, untextured flat and gouraud included. So what a clean Glide close leaves behind depends on what the session did last.

What this decides:
- **A fullscreen D3D game started after a GL game is broken today**, not only a windowed one. The mode set leaves the residue in place.
- **`VcrHwResetEngine`, the primitive the G01 guard calls, also cures G03**, at least the CS 1.6 residue. So one mechanism could serve both: reset the engine once after **any** Glide session ends, not only when its FIFO was left on. The reset could run at the owner's release or unmap, or lazily at the next D3D context or mode set.
- **`Diag\Reset3D` as built is narrower.** It clears chip 0's chip mask, SLI compare, AA, combine and stencil, only at the owner's own HWCRLSEXCLUSIVE, so:
  - it never runs for the Quake III lost-context close, which sends no release;
  - it is not shown to cover the TMU state behind CS 1.6's textured failures. G03's design (`d3dplan_1112/designs/G03.md`, verdict item 1) already calls the TMU side "worse than the gap says".

  Reset3D has still never run on silicon.
- **Measured since (16:19, GLQuake): `reset-engine` cures the all-primitives residue too.** GLQuake's fixed timedemo and shot phases both closed clean (`cmdBaseSize0 0`). The windowed probe then read **10/32** (`100_postgl_d3d_q1`), with the Quake II shape and another constant: flat and gouraud read **080603** (Quake II's read 7f7f7f), textured 000000, blend/fog/ztest/present the background. The campaign's new conditional reset (`101_recover_g03_q1`, the FIFO off before and after) and the same probe then read **42/0** (`102_g03_cured_q1`). So the per-title constant is whatever state that session left (consistent with G03's combine/constant-colour item, still inferred), and one engine reset clears both residue shapes seen so far.
